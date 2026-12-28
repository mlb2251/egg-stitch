use anyhow::Context;
use clap::Parser;
use egg_stitch::{Args, logging::log_to_stdout, run::run};

/// Runs the search described by the command line, writing JSON to `--output` if given.
fn main() -> anyhow::Result<()> {
    log_to_stdout();
    let mut args = Args::parse();
    args.normalize()?;
    let result = run(&args)?;
    if let Some(output_path) = &args.output {
        let json = serde_json::to_string_pretty(&result)?;
        std::fs::write(output_path, json).with_context(|| format!("writing {output_path}"))?;
    }
    Ok(())
}
