use egg_stitch::run::run_with_flags;
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// Runs the search with the given command-line flags, returning the `RunResult` as JSON.
#[pyfunction]
fn compress(py: Python<'_>, programs: Vec<String>, rules: &str, flags: Vec<String>) -> PyResult<String> {
    py.detach(|| run_with_flags(programs, rules, flags)).map_err(|e| PyValueError::new_err(format!("{e:#}")))
}

/// The compiled half of the `estitch` package.
#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(compress, m)?)
}
