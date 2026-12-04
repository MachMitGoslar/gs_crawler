"""HTTP for crawlers: timeouts, error classes for Temporal retries, secrets by name."""
import os
from dataclasses import dataclass, field
from typing import Any

import requests
from temporalio import activity
from temporalio.contrib.pydantic import pydantic_data_converter
from temporalio.exceptions import ApplicationError

USER_AGENT = "Mozilla/5.0 (compatible; GS-Crawler/1.0; +https://goslar.app)"
# Retrying helps with timeouts, connection errors, 5xx and rate limits, but not with a wrong URL
RETRYABLE_STATUS = {408, 425, 429}
# Results travel through the Temporal history (2 MB per payload); larger data belongs into the
# crawler's own activity that fetches and reduces it in one step
MAX_RESULT_BYTES = 1_500_000


@dataclass
class Fetch:
    url: str
    params: dict[str, str] = field(default_factory=dict)
    headers: dict[str, str] = field(default_factory=dict)
    # Query parameters / headers whose value is a secret: maps the name to an environment variable.
    # Only these names go through Temporal; the values are read here and redacted from errors.
    secret_params: dict[str, str] = field(default_factory=dict)
    secret_headers: dict[str, str] = field(default_factory=dict)
    timeout_seconds: float = 30
    method: str = "GET"
    json_body: Any = None        # sent as JSON (POST APIs such as 116117)
    form_body: dict[str, str] = field(default_factory=dict)     # sent form-encoded (OAuth token requests)
    secret_form: dict[str, str] = field(default_factory=dict)   # form fields whose value is a secret (env name)


def _secret(env_name: str) -> str:
    value = (os.getenv(env_name) or "").strip()
    if not value:
        raise ApplicationError(f"Secret fehlt im Worker: {env_name}", type="SecretMissing", non_retryable=True)
    return value


def get(request: Fetch) -> requests.Response:
    """HTTP request (GET by default) with the error classification of all crawlers and verified TLS;
    usable directly inside a crawler's own activity."""
    secret_params = {name: _secret(env) for name, env in request.secret_params.items()}
    secret_headers = {name: _secret(env) for name, env in request.secret_headers.items()}
    secret_form = {name: _secret(env) for name, env in request.secret_form.items()}
    params = request.params | secret_params
    headers = {"User-Agent": USER_AGENT} | request.headers | secret_headers
    form = (request.form_body | secret_form) or None
    secrets = [*secret_params.values(), *secret_headers.values(), *secret_form.values()]

    def redact(text: str) -> str:
        # requests puts the full URL (with secret query parameters) into its error messages
        for value in secrets:
            text = text.replace(value, "***")
        return text

    try:
        response = requests.request(request.method, request.url, params=params, headers=headers,
                                    json=request.json_body, data=form, timeout=request.timeout_seconds)
    except requests.RequestException as e:
        # Timeouts and connection errors: retried by Temporal
        raise ApplicationError(redact(f"{type(e).__name__}: {e}"), type="FetchFailed")
    status = response.status_code
    if status >= 400:
        message = f"HTTP {status} für {request.url}"
        if status < 500 and status not in RETRYABLE_STATUS:
            raise ApplicationError(message, type="HttpClientError", non_retryable=True)
        raise ApplicationError(message, type="HttpServerError")
    return response


def _guard_size(request: Fetch, result: Any) -> None:
    """Measures the result as it goes into the history: re-encoded as UTF-8 and JSON-escaped it can be
    considerably larger than the response body (twice for a Latin-1 page full of umlauts)."""
    size = len(pydantic_data_converter.payload_converter.to_payload(result).data)
    if size > MAX_RESULT_BYTES:
        raise ApplicationError(
            f"{request.url}: {size} Bytes sind zu groß für die Workflow-History; "
            "im eigenen Activity laden und reduzieren (activities.http.get)",
            type="ResultTooLarge",
            non_retryable=True,
        )


@activity.defn
def fetch_text(request: Fetch) -> str:
    """Page as text (HTML, XML); parse it in the crawler's own activity."""
    response = get(request)
    text = response.text
    _guard_size(request, text)
    return text


@activity.defn
def fetch_json(request: Fetch) -> Any:
    """JSON document; a body that is no JSON counts as a server error and is retried."""
    response = get(request)
    try:
        data = response.json()
    except ValueError:
        raise ApplicationError(f"{request.url}: Antwort ist kein JSON", type="InvalidJson")
    _guard_size(request, data)
    return data
