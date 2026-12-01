import copy
import unittest

from ai_product_factory.stale_released_plan_recovery import SCHEMA, EVENT, verify_checkpoint


def uid(n):
    return f"00000000-0000-4000-8000-{n:012d}"


SHA="a"*40
OLD="b"*40
PROJECT=uid(1)
JOURNEY=uid(2)
REQUEST=uid(3)
SOURCE=uid(4)
SET=uid(5)
TEAM=uid(6)
FAILED=uid(7)
RELEASED=uid(8)
PRIOR=uid(9)
RUN=uid(10)
TASK=uid(11)
PLAN={"tasks":[{"task_key":"old","title":"Old task","description":"Previously delivered",
                "scope_keys":["app/server.js"],"acceptance_criteria":["Old flow works"]}]}
DISC={"problem":"Complete product","_evidence":{"provider_ref":"free"}}
SPEC={"scope":"Generate content","_evidence":{"provider_ref":"free"}}
BIND={"project_id":PROJECT,"journey_id":JOURNEY,"request_id":REQUEST,"source_commit":SHA}
SNAP={"text":"Continue existing product","digest":"c"*64}


def stage(output):
    return {"status":"completed","output":output}


def fixture():
    proof={"schema":SCHEMA,"prior_kind":"greenfield","project_id":PROJECT,"journey_id":JOURNEY,
           "request_id":REQUEST,"generation":1,"source_commit":SHA,"source_run_id":SOURCE,
           "stale_change_set_id":SET,"stale_team_plan_id":TEAM,"stale_work_run_id":FAILED,
           "released_journey_id":RELEASED,"released_plan_run_id":PRIOR,"discovery":DISC,"specification":SPEC}
    md={"stages":["planning"],"execution_generation":1,"journey_request":SNAP,"resume_checkpoint":proof}
    source={"id":SOURCE,"task_id":TASK,"journey_id":JOURNEY,"status":"completed","execution_route":"direct",
            "source_commit":SHA,"metadata":{"stages":["discovery","specification","planning"],
                "execution_generation":1,"journey_request":SNAP,"journey_binding_v2":BIND,
                "stage_evidence":{"discovery":stage(DISC),"specification":stage(SPEC),"planning":stage(PLAN)}}}
    old={"id":PRIOR,"journey_id":RELEASED,"status":"completed","source_commit":OLD,
         "metadata":{"stage_evidence":{"planning":stage(PLAN)}}}
    rows={SOURCE:source,PRIOR:old,RELEASED:{"id":RELEASED,"project_id":PROJECT,
          "state":"released_observed","production_release_sha":SHA,"source_commit":OLD},
          SET:{"id":SET,"project_id":PROJECT,"journey_id":JOURNEY,"root_task_id":TASK,
               "team_plan_id":TEAM,"status":"superseded","source_commit":SHA,"candidate_commit":SHA,
               "release_run_id":None,"lease_owner":None,"lease_expires_at":None},
          TEAM:{"id":TEAM,"project_id":PROJECT,"source_run_id":SOURCE,"status":"superseded"},
          FAILED:{"id":FAILED,"journey_id":JOURNEY,"status":"superseded","source_commit":SHA,
                  "candidate_commit":None,"lease_owner":None,"lease_expires_at":None,
                  "metadata":{"change_set_id":SET}}}
    ev={"project_id":PROJECT,"task_id":TASK,"run_id":RUN,"event_type":EVENT,
        "payload":{**proof,"discovery_replayed":False,"specification_replayed":False,
                   "release_authorized":False,"model_calls_in_recovery":0,
                   "authorization_channel":"owner_chat","authorization_at":"2026-12-01T13:00:00Z"}}
    original={"journey_binding_v2":BIND,"journey_request":SNAP,"manifest":{"engineering_plan":PLAN}}
    args={"run_id":RUN,"task_id":TASK,"project_id":PROJECT,"epoch":1,"original":original,
          "claimed":{"id":RUN,"task_id":TASK,"journey_id":JOURNEY,"status":"running"},
          "metadata":md,"proof":proof}
    # Separate source and checkpoint objects so mutations do not mutate evidence.
    return copy.deepcopy(args),copy.deepcopy(rows),copy.deepcopy(ev)


def run(args,rows,event):
    def get(url):
        if url.startswith("factory_audit_events?"):
            return [event] if event else []
        key=url.split("&id=eq.")[1].split("&")[0]
        return [rows[key]] if key in rows else []
    return verify_checkpoint(get=get,**args)


class StaleReleasedPlanTests(unittest.TestCase):
    def test_verified_checkpoint_preserves_only_completed_stages(self):
        args,rows,ev=fixture()
        out=run(args,rows,ev)
        self.assertEqual(out["_verified_resume_prior_stages"],{"discovery":DISC,"specification":SPEC})
        self.assertEqual(out["_verified_resume_origin"]["superseded_plan_titles"],["Old task"])
        self.assertEqual(out["journey_request"],SNAP)
        self.assertNotIn("_verified_resume_origin",args["original"])

    def test_rejects_changed_binding_checkpoint_prior_release_candidate_or_audit(self):
        for case in ("binding","discovery","release","not_superseded","candidate","old_recipe",
                     "team","active_run","no_audit","wrong_authorization","epoch","manifest"):
            args,rows,ev=fixture()
            if case=="binding": args["original"]["journey_binding_v2"]["request_id"]=uid(99)
            elif case=="discovery": args["proof"]["discovery"]["problem"]="altered"
            elif case=="release": rows[RELEASED]["production_release_sha"]=OLD
            elif case=="not_superseded": rows[SET]["status"]="blocked"
            elif case=="candidate": rows[SET]["candidate_commit"]=OLD
            elif case=="old_recipe": rows[PRIOR]["metadata"]["stage_evidence"]["planning"]["output"]["tasks"][0]["description"]="different"
            elif case=="team": rows[TEAM]["status"]="ready"
            elif case=="active_run": rows[FAILED]["lease_owner"]="other"
            elif case=="no_audit": ev=None
            elif case=="wrong_authorization": ev["payload"]["authorization_channel"]="unknown"
            elif case=="epoch": args["epoch"]=2
            elif case=="manifest": args["original"]["manifest"]["engineering_plan"]={"tasks":[]}
            with self.subTest(case=case), self.assertRaises(PermissionError):
                run(args,rows,ev)
