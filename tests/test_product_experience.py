import copy
import unittest

from ai_product_factory.definition_of_done import compile_definition_of_done
from ai_product_factory.product_experience import (
    CHECKS, CRITERIA, KEY, VIEWPORTS, compile_experience_contract,
    experience_applicability, experience_from_team_plan, is_ui_scope, validate_objective_browser_report,
)


class ProductExperienceTests(unittest.TestCase):
    def plan(self):
        return {"tasks": [
            {"task_key":"interface","title":"Workspace","preferred_agent_role":"development",
             "scope_keys":["app/components/Workspace.tsx"],"required_capabilities":["implementation"],
             "depends_on":[],"acceptance_criteria":["Keep existing behavior"]},
            {"task_key":"worker","title":"Queue","preferred_agent_role":"development",
             "scope_keys":["src/worker.py"],"required_capabilities":["implementation"],
             "depends_on":["interface"],"acceptance_criteria":["Preserve lease"]},
        ]}

    def test_scope_and_existing_behavior_preserved(self):
        plan=self.plan()
        before=copy.deepcopy(plan)
        contract=compile_experience_contract(plan)
        self.assertTrue(contract["required"])
        self.assertEqual(contract["tasks"],[{"task_key":"interface","scope_keys":["app/components/Workspace.tsx"]}])
        self.assertEqual(plan["tasks"][0]["acceptance_criteria"],["Keep existing behavior",*CRITERIA])
        self.assertEqual(plan["tasks"][1],before["tasks"][1])
        for k in ("scope_keys","depends_on","required_capabilities","preferred_agent_role"):
            self.assertEqual(plan["tasks"][0][k],before["tasks"][0][k])
        self.assertEqual(compile_experience_contract(plan),contract)
        self.assertTrue(experience_applicability({"engineering_plan":plan},("app/components/Workspace.tsx",)).required)
        self.assertIn("experience_browser",{c.key for c in compile_definition_of_done(engineering_plan=plan).checks})

    def test_backend_and_historical_plan_do_not_gain_visual_gate(self):
        plan={"tasks":[self.plan()["tasks"][1]]}
        self.assertFalse(compile_experience_contract(plan)["required"])
        self.assertFalse(experience_applicability({"engineering_plan":plan},("src/worker.py",)).required)
        self.assertNotIn("experience_browser",{c.key for c in compile_definition_of_done(engineering_plan=plan).checks})
        self.assertFalse(experience_applicability({},("app/components/Workspace.tsx",)).required)
        self.assertFalse(is_ui_scope("tests/example.test.tsx"))
        self.assertFalse(is_ui_scope("docs/reference.html"))
        self.assertFalse(is_ui_scope("apps/console/app/api/health/route.ts"))
        self.assertTrue(is_ui_scope("apps/console/app/page.tsx"))

    def test_model_cannot_supply_approval_or_bypass_scope(self):
        plan=self.plan()
        plan[KEY]={"required":False,"visual_review":"approved"}
        contract=compile_experience_contract(plan)
        self.assertTrue(contract["required"])
        self.assertEqual(contract["visual_review"],"independent_required_not_proven")
        plan[KEY]["required"]=False
        with self.assertRaisesRegex(ValueError,"malformed"):
            experience_applicability({"engineering_plan":plan},("app/components/Workspace.tsx",))
        plan={"tasks":[self.plan()["tasks"][1]]}
        compile_experience_contract(plan)
        with self.assertRaisesRegex(ValueError,"escaped"):
            experience_applicability({"engineering_plan":plan},("app/components/Workspace.tsx",))

    def test_execution_team_plan_cannot_be_replaced_by_mutable_manifest(self):
        plan=self.plan()
        contract=compile_experience_contract(plan)
        assignments=[{"task_key":t["task_key"],"scope_keys":t["scope_keys"],
                      "source_preferred_agent_role":t["preferred_agent_role"],
                      "source_required_capabilities":t["required_capabilities"]}
                     for t in plan["tasks"]]
        team={"task_assignments":assignments,KEY:contract}
        self.assertTrue(experience_from_team_plan(team,("app/components/Workspace.tsx",)).required)
        assignments[0]["scope_keys"]=["src/worker.py"]
        with self.assertRaisesRegex(ValueError,"does not match"):
            experience_from_team_plan(team,("app/components/Workspace.tsx",))
        self.assertFalse(experience_from_team_plan({"task_assignments":[]},()).required)

    def report(self):
        return {"version":1,"source":"factory_trusted_chromium",
                "visual_review":"not_performed","surfaces":[
                    {"viewport":list(v),"screenshot_sha256":str(i+1)*64,
                     "checks":{key:True for key in CHECKS}} for i,v in enumerate(VIEWPORTS)]}

    def test_objective_evidence_is_not_visual_approval(self):
        report=self.report()
        self.assertEqual(validate_objective_browser_report(report),
                         (True,"objective_browser_checks_passed_visual_review_pending"))
        for mutate in (
            lambda r:r["surfaces"].pop(),
            lambda r:r["surfaces"][0]["checks"].update({"responsive_layout":False}),
            lambda r:r["surfaces"][0]["checks"].update({"named_controls":1}),
            lambda r:r["surfaces"][1].update({"screenshot_sha256":r["surfaces"][0]["screenshot_sha256"]}),
            lambda r:r.update({"visual_review":"approved"}),
            lambda r:r.update({"source":"builder"}),
            lambda r:r["surfaces"][0].update({"screenshot_sha256":"not-a-hash"}),
            lambda r:r["surfaces"][1].update({"viewport":[1280,900]}),
        ):
            report=self.report()
            mutate(report)
            self.assertFalse(validate_objective_browser_report(report)[0])
        self.assertFalse(validate_objective_browser_report(None)[0])


if __name__=="__main__":
    unittest.main()
