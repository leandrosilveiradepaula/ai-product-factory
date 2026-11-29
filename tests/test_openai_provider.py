import json
import unittest

from ai_product_factory.model_executor import ModelRequest, ModelRole
from ai_product_factory.models import Complexity
from ai_product_factory.openai_provider import OpenAIModelPolicy, OpenAIResponsesProvider, OpenAICreditBalanceRejected


class FakeTransport:
    def __init__(self):
        self.calls = []

    def __call__(self, method, url, headers, body):
        payload = json.loads(body.decode("utf-8"))
        self.calls.append((method, url, headers, payload))
        return 200, {
            "id": "resp_test",
            "output": [{"content": [{"type": "output_text", "text": "result"}]}],
            "usage": {"input_tokens": 10, "output_tokens": 5, "total_tokens": 15},
        }


class OpenAIResponsesProviderTests(unittest.TestCase):
    def setUp(self):
        self.transport = FakeTransport()
        self.provider = OpenAIResponsesProvider(
            api_key="placeholder-key",
            transport=self.transport,
        )
        self.request = ModelRequest(task_id="t1", objective="Implement", context="ctx")

    def test_complexity_selects_expected_models(self):
        expected = {
            Complexity.LOW: "gpt-5.6-luna",
            Complexity.MEDIUM: "gpt-5.6-terra",
            Complexity.HIGH: "gpt-5.6-terra",
            Complexity.VERY_HIGH: "gpt-5.6-sol",
        }
        for complexity, model in expected.items():
            with self.subTest(complexity=complexity):
                self.provider.execute_for_complexity(self.request, complexity)
                self.assertEqual(self.transport.calls[-1][3]["model"], model)

    def test_request_is_non_persistent_and_bounded(self):
        result = self.provider.execute_for_complexity(
            self.request,
            Complexity.MEDIUM,
            reasoning_effort="low",
        )
        payload = self.transport.calls[-1][3]
        self.assertFalse(payload["store"])
        self.assertEqual(payload["reasoning"]["effort"], "low")
        self.assertEqual(payload["max_output_tokens"], 12000)
        self.assertEqual(result.role, ModelRole.PRIMARY)
        self.assertEqual(result.output, "result")
        self.assertEqual(result.usage["total_tokens"], 15.0)


    def test_structured_output_schema_is_sent_via_responses_text_format(self):
        schema={
            "type":"object",
            "properties":{"value":{"type":"string"}},
            "required":["value"],
            "additionalProperties":False,
        }
        request=ModelRequest(task_id="t1",objective="Implement",context="ctx",output_schema=schema)
        self.provider.execute(request)
        payload=self.transport.calls[-1][3]
        self.assertEqual(payload["text"]["format"]["type"],"json_schema")
        self.assertEqual(payload["text"]["format"]["name"],"factory_structured_output")
        self.assertEqual(payload["text"]["format"]["schema"],schema)
        self.assertTrue(payload["text"]["format"]["strict"])

    def test_incomplete_output_is_flagged_and_usage_remains_priceable(self):
        captured=[]
        def transport(method,url,headers,body):
            captured.append(json.loads(body))
            return 200, {"id":"resp_incomplete","status":"incomplete",
                "incomplete_details":{"reason":"max_output_tokens"},"output":[],
                "usage":{"input_tokens":10,"output_tokens":1200,"total_tokens":1210}}
        provider=OpenAIResponsesProvider(api_key="placeholder-key",transport=transport)
        result=provider.execute(ModelRequest(task_id="t",objective="x",context="y",max_output_tokens=1200))
        self.assertEqual(captured[0]["max_output_tokens"],1200)
        self.assertTrue(result.output_truncated)
        self.assertTrue(result.output_limit_reached)
        self.assertEqual(result.usage["output_tokens"],1200)
        self.assertEqual(result.output,"")

    def test_unstructured_request_does_not_send_text_format(self):
        self.provider.execute(self.request)
        payload=self.transport.calls[-1][3]
        self.assertNotIn("text",payload)

    def test_api_key_is_only_in_authorization_header(self):
        self.provider.execute(self.request)
        _, _, headers, payload = self.transport.calls[-1]
        self.assertEqual(headers["Authorization"], "Bearer placeholder-key")
        self.assertNotIn("placeholder-key", json.dumps(payload))


    def test_workload_identity_exchanges_github_oidc_and_uses_short_lived_token(self):
        calls = []

        def transport(method, url, headers, body):
            calls.append((method, url, headers, body))
            if method == "GET":
                self.assertIn("audience=api%3A%2F%2Fopenai-factory", url)
                return 200, {"value": "github-oidc-token"}
            if url == "https://auth.openai.com/oauth/token":
                payload = json.loads(body.decode("utf-8"))
                self.assertEqual(payload["subject_token"], "github-oidc-token")
                self.assertEqual(payload["identity_provider_id"], "idp_test")
                self.assertEqual(payload["service_account_id"], "svc_test")
                return 200, {"access_token": "short-lived-openai-token", "expires_in": 3600}
            self.assertEqual(headers["Authorization"], "Bearer short-lived-openai-token")
            return 200, {
                "id": "resp_wif",
                "output": [{"content": [{"type": "output_text", "text": "result"}]}],
                "usage": {"total_tokens": 3},
            }

        env = {
            "OPENAI_IDENTITY_PROVIDER_ID": "idp_test",
            "OPENAI_SERVICE_ACCOUNT_ID": "svc_test",
            "OPENAI_WIF_AUDIENCE": "api://openai-factory",
            "ACTIONS_ID_TOKEN_REQUEST_URL": "https://example.invalid/oidc?x=1",
            "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "github-request-token",
        }
        from unittest.mock import patch
        with patch.dict("os.environ", env, clear=True):
            provider = OpenAIResponsesProvider(api_key="", transport=transport)
            result = provider.execute(self.request)
            provider.execute(self.request)
        self.assertEqual(result.provider_ref, "resp_wif")
        self.assertEqual(sum(1 for method, url, _, _ in calls if method == "GET"), 1)
        self.assertEqual(sum(1 for _, url, _, _ in calls if url == "https://auth.openai.com/oauth/token"), 1)

    def test_workload_identity_exchange_error_surfaces_safe_details_without_tokens(self):
        from unittest.mock import patch
        calls = []

        def transport(method, url, headers, body):
            calls.append((method, url, headers, body))
            if method == "GET":
                return 200, {"value": "sensitive-github-oidc-token"}
            return 401, {
                "error": {
                    "type": "invalid_grant",
                    "code": "mapping_not_found",
                    "message": "No matching service account mapping",
                },
                "_request_id": "req_wif_123",
            }

        env = {
            "OPENAI_IDENTITY_PROVIDER_ID": "idp_test",
            "OPENAI_SERVICE_ACCOUNT_ID": "svc_acct_test",
            "OPENAI_WIF_AUDIENCE": "https://api.openai.com/v1",
            "ACTIONS_ID_TOKEN_REQUEST_URL": "https://example.invalid/oidc?x=1",
            "ACTIONS_ID_TOKEN_REQUEST_TOKEN": "sensitive-github-request-token",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = OpenAIResponsesProvider(api_key="", transport=transport)
            with self.assertRaises(RuntimeError) as ctx:
                provider.execute(self.request)

        message = str(ctx.exception)
        self.assertIn("HTTP 401", message)
        self.assertIn("invalid_grant", message)
        self.assertIn("mapping_not_found", message)
        self.assertIn("req_wif_123", message)
        self.assertNotIn("sensitive-github-oidc-token", message)
        self.assertNotIn("sensitive-github-request-token", message)

    def test_credit_denial_is_typed_only_without_response_or_usage(self):
        denied = {
            "error": {
                "type": "insufficient_quota",
                "code": "credit_balance_exhausted",
                "message": "You have no credits remaining",
            },
            "_request_id": "req_c83153187db74f209bf372a1f42d4f5b",
        }
        provider = OpenAIResponsesProvider(
            api_key="placeholder-key",
            transport=lambda *args: (429, denied),
        )
        with self.assertRaises(OpenAICreditBalanceRejected) as result:
            provider.execute(self.request)
        self.assertEqual(result.exception.http_status, 429)
        self.assertEqual(result.exception.request_id, denied["_request_id"])
        self.assertIn("credit_balance_exhausted", str(result.exception))

    def test_ambiguous_rejections_do_not_claim_nonbillable_result(self):
        original = {
            "error": {
                "type": "insufficient_quota",
                "code": "credit_balance_exhausted",
                "message": "You have no credits remaining",
            },
            "_request_id": "req_c83153187db74f209bf372a1f42d4f5b",
        }
        cases = [
            (429, {**original, "usage": {"input_tokens": 2}}),
            (429, {**original, "id": "resp_unverified"}),
            (429, {**original, "_request_id": None}),
            (429, {**original, "error": {**original["error"], "type": "rate_limit_error"}}),
            (429, {**original, "error": {**original["error"], "code": "rate_limit_exceeded"}}),
            (500, original),
        ]
        for status, payload in cases:
            with self.subTest(status=status, payload=payload):
                provider = OpenAIResponsesProvider(
                    api_key="placeholder-key",
                    transport=lambda *args, status=status, payload=payload: (status, payload),
                )
                with self.assertRaises(RuntimeError) as result:
                    provider.execute(self.request)
                self.assertNotIsInstance(result.exception, OpenAICreditBalanceRejected)

    def test_missing_auth_fails_fast(self):
        from unittest.mock import patch
        with patch.dict("os.environ", {}, clear=True):
            with self.assertRaises(ValueError):
                OpenAIResponsesProvider(api_key="", transport=self.transport)

    def test_partial_workload_identity_fails_closed_instead_of_falling_back_to_api_key(self):
        from unittest.mock import patch
        env = {
            "OPENAI_API_KEY": "long-lived-key",
            "OPENAI_IDENTITY_PROVIDER_ID": "idp_test",
        }
        with patch.dict("os.environ", env, clear=True):
            with self.assertRaises(ValueError):
                OpenAIResponsesProvider(transport=self.transport)

    def test_explicit_api_key_mode_does_not_attempt_wif(self):
        from unittest.mock import patch
        env = {
            "FACTORY_PRIMARY_AUTH_MODE": "api_key",
            "OPENAI_API_KEY": "explicit-api-key",
            "OPENAI_IDENTITY_PROVIDER_ID": "idp_test",
            "OPENAI_SERVICE_ACCOUNT_ID": "svc_test",
            "OPENAI_WIF_AUDIENCE": "aud",
        }
        with patch.dict("os.environ", env, clear=True):
            provider = OpenAIResponsesProvider(transport=self.transport)
            provider.execute(self.request)
        _, url, headers, _ = self.transport.calls[-1]
        self.assertEqual(url, "https://api.openai.com/v1/responses")
        self.assertEqual(headers["Authorization"], "Bearer explicit-api-key")

    def test_explicit_wif_mode_requires_complete_wif_even_with_api_key(self):
        from unittest.mock import patch
        env = {
            "FACTORY_PRIMARY_AUTH_MODE": "wif",
            "OPENAI_API_KEY": "should-not-fallback",
            "OPENAI_IDENTITY_PROVIDER_ID": "idp_test",
        }
        with patch.dict("os.environ", env, clear=True):
            with self.assertRaises(ValueError):
                OpenAIResponsesProvider(transport=self.transport)

    def test_missing_output_text_fails_closed(self):
        def bad_transport(method, url, headers, body):
            return 200, {"id": "resp_test", "output": []}
        p = OpenAIResponsesProvider(api_key="placeholder-key", transport=bad_transport)
        with self.assertRaises(RuntimeError):
            p.execute(self.request)

    def test_model_policy_can_be_overridden(self):
        policy = OpenAIModelPolicy(low="model-low")
        p = OpenAIResponsesProvider(
            api_key="placeholder-key",
            transport=self.transport,
            policy=policy,
        )
        p.execute_for_complexity(self.request, Complexity.LOW)
        self.assertEqual(self.transport.calls[-1][3]["model"], "model-low")


if __name__ == "__main__":
    unittest.main()
