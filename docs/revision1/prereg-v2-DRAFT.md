# prereg-v2: DRAFT of section 5.11 (not yet part of `RESEARCH_PHASE.md`)

**Status: APPROVED and merged 2026-12-17 (see STATUS.md). Originally: DRAFT, not tagged, not merged into
`docs/plan/RESEARCH_PHASE.md`. No E11-E17 data exists.** The thresholds in part D are the ones
specified in `REVISION_PROMPTS.md`; I have not changed any of them. Text below the line
"BEGIN SECTION 5.11" is what would be pasted into `RESEARCH_PHASE.md` after approval.
Everything above that line is a note for the approver and is not part of the section.

## Notes for the approver (decisions I could not make for you)

Labels: **VERIFIED** = computed from the text of the spec or seen in a file; **INFERENCE** =
my reading.

1. **Run counts do not match the totals in the Phase 3 prompt.** VERIFIED arithmetic, using
   the matrix exactly as written in part C:

   | Exp | Locks | Runs per lock | Total as written | Phase 3 prompt expects |
   |---|---|---|---|---|
   | E11 | 7 | 10 + 10 + 5 + 5 = 30 | **210** | ~210 (matches) |
   | E12 | 6 | 6 x 10 + 4 x 5 + 2 x 5 = 90 | **540** | ~390 |
   | E13 | 4 | 6 x 10 + (10 + 10 + 5) = 85 | **340** | ~240 |
   | E14 | 5 | 4 x 10 + 2 x 5 = 50 | **250** | ~150 |
   | E17 | 4 | 2 x 5 = 10 | 40 | not stated |

   The differences (150, 100, 100) look like the SQLite cells (E12), the E7 cases (E13) and
   the no-quota/some E7 cells (E14) being counted differently in the estimate. I wrote the matrix
   as specified and the table above. **Please say which is intended before the tag**, because
   Phase 3 will implement whatever the section says. (Cutting a cell later is a deviation.)
2. **H5 span.** "In the 100 ns phases of S1 at T=16" has two readings. I chose the literal pooled
   one (both 100 ns phases of S1, transition windows excluded, as one span) as primary and
   added the per-phase reading as a sensitivity row (D, H5).
3. **H6 and the cap's activity (disclosure, INFERENCE).** In a Phase 1 smoke measurement
   (`code-review.md` section 2.3, not data) the oversubscription cap engaged on 65 of 2.5 M slow
   paths at hold 100 ns and on 0 at hold 1 us and 10 us (T=32, pinned, think 1 us). If that holds in
   E12, part (ii) of H6 ("within 0.98-1.02x of plain ada") will be met almost trivially and part (i)
   will mostly measure plain `ada` vs the fixed budgets. The thresholds are unchanged. The
   disclosure is written into G so the result cannot be read as a surprise.
4. **H7 "starved thread".** I reuse the existing definition (`scripts/analyze.py`: a run is
   starved if in any non-transition phase an active thread completes zero acquisitions).
5. **H8, second conjunct.** "spends 0 ms in park mode in the hold 10 us / quota 400% case if the
   group is never throttled" is conditional. I wrote the most literal reading (an implication per
   run, true vacuously when the run was throttled) and say what happens when no run is
   unthrottled (reported "untestable", the verdict then rests on the first conjunct and is marked
   as such). Alternative readings are listed in the text. Please confirm or replace.
6. **H8, reference set for the H4 bound (b).** E14 has only three static locks (`park`,
   `stp:37850`, `spin`). I define "best static" as the minimum p99.9 over those three, taken from
   E14's own interleaved runs. The first study's bound used all of S.
7. **Code the experiments will run.** Commit `3edc72d` on `revision-1`. The patch was a
   **reconstruction** (md5 `a67da07e4a987425a42090fc44744729`), reviewed without changes
   (`code-review.md`). The section says so.
8. **Phase 3 is blocked** until you approve, merge this text into `RESEARCH_PHASE.md`, commit,
   and create the annotated tag `prereg-v2`.

---

## BEGIN SECTION 5.11

### 5.11 Revision 1 (prereg-v2) (written 2026-12-17, before any E11-E17 data)

This section answers the peer-review round on the first study (`prereg-v1`,
`prereg-v1-p3`, `data-freeze-v1`). It adds experiments, locks and hypotheses H5-H8. It
changes **no** threshold, workload, definition or verdict rule of `prereg-v1`/§5.8 and does not
re-open H1-H4. It is committed and tagged `prereg-v2` before any E11-E17 data exists. The
machine is the same laptop as in the first study; **generality is not claimed.**

**A. Why (reviewer points answered).**
1. *Spin-loop confound.* `stp` spins with one `pause` per poll; the `spin` lock uses
   test-and-test-and-set with capped exponential back-off. Differences between the two may come
   from the loop, not from parking. → E11.
2. *Policy A vs a fixed 38 µs budget.* Does the adaptive budget add anything over `stp:37850`? → E12
   (and the exploratory analysis A1 on existing data).
3. *Oversubscription-aware baseline.* Is Policy A's weakness at T=32 an oversubscription effect
   that a simple cap removes? → E12.
4. *A fair baseline.* A FIFO lock cannot barge, so it separates barging from parking. → E13.
5. *Throttle-detector fix.* The first detector compares a 1 ms usage rate with the quota rate; a
   period-aware detector compares usage within the current quota period. → E14.
6. *Idle-state sensitivity.* The 11x wake-up spread in E1 may come from deep C-states. → E15
   (exploratory, root).
7. *Barging mechanism.* The starvation explanation (releaser re-acquires before the woken waiter
   runs) was inferred, not observed. → E16 (exploratory, root).
8. *Turbo.* Boost stayed on in the first study. → E17 (exploratory, optional).

**B. New locks (code: commit `3edc72d` on branch `revision-1`).** The first-study code paths
(`stp`, `park`, `spin`, and the defaults of `ada`/`hedge`/`ta`) are unchanged, except that the
reviewed patch adds options that are off by default. Provenance: the patch
(`revision1-draft.patch`) was reconstructed from the specification after the original draft was
lost (md5 `a67da07e4a987425a42090fc44744729`); it was reviewed and tested before any data
(`docs/revision1/code-review.md`) and applied unchanged. Costs and behaviour of the default
`ada` path are in that file (about four extra predictable branches per slow path, spin loop
unchanged).

| Lock | Spec | Definition |
|---|---|---|
| `stpb:<ns>` | `stpb:9450`, `stpb:37850` | `stp` with the spin loop of `lock_spin.c`: test-and-test-and-set, back-off 1, 2, 4, 8, 16 pauses (cap 16), deadline checked once per poll |
| `ticket:<ns>` | `ticket:0`, `ticket:4750` | FIFO ticket lock: spin up to `<ns>` on the TSC, then park with a futex bitset keyed by ticket; `ticket:0` parks at once |
| `ada` option `bo=1` | `ada:beta=8,bo=1` | Policy A with the `lock_spin.c` back-off loop in the spin phase |
| `ada` option `ocap=<ns>` | `ada:beta=8,ocap=2350` | Policy A: while (spinners including me) ≥ usable CPUs (`sched_getaffinity` of the lock's creator), the spin budget is capped at `ocap` ns. Only spinners are counted |
| `ta` option `tdet=2` | `ta:base=ada,beta=8,tdet=2` | "imminent" = CPU used since the start of the current quota period (period starts detected by `nr_periods` increments) ≥ θ × quota |

Fixed parameters, **not tuned**: `ocap` = 2350 ns (= b1 = ½ × the E1 reference median 4728.9 ns,
rounded to 50 ns); `ta2` = `ta` with `base=ada`, β = 8, θ = 0.9, poll 1 ms, hold 1-64 periods,
`tdet=2` (the frozen `ta` parameters plus `tdet=2`). All specs append their option string to
`policy_spec(...)` (the frozen `w0`, arms, window, alpha, wcap).

Labels used in files: `ada-b1` = `policy_spec("ada", 1)`; `ada` = `policy_spec("ada", 8)`
(frozen); `ada-bo` = frozen + `,bo=1`; `ada-ocap` = frozen + `,ocap=2350`; `ada-ocap-bo` =
frozen + `,ocap=2350,bo=1`; `ta2` = `policy_spec("ta", 8, base="ada", ta=TA_PARAMS)` + `,tdet=2`.

**C. Experiments.** All pinned (cores-first), think time 1 µs unless stated, 200 ms warm-up,
10 ms windows, same harness, runs of all locks interleaved within one experiment in one seeded
random order, one session each.

| ID | Locks | Workloads (runs) | Runs |
|---|---|---|---|
| **E11** spin loop | `spin`, `stp:9450`, `stp:37850`, `stpb:9450`, `stpb:37850`, `ada`, `ada-bo` | S1 at T = 8 and 16 (10 each, as E4); steady hold 100 ns and 1 µs at T = 16 (5 each, 2 s) | 7 × 30 = **210** |
| **E12** Policy A ablation | `ada-b1`, `ada` (frozen), `ada-ocap`, `ada-ocap-bo`, `stp:37850`, `stp:2350` | the six E6 workloads: S1, S2, R1 × T ∈ {8, 16} (10 each); steady T = 32 at holds 100 ns, 1, 10, 50 µs (5 each, 2 s); SQLite through the shim (E9 pattern) at T = 16 and 32 (5 each) | 6 × 90 = **540** |
| **E13** fair baseline | `ticket:0`, `ticket:4750`, `park`, `stp:37850` | the six E6 workloads (10 each); E7 cases hold 10 µs at quota none (5), 400% (10), 200% (10), T = 16, period 100 ms | 4 × 85 = **340** |
| **E14** throttle detector v2 | `ta2`, `ta` (frozen), `park`, `stp:37850`, `spin` | the full E7 matrix: holds 1 and 10 µs × quota 200%, 400% (10 each); × quota none (5 each) | 5 × 50 = **250** |
| **E15** idle-state sensitivity (exploratory) | the E1 wake-up benchmark | the 12 unloaded E1 conditions with every cpuidle state whose exit latency is above 1 µs disabled; 3 runs. Root, run by the user | 36 |
| **E16** barging trace (exploratory) | `park`, `stp:37850`, `ada` (frozen), `ticket:4750` | one S1 T = 8 run each under `perf sched record`. Root, run by the user | 4 |
| **E17** turbo off (exploratory, optional) | `ada`, `stp:37850`, `spin`, `stpb:37850` | E6 S1 T = 16 and R1 T = 16, 5 runs each, `cpufreq/boost` = 0 | 4 × 10 = 40 |

E7-style cells use the E7 launcher (one systemd transient scope per run,
`CPUQuota` and `CPUQuotaPeriodSec=100ms`); the no-quota cells use a scope without a quota.
Every run's counter check must pass; invalid runs are re-run and counted (§5.6).

**D. Hypotheses** (all confirmatory; thresholds fixed here; interval rule of §6.1 and C1/C2).

- **H5 (E11, spin-loop confound).** *In the 100 ns phases of S1 at T = 16, `stpb:37850` reaches
  ≥ 0.95 × the throughput of `spin`.*
  - Span: the non-transition portions of both 100 ns phases of S1 at T = 16, taken together
    (throughput per run = ops in the span / span duration, mean over runs, as C2).
  - Justification of 0.95: if the loop is the cause of the gap between `stp` and `spin`, then giving `stp` the
    `spin` loop should close it almost fully; a 5% margin allows for run-to-run drift that the
    interleaved design only partly removes and is tighter than H3's 0.85, because this is a
    mechanism test, not a "good enough" test. Supported if the point estimate is ≥ 0.95 and the
    95% interval does not contain 0.95; refuted if < 0.95 under the same interval condition;
    otherwise inconclusive (§6.1).
  - Sensitivity (not the verdict): each 100 ns phase separately; reported with both results.
- **H6 (E12, Policy A with the cap).** *(i) On the four steady T = 32 cells (holds 100 ns,
  1, 10, 50 µs), `ada-ocap` reaches ≥ 0.95 × the best of {`stp:2350`, `stp:37850`} in every cell; and
  (ii) on the six E6 workloads its throughput is within 0.98-1.02 × that of plain `ada`.*
  - "The best of" = the higher of the two locks' mean throughput in that cell. Each part is judged
    by the C1 AND rule (met in every cell; not met if any cell is not met; inconclusive
    otherwise). The ratio in (ii) is per workload, and a cell meets (ii) if its point estimate is in
    [0.98, 1.02] and its interval lies inside [0.98, 1.02].
  - Justification: 0.95 asks whether the cap lets Policy A match the best of the two fixed
    short/long budgets at oversubscription, with a 5% margin as in H5. 0.98-1.02 is a narrow "no harm"
    band: where there is no oversubscription the cap should not change behaviour, so a change of
    more than 2% in either direction counts as an effect. (Its width is a judgement; I did not
    check it against the harness's session-to-session drift, which Phase 6 can report.)
  - Supported if both parts hold, **partially supported if exactly one part holds**, refuted if
    neither.
- **H7 (E13, fair baseline).** *`ticket:0` and `ticket:4750` have zero runs with a starved thread on
  every E13 workload.*
  - Starved = the existing definition of `scripts/analyze.py`: in some non-transition phase of
    the run an active thread completed zero acquisitions. Workloads: the six E6 workloads
    and the three E7 cases.
  - Justification: a FIFO lock serves tickets in order, so every waiter that has taken a ticket
    is served within (queue length) hand-offs; zero starved runs is a deterministic prediction, and
    a single starved run refutes it. No interval applies; the verdict is the count. Supported if
    the count is 0 for both locks on every workload; refuted if any workload has ≥ 1;
    there is no inconclusive state.
- **H8 (E14, throttle detector v2).** *(a) `ta2` meets both H4 bounds in ≥ 3 of the 4
  throttled cases (holds 1, 10 µs × quota 200%, 400%); and (b) in the hold 10 µs / quota 400%
  case, `ta2` spends 0 ms in park mode in every run in which the group is never throttled.*
  - H4 bounds as §5.6: (1) p99.9(`spin`) / p99.9(`ta2`) ≥ 2; (2) p99.9(`ta2`) ≤ 1.10 × the
    lowest p99.9 among the static locks present in E14 (`park`, `stp:37850`, `spin`).
  - Conjunct (b), literal reading: for each run of that case with `nr_throttled` delta = 0 over the
    measured window, `park_ms` must be 0; it is vacuously satisfied by throttled runs. If no run in
    that case was unthrottled, (b) is reported "untestable" and the verdict is decided on (a) and
    marked as such. Alternative readings (a per-case mean of `park_ms`, or `park_ms` / duration
    ≤ 1%) are shown as sensitivity rows only.
  - Justification: 3 of 4 tolerates one case failing as the first study's `ta` did at hold 10 µs; (b)
    tests the specific defect of the old detector, a trigger without throttling, which should vanish
    when "imminent" is judged within the period.
  - Supported if (a) and (b) hold; partially supported if one holds; refuted if neither.

All other analyses of E11-E17 are exploratory and labelled so.

**E. Analysis rules.** As §6.1 and C1/C2: the point estimate decides, a 95% bootstrap interval
(2,000 resamples, runs resampled independently per lock) that contains the threshold makes the
bound inconclusive. New for these experiments:
- per-run quantiles (median and IQR across runs) next to the pooled quantiles;
- throughput per core-second (mean throughput / mean `cpu_util`);
- waiting-time-weighted p99 and worst-thread p99 as the primary *descriptive* tail metrics
  for E12-E14 (the verdicts of H5-H8 use the metrics stated in D);
- for the best static lock, a held-out split (select on runs 0-4 by the §5.6 rule, evaluate on runs
  5-9) as a robustness view next to the C2 rule. It is reported, it does not change a verdict.
- the share of slow paths capped (`capped` / `slow`) per workload for the `ocap` locks, and the
  detector counters (`triggers`, `park_ms`, `helper_cpu_ms`) for `ta`/`ta2`.

**F. Known deviations carried over.** Run counts below the planned 30; turbo on (E17 tests it);
2,000 bootstrap resamples. The governor and EPP of this machine are `powersave`/`power` today; the first
study recorded `performance`/`performance` (`docs/revision1/machine.md`). Phase 4 states which
setting was used. The kernel is 7.2.8-9 now vs 7.2.5-3 in the first study. Comparisons are made
only within an experiment, whose locks are interleaved.

**G. Disclosures before E11-E17 (nothing below is experiment data; it is not used to set a
threshold).**
1. *Phase 1 tests and smoke runs* (1-3 s, scratch output outside `results/`): lock correctness
   tests, a throttled `bench` run of the old and new `ta` detector at quota 200% and 400% (16
   threads, hold 1 µs: 1,990 and 360 triggers old, 776 and 150 new), uncontended and contended
   timing of the patched and unpatched `ada`, and a `ticket` sweep (hold 1 µs, T = 2, 8, 16).
2. *What they showed*: `ticket:<ns>` costs about 5 µs per operation at T ≥ 8 unless its budget
   covers the queue wait, with one futex wake per operation (a FIFO lock hands over to a parked
   waiter); the `ocap` rule engaged on 65 of 2.5 M slow paths at T = 32, hold 100 ns, and on
   none at holds 1 and 10 µs (§D, note 3 above); `tdet=2` can use stale period state after an idle gap.
3. *The first-study data and its analyses A1-A6* (`docs/revision1/`) existed before this section was
   written (they ran earlier, by decision of the project lead). The thresholds in D came from
   the project's specification, not from those numbers.
4. *The patch was reconstructed* (B); the reconstruction, not the original draft, is what is tested.

## END SECTION 5.11
