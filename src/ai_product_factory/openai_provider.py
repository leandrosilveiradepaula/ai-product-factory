from __future__ import annotations

import base64
import json
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Callable
from urllib import error, parse, request

from .model_executor import ModelProvider, ModelRequest, ModelResult, ModelRole
from .models import Complexity


Transport = Callable[[str, str, dict[str, str], bytes | None], tuple[int, Any]]
AccessTokenProvider = Callable[[], str]


def _default_transport(
    method: str,
    url: str,
    headers: dict[str, str],
    body: bytes | None,
) -> tuple[int, Any]:
    req = request.Request(url, data=body, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=120) as response:
            raw = response.read().decode("utf-8")
            return response.status, json.loads(raw)
    except error.HTTPError as exc:
        raw = exc.read().decode("utf-8", errors="replace")
        try:
            data = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            data = {"error": {"message": raw[:500]}}
        request_id = exc.headers.get("x-request-id") if exc.headers else None
        if request_id:
            data["_request_id"] = request_id
        return exc.code, data


class OpenAICreditBalanceRejected(RuntimeError):
    """Typed refusal for a structured, pre-Response credit-balance denial."""

    def __init__(self, message: str, request_id: str) -> None:
        super().__init__(message)
        self.http_status = 429
        self.error_code = "credit_balance_exhausted"
        self.request_id = request_id


class GitHubActionsOpenAIWorkloadIdentity:
    """Exchanges a GitHub Actions OIDC assertion for a short-lived OpenAI API token."""

    token_endpoint = "https://auth.openai.com/oauth/token"

    def __init__(
        self,
        *,
        identity_provider_id: str,
        service_account_id: str,
        audience: str,
        transport: Transport | None = None,
    ) -> None:
        self.identity_provider_id = identity_provider_id
        self.service_account_id = service_account_id
        self.audience = audience
        self.transport = transport or _default_transport
        self._access_token = ""
        self._expires_at = 0.0

    @classmethod
    def from_env(cls, *, transport: Transport | None = None) -> "GitHubActionsOpenAIWorkloadIdentity":
        required = {
            "OPENAI_IDENTITY_PROVIDER_ID": os.getenv("OPENAI_IDENTITY_PROVIDER_ID", "").strip(),
            "OPENAI_SERVICE_ACCOUNT_ID": os.getenv("OPENAI_SERVICE_ACCOUNT_ID", "").strip(),
            "OPENAI_WIF_AUDIENCE": os.getenv("OPENAI_WIF_AUDIENCE", "").strip(),
        }
        missing = [name for name, value in required.items() if not value]
        if missing:
            raise ValueError("OpenAI API workload identity configuration is incomplete: " + ", ".join(missing))
        return cls(
            identity_provider_id=required["OPENAI_IDENTITY_PROVIDER_ID"],
            service_account_id=required["OPENAI_SERVICE_ACCOUNT_ID"],
            audience=required["OPENAI_WIF_AUDIENCE"],
            transport=transport,
        )

    def get_access_token(self) -> str:
        if self._access_token and time.time() < self._expires_at - 60:
            return self._access_token

        request_url = os.getenv("ACTIONS_ID_TOKEN_REQUEST_URL", "").strip()
        request_token = os.getenv("ACTIONS_ID_TOKEN_REQUEST_TOKEN", "").strip()
        if not request_url or not request_token:
            raise RuntimeError(
                "GitHub Actions OIDC environment is unavailable; id-token: write is required for OpenAI API WIF"
            )

        parts = parse.urlsplit(request_url)
        query = dict(parse.parse_qsl(parts.query, keep_blank_values=True))
        query["audience"] = self.audience
        oidc_url = parse.urlunsplit(
            (parts.scheme, parts.netloc, parts.path, parse.urlencode(query), parts.fragment)
        )
        status, oidc = self.transport(
            "GET",
            oidc_url,
            {"Authorization": f"bearer {request_token}"},
            None,
        )
        if status < 200 or status >= 300 or not isinstance(oidc, dict) or not oidc.get("value"):
            raise RuntimeError(f"GitHub OIDC token request failed: HTTP {status}")

        payload = {
            "grant_type": "urn:ietf:params:oauth:grant-type:token-exchange",
            "subject_token_type": "urn:ietf:params:oauth:token-type:jwt",
            "subject_token": oidc["value"],
            "identity_provider_id": self.identity_provider_id,
            "service_account_id": self.service_account_id,
        }
        status, exchanged = self.transport(
            "POST",
            self.token_endpoint,
            {"Content-Type": "application/json"},
            json.dumps(payload).encode("utf-8"),
        )
        if status < 200 or status >= 300 or not isinstance(exchanged, dict):
            details = [f"HTTP {status}"]
            if isinstance(exchanged, dict):
                error_data = exchanged.get("error")
                if isinstance(error_data, dict):
                    for key in ("type", "code", "message"):
                        value = error_data.get(key)
                        if isinstance(value, str) and value:
                            details.append(f"{key}={value}")
                elif isinstance(error_data, str) and error_data:
                    details.append(f"error={error_data}")
                request_id = exchanged.get("_request_id")
                if isinstance(request_id, str) and request_id:
                    details.append(f"request_id={request_id}")
            raise RuntimeError("OpenAI workload identity token exchange failed: " + "; ".join(details))

        access_token = exchanged.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise RuntimeError("OpenAI workload identity token exchange returned no access token")

        expires_at = exchanged.get("expires_at")
        if isinstance(expires_at, (int, float)):
            self._expires_at = float(expires_at)
        else:
            self._expires_at = time.time() + float(exchanged.get("expires_in") or 300)
        self._access_token = access_token
        return access_token


@dataclass(frozen=True)
class OpenAIModelPolicy:
    low: str = "gpt-5.6-luna"
    medium: str = "gpt-5.6-terra"
    high: str = "gpt-5.6-terra"
    very_high: str = "gpt-5.6-sol"
    default_reasoning_effort: str = "medium"
    max_output_tokens: int = 12000

    def model_for(self, complexity: Complexity) -> str:
        return {
            Complexity.LOW: self.low,
            Complexity.MEDIUM: self.medium,
            Complexity.HIGH: self.high,
            Complexity.VERY_HIGH: self.very_high,
        }[complexity]


class OpenAIResponsesProvider(ModelProvider):
    """OpenAI Responses API provider supporting API key or GitHub Actions WIF."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        access_token_provider: AccessTokenProvider | None = None,
        policy: OpenAIModelPolicy | None = None,
        transport: Transport | None = None,
        api_url: str = "https://api.openai.com/v1/responses",
        visual_review_enabled: bool = False,
    ) -> None:
        self.transport = transport or _default_transport
        key = api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
        wif_values = {
            "OPENAI_IDENTITY_PROVIDER_ID": os.getenv("OPENAI_IDENTITY_PROVIDER_ID", "").strip(),
            "OPENAI_SERVICE_ACCOUNT_ID": os.getenv("OPENAI_SERVICE_ACCOUNT_ID", "").strip(),
            "OPENAI_WIF_AUDIENCE": os.getenv("OPENAI_WIF_AUDIENCE", "").strip(),
        }
        mode = os.getenv("FACTORY_PRIMARY_AUTH_MODE", "auto").strip().lower() or "auto"
        if mode not in {"auto", "api_key", "wif"}:
            raise ValueError(f"invalid FACTORY_PRIMARY_AUTH_MODE: {mode}")
        if access_token_provider is not None:
            self._access_token_provider = access_token_provider
        elif mode == "api_key":
            if not key:
                raise ValueError("OPENAI_API_KEY is required by FACTORY_PRIMARY_AUTH_MODE=api_key")
            self._access_token_provider = lambda: key
        elif mode == "wif":
            missing = [name for name, value in wif_values.items() if not value]
            if missing:
                raise ValueError("OpenAI API workload identity configuration is incomplete: " + ", ".join(missing))
            wif = GitHubActionsOpenAIWorkloadIdentity.from_env(transport=self.transport)
            self._access_token_provider = wif.get_access_token
        elif any(wif_values.values()):
            missing = [name for name, value in wif_values.items() if not value]
            if missing:
                raise ValueError("OpenAI API workload identity configuration is incomplete: " + ", ".join(missing))
            wif = GitHubActionsOpenAIWorkloadIdentity.from_env(transport=self.transport)
            self._access_token_provider = wif.get_access_token
        elif key:
            self._access_token_provider = lambda: key
        else:
            raise ValueError("OPENAI_API_KEY or OpenAI API workload identity configuration is required")
        self.policy = policy or OpenAIModelPolicy()
        self.api_url = api_url
        self.visual_review_enabled = visual_review_enabled

    def execute_for_complexity(
        self,
        request_data: ModelRequest,
        complexity: Complexity,
        *,
        reasoning_effort: str | None = None,
    ) -> ModelResult:
        model = self.policy.model_for(complexity)
        effort = reasoning_effort or self.policy.default_reasoning_effort
        prompt = self._render_prompt(request_data)

        output_cap = min(self.policy.max_output_tokens, request_data.max_output_tokens or self.policy.max_output_tokens)
        payload = {
            "model": model,
            "input": prompt,
            "reasoning": {"effort": effort},
            "max_output_tokens": output_cap,
            "store": False,
        }
        if request_data.visual_images:
            from .visual_image_input import MAX_VISUAL_PROMPT_BYTES, MAX_VISUAL_OUTPUT_TOKENS
            if (self.visual_review_enabled is not True
                    or self.api_url != "https://api.openai.com/v1/responses"
                    or model != "gpt-5.6-terra" or request_data.output_schema is None
                    or len(prompt.encode()) > MAX_VISUAL_PROMPT_BYTES
                    or output_cap > MAX_VISUAL_OUTPUT_TOKENS):
                raise PermissionError("visual review provider is not explicitly enabled and priced")
            # Actual byte-backed input, not a URL supplied by a user or candidate.
            # High detail has a documented 2,500 patch cap and 1.2 multiplier.
            payload["input"] = [{"role": "user", "content": [
                {"type": "input_text", "text": prompt},
                *[{"type": "input_image", "detail": "high", "image_url":
                    "data:" + image.media_type + ";base64," + base64.b64encode(image.data).decode("ascii")}
                  for image in request_data.visual_images],
            ]}]
            payload["reasoning"] = {"effort": "medium"}
        if request_data.output_schema is not None:
            payload["text"] = {
                "format": {
                    "type": "json_schema",
                    "name": "factory_structured_output",
                    "schema": request_data.output_schema,
                    "strict": True,
                }
            }
        status, data = self.transport(
            "POST",
            self.api_url,
            {
                "Authorization": f"Bearer {self._access_token_provider()}",
                "Content-Type": "application/json",
            },
            json.dumps(payload).encode("utf-8"),
        )
        if status < 200 or status >= 300:
            error_data = data.get("error") if isinstance(data, dict) else None
            if not isinstance(error_data, dict):
                error_data = {}
            error_type = error_data.get("type")
            error_code = error_data.get("code")
            message = error_data.get("message")
            request_id = data.get("_request_id") if isinstance(data, dict) else None
            details = [
                f"HTTP {status}",
                f"type={error_type}" if error_type else None,
                f"code={error_code}" if error_code else None,
                f"message={message}" if message else None,
                f"request_id={request_id}" if request_id else None,
            ]
            # Image errors can echo input data. Do not include the provider message.
            safe_message = ("OpenAI visual review request failed: HTTP " + str(status)
                            if request_data.visual_images else "OpenAI request failed: " + "; ".join(x for x in details if x))
            if (
                status == 429
                and error_type == "insufficient_quota"
                and error_code == "credit_balance_exhausted"
                and isinstance(request_id, str)
                and re.fullmatch(r"req_[A-Za-z0-9_-]{12,128}", request_id)
                and isinstance(data, dict)
                and not any(key in data for key in ("id", "usage", "output", "output_text"))
            ):
                raise OpenAICreditBalanceRejected(safe_message, request_id)
            raise RuntimeError(safe_message)

        response_status = data.get("status")
        incomplete = response_status is not None and response_status != "completed"
        # Incomplete responses may carry genuine billable usage with no
        # output text. Return flags so the meter prices that usage before
        # the implementation producer rejects the incomplete artifact.
        try:
            output_text = self._extract_output_text(data)
        except RuntimeError:
            if not incomplete:
                raise
            output_text = ""
        usage_raw = data.get("usage") or {}
        usage = {
            key: float(value)
            for key, value in usage_raw.items()
            if isinstance(value, (int, float))
        }
        details = usage_raw.get("input_tokens_details") if isinstance(usage_raw, dict) else None
        if isinstance(details, dict):
            cached = details.get("cached_tokens")
            if isinstance(cached, (int, float)):
                usage["cached_input_tokens"] = float(cached)
        return ModelResult(
            role=ModelRole.PRIMARY,
            output=output_text,
            provider_ref=data.get("id"),
            usage=usage,
            model=model,
            output_limit_reached=(usage.get("output_tokens", 0) >= output_cap
                or (isinstance(data.get("incomplete_details"), dict)
                    and data["incomplete_details"].get("reason") == "max_output_tokens")),
            output_truncated=incomplete,
        )

    def execute(self, request_data: ModelRequest) -> ModelResult:
        return self.execute_for_complexity(request_data, Complexity.MEDIUM)

    @staticmethod
    def _render_prompt(request_data: ModelRequest) -> str:
        lines = [
            "OBJECTIVE:",
            request_data.objective,
            "",
            "CONTEXT:",
            request_data.context,
        ]
        if request_data.files:
            lines.extend(["", "RELEVANT FILES:", *[f"- {x}" for x in request_data.files]])
        if request_data.constraints:
            lines.extend(["", "CONSTRAINTS:", *[f"- {x}" for x in request_data.constraints]])
        if request_data.acceptance_criteria:
            lines.extend(["", "ACCEPTANCE CRITERIA:", *[f"- {x}" for x in request_data.acceptance_criteria]])
        return "\n".join(lines)

    @staticmethod
    def _extract_output_text(data: dict[str, Any]) -> str:
        direct = data.get("output_text")
        if isinstance(direct, str) and direct:
            return direct

        parts: list[str] = []
        for item in data.get("output") or []:
            for content in item.get("content") or []:
                text = content.get("text")
                if content.get("type") in {"output_text", "text"} and isinstance(text, str):
                    parts.append(text)
        if not parts:
            raise RuntimeError("OpenAI response did not contain output text")
        return "\n".join(parts)
