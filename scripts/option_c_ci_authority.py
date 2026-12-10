"""Trusted-base CI router. Live, read-only owner grant; disabled until configured."""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib import request

if __package__:
    from . import check_block1_focus as legacy, option_c_focus_candidate as signed
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_block1_focus as legacy
    import option_c_focus_candidate as signed

REPO = signed.REPO
REPO_ID = 1387883686
OWNER_ID = 256917842
OWNER_LOGIN = 'leandrosilveiradepaula'
API = 'https://api.github.com/repos/' + REPO
MAX_BYTES = 524288


def need(ok, reason):
    signed.need(ok, reason)


class NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise signed.Denied('github_redirect_denied')


def github_get(token):
    need(type(token) is str and 1 <= len(token) <= 512 and token.isascii()
         and all(32 < ord(c) < 127 for c in token), 'missing_read_token')
    opener = request.build_opener(request.ProxyHandler({}), NoRedirect())

    def get(path):
        need(re.fullmatch(r'/(?:pulls/[1-9][0-9]*|issues/[1-9][0-9]*|issues/comments/[1-9][0-9]*|git/ref/heads/main)?', path)
             or path == '', 'invalid_authority_endpoint')
        try:
            req = request.Request(API + path, method='GET', headers={
                'Authorization': 'Bearer ' + token,
                'Accept': 'application/vnd.github+json',
                'X-GitHub-Api-Version': '2022-11-28',
                'Cache-Control': 'no-cache',
            })
            with opener.open(req, timeout=15) as response:
                raw = response.read(MAX_BYTES + 1)
                need(response.status == 200 and len(raw) <= MAX_BYTES,
                     'github_authority_response_invalid')
            value = json.loads(raw, object_pairs_hook=signed.pairs)
            need(type(value) is dict, 'github_authority_response_invalid')
            return value
        except (OSError, ValueError, TypeError) as exc:
            raise signed.Denied('github_authority_unavailable') from exc
    return get


def owner(obj):
    return (type(obj) is dict and obj.get('id') == OWNER_ID
            and obj.get('login') == OWNER_LOGIN and obj.get('type') == 'User')


def repository(obj):
    return (type(obj) is dict and obj.get('id') == REPO_ID
            and obj.get('full_name') == REPO)


def trust_values(config):
    need(type(config) is dict and set(config) == {
        'schema', 'enabled', 'issue_number', 'public_key_pem', 'policy'
    } and type(config['schema']) is int and config['schema'] == 1,
         'invalid_trust_configuration')
    need(config['enabled'] is True, 'option_c_authority_disabled')
    issue, key, policy = config['issue_number'], config['public_key_pem'], config['policy']
    need(type(issue) is int and issue > 0 and type(key) is str and key.isascii()
         and len(key) <= 8192 and key.startswith('-----BEGIN PUBLIC KEY-----\n')
         and key.rstrip().endswith('-----END PUBLIC KEY-----')
         and type(policy) is dict, 'invalid_trust_configuration')
    return issue, key.encode('ascii'), json.dumps(
        policy, sort_keys=True, separators=(',', ':'), ensure_ascii=True).encode('ascii')


def read_live_context(get, number, event_pr, base, head, issue):
    repo = get('')
    need(repository(repo) and owner(repo.get('owner')), 'repository_owner_changed')
    ref = get('/git/ref/heads/main')
    need(ref.get('ref') == 'refs/heads/main' and ref.get('object', {}).get('sha') == base,
         'live_base_changed')
    live = get('/pulls/' + str(number))
    need(live.get('number') == number and live.get('state') == 'open'
         and live.get('body') == event_pr.get('body'), 'live_pr_changed')
    for side, sha in [('base', base), ('head', head)]:
        obj = live.get(side)
        need(type(obj) is dict and obj.get('sha') == sha
             and repository(obj.get('repo')), 'live_pr_changed')
    need(live['base'].get('ref') == 'main', 'live_pr_changed')
    record = get('/issues/' + str(issue))
    need(record.get('number') == issue and record.get('state') == 'open'
         and record.get('pull_request') is None and owner(record.get('user')),
         'authority_issue_unavailable')


def read_comment(get, comment_id, issue):
    obj = get('/issues/comments/' + str(comment_id))
    need(obj.get('id') == comment_id and obj.get('issue_url') == API + '/issues/' + str(issue)
         and obj.get('author_association') == 'OWNER' and owner(obj.get('user')),
         'grant_comment_identity_invalid')
    body = obj.get('body')
    need(type(body) is str and len(body) <= 65536, 'grant_comment_invalid')
    try:
        payload = json.loads(body, object_pairs_hook=signed.pairs)
        need(type(payload) is dict and set(payload) == {'schema', 'grant', 'signature'}
             and type(payload['schema']) is int and payload['schema'] == 1,
             'grant_comment_revoked_or_invalid')
        return (base64.b64decode(payload['grant'], validate=True),
                base64.b64decode(payload['signature'], validate=True))
    except (ValueError, TypeError) as exc:
        raise signed.Denied('grant_comment_revoked_or_invalid') from exc


def verify_live(*, event, repository_name, base, head, root, config, get, clock=time.time):
    issue, key, policy = trust_values(config)
    pr = event.get('pull_request')
    need(type(pr) is dict and type(pr.get('number')) is int and pr['number'] > 0,
         'invalid_pr')
    body = pr.get('body')
    need(type(body) is str and 0 < len(body) <= 60000, 'invalid_metadata')
    ids = re.findall(r'^Factory-Authorization: ghc-([1-9][0-9]{0,19})[ \t]*$',
                     signed.lf(body), re.M)
    need(len(ids) == 1, 'invalid_grant_comment_id')
    number, comment_id = pr['number'], int(ids[0])
    read_live_context(get, number, pr, base, head, issue)
    raw, signature = read_comment(get, comment_id, issue)
    now = int(clock())
    grant = json.loads(raw, object_pairs_hook=signed.pairs)
    need(type(grant) is dict and type(grant.get('not_before')) is int
         and type(grant.get('expires_at')) is int
         and 0 < grant['expires_at'] - grant['not_before'] <= 86400,
         'invalid_grant_lifetime')

    def current(grant_id, digest, at):
        return (grant_id == 'ghc-' + str(comment_id)
                and digest == hashlib.sha256(raw).hexdigest() and at == now
                and read_comment(get, comment_id, issue) == (raw, signature))

    receipt = signed.verify(event=event, repository=repository_name, base=base,
                            head=head, root=root, policy_bytes=policy, public_key=key,
                            grant_bytes=raw, signature=signature, now=now, is_current=current)
    read_live_context(get, number, pr, base, head, issue)
    need(read_comment(get, comment_id, issue) == (raw, signature)
         and grant['not_before'] <= int(clock()) < grant['expires_at'], 'grant_changed_or_expired')
    return receipt


def dispatch(*, event, repository_name, base, head, root, config_loader, get_loader):
    body = event.get('pull_request', {}).get('body')
    need(type(body) is str and len(body) <= 60000, 'invalid_metadata')
    intents = re.findall(r'^Factory-Intent:[ \t]*(.+?)[ \t]*$', signed.lf(body), re.M)
    need(len(intents) == 1, 'invalid_focus_intent')
    if intents[0] not in signed.INTENTS:
        return legacy.verify(event, repository_name, base, head,
                             legacy.exact_diff(root, base, head))
    config = config_loader()
    trust_values(config)  # fail closed before network, including disabled state
    return verify_live(event=event, repository_name=repository_name, base=base,
                       head=head, root=root, config=config, get=get_loader())


def main():
    parser = argparse.ArgumentParser()
    for name in ('event', 'repository', 'base', 'head', 'worktree'):
        parser.add_argument('--' + name, required=True)
    args = parser.parse_args()
    try:
        receipt = dispatch(event=json.loads(Path(args.event).read_text(encoding='utf-8')),
                           repository_name=args.repository, base=args.base, head=args.head,
                           root=Path(args.worktree), config_loader=lambda: json.loads(
                               Path(__file__).with_name('option_c_ci_trust.json').read_text(),
                               object_pairs_hook=signed.pairs),
                           get_loader=lambda: github_get(os.environ.get('FOCUS_READ_TOKEN')))
    except (signed.Denied, legacy.FocusDenied) as exc:
        print(json.dumps({'status': 'blocked', 'reason': str(exc),
                          'certification_pass_claimed': False}))
        return 2
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        print('{"status":"blocked","reason":"scope_or_authority_unverified",'
              '"certification_pass_claimed":false}')
        return 2
    print(json.dumps(receipt, sort_keys=True))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
