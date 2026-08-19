"""Small Groq adapter shared by the pipeline's LLM-backed steps."""
import json
from dataclasses import dataclass
from typing import Any, TypeVar
from pydantic import BaseModel, ValidationError
from ..core.config import settings
from ..core.exceptions import GroqAPIError, InvalidLLMOutput, MalformedLLMResponse, MissingGroqAPIKey, ModelProviderError

ModelT = TypeVar("ModelT", bound=BaseModel)

@dataclass
class LLMResponse:
    parsed: BaseModel
    prompt: str
    raw_content: str
    raw_response: Any
    model_name: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None

class GroqLLMService:
    def __init__(self, client: Any = None, model: str | None = None, api_key: str | None = None, timeout: float | None = None):
        self._client = client
        self.model = model or settings.groq_model
        self.api_key = api_key if api_key is not None else settings.groq_api_key
        self.timeout = timeout if timeout is not None else settings.groq_timeout_seconds
        self.last_attempt: dict[str, Any] | None = None

    @property
    def client(self):
        if self._client is None:
            if not self.api_key:
                raise MissingGroqAPIKey("GROQ_API_KEY is required for the real pipeline")
            try:
                from groq import Groq
                self._client = Groq(api_key=self.api_key, timeout=self.timeout)
            except ImportError as exc:
                raise GroqAPIError("The groq package is not installed") from exc
        return self._client

    def complete_json(self, prompt: str, schema: type[ModelT], system_prompt: str) -> LLMResponse:
        try:
            response = self.client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system_prompt}, {"role": "user", "content": prompt}],
                response_format={"type": "json_object"},
                temperature=0,
            )
        except ModelProviderError:
            raise
        except Exception as exc:
            raise GroqAPIError(f"Groq request failed: {exc}") from exc
        content = getattr(getattr(response.choices[0], "message", None), "content", None) if getattr(response, "choices", None) else None
        usage = getattr(response, "usage", None)
        self.last_attempt = {
            "prompt": prompt, "raw_response": _serialize_response(response), "raw_content": content,
            "model_name": self.model, "input_tokens": getattr(usage, "prompt_tokens", None),
            "output_tokens": getattr(usage, "completion_tokens", None), "total_tokens": getattr(usage, "total_tokens", None),
        }
        if not content or not content.strip():
            raise MalformedLLMResponse("Groq returned an empty response")
        try:
            parsed_json = json.loads(content)
        except json.JSONDecodeError as exc:
            raise MalformedLLMResponse("Groq returned malformed JSON") from exc
        try:
            parsed = schema.model_validate(parsed_json)
        except ValidationError as exc:
            raise InvalidLLMOutput(f"Groq output failed {schema.__name__} validation: {exc}") from exc
        usage = getattr(response, "usage", None)
        return LLMResponse(
            parsed=parsed, prompt=prompt, raw_content=content, raw_response=_serialize_response(response), model_name=self.model,
            input_tokens=getattr(usage, "prompt_tokens", None), output_tokens=getattr(usage, "completion_tokens", None), total_tokens=getattr(usage, "total_tokens", None),
        )

def _serialize_response(response: Any) -> Any:
    if hasattr(response, "model_dump"):
        return response.model_dump(mode="json")
    if hasattr(response, "to_dict"):
        return response.to_dict()
    return repr(response)
