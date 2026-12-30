use std::time::{Instant, SystemTime, UNIX_EPOCH};

use anyhow::{Context, anyhow};
use clap::Parser;

use crate::lang::{LambdaCalc, LanguageFamily, Op, OpChildren, OpDB, StitchOp, TypeScript};
use crate::results::RunResult;
use crate::{Args, LanguageChoice, SearchKind, io, multiple_step_search};

/// Runs the multi-abstraction search described by `args` over the files it names.
/// `args` must already be normalized.
pub fn run(args: &Args) -> anyhow::Result<RunResult> {
    let programs = io::read_programs(&args.input)?;
    let rules = args.rules.as_ref().map(|path| std::fs::read_to_string(path).with_context(|| format!("reading {path}"))).transpose()?;
    Ok(RunResult {
        input_file: Some(args.input.clone()),
        rules_file: args.rules.clone(),
        ..run_in_memory(programs, rules.as_deref().unwrap_or(""), args)?
    })
}

/// `run` over the given programs and the text of a rules file, ignoring
/// `args.input` and `args.rules`.
pub fn run_in_memory(programs: Vec<String>, rules: &str, args: &Args) -> anyhow::Result<RunResult> {
    // LambdaCalc and OpChildrenDb get `OpDB<Op>` so `$n` parses as a real De
    // Bruijn variable (the fv analysis and the body-ban need that). Plain
    // OpChildren keeps `Op`: without DB-var leaves there are no free variables
    // to track.
    match args.language {
        LanguageChoice::OpChildren => run_with::<OpChildren, Op>(programs, rules, args),
        LanguageChoice::OpChildrenDb => run_with::<OpChildren, OpDB<Op>>(programs, rules, args),
        LanguageChoice::LambdaCalc => run_with::<LambdaCalc, OpDB<Op>>(programs, rules, args),
        LanguageChoice::TypeScript => run_with::<TypeScript, OpDB<Op>>(programs, rules, args),
    }
}

/// `run_in_memory` with the arguments given as command-line flags, returning the
/// result as JSON.
pub fn run_with_flags(programs: Vec<String>, rules: &str, flags: Vec<String>) -> anyhow::Result<String> {
    let mut args = Args::try_parse_from(std::iter::once("estitch".to_string()).chain(flags)).map_err(|e| anyhow!("{e}"))?;
    args.normalize()?;
    Ok(serde_json::to_string(&run_in_memory(programs, rules, &args)?)?)
}

/// `run_in_memory`, specialised to the language family `F` and the leaf-Op `O`.
fn run_with<F: LanguageFamily, O: StitchOp>(original_programs: Vec<String>, rules: &str, args: &Args) -> anyhow::Result<RunResult> {
    let start = Instant::now();
    let rules: Vec<io::Rule<F, O>> = io::parse(rules).context("parsing rules")?;
    // The search re-parses this, but can't report an error.
    if let Some(follow) = &args.follow {
        F::parse_follow_pattern::<O>(follow)?;
    }
    let (data, initial_cost) = io::load_egraph::<F, O>(&original_programs, &rules, args.only_use_dsrs_at_start, args.weights, args.iter_limit, args.node_limit)?;
    log::info!("load_egraph took {:.3}s", start.elapsed().as_secs_f64());
    let (library, cost_after_rewrites, cost_at_end_of_each_iter, final_rewritten, heap_sizes_at_end, search_ends) = multiple_step_search::<F, O>(data, &rules, args);
    let final_cost = cost_at_end_of_each_iter.as_ref().and_then(|v| v.last().copied());
    Ok(RunResult {
        timestamp: SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0),
        search: match args.search {
            SearchKind::Smc => "smc",
            SearchKind::BestFirst => "best-first",
        }
        .to_string(),
        input_file: None,
        rules_file: None,
        elapsed_secs: start.elapsed().as_secs_f64(),
        initial_cost,
        cost_after_rewrites,
        cost_at_end_of_each_iter,
        final_cost,
        compression_ratio: final_cost.map(|fc| cost_after_rewrites as f64 / fc as f64),
        heap_sizes_at_end,
        rewritten_programs: final_rewritten.unwrap_or_else(|| original_programs.clone()),
        original_programs,
        library,
        iteration_times: search_ends.into_iter().map(|t| t.duration_since(start).as_secs_f64()).collect(),
    })
}
