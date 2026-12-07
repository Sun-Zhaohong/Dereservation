# Efficient de-reservation in matching markets

The study compares eight mechanisms on paired synthetic markets with Indian
vertical reservations and overlapping eligibility. Each mechanism records the
actual seat category used by every admitted student.

## Run the study

From the repository root, create a Python 3.10 or later environment.

    python -m venv .venv

Activate it with `.venv\Scripts\Activate.ps1` in PowerShell or
`source .venv/bin/activate` in Bash. Install the requirements and select the
environment as the Jupyter kernel.

    python -m pip install -r dereservation_study/requirements.txt
    jupyter lab dereservation_study/experiments.ipynb

Run all cells in the [notebook](dereservation_study/experiments.ipynb). The paper profile uses 600
students, 20 institutions, and 100 draws at each of 29 settings. The smoke and
quick profiles use smaller markets. Keep `RESUME = True` to continue from a
checkpoint or load completed results. Each profile saves data under
`dereservation_study/results/<profile>/main/` and reports under
`dereservation_study/results/<profile>/reports/`.

To resume, use the same Python environment and experiment settings as the
initial run. Windows build updates within the same release can resume from
saved checkpoints. Each outcome records the platform on which it was timed.

The command-line entry point runs the same market design and writes the
comparison tables and sweep plots.

    python -m dereservation_study --profile smoke
    python -m dereservation_study --profile paper

## Markets

- **Indian vertical reservations.** The expected SC and ST applicant shares
  are 16.6% and 8.6%. The OBC sweep uses 2%, 10%, 27%, 42%, and 50%, with 42%
  as the baseline for the capacity, preference-list, and merit-score sweeps.
  Only OBC quota can be released. SC and ST seats remain exclusive.
- **Overlapping eligibility.** Each student can belong to any of three
  reserved categories. One category is drawn uniformly at each institution
  and remains exclusive. The other two permit transfers according to
  their eligibility lists. The sweeps vary membership overlap, the reserved
  share, category priority noise with heterogeneous category precedence,
  and access to transfers.

## Mechanisms

| Mechanism | School choice or transfer schedule |
|---|---|
| DA | Fill open seats and then reserve seats using original eligibility |
| BT | Recompute school choice after bringing vacant transferable quota forward |
| Multi-run DA | Restart DA after bringing forward vacant transferable quota from the completed run |
| Forward Transfers | Fill eligible transferable vacancies after the original reserve pass |
| Smart-Hard Reserves | Admit in merit order when the cohort can fit the original open and reserved seats |
| Merit | Maximize headcount, then total admitted merit, then category-priority claims |
| RD | Maximize headcount, then original reserved-seat use, then category-priority claims |
| MD | Maximize headcount, then category-priority claims in lexicographic order |

The sequential rules use category priorities for original seats and school-wide
merit for released seats. A released seat keeps its source category and
eligibility restrictions. The release schedules follow the
principles of [Backward Transfers](https://doi.org/10.1287/mnsc.2022.4566) and
[Forward Transfers](https://arxiv.org/html/2611.39739v1#S6).

## Results

The Indian tables include equal-weight means across the OBC sweep and
the 42% benchmark. The overlapping table reports the benchmark at overlap
probability 0.5. The tables include all eight mechanisms. The sweep figures
compare seven mechanisms on shared axes.
Results include matched headcount, mean rank, original reserved-seat use,
transferred seats, protected admissions and their share, and matching time.
They also record choice blocking, category envy, and eligible vacancies.

An unmatched student receives rank one plus their list length. Mean ranks
include all students. A protected student counts once even with several
memberships. An originally reserved seat counts as used through transfer
when its occupant is eligible only through that seat's transfer rule.
Released quota is recorded separately.

Sweep figures display means with approximate 95% confidence intervals and
timings as medians with interquartile ranges. Paired comparisons report
differences on the same market draws. Both engines in the MD runtime
benchmark receive the same markets and are checked for identical assignments.

The main outputs are `indian_sweep_summary.csv`, `indian_summary.csv`, `overlapping_summary.csv`,
`md_vs_bt_counts.csv`, and PNG and SVG figures under `reports/figures/`.
The run manifest identifies the design, seeds, algorithms, and source hash.

## Code

| File | Role |
|---|---|
| `generation.py`, `model.py` | Spatial market generation and seat eligibility |
| `algorithms.py`, `policies.py` | Deferred acceptance, seat releases, and matching-based choices |
| `metrics.py`, `experiments.py` | Outcome measurement, paired designs, and checkpoints |
| `reporting.py`, `analysis.py` | Result reuse, tables, figures, and runtime benchmarks |
