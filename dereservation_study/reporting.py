"""Result reuse, publication tables, and timing-cache validation."""

from pathlib import Path
import json

import pandas as pd

from .analysis import runtime_statistics
from .experiments import (
    BASELINE, METRICS, StudyResults, _clean_json, _manifest, paired_differences, run_study, summarize,
)

TABLE_NAMES = ("outcomes", "groups", "institutions", "welfare")


def load_or_run_study(scenarios, repetitions, base_seed, suites, output_dir,
                      resume=True, save_assignments=False):
    """Reuse completed observations or continue the matching checkpoints."""
    scenarios = list(scenarios)
    output = Path(output_dir)
    manifest_path = output / "manifest.json"
    paths = {name: output / f"{name}.csv" for name in TABLE_NAMES}
    if not (resume and manifest_path.is_file() and all(path.is_file() for path in paths.values())):
        return run_study(scenarios, repetitions, base_seed=base_seed, suites=suites,
                         output_dir=output, resume=resume, save_assignments=save_assignments)

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    requested = _clean_json(_manifest(scenarios, repetitions, base_seed, suites))
    matching_keys = ("schema_version", "source_sha256", "base_seed", "repetitions", "scenarios", "algorithms")
    if any(manifest.get(key) != requested[key] for key in matching_keys):
        raise ValueError("The saved results use a different experiment design. Select another output directory.")
    if save_assignments and not manifest.get("save_assignments", False):
        raise ValueError("The saved results lack assignments. Select another output directory.")
    tables = {}
    for name, path in paths.items():
        try:
            tables[name] = pd.read_csv(path, float_precision="round_trip")
        except pd.errors.EmptyDataError:
            tables[name] = pd.DataFrame()
    observed = tables["outcomes"]
    keys = ["scenario", "seed", "algorithm"]
    expected = {(s.name, base_seed + r, a.name) for s in scenarios
                for r in range(repetitions) for a in suites[s.regime]}
    if observed.duplicated(keys).any() or set(observed[keys].itertuples(index=False, name=None)) != expected:
        raise ValueError("The saved results do not contain exactly one row per requested mechanism and market.")
    print(f"Loaded {len(observed):,} saved outcomes from {output}.")
    return StudyResults(**tables, manifest=manifest)


def write_report_tables(study, directory):
    """Write all-mechanism market tables and paired comparisons."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    data = study.outcomes
    metrics = [metric for metric in METRICS if metric != "runtime"]
    summarize(data, metrics).to_csv(directory / "metric_summary.csv", index=False)
    runtime_statistics(data, ["regime", "scenario", "axis", "value", "algorithm"]).to_csv(
        directory / "algorithm_runtime.csv", index=False,
    )
    for reference, name in (("BT", "paired_vs_BT"), ("Forward Transfers", "paired_vs_forward_transfers")):
        paired_differences(data, reference, metrics).to_csv(directory / f"{name}.csv", index=False)

    headline = {}
    selections = {}
    for regime, (axis, value) in BASELINE.items():
        sweep = data.loc[(data.regime == regime) & (data.axis == axis)]
        selections[regime] = (regime, sweep.loc[sweep.value == value])
        if regime == "indian":
            selections["indian_sweep"] = (regime, sweep)

    mean_columns = {
        "matched": "num_matches",
        "mean_rank": "average_rank",
        "original_reserved": "original_reserved_seats",
        "transfers": "dereserved_seats",
        "protected": "minority_matched",
        "protected_share": "minority_share_matched",
        "blocking_pairs": "blocking_pairs",
        "category_envy": "category_envy_pairs",
        "eligible_vacancies": "category_waste_pairs",
    }
    for name, (regime, selected) in selections.items():
        by_setting = selected.groupby(["algorithm", "value"])[list(mean_columns.values())].mean()
        table = by_setting.groupby(level="algorithm").mean().rename(
            columns={column: label for label, column in mean_columns.items()},
        )
        markets = selected.groupby("algorithm")
        table.insert(0, "markets", markets.size())
        table["median_seconds"] = markets.runtime.median()
        order = [definition["name"] for definition in study.manifest["algorithms"][regime]]
        headline[name] = table.reindex(order)
        headline[name].to_csv(directory / f"{name}_summary.csv")

    ranked = study.welfare.loc[(study.welfare.algorithm == "MD") & (study.welfare.reference == "BT")]
    main_sweeps = ((ranked.regime == "indian") & (ranked.axis == "obc_population")
                   | (ranked.regime == "overlapping") & (ranked.axis == "overlap"))
    counts = ranked.loc[main_sweeps].groupby(["regime", "axis", "value"])[
        ["students_better", "students_equal", "students_worse"]
    ].sum()
    counts.to_csv(directory / "md_vs_bt_counts.csv")
    main_tables, appendix_tables = _paper_tables(headline, counts)
    (directory / "empirical_tables.tex").write_text(main_tables, encoding="utf-8")
    (directory / "empirical_appendix_tables.tex").write_text(appendix_tables, encoding="utf-8")
    return headline, counts


def _paper_tables(headline, counts):
    def tabular(caption, label, headers, rows, environment="table*"):
        columns = "l" + "r" * (len(headers) - 1)
        body = [" & ".join(row) + r" \\" for row in (headers, *rows)]
        return "\n".join([
            r"\begin{" + environment + "}[tbp]", r"\centering", r"\small",
            r"\setlength{\tabcolsep}{4pt}", r"\caption{" + caption + "}", r"\label{" + label + "}",
            r"\begin{tabular}{" + columns + "}", r"\hline", body[0], r"\hline", *body[1:],
            r"\hline", r"\end{tabular}", r"\end{" + environment + "}",
        ])

    def outcomes_table(name, description, label):
        rows = [(algorithm, f"{row.matched:.2f}", f"{row.mean_rank:.3f}",
                 f"{row.original_reserved:.2f}", f"{row.transfers:.2f}",
                 f"{row.protected:.2f}", f"{row.category_envy:.2f}",
                 f"{row.eligible_vacancies:.2f}", f"{row.median_seconds:.3f}")
                for algorithm, row in headline[name].iterrows()]
        return tabular(
            description + " Time is the median in seconds across the included runs.",
            label, ("Mechanism", "Matched", "Rank", "$D$", "$T$", "Protected",
                    "Envy", "Vacancy", "Time (s)"), rows,
        )

    main = [
        outcomes_table(
            "indian_sweep",
            r"Indian market. Equal-weight means across expected OBC shares of "
            r"$2\%$, $10\%$, $27\%$, $42\%$, and $50\%$.",
            "tab:sim-india-sweep",
        ),
        outcomes_table(
            "overlapping", r"Mean outcomes at overlap probability $\rho=0.5$.", "tab:sim-overlap",
        ),
    ]
    pooled = counts.groupby(level="regime").sum()
    rows = [(name, *(f"{n:,}" for n in row))
            for name, row in pooled.rename(index={"indian": "Indian", "overlapping": "Overlapping"}).iterrows()]
    main.append(tabular(
        "Students' assigned ranks under MD relative to BT, pooled over each market's main sweep.",
        "tab:sim-md-bt-dominance", ("Market", "Better", "Same", "Worse"), rows, "table",
    ))
    appendix = outcomes_table(
        "indian", r"Mean outcomes at the Indian benchmark of $42\%$ expected OBC applicant share.",
        "tab:sim-india",
    )
    return "\n\n".join(main) + "\n", appendix + "\n"


def load_runtime_cache(path, sizes, repetitions, num_institutions):
    """Read the paired MD timings for the specified benchmark."""
    data = pd.read_csv(path)
    expected = {(n, r, engine) for n in sizes for r in range(repetitions)
                for engine in ("incremental", "flow")}
    keys = ["num_students", "replicate", "engine"]
    if (data.duplicated(keys).any()
            or set(data[keys].itertuples(index=False, name=None)) != expected
            or not data.num_institutions.eq(num_institutions).all()
            or not data.policy.eq("MD").all()):
        raise ValueError("The saved timings do not match the requested MD benchmark.")
    return data
