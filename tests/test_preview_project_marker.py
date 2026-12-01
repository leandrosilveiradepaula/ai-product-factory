import unittest

from ai_product_factory.preview_project_marker import (
    ProjectMarkerBlocked, require_exact_project_marker, require_exact_project_title,
)

REPO = "owner/new-project"
ROW = {"repository": REPO, "is_active": True, "name": "Dark Channel Studio",
       "manifest": {"preview": {"required": True, "provider": "vercel", "mode": "github"}}}


class ProjectMarkerTests(unittest.TestCase):
    def test_real_project_name_is_the_expected_unchanged_marker(self):
        self.assertEqual(require_exact_project_marker([ROW],REPO,"Dark Channel Studio"),"Dark Channel Studio")

    def test_not_permitted_to_request_a_login_or_sss_page_marker(self):
        for fake in ("Sign in to Vercel", "Login", "Dark Channel", "", "Dark Channel Studio\nSign in"):
            with self.subTest(text=fake),self.assertRaises(ProjectMarkerBlocked):
                require_exact_project_marker([ROW],REPO,fake)

    def test_explicit_privileged_policy_marker_overrides_project_name(self):
        record={**ROW,"manifest":{"preview":{"required":True,"expected_text":"Authorized Studio"}}}
        self.assertEqual(require_exact_project_marker([record],REPO,"Authorized Studio"),"Authorized Studio")
        with self.assertRaises(ProjectMarkerBlocked):
            require_exact_project_marker([record],REPO,"Dark Channel Studio")

    def test_ambiguous_inactive_untrusted_missing_policy_fail_closed(self):
        invalid=[
            [],[ROW,ROW],[{**ROW,"repository":"attacker/other"}],
            [{**ROW,"is_active":False}], [{**ROW,"manifest":{}}],
            [{**ROW,"name":None}], [{**ROW,"manifest":{"preview":{"required":False}}}],
        ]
        for rows in invalid:
            with self.subTest(rows=rows),self.assertRaises(ProjectMarkerBlocked):
                require_exact_project_marker(rows,REPO,"Dark Channel Studio")

    def test_document_title_is_bound_to_the_same_project_not_caller_heading(self):
        self.assertEqual(require_exact_project_title([ROW],REPO,"Dark Channel Studio"),"Dark Channel Studio")
        row={**ROW,"manifest":{"preview":{"required":True,"expected_text":"Entrar","expected_title":"Studio Login"}}}
        self.assertEqual(require_exact_project_title([row],REPO,"Entrar"),"Studio Login")
        with self.assertRaises(ProjectMarkerBlocked):
            require_exact_project_title([row],REPO,"Studio Login")

    def test_missing_or_provider_title_is_not_application_identity(self):
        for invalid in (None,"","Sign in to Vercel","Authentication required","bad\nvalue","x"*121):
            row={**ROW,"manifest":{"preview":{"required":True,"expected_title":invalid}}}
            with self.subTest(invalid=invalid),self.assertRaises(ProjectMarkerBlocked):
                require_exact_project_title([row],REPO,"Dark Channel Studio")

    def test_console_title_cannot_be_overridden(self):
        repository="leandrosilveiradepaula/ai-product-factory"
        row={"repository":repository,"is_active":True,"name":"AI Product Factory",
             "manifest":{"preview":{"required":True,"expected_text":"Entrar na Factory"}}}
        self.assertEqual(require_exact_project_title([row],repository,"Entrar na Factory"),"AI Product Factory")
        row["manifest"]["preview"]["expected_title"]="Other Studio"
        with self.assertRaises(ProjectMarkerBlocked):
            require_exact_project_title([row],repository,"Entrar na Factory")
