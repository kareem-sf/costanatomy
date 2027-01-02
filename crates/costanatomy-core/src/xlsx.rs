//! Native OOXML (.xlsx) Rate Build-Up & Market Survey writer backed by `rust_xlsxwriter`.
//!
//! Uses classic ECMA-376 Excel formulas (`ROUND`, `SUM`, `IF`) with precomputed cached
//! formula results (`Formula::set_result`) and RTL worksheet views (`set_right_to_left`)
//! for `0.00`-minor-unit Quad-Surface parity across LibreOffice Calc and Excel.

use crate::{money_dec_to_f64, parse_decimal_value, q_dec, CoreError};
use rust_decimal::Decimal;
use rust_xlsxwriter::{Color, Format, FormatAlign, FormatBorder, Formula, Workbook};
use serde_json::Value;

fn money_format_string(decimals: i32) -> String {
    let d = decimals.clamp(0, 6);
    if d == 0 {
        "#,##0;(#,##0);\"-\"".to_owned()
    } else {
        let mut zeros = String::with_capacity(d as usize);
        for _ in 0..d {
            zeros.push('0');
        }
        format!("#,##0.{zeros};(#,##0.{zeros});\"-\"")
    }
}

fn col_letter(col_zero_based: u16) -> String {
    let mut n = u32::from(col_zero_based).saturating_add(1);
    let mut chars: Vec<char> = Vec::new();
    while n > 0 {
        let rem = n.saturating_sub(1) % 26;
        let ch = char::from_u32(u32::from(b'A').saturating_add(rem)).unwrap_or('A');
        chars.push(ch);
        n = n.saturating_sub(1) / 26;
    }
    chars.into_iter().rev().collect()
}

fn sanitize_cell_text(raw: &str) -> String {
    let cleaned: String = raw
        .chars()
        .filter(|&c| {
            let cp = u32::from(c);
            cp == 0x09 || cp == 0x0A || cp == 0x0D || (cp >= 0x20 && cp != 0xFFFE && cp != 0xFFFF)
        })
        .collect::<String>()
        .replace('\u{2014}', "-");
    let trimmed_start = cleaned.trim_start_matches([
        ' ', '\t', '\r', '\n', '\u{00a0}', '\u{200e}', '\u{200f}', '\u{feff}',
    ]);
    let guarded =
        if trimmed_start.starts_with(['=', '+', '-', '@']) || cleaned.starts_with(['\t', '\r']) {
            format!("'{cleaned}")
        } else {
            cleaned
        };
    if guarded.chars().count() > 32_767 {
        guarded.chars().take(32_767).collect()
    } else {
        guarded
    }
}

fn parse_simple_cell_ref(s: &str) -> Option<(&str, u32)> {
    let split_pos = s.find(|c: char| c.is_ascii_digit())?;
    let (col_part, row_part) = s.split_at(split_pos);
    if col_part.is_empty() || !col_part.chars().all(|c| c.is_ascii_uppercase() || c == '$') {
        return None;
    }
    let row_num = row_part.trim_start_matches('$').parse::<u32>().ok()?;
    Some((col_part, row_num))
}

fn compact_contiguous_refs(refs: &[String]) -> Vec<String> {
    let mut out: Vec<String> = Vec::new();
    let mut run_col: Option<&str> = None;
    let mut run_start: u32 = 0;
    let mut run_end: u32 = 0;

    let flush = |out_v: &mut Vec<String>, c_opt: Option<&str>, r_s: u32, r_e: u32| {
        if let Some(col_s) = c_opt {
            if r_s == r_e {
                out_v.push(format!("{col_s}{r_s}"));
            } else {
                out_v.push(format!("{col_s}{r_s}:{col_s}{r_e}"));
            }
        }
    };

    for item in refs {
        if let Some((col_s, r_num)) = parse_simple_cell_ref(item) {
            if run_col == Some(col_s) && r_num == run_end.saturating_add(1) {
                run_end = r_num;
                continue;
            }
            flush(&mut out, run_col, run_start, run_end);
            run_col = Some(col_s);
            run_start = r_num;
            run_end = r_num;
        } else {
            flush(&mut out, run_col, run_start, run_end);
            run_col = None;
            out.push(item.clone());
        }
    }
    flush(&mut out, run_col, run_start, run_end);
    out
}

fn chunked_sum_expr(refs: &[String]) -> String {
    if refs.is_empty() {
        return "0".to_owned();
    }
    let compacted = compact_contiguous_refs(refs);
    let mut chunks: Vec<String> = Vec::new();
    for group in compacted.chunks(180) {
        chunks.push(format!("SUM({})", group.join(",")));
    }
    chunks.join("+")
}

/// Render an evaluated CostAnatomy JSON object into a live-formula `.xlsx` byte buffer.
pub fn render_rate_buildup_xlsx_bytes(evaluated_json: &[u8]) -> Result<Vec<u8>, CoreError> {
    crate::check_json_nesting_depth(evaluated_json)?;
    let root: Value = serde_json::from_slice(evaluated_json)
        .map_err(|e| CoreError::Validation(format!("Invalid evaluated JSON payload: {e}")))?;

    let proj = root
        .get("project")
        .and_then(Value::as_object)
        .ok_or_else(|| {
            CoreError::Validation("Evaluated payload missing 'project' object.".to_owned())
        })?;
    let summ = root
        .get("summary")
        .and_then(Value::as_object)
        .ok_or_else(|| {
            CoreError::Validation("Evaluated payload missing 'summary' object.".to_owned())
        })?;
    let stages = root
        .get("stages")
        .and_then(Value::as_array)
        .ok_or_else(|| {
            CoreError::Validation("Evaluated payload missing 'stages' array.".to_owned())
        })?;

    let is_rtl = proj.get("is_rtl").and_then(Value::as_bool).unwrap_or(false);
    let cur_dec = proj
        .get("currency_decimals")
        .and_then(Value::as_i64)
        .unwrap_or(2)
        .clamp(0, 6) as i32;
    let calc_dec = proj
        .get("calc_decimals")
        .and_then(Value::as_i64)
        .unwrap_or(i64::from(cur_dec))
        .clamp(0, 6) as i32;

    let item_name = proj
        .get("item_name")
        .and_then(Value::as_str)
        .unwrap_or("Rate Build-Up");
    let target_currency = proj
        .get("target_currency")
        .and_then(Value::as_str)
        .unwrap_or("USD");
    let item_unit = proj
        .get("item_unit")
        .and_then(Value::as_str)
        .unwrap_or("unit");
    let analysis_qty = match proj
        .get("analysis_quantity_exact")
        .or_else(|| proj.get("analysis_quantity"))
    {
        Some(v) => parse_decimal_value(v, "project.analysis_quantity")?,
        None => Decimal::ONE,
    };
    let eng_to_boq = match proj
        .get("engineering_to_boq_factor_exact")
        .or_else(|| proj.get("engineering_to_boq_factor"))
    {
        Some(v) => parse_decimal_value(v, "project.engineering_to_boq_factor")?,
        None => Decimal::ONE,
    };

    let banner_fmt = Format::new()
        .set_bold()
        .set_font_size(13.0)
        .set_font_color(Color::RGB(0xFAF8F5))
        .set_background_color(Color::RGB(0x11100E))
        .set_align(FormatAlign::VerticalCenter);
    let th_fmt = Format::new()
        .set_bold()
        .set_font_color(Color::RGB(0xFAF8F5))
        .set_background_color(Color::RGB(0x24211D))
        .set_border(FormatBorder::Thin);
    let txt_fmt = Format::new().set_border(FormatBorder::Thin);
    let input_num_fmt = Format::new()
        .set_font_color(Color::RGB(0x0044CC))
        .set_num_format("0.000000")
        .set_border(FormatBorder::Thin);
    let pct_fmt = Format::new()
        .set_font_color(Color::RGB(0x0044CC))
        .set_num_format("0.00%")
        .set_border(FormatBorder::Thin);
    let money_calc_fmt = Format::new()
        .set_num_format(money_format_string(calc_dec))
        .set_border(FormatBorder::Thin);
    let money_cur_tot_fmt = Format::new()
        .set_bold()
        .set_background_color(Color::RGB(0xF3EFEA))
        .set_num_format(money_format_string(cur_dec))
        .set_border(FormatBorder::Thin);
    let money_calc_tot_fmt = Format::new()
        .set_bold()
        .set_background_color(Color::RGB(0xF3EFEA))
        .set_num_format(money_format_string(calc_dec))
        .set_border(FormatBorder::Thin);
    let tot_lbl_fmt = Format::new()
        .set_bold()
        .set_background_color(Color::RGB(0xF3EFEA))
        .set_border(FormatBorder::Thin);

    let mut workbook = Workbook::new();
    let sheet_title = if is_rtl {
        "بطاقة بناء السعر"
    } else {
        "Rate Build-Up"
    };
    let ws = workbook.add_worksheet();
    ws.set_name(sheet_title)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    if is_rtl {
        ws.set_right_to_left(true);
    }

    let widths = [16.0, 38.0, 14.0, 16.0, 16.0, 12.0, 12.0, 14.0, 18.0, 18.0];
    for (idx, w) in widths.iter().enumerate() {
        ws.set_column_width(idx as u16, *w)
            .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    }

    // Row 1 (0-indexed 0): Executive Banner
    ws.write_string_with_format(
        0,
        0,
        sanitize_cell_text(&format!(
            "CostAnatomy v0.0.1 - {item_name} ({target_currency}/{item_unit})"
        )),
        &banner_fmt,
    )
    .map_err(|e| CoreError::Xlsx(e.to_string()))?;

    // Row 2 (0-indexed 1): Editable BOQ Quantity & Engineering Factor
    ws.write_string_with_format(1, 0, "BOQ Quantity", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    ws.write_number_with_format(1, 1, money_dec_to_f64(analysis_qty), &input_num_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    ws.write_string_with_format(1, 2, "Eng-to-BOQ Factor", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    ws.write_number_with_format(1, 3, money_dec_to_f64(eng_to_boq), &input_num_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    let qty_cell = "$B$2";
    let eng_cell = "$D$2";

    // Row 4 (0-indexed 3): Table Header
    let headers = [
        "ID",
        "Line Item",
        "Cost Basis",
        "Gross Qty / Basis",
        "Raw Rate",
        "Disc %",
        "Input Tax %",
        "FX Rate",
        "Cost (Target)",
        "Cumulative Net",
    ];
    for (c, h) in headers.iter().enumerate() {
        ws.write_string_with_format(3, c as u16, *h, &th_fmt)
            .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    }

    let mut cur_row: u32 = 4;
    let mut stage_net_cells: Vec<String> = Vec::new();
    let mut prev_cum_cell: Option<String> = None;
    let mut stage_rec_tax_cells: Vec<String> = Vec::new();
    let mut uncovered_emb_rec_cells: Vec<String> = Vec::new();
    let mut has_cum_rec_stage_tax = false;

    for st_val in stages {
        let Some(st) = st_val.as_object() else {
            continue;
        };
        let sid = st.get("id").and_then(Value::as_str).unwrap_or("stage");
        let sname = st.get("name").and_then(Value::as_str).unwrap_or(sid);
        let comps = st.get("components").and_then(Value::as_array);

        let mut comp_cost_cells: Vec<String> = Vec::new();
        let mut comp_emb_rec_exprs: Vec<String> = Vec::new();

        if let Some(comp_arr) = comps {
            for c_val in comp_arr {
                let Some(comp) = c_val.as_object() else {
                    continue;
                };
                let r1 = cur_row.saturating_add(1);
                let cid = comp.get("id").and_then(Value::as_str).unwrap_or("comp");
                let cname = comp.get("name").and_then(Value::as_str).unwrap_or(cid);
                let cbasis = comp
                    .get("cost_basis")
                    .and_then(Value::as_str)
                    .unwrap_or("per_unit");
                let raw_qty = comp
                    .get("raw_quantity_input")
                    .map(|v| parse_decimal_value(v, "raw_quantity_input"))
                    .transpose()?
                    .unwrap_or(Decimal::ONE);
                let conv_mult = comp
                    .get("conversion_multiplier")
                    .map(|v| parse_decimal_value(v, "conversion_multiplier"))
                    .transpose()?
                    .unwrap_or(Decimal::ONE);
                let loss_mult = comp
                    .get("loss_multiplier_exact")
                    .or_else(|| comp.get("loss_multiplier"))
                    .map(|v| parse_decimal_value(v, "loss_multiplier"))
                    .transpose()?
                    .unwrap_or(Decimal::ONE);
                let raw_uc = comp
                    .get("raw_unit_cost_exact")
                    .or_else(|| comp.get("raw_unit_cost_input"))
                    .map(|v| parse_decimal_value(v, "raw_unit_cost"))
                    .transpose()?
                    .unwrap_or(Decimal::ZERO);
                let disc_pct = comp
                    .get("commercial_discount_pct")
                    .map(|v| parse_decimal_value(v, "commercial_discount_pct"))
                    .transpose()?
                    .unwrap_or(Decimal::ZERO);
                let inc_tax_pct = comp
                    .get("includes_tax_pct")
                    .map(|v| parse_decimal_value(v, "includes_tax_pct"))
                    .transpose()?
                    .unwrap_or(Decimal::ZERO);
                let tax_rec = comp
                    .get("tax_recoverable")
                    .and_then(Value::as_bool)
                    .unwrap_or(true);
                let fx_rate = comp
                    .get("fx_rate_exact")
                    .or_else(|| comp.get("fx_rate"))
                    .map(|v| parse_decimal_value(v, "fx_rate"))
                    .transpose()?
                    .unwrap_or(Decimal::ONE);
                let cached_cost = comp
                    .get("cost_target_exact")
                    .or_else(|| comp.get("cost_target"))
                    .map(|v| parse_decimal_value(v, "cost_target"))
                    .transpose()?
                    .unwrap_or(Decimal::ZERO);

                let factor_qty = raw_qty
                    .checked_mul(conv_mult)
                    .and_then(|v| v.checked_mul(loss_mult))
                    .unwrap_or(Decimal::ZERO);

                ws.write_string_with_format(cur_row, 0, sanitize_cell_text(cid), &txt_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_string_with_format(cur_row, 1, sanitize_cell_text(cname), &txt_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_string_with_format(cur_row, 2, sanitize_cell_text(cbasis), &txt_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_number_with_format(
                    cur_row,
                    3,
                    money_dec_to_f64(factor_qty),
                    &input_num_fmt,
                )
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_number_with_format(cur_row, 4, money_dec_to_f64(raw_uc), &input_num_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_number_with_format(cur_row, 5, money_dec_to_f64(disc_pct), &pct_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_number_with_format(cur_row, 6, money_dec_to_f64(inc_tax_pct), &pct_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_number_with_format(cur_row, 7, money_dec_to_f64(fx_rate), &input_num_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;

                let q_expr = if cbasis == "lump_sum_amortized" {
                    format!("(D{r1}/{qty_cell})")
                } else {
                    format!("D{r1}")
                };
                let f_str = if tax_rec {
                    format!("=ROUND(({q_expr}*E{r1}*(1-F{r1})*H{r1})/(1+G{r1}),{calc_dec})")
                } else {
                    format!("=ROUND({q_expr}*E{r1}*(1-F{r1})*H{r1},{calc_dec})")
                };
                ws.write_formula_with_format(
                    cur_row,
                    8,
                    Formula::new(&f_str).set_result(q_dec(cached_cost, calc_dec).to_string()),
                    &money_calc_fmt,
                )
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;

                let cost_ref = format!("{}{r1}", col_letter(8));
                comp_cost_cells.push(cost_ref);
                if tax_rec && inc_tax_pct > Decimal::ZERO {
                    comp_emb_rec_exprs.push(format!(
                        "ROUND(({q_expr}*E{r1}*(1-F{r1})*G{r1}*H{r1})/(1+G{r1}),{calc_dec})"
                    ));
                }
                cur_row = cur_row.saturating_add(1);
            }
        }

        // Stage Direct Subtotal row
        let st_dir_r1 = cur_row.saturating_add(1);
        let st_dir_cached = st
            .get("stage_direct_cost")
            .map(|v| parse_decimal_value(v, "stage_direct_cost"))
            .transpose()?
            .unwrap_or(Decimal::ZERO);
        ws.write_string_with_format(cur_row, 0, sanitize_cell_text(sid), &tot_lbl_fmt)
            .map_err(|e| CoreError::Xlsx(e.to_string()))?;
        ws.write_string_with_format(
            cur_row,
            1,
            sanitize_cell_text(&format!("{sname} - Direct Subtotal")),
            &tot_lbl_fmt,
        )
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
        let st_dir_f = format!("=ROUND({},{calc_dec})", chunked_sum_expr(&comp_cost_cells));
        ws.write_formula_with_format(
            cur_row,
            8,
            Formula::new(&st_dir_f).set_result(q_dec(st_dir_cached, calc_dec).to_string()),
            &money_calc_tot_fmt,
        )
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
        let st_dir_cell = format!("I{st_dir_r1}");
        cur_row = cur_row.saturating_add(1);

        // Percentage Adders
        let mut adder_cells: Vec<String> = Vec::new();
        if let Some(adders) = st.get("percentage_adders").and_then(Value::as_array) {
            for ad_val in adders {
                let Some(ad) = ad_val.as_object() else {
                    continue;
                };
                let r1 = cur_row.saturating_add(1);
                let aname = ad.get("name").and_then(Value::as_str).unwrap_or("Adder");
                let basis = ad
                    .get("basis")
                    .and_then(Value::as_str)
                    .unwrap_or("stage_direct");
                let pct = ad
                    .get("pct")
                    .map(|v| parse_decimal_value(v, "adder.pct"))
                    .transpose()?
                    .unwrap_or(Decimal::ZERO);
                let cached_amt = ad
                    .get("amount_target_exact")
                    .or_else(|| ad.get("amount_target"))
                    .map(|v| parse_decimal_value(v, "adder.amount_target"))
                    .transpose()?
                    .unwrap_or(Decimal::ZERO);

                ws.write_string_with_format(cur_row, 0, "adder", &txt_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_string_with_format(cur_row, 1, sanitize_cell_text(aname), &txt_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_string_with_format(cur_row, 2, sanitize_cell_text(basis), &txt_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_number_with_format(cur_row, 5, money_dec_to_f64(pct), &pct_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;

                let base_expr = if basis == "stage_direct" {
                    st_dir_cell.clone()
                } else if basis == "stage_total" {
                    let mut refs = vec![st_dir_cell.clone()];
                    refs.extend(adder_cells.iter().cloned());
                    chunked_sum_expr(&refs)
                } else {
                    let mut refs = Vec::new();
                    if let Some(pc) = &prev_cum_cell {
                        refs.push(pc.clone());
                    }
                    refs.push(st_dir_cell.clone());
                    refs.extend(adder_cells.iter().cloned());
                    chunked_sum_expr(&refs)
                };
                let ad_f = format!("=ROUND(({base_expr})*F{r1},{calc_dec})");
                ws.write_formula_with_format(
                    cur_row,
                    8,
                    Formula::new(&ad_f).set_result(q_dec(cached_amt, calc_dec).to_string()),
                    &money_calc_fmt,
                )
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                adder_cells.push(format!("I{r1}"));
                cur_row = cur_row.saturating_add(1);
            }
        }

        // Stage Margin
        let mut margin_cell: Option<String> = None;
        if let Some(m_obj) = st.get("margin").and_then(Value::as_object) {
            let r1 = cur_row.saturating_add(1);
            let mlabel = m_obj
                .get("label")
                .and_then(Value::as_str)
                .unwrap_or("Margin");
            let mmode = m_obj
                .get("mode")
                .and_then(Value::as_str)
                .unwrap_or("markup");
            let mbasis = m_obj
                .get("basis")
                .and_then(Value::as_str)
                .unwrap_or("cumulative_cost");
            let mpct = m_obj
                .get("pct")
                .map(|v| parse_decimal_value(v, "margin.pct"))
                .transpose()?
                .unwrap_or(Decimal::ZERO);
            let cached_m = m_obj
                .get("amount_target_exact")
                .or_else(|| m_obj.get("amount_target"))
                .map(|v| parse_decimal_value(v, "margin.amount_target"))
                .transpose()?
                .unwrap_or(Decimal::ZERO);

            ws.write_string_with_format(cur_row, 0, sanitize_cell_text(mmode), &txt_fmt)
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;
            ws.write_string_with_format(cur_row, 1, sanitize_cell_text(mlabel), &txt_fmt)
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;
            ws.write_string_with_format(cur_row, 2, sanitize_cell_text(mbasis), &txt_fmt)
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;
            ws.write_number_with_format(cur_row, 5, money_dec_to_f64(mpct), &pct_fmt)
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;

            let mbase_expr = if mbasis == "stage_direct" {
                st_dir_cell.clone()
            } else if mbasis == "stage_total" {
                let mut refs = vec![st_dir_cell.clone()];
                refs.extend(adder_cells.iter().cloned());
                chunked_sum_expr(&refs)
            } else {
                let mut refs = Vec::new();
                if let Some(pc) = &prev_cum_cell {
                    refs.push(pc.clone());
                }
                refs.push(st_dir_cell.clone());
                refs.extend(adder_cells.iter().cloned());
                chunked_sum_expr(&refs)
            };
            let m_f = if mmode == "margin" {
                format!("=ROUND((({mbase_expr})/(1-F{r1}))-({mbase_expr}),{calc_dec})")
            } else {
                format!("=ROUND(({mbase_expr})*F{r1},{calc_dec})")
            };
            ws.write_formula_with_format(
                cur_row,
                8,
                Formula::new(&m_f).set_result(q_dec(cached_m, calc_dec).to_string()),
                &money_calc_fmt,
            )
            .map_err(|e| CoreError::Xlsx(e.to_string()))?;
            margin_cell = Some(format!("I{r1}"));
            cur_row = cur_row.saturating_add(1);
        }

        // Stage Taxes
        let mut non_rec_tax_cells: Vec<String> = Vec::new();
        let mut stage_has_own_rec_tax = false;
        let tax_list: Vec<&Value> = if let Some(arr) = st.get("taxes").and_then(Value::as_array) {
            arr.iter().collect()
        } else if let Some(single) = st.get("tax") {
            if single.is_object() {
                vec![single]
            } else {
                Vec::new()
            }
        } else {
            Vec::new()
        };

        for tx_val in tax_list {
            let Some(tx) = tx_val.as_object() else {
                continue;
            };
            let r1 = cur_row.saturating_add(1);
            let tname = tx.get("name").and_then(Value::as_str).unwrap_or("Tax");
            let tbasis = tx
                .get("basis")
                .and_then(Value::as_str)
                .unwrap_or("cumulative_cost");
            let trec = tx
                .get("recoverable")
                .and_then(Value::as_bool)
                .unwrap_or(true);
            let tpct = tx
                .get("pct")
                .map(|v| parse_decimal_value(v, "tax.pct"))
                .transpose()?
                .unwrap_or(Decimal::ZERO);
            let cached_t = tx
                .get("amount_target_exact")
                .or_else(|| tx.get("amount_target"))
                .map(|v| parse_decimal_value(v, "tax.amount_target"))
                .transpose()?
                .unwrap_or(Decimal::ZERO);

            if trec {
                stage_has_own_rec_tax = true;
                if tbasis == "cumulative_cost" {
                    has_cum_rec_stage_tax = true;
                }
            }

            ws.write_string_with_format(
                cur_row,
                0,
                if trec {
                    "tax_recoverable"
                } else {
                    "tax_non_rec"
                },
                &txt_fmt,
            )
            .map_err(|e| CoreError::Xlsx(e.to_string()))?;
            ws.write_string_with_format(cur_row, 1, sanitize_cell_text(tname), &txt_fmt)
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;
            ws.write_string_with_format(cur_row, 2, sanitize_cell_text(tbasis), &txt_fmt)
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;
            ws.write_number_with_format(cur_row, 5, money_dec_to_f64(tpct), &pct_fmt)
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;

            let tbase_expr = if tbasis == "stage_direct" {
                st_dir_cell.clone()
            } else if tbasis == "stage_total" {
                let mut refs = vec![st_dir_cell.clone()];
                refs.extend(adder_cells.iter().cloned());
                if let Some(mc) = &margin_cell {
                    refs.push(mc.clone());
                }
                refs.extend(non_rec_tax_cells.iter().cloned());
                chunked_sum_expr(&refs)
            } else {
                let mut refs = Vec::new();
                if let Some(pc) = &prev_cum_cell {
                    refs.push(pc.clone());
                }
                refs.push(st_dir_cell.clone());
                refs.extend(adder_cells.iter().cloned());
                if let Some(mc) = &margin_cell {
                    refs.push(mc.clone());
                }
                refs.extend(non_rec_tax_cells.iter().cloned());
                chunked_sum_expr(&refs)
            };
            let tx_f = format!("=ROUND(({tbase_expr})*F{r1},{calc_dec})");
            ws.write_formula_with_format(
                cur_row,
                8,
                Formula::new(&tx_f).set_result(q_dec(cached_t, calc_dec).to_string()),
                &money_calc_fmt,
            )
            .map_err(|e| CoreError::Xlsx(e.to_string()))?;
            if trec {
                stage_rec_tax_cells.push(format!("I{r1}"));
            } else {
                non_rec_tax_cells.push(format!("I{r1}"));
            }
            cur_row = cur_row.saturating_add(1);
        }

        if !stage_has_own_rec_tax && !comp_emb_rec_exprs.is_empty() {
            for emb_chunk in comp_emb_rec_exprs.chunks(100) {
                let r1 = cur_row.saturating_add(1);
                ws.write_string_with_format(cur_row, 0, "emb_rec_vat", &txt_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                ws.write_string_with_format(
                    cur_row,
                    1,
                    sanitize_cell_text(&format!("{sname} - Uncovered Input VAT")),
                    &txt_fmt,
                )
                .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                let emb_f = format!("=ROUND({},{calc_dec})", emb_chunk.join("+"));
                ws.write_formula_with_format(cur_row, 8, Formula::new(&emb_f), &money_calc_fmt)
                    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
                uncovered_emb_rec_cells.push(format!("I{r1}"));
                cur_row = cur_row.saturating_add(1);
            }
        }

        // Stage Net Addition row
        let st_net_r1 = cur_row.saturating_add(1);
        let st_net_cached = st
            .get("stage_net_addition_exact")
            .or_else(|| st.get("stage_net_addition"))
            .map(|v| parse_decimal_value(v, "stage_net_addition"))
            .transpose()?
            .unwrap_or(Decimal::ZERO);
        let st_cum_cached = st
            .get("cumulative_net_cost_exact")
            .or_else(|| st.get("cumulative_net_cost"))
            .map(|v| parse_decimal_value(v, "cumulative_net_cost"))
            .transpose()?
            .unwrap_or(st_net_cached);
        let mut net_refs = vec![st_dir_cell];
        net_refs.extend(adder_cells);
        if let Some(mc) = margin_cell {
            net_refs.push(mc);
        }
        net_refs.extend(non_rec_tax_cells);
        ws.write_string_with_format(cur_row, 0, sanitize_cell_text(sid), &tot_lbl_fmt)
            .map_err(|e| CoreError::Xlsx(e.to_string()))?;
        ws.write_string_with_format(
            cur_row,
            1,
            sanitize_cell_text(&format!("{sname} - Stage Net Addition")),
            &tot_lbl_fmt,
        )
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
        ws.write_string_with_format(cur_row, 2, "STAGE_SUBTOTAL", &tot_lbl_fmt)
            .map_err(|e| CoreError::Xlsx(e.to_string()))?;
        let st_net_f = format!("=ROUND({},{calc_dec})", chunked_sum_expr(&net_refs));
        ws.write_formula_with_format(
            cur_row,
            8,
            Formula::new(&st_net_f).set_result(q_dec(st_net_cached, calc_dec).to_string()),
            &money_calc_tot_fmt,
        )
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
        let st_cum_f = match &prev_cum_cell {
            Some(pc) => format!("=ROUND({pc}+I{st_net_r1},{calc_dec})"),
            None => format!("=I{st_net_r1}"),
        };
        ws.write_formula_with_format(
            cur_row,
            9,
            Formula::new(&st_cum_f).set_result(q_dec(st_cum_cached, calc_dec).to_string()),
            &money_calc_tot_fmt,
        )
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
        stage_net_cells.push(format!("I{st_net_r1}"));
        prev_cum_cell = Some(format!("J{st_net_r1}"));
        cur_row = cur_row.saturating_add(1);
    }

    let last_data_r1 = cur_row.max(5);

    // Executive Summary KPI Block (exact named rows for automated LibreOffice Quad-Surface Parity audit)
    cur_row = cur_row.saturating_add(1);
    let net_rate_r1 = cur_row.saturating_add(1);
    let net_cached = summ
        .get("net_unit_rate_exact")
        .or_else(|| summ.get("net_unit_rate_ex_recoverable_tax"))
        .map(|v| parse_decimal_value(v, "net_unit_rate"))
        .transpose()?
        .unwrap_or(Decimal::ZERO);
    ws.write_string_with_format(cur_row, 0, "NET_UNIT_RATE", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    ws.write_string_with_format(cur_row, 1, "Net Direct Cost per BOQ Unit", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    let net_f = if stage_net_cells.len() > 180 {
        format!(
            "=ROUND(SUMIF(C5:C{last_data_r1},\"STAGE_SUBTOTAL\",I5:I{last_data_r1}),{calc_dec})"
        )
    } else {
        format!("=ROUND({},{calc_dec})", chunked_sum_expr(&stage_net_cells))
    };
    ws.write_formula_with_format(
        cur_row,
        8,
        Formula::new(&net_f).set_result(q_dec(net_cached, calc_dec).to_string()),
        &money_calc_tot_fmt,
    )
    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    cur_row = cur_row.saturating_add(1);

    let eng_rate_r1 = cur_row.saturating_add(1);
    let eng_cached = summ
        .get("net_engineering_unit_rate")
        .map(|v| parse_decimal_value(v, "net_engineering_unit_rate"))
        .transpose()?
        .unwrap_or(Decimal::ZERO);
    ws.write_string_with_format(cur_row, 0, "NET_ENG_RATE", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    ws.write_string_with_format(
        cur_row,
        1,
        "Net Direct Cost per Engineering Unit",
        &tot_lbl_fmt,
    )
    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    let eng_f = format!("=IF({eng_cell}=1,ROUND(I{net_rate_r1},{cur_dec}),ROUND(I{net_rate_r1}/{eng_cell},{cur_dec}))");
    ws.write_formula_with_format(
        cur_row,
        8,
        Formula::new(&eng_f).set_result(q_dec(eng_cached, cur_dec).to_string()),
        &money_cur_tot_fmt,
    )
    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    let _ = eng_rate_r1;
    cur_row = cur_row.saturating_add(1);

    let rec_tax_r1 = cur_row.saturating_add(1);
    let rec_cached = summ
        .get("recoverable_tax_per_unit")
        .map(|v| parse_decimal_value(v, "recoverable_tax_per_unit"))
        .transpose()?
        .unwrap_or(Decimal::ZERO);
    let mut rec_refs = stage_rec_tax_cells;
    if !has_cum_rec_stage_tax {
        rec_refs.extend(uncovered_emb_rec_cells);
    }
    ws.write_string_with_format(cur_row, 0, "RECOVERABLE_TAX", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    ws.write_string_with_format(cur_row, 1, "Recoverable VAT per BOQ Unit", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    let rec_f = if rec_refs.len() > 180 {
        if has_cum_rec_stage_tax {
            format!(
                "=ROUND(SUMIF(A5:A{last_data_r1},\"tax_recoverable\",I5:I{last_data_r1}),{calc_dec})"
            )
        } else {
            format!(
                "=ROUND(SUMIF(A5:A{last_data_r1},\"tax_recoverable\",I5:I{last_data_r1})+SUMIF(A5:A{last_data_r1},\"emb_rec_vat\",I5:I{last_data_r1}),{calc_dec})"
            )
        }
    } else {
        format!("=ROUND({},{calc_dec})", chunked_sum_expr(&rec_refs))
    };
    ws.write_formula_with_format(
        cur_row,
        8,
        Formula::new(&rec_f).set_result(q_dec(rec_cached, calc_dec).to_string()),
        &money_calc_tot_fmt,
    )
    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    cur_row = cur_row.saturating_add(1);

    let gross_rate_r1 = cur_row.saturating_add(1);
    let gross_cached = summ
        .get("gross_unit_rate_incl_tax")
        .map(|v| parse_decimal_value(v, "gross_unit_rate_incl_tax"))
        .transpose()?
        .unwrap_or(Decimal::ZERO);
    ws.write_string_with_format(cur_row, 0, "GROSS_UNIT_RATE", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    ws.write_string_with_format(cur_row, 1, "Gross Cash Outlay per BOQ Unit", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    let gross_f = format!("=ROUND(I{net_rate_r1}+I{rec_tax_r1},{calc_dec})");
    ws.write_formula_with_format(
        cur_row,
        8,
        Formula::new(&gross_f).set_result(q_dec(gross_cached, calc_dec).to_string()),
        &money_calc_tot_fmt,
    )
    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    cur_row = cur_row.saturating_add(1);

    let tot_proj_cached = summ
        .get("total_project_net_cost")
        .map(|v| parse_decimal_value(v, "total_project_net_cost"))
        .transpose()?
        .unwrap_or(Decimal::ZERO);
    ws.write_string_with_format(cur_row, 0, "TOTAL_PROJECT_NET", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    ws.write_string_with_format(cur_row, 1, "Total Project Net Direct Cost", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    let tot_proj_f = format!("=ROUND(I{net_rate_r1}*{qty_cell},{cur_dec})");
    ws.write_formula_with_format(
        cur_row,
        8,
        Formula::new(&tot_proj_f).set_result(q_dec(tot_proj_cached, cur_dec).to_string()),
        &money_cur_tot_fmt,
    )
    .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    cur_row = cur_row.saturating_add(1);

    let tot_gross_cached = summ
        .get("total_project_gross_cost")
        .map(|v| parse_decimal_value(v, "total_project_gross_cost"))
        .transpose()?
        .unwrap_or(Decimal::ZERO);
    ws.write_string_with_format(cur_row, 0, "TOTAL_PROJECT_GROSS", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    ws.write_string_with_format(cur_row, 1, "Total Project Gross Cash Outlay", &tot_lbl_fmt)
        .map_err(|e| CoreError::Xlsx(e.to_string()))?;
    let tot_gross_f = format!("=ROUND(I{gross_rate_r1}*{qty_cell},{cur_dec})");
    ws.write_formula_with_format(
        cur_row,
        8,
        Formula::new(&tot_gross_f).set_result(q_dec(tot_gross_cached, cur_dec).to_string()),
        &money_cur_tot_fmt,
    )
    .map_err(|e| CoreError::Xlsx(e.to_string()))?;

    workbook
        .save_to_buffer()
        .map_err(|e| CoreError::Xlsx(e.to_string()))
}
