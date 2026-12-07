"""Run the market comparisons and generate the sweep reports."""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt

from .algorithms import algorithm_suite
from .analysis import SWEEP_METRICS, audit_results, plot_sweep
from .experiments import proposed_design
from .reporting import load_or_run_study, write_report_tables


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("smoke", "quick", "paper"), default="smoke")
    parser.add_argument("--repetitions", type=int)
    parser.add_argument("--seed", type=int, default=271828)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--no-resume", action="store_true")
    args = parser.parse_args()
    plt.switch_backend("Agg")
    plt.style.use("seaborn-v0_8-whitegrid")
    scenarios, repetitions = proposed_design(args.profile)
    output = args.output or Path(__file__).resolve().parent / "results" / args.profile
    count = repetitions if args.repetitions is None else args.repetitions
    suites = {regime: algorithm_suite(regime) for regime in ("indian", "overlapping")}
    result = load_or_run_study(scenarios, count, base_seed=args.seed, suites=suites,
                               output_dir=output / "main", resume=not args.no_resume)
    report = output / "reports"
    print(audit_results(result))
    write_report_tables(result, report)
    sweeps = result.outcomes[["regime", "axis"]].drop_duplicates()
    for regime, axis in sweeps.itertuples(index=False, name=None):
        for metrics in SWEEP_METRICS.values():
            figure = plot_sweep(result.outcomes, regime, axis, metrics, output_dir=report / "figures")
            plt.close(figure)
    print(f"Saved reports to {report}")


if __name__ == "__main__":
    main()
