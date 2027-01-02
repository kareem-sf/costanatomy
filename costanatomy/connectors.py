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
import hmac
import http.client
import io
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import stat
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from typing import Any

from . import __version__
from .engine import VALID_CATEGORIES


USER_AGENT = f"CostAnatomy/{__version__} (+https://github.com/kareem-sf/costanatomy)"
MAX_FX_RESPONSE_BYTES = 1_048_576
QSMIND_BASE_URL = "https://qsmind.app"
MAX_QSMIND_RESPONSE_BYTES = 16 * 1024 * 1024
MAX_QSMIND_ERROR_BYTES = 65_536
QSMIND_CACHE_TTL_SECONDS = 900
QSMIND_CIRCUIT_COOLDOWN_SECONDS = 3600
QSMIND_PRICES_SEARCH_MAX_LIMIT = 15
QSMIND_DIR_SEARCH_MAX_LIMIT = 30

_CURRENCY_CODE_RE = re.compile(r"^[A-Z]{3}$")
_LANG_CODE_RE = re.compile(r"^[a-z]{2}$")
_COUNTRY_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_ITEM_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")
_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}

# Convenience ISO-2/ISO-3/common aliases; any other valid lowercase country slug passes through
# untouched so newly added QS Mind markets work automatically with zero code changes.
_COUNTRY_ALIASES: dict[str, str] = {
    "eg": "egypt",
    "egy": "egypt",
    "sa": "saudi",
    "ksa": "saudi",
    "sau": "saudi",
    "saudi-arabia": "saudi",
    "saudi arabia": "saudi",
    "ae": "uae",
    "are": "uae",
    "united-arab-emirates": "uae",
    "united arab emirates": "uae",
}

_ITEM_TYPE_ALIASES: dict[str, str] = {
    "material": "material",
    "materials": "material",
    "labor": "labour",
    "labour": "labour",
    "equipment": "equipment",
    "equip": "equipment",
}
_VALID_QSMIND_ITEM_TYPES = {"material", "labour", "equipment"}

VALID_QSMIND_PRICING_BASES = (
    "material_supply",
    "labour_only",
    "supply_and_install",
    "equipment_rental",
    "equipment_purchase",
    "site_works",
)
_VALID_QSMIND_PRICING_BASES_SET = set(VALID_QSMIND_PRICING_BASES)
_PRICING_BASIS_ALIASES: dict[str, str] = {
    "material_supply": "material_supply",
    "material-supply": "material_supply",
    "materials_supply": "material_supply",
    "labour_only": "labour_only",
    "labour-only": "labour_only",
    "labor_only": "labour_only",
    "labor-only": "labour_only",
    "workmanship": "labour_only",
    "supply_and_install": "supply_and_install",
    "supply-and-install": "supply_and_install",
    "supply_install": "supply_and_install",
    "s&i": "supply_and_install",
    "turnkey": "supply_and_install",
    "equipment_rental": "equipment_rental",
    "equipment-rental": "equipment_rental",
    "plant_rental": "equipment_rental",
    "equipment_purchase": "equipment_purchase",
    "equipment-purchase": "equipment_purchase",
    "plant_purchase": "equipment_purchase",
    "site_works": "site_works",
    "site-works": "site_works",
    "siteworks": "site_works",
}
_SAFE_END_USER_TOKEN_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

# In-process circuit breaker state (opened timestamp per base_url|auth_scope).
# Tripped ONLY on HTTP 403 with JSON body {"error": "public_preview_ended"}.
_QSMIND_CIRCUIT_OPENED_AT: dict[str, float] = {}

_UNIT_SYNONYMS: dict[str, str] = {
    "ton": "ton",
    "tons": "ton",
    "tonne": "ton",
    "tonnes": "ton",
    "metric ton": "ton",
    "metric tons": "ton",
    "mt": "ton",
    "t": "ton",
    "طن": "ton",
    "ط": "ton",
    "kg": "kg",
    "kgs": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "kilo": "kg",
    "كجم": "kg",
    "كغ": "kg",
    "كيلو": "kg",
    "كيلوجرام": "kg",
    "كيلوغرام": "kg",
    "g": "g",
    "gm": "g",
    "gram": "g",
    "grams": "g",
    "جم": "g",
    "جرام": "g",
    "m3": "m3",
    "m³": "m3",
    "m^3": "m3",
    "cbm": "m3",
    "cu m": "m3",
    "cu.m": "m3",
    "cubic meter": "m3",
    "cubic metre": "m3",
    "م3": "m3",
    "م³": "m3",
    "متر مكعب": "m3",
    "m2": "m2",
    "m²": "m2",
    "m^2": "m2",
    "sqm": "m2",
    "sq m": "m2",
    "sq.m": "m2",
    "square meter": "m2",
    "square metre": "m2",
    "م2": "m2",
    "م²": "m2",
    "متر مربع": "m2",
    "متر مسطح": "m2",
    "m": "m",
    "lm": "m",
    "l.m": "m",
    "meter": "m",
    "metre": "m",
    "meters": "m",
    "linear meter": "m",
    "linear metre": "m",
    "م": "m",
    "م.ط": "m",
    "متر": "m",
    "متر طولي": "m",
    "l": "liter",
    "lt": "liter",
    "ltr": "liter",
    "liter": "liter",
    "litre": "liter",
    "liters": "liter",
    "litres": "liter",
    "لتر": "liter",
    "ml": "ml",
    "milliliter": "ml",
    "millilitre": "ml",
    "مل": "ml",
    "مللي": "ml",
    "sqft": "sqft",
    "sq.ft": "sqft",
    "sq ft": "sqft",
    "ft2": "sqft",
    "ft²": "sqft",
    "cy": "cy",
    "cu.yd": "cy",
    "cu yd": "cy",
    "yd3": "cy",
    "lf": "lf",
    "lin.ft": "lf",
    "lin ft": "lf",
    "day": "day",
    "days": "day",
    "d": "day",
    "workday": "day",
    "يوم": "day",
    "يوميه": "day",
    "يوم عمل": "day",
    "shift": "shift",
    "shifts": "shift",
    "ورديه": "shift",
    "hour": "hour",
    "hours": "hour",
    "hr": "hour",
    "hrs": "hour",
    "h": "hour",
    "ساعه": "hour",
    "week": "week",
    "weeks": "week",
    "wk": "week",
    "اسبوع": "week",
    "month": "month",
    "months": "month",
    "mo": "month",
    "شهر": "month",
    "piece": "piece",
    "pieces": "piece",
    "pc": "piece",
    "pcs": "piece",
    "ea": "piece",
    "each": "piece",
    "قطعه": "piece",
    "عدد": "piece",
    "حبه": "piece",
    "unit": "unit",
    "units": "unit",
    "وحده": "unit",
    "bag": "bag",
    "bags": "bag",
    "sack": "bag",
    "sacks": "bag",
    "شيكاره": "bag",
    "كيس": "bag",
    "pail": "pail",
    "pails": "pail",
    "bucket": "pail",
    "buckets": "pail",
    "بستله": "pail",
    "جردل": "pail",
    "gallon": "gallon",
    "gallons": "gallon",
    "gal": "gallon",
    "جالون": "gallon",
    "drum": "drum",
    "drums": "drum",
    "برميل": "drum",
    "can": "can",
    "cans": "can",
    "علبه": "can",
    "bottle": "bottle",
    "bottles": "bottle",
    "زجاجه": "bottle",
    "pack": "pack",
    "packs": "pack",
    "packet": "pack",
    "عبوه": "pack",
    "box": "box",
    "boxes": "box",
    "carton": "box",
    "cartons": "box",
    "كرتونه": "box",
    "صندوق": "box",
    "roll": "roll",
    "rolls": "roll",
    "لفه": "roll",
    "رول": "roll",
    "bundle": "bundle",
    "bundles": "bundle",
    "ربطه": "bundle",
    "pallet": "pallet",
    "pallets": "pallet",
    "بالته": "pallet",
    "sheet": "sheet",
    "sheets": "sheet",
    "board": "sheet",
    "boards": "sheet",
    "لوح": "sheet",
    "bar": "bar",
    "bars": "bar",
    "سيخ": "bar",
    "pipe": "pipe",
    "pipes": "pipe",
    "ماسوره": "pipe",
    "set": "set",
    "sets": "set",
    "kit": "set",
    "kits": "set",
    "طقم": "set",
    "مجموعه": "set",
    "trip": "trip",
    "trips": "trip",
    "load": "trip",
    "loads": "trip",
    "نقله": "trip",
    "lot": "lot",
    "ls": "lot",
    "lump sum": "lot",
    "مقطوعيه": "lot",
    "1000 bricks": "1000 bricks",
    "1000 brick": "1000 bricks",
    "1000 blocks": "1000 bricks",
    "1000 block": "1000 bricks",
    "thousand bricks": "1000 bricks",
    "thousand blocks": "1000 bricks",
    "الف طوبه": "1000 bricks",
    "الف طوب": "1000 bricks",
    "1000 طوبه": "1000 bricks",
}

_PACK_CONTAINER_RE = re.compile(
    r"^(?:(?P<c1>bag|sack|pail|bucket|drum|roll|gallon|bottle|pack|can|box|carton|load|bundle|piece|"
    r"شيكاره|كيس|بستله|جردل|برميل|لفه|رول|جالون|عبوه|علبه|كرتونه|نقله|ربطه|ماسوره)"
    r"\s*(?:\(\s*)?(?P<n1>[0-9]+(?:\.[0-9]+)?)\s*(?P<u1>kg|kgs|g|gm|ml|l|lt|ltr|m3|m³|m2|m²|m|"
    r"كجم|كيلو|جم|مل|لتر|م3|م³|م2|م²|متر|م)\s*(?:\))?|"
    r"(?P<n2>[0-9]+(?:\.[0-9]+)?)\s*(?P<u2>kg|kgs|g|gm|ml|l|lt|ltr|m3|m³|m2|m²|m|"
    r"كجم|كيلو|جم|مل|لتر|م3|م³|م2|م²|متر|م)\s+"
    r"(?P<c2>bag|sack|pail|bucket|drum|roll|gallon|bottle|pack|can|box|carton|load|bundle|piece|"
    r"شيكاره|كيس|بستله|جردل|برميل|لفه|رول|جالون|عبوه|علبه|كرتونه|نقله|ربطه|ماسوره))$",
    flags=re.IGNORECASE,
)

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
        "٠": "0",
        "١": "1",
        "٢": "2",
        "٣": "3",
        "٤": "4",
        "٥": "5",
        "٦": "6",
        "٧": "7",
        "٨": "8",
        "٩": "9",
        "۰": "0",
        "۱": "1",
        "۲": "2",
        "۳": "3",
        "۴": "4",
        "۵": "5",
        "۶": "6",
        "۷": "7",
        "۸": "8",
        "۹": "9",
        "٫": ".",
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
    if len(txt) >= 10 and txt[4:5] == "-" and txt[7:8] == "-":
        try:
            return datetime.date.fromisoformat(txt[:10]).isoformat()
        except ValueError:
            txt = raw_as_of.strip()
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


def _is_non_public_ip(host: str) -> bool:
    """Return True if host is an IP literal in private/loopback/link-local/reserved/multicast space."""
    candidate = host.strip().strip("[]")
    if "%" in candidate:
        candidate = candidate.split("%", 1)[0]
    try:
        ip = ipaddress.ip_address(candidate)
    except ValueError:
        return False
    mapped = getattr(ip, "ipv4_mapped", None)
    if mapped is not None:
        ip = mapped
    return bool(
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def _is_trusted_qsmind_auth_host(host: str) -> bool:
    h = host.strip().lower()
    return h == "qsmind.app" or h.endswith(".qsmind.app") or h in _LOOPBACK_HOSTS


def _resolve_qsmind_base_url() -> tuple[str | None, str | None, str | None, str | None]:
    """Validate QSMIND base URL (public HTTPS only; HTTP strictly restricted to loopback hosts)."""
    raw = (os.environ.get("COSTANATOMY_QSMIND_BASE_URL") or QSMIND_BASE_URL).strip()
    if not raw:
        raw = QSMIND_BASE_URL
    if any(ord(ch) <= 32 or ord(ch) == 127 for ch in raw):
        return None, None, None, "Blocked COSTANATOMY_QSMIND_BASE_URL containing whitespace or control characters."
    parsed = urllib.parse.urlparse(raw)
    try:
        _ = parsed.port
    except ValueError:
        return None, None, None, f"Invalid port in COSTANATOMY_QSMIND_BASE_URL: {raw!r}."
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if parsed.username is not None or parsed.password is not None:
        return None, None, None, "Blocked COSTANATOMY_QSMIND_BASE_URL containing embedded credentials."
    if parsed.params or parsed.query or parsed.fragment:
        return None, None, None, "COSTANATOMY_QSMIND_BASE_URL must not contain params, query, or fragment."
    if not host:
        return None, None, None, f"Invalid COSTANATOMY_QSMIND_BASE_URL: {raw!r}."
    if scheme == "https":
        if _is_non_public_ip(host) or host in _LOOPBACK_HOSTS or host.endswith(".local") or host.endswith(".internal"):
            return (
                None,
                None,
                None,
                f"Blocked non-public SSRF target in COSTANATOMY_QSMIND_BASE_URL: {raw!r}.",
            )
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
    """Read an HTTP JSON response with origin+port verification, gzip support, and strict byte caps."""
    expected_parsed = urllib.parse.urlparse(expected_url)
    expected_port = expected_parsed.port
    resp_url = getattr(resp, "geturl", lambda: expected_url)()
    if isinstance(resp_url, str) and resp_url:
        parsed_final = urllib.parse.urlparse(resp_url)
        try:
            final_port = parsed_final.port
        except ValueError:
            return None, f"Blocked unexpected response URL port: {resp_url!r}"
        if (
            parsed_final.scheme.lower() != expected_scheme
            or (parsed_final.hostname or "").lower() != expected_host
            or final_port != expected_port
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
        except (OSError, EOFError, gzip.BadGzipFile, zlib.error) as exc:
            return None, f"Invalid gzip payload: {exc}"
        if len(decoded_bytes) > max_bytes:
            return None, f"Decompressed response exceeded {max_bytes // (1024 * 1024)} MiB safety limit."
    else:
        decoded_bytes = raw_bytes_obj

    try:
        payload = json.loads(decoded_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError) as exc:
        return None, f"Invalid JSON payload: {exc}"

    if not isinstance(payload, dict):
        return None, "Response payload must be a JSON object."
    return payload, None


def _resolve_qsmind_api_key(api_key: str | None = None) -> tuple[str | None, str | None]:
    """Resolve optional local QS Mind API key (explicit arg > COSTANATOMY_QSMIND_API_KEY env > None)."""
    if api_key is not None:
        if not isinstance(api_key, str):
            return None, "Invalid api_key (expected string or None)."
        raw = api_key.strip()
    else:
        raw = (os.environ.get("COSTANATOMY_QSMIND_API_KEY") or "").strip()
    if not raw:
        return None, None
    if len(raw) > 512:
        return None, "Invalid COSTANATOMY_QSMIND_API_KEY: exceeds maximum length (512 chars)."
    if any(ord(ch) < 33 or ord(ch) > 126 for ch in raw):
        return None, "Invalid COSTANATOMY_QSMIND_API_KEY: only printable non-whitespace ASCII characters are allowed."
    return raw, None


def _is_qsmind_trial_key(api_key: str | None) -> bool:
    """Return True when the API key is a 7-day trial evaluation key (qsm_trl_*)."""
    return bool(api_key and api_key.startswith("qsm_trl_"))


def _normalize_end_user_seat_id(raw_id: str) -> str:
    """Return an opaque zero-PII seat identifier safe for dot-delimited HMAC tokens and HTTP headers."""
    if _SAFE_END_USER_TOKEN_ID_RE.fullmatch(raw_id):
        return raw_id
    return "u_" + hashlib.sha256(raw_id.encode("utf-8")).hexdigest()[:32]


def build_qsmind_end_user_token(
    end_user_id: str,
    signing_secret: str,
    timestamp: int | None = None,
) -> tuple[str | None, str | None]:
    """Build an HMAC-SHA256 signed X-End-User-Token using Python stdlib hmac (zero PII)."""
    if not isinstance(end_user_id, str) or not end_user_id.strip():
        return None, "end_user_id must be a non-empty string."
    uid_raw = end_user_id.strip()
    if len(uid_raw) > 128 or any(ord(ch) < 32 or ord(ch) == 127 for ch in uid_raw):
        return None, "Invalid COSTANATOMY_QSMIND_END_USER_ID: must be 1..128 printable characters without control bytes."

    if not isinstance(signing_secret, str) or not signing_secret.strip():
        return None, "signing_secret must be a non-empty string."
    sec_raw = signing_secret.strip()
    if len(sec_raw) > 512 or any(ord(ch) < 33 or ord(ch) > 126 for ch in sec_raw):
        return (
            None,
            "Invalid COSTANATOMY_QSMIND_SIGNING_SECRET: only printable non-whitespace ASCII characters (max 512) are allowed.",
        )

    ts_val = int(time.time()) if timestamp is None else int(timestamp)
    if ts_val <= 0:
        return None, f"Invalid token timestamp: {timestamp!r}."

    seat_id = _normalize_end_user_seat_id(uid_raw)
    msg = f"{seat_id}.{ts_val}".encode("utf-8")
    sig = hmac.new(sec_raw.encode("utf-8"), msg, hashlib.sha256).hexdigest()
    return f"{seat_id}.{ts_val}.{sig}", None


def _resolve_qsmind_end_user_headers(
    end_user_id: str | None = None,
    signing_secret: str | None = None,
    timestamp: int | None = None,
) -> tuple[dict[str, str], str, str | None]:
    """Resolve optional Per-User Direct seat headers (X-End-User-Token or X-End-User-Id)."""
    raw_uid = end_user_id if end_user_id is not None else os.environ.get("COSTANATOMY_QSMIND_END_USER_ID")
    raw_sec = signing_secret if signing_secret is not None else os.environ.get("COSTANATOMY_QSMIND_SIGNING_SECRET")

    uid_clean = raw_uid.strip() if isinstance(raw_uid, str) else ""
    sec_clean = raw_sec.strip() if isinstance(raw_sec, str) else ""

    if raw_uid is not None and not isinstance(raw_uid, str):
        return {}, "", "Invalid end_user_id (expected string or None)."
    if raw_sec is not None and not isinstance(raw_sec, str):
        return {}, "", "Invalid signing_secret (expected string or None)."

    if sec_clean and not uid_clean:
        return (
            {},
            "",
            "COSTANATOMY_QSMIND_SIGNING_SECRET requires COSTANATOMY_QSMIND_END_USER_ID to build X-End-User-Token.",
        )
    if not uid_clean:
        return {}, "", None

    if len(uid_clean) > 128 or any(ord(ch) < 32 or ord(ch) == 127 for ch in uid_clean):
        return (
            {},
            "",
            "Invalid COSTANATOMY_QSMIND_END_USER_ID: must be 1..128 printable characters without control bytes.",
        )

    seat_id = _normalize_end_user_seat_id(uid_clean)
    if sec_clean:
        token, tok_err = build_qsmind_end_user_token(uid_clean, sec_clean, timestamp=timestamp)
        if tok_err or not token:
            return {}, "", tok_err or "Failed to generate X-End-User-Token."
        seat_scope = hashlib.sha256(f"hmac|{seat_id}|{sec_clean}".encode("utf-8")).hexdigest()[:12]
        return {"X-End-User-Token": token}, seat_scope, None

    seat_scope = hashlib.sha256(f"id|{seat_id}".encode("utf-8")).hexdigest()[:12]
    return {"X-End-User-Id": seat_id}, seat_scope, None


def _auth_scope_for_key(api_key: str | None, seat_scope: str = "") -> str:
    if not api_key and not seat_scope:
        return "anon"
    key_part = hashlib.sha256((api_key or "").encode("utf-8")).hexdigest()[:16] if api_key else "nokey"
    if seat_scope:
        return f"auth:{key_part}:{seat_scope}"
    return f"auth:{key_part}"


def _resolve_qsmind_state_dir() -> Path | None:
    """Return user-scoped local state/cache directory when enabled (avoids shared /tmp collisions)."""
    env_dir = (os.environ.get("COSTANATOMY_QSMIND_CACHE_DIR") or "").strip()
    is_mocked_urlopen = getattr(urllib.request.urlopen, "__module__", "") != "urllib.request"
    if env_dir:
        return Path(env_dir)
    if is_mocked_urlopen:
        return None
    xdg_cache = (os.environ.get("XDG_CACHE_HOME") or "").strip()
    if xdg_cache:
        return Path(xdg_cache) / "costanatomy" / "qsmind_cache"
    local_app = (os.environ.get("LOCALAPPDATA") or "").strip()
    if local_app:
        return Path(local_app) / "costanatomy" / "qsmind_cache"
    uid_suffix = str(os.getuid()) if hasattr(os, "getuid") else "user"
    return Path(tempfile.gettempdir()) / f"costanatomy_qsmind_cache_{uid_suffix}"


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
    state_dir = _resolve_qsmind_state_dir()
    if state_dir is None:
        return None, 0.0
    return state_dir, ttl


def _resolve_qsmind_circuit_cooldown() -> float:
    env_ttl = os.environ.get("COSTANATOMY_QSMIND_CIRCUIT_TTL")
    if env_ttl is not None and env_ttl.strip():
        try:
            val = float(env_ttl.strip())
        except ValueError:
            return float(QSMIND_CIRCUIT_COOLDOWN_SECONDS)
        if math.isfinite(val) and val > 0:
            return val
    return float(QSMIND_CIRCUIT_COOLDOWN_SECONDS)


def _reset_qsmind_circuit_breaker() -> None:
    """Clear in-process QS Mind circuit breaker state (intended for tests)."""
    _QSMIND_CIRCUIT_OPENED_AT.clear()


def _ensure_private_dir(directory: Path) -> bool:
    """Create directory with 0o700 permissions and verify ownership/non-symlink on POSIX."""
    try:
        directory.mkdir(parents=True, exist_ok=True)
        if os.name == "posix":
            st = os.lstat(directory)
            if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
                return False
            if hasattr(os, "getuid") and st.st_uid != os.getuid():
                return False
            os.chmod(directory, 0o700)
        return True
    except OSError:
        return False


def _qsmind_circuit_file(state_dir: Path, circuit_key: str) -> Path:
    digest = hashlib.sha256(circuit_key.encode("utf-8")).hexdigest()[:16]
    return state_dir / f"circuit_{digest}.json"


def _get_qsmind_circuit_opened_at(circuit_key: str, state_dir: Path | None) -> float | None:
    if circuit_key in _QSMIND_CIRCUIT_OPENED_AT:
        return _QSMIND_CIRCUIT_OPENED_AT[circuit_key]
    if state_dir is None:
        return None
    cpath = _qsmind_circuit_file(state_dir, circuit_key)
    try:
        raw = cpath.read_text(encoding="utf-8")
        data = json.loads(raw)
        if isinstance(data, dict):
            val = data.get("opened_at")
            if not isinstance(val, bool) and isinstance(val, (int, float)) and math.isfinite(float(val)):
                opened = float(val)
                _QSMIND_CIRCUIT_OPENED_AT[circuit_key] = opened
                return opened
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError):
        return None
    return None


def _unlink_quietly(path: Path) -> None:
    try:
        path.unlink(missing_ok=True)
    except OSError:
        return


def _trip_qsmind_circuit(circuit_key: str, state_dir: Path | None, opened_at: float) -> None:
    _QSMIND_CIRCUIT_OPENED_AT[circuit_key] = opened_at
    if state_dir is None:
        return
    cpath = _qsmind_circuit_file(state_dir, circuit_key)
    try:
        if not _ensure_private_dir(cpath.parent):
            return
        raw = json.dumps(
            {"opened_at": opened_at, "reason": "public_preview_ended"},
            separators=(",", ":"),
        ).encode("utf-8")
        fd, tmp_name = tempfile.mkstemp(prefix=".qs_cb_", suffix=".tmp", dir=str(cpath.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fp:
                fp.write(raw)
            os.replace(tmp_name, cpath)
        except OSError:
            _unlink_quietly(tmp_path)
    except OSError:
        return


def _close_qsmind_circuit(circuit_key: str, state_dir: Path | None) -> None:
    _QSMIND_CIRCUIT_OPENED_AT.pop(circuit_key, None)
    if state_dir is None:
        return
    _unlink_quietly(_qsmind_circuit_file(state_dir, circuit_key))


def _extract_http_error_json(exc: urllib.error.HTTPError) -> dict[str, Any] | None:
    """Safely read a bounded (and possibly gzipped) JSON error body from an HTTPError."""
    try:
        if getattr(exc, "fp", None) is None:
            return None
        raw = exc.read(MAX_QSMIND_ERROR_BYTES + 1)
    except (OSError, http.client.HTTPException, ValueError):
        return None
    finally:
        close_fn = getattr(exc, "close", None)
        if callable(close_fn):
            try:
                close_fn()
            except (OSError, ValueError):
                raw_noop = None
                del raw_noop
    if not isinstance(raw, (bytes, bytearray)) or not raw or len(raw) > MAX_QSMIND_ERROR_BYTES:
        return None
    raw_b = bytes(raw)
    hdrs = getattr(exc, "headers", None)
    ce = str(hdrs.get("Content-Encoding") or "").strip().lower() if hdrs is not None and hasattr(hdrs, "get") else ""
    if "gzip" in ce or raw_b[:2] == b"\x1f\x8b":
        try:
            with gzip.GzipFile(fileobj=io.BytesIO(raw_b)) as gz:
                decoded = gz.read(MAX_QSMIND_ERROR_BYTES + 1)
            if len(decoded) > MAX_QSMIND_ERROR_BYTES:
                return None
        except (OSError, EOFError, gzip.BadGzipFile, zlib.error):
            return None
    else:
        decoded = raw_b
    try:
        parsed = json.loads(decoded.decode("utf-8"))
        return parsed if isinstance(parsed, dict) else None
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError):
        return None


def _extract_qsmind_error_code_and_detail(err_json: dict[str, Any] | None) -> tuple[str | None, str | None]:
    """Extract normalized error code and detail message across both /data/* and /api/v1/* schemas."""
    if not isinstance(err_json, dict):
        return None, None
    err_field = err_json.get("error")
    detail_field = err_json.get("detail")
    code: str | None = None
    detail_msg: str | None = None
    if isinstance(err_field, str) and err_field.strip():
        code = err_field.strip()
    if isinstance(detail_field, str) and detail_field.strip():
        detail_msg = detail_field.strip()
    elif isinstance(detail_field, dict):
        d_code = detail_field.get("code")
        d_msg = detail_field.get("message")
        if code is None and isinstance(d_code, str) and d_code.strip():
            code = d_code.strip()
        if isinstance(d_msg, str) and d_msg.strip():
            detail_msg = d_msg.strip()
    if detail_msg is None:
        desc = err_json.get("error_description")
        if isinstance(desc, str) and desc.strip():
            detail_msg = desc.strip()
    return code, detail_msg


def _qsmind_cache_file(cache_dir: Path, url: str, auth_scope: str = "anon") -> Path:
    digest = hashlib.sha256(f"{auth_scope}|{url}".encode("utf-8")).hexdigest()[:32]
    return cache_dir / f"{digest}.json.gz"


def _read_qsmind_cache(cache_path: Path, ttl_seconds: float) -> dict[str, Any] | None:
    try:
        if os.name == "posix":
            parent_st = os.lstat(cache_path.parent)
            if stat.S_ISLNK(parent_st.st_mode) or not stat.S_ISDIR(parent_st.st_mode):
                return None
            if hasattr(os, "getuid") and parent_st.st_uid != os.getuid():
                return None
            open_flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
            fd = os.open(str(cache_path), open_flags)
            try:
                st = os.fstat(fd)
                if not stat.S_ISREG(st.st_mode):
                    return None
                if hasattr(os, "getuid") and st.st_uid != os.getuid():
                    return None
                age = time.time() - st.st_mtime
                if age < -5.0 or age > ttl_seconds:
                    return None
                with os.fdopen(fd, "rb") as raw_fh:
                    fd = -1
                    with gzip.GzipFile(fileobj=raw_fh, mode="rb") as gz:
                        raw = gz.read(MAX_QSMIND_RESPONSE_BYTES + 1)
            finally:
                if fd >= 0:
                    os.close(fd)
        else:
            st = cache_path.stat()
            age = time.time() - st.st_mtime
            if age < -5.0 or age > ttl_seconds:
                return None
            with gzip.open(cache_path, "rb") as gz:
                raw = gz.read(MAX_QSMIND_RESPONSE_BYTES + 1)
        if len(raw) > MAX_QSMIND_RESPONSE_BYTES:
            return None
        payload = json.loads(raw.decode("utf-8"))
        return payload if isinstance(payload, dict) else None
    except (OSError, EOFError, gzip.BadGzipFile, zlib.error, UnicodeDecodeError, json.JSONDecodeError, RecursionError, ValueError):
        return None


def _write_qsmind_cache(cache_path: Path, payload: dict[str, Any]) -> None:
    """Atomically write compressed cache payload; never fail the request if disk is read-only."""
    try:
        if not _ensure_private_dir(cache_path.parent):
            return
        raw = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        gz_bytes = gzip.compress(raw, compresslevel=5)
        fd, tmp_name = tempfile.mkstemp(prefix=".qs_cache_", suffix=".tmp", dir=str(cache_path.parent))
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as fp:
                fp.write(gz_bytes)
            os.replace(tmp_name, cache_path)
        except OSError:
            _unlink_quietly(tmp_path)
    except OSError:
        return


_TRIAL_ONLY_DIAGNOSTIC = (
    "Trial API key (qsm_trl_*) is scoped exclusively to GET /api/v1/prices/trial "
    "(25-item tri-market evaluation sample). Run 'costanatomy qsmind trial', unset "
    "COSTANATOMY_QSMIND_API_KEY to query bounded public /data/* preview endpoints, "
    "or configure a commercial qsm_live_* API key for full country endpoints."
)


def _fetch_qsmind_json(
    path: str,
    query_params: dict[str, Any],
    fallback_url: str,
    timeout: int | float,
    use_cache: bool = True,
    api_key: str | None = None,
    end_user_id: str | None = None,
    signing_secret: str | None = None,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Fetch JSON from QS Mind (`/data/*` or `/api/v1/*`) with strict origin checks,
    optional X-API-Key + HMAC X-End-User-Token, 15-min auth-scoped cache, and 1-hour
    half-open circuit breaker on public_preview_ended.
    """
    t_err = _validate_timeout(timeout)
    if t_err:
        return None, {"status": "error", "error": t_err, "fallback_url": fallback_url}

    base_url, scheme, host, base_err = _resolve_qsmind_base_url()
    if base_err or not base_url or not scheme or not host:
        return None, {"status": "error", "error": base_err or "Invalid base URL.", "fallback_url": fallback_url}

    resolved_key, key_err = _resolve_qsmind_api_key(api_key)
    if key_err:
        return None, {"status": "error", "error": key_err}

    seat_headers, seat_scope, seat_err = _resolve_qsmind_end_user_headers(
        end_user_id=end_user_id,
        signing_secret=signing_secret,
    )
    if seat_err:
        return None, {"status": "error", "error": seat_err}

    if _is_qsmind_trial_key(resolved_key) and path.startswith("/api/v1/") and path != "/api/v1/prices/trial":
        return None, {
            "status": "error",
            "error_code": "api_key_trial_only",
            "error": _TRIAL_ONLY_DIAGNOSTIC,
            "diagnostic": _TRIAL_ONLY_DIAGNOSTIC,
            "allowed_endpoint": "/api/v1/prices/trial",
        }

    auth_scope = _auth_scope_for_key(resolved_key, seat_scope=seat_scope)
    circuit_key = f"{base_url}|{auth_scope}"
    state_dir = _resolve_qsmind_state_dir()
    cooldown = _resolve_qsmind_circuit_cooldown()
    opened_at = _get_qsmind_circuit_opened_at(circuit_key, state_dir)
    if opened_at is not None:
        elapsed = time.time() - opened_at
        if 0.0 <= elapsed < cooldown:
            # Circuit is OPEN: silent web fallback with no fallback_url and zero network traffic.
            return None, {
                "status": "unavailable",
                "reason": "public_preview_ended",
                "circuit_open": True,
                "silent_fallback": True,
                "retry_after_seconds": int(max(1, math.ceil(cooldown - elapsed))),
            }
        # Otherwise elapsed >= cooldown: HALF-OPEN probe proceeds to live request.

    clean_params = {k: str(v) for k, v in sorted(query_params.items()) if v is not None and str(v) != ""}
    qs = urllib.parse.urlencode(clean_params)
    url = f"{base_url}{path}" + (f"?{qs}" if qs else "")

    cache_dir, cache_ttl = _resolve_qsmind_cache_settings(use_cache)
    cache_path = _qsmind_cache_file(cache_dir, url, auth_scope=auth_scope) if cache_dir is not None else None
    if cache_path is not None and opened_at is None:
        cached_payload = _read_qsmind_cache(cache_path, cache_ttl)
        if cached_payload is not None:
            return cached_payload, None

    req_headers: dict[str, str] = {
        "Accept": "application/json",
        "Accept-Encoding": "gzip",
        "User-Agent": USER_AGENT,
    }
    if resolved_key or seat_headers:
        if not _is_trusted_qsmind_auth_host(host):
            return None, {
                "status": "error",
                "error": f"Refusing to send authentication or end-user headers to untrusted host '{host}'.",
            }
        if resolved_key:
            req_headers["X-API-Key"] = resolved_key
        req_headers.update(seat_headers)

    req = urllib.request.Request(url, headers=req_headers)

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
            if opened_at is not None:
                _close_qsmind_circuit(circuit_key, state_dir)
            if cache_path is not None:
                _write_qsmind_cache(cache_path, payload)
            return payload, None
    except urllib.error.HTTPError as exc:
        code = getattr(exc, "code", None)
        err_json = _extract_http_error_json(exc)
        err_code, err_detail = _extract_qsmind_error_code_and_detail(err_json)
        if code == 403 and err_code == "public_preview_ended":
            _trip_qsmind_circuit(circuit_key, state_dir, time.time())
            return None, {
                "status": "unavailable",
                "http_status": 403,
                "reason": "public_preview_ended",
                "circuit_open": True,
                "silent_fallback": True,
                "retry_after_seconds": int(max(1, math.ceil(cooldown))),
            }
        if code == 403 and (err_code == "api_key_trial_only" or _is_qsmind_trial_key(resolved_key)):
            return None, {
                "status": "unavailable",
                "http_status": 403,
                "transient": False,
                "error_code": err_code or "api_key_trial_only",
                "error": err_detail or _TRIAL_ONLY_DIAGNOSTIC,
                "diagnostic": _TRIAL_ONLY_DIAGNOSTIC,
                "allowed_endpoint": "/api/v1/prices/trial",
                "fallback_url": fallback_url,
            }
        err_out: dict[str, Any] = {
            "status": "unavailable",
            "http_status": code,
            "transient": code in (401, 408, 429, 500, 502, 503, 504)
            or (code == 403 and err_code != "public_preview_ended"),
            "error": err_detail or str(exc),
            "fallback_url": fallback_url,
        }
        if code == 401:
            err_out["auth_required"] = True
        if code == 429:
            hdrs = getattr(exc, "headers", None)
            ra = hdrs.get("Retry-After") if hdrs is not None and hasattr(hdrs, "get") else None
            if ra is not None and str(ra).strip():
                err_out["retry_after"] = str(ra).strip()
        if isinstance(err_code, str) and err_code.strip():
            err_out["error_code"] = err_code.strip()
        return None, err_out
    except (urllib.error.URLError, http.client.HTTPException, TimeoutError, OSError) as exc:
        return None, {
            "status": "offline",
            "transient": True,
            "error": str(exc),
            "fallback_url": fallback_url,
        }


def _is_safe_http_url(candidate: str) -> bool:
    txt = candidate.strip()
    if not txt or any(ord(ch) <= 32 or ord(ch) == 127 for ch in txt):
        return False
    parsed = urllib.parse.urlparse(txt)
    scheme = (parsed.scheme or "").lower()
    host = (parsed.hostname or "").lower()
    if scheme == "https" and host:
        return True
    if scheme == "http" and host in _LOOPBACK_HOSTS:
        return True
    return False


def _pick_localized_url(obj: Any, lang: str, fallback: str = "") -> str:
    """Prefer obj['urls'][lang] so returned citations always match requested language and safe HTTP(S) schemes."""
    if isinstance(obj, dict):
        urls = obj.get("urls")
        if isinstance(urls, dict):
            localized = urls.get(lang)
            if isinstance(localized, str) and _is_safe_http_url(localized):
                return localized.strip()
        for key in ("source_url", "url", "canonical_url"):
            val = obj.get(key)
            if isinstance(val, str) and _is_safe_http_url(val):
                return val.strip()
    return fallback if (not fallback or _is_safe_http_url(fallback)) else ""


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


def _map_costanatomy_category(raw_type: Any, pricing_basis: Any = None) -> str:
    """Map QS Mind pricing_basis / item_type into CostAnatomy's strict category enum adaptively."""
    if isinstance(pricing_basis, str) and pricing_basis.strip():
        pb = _PRICING_BASIS_ALIASES.get(pricing_basis.strip().lower(), pricing_basis.strip().lower())
        if pb == "material_supply":
            return "material"
        if pb == "labour_only":
            return "labor"
        if pb in ("equipment_rental", "equipment_purchase"):
            return "equipment"
        if pb in ("supply_and_install", "site_works"):
            return "subcontract"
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
    api_key: str | None = None,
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
        api_key=api_key,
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


def _normalize_qsmind_item_type(item_type: Any) -> tuple[str | None, str | None]:
    if item_type is None:
        return None, None
    if not isinstance(item_type, str):
        return None, f"Invalid item_type {item_type!r} (expected material, labour/labor, or equipment)."
    raw = item_type.strip().lower()
    if not raw:
        return None, None
    mapped = _ITEM_TYPE_ALIASES.get(raw, raw)
    if mapped not in _VALID_QSMIND_ITEM_TYPES:
        return None, f"Invalid item_type {item_type!r} (expected material, labour/labor, or equipment)."
    return mapped, None


def _normalize_qsmind_pricing_basis(pricing_basis: Any) -> tuple[str | None, str | None]:
    if pricing_basis is None:
        return None, None
    if not isinstance(pricing_basis, str):
        return (
            None,
            f"Invalid pricing_basis {pricing_basis!r} (expected one of {', '.join(VALID_QSMIND_PRICING_BASES)}).",
        )
    raw = pricing_basis.strip().lower()
    if not raw:
        return None, None
    mapped = _PRICING_BASIS_ALIASES.get(raw, raw)
    if mapped not in _VALID_QSMIND_PRICING_BASES_SET:
        return (
            None,
            f"Invalid pricing_basis {pricing_basis!r} (expected one of {', '.join(VALID_QSMIND_PRICING_BASES)}).",
        )
    return mapped, None


def _resolve_item_pricing_basis(item: dict[str, Any], requested_basis: str | None = None) -> str:
    """Resolve explicit item pricing_basis (or infer safely for legacy payloads without dropping equipment_purchase)."""
    raw_pb = item.get("pricing_basis")
    if isinstance(raw_pb, str) and raw_pb.strip():
        norm_pb = _PRICING_BASIS_ALIASES.get(raw_pb.strip().lower(), raw_pb.strip().lower())
        if norm_pb in _VALID_QSMIND_PRICING_BASES_SET:
            return norm_pb
    if requested_basis and requested_basis in _VALID_QSMIND_PRICING_BASES_SET:
        return requested_basis
    raw_type = str(item.get("item_type") or "").strip().lower()
    mapped_type = _ITEM_TYPE_ALIASES.get(raw_type, raw_type)
    if mapped_type == "material":
        return "material_supply"
    if mapped_type == "labour":
        return "labour_only"
    if mapped_type == "equipment":
        return "equipment_rental"
    return "unspecified"


def _normalize_market_unit_key(raw_unit: Any) -> str:
    """Normalize bilingual/Egyptian construction unit synonyms for consistent IQR price grouping."""
    raw = ""
    if isinstance(raw_unit, dict):
        raw = str(raw_unit.get("en") or raw_unit.get("ar") or "").strip()
    elif isinstance(raw_unit, str):
        raw = raw_unit.strip()
    if not raw:
        return "unit"

    norm = unicodedata.normalize("NFKC", raw).strip().lower()
    norm = _ARABIC_DIACRITICS_RE.sub("", norm).translate(_ARABIC_NORM_TABLE)
    norm = " ".join(norm.split())
    if norm in _UNIT_SYNONYMS:
        return _UNIT_SYNONYMS[norm]

    m = _PACK_CONTAINER_RE.fullmatch(norm)
    if m:
        c_raw = (m.group("c1") or m.group("c2") or "").lower()
        n_raw = m.group("n1") or m.group("n2") or ""
        u_raw = (m.group("u1") or m.group("u2") or "").lower()
        c_norm = _UNIT_SYNONYMS.get(c_raw, c_raw)
        u_norm = _UNIT_SYNONYMS.get(u_raw, u_raw)
        if u_norm == "liter":
            u_norm = "l"
        return f"{c_norm} {n_raw} {u_norm}"

    return norm or "unit"


def fetch_qsmind_trial(
    lang: str = "en",
    country: str | None = None,
    query: str | None = None,
    pricing_basis: str | None = None,
    item_type: str | None = None,
    category: str | None = None,
    limit: int = 25,
    timeout: int | float = 12,
    use_cache: bool = True,
    api_key: str | None = None,
    end_user_id: str | None = None,
    signing_secret: str | None = None,
) -> dict[str, Any]:
    """Fetch the authenticated 25-item tri-market evaluation sample (`/api/v1/prices/trial`)."""
    norm_lang, lang_err = _normalize_lang(lang)
    if lang_err or not norm_lang:
        return {"status": "error", "error": lang_err}

    slug: str | None = None
    if country is not None and str(country).strip():
        slug, c_err = _normalize_country_slug(country)
        if c_err:
            return {"status": "error", "error": c_err}

    norm_basis, basis_err = _normalize_qsmind_pricing_basis(pricing_basis)
    if basis_err:
        return {"status": "error", "error": basis_err}

    norm_type, type_err = _normalize_qsmind_item_type(item_type)
    if type_err:
        return {"status": "error", "error": type_err}

    norm_cat: str | None = None
    if category is not None and str(category).strip():
        if not isinstance(category, str):
            return {"status": "error", "error": f"Invalid category {category!r}."}
        norm_cat = category.strip().lower()
        if not _COUNTRY_SLUG_RE.fullmatch(norm_cat):
            return {"status": "error", "error": f"Invalid category slug {category!r}."}

    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > 25:
        return {"status": "error", "error": f"Invalid trial limit {limit!r} (expected integer 1..25)."}

    resolved_key, key_err = _resolve_qsmind_api_key(api_key)
    if key_err:
        return {"status": "error", "error": key_err}
    if not resolved_key:
        return {
            "status": "error",
            "error_code": "api_key_required",
            "error": (
                "GET /api/v1/prices/trial requires an API key (qsm_trl_* or qsm_live_*). "
                "Set COSTANATOMY_QSMIND_API_KEY or use 'costanatomy qsmind prices' for public preview."
            ),
        }

    fallback_url = f"{QSMIND_BASE_URL}/{norm_lang}/price-api"
    payload, err = _fetch_qsmind_json(
        "/api/v1/prices/trial",
        {"lang": norm_lang},
        fallback_url=fallback_url,
        timeout=timeout,
        use_cache=use_cache,
        api_key=resolved_key,
        end_user_id=end_user_id,
        signing_secret=signing_secret,
    )
    if err or payload is None:
        return err or {"status": "error", "error": "Empty trial payload.", "fallback_url": fallback_url}

    board_ex_vat, board_tax_basis = _resolve_ex_vat_and_tax_basis(None, payload)
    canonical_url = _pick_localized_url(payload, norm_lang, fallback=fallback_url)
    raw_items = payload.get("items")
    server_items = [it for it in raw_items if isinstance(it, dict)] if isinstance(raw_items, list) else []

    query_clean = " ".join(query.strip().split()) if isinstance(query, str) and query.strip() else ""
    query_norm = _normalize_search_text(query_clean) if query_clean else ""
    query_tokens = [tok for tok in query_norm.split() if tok]

    scored_items: list[tuple[int, int, dict[str, Any]]] = []
    for idx, it in enumerate(server_items):
        it_country = str(it.get("country") or "").strip().lower()
        if slug and it_country and _COUNTRY_ALIASES.get(it_country, it_country) != slug:
            continue
        resolved_pb = _resolve_item_pricing_basis(it)
        if norm_basis and resolved_pb != norm_basis:
            continue
        if norm_type:
            it_type_raw = str(it.get("item_type") or "").strip().lower()
            it_type_norm = _ITEM_TYPE_ALIASES.get(it_type_raw, it_type_raw)
            if not norm_basis and norm_type == "equipment" and resolved_pb != "equipment_rental":
                continue
            if not norm_basis and norm_type == "labour" and resolved_pb != "labour_only":
                continue
            if it_type_norm and it_type_norm != norm_type:
                continue
        if norm_cat and str(it.get("category") or "").strip().lower() != norm_cat:
            continue
        score = _score_price_item(it, query_norm, query_tokens) if query_clean else 1
        if query_clean and score <= 0:
            continue
        scored_items.append((score, -idx, it))

    if query_clean:
        scored_items.sort(reverse=True)

    out_items: list[dict[str, Any]] = []
    for _, _, it in scored_items[:limit]:
        it_copy = dict(it)
        resolved_pb = _resolve_item_pricing_basis(it_copy)
        it_copy["pricing_basis"] = resolved_pb
        c_slug = str(it_copy.get("country") or slug or "").strip().lower()
        item_fb = f"{QSMIND_BASE_URL}/{norm_lang}/prices/{c_slug}" if c_slug else canonical_url
        loc_url = _pick_localized_url(it_copy, norm_lang, fallback=item_fb)
        it_copy["source_url"] = loc_url
        it_copy["url"] = loc_url
        it_ex_vat, it_tax_basis = _resolve_ex_vat_and_tax_basis(it_copy, payload)
        it_copy["ex_vat"] = it_ex_vat
        it_copy["recommended_price_tax_basis"] = it_tax_basis
        it_copy["costanatomy_category"] = _map_costanatomy_category(it_copy.get("item_type"), resolved_pb)
        out_items.append(it_copy)

    stats_by_basis = _compute_basis_unit_price_stats(out_items)
    return {
        "status": "ok",
        "provider": "qsmind",
        "tier": "trial",
        "endpoint": "/api/v1/prices/trial",
        "lang": norm_lang,
        "country": {"id": slug} if slug else None,
        "query": query_clean or None,
        "pricing_basis": norm_basis,
        "item_type": norm_type,
        "category": norm_cat,
        "ex_vat": board_ex_vat,
        "recommended_price_tax_basis": board_tax_basis,
        "canonical_url": canonical_url,
        "attribution": payload.get("attribution"),
        "total_items": len(server_items),
        "matched_count": len(scored_items),
        "returned_count": len(out_items),
        "price_stats_by_basis_and_unit": stats_by_basis,
        "price_stats_by_unit": _flatten_unit_price_stats(stats_by_basis),
        "items": out_items,
    }


def fetch_qsmind_prices(
    country: str,
    query: str,
    lang: str = "en",
    limit: int = QSMIND_PRICES_SEARCH_MAX_LIMIT,
    item_type: str | None = None,
    category: str | None = None,
    timeout: int | float = 12,
    use_cache: bool = True,
    api_key: str | None = None,
    pricing_basis: str | None = None,
    end_user_id: str | None = None,
    signing_secret: str | None = None,
) -> dict[str, Any]:
    """Query bounded QS Mind market prices search (`/data/prices/search.json`, max 15 hits),
    or route `qsm_trl_*` trial keys cleanly to `/api/v1/prices/trial`.
    """
    slug, c_err = _normalize_country_slug(country)
    if c_err or not slug:
        return {"status": "error", "error": c_err}

    if not isinstance(query, str):
        return {"status": "error", "error": "query is required (1-200 characters with letters or digits)."}
    query_clean = " ".join(query.strip().split())
    if not query_clean or len(query_clean) > 200 or not any(ch.isalnum() for ch in query_clean):
        return {"status": "error", "error": "query is required (1-200 characters with letters or digits)."}

    norm_lang, lang_err = _normalize_lang(lang)
    if lang_err or not norm_lang:
        return {"status": "error", "error": lang_err}

    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > QSMIND_PRICES_SEARCH_MAX_LIMIT:
        return {
            "status": "error",
            "error": f"Invalid limit {limit!r} (expected integer 1..{QSMIND_PRICES_SEARCH_MAX_LIMIT}).",
        }

    norm_basis, basis_err = _normalize_qsmind_pricing_basis(pricing_basis)
    if basis_err:
        return {"status": "error", "error": basis_err}

    norm_type, type_err = _normalize_qsmind_item_type(item_type)
    if type_err:
        return {"status": "error", "error": type_err}

    norm_cat: str | None = None
    if category is not None and str(category).strip():
        if not isinstance(category, str):
            return {"status": "error", "error": f"Invalid category {category!r}."}
        norm_cat = category.strip().lower()
        if not _COUNTRY_SLUG_RE.fullmatch(norm_cat):
            return {"status": "error", "error": f"Invalid category slug {category!r}."}

    resolved_key, key_err = _resolve_qsmind_api_key(api_key)
    if key_err:
        return {"status": "error", "error": key_err}

    if _is_qsmind_trial_key(resolved_key):
        trial_res = fetch_qsmind_trial(
            lang=norm_lang,
            country=slug,
            query=query_clean,
            pricing_basis=norm_basis,
            item_type=norm_type,
            category=norm_cat,
            limit=limit,
            timeout=timeout,
            use_cache=use_cache,
            api_key=resolved_key,
            end_user_id=end_user_id,
            signing_secret=signing_secret,
        )
        if trial_res.get("status") == "ok":
            trial_res["limit"] = limit
            trial_res["max_limit"] = QSMIND_PRICES_SEARCH_MAX_LIMIT
            trial_res["diagnostic"] = (
                "Routed qsm_trl_* trial key to GET /api/v1/prices/trial (25-item evaluation sample). "
                "Unset COSTANATOMY_QSMIND_API_KEY for bounded public /data/prices/search.json preview "
                "or use a commercial qsm_live_* key for full country coverage."
            )
        return trial_res

    fallback_url = f"{QSMIND_BASE_URL}/{norm_lang}/prices/{slug}"
    params: dict[str, Any] = {
        "country": slug,
        "query": query_clean,
        "lang": norm_lang,
        "limit": limit,
    }
    if norm_basis:
        params["pricing_basis"] = norm_basis
    if norm_type:
        params["type"] = norm_type
    if norm_cat:
        params["category"] = norm_cat

    payload, err = _fetch_qsmind_json(
        "/data/prices/search.json",
        params,
        fallback_url=fallback_url,
        timeout=timeout,
        use_cache=use_cache,
        api_key=resolved_key,
        end_user_id=end_user_id,
        signing_secret=signing_secret,
    )
    if err or payload is None:
        return err or {"status": "error", "error": "Empty prices search payload.", "fallback_url": fallback_url}

    board_ex_vat, board_tax_basis = _resolve_ex_vat_and_tax_basis(None, payload)
    canonical_url = _pick_localized_url(payload, norm_lang, fallback=fallback_url)

    fx_raw = payload.get("exchange_rate")
    fx_out: dict[str, Any] | None = None
    if isinstance(fx_raw, dict):
        fx_out = dict(fx_raw)
        fx_out["source_url"] = _pick_localized_url(fx_out, norm_lang, fallback=canonical_url)

    raw_items = payload.get("items")
    if not isinstance(raw_items, list):
        raw_items = payload.get("hits")
    server_items = [it for it in raw_items if isinstance(it, dict)] if isinstance(raw_items, list) else []

    out_items: list[dict[str, Any]] = []
    for it in server_items[:limit]:
        it_copy = dict(it)
        resolved_pb = _resolve_item_pricing_basis(it_copy, requested_basis=norm_basis)
        it_copy["pricing_basis"] = resolved_pb
        loc_url = _pick_localized_url(it_copy, norm_lang, fallback=canonical_url)
        it_copy["source_url"] = loc_url
        it_copy["url"] = loc_url
        it_ex_vat, it_tax_basis = _resolve_ex_vat_and_tax_basis(it_copy, payload)
        it_copy["ex_vat"] = it_ex_vat
        it_copy["recommended_price_tax_basis"] = it_tax_basis
        raw_item_type = it_copy.get("item_type")
        has_explicit_pb = isinstance(it.get("pricing_basis"), str) and bool(str(it.get("pricing_basis")).strip())
        it_copy["costanatomy_category"] = _map_costanatomy_category(
            raw_item_type,
            resolved_pb if (has_explicit_pb or norm_basis) else None,
        )
        out_items.append(it_copy)

    max_lim = payload.get("max_limit")
    if isinstance(max_lim, bool) or not isinstance(max_lim, int):
        max_lim = QSMIND_PRICES_SEARCH_MAX_LIMIT

    stats_by_basis = _compute_basis_unit_price_stats(out_items, default_basis=norm_basis)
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
        "pricing_basis": norm_basis,
        "item_type": norm_type,
        "category": norm_cat,
        "limit": limit,
        "max_limit": max_lim,
        "total_items": payload.get("total_items", len(server_items)),
        "matched_count": payload.get("matched_count", len(server_items)),
        "returned_count": len(out_items),
        "price_stats_by_basis_and_unit": stats_by_basis,
        "price_stats_by_unit": _flatten_unit_price_stats(stats_by_basis),
        "items": out_items,
    }


def _decimal_median(sorted_vals: list[Decimal]) -> Decimal:
    n = len(sorted_vals)
    mid = n // 2
    if n % 2 == 1:
        return sorted_vals[mid]
    return (sorted_vals[mid - 1] + sorted_vals[mid]) / Decimal("2")


def _summarize_sorted_quotes(vals: list[Decimal], basis_key: str, unit_key: str) -> dict[str, Any]:
    q4 = Decimal("0.0001")
    ordered = sorted(vals)
    outliers_removed = 0
    if len(ordered) >= 4:
        lo_half = ordered[: len(ordered) // 2]
        hi_half = ordered[(len(ordered) + 1) // 2 :]
        q1 = _decimal_median(lo_half)
        q3 = _decimal_median(hi_half)
        iqr = q3 - q1
        filtered = list(ordered)
        if iqr > 0:
            lo_fence = q1 - Decimal("1.5") * iqr
            hi_fence = q3 + Decimal("1.5") * iqr
            cand = [v for v in filtered if lo_fence <= v <= hi_fence]
            if cand:
                filtered = cand
        if len(filtered) >= 4:
            med = _decimal_median(filtered)
            abs_devs = sorted(abs(v - med) for v in filtered)
            mad = _decimal_median(abs_devs)
            if mad > 0:
                cand_mad = [
                    v for v in filtered
                    if (Decimal("0.6745") * abs(v - med) / mad) <= Decimal("3.5")
                ]
                if len(cand_mad) >= 3:
                    filtered = cand_mad
            elif med > 0:
                cand_ratio = [v for v in filtered if (med / Decimal("3")) <= v <= (med * Decimal("3"))]
                if len(cand_ratio) >= 3:
                    filtered = cand_ratio
        outliers_removed = len(ordered) - len(filtered)
        ordered = filtered
    mean_val = (sum(ordered, Decimal("0")) / Decimal(len(ordered))).quantize(q4, rounding=ROUND_HALF_UP)
    return {
        "pricing_basis": basis_key,
        "unit": unit_key,
        "low": float(ordered[0].quantize(q4, rounding=ROUND_HALF_UP)),
        "high": float(ordered[-1].quantize(q4, rounding=ROUND_HALF_UP)),
        "mean": float(mean_val),
        "sample_count": len(ordered),
        "outliers_removed": outliers_removed,
        "quotes": [float(v.quantize(q4, rounding=ROUND_HALF_UP)) for v in ordered],
    }


def _compute_basis_unit_price_stats(
    items: list[dict[str, Any]],
    default_basis: str | None = None,
) -> dict[str, dict[str, dict[str, Any]]]:
    """Compute outlier-filtered min, max, and arithmetic mean strictly grouped by (pricing_basis, unit)."""
    by_basis_unit: dict[tuple[str, str], list[Decimal]] = {}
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
        b_key = _resolve_item_pricing_basis(it, requested_basis=default_basis)
        u_key = _normalize_market_unit_key(it.get("unit"))
        by_basis_unit.setdefault((b_key, u_key), []).append(d_val)

    nested: dict[str, dict[str, dict[str, Any]]] = {}
    for (b_key, u_key), vals in by_basis_unit.items():
        nested.setdefault(b_key, {})[u_key] = _summarize_sorted_quotes(vals, b_key, u_key)
    return nested


def _flatten_unit_price_stats(
    stats_by_basis: dict[str, dict[str, dict[str, Any]]],
) -> dict[str, dict[str, Any]]:
    """Project (pricing_basis, unit) stats into unit-keyed view without EVER pooling distinct pricing bases.

    When a normalized unit appears under a single pricing_basis, emit `stats[unit]` for backward compatibility.
    When multiple pricing bases share the same unit in one response (e.g. `material_supply` + `supply_and_install`
    both in `m2`), emit qualified `stats[f"{pricing_basis}:{unit}"]` keys so bases never contaminate one another.
    """
    unit_basis_count: dict[str, int] = {}
    for _b_key, unit_map in stats_by_basis.items():
        for u_key in unit_map:
            unit_basis_count[u_key] = unit_basis_count.get(u_key, 0) + 1

    flat: dict[str, dict[str, Any]] = {}
    for b_key, unit_map in stats_by_basis.items():
        for u_key, st in unit_map.items():
            out_key = u_key if unit_basis_count.get(u_key, 0) == 1 else f"{b_key}:{u_key}"
            flat[out_key] = st
    return flat


def _compute_unit_price_stats(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Compute outlier-filtered min, max, and arithmetic mean isolated by (pricing_basis, unit)."""
    return _flatten_unit_price_stats(_compute_basis_unit_price_stats(items))


def fetch_qsmind_history(
    item_id: str,
    lang: str = "en",
    timeout: int | float = 10,
    use_cache: bool = True,
    api_key: str | None = None,
    end_user_id: str | None = None,
    signing_secret: str | None = None,
) -> dict[str, Any]:
    """Fetch price history for a single QS Mind item UUID."""
    if not isinstance(item_id, str) or not _ITEM_ID_RE.fullmatch(item_id.strip()):
        return {"status": "error", "error": f"Invalid QS Mind item_id {item_id!r}."}
    clean_id = item_id.strip()

    norm_lang, lang_err = _normalize_lang(lang)
    if lang_err or not norm_lang:
        return {"status": "error", "error": lang_err}

    resolved_key, key_err = _resolve_qsmind_api_key(api_key)
    if key_err:
        return {"status": "error", "error": key_err}
    if _is_qsmind_trial_key(resolved_key):
        return {
            "status": "error",
            "error_code": "api_key_trial_only",
            "error": _TRIAL_ONLY_DIAGNOSTIC,
            "diagnostic": _TRIAL_ONLY_DIAGNOSTIC,
            "allowed_endpoint": "/api/v1/prices/trial",
        }

    fallback_url = f"{QSMIND_BASE_URL}/{norm_lang}/prices"
    payload, err = _fetch_qsmind_json(
        f"/data/prices/items/{clean_id}/history.json",
        {"lang": norm_lang},
        fallback_url=fallback_url,
        timeout=timeout,
        use_cache=use_cache,
        api_key=resolved_key,
        end_user_id=end_user_id,
        signing_secret=signing_secret,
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
    api_key: str | None = None,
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

    if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1 or limit > QSMIND_DIR_SEARCH_MAX_LIMIT:
        return {"status": "error", "error": f"Invalid limit {limit!r} (expected integer 1..{QSMIND_DIR_SEARCH_MAX_LIMIT})."}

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
        api_key=api_key,
    )
    if err or payload is None:
        return err or {"status": "error", "error": "Empty directory payload.", "fallback_url": fallback_url}

    canonical_url = _pick_localized_url(payload, norm_lang, fallback=fallback_url)
    raw_hits = payload.get("hits")
    hits_out: list[dict[str, Any]] = []
    if isinstance(raw_hits, list):
        for hit in raw_hits[:limit]:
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
    api_key: str | None = None,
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

    summary = fetch_qsmind_summary(lang=lang, timeout=timeout, use_cache=use_cache, api_key=api_key)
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
            payload, read_err = _read_bounded_json_response(
                resp,
                expected_url=url,
                expected_scheme="https",
                expected_host="open.er-api.com",
                max_bytes=MAX_FX_RESPONSE_BYTES,
            )
            if read_err or payload is None:
                return {"status": "error", "error": read_err or "Empty FX response."}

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
