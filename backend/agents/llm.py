"""Unified LLM client supporting OpenAI, OpenAI-compatible, and Gemini APIs."""

import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, TypeVar

import httpx
from app.core.config import Settings
from app.core.exceptions import AppError
from app.core.logging import get_logger
from pydantic import BaseModel

logger = get_logger(__name__)

T = TypeVar("T", bound=BaseModel)


@dataclass(slots=True)
class LLMUsage:
    """Tracks token consumption across LLM calls."""

    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0

    def add(self, other: "LLMUsage") -> None:
        self.prompt_tokens += other.prompt_tokens
        self.completion_tokens += other.completion_tokens
        self.total_tokens += other.total_tokens

    def to_dict(self) -> dict[str, int]:
        return {
            "prompt_tokens": self.prompt_tokens,
            "completion_tokens": self.completion_tokens,
            "total_tokens": self.total_tokens,
        }


@dataclass(slots=True)
class ToolSpec:
    """Provider-agnostic tool definition for LLM function calling."""

    name: str
    description: str
    parameters: dict[str, Any] = field(default_factory=dict)


def _strip_markdown_fences(raw: str) -> str:
    text = raw.strip()
    if text.startswith("```"):
        lines = text.splitlines()
        if len(lines) >= 2 and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        text = "\n".join(lines).strip()
    return text


class LLMClient:
    """Provider-agnostic client for structured JSON outputs and tool calling."""

    def __init__(self, settings: Settings) -> None:
        self.provider = settings.llm_provider
        self.model = settings.llm_model
        self.openai_api_key = settings.openai_api_key
        self.openai_base_url = (
            settings.openai_base_url.rstrip("/")
            if settings.openai_base_url
            else "https://api.openai.com/v1"
        )
        self.gemini_api_key = settings.gemini_api_key

    def _ensure_configured(self) -> None:
        if self.provider == "gemini" and not self.gemini_api_key:
            raise AppError(
                "GEMINI_API_KEY is not configured",
                code="llm_not_configured",
                status_code=422,
            )
        if self.provider in {"openai", "openai_compatible"} and not self.openai_api_key:
            raise AppError(
                "OPENAI_API_KEY is not configured",
                code="llm_not_configured",
                status_code=422,
            )

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
    ) -> tuple[T, LLMUsage]:
        """Request a structured JSON object matching response_model."""
        self._ensure_configured()
        schema_json = json.dumps(response_model.model_json_schema(), indent=2)
        enriched_system = (
            f"{system_prompt}\n\n"
            "You MUST respond with a single valid JSON object matching this JSON Schema:\n"
            f"{schema_json}"
        )

        if self.provider == "gemini":
            raw_text, usage = self._gemini_generate_json(enriched_system, user_prompt)
        else:
            raw_text, usage = self._openai_generate_json(enriched_system, user_prompt)

        cleaned = _strip_markdown_fences(raw_text)
        try:
            parsed = response_model.model_validate_json(cleaned)
        except Exception as exc:
            logger.error("llm_structured_parse_failed", error=str(exc))
            raise AppError(
                "LLM returned invalid structured JSON output",
                code="llm_invalid_output",
                status_code=502,
            ) from exc
        return parsed, usage

    def run_tool_loop(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        tools: list[ToolSpec],
        tool_executor: Callable[[str, dict[str, Any]], str],
        max_steps: int = 12,
    ) -> tuple[str, LLMUsage]:
        """Run a multi-turn tool-calling loop until the model returns a final summary."""
        self._ensure_configured()
        if self.provider == "gemini":
            return self._gemini_tool_loop(
                system_prompt, user_prompt, tools, tool_executor, max_steps
            )
        return self._openai_tool_loop(
            system_prompt, user_prompt, tools, tool_executor, max_steps
        )

    def _openai_generate_json(self, system_prompt: str, user_prompt: str) -> tuple[str, LLMUsage]:
        headers = {
            "Authorization": f"Bearer {self.openai_api_key}",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(
                f"{self.openai_base_url}/chat/completions", headers=headers, json=payload
            )
        if resp.status_code >= 400:
            raise AppError(
                f"LLM provider returned HTTP {resp.status_code}",
                code="llm_provider_error",
                status_code=502,
            )
        data = resp.json()
        content = data["choices"][0]["message"]["content"]
        usage_raw = data.get("usage") or {}
        usage = LLMUsage(
            prompt_tokens=int(usage_raw.get("prompt_tokens", 0)),
            completion_tokens=int(usage_raw.get("completion_tokens", 0)),
            total_tokens=int(usage_raw.get("total_tokens", 0)),
        )
        return str(content), usage

    def _openai_tool_loop(
        self,
        system_prompt: str,
        user_prompt: str,
        tools: list[ToolSpec],
        tool_executor: Callable[[str, dict[str, Any]], str],
        max_steps: int,
    ) -> tuple[str, LLMUsage]:
        headers = {
            "Authorization": f"Bearer {self.openai_api_key}",
            "Content-Type": "application/json",
        }
        openai_tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.parameters,
                },
            }
            for t in tools
        ]
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ]
        total_usage = LLMUsage()

        with httpx.Client(timeout=60.0) as client:
            for _ in range(max_steps):
                payload = {
                    "model": self.model,
                    "temperature": 0.1,
                    "tools": openai_tools,
                    "messages": messages,
                }
                resp = client.post(
                    f"{self.openai_base_url}/chat/completions", headers=headers, json=payload
                )
                if resp.status_code >= 400:
                    raise AppError(
                        f"LLM provider returned HTTP {resp.status_code}",
                        code="llm_provider_error",
                        status_code=502,
                    )
                data = resp.json()
                usage_raw = data.get("usage") or {}
                total_usage.add(
                    LLMUsage(
                        prompt_tokens=int(usage_raw.get("prompt_tokens", 0)),
                        completion_tokens=int(usage_raw.get("completion_tokens", 0)),
                        total_tokens=int(usage_raw.get("total_tokens", 0)),
                    )
                )
                msg = data["choices"][0]["message"]
                messages.append(msg)
                tool_calls = msg.get("tool_calls") or []
                if not tool_calls:
                    return str(msg.get("content") or ""), total_usage

                for tc in tool_calls:
                    fn = tc["function"]
                    name = fn["name"]
                    args = json.loads(fn.get("arguments") or "{}")
                    result = tool_executor(name, args)
                    messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": tc["id"],
                            "content": result,
                        }
                    )

        return "Completed maximum tool execution steps.", total_usage

    def _gemini_generate_json(self, system_prompt: str, user_prompt: str) -> tuple[str, LLMUsage]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.gemini_api_key}"
        )
        payload = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }
        with httpx.Client(timeout=60.0) as client:
            resp = client.post(url, json=payload)
        if resp.status_code >= 400:
            raise AppError(
                f"Gemini API returned HTTP {resp.status_code}",
                code="llm_provider_error",
                status_code=502,
            )
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]
        meta = data.get("usageMetadata") or {}
        usage = LLMUsage(
            prompt_tokens=int(meta.get("promptTokenCount", 0)),
            completion_tokens=int(meta.get("candidatesTokenCount", 0)),
            total_tokens=int(meta.get("totalTokenCount", 0)),
        )
        return str(text), usage

    def _gemini_tool_loop(
        self,
        system_prompt: str,
        user_prompt: str,
        tools: list[ToolSpec],
        tool_executor: Callable[[str, dict[str, Any]], str],
        max_steps: int,
    ) -> tuple[str, LLMUsage]:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.gemini_api_key}"
        )
        declarations = [
            {
                "name": t.name,
                "description": t.description,
                "parameters": t.parameters,
            }
            for t in tools
        ]
        contents: list[dict[str, Any]] = [{"role": "user", "parts": [{"text": user_prompt}]}]
        total_usage = LLMUsage()

        with httpx.Client(timeout=60.0) as client:
            for _ in range(max_steps):
                payload = {
                    "systemInstruction": {"parts": [{"text": system_prompt}]},
                    "contents": contents,
                    "tools": [{"functionDeclarations": declarations}],
                    "generationConfig": {"temperature": 0.1},
                }
                resp = client.post(url, json=payload)
                if resp.status_code >= 400:
                    raise AppError(
                        f"Gemini API returned HTTP {resp.status_code}",
                        code="llm_provider_error",
                        status_code=502,
                    )
                data = resp.json()
                meta = data.get("usageMetadata") or {}
                total_usage.add(
                    LLMUsage(
                        prompt_tokens=int(meta.get("promptTokenCount", 0)),
                        completion_tokens=int(meta.get("candidatesTokenCount", 0)),
                        total_tokens=int(meta.get("totalTokenCount", 0)),
                    )
                )
                candidate_content = data["candidates"][0]["content"]
                contents.append(candidate_content)
                parts = candidate_content.get("parts") or []
                fn_calls = [p["functionCall"] for p in parts if "functionCall" in p]
                if not fn_calls:
                    texts = [p.get("text", "") for p in parts if "text" in p]
                    return "\n".join(texts).strip(), total_usage

                response_parts = []
                for call in fn_calls:
                    name = call["name"]
                    args = call.get("args") or {}
                    result = tool_executor(name, args)
                    response_parts.append(
                        {
                            "functionResponse": {
                                "name": name,
                                "response": {"output": result},
                            }
                        }
                    )
                contents.append({"role": "user", "parts": response_parts})

        return "Completed maximum tool execution steps.", total_usage
