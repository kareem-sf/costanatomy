"""Optional pure-stdlib helper connectors for live FX rates and QS Mind public data.

Zero external dependencies (uses Python 3.10+ stdlib urllib.request + gzip only).
These are optional helpers only; CostAnatomy never requires them and gracefully
falls back when running in offline/air-gapped sandboxes.
"""

from __future__ import annotations

import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import email.utils
import gzip
import hashlib
import http.client
import io
import json
import math
import os
from pathlib import Path
import re
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from . import __version__
from .engine import VALID_CATEGORIES


USER_AGENT = f"CostAnatomy/{__version__} (+https://github.com/kareem-sf/costanatomy)"
MAX_FX_RESPONSE_BYTES = 1_048_576
QSMIND_BASE_URL = "https://qsmind.app"
MAX_QSMIND_RESPONSE_BYTES = 16 * 1024 * 1024
QSMIND_CACHE_TTL_SECONDS = 900

_CURRENCY_CODE_RE = re.compile(r"^[A-Z]{3}$")
_LANG_CODE_RE = re.compile(r"^[a-z]{2}$")
_COUNTRY_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_ITEM_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}

# Convenience ISO-2/common aliases; any other valid lowercase country slug passes through untouched
# so newly added QS Mind markets work automatically with zero code changes.
_COUNTRY_ALIASES: dict[str, str] = {
    "eg": "egypt",
    "sa": "saudi",
    "ksa": "saudi",
    "ae": "uae",
}

_ARABIC_DIACRITICS_RE = re.compile(r"[\u0610-\u061a\u064b-\u065f\u0670\u06d6-\u06ed\u0640]")
_ARABIC_NORM_TABLE = str.maketrans(
    {
        "أ": "ا",
        "إ": "ا",
        "آ": "ا",
        "ٱ": "ا",
        "ة": "ه",
        "ى": "ي",
        "ؤ": "و",
        "ئ": "ي",
    }
)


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
        orig_parsed = urllib.parse.urlparse(req.full_url)
        orig_host = (orig_parsed.hostname or "").lower()
        new_host = (parsed.hostname or "").lower()
        if (
            parsed.scheme.lower() != "https"
            or not new_host
            or new_host != orig_host
            or parsed.port != orig_parsed.port
        ):
            raise urllib.error.URLError(
                f"Blocked unsafe redirect from '{req.full_url}' to '{resolved}'"
            )
        return super().redirect_request(req, fp, code, msg, headers, resolved)


class _SameOriginLoopbackRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Allow same-scheme/same-host/same-port redirects only (used for loopback HTTP tests)."""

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
        orig_parsed = urllib.parse.urlparse(req.full_url)
        orig_host = (orig_parsed.hostname or "").lower()
        new_host = (parsed.hostname or "").lower()
        if (
            parsed.scheme.lower() != orig_parsed.scheme.lower()
            or not new_host
            or new_host != orig_host
            or parsed.port != orig_parsed.port
            or new_host not in _LOOPBACK_HOSTS
        ):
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


def _build_loopback_http_opener() -> urllib.request.OpenerDirector:
    opener = urllib.request.OpenerDirector()
    opener.add_handler(urllib.request.HTTPHandler())
    opener.add_handler(urllib.request.HTTPSHandler())
    opener.add_handler(_SameOriginLoopbackRedirectHandler())
    opener.add_handler(urllib.request.HTTPDefaultErrorHandler())
    opener.add_handler(urllib.request.HTTPErrorProcessor())
    return opener


_STRICT_HTTPS_OPENER = _build_https_only_opener()
_LOOPBACK_HTTP_OPENER = _build_loopback_http_opener()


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


def _validate_timeout(timeout: Any) -> str | None:
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not math.isfinite(timeout) or timeout <= 0:
        return f"Invalid timeout: {timeout!r}."
    return None


def _normalize_lang(lang: Any) -> tuple[str | None, str | None]:
    if not isinstance(lang, str) or not lang.strip():
        return None, "lang must be a 2-letter ISO-639-1 language code (e.g. 'en', 'ar')."
    code = lang.strip().lower()
    if not _LANG_CODE_RE.fullmatch(code):
        return None, f"Invalid language code {lang!r} (expected 2 lowercase letters)."
    return code, None


def _normalize_country_slug(country: Any) -> tuple[str | None, str | None]:
    if not isinstance(country, str) or not country.strip():
        return None, "country must be a non-empty country slug or ISO-2 code."
    raw = country.strip().lower()
    slug = _COUNTRY_ALIASES.get(raw, raw)
    if not _COUNTRY_SLUG_RE.fullmatch(slug):
        return None, f"Invalid country identifier {country!r} (expected lowercase slug or ISO-2 alias)."
    return slug, None


def _resolve_qsmind_base_url() -> tuple[str | None, str | None, str | None, str | None]:
    """Validate QSMIND base URL (HTTPS anywhere; HTTP strictly restricted to loopback hosts)."""
    raw = (os.environ.get("COSTANATOMY_QSMIND_BASE_URL") or QSMIND_BASE_URL).strip()
    if not raw:
        raw = QSMIND_BASE_URL
    parsed = urllib.parse.urlparse(raw)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if parsed.username is not None or parsed.password is not None:
        return None, None, None, "Blocked COSTANATOMY_QSMIND_BASE_URL containing embedded credentials."
    if parsed.query or parsed.fragment:
        return None, None, None, "COSTANATOMY_QSMIND_BASE_URL must not contain query or fragment parameters."
    if not host:
        return None, None, None, f"Invalid COSTANATOMY_QSMIND_BASE_URL: {raw!r}."
    if scheme == "https":
        pass
    elif scheme == "http" and host in _LOOPBACK_HOSTS:
        pass
    else:
        return (
            None,
            None,
            None,
            f"Blocked unsafe COSTANATOMY_QSMIND_BASE_URL {raw!r}: HTTPS required (HTTP allowed on loopback only).",
        )
    return raw.rstrip("/"), scheme, host, None


def _read_bounded_json_response(
    resp: Any,
    expected_url: str,
    expected_scheme: str,
    expected_host: str,
    max_bytes: int,
) -> tuple[dict[str, Any] | None, str | None]:
    """Read an HTTP JSON response with origin verification, gzip support, and strict byte caps."""
    resp_url = getattr(resp, "geturl", lambda: expected_url)()
    if isinstance(resp_url, str) and resp_url:
        parsed_final = urllib.parse.urlparse(resp_url)
        if (
            parsed_final.scheme.lower() != expected_scheme
            or (parsed_final.hostname or "").lower() != expected_host
        ):
            return None, f"Blocked unexpected response URL: {resp_url!r}"

    raw_bytes = resp.read(max_bytes + 1)
    if not isinstance(raw_bytes, (bytes, bytearray)):
        return None, "Invalid response body stream."
    if len(raw_bytes) > max_bytes:
        return None, f"Response exceeded {max_bytes // (1024 * 1024)} MiB wire safety limit."

    headers = getattr(resp, "headers", None)
    content_encoding = ""
    if headers is not None and hasattr(headers, "get"):
        content_encoding = str(headers.get("Content-Encoding") or "").strip().lower()

    raw_bytes_obj = bytes(raw_bytes)
    is_gzip = "gzip" in content_encoding or raw_bytes_obj[:2] == b"\x1f\x8b"
    if is_gzip:
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw_bytes_obj)) as gz:
                decoded_bytes = gz.read(max_bytes + 1)
        except (OSError, EOFError, gzip.BadGzipFile) as exc:
            return None, f"Invalid gzip payload: {exc}"
        if len(decoded_bytes) > max_bytes:
            return None, f"Decompressed response exceeded {max_bytes // (1024 * 1024)} MiB safety limit."
    else:
        decoded_bytes = raw_bytes_obj

    try:
        payload = json.loads(decoded_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, f"Invalid JSON payload: {exc}"

    if not isinstance(payload, dict):
        return None, "Response payload must be a JSON object."
    return payload, None


def _resolve_qsmind_cache_settings(use_cache: bool) -> tuple[Path | None, float]:
    """Return (cache_dir, ttl_seconds) or (None, 0.0) when disk caching is bypassed/disabled."""
    if not use_cache:
        return None, 0.0
    env_ttl = os.environ.get("COSTANATOMY_QSMIND_CACHE_TTL")
    ttl = float(QSMIND_CACHE_TTL_SECONDS)
    if env_ttl is not None and env_ttl.strip():
        try:
            ttl = float(env_ttl.strip())
        except ValueError:
            ttl = float(QSMIND_CACHE_TTL_SECONDS)
    if not math.isfinite(ttl) or ttl <= 0:
        return None, 0.0

    env_dir = (os.environ.get("COSTANATOMY_QSMIND_CACHE_DIR") or "").strip()
    is_mocked_urlopen = getattr(urllib.request.urlopen, "__module__", "") != "urllib.request"
    if env_dir:
        return Path(env_dir), ttl
    if is_mocked_urlopen:
        # Avoid cross-test pollution when unit tests mock urllib.request.urlopen without setting a temp cache dir.
        return None, 0.0
    return Path(tempfile.gettempdir()) / "costanatomy_qsmind_cache", ttl


def _qsmind_cache_file(cache_dir: Path, url: str) -> Path:
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:32]
    return cache_dir / f"{digest}.json.gz"


def _read_qsmind_cache(cache_path: Path, ttl_seconds: float) -> dict[str, Any] | None:
    try:
        st = cache_path.stat()
        if (time.time() - st.st_mtime) > ttl_seconds:
            return None
        with gzip.open(cache_path, "rb") as gz:
            raw = gz.read(MAX_QSMIND_RESPONSE_BYTES + 1)
        if len(raw) > MAX_QSMIND_RESPONSE_BYTES:
            return None
        payload = json.loads(raw.decode("utf-8"))
        return payload if isinstance(payload, dict) else None
    except (OSError, EOFError, gzip.BadGzipFile, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None


def _write_qsmind_cache(cache_path: Path, payload: dict[str, Any]) -> None:
    """Atomically write compressed cache payload; never fail the request if disk is read-only."""
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        gz_bytes = gzip.compress(raw, compresslevel=5)
        fd, tmp_name = tempfile.mkstemp(prefix=".qs_cache_", suffix=".tmp", dir=str(cache_path.parent))
        try:
            with os.fdopen(fd, "wb") as fp:
                fp.write(gz_bytes)
            os.replace(tmp_name, cache_path)
        except OSError:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
    except OSError:
        pass


def _fetch_qsmind_json(
    path: str,
    query_params: dict[str, Any],
    fallback_url: str,
    timeout: int | float,
    use_cache: bool = True,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Fetch JSON from QS Mind `/data/` with strict origin checks, gzip, 15-min local cache, and graceful fallback."""
    t_err = _validate_timeout(timeout)
    if t_err:
        return None, {"status": "error", "error": t_err, "fallback_url": fallback_url}

    base_url, scheme, host, base_err = _resolve_qsmind_base_url()
    if base_err or not base_url or not scheme or not host:
        return None, {"status": "error", "error": base_err or "Invalid base URL.", "fallback_url": fallback_url}

    clean_params = {k: str(v) for k, v in sorted(query_params.items()) if v is not None and str(v) != ""}
    qs = urllib.parse.urlencode(clean_params)
    url = f"{base_url}{path}" + (f"?{qs}" if qs else "")

    cache_dir, cache_ttl = _resolve_qsmind_cache_settings(use_cache)
    cache_path = _qsmind_cache_file(cache_dir, url) if cache_dir is not None else None
    if cache_path is not None:
        cached_payload = _read_qsmind_cache(cache_path, cache_ttl)
        if cached_payload is not None:
            return cached_payload, None

    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
            "User-Agent": USER_AGENT,
        },
    )

    try:
        urlopen_fn = urllib.request.urlopen
        if getattr(urlopen_fn, "__module__", "") != "urllib.request":
            ctx = urlopen_fn(req, timeout=timeout)
        elif scheme == "http" and host in _LOOPBACK_HOSTS:
            ctx = _LOOPBACK_HTTP_OPENER.open(req, timeout=timeout)
        else:
            ctx = _STRICT_HTTPS_OPENER.open(req, timeout=timeout)

        with ctx as resp:
            payload, read_err = _read_bounded_json_response(
                resp,
                expected_url=url,
                expected_scheme=scheme,
                expected_host=host,
                max_bytes=MAX_QSMIND_RESPONSE_BYTES,
            )
            if read_err or payload is None:
                return None, {"status": "error", "error": read_err or "Empty payload.", "fallback_url": fallback_url}
            if cache_path is not None:
                _write_qsmind_cache(cache_path, payload)
            return payload, None
    except urllib.error.HTTPError as exc:
        return None, {
            "status": "unavailable",
            "http_status": getattr(exc, "code", None),
            "error": str(exc),
            "fallback_url": fallback_url,
        }
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
        return None, {
            "status": "offline",
            "error": str(exc),
            "fallback_url": fallback_url,
        }


def _pick_localized_url(obj: Any, lang: str, fallback: str = "") -> str:
    """Prefer obj['urls'][lang] so returned citations always match requested language."""
    if isinstance(obj, dict):
        urls = obj.get("urls")
        if isinstance(urls, dict):
            localized = urls.get(lang)
            if isinstance(localized, str) and localized.strip():
                return localized.strip()
        for key in ("source_url", "url", "canonical_url"):
            val = obj.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
    return fallback


def _resolve_ex_vat_and_tax_basis(item: dict[str, Any] | None, root_payload: dict[str, Any]) -> tuple[bool | None, str]:
    """Read ex_vat dynamically from item or payload without hardcoding any tax assumption."""
    ex_vat: bool | None = None
    if isinstance(item, dict) and isinstance(item.get("ex_vat"), bool):
        ex_vat = item["ex_vat"]
    elif isinstance(root_payload.get("ex_vat"), bool):
        ex_vat = root_payload["ex_vat"]

    if ex_vat is True:
        return True, "ex_vat"
    if ex_vat is False:
        return False, "vat_inclusive"
    return None, "unspecified"


def _map_costanatomy_category(raw_type: Any) -> str:
    """Map QS Mind item_type into CostAnatomy's strict category enum adaptively."""
    if not isinstance(raw_type, str) or not raw_type.strip():
        return "other"
    norm = raw_type.strip().lower()
    if norm == "labour":
        return "labor"
    if norm in VALID_CATEGORIES:
        return norm
    return "other"


def _normalize_search_text(text: str) -> str:
    """Normalize bilingual (English + Arabic) strings for resilient local matching."""
    txt = unicodedata.normalize("NFKC", text).lower()
    txt = _ARABIC_DIACRITICS_RE.sub("", txt)
    txt = txt.translate(_ARABIC_NORM_TABLE)
    txt = re.sub(r"[^\w\s]+", " ", txt, flags=re.UNICODE)
    return " ".join(txt.split())


def _extract_bilingual_text(val: Any) -> str:
    if isinstance(val, str):
        return val
    if isinstance(val, dict):
        return " ".join(str(v) for v in val.values() if isinstance(v, str) and v.strip())
    return ""


def _score_price_item(item: dict[str, Any], query_norm: str, query_tokens: list[str]) -> int:
    """Score a QS Mind price item against normalized bilingual query tokens."""
    name_norm = _normalize_search_text(_extract_bilingual_text(item.get("name")))
    slug_norm = _normalize_search_text(str(item.get("slug") or ""))
    cat_norm = _normalize_search_text(str(item.get("category") or ""))
    spec_norm = _normalize_search_text(_extract_bilingual_text(item.get("spec")))
    unit_norm = _normalize_search_text(_extract_bilingual_text(item.get("unit")))
    type_norm = _normalize_search_text(str(item.get("item_type") or ""))
    combined = f"{name_norm} {slug_norm} {cat_norm} {spec_norm} {unit_norm} {type_norm}".strip()
    if not combined:
        return 0

    score = 0
    if query_norm and query_norm in name_norm:
        score += 100
    elif query_norm and query_norm in slug_norm:
        score += 85
    elif query_norm and query_norm in combined:
        score += 65

    if query_tokens and all(tok in combined for tok in query_tokens):
        score += 40
        name_token_hits = sum(1 for tok in query_tokens if tok in name_norm or tok in slug_norm)
        score += name_token_hits * 10
    elif score == 0:
        return 0

    return score


def fetch_qsmind_summary(
    lang: str = "en",
    timeout: int | float = 10,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Fetch QS Mind global markets summary (dynamic country, category, and FX discovery)."""
    norm_lang, lang_err = _normalize_lang(lang)
    if lang_err or not norm_lang:
        return {"status": "error", "error": lang_err}

    fallback_url = f"{QSMIND_BASE_URL}/{norm_lang}/prices"
    payload, err = _fetch_qsmind_json(
        "/data/prices/summary.json",
        {"lang": norm_lang},
        fallback_url=fallback_url,
        timeout=timeout,
        use_cache=use_cache,
    )
    if err or payload is None:
        return err or {"status": "error", "error": "Empty summary payload.", "fallback_url": fallback_url}

    ex_vat, tax_basis = _resolve_ex_vat_and_tax_basis(None, payload)
    raw_countries = payload.get("countries")
    countries_out: list[dict[str, Any]] = []
    if isinstance(raw_countries, list):
        for entry in raw_countries:
            if not isinstance(entry, dict):
                continue
            c_copy = dict(entry)
            cid = str(c_copy.get("id") or "").strip().lower()
            c_fallback = f"{QSMIND_BASE_URL}/{norm_lang}/prices/{cid}" if cid else fallback_url
            c_copy["url"] = _pick_localized_url(c_copy, norm_lang, fallback=c_fallback)
            fx = c_copy.get("exchange_rate")
            if isinstance(fx, dict):
                fx_copy = dict(fx)
                fx_copy["source_url"] = _pick_localized_url(fx_copy, norm_lang, fallback=c_copy["url"])
                c_copy["exchange_rate"] = fx_copy
            countries_out.append(c_copy)

    return {
        "status": "ok",
        "provider": "qsmind",
        "lang": norm_lang,
        "ex_vat": ex_vat,
        "recommended_price_tax_basis": tax_basis,
        "canonical_url": _pick_localized_url(payload, norm_lang, fallback=fallback_url),
        "urls": payload.get("urls") if isinstance(payload.get("urls"), dict) else {},
        "attribution": payload.get("attribution"),
        "countries": countries_out,
    }


def fetch_qsmind_prices(
    country: str,
    query: str | None = None,
    lang: str = "en",
    limit: int = 25,
    timeout: int | float = 12,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Fetch QS Mind market prices board for any supported country slug with bilingual local filtering."""
    slug, c_err = _normalize_country_slug(country)
    if c_err or not slug:
        return {"status": "error", "error": c_err}

    norm_lang, lang_err = _normalize_lang(lang)
    if lang_err or not norm_lang:
        return {"status": "error", "error": lang_err}

    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > 500:
        return {"status": "error", "error": f"Invalid limit {limit!r} (expected integer 1..500)."}

    fallback_url = f"{QSMIND_BASE_URL}/{norm_lang}/prices/{slug}"
    payload, err = _fetch_qsmind_json(
        f"/data/prices/{slug}.json",
        {"lang": norm_lang},
        fallback_url=fallback_url,
        timeout=timeout,
        use_cache=use_cache,
    )
    if err or payload is None:
        return err or {"status": "error", "error": "Empty prices payload.", "fallback_url": fallback_url}

    board_ex_vat, board_tax_basis = _resolve_ex_vat_and_tax_basis(None, payload)
    canonical_url = _pick_localized_url(payload, norm_lang, fallback=fallback_url)

    fx_raw = payload.get("exchange_rate")
    fx_out: dict[str, Any] | None = None
    if isinstance(fx_raw, dict):
        fx_out = dict(fx_raw)
        fx_out["source_url"] = _pick_localized_url(fx_out, norm_lang, fallback=canonical_url)

    raw_items = payload.get("items")
    all_items = [it for it in raw_items if isinstance(it, dict)] if isinstance(raw_items, list) else []

    query_clean = query.strip() if isinstance(query, str) and query.strip() else None
    if query_clean:
        q_norm = _normalize_search_text(query_clean)
        q_tokens = q_norm.split() if q_norm else []
        scored: list[tuple[int, str, dict[str, Any]]] = []
        for it in all_items:
            sc = _score_price_item(it, q_norm, q_tokens)
            if sc > 0:
                scored.append((sc, str(it.get("price_date") or ""), it))
        scored.sort(key=lambda pair: (pair[0], pair[1]), reverse=True)
        matched_items = [pair[2] for pair in scored]
    else:
        matched_items = all_items

    out_items: list[dict[str, Any]] = []
    for it in matched_items[:limit]:
        it_copy = dict(it)
        loc_url = _pick_localized_url(it_copy, norm_lang, fallback=canonical_url)
        it_copy["source_url"] = loc_url
        it_copy["url"] = loc_url
        it_ex_vat, it_tax_basis = _resolve_ex_vat_and_tax_basis(it_copy, payload)
        it_copy["ex_vat"] = it_ex_vat
        it_copy["recommended_price_tax_basis"] = it_tax_basis
        it_copy["costanatomy_category"] = _map_costanatomy_category(it_copy.get("item_type"))
        out_items.append(it_copy)

    return {
        "status": "ok",
        "provider": "qsmind",
        "country": payload.get("country") if isinstance(payload.get("country"), dict) else {"id": slug},
        "lang": norm_lang,
        "last_update": payload.get("last_update"),
        "ex_vat": board_ex_vat,
        "recommended_price_tax_basis": board_tax_basis,
        "exchange_rate": fx_out,
        "canonical_url": canonical_url,
        "urls": payload.get("urls") if isinstance(payload.get("urls"), dict) else {},
        "attribution": payload.get("attribution"),
        "query": query_clean,
        "total_items": len(all_items),
        "matched_count": len(matched_items),
        "returned_count": len(out_items),
        "price_stats_by_unit": _compute_unit_price_stats(out_items),
        "items": out_items,
    }


def _compute_unit_price_stats(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Compute IQR-outlier-filtered min, max, and arithmetic mean per unit across matched market items."""
    by_unit: dict[str, list[Decimal]] = {}
    q4 = Decimal("0.0001")
    for it in items:
        raw_p = it.get("price")
        if raw_p is None or isinstance(raw_p, bool):
            continue
        try:
            d_val = Decimal(str(raw_p).strip())
        except (InvalidOperation, ValueError):
            continue
        if not d_val.is_finite() or d_val <= 0:
            continue
        u_obj = it.get("unit")
        if isinstance(u_obj, dict):
            u_key = str(u_obj.get("en") or u_obj.get("ar") or "unit").strip().lower() or "unit"
        elif isinstance(u_obj, str) and u_obj.strip():
            u_key = u_obj.strip().lower()
        else:
            u_key = "unit"
        by_unit.setdefault(u_key, []).append(d_val)

    stats: dict[str, dict[str, Any]] = {}
    for u_key, vals in by_unit.items():
        ordered = sorted(vals)
        outliers_removed = 0
        if len(ordered) >= 4:
            q1 = ordered[len(ordered) // 4]
            q3 = ordered[(len(ordered) * 3) // 4]
            iqr = q3 - q1
            if iqr > 0:
                lo_fence = q1 - Decimal("1.5") * iqr
                hi_fence = q3 + Decimal("1.5") * iqr
                filtered = [v for v in ordered if lo_fence <= v <= hi_fence]
                if filtered:
                    outliers_removed = len(ordered) - len(filtered)
                    ordered = filtered
        mean_val = (sum(ordered, Decimal("0")) / Decimal(len(ordered))).quantize(q4, rounding=ROUND_HALF_UP)
        stats[u_key] = {
            "low": float(ordered[0].quantize(q4, rounding=ROUND_HALF_UP)),
            "high": float(ordered[-1].quantize(q4, rounding=ROUND_HALF_UP)),
            "mean": float(mean_val),
            "sample_count": len(ordered),
            "outliers_removed": outliers_removed,
            "quotes": [float(v.quantize(q4, rounding=ROUND_HALF_UP)) for v in ordered],
        }
    return stats


def fetch_qsmind_history(
    item_id: str,
    lang: str = "en",
    timeout: int | float = 10,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Fetch price history for a single QS Mind item UUID."""
    if not isinstance(item_id, str) or not _ITEM_ID_RE.fullmatch(item_id.strip()):
        return {"status": "error", "error": f"Invalid QS Mind item_id {item_id!r}."}
    clean_id = item_id.strip()

    norm_lang, lang_err = _normalize_lang(lang)
    if lang_err or not norm_lang:
        return {"status": "error", "error": lang_err}

    fallback_url = f"{QSMIND_BASE_URL}/{norm_lang}/prices"
    payload, err = _fetch_qsmind_json(
        f"/data/prices/items/{clean_id}/history.json",
        {"lang": norm_lang},
        fallback_url=fallback_url,
        timeout=timeout,
        use_cache=use_cache,
    )
    if err or payload is None:
        return err or {"status": "error", "error": "Empty history payload.", "fallback_url": fallback_url}

    ex_vat, tax_basis = _resolve_ex_vat_and_tax_basis(None, payload)
    loc_url = _pick_localized_url(payload, norm_lang, fallback=fallback_url)
    return {
        "status": "ok",
        "provider": "qsmind",
        "item_id": payload.get("item_id") or clean_id,
        "currency": payload.get("currency"),
        "lang": norm_lang,
        "ex_vat": ex_vat,
        "recommended_price_tax_basis": tax_basis,
        "source_url": loc_url,
        "url": loc_url,
        "canonical_url": _pick_localized_url({"canonical_url": payload.get("canonical_url"), "urls": payload.get("urls")}, norm_lang, fallback=loc_url),
        "urls": payload.get("urls") if isinstance(payload.get("urls"), dict) else {},
        "attribution": payload.get("attribution"),
        "history": payload.get("history") if isinstance(payload.get("history"), list) else [],
    }


def fetch_qsmind_dir(
    query: str,
    country: str | None = None,
    lang: str = "en",
    limit: int = 10,
    timeout: int | float = 10,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Search QS Mind supplier, manufacturer, and subcontractor directory."""
    if not isinstance(query, str) or not query.strip():
        return {"status": "error", "error": "query must be a non-empty search string."}
    clean_query = query.strip()

    norm_lang, lang_err = _normalize_lang(lang)
    if lang_err or not norm_lang:
        return {"status": "error", "error": lang_err}

    slug: str | None = None
    if country is not None and str(country).strip():
        slug, c_err = _normalize_country_slug(country)
        if c_err:
            return {"status": "error", "error": c_err}

    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > 30:
        return {"status": "error", "error": f"Invalid limit {limit!r} (expected integer 1..30)."}

    fallback_url = f"{QSMIND_BASE_URL}/{norm_lang}/dir/{slug}" if slug else f"{QSMIND_BASE_URL}/{norm_lang}/dir"
    params: dict[str, Any] = {"q": clean_query, "lang": norm_lang, "limit": limit}
    if slug:
        params["country"] = slug

    payload, err = _fetch_qsmind_json(
        "/data/dir/search.json",
        params,
        fallback_url=fallback_url,
        timeout=timeout,
        use_cache=use_cache,
    )
    if err or payload is None:
        return err or {"status": "error", "error": "Empty directory payload.", "fallback_url": fallback_url}

    canonical_url = _pick_localized_url(payload, norm_lang, fallback=fallback_url)
    raw_hits = payload.get("hits")
    hits_out: list[dict[str, Any]] = []
    if isinstance(raw_hits, list):
        for hit in raw_hits:
            if not isinstance(hit, dict):
                continue
            h_copy = dict(hit)
            comp = h_copy.get("company")
            if isinstance(comp, dict):
                comp_copy = dict(comp)
                comp_slug = str(comp_copy.get("slug") or "").strip()
                comp_fb = f"{QSMIND_BASE_URL}/{norm_lang}/dir/company/{comp_slug}" if comp_slug else canonical_url
                loc_url = _pick_localized_url(comp_copy, norm_lang, fallback=comp_fb)
                comp_copy["source_url"] = loc_url
                comp_copy["url"] = loc_url
                h_copy["company"] = comp_copy
            hits_out.append(h_copy)

    return {
        "status": "ok",
        "provider": "qsmind",
        "query": payload.get("query") or clean_query,
        "country": payload.get("country") or slug,
        "city": payload.get("city"),
        "lang": norm_lang,
        "canonical_url": canonical_url,
        "urls": payload.get("urls") if isinstance(payload.get("urls"), dict) else {},
        "attribution": payload.get("attribution"),
        "hits": hits_out,
    }


def fetch_qsmind_fx_rate(
    target_currency: str,
    lang: str = "en",
    timeout: int | float = 10,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Dynamically look up a USD -> target_currency central-bank FX rate from QS Mind summary.

    Discovers covered currencies dynamically from /data/prices/summary.json without hardcoding
    any fixed country/currency list.
    """
    if not isinstance(target_currency, str):
        return {"status": "error", "error": "target_currency must be a 3-letter ISO-4217 string."}
    tgt = target_currency.strip().upper()
    if not _CURRENCY_CODE_RE.fullmatch(tgt):
        return {"status": "error", "error": f"Invalid ISO-4217 currency code {target_currency!r}."}

    summary = fetch_qsmind_summary(lang=lang, timeout=timeout, use_cache=use_cache)
    if summary.get("status") != "ok":
        return summary

    for country in summary.get("countries", []):
        if not isinstance(country, dict):
            continue
        if str(country.get("currency") or "").strip().upper() != tgt:
            continue
        fx = country.get("exchange_rate")
        if not isinstance(fx, dict):
            continue
        raw_rate = fx.get("local_per_usd")
        try:
            if isinstance(raw_rate, bool):
                continue
            rate_val = float(raw_rate)
        except (TypeError, ValueError):
            continue
        if not math.isfinite(rate_val) or rate_val <= 0.0:
            continue

        as_of = _normalize_as_of_iso(fx.get("rate_date") or country.get("last_update"))
        source_url = _pick_localized_url(fx, summary["lang"], fallback=str(country.get("url") or summary["canonical_url"]))
        return {
            "status": "ok",
            "provider": "qsmind",
            "base": "USD",
            "target": tgt,
            "country_id": country.get("id"),
            "rate": rate_val,
            "as_of": as_of,
            "source_url": source_url,
            "fx_rates_entry": {
                "USD": {
                    "rate": rate_val,
                    "as_of": as_of,
                    "source_url": source_url,
                }
            },
        }

    return {
        "status": "not_found",
        "provider": "qsmind",
        "base": "USD",
        "target": tgt,
        "error": f"Currency {tgt!r} is not currently published in QS Mind summary.",
    }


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
    t_err = _validate_timeout(timeout)
    if t_err:
        return {"status": "error", "error": t_err}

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
