import hashlib
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from scripts.option_c_focus_candidate import Denied, REPO, verify


class Focus(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.keys = tempfile.TemporaryDirectory()
        cls.key = Path(cls.keys.name) / 'private'
        cls.pub = Path(cls.keys.name) / 'public'
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt',
                        'rsa_keygen_bits:2048', '-out', str(cls.key)],
                       check=True, capture_output=True)
        subprocess.run(['openssl', 'pkey', '-in', str(cls.key), '-pubout', '-out',
                        str(cls.pub)], check=True, capture_output=True)

    @classmethod
    def tearDownClass(cls):
        cls.keys.cleanup()

    def git(self, *args):
        return subprocess.run(['git', '-C', str(self.root), *args], check=True,
                              capture_output=True).stdout.decode().strip()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        (self.root/'README.md').write_text('base')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.base = self.git('rev-parse', 'HEAD')
        (self.root/'src').mkdir()
        (self.root/'src'/'adapter.py').write_text('VALUE = 1\n')
        self.commit()
        self.policy = {'schema': 1, 'docs': ['README.md'], 'delivery': ['src/adapter.py'],
                       'protected': ['AGENTS.md', 'src/cost_policy.py']}
        self.intent = 'option-c-delivery'
        self.allowed = ['src/adapter.py']

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'candidate')
        self.head = self.git('rev-parse', 'HEAD')

    def invoke(self, *, change=None, event_change=None, policy=None, current=lambda *a: True,
               corrupt=False, extra=''):
        policy_bytes = json.dumps(policy or self.policy).encode()
        g = {'schema': 1, 'id': 'test-grant', 'repository': REPO, 'pr': 10,
             'base': self.base, 'head': self.head, 'intent': self.intent,
             'policy_digest': hashlib.sha256(policy_bytes).hexdigest(),
             'paths': self.allowed, 'not_before': 100, 'expires_at': 200}
        g.update(change or {})
        raw = json.dumps(g).encode()
        signature = subprocess.run(['openssl', 'dgst', '-sha256', '-sign', str(self.key)],
                                   input=raw, capture_output=True, check=True).stdout
        event = {'action': 'opened', 'pull_request': {'number': 10,
            'base': {'sha': self.base, 'ref': 'main', 'repo': {'full_name': REPO}},
            'head': {'sha': self.head, 'repo': {'full_name': REPO}},
            'body': f'Factory-Intent: {self.intent}\nFactory-Authorization: test-grant\n'
                    f'Factory-Scope: {REPO}\nFactory-Cross-Repo: read-only\n'
                    f'Factory-Human-Gates: human-review\n{extra}'}}
        if event_change:
            event_change(event)
        return verify(event=event, repository=REPO, base=self.base, head=self.head,
                      root=self.root, policy_bytes=policy_bytes, public_key=self.pub.read_bytes(),
                      grant_bytes=raw, signature=b'bad' if corrupt else signature,
                      now=150, is_current=current)

    def test_valid_delivery_not_release_or_certification(self):
        r = self.invoke()
        self.assertTrue(r['scope_guard_passed'])
        self.assertFalse(r['certification_pass_claimed'])
        self.assertFalse(r['production_release_authorized'])

    def test_governance_docs(self):
        self.git('reset', '--hard', self.base)
        (self.root/'README.md').write_text('new')
        self.commit()
        self.intent = 'governance-docs'
        self.allowed = ['README.md']
        self.assertTrue(self.invoke()['scope_guard_passed'])

    def test_invalid_signature(self):
        with self.assertRaises(Denied): self.invoke(corrupt=True)

    def test_expired_or_future(self):
        for change in [{'expires_at': 150}, {'not_before': 151}]:
            with self.subTest(change=change), self.assertRaises(Denied): self.invoke(change=change)

    def test_revoked_or_unknown(self):
        for v in [False, None, 1]:
            with self.subTest(v=v), self.assertRaises(Denied): self.invoke(current=lambda *a: v)

    def test_status_unavailable(self):
        def fail(*a): raise RuntimeError('offline')
        with self.assertRaises(Denied): self.invoke(current=fail)

    def test_wrong_grant_binding(self):
        for change in [{'head': 'a'*40}, {'base': 'b'*40}, {'pr': 11},
                       {'repository': 'other/repo'}, {'policy_digest': '0'*64}]:
            with self.subTest(change=change), self.assertRaises(Denied): self.invoke(change=change)

    def test_wrong_event_origin(self):
        with self.assertRaises(Denied): self.invoke(event_change=lambda e:
            e['pull_request']['head']['repo'].update(full_name='other/repo'))

    def test_fake_certification_metadata(self):
        with self.assertRaises(Denied): self.invoke(extra='Factory-Criteria: PASS\n')

    def test_duplicate_metadata(self):
        with self.assertRaises(Denied): self.invoke(extra='Factory-Intent: governance-docs\n')

    def test_scope_traversal(self):
        with self.assertRaises(Denied): self.invoke(change={'paths': ['src/../README.md']})

    def test_unapproved_path(self):
        (self.root/'src'/'other.py').write_text('x=2')
        self.commit()
        self.allowed.append('src/other.py')
        with self.assertRaises(Denied): self.invoke()

    def test_protected_policy_path(self):
        (self.root/'AGENTS.md').write_text('malicious')
        self.commit()
        self.allowed.append('AGENTS.md')
        self.policy['delivery'].append('AGENTS.md')
        with self.assertRaises(Denied): self.invoke()

    def test_protected_source_policy(self):
        (self.root/'src'/'cost_policy.py').write_text('x=2')
        self.commit()
        self.allowed.append('src/cost_policy.py')
        self.policy['delivery'].append('src/cost_policy.py')
        with self.assertRaises(Denied): self.invoke()

    def test_rename(self):
        self.git('reset', '--hard', self.base)
        self.git('mv', 'README.md', 'renamed.md')
        self.commit()
        self.intent = 'governance-docs'
        self.allowed = ['renamed.md']
        with self.assertRaises(Denied): self.invoke()

    def test_symlink(self):
        os.symlink('adapter.py', self.root/'src'/'link.py')
        self.commit()
        self.allowed.append('src/link.py')
        self.policy['delivery'].append('src/link.py')
        with self.assertRaises(Denied): self.invoke()

    def test_wrong_checkout(self):
        self.git('reset', '--hard', self.base)
        with self.assertRaises(Denied): self.invoke()


if __name__ == '__main__':
    unittest.main()
