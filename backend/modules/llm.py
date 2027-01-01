"""Every call to the language model goes through complete().

There is one model, set by LLM_MODEL, and one provider. Fallback between
models or providers would be added here and nowhere else.
"""

import json
import logging
import re
from functools import lru_cache

import groq

from modules.config import Settings
from modules.errors import AppError

log = logging.getLogger("querious")


def _client(settings: Settings, timeout: float) -> groq.Groq:
    if not settings.groq_api_key or not settings.llm_model:
        raise AppError("llm_not_configured", "The AI model is not set up yet.",
                       "Set GROQ_API_KEY and LLM_MODEL in backend/.env, then restart the server.",
                       503)
    return _connection(settings.groq_api_key).with_options(timeout=timeout)


@lru_cache(maxsize=4)
def _connection(api_key: str) -> groq.Groq:
    """Reused, so each call does not have to connect again. After a usage limit it
    waits as long as Groq asks, up to a minute, before trying again."""
    return groq.Groq(api_key=api_key, max_retries=2)


def complete(messages: list[dict], settings: Settings, quick: bool = False) -> str:
    """Send messages to the model and return its reply, which is JSON text.

    `quick` asks a reasoning model to think less, for tasks that do not need it.
    """
    client = _client(settings, timeout=45)
    options = {}
    if quick and "gpt-oss" in settings.llm_model:
        options["reasoning_effort"] = "low"
    try:
        response = client.chat.completions.create(
            model=settings.llm_model, messages=messages, temperature=0,
            response_format={"type": "json_object"}, **options)
        if response.usage:
            log.info("Model call: %s tokens in, %s out",
                     response.usage.prompt_tokens, response.usage.completion_tokens)
        return response.choices[0].message.content or ""
    except groq.APIStatusError as error:
        log.warning("Groq returned %s: %s", error.status_code, error.message)
        if error.status_code == 400 and "json" in str(error.message).lower():
            return ""  # the model's reply was not valid JSON; complete_json retries
        raise _status_error(error.status_code, settings) from None
    except groq.APIConnectionError:  # includes timeouts
        raise AppError("llm_unreachable", "The AI model did not answer in time.",
                       "Check the server's internet connection and ask again.", 503) from None


def _status_error(status: int, settings: Settings) -> AppError:
    if status in (401, 403):
        return AppError("llm_key_rejected", "Groq did not accept the API key.",
                        "Check GROQ_API_KEY in backend/.env, then restart the server.", 503)
    if status == 404:
        return AppError("llm_model_missing", f"Groq has no model called {settings.llm_model}.",
                        "Check LLM_MODEL in backend/.env, then restart the server.", 503)
    if status == 413:
        return AppError("llm_too_much_data", "There is too much table detail for the AI model.",
                        "Switch off datasets you do not need, then ask again.", 503)
    if status == 429:
        return AppError("llm_busy", "The AI model has reached its usage limit for now.",
                        "Wait a minute, then ask again.", 503)
    return AppError("llm_failed", "The AI model had a problem and did not answer.",
                    "Ask again in a moment.", 503)


def complete_json(messages: list[dict], settings: Settings, quick: bool = False) -> dict:
    """complete(), parsed. An unreadable reply gets one more try."""
    for _ in range(2):
        text = complete(messages, settings, quick).strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text)
        try:
            value = json.loads(text)
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    raise AppError("llm_unreadable", "The AI model's reply could not be read.",
                   "Ask again, or word the question differently.", 503)


def check(settings: Settings) -> tuple[bool, str]:
    """Ask Groq whether the key and the model work, without using any tokens."""
    try:
        models = _client(settings, timeout=5).models.list().data
        if any(model.id == settings.llm_model for model in models):
            return True, f"{settings.llm_model} is available"
        return False, _status_error(404, settings).message
    except AppError as error:
        return False, error.message
    except groq.APIStatusError as error:
        return False, _status_error(error.status_code, settings).message
    except groq.APIError:
        return False, "Groq could not be reached."