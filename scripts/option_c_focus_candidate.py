"""Offline D1 candidate. Not wired to CI; caller must be trusted base code.

The policy, public key, clock and online revocation oracle MUST come from
trusted sources outside the PR. No candidate/PR content supplies authority.
Legacy B1-B4 guard remains untouched. This is not a production approval.
"""
import hashlib
import json
import re
import subprocess
import tempfile
from pathlib import Path, PurePosixPath

REPO = 'leandrosilveiradepaula/ai-product-factory'
SHA = re.compile(r'[0-9a-f]{40}\Z')
ID = re.compile(r'[A-Za-z0-9_-]{1,100}\Z')
INTENTS = {'governance-docs', 'option-c-delivery'}
ROOT_DOCS = {'AGENTS.md', 'MEMORY.md', 'PROJECT_PLAN.md', 'README.md'}
FIELDS = {'schema', 'id', 'repository', 'pr', 'base', 'head', 'intent',
          'policy_digest', 'paths', 'not_before', 'expires_at'}


class Denied(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise Denied(reason)


def lf(text):
    """PR bodies edited on the web may use CRLF; parse metadata on LF only."""
    return text.replace('\r\n', '\n') if type(text) is str else text


def pairs(items):
    result = {}
    for key, value in items:
        need(key not in result, 'duplicate_json_key')
        result[key] = value
    return result


def paths(value):
    need(type(value) is list and 0 < len(value) <= 3000, 'invalid_paths')
    for p in value:
        need(type(p) is str and 0 < len(p) <= 450 and p.isascii()
             and all(32 < ord(c) < 127 for c in p) and '\\' not in p
             and not p.startswith('/') and all(s not in ('', '.', '..')
             for s in p.split('/')) and PurePosixPath(p).as_posix() == p,
             'unsafe_path')
    need(len({p.casefold() for p in value}) == len(value), 'ambiguous_paths')
    return set(value)


def git(root, *args):
    try:
        return subprocess.run(['git', '-C', str(root), *args], check=True,
                              capture_output=True, timeout=20).stdout
    except (OSError, subprocess.SubprocessError) as e:
        raise Denied('git_evidence_unavailable') from e


def exact_paths(root, base, head):
    need(git(root, 'rev-parse', 'HEAD').decode().strip() == head, 'wrong_checkout')
    git(root, 'merge-base', '--is-ancestor', base, head)
    raw = git(root, 'diff', '--raw', '-z', '--no-renames', '--no-ext-diff',
              '--no-textconv', '--no-abbrev', base, head).split(b'\0')
    need(raw[-1] == b'' and len(raw) % 2 == 1, 'invalid_diff')
    result = []
    for meta, path in zip(raw[0:-1:2], raw[1:-1:2]):
        fields = meta.split()
        need(len(fields) == 5 and fields[0] in (b':000000', b':100644')
             and fields[1] == b'100644' and fields[4] in (b'A', b'M'),
             'deletion_rename_or_nonregular_mode')
        need((fields[0] == b':000000') == (fields[4] == b'A'), 'inconsistent_diff')
        try:
            result.append(path.decode('ascii'))
        except UnicodeError as e:
            raise Denied('unsafe_path') from e
    return paths(result)


def verify_signature(raw, signature, public_key):
    need(type(raw) is bytes and 0 < len(raw) <= 256000 and
         type(signature) is bytes and 0 < len(signature) <= 8192,
         'invalid_signed_grant')
    try:
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)
            for name, data in [('grant', raw), ('signature', signature),
                               ('key', public_key)]:
                (p / name).write_bytes(data)
            subprocess.run(['openssl', 'dgst', '-sha256', '-verify', str(p/'key'),
                            '-signature', str(p/'signature'), str(p/'grant')],
                           capture_output=True, check=True, timeout=10)
    except (OSError, TypeError, subprocess.SubprocessError) as e:
        raise Denied('signature_invalid') from e


def verify(*, event, repository, base, head, root, policy_bytes,
           public_key, grant_bytes, signature, now, is_current):
    """Offline verifier; is_current must be a fresh trusted grant-status oracle.

    Returns scope evidence only, never certification, review or release approval.
    No CLI is exposed until a trusted CI acquisition path has been approved.
    """
    need(repository == REPO and type(base) is str and type(head) is str
         and SHA.fullmatch(base) and SHA.fullmatch(head) and base != head,
         'invalid_identity')
    need(type(event) is dict and event.get('action') in
         ('opened', 'synchronize', 'reopened', 'edited', 'ready_for_review'),
         'invalid_event')
    pr = event.get('pull_request')
    need(type(pr) is dict and type(pr.get('number')) is int and pr['number'] > 0,
         'invalid_pr')
    for side, sha in [('base', base), ('head', head)]:
        obj = pr.get(side)
        need(type(obj) is dict and obj.get('sha') == sha and
             type(obj.get('repo')) is dict and obj['repo'].get('full_name') == REPO,
             'wrong_origin_or_sha')
    need(pr['base'].get('ref') == 'main', 'wrong_base_branch')
    body = pr.get('body')
    need(type(body) is str and 0 < len(body) <= 60000, 'invalid_metadata')
    meta = {}
    for key, val in re.findall(r'^Factory-([A-Za-z-]+):[ \t]*(.+?)[ \t]*$',
                               lf(body), re.M):
        need(key not in meta, 'duplicate_metadata')
        meta[key] = val.strip()
    need(set(meta) == {'Intent', 'Authorization', 'Scope', 'Cross-Repo', 'Human-Gates'}
         and meta['Intent'] in INTENTS and meta['Scope'] == REPO
         and meta['Cross-Repo'] == 'read-only' and meta['Human-Gates'] == 'human-review',
         'invalid_metadata_or_certification_claim')
    need(type(policy_bytes) is bytes and 0 < len(policy_bytes) <= 256000, 'invalid_policy')
    verify_signature(grant_bytes, signature, public_key)
    try:
        grant = json.loads(grant_bytes, object_pairs_hook=pairs)
        policy = json.loads(policy_bytes, object_pairs_hook=pairs)
    except (ValueError, TypeError) as e:
        raise Denied('invalid_json') from e
    need(type(grant) is dict and set(grant) == FIELDS and grant['schema'] == 1
         and type(grant['schema']) is int and type(grant['id']) is str
         and ID.fullmatch(grant['id']) and grant['id'] == meta['Authorization']
         and grant['repository'] == REPO and type(grant['pr']) is int
         and grant['pr'] == pr['number'] and grant['base'] == base
         and grant['head'] == head and grant['intent'] == meta['Intent']
         and grant['policy_digest'] == hashlib.sha256(policy_bytes).hexdigest(),
         'grant_binding_mismatch')
    need(type(now) is int and type(grant['not_before']) is int
         and type(grant['expires_at']) is int
         and grant['not_before'] <= now < grant['expires_at'], 'grant_expired_or_future')
    try:
        current = is_current(grant['id'], hashlib.sha256(grant_bytes).hexdigest(), now)
    except Exception as e:
        raise Denied('grant_status_unavailable') from e
    need(current is True, 'grant_revoked_or_unverified')
    need(type(policy) is dict and set(policy) == {'schema', 'docs', 'delivery', 'protected'}
         and type(policy['schema']) is int and policy['schema'] == 1, 'invalid_policy')
    permitted = paths(policy['docs'] if meta['Intent'] == 'governance-docs'
                      else policy['delivery'])
    protected = paths(policy['protected'])
    if meta['Intent'] == 'governance-docs':
        need(all(p in ROOT_DOCS or (p.startswith('docs/option-c/') and p.endswith('.md'))
                 for p in permitted), 'non_document_policy_path')
    else:
        need(all(p.startswith(('src/', 'tests/')) and p.endswith('.py')
                 for p in permitted) and not permitted.intersection(protected),
             'protected_delivery_policy_path')
    actual = exact_paths(root, base, head)
    need(actual == paths(grant['paths']) and actual <= permitted, 'diff_not_authorized')
    return {'scope_guard_passed': True, 'intent': meta['Intent'], 'authorization_id': grant['id'],
            'base_sha': base, 'head_sha': head, 'paths': sorted(actual),
            'certification_pass_claimed': False, 'production_release_authorized': False,
            'cross_repo_writes_authorized': False}
