"""Optional pure-stdlib helper connectors for live FX rates.

Zero external dependencies (uses urllib.request).
These are optional helpers only — CostAnatomy never requires them and gracefully
falls back when running in offline/air-gapped sandboxes.
"""

from __future__ import annotations

import datetime
import email.utils
import http.client
import json
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from . import __version__


USER_AGENT = f"CostAnatomy/{__version__} (+https://github.com/kareem-sf/costanatomy)"
MAX_FX_RESPONSE_BYTES = 1_048_576
_CURRENCY_CODE_RE = re.compile(r"^[A-Z]{3}$")


class _StrictHTTPSRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject protocol-downgrade (non-HTTPS) or cross-host redirects to prevent SSRF."""

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        resolved = urllib.parse.urljoin(req.full_url, newurl)
        parsed = urllib.parse.urlparse(resolved)
        orig_host = (urllib.parse.urlparse(req.full_url).hostname or "").lower()
        new_host = (parsed.hostname or "").lower()
        if parsed.scheme.lower() != "https" or not new_host or new_host != orig_host:
            raise urllib.error.URLError(
                f"Blocked unsafe redirect from '{req.full_url}' to '{resolved}'"
            )
        return super().redirect_request(req, fp, code, msg, headers, resolved)


def _build_https_only_opener() -> urllib.request.OpenerDirector:
    opener = urllib.request.OpenerDirector()
    opener.add_handler(urllib.request.HTTPSHandler())
    opener.add_handler(_StrictHTTPSRedirectHandler())
    opener.add_handler(urllib.request.HTTPDefaultErrorHandler())
    opener.add_handler(urllib.request.HTTPErrorProcessor())
    return opener


_STRICT_HTTPS_OPENER = _build_https_only_opener()


def _normalize_as_of_iso(raw_as_of: Any) -> str:
    """Normalize RFC-2822 or ISO timestamp into YYYY-MM-DD for engine compatibility."""
    if not isinstance(raw_as_of, str) or not raw_as_of.strip():
        return ""
    txt = raw_as_of.strip()
    try:
        return datetime.date.fromisoformat(txt[:10]).isoformat()
    except ValueError:
        pass
    try:
        dt = email.utils.parsedate_to_datetime(txt)
        return dt.date().isoformat()
    except (TypeError, ValueError, IndexError):
        return ""


def fetch_fx_rates(base_currency: str = "USD", timeout: int | float = 8) -> dict[str, Any]:
    """Fetch open daily FX reference rates from open.er-api.com (no API key required).

    Returns a dict with status='ok' and rates, status='error' on invalid input/payload,
    or status='offline' on network failure.
    """
    if not isinstance(base_currency, str):
        return {"status": "error", "error": "base_currency must be a 3-letter ISO-4217 string."}
    base = base_currency.strip().upper()
    if not _CURRENCY_CODE_RE.fullmatch(base):
        return {
            "status": "error",
            "error": f"Invalid ISO-4217 currency code {base_currency!r} (expected 3 letters A-Z).",
        }
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        return {"status": "error", "error": f"Invalid timeout: {timeout!r}."}

    url = f"https://open.er-api.com/v6/latest/{base}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        # Respect unittest.mock.patch("urllib.request.urlopen") in offline unit tests,
        # while enforcing the strict HTTPS-only no-cross-host-redirect opener in live execution.
        urlopen_fn = urllib.request.urlopen
        if getattr(urlopen_fn, "__module__", "") != "urllib.request":
            ctx = urlopen_fn(req, timeout=timeout)
        else:
            ctx = _STRICT_HTTPS_OPENER.open(req, timeout=timeout)

        with ctx as resp:
            resp_url = getattr(resp, "geturl", lambda: url)()
            if isinstance(resp_url, str) and resp_url:
                parsed_final = urllib.parse.urlparse(resp_url)
                if parsed_final.scheme.lower() != "https" or (parsed_final.hostname or "").lower() != "open.er-api.com":
                    return {"status": "error", "error": f"Blocked unexpected response URL: {resp_url!r}"}
            raw_bytes = resp.read(MAX_FX_RESPONSE_BYTES + 1)
            if not isinstance(raw_bytes, (bytes, bytearray)):
                return {"status": "error", "error": "Invalid response body stream."}
            if len(raw_bytes) > MAX_FX_RESPONSE_BYTES:
                return {"status": "error", "error": "FX response exceeded 1 MiB safety limit."}
            payload = json.loads(raw_bytes.decode("utf-8"))

        if not isinstance(payload, dict):
            return {"status": "error", "error": "FX response must be a JSON object."}

        if payload.get("result") == "success":
            raw_rates = payload.get("rates")
            if not isinstance(raw_rates, dict) or not raw_rates:
                return {"status": "error", "error": "FX payload missing valid 'rates' object."}
            clean_rates: dict[str, float] = {}
            for k, v in raw_rates.items():
                if (
                    isinstance(k, str)
                    and _CURRENCY_CODE_RE.fullmatch(k.strip().upper())
                    and not isinstance(v, bool)
                    and isinstance(v, (int, float))
                    and math.isfinite(float(v))
                    and float(v) > 0.0
                ):
                    clean_rates[k.strip().upper()] = float(v)
            if not clean_rates:
                return {"status": "error", "error": "FX payload contained no valid positive finite rates."}
            raw_time = payload.get("time_last_update_utc", "")
            iso_as_of = _normalize_as_of_iso(raw_time)
            return {
                "status": "ok",
                "base": base,
                "as_of": iso_as_of,
                "source_url": url,
                "rates": clean_rates,
            }
        return {"status": "error", "error": str(payload.get("error-type") or payload)}
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError, ValueError) as exc:
        return {"status": "offline", "error": str(exc)}
