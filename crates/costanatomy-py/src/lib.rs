#![deny(
    clippy::unwrap_used,
    clippy::expect_used,
    clippy::todo,
    clippy::unimplemented,
    clippy::indexing_slicing
)]

//! Thin PyO3 `cdylib` bridge over `costanatomy-core`.
//!
//! Releases the Python GIL via `py.detach(...)` around all CPU-bound fixed-point
//! math and OOXML generation, keeps `panic = "unwind"`, and exports `PanicException`
//! so `costanatomy/_backend.py` catches any unexpected unwind safely.

use costanatomy_core::{
    compute_fast_analytics_json as core_fast_analytics,
    evaluate_cost_graph_json as core_evaluate_graph,
    render_rate_buildup_xlsx_bytes as core_render_xlsx, CoreError, CORE_VERSION,
};
use pyo3::exceptions::{PyRuntimeError, PyValueError};
use pyo3::prelude::*;

fn map_core_err(err: CoreError) -> PyErr {
    match err {
        CoreError::Validation(msg) => PyValueError::new_err(msg),
        CoreError::Xlsx(msg) => PyRuntimeError::new_err(msg),
    }
}

#[pyfunction]
fn core_version() -> &'static str {
    CORE_VERSION
}

#[pyfunction]
#[pyo3(signature = (graph_json, include_sensitivity=true))]
fn evaluate_cost_graph_json(
    py: Python<'_>,
    graph_json: &[u8],
    include_sensitivity: bool,
) -> PyResult<String> {
    let payload = graph_json.to_vec();
    py.detach(move || core_evaluate_graph(&payload, include_sensitivity).map_err(map_core_err))
}

#[pyfunction]
#[pyo3(signature = (graph_json, include_sensitivity=true))]
fn compute_fast_analytics_json(
    py: Python<'_>,
    graph_json: &[u8],
    include_sensitivity: bool,
) -> PyResult<String> {
    let payload = graph_json.to_vec();
    py.detach(move || core_fast_analytics(&payload, include_sensitivity).map_err(map_core_err))
}

#[pyfunction]
fn render_rate_buildup_xlsx_bytes(py: Python<'_>, evaluated_json: &[u8]) -> PyResult<Vec<u8>> {
    let payload = evaluated_json.to_vec();
    py.detach(move || core_render_xlsx(&payload).map_err(map_core_err))
}

#[pymodule(gil_used = true)]
fn costanatomy_native(py: Python<'_>, m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add("__version__", CORE_VERSION)?;
    m.add(
        "PanicException",
        py.get_type::<pyo3::panic::PanicException>(),
    )?;
    m.add_function(wrap_pyfunction!(core_version, m)?)?;
    m.add_function(wrap_pyfunction!(evaluate_cost_graph_json, m)?)?;
    m.add_function(wrap_pyfunction!(compute_fast_analytics_json, m)?)?;
    m.add_function(wrap_pyfunction!(render_rate_buildup_xlsx_bytes, m)?)?;
    Ok(())
}
