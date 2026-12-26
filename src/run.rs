use std::time::{Instant, SystemTime, UNIX_EPOCH};

use crate::lang::{LambdaCalc, LanguageFamily, Op, OpChildren, OpDB, StitchOp, TypeScript};
use crate::results::RunResult;
use crate::{Args, LanguageChoice, SearchKind, io, multiple_step_search};

/// Loads the corpus and runs the multi-abstraction search described by `args`,
/// which must already be normalized.
pub fn run(args: &Args) -> RunResult {
    // LambdaCalc and OpChildrenDb get `OpDB<Op>` so `$n` parses as a real De
    // Bruijn variable (the fv analysis and the body-ban need that). Plain
    // OpChildren keeps `Op`: without DB-var leaves there are no free variables
    // to track.
    match args.language {
        LanguageChoice::OpChildren => run_with::<OpChildren, Op>(args),
        LanguageChoice::OpChildrenDb => run_with::<OpChildren, OpDB<Op>>(args),
        LanguageChoice::LambdaCalc => run_with::<LambdaCalc, OpDB<Op>>(args),
        LanguageChoice::TypeScript => run_with::<TypeScript, OpDB<Op>>(args),
    }
}

/// `run`, specialised to the language family `F` and the leaf-Op `O`.
fn run_with<F: LanguageFamily, O: StitchOp>(args: &Args) -> RunResult {
    let start = Instant::now();
    let (data, initial_cost, original_programs) = io::load_egraph::<F, O>(&args.input, args.rules.as_deref(), args.only_use_dsrs_at_start, args.weights, args.iter_limit, args.node_limit);
    println!("load_egraph took {:.3}s", start.elapsed().as_secs_f64());
    let (library, cost_after_rewrites, cost_at_end_of_each_iter, final_rewritten, heap_sizes_at_end, search_ends) = multiple_step_search::<F, O>(data, args);
    let final_cost = cost_at_end_of_each_iter.as_ref().and_then(|v| v.last().copied());
    RunResult {
        timestamp: SystemTime::now().duration_since(UNIX_EPOCH).map(|d| d.as_secs_f64()).unwrap_or(0.0),
        search: match args.search {
            SearchKind::Smc => "smc",
            SearchKind::BestFirst => "best-first",
        }
        .to_string(),
        input_file: args.input.clone(),
        rules_file: args.rules.clone(),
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
    }
}
