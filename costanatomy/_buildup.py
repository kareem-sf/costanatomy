"""First-principles rate build-up, market range/mean survey, RTL detection,
step-by-step equation generator, and deterministic verification gate for CostAnatomy.

Zero external dependencies (100% Python 3 Standard Library).
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
import re
from typing import Any, Callable


VALID_BUILDUP_TYPES = {
    "crew_productivity",
    "equipment_productivity",
    "reuses",
    "freight_trip",
    "worker_allowance",
    "overtime_shift",
}
VALID_BASIS_UNITS = {"boq", "engineering"}

PILLAR_DEFS: dict[int, dict[str, str]] = {
    1: {
        "title_ar": "المحور الأول: الخامات الأساسية ونولون النقل والتعتيق والتشوين",
        "title_en": "Pillar 1: Core Materials, Freight & Site Handling",
    },
    2: {
        "title_ar": "المحور الثاني: إكسسوارات ومستهلكات التثبيت والربط واللحام",
        "title_en": "Pillar 2: Trade Fixings, Fasteners & Joint Accessories",
    },
    3: {
        "title_ar": "المحور الثالث: معدات التنفيذ والدمك والمعالجة واختبارات المعمل ونقل العدة",
        "title_en": "Pillar 3: Execution Plant, Curing, Lab QC & Gear Mobilization",
    },
    4: {
        "title_ar": "المحور الرابع: أجور الطواقم محمّلة بالسكن والمواصلات والإعاشة والعدد ومعامل وقت الموقع",
        "title_en": "Pillar 4: Fully Burdened Crew Wages, Housing, Transport, Subsistence, PPE & Site Hours",
    },
    5: {
        "title_ar": "المحور الخامس: السهرات والعمل خارج مواعيد العميل والإنارة الليلية والإشراف والمساحة",
        "title_en": "Pillar 5: Off-Hours / Overtime, Night Lighting, Direct Supervision & Surveying",
    },
    6: {
        "title_ar": "المحور السادس: الأعباء النظامية والتمويلية وهامش مقاول الباطن",
        "title_en": "Pillar 6: Statutory Levies, Retention Financing & Subcontractor Margin",
    },
}


def resolve_loss_breakdown(
    comp: dict[str, Any],
    cid: str,
    parse_dec: Callable[..., Decimal],
    parse_str: Callable[..., str],
    error_cls: type[Exception],
    fast_mode: bool = False,
) -> tuple[list[Decimal] | None, list[dict[str, Any]]]:
    """Parse optional physical loss_breakdown [{'reason': '...', 'pct': 0.02}] into Decimal list and metadata."""
    raw_lb = comp.get("loss_breakdown")
    if raw_lb is None:
        return None, []
    if not isinstance(raw_lb, list):
        raise error_cls(f"Component '{cid}' field 'loss_breakdown' must be a list of objects.")
    pcts: list[Decimal] = []
    meta: list[dict[str, Any]] = []
    for idx, entry in enumerate(raw_lb):
        if not isinstance(entry, dict):
            raise error_cls(f"Component '{cid}' loss_breakdown[{idx}] must be an object.")
        if entry.get("pct") is None:
            raise error_cls(f"Component '{cid}' loss_breakdown[{idx}] requires numeric 'pct'.")
        p_val = parse_dec(entry.get("pct"), f"{cid}.loss_breakdown[{idx}].pct")
        if p_val < 0 or p_val >= Decimal("1"):
            raise error_cls(f"Component '{cid}' loss_breakdown[{idx}].pct must be in [0, 1), got {p_val}.")
        reason = "" if fast_mode else parse_str(entry.get("reason"), f"{cid}.loss_breakdown[{idx}].reason", "").strip()
        if p_val > 0:
            pcts.append(p_val)
        if not fast_mode:
            meta.append({"reason": reason, "pct": float(p_val)})
    return pcts, meta

_ARABIC_CHAR_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")


def contains_arabic(text: Any) -> bool:
    if not text:
        return False
    return bool(_ARABIC_CHAR_RE.search(str(text)))


def detect_rtl_and_lang(project: dict[str, Any], stages: list[dict[str, Any]]) -> tuple[bool, str]:
    """Detect output direction and UI language.

    Rule:
      - Pure Arabic or Mixed (Arabic + English) -> RTL, 'ar'
      - Pure 100% English -> LTR, 'en'
    """
    explicit_lang = str(project.get("language") or "").strip().lower()
    if explicit_lang == "ar":
        return True, "ar"

    blobs: list[str] = [
        str(project.get("item_name") or ""),
        str(project.get("location") or ""),
        str(project.get("specification_summary") or ""),
        str(project.get("asker_role") or ""),
    ]
    for st in stages:
        if not isinstance(st, dict):
            continue
        blobs.append(str(st.get("name") or ""))
        blobs.append(str(st.get("actor") or ""))
        raw_comps = st.get("components")
        for comp in (raw_comps if isinstance(raw_comps, list) else []):
            if isinstance(comp, dict):
                blobs.append(str(comp.get("name") or ""))
                blobs.append(str(comp.get("notes") or ""))
                bu = comp.get("buildup")
                if isinstance(bu, dict):
                    raw_crew = bu.get("crew")
                    for m in (raw_crew if isinstance(raw_crew, list) else []):
                        if isinstance(m, dict):
                            blobs.append(str(m.get("role") or ""))

    if contains_arabic(" ".join(blobs)):
        return True, "ar"
    return False, "en"


LRM = "\u200e"
RLM = "\u200f"

AR_CURRENCY_LABELS: dict[str, str] = {
    "EGP": "ج.م",
    "SAR": "ر.س",
    "AED": "د.إ",
    "KWD": "د.ك",
    "QAR": "ر.ق",
    "OMR": "ر.ع",
    "BHD": "د.ب",
    "JOD": "د.أ",
    "IQD": "د.ع",
    "LBP": "ل.ل",
    "MAD": "د.م",
    "TND": "د.ت",
    "DZD": "د.ج",
    "LYD": "د.ل",
    "SDG": "ج.س",
    "SYP": "ل.س",
    "YER": "ر.ي",
    "USD": "دولار",
    "EUR": "يورو",
    "GBP": "جنيه إسترليني",
}

_UNIT_MAP_AR: dict[str, str] = {
    "m3": "م³",
    "m^3": "م³",
    "cbm": "م³",
    "م3": "م³",
    "م^3": "م³",
    "م³": "م³",
    "متر مكعب": "م³",
    "m2": "م²",
    "m^2": "م²",
    "sqm": "م²",
    "م2": "م²",
    "م^2": "م²",
    "م²": "م²",
    "متر مربع": "م²",
    "متر مسطح": "م²",
    "cm3": "سم³",
    "سم3": "سم³",
    "سم³": "سم³",
    "cm2": "سم²",
    "سم2": "سم²",
    "سم²": "سم²",
    "mm3": "مم³",
    "مم3": "مم³",
    "مم³": "مم³",
    "mm2": "مم²",
    "مم2": "مم²",
    "مم²": "مم²",
    "m": "م",
    "م": "م",
    "lm": "م.ط",
    "م.ط": "م.ط",
    "متر طولي": "م.ط",
    "ton": "طن",
    "tons": "طن",
    "tonne": "طن",
    "tonnes": "طن",
    "metric ton": "طن",
    "mt": "طن",
    "t": "طن",
    "طن": "طن",
    "kg": "كجم",
    "kgs": "كجم",
    "kilo": "كجم",
    "كجم": "كجم",
    "كيلو": "كجم",
    "كيلوجرام": "كجم",
    "g": "جم",
    "جم": "جم",
    "l": "لتر",
    "lt": "لتر",
    "ltr": "لتر",
    "liter": "لتر",
    "litre": "لتر",
    "liters": "لتر",
    "لتر": "لتر",
    "day": "يوم",
    "days": "يوم",
    "d": "يوم",
    "يوم": "يوم",
    "يومية": "يوم",
    "hr": "ساعة",
    "hour": "ساعة",
    "hours": "ساعة",
    "ساعة": "ساعة",
    "month": "شهر",
    "months": "شهر",
    "شهر": "شهر",
    "week": "أسبوع",
    "weeks": "أسبوع",
    "أسبوع": "أسبوع",
    "crew-day": "يومية طاقم",
    "equip-day": "يومية معدة",
    "person-day": "فرد لكل يوم",
    "فرد/يوم": "فرد لكل يوم",
    "lot": "مقطوعية",
    "ls": "مقطوعية",
    "lump sum": "مقطوعية",
    "مقطوعية": "مقطوعية",
    "trip": "نقلة",
    "load": "نقلة",
    "نقلة": "نقلة",
    "pcs": "قطعة",
    "pc": "قطعة",
    "piece": "قطعة",
    "pieces": "قطعة",
    "قطعة": "قطعة",
    "عدد": "قطعة",
    "point": "نقطة",
    "نقطة": "نقطة",
    "roll": "لفة",
    "rolls": "لفة",
    "لفة": "لفة",
    "رول": "لفة",
    "bag": "شيكارة",
    "bags": "شيكارة",
    "sack": "شيكارة",
    "شيكارة": "شيكارة",
    "pail": "بستلة",
    "bucket": "بستلة",
    "بستلة": "بستلة",
    "جردل": "بستلة",
    "gallon": "جالون",
    "جالون": "جالون",
    "drum": "برميل",
    "برميل": "برميل",
    "can": "علبة",
    "علبة": "علبة",
    "pack": "عبوة",
    "عبوة": "عبوة",
    "box": "كرتونة",
    "carton": "كرتونة",
    "كرتونة": "كرتونة",
    "bundle": "ربطة",
    "ربطة": "ربطة",
    "pallet": "بالتة",
    "بالتة": "بالتة",
    "sheet": "لوح",
    "board": "لوح",
    "لوح": "لوح",
    "bar": "سيخ",
    "سيخ": "سيخ",
    "1000 bricks": "ألف طوبة",
    "1000 blocks": "ألف طوبة",
    "ألف طوبة": "ألف طوبة",
    "kit": "طقم",
    "set": "طقم",
    "طقم": "طقم",
    "shift": "وردية",
    "وردية": "وردية",
    "meal": "وجبة",
    "وجبة": "وجبة",
    "test": "اختبار",
    "اختبار": "اختبار",
    "متر": "م",
}

_UNIT_MAP_EN: dict[str, str] = {
    "m3": "m³",
    "m^3": "m³",
    "م3": "m³",
    "م^3": "m³",
    "م³": "m³",
    "متر مكعب": "m³",
    "m2": "m²",
    "m^2": "m²",
    "م2": "m²",
    "م^2": "m²",
    "م²": "m²",
    "متر مربع": "m²",
    "متر مسطح": "m²",
    "cm3": "cm³",
    "سم3": "cm³",
    "سم³": "cm³",
    "cm2": "cm²",
    "سم2": "cm²",
    "سم²": "cm²",
    "mm3": "mm³",
    "مم3": "mm³",
    "مم³": "mm³",
    "mm2": "mm²",
    "مم2": "mm²",
    "مم²": "mm²",
    "م": "m",
    "متر": "m",
    "م.ط": "lm",
    "متر طولي": "lm",
    "طن": "ton",
    "tonne": "ton",
    "tonnes": "ton",
    "metric ton": "ton",
    "mt": "ton",
    "cbm": "m³",
    "sqm": "m²",
    "كجم": "kg",
    "كيلو": "kg",
    "كيلوجرام": "kg",
    "جم": "g",
    "لتر": "L",
    "يوم": "day",
    "يومية": "day",
    "ساعة": "hr",
    "شهر": "month",
    "أسبوع": "week",
    "مقطوعية": "lot",
    "نقلة": "trip",
    "قطعة": "pc",
    "عدد": "pc",
    "نقطة": "pt",
    "فرد/يوم": "person-day",
    "لفة": "roll",
    "رول": "roll",
    "شيكارة": "bag",
    "بستلة": "pail",
    "جردل": "pail",
    "جالون": "gallon",
    "برميل": "drum",
    "علبة": "can",
    "عبوة": "pack",
    "كرتونة": "box",
    "ربطة": "bundle",
    "بالتة": "pallet",
    "لوح": "sheet",
    "سيخ": "bar",
    "ألف طوبة": "1000 bricks",
    "طقم": "kit",
    "وردية": "shift",
    "وجبة": "meal",
    "اختبار": "test",
}

_DIGIT_OR_LATIN_SLASH_AR_RE = re.compile(r"([0-9A-Za-z%])\s*/\s*([\u0600-\u06FF])")
_RTL_MATH_OP_RE = re.compile(r"([\[\(\]\)]|[+\-×÷=])")


def sanitize_rtl_text(text: Any) -> str:
    """Normalize Arabic superscripts (م³, م², سم², مم²) and prevent Bidi slash flips like '42.5/م3'."""
    if text is None:
        return ""
    out = str(text).replace("\u2014", "-")
    out = re.sub(r"(?<![\w])مم3(?![\w])", "مم³", out)
    out = re.sub(r"(?<![\w])سم3(?![\w])", "سم³", out)
    out = re.sub(r"(?<![\w])مم2(?![\w])", "مم²", out)
    out = re.sub(r"(?<![\w])سم2(?![\w])", "سم²", out)
    out = re.sub(r"(?<![\w])م3(?![\w])", "م³", out)
    out = re.sub(r"(?<![\w])م2(?![\w])", "م²", out)
    out = _DIGIT_OR_LATIN_SLASH_AR_RE.sub(r"\1 لكل \2", out)
    return out


def format_currency_label(cur: str, is_rtl: bool) -> str:
    code = str(cur or "").strip().upper()
    if not code or code == "-":
        return "-"
    if is_rtl:
        return AR_CURRENCY_LABELS.get(code, f"{LRM}{code}{LRM}")
    return code


def format_unit_label(unit: str, is_rtl: bool) -> str:
    raw = str(unit or "").strip()
    if not raw:
        return ""
    if "/" in raw:
        parts = [p.strip() for p in raw.split("/") if p.strip()]
        if len(parts) == 2:
            lhs = format_unit_label(parts[0], is_rtl)
            rhs = format_unit_label(parts[1], is_rtl)
            return f"{lhs} لكل {rhs}" if is_rtl else f"{lhs}/{rhs}"
    key = raw.lower()
    if is_rtl:
        mapped = _UNIT_MAP_AR.get(key, _UNIT_MAP_AR.get(raw))
        if mapped:
            return mapped
        return sanitize_rtl_text(raw) if contains_arabic(raw) else f"{LRM}{raw}{LRM}"
    mapped_en = _UNIT_MAP_EN.get(key, _UNIT_MAP_EN.get(raw))
    return mapped_en if mapped_en else raw


def format_rate_unit_label(cur: str, unit: str, is_rtl: bool) -> str:
    c_lbl = format_currency_label(cur, is_rtl)
    u_lbl = format_unit_label(unit, is_rtl)
    if not u_lbl:
        return c_lbl
    return f"{c_lbl} لكل {u_lbl}" if is_rtl else f"{c_lbl}/{u_lbl}"


def wrap_ltr_math(formula: str) -> str:
    """Wrap a pure-numeric/ISO token in LRM guards so UAX #9 Rule W7 forces LTR token order."""
    clean = str(formula or "").strip()
    if contains_arabic(clean):
        raise ValueError(f"Bidi violation: Arabic characters are forbidden inside pure math formula: {clean!r}")
    return f"{LRM}{clean}{LRM}"


def wrap_rtl_math(formula: str) -> str:
    """Force a pure-numeric/operator equation to flow 100% Right-to-Left (even inside LTR <code> tags).

    Each numeric token's digits stay standard left-to-right (e.g. 3,232.72, 6%), while operators and
    mirrored brackets flow right-to-left so the equation starts on the right with the first operand
    and ends on the left with '= <result>', directly adjacent to the Arabic unit.
    """
    clean = str(formula or "").strip()
    if contains_arabic(clean):
        raise ValueError(f"Bidi violation: Arabic characters are forbidden inside pure math formula: {clean!r}")
    if not clean:
        return ""
    guarded = _RTL_MATH_OP_RE.sub(lambda m: f"{RLM}{m.group(1)}{RLM}", clean)
    return f"{RLM}{guarded}{RLM}"


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _q4(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def _q12(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.000000000001"), rounding=ROUND_HALF_UP)


def _fmt_num(val: float | Decimal, max_dec: int = 4) -> str:
    d = Decimal(str(val))
    if max_dec == 2:
        return f"{float(_q2(d)):,.2f}"
    q = _q4(d)
    txt = f"{float(q):,.4f}"
    if "." in txt:
        txt = txt.rstrip("0").rstrip(".")
    return txt



def parse_quote_survey(
    quotes_raw: Any,
    range_raw: Any,
    fallback_cost: Decimal,
    field_prefix: str,
    parse_dec: Callable[..., Decimal],
    error_cls: type[Exception],
    is_regulated_flag: bool = False,
) -> tuple[list[Decimal], Decimal, Decimal, Decimal, bool]:
    """Parse market_quotes or price_range into (quotes, low, high, mean, is_fixed)."""
    quotes: list[Decimal] = []
    if quotes_raw is not None:
        if not isinstance(quotes_raw, list) or len(quotes_raw) == 0:
            raise error_cls(f"{field_prefix}.market_quotes must be a non-empty list of numbers.")
        for idx, item in enumerate(quotes_raw):
            v = parse_dec(item, f"{field_prefix}.market_quotes[{idx}]")
            if v < 0:
                raise error_cls(f"{field_prefix}.market_quotes[{idx}] cannot be negative.")
            quotes.append(_q4(v))
    elif range_raw is not None:
        if not isinstance(range_raw, dict):
            raise error_cls(f"{field_prefix}.price_range must be an object.")
        if range_raw.get("quotes") is not None:
            raw_q = range_raw["quotes"]
            if not isinstance(raw_q, list) or len(raw_q) == 0:
                raise error_cls(f"{field_prefix}.price_range.quotes must be a non-empty list.")
            for idx, item in enumerate(raw_q):
                v = parse_dec(item, f"{field_prefix}.price_range.quotes[{idx}]")
                if v < 0:
                    raise error_cls(f"{field_prefix}.price_range.quotes[{idx}] cannot be negative.")
                quotes.append(_q4(v))
        else:
            if range_raw.get("low") is None or range_raw.get("high") is None:
                raise error_cls(f"{field_prefix}.price_range requires 'low' and 'high' (or 'quotes').")
            lo = _q4(parse_dec(range_raw["low"], f"{field_prefix}.price_range.low"))
            hi = _q4(parse_dec(range_raw["high"], f"{field_prefix}.price_range.high"))
            if lo < 0 or hi < 0 or hi < lo:
                raise error_cls(f"{field_prefix}.price_range must satisfy 0 <= low <= high.")
            quotes = [lo] if lo == hi else [lo, hi]

    if quotes:
        low_d = min(quotes)
        high_d = max(quotes)
        mean_d = _q12(sum(quotes, Decimal("0")) / Decimal(len(quotes)))
        is_fixed = bool(is_regulated_flag or (len(quotes) == 1 and low_d == high_d))
        return quotes, low_d, high_d, mean_d, is_fixed

    fb = _q4(fallback_cost)
    return [fb], fb, fb, fb, True


def resolve_component_buildup(
    comp: dict[str, Any],
    cid: str,
    item_unit: str,
    eng_unit: str,
    eng_to_boq: Decimal,
    cost_basis: str,
    parse_dec: Callable[..., Decimal],
    parse_str: Callable[..., str],
    validate_url: Callable[[Any, str], str],
    validate_date: Callable[[Any, str], tuple[str, Any]],
    error_cls: type[Exception],
    fast_mode: bool = False,
) -> dict[str, Any]:
    """Deterministically resolve primary rate build-up, market quotes/mean, and engineering-to-BOQ unit scaling."""
    raw_basis_unit = comp.get("basis_unit")
    if raw_basis_unit is None:
        basis_unit = "boq"
    else:
        basis_unit = parse_str(raw_basis_unit, f"{cid}.basis_unit").strip().lower() or "boq"
        if basis_unit not in VALID_BASIS_UNITS:
            raise error_cls(f"Component '{cid}' invalid basis_unit '{raw_basis_unit}'. Expected {sorted(VALID_BASIS_UNITS)}.")

    explicit_uc_present = comp.get("unit_cost") is not None or comp.get("unit_price") is not None
    raw_uc_val = comp.get("unit_cost") if comp.get("unit_cost") is not None else comp.get("unit_price", 0)
    explicit_uc = parse_dec(raw_uc_val, f"{cid}.unit_cost", default=Decimal("0")) if explicit_uc_present else Decimal("0")
    if explicit_uc < 0:
        raise error_cls(f"Component '{cid}' unit_cost cannot be negative.")

    is_reg = bool(comp.get("is_regulated_tariff", False))
    buildup_cfg = comp.get("buildup")
    non_mean_override = False

    if buildup_cfg is None:
        raw_q_val = comp.get("quantity_per_unit") if comp.get("quantity_per_unit") is not None else comp.get("quantity")
        raw_qty_in = parse_dec(raw_q_val, f"{cid}.quantity_per_unit", default=Decimal("1"))
        if raw_qty_in < 0:
            raise error_cls(f"Component '{cid}' quantity_per_unit cannot be negative.")

        quotes, low_d, high_d, mean_d, is_fixed = parse_quote_survey(
            comp.get("market_quotes"),
            comp.get("price_range"),
            explicit_uc,
            cid,
            parse_dec,
            error_cls,
            is_regulated_flag=is_reg,
        )
        has_survey = comp.get("market_quotes") is not None or comp.get("price_range") is not None
        if explicit_uc_present:
            raw_unit_cost = explicit_uc
            if not fast_mode and has_survey and len(quotes) > 1 and abs(raw_unit_cost - mean_d) > Decimal("0.02"):
                non_mean_override = True
        else:
            raw_unit_cost = mean_d if has_survey else Decimal("0")

        if cost_basis == "per_unit" and basis_unit == "engineering":
            boq_raw_qty = raw_qty_in * eng_to_boq
            eng_raw_qty = raw_qty_in
        else:
            boq_raw_qty = raw_qty_in
            eng_raw_qty = (raw_qty_in / eng_to_boq) if cost_basis == "per_unit" else raw_qty_in

        unit_str = parse_str(comp.get("unit"), f"{cid}.unit", item_unit).strip() or item_unit
        return {
            "basis_unit": basis_unit,
            "boq_raw_qty": boq_raw_qty,
            "eng_raw_qty": eng_raw_qty,
            "raw_unit_cost": raw_unit_cost,
            "low_unit_cost": low_d,
            "high_unit_cost": high_d,
            "mean_unit_cost": mean_d,
            "quotes": quotes,
            "is_fixed": is_fixed,
            "non_mean_override": non_mean_override,
            "unit": unit_str,
            "buildup_meta": None,
        }

    if not isinstance(buildup_cfg, dict):
        raise error_cls(f"Component '{cid}' field 'buildup' must be an object.")

    b_type = parse_str(buildup_cfg.get("type"), f"{cid}.buildup.type", "").strip().lower()
    if b_type not in VALID_BUILDUP_TYPES:
        raise error_cls(f"Component '{cid}' invalid buildup.type '{b_type}'. Expected {sorted(VALID_BUILDUP_TYPES)}.")

    out_unit_default = eng_unit if basis_unit == "engineering" else item_unit
    out_unit = parse_str(buildup_cfg.get("output_unit"), f"{cid}.buildup.output_unit", out_unit_default).strip() or out_unit_default
    if raw_basis_unit is None and out_unit == eng_unit and eng_unit != item_unit:
        basis_unit = "engineering"

    if b_type == "crew_productivity":
        raw_crew = buildup_cfg.get("crew")
        if not isinstance(raw_crew, list) or len(raw_crew) == 0:
            raise error_cls(f"Component '{cid}' buildup.crew must be a non-empty list.")

        crew_out: list[dict[str, Any]] = []
        crew_low = Decimal("0")
        crew_high = Decimal("0")
        crew_mean = Decimal("0")
        all_fixed = True

        for m_idx, member in enumerate(raw_crew):
            if not isinstance(member, dict):
                raise error_cls(f"Component '{cid}' buildup.crew[{m_idx}] must be an object.")
            role = parse_str(member.get("role"), f"{cid}.buildup.crew[{m_idx}].role", f"Role {m_idx + 1}").strip() or f"Role {m_idx + 1}"
            cnt = parse_dec(member.get("count"), f"{cid}.buildup.crew[{m_idx}].count", default=Decimal("1"))
            if cnt <= 0:
                raise error_cls(f"Component '{cid}' buildup.crew[{m_idx}].count must be > 0.")
            m_explicit = member.get("daily_wage") is not None
            m_wage_in = parse_dec(member.get("daily_wage"), f"{cid}.buildup.crew[{m_idx}].daily_wage", default=Decimal("0")) if m_explicit else Decimal("0")
            if m_wage_in < 0:
                raise error_cls(f"Component '{cid}' buildup.crew[{m_idx}].daily_wage cannot be negative.")
            m_quotes, m_lo, m_hi, m_mn, m_fix = parse_quote_survey(
                member.get("market_quotes"),
                member.get("price_range"),
                m_wage_in,
                f"{cid}.buildup.crew[{m_idx}]",
                parse_dec,
                error_cls,
                is_regulated_flag=bool(member.get("is_regulated_tariff", False)),
            )
            has_m_survey = member.get("market_quotes") is not None or member.get("price_range") is not None
            wage_used = m_mn if has_m_survey and not m_explicit else (m_wage_in if m_explicit else m_mn)
            if not fast_mode and has_m_survey and m_explicit and len(m_quotes) > 1 and abs(m_wage_in - m_mn) > Decimal("0.02"):
                non_mean_override = True
            if not m_fix:
                all_fixed = False

            m_url = validate_url(member.get("source_url"), f"{cid}.buildup.crew[{m_idx}].source_url") if not fast_mode and member.get("source_url") else str(member.get("source_url") or "")
            m_as_of = validate_date(member.get("as_of"), f"{cid}.buildup.crew[{m_idx}].as_of")[0] if not fast_mode and member.get("as_of") else str(member.get("as_of") or "")

            crew_low += _q4(cnt * m_lo)
            crew_high += _q4(cnt * m_hi)
            crew_mean += _q4(cnt * wage_used)
            crew_out.append(
                {
                    "role": role,
                    "count": float(_q4(cnt)),
                    "daily_wage_low": float(m_lo),
                    "daily_wage_high": float(m_hi),
                    "daily_wage_mean": float(_q4(wage_used)),
                    "quotes": [float(q) for q in m_quotes],
                    "is_fixed": m_fix,
                    "line_daily_cost": float(_q4(cnt * wage_used)),
                    "source_url": m_url,
                    "as_of": m_as_of,
                }
            )

        p_quotes_raw = buildup_cfg.get("productivity_quotes")
        p_range_raw = buildup_cfg.get("productivity_range")
        d_out_explicit = buildup_cfg.get("daily_output") is not None
        d_out_in = parse_dec(buildup_cfg.get("daily_output"), f"{cid}.buildup.daily_output", default=Decimal("0")) if d_out_explicit else Decimal("0")
        p_quotes, p_lo, p_hi, p_mn, p_fix = parse_quote_survey(
            p_quotes_raw,
            p_range_raw,
            d_out_in,
            f"{cid}.buildup.productivity",
            parse_dec,
            error_cls,
        )
        has_p_survey = p_quotes_raw is not None or p_range_raw is not None
        daily_output = p_mn if has_p_survey and not d_out_explicit else d_out_in
        if daily_output <= 0:
            raise error_cls(f"Component '{cid}' buildup.daily_output must be > 0.")
        site_hours_cfg = buildup_cfg.get("site_hours")
        site_hours_meta: dict[str, Any] | None = None
        if site_hours_cfg is not None:
            if not isinstance(site_hours_cfg, dict):
                raise error_cls(f"Component '{cid}' buildup.site_hours must be an object.")
            paid_h = parse_dec(site_hours_cfg.get("paid_shift_hours"), f"{cid}.buildup.site_hours.paid_shift_hours", default=Decimal("8"))
            net_h = parse_dec(site_hours_cfg.get("net_productive_hours"), f"{cid}.buildup.site_hours.net_productive_hours", default=Decimal("8"))
            if paid_h <= 0 or net_h <= 0 or net_h > paid_h:
                raise error_cls(
                    f"Component '{cid}' buildup.site_hours requires 0 < net_productive_hours <= paid_shift_hours."
                )
            sh_reason = "" if fast_mode else parse_str(site_hours_cfg.get("loss_reason"), f"{cid}.buildup.site_hours.loss_reason", "").strip()
            site_hours_meta = {
                "paid_shift_hours": float(_q4(paid_h)),
                "net_productive_hours": float(_q4(net_h)),
                "loss_reason": sh_reason,
            }
            if buildup_cfg.get("site_factor") is None:
                site_factor = _q12(paid_h / net_h)
            else:
                site_factor = parse_dec(buildup_cfg.get("site_factor"), f"{cid}.buildup.site_factor", default=Decimal("1"))
        else:
            site_factor = parse_dec(buildup_cfg.get("site_factor"), f"{cid}.buildup.site_factor", default=Decimal("1"))
        if site_factor <= 0:
            raise error_cls(f"Component '{cid}' buildup.site_factor must be > 0.")

        qty_per_out = _q12(site_factor / daily_output)
        boq_raw_qty = qty_per_out * eng_to_boq if (cost_basis == "per_unit" and basis_unit == "engineering") else qty_per_out
        eng_raw_qty = qty_per_out if basis_unit == "engineering" else (qty_per_out / eng_to_boq)

        crew_mean_q4 = _q4(crew_mean)
        crew_low_q4 = _q4(crew_low)
        crew_high_q4 = _q4(crew_high)
        raw_unit_cost = explicit_uc if explicit_uc_present else crew_mean_q4
        unit_str = parse_str(comp.get("unit"), f"{cid}.unit", "crew-day").strip() or "crew-day"

        p_src_url = validate_url(buildup_cfg.get("productivity_source_url"), f"{cid}.buildup.productivity_source_url") if not fast_mode and buildup_cfg.get("productivity_source_url") else str(buildup_cfg.get("productivity_source_url") or "")
        p_note = parse_str(buildup_cfg.get("productivity_source"), f"{cid}.buildup.productivity_source", "").strip()

        return {
            "basis_unit": basis_unit,
            "boq_raw_qty": boq_raw_qty,
            "eng_raw_qty": eng_raw_qty,
            "raw_unit_cost": raw_unit_cost,
            "low_unit_cost": crew_low_q4,
            "high_unit_cost": crew_high_q4,
            "mean_unit_cost": crew_mean_q4,
            "quotes": [crew_low_q4, crew_high_q4] if crew_low_q4 != crew_high_q4 else [crew_mean_q4],
            "is_fixed": all_fixed,
            "non_mean_override": non_mean_override,
            "unit": unit_str,
            "buildup_meta": {
                "type": "crew_productivity",
                "crew": crew_out,
                "crew_daily_low": float(crew_low_q4),
                "crew_daily_high": float(crew_high_q4),
                "crew_daily_mean": float(crew_mean_q4),
                "daily_output": float(_q4(daily_output)),
                "productivity_low": float(p_lo),
                "productivity_high": float(p_hi),
                "productivity_quotes": [float(q) for q in p_quotes],
                "productivity_is_fixed": p_fix,
                "site_factor": float(_q4(site_factor)),
                "site_factor_exact": float(_q12(site_factor)),
                "site_hours": site_hours_meta,
                "output_unit": out_unit,
                "productivity_source": p_note,
                "productivity_source_url": p_src_url,
            },
        }

    if b_type == "equipment_productivity":
        eq_count = parse_dec(buildup_cfg.get("equipment_count"), f"{cid}.buildup.equipment_count", default=Decimal("1"))
        if eq_count <= 0:
            raise error_cls(f"Component '{cid}' buildup.equipment_count must be > 0.")
        r_explicit = buildup_cfg.get("daily_rental") is not None
        r_in = parse_dec(buildup_cfg.get("daily_rental"), f"{cid}.buildup.daily_rental", default=Decimal("0")) if r_explicit else Decimal("0")
        if r_in < 0:
            raise error_cls(f"Component '{cid}' buildup.daily_rental cannot be negative.")
        r_quotes_src = buildup_cfg.get("market_quotes") if buildup_cfg.get("market_quotes") is not None else comp.get("market_quotes")
        r_range_src = buildup_cfg.get("price_range") if buildup_cfg.get("price_range") is not None else comp.get("price_range")
        r_quotes, r_lo, r_hi, r_mn, r_fix = parse_quote_survey(
            r_quotes_src,
            r_range_src,
            r_in,
            f"{cid}.buildup.rental",
            parse_dec,
            error_cls,
            is_regulated_flag=is_reg,
        )
        has_r_survey = r_quotes_src is not None or r_range_src is not None
        rental_used = r_mn if has_r_survey and not r_explicit else (r_in if r_explicit else r_mn)
        if not fast_mode and has_r_survey and r_explicit and len(r_quotes) > 1 and abs(r_in - r_mn) > Decimal("0.02"):
            non_mean_override = True

        fuel_l = parse_dec(buildup_cfg.get("daily_fuel_liters"), f"{cid}.buildup.daily_fuel_liters", default=Decimal("0"))
        fuel_p = parse_dec(buildup_cfg.get("fuel_price_per_liter"), f"{cid}.buildup.fuel_price_per_liter", default=Decimal("0"))
        op_cost = parse_dec(buildup_cfg.get("daily_operator_cost"), f"{cid}.buildup.daily_operator_cost", default=Decimal("0"))
        if fuel_l < 0 or fuel_p < 0 or op_cost < 0:
            raise error_cls(f"Component '{cid}' buildup fuel/operator costs cannot be negative.")

        daily_output = parse_dec(buildup_cfg.get("daily_output"), f"{cid}.buildup.daily_output")
        if daily_output <= 0:
            raise error_cls(f"Component '{cid}' buildup.daily_output must be > 0.")
        site_factor = parse_dec(buildup_cfg.get("site_factor"), f"{cid}.buildup.site_factor", default=Decimal("1"))
        if site_factor <= 0:
            raise error_cls(f"Component '{cid}' buildup.site_factor must be > 0.")

        fuel_daily = _q4(fuel_l * fuel_p)
        plant_mean = _q4(eq_count * (rental_used + fuel_daily + op_cost))
        plant_low = _q4(eq_count * (r_lo + fuel_daily + op_cost))
        plant_high = _q4(eq_count * (r_hi + fuel_daily + op_cost))

        qty_per_out = _q12(site_factor / daily_output)
        boq_raw_qty = qty_per_out * eng_to_boq if (cost_basis == "per_unit" and basis_unit == "engineering") else qty_per_out
        eng_raw_qty = qty_per_out if basis_unit == "engineering" else (qty_per_out / eng_to_boq)

        raw_unit_cost = explicit_uc if explicit_uc_present else plant_mean
        unit_str = parse_str(comp.get("unit"), f"{cid}.unit", "equip-day").strip() or "equip-day"

        return {
            "basis_unit": basis_unit,
            "boq_raw_qty": boq_raw_qty,
            "eng_raw_qty": eng_raw_qty,
            "raw_unit_cost": raw_unit_cost,
            "low_unit_cost": plant_low,
            "high_unit_cost": plant_high,
            "mean_unit_cost": plant_mean,
            "quotes": [plant_low, plant_high] if plant_low != plant_high else [plant_mean],
            "is_fixed": r_fix,
            "non_mean_override": non_mean_override,
            "unit": unit_str,
            "buildup_meta": {
                "type": "equipment_productivity",
                "equipment_count": float(_q4(eq_count)),
                "daily_rental_low": float(r_lo),
                "daily_rental_high": float(r_hi),
                "daily_rental_mean": float(_q4(rental_used)),
                "rental_quotes": [float(q) for q in r_quotes],
                "daily_fuel_liters": float(_q4(fuel_l)),
                "fuel_price_per_liter": float(_q4(fuel_p)),
                "daily_fuel_cost": float(fuel_daily),
                "daily_operator_cost": float(_q4(op_cost)),
                "plant_daily_cost": float(plant_mean),
                "daily_output": float(_q4(daily_output)),
                "site_factor": float(_q4(site_factor)),
                "output_unit": out_unit,
            },
        }

    if b_type == "freight_trip":
        mat_qty_f = parse_dec(buildup_cfg.get("material_qty_per_output"), f"{cid}.buildup.material_qty_per_output", default=Decimal("1"))
        payload_cap = parse_dec(buildup_cfg.get("payload_capacity"), f"{cid}.buildup.payload_capacity")
        if mat_qty_f <= 0 or payload_cap <= 0:
            raise error_cls(f"Component '{cid}' buildup.material_qty_per_output and payload_capacity must be > 0.")
        payload_unit = parse_str(buildup_cfg.get("payload_unit"), f"{cid}.buildup.payload_unit", out_unit).strip() or out_unit
        unload_c = parse_dec(buildup_cfg.get("unloading_cost_per_trip"), f"{cid}.buildup.unloading_cost_per_trip", default=Decimal("0"))
        if unload_c < 0:
            raise error_cls(f"Component '{cid}' buildup.unloading_cost_per_trip cannot be negative.")
        t_explicit = buildup_cfg.get("trip_cost") is not None
        t_in = parse_dec(buildup_cfg.get("trip_cost"), f"{cid}.buildup.trip_cost", default=Decimal("0")) if t_explicit else explicit_uc
        if t_in < 0:
            raise error_cls(f"Component '{cid}' buildup.trip_cost cannot be negative.")
        t_quotes_src = (
            buildup_cfg.get("market_quotes")
            if buildup_cfg.get("market_quotes") is not None
            else (buildup_cfg.get("trip_cost_quotes") if buildup_cfg.get("trip_cost_quotes") is not None else comp.get("market_quotes"))
        )
        t_range_src = buildup_cfg.get("price_range") if buildup_cfg.get("price_range") is not None else comp.get("price_range")
        t_quotes, t_lo, t_hi, t_mn, t_fix = parse_quote_survey(
            t_quotes_src,
            t_range_src,
            t_in,
            f"{cid}.buildup.trip_cost",
            parse_dec,
            error_cls,
            is_regulated_flag=is_reg,
        )
        has_t_survey = t_quotes_src is not None or t_range_src is not None
        trip_used = t_mn if has_t_survey and not t_explicit else (t_in if t_explicit else t_mn)
        if not fast_mode and has_t_survey and t_explicit and len(t_quotes) > 1 and abs(t_in - t_mn) > Decimal("0.02"):
            non_mean_override = True

        tot_trip_mean = _q4(trip_used + unload_c)
        tot_trip_low = _q4(t_lo + unload_c)
        tot_trip_high = _q4(t_hi + unload_c)
        qty_per_out = _q12(mat_qty_f / payload_cap)
        boq_raw_qty = qty_per_out * eng_to_boq if (cost_basis == "per_unit" and basis_unit == "engineering") else qty_per_out
        eng_raw_qty = qty_per_out if basis_unit == "engineering" else (qty_per_out / eng_to_boq)
        raw_unit_cost = explicit_uc if explicit_uc_present else tot_trip_mean
        unit_str = parse_str(comp.get("unit"), f"{cid}.unit", "trip").strip() or "trip"

        return {
            "basis_unit": basis_unit,
            "boq_raw_qty": boq_raw_qty,
            "eng_raw_qty": eng_raw_qty,
            "raw_unit_cost": raw_unit_cost,
            "low_unit_cost": tot_trip_low,
            "high_unit_cost": tot_trip_high,
            "mean_unit_cost": tot_trip_mean,
            "quotes": [tot_trip_low, tot_trip_high] if tot_trip_low != tot_trip_high else [tot_trip_mean],
            "is_fixed": t_fix,
            "non_mean_override": non_mean_override,
            "unit": unit_str,
            "buildup_meta": {
                "type": "freight_trip",
                "material_qty_per_output": float(_q4(mat_qty_f)),
                "payload_capacity": float(_q4(payload_cap)),
                "payload_unit": payload_unit,
                "trip_cost_low": float(t_lo),
                "trip_cost_high": float(t_hi),
                "trip_cost_mean": float(_q4(trip_used)),
                "trip_quotes": [float(q) for q in t_quotes],
                "unloading_cost_per_trip": float(_q4(unload_c)),
                "total_trip_cost": float(tot_trip_mean),
                "output_unit": out_unit,
            },
        }

    if b_type == "worker_allowance":
        workers_shared = parse_dec(buildup_cfg.get("workers_shared"), f"{cid}.buildup.workers_shared", default=Decimal("1"))
        days_per_period = parse_dec(buildup_cfg.get("days_per_period"), f"{cid}.buildup.days_per_period", default=Decimal("1"))
        if workers_shared <= 0 or days_per_period <= 0:
            raise error_cls(f"Component '{cid}' buildup.workers_shared and days_per_period must be > 0.")
        extra_c = parse_dec(buildup_cfg.get("extra_period_cost"), f"{cid}.buildup.extra_period_cost", default=Decimal("0"))
        if extra_c < 0:
            raise error_cls(f"Component '{cid}' buildup.extra_period_cost cannot be negative.")
        extra_lbl = "" if fast_mode else parse_str(buildup_cfg.get("extra_label"), f"{cid}.buildup.extra_label", "").strip()

        p_explicit = buildup_cfg.get("period_cost") is not None
        p_in = parse_dec(buildup_cfg.get("period_cost"), f"{cid}.buildup.period_cost", default=Decimal("0")) if p_explicit else explicit_uc
        if p_in < 0:
            raise error_cls(f"Component '{cid}' buildup.period_cost cannot be negative.")
        p_quotes_src = (
            buildup_cfg.get("market_quotes")
            if buildup_cfg.get("market_quotes") is not None
            else (buildup_cfg.get("period_cost_quotes") if buildup_cfg.get("period_cost_quotes") is not None else comp.get("market_quotes"))
        )
        p_range_src = buildup_cfg.get("price_range") if buildup_cfg.get("price_range") is not None else comp.get("price_range")
        w_quotes, w_lo, w_hi, w_mn, w_fix = parse_quote_survey(
            p_quotes_src,
            p_range_src,
            p_in,
            f"{cid}.buildup.period_cost",
            parse_dec,
            error_cls,
            is_regulated_flag=is_reg,
        )
        has_w_survey = p_quotes_src is not None or p_range_src is not None
        period_used = w_mn if has_w_survey and not p_explicit else (p_in if p_explicit else w_mn)
        if not fast_mode and has_w_survey and p_explicit and len(w_quotes) > 1 and abs(p_in - w_mn) > Decimal("0.02"):
            non_mean_override = True

        crews_cfg = buildup_cfg.get("crews")
        crews_meta: list[dict[str, float]] = []
        if crews_cfg is not None:
            if not isinstance(crews_cfg, list) or len(crews_cfg) == 0:
                raise error_cls(f"Component '{cid}' buildup.crews must be a non-empty list.")
            base_man_days = Decimal("0")
            for c_idx, cr in enumerate(crews_cfg):
                if not isinstance(cr, dict):
                    raise error_cls(f"Component '{cid}' buildup.crews[{c_idx}] must be an object.")
                c_cnt = parse_dec(cr.get("count"), f"{cid}.buildup.crews[{c_idx}].count")
                c_out = parse_dec(cr.get("daily_output"), f"{cid}.buildup.crews[{c_idx}].daily_output")
                if c_cnt <= 0 or c_out <= 0:
                    raise error_cls(f"Component '{cid}' buildup.crews[{c_idx}] count and daily_output must be > 0.")
                base_man_days += c_cnt / c_out
                crews_meta.append({"count": float(_q4(c_cnt)), "daily_output": float(_q4(c_out))})
        elif buildup_cfg.get("crew_headcount") is not None and buildup_cfg.get("daily_output") is not None:
            c_cnt = parse_dec(buildup_cfg.get("crew_headcount"), f"{cid}.buildup.crew_headcount")
            c_out = parse_dec(buildup_cfg.get("daily_output"), f"{cid}.buildup.daily_output")
            if c_cnt <= 0 or c_out <= 0:
                raise error_cls(f"Component '{cid}' buildup crew_headcount and daily_output must be > 0.")
            base_man_days = c_cnt / c_out
            crews_meta.append({"count": float(_q4(c_cnt)), "daily_output": float(_q4(c_out))})
        else:
            base_man_days = parse_dec(buildup_cfg.get("man_days_per_output"), f"{cid}.buildup.man_days_per_output")
            if base_man_days <= 0:
                raise error_cls(f"Component '{cid}' buildup.man_days_per_output must be > 0.")

        sh_cfg = buildup_cfg.get("site_hours")
        sh_meta: dict[str, Any] | None = None
        if sh_cfg is not None:
            if not isinstance(sh_cfg, dict):
                raise error_cls(f"Component '{cid}' buildup.site_hours must be an object.")
            paid_h = parse_dec(sh_cfg.get("paid_shift_hours"), f"{cid}.buildup.site_hours.paid_shift_hours", default=Decimal("8"))
            net_h = parse_dec(sh_cfg.get("net_productive_hours"), f"{cid}.buildup.site_hours.net_productive_hours", default=Decimal("8"))
            if paid_h <= 0 or net_h <= 0 or net_h > paid_h:
                raise error_cls(f"Component '{cid}' buildup.site_hours requires 0 < net_productive_hours <= paid_shift_hours.")
            sf_val = _q12(paid_h / net_h)
            sh_meta = {"paid_shift_hours": float(_q4(paid_h)), "net_productive_hours": float(_q4(net_h))}
        else:
            sf_val = parse_dec(buildup_cfg.get("site_factor"), f"{cid}.buildup.site_factor", default=Decimal("1"))
            if sf_val <= 0:
                raise error_cls(f"Component '{cid}' buildup.site_factor must be > 0.")

        paid_man_days = _q12(base_man_days * sf_val)
        divisor = workers_shared * days_per_period
        qty_per_out = _q12(paid_man_days / divisor)
        boq_raw_qty = qty_per_out * eng_to_boq if (cost_basis == "per_unit" and basis_unit == "engineering") else qty_per_out
        eng_raw_qty = qty_per_out if basis_unit == "engineering" else (qty_per_out / eng_to_boq)

        tot_p_mean = _q4(period_used + extra_c)
        tot_p_low = _q4(w_lo + extra_c)
        tot_p_high = _q4(w_hi + extra_c)
        raw_unit_cost = explicit_uc if explicit_uc_present else tot_p_mean
        unit_str = parse_str(comp.get("unit"), f"{cid}.unit", "person-day").strip() or "person-day"
        period_unit_str = parse_str(buildup_cfg.get("period_unit"), f"{cid}.buildup.period_unit", unit_str).strip() or unit_str

        return {
            "basis_unit": basis_unit,
            "boq_raw_qty": boq_raw_qty,
            "eng_raw_qty": eng_raw_qty,
            "raw_unit_cost": raw_unit_cost,
            "low_unit_cost": tot_p_low,
            "high_unit_cost": tot_p_high,
            "mean_unit_cost": tot_p_mean,
            "quotes": [tot_p_low, tot_p_high] if tot_p_low != tot_p_high else [tot_p_mean],
            "is_fixed": w_fix,
            "non_mean_override": non_mean_override,
            "unit": unit_str,
            "buildup_meta": {
                "type": "worker_allowance",
                "period_unit": period_unit_str,
                "period_cost_low": float(w_lo),
                "period_cost_high": float(w_hi),
                "period_cost_mean": float(_q4(period_used)),
                "period_quotes": [float(q) for q in w_quotes],
                "extra_period_cost": float(_q4(extra_c)),
                "extra_label": extra_lbl,
                "total_period_cost": float(tot_p_mean),
                "workers_shared": float(_q4(workers_shared)),
                "days_per_period": float(_q4(days_per_period)),
                "worker_day_cost": float(_q4(tot_p_mean / divisor)),
                "base_man_days": float(_q4(base_man_days)),
                "base_man_days_exact": float(_q12(base_man_days)),
                "paid_man_days": float(_q4(paid_man_days)),
                "paid_man_days_exact": float(_q12(paid_man_days)),
                "site_factor": float(_q4(sf_val)),
                "site_factor_exact": float(_q12(sf_val)),
                "site_hours": sh_meta,
                "crews": crews_meta,
                "output_unit": out_unit,
            },
        }

    if b_type == "overtime_shift":
        std_h = parse_dec(buildup_cfg.get("standard_shift_hours"), f"{cid}.buildup.standard_shift_hours", default=Decimal("8"))
        ot_h = parse_dec(buildup_cfg.get("overtime_hours"), f"{cid}.buildup.overtime_hours", default=Decimal("0"))
        ot_mult = parse_dec(buildup_cfg.get("overtime_multiplier"), f"{cid}.buildup.overtime_multiplier", default=Decimal("1.5"))
        hc = parse_dec(buildup_cfg.get("crew_headcount"), f"{cid}.buildup.crew_headcount", default=Decimal("0"))
        meal_c = parse_dec(buildup_cfg.get("evening_meal_per_worker"), f"{cid}.buildup.evening_meal_per_worker", default=Decimal("0"))
        occ = parse_dec(buildup_cfg.get("occurrence_share"), f"{cid}.buildup.occurrence_share", default=Decimal("1"))
        daily_output = parse_dec(buildup_cfg.get("daily_output"), f"{cid}.buildup.daily_output")
        if std_h <= 0 or ot_mult <= 0 or daily_output <= 0:
            raise error_cls(f"Component '{cid}' buildup standard_shift_hours, overtime_multiplier, and daily_output must be > 0.")
        if ot_h < 0 or hc < 0 or meal_c < 0 or occ < 0 or occ > Decimal("1"):
            raise error_cls(f"Component '{cid}' buildup overtime parameters must be non-negative (occurrence_share in [0, 1]).")

        w_explicit = buildup_cfg.get("crew_daily_wage") is not None
        w_in = parse_dec(buildup_cfg.get("crew_daily_wage"), f"{cid}.buildup.crew_daily_wage", default=Decimal("0")) if w_explicit else explicit_uc
        w_quotes_src = (
            buildup_cfg.get("market_quotes")
            if buildup_cfg.get("market_quotes") is not None
            else (buildup_cfg.get("crew_daily_wage_quotes") if buildup_cfg.get("crew_daily_wage_quotes") is not None else comp.get("market_quotes"))
        )
        w_range_src = buildup_cfg.get("price_range") if buildup_cfg.get("price_range") is not None else comp.get("price_range")
        ot_quotes, ot_lo, ot_hi, ot_mn, ot_fix = parse_quote_survey(
            w_quotes_src,
            w_range_src,
            w_in,
            f"{cid}.buildup.crew_daily_wage",
            parse_dec,
            error_cls,
            is_regulated_flag=is_reg,
        )
        has_ot_survey = w_quotes_src is not None or w_range_src is not None
        wage_used = ot_mn if has_ot_survey and not w_explicit else (w_in if w_explicit else ot_mn)

        meal_tot = hc * meal_c
        shift_ot_mean = _q4(occ * (((wage_used / std_h) * ot_h * ot_mult) + meal_tot))
        shift_ot_low = _q4(occ * (((ot_lo / std_h) * ot_h * ot_mult) + meal_tot))
        shift_ot_high = _q4(occ * (((ot_hi / std_h) * ot_h * ot_mult) + meal_tot))

        qty_per_out = _q12(Decimal("1") / daily_output)
        boq_raw_qty = qty_per_out * eng_to_boq if (cost_basis == "per_unit" and basis_unit == "engineering") else qty_per_out
        eng_raw_qty = qty_per_out if basis_unit == "engineering" else (qty_per_out / eng_to_boq)
        raw_unit_cost = explicit_uc if explicit_uc_present else shift_ot_mean
        unit_str = parse_str(comp.get("unit"), f"{cid}.unit", "shift").strip() or "shift"

        return {
            "basis_unit": basis_unit,
            "boq_raw_qty": boq_raw_qty,
            "eng_raw_qty": eng_raw_qty,
            "raw_unit_cost": raw_unit_cost,
            "low_unit_cost": shift_ot_low,
            "high_unit_cost": shift_ot_high,
            "mean_unit_cost": shift_ot_mean,
            "quotes": [shift_ot_low, shift_ot_high] if shift_ot_low != shift_ot_high else [shift_ot_mean],
            "is_fixed": ot_fix,
            "non_mean_override": non_mean_override,
            "unit": unit_str,
            "buildup_meta": {
                "type": "overtime_shift",
                "crew_daily_wage_low": float(ot_lo),
                "crew_daily_wage_high": float(ot_hi),
                "crew_daily_wage_mean": float(_q4(wage_used)),
                "wage_quotes": [float(q) for q in ot_quotes],
                "standard_shift_hours": float(_q4(std_h)),
                "overtime_hours": float(_q4(ot_h)),
                "overtime_multiplier": float(_q4(ot_mult)),
                "crew_headcount": float(_q4(hc)),
                "evening_meal_per_worker": float(_q4(meal_c)),
                "occurrence_share": float(_q4(occ)),
                "per_shift_ot_cost": float(shift_ot_mean),
                "daily_output": float(_q4(daily_output)),
                "output_unit": out_unit,
            },
        }

    # b_type == "reuses"
    mat_qty = parse_dec(buildup_cfg.get("material_qty_per_use"), f"{cid}.buildup.material_qty_per_use")
    reuses = parse_dec(buildup_cfg.get("reuses_count"), f"{cid}.buildup.reuses_count")
    if mat_qty <= 0 or reuses <= 0:
        raise error_cls(f"Component '{cid}' buildup.material_qty_per_use and reuses_count must be > 0.")

    quotes, low_d, high_d, mean_d, is_fixed = parse_quote_survey(
        comp.get("market_quotes"),
        comp.get("price_range"),
        explicit_uc,
        cid,
        parse_dec,
        error_cls,
        is_regulated_flag=is_reg,
    )
    has_survey = comp.get("market_quotes") is not None or comp.get("price_range") is not None
    if explicit_uc_present:
        raw_unit_cost = explicit_uc
        if not fast_mode and has_survey and len(quotes) > 1 and abs(raw_unit_cost - mean_d) > Decimal("0.02"):
            non_mean_override = True
    else:
        raw_unit_cost = mean_d if has_survey else Decimal("0")

    qty_per_out = _q12(mat_qty / reuses)
    boq_raw_qty = qty_per_out * eng_to_boq if (cost_basis == "per_unit" and basis_unit == "engineering") else qty_per_out
    eng_raw_qty = qty_per_out if basis_unit == "engineering" else (qty_per_out / eng_to_boq)
    unit_str = parse_str(comp.get("unit"), f"{cid}.unit", item_unit).strip() or item_unit

    return {
        "basis_unit": basis_unit,
        "boq_raw_qty": boq_raw_qty,
        "eng_raw_qty": eng_raw_qty,
        "raw_unit_cost": raw_unit_cost,
        "low_unit_cost": low_d,
        "high_unit_cost": high_d,
        "mean_unit_cost": mean_d,
        "quotes": quotes,
        "is_fixed": is_fixed,
        "non_mean_override": non_mean_override,
        "unit": unit_str,
        "buildup_meta": {
            "type": "reuses",
            "material_qty_per_use": float(_q4(mat_qty)),
            "reuses_count": float(_q4(reuses)),
            "output_unit": out_unit,
        },
    }


def _format_loss_labels(comp: dict[str, Any]) -> tuple[str, str]:
    if comp["loss_multiplier"] == 1.0:
        return "", ""
    lb = comp.get("loss_breakdown")
    if isinstance(lb, list) and len(lb) > 0:
        parts_ar: list[str] = []
        parts_en: list[str] = []
        for item in lb:
            if not isinstance(item, dict) or float(item.get("pct", 0.0)) <= 0:
                continue
            p_txt = _fmt_num(Decimal(str(item["pct"])) * Decimal("100"))
            rsn = str(item.get("reason") or "").strip()
            if rsn:
                parts_ar.append(f"{p_txt}% {sanitize_rtl_text(rsn)}")
                parts_en.append(f"{p_txt}% {rsn}")
            else:
                parts_ar.append(f"{p_txt}%")
                parts_en.append(f"{p_txt}%")
        if parts_ar:
            return (
                f" × معامل الهالك ({' + '.join(parts_ar)})",
                f" × Waste Mult ({' + '.join(parts_en)})",
            )
    return " × معامل الهالك", " × Waste Mult"


def build_primary_inputs_and_steps(
    project: dict[str, Any],
    stages: list[dict[str, Any]],
    summary: dict[str, Any],
    fx_rates: dict[str, Any],
    validated_fx_meta: dict[str, tuple[str, str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    """Generate flat primary inputs, sequential Bidi-safe equations, and optional 6-pillar summary."""
    cur = project["target_currency"]
    item_unit = project["item_unit"]
    eng_unit = project["engineering_unit"]
    eng_to_boq = Decimal(str(project["engineering_to_boq_factor"]))
    has_conv = eng_to_boq != Decimal("1")
    work_unit = eng_unit if has_conv else item_unit
    scale_to_work = (Decimal("1") / eng_to_boq) if has_conv else Decimal("1")
    analysis_qty = Decimal(str(project["analysis_quantity"]))
    total_eng_qty = analysis_qty * eng_to_boq
    is_rtl = bool(project.get("is_rtl", False))

    work_rate_unit_ar = format_rate_unit_label(cur, work_unit, True)
    work_rate_unit_en = format_rate_unit_label(cur, work_unit, False)
    boq_rate_unit_ar = format_rate_unit_label(cur, item_unit, True)
    boq_rate_unit_en = format_rate_unit_label(cur, item_unit, False)
    cur_ar = format_currency_label(cur, True)
    cur_en = format_currency_label(cur, False)
    work_u_ar = format_unit_label(work_unit, True)
    work_u_en = format_unit_label(work_unit, False)
    item_u_ar = format_unit_label(item_unit, True)
    item_u_en = format_unit_label(item_unit, False)

    has_pillars = any(
        int(c.get("pillar") or 0) in PILLAR_DEFS
        for st in stages
        for c in st["components"]
    )

    primary_inputs: list[dict[str, Any]] = []
    raw_step_entries: list[dict[str, Any]] = []

    for fx_cur, (fx_url, fx_as_of, _) in sorted(validated_fx_meta.items()):
        if fx_cur == cur:
            continue
        fx_entry = fx_rates.get(fx_cur)
        r_val = float(fx_entry["rate"] if isinstance(fx_entry, dict) else fx_entry)
        fx_lbl_ar = format_currency_label(fx_cur, True)
        u_fx_ar = f"{cur_ar} لكل {fx_lbl_ar}"
        u_fx_en = f"{cur}/{fx_cur}"
        primary_inputs.append(
            {
                "id": f"fx_{fx_cur}",
                "pillar": 1 if has_pillars else 0,
                "name": f"سعر الصرف ({fx_lbl_ar} مقابل {cur_ar})" if is_rtl else f"Exchange Rate ({fx_cur} to {cur})",
                "name_ar": f"سعر الصرف ({fx_lbl_ar} مقابل {cur_ar})",
                "name_en": f"Exchange Rate ({fx_cur} to {cur})",
                "resource_group": "fx",
                "unit": u_fx_ar if is_rtl else u_fx_en,
                "unit_ar": u_fx_ar,
                "unit_en": u_fx_en,
                "currency": cur,
                "currency_ar": cur_ar,
                "currency_en": cur_en,
                "low": r_val,
                "high": r_val,
                "mean": r_val,
                "quotes": [r_val],
                "sample_count": 1,
                "is_regulated_fixed": True,
                "price_tax_basis": "ex_vat",
                "source_url": fx_url,
                "as_of": fx_as_of,
            }
        )

    for st in stages:
        sname = st["name"]
        sorder = st["order"]
        st_default_pillar = int(st.get("pillar") or (6 if has_pillars else 0))

        for comp in st["components"]:
            cid = comp["id"]
            cname = comp["name"]
            cname_ar = sanitize_rtl_text(cname)
            ccat = comp["category"]
            cunit = comp["unit"]
            ccur = comp["currency"]
            cpillar = int(comp.get("pillar") or st_default_pillar or 0)
            ccur_ar = format_currency_label(ccur, True)
            ccur_en = format_currency_label(ccur, False)
            cunit_ar = format_unit_label(cunit, True)
            cunit_en = format_unit_label(cunit, False)
            ps = comp["price_survey"]
            bu = comp.get("buildup")
            comp_cost_boq = Decimal(str(comp["cost_target_exact"]))
            comp_cost_work = _q2(comp_cost_boq * scale_to_work)

            if isinstance(bu, dict) and bu.get("type") == "crew_productivity":
                crew_terms: list[str] = []
                for idx, m in enumerate(bu["crew"]):
                    role_ar = sanitize_rtl_text(m["role"])
                    primary_inputs.append(
                        {
                            "id": f"{cid}_crew_{idx + 1}",
                            "pillar": cpillar,
                            "name": f"أجر يومي: {role_ar}",
                            "name_ar": f"أجر يومي: {role_ar}",
                            "name_en": f"Daily Wage: {m['role']}",
                            "resource_group": "labor",
                            "unit": "يوم" if is_rtl else "day",
                            "unit_ar": "يوم",
                            "unit_en": "day",
                            "currency": ccur,
                            "currency_ar": ccur_ar,
                            "currency_en": ccur_en,
                            "low": m["daily_wage_low"],
                            "high": m["daily_wage_high"],
                            "mean": m["daily_wage_mean"],
                            "quotes": m["quotes"],
                            "sample_count": len(m["quotes"]),
                            "is_regulated_fixed": m["is_fixed"],
                            "price_tax_basis": "ex_vat",
                            "source_url": m.get("source_url") or comp.get("source_url") or "",
                            "as_of": m.get("as_of") or comp.get("as_of") or "",
                        }
                    )
                    crew_terms.append(f"({_fmt_num(m['count'])} × {_fmt_num(m['daily_wage_mean'], 2)})")

                out_u_ar = format_unit_label(bu["output_unit"], True)
                out_u_en = format_unit_label(bu["output_unit"], False)
                prod_u_ar = f"{out_u_ar} لكل يوم"
                prod_u_en = f"{out_u_en}/day"
                primary_inputs.append(
                    {
                        "id": f"{cid}_prod",
                        "pillar": cpillar,
                        "name": f"معدل إنتاجية الطاقم: {cname_ar}",
                        "name_ar": f"معدل إنتاجية الطاقم: {cname_ar}",
                        "name_en": f"Crew Daily Output: {cname}",
                        "resource_group": "productivity",
                        "unit": prod_u_ar if is_rtl else prod_u_en,
                        "unit_ar": prod_u_ar,
                        "unit_en": prod_u_en,
                        "currency": "-",
                        "currency_ar": "-",
                        "currency_en": "-",
                        "low": bu["productivity_low"],
                        "high": bu["productivity_high"],
                        "mean": bu["daily_output"],
                        "quotes": bu["productivity_quotes"],
                        "sample_count": len(bu["productivity_quotes"]),
                        "is_regulated_fixed": bu["productivity_is_fixed"],
                        "price_tax_basis": "ex_vat",
                        "source_url": bu.get("productivity_source_url") or comp.get("source_url") or "",
                        "as_of": comp.get("as_of") or "",
                    }
                )

                crew_sum_txt = _fmt_num(bu["crew_daily_mean"], 2)
                prod_txt = _fmt_num(bu["daily_output"])
                fx_val = Decimal(str(comp["fx_rate"]))
                has_fx = ccur != cur and fx_val != Decimal("1")
                sf_val = Decimal(str(bu["site_factor"]))
                has_sf = sf_val != Decimal("1")
                sh_info = bu.get("site_hours")

                tail_ops = ""
                basis_extra_ar = ""
                basis_extra_en = ""
                if isinstance(sh_info, dict) and sh_info.get("paid_shift_hours") != sh_info.get("net_productive_hours"):
                    p_h_txt = _fmt_num(sh_info["paid_shift_hours"])
                    n_h_txt = _fmt_num(sh_info["net_productive_hours"])
                    tail_ops += f" × ({p_h_txt} ÷ {n_h_txt})"
                    rsn_ar = f" - {sanitize_rtl_text(sh_info['loss_reason'])}" if sh_info.get("loss_reason") else ""
                    rsn_en = f" - {sh_info['loss_reason']}" if sh_info.get("loss_reason") else ""
                    basis_extra_ar += f" × معامل ساعات الموقع ({wrap_ltr_math(p_h_txt)} ÷ {wrap_ltr_math(n_h_txt)} ساعة{rsn_ar})"
                    basis_extra_en += f" × Site Hours ({p_h_txt} ÷ {n_h_txt} hr{rsn_en})"
                elif has_sf:
                    tail_ops += f" × {_fmt_num(sf_val)}"
                    basis_extra_ar += " × معامل الموقع"
                    basis_extra_en += " × Site Factor"
                if has_fx:
                    tail_ops += f" × {_fmt_num(fx_val)}"
                    basis_extra_ar += " × سعر الصرف"
                    basis_extra_en += " × FX"

                if len(crew_terms) == 1 and not tail_ops:
                    formula = f"{crew_terms[0]} ÷ {prod_txt} = {_fmt_num(comp_cost_work, 2)}"
                elif not tail_ops:
                    formula = f"[{' + '.join(crew_terms)}] ÷ {prod_txt} = {_fmt_num(comp_cost_work, 2)}"
                elif len(crew_terms) == 1:
                    formula = f"({crew_terms[0]} ÷ {prod_txt}){tail_ops} = {_fmt_num(comp_cost_work, 2)}"
                else:
                    formula = f"([{' + '.join(crew_terms)}] ÷ {prod_txt}){tail_ops} = {_fmt_num(comp_cost_work, 2)}"

                basis_ar = f"إجمالي يومية الطاقم ({wrap_ltr_math(crew_sum_txt)} {ccur_ar}) ÷ الإنتاجية ({wrap_ltr_math(prod_txt)} {prod_u_ar}){basis_extra_ar}"
                basis_en = f"Daily Crew Cost ({crew_sum_txt} {ccur_en}) ÷ Daily Output ({prod_txt} {prod_u_en}){basis_extra_en}"

                raw_step_entries.append(
                    {
                        "pillar": cpillar,
                        "stage_order": sorder,
                        "stage_name": sname,
                        "category": ccat,
                        "component_id": cid,
                        "title_ar": cname_ar,
                        "title_en": cname,
                        "basis_ar": basis_ar,
                        "basis_en": basis_en,
                        "formula": formula,
                        "unit_ar": work_rate_unit_ar,
                        "unit_en": work_rate_unit_en,
                        "amount_work": comp_cost_work,
                        "amount_boq": comp_cost_boq,
                        "unit": f"{cur}/{work_unit}",
                        "kind": "component",
                    }
                )
                continue

            if isinstance(bu, dict) and bu.get("type") == "equipment_productivity":
                primary_inputs.append(
                    {
                        "id": f"{cid}_rental",
                        "pillar": cpillar,
                        "name": f"إيجار المعدة اليومي: {cname_ar}",
                        "name_ar": f"إيجار المعدة اليومي: {cname_ar}",
                        "name_en": f"Equipment Daily Rental: {cname}",
                        "resource_group": "equipment",
                        "unit": "يوم" if is_rtl else "day",
                        "unit_ar": "يوم",
                        "unit_en": "day",
                        "currency": ccur,
                        "currency_ar": ccur_ar,
                        "currency_en": ccur_en,
                        "low": bu["daily_rental_low"],
                        "high": bu["daily_rental_high"],
                        "mean": bu["daily_rental_mean"],
                        "quotes": bu["rental_quotes"],
                        "sample_count": len(bu["rental_quotes"]),
                        "is_regulated_fixed": ps["is_regulated_fixed"],
                        "price_tax_basis": comp["price_tax_basis"],
                        "source_url": comp.get("source_url") or "",
                        "as_of": comp.get("as_of") or "",
                    }
                )
                out_u_ar = format_unit_label(bu["output_unit"], True)
                out_u_en = format_unit_label(bu["output_unit"], False)
                prod_u_ar = f"{out_u_ar} لكل يوم"
                prod_u_en = f"{out_u_en}/day"

                rent_txt = _fmt_num(bu["daily_rental_mean"], 2)
                plant_txt = _fmt_num(bu["plant_daily_cost"], 2)
                prod_txt = _fmt_num(bu["daily_output"])
                has_fuel = bu["daily_fuel_cost"] > 0
                has_op = bu["daily_operator_cost"] > 0
                has_cnt = bu["equipment_count"] != 1.0
                fx_val = Decimal(str(comp["fx_rate"]))
                has_fx = ccur != cur and fx_val != Decimal("1")

                inner_parts = [rent_txt]
                basis_parts_ar = ["الإيجار"]
                basis_parts_en = ["Rental"]
                if has_fuel:
                    inner_parts.append(f"({_fmt_num(bu['daily_fuel_liters'])} × {_fmt_num(bu['fuel_price_per_liter'], 2)})")
                    basis_parts_ar.append("الوقود")
                    basis_parts_en.append("Fuel")
                if has_op:
                    inner_parts.append(_fmt_num(bu["daily_operator_cost"], 2))
                    basis_parts_ar.append("التشغيل")
                    basis_parts_en.append("Operator")

                fx_tail = f" × {_fmt_num(fx_val)}" if has_fx else ""
                fx_lbl_ar = " × سعر الصرف" if has_fx else ""
                fx_lbl_en = " × FX" if has_fx else ""

                if len(inner_parts) == 1 and not has_cnt and not has_fx:
                    formula = f"{rent_txt} ÷ {prod_txt} = {_fmt_num(comp_cost_work, 2)}"
                    basis_ar = f"الإيجار اليومي ÷ الإنتاجية ({wrap_ltr_math(prod_txt)} {prod_u_ar})"
                    basis_en = f"Daily Rental ÷ Daily Output ({prod_txt} {prod_u_en})"
                else:
                    sum_expr = " + ".join(inner_parts)
                    if has_cnt:
                        daily_expr = f"{_fmt_num(bu['equipment_count'])} × [{sum_expr}]"
                        basis_ar = f"إجمالي يومية المعدات ({wrap_ltr_math(plant_txt)} {ccur_ar}) ÷ الإنتاجية ({wrap_ltr_math(prod_txt)} {prod_u_ar}){fx_lbl_ar}"
                        basis_en = f"Daily Plant Cost ({plant_txt} {ccur_en}) ÷ Daily Output ({prod_txt} {prod_u_en}){fx_lbl_en}"
                    else:
                        daily_expr = f"[{sum_expr}]" if len(inner_parts) > 1 else sum_expr
                        basis_ar = f"[{' + '.join(basis_parts_ar)} = {wrap_ltr_math(plant_txt)} {ccur_ar}] ÷ الإنتاجية ({wrap_ltr_math(prod_txt)} {prod_u_ar}){fx_lbl_ar}"
                        basis_en = f"[{' + '.join(basis_parts_en)} = {plant_txt} {ccur_en}] ÷ Daily Output ({prod_txt} {prod_u_en}){fx_lbl_en}"
                    if has_fx:
                        formula = f"({daily_expr} ÷ {prod_txt}){fx_tail} = {_fmt_num(comp_cost_work, 2)}"
                    else:
                        formula = f"{daily_expr} ÷ {prod_txt} = {_fmt_num(comp_cost_work, 2)}"

                raw_step_entries.append(
                    {
                        "pillar": cpillar,
                        "stage_order": sorder,
                        "stage_name": sname,
                        "category": ccat,
                        "component_id": cid,
                        "title_ar": cname_ar,
                        "title_en": cname,
                        "basis_ar": basis_ar,
                        "basis_en": basis_en,
                        "formula": formula,
                        "unit_ar": work_rate_unit_ar,
                        "unit_en": work_rate_unit_en,
                        "amount_work": comp_cost_work,
                        "amount_boq": comp_cost_boq,
                        "unit": f"{cur}/{work_unit}",
                        "kind": "component",
                    }
                )
                continue

            if isinstance(bu, dict) and bu.get("type") == "freight_trip":
                primary_inputs.append(
                    {
                        "id": f"{cid}_trip",
                        "pillar": cpillar,
                        "name": f"تكلفة النقلة: {cname_ar}" if is_rtl else f"Trip Freight: {cname}",
                        "name_ar": f"تكلفة النقلة: {cname_ar}",
                        "name_en": f"Trip Freight: {cname}",
                        "resource_group": "equipment",
                        "unit": "نقلة" if is_rtl else "trip",
                        "unit_ar": "نقلة",
                        "unit_en": "trip",
                        "currency": ccur,
                        "currency_ar": ccur_ar,
                        "currency_en": ccur_en,
                        "low": bu["trip_cost_low"],
                        "high": bu["trip_cost_high"],
                        "mean": bu["trip_cost_mean"],
                        "quotes": bu["trip_quotes"],
                        "sample_count": len(bu["trip_quotes"]),
                        "is_regulated_fixed": ps["is_regulated_fixed"],
                        "price_tax_basis": comp["price_tax_basis"],
                        "source_url": comp.get("source_url") or "",
                        "as_of": comp.get("as_of") or "",
                    }
                )
                if bu["unloading_cost_per_trip"] > 0:
                    uc_u = bu["unloading_cost_per_trip"]
                    primary_inputs.append(
                        {
                            "id": f"{cid}_unload",
                            "pillar": cpillar,
                            "name": f"تعتيق وتشوين النقلة: {cname_ar}" if is_rtl else f"Trip Unloading & Stacking: {cname}",
                            "name_ar": f"تعتيق وتشوين النقلة: {cname_ar}",
                            "name_en": f"Trip Unloading & Stacking: {cname}",
                            "resource_group": "labor",
                            "unit": "نقلة" if is_rtl else "trip",
                            "unit_ar": "نقلة",
                            "unit_en": "trip",
                            "currency": ccur,
                            "currency_ar": ccur_ar,
                            "currency_en": ccur_en,
                            "low": uc_u,
                            "high": uc_u,
                            "mean": uc_u,
                            "quotes": [uc_u],
                            "sample_count": 1,
                            "is_regulated_fixed": True,
                            "price_tax_basis": comp["price_tax_basis"],
                            "source_url": comp.get("source_url") or "",
                            "as_of": comp.get("as_of") or "",
                        }
                    )
                has_fx = ccur != cur and Decimal(str(comp["fx_rate"])) != Decimal("1")
                has_loss = comp["loss_multiplier"] != 1.0
                has_cmult = comp["conversion_multiplier"] != 1.0
                fx_op = f" × {_fmt_num(comp['fx_rate'])}" if has_fx else ""
                loss_op = f" × {_fmt_num(comp['loss_multiplier'])}" if has_loss else ""
                cmult_op = f" × {_fmt_num(comp['conversion_multiplier'])}" if has_cmult else ""
                fx_lbl_ar = " × سعر الصرف" if has_fx else ""
                fx_lbl_en = " × FX" if has_fx else ""
                loss_lbl_ar, loss_lbl_en = _format_loss_labels(comp)
                cmult_lbl_ar = " × معامل التحويل" if has_cmult else ""
                cmult_lbl_en = " × Conv Mult" if has_cmult else ""

                p_u_ar = format_unit_label(bu["payload_unit"], True)
                p_u_en = format_unit_label(bu["payload_unit"], False)
                mat_q_txt = _fmt_num(bu["material_qty_per_output"])
                cap_txt = _fmt_num(bu["payload_capacity"])
                has_unload = bu["unloading_cost_per_trip"] > 0 and comp["commercial_discount_pct"] == 0 and comp["includes_tax_pct"] == 0
                if has_unload:
                    rate_expr = f"({_fmt_num(bu['trip_cost_mean'], 2)} + {_fmt_num(bu['unloading_cost_per_trip'], 2)})"
                    rate_lbl_ar = "(نولون النقلة + تعتيق وتشوين النقلة)"
                    rate_lbl_en = "(Trip Freight + Unloading)"
                else:
                    rate_expr = _fmt_num(comp["unit_cost_native"], 2)
                    rate_lbl_ar = "تكلفة النقلة الصافية"
                    rate_lbl_en = "Net Trip Cost"

                formula = f"({mat_q_txt} ÷ {cap_txt}){cmult_op}{loss_op} × {rate_expr}{fx_op} = {_fmt_num(comp_cost_work, 2)}"
                basis_ar = f"(كمية الخامة ({p_u_ar}) ÷ حمولة النقلة ({wrap_ltr_math(cap_txt)} {p_u_ar})){cmult_lbl_ar}{loss_lbl_ar} × {rate_lbl_ar}{fx_lbl_ar}"
                basis_en = f"(Material Qty ({p_u_en}) ÷ Payload ({cap_txt} {p_u_en})){cmult_lbl_en}{loss_lbl_en} × {rate_lbl_en}{fx_lbl_en}"

                raw_step_entries.append(
                    {
                        "pillar": cpillar,
                        "stage_order": sorder,
                        "stage_name": sname,
                        "category": ccat,
                        "component_id": cid,
                        "title_ar": cname_ar,
                        "title_en": cname,
                        "basis_ar": basis_ar,
                        "basis_en": basis_en,
                        "formula": formula,
                        "unit_ar": work_rate_unit_ar,
                        "unit_en": work_rate_unit_en,
                        "amount_work": comp_cost_work,
                        "amount_boq": comp_cost_boq,
                        "unit": f"{cur}/{work_unit}",
                        "kind": "component",
                    }
                )
                continue

            if isinstance(bu, dict) and bu.get("type") == "worker_allowance":
                p_u_ar = format_unit_label(bu["period_unit"], True)
                p_u_en = format_unit_label(bu["period_unit"], False)
                primary_inputs.append(
                    {
                        "id": f"{cid}_allow",
                        "pillar": cpillar,
                        "name": cname_ar if is_rtl else cname,
                        "name_ar": cname_ar,
                        "name_en": cname,
                        "resource_group": "labor",
                        "unit": p_u_ar if is_rtl else p_u_en,
                        "unit_ar": p_u_ar,
                        "unit_en": p_u_en,
                        "currency": ccur,
                        "currency_ar": ccur_ar,
                        "currency_en": ccur_en,
                        "low": bu["period_cost_low"],
                        "high": bu["period_cost_high"],
                        "mean": bu["period_cost_mean"],
                        "quotes": bu["period_quotes"],
                        "sample_count": len(bu["period_quotes"]),
                        "is_regulated_fixed": ps["is_regulated_fixed"],
                        "price_tax_basis": comp["price_tax_basis"],
                        "source_url": comp.get("source_url") or "",
                        "as_of": comp.get("as_of") or "",
                    }
                )
                if bu["extra_period_cost"] > 0:
                    ex_val = bu["extra_period_cost"]
                    ex_lbl_ar = sanitize_rtl_text(bu.get("extra_label") or f"مرافق وتجهيزات: {cname_ar}")
                    ex_lbl_en = bu.get("extra_label") or f"Utilities & Extras: {cname}"
                    primary_inputs.append(
                        {
                            "id": f"{cid}_extra",
                            "pillar": cpillar,
                            "name": ex_lbl_ar if is_rtl else ex_lbl_en,
                            "name_ar": ex_lbl_ar,
                            "name_en": ex_lbl_en,
                            "resource_group": "labor",
                            "unit": p_u_ar if is_rtl else p_u_en,
                            "unit_ar": p_u_ar,
                            "unit_en": p_u_en,
                            "currency": ccur,
                            "currency_ar": ccur_ar,
                            "currency_en": ccur_en,
                            "low": ex_val,
                            "high": ex_val,
                            "mean": ex_val,
                            "quotes": [ex_val],
                            "sample_count": 1,
                            "is_regulated_fixed": True,
                            "price_tax_basis": comp["price_tax_basis"],
                            "source_url": comp.get("source_url") or "",
                            "as_of": comp.get("as_of") or "",
                        }
                    )
                has_fx = ccur != cur and Decimal(str(comp["fx_rate"])) != Decimal("1")
                fx_op = f" × {_fmt_num(comp['fx_rate'])}" if has_fx else ""
                fx_lbl_ar = " × سعر الصرف" if has_fx else ""
                fx_lbl_en = " × FX" if has_fx else ""

                has_extra = bu["extra_period_cost"] > 0 and comp["commercial_discount_pct"] == 0 and comp["includes_tax_pct"] == 0
                num_expr = (
                    f"({_fmt_num(bu['period_cost_mean'], 2)} + {_fmt_num(bu['extra_period_cost'], 2)})"
                    if has_extra
                    else _fmt_num(comp["unit_cost_native"], 2)
                )
                ws = bu["workers_shared"]
                dp = bu["days_per_period"]
                if ws != 1.0 and dp != 1.0:
                    daily_expr = f"[{num_expr} ÷ ({_fmt_num(ws)} × {_fmt_num(dp)})]"
                elif ws != 1.0:
                    daily_expr = f"({num_expr} ÷ {_fmt_num(ws)})"
                elif dp != 1.0:
                    daily_expr = f"({num_expr} ÷ {_fmt_num(dp)})"
                else:
                    daily_expr = num_expr

                md_txt = _fmt_num(bu["paid_man_days"])
                wd_cost_txt = _fmt_num(bu["worker_day_cost"], 2)
                formula = f"{daily_expr} × {md_txt}{fx_op} = {_fmt_num(comp_cost_work, 2)}"
                basis_ar = (
                    f"نصيب العامل اليومي ({wrap_ltr_math(wd_cost_txt)} {ccur_ar}) × "
                    f"إجمالي عمالة البند شاملة معامل ساعات الموقع ({wrap_ltr_math(md_txt)} فرد لكل يوم){fx_lbl_ar}"
                )
                basis_en = (
                    f"Daily Cost per Worker ({wd_cost_txt} {ccur_en}) × "
                    f"Site-Adjusted Man-Days ({md_txt} person-day){fx_lbl_en}"
                )

                raw_step_entries.append(
                    {
                        "pillar": cpillar,
                        "stage_order": sorder,
                        "stage_name": sname,
                        "category": ccat,
                        "component_id": cid,
                        "title_ar": cname_ar,
                        "title_en": cname,
                        "basis_ar": basis_ar,
                        "basis_en": basis_en,
                        "formula": formula,
                        "unit_ar": work_rate_unit_ar,
                        "unit_en": work_rate_unit_en,
                        "amount_work": comp_cost_work,
                        "amount_boq": comp_cost_boq,
                        "unit": f"{cur}/{work_unit}",
                        "kind": "component",
                    }
                )
                continue

            if isinstance(bu, dict) and bu.get("type") == "overtime_shift":
                primary_inputs.append(
                    {
                        "id": f"{cid}_ot_wage",
                        "pillar": cpillar,
                        "name": f"أجر الطاقم اليومي المرجعي للسهرة: {cname_ar}" if is_rtl else f"Reference Crew Daily Wage: {cname}",
                        "name_ar": f"أجر الطاقم اليومي المرجعي للسهرة: {cname_ar}",
                        "name_en": f"Reference Crew Daily Wage: {cname}",
                        "resource_group": "labor",
                        "unit": "يوم" if is_rtl else "day",
                        "unit_ar": "يوم",
                        "unit_en": "day",
                        "currency": ccur,
                        "currency_ar": ccur_ar,
                        "currency_en": ccur_en,
                        "low": bu["crew_daily_wage_low"],
                        "high": bu["crew_daily_wage_high"],
                        "mean": bu["crew_daily_wage_mean"],
                        "quotes": bu["wage_quotes"],
                        "sample_count": len(bu["wage_quotes"]),
                        "is_regulated_fixed": ps["is_regulated_fixed"],
                        "price_tax_basis": comp["price_tax_basis"],
                        "source_url": comp.get("source_url") or "",
                        "as_of": comp.get("as_of") or "",
                    }
                )
                if bu["evening_meal_per_worker"] > 0:
                    ml_val = bu["evening_meal_per_worker"]
                    primary_inputs.append(
                        {
                            "id": f"{cid}_ot_meal",
                            "pillar": cpillar,
                            "name": f"وجبة السهرة للعامل: {cname_ar}" if is_rtl else f"Evening Overtime Meal: {cname}",
                            "name_ar": f"وجبة السهرة للعامل: {cname_ar}",
                            "name_en": f"Evening Overtime Meal: {cname}",
                            "resource_group": "labor",
                            "unit": "وجبة" if is_rtl else "meal",
                            "unit_ar": "وجبة",
                            "unit_en": "meal",
                            "currency": ccur,
                            "currency_ar": ccur_ar,
                            "currency_en": ccur_en,
                            "low": ml_val,
                            "high": ml_val,
                            "mean": ml_val,
                            "quotes": [ml_val],
                            "sample_count": 1,
                            "is_regulated_fixed": True,
                            "price_tax_basis": comp["price_tax_basis"],
                            "source_url": comp.get("source_url") or "",
                            "as_of": comp.get("as_of") or "",
                        }
                    )
                out_u_ar = format_unit_label(bu["output_unit"], True)
                out_u_en = format_unit_label(bu["output_unit"], False)
                prod_u_ar = f"{out_u_ar} لكل يوم"
                prod_u_en = f"{out_u_en}/day"
                has_fx = ccur != cur and Decimal(str(comp["fx_rate"])) != Decimal("1")
                fx_op = f" × {_fmt_num(comp['fx_rate'])}" if has_fx else ""

                w_txt = _fmt_num(bu["crew_daily_wage_mean"], 2)
                std_txt = _fmt_num(bu["standard_shift_hours"])
                ot_h_txt = _fmt_num(bu["overtime_hours"])
                ot_m_txt = _fmt_num(bu["overtime_multiplier"])
                prod_txt = _fmt_num(bu["daily_output"])
                core_ot = f"(({w_txt} ÷ {std_txt}) × {ot_h_txt} × {ot_m_txt})"
                if bu["crew_headcount"] > 0 and bu["evening_meal_per_worker"] > 0:
                    core_ot = f"[{core_ot} + ({_fmt_num(bu['crew_headcount'])} × {_fmt_num(bu['evening_meal_per_worker'], 2)})]"
                if bu["occurrence_share"] != 1.0:
                    core_ot = f"({_fmt_num(bu['occurrence_share'])} × {core_ot})"
                formula = f"{core_ot} ÷ {prod_txt}{fx_op} = {_fmt_num(comp_cost_work, 2)}"
                basis_ar = f"(نسبة السهرة × [علاوة ساعات السهرة + وجبة السهرة]) ÷ الإنتاجية ({wrap_ltr_math(prod_txt)} {prod_u_ar})"
                basis_en = f"(Night Share × [Overtime Wage + Evening Meal]) ÷ Daily Output ({prod_txt} {prod_u_en})"

                raw_step_entries.append(
                    {
                        "pillar": cpillar,
                        "stage_order": sorder,
                        "stage_name": sname,
                        "category": ccat,
                        "component_id": cid,
                        "title_ar": cname_ar,
                        "title_en": cname,
                        "basis_ar": basis_ar,
                        "basis_en": basis_en,
                        "formula": formula,
                        "unit_ar": work_rate_unit_ar,
                        "unit_en": work_rate_unit_en,
                        "amount_work": comp_cost_work,
                        "amount_boq": comp_cost_boq,
                        "unit": f"{cur}/{work_unit}",
                        "kind": "component",
                    }
                )
                continue

            primary_inputs.append(
                {
                    "id": cid,
                    "pillar": cpillar,
                    "name": cname_ar if is_rtl else cname,
                    "name_ar": cname_ar,
                    "name_en": cname,
                    "resource_group": "equipment" if ccat in ("equipment", "logistics") else ("labor" if ccat in ("labor", "subcontract") else "material"),
                    "unit": cunit_ar if is_rtl else cunit_en,
                    "unit_ar": cunit_ar,
                    "unit_en": cunit_en,
                    "currency": ccur,
                    "currency_ar": ccur_ar,
                    "currency_en": ccur_en,
                    "low": ps["low_native_effective"],
                    "high": ps["high_native_effective"],
                    "mean": comp["unit_cost_native"],
                    "quotes": ps["quotes"],
                    "sample_count": ps["sample_count"],
                    "is_regulated_fixed": ps["is_regulated_fixed"],
                    "price_tax_basis": comp["price_tax_basis"],
                    "source_url": comp.get("source_url") or "",
                    "as_of": comp.get("as_of") or "",
                }
            )

            uc_txt = _fmt_num(comp["unit_cost_native"], 2)
            has_fx = ccur != cur and Decimal(str(comp["fx_rate"])) != Decimal("1")
            has_loss = comp["loss_multiplier"] != 1.0
            has_cmult = comp["conversion_multiplier"] != 1.0

            fx_op = f" × {_fmt_num(comp['fx_rate'])}" if has_fx else ""
            loss_op = f" × {_fmt_num(comp['loss_multiplier'])}" if has_loss else ""
            cmult_op = f" × {_fmt_num(comp['conversion_multiplier'])}" if has_cmult else ""

            fx_lbl_ar = " × سعر الصرف" if has_fx else ""
            fx_lbl_en = " × FX" if has_fx else ""
            loss_lbl_ar, loss_lbl_en = _format_loss_labels(comp)
            cmult_lbl_ar = " × معامل التحويل" if has_cmult else ""
            cmult_lbl_en = " × Conv Mult" if has_cmult else ""

            if isinstance(bu, dict) and bu.get("type") == "reuses":
                formula = (
                    f"({_fmt_num(bu['material_qty_per_use'])} ÷ {_fmt_num(bu['reuses_count'])})"
                    f"{cmult_op}{loss_op} × {uc_txt}{fx_op} = {_fmt_num(comp_cost_work, 2)}"
                )
                basis_ar = f"(كمية الاستخدام ({cunit_ar}) ÷ مرات الاستخدام){cmult_lbl_ar}{loss_lbl_ar} × السعر الصافي{fx_lbl_ar}"
                basis_en = f"(Qty per Use ({cunit_en}) ÷ Reuses){cmult_lbl_en}{loss_lbl_en} × Net Rate{fx_lbl_en}"
            elif comp["cost_basis"] == "lump_sum_amortized":
                denom_qty = total_eng_qty if has_conv else analysis_qty
                formula = (
                    f"({_fmt_num(comp['raw_quantity_input'])}{cmult_op}{loss_op} × {uc_txt}{fx_op}) ÷ "
                    f"{_fmt_num(denom_qty, 2)} = {_fmt_num(comp_cost_work, 2)}"
                )
                basis_ar = f"(كمية المقطوعية{cmult_lbl_ar}{loss_lbl_ar} × السعر الصافي{fx_lbl_ar}) ÷ إجمالي الكمية ({work_u_ar})"
                basis_en = f"(Lot Qty{cmult_lbl_en}{loss_lbl_en} × Net Rate{fx_lbl_en}) ÷ Total Quantity ({work_u_en})"
            else:
                q_work = Decimal(str(comp["eng_raw_quantity_input"])) if has_conv else Decimal(str(comp["raw_quantity_input"]))
                formula = f"{_fmt_num(q_work)}{cmult_op}{loss_op} × {uc_txt}{fx_op} = {_fmt_num(comp_cost_work, 2)}"
                basis_ar = f"الكمية ({cunit_ar}){cmult_lbl_ar}{loss_lbl_ar} × السعر الصافي{fx_lbl_ar}"
                basis_en = f"Qty ({cunit_en}){cmult_lbl_en}{loss_lbl_en} × Net Rate{fx_lbl_en}"

            raw_step_entries.append(
                {
                    "pillar": cpillar,
                    "stage_order": sorder,
                    "stage_name": sname,
                    "category": ccat,
                    "component_id": cid,
                    "title_ar": cname_ar,
                    "title_en": cname,
                    "basis_ar": basis_ar,
                    "basis_en": basis_en,
                    "formula": formula,
                    "unit_ar": work_rate_unit_ar,
                    "unit_en": work_rate_unit_en,
                    "amount_work": comp_cost_work,
                    "amount_boq": comp_cost_boq,
                    "unit": f"{cur}/{work_unit}",
                    "kind": "component",
                }
            )

        for adder in st["percentage_adders"]:
            ad_boq = Decimal(str(adder["amount_target"]))
            ad_work = _q2(ad_boq * scale_to_work)
            base_work = _q2(Decimal(str(adder["base_amount"])) * scale_to_work)
            pct_disp = _fmt_num(Decimal(str(adder["pct"])) * Decimal("100"))
            formula = f"{_fmt_num(base_work, 2)} × {pct_disp}% = {_fmt_num(ad_work, 2)}"
            apillar = int(adder.get("pillar") or (6 if has_pillars else 0))
            raw_step_entries.append(
                {
                    "pillar": apillar,
                    "stage_order": sorder,
                    "stage_name": sname,
                    "category": "other",
                    "component_id": "",
                    "title_ar": sanitize_rtl_text(adder["name"]),
                    "title_en": adder["name"],
                    "basis_ar": "وعاء الاحتساب × النسبة المئوية",
                    "basis_en": "Base Amount × Percentage",
                    "formula": formula,
                    "unit_ar": work_rate_unit_ar,
                    "unit_en": work_rate_unit_en,
                    "amount_work": ad_work,
                    "amount_boq": ad_boq,
                    "unit": f"{cur}/{work_unit}",
                    "kind": "adder",
                }
            )

        if st.get("margin"):
            m = st["margin"]
            m_boq = Decimal(str(m["amount_target"]))
            m_work = _q2(m_boq * scale_to_work)
            base_work = _q2(Decimal(str(m["base_amount"])) * scale_to_work)
            pct_disp = _fmt_num(Decimal(str(m["pct"])) * Decimal("100"))
            mpillar = int(m.get("pillar") or st.get("margin_pillar") or (st_default_pillar if st_default_pillar else (6 if has_pillars else 0)))
            if m["mode"] == "markup":
                formula = f"{_fmt_num(base_work, 2)} × {pct_disp}% = {_fmt_num(m_work, 2)}"
                basis_ar = "التكلفة الخاضعة للهامش × نسبة الإضافة"
                basis_en = "Applicable Base × Markup %"
            else:
                formula = f"[{_fmt_num(base_work, 2)} ÷ (1 - {pct_disp}%)] - {_fmt_num(base_work, 2)} = {_fmt_num(m_work, 2)}"
                basis_ar = "[التكلفة ÷ (1 - نسبة الهامش)] - التكلفة"
                basis_en = "[Base ÷ (1 - Margin %)] - Base"
            raw_step_entries.append(
                {
                    "pillar": mpillar,
                    "stage_order": sorder,
                    "stage_name": sname,
                    "category": "other",
                    "component_id": "",
                    "title_ar": f"هامش مرحلة: {sanitize_rtl_text(st['actor'])}",
                    "title_en": m["label"],
                    "basis_ar": basis_ar,
                    "basis_en": basis_en,
                    "formula": formula,
                    "unit_ar": work_rate_unit_ar,
                    "unit_en": work_rate_unit_en,
                    "amount_work": m_work,
                    "amount_boq": m_boq,
                    "unit": f"{cur}/{work_unit}",
                    "kind": "margin",
                }
            )

        if st.get("tax") and not st["tax"]["recoverable"]:
            t = st["tax"]
            t_boq = Decimal(str(t["amount_target"]))
            t_work = _q2(t_boq * scale_to_work)
            base_work = _q2(Decimal(str(t["base_amount"])) * scale_to_work)
            pct_disp = _fmt_num(Decimal(str(t["pct"])) * Decimal("100"))
            formula = f"{_fmt_num(base_work, 2)} × {pct_disp}% = {_fmt_num(t_work, 2)}"
            raw_step_entries.append(
                {
                    "pillar": 6 if has_pillars else 0,
                    "stage_order": sorder,
                    "stage_name": sname,
                    "category": "other",
                    "component_id": "",
                    "title_ar": sanitize_rtl_text(t["name"]),
                    "title_en": t["name"],
                    "basis_ar": "الوعاء الخاضع × نسبة الضريبة غير المستردة",
                    "basis_en": "Taxable Base × Non-Recoverable Tax %",
                    "formula": formula,
                    "unit_ar": work_rate_unit_ar,
                    "unit_en": work_rate_unit_en,
                    "amount_work": t_work,
                    "amount_boq": t_boq,
                    "unit": f"{cur}/{work_unit}",
                    "kind": "non_rec_tax",
                }
            )

    steps: list[dict[str, Any]] = []
    pillar_summary: list[dict[str, Any]] = []
    step_no = 0
    running_work_cost = Decimal("0")

    def _emit_entry(ent: dict[str, Any]) -> None:
        nonlocal step_no
        step_no += 1
        f_str = ent["formula"]
        steps.append(
            {
                "step": step_no,
                "pillar": ent["pillar"],
                "stage_order": ent["stage_order"],
                "stage_name": ent["stage_name"],
                "category": ent["category"],
                "component_id": ent["component_id"],
                "title_ar": ent["title_ar"],
                "title_en": ent["title_en"],
                "basis_ar": ent["basis_ar"],
                "basis_en": ent["basis_en"],
                "formula": f_str,
                "unit_ar": ent["unit_ar"],
                "unit_en": ent["unit_en"],
                "equation_ar": f"{wrap_rtl_math(f_str)} {ent['unit_ar']}",
                "equation_en": f"{f_str} {ent['unit_en']}",
                "amount": float(ent["amount_work"]),
                "unit": ent["unit"],
                "kind": ent["kind"],
            }
        )

    if has_pillars:
        primary_inputs.sort(key=lambda x: int(x.get("pillar") or 99))
        for p_idx in sorted(PILLAR_DEFS.keys()):
            p_entries = [e for e in raw_step_entries if e["pillar"] == p_idx]
            if not p_entries:
                continue
            p_work_sum = Decimal("0")
            p_boq_sum = Decimal("0")
            p_terms: list[str] = []
            for ent in p_entries:
                _emit_entry(ent)
                p_work_sum += ent["amount_work"]
                p_boq_sum += ent["amount_boq"]
                p_terms.append(_fmt_num(ent["amount_work"], 2))
            running_work_cost += p_work_sum
            p_def = PILLAR_DEFS[p_idx]
            sub_f = f"{' + '.join(p_terms)} = {_fmt_num(p_work_sum, 2)}" if len(p_terms) > 1 else _fmt_num(p_work_sum, 2)
            cum_txt = _fmt_num(running_work_cost, 2)
            step_no += 1
            steps.append(
                {
                    "step": step_no,
                    "pillar": p_idx,
                    "stage_order": p_entries[-1]["stage_order"],
                    "stage_name": p_entries[-1]["stage_name"],
                    "category": "subtotal",
                    "component_id": "",
                    "title_ar": f"إجمالي {p_def['title_ar']}",
                    "title_en": f"Subtotal - {p_def['title_en']}",
                    "basis_ar": f"مجموع عناصر المحور (الإجمالي التراكمي: {wrap_ltr_math(cum_txt)} {work_rate_unit_ar})",
                    "basis_en": f"Sum of pillar items (Cumulative: {cum_txt} {work_rate_unit_en})",
                    "formula": sub_f,
                    "unit_ar": work_rate_unit_ar,
                    "unit_en": work_rate_unit_en,
                    "equation_ar": f"{wrap_rtl_math(sub_f)} {work_rate_unit_ar}",
                    "equation_en": f"{sub_f} {work_rate_unit_en}",
                    "amount": float(p_work_sum),
                    "unit": f"{cur}/{work_unit}",
                    "kind": "pillar_subtotal",
                }
            )
            pillar_summary.append(
                {
                    "pillar": p_idx,
                    "title_ar": p_def["title_ar"],
                    "title_en": p_def["title_en"],
                    "amount_work": float(_q2(p_work_sum)),
                    "amount_boq": float(_q2(p_boq_sum)),
                }
            )
        # Emit any uncategorized pillar==0 items if mixed
        for ent in [e for e in raw_step_entries if e["pillar"] not in PILLAR_DEFS]:
            _emit_entry(ent)
            running_work_cost += ent["amount_work"]
    else:
        for st in stages:
            sorder = st["order"]
            sname = st["name"]
            st_entries = [e for e in raw_step_entries if e["stage_order"] == sorder]
            for ent in st_entries:
                _emit_entry(ent)
            st_net_boq = Decimal(str(st["stage_net_addition"]))
            st_net_work = _q2(st_net_boq * scale_to_work)
            running_work_cost += st_net_work
            if len(stages) > 1:
                step_no += 1
                st_terms = [_fmt_num(e["amount_work"], 2) for e in st_entries]
                sub_formula = (
                    f"{' + '.join(st_terms)} = {_fmt_num(st_net_work, 2)}"
                    if len(st_terms) > 1
                    else f"{_fmt_num(st_net_work, 2)}"
                )
                cum_txt = _fmt_num(running_work_cost, 2)
                steps.append(
                    {
                        "step": step_no,
                        "pillar": 0,
                        "stage_order": sorder,
                        "stage_name": sname,
                        "category": "subtotal",
                        "component_id": "",
                        "title_ar": f"إجمالي مرحلة: {sanitize_rtl_text(sname)}",
                        "title_en": f"Stage Subtotal: {sname}",
                        "basis_ar": f"مجموع بنود المرحلة (الإجمالي التراكمي حتى نهاية المرحلة: {wrap_ltr_math(cum_txt)} {work_rate_unit_ar})",
                        "basis_en": f"Sum of stage items (Cumulative total: {cum_txt} {work_rate_unit_en})",
                        "formula": sub_formula,
                        "unit_ar": work_rate_unit_ar,
                        "unit_en": work_rate_unit_en,
                        "equation_ar": f"{wrap_rtl_math(sub_formula)} {work_rate_unit_ar}",
                        "equation_en": f"{sub_formula} {work_rate_unit_en}",
                        "amount": float(st_net_work),
                        "unit": f"{cur}/{work_unit}",
                        "kind": "stage_subtotal",
                    }
                )

    net_boq = Decimal(str(summary["net_unit_rate_ex_recoverable_tax"]))
    net_eng = _q2(net_boq / eng_to_boq) if has_conv else net_boq

    if has_conv:
        step_no += 1
        conv_formula = f"{_fmt_num(net_eng, 2)} × {_fmt_num(eng_to_boq)} = {_fmt_num(net_boq, 2)}"
        steps.append(
            {
                "step": step_no,
                "pillar": 0,
                "stage_order": len(stages) + 1,
                "stage_name": "",
                "category": "conversion",
                "component_id": "",
                "title_ar": f"تحويل التكلفة المباشرة من {work_u_ar} إلى وحدة المقايسة {item_u_ar}",
                "title_en": f"Convert Direct Cost from {work_u_en} to BOQ Unit {item_u_en}",
                "basis_ar": f"تكلفة {work_u_ar} × معامل التحويل لوحدة المقايسة",
                "basis_en": f"Cost per {work_u_en} × Conversion Factor",
                "formula": conv_formula,
                "unit_ar": boq_rate_unit_ar,
                "unit_en": boq_rate_unit_en,
                "equation_ar": f"{wrap_rtl_math(conv_formula)} {boq_rate_unit_ar}",
                "equation_en": f"{conv_formula} {boq_rate_unit_en}",
                "amount": float(net_boq),
                "unit": f"{cur}/{item_unit}",
                "kind": "unit_conversion",
            }
        )

    if analysis_qty != Decimal("1"):
        step_no += 1
        tot_net = Decimal(str(summary["total_project_net_cost"]))
        tot_formula = f"{_fmt_num(net_boq, 2)} × {_fmt_num(analysis_qty, 2)} = {_fmt_num(tot_net, 2)}"
        steps.append(
            {
                "step": step_no,
                "pillar": 0,
                "stage_order": len(stages) + 1,
                "stage_name": "",
                "category": "total",
                "component_id": "",
                "title_ar": f"إجمالي التكلفة المباشرة لكامل كمية البند ({wrap_ltr_math(_fmt_num(analysis_qty, 2))} {item_u_ar})",
                "title_en": f"Total Direct Cost for Full BOQ Quantity ({_fmt_num(analysis_qty, 2)} {item_u_en})",
                "basis_ar": f"تكلفة وحدة المقايسة ({item_u_ar}) × إجمالي كمية المقايسة",
                "basis_en": f"Net Unit Cost ({item_u_en}) × Full BOQ Quantity",
                "formula": tot_formula,
                "unit_ar": cur_ar,
                "unit_en": cur_en,
                "equation_ar": f"{wrap_rtl_math(tot_formula)} {cur_ar}",
                "equation_en": f"{tot_formula} {cur_en}",
                "amount": float(tot_net),
                "unit": cur,
                "kind": "project_total",
            }
        )

    return primary_inputs, steps, pillar_summary


def build_verification_gate(
    stages: list[dict[str, Any]],
    confidence_summary: dict[str, Any],
    diagnostics: list[dict[str, Any]],
    market_reconciliation: dict[str, Any] | None,
    non_mean_components: list[str],
    enforce_six_pillars: bool = False,
) -> dict[str, Any]:
    """Deterministic single-pass Engineering Self-Audit & Verification Gate."""
    all_comps = [c for st in stages for c in st["components"] if c["cost_target"] > 0]
    assumed_comps = [c["id"] for c in all_comps if c["confidence"] == "assumed"]
    unsourced_comps = [c["id"] for c in all_comps if not c.get("source_url")]
    zero_assumed_ok = len(assumed_comps) == 0

    mean_ok = len(non_mean_components) == 0

    labor_comps = [c for c in all_comps if c["category"] == "labor"]
    factored_labor = [c["id"] for c in labor_comps if isinstance(c.get("buildup"), dict)]
    crew_ok = (len(labor_comps) == 0) or (len(factored_labor) == len(labor_comps))

    completeness_codes = {
        "EX_WORKS_MISSING_FREIGHT_CHECK",
        "MISSING_SITE_HANDLING_CHECK",
        "BARE_WAGE_MISSING_BURDEN_CHECK",
        "MISSING_ACCESSORIES_OR_QC_CHECK",
    }
    warning_codes = {
        d["code"]
        for d in diagnostics
        if d.get("severity") == "warning"
        and d["code"] not in {"SMALL_BATCH_FIXED_COST_DOMINANCE", "HIGH_FX_EXPOSURE", "NON_RECOVERABLE_TAX_LEAKAGE"}
    }
    tax_unit_ok = len(warning_codes - ({"MISSING_MARKET_TRIANGULATION_RANGE", "MARKET_ENVELOPE_DIVERGENCE"} | completeness_codes)) == 0
    mkt_ok = bool(market_reconciliation and market_reconciliation.get("status") == "RECONCILED_WITHIN_MARKET")
    active_completeness_warns = sorted(warning_codes & completeness_codes)

    checks = [
        {
            "id": "zero_assumed_inputs",
            "passed": zero_assumed_ok,
            "label_ar": "خلو البند من أي أرقام مفترضة بلا مصدر",
            "label_en": "Zero unsourced assumed numbers",
            "detail_ar": "جميع المدخلات موثقة بمصادر مرجعية" if zero_assumed_ok else f"مدخلات مفترضة تحتاج توثيق: {assumed_comps}",
            "detail_en": "All inputs backed by verified or benchmarked sources" if zero_assumed_ok else f"Assumed inputs requiring source: {assumed_comps}",
        },
        {
            "id": "range_mean_pricing",
            "passed": mean_ok,
            "label_ar": "اعتماد المتوسط الحسابي الفعلي لنطاقات السوق",
            "label_en": "Arithmetic mean applied across market ranges",
            "detail_ar": "جميع المدخلات متعددة العروض مسعرة بالمتوسط الحسابي" if mean_ok else f"مدخلات لم تلتزم بالمتوسط: {non_mean_components}",
            "detail_en": "All multi-quote inputs priced at exact arithmetic mean" if mean_ok else f"Non-mean overrides: {non_mean_components}",
        },
        {
            "id": "crew_productivity_buildup",
            "passed": crew_ok,
            "label_ar": "تفكيك المصنعيات بالطاقم والأجر اليومي والإنتاجية",
            "label_en": "Workmanship built from crew wages and productivity",
            "detail_ar": "تم بناء المصنعيات من الطواقم والإنتاجيات" if crew_ok else "توجد بنود عمالة مقطوعة يفضل تفكيكها بالطاقم والإنتاجية",
            "detail_en": "Labor built from crew composition and daily output" if crew_ok else "Flat labor items detected; prefer crew & productivity build-up",
        },
        {
            "id": "unit_and_tax_consistency",
            "passed": tax_unit_ok,
            "label_ar": "سلامة الوحدات والضرائب وعدم ازدواجية النقل أو الهوامش",
            "label_en": "Unit, tax basis, freight, and margin consistency",
            "detail_ar": "لا توجد ازدواجية أو تناقض ضريبي أو هندسي" if tax_unit_ok else f"ملاحظات تحتاج مراجعة: {sorted(warning_codes - completeness_codes)}",
            "detail_en": "Zero tax, freight, or margin duplication warnings" if tax_unit_ok else f"Active checks: {sorted(warning_codes - completeness_codes)}",
        },
        {
            "id": "market_envelope_reconciliation",
            "passed": mkt_ok,
            "label_ar": "مطابقة التكلفة المحسوبة لنطاق السوق المرجعي",
            "label_en": "Reconciliation within independent market range",
            "detail_ar": "التكلفة المباشرة تقع داخل النطاق الفعلي للسوق" if mkt_ok else "التكلفة خارج النطاق المرجعي أو النطاق غير محدد",
            "detail_en": "Direct Cost reconciled inside independent market range" if mkt_ok else "Outside market envelope or envelope missing",
        },
    ]

    if enforce_six_pillars or active_completeness_warns:
        six_ok = len(active_completeness_warns) == 0
        checks.append(
            {
                "id": "six_pillar_completeness",
                "passed": six_ok,
                "label_ar": "اكتمال محاور التكلفة الـ 6 (النقل والتشوين والإكسسوارات والمعمل والإعاشة والسهرات والأعباء)",
                "label_en": "6-Pillar completeness (freight, handling, accessories, QC, crew burden, overtime & levies)",
                "detail_ar": "تمت تغطية جميع محاور التكلفة الـ 6 من الأرقام الأولية" if six_ok else f"محاور ناقصة تحتاج استكمال: {active_completeness_warns}",
                "detail_en": "All 6 physical and labor-burden pillars covered" if six_ok else f"Incomplete pillars: {active_completeness_warns}",
            }
        )

    blocking = [ch["id"] for ch in checks if not ch["passed"] and ch["id"] != "crew_productivity_buildup"]
    return {
        "passed": len(blocking) == 0,
        "strict_all_passed": all(ch["passed"] for ch in checks),
        "max_fix_passes": 1,
        "unsourced_component_ids": unsourced_comps,
        "checks": checks,
        "blocking_issues": blocking,
    }
