//! Bad user input comes back as an error rather than a panic.

use clap::Parser;
use egg_stitch::{Args, run::run_in_memory};

/// Runs a small best-first search with extra flags, returning the error message.
fn error(program: &str, rules: &str, flags: &[&str]) -> String {
    let mut args = Args::parse_from(["egg-stitch", "--search", "best-first", "--language", "lambda-calc"].iter().chain(flags));
    let result = args.normalize().and_then(|()| run_in_memory(vec![program.to_string()], rules, &args));
    format!("{:#}", result.err().expect("run should fail"))
}

#[test]
fn malformed_inputs_are_errors() {
    assert!(error("(lam a b)", "", &[]).contains("lam expects 1 arg"));
    assert!(error("(f a)", "no arrow: (f a)", &[]).contains("missing arrow"));
    assert!(error("(f a)", "", &["--follow", "(lam a b)"]).contains("lam expects 1 arg"));
}

#[test]
fn invalid_flag_combinations_are_errors() {
    assert!(error("(f a)", "", &["--time-limit=-1"]).contains("--time-limit"));
    assert!(error("(f a)", "", &["--compression-limit", "2", "--num-abstractions", "2"]).contains("--compression-limit"));
    assert!(error("(f a)", "", &["--max-match-set", "1"]).contains("--decompose-min-rows"));
}

#[test]
fn smc_requires_steps_and_temperature() {
    let parse = |flags: &[&str]| Args::parse_from(["egg-stitch", "--search", "smc"].iter().chain(flags)).normalize();
    assert!(parse(&["--temperature", "1"]).is_err());
    assert!(parse(&["--num-steps", "1"]).is_err());
    assert!(parse(&["--num-steps", "1", "--temperature", "0"]).is_err());
    assert!(parse(&["--num-steps", "1", "--temperature", "1"]).is_ok());
}
