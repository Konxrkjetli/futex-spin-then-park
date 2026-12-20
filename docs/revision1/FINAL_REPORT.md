# Revision 1: final report

Written 2026-12-20. **Replaces** the report of the blocked unattended run of 2026-12-16 (commit
`94b01bd`, still in git history), which stopped in Phase 1 because the draft patch was missing.
Every claim is labelled **VERIFIED** (seen in a file, log or command output), **INFERENCE** (a
reading of verified facts) or **UNKNOWN**. Day-by-day detail is in `STATUS.md`.

**Summary (VERIFIED).** All seven phases are done and committed on branch `revision-1`. The
pre-registration addendum (§5.11, tag `prereg-v2`) was committed before any new data. E11-E14 ran
1,340/1,340 runs with 0 invalid runs and 0 retries. The root experiments E15 (36/36 runs) and E16
(4/4 traces) were run by the project lead and analysed. Verdicts: **H5 SUPPORTED, H6 PARTIALLY
SUPPORTED, H7 SUPPORTED, H8 PARTIALLY SUPPORTED**. Exploratory: deep idle states cause most of the
11× wake-up spread of E1 (E15); barging is observed directly, and on `park` the releaser re-acquires
before the woken thread runs (E16). E17 (turbo off, optional) was skipped by the project lead's decision (§8).

**The code under test is a reconstruction (VERIFIED).** The original draft patch was lost;
`revision1-draft.patch` was rebuilt from the specification (md5
`a67da07e4a987425a42090fc44744729`), reviewed and applied unchanged. All findings about the new
locks concern that reconstruction.

## 1. Phases

| Phase | Status | Commit | Notes |
|---|---|---|---|
| 0: safety, branch, machine facts | DONE | `5c416c8` (main), `0a20924` | 39/39 tests on the unpatched code; UUID redacted in `machine.md` |
| 1: review and test the patch | DONE | `3edc72d` | Reconstructed patch, applied unchanged. Build 0 warnings; `test_locks` 63/63; TSan 63/63, 0 warnings; shim OK; quota test 3/3. Details: `code-review.md` |
| 2: pre-registration addendum | DONE | draft `a0b67e8`, merged `bf428fb`, tag `prereg-v2` | §5.11 in `docs/plan/RESEARCH_PHASE.md`; created before any E11-E17 data (VERIFIED: no `results/e11`-`e17` existed) |
| 3: wire experiments, smoke test | DONE | `6e22169` | Generated totals E11 210, E12 540, E13 340, E14 250 (= prereg-v2), E15 36, E17 40; 10 smoke runs, all `counter_ok` |
| 4: run experiments | DONE | `e804537`, tag `data-freeze-v2` | E11-E14, 2026-12-17 23:22 to 2026-12-18 00:45 (+04:00), 1 h 22 min of runs |
| 4 (root): E15, E16 | DONE, run by the project lead | `9c6ec5a` (E15), `46a7eb1` (E16), tag `data-freeze-v2-root` | `sudo ./scripts/revision1_root.sh e15` / `e16`, 2026-12-18 and 2026-12-19 |
| 5: analyses A1-A6 (first-study data) | DONE | `b446f32` | Run before Phases 1-4 at the project lead's request; exploratory |
| 6: analyse E11-E16 | DONE | `dbb76d5` (E11-E14), `dce2ff9` (E15), `8cc5aae` (E16) | Verdicts in §5, exploratory results in §6 |
| 7: package results | DONE | `18f473e`, refreshed `4de41d5` | `revision1-results.zip` (repository root, untracked, not uploaded), rebuilt 2026-12-20 |

## 2. Commits and tags

`git log --oneline main..revision-1` (VERIFIED, before this report's commit):

```
4de41d5 revision 1: results package refresh (git.txt after E15/E16)
8cc5aae revision 1: analysis of E16
46a7eb1 revision 1 data (root experiments): E16
dce2ff9 revision 1: analysis of E15
9c6ec5a revision 1 data (root experiments): E15
18f473e revision 1: results package (git.txt, env readings)
dbb76d5 revision 1: analysis of E11-E17
e804537 revision 1 data
6e22169 revision 1: experiment matrix E11-E17 and root script
bf428fb prereg-v2: revision 1 hypotheses, experiments, analysis rules
a0b67e8 docs: prereg-v2 section 5.11 draft (awaiting approval)
3edc72d revision 1: stpb, ticket, ada ocap/bo, ta tdet=2, helper CPU time
b446f32 revision 1: analyses of existing data (A1-A6)
94b01bd revision 1: final report
0a20924 docs: revision-1 machine facts and phase-0 test log
```

Tags created in revision 1 (VERIFIED, `git tag -n`): `prereg-v2` (before data), `data-freeze-v2`
(E11-E14 data), `data-freeze-v2-root` (E15 and E16 data). `revision-1` is not merged into `main`.
Pushing is covered in §8.

## 3. Tests, TSan, overhead (Phase 1)

| Check | Result |
|---|---|
| `make test` on the unpatched code (Phase 0) | VERIFIED: 39/39 |
| Patched build | VERIFIED: 0 warnings |
| `test_locks` with the new specs | VERIFIED: 63/63 |
| TSan (`--total 200000 --watchdog 300`) | VERIFIED: 63/63, 0 warnings |
| Shim incl. `ticket:4750`, `ada:beta=8,ocap=2350` | VERIFIED: OK |
| Quota test (`ta` with `tdet=2`) | VERIFIED: 3/3 |
| Uncontended lock+unlock overhead | VERIFIED (`code-review.md` §6): the new locks' fast paths cost the same as `park`/`stp`, except `ticket:0` (7.73 ns vs `park` 4.55 ns median). Measured under governor `powersave`/EPP `power`, so absolute values are about 1.4× the first study's (INFERENCE); compare only within the table |
| `ada` slow path | VERIFIED: about 4 extra predictable branches (the specification allowed 1); spin loop and fast path unchanged. Judged acceptable |

## 4. Experiments

| Exp. | Planned | Completed | Invalid | Retries | Notes |
|---|---|---|---|---|---|
| E11 spin loop | 210 | 210 | 0 | 0 | code `6e22169`, clean tree |
| E12 Policy A ablation | 540 | 540 | 0 | 0 | 480 bench + 60 SQLite through the shim |
| E13 fair baseline | 340 | 340 | 0 | 0 | |
| E14 throttle detector v2 | 250 | 250 | 0 | 0 | |
| E15 idle states (root) | 36 | 36 | 0 | 0 | session `20261218T223443`, code `18f473e`, clean |
| E16 barging trace (root) | 4 | 4 | 0 | – | all `counter_ok`; traces outside git (§7) |
| E17 turbo off (optional) | 40 | 0 | – | – | **skipped** by the project lead's decision (§8) |

VERIFIED from each experiment's `runs.jsonl`, the `runs/*.json` files and the planned run ids: no
missing or extra runs. Environment during E11-E14 (12 readings): governor `performance`, EPP
`performance`, boost 1, AC online throughout. E15: the same at start and end, with C2 and C3
disabled during the runs and restored afterwards.

## 5. Hypotheses

Rules of §5.11 and §6.1; no threshold or rule changed. Tables: `docs/results/e11.md` to `e14.md`.

| H | Claim | Observed | Verdict |
|---|---|---|---|
| H1-H4 | first study | unchanged (`RESEARCH_PHASE.md` §3.4): H1 SUPPORTED; H2, H3 (A and B), H4 PARTIALLY SUPPORTED | unchanged |
| **H5** (E11) | `stpb:37850` ≥ 0.95× `spin` throughput in the 100 ns phases of S1 T=16 | 1.002 [0.999, 1.005] | **SUPPORTED** |
| **H6** (E12) | (i) `ada-ocap` ≥ 0.95× the best of `stp:2350`/`stp:37850` on four steady T=32 cells; (ii) within 0.98-1.02× of `ada` on six E6 workloads | (i) met 4/4 (0.976-1.056). (ii) not met: S1 T=8 0.824 [0.822, 0.827]; 3 met, 2 inconclusive | **PARTIALLY SUPPORTED** |
| **H7** (E13) | zero starved runs for `ticket:0` and `ticket:4750` on every E13 workload | 0 of 85 runs per ticket lock (`park` 5/10 and `stp:37850` 6/10 on S1 T=16) | **SUPPORTED** |
| **H8** (E14) | (a) `ta2` meets both H4 bounds in ≥ 3 of 4 throttled cases; (b) 0 ms park mode at hold 10 µs / quota 400% in unthrottled runs | (a) 0 met, 2 not met, 2 inconclusive. (b) met: 10/10 unthrottled, `park_ms` = 0 | **PARTIALLY SUPPORTED** |

What the verdicts mean (VERIFIED numbers, INFERENCE where marked):

- **Spin-loop confound (H5).** In the 100 ns phases of S1 T=16, `stpb:37850` reaches 2.63 M ops/s
  vs `spin` 2.62, `stp:37850` 1.73, `ada` 1.70 and `ada-bo` 2.61. Over the whole run `stpb:37850`
  has a p99.9 of 42 µs vs `spin` 885 µs, and `ada-bo` reaches 1.775 vs `ada` 1.164 M ops/s (+52%).
  INFERENCE: first-study comparisons of `stp`/`ada` with `spin` at high contention partly measure
  the spin loop. The H3 verdicts are not changed.
- **The cap (H6).** `ocap` fired on at most 0.07% of slow paths in any cell, so part (i) mostly
  shows that `ada` already copes with oversubscription. Part (ii) fails at S1 T=8 with **0** capped
  slow paths. INFERENCE (not tested directly): the cost is the shared waiter counter that `ocap`
  maintains. `ada-ocap-bo` has the same counter and loses much less (S1 T=8, whole run: `ada-ocap`
  2.063, `ada-ocap-bo` 2.474, `ada` 2.503 M ops/s).
- **Fairness (H7).** No starvation, at a price: `ticket:0` 0.175 M ops/s vs `stp:37850` 2.53 at
  S1 T=8 (14× lower), a lock convoy.
- **Detector v2 (H8).** It removes the false trigger at hold 10 µs / quota 400% (`ta2` 0 triggers,
  p99.9 24.9 µs; frozen `ta` 2,103 ms in park mode, p99.9 41.9 ms). It does not fix the throttled
  case at hold 10 µs / quota 200% (`ta2` p99.9 26.5 ms vs `stp:37850` 23 µs). `ta2` caused
  throttling at hold 1 µs / quota 400% (10/10 runs) where `ta` and `park` had none; cause UNKNOWN.

## 6. Exploratory results

No hypotheses; no verdicts in the §6.1 sense.

**E15: idle-state sensitivity** (`docs/results/e15.md`). The 12 unloaded E1 conditions with every
cpuidle state above 1 µs exit latency (C2 18 µs, C3 350 µs) disabled on all CPUs. VERIFIED: 0
sleeper entries into C2/C3; benchmark arguments identical to E1.

- The slowest/fastest median ratio (the H1 metric, not re-tested) falls from **11.27** [11.18,
  11.37] in E1 to **1.77** [1.77, 1.78].
- Medians are lower than E1 in 8 of 12 conditions, down to 0.17× (other-core, 10 ms idle: 30.7 →
  5.2 µs; p99 697 → 14 µs).
- They are higher in 4. Two of those (20 µs idle at smt-sibling and other-core, +38% and +35%) used
  only C1 in E1 as well. INFERENCE: the E1-to-E15 comparison also carries a session/kernel effect of
  that size (E1: kernel 7.2.5-3, 2026-10-14; E15: 7.2.8-9, 2026-12-18). No same-session control
  with the states enabled exists.
- INFERENCE: deep C-states cause most of the wake-up spread reported for RQ1.

**E16: barging trace** (`docs/results/e16.md`). `perf sched record` of one S1 T=8 run per lock,
analysed in the phase with 20 µs holds. The trace is aligned to the harness by the main thread's
timer wake-ups (measured length within 0.05 ms of 4,500 ms).

| Lock | Most disadvantaged thread: acquisitions / wake-ups | Wake-ups that gained nothing | Barging | Releaser re-acquires first |
|---|---|---|---|---|
| `park` | 1,228 / 8,080 | 99.7% (direct) | confirmed | **confirmed** (all failed wake-ups) |
| `stp:37850` | 833 / 8,077 | ≥ 89.7% (lower bound) | confirmed | not identifiable |
| `ada` | **1** / 9,086 | ≥ 99.9% (lower bound) | confirmed | not identifiable |
| `ticket:4750` | 5,416 / 5,416 | 0% | refuted (control) | – |

- Mechanism (VERIFIED for `park`): a woken thread needs about 4 µs to run (median 3.6-4.4 µs on
  every lock). The releaser retries after the 1 µs think time and takes the lock first. The woken
  thread finds it held and sleeps again.
- `park` never spins, so a releaser that stays on its CPU holds the lock. For the spinning locks
  the taker is not visible in scheduler events.
- Ownership comes in streaks: one thread keeps re-acquiring for up to 115 ms (`park`) or 282 ms
  (`ada`).
- The FIFO control pays the wake-up delay on every hand-off: 30.9 k vs 41.9 k ops/s for `park` in
  that phase.
- No thread had zero acquisitions in a non-transition phase at T=8, so no run is *starved* by the
  `analyze.py` definition. `ada`'s victim (1 acquisition in 1.4 s) is the closest case.

**A1-A6** (first-study data, `a1_*.md` to `a6_*.md`): exploratory re-analyses requested by the
review; no verdict changed.

## 7. Deviations and notes

1. **Reconstructed patch** (§ Summary). Findings about `ocap`, `bo`, `ticket`, `stpb` and `tdet=2`
   concern the reconstruction.
2. **Open points taken as draft defaults** (VERIFIED). The approval message left the "other open
   points" placeholder unfilled. The draft's default was taken for each: H5 pooled-span reading,
   H7 starved definition, H8(b) literal conditional, H8 reference set {park, stp:37850, spin}, code
   commit `3edc72d`. These are logged in `STATUS.md` and §5.11 F. Awaiting confirmation (§8).
3. **Prereg wording gaps resolved by the general rule** (VERIFIED). H6 "within 0.98-1.02×" for
   inconclusive cells uses the point estimate, with an interval crossing a violated bound counted as
   inconclusive. The alternative literal reading gives the same verdict. H8(b): `park_ms` counts the
   lock's lifetime and the throttle counter the measured window. This did not matter: all 10 runs
   were unthrottled with `park_ms` = 0.
4. **Machine state.** The kernel differs from the first study (7.2.8-9 vs 7.2.5-3). Phase 1 ran
   under `powersave`/`power`. E11-E15 ran under `performance`/`performance`, boost 1; who switched
   it is UNKNOWN. The root script did not record the state for E16 (UNKNOWN). E16's calibration was
   4.73 iterations/ns vs 3.13 in E13 (VERIFIED), so the clock was higher and E16 throughput is not
   comparable. Browsers were running during E11-E14 at about 1% CPU each (VERIFIED); interleaving
   spreads any effect across locks (INFERENCE).
5. **E16 analysis rule not pre-registered** (VERIFIED). It was written after the per-thread counts
   in the bench JSON were seen and before any trace metric was computed. The specification names
   `perf sched timehist`/`latency`. The analysis reads the raw `sched_switch`/`sched_waking` events
   those tools are built from (`scripts/e16_extract.py`), because each wake-up has to be matched to
   what follows it.
6. **E16 traces not in git** (VERIFIED). The four `.data` files (1.5 GB) are listed in
   `.gitignore`. SHA-256 and sizes are in `results/e16/perf-data.sha256` / `perf-data.sizes`. The
   extracts the analysis reads (4.3 MB) are committed.
7. **Order.** Phase 5 ran before Phases 1-4 at the project lead's request (first-study data only).
   `data-freeze-v2` covers E11-E14 only. E15/E16 were committed separately and tagged
   `data-freeze-v2-root`.
8. **Multiple comparisons.** No correction across exploratory rows. Cells with 5 runs have wide
   uncertainty. The E12 SQLite cells have no `capped` counter (UNKNOWN cap activity there).
9. **Secrets check** (VERIFIED, `git grep` on `revision-1`). No private-key, AWS or GitHub token
   pattern. Two matches of a loose `sk-…` pattern are HTML heading ids in `explainer/book.html`,
   not keys. The root-disk UUID is redacted in `machine.md`.
10. **Untracked on purpose:** `REVISION_PROMPTS.md`, `docs/REVISION_PROMPTS.md` (empty),
    `revision1-draft.patch`, `revision1-results.zip`, `docs/revision1/MORNING_REPORT.md`.

## 8. Decisions (2026-12-20)

The project lead delegated items 1, 2 and 4 ("do what you think is right") and decided items 3 and
5 directly. Each is recorded with its reason, and each can be reversed.

1. **Open-point defaults: kept.** Each default is the literal text of the tagged §5.11: the H5
   span is "both 100 ns phases ... taken together"; H7 uses "the existing definition of
   `scripts/analyze.py`"; H8(b) is the "literal reading"; the H8 reference set is "the static locks
   present in E14 (`park`, `stp:37850`, `spin`)"; the code commit `3edc72d` is named in §5.11 B.
   Choosing another reading now, after the data, would be post hoc. The verdicts in §5 stand.
2. **`ocap`: reported as pre-registered.** H6 stays PARTIALLY SUPPORTED. The paper should add, as
   exploratory, that the cap engaged on at most 0.07% of slow paths, that the S1 T=8 loss happened
   with 0 caps, and that the proposed cause (the shared waiter counter) is untested. A version
   without the counter would be a new pre-registered lock and is not part of this revision.
3. **E17: skipped** (project lead, 2026-12-20). The review's turbo point is therefore not answered
   with data. The paper should say that boost was on in every session whose state was recorded
   (E11-E15, VERIFIED; E16 not recorded). If it is wanted later,
   `sudo ./scripts/revision1_root.sh e17` runs it (40 runs, about 3 minutes; boost set to 0 and the
   previous value restored on exit).
4. **E16 traces: kept in `results/e16/` (gitignored), not uploaded anywhere.** Checksums
   re-verified 2026-12-20: 4/4 OK. Recommended: a copy on a second disk or private storage the
   project lead controls. The committed extracts are enough to re-run the analysis; the traces are
   needed only to extract again.
5. **Push: requested by the project lead** (2026-12-20). `main`, `revision-1` and all tags go to
   `origin` (`github.com/Konxrkjetli/futex-spin-then-park`). Before that the remote had `main` only,
   2 commits behind, and no tags (VERIFIED). The files kept out of git on purpose stay out (§7.10),
   and so do the E16 traces. `revision-1` is not merged into `main` until the revised paper is
   settled.
