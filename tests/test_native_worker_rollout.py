import hashlib
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

path = Path(__file__).resolve().parents[1] / "scripts/factory_native_worker_rollout.py"
spec = importlib.util.spec_from_file_location("rollout", path)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
TARGET = "a" * 40


class AdmissionTests(unittest.TestCase):
    def test_requires_exact_owner_merge_latest_push_and_both_jobs(self):
        for failure in (None, "owner", "sha", "newer_pending", "job_failed", "job_attempt"):
            def get(path):
                repo = {"full_name": m.REPO}
                if path == "/git/ref/heads/main":
                    return {"ref": "refs/heads/main", "object": {"type": "commit", "sha": TARGET}}
                if path.startswith("/commits/"):
                    return [{"number": 1601, "merge_commit_sha": TARGET, "merged_at": "approved"}]
                if path == "/pulls/1601":
                    return {"number": 1601, "merged": True, "merged_at": "approved",
                            "merge_commit_sha": TARGET, "base": {"ref": "main", "repo": repo},
                            "merged_by": {"id": 0 if failure == "owner" else m.OWNER_ID, "type": "User"}}
                if path.startswith("/actions/workflows/"):
                    run = {"id": 42, "run_number": 1, "run_attempt": 1, "workflow_id": m.VALIDATE_ID,
                           "path": ".github/workflows/validate.yml", "event": "push",
                           "head_sha": "b" * 40 if failure == "sha" else TARGET,
                           "head_branch": "main", "repository": repo, "head_repository": repo,
                           "status": "completed", "conclusion": "success"}
                    rows = [run]
                    if failure == "newer_pending":
                        rows.append({**run, "id": 43, "run_number": 2, "status": "queued", "conclusion": None})
                    return {"total_count": len(rows), "workflow_runs": rows}
                if path == "/actions/runs/42/attempts/1/jobs?per_page=100":
                    jobs = [{"name": n, "head_sha": TARGET, "run_attempt": 1, "status": "completed",
                             "conclusion": "success"} for n in ("test", "factory-acceptance")]
                    if failure == "job_failed":
                        jobs[1]["conclusion"] = "failure"
                    if failure == "job_attempt":
                        jobs[1]["run_attempt"] = 0
                    return {"total_count": 2, "jobs": jobs}
                raise AssertionError(path)
            with self.subTest(failure=failure):
                if failure:
                    with self.assertRaises(m.Blocked):
                        m.admit(get, TARGET)
                else:
                    self.assertEqual(m.admit(get, TARGET), {"sha": TARGET, "pr": 1601, "ci_run": 42, "ci_attempt": 1})


class AppliedMigrationReceiptTests(unittest.TestCase):
    PATH="supabase/migrations/20261130191500_test.sql"
    SOURCE=b"select 1;\n"
    BLOB=hashlib.sha1(b"blob "+str(len(SOURCE)).encode()+b"\0"+SOURCE,
                      usedforsecurity=False).hexdigest()

    def row(self,**updates):
        return {"path":self.PATH,"applied_version":"20261130195731",
                "git_blob":self.BLOB,"source_sha256":hashlib.sha256(self.SOURCE).hexdigest(),
                **updates}

    def check(self, status=b"A", path=None, receipts=None, source=None, mode="100644"):
        path=path or self.PATH
        def git(*args):
            if args[0]=="diff":
                self.assertEqual(args,("diff","--name-status","-z","--no-renames","b"*40,TARGET))
                return status+b"\0"+path.encode()+b"\0"
            if args[0]=="ls-tree":
                return (mode+" blob "+self.BLOB+"\t"+path+"\0").encode()
            if args[0]=="cat-file":
                return self.SOURCE if source is None else source
            raise AssertionError(args)
        with patch.object(m,"git",side_effect=git), \
             patch.object(m,"applied_migration_receipts",return_value={} if receipts is None else receipts):
            return m.compatible("b"*40,TARGET)

    def test_only_exact_verified_addition_passes(self):
        row=self.row()
        self.assertEqual(self.check(receipts={self.PATH:row}),[row])
        self.assertEqual(self.check(path="src/example.py"),[])
        for args in ({"receipts":{}},{"receipts":{self.PATH:self.row(source_sha256="a"*64)}},
                     {"receipts":{self.PATH:row},"source":b"select 2;"},
                     {"receipts":{self.PATH:row},"mode":"120000"},
                     {"receipts":{self.PATH:row},"status":b"M"},
                     {"receipts":{self.PATH:row},"status":b"D"},
                     {"receipts":{self.PATH:row},"status":b"T"},
                     {"path":"supabase/functions/factory-runtime-control-plane/index.ts"},
                     {"path":"deploy/systemd/ai-product-factory-vps-wake.service"},
                     {"path":"requirements.txt"},
                     {"path":"supabase/migrations/unknown.sql"}):
            with self.subTest(args=args),self.assertRaises(m.Blocked):
                self.check(**args)

    def test_enrollment_requires_exact_repository_project_and_unique_rows(self):
        import json
        import tempfile
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"receipts.json"
            root={"version":1,"repository":m.REPO,"project_ref":m.CONTROL_PLANE_PROJECT,
                  "applied":[self.row()]}
            def read(value):
                path.write_text(json.dumps(value))
                with patch.object(m,"MIGRATION_RECEIPTS",path), \
                     patch.object(m,"trusted",return_value=SimpleNamespace(st_size=path.stat().st_size)) as trust:
                    result=m.applied_migration_receipts()
                    trust.assert_called_once_with(path,private=True)
                    return result
            self.assertEqual(read(root),{self.PATH:self.row()})
            for wrong in ({**root,"project_ref":"other"},{**root,"repository":"other/repo"},
                          {**root,"applied":[self.row(),self.row()]},
                          {**root,"applied":[self.row(git_blob="invalid")]},
                          {**root,"applied":[self.row(path="../unsafe.sql")]}):
                with self.subTest(wrong=wrong),self.assertRaises(m.Blocked):
                    read(wrong)


class EnrollmentSourceEvidenceTests(unittest.TestCase):
    def test_inert_receipts_correspond_to_versioned_sql_bytes(self):
        import json
        root=Path(__file__).resolve().parents[1]
        doc=json.loads((root/"docs/worker-rollout-applied-migrations-20261130.json").read_text())
        self.assertEqual((doc["repository"],doc["project_ref"]),(m.REPO,m.CONTROL_PLANE_PROJECT))
        self.assertEqual(len(doc["applied"]),3)
        for row in doc["applied"]:
            source=(root/row["path"]).read_bytes()
            self.assertEqual(hashlib.sha256(source).hexdigest(),row["source_sha256"])
            self.assertEqual(hashlib.sha1(b"blob "+str(len(source)).encode()+b"\0"+source,
                                          usedforsecurity=False).hexdigest(),row["git_blob"])
