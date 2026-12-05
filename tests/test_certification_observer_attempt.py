import unittest

from ai_product_factory.product_readiness_certification import (
    CertificationEvidenceError, require_first_observer_attempt,
)


class ObserverAttemptTests(unittest.TestCase):
    def test_supported_first_attempt_and_non_observer_contexts(self):
        for env in ({}, {"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"push"},
                    {"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_run",
                     "GITHUB_RUN_ATTEMPT":"1"}):
            require_first_observer_attempt(env)

    def test_retry_and_missing_attempt_fail_before_collection(self):
        for attempt in (None,"2","3","0","01","invalid"):
            env={"GITHUB_ACTIONS":"true","GITHUB_EVENT_NAME":"workflow_run"}
            if attempt is not None:
                env["GITHUB_RUN_ATTEMPT"]=attempt
            with self.subTest(attempt=attempt),self.assertRaisesRegex(
                    CertificationEvidenceError,"certification_observer_retry_requires_new_source_event"):
                require_first_observer_attempt(env)


if __name__ == "__main__":
    unittest.main()
