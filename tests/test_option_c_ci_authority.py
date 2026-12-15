"""Real signed grants and Git diff; mocked GitHub GET, no credentials/network."""
import base64
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch
from scripts import option_c_ci_authority as ci
from scripts.option_c_focus_candidate import Denied


class LiveAuthority(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.key = Path(cls.tmp.name) / 'private'
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt',
                        'rsa_keygen_bits:2048', '-out', str(cls.key)],
                       check=True, capture_output=True)
        cls.pub = subprocess.check_output(['openssl', 'pkey', '-in', str(cls.key), '-pubout']).decode()

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        (self.root / 'README.md').write_text('base')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.base = self.git('rev-parse', 'HEAD')
        (self.root / 'src').mkdir()
        (self.root / 'src/adapter.py').write_text('VALUE = 1\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'candidate')
        self.head = self.git('rev-parse', 'HEAD')
        self.config = {'schema': 1, 'enabled': True, 'issue_number': 900,
                       'public_key_pem': self.pub, 'policy': {'schema': 1,
                       'docs': ['README.md'], 'delivery': ['src/adapter.py'],
                       'protected': ['AGENTS.md']}}
        owner = {'id': ci.OWNER_ID, 'login': ci.OWNER_LOGIN, 'type': 'User'}
        repo = {'id': ci.REPO_ID, 'full_name': ci.REPO, 'owner': owner}
        body = '\n'.join(['Factory-Intent: option-c-delivery',
                          'Factory-Authorization: ghc-123', 'Factory-Scope: ' + ci.REPO,
                          'Factory-Cross-Repo: read-only', 'Factory-Human-Gates: human-review'])
        pr = {'number': 10, 'state': 'open', 'body': body,
              'base': {'sha': self.base, 'ref': 'main', 'repo': repo},
              'head': {'sha': self.head, 'repo': repo}}
        self.event = {'action': 'opened', 'pull_request': copy.deepcopy(pr)}
        self.data = {'': repo, '/git/ref/heads/main': {'ref': 'refs/heads/main',
                     'object': {'sha': self.base}}, '/pulls/10': pr,
                     '/issues/900': {'number': 900, 'state': 'open', 'user': owner},
                     '/issues/comments/123': {'id': 123, 'issue_url': ci.API + '/issues/900',
                     'author_association': 'OWNER', 'user': owner}}
        self.grant = {'schema': 1, 'id': 'ghc-123', 'repository': ci.REPO, 'pr': 10,
                      'base': self.base, 'head': self.head, 'intent': 'option-c-delivery',
                      'policy_digest': hashlib.sha256(ci.trust_values(self.config)[2]).hexdigest(),
                      'paths': ['src/adapter.py'], 'not_before': 100, 'expires_at': 200}
        self.sign()

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args], text=True).strip()

    def sign(self):
        raw = json.dumps(self.grant).encode()
        sig = subprocess.check_output(['openssl', 'dgst', '-sha256', '-sign', str(self.key)], input=raw)
        self.data['/issues/comments/123']['body'] = json.dumps({'schema': 1,
            'grant': base64.b64encode(raw).decode(), 'signature': base64.b64encode(sig).decode()})

    def get(self, path):
        return copy.deepcopy(self.data[path])

    def invoke(self, get=None, clock=lambda: 150):
        return ci.verify_live(event=self.event, repository_name=ci.REPO,
                              base=self.base, head=self.head, root=self.root,
                              config=self.config, get=get or self.get, clock=clock)

    def test_live_signed_grant_is_scope_only(self):
        r = self.invoke()
        self.assertTrue(r['scope_guard_passed'])
        self.assertFalse(r['production_release_authorized'])
        self.assertFalse(r['certification_pass_claimed'])

    def test_crlf_body_from_web_editor_is_parsed(self):
        crlf = self.event['pull_request']['body'].replace('\n', '\r\n')
        self.event['pull_request']['body'] = crlf
        self.data['/pulls/10']['body'] = crlf
        self.assertTrue(self.invoke()['scope_guard_passed'])
        with patch.object(ci, 'verify_live', return_value={'routed': 'option-c'}) as live:
            receipt = ci.dispatch(event=self.event, repository_name=ci.REPO, base=self.base,
                                  head=self.head, root=self.root,
                                  config_loader=lambda: self.config, get_loader=lambda: self.get)
        self.assertEqual(receipt, {'routed': 'option-c'})
        live.assert_called_once()

    def test_cli_reports_specific_denial_reason(self):
        event = Path(self.root) / 'event.json'
        self.event['pull_request']['body'] = 'Factory-Intent: governance-docs\nFactory-Authorization: ghc-1'
        event.write_text(json.dumps(self.event))
        script = Path(ci.__file__).resolve()
        out = subprocess.run([sys.executable, '-I', '-B', str(script), '--event', str(event),
                              '--repository', ci.REPO, '--base', self.base, '--head', self.head,
                              '--worktree', str(self.root)], capture_output=True, text=True,
                             env={k: v for k, v in __import__('os').environ.items()
                                  if k != 'FOCUS_READ_TOKEN'})
        self.assertEqual(out.returncode, 2)
        result = json.loads(out.stdout)
        # Disabled base: refused before network. Enabled base without token: refused
        # before any request. Either way the specific reason is reported.
        self.assertIn(result['reason'], ('option_c_authority_disabled', 'missing_read_token'))
        self.assertFalse(result['certification_pass_claimed'])

    def test_disabled_never_acquires_network(self):
        self.config['enabled'] = False
        get_loader = Mock()
        with self.assertRaises(Denied):
            ci.dispatch(event=self.event, repository_name=ci.REPO, base=self.base,
                        head=self.head, root=self.root, config_loader=lambda: self.config,
                        get_loader=get_loader)
        get_loader.assert_not_called()

    def test_comment_from_pr_or_wrong_issue_denied(self):
        self.data['/issues/comments/123']['issue_url'] = ci.API + '/issues/10'
        with self.assertRaises(Denied): self.invoke()

    def test_comment_owner_spoof_denied(self):
        self.data['/issues/comments/123']['user'] = {'id': 1, 'login': ci.OWNER_LOGIN, 'type': 'User'}
        with self.assertRaises(Denied): self.invoke()

    def test_closed_authority_issue_denied(self):
        self.data['/issues/900']['state'] = 'closed'
        with self.assertRaises(Denied): self.invoke()

    def test_live_head_changed_denied(self):
        self.data['/pulls/10']['head']['sha'] = 'a' * 40
        with self.assertRaises(Denied): self.invoke()

    def test_live_base_changed_denied(self):
        self.data['/git/ref/heads/main']['object']['sha'] = 'a' * 40
        with self.assertRaises(Denied): self.invoke()

    def test_live_body_changed_denied(self):
        self.data['/pulls/10']['body'] += '\nchanged'
        with self.assertRaises(Denied): self.invoke()

    def test_revoked_during_check_denied(self):
        calls = 0
        def get(path):
            nonlocal calls
            if path == '/issues/comments/123':
                calls += 1
                if calls == 2:
                    self.data[path]['body'] = '{"revoked":true}'
            return self.get(path)
        with self.assertRaises(Denied): self.invoke(get)

    def test_expiry_during_check_denied(self):
        times = iter([150, 200])
        with self.assertRaises(Denied): self.invoke(clock=lambda: next(times))

    def test_excessive_lifetime_denied(self):
        self.grant['expires_at'] = 1000000
        self.sign()
        with self.assertRaises(Denied): self.invoke()

    def test_wrong_signature_denied(self):
        obj = json.loads(self.data['/issues/comments/123']['body'])
        obj['signature'] = base64.b64encode(b'bad').decode()
        self.data['/issues/comments/123']['body'] = json.dumps(obj)
        with self.assertRaises(Denied): self.invoke()

    def test_legacy_does_not_load_new_authority(self):
        self.event['pull_request']['body'] = '\n'.join([
            'Factory-Intent: advance', 'Factory-Block: B2',
            'Factory-Criteria: security/data_access_boundaries',
            'Factory-Acceptance: Independent exact SHA and Supabase evidence required.',
            'Factory-Scope: ' + ci.REPO, 'Factory-Cross-Repo: read-only'])
        loader = Mock(side_effect=AssertionError('unneeded'))
        r = ci.dispatch(event=self.event, repository_name=ci.REPO, base=self.base,
                        head=self.head, root=self.root, config_loader=loader, get_loader=loader)
        self.assertTrue(r['scope_guard_passed'])
        loader.assert_not_called()

    def test_http_client_no_proxy_redirect_or_unlisted_endpoint(self):
        with patch.object(ci.request, 'build_opener') as opener:
            get = ci.github_get('fixture-token')
            self.assertIsInstance(opener.call_args.args[0], ci.request.ProxyHandler)
            self.assertEqual(opener.call_args.args[0].proxies, {})
            self.assertIsInstance(opener.call_args.args[1], ci.NoRedirect)
            with self.assertRaises(Denied): get('/../../users')
            with self.assertRaises(Denied): ci.NoRedirect().redirect_request(None, None, 302, '', {}, 'https://example.invalid')
            opener.return_value.open.assert_not_called()


if __name__ == '__main__':
    unittest.main()
