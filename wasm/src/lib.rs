use egg_stitch::run::run_with_flags;
use wasm_bindgen::prelude::*;

/// Runs the search with the given command-line flags, returning the `RunResult` as JSON.
#[wasm_bindgen]
pub fn compress(programs: Vec<String>, rules: &str, flags: Vec<String>) -> Result<String, JsError> {
    run_with_flags(programs, rules, flags).map_err(|e| JsError::new(&format!("{e:#}")))
}
