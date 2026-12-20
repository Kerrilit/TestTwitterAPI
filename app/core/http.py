import asyncio
import logging
import random
import time
from collections.abc import Mapping
from typing import Any

import httpx

from app.core.config import Settings
from app.core.errors import (
    ProviderAuthError,
    ProviderBadResponseError,
    ProviderRateLimitError,
    ProviderUnavailableError,
)
from app.core.logging import safe_headers

RETRYABLE_STATUS_CODES = {408, 409, 425, 429, 500, 502, 503, 504}


class RetryingHttpClient:
    def __init__(
        self,
        settings: Settings,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._settings = settings
        self._client = httpx.AsyncClient(timeout=settings.http_timeout_seconds, transport=transport)
        self._logger = logging.getLogger("app.provider.http")

    async def close(self) -> None:
        await self._client.aclose()

    async def request(
        self,
        method: str,
        url: str,
        *,
        provider_key: str,
        headers: Mapping[str, str] | None = None,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
    ) -> httpx.Response:
        attempts = max(1, self._settings.http_max_retries + 1)
        last_response: httpx.Response | None = None

        for attempt in range(1, attempts + 1):
            started_at = time.perf_counter()
            try:
                response = await self._client.request(
                    method,
                    url,
                    headers=headers,
                    params=params,
                    json=json,
                )
            except httpx.TimeoutException as exc:
                if attempt >= attempts:
                    raise ProviderUnavailableError(
                        "Provider request timed out.",
                        details={"provider_key": provider_key, "url": url},
                    ) from exc
                await self._sleep_before_retry(attempt)
                continue
            except httpx.TransportError as exc:
                if attempt >= attempts:
                    raise ProviderUnavailableError(
                        "Provider transport error.",
                        details={"provider_key": provider_key, "url": url},
                    ) from exc
                await self._sleep_before_retry(attempt)
                continue

            duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
            self._logger.info(
                "provider_response",
                extra={
                    "provider_key": provider_key,
                    "method": method,
                    "url": url,
                    "params": dict(params or {}),
                    "status_code": response.status_code,
                    "duration_ms": duration_ms,
                    "attempt": attempt,
                    "headers": safe_headers(dict(headers or {})),
                },
            )

            if response.status_code not in RETRYABLE_STATUS_CODES:
                self._raise_for_terminal_status(response, provider_key, url)
                return response

            last_response = response
            if attempt >= attempts:
                break

            await self._sleep_before_retry(attempt, response=response)

        if last_response is not None and last_response.status_code == 429:
            raise ProviderRateLimitError(
                "Provider rate limit exceeded.",
                details={"provider_key": provider_key, "url": url},
            )
        raise ProviderUnavailableError(
            "Provider is unavailable after retries.",
            details={
                "provider_key": provider_key,
                "url": url,
                "status_code": last_response.status_code if last_response else None,
            },
        )

    async def _sleep_before_retry(
        self,
        attempt: int,
        *,
        response: httpx.Response | None = None,
    ) -> None:
        retry_after = response.headers.get("retry-after") if response is not None else None
        if retry_after:
            try:
                delay = float(retry_after)
            except ValueError:
                delay = self._backoff_delay(attempt)
        else:
            delay = self._backoff_delay(attempt)
        await asyncio.sleep(delay)

    def _backoff_delay(self, attempt: int) -> float:
        base = self._settings.http_backoff_base_seconds
        maximum = self._settings.http_backoff_max_seconds
        delay = min(maximum, base * (2 ** (attempt - 1)))
        return delay + random.uniform(0, min(base, 0.25))

    def _raise_for_terminal_status(
        self,
        response: httpx.Response,
        provider_key: str,
        url: str,
    ) -> None:
        if response.status_code == 410 and provider_key == "twitterapi_io":
            raise ProviderBadResponseError(
                "Provider endpoint retired (HTTP 410). Check TWITTERAPI_IO_BASE_URL "
                "and use a key issued for that service.",
                details={"provider_key": provider_key, "url": url, "status_code": 410},
            )
        if response.status_code in {401, 403}:
            raise ProviderAuthError(
                "Provider authentication or authorization failed.",
                details={
                    "provider_key": provider_key,
                    "url": url,
                    "status_code": response.status_code,
                },
            )
        if response.status_code >= 400:
            raise ProviderBadResponseError(
                "Provider returned an error response.",
                details={
                    "provider_key": provider_key,
                    "url": url,
                    "status_code": response.status_code,
                    "body": response.text[:1000],
                },
            )
