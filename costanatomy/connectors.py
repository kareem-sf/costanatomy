"""Optional pure-stdlib helper connectors for live FX rates.

Zero external dependencies (uses urllib.request).
These are optional helpers only — CostAnatomy never requires them and gracefully
falls back when running in offline/air-gapped sandboxes.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any


USER_AGENT = "CostAnatomy/0.0.1 (+https://github.com/kareem-sf/costanatomy)"


def fetch_fx_rates(base_currency: str = "USD", timeout: int = 8) -> dict[str, Any]:
    """Fetch open daily FX reference rates from open.er-api.com (no API key required).

    Returns a dict with status='ok' and rates, or status='offline' on network failure.
    """
    base = base_currency.upper().strip()
    url = f"https://open.er-api.com/v6/latest/{base}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
        if payload.get("result") == "success":
            return {
                "status": "ok",
                "base": base,
                "as_of": payload.get("time_last_update_utc", ""),
                "source_url": url,
                "rates": payload.get("rates", {}),
            }
        return {"status": "error", "error": str(payload)}
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return {"status": "offline", "error": str(exc)}
