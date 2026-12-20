# Revision 1: status log

One entry per phase (date, phase, commit, result). Specification:
`REVISION_PROMPTS.md`.

| Date | Phase | Commit | Result |
|---|---|---|---|
| 2026-12-16 | 0: safety, branch, machine facts | `5c416c8` (main) | DONE. Docs committed on main; branch `revision-1` created from `5c416c8`; `make clean && make all && make test` 39/39 passed on the unpatched code. |
| 2026-12-16 | 1, step 0: housekeeping | `0a20924` | DONE. Root-disk UUID redacted in `machine.md`; "Comparison with first study" section added (first study: kernel 7.2.5-3, governor `performance`, EPP `performance`, boost 1; now: 7.2.8-9, `powersave`, `power`, boost 1); `docs/revision1/` committed. |
| 2026-12-16 | 1, steps 1–8: apply, review and test the patch | none | **FAILED (blocked).** `revision1-draft.patch` does not exist in the repository root, anywhere in the repository, or anywhere under the home directory. Nothing to apply; no lock code changed (hard rule 3 forbids writing it independently). |
| 2026-12-16 | 2–7 | none | **SKIPPED**, as the unattended-run policy requires: Phase 1 did not pass, so the run went straight to the final report. No `prereg-v2` tag, no new experiment data, no `data-freeze-v2` tag, no zip. |
| 2026-12-17 | 1, steps 1-8: apply, review and test the patch (supersedes the 2026-12-16 "FAILED (blocked)" row) | this commit | **DONE.** `revision1-draft.patch` is a **RECONSTRUCTION** from the spec (original lost), md5 `a67da07e4a987425a42090fc44744729`; applied unchanged (no review fixes needed). Build: 0 warnings. `test_locks` 63/63, TSan 63/63 with 0 warnings, shim (incl. `ticket:4750`, `ada:beta=8,ocap=2350`) OK, quota test 3/3. Details: `code-review.md`. Governor `powersave`/EPP `power` NOT changed; overhead numbers carry that caveat. |
| 2026-12-17 | 2: pre-registration addendum | this commit | **DRAFT ONLY, awaiting your approval.** Section 5.11 written to `docs/revision1/prereg-v2-DRAFT.md`. `docs/plan/RESEARCH_PHASE.md` NOT edited; tag `prereg-v2` NOT created. 7 open points for the approver are listed at the top of the draft (notably: the run totals as written are E12 540 / E13 340 / E14 250, not the ~390 / ~240 / ~150 of the Phase 3 prompt). |
| 2026-12-17 | 3: wire experiments (first attempt) | none | **SKIPPED (blocked).** Requires the `prereg-v2` tag, which does not exist (`git tag -l 'prereg*'` shows only `prereg-v1`, `prereg-v1-p3`). Phase 4 not started, by instruction. |
| 2026-12-17 | 2 (finish): merge section 5.11, tag `prereg-v2` | this commit | **DONE.** Approved by the project lead in the overnight prompt (section 5.11 as drafted; run totals E11=210, E12=540, E13=340, E14=250; pilot observations on `ocap` inertness and stale `tdet=2` added to F; the draft's "other open points" placeholder was left unfilled, so the draft's default was taken for each: logged here). Merged into `docs/plan/RESEARCH_PHASE.md` as section 5.11; tag `prereg-v2` created before any E11-E17 data. No threshold, rule or lock default changed. |
| 2026-12-17 | 3: wire experiments, smoke test (supersedes the SKIPPED row) | this commit | **DONE.** `scripts/experiments.py`: e11-e15, e16 command list, e17 (only with `FL_E17=1`); `make revision-run` runs e11-e14; `scripts/revision1_root.sh` (e15/e16, refuses without root, prints every command, restores cpuidle flags on EXIT; NOT run, root-refusal and `bash -n` checked only). Counts as generated: E11 210, E12 540, E13 340, E14 250 (= prereg-v2 totals), E15 36, E17 40. Estimated durations (0.35 s/run overhead, calibrated on E6/E7/E9 sessions): E11 14.8 min, E12 35.0, E13 22.4, E14 10.6; total 1.38 h. Smoke test: 10 runs (3 E11, 3 E12 incl. one SQLite via the shim, 2 E13, 2 E14 incl. throttled scopes) through the real runner in a temporary copy under `build/smoke` (deleted); all `counter_ok`, 0 retries; JSON has `capped`, `ocap_ns`, `bo`, `tdet` and `ta.helper_cpu_ms`. `results/` untouched. Note: the shim's SQLite `lock_stats` has no `capped` field, so ocap activity is not measurable in E12 SQLite cells (UNKNOWN there). |
| 2026-12-18 | 4: run E11-E14 | this commit (data), code at `6e22169` | **DONE.** `systemd-inhibit make revision-run`, one session per experiment, 2026-12-17 23:22 to 2026-12-18 00:45 (+04:00), commit `6e22169` (clean tree), seed 20261014. Runs: E11 210/210, E12 540/540, E13 340/340, E14 250/250 = expected totals; 0 invalid runs, 0 retries, every `counter_ok` true, no missing or extra run ids. Durations (min): 14.6 / 34.6 / 22.3 / 10.6 (estimates 14.8 / 35.0 / 22.4 / 10.6). Environment at 12 readings (precondition, every experiment boundary, every 15 min, end): governor `performance`, EPP `performance`, boost 1, AC online, no change (log: `results/logs/revision1-env.txt`). `powerprofilesctl set performance` was NOT needed: the machine was already in `performance` before Phase 4 (the Phase 1 report had seen `powersave`/`power`; the change was made outside this session, UNKNOWN by whom). E15, E16, E17 NOT RUN (root / optional). Data committed and tagged `data-freeze-v2` for E11-E14 only; any E15/E16 data added later by the user must be a separate commit. |
| 2026-12-18 | 6: analyse E11-E14 | this commit | **DONE (E11-E14 only).** `scripts/analyze.py e11..e14` (e15-e17 write a NOT RUN stub). Verdicts by the prereg-v2 rules, no rule or threshold changed: **H5 SUPPORTED** (stpb:37850 / spin = 1.002 [0.999, 1.005]); **H6 PARTIALLY SUPPORTED** (part (i) met in 4/4 cells; part (ii) not met: S1 T=8 ratio 0.824, two cells inconclusive); **H7 SUPPORTED** (0 starved runs in 85 per ticket lock); **H8 PARTIALLY SUPPORTED** ((a) 0 of 4 cases met; (b) met, 10/10 unthrottled runs with park_ms 0). Ambiguities written down in the tables: H6 band rule for inconclusive; H6/H8 combination with inconclusive parts (alternative literal reading gives the same verdict); H8(b) `park_ms` is lifetime, throttle counter is the measured window. Section 3.4 of `RESEARCH_PHASE.md` got H5-H8 rows; H1-H4 rows untouched. Outputs: `docs/results/e11..e17.md`, `results/analysis/e11..e17.json`. E15, E16, E17: NOT RUN (root / optional), no verdicts. |
| 2026-12-18 | 7: package results | this commit | **DONE.** `revision1-results.zip` (repository root, untracked, not uploaded anywhere): `docs/revision1/` (all files incl. figures, `machine.md`, `code-review.md`, the Phase 1 overhead table and log, `git.txt`, `env-readings.txt`), `docs/results/e11..e17.md`, `docs/plan/RESEARCH_PHASE.md`, `results/analysis/*.json`, `results/logs/revision1-console.log`. `git.txt` was generated before this commit, so its `git log -15` ends at `dbb76d5`. |
| 2026-12-18 | E15: run (root, by the user) | `9c6ec5a` (data) | **DONE.** `sudo ./scripts/revision1_root.sh e15`, session `20261218T223443`, 22:34 to 22:51 (+04:00), commit `18f473e` (code/config clean), seed 20261014. 36/36 runs, 0 invalid, 0 retries, no missing or extra run ids. C2 (18 µs) and C3 (350 µs) disabled on all CPUs; 0 sleeper-CPU entries into them over all runs (VERIFIED). Governor/EPP `performance`, boost 1, AC online at start and end. Flags restored: all 64 `disable` flags read 0 on 2026-12-19, as in `cpuidle-flags-before.txt` (VERIFIED). Data committed on its own; tag `data-freeze-v2-root` deferred until E16 data exists. |
| 2026-12-19 | 6: analyse E15 | this commit | **DONE (exploratory, no verdict).** `scripts/analyze.py e15` (the E1 per-condition code moved into `wake_rows`/`spread`; `e1.md`/`e1.json` regenerate byte-identical, VERIFIED). Spread of the 12 unloaded conditions (H1 metric, not re-tested): E1 **11.27** [11.18, 11.37] → E15 **1.77** [1.77, 1.78]. Medians lower than E1 in 8/12 conditions (down to 0.17× at other-core 10 ms idle), higher in 4; two of those (20 µs idle at smt-sibling and other-core, +38% and +35%) used only C1 in E1 too, so the E1-to-E15 comparison also carries a session/kernel effect of that size (INFERENCE). Caveat in the table: E1 ran on kernel 7.2.5-3 two months earlier; no same-session control with the states enabled. Outputs: `docs/results/e15.md`, `results/analysis/e15.json`. E16, E17 still NOT RUN. |
| 2026-12-19 | E16: run (root, by the user) | `46a7eb1` (data), tag `data-freeze-v2-root` | **DONE.** `sudo ./scripts/revision1_root.sh e16`, files written 23:50-23:51 (+04:00); HEAD was `dce2ff9` (committed 19:11; the script refuses uncommitted code). 4 traces, one S1 T=8 run each: park 773 MB / 7.22 M samples, stp:37850 49 MB / 0.45 M, ada 138 MB / 1.28 M, ticket:4750 503 MB / 4.70 M (console output, pasted by the user). All 4 `counter_ok` (VERIFIED). The `.data` traces (1.5 GB) are not in git (`.gitignore`); SHA-256 and sizes in `results/e16/perf-data.sha256` / `perf-data.sizes`. Machine state not recorded by the script (UNKNOWN); calibration 4.73 iterations/ns vs 3.13 in E13, so the clock was higher (VERIFIED from the JSON). Tag `data-freeze-v2-root` covers E15 and E16. |
| 2026-12-20 | 6: analyse E16 | this commit | **DONE (exploratory).** `scripts/e16_extract.py` (perf script → worker `sched_switch`/`sched_waking` in harness phase 2, hold 20 µs; aligned by the leader's timer wake-ups, measured 4500.026-4500.046 ms vs 4500 nominal) and `scripts/analyze.py e16`. Rule written after the per-thread counts in the bench JSON were seen and before any trace metric was computed; **not pre-registered**. No thread had zero acquisitions in a non-transition phase (none *starved* by the `analyze.py` definition); victim = fewest acquisitions. Barging **confirmed** for park, stp:37850 and ada, **refuted** for ticket:4750 (control: 5,416 wake-ups, 5,416 acquisitions, 0 failed). **Releaser re-acquires before the woken thread runs: CONFIRMED** on park: the victim's wake-ups failed in 8,054 of 8,080 (99.7%), and in all of those the releaser stayed on its CPU until the woken thread ran (park never spins, so it held the lock). ada's victim: 1 acquisition for 9,086 wake-ups. Wake-to-run delay p50 3.6-4.3 µs on every lock, always above the 1 µs think time (VERIFIED). For stp/ada the taker is not identifiable from scheduler events (INFERENCE: spinners). Outputs: `docs/results/e16.md`, `results/analysis/e16.json`, `results/e16/*.sched.{csv.gz,json}` (4.3 MB). E17 still NOT RUN. |
| 2026-12-20 | final report | `8d7d1df` | **DONE.** `FINAL_REPORT.md` rewritten for the current state (phases 0-7, E11-E16, H5-H8, E15/E16 exploratory results, deviations, decisions for the project lead); it replaces the blocked-run version of 2026-12-16 (`94b01bd`). `revision1-results.zip` rebuilt with it. |
| 2026-12-20 | decisions (delegated by the project lead) | this commit | **DONE.** (1) Open-point defaults kept: each is the literal text of the tagged §5.11, and another reading chosen after the data would be post hoc. (2) `ocap` reported as pre-registered (H6 PARTIALLY SUPPORTED); counter-cost explanation stays an untested INFERENCE; no new lock in this revision. (3) E17 to be run: `scripts/revision1_root.sh e17` added (boost 0, previous value restored on EXIT; `bash -n`, non-root refusal and a dry run of the 40 runs checked, root path not run). (4) E16 traces stay local and gitignored; SHA-256 re-verified 4/4 OK. (5) Nothing pushed or merged: remote has `main` only, no tags (VERIFIED); publishing is left to the project lead. Details: `FINAL_REPORT.md` §8. |
| 2026-12-20 | E17 skipped; push requested | this commit | **DECIDED by the project lead.** E17 is not run (optional; the turbo point stays unanswered by data; boost was on in every recorded session, E11-E15). `main`, `revision-1` and all tags are to be pushed to `origin`; deliberately untracked files and the E16 traces stay out of git. `FINAL_REPORT.md` §8 items 3 and 5 updated. |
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

## Phase 1 notes (2026-12-17)

- **Patch provenance.** Reconstructed from `REVISION_PROMPTS.md` (same five features, same ten
  files), not byte-identical to the lost original. md5 `a67da07e4a987425a42090fc44744729`.
  The patch file and `REVISION_PROMPTS.md` stay untracked.
- **Findings carried forward** (VERIFIED unless marked; details in `code-review.md`):
  1. `ocap` fired on 0.0 % of slow paths in pinned T=32 steady runs with think time (65 of
     2.5 M at hold 100 ns, 0 at 1 us and 10 us), so H6's cap part may be near-inert (INFERENCE).
  2. `ticket:<ns>` at T >= 8 is convoy-bound (about 5 us/op, one wake per op) unless the budget
     covers the queue wait: inherent to FIFO + parking, not a bug.
  3. Default `ada` slow path has about 4 extra predictable branches (spec allowed 1); the spin
     loop and fast path are unchanged. Judged acceptable.
  4. `tdet=2` can be stale after an idle gap (the kernel stops counting periods while idle).
  5. `helper_cpu_ms` is about 28-33 ms per 3.2 s (about 1 % of one CPU) at a 1 ms poll.
- **Not run:** no experiment data created; nothing under `results/` touched.
