# Revision 1: status log

One entry per phase (date, phase, commit, result). Specification:
`REVISION_PROMPTS.md`.

| Date | Phase | Commit | Result |
|---|---|---|---|
| 2026-12-16 | 0: safety, branch, machine facts | `5c416c8` (main) | DONE. Docs committed on main; branch `revision-1` created from `5c416c8`; `make clean && make all && make test` 39/39 passed on the unpatched code. |
| 2026-12-16 | 1, step 0: housekeeping | `0a20924` | DONE. Root-disk UUID redacted in `machine.md`; "Comparison with first study" section added (first study: kernel 7.2.5-3, governor `performance`, EPP `performance`, boost 1; now: 7.2.8-9, `powersave`, `power`, boost 1); `docs/revision1/` committed. |
| 2026-12-16 | 1, steps 1–8: apply, review and test the patch | none | **FAILED (blocked).** `revision1-draft.patch` does not exist in the repository root, anywhere in the repository, or anywhere under the home directory. Nothing to apply; no lock code changed (hard rule 3 forbids writing it independently). |
| 2026-12-16 | 2–7 | none | **SKIPPED**, as the unattended-run policy requires: Phase 1 did not pass, so the run went straight to the final report. No `prereg-v2` tag, no new experiment data, no `data-freeze-v2` tag, no zip. |
| 2026-12-16 | 5: analyses A1–A6 on existing data | this commit | **DONE.** See the notes below. |

## Phase 5 notes (2026-12-16)

- **Order deviation.** Phase 5 ran before Phases 1–4 at the user's explicit
  request ("run Phase 5 analyses on the existing data now"). It uses only
  first-study data, so it does not depend on the missing patch. No experiment
  was running, so no CPU-load conflict existed.
- **Inputs.** Raw runs of E1, E2, E6, E7, E8 and E9, plus `results/analysis/e1.json`,
  `e6.json` and `e7.json`. VERIFIED: `git diff data-freeze-v1 HEAD -- results/e1..e9 results/t3 results/analysis`
  is empty, so the inputs are the frozen data.
- **Cross-check.** VERIFIED: 2,080 per-lock statistics recomputed by
  `scripts/revision1_analysis.py` equal the frozen `analyze.py` outputs
  exactly. The script asserts this on every run. A3's per-run medians and its
  minimum run ratio (9.59) equal `e1.json`. A4's all-runs B* (E6) and lowest
  static p99.9 (E7) equal `e6.json` / `e7.json`.
- **Outputs.**
  - `docs/revision1/a1_ada_vs_fixed_budget.md`, `a2_cpu_efficiency.md`,
    `a3_e1_run_level.md`, `a4_held_out_and_per_run.md`,
    `a5_tail_rankings.md`, `a6_glibc_adaptive.md`
  - `results/analysis/revision1_existing.json`
  - `docs/revision1/figures/a1_ratio_forest`, `a2_e6_pareto`, `a2_e7_pareto`
    (PDF + PNG). No existing output was modified.
- **Choices where the spec was open:**
  - A2: one panel per workload in one figure per experiment, not separate figures.
  - A4/E7: the H4 reference rule (lowest static p99.9) as "best static".
    The no-quota E7 cases (5 runs) get no held-out split.
  - A5: zero-acquisition threads counted over span phases, with transition
    windows excluded.
  - IQR: nearest-rank 25th/75th percentiles.
  - Throughput per core-second: mean throughput / mean `cpu_util`.
- **Not changed.** No hypothesis, threshold, rule or verdict. All outputs are
  labelled exploratory.

## Resume point

Phase 1, step 1 (`git apply --3way revision1-draft.patch`). Step 0 is done
(`0a20924`); Phase 5 is also done (see above) and does not need re-running
unless the analysis rules change. Before resuming:

1. Put `revision1-draft.patch` and the full `REVISION_PROMPTS.md` (323 lines)
   in the repository root. Both stay untracked.
2. Note that `docs/REVISION_PROMPTS.md` in the repository is an empty file.
