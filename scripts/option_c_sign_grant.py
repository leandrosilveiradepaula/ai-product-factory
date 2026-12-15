"""Owner-side helper: sign one Option C grant for one exact PR head.

Runs ONLY on the owner's computer, where the RSA private key lives. It reads
public GitHub data (no token), builds the grant exactly as
scripts/option_c_ci_authority.py verifies it, signs it with openssl and writes
the comment JSON to paste into the authority issue comment ``ghc-<id>``.

Flow per PR: (1) a placeholder comment exists on the authority issue and its
numeric id is known; (2) run this script with --pr and --comment-id; (3) edit
that comment to the printed JSON; (4) the PR body carries
``Factory-Authorization: ghc-<id>``. Revoke by deleting the comment.
It never merges, approves or writes to GitHub.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib import request

REPO = 'leandrosilveiradepaula/ai-product-factory'
API = 'https://api.github.com/repos/' + REPO
INTENTS = ('governance-docs', 'option-c-delivery')
MAX_LIFETIME = 86400


class SignError(ValueError):
    pass


def need(ok, reason):
    if not ok:
        raise SignError(reason)


def public_get(path):
    req = request.Request(API + path, headers={'Accept': 'application/vnd.github+json',
                                                'X-GitHub-Api-Version': '2022-11-28',
                                                'User-Agent': 'option-c-sign-grant'})
    with request.urlopen(req, timeout=20) as response:
        return json.loads(response.read(2_000_000))


def policy_digest(trust):
    need(type(trust) is dict and trust.get('schema') == 1 and type(trust.get('policy')) is dict,
         'trust_policy_missing')
    raw = json.dumps(trust['policy'], sort_keys=True, separators=(',', ':'),
                     ensure_ascii=True).encode('ascii')
    return hashlib.sha256(raw).hexdigest()


def build_grant(*, pr, files, trust, comment_id, now, hours):
    """Pure function: grant dict from PR JSON, PR files JSON and trust config."""
    need(type(comment_id) is int and comment_id > 0, 'invalid_comment_id')
    need(0 < hours <= 24, 'invalid_lifetime')
    need(pr.get('state') == 'open' and (pr.get('base') or {}).get('ref') == 'main'
         and (pr['base'].get('repo') or {}).get('full_name') == REPO
         and ((pr.get('head') or {}).get('repo') or {}).get('full_name') == REPO,
         'pr_not_open_same_repo_main')
    body = (pr.get('body') or '').replace('\r\n', '\n')
    intents = re.findall(r'^Factory-Intent:[ \t]*(.+?)[ \t]*$', body, re.M)
    need(len(intents) == 1 and intents[0] in INTENTS, 'pr_intent_not_option_c')
    auth = re.findall(r'^Factory-Authorization:[ \t]*(.+?)[ \t]*$', body, re.M)
    need(auth == ['ghc-' + str(comment_id)], 'pr_body_must_cite_this_comment')
    need(type(files) is list and 0 < len(files) < 3000, 'pr_files_unavailable')
    paths = []
    for f in files:
        need(f.get('status') in ('added', 'modified') and not f.get('previous_filename'),
             'only_added_or_modified_files_can_be_granted')
        paths.append(f['filename'])
    need(len(set(paths)) == len(paths), 'duplicate_paths')
    not_before = int(now) - 60
    return {'schema': 1, 'id': 'ghc-' + str(comment_id), 'repository': REPO,
            'pr': pr['number'], 'base': pr['base']['sha'], 'head': pr['head']['sha'],
            'intent': intents[0], 'policy_digest': policy_digest(trust),
            'paths': sorted(paths), 'not_before': not_before,
            'expires_at': not_before + min(int(hours * 3600), MAX_LIFETIME)}


def sign(grant, key_path, openssl='openssl'):
    raw = json.dumps(grant, sort_keys=True, separators=(',', ':')).encode('ascii')
    exe = shutil.which(openssl) or openssl
    signature = subprocess.run([exe, 'dgst', '-sha256', '-sign', str(key_path)], input=raw,
                               capture_output=True, check=True, timeout=30).stdout
    need(signature, 'signature_empty')
    return json.dumps({'schema': 1, 'grant': base64.b64encode(raw).decode('ascii'),
                       'signature': base64.b64encode(signature).decode('ascii')})


def fetch_files(number):
    files = []
    for page in range(1, 31):
        rows = public_get(f'/pulls/{number}/files?per_page=100&page={page}')
        files.extend(rows)
        if len(rows) < 100:
            return files
    raise SignError('too_many_files')


def main(argv=None):
    p = argparse.ArgumentParser(description='Sign an Option C grant (owner computer only).')
    p.add_argument('--pr', type=int, required=True)
    p.add_argument('--comment-id', type=int, required=True)
    p.add_argument('--key', type=Path, required=True, help='RSA private key (stays local)')
    p.add_argument('--hours', type=float, default=12)
    p.add_argument('--openssl', default='openssl')
    p.add_argument('--out', type=Path, help='also write the comment JSON here')
    a = p.parse_args(argv)
    try:
        pr = public_get(f'/pulls/{a.pr}')
        trust = json.loads(base64.b64decode(public_get(
            '/contents/scripts/option_c_ci_trust.json?ref=' + pr['base']['sha'])['content']))
        need(trust.get('enabled') is True, 'option_c_authority_disabled_on_base')
        grant = build_grant(pr=pr, files=fetch_files(a.pr), trust=trust,
                            comment_id=a.comment_id, now=time.time(), hours=a.hours)
        comment = sign(grant, a.key, a.openssl)
    except (SignError, OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        print(json.dumps({'status': 'refused', 'reason': str(exc)}), file=sys.stderr)
        return 2
    if a.out:
        a.out.write_text(comment + '\n', encoding='ascii')
    print(comment)
    print(json.dumps({'pr': grant['pr'], 'head': grant['head'], 'intent': grant['intent'],
                      'paths': len(grant['paths']), 'expires_at': grant['expires_at']}),
          file=sys.stderr)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
