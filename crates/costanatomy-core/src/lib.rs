#![forbid(unsafe_code)]
#![deny(
    clippy::unwrap_used,
    clippy::expect_used,
    clippy::panic,
    clippy::todo,
    clippy::unimplemented,
    clippy::indexing_slicing
)]

//! Pure-Rust deterministic fixed-point BOQ Direct Cost calculation and OOXML kernel.
//!
//! Designed for 0.00-minor-unit Quad-Surface Parity with CostAnatomy's pure-Python
//! `decimal.Decimal` (`ROUND_HALF_UP`), LibreOffice Calc OOXML, and Node.js 24-decimal BigInt.

pub mod xlsx;

use indexmap::IndexMap;
use rust_decimal::prelude::ToPrimitive;
use rust_decimal::{Decimal, RoundingStrategy};
use serde::Serialize;
use serde_json::{json, Map, Value};
use std::cmp::Reverse;
use std::collections::{BTreeMap, BTreeSet, BinaryHeap};
use std::fmt;
use std::str::FromStr;

pub use xlsx::render_rate_buildup_xlsx_bytes;

pub const CORE_VERSION: &str = "0.0.1";
pub const MAX_JSON_NESTING_DEPTH: usize = 64;

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum CoreError {
    Validation(String),
    Xlsx(String),
}

impl fmt::Display for CoreError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Validation(msg) | Self::Xlsx(msg) => f.write_str(msg),
        }
    }
}

impl std::error::Error for CoreError {}

#[inline]
pub fn max_decimal_magnitude() -> Decimal {
    Decimal::from(1_000_000_000_000_000_000i64)
}

#[inline]
pub fn min_divisor() -> Decimal {
    Decimal::new(1, 9)
}

#[inline]
pub fn q_dec(val: Decimal, decimals: i32) -> Decimal {
    let dp = decimals.clamp(0, 12) as u32;
    val.round_dp_with_strategy(dp, RoundingStrategy::MidpointAwayFromZero)
}

#[inline]
pub fn q2(val: Decimal) -> Decimal {
    q_dec(val, 2)
}

#[inline]
pub fn q4(val: Decimal) -> Decimal {
    q_dec(val, 4)
}

#[inline]
pub fn q8(val: Decimal) -> Decimal {
    q_dec(val, 8)
}

#[inline]
pub fn q12(val: Decimal) -> Decimal {
    q_dec(val, 12)
}

#[inline]
pub fn money_dec_to_f64(val: Decimal) -> f64 {
    val.to_f64().unwrap_or(0.0)
}

fn checked_add_val(a: Decimal, b: Decimal, ctx: &str) -> Result<Decimal, CoreError> {
    a.checked_add(b)
        .ok_or_else(|| CoreError::Validation(format!("Numeric overflow in addition ({ctx}).")))
}

fn checked_sub_val(a: Decimal, b: Decimal, ctx: &str) -> Result<Decimal, CoreError> {
    a.checked_sub(b)
        .ok_or_else(|| CoreError::Validation(format!("Numeric overflow in subtraction ({ctx}).")))
}

fn checked_mul_val(a: Decimal, b: Decimal, ctx: &str) -> Result<Decimal, CoreError> {
    a.checked_mul(b).ok_or_else(|| {
        CoreError::Validation(format!("Numeric overflow in multiplication ({ctx})."))
    })
}

fn checked_div_val(a: Decimal, b: Decimal, ctx: &str) -> Result<Decimal, CoreError> {
    if b.is_zero() {
        return Err(CoreError::Validation(format!(
            "Division by zero in '{ctx}'."
        )));
    }
    a.checked_div(b)
        .ok_or_else(|| CoreError::Validation(format!("Numeric overflow in division ({ctx}).")))
}

/// Linear pre-parse nesting-depth guard preventing deeply nested JSON stack-overflow bombs.
pub fn check_json_nesting_depth(raw: &[u8]) -> Result<(), CoreError> {
    let mut depth: usize = 0;
    let mut in_string = false;
    let mut escaped = false;
    for &b in raw {
        if in_string {
            if escaped {
                escaped = false;
            } else if b == b'\\' {
                escaped = true;
            } else if b == b'"' {
                in_string = false;
            }
            continue;
        }
        match b {
            b'"' => in_string = true,
            b'{' | b'[' => {
                depth = depth.saturating_add(1);
                if depth > MAX_JSON_NESTING_DEPTH {
                    return Err(CoreError::Validation(format!(
                        "JSON nesting depth exceeds maximum allowed bound ({MAX_JSON_NESTING_DEPTH})."
                    )));
                }
            }
            b'}' | b']' => {
                depth = depth.saturating_sub(1);
            }
            _ => {}
        }
    }
    Ok(())
}

fn parse_plain_decimal(token: &str, field: &str) -> Result<Decimal, CoreError> {
    let trimmed = token.trim();
    if trimmed.is_empty() {
        return Err(CoreError::Validation(format!(
            "Invalid empty numeric value for '{field}'."
        )));
    }
    let (neg, unsigned) = if let Some(rest) = trimmed.strip_prefix('-') {
        (true, rest)
    } else if let Some(rest) = trimmed.strip_prefix('+') {
        (false, rest)
    } else {
        (false, trimmed)
    };
    if unsigned.is_empty() {
        return Err(CoreError::Validation(format!(
            "Invalid numeric value for '{field}': {token:?}"
        )));
    }

    let (int_raw, frac_raw) = match unsigned.split_once('.') {
        Some((i_part, f_part)) => {
            if f_part.contains('.') {
                return Err(CoreError::Validation(format!(
                    "Invalid numeric value for '{field}': {token:?}"
                )));
            }
            (i_part, f_part)
        }
        None => (unsigned, ""),
    };
    if int_raw.is_empty() && frac_raw.is_empty() {
        return Err(CoreError::Validation(format!(
            "Invalid numeric value for '{field}': {token:?}"
        )));
    }
    if !int_raw.chars().all(|c| c.is_ascii_digit()) || !frac_raw.chars().all(|c| c.is_ascii_digit())
    {
        return Err(CoreError::Validation(format!(
            "Invalid numeric value for '{field}': {token:?}"
        )));
    }

    let int_clean = int_raw.trim_start_matches('0');
    if int_clean.len() > 28 {
        return Err(CoreError::Validation(format!(
            "Field '{field}' magnitude exceeds maximum supported bound: {token:?}"
        )));
    }
    let int_norm = if int_clean.is_empty() { "0" } else { int_clean };
    let max_frac = 28usize.saturating_sub(int_norm.len().min(28));
    let frac_trunc: String = frac_raw.chars().take(max_frac.max(1)).collect();
    let candidate = if frac_raw.is_empty() {
        if neg && int_norm != "0" {
            format!("-{int_norm}")
        } else {
            int_norm.to_owned()
        }
    } else if neg && (int_norm != "0" || frac_trunc.chars().any(|c| c != '0')) {
        format!("-{int_norm}.{frac_trunc}")
    } else {
        format!("{int_norm}.{frac_trunc}")
    };

    Decimal::from_str(&candidate).map_err(|_| {
        CoreError::Validation(format!("Invalid numeric value for '{field}': {token:?}"))
    })
}

pub fn parse_decimal_token(raw: &str, field: &str) -> Result<Decimal, CoreError> {
    let txt = raw.trim();
    if txt.is_empty() {
        return Err(CoreError::Validation(format!(
            "Invalid numeric value for '{field}': {raw:?}"
        )));
    }
    let low = txt.to_ascii_lowercase();
    if matches!(
        low.as_str(),
        "nan" | "+nan" | "-nan" | "inf" | "+inf" | "-inf" | "infinity" | "+infinity" | "-infinity"
    ) {
        return Err(CoreError::Validation(format!(
            "Field '{field}' must be a finite number, got {raw:?}."
        )));
    }

    let dec = if let Some((mant_s, exp_s)) = txt.split_once(['e', 'E']) {
        let exp: i32 = exp_s.trim().parse::<i32>().map_err(|_| {
            CoreError::Validation(format!(
                "Field '{field}' exponent exceeds supported range: {raw:?}."
            ))
        })?;
        let mant = parse_plain_decimal(mant_s, field)?;
        if mant.is_zero() {
            Decimal::ZERO
        } else if exp > 28 {
            return Err(CoreError::Validation(format!(
                "Field '{field}' magnitude exceeds maximum supported bound ({}): {raw:?}.",
                max_decimal_magnitude()
            )));
        } else if exp < -32 {
            Decimal::ZERO
        } else if exp >= 0 {
            let mut acc = mant;
            for _ in 0..exp {
                acc = checked_mul_val(acc, Decimal::TEN, field)?;
            }
            acc
        } else {
            let mut acc = mant;
            for _ in 0..exp.unsigned_abs() {
                acc = checked_div_val(acc, Decimal::TEN, field)?;
            }
            acc
        }
    } else {
        parse_plain_decimal(txt, field)?
    };

    let bound = max_decimal_magnitude();
    if dec.abs() > bound {
        return Err(CoreError::Validation(format!(
            "Field '{field}' magnitude exceeds maximum supported bound ({bound}): {raw:?}."
        )));
    }
    Ok(dec)
}

pub fn parse_decimal_value(val: &Value, field: &str) -> Result<Decimal, CoreError> {
    match val {
        Value::Bool(_) => Err(CoreError::Validation(format!(
            "Field '{field}' must be numeric, not boolean."
        ))),
        Value::Number(n) => parse_decimal_token(n.as_str(), field),
        Value::String(s) => parse_decimal_token(s, field),
        _ => Err(CoreError::Validation(format!(
            "Field '{field}' must be numeric."
        ))),
    }
}

fn parse_opt_decimal(
    obj: &Map<String, Value>,
    key: &str,
    field: &str,
    default: Decimal,
) -> Result<Decimal, CoreError> {
    match obj.get(key) {
        None | Some(Value::Null) => Ok(default),
        Some(v) => parse_decimal_value(v, field),
    }
}

fn parse_strict_bool(
    obj: &Map<String, Value>,
    key: &str,
    default: bool,
    field: &str,
) -> Result<bool, CoreError> {
    match obj.get(key) {
        None | Some(Value::Null) => Ok(default),
        Some(Value::Bool(b)) => Ok(*b),
        Some(other) => Err(CoreError::Validation(format!(
            "Field '{field}' must be a boolean (true/false), got {other}."
        ))),
    }
}

fn parse_opt_string(
    obj: &Map<String, Value>,
    key: &str,
    field: &str,
    default: &str,
) -> Result<String, CoreError> {
    match obj.get(key) {
        None | Some(Value::Null) => Ok(default.to_owned()),
        Some(Value::String(s)) => Ok(s.clone()),
        Some(_) => Err(CoreError::Validation(format!(
            "Field '{field}' must be a string."
        ))),
    }
}

fn validate_source_url(val: Option<&Value>, field: &str) -> Result<String, CoreError> {
    let raw = match val {
        None | Some(Value::Null) => return Ok(String::new()),
        Some(Value::String(s)) => s,
        Some(_) => {
            return Err(CoreError::Validation(format!(
                "Field '{field}' must be a string."
            )));
        }
    };
    let txt = raw.trim();
    if txt.is_empty() {
        return Ok(String::new());
    }
    let low = txt.to_ascii_lowercase();
    let rest = if let Some(r) = low.strip_prefix("https://") {
        r
    } else if let Some(r) = low.strip_prefix("http://") {
        r
    } else {
        return Err(CoreError::Validation(format!(
            "Field '{field}' must use http:// or https:// scheme, got {raw:?}."
        )));
    };
    if rest.is_empty() || txt.chars().any(char::is_whitespace) {
        return Err(CoreError::Validation(format!(
            "Field '{field}' must use http:// or https:// scheme, got {raw:?}."
        )));
    }
    Ok(txt.to_owned())
}

pub fn get_currency_decimals(currency_code: &str) -> i32 {
    match currency_code.trim().to_ascii_uppercase().as_str() {
        "JPY" | "KRW" | "VND" | "IDR" | "CLP" | "PYG" | "UGX" | "RWF" | "HUF" | "ISK" | "TWD"
        | "LBP" | "SYP" => 0,
        "KWD" | "BHD" | "OMR" | "JOD" | "TND" | "LYD" | "IQD" => 3,
        _ => 2,
    }
}

/// Exact match to Python's `Decimal.adjusted()` (`len(digits) + exponent - 1`).
pub fn decimal_adjusted(val: Decimal) -> i32 {
    if val.is_zero() {
        return 0;
    }
    let norm = val.normalize();
    let mant = norm.mantissa().unsigned_abs();
    let ndigits = mant.to_string().len() as i32;
    let scale = norm.scale() as i32;
    ndigits.saturating_sub(scale).saturating_sub(1)
}

pub fn compute_calc_decimals(cur_dec: i32, eng_to_boq: Decimal) -> i32 {
    if eng_to_boq < Decimal::new(1, 1) {
        let extra = (-decimal_adjusted(eng_to_boq)).max(0);
        cur_dec.saturating_add(extra).min(6)
    } else {
        cur_dec
    }
}

fn contains_arabic(text: &str) -> bool {
    text.chars().any(|c| {
        let cp = u32::from(c);
        (0x0600..=0x06FF).contains(&cp)
            || (0x0750..=0x077F).contains(&cp)
            || (0x08A0..=0x08FF).contains(&cp)
            || (0xFB50..=0xFDFF).contains(&cp)
            || (0xFE70..=0xFEFF).contains(&cp)
    })
}

fn detect_rtl_and_lang(
    project: &Map<String, Value>,
    stages: &[Map<String, Value>],
) -> (bool, &'static str) {
    if let Some(Value::String(lang)) = project.get("language") {
        if lang.trim().eq_ignore_ascii_case("ar") {
            return (true, "ar");
        }
    }
    for k in [
        "item_name",
        "location",
        "specification_summary",
        "asker_role",
    ] {
        if let Some(Value::String(s)) = project.get(k) {
            if contains_arabic(s) {
                return (true, "ar");
            }
        }
    }
    for st in stages {
        for k in ["name", "actor"] {
            if let Some(Value::String(s)) = st.get(k) {
                if contains_arabic(s) {
                    return (true, "ar");
                }
            }
        }
        if let Some(Value::Array(comps)) = st.get("components") {
            for c_val in comps {
                if let Some(c) = c_val.as_object() {
                    for k in ["name", "notes"] {
                        if let Some(Value::String(s)) = c.get(k) {
                            if contains_arabic(s) {
                                return (true, "ar");
                            }
                        }
                    }
                    if let Some(Value::Object(bu)) = c.get("buildup") {
                        if let Some(Value::Array(crew)) = bu.get("crew") {
                            for m in crew {
                                if let Some(Value::String(r)) =
                                    m.as_object().and_then(|o| o.get("role"))
                                {
                                    if contains_arabic(r) {
                                        return (true, "ar");
                                    }
                                }
                            }
                        }
                    }
                }
            }
        }
    }
    (false, "en")
}

fn strip_ar_al(token: &str) -> String {
    token
        .split_whitespace()
        .map(|w| {
            if w.chars().count() > 3 {
                if let Some(stripped) = w.strip_prefix("ال") {
                    return stripped;
                }
            }
            w
        })
        .collect::<Vec<_>>()
        .join(" ")
}

fn collapse_ws_lower(s: &str) -> String {
    s.split_whitespace()
        .collect::<Vec<_>>()
        .join(" ")
        .to_lowercase()
}

fn strip_parenthetical_notes(s: &str) -> String {
    let mut out = String::with_capacity(s.len());
    let mut depth: usize = 0;
    for ch in s.chars() {
        match ch {
            '(' | '[' => depth = depth.saturating_add(1),
            ')' | ']' => {
                depth = depth.saturating_sub(1);
                if depth == 0 {
                    out.push(' ');
                }
            }
            _ if depth == 0 => out.push(ch),
            _ => {}
        }
    }
    collapse_ws_lower(&out)
}

fn extract_role_tokens(role_text: &str) -> BTreeSet<String> {
    let primary = strip_parenthetical_notes(role_text);
    let mut toks = BTreeSet::new();
    for part in primary.split(['/', '|', '&', '،', ',']) {
        let cleaned_part: String = part
            .chars()
            .map(|c| {
                if matches!(c, '\u{2014}' | '\u{2013}' | '-' | ':') {
                    ' '
                } else {
                    c
                }
            })
            .collect();
        let norm = collapse_ws_lower(&cleaned_part);
        if !norm.is_empty() {
            toks.insert(strip_ar_al(&norm));
            toks.insert(norm);
        }
    }
    if !primary.is_empty() {
        toks.insert(strip_ar_al(&primary));
        toks.insert(primary);
    }
    toks.into_iter().filter(|t| !t.is_empty()).collect()
}

const SUBCONTRACTOR_MARKERS: &[&str] = &[
    "subcontractor",
    "sub-contractor",
    "sub contractor",
    "مقاول باطن",
    "مقاول الباطن",
    "مقاولين باطن",
];

fn extract_subcon_qualifier(role_text: &str) -> String {
    let full = collapse_ws_lower(role_text);
    if let Some(open_idx) = full.find(['(', '[']) {
        let after = full
            .chars()
            .skip(full[..open_idx].chars().count() + 1)
            .collect::<String>();
        if let Some(close_pos) = after.find([')', ']']) {
            let inner = collapse_ws_lower(&after[..close_pos]);
            let q_norm = strip_ar_al(&inner);
            if !q_norm.is_empty()
                && !matches!(
                    q_norm.as_str(),
                    "direct" | "specialist" | "specialized" | "متخصص" | "مباشر"
                )
            {
                return q_norm;
            }
        }
    }
    let mut stripped = full;
    for m in SUBCONTRACTOR_MARKERS {
        stripped = stripped.replace(m, " ");
    }
    let cleaned: String = stripped
        .chars()
        .map(|c| {
            if matches!(
                c,
                '(' | '[' | ')' | ']' | '\u{2014}' | '\u{2013}' | '-' | ':' | '/' | '،' | ','
            ) {
                ' '
            } else {
                c
            }
        })
        .collect();
    let generic_en = [
        "specialist",
        "specialized",
        "trade",
        "nominated",
        "domestic",
        "metered",
        "certified",
        "approved",
        "direct",
        "sub",
        "contractor",
    ];
    let generic_ar = ["مقاول", "باطن", "متخصص", "تخصصي", "معتمد", "فرعي"];
    let mut rem = Vec::new();
    for w in cleaned.split_whitespace() {
        let w_al = strip_ar_al(w);
        if generic_en.contains(&w) || generic_ar.contains(&w_al.as_str()) {
            continue;
        }
        rem.push(w_al);
    }
    rem.join(" ")
}

pub fn actor_matches_asker(actor: &str, asker_role: &str) -> bool {
    let asker_full = collapse_ws_lower(asker_role);
    let actor_full = collapse_ws_lower(actor);
    if asker_full.is_empty() || actor_full.is_empty() {
        return false;
    }
    let head_of = |s: &str| -> String {
        let part = s
            .split(['(', '[', '\u{2014}', '\u{2013}', '-', ':', '/', '،', ','])
            .next()
            .unwrap_or("");
        collapse_ws_lower(part)
    };
    let asker_head = head_of(&asker_full);
    let actor_head = head_of(&actor_full);

    let actor_is_sub = SUBCONTRACTOR_MARKERS.iter().any(|m| actor_full.contains(m));
    let asker_is_sub = SUBCONTRACTOR_MARKERS.iter().any(|m| asker_full.contains(m));
    if actor_is_sub && !asker_is_sub {
        return false;
    }
    if asker_is_sub && !actor_is_sub {
        return false;
    }
    if asker_is_sub && actor_is_sub {
        let qa = extract_subcon_qualifier(asker_role);
        let qb = extract_subcon_qualifier(actor);
        if !qa.is_empty() && !qb.is_empty() && qa != qb {
            return false;
        }
        return true;
    }

    let asker_tokens = extract_role_tokens(asker_role);
    let actor_tokens = extract_role_tokens(actor);

    let mc_syns = [
        "main contractor",
        "general contractor",
        "prime contractor",
        "gc",
        "المقاول العام",
        "مقاول عام",
        "المقاول الرئيسي",
        "مقاول رئيسي",
    ];
    let mut norm_mc = BTreeSet::new();
    for s in mc_syns {
        norm_mc.insert(s.to_owned());
        norm_mc.insert(strip_ar_al(s));
    }
    let asker_is_mc = asker_tokens.iter().any(|t| norm_mc.contains(t));
    if asker_is_mc {
        if actor_tokens.iter().any(|t| norm_mc.contains(t)) {
            return true;
        }
        if actor_full
            .split(|c: char| !c.is_alphanumeric())
            .any(|w| w == "gc")
        {
            return true;
        }
        for syn in [
            "main contractor",
            "general contractor",
            "prime contractor",
            "المقاول العام",
            "مقاول عام",
            "المقاول الرئيسي",
            "مقاول رئيسي",
        ] {
            if actor_full.contains(syn) {
                return true;
            }
        }
        return false;
    }

    let owner_syns = [
        "owner",
        "developer",
        "client",
        "employer",
        "investor",
        "project owner",
        "المالك",
        "مالك",
        "المطور",
        "مطور",
        "المطور العقاري",
        "مطور عقاري",
        "العميل",
        "عميل",
        "رب العمل",
    ];
    let mut norm_owner = BTreeSet::new();
    for s in owner_syns {
        norm_owner.insert(s.to_owned());
        norm_owner.insert(strip_ar_al(s));
    }
    if asker_tokens.iter().any(|t| norm_owner.contains(t))
        && actor_tokens.iter().any(|t| norm_owner.contains(t))
    {
        return true;
    }

    let mfr_syns = [
        "manufacturer",
        "fabricator",
        "factory",
        "producer",
        "mill",
        "plant",
        "المصنع",
        "مصنع",
        "الشركة المصنعة",
        "مُصنّع",
        "مصنّع",
        "ورشة تصنيع",
    ];
    let mut norm_mfr = BTreeSet::new();
    for s in mfr_syns {
        norm_mfr.insert(s.to_owned());
        norm_mfr.insert(strip_ar_al(s));
    }
    if asker_tokens.iter().any(|t| norm_mfr.contains(t))
        && actor_tokens.iter().any(|t| norm_mfr.contains(t))
    {
        return true;
    }

    actor_full == asker_full
        || actor_head == asker_full
        || (!asker_head.is_empty() && actor_head == asker_head)
        || asker_tokens.iter().any(|t| actor_tokens.contains(t))
}

fn adder_embeds_asker_ohp(adder_name: &str, actor: &str, asker_role: &str) -> bool {
    let low_name = collapse_ws_lower(adder_name);
    let ohp_kws = [
        "oh&p",
        "ohp",
        "overhead",
        "profit",
        "margin",
        "markup",
        "selling price",
        "هامش ربح",
        "ربح المقاول",
        "مصاريف إدارية وأرباح",
    ];
    if !ohp_kws.iter().any(|kw| low_name.contains(kw)) {
        return false;
    }
    if actor_matches_asker(actor, asker_role) {
        return true;
    }
    let asker_full = collapse_ws_lower(asker_role);
    let asker_head = asker_full
        .split(['(', '[', '\u{2014}', '\u{2013}', '-', ':', '/', '،', ','])
        .next()
        .map(collapse_ws_lower)
        .unwrap_or_default();
    let mc_syns = [
        "main contractor",
        "general contractor",
        "prime contractor",
        "gc",
        "المقاول العام",
        "مقاول عام",
        "المقاول الرئيسي",
        "مقاول رئيسي",
    ];
    let asker_is_mc =
        mc_syns.contains(&asker_full.as_str()) || mc_syns.contains(&asker_head.as_str());
    if asker_is_mc
        && [
            "main contractor",
            "general contractor",
            "gc ",
            "المقاول العام",
            "المقاول الرئيسي",
        ]
        .iter()
        .any(|kw| low_name.contains(kw))
    {
        return true;
    }
    !asker_head.is_empty() && low_name.contains(&asker_head)
}

fn canonical_unit_key(unit_text: &str) -> String {
    let raw = collapse_ws_lower(unit_text);
    match raw.as_str() {
        "m3" | "m^3" | "cbm" | "م3" | "م^3" | "م³" | "متر مكعب" => "m³".to_owned(),
        "m2" | "m^2" | "sqm" | "م2" | "م^2" | "م²" | "متر مربع" | "متر مسطح" => {
            "m²".to_owned()
        }
        "م" | "متر" => "m".to_owned(),
        "م.ط" | "متر طولي" => "lm".to_owned(),
        "طن" | "tonne" | "tonnes" | "metric ton" | "mt" => "ton".to_owned(),
        "كجم" | "كيلو" | "كيلوجرام" => "kg".to_owned(),
        "جم" => "g".to_owned(),
        "لتر" => "l".to_owned(),
        "يوم" | "يومية" => "day".to_owned(),
        "ساعة" => "hr".to_owned(),
        "شهر" => "month".to_owned(),
        "أسبوع" => "week".to_owned(),
        "مقطوعية" => "lot".to_owned(),
        "نقلة" => "trip".to_owned(),
        "قطعة" | "عدد" => "pc".to_owned(),
        _ => raw,
    }
}

fn norm_quote(v: Decimal) -> Decimal {
    if !v.is_zero() && v.abs() < Decimal::new(1, 3) {
        q8(v)
    } else {
        q4(v)
    }
}

fn parse_quote_survey(
    quotes_raw: Option<&Value>,
    range_raw: Option<&Value>,
    fallback_cost: Decimal,
    field_prefix: &str,
    is_regulated_flag: bool,
) -> Result<(Vec<Decimal>, Decimal, Decimal, Decimal, bool), CoreError> {
    if fallback_cost < Decimal::ZERO {
        return Err(CoreError::Validation(format!(
            "{field_prefix} cost cannot be negative, got {fallback_cost}."
        )));
    }
    let mut quotes: Vec<Decimal> = Vec::new();
    if let Some(q_val) = quotes_raw.filter(|v| !v.is_null()) {
        let arr = q_val.as_array().ok_or_else(|| {
            CoreError::Validation(format!(
                "{field_prefix}.market_quotes must be a non-empty list of numbers."
            ))
        })?;
        if arr.is_empty() {
            return Err(CoreError::Validation(format!(
                "{field_prefix}.market_quotes must be a non-empty list of numbers."
            )));
        }
        for (idx, item) in arr.iter().enumerate() {
            let v = parse_decimal_value(item, &format!("{field_prefix}.market_quotes[{idx}]"))?;
            if v < Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "{field_prefix}.market_quotes[{idx}] cannot be negative."
                )));
            }
            quotes.push(norm_quote(v));
        }
    } else if let Some(r_val) = range_raw.filter(|v| !v.is_null()) {
        let r_obj = r_val.as_object().ok_or_else(|| {
            CoreError::Validation(format!("{field_prefix}.price_range must be an object."))
        })?;
        if let Some(rq_val) = r_obj.get("quotes").filter(|v| !v.is_null()) {
            let arr = rq_val.as_array().ok_or_else(|| {
                CoreError::Validation(format!(
                    "{field_prefix}.price_range.quotes must be a non-empty list."
                ))
            })?;
            if arr.is_empty() {
                return Err(CoreError::Validation(format!(
                    "{field_prefix}.price_range.quotes must be a non-empty list."
                )));
            }
            for (idx, item) in arr.iter().enumerate() {
                let v = parse_decimal_value(
                    item,
                    &format!("{field_prefix}.price_range.quotes[{idx}]"),
                )?;
                if v < Decimal::ZERO {
                    return Err(CoreError::Validation(format!(
                        "{field_prefix}.price_range.quotes[{idx}] cannot be negative."
                    )));
                }
                quotes.push(norm_quote(v));
            }
        } else {
            let lo_v = r_obj.get("low").filter(|v| !v.is_null()).ok_or_else(|| {
                CoreError::Validation(format!(
                    "{field_prefix}.price_range requires 'low' and 'high' (or 'quotes')."
                ))
            })?;
            let hi_v = r_obj.get("high").filter(|v| !v.is_null()).ok_or_else(|| {
                CoreError::Validation(format!(
                    "{field_prefix}.price_range requires 'low' and 'high' (or 'quotes')."
                ))
            })?;
            let lo = norm_quote(parse_decimal_value(
                lo_v,
                &format!("{field_prefix}.price_range.low"),
            )?);
            let hi = norm_quote(parse_decimal_value(
                hi_v,
                &format!("{field_prefix}.price_range.high"),
            )?);
            if lo < Decimal::ZERO || hi < Decimal::ZERO || hi < lo {
                return Err(CoreError::Validation(format!(
                    "{field_prefix}.price_range must satisfy 0 <= low <= high."
                )));
            }
            if lo == hi {
                quotes.push(lo);
            } else {
                quotes.push(lo);
                quotes.push(hi);
            }
        }
    }

    if let (Some(&low_d), Some(&high_d)) = (quotes.iter().min(), quotes.iter().max()) {
        let mut sum = Decimal::ZERO;
        for q in &quotes {
            sum = checked_add_val(sum, *q, field_prefix)?;
        }
        let count_d = Decimal::from(quotes.len() as u64);
        let mean_d = q12(checked_div_val(sum, count_d, field_prefix)?);
        let is_fixed = is_regulated_flag || (quotes.len() == 1 && low_d == high_d);
        return Ok((quotes, low_d, high_d, mean_d, is_fixed));
    }

    let fb = norm_quote(fallback_cost);
    Ok((vec![fb], fb, fb, fb, true))
}

struct ResolvedBuildup {
    boq_raw_qty: Decimal,
    raw_unit_cost: Decimal,
    buildup_type: Option<String>,
}

fn resolve_component_buildup_core(
    comp: &Map<String, Value>,
    cid: &str,
    item_unit: &str,
    eng_unit: &str,
    eng_to_boq: Decimal,
    cost_basis: &str,
) -> Result<ResolvedBuildup, CoreError> {
    let raw_basis_unit = comp.get("basis_unit").filter(|v| !v.is_null());
    let mut basis_unit = if raw_basis_unit.is_none() {
        "boq".to_owned()
    } else {
        let s = parse_opt_string(comp, "basis_unit", &format!("{cid}.basis_unit"), "boq")?
            .trim()
            .to_ascii_lowercase();
        let norm = if s.is_empty() { "boq".to_owned() } else { s };
        if norm != "boq" && norm != "engineering" {
            return Err(CoreError::Validation(format!(
                "Component '{cid}' invalid basis_unit '{norm}'."
            )));
        }
        norm
    };

    let sens_uc = match comp
        .get("_sensitivity_raw_unit_cost")
        .filter(|v| !v.is_null())
    {
        Some(v) => Some(parse_decimal_value(v, &format!("{cid}.unit_cost"))?),
        None => None,
    };
    let explicit_uc_present = comp.get("unit_cost").filter(|v| !v.is_null()).is_some()
        || comp.get("unit_price").filter(|v| !v.is_null()).is_some();
    let explicit_uc = if explicit_uc_present {
        let raw_v = comp
            .get("unit_cost")
            .filter(|v| !v.is_null())
            .or_else(|| comp.get("unit_price").filter(|v| !v.is_null()));
        match raw_v {
            Some(v) => parse_decimal_value(v, &format!("{cid}.unit_cost"))?,
            None => Decimal::ZERO,
        }
    } else {
        Decimal::ZERO
    };
    if explicit_uc < Decimal::ZERO {
        return Err(CoreError::Validation(format!(
            "Component '{cid}' unit_cost cannot be negative."
        )));
    }
    let is_reg = parse_strict_bool(
        comp,
        "is_regulated_tariff",
        false,
        &format!("{cid}.is_regulated_tariff"),
    )?;

    let Some(bu_val) = comp.get("buildup").filter(|v| !v.is_null()) else {
        let raw_q_v = comp
            .get("quantity_per_unit")
            .filter(|v| !v.is_null())
            .or_else(|| comp.get("quantity").filter(|v| !v.is_null()));
        let raw_qty_in = match raw_q_v {
            Some(v) => parse_decimal_value(v, &format!("{cid}.quantity_per_unit"))?,
            None => Decimal::ONE,
        };
        if raw_qty_in < Decimal::ZERO {
            return Err(CoreError::Validation(format!(
                "Component '{cid}' quantity_per_unit cannot be negative."
            )));
        }
        let (_quotes, _lo, _hi, mean_d, _fix) = parse_quote_survey(
            comp.get("market_quotes"),
            comp.get("price_range"),
            explicit_uc,
            cid,
            is_reg,
        )?;
        let has_survey = comp.get("market_quotes").filter(|v| !v.is_null()).is_some()
            || comp.get("price_range").filter(|v| !v.is_null()).is_some();
        let raw_unit_cost = if let Some(ov) = sens_uc {
            ov
        } else if explicit_uc_present {
            explicit_uc
        } else if has_survey {
            mean_d
        } else {
            Decimal::ZERO
        };
        let boq_raw_qty = if cost_basis == "per_unit" && basis_unit == "engineering" {
            checked_mul_val(raw_qty_in, eng_to_boq, cid)?
        } else {
            raw_qty_in
        };
        return Ok(ResolvedBuildup {
            boq_raw_qty,
            raw_unit_cost,
            buildup_type: None,
        });
    };

    let bu = bu_val.as_object().ok_or_else(|| {
        CoreError::Validation(format!(
            "Component '{cid}' field 'buildup' must be an object."
        ))
    })?;
    let b_type = parse_opt_string(bu, "type", &format!("{cid}.buildup.type"), "")?
        .trim()
        .to_ascii_lowercase();
    if !matches!(
        b_type.as_str(),
        "crew_productivity"
            | "equipment_productivity"
            | "reuses"
            | "freight_trip"
            | "worker_allowance"
            | "overtime_shift"
    ) {
        return Err(CoreError::Validation(format!(
            "Component '{cid}' invalid buildup.type '{b_type}'."
        )));
    }
    if cost_basis == "lump_sum_amortized" {
        return Err(CoreError::Validation(format!(
            "Component '{cid}' cannot combine cost_basis='lump_sum_amortized' with per-unit buildup '{b_type}'."
        )));
    }

    let out_unit_def = if basis_unit == "engineering" {
        eng_unit
    } else {
        item_unit
    };
    let out_unit_raw = parse_opt_string(
        bu,
        "output_unit",
        &format!("{cid}.buildup.output_unit"),
        out_unit_def,
    )?;
    let out_unit = if out_unit_raw.trim().is_empty() {
        out_unit_def
    } else {
        out_unit_raw.trim()
    };
    if raw_basis_unit.is_none()
        && canonical_unit_key(out_unit) == canonical_unit_key(eng_unit)
        && canonical_unit_key(eng_unit) != canonical_unit_key(item_unit)
    {
        basis_unit = "engineering".to_owned();
    }

    let min_div = min_divisor();

    match b_type.as_str() {
        "crew_productivity" => {
            let crew_arr = bu
                .get("crew")
                .and_then(Value::as_array)
                .filter(|a| !a.is_empty())
                .ok_or_else(|| {
                    CoreError::Validation(format!(
                        "Component '{cid}' buildup.crew must be a non-empty list."
                    ))
                })?;
            let mut crew_mean = Decimal::ZERO;
            for (m_idx, m_val) in crew_arr.iter().enumerate() {
                let member = m_val.as_object().ok_or_else(|| {
                    CoreError::Validation(format!(
                        "Component '{cid}' buildup.crew[{m_idx}] must be an object."
                    ))
                })?;
                let cnt = parse_opt_decimal(
                    member,
                    "count",
                    &format!("{cid}.buildup.crew[{m_idx}].count"),
                    Decimal::ONE,
                )?;
                if cnt <= Decimal::ZERO {
                    return Err(CoreError::Validation(format!(
                        "Component '{cid}' buildup.crew[{m_idx}].count must be > 0."
                    )));
                }
                let m_explicit = member.get("daily_wage").filter(|v| !v.is_null()).is_some();
                let m_wage_in = if m_explicit {
                    parse_opt_decimal(
                        member,
                        "daily_wage",
                        &format!("{cid}.buildup.crew[{m_idx}].daily_wage"),
                        Decimal::ZERO,
                    )?
                } else {
                    Decimal::ZERO
                };
                if m_wage_in < Decimal::ZERO {
                    return Err(CoreError::Validation(format!(
                        "Component '{cid}' buildup.crew[{m_idx}].daily_wage cannot be negative."
                    )));
                }
                let m_reg = parse_strict_bool(
                    member,
                    "is_regulated_tariff",
                    false,
                    &format!("{cid}.buildup.crew[{m_idx}].is_regulated_tariff"),
                )?;
                let (_mq, _mlo, _mhi, m_mn, _mfix) = parse_quote_survey(
                    member.get("market_quotes"),
                    member.get("price_range"),
                    m_wage_in,
                    &format!("{cid}.buildup.crew[{m_idx}]"),
                    m_reg,
                )?;
                let has_m_survey = member
                    .get("market_quotes")
                    .filter(|v| !v.is_null())
                    .is_some()
                    || member.get("price_range").filter(|v| !v.is_null()).is_some();
                let wage_used = if has_m_survey && !m_explicit {
                    m_mn
                } else if m_explicit {
                    m_wage_in
                } else {
                    m_mn
                };
                crew_mean =
                    checked_add_val(crew_mean, q4(checked_mul_val(cnt, wage_used, cid)?), cid)?;
            }

            let d_out_explicit = bu.get("daily_output").filter(|v| !v.is_null()).is_some();
            let d_out_in = if d_out_explicit {
                parse_opt_decimal(
                    bu,
                    "daily_output",
                    &format!("{cid}.buildup.daily_output"),
                    Decimal::ZERO,
                )?
            } else {
                Decimal::ZERO
            };
            let (p_quotes, _plo, _phi, p_mn, _pfix) = parse_quote_survey(
                bu.get("productivity_quotes"),
                bu.get("productivity_range"),
                d_out_in,
                &format!("{cid}.buildup.productivity"),
                false,
            )?;
            let has_p_survey = bu
                .get("productivity_quotes")
                .filter(|v| !v.is_null())
                .is_some()
                || bu
                    .get("productivity_range")
                    .filter(|v| !v.is_null())
                    .is_some();
            if has_p_survey && p_quotes.iter().any(|q| *q <= Decimal::ZERO) {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup productivity quotes must all be > 0."
                )));
            }
            let daily_output = if has_p_survey && !d_out_explicit {
                p_mn
            } else {
                d_out_in
            };
            if daily_output < min_div {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.daily_output must be >= {min_div}."
                )));
            }

            let site_factor = if let Some(sh_val) = bu.get("site_hours").filter(|v| !v.is_null()) {
                let sh = sh_val.as_object().ok_or_else(|| {
                    CoreError::Validation(format!(
                        "Component '{cid}' buildup.site_hours must be an object."
                    ))
                })?;
                let paid_h = parse_opt_decimal(
                    sh,
                    "paid_shift_hours",
                    &format!("{cid}.buildup.site_hours.paid_shift_hours"),
                    Decimal::from(8i64),
                )?;
                let net_h = parse_opt_decimal(
                    sh,
                    "net_productive_hours",
                    &format!("{cid}.buildup.site_hours.net_productive_hours"),
                    Decimal::from(8i64),
                )?;
                if paid_h <= Decimal::ZERO || net_h < min_div || net_h > paid_h {
                    return Err(CoreError::Validation(format!(
                        "Component '{cid}' buildup.site_hours requires 0 < net_productive_hours <= paid_shift_hours."
                    )));
                }
                if bu.get("site_factor").filter(|v| !v.is_null()).is_none() {
                    q12(checked_div_val(paid_h, net_h, cid)?)
                } else {
                    parse_opt_decimal(
                        bu,
                        "site_factor",
                        &format!("{cid}.buildup.site_factor"),
                        Decimal::ONE,
                    )?
                }
            } else {
                parse_opt_decimal(
                    bu,
                    "site_factor",
                    &format!("{cid}.buildup.site_factor"),
                    Decimal::ONE,
                )?
            };
            if site_factor <= Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.site_factor must be > 0."
                )));
            }

            let qty_per_out = q12(checked_div_val(site_factor, daily_output, cid)?);
            let boq_raw_qty = if cost_basis == "per_unit" && basis_unit == "engineering" {
                checked_mul_val(qty_per_out, eng_to_boq, cid)?
            } else {
                qty_per_out
            };
            let crew_mean_q4 = q4(crew_mean);
            let raw_unit_cost = if let Some(ov) = sens_uc {
                ov
            } else if explicit_uc_present {
                explicit_uc
            } else {
                crew_mean_q4
            };
            Ok(ResolvedBuildup {
                boq_raw_qty,
                raw_unit_cost,
                buildup_type: Some(b_type),
            })
        }
        "equipment_productivity" => {
            let eq_count = parse_opt_decimal(
                bu,
                "equipment_count",
                &format!("{cid}.buildup.equipment_count"),
                Decimal::ONE,
            )?;
            if eq_count <= Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.equipment_count must be > 0."
                )));
            }
            let r_explicit = bu.get("daily_rental").filter(|v| !v.is_null()).is_some();
            let r_in = if r_explicit {
                parse_opt_decimal(
                    bu,
                    "daily_rental",
                    &format!("{cid}.buildup.daily_rental"),
                    Decimal::ZERO,
                )?
            } else {
                Decimal::ZERO
            };
            if r_in < Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.daily_rental cannot be negative."
                )));
            }
            let rq_src = bu
                .get("market_quotes")
                .filter(|v| !v.is_null())
                .or_else(|| comp.get("market_quotes"));
            let rr_src = bu
                .get("price_range")
                .filter(|v| !v.is_null())
                .or_else(|| comp.get("price_range"));
            let (_rq, _rlo, _rhi, r_mn, _rfix) = parse_quote_survey(
                rq_src,
                rr_src,
                r_in,
                &format!("{cid}.buildup.rental"),
                is_reg,
            )?;
            let has_r_survey = rq_src.filter(|v| !v.is_null()).is_some()
                || rr_src.filter(|v| !v.is_null()).is_some();
            let rental_used = if has_r_survey && !r_explicit {
                r_mn
            } else if r_explicit {
                r_in
            } else {
                r_mn
            };

            let fuel_l = parse_opt_decimal(
                bu,
                "daily_fuel_liters",
                &format!("{cid}.buildup.daily_fuel_liters"),
                Decimal::ZERO,
            )?;
            let fuel_p = parse_opt_decimal(
                bu,
                "fuel_price_per_liter",
                &format!("{cid}.buildup.fuel_price_per_liter"),
                Decimal::ZERO,
            )?;
            let op_cost = parse_opt_decimal(
                bu,
                "daily_operator_cost",
                &format!("{cid}.buildup.daily_operator_cost"),
                Decimal::ZERO,
            )?;
            if fuel_l < Decimal::ZERO || fuel_p < Decimal::ZERO || op_cost < Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup fuel/operator costs cannot be negative."
                )));
            }
            let daily_output = parse_opt_decimal(
                bu,
                "daily_output",
                &format!("{cid}.buildup.daily_output"),
                Decimal::ZERO,
            )?;
            if daily_output < min_div {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.daily_output must be >= {min_div}."
                )));
            }
            let site_factor = parse_opt_decimal(
                bu,
                "site_factor",
                &format!("{cid}.buildup.site_factor"),
                Decimal::ONE,
            )?;
            if site_factor <= Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.site_factor must be > 0."
                )));
            }
            let fuel_daily = q4(checked_mul_val(fuel_l, fuel_p, cid)?);
            let sum_daily =
                checked_add_val(checked_add_val(rental_used, fuel_daily, cid)?, op_cost, cid)?;
            let plant_mean = q4(checked_mul_val(eq_count, sum_daily, cid)?);
            let qty_per_out = q12(checked_div_val(site_factor, daily_output, cid)?);
            let boq_raw_qty = if cost_basis == "per_unit" && basis_unit == "engineering" {
                checked_mul_val(qty_per_out, eng_to_boq, cid)?
            } else {
                qty_per_out
            };
            let raw_unit_cost = if let Some(ov) = sens_uc {
                ov
            } else if explicit_uc_present {
                explicit_uc
            } else {
                plant_mean
            };
            Ok(ResolvedBuildup {
                boq_raw_qty,
                raw_unit_cost,
                buildup_type: Some(b_type),
            })
        }
        "freight_trip" => {
            let mat_qty_f = parse_opt_decimal(
                bu,
                "material_qty_per_output",
                &format!("{cid}.buildup.material_qty_per_output"),
                Decimal::ONE,
            )?;
            let payload_cap = parse_opt_decimal(
                bu,
                "payload_capacity",
                &format!("{cid}.buildup.payload_capacity"),
                Decimal::ZERO,
            )?;
            if mat_qty_f <= Decimal::ZERO || payload_cap < min_div {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.material_qty_per_output must be > 0 and payload_capacity >= {min_div}."
                )));
            }
            let unload_c = parse_opt_decimal(
                bu,
                "unloading_cost_per_trip",
                &format!("{cid}.buildup.unloading_cost_per_trip"),
                Decimal::ZERO,
            )?;
            if unload_c < Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.unloading_cost_per_trip cannot be negative."
                )));
            }
            let t_explicit = bu.get("trip_cost").filter(|v| !v.is_null()).is_some();
            let t_in = if t_explicit {
                parse_opt_decimal(
                    bu,
                    "trip_cost",
                    &format!("{cid}.buildup.trip_cost"),
                    Decimal::ZERO,
                )?
            } else {
                explicit_uc
            };
            if t_in < Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.trip_cost cannot be negative."
                )));
            }
            let tq_src = bu
                .get("market_quotes")
                .filter(|v| !v.is_null())
                .or_else(|| bu.get("trip_cost_quotes").filter(|v| !v.is_null()))
                .or_else(|| comp.get("market_quotes"));
            let tr_src = bu
                .get("price_range")
                .filter(|v| !v.is_null())
                .or_else(|| comp.get("price_range"));
            let (_tq, _tlo, _thi, t_mn, _tfix) = parse_quote_survey(
                tq_src,
                tr_src,
                t_in,
                &format!("{cid}.buildup.trip_cost"),
                is_reg,
            )?;
            let has_t_survey = tq_src.filter(|v| !v.is_null()).is_some()
                || tr_src.filter(|v| !v.is_null()).is_some();
            let trip_used = if has_t_survey && !t_explicit {
                t_mn
            } else if t_explicit {
                t_in
            } else {
                t_mn
            };
            let tot_trip_mean = q4(checked_add_val(trip_used, unload_c, cid)?);
            let qty_per_out = q12(checked_div_val(mat_qty_f, payload_cap, cid)?);
            let boq_raw_qty = if cost_basis == "per_unit" && basis_unit == "engineering" {
                checked_mul_val(qty_per_out, eng_to_boq, cid)?
            } else {
                qty_per_out
            };
            let raw_unit_cost = if let Some(ov) = sens_uc {
                ov
            } else if explicit_uc_present && (t_explicit || has_t_survey) {
                explicit_uc
            } else {
                tot_trip_mean
            };
            Ok(ResolvedBuildup {
                boq_raw_qty,
                raw_unit_cost,
                buildup_type: Some(b_type),
            })
        }
        "worker_allowance" => {
            if let Some(ak_val) = bu.get("allowance_kind").filter(|v| !v.is_null()) {
                let ak = ak_val
                    .as_str()
                    .ok_or_else(|| {
                        CoreError::Validation(format!(
                            "Field '{cid}.buildup.allowance_kind' must be a string."
                        ))
                    })?
                    .trim()
                    .to_ascii_lowercase();
                if !ak.is_empty()
                    && !matches!(
                        ak.as_str(),
                        "housing" | "transport" | "subsistence" | "ppe_tools"
                    )
                {
                    return Err(CoreError::Validation(format!(
                        "Component '{cid}' invalid buildup.allowance_kind '{ak}'."
                    )));
                }
            }
            let workers_shared = parse_opt_decimal(
                bu,
                "workers_shared",
                &format!("{cid}.buildup.workers_shared"),
                Decimal::ONE,
            )?;
            let days_per_period = parse_opt_decimal(
                bu,
                "days_per_period",
                &format!("{cid}.buildup.days_per_period"),
                Decimal::ONE,
            )?;
            if workers_shared < min_div || days_per_period < min_div {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.workers_shared and days_per_period must be >= {min_div}."
                )));
            }
            let extra_c = parse_opt_decimal(
                bu,
                "extra_period_cost",
                &format!("{cid}.buildup.extra_period_cost"),
                Decimal::ZERO,
            )?;
            if extra_c < Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.extra_period_cost cannot be negative."
                )));
            }
            let p_explicit = bu.get("period_cost").filter(|v| !v.is_null()).is_some();
            let p_in = if p_explicit {
                parse_opt_decimal(
                    bu,
                    "period_cost",
                    &format!("{cid}.buildup.period_cost"),
                    Decimal::ZERO,
                )?
            } else {
                explicit_uc
            };
            if p_in < Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.period_cost cannot be negative."
                )));
            }
            let pq_src = bu
                .get("market_quotes")
                .filter(|v| !v.is_null())
                .or_else(|| bu.get("period_cost_quotes").filter(|v| !v.is_null()))
                .or_else(|| comp.get("market_quotes"));
            let pr_src = bu
                .get("price_range")
                .filter(|v| !v.is_null())
                .or_else(|| comp.get("price_range"));
            let (_wq, _wlo, _whi, w_mn, _wfix) = parse_quote_survey(
                pq_src,
                pr_src,
                p_in,
                &format!("{cid}.buildup.period_cost"),
                is_reg,
            )?;
            let has_w_survey = pq_src.filter(|v| !v.is_null()).is_some()
                || pr_src.filter(|v| !v.is_null()).is_some();
            let period_used = if has_w_survey && !p_explicit {
                w_mn
            } else if p_explicit {
                p_in
            } else {
                w_mn
            };

            let base_man_days = if let Some(crews_val) = bu.get("crews").filter(|v| !v.is_null()) {
                let arr = crews_val
                    .as_array()
                    .filter(|a| !a.is_empty())
                    .ok_or_else(|| {
                        CoreError::Validation(format!(
                            "Component '{cid}' buildup.crews must be a non-empty list."
                        ))
                    })?;
                let mut bmd = Decimal::ZERO;
                for (c_idx, cr_v) in arr.iter().enumerate() {
                    let cr = cr_v.as_object().ok_or_else(|| {
                        CoreError::Validation(format!(
                            "Component '{cid}' buildup.crews[{c_idx}] must be an object."
                        ))
                    })?;
                    let c_cnt = parse_opt_decimal(
                        cr,
                        "count",
                        &format!("{cid}.buildup.crews[{c_idx}].count"),
                        Decimal::ZERO,
                    )?;
                    let c_out = parse_opt_decimal(
                        cr,
                        "daily_output",
                        &format!("{cid}.buildup.crews[{c_idx}].daily_output"),
                        Decimal::ZERO,
                    )?;
                    if c_cnt <= Decimal::ZERO || c_out < min_div {
                        return Err(CoreError::Validation(format!(
                            "Component '{cid}' buildup.crews[{c_idx}] count must be > 0 and daily_output >= {min_div}."
                        )));
                    }
                    bmd = checked_add_val(bmd, checked_div_val(c_cnt, c_out, cid)?, cid)?;
                }
                bmd
            } else if bu.get("crew_headcount").filter(|v| !v.is_null()).is_some()
                && bu.get("daily_output").filter(|v| !v.is_null()).is_some()
            {
                let c_cnt = parse_opt_decimal(
                    bu,
                    "crew_headcount",
                    &format!("{cid}.buildup.crew_headcount"),
                    Decimal::ZERO,
                )?;
                let c_out = parse_opt_decimal(
                    bu,
                    "daily_output",
                    &format!("{cid}.buildup.daily_output"),
                    Decimal::ZERO,
                )?;
                if c_cnt <= Decimal::ZERO || c_out < min_div {
                    return Err(CoreError::Validation(format!(
                        "Component '{cid}' buildup crew_headcount must be > 0 and daily_output >= {min_div}."
                    )));
                }
                checked_div_val(c_cnt, c_out, cid)?
            } else {
                let bmd = parse_opt_decimal(
                    bu,
                    "man_days_per_output",
                    &format!("{cid}.buildup.man_days_per_output"),
                    Decimal::ZERO,
                )?;
                if bmd <= Decimal::ZERO {
                    return Err(CoreError::Validation(format!(
                        "Component '{cid}' buildup.man_days_per_output must be > 0."
                    )));
                }
                bmd
            };

            let sf_val = if let Some(sh_val) = bu.get("site_hours").filter(|v| !v.is_null()) {
                let sh = sh_val.as_object().ok_or_else(|| {
                    CoreError::Validation(format!(
                        "Component '{cid}' buildup.site_hours must be an object."
                    ))
                })?;
                let paid_h = parse_opt_decimal(
                    sh,
                    "paid_shift_hours",
                    &format!("{cid}.buildup.site_hours.paid_shift_hours"),
                    Decimal::from(8i64),
                )?;
                let net_h = parse_opt_decimal(
                    sh,
                    "net_productive_hours",
                    &format!("{cid}.buildup.site_hours.net_productive_hours"),
                    Decimal::from(8i64),
                )?;
                if paid_h <= Decimal::ZERO || net_h < min_div || net_h > paid_h {
                    return Err(CoreError::Validation(format!(
                        "Component '{cid}' buildup.site_hours requires 0 < net_productive_hours <= paid_shift_hours."
                    )));
                }
                if bu.get("site_factor").filter(|v| !v.is_null()).is_none() {
                    q12(checked_div_val(paid_h, net_h, cid)?)
                } else {
                    parse_opt_decimal(
                        bu,
                        "site_factor",
                        &format!("{cid}.buildup.site_factor"),
                        Decimal::ONE,
                    )?
                }
            } else {
                parse_opt_decimal(
                    bu,
                    "site_factor",
                    &format!("{cid}.buildup.site_factor"),
                    Decimal::ONE,
                )?
            };
            if sf_val <= Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.site_factor must be > 0."
                )));
            }

            let paid_man_days = q12(checked_mul_val(base_man_days, sf_val, cid)?);
            let divisor = checked_mul_val(workers_shared, days_per_period, cid)?;
            let qty_per_out = q12(checked_div_val(paid_man_days, divisor, cid)?);
            let boq_raw_qty = if cost_basis == "per_unit" && basis_unit == "engineering" {
                checked_mul_val(qty_per_out, eng_to_boq, cid)?
            } else {
                qty_per_out
            };
            let tot_p_mean = q4(checked_add_val(period_used, extra_c, cid)?);
            let raw_unit_cost = if let Some(ov) = sens_uc {
                ov
            } else if explicit_uc_present && (p_explicit || has_w_survey) {
                explicit_uc
            } else {
                tot_p_mean
            };
            Ok(ResolvedBuildup {
                boq_raw_qty,
                raw_unit_cost,
                buildup_type: Some(b_type),
            })
        }
        "overtime_shift" => {
            let std_h = parse_opt_decimal(
                bu,
                "standard_shift_hours",
                &format!("{cid}.buildup.standard_shift_hours"),
                Decimal::from(8i64),
            )?;
            let ot_h = parse_opt_decimal(
                bu,
                "overtime_hours",
                &format!("{cid}.buildup.overtime_hours"),
                Decimal::ZERO,
            )?;
            let ot_mult = parse_opt_decimal(
                bu,
                "overtime_multiplier",
                &format!("{cid}.buildup.overtime_multiplier"),
                Decimal::new(15, 1),
            )?;
            let hc = parse_opt_decimal(
                bu,
                "crew_headcount",
                &format!("{cid}.buildup.crew_headcount"),
                Decimal::ZERO,
            )?;
            let meal_c = parse_opt_decimal(
                bu,
                "evening_meal_per_worker",
                &format!("{cid}.buildup.evening_meal_per_worker"),
                Decimal::ZERO,
            )?;
            let occ = parse_opt_decimal(
                bu,
                "occurrence_share",
                &format!("{cid}.buildup.occurrence_share"),
                Decimal::ONE,
            )?;
            let daily_output = parse_opt_decimal(
                bu,
                "daily_output",
                &format!("{cid}.buildup.daily_output"),
                Decimal::ZERO,
            )?;
            if std_h < min_div || ot_mult <= Decimal::ZERO || daily_output < min_div {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup standard_shift_hours, overtime_multiplier, and daily_output must be > 0."
                )));
            }
            if ot_h < Decimal::ZERO
                || hc < Decimal::ZERO
                || meal_c < Decimal::ZERO
                || occ < Decimal::ZERO
                || occ > Decimal::ONE
            {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup overtime parameters must be non-negative (occurrence_share in [0, 1])."
                )));
            }
            let w_explicit = bu.get("crew_daily_wage").filter(|v| !v.is_null()).is_some();
            let w_in = if w_explicit {
                parse_opt_decimal(
                    bu,
                    "crew_daily_wage",
                    &format!("{cid}.buildup.crew_daily_wage"),
                    Decimal::ZERO,
                )?
            } else {
                explicit_uc
            };
            if w_in < Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.crew_daily_wage cannot be negative."
                )));
            }
            let wq_src = bu
                .get("market_quotes")
                .filter(|v| !v.is_null())
                .or_else(|| bu.get("crew_daily_wage_quotes").filter(|v| !v.is_null()))
                .or_else(|| comp.get("market_quotes"));
            let wr_src = bu
                .get("price_range")
                .filter(|v| !v.is_null())
                .or_else(|| comp.get("price_range"));
            let (_otq, _otlo, _othi, ot_mn, _otfix) = parse_quote_survey(
                wq_src,
                wr_src,
                w_in,
                &format!("{cid}.buildup.crew_daily_wage"),
                is_reg,
            )?;
            let has_ot_survey = wq_src.filter(|v| !v.is_null()).is_some()
                || wr_src.filter(|v| !v.is_null()).is_some();
            let wage_used = if has_ot_survey && !w_explicit {
                ot_mn
            } else if w_explicit {
                w_in
            } else {
                ot_mn
            };
            let meal_tot = checked_mul_val(hc, meal_c, cid)?;
            let hourly = checked_div_val(wage_used, std_h, cid)?;
            let ot_wage = checked_mul_val(checked_mul_val(hourly, ot_h, cid)?, ot_mult, cid)?;
            let shift_ot_mean = q4(checked_mul_val(
                occ,
                checked_add_val(ot_wage, meal_tot, cid)?,
                cid,
            )?);
            let qty_per_out = q12(checked_div_val(Decimal::ONE, daily_output, cid)?);
            let boq_raw_qty = if cost_basis == "per_unit" && basis_unit == "engineering" {
                checked_mul_val(qty_per_out, eng_to_boq, cid)?
            } else {
                qty_per_out
            };
            let raw_unit_cost = if let Some(ov) = sens_uc {
                ov
            } else if explicit_uc_present && (w_explicit || has_ot_survey) {
                explicit_uc
            } else {
                shift_ot_mean
            };
            Ok(ResolvedBuildup {
                boq_raw_qty,
                raw_unit_cost,
                buildup_type: Some(b_type),
            })
        }
        _ => {
            // reuses
            let mat_qty = parse_opt_decimal(
                bu,
                "material_qty_per_use",
                &format!("{cid}.buildup.material_qty_per_use"),
                Decimal::ZERO,
            )?;
            let reuses = parse_opt_decimal(
                bu,
                "reuses_count",
                &format!("{cid}.buildup.reuses_count"),
                Decimal::ZERO,
            )?;
            if mat_qty <= Decimal::ZERO || reuses < min_div {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' buildup.material_qty_per_use must be > 0 and reuses_count >= {min_div}."
                )));
            }
            let rq_src = bu
                .get("market_quotes")
                .filter(|v| !v.is_null())
                .or_else(|| comp.get("market_quotes"));
            let rr_src = bu
                .get("price_range")
                .filter(|v| !v.is_null())
                .or_else(|| comp.get("price_range"));
            let (_q, _lo, _hi, mean_d, _fix) =
                parse_quote_survey(rq_src, rr_src, explicit_uc, cid, is_reg)?;
            let has_survey = rq_src.filter(|v| !v.is_null()).is_some()
                || rr_src.filter(|v| !v.is_null()).is_some();
            let raw_unit_cost = if let Some(ov) = sens_uc {
                ov
            } else if explicit_uc_present {
                explicit_uc
            } else if has_survey {
                mean_d
            } else {
                Decimal::ZERO
            };
            let qty_per_out = q12(checked_div_val(mat_qty, reuses, cid)?);
            let boq_raw_qty = if cost_basis == "per_unit" && basis_unit == "engineering" {
                checked_mul_val(qty_per_out, eng_to_boq, cid)?
            } else {
                qty_per_out
            };
            Ok(ResolvedBuildup {
                boq_raw_qty,
                raw_unit_cost,
                buildup_type: Some(b_type),
            })
        }
    }
}

fn compute_loss_multiplier(losses: &[Decimal], mode: &str) -> Result<Decimal, CoreError> {
    if mode != "compounding" && mode != "additive" {
        return Err(CoreError::Validation(format!(
            "Invalid loss_mode '{mode}'."
        )));
    }
    if losses.is_empty() {
        return Ok(Decimal::ONE);
    }
    for &w in losses {
        if w < Decimal::ZERO {
            return Err(CoreError::Validation(format!(
                "Loss percentage cannot be negative, got {w}."
            )));
        }
    }
    if mode == "additive" {
        let mut sum = Decimal::ZERO;
        for &w in losses {
            if w > Decimal::TWO {
                return Err(CoreError::Validation(format!(
                    "Additive loss_pct must be in [0, 2.0], got {w}."
                )));
            }
            sum = checked_add_val(sum, w, "additive_loss")?;
        }
        return checked_add_val(Decimal::ONE, sum, "additive_loss_mult");
    }
    let mut mult = Decimal::ONE;
    for &w in losses {
        if w >= Decimal::ONE {
            return Err(CoreError::Validation(format!(
                "Compounding loss_pct must be in [0, 1), got {w}."
            )));
        }
        let denom = checked_sub_val(Decimal::ONE, w, "compounding_loss")?;
        let factor = checked_div_val(Decimal::ONE, denom, "compounding_loss")?;
        mult = checked_mul_val(mult, factor, "compounding_loss")?;
    }
    Ok(mult)
}

fn compute_margin(base_amount: Decimal, pct: Decimal, mode: &str) -> Result<Decimal, CoreError> {
    if mode != "markup" && mode != "margin" {
        return Err(CoreError::Validation(format!(
            "Invalid margin mode '{mode}'. Expected 'markup' or 'margin'."
        )));
    }
    if pct < Decimal::ZERO {
        return Err(CoreError::Validation(format!(
            "Margin/markup pct cannot be negative: {pct}"
        )));
    }
    if pct.is_zero() {
        return Ok(Decimal::ZERO);
    }
    if mode == "markup" {
        if pct > Decimal::TWO {
            return Err(CoreError::Validation(format!(
                "Markup pct must be <= 2.0, got {pct}."
            )));
        }
        return checked_mul_val(base_amount, pct, "markup");
    }
    if pct >= Decimal::ONE {
        return Err(CoreError::Validation(format!(
            "Margin pct must be < 1.0, got {pct}"
        )));
    }
    let denom = checked_sub_val(Decimal::ONE, pct, "margin")?;
    let gross = checked_div_val(base_amount, denom, "margin")?;
    checked_sub_val(gross, base_amount, "margin")
}

pub fn reconcile_shares_pct(amounts: &[Decimal], total: Decimal) -> Vec<f64> {
    let n = amounts.len();
    if n == 0 || total <= Decimal::ZERO {
        return vec![0.0; n];
    }
    let mut positive_sum = Decimal::ZERO;
    for &a in amounts {
        if let Some(s) = positive_sum.checked_add(a) {
            positive_sum = s;
        }
    }
    if positive_sum <= Decimal::ZERO {
        return vec![0.0; n];
    }
    if (positive_sum - total).abs() > Decimal::new(2, 2) {
        return amounts
            .iter()
            .map(|&a| {
                if a > Decimal::ZERO {
                    money_dec_to_f64(q4((a / total) * Decimal::ONE_HUNDRED))
                } else {
                    0.0
                }
            })
            .collect();
    }

    let target_units: i64 = 1_000_000;
    let target_dec = Decimal::from(target_units);
    let mut floors: Vec<i64> = Vec::with_capacity(n);
    let mut remainders: Vec<(Decimal, Decimal, i64, usize)> = Vec::new();
    for (i, &a) in amounts.iter().enumerate() {
        let sc = if a > Decimal::ZERO {
            (a * target_dec) / total
        } else {
            Decimal::ZERO
        };
        let fl = sc.trunc().to_i64().unwrap_or(0);
        floors.push(fl);
        if a > Decimal::ZERO {
            remainders.push((sc - Decimal::from(fl), a, -(i as i64), i));
        }
    }
    let sum_floors: i64 = floors.iter().copied().sum();
    let deficit = target_units.saturating_sub(sum_floors);
    if deficit > 0 && !remainders.is_empty() {
        remainders.sort_by(|a, b| b.cmp(a));
        for item in remainders.iter().take(deficit as usize) {
            if let Some(slot) = floors.get_mut(item.3) {
                *slot = slot.saturating_add(1);
            }
        }
    } else if deficit < 0 && !remainders.is_empty() {
        remainders.sort();
        for item in remainders.iter().take(deficit.unsigned_abs() as usize) {
            if let Some(slot) = floors.get_mut(item.3) {
                if *slot > 0 {
                    *slot = slot.saturating_sub(1);
                }
            }
        }
    }
    floors.into_iter().map(|u| (u as f64) / 10_000.0).collect()
}

fn classify_aace(shares: &BTreeMap<String, Decimal>, has_positive_cost: bool) -> &'static str {
    if !has_positive_cost {
        return "Class 5";
    }
    let verified = shares
        .get("verified_quote")
        .copied()
        .unwrap_or(Decimal::ZERO);
    let official = shares
        .get("official_index")
        .copied()
        .unwrap_or(Decimal::ZERO);
    let benchmark = shares.get("benchmark").copied().unwrap_or(Decimal::ZERO);
    let assumed = shares.get("assumed").copied().unwrap_or(Decimal::ZERO);
    let grounded = verified + official;
    if verified >= Decimal::new(70, 2) && assumed <= Decimal::new(5, 2) {
        "Class 1"
    } else if grounded >= Decimal::new(65, 2) && assumed <= Decimal::new(15, 2) {
        "Class 2"
    } else if (grounded + benchmark) >= Decimal::new(75, 2) && assumed <= Decimal::new(25, 2) {
        "Class 3"
    } else if assumed <= Decimal::new(55, 2) {
        "Class 4"
    } else {
        "Class 5"
    }
}

fn aace_band(cls: &str) -> (&'static str, Decimal, Decimal) {
    match cls {
        "Class 1" => (
            "Check / Pre-Bid (65-100% def)",
            Decimal::new(-5, 2),
            Decimal::new(10, 2),
        ),
        "Class 2" => (
            "Control / Tender (30-75% def)",
            Decimal::new(-10, 2),
            Decimal::new(15, 2),
        ),
        "Class 3" => (
            "Budget / Semi-Detailed (10-40% def)",
            Decimal::new(-15, 2),
            Decimal::new(20, 2),
        ),
        "Class 4" => (
            "Feasibility / Study (1-15% def)",
            Decimal::new(-20, 2),
            Decimal::new(30, 2),
        ),
        _ => (
            "Concept Screening (0-2% def)",
            Decimal::new(-30, 2),
            Decimal::new(50, 2),
        ),
    }
}

#[derive(Clone)]
struct CompiledComp {
    id: String,
    label: String,
    is_per_unit: bool,
    boq_raw_qty: Decimal,
    raw_unit_cost: Decimal,
    conv_mult: Decimal,
    loss_mult: Decimal,
    disc_pct: Decimal,
    inc_tax_pct: Decimal,
    tax_rec: bool,
    fx_key: Option<String>,
    base_fx_rate: Decimal,
    cost_target: Decimal,
}

#[derive(Clone)]
struct CompiledAdder {
    pct: Decimal,
    basis: String,
}

#[derive(Clone)]
struct CompiledMargin {
    pct: Decimal,
    mode: String,
    basis: String,
}

#[derive(Clone)]
struct CompiledNonRecTax {
    pct: Decimal,
    basis: String,
}

#[derive(Clone)]
struct CompiledStage {
    comps: Vec<CompiledComp>,
    adders: Vec<CompiledAdder>,
    margin: Option<CompiledMargin>,
    non_rec_taxes: Vec<CompiledNonRecTax>,
    cascade_weight: f64,
}

#[derive(Serialize)]
pub struct BreakpointPoint {
    pub multiplier: f64,
    pub label_ar: &'static str,
    pub label_en: &'static str,
    pub quantity_boq: f64,
    pub quantity_work: f64,
    pub net_boq: f64,
    pub net_work: f64,
    pub total_project_cost: f64,
    pub delta_boq: f64,
    pub delta_work: f64,
    pub delta_pct: f64,
    pub cascade_factor: f64,
}

#[derive(Serialize)]
pub struct QuantityBreakpoints {
    pub has_fixed_costs: bool,
    pub base_fixed_boq: f64,
    pub fixed_cascade_factor: f64,
    pub points: Vec<BreakpointPoint>,
}

#[derive(Serialize, Clone)]
pub struct SensitivityDriver {
    pub driver: String,
    pub driver_type: &'static str,
    pub delta_minus_10_pct: f64,
    pub delta_plus_10_pct: f64,
    pub delta_plus_20_pct: f64,
    pub swing_abs: f64,
}

#[derive(Serialize)]
pub struct FastAnalyticsOutput {
    pub quantity_breakpoints: QuantityBreakpoints,
    pub sensitivity: Vec<SensitivityDriver>,
}

fn eval_compiled_net_cost(
    stages: &[CompiledStage],
    analysis_qty: Decimal,
    calc_dec: i32,
    fx_override: Option<(&str, Decimal)>,
    comp_uc_override: Option<(usize, usize, Decimal)>,
) -> Result<Decimal, CoreError> {
    let mut running_net_cost = Decimal::ZERO;
    for (st_idx, st) in stages.iter().enumerate() {
        let mut stage_direct_cost = Decimal::ZERO;
        for (c_idx, c) in st.comps.iter().enumerate() {
            let uc = match comp_uc_override {
                Some((si, ci, ov_uc)) if si == st_idx && ci == c_idx => ov_uc,
                _ => c.raw_unit_cost,
            };
            let fx = match (fx_override, c.fx_key.as_deref()) {
                (Some((ov_k, ov_rate)), Some(ck)) if ck == ov_k => ov_rate,
                _ => c.base_fx_rate,
            };
            let eff_num = checked_mul_val(c.boq_raw_qty, c.conv_mult, &c.id)?;
            let gross_num_qty = checked_mul_val(eff_num, c.loss_mult, &c.id)?;
            let qty_div = if c.is_per_unit {
                Decimal::ONE
            } else {
                analysis_qty
            };
            let one_minus_disc = checked_sub_val(Decimal::ONE, c.disc_pct, &c.id)?;
            let c_cost = if c.inc_tax_pct > Decimal::ZERO && c.tax_rec {
                let num = checked_mul_val(
                    checked_mul_val(
                        checked_mul_val(gross_num_qty, uc, &c.id)?,
                        one_minus_disc,
                        &c.id,
                    )?,
                    fx,
                    &c.id,
                )?;
                let den = checked_mul_val(
                    qty_div,
                    checked_add_val(Decimal::ONE, c.inc_tax_pct, &c.id)?,
                    &c.id,
                )?;
                q_dec(checked_div_val(num, den, &c.id)?, calc_dec)
            } else {
                let unit_cost_eff = checked_mul_val(uc, one_minus_disc, &c.id)?;
                let prod = checked_mul_val(
                    checked_mul_val(gross_num_qty, unit_cost_eff, &c.id)?,
                    fx,
                    &c.id,
                )?;
                let unrounded = if c.is_per_unit {
                    prod
                } else {
                    checked_div_val(prod, qty_div, &c.id)?
                };
                q_dec(unrounded, calc_dec)
            };
            stage_direct_cost = checked_add_val(stage_direct_cost, c_cost, "stage_direct_cost")?;
        }

        let mut stage_adders_total = Decimal::ZERO;
        for ad in &st.adders {
            let base_amt = if ad.basis == "stage_direct" {
                stage_direct_cost
            } else if ad.basis == "stage_total" {
                checked_add_val(stage_direct_cost, stage_adders_total, "adder_base")?
            } else {
                checked_add_val(
                    running_net_cost,
                    checked_add_val(stage_direct_cost, stage_adders_total, "adder_base")?,
                    "adder_base",
                )?
            };
            let amt = q_dec(checked_mul_val(base_amt, ad.pct, "adder_amt")?, calc_dec);
            stage_adders_total = checked_add_val(stage_adders_total, amt, "stage_adders")?;
        }

        let stage_pre_margin =
            checked_add_val(stage_direct_cost, stage_adders_total, "stage_pre_margin")?;
        let margin_amount = if let Some(m) = &st.margin {
            if m.pct > Decimal::ZERO {
                let mbase = if m.basis == "stage_direct" {
                    stage_direct_cost
                } else if m.basis == "stage_total" {
                    stage_pre_margin
                } else {
                    checked_add_val(running_net_cost, stage_pre_margin, "margin_base")?
                };
                q_dec(compute_margin(mbase, m.pct, &m.mode)?, calc_dec)
            } else {
                Decimal::ZERO
            }
        } else {
            Decimal::ZERO
        };

        let mut non_rec_tax = Decimal::ZERO;
        for tx in &st.non_rec_taxes {
            if tx.pct > Decimal::ZERO {
                let pre_plus_m = checked_add_val(stage_pre_margin, margin_amount, "tax_base")?;
                let tbase = if tx.basis == "stage_direct" {
                    stage_direct_cost
                } else if tx.basis == "stage_total" {
                    checked_add_val(pre_plus_m, non_rec_tax, "tax_base")?
                } else {
                    checked_add_val(
                        running_net_cost,
                        checked_add_val(pre_plus_m, non_rec_tax, "tax_base")?,
                        "tax_base",
                    )?
                };
                let tamt = q_dec(checked_mul_val(tbase, tx.pct, "tax_amt")?, calc_dec);
                non_rec_tax = checked_add_val(non_rec_tax, tamt, "non_rec_tax")?;
            }
        }

        let st_add = checked_add_val(
            checked_add_val(stage_pre_margin, margin_amount, "stage_net")?,
            non_rec_tax,
            "stage_net",
        )?;
        running_net_cost = checked_add_val(running_net_cost, st_add, "running_net")?;
    }
    Ok(q_dec(running_net_cost, calc_dec))
}

fn compute_cascade_weights(stages: &mut [CompiledStage]) {
    let max_mag = max_decimal_magnitude();
    let mut downstream_cum_mult = Decimal::ONE;
    for st in stages.iter_mut().rev() {
        let mut d_pre_margin = Decimal::ONE;
        let mut cum_factor = Decimal::ONE;
        for ad in &st.adders {
            if ad.basis == "stage_direct" {
                d_pre_margin = d_pre_margin.saturating_add(ad.pct);
            } else if ad.basis == "stage_total" {
                d_pre_margin = d_pre_margin.saturating_mul(Decimal::ONE.saturating_add(ad.pct));
            } else {
                let f = Decimal::ONE.saturating_add(ad.pct);
                d_pre_margin = d_pre_margin.saturating_mul(f);
                cum_factor = cum_factor.saturating_mul(f);
            }
        }
        let mut d_post_margin = d_pre_margin;
        if let Some(m) = &st.margin {
            if m.pct > Decimal::ZERO {
                let denom = Decimal::ONE.saturating_sub(m.pct);
                let m_gain = if m.mode == "markup" {
                    m.pct
                } else if denom > Decimal::new(1, 12) {
                    (Decimal::ONE / denom).saturating_sub(Decimal::ONE)
                } else {
                    Decimal::from(1_000_000_000_000i64)
                };
                if m.basis == "stage_direct" {
                    d_post_margin = d_pre_margin.saturating_add(m_gain);
                } else if m.basis == "stage_total" {
                    d_post_margin =
                        d_pre_margin.saturating_mul(Decimal::ONE.saturating_add(m_gain));
                } else {
                    let f = Decimal::ONE.saturating_add(m_gain);
                    d_post_margin = d_pre_margin.saturating_mul(f);
                    cum_factor = cum_factor.saturating_mul(f);
                }
            }
        }
        let mut d_stage_net = d_post_margin;
        for tx in &st.non_rec_taxes {
            if tx.pct > Decimal::ZERO {
                if tx.basis == "stage_direct" {
                    d_stage_net = d_stage_net.saturating_add(tx.pct);
                } else if tx.basis == "stage_total" {
                    d_stage_net = d_stage_net.saturating_mul(Decimal::ONE.saturating_add(tx.pct));
                } else {
                    let f = Decimal::ONE.saturating_add(tx.pct);
                    d_stage_net = d_stage_net.saturating_mul(f);
                    cum_factor = cum_factor.saturating_mul(f);
                }
            }
        }
        let w_dec = d_stage_net
            .checked_mul(downstream_cum_mult)
            .unwrap_or(max_mag)
            .min(max_mag);
        st.cascade_weight = money_dec_to_f64(w_dec);
        downstream_cum_mult = downstream_cum_mult
            .checked_mul(cum_factor)
            .unwrap_or(max_mag)
            .min(max_mag);
    }
}

fn build_breakpoints_and_sensitivity(
    bundle: &CoreEvalBundle,
    include_sensitivity: bool,
) -> Result<FastAnalyticsOutput, CoreError> {
    let compiled_stages = &bundle.compiled_stages;
    let base_net_rate = bundle.base_net_rate;
    let analysis_qty = bundle.analysis_qty;
    let eng_to_boq = bundle.eng_to_boq;
    let target_cur = bundle.target_currency.as_str();
    let cur_dec = bundle.cur_dec;
    let calc_dec = bundle.calc_dec;
    let base_lump_sum_boq = bundle.base_lump_sum_boq;
    let has_any_positive_lump_sum = bundle.has_any_positive_lump_sum;
    let fx_original_order = &bundle.fx_sorted_entries;
    let base_work_rate = if eng_to_boq != Decimal::ONE {
        q_dec(
            checked_div_val(base_net_rate, eng_to_boq, "base_work_rate")?,
            cur_dec,
        )
    } else {
        q_dec(base_net_rate, cur_dec)
    };
    let specs: [(&str, Decimal, &'static str, &'static str); 3] = [
        (
            "0.25",
            Decimal::new(25, 2),
            "كمية صغيرة (25%)",
            "Small Batch (25%)",
        ),
        (
            "1.00",
            Decimal::ONE,
            "الكمية المعتمدة (100%)",
            "Baseline Quantity (100%)",
        ),
        (
            "2.50",
            Decimal::new(250, 2),
            "كمية كبيرة (250%)",
            "Large Volume (250%)",
        ),
    ];
    let mut points = Vec::with_capacity(3);
    let mut rate_25: Option<Decimal> = None;

    for (_m_s, mult_d, label_ar, label_en) in specs {
        let mut q_val = checked_mul_val(analysis_qty, mult_d, "bp_qty")?;
        if q_val <= Decimal::ZERO {
            q_val = Decimal::new(1, 2);
        }
        let net_boq = if mult_d == Decimal::ONE {
            base_net_rate
        } else {
            eval_compiled_net_cost(compiled_stages, q_val, calc_dec, None, None)?
        };
        if mult_d == Decimal::new(25, 2) {
            rate_25 = Some(net_boq);
        }
        let net_work = if eng_to_boq != Decimal::ONE {
            q_dec(
                checked_div_val(net_boq, eng_to_boq, "bp_net_work")?,
                cur_dec,
            )
        } else {
            q_dec(net_boq, cur_dec)
        };
        let delta_boq = q_dec(
            checked_sub_val(net_boq, base_net_rate, "bp_delta")?,
            calc_dec,
        );
        let delta_work = q_dec(
            checked_sub_val(net_work, base_work_rate, "bp_delta_w")?,
            cur_dec,
        );
        let delta_pct = if base_net_rate > Decimal::ZERO {
            money_dec_to_f64(q2((delta_boq / base_net_rate) * Decimal::ONE_HUNDRED))
        } else {
            0.0
        };
        let inv_delta_d = (Decimal::ONE / mult_d) - Decimal::ONE;
        let mut pt_cascade = 1.0_f64;
        if base_lump_sum_boq > Decimal::ZERO && !inv_delta_d.is_zero() {
            let denom = checked_mul_val(base_lump_sum_boq, inv_delta_d, "bp_cf")?;
            let raw_cf = checked_div_val(
                checked_sub_val(net_boq, base_net_rate, "bp_cf")?,
                denom,
                "bp_cf",
            )?;
            if raw_cf >= Decimal::ZERO {
                pt_cascade = money_dec_to_f64(q8(raw_cf));
            }
        }
        let qty_work = checked_mul_val(q_val, eng_to_boq, "bp_qty_work")?;
        let tot_proj = checked_mul_val(net_boq, q_val, "bp_tot_proj")?;
        points.push(BreakpointPoint {
            multiplier: money_dec_to_f64(mult_d),
            label_ar,
            label_en,
            quantity_boq: money_dec_to_f64(q4(q_val)),
            quantity_work: money_dec_to_f64(q4(qty_work)),
            net_boq: money_dec_to_f64(q_dec(net_boq, calc_dec)),
            net_work: money_dec_to_f64(net_work),
            total_project_cost: money_dec_to_f64(q_dec(tot_proj, cur_dec)),
            delta_boq: money_dec_to_f64(delta_boq),
            delta_work: money_dec_to_f64(delta_work),
            delta_pct,
            cascade_factor: pt_cascade,
        });
    }

    let mut fixed_cascade_factor = 1.0_f64;
    if base_lump_sum_boq > Decimal::ZERO {
        if let Some(r25) = rate_25 {
            let eff_fixed = (r25 - base_net_rate) / Decimal::from(3i64);
            if eff_fixed > Decimal::ZERO {
                fixed_cascade_factor = money_dec_to_f64(q_dec(eff_fixed / base_lump_sum_boq, 6));
            }
        }
    }

    let quantity_breakpoints = QuantityBreakpoints {
        has_fixed_costs: has_any_positive_lump_sum,
        base_fixed_boq: money_dec_to_f64(q_dec(base_lump_sum_boq, calc_dec)),
        fixed_cascade_factor,
        points,
    };

    if !include_sensitivity || base_net_rate <= Decimal::ZERO {
        return Ok(FastAnalyticsOutput {
            quantity_breakpoints,
            sensitivity: Vec::new(),
        });
    }

    let max_mag = max_decimal_magnitude();
    let mults = [
        Decimal::new(90, 2),
        Decimal::new(110, 2),
        Decimal::new(120, 2),
    ];
    let mut drivers: Vec<SensitivityDriver> = Vec::new();

    for (raw_cur_key, norm_cur_key, base_fx) in fx_original_order {
        if norm_cur_key == target_cur {
            continue;
        }
        let mut res_impacts: Vec<f64> = Vec::with_capacity(3);
        let mut aborted = false;
        for m in mults {
            let Some(scaled_fx) = base_fx.checked_mul(m) else {
                aborted = true;
                break;
            };
            if scaled_fx.abs() > max_mag {
                aborted = true;
                break;
            }
            match eval_compiled_net_cost(
                compiled_stages,
                analysis_qty,
                calc_dec,
                Some((norm_cur_key.as_str(), scaled_fx)),
                None,
            ) {
                Ok(new_rate) => {
                    let diff = q_dec(new_rate - base_net_rate, calc_dec);
                    res_impacts.push(money_dec_to_f64(diff));
                }
                Err(_) => {
                    aborted = true;
                    break;
                }
            }
        }
        if !aborted && res_impacts.len() == 3 {
            let m10 = res_impacts.first().copied().unwrap_or(0.0);
            let p10 = res_impacts.get(1).copied().unwrap_or(0.0);
            let p20 = res_impacts.get(2).copied().unwrap_or(0.0);
            if p10 != 0.0 || m10 != 0.0 {
                let _ = raw_cur_key;
                drivers.push(SensitivityDriver {
                    driver: format!("FX Rate ({norm_cur_key} -> {target_cur})"),
                    driver_type: "fx",
                    delta_minus_10_pct: m10,
                    delta_plus_10_pct: p10,
                    delta_plus_20_pct: p20,
                    swing_abs: p10.abs() + m10.abs(),
                });
            }
        }
    }

    let mut ranked: Vec<(f64, usize, usize)> = Vec::new();
    for (si, st) in compiled_stages.iter().enumerate() {
        for (ci, c) in st.comps.iter().enumerate() {
            if c.cost_target > Decimal::ZERO {
                let score = money_dec_to_f64(c.cost_target) * st.cascade_weight;
                ranked.push((score, si, ci));
            }
        }
    }
    ranked.sort_by(|a, b| b.0.total_cmp(&a.0));

    for &(_score, si, ci) in ranked.iter().take(24) {
        let Some(comp) = compiled_stages.get(si).and_then(|s| s.comps.get(ci)) else {
            continue;
        };
        let mut res_impacts: Vec<f64> = Vec::with_capacity(3);
        let mut aborted = false;
        for m in mults {
            let Some(scaled_uc) = comp.raw_unit_cost.checked_mul(m) else {
                aborted = true;
                break;
            };
            if scaled_uc.abs() > max_mag {
                aborted = true;
                break;
            }
            match eval_compiled_net_cost(
                compiled_stages,
                analysis_qty,
                calc_dec,
                None,
                Some((si, ci, scaled_uc)),
            ) {
                Ok(new_rate) => {
                    let diff = q_dec(new_rate - base_net_rate, calc_dec);
                    res_impacts.push(money_dec_to_f64(diff));
                }
                Err(_) => {
                    aborted = true;
                    break;
                }
            }
        }
        if !aborted && res_impacts.len() == 3 {
            let m10 = res_impacts.first().copied().unwrap_or(0.0);
            let p10 = res_impacts.get(1).copied().unwrap_or(0.0);
            let p20 = res_impacts.get(2).copied().unwrap_or(0.0);
            if p10 != 0.0 || m10 != 0.0 {
                drivers.push(SensitivityDriver {
                    driver: comp.label.clone(),
                    driver_type: "component",
                    delta_minus_10_pct: m10,
                    delta_plus_10_pct: p10,
                    delta_plus_20_pct: p20,
                    swing_abs: p10.abs() + m10.abs(),
                });
            }
        }
    }

    drivers.sort_by(|a, b| b.swing_abs.total_cmp(&a.swing_abs));
    drivers.truncate(8);

    Ok(FastAnalyticsOutput {
        quantity_breakpoints,
        sensitivity: drivers,
    })
}

fn topological_sort_stages(raw_stages: &Value) -> Result<Vec<Map<String, Value>>, CoreError> {
    let arr = raw_stages
        .as_array()
        .filter(|a| !a.is_empty())
        .ok_or_else(|| CoreError::Validation("'stages' must be a non-empty list.".to_owned()))?;

    let mut ids: Vec<String> = Vec::with_capacity(arr.len());
    let mut stage_by_id: IndexMap<String, Map<String, Value>> = IndexMap::new();
    let mut order_index: BTreeMap<String, usize> = BTreeMap::new();

    for (idx, s_val) in arr.iter().enumerate() {
        let s_obj = s_val.as_object().ok_or_else(|| {
            CoreError::Validation(format!(
                "Every stage in 'stages' must be an object, got non-object at index {idx}."
            ))
        })?;
        let raw_sid = s_obj
            .get("id")
            .and_then(Value::as_str)
            .map(str::trim)
            .filter(|s| !s.is_empty())
            .ok_or_else(|| {
                CoreError::Validation("Every stage must have a non-empty string 'id'.".to_owned())
            })?;
        let sid = raw_sid.to_owned();
        if stage_by_id.contains_key(&sid) {
            return Err(CoreError::Validation(format!(
                "Duplicate stage ID '{sid}' detected in 'stages'."
            )));
        }
        ids.push(sid.clone());
        stage_by_id.insert(sid.clone(), s_obj.clone());
        order_index.insert(sid, idx);
    }

    let mut in_degree: BTreeMap<String, usize> =
        ids.iter().map(|id| (id.clone(), 0usize)).collect();
    let mut dependents: BTreeMap<String, Vec<String>> =
        ids.iter().map(|id| (id.clone(), Vec::new())).collect();

    for sid in &ids {
        let Some(s_obj) = stage_by_id.get(sid) else {
            continue;
        };
        let deps: Vec<&Value> = match s_obj.get("depends_on") {
            None | Some(Value::Null) => Vec::new(),
            Some(Value::Array(d_arr)) => d_arr.iter().collect(),
            Some(_) => {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' field 'depends_on' must be a list."
                )))
            }
        };
        let mut seen_deps = BTreeSet::new();
        for dep_v in deps {
            let dep = dep_v
                .as_str()
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .ok_or_else(|| {
                    CoreError::Validation(format!(
                        "Stage '{sid}' field 'depends_on' entries must be non-empty strings."
                    ))
                })?;
            if !stage_by_id.contains_key(dep) {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' depends on unknown stage '{dep}'."
                )));
            }
            if dep == sid {
                return Err(CoreError::Validation(format!(
                    "Dependency cycle detected: stage '{sid}' depends on itself."
                )));
            }
            if seen_deps.insert(dep.to_owned()) {
                if let Some(deg) = in_degree.get_mut(sid) {
                    *deg = deg.saturating_add(1);
                }
                if let Some(list) = dependents.get_mut(dep) {
                    list.push(sid.clone());
                }
            }
        }
    }

    let mut heap: BinaryHeap<Reverse<(usize, String)>> = BinaryHeap::new();
    for sid in &ids {
        if in_degree.get(sid).copied().unwrap_or(0) == 0 {
            let idx = order_index.get(sid).copied().unwrap_or(0);
            heap.push(Reverse((idx, sid.clone())));
        }
    }

    let mut sorted_stages: Vec<Map<String, Value>> = Vec::with_capacity(arr.len());
    while let Some(Reverse((_idx, cur_id))) = heap.pop() {
        if let Some(st_obj) = stage_by_id.get(&cur_id) {
            sorted_stages.push(st_obj.clone());
        }
        if let Some(next_list) = dependents.get(&cur_id) {
            for nxt in next_list {
                if let Some(deg) = in_degree.get_mut(nxt) {
                    *deg = deg.saturating_sub(1);
                    if *deg == 0 {
                        let nidx = order_index.get(nxt).copied().unwrap_or(0);
                        heap.push(Reverse((nidx, nxt.clone())));
                    }
                }
            }
        }
    }

    if sorted_stages.len() != arr.len() {
        let cyclic: Vec<String> = in_degree
            .into_iter()
            .filter_map(|(k, deg)| if deg > 0 { Some(k) } else { None })
            .collect();
        return Err(CoreError::Validation(format!(
            "Dependency cycle detected involving stages: {cyclic:?}"
        )));
    }

    Ok(sorted_stages)
}

fn resolve_fx_rate(
    currency: &str,
    target_currency: &str,
    norm_fx: &BTreeMap<String, Decimal>,
) -> Result<(Decimal, Option<String>), CoreError> {
    let cur_t = currency.trim().to_ascii_uppercase();
    let tgt = target_currency.trim().to_ascii_uppercase();
    let cur = if cur_t.is_empty() { tgt.clone() } else { cur_t };
    if cur == tgt {
        return Ok((Decimal::ONE, None));
    }
    for cand in [
        cur.clone(),
        format!("{cur}_{tgt}"),
        format!("{cur}/{tgt}"),
        format!("{cur}-{tgt}"),
    ] {
        if let Some(&rate) = norm_fx.get(&cand) {
            return Ok((rate, Some(cand)));
        }
    }
    Err(CoreError::Validation(format!(
        "Missing FX rate for currency '{cur}' -> '{tgt}'. Provide it under 'fx_rates.{cur}'."
    )))
}

struct CoreEvalBundle {
    output_json: Value,
    compiled_stages: Vec<CompiledStage>,
    base_net_rate: Decimal,
    analysis_qty: Decimal,
    eng_to_boq: Decimal,
    target_currency: String,
    cur_dec: i32,
    calc_dec: i32,
    base_lump_sum_boq: Decimal,
    has_any_positive_lump_sum: bool,
    fx_sorted_entries: Vec<(String, String, Decimal)>,
}

fn evaluate_graph_internal(raw_bytes: &[u8]) -> Result<CoreEvalBundle, CoreError> {
    check_json_nesting_depth(raw_bytes)?;
    let data: Value = serde_json::from_slice(raw_bytes)
        .map_err(|e| CoreError::Validation(format!("Invalid JSON input: {e}")))?;
    let root = data
        .as_object()
        .ok_or_else(|| CoreError::Validation("Root JSON must be an object.".to_owned()))?;

    let project = root
        .get("project")
        .and_then(Value::as_object)
        .ok_or_else(|| CoreError::Validation("Missing required 'project' object.".to_owned()))?;

    let raw_item_name = project
        .get("item_name")
        .filter(|v| !v.is_null())
        .or_else(|| project.get("title").filter(|v| !v.is_null()))
        .or_else(|| project.get("name").filter(|v| !v.is_null()));
    let item_name = match raw_item_name {
        Some(Value::String(s)) => s.trim().to_owned(),
        None => String::new(),
        Some(_) => {
            return Err(CoreError::Validation(
                "Field 'project.item_name' must be a string.".to_owned(),
            ))
        }
    };
    if item_name.is_empty() {
        return Err(CoreError::Validation(
            "project.item_name is required.".to_owned(),
        ));
    }

    let default_loss_mode_raw = parse_opt_string(root, "loss_mode", "loss_mode", "compounding")?;
    let default_loss_mode = if default_loss_mode_raw.trim().is_empty() {
        "compounding".to_owned()
    } else {
        default_loss_mode_raw.trim().to_owned()
    };
    if default_loss_mode != "compounding" && default_loss_mode != "additive" {
        return Err(CoreError::Validation(format!(
            "Invalid root loss_mode '{default_loss_mode}'."
        )));
    }

    let asker_raw = parse_opt_string(
        project,
        "asker_role",
        "project.asker_role",
        "Main Contractor",
    )?;
    let asker_role = if asker_raw.trim().is_empty() {
        "Main Contractor".to_owned()
    } else {
        asker_raw.trim().to_owned()
    };

    if parse_strict_bool(
        project,
        "allow_asker_margin",
        false,
        "project.allow_asker_margin",
    )? {
        return Err(CoreError::Validation(
            "Direct-Cost-to-Asker violation: 'project.allow_asker_margin' is prohibited under Non-Negotiable Rule #1."
                .to_owned(),
        ));
    }

    let item_unit_raw = parse_opt_string(project, "item_unit", "project.item_unit", "unit")?;
    let item_unit = if item_unit_raw.trim().is_empty() {
        "unit".to_owned()
    } else {
        item_unit_raw.trim().to_owned()
    };
    let eng_unit_raw = parse_opt_string(
        project,
        "engineering_unit",
        "project.engineering_unit",
        &item_unit,
    )?;
    let eng_unit = if eng_unit_raw.trim().is_empty() {
        item_unit.clone()
    } else {
        eng_unit_raw.trim().to_owned()
    };

    if matches!(project.get("engineering_to_boq_factor"), Some(Value::Null)) {
        return Err(CoreError::Validation(
            "project.engineering_to_boq_factor must be > 0.".to_owned(),
        ));
    }
    let eng_to_boq = parse_opt_decimal(
        project,
        "engineering_to_boq_factor",
        "project.engineering_to_boq_factor",
        Decimal::ONE,
    )?;
    if eng_to_boq <= Decimal::ZERO {
        return Err(CoreError::Validation(
            "project.engineering_to_boq_factor must be > 0.".to_owned(),
        ));
    }

    let target_cur_raw =
        parse_opt_string(project, "target_currency", "project.target_currency", "USD")?;
    let target_currency = if target_cur_raw.trim().is_empty() {
        "USD".to_owned()
    } else {
        target_cur_raw.trim().to_ascii_uppercase()
    };
    let cur_dec = match project.get("currency_decimals").filter(|v| !v.is_null()) {
        Some(Value::Number(n)) => {
            let d = n.as_i64().ok_or_else(|| {
                CoreError::Validation(format!(
                    "project.currency_decimals must be 0, 2, or 3, got {n}."
                ))
            })?;
            if !matches!(d, 0 | 2 | 3) {
                return Err(CoreError::Validation(format!(
                    "project.currency_decimals must be 0, 2, or 3, got {d}."
                )));
            }
            d as i32
        }
        Some(other) => {
            return Err(CoreError::Validation(format!(
                "project.currency_decimals must be 0, 2, or 3, got {other}."
            )))
        }
        None => get_currency_decimals(&target_currency),
    };
    let calc_dec = compute_calc_decimals(cur_dec, eng_to_boq);

    if matches!(project.get("analysis_quantity"), Some(Value::Null)) {
        return Err(CoreError::Validation(
            "project.analysis_quantity must be > 0.".to_owned(),
        ));
    }
    let analysis_qty = parse_opt_decimal(
        project,
        "analysis_quantity",
        "project.analysis_quantity",
        Decimal::ONE,
    )?;
    if analysis_qty <= Decimal::ZERO {
        return Err(CoreError::Validation(
            "project.analysis_quantity must be > 0.".to_owned(),
        ));
    }

    let location_str = parse_opt_string(project, "location", "project.location", "")?;
    let depth_raw = if project
        .get("depth_level")
        .filter(|v| !v.is_null())
        .is_some()
    {
        parse_opt_string(
            project,
            "depth_level",
            "project.depth_level",
            "L2_INDUSTRIAL",
        )?
    } else {
        parse_opt_string(project, "depth", "project.depth_level", "L2_INDUSTRIAL")?
    };
    let depth_level_str = if depth_raw.trim().is_empty() {
        "L2_INDUSTRIAL".to_owned()
    } else {
        depth_raw.trim().to_owned()
    };

    let direct_labor_ins_pct = parse_opt_decimal(
        project,
        "direct_labor_social_insurance_pct",
        "project.direct_labor_social_insurance_pct",
        Decimal::ZERO,
    )?;
    if direct_labor_ins_pct < Decimal::ZERO || direct_labor_ins_pct > Decimal::ONE {
        return Err(CoreError::Validation(format!(
            "project.direct_labor_social_insurance_pct must be in [0, 1], got {direct_labor_ins_pct}."
        )));
    }
    let direct_labor_ins_label = parse_opt_string(
        project,
        "direct_labor_social_insurance_label",
        "project.direct_labor_social_insurance_label",
        "",
    )?
    .trim()
    .to_owned();
    let direct_labor_ins_url = validate_source_url(
        project.get("direct_labor_social_insurance_source_url"),
        "project.direct_labor_social_insurance_source_url",
    )?;

    // FX rates
    let fx_map = match root.get("fx_rates") {
        None | Some(Value::Null) => Map::new(),
        Some(Value::Object(m)) => m.clone(),
        Some(_) => {
            return Err(CoreError::Validation(
                "'fx_rates' must be an object.".to_owned(),
            ))
        }
    };
    let mut norm_fx: BTreeMap<String, Decimal> = BTreeMap::new();
    let mut fx_sorted_entries: Vec<(String, String, Decimal)> = Vec::new();
    let mut raw_fx_keys_sorted: Vec<String> = fx_map.keys().cloned().collect();
    raw_fx_keys_sorted.sort();
    for fx_key in raw_fx_keys_sorted {
        if fx_key.trim().is_empty() {
            return Err(CoreError::Validation(
                "Every currency key in 'fx_rates' must be a non-empty string.".to_owned(),
            ));
        }
        let norm_k = fx_key.trim().to_ascii_uppercase();
        if norm_fx.contains_key(&norm_k) {
            return Err(CoreError::Validation(format!(
                "Duplicate normalized FX rate key '{norm_k}' in 'fx_rates'."
            )));
        }
        let Some(entry) = fx_map.get(&fx_key) else {
            continue;
        };
        let fx_r = if let Some(obj) = entry.as_object() {
            let rv = obj.get("rate").filter(|v| !v.is_null()).ok_or_else(|| {
                CoreError::Validation(format!(
                    "fx_rates.{fx_key} object is missing required numeric 'rate'."
                ))
            })?;
            parse_decimal_value(rv, &format!("fx_rates.{fx_key}.rate"))?
        } else {
            parse_decimal_value(entry, &format!("fx_rates.{fx_key}"))?
        };
        if fx_r <= Decimal::ZERO {
            return Err(CoreError::Validation(format!(
                "FX rate for '{fx_key}' must be > 0, got {fx_r}."
            )));
        }
        norm_fx.insert(norm_k.clone(), fx_r);
        fx_sorted_entries.push((fx_key, norm_k, fx_r));
    }

    let raw_stages_val = root
        .get("stages")
        .ok_or_else(|| CoreError::Validation("'stages' must be a non-empty list.".to_owned()))?;
    let ordered_stages = topological_sort_stages(raw_stages_val)?;
    let (is_rtl, ui_lang) = detect_rtl_and_lang(project, &ordered_stages);

    // Extract DAG ancestors/descendants for cumulative_cost dominator validation
    let mut deps_by_id: BTreeMap<String, Vec<String>> = BTreeMap::new();
    let mut ancestors_by_id: BTreeMap<String, BTreeSet<String>> = BTreeMap::new();
    for st in &ordered_stages {
        let sid = st
            .get("id")
            .and_then(Value::as_str)
            .map(str::trim)
            .unwrap_or("")
            .to_owned();
        let mut seen = Vec::new();
        let mut seen_set = BTreeSet::new();
        if let Some(Value::Array(d_arr)) = st.get("depends_on") {
            for dv in d_arr {
                if let Some(ds) = dv.as_str().map(str::trim) {
                    if seen_set.insert(ds.to_owned()) {
                        seen.push(ds.to_owned());
                    }
                }
            }
        }
        let mut anc: BTreeSet<String> = seen.iter().cloned().collect();
        for p in &seen {
            if let Some(p_anc) = ancestors_by_id.get(p) {
                for a in p_anc {
                    anc.insert(a.clone());
                }
            }
        }
        deps_by_id.insert(sid.clone(), seen);
        ancestors_by_id.insert(sid, anc);
    }
    let all_stage_ids: BTreeSet<String> = deps_by_id.keys().cloned().collect();
    let has_explicit_dag = deps_by_id.values().any(|d| !d.is_empty());
    let assert_dag_dominator = |sid: &str, feat: &str| -> Result<(), CoreError> {
        if !has_explicit_dag {
            return Ok(());
        }
        let descendants: BTreeSet<String> = all_stage_ids
            .iter()
            .filter(|other| {
                ancestors_by_id
                    .get(*other)
                    .map(|a| a.contains(sid))
                    .unwrap_or(false)
            })
            .cloned()
            .collect();
        let expected: BTreeSet<String> = all_stage_ids
            .iter()
            .filter(|id| id.as_str() != sid && !descendants.contains(*id))
            .cloned()
            .collect();
        let actual = ancestors_by_id.get(sid).cloned().unwrap_or_default();
        if actual != expected {
            return Err(CoreError::Validation(format!(
                "Stage '{sid}' applies basis='cumulative_cost' ({feat}) on a parallel/unjoined DAG branch."
            )));
        }
        Ok(())
    };

    let valid_categories = [
        "material",
        "labor",
        "equipment",
        "logistics",
        "energy",
        "consumable",
        "subcontract",
        "other",
    ];
    let valid_conf = ["verified_quote", "official_index", "benchmark", "assumed"];
    let valid_basis = ["stage_direct", "stage_total", "cumulative_cost"];

    let mut running_net_cost = Decimal::ZERO;
    let mut total_recoverable_tax = Decimal::ZERO;
    let mut total_non_recoverable_tax = Decimal::ZERO;
    let mut total_embedded_rec_input_tax = Decimal::ZERO;
    let mut total_embedded_non_rec_input_tax = Decimal::ZERO;
    let mut total_margins = Decimal::ZERO;
    let mut logistics_adders_total = Decimal::ZERO;
    let mut other_adders_total = Decimal::ZERO;
    let mut total_fixed_amortized = Decimal::ZERO;
    let mut total_fx_exposed_direct = Decimal::ZERO;
    let mut lump_sum_count: usize = 0;
    let mut base_lump_sum_boq = Decimal::ZERO;
    let mut has_any_positive_lump_sum = false;

    let mut category_totals: BTreeMap<String, Decimal> = valid_categories
        .iter()
        .map(|k| ((*k).to_owned(), Decimal::ZERO))
        .collect();
    let mut confidence_totals: BTreeMap<String, Decimal> = valid_conf
        .iter()
        .map(|k| ((*k).to_owned(), Decimal::ZERO))
        .collect();
    let mut actor_totals: IndexMap<String, Decimal> = IndexMap::new();
    let mut seen_comp_ids: BTreeSet<String> = BTreeSet::new();
    let mut taxed_input_records: Vec<(Decimal, bool, String)> = Vec::new();
    let mut recoverable_stage_taxes: Vec<(String, String, Decimal, String)> = Vec::new();
    let mut non_recoverable_cum_stage_taxes: Vec<(String, Decimal)> = Vec::new();
    let mut stage_emb_rec_records: Vec<(Decimal, bool)> = Vec::new();
    let mut has_explicit_zero_cum_rec_tax = false;

    let mut stage_results: Vec<Value> = Vec::with_capacity(ordered_stages.len());
    let mut compiled_stages: Vec<CompiledStage> = Vec::with_capacity(ordered_stages.len());
    let mut stage_exact_vals: Vec<Decimal> = Vec::with_capacity(ordered_stages.len());

    let mut sub_stage_ids: Vec<String> = Vec::new();
    let mut sub_stage_id_set: BTreeSet<String> = BTreeSet::new();
    let mut sub_stage_direct_wages: BTreeMap<String, Decimal> = BTreeMap::new();
    let mut sub_stage_direct_boq = Decimal::ZERO;
    let mut sub_adders_boq = Decimal::ZERO;
    let mut sub_margin_boq = Decimal::ZERO;
    let mut direct_wage_ids: Vec<String> = Vec::new();
    let mut direct_wages_boq = Decimal::ZERO;
    let asker_is_sub_flag = SUBCONTRACTOR_MARKERS
        .iter()
        .any(|m| asker_role.to_lowercase().contains(m));

    for (idx0, stage) in ordered_stages.iter().enumerate() {
        let order = idx0.saturating_add(1);
        let sid = stage
            .get("id")
            .and_then(Value::as_str)
            .map(str::trim)
            .unwrap_or("")
            .to_owned();
        let sname_raw = parse_opt_string(stage, "name", &format!("{sid}.name"), &sid)?;
        let sname = if sname_raw.trim().is_empty() {
            sid.clone()
        } else {
            sname_raw.trim().to_owned()
        };
        let actor_raw =
            parse_opt_string(stage, "actor", &format!("{sid}.actor"), "Unassigned Actor")?;
        let actor = if actor_raw.trim().is_empty() {
            "Unassigned Actor".to_owned()
        } else {
            actor_raw.trim().to_owned()
        };
        let st_type_raw =
            parse_opt_string(stage, "stage_type", &format!("{sid}.stage_type"), "process")?;
        let stage_type = if st_type_raw.trim().is_empty() {
            "process".to_owned()
        } else {
            st_type_raw.trim().to_owned()
        };

        let st_loss_raw = parse_opt_string(
            stage,
            "loss_mode",
            &format!("{sid}.loss_mode"),
            &default_loss_mode,
        )?;
        let stage_loss_mode = if st_loss_raw.trim().is_empty() {
            default_loss_mode.clone()
        } else {
            st_loss_raw.trim().to_owned()
        };
        if stage_loss_mode != "compounding" && stage_loss_mode != "additive" {
            return Err(CoreError::Validation(format!(
                "Stage '{sid}' has invalid loss_mode '{stage_loss_mode}'."
            )));
        }

        let stage_inherited_losses: Vec<Decimal> = if let Some(st_lr_v) =
            stage.get("losses_pct").filter(|v| !v.is_null())
        {
            let arr = st_lr_v.as_array().ok_or_else(|| {
                CoreError::Validation(format!("Stage '{sid}' field 'losses_pct' must be a list."))
            })?;
            let mut v = Vec::with_capacity(arr.len());
            for item in arr {
                v.push(parse_decimal_value(item, &format!("{sid}.losses_pct"))?);
            }
            let _ = compute_loss_multiplier(&v, &stage_loss_mode)?;
            v
        } else {
            let single = stage
                .get("loss_rate")
                .filter(|v| !v.is_null())
                .or_else(|| stage.get("loss_pct").filter(|v| !v.is_null()))
                .or_else(|| stage.get("waste_pct").filter(|v| !v.is_null()));
            if let Some(sv) = single {
                let d = parse_decimal_value(sv, &format!("{sid}.loss_rate"))?;
                let v = if d.is_zero() { Vec::new() } else { vec![d] };
                let _ = compute_loss_multiplier(&v, &stage_loss_mode)?;
                v
            } else {
                Vec::new()
            }
        };

        let comps_arr = match stage.get("components") {
            None | Some(Value::Null) => Vec::new(),
            Some(Value::Array(a)) => a.clone(),
            Some(_) => {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' field 'components' must be a list."
                )))
            }
        };

        let mut stage_direct_cost = Decimal::ZERO;
        let mut stage_emb_rec_input_tax = Decimal::ZERO;
        let mut comp_results: Vec<Value> = Vec::with_capacity(comps_arr.len());
        let mut compiled_comps: Vec<CompiledComp> = Vec::with_capacity(comps_arr.len());
        let mut stage_base_labor_wages = Decimal::ZERO;
        let mut stage_wage_ids: Vec<String> = Vec::new();

        for (c_idx0, c_val) in comps_arr.iter().enumerate() {
            let c_idx = c_idx0.saturating_add(1);
            let comp = c_val.as_object().ok_or_else(|| {
                CoreError::Validation(format!(
                    "Stage '{sid}' component #{c_idx} must be an object."
                ))
            })?;
            let cid = if let Some(id_v) = comp.get("id").filter(|v| !v.is_null()) {
                let s = id_v
                    .as_str()
                    .ok_or_else(|| {
                        CoreError::Validation(format!(
                            "Field '{sid}.components[{c_idx}].id' must be a string."
                        ))
                    })?
                    .trim()
                    .to_owned();
                if s.is_empty() {
                    return Err(CoreError::Validation(format!(
                        "Stage '{sid}' component #{c_idx} 'id' cannot be empty."
                    )));
                }
                s
            } else {
                format!("{sid}_c{c_idx}")
            };
            if !seen_comp_ids.insert(cid.clone()) {
                return Err(CoreError::Validation(format!(
                    "Duplicate component ID '{cid}' detected."
                )));
            }

            let cname_raw = parse_opt_string(comp, "name", &format!("{cid}.name"), &cid)?;
            let cname = if cname_raw.trim().is_empty() {
                cid.clone()
            } else {
                cname_raw.trim().to_owned()
            };
            let cb_raw =
                parse_opt_string(comp, "cost_basis", &format!("{cid}.cost_basis"), "per_unit")?;
            let cost_basis = if cb_raw.trim().is_empty() {
                "per_unit".to_owned()
            } else {
                cb_raw.trim().to_owned()
            };
            if cost_basis != "per_unit" && cost_basis != "lump_sum_amortized" {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' has invalid cost_basis '{cost_basis}'."
                )));
            }

            let category = match comp.get("category").filter(|v| !v.is_null()) {
                None => match stage_type.as_str() {
                    "raw_material" | "manufacturing" | "forming" | "intermediary"
                    | "fabrication" => "material".to_owned(),
                    "logistics" | "customs" => "logistics".to_owned(),
                    "site_execution" => "labor".to_owned(),
                    _ => "other".to_owned(),
                },
                Some(v) => {
                    let s = v
                        .as_str()
                        .ok_or_else(|| {
                            CoreError::Validation(format!(
                                "Field '{cid}.category' must be a string."
                            ))
                        })?
                        .trim()
                        .to_ascii_lowercase();
                    if !valid_categories.contains(&s.as_str()) {
                        return Err(CoreError::Validation(format!(
                            "Component '{cid}' has invalid category '{s}'."
                        )));
                    }
                    s
                }
            };

            let rbu = resolve_component_buildup_core(
                comp,
                &cid,
                &item_unit,
                &eng_unit,
                eng_to_boq,
                &cost_basis,
            )?;

            if matches!(comp.get("conversion_multiplier"), Some(Value::Null)) {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' conversion_multiplier must be > 0."
                )));
            }
            let conv_mult = parse_opt_decimal(
                comp,
                "conversion_multiplier",
                &format!("{cid}.conversion_multiplier"),
                Decimal::ONE,
            )?;
            if conv_mult <= Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' conversion_multiplier must be > 0, got {conv_mult}."
                )));
            }

            let base_qty = if cost_basis == "per_unit" {
                rbu.boq_raw_qty
            } else {
                checked_div_val(rbu.boq_raw_qty, analysis_qty, &cid)?
            };
            let effective_qty = checked_mul_val(base_qty, conv_mult, &cid)?;

            let disc_pct = parse_opt_decimal(
                comp,
                "commercial_discount_pct",
                &format!("{cid}.commercial_discount_pct"),
                Decimal::ZERO,
            )?;
            if disc_pct < Decimal::ZERO || disc_pct >= Decimal::ONE {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' commercial_discount_pct must be in [0, 1), got {disc_pct}."
                )));
            }

            let inc_tax_pct = parse_opt_decimal(
                comp,
                "includes_tax_pct",
                &format!("{cid}.includes_tax_pct"),
                Decimal::ZERO,
            )?;
            if inc_tax_pct < Decimal::ZERO || inc_tax_pct >= Decimal::TWO {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' includes_tax_pct must be in [0, 2), got {inc_tax_pct}."
                )));
            }
            let comp_tax_rec = parse_strict_bool(
                comp,
                "tax_recoverable",
                true,
                &format!("{cid}.tax_recoverable"),
            )?;

            let cur_raw = parse_opt_string(
                comp,
                "currency",
                &format!("{cid}.currency"),
                &target_currency,
            )?;
            let currency = if cur_raw.trim().is_empty() {
                target_currency.clone()
            } else {
                cur_raw.trim().to_ascii_uppercase()
            };
            let (fx_rate, matched_fx_key) = resolve_fx_rate(&currency, &target_currency, &norm_fx)?;

            let comp_lm_raw = parse_opt_string(
                comp,
                "loss_mode",
                &format!("{cid}.loss_mode"),
                &stage_loss_mode,
            )?;
            let loss_mode = if comp_lm_raw.trim().is_empty() {
                stage_loss_mode.clone()
            } else {
                comp_lm_raw.trim().to_owned()
            };

            let losses: Vec<Decimal> = if let Some(rl_v) =
                comp.get("losses_pct").filter(|v| !v.is_null())
            {
                let arr = rl_v.as_array().ok_or_else(|| {
                    CoreError::Validation(format!(
                        "Component '{cid}' field 'losses_pct' must be a list."
                    ))
                })?;
                let mut v = Vec::with_capacity(arr.len());
                for item in arr {
                    v.push(parse_decimal_value(item, &format!("{cid}.losses_pct"))?);
                }
                v
            } else if let Some(lb_v) = comp.get("loss_breakdown").filter(|v| !v.is_null()) {
                let arr = lb_v.as_array().ok_or_else(|| {
                    CoreError::Validation(format!(
                        "Component '{cid}' field 'loss_breakdown' must be a list of objects."
                    ))
                })?;
                let mut v = Vec::new();
                for (lbi, entry_v) in arr.iter().enumerate() {
                    let entry = entry_v.as_object().ok_or_else(|| {
                        CoreError::Validation(format!(
                            "Component '{cid}' loss_breakdown[{lbi}] must be an object."
                        ))
                    })?;
                    let pv = entry.get("pct").filter(|x| !x.is_null()).ok_or_else(|| {
                        CoreError::Validation(format!(
                            "Component '{cid}' loss_breakdown[{lbi}] requires numeric 'pct'."
                        ))
                    })?;
                    let p_dec =
                        parse_decimal_value(pv, &format!("{cid}.loss_breakdown[{lbi}].pct"))?;
                    if p_dec < Decimal::ZERO || p_dec >= Decimal::ONE {
                        return Err(CoreError::Validation(format!(
                            "Component '{cid}' loss_breakdown[{lbi}].pct must be in [0, 1), got {p_dec}."
                        )));
                    }
                    if p_dec > Decimal::ZERO {
                        v.push(p_dec);
                    }
                }
                v
            } else {
                let single = comp
                    .get("loss_pct")
                    .filter(|v| !v.is_null())
                    .or_else(|| comp.get("waste_pct").filter(|v| !v.is_null()))
                    .or_else(|| comp.get("loss_rate").filter(|v| !v.is_null()));
                if let Some(sv) = single {
                    let d = parse_decimal_value(sv, &format!("{cid}.loss_pct"))?;
                    if d.is_zero() {
                        Vec::new()
                    } else {
                        vec![d]
                    }
                } else if cost_basis == "per_unit"
                    && (category == "material" || category == "consumable")
                {
                    stage_inherited_losses.clone()
                } else {
                    Vec::new()
                }
            };

            let loss_mult = compute_loss_multiplier(&losses, &loss_mode)?;
            let gross_qty = checked_mul_val(effective_qty, loss_mult, &cid)?;
            let _ = gross_qty;
            let gross_num_qty = if cost_basis == "per_unit" {
                gross_qty
            } else {
                checked_mul_val(
                    checked_mul_val(rbu.boq_raw_qty, conv_mult, &cid)?,
                    loss_mult,
                    &cid,
                )?
            };
            let qty_div = if cost_basis == "per_unit" {
                Decimal::ONE
            } else {
                analysis_qty
            };
            let one_minus_disc = checked_sub_val(Decimal::ONE, disc_pct, &cid)?;
            let discounted_uc = checked_mul_val(rbu.raw_unit_cost, one_minus_disc, &cid)?;
            let effective_unit_cost = if inc_tax_pct > Decimal::ZERO && comp_tax_rec {
                checked_div_val(
                    discounted_uc,
                    checked_add_val(Decimal::ONE, inc_tax_pct, &cid)?,
                    &cid,
                )?
            } else {
                discounted_uc
            };

            let (unrounded_cost_target, emb_rec_target, emb_non_rec_target) =
                if inc_tax_pct > Decimal::ZERO && comp_tax_rec {
                    let num_base = checked_mul_val(
                        checked_mul_val(gross_num_qty, discounted_uc, &cid)?,
                        fx_rate,
                        &cid,
                    )?;
                    let den = checked_mul_val(
                        qty_div,
                        checked_add_val(Decimal::ONE, inc_tax_pct, &cid)?,
                        &cid,
                    )?;
                    let unrounded = checked_div_val(num_base, den, &cid)?;
                    let emb_num = checked_mul_val(num_base, inc_tax_pct, &cid)?;
                    let emb_rec = q_dec(checked_div_val(emb_num, den, &cid)?, calc_dec);
                    (unrounded, emb_rec, Decimal::ZERO)
                } else {
                    let prod = checked_mul_val(
                        checked_mul_val(gross_num_qty, effective_unit_cost, &cid)?,
                        fx_rate,
                        &cid,
                    )?;
                    let unrounded = if cost_basis == "per_unit" {
                        prod
                    } else {
                        checked_div_val(prod, qty_div, &cid)?
                    };
                    let emb_nrec = if inc_tax_pct > Decimal::ZERO {
                        let num_base = checked_mul_val(
                            checked_mul_val(
                                checked_mul_val(gross_num_qty, discounted_uc, &cid)?,
                                inc_tax_pct,
                                &cid,
                            )?,
                            fx_rate,
                            &cid,
                        )?;
                        let den = checked_mul_val(
                            qty_div,
                            checked_add_val(Decimal::ONE, inc_tax_pct, &cid)?,
                            &cid,
                        )?;
                        q_dec(checked_div_val(num_base, den, &cid)?, calc_dec)
                    } else {
                        Decimal::ZERO
                    };
                    (unrounded, Decimal::ZERO, emb_nrec)
                };

            let cost_target = q_dec(unrounded_cost_target, calc_dec);
            total_embedded_rec_input_tax =
                checked_add_val(total_embedded_rec_input_tax, emb_rec_target, &cid)?;
            stage_emb_rec_input_tax =
                checked_add_val(stage_emb_rec_input_tax, emb_rec_target, &cid)?;
            total_embedded_non_rec_input_tax =
                checked_add_val(total_embedded_non_rec_input_tax, emb_non_rec_target, &cid)?;

            if inc_tax_pct > Decimal::ZERO && unrounded_cost_target > Decimal::ZERO {
                taxed_input_records.push((inc_tax_pct, comp_tax_rec, cid.clone()));
            }

            let source_tier = match comp.get("source_tier").filter(|v| !v.is_null()) {
                None => String::new(),
                Some(v) => {
                    let raw_t = v
                        .as_str()
                        .ok_or_else(|| {
                            CoreError::Validation(format!(
                                "Field '{cid}.source_tier' must be a string."
                            ))
                        })?
                        .trim()
                        .to_ascii_lowercase();
                    match raw_t.as_str() {
                        "commercial_bulletin" => "official_bulletin".to_owned(),
                        "market_survey" | "distributor_quote" | "supplier_quote" => {
                            "b2b_wholesale".to_owned()
                        }
                        "factory_list" => "manufacturer_list".to_owned(),
                        other => other.to_owned(),
                    }
                }
            };
            let has_url = comp
                .get("source_url")
                .and_then(Value::as_str)
                .map(|s| !s.trim().is_empty())
                .unwrap_or(false);
            let conf = match comp.get("confidence").filter(|v| !v.is_null()) {
                Some(v) => {
                    let s = v
                        .as_str()
                        .ok_or_else(|| {
                            CoreError::Validation(format!(
                                "Field '{cid}.confidence' must be a string."
                            ))
                        })?
                        .trim()
                        .to_owned();
                    if s.is_empty() {
                        "assumed".to_owned()
                    } else {
                        s
                    }
                }
                None => {
                    if source_tier == "official_bulletin" && has_url {
                        "official_index".to_owned()
                    } else if matches!(
                        source_tier.as_str(),
                        "manufacturer_list" | "subcontractor_quote" | "retail_b2c"
                    ) && has_url
                    {
                        "verified_quote".to_owned()
                    } else if matches!(
                        source_tier.as_str(),
                        "b2b_wholesale"
                            | "manufacturer_list"
                            | "official_bulletin"
                            | "subcontractor_quote"
                            | "retail_b2c"
                    ) || has_url
                    {
                        "benchmark".to_owned()
                    } else {
                        "assumed".to_owned()
                    }
                }
            };
            if !valid_conf.contains(&conf.as_str()) {
                return Err(CoreError::Validation(format!(
                    "Component '{cid}' invalid confidence '{conf}'."
                )));
            }

            stage_direct_cost = checked_add_val(stage_direct_cost, cost_target, &cid)?;
            if let Some(slot) = confidence_totals.get_mut(&conf) {
                *slot = checked_add_val(*slot, cost_target, &cid)?;
            }
            let ex_tax_comp = (cost_target - emb_non_rec_target).max(Decimal::ZERO);
            if let Some(slot) = category_totals.get_mut(&category) {
                *slot = checked_add_val(*slot, ex_tax_comp, &cid)?;
            }
            if cost_basis == "lump_sum_amortized" {
                if unrounded_cost_target > Decimal::ZERO {
                    total_fixed_amortized =
                        checked_add_val(total_fixed_amortized, cost_target, &cid)?;
                    lump_sum_count = lump_sum_count.saturating_add(1);
                }
                if cost_target > Decimal::ZERO {
                    base_lump_sum_boq = checked_add_val(base_lump_sum_boq, cost_target, &cid)?;
                    has_any_positive_lump_sum = true;
                } else if rbu.boq_raw_qty > Decimal::ZERO && effective_unit_cost > Decimal::ZERO {
                    has_any_positive_lump_sum = true;
                }
            }
            if currency != target_currency {
                total_fx_exposed_direct =
                    checked_add_val(total_fx_exposed_direct, cost_target, &cid)?;
            }

            let is_excluded_from_base_ins = matches!(
                rbu.buildup_type.as_deref(),
                Some("worker_allowance" | "overtime_shift")
            );
            if category == "labor" && !is_excluded_from_base_ins && cost_target > Decimal::ZERO {
                stage_base_labor_wages =
                    checked_add_val(stage_base_labor_wages, cost_target, &cid)?;
                stage_wage_ids.push(cid.clone());
            }

            let cost_per_eng = if eng_to_boq != Decimal::ONE {
                q_dec(checked_div_val(cost_target, eng_to_boq, &cid)?, cur_dec)
            } else {
                q_dec(cost_target, cur_dec)
            };

            let sens_fx_key = if currency == target_currency {
                None
            } else {
                matched_fx_key
                    .as_deref()
                    .map(|mk| mk.split(['_', '/', '-']).next().unwrap_or(mk).to_owned())
                    .or_else(|| Some(currency.clone()))
            };
            compiled_comps.push(CompiledComp {
                id: cid.clone(),
                label: format!("{sname} - {cname}"),
                is_per_unit: cost_basis == "per_unit",
                boq_raw_qty: rbu.boq_raw_qty,
                raw_unit_cost: rbu.raw_unit_cost,
                conv_mult,
                loss_mult,
                disc_pct,
                inc_tax_pct,
                tax_rec: comp_tax_rec,
                fx_key: sens_fx_key,
                base_fx_rate: fx_rate,
                cost_target,
            });

            comp_results.push(json!({
                "id": cid,
                "name": cname,
                "category": category,
                "cost_basis": cost_basis,
                "raw_quantity_input": money_dec_to_f64(q12(rbu.boq_raw_qty)),
                "conversion_multiplier": money_dec_to_f64(q12(conv_mult)),
                "loss_mode": loss_mode,
                "loss_multiplier": money_dec_to_f64(loss_mult),
                "loss_multiplier_exact": loss_mult.to_string(),
                "raw_unit_cost_input": money_dec_to_f64(rbu.raw_unit_cost),
                "raw_unit_cost_exact": rbu.raw_unit_cost.to_string(),
                "commercial_discount_pct": money_dec_to_f64(disc_pct),
                "includes_tax_pct": money_dec_to_f64(inc_tax_pct),
                "tax_recoverable": comp_tax_rec,
                "unit_cost_native": money_dec_to_f64(effective_unit_cost),
                "unit_cost_native_exact": effective_unit_cost.to_string(),
                "currency": currency,
                "fx_rate": money_dec_to_f64(fx_rate),
                "fx_rate_exact": fx_rate.to_string(),
                "cost_target": money_dec_to_f64(cost_target),
                "cost_target_exact": cost_target.to_string(),
                "cost_per_engineering_unit": money_dec_to_f64(cost_per_eng),
                "embedded_recoverable_tax_target": money_dec_to_f64(emb_rec_target),
                "embedded_non_recoverable_tax_target": money_dec_to_f64(emb_non_rec_target),
                "confidence": conf,
            }));
        }

        // Percentage Adders
        let adders_arr = match stage.get("percentage_adders") {
            None | Some(Value::Null) => Vec::new(),
            Some(Value::Array(a)) => a.clone(),
            Some(_) => {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' field 'percentage_adders' must be a list."
                )))
            }
        };
        let mut adder_results: Vec<Value> = Vec::with_capacity(adders_arr.len());
        let mut compiled_adders: Vec<CompiledAdder> = Vec::with_capacity(adders_arr.len());
        let mut stage_adders_total = Decimal::ZERO;
        let logistics_kws = [
            "custom",
            "duty",
            "duties",
            "tariff",
            "clearance",
            "freight",
            "shipping",
            "transport",
            "haul",
            "logistics",
            "import",
            "port",
            "جمارك",
            "جمرك",
            "تخليص",
            "نقل",
            "نولون",
            "شحن",
        ];

        for (a_idx0, ad_v) in adders_arr.iter().enumerate() {
            let a_idx = a_idx0.saturating_add(1);
            let adder = ad_v.as_object().ok_or_else(|| {
                CoreError::Validation(format!(
                    "Stage '{sid}' percentage_adders[{a_idx}] must be an object."
                ))
            })?;
            let pct_v = adder.get("pct").filter(|v| !v.is_null()).ok_or_else(|| {
                CoreError::Validation(format!(
                    "Stage '{sid}' percentage_adders[{a_idx}] is missing required numeric 'pct'."
                ))
            })?;
            let aname_raw = parse_opt_string(
                adder,
                "name",
                &format!("{sid}.percentage_adders[{a_idx}].name"),
                "Percentage Adder",
            )?;
            let aname = if aname_raw.trim().is_empty() {
                "Percentage Adder".to_owned()
            } else {
                aname_raw.trim().to_owned()
            };
            let pct = parse_decimal_value(pct_v, &format!("{sid}.{aname}.pct"))?;
            if pct < Decimal::ZERO || pct > Decimal::TWO {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' adder '{aname}' pct must be in [0, 2.0], got {pct}."
                )));
            }
            if pct > Decimal::ZERO
                && !asker_role.is_empty()
                && adder_embeds_asker_ohp(&aname, &actor, &asker_role)
            {
                return Err(CoreError::Validation(format!(
                    "Direct-Cost-to-Asker violation in stage '{sid}': percentage adder '{aname}' embeds Asker's own OH&P/profit."
                )));
            }
            let b_raw = parse_opt_string(
                adder,
                "basis",
                &format!("{sid}.{aname}.basis"),
                "stage_direct",
            )?;
            let basis = if b_raw.trim().is_empty() {
                "stage_direct".to_owned()
            } else {
                b_raw.trim().to_owned()
            };
            if !valid_basis.contains(&basis.as_str()) {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' adder '{aname}' invalid basis '{basis}'."
                )));
            }
            if basis == "cumulative_cost" && !pct.is_zero() {
                assert_dag_dominator(&sid, &format!("adder '{aname}'"))?;
            }
            let base_amt = if basis == "stage_direct" {
                stage_direct_cost
            } else if basis == "stage_total" {
                checked_add_val(stage_direct_cost, stage_adders_total, &sid)?
            } else {
                checked_add_val(
                    running_net_cost,
                    checked_add_val(stage_direct_cost, stage_adders_total, &sid)?,
                    &sid,
                )?
            };
            let amount = q_dec(checked_mul_val(base_amt, pct, &sid)?, calc_dec);
            let conf_raw = parse_opt_string(
                adder,
                "confidence",
                &format!("{sid}.{aname}.confidence"),
                "assumed",
            )?;
            let conf = if conf_raw.trim().is_empty() {
                "assumed".to_owned()
            } else {
                conf_raw.trim().to_owned()
            };
            if !valid_conf.contains(&conf.as_str()) {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' adder '{aname}' invalid confidence '{conf}'."
                )));
            }
            stage_adders_total = checked_add_val(stage_adders_total, amount, &sid)?;
            let low_aname = aname.to_lowercase();
            if stage_type == "logistics"
                || stage_type == "customs"
                || logistics_kws.iter().any(|kw| low_aname.contains(kw))
            {
                logistics_adders_total = checked_add_val(logistics_adders_total, amount, &sid)?;
            } else {
                other_adders_total = checked_add_val(other_adders_total, amount, &sid)?;
            }
            if let Some(slot) = confidence_totals.get_mut(&conf) {
                *slot = checked_add_val(*slot, amount, &sid)?;
            }
            compiled_adders.push(CompiledAdder {
                pct,
                basis: basis.clone(),
            });
            adder_results.push(json!({
                "name": aname,
                "pct": money_dec_to_f64(pct),
                "basis": basis,
                "base_amount": money_dec_to_f64(q_dec(base_amt, calc_dec)),
                "amount_target": money_dec_to_f64(amount),
                "amount_target_exact": amount.to_string(),
                "confidence": conf,
            }));
        }

        let stage_pre_margin = checked_add_val(stage_direct_cost, stage_adders_total, &sid)?;

        // Margin
        let mut margin_amount = Decimal::ZERO;
        let mut margin_info = Value::Null;
        let mut compiled_margin: Option<CompiledMargin> = None;
        if let Some(m_val) = stage.get("margin").filter(|v| !v.is_null()) {
            let m_cfg = m_val.as_object().ok_or_else(|| {
                CoreError::Validation(format!("Stage '{sid}' field 'margin' must be an object."))
            })?;
            if !m_cfg.is_empty() && m_cfg.get("pct").filter(|v| !v.is_null()).is_none() {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' margin object is missing required numeric 'pct'."
                )));
            }
            let mpct =
                parse_opt_decimal(m_cfg, "pct", &format!("{sid}.margin.pct"), Decimal::ZERO)?;
            if mpct < Decimal::ZERO {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' margin pct cannot be negative: {mpct}"
                )));
            }
            let mmode_raw =
                parse_opt_string(m_cfg, "mode", &format!("{sid}.margin.mode"), "markup")?;
            let mmode = if mmode_raw.trim().is_empty() {
                "markup".to_owned()
            } else {
                mmode_raw.trim().to_owned()
            };
            let mbasis_raw = parse_opt_string(
                m_cfg,
                "basis",
                &format!("{sid}.margin.basis"),
                "cumulative_cost",
            )?;
            let mbasis = if mbasis_raw.trim().is_empty() {
                "cumulative_cost".to_owned()
            } else {
                mbasis_raw.trim().to_owned()
            };
            if !valid_basis.contains(&mbasis.as_str()) {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' invalid margin basis '{mbasis}'."
                )));
            }
            let mconf_raw = parse_opt_string(
                m_cfg,
                "confidence",
                &format!("{sid}.margin.confidence"),
                "benchmark",
            )?;
            let mconf = if mconf_raw.trim().is_empty() {
                "benchmark".to_owned()
            } else {
                mconf_raw.trim().to_owned()
            };
            if !valid_conf.contains(&mconf.as_str()) {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' invalid margin confidence '{mconf}'."
                )));
            }
            let _ = compute_margin(Decimal::ONE, mpct, &mmode)?;

            if mpct > Decimal::ZERO {
                if !asker_role.is_empty() && actor_matches_asker(&actor, &asker_role) {
                    return Err(CoreError::Validation(format!(
                        "Direct-Cost-to-Asker violation in stage '{sid}': actor '{actor}' matches project.asker_role ('{asker_role}')."
                    )));
                }
                if mbasis == "cumulative_cost" {
                    assert_dag_dominator(&sid, "margin")?;
                }
                let mbase = if mbasis == "stage_direct" {
                    stage_direct_cost
                } else if mbasis == "stage_total" {
                    stage_pre_margin
                } else {
                    checked_add_val(running_net_cost, stage_pre_margin, &sid)?
                };
                margin_amount = q_dec(compute_margin(mbase, mpct, &mmode)?, calc_dec);
                if let Some(slot) = confidence_totals.get_mut(&mconf) {
                    *slot = checked_add_val(*slot, margin_amount, &sid)?;
                }
                total_margins = checked_add_val(total_margins, margin_amount, &sid)?;
                let mlabel = m_cfg
                    .get("label")
                    .or_else(|| m_cfg.get("name"))
                    .and_then(Value::as_str)
                    .map(str::trim)
                    .filter(|s| !s.is_empty())
                    .map(str::to_owned)
                    .unwrap_or_else(|| format!("{actor} {mmode}"));
                compiled_margin = Some(CompiledMargin {
                    pct: mpct,
                    mode: mmode.clone(),
                    basis: mbasis.clone(),
                });
                margin_info = json!({
                    "label": mlabel,
                    "mode": mmode,
                    "basis": mbasis,
                    "pct": money_dec_to_f64(mpct),
                    "base_amount": money_dec_to_f64(q_dec(mbase, calc_dec)),
                    "amount_target": money_dec_to_f64(margin_amount),
                    "amount_target_exact": margin_amount.to_string(),
                    "confidence": mconf,
                });
            }
        }

        // Stage Taxes
        let raw_tax = stage.get("tax").filter(|v| !v.is_null());
        let raw_taxes = stage.get("taxes").filter(|v| !v.is_null());
        if let Some(rt) = raw_tax {
            if !rt.is_object() {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' field 'tax' must be an object."
                )));
            }
        }
        let mut tax_cfgs: Vec<&Map<String, Value>> = Vec::new();
        if let Some(rts) = raw_taxes {
            let arr = rts.as_array().ok_or_else(|| {
                CoreError::Validation(format!("Stage '{sid}' field 'taxes' must be a list."))
            })?;
            if raw_tax.is_some() && !arr.is_empty() {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' cannot specify both 'tax' and 'taxes'."
                )));
            }
            for (ti, item) in arr.iter().enumerate() {
                let obj = item.as_object().ok_or_else(|| {
                    CoreError::Validation(format!("Stage '{sid}' taxes[{ti}] must be an object."))
                })?;
                if !obj.is_empty() {
                    tax_cfgs.push(obj);
                }
            }
        } else if let Some(obj) = raw_tax.and_then(Value::as_object) {
            if !obj.is_empty() {
                tax_cfgs.push(obj);
            }
        }

        let mut stage_rec_tax_total = Decimal::ZERO;
        let mut stage_non_rec_tax_total = Decimal::ZERO;
        let mut stage_has_own_rec_tax = false;
        let mut tax_infos: Vec<Value> = Vec::with_capacity(tax_cfgs.len());
        let mut compiled_non_rec_taxes: Vec<CompiledNonRecTax> = Vec::new();

        for (t_idx, tax_cfg) in tax_cfgs.iter().enumerate() {
            let pv = tax_cfg.get("pct").filter(|v| !v.is_null()).ok_or_else(|| {
                CoreError::Validation(format!(
                    "Stage '{sid}' tax object is missing required numeric 'pct'."
                ))
            })?;
            let tpct = parse_decimal_value(pv, &format!("{sid}.tax[{t_idx}].pct"))?;
            if tpct < Decimal::ZERO || tpct >= Decimal::ONE {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' tax pct must be in [0, 1), got {tpct}."
                )));
            }
            let tb_raw = parse_opt_string(
                tax_cfg,
                "basis",
                &format!("{sid}.tax[{t_idx}].basis"),
                "cumulative_cost",
            )?;
            let tbasis = if tb_raw.trim().is_empty() {
                "cumulative_cost".to_owned()
            } else {
                tb_raw.trim().to_owned()
            };
            if !valid_basis.contains(&tbasis.as_str()) {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' invalid tax basis '{tbasis}'."
                )));
            }
            let tax_rec = parse_strict_bool(
                tax_cfg,
                "recoverable",
                true,
                &format!("{sid}.tax[{t_idx}].recoverable"),
            )?;
            let tconf_raw = parse_opt_string(
                tax_cfg,
                "confidence",
                &format!("{sid}.tax[{t_idx}].confidence"),
                "official_index",
            )?;
            let tconf = if tconf_raw.trim().is_empty() {
                "official_index".to_owned()
            } else {
                tconf_raw.trim().to_owned()
            };
            if !valid_conf.contains(&tconf.as_str()) {
                return Err(CoreError::Validation(format!(
                    "Stage '{sid}' invalid tax confidence '{tconf}'."
                )));
            }
            let tname = tax_cfg
                .get("name")
                .or_else(|| tax_cfg.get("label"))
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|s| !s.is_empty())
                .unwrap_or("Tax")
                .to_owned();

            let pre_plus_m = checked_add_val(stage_pre_margin, margin_amount, &sid)?;
            let tbase = if tbasis == "stage_direct" {
                stage_direct_cost
            } else if tbasis == "stage_total" {
                checked_add_val(pre_plus_m, stage_non_rec_tax_total, &sid)?
            } else {
                checked_add_val(
                    running_net_cost,
                    checked_add_val(pre_plus_m, stage_non_rec_tax_total, &sid)?,
                    &sid,
                )?
            };

            if tpct.is_zero() {
                if tax_rec {
                    stage_has_own_rec_tax = true;
                    if tbasis == "cumulative_cost" {
                        has_explicit_zero_cum_rec_tax = true;
                    }
                }
                tax_infos.push(json!({
                    "name": tname,
                    "pct": 0.0,
                    "basis": tbasis,
                    "recoverable": tax_rec,
                    "base_amount": money_dec_to_f64(q_dec(tbase, calc_dec)),
                    "amount_target": 0.0,
                    "amount_target_exact": "0",
                    "confidence": tconf,
                }));
            } else {
                if tbasis == "cumulative_cost" {
                    assert_dag_dominator(&sid, "tax")?;
                }
                if tax_rec && tbasis == "cumulative_cost" && !recoverable_stage_taxes.is_empty() {
                    return Err(CoreError::Validation(format!(
                        "Multi-stage recoverable VAT double-counting in stage '{sid}'."
                    )));
                }
                if tax_rec
                    && recoverable_stage_taxes
                        .iter()
                        .any(|(_, b, _, _)| b == "cumulative_cost")
                {
                    return Err(CoreError::Validation(format!(
                        "Multi-stage recoverable VAT double-counting in stage '{sid}'."
                    )));
                }
                let tax_amount = q_dec(checked_mul_val(tbase, tpct, &sid)?, calc_dec);
                if tax_rec {
                    stage_rec_tax_total = checked_add_val(stage_rec_tax_total, tax_amount, &sid)?;
                    total_recoverable_tax =
                        checked_add_val(total_recoverable_tax, tax_amount, &sid)?;
                    stage_has_own_rec_tax = true;
                    recoverable_stage_taxes.push((
                        sid.clone(),
                        tbasis.clone(),
                        tpct,
                        tname.clone(),
                    ));
                } else {
                    stage_non_rec_tax_total =
                        checked_add_val(stage_non_rec_tax_total, tax_amount, &sid)?;
                    total_non_recoverable_tax =
                        checked_add_val(total_non_recoverable_tax, tax_amount, &sid)?;
                    if let Some(slot) = confidence_totals.get_mut(&tconf) {
                        *slot = checked_add_val(*slot, tax_amount, &sid)?;
                    }
                    if tbasis == "cumulative_cost" {
                        non_recoverable_cum_stage_taxes.push((sid.clone(), tpct));
                    }
                    compiled_non_rec_taxes.push(CompiledNonRecTax {
                        pct: tpct,
                        basis: tbasis.clone(),
                    });
                }
                tax_infos.push(json!({
                    "name": tname,
                    "pct": money_dec_to_f64(tpct),
                    "basis": tbasis,
                    "recoverable": tax_rec,
                    "base_amount": money_dec_to_f64(q_dec(tbase, calc_dec)),
                    "amount_target": money_dec_to_f64(tax_amount),
                    "amount_target_exact": tax_amount.to_string(),
                    "confidence": tconf,
                }));
            }
        }

        stage_emb_rec_records.push((stage_emb_rec_input_tax, stage_has_own_rec_tax));
        let stage_net_addition = checked_add_val(
            checked_add_val(stage_pre_margin, margin_amount, &sid)?,
            stage_non_rec_tax_total,
            &sid,
        )?;
        running_net_cost = checked_add_val(running_net_cost, stage_net_addition, &sid)?;
        if running_net_cost < Decimal::ZERO {
            return Err(CoreError::Validation(format!(
                "Cumulative Direct Cost became negative ({running_net_cost}) at stage '{sid}'."
            )));
        }
        let prev_actor = actor_totals.get(&actor).copied().unwrap_or(Decimal::ZERO);
        actor_totals.insert(
            actor.clone(),
            checked_add_val(prev_actor, stage_net_addition, &sid)?,
        );

        if !asker_is_sub_flag
            && stage_type == "site_execution"
            && !actor_matches_asker(&actor, &asker_role)
            && (margin_amount > Decimal::ZERO || stage_adders_total > Decimal::ZERO)
        {
            sub_stage_ids.push(sid.clone());
            sub_stage_id_set.insert(sid.clone());
            sub_stage_direct_boq = checked_add_val(
                sub_stage_direct_boq,
                q_dec(stage_direct_cost, calc_dec),
                &sid,
            )?;
            sub_adders_boq = checked_add_val(sub_adders_boq, stage_adders_total, &sid)?;
            sub_margin_boq = checked_add_val(sub_margin_boq, margin_amount, &sid)?;
            sub_stage_direct_wages.insert(sid.clone(), stage_base_labor_wages);
            direct_wages_boq = checked_add_val(direct_wages_boq, stage_base_labor_wages, &sid)?;
            direct_wage_ids.extend(stage_wage_ids);
        }

        stage_exact_vals.push(stage_net_addition);
        let first_tax = tax_infos.first().cloned().unwrap_or(Value::Null);
        let dep_vec = deps_by_id.get(&sid).cloned().unwrap_or_default();

        compiled_stages.push(CompiledStage {
            comps: compiled_comps,
            adders: compiled_adders,
            margin: compiled_margin,
            non_rec_taxes: compiled_non_rec_taxes,
            cascade_weight: 1.0,
        });

        stage_results.push(json!({
            "order": order,
            "id": sid,
            "name": sname,
            "actor": actor,
            "stage_type": stage_type,
            "depends_on": dep_vec,
            "components": comp_results,
            "percentage_adders": adder_results,
            "margin": margin_info,
            "tax": first_tax,
            "taxes": tax_infos,
            "stage_direct_cost": money_dec_to_f64(q_dec(stage_direct_cost, calc_dec)),
            "stage_adders_cost": money_dec_to_f64(q_dec(stage_adders_total, calc_dec)),
            "stage_margin_cost": money_dec_to_f64(q_dec(margin_amount, calc_dec)),
            "stage_non_recoverable_tax": money_dec_to_f64(q_dec(stage_non_rec_tax_total, calc_dec)),
            "stage_recoverable_tax": money_dec_to_f64(q_dec(stage_rec_tax_total, calc_dec)),
            "stage_net_addition": money_dec_to_f64(q_dec(stage_net_addition, calc_dec)),
            "stage_net_addition_exact": stage_net_addition.to_string(),
            "cumulative_net_cost": money_dec_to_f64(q_dec(running_net_cost, calc_dec)),
        }));
    }

    // Fiscal-accounting symmetry invariants
    if !taxed_input_records.is_empty() {
        if taxed_input_records.iter().all(|(_, is_rec, _)| !*is_rec)
            && !recoverable_stage_taxes.is_empty()
        {
            let max_in = taxed_input_records
                .iter()
                .map(|(r, _, _)| *r)
                .max()
                .unwrap_or(Decimal::ZERO);
            let out_rec = recoverable_stage_taxes.first();
            let out_tax = out_rec.map(|(_, _, r, _)| *r).unwrap_or(Decimal::ZERO);
            let out_name = out_rec
                .map(|(_, _, _, n)| n.to_lowercase())
                .unwrap_or_default();
            let loc_low = location_str.to_lowercase();
            let is_dual = (max_in - out_tax).abs() >= Decimal::new(5, 3)
                && (out_name.contains("gst")
                    || out_name.contains("federal")
                    || [
                        "canada",
                        "british columbia",
                        "manitoba",
                        "saskatchewan",
                        "bc",
                    ]
                    .iter()
                    .any(|tok| loc_low.contains(tok)));
            if !is_dual {
                return Err(CoreError::Validation(
                    "Tax-regime creditability asymmetry: all formal taxed inputs have tax_recoverable=false alongside recoverable=true output tax.".to_owned(),
                ));
            }
        }
        if !non_recoverable_cum_stage_taxes.is_empty()
            && recoverable_stage_taxes.is_empty()
            && taxed_input_records.iter().any(|(_, is_rec, _)| *is_rec)
        {
            return Err(CoreError::Validation(
                "Tax-regime creditability asymmetry: taxed inputs strip recoverable input VAT under non-creditable cumulative output tax.".to_owned(),
            ));
        }
    }

    compute_cascade_weights(&mut compiled_stages);

    let final_net_unit_rate = running_net_cost;
    let has_cum_rec_stage_tax = recoverable_stage_taxes
        .iter()
        .any(|(_, b, _, _)| b == "cumulative_cost");
    let uncovered_embedded_rec_input_tax = if has_cum_rec_stage_tax || has_explicit_zero_cum_rec_tax
    {
        Decimal::ZERO
    } else {
        let mut s = Decimal::ZERO;
        for (st_emb, has_own) in &stage_emb_rec_records {
            if !*has_own {
                s = checked_add_val(s, *st_emb, "uncovered_emb")?;
            }
        }
        s
    };
    let effective_recoverable_cash_tax = checked_add_val(
        total_recoverable_tax,
        uncovered_embedded_rec_input_tax,
        "eff_rec_tax",
    )?;
    let final_gross_unit_rate = checked_add_val(
        running_net_cost,
        effective_recoverable_cash_tax,
        "final_gross",
    )?;
    let combined_non_rec_tax = checked_add_val(
        total_non_recoverable_tax,
        total_embedded_non_rec_input_tax,
        "combined_nrec",
    )?;

    let reconciled_stage_shares = reconcile_shares_pct(&stage_exact_vals, final_net_unit_rate);
    for (st_v, sh) in stage_results.iter_mut().zip(reconciled_stage_shares.iter()) {
        if let Some(obj) = st_v.as_object_mut() {
            obj.insert("share_of_net_rate_pct".to_owned(), json!(*sh));
        }
    }

    let actor_vals: Vec<Decimal> = actor_totals.values().copied().collect();
    let actor_shares = reconcile_shares_pct(&actor_vals, final_net_unit_rate);
    let actor_waterfall: Vec<Value> = actor_totals
        .iter()
        .zip(actor_shares.iter())
        .map(|((name, val), sh)| {
            json!({
                "actor": name,
                "value_add_target": money_dec_to_f64(q2(*val)),
                "share_pct": *sh,
            })
        })
        .collect();

    let conf_keys = ["verified_quote", "official_index", "benchmark", "assumed"];
    let conf_vals: Vec<Decimal> = conf_keys
        .iter()
        .map(|k| confidence_totals.get(*k).copied().unwrap_or(Decimal::ZERO))
        .collect();
    let conf_reconciled = reconcile_shares_pct(&conf_vals, final_net_unit_rate);
    let mut conf_share_map: BTreeMap<String, Decimal> = BTreeMap::new();
    let mut conf_summary = Map::new();
    for ((&k, &cval), &sh_pct) in conf_keys
        .iter()
        .zip(conf_vals.iter())
        .zip(conf_reconciled.iter())
    {
        let cshare = if final_net_unit_rate > Decimal::ZERO {
            cval / final_net_unit_rate
        } else {
            Decimal::ZERO
        };
        conf_share_map.insert(k.to_owned(), cshare);
        conf_summary.insert(
            k.to_owned(),
            json!({
                "amount_target": money_dec_to_f64(q2(cval)),
                "share_pct": sh_pct,
            }),
        );
    }

    let aace_class = classify_aace(&conf_share_map, final_net_unit_rate > Decimal::ZERO);
    let (aace_label, band_low_pct, band_high_pct) = aace_band(aace_class);
    let low_rate_q2 = q2(final_net_unit_rate * (Decimal::ONE + band_low_pct));
    let high_rate_q2 = q2(final_net_unit_rate * (Decimal::ONE + band_high_pct));

    let pct_of_net = |v: Decimal| -> f64 {
        if final_net_unit_rate <= Decimal::ZERO {
            0.0
        } else {
            money_dec_to_f64(q4((v / final_net_unit_rate) * Decimal::ONE_HUNDRED))
        }
    };
    let mat_amt = category_totals
        .get("material")
        .copied()
        .unwrap_or(Decimal::ZERO)
        + category_totals
            .get("consumable")
            .copied()
            .unwrap_or(Decimal::ZERO);
    let lab_amt = category_totals
        .get("labor")
        .copied()
        .unwrap_or(Decimal::ZERO);
    let eqp_amt = category_totals
        .get("equipment")
        .copied()
        .unwrap_or(Decimal::ZERO);
    let log_amt = category_totals
        .get("logistics")
        .copied()
        .unwrap_or(Decimal::ZERO)
        + logistics_adders_total;
    let eng_amt = category_totals
        .get("energy")
        .copied()
        .unwrap_or(Decimal::ZERO);
    let sub_amt = category_totals
        .get("subcontract")
        .copied()
        .unwrap_or(Decimal::ZERO);
    let oth_amt = category_totals
        .get("other")
        .copied()
        .unwrap_or(Decimal::ZERO)
        + other_adders_total;

    let driver_amts = [
        mat_amt,
        lab_amt,
        eqp_amt,
        log_amt,
        eng_amt,
        sub_amt,
        oth_amt,
        total_margins,
        combined_non_rec_tax,
    ];
    let driver_shares = reconcile_shares_pct(&driver_amts, final_net_unit_rate);
    let mat_lab_ratio = if lab_amt > Decimal::ZERO {
        json!(money_dec_to_f64(q4(mat_amt / lab_amt)))
    } else {
        Value::Null
    };
    let ratio_to_driver = json!({
        "material_and_consumables_share_pct": driver_shares.first().copied().unwrap_or(0.0),
        "labor_share_pct": driver_shares.get(1).copied().unwrap_or(0.0),
        "equipment_share_pct": driver_shares.get(2).copied().unwrap_or(0.0),
        "logistics_and_customs_share_pct": driver_shares.get(3).copied().unwrap_or(0.0),
        "energy_share_pct": driver_shares.get(4).copied().unwrap_or(0.0),
        "subcontract_direct_share_pct": driver_shares.get(5).copied().unwrap_or(0.0),
        "other_direct_share_pct": driver_shares.get(6).copied().unwrap_or(0.0),
        "fixed_amortized_share_pct": pct_of_net(total_fixed_amortized),
        "lump_sum_component_count": lump_sum_count,
        "fx_exposed_direct_share_pct": pct_of_net(total_fx_exposed_direct),
        "upstream_margins_share_pct": driver_shares.get(7).copied().unwrap_or(0.0),
        "non_recoverable_tax_leakage_share_pct": driver_shares.get(8).copied().unwrap_or(0.0),
        "material_to_labor_ratio": mat_lab_ratio,
    });

    let quote_check = if let Some(qv) = project
        .get("optional_quoted_unit_price")
        .filter(|v| !v.is_null())
    {
        let quoted = parse_decimal_value(qv, "project.optional_quoted_unit_price")?;
        if quoted < Decimal::ZERO {
            return Err(CoreError::Validation(
                "project.optional_quoted_unit_price cannot be negative.".to_owned(),
            ));
        }
        let var_amt = quoted - final_net_unit_rate;
        let var_pct = if final_net_unit_rate > Decimal::ZERO {
            (var_amt / final_net_unit_rate) * Decimal::ONE_HUNDRED
        } else {
            Decimal::ZERO
        };
        let floor = final_net_unit_rate - total_margins;
        let status = if quoted < floor {
            "BELOW_DIRECT_FLOOR"
        } else if quoted < low_rate_q2 {
            "BELOW_LOW_BAND"
        } else if quoted > high_rate_q2 {
            "ABOVE_HIGH_BAND"
        } else {
            "WITHIN_BAND"
        };
        json!({
            "quoted_unit_price": money_dec_to_f64(q2(quoted)),
            "should_cost_net_rate": money_dec_to_f64(q2(final_net_unit_rate)),
            "variance_amount": money_dec_to_f64(q2(var_amt)),
            "variance_pct": money_dec_to_f64(q2(var_pct)),
            "direct_cost_floor_ex_margins": money_dec_to_f64(q2(floor)),
            "status": status,
        })
    } else {
        Value::Null
    };

    let net_boq_rate = q_dec(final_net_unit_rate, calc_dec);
    let net_eng_rate = if eng_to_boq != Decimal::ONE {
        q_dec(
            checked_div_val(final_net_unit_rate, eng_to_boq, "net_eng_rate")?,
            cur_dec,
        )
    } else {
        q_dec(final_net_unit_rate, cur_dec)
    };
    let tot_proj_net = q_dec(
        checked_mul_val(final_net_unit_rate, analysis_qty, "tot_proj_net")?,
        cur_dec,
    );
    let tot_proj_gross = q_dec(
        checked_mul_val(final_gross_unit_rate, analysis_qty, "tot_proj_gross")?,
        cur_dec,
    );

    let execution_comparison = if !sub_stage_ids.is_empty() {
        let in_house_ins_boq = q_dec(
            checked_mul_val(direct_wages_boq, direct_labor_ins_pct, "inh_ins")?,
            calc_dec,
        );
        let sub_stage_tot_boq = q_dec(
            sub_stage_direct_boq + sub_adders_boq + sub_margin_boq,
            calc_dec,
        );
        let in_house_stage_tot_boq = q_dec(sub_stage_direct_boq + in_house_ins_boq, calc_dec);

        let mut in_house_running = Decimal::ZERO;
        for (st_v, comp_st) in stage_results.iter().zip(compiled_stages.iter()) {
            let sid_ec = st_v.get("id").and_then(Value::as_str).unwrap_or("");
            let st_dir = st_v
                .get("stage_direct_cost")
                .and_then(|v| parse_decimal_value(v, "st_dir").ok())
                .unwrap_or(Decimal::ZERO);
            let (st_pre_m, st_m) = if sub_stage_id_set.contains(sid_ec) {
                let w = sub_stage_direct_wages
                    .get(sid_ec)
                    .copied()
                    .unwrap_or(Decimal::ZERO);
                let st_ins = q_dec(
                    checked_mul_val(w, direct_labor_ins_pct, "st_ins")?,
                    calc_dec,
                );
                (st_dir + st_ins, Decimal::ZERO)
            } else {
                let mut st_ad_tot = Decimal::ZERO;
                for ad in &comp_st.adders {
                    let abase = if ad.basis == "stage_direct" {
                        st_dir
                    } else if ad.basis == "stage_total" {
                        st_dir + st_ad_tot
                    } else {
                        in_house_running + st_dir + st_ad_tot
                    };
                    st_ad_tot += q_dec(checked_mul_val(abase, ad.pct, "ec_ad")?, calc_dec);
                }
                let pre_m = st_dir + st_ad_tot;
                let m_amt = if let Some(m) = &comp_st.margin {
                    if m.pct > Decimal::ZERO {
                        let mbase = if m.basis == "stage_direct" {
                            st_dir
                        } else if m.basis == "stage_total" {
                            pre_m
                        } else {
                            in_house_running + pre_m
                        };
                        q_dec(compute_margin(mbase, m.pct, &m.mode)?, calc_dec)
                    } else {
                        Decimal::ZERO
                    }
                } else {
                    Decimal::ZERO
                };
                (pre_m, m_amt)
            };
            let mut st_nrt = Decimal::ZERO;
            for tx in &comp_st.non_rec_taxes {
                if tx.pct > Decimal::ZERO {
                    let tbase = if tx.basis == "stage_direct" {
                        st_dir
                    } else if tx.basis == "stage_total" {
                        st_pre_m + st_m + st_nrt
                    } else {
                        in_house_running + st_pre_m + st_m + st_nrt
                    };
                    st_nrt += q_dec(checked_mul_val(tbase, tx.pct, "ec_tx")?, calc_dec);
                }
            }
            in_house_running += st_pre_m + st_m + st_nrt;
        }
        let in_house_net_boq = q_dec(in_house_running, calc_dec);
        let in_house_net_work = if eng_to_boq != Decimal::ONE {
            q_dec(
                checked_div_val(in_house_net_boq, eng_to_boq, "inh_work")?,
                cur_dec,
            )
        } else {
            q_dec(in_house_net_boq, cur_dec)
        };
        let delta_boq = q_dec(net_boq_rate - in_house_net_boq, calc_dec);
        let delta_work = q_dec(net_eng_rate - in_house_net_work, cur_dec);
        let delta_pct = if net_boq_rate > Decimal::ZERO {
            money_dec_to_f64(q2((delta_boq / net_boq_rate) * Decimal::ONE_HUNDRED))
        } else {
            0.0
        };
        let to_work_dec = |boq_val: Decimal| -> Result<Decimal, CoreError> {
            if eng_to_boq != Decimal::ONE {
                Ok(q_dec(
                    checked_div_val(boq_val, eng_to_boq, "ec_to_work")?,
                    cur_dec,
                ))
            } else {
                Ok(q_dec(boq_val, cur_dec))
            }
        };
        let direct_wages_work = to_work_dec(direct_wages_boq)?;
        let sub_adders_work = to_work_dec(sub_adders_boq)?;
        let sub_margin_work = to_work_dec(sub_margin_boq)?;
        let in_house_ins_work = to_work_dec(in_house_ins_boq)?;
        let sub_stage_tot_work = to_work_dec(sub_stage_tot_boq)?;
        let in_house_stage_tot_work = to_work_dec(in_house_stage_tot_boq)?;

        json!({
            "subcontractor_stage_ids": sub_stage_ids,
            "direct_wage_component_ids": direct_wage_ids,
            "direct_labor_wages_boq": money_dec_to_f64(q_dec(direct_wages_boq, calc_dec)),
            "direct_labor_wages_work": money_dec_to_f64(direct_wages_work),
            "direct_labor_social_insurance_pct": money_dec_to_f64(direct_labor_ins_pct),
            "direct_labor_social_insurance_label": direct_labor_ins_label,
            "direct_labor_social_insurance_source_url": direct_labor_ins_url,
            "subcontractor_adders_removed_boq": money_dec_to_f64(q_dec(sub_adders_boq, calc_dec)),
            "subcontractor_adders_removed_work": money_dec_to_f64(sub_adders_work),
            "subcontractor_margin_removed_boq": money_dec_to_f64(q_dec(sub_margin_boq, calc_dec)),
            "subcontractor_margin_removed_work": money_dec_to_f64(sub_margin_work),
            "in_house_social_insurance_boq": money_dec_to_f64(in_house_ins_boq),
            "in_house_social_insurance_work": money_dec_to_f64(in_house_ins_work),
            "subcontractor_stage_total_boq": money_dec_to_f64(sub_stage_tot_boq),
            "subcontractor_stage_total_work": money_dec_to_f64(sub_stage_tot_work),
            "in_house_stage_total_boq": money_dec_to_f64(in_house_stage_tot_boq),
            "in_house_stage_total_work": money_dec_to_f64(in_house_stage_tot_work),
            "subcontractor_net_boq": money_dec_to_f64(net_boq_rate),
            "subcontractor_net_work": money_dec_to_f64(net_eng_rate),
            "subcontractor_total_project": money_dec_to_f64(q_dec(net_boq_rate * analysis_qty, cur_dec)),
            "in_house_net_boq": money_dec_to_f64(in_house_net_boq),
            "in_house_net_work": money_dec_to_f64(in_house_net_work),
            "in_house_total_project": money_dec_to_f64(q_dec(in_house_net_boq * analysis_qty, cur_dec)),
            "savings_boq": money_dec_to_f64(delta_boq),
            "savings_work": money_dec_to_f64(delta_work),
            "savings_total_project": money_dec_to_f64(q_dec(delta_boq * analysis_qty, cur_dec)),
            "savings_pct": delta_pct,
        })
    } else {
        Value::Null
    };

    let output_json = json!({
        "schema_version": "1.0",
        "core_backend": "rust",
        "core_version": CORE_VERSION,
        "project": {
            "item_name": item_name,
            "asker_role": asker_role,
            "item_unit": item_unit,
            "engineering_unit": eng_unit,
            "engineering_to_boq_factor": money_dec_to_f64(eng_to_boq),
            "engineering_to_boq_factor_exact": eng_to_boq.to_string(),
            "analysis_quantity": money_dec_to_f64(analysis_qty),
            "analysis_quantity_exact": analysis_qty.to_string(),
            "target_currency": target_currency,
            "currency_decimals": cur_dec,
            "calc_decimals": calc_dec,
            "location": location_str,
            "depth_level": depth_level_str,
            "is_rtl": is_rtl,
            "ui_lang": ui_lang,
            "direct_labor_social_insurance_pct": money_dec_to_f64(direct_labor_ins_pct),
        },
        "summary": {
            "net_unit_rate_ex_recoverable_tax": money_dec_to_f64(net_boq_rate),
            "net_unit_rate_exact": net_boq_rate.to_string(),
            "net_engineering_unit_rate": money_dec_to_f64(net_eng_rate),
            "recoverable_tax_per_unit": money_dec_to_f64(q_dec(effective_recoverable_cash_tax, calc_dec)),
            "stage_recoverable_tax_per_unit": money_dec_to_f64(q_dec(total_recoverable_tax, calc_dec)),
            "uncovered_embedded_recoverable_tax_per_unit": money_dec_to_f64(q_dec(uncovered_embedded_rec_input_tax, calc_dec)),
            "non_recoverable_tax_per_unit": money_dec_to_f64(q_dec(total_non_recoverable_tax, calc_dec)),
            "embedded_recoverable_input_tax_per_unit": money_dec_to_f64(q_dec(total_embedded_rec_input_tax, calc_dec)),
            "embedded_non_recoverable_input_tax_per_unit": money_dec_to_f64(q_dec(total_embedded_non_rec_input_tax, calc_dec)),
            "gross_unit_rate_incl_tax": money_dec_to_f64(q_dec(final_gross_unit_rate, calc_dec)),
            "total_actor_margins_per_unit": money_dec_to_f64(q_dec(total_margins, calc_dec)),
            "total_actor_margins_share_pct": driver_shares.get(7).copied().unwrap_or(0.0),
            "total_project_net_cost": money_dec_to_f64(tot_proj_net),
            "total_project_gross_cost": money_dec_to_f64(tot_proj_gross),
            "aace_class": aace_class,
            "aace_label": aace_label,
            "confidence_band_low_pct": money_dec_to_f64(band_low_pct * Decimal::ONE_HUNDRED),
            "confidence_band_high_pct": money_dec_to_f64(band_high_pct * Decimal::ONE_HUNDRED),
            "confidence_band_low_rate": money_dec_to_f64(q_dec(final_net_unit_rate * (Decimal::ONE + band_low_pct), cur_dec)),
            "confidence_band_high_rate": money_dec_to_f64(q_dec(final_net_unit_rate * (Decimal::ONE + band_high_pct), cur_dec)),
        },
        "ratio_to_driver": ratio_to_driver,
        "confidence_breakdown": conf_summary,
        "actor_waterfall": actor_waterfall,
        "stages": stage_results,
        "execution_comparison": execution_comparison,
        "quote_check": quote_check,
    });

    Ok(CoreEvalBundle {
        output_json,
        compiled_stages,
        base_net_rate: net_boq_rate,
        analysis_qty,
        eng_to_boq,
        target_currency,
        cur_dec,
        calc_dec,
        base_lump_sum_boq,
        has_any_positive_lump_sum,
        fx_sorted_entries,
    })
}

/// Evaluate a complete CostAnatomy JSON graph in pure Rust and return serialized JSON.
pub fn evaluate_cost_graph_json(
    raw_bytes: &[u8],
    include_sensitivity: bool,
) -> Result<String, CoreError> {
    let mut bundle = evaluate_graph_internal(raw_bytes)?;
    let analytics = build_breakpoints_and_sensitivity(&bundle, include_sensitivity)?;
    if let Some(obj) = bundle.output_json.as_object_mut() {
        let qb_val = serde_json::to_value(&analytics.quantity_breakpoints)
            .map_err(|e| CoreError::Validation(e.to_string()))?;
        let sens_val = serde_json::to_value(&analytics.sensitivity)
            .map_err(|e| CoreError::Validation(e.to_string()))?;
        obj.insert("quantity_breakpoints".to_owned(), qb_val);
        obj.insert("sensitivity".to_owned(), sens_val);
    }
    serde_json::to_string(&bundle.output_json)
        .map_err(|e| CoreError::Validation(format!("Failed to serialize result JSON: {e}")))
}

/// Fast path computing ONLY `quantity_breakpoints` + `sensitivity` from pre-validated input JSON.
pub fn compute_fast_analytics_json(
    raw_bytes: &[u8],
    include_sensitivity: bool,
) -> Result<String, CoreError> {
    let bundle = evaluate_graph_internal(raw_bytes)?;
    let analytics = build_breakpoints_and_sensitivity(&bundle, include_sensitivity)?;
    serde_json::to_string(&analytics)
        .map_err(|e| CoreError::Validation(format!("Failed to serialize analytics JSON: {e}")))
}

#[cfg(test)]
#[allow(
    clippy::unwrap_used,
    clippy::expect_used,
    clippy::panic,
    clippy::indexing_slicing
)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    #[test]
    fn test_rounding_and_adjusted_parity_with_python_decimal() {
        assert_eq!(q2(Decimal::from_str("2.505").unwrap()).to_string(), "2.51");
        assert_eq!(q2(Decimal::from_str("2.515").unwrap()).to_string(), "2.52");
        assert_eq!(
            q_dec(Decimal::from_str("123.5").unwrap(), 0).to_string(),
            "124"
        );
        assert_eq!(decimal_adjusted(Decimal::from_str("0.001").unwrap()), -3);
        assert_eq!(decimal_adjusted(Decimal::from_str("0.025").unwrap()), -2);
        assert_eq!(
            compute_calc_decimals(2, Decimal::from_str("0.001").unwrap()),
            5
        );
        assert_eq!(
            compute_calc_decimals(2, Decimal::from_str("0.10").unwrap()),
            2
        );
        assert_eq!(get_currency_decimals("JPY"), 0);
        assert_eq!(get_currency_decimals("KWD"), 3);
        assert_eq!(get_currency_decimals("EGP"), 2);
    }

    #[test]
    fn test_adversarial_json_bombs_and_overflow_rejected() {
        let mut bomb = String::new();
        for _ in 0..80 {
            bomb.push_str("{\"a\":");
        }
        bomb.push('1');
        for _ in 0..80 {
            bomb.push('}');
        }
        assert!(evaluate_cost_graph_json(bomb.as_bytes(), false).is_err());

        for bad in ["1e9999", "NaN", "Infinity", "-Inf", "1e25"] {
            assert!(parse_decimal_token(bad, "test").is_err(), "Accepted {bad}");
        }
        assert_eq!(
            parse_decimal_token("1e-05", "micro").unwrap(),
            Decimal::from_str("0.00001").unwrap()
        );
    }

    proptest! {
        #![proptest_config(ProptestConfig::with_cases(512))]

        #[test]
        fn prop_arbitrary_bytes_never_panic(bytes in proptest::collection::vec(any::<u8>(), 0..512)) {
            let _ = evaluate_cost_graph_json(&bytes, true);
        }

        #[test]
        fn prop_conservation_of_stage_shares_and_linearity(
            cur_idx in 0usize..9,
            qty_int in 1u64..1_000_000,
            c1_cost in 1u64..50_000,
            c2_cost in 1u64..50_000,
            waste_bp in 0u32..2500,
            adder_bp in 0u32..2000,
            margin_bp in 0u32..3000,
        ) {
            let currencies = ["JPY", "VND", "EGP", "SAR", "AED", "USD", "KWD", "BHD", "OMR"];
            let cur = currencies[cur_idx];
            let waste = Decimal::from(waste_bp) / Decimal::from(10_000u32);
            let adder = Decimal::from(adder_bp) / Decimal::from(10_000u32);
            let margin = Decimal::from(margin_bp) / Decimal::from(10_000u32);

            let payload = json!({
                "project": {
                    "item_name": "Proptest BOQ Item",
                    "asker_role": "Main Contractor",
                    "item_unit": "m2",
                    "analysis_quantity": qty_int,
                    "target_currency": cur,
                },
                "stages": [
                    {
                        "id": "s1",
                        "name": "Materials",
                        "actor": "Supplier",
                        "components": [
                            {"id": "c1", "name": "M1", "quantity_per_unit": 1, "unit_cost": c1_cost, "losses_pct": [waste.to_string()]}
                        ],
                        "percentage_adders": [
                            {"name": "Freight", "pct": adder.to_string(), "basis": "stage_direct"}
                        ]
                    },
                    {
                        "id": "s2",
                        "name": "Execution",
                        "actor": "Specialist Subcontractor",
                        "depends_on": ["s1"],
                        "components": [
                            {"id": "c2", "name": "L1", "quantity_per_unit": 1, "unit_cost": c2_cost}
                        ],
                        "margin": {"mode": "markup", "basis": "cumulative_cost", "pct": margin.to_string()},
                        "tax": {"name": "VAT", "pct": "0.14", "basis": "cumulative_cost", "recoverable": true}
                    }
                ]
            });

            let raw = serde_json::to_vec(&payload).unwrap();
            let out_s = evaluate_cost_graph_json(&raw, true).unwrap();
            let out: Value = serde_json::from_str(&out_s).unwrap();

            let net = out["summary"]["net_unit_rate_ex_recoverable_tax"].as_f64().unwrap();
            let rec = out["summary"]["recoverable_tax_per_unit"].as_f64().unwrap();
            let gross = out["summary"]["gross_unit_rate_incl_tax"].as_f64().unwrap();
            prop_assert!(net > 0.0);
            prop_assert!((net + rec - gross).abs() <= 1e-6);

            let s1_sh = out["stages"][0]["share_of_net_rate_pct"].as_f64().unwrap();
            let s2_sh = out["stages"][1]["share_of_net_rate_pct"].as_f64().unwrap();
            prop_assert!(((s1_sh + s2_sh) - 100.0).abs() <= 1e-4);

            // XLSX bytes must build cleanly for every valid evaluated graph
            let xlsx_bytes = render_rate_buildup_xlsx_bytes(out_s.as_bytes()).unwrap();
            prop_assert!(xlsx_bytes.len() > 2000);
        }
    }
}
