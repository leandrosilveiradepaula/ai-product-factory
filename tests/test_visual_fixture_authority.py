import copy
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from ai_product_factory.experience_visual_review import ReviewBlocked
from ai_product_factory.visual_fixture_authority import (
    LeaseConflict, LeaseDenied, SyntheticSessionBackend, VisualFixtureAuthority, fixture_wsgi,
)
from ai_product_factory.visual_fixture_issuer import lease_request, validate_issued_lease
from tests.test_visual_fixture_issuer import FixtureLeaseTests


class AuthorityTests(unittest.TestCase):
    def setUp(self):
        f=FixtureLeaseTests()
        f.setUp()
        self.f=f;self.now=f.now;self.raw=copy.deepcopy(f.raw)
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        root=Path(self.temp.name)
        self.backend=SyntheticSessionBackend(root/"sessions.sqlite",self.raw["qa_backend_id"],clock=lambda:self.now)
        self.auth=VisualFixtureAuthority(root/"leases.sqlite",load_policy=self.load,
            backends={self.raw["qa_backend_id"]:self.backend},clock=lambda:self.now)
        self.credential=self.raw["issuer_credential"]
        self.request=f.request

    def load(self,project,request):
        return self.raw if (project,request)==(self.f.i.project_id,self.f.i.request_id) else None

    def issue(self,request=None):
        return self.auth.issue(request or self.request,self.credential)

    def test_actual_short_lived_session_and_revoke(self):
        issued=self.issue()
        validate_issued_lease(issued,self.request,self.f.policy,self.f.s,now=self.now)
        entry=next(s for s in issued["surfaces"] if s["storage_state"])
        token=entry["storage_state"]["cookies"][0]["value"]
        surface=next(s for s in self.request["surfaces"] if s["key"]==entry["key"])
        result=self.backend.resolve(token,host="testapp-abcdefgh-team.vercel.app",route=surface["route"])
        self.assertTrue(result["fixture_data_only"])
        self.assertEqual(result["state"],surface["state"])
        self.assertIsNone(self.backend.resolve(token,host="other.vercel.app",route=surface["route"]))
        self.assertIsNone(self.backend.resolve(token,host="testapp-abcdefgh-team.vercel.app",route="/outside"))
        with sqlite3.connect(self.backend.path) as db:
            stored=db.execute("select token_digest from qa_sessions where surface_key=?",(entry["key"],)).fetchone()[0]
            self.assertEqual(stored,hashlib.sha256(token.encode()).hexdigest())
        with self.assertRaises(LeaseConflict):self.issue()
        with self.assertRaises(LeaseConflict):self.issue({**self.request,"nonce":"b"*48})
        expected={"request":self.request,"status":"revoked","active_sessions":0}
        self.assertEqual(self.auth.revoke(self.request,self.credential),expected)
        self.assertEqual(self.auth.revoke(self.request,self.credential),expected)
        self.assertIsNone(self.backend.resolve(token,host="testapp-abcdefgh-team.vercel.app",route=surface["route"]))
        with self.assertRaises(LeaseConflict):self.issue()

    def test_revoke_tombstone_prevents_late_issue(self):
        self.auth.revoke(self.request,self.credential)
        with self.assertRaises(LeaseConflict):self.issue()
        self.assertEqual(self.issue({**self.request,"nonce":"c"*48})["environment"],"isolated_qa")

    def test_policy_and_credential_fences(self):
        for request,credential in ((self.request,"wrong"),
             ({**self.request,"qa_backend_id":"production"},self.credential),
             ({**self.request,"policy_digest":"f"*64},self.credential),
             ({**self.request,"preview_url":"https://other.vercel.app"},self.credential)):
            with self.assertRaises(LeaseDenied):self.auth.issue(request,credential)
        with sqlite3.connect(self.auth.path) as db:
            self.assertEqual(db.execute("select count(*) from qa_leases").fetchone()[0],0)

    def test_expiry_recovery_does_not_require_active_approval(self):
        issued=self.issue()
        self.now=issued["expires_at"]+1
        self.raw.clear()
        self.assertEqual(self.auth.recover_expired(),{"revoked":1,"uncertain":0})
        self.assertEqual(self.auth.recover_expired(),{"revoked":0,"uncertain":0})
        with sqlite3.connect(self.backend.path) as db:
            self.assertEqual(db.execute("select count(*) from qa_sessions").fetchone()[0],0)

    def test_wsgi_contract_does_not_echo_secrets_on_failure(self):
        app=fixture_wsgi(self.auth)
        status=[]
        raw=json.dumps(self.request).encode()
        env={"REQUEST_METHOD":"POST","PATH_INFO":"/v1/fixture-lease/issue",
             "CONTENT_LENGTH":str(len(raw)),"HTTP_AUTHORIZATION":"Bearer wrong","wsgi.input":io.BytesIO(raw)}
        response=app(env,lambda code,headers:status.append(code))
        self.assertEqual(status,["403 Forbidden"])
        self.assertEqual(json.loads(b"".join(response)),{"error":"qa_lease_not_authorized"})
        env["wsgi.input"]=io.BytesIO(raw)
        env["HTTP_AUTHORIZATION"]="Bearer "+self.credential
        response=app(env,lambda code,headers:status.append(code))
        self.assertEqual(status[-1],"200 OK")
        self.assertEqual(json.loads(b"".join(response))["request"],self.request)


if __name__=="__main__":unittest.main()
