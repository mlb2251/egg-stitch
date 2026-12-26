use clap::Parser;
use egg_stitch::{Args, run::run};

/// Runs the search described by the command line, writing JSON to `--output` if given.
fn main() {
    let mut args = Args::parse();
    args.normalize();
    let result = run(&args);
    if let Some(output_path) = &args.output {
        let json = serde_json::to_string_pretty(&result).expect("Failed to serialize result");
        std::fs::write(output_path, json).expect("Failed to write output file");
    }
}
