import pathlib
import unittest

ROOT=pathlib.Path(__file__).resolve().parents[1]


class PreviewBrowserScriptContractTests(unittest.TestCase):
    def test_script_uses_exact_runtime_preview_url(self):
        text=(ROOT/"scripts/verify_preview.mjs").read_text()
        self.assertIn("process.env.FACTORY_PREVIEW_URL",text)
        self.assertIn("page.goto(previewUrl",text)
        self.assertIn("containsExpectedText(normalizeVisibleText(appMain), expectedText)",text)
        self.assertIn("preview_application_identity_unverified",text)
        self.assertIn("preview_application_marker_required",text)
        self.assertIn("preview_application_origin_mismatch",text)
        self.assertIn("normalizeVisibleText(appMain)",text)
        self.assertIn('emit("success"',text)
        self.assertIn('emit("failure"',text)

    def test_console_title_and_route_heading_are_independent_evidence(self):
        script=(ROOT/"scripts/verify_preview.mjs").read_text()
        helper=(ROOT/"scripts/preview_application_identity.cjs").read_text()
        trusted=(ROOT/".github/workflows/console-browser-evidence.yml").read_text()
        self.assertIn("requirePreviewTitleAndHeading",script)
        self.assertIn("FACTORY_PREVIEW_EXPECTED_TITLE",script)
        self.assertIn('FACTORY_PREVIEW_EXPECTED_TITLE: ${{ steps.target.outputs.expected_title }}',trusted)
        self.assertIn('default: "AI Product Factory"',trusted)
        self.assertIn("requireTrustedBrowserTarget",trusted)
        parent=(ROOT/".github/workflows/cross-repo-preview-browser-evidence.yml").read_text()
        self.assertIn("require_exact_project_title(rows,repository,expected_text)",parent)
        self.assertIn("expected_title:process.env.EXPECTED_TITLE",parent)
        self.assertIn("project title policy changed during browser verification",parent)
        self.assertIn('"expected_title":expected_title or None',parent)
        self.assertIn("preview_application_title_unverified",helper)
        self.assertIn("preview_application_heading_unverified",helper)
        self.assertNotIn(
            'containsExpectedText(normalizeVisibleText(observed.title || ""), expectedText)',
            script,
        )

    def test_scheduled_preview_job_self_hosts_playwright_only_when_needed(self):
        text=(ROOT/".github/workflows/autonomous-runner.yml").read_text()
        preview=text.split("\n  preview:",1)[1].split("\n  alerts:",1)[0]
        self.assertIn("inputs.run_preview == true",preview)
        self.assertIn("github.event_name == 'schedule'",preview)
        self.assertIn("--mode preview-probe",preview)
        self.assertIn("steps.preview_probe.outputs.browser == 'true'",preview)
        self.assertIn("checks: read",preview)
        self.assertIn("playwright@1.63.0",preview)
        self.assertIn("PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD",preview)
        self.assertIn("FACTORY_BROWSER_EXECUTABLE_PATH: /usr/bin/google-chrome",preview)
        self.assertNotIn("playwright install --with-deps",preview)
        self.assertIn('FACTORY_BROWSER_EVIDENCE_ENABLED: "true"',preview)
        self.assertIn("scripts/verify_preview.mjs",preview)
        self.assertNotIn("contents: write",preview)
        self.assertNotIn("pull-requests: write",preview)
        self.assertIn("core.getIDToken()",preview)
        self.assertIn("FACTORY_VERCEL_TRUSTED_OIDC_TOKEN:",preview)

    def test_exact_preview_push_is_scoped_to_console_changes(self):
        text=(ROOT/".github/workflows/exact-preview-browser-evidence.yml").read_text()
        push=text.split("  push:",1)[1].split("  workflow_dispatch:",1)[0]
        self.assertIn('paths:',push)
        self.assertIn('- "apps/console/**"',push)

    def test_vercel_preview_ignore_command_matches_console_only_policy(self):
        import json
        config=json.loads((ROOT/"apps/console/vercel.json").read_text())
        script=(ROOT/"apps/console/vercel-ignore-build.sh").read_text()
        self.assertEqual(config["ignoreCommand"],"sh ./vercel-ignore-build.sh")
        self.assertIn('VERCEL_GIT_PREVIOUS_SHA',script)
        self.assertIn('exit 1',script.split('preview/pr-*)',1)[1].split('\n  preview/*)',1)[0])
        self.assertIn('preview/pr-*',script)
        self.assertIn('preview/*) exit 0',script)
        self.assertIn('git diff --quiet HEAD^ HEAD -- . ../../config/factory.release-policy.v1.json',script)
        self.assertNotIn('preview/*) exit 1',script)
        self.assertIn('../../config/factory.release-policy.v1.json',script)

    def test_trusted_browser_verifier_is_manual_only_and_requires_url(self):
        workflow=(ROOT/".github/workflows/console-browser-evidence.yml").read_text()

        self.assertIn("workflow_dispatch:",workflow)
        self.assertNotIn("\n  push:",workflow)
        self.assertIn("preview_url:",workflow)
        self.assertIn("required: true",workflow)
        self.assertNotIn(".github/preview-target.json",workflow)
        self.assertNotIn("candidate_sha",workflow)


    def test_browser_captures_http_failures_without_ignoring_errors(self):
        script=(ROOT/"scripts/verify_preview.mjs").read_text()
        self.assertIn('page.on("response"',script)
        self.assertIn('response.status() >= 400',script)
        self.assertIn('failedResources.length < 12',script)
        self.assertIn('url.origin !== previewOrigin',script)
        self.assertIn('url.pathname.slice(0, 160)',script)
        self.assertIn('const resourceDetails = failedResources.map',script)
        self.assertIn('if (errors.length || failedResources.length)',script)
        self.assertIn('ignoredTelemetryPings.add(response.url())',script)
        self.assertIn('isCorrelatedVercelPingConsoleError',script)
        self.assertIn('observed.bodySample = null',script)
        self.assertIn('"console_clean"',script)

    def test_console_registers_application_icon_to_avoid_missing_favicon(self):
        icon=ROOT/"apps/console/app/icon.svg"
        self.assertTrue(icon.is_file())
        content=icon.read_text()
        self.assertIn("<svg",content)
        self.assertIn('viewBox="0 0 64 64"',content)

    def test_trusted_browser_verifier_uses_preinstalled_system_chrome(self):
        workflow=(ROOT/".github/workflows/console-browser-evidence.yml").read_text()
        script=(ROOT/"scripts/verify_preview.mjs").read_text()

        self.assertIn('PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD: "1"',workflow)
        self.assertIn('FACTORY_BROWSER_EXECUTABLE_PATH: /usr/bin/google-chrome',workflow)
        self.assertIn('test -x /usr/bin/google-chrome',workflow)
        self.assertNotIn('playwright install --with-deps',workflow)
        self.assertIn('process.env.FACTORY_BROWSER_EXECUTABLE_PATH',script)
        self.assertIn('executablePath: browserExecutablePath',script)

    def test_trusted_sources_claims_are_bounded_and_token_never_logged(self):
        text=(ROOT/".github/workflows/console-browser-evidence.yml").read_text()
        self.assertIn('core.getIDToken()',text)
        self.assertIn('core.setSecret(token)',text)
        self.assertIn('core.info("Trusted Sources public claim identity: "',text)
        self.assertIn('["iss","aud","sub","repository","ref","workflow_ref"]',text)
        self.assertNotIn('core.info(token)',text)
        self.assertNotIn('console.log(token)',text)

    def test_browser_gate_stays_fail_closed_when_system_chrome_is_missing(self):
        workflow=(ROOT/".github/workflows/console-browser-evidence.yml").read_text()
        autonomous=(ROOT/".github/workflows/autonomous-runner.yml").read_text()

        self.assertIn('test -x /usr/bin/google-chrome',workflow)
        self.assertIn('test -x "$FACTORY_BROWSER_EXECUTABLE_PATH"',autonomous)
        self.assertNotIn('|| true',workflow.split('test -x /usr/bin/google-chrome',1)[1].splitlines()[0])


if __name__=="__main__":unittest.main()
