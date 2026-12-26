use anyhow::anyhow;
use clap::Parser;
use egg_stitch::{Args, run::run_in_memory};
use pyo3::exceptions::PyValueError;
use pyo3::prelude::*;

/// Runs the search with the given command-line flags, returning the `RunResult` as JSON.
#[pyfunction]
fn compress(py: Python<'_>, programs: Vec<String>, rules: &str, flags: Vec<String>) -> PyResult<String> {
    py.detach(|| {
        let mut args = Args::try_parse_from(std::iter::once("estitch".to_string()).chain(flags)).map_err(|e| anyhow!("{e}"))?;
        args.normalize()?;
        Ok(serde_json::to_string(&run_in_memory(programs, rules, &args)?)?)
    })
    .map_err(|e: anyhow::Error| PyValueError::new_err(format!("{e:#}")))
}

/// The compiled half of the `estitch` package.
#[pymodule]
fn _core(m: &Bound<'_, PyModule>) -> PyResult<()> {
    m.add_function(wrap_pyfunction!(compress, m)?)
}
