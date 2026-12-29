"""One hosted report request. Retry and citation decisions belong to the host."""

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from time import monotonic

import openai
from openai.types.responses.response_text_config_param import ResponseTextConfigParam

from .inference import Reply, Request, Usage
from .report import Report


class Luna:
    name = "openai"
    model = "gpt-6-luna"

    def __init__(self, client: openai.AsyncOpenAI | None) -> None:
        self._client = client

    async def generate(self, request: Request) -> Reply:
        if self._client is None:
            return Reply(self.model, None, error="missing_credentials")
        remaining = request.deadline - monotonic()
        if remaining <= 0:
            return Reply(self.model, None, error="timeout")
        text: ResponseTextConfigParam = {
            "format": {
                "type": "json_schema",
                "name": "investigation_report",
                "strict": True,
                "schema": Report.model_json_schema(),
            }
        }
        try:
            result = await self._client.responses.create(
                model=self.model,
                input=request.payload.decode("utf-8"),
                instructions=request.instructions,
                text=text,
                store=False,
                tools=[],
                max_output_tokens=request.output_limit,
                timeout=remaining,
            )
        except openai.APITimeoutError:
            return Reply(self.model, None, error="timeout")
        except openai.RateLimitError:
            return Reply(self.model, None, error="rate_limit")
        except (openai.AuthenticationError, openai.PermissionDeniedError):
            return Reply(self.model, None, error="authentication")
        except openai.APIConnectionError:
            return Reply(self.model, None, error="transport")
        except openai.OpenAIError:
            return Reply(self.model, None, error="provider_error")

        # A refusal, partial generation or tool action must never enter the schema repair loop.
        if result.usage is None or any(
            type(n) is not int or n < 0 for n in (result.usage.input_tokens, result.usage.output_tokens)
        ):
            return Reply(self.model, None, error="missing_usage")
        usage = Usage(result.usage.input_tokens, result.usage.output_tokens)
        if not isinstance(result.model, str) or not (
            result.model == self.model or result.model.startswith(self.model + "-")
        ):
            return Reply(self.model, usage, error="unexpected_response")
        if result.status != "completed":
            return Reply(result.model, usage, error="incomplete")
        if not result.output or any(item.type not in {"message", "reasoning"} for item in result.output):
            return Reply(result.model, usage, error="unexpected_response")
        messages = [item for item in result.output if item.type == "message"]
        if len(messages) != 1 or not messages[0].content:
            return Reply(result.model, usage, error="unexpected_response")
        blocks = messages[0].content
        if any(block.type == "refusal" for block in blocks):
            return Reply(result.model, usage, error="refusal")
        if len(blocks) != 1 or blocks[0].type != "output_text" or not isinstance(blocks[0].text, str):
            return Reply(result.model, usage, error="unexpected_response")
        return Reply(result.model, usage, body=blocks[0].text.encode())


@asynccontextmanager
async def hosted() -> AsyncIterator[Luna]:
    """Use the official endpoint only. Disable automatic retries, redirects and ambient proxies."""
    key = os.environ.get("OPENAI_API_KEY", "").strip()
    if not key:
        yield Luna(None)
        return
    async with openai.DefaultAsyncHttpxClient(trust_env=False, follow_redirects=False) as transport:
        async with openai.AsyncOpenAI(
            api_key=key, base_url="https://api.openai.com/v1", max_retries=0, http_client=transport
        ) as client:
            yield Luna(client)
