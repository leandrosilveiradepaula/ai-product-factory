"""Owner signing helper produces exactly the grant the CI router verifies."""
import base64
import copy
import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from scripts import option_c_ci_authority as ci
from scripts import option_c_sign_grant as sg
from scripts.option_c_focus_candidate import FIELDS, verify_signature

ROOT = Path(__file__).resolve().parents[1]


class SignGrant(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.tmp.cleanup)
        cls.key = Path(cls.tmp.name) / 'private'
        subprocess.run(['openssl', 'genpkey', '-algorithm', 'RSA', '-pkeyopt',
                        'rsa_keygen_bits:2048', '-out', str(cls.key)],
                       check=True, capture_output=True)
        cls.pub = subprocess.check_output(['openssl', 'pkey', '-in', str(cls.key), '-pubout'])

    def setUp(self):
        repo = {'full_name': sg.REPO}
        self.pr = {'number': 1800, 'state': 'open',
                   'body': 'x\r\nFactory-Intent: option-c-delivery\r\nFactory-Authorization: ghc-55\r\n',
                   'base': {'ref': 'main', 'sha': 'a' * 40, 'repo': repo},
                   'head': {'sha': 'b' * 40, 'repo': repo}}
        self.files = [{'filename': 'tests/t.py', 'status': 'added'},
                      {'filename': 'src/a.py', 'status': 'modified'}]
        self.trust = {'schema': 1, 'enabled': True, 'issue_number': 1, 'public_key_pem': 'x',
                      'policy': {'schema': 1, 'docs': [], 'delivery': ['src/a.py'], 'protected': []}}

    def build(self, **over):
        args = dict(pr=self.pr, files=self.files, trust=self.trust, comment_id=55,
                    now=1000, hours=12)
        args.update(over)
        return sg.build_grant(**args)

    def test_grant_matches_router_contract_and_signature_verifies(self):
        grant = self.build()
        self.assertEqual(set(grant), FIELDS)
        self.assertEqual(grant['id'], 'ghc-55')
        self.assertEqual(grant['paths'], ['src/a.py', 'tests/t.py'])
        self.assertEqual(grant['expires_at'] - grant['not_before'], 12 * 3600)
        self.trust['public_key_pem'] = '-----BEGIN PUBLIC KEY-----\nx\n-----END PUBLIC KEY-----'
        digest = __import__('hashlib').sha256(ci.trust_values(self.trust)[2]).hexdigest()
        self.assertEqual(grant['policy_digest'], digest)
        comment = json.loads(sg.sign(grant, self.key))
        raw = base64.b64decode(comment['grant'])
        verify_signature(raw, base64.b64decode(comment['signature']), self.pub)
        self.assertEqual(json.loads(raw), grant)

    def test_refusals(self):
        cases = [
            dict(comment_id=0), dict(hours=25), dict(hours=0),
            dict(files=[{'filename': 'a', 'status': 'removed'}]),
            dict(files=[{'filename': 'a', 'status': 'renamed', 'previous_filename': 'b'}]),
            dict(files=[]),
            dict(comment_id=56),
        ]
        for over in cases:
            with self.subTest(over=over), self.assertRaises(sg.SignError):
                self.build(**over)
        for mutate in (lambda p: p.update(state='closed'),
                       lambda p: p['base'].update(ref='dev'),
                       lambda p: p['head'].update(repo={'full_name': 'fork/x'}),
                       lambda p: p.update(body='Factory-Intent: advance\nFactory-Authorization: ghc-55'),
                       lambda p: p.update(body='Factory-Intent: governance-docs')):
            pr = copy.deepcopy(self.pr)
            mutate(pr)
            with self.subTest(pr=pr['body'][:30]), self.assertRaises(sg.SignError):
                self.build(pr=pr)

    def test_lifetime_never_exceeds_router_limit(self):
        g = self.build(hours=24)
        self.assertLessEqual(g['expires_at'] - g['not_before'], 86400)

    def test_main_trust_configuration_is_valid(self):
        trust = json.loads((ROOT / 'scripts/option_c_ci_trust.json').read_text())
        issue, key, policy = ci.trust_values(trust)
        self.assertGreater(issue, 0)
        parsed = json.loads(policy)
        self.assertTrue(all(p.startswith(('src/', 'tests/')) and p.endswith('.py')
                            for p in parsed['delivery']))
        self.assertFalse(set(parsed['delivery']) & set(parsed['protected']))
        self.assertTrue(all(p in {'AGENTS.md', 'MEMORY.md', 'PROJECT_PLAN.md', 'README.md'}
                            or (p.startswith('docs/option-c/') and p.endswith('.md'))
                            for p in parsed['docs']))


if __name__ == '__main__':
    unittest.main()
