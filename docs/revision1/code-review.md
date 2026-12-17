# Revision 1, Phase 1: code review and test of `revision1-draft.patch`

Date: 2026-12-17. Branch `revision-1`. Labels: **VERIFIED** (I saw it, or ran it),
**INFERENCE** (follows from what I saw, not directly observed), **UNKNOWN**.

## 0. Provenance of the patch

**VERIFIED.** `revision1-draft.patch` was **reconstructed from the specification in
`REVISION_PROMPTS.md`** on 2026-12-17, because the original draft was lost. It has the
same five features and the same ten files as the original, but is **not byte-identical
to it**. The file is untracked and not committed.

| Item | Value |
|---|---|
| File | `revision1-draft.patch` (670 lines) |
| md5 | `a67da07e4a987425a42090fc44744729` |
| Applied with | `git apply --3way` (all 9 modified files applied cleanly; `src/lock_ticket.c` is new) |
| Changes made to the patch during review | **none** (the committed tree equals the patch exactly) |

Consequence: everything below describes the reconstructed patch, not the original draft.
Any statement in the paper about "the draft" must say so.

Machine caveat (applies to every number below): **VERIFIED** governor `powersave`,
EPP `power`, boost on (see `machine.md`). I did not change any setting. The first
study ran with `performance`/`performance`. Absolute times below are therefore
not comparable with `results/overhead` of the first study (see section 6).

## 1. What the patch does (five features)

| Feature | Where | Spec |
|---|---|---|
| (a) `stpb:<ns>` | `lock_futex.c` | `stp` with the `lock_spin.c` spin loop (TTAS + capped exponential back-off, cap 16 pauses) |
| (b) `ocap=<ns>` | `lock_adaptive.c`, `policy.c/h` | Policy A only: while spinners (me included) >= usable CPUs, the spin budget is capped at `ocap` |
| (c) `ticket:<ns>` | `lock_ticket.c` (new) | FIFO ticket lock, bounded spin, then futex park |
| (d) `tdet=2` | `lock_adaptive.c` | `ta` "imminent" = CPU used since the start of the current quota period >= theta x quota |
| (e) helper CPU time | `lock_adaptive.c` | `helper_cpu_ms` in the `ta` JSON |
| plus | `bo=1` on ada, `capped` counter in bench JSON, tests | |

## 2. Review findings

### 2.1 `lock_ticket.c`

- **Packing / idle state. VERIFIED by reading and by test.** State is one 32-bit word
  `(serving << 16) | next`. Unlock stores **0** exactly when the next ticket would equal
  `next` (nobody queued). A non-idle state never has `serving == next` (unless 65,536
  threads queue). So the lock is idle **iff `word == 0`**, and the shim's trylock
  (CAS 0 -> 1 on the first word, `shim.c:21`) means "take ticket 0 while serving 0",
  which is a legal ticket-lock state. `word` is the first member (offset 0).
  Tests: `make test-shim` (8 threads) and `FL_SHIM_LOCK=ticket:4750` at T=8 and T=32 all
  returned `counter_ok True`.
- **Lost wake-up. VERIFIED by reading, not by proof.** Dekker pairing with seq_cst on all
  four operations (waiter: `sleepers++`, load word; unlocker: CAS word, load sleepers).
  If the waiter's load precedes the unlocker's CAS, the kernel's value check in
  `FUTEX_WAIT_BITSET` fails (EAGAIN) once the word changed, or the waiter is queued
  before the wake. The wake carries the bit of the ticket just served, the waiter sleeps
  on the bit of its own ticket. Tickets 32 apart share a bit; the wrong waiter re-sleeps
  (harmless). TSan: no warnings.
- **Wrap-around. VERIFIED by reading.** Ticket taking is a CAS loop that increments only the
  low 16 bits, so a carry cannot reach `serving`. Comparisons are by equality. Safe up to
  65,535 simultaneous waiters. **UNKNOWN**: not exercised past 65,536 acquisitions in a
  single busy period, but all test runs (2 M acquisitions each) cross the 16-bit wrap
  repeatedly whenever the lock stays non-idle, and passed.
- **budget = 0 (`ticket:0`). VERIFIED.** Skips the spin loop; goes to the park loop, which
  checks the word first and does not sleep if it is already its turn. Ran at T=2/8/32:
  pass, `spin_acq=0`.
- **Unlock never calls the kernel without a sleeper. VERIFIED by reading:** the wake is
  guarded by `nw != 0 && sleepers != 0`. Observed side effect (not a bug): the guard is
  "any sleeper", not "the next ticket holder sleeps", so an unlock can issue a wake
  syscall whose bit matches nobody. Not changed.
- Cosmetic: `parks` counts calls to `FUTEX_WAIT`, including ones that return EAGAIN, so
  `parks/op` can exceed `wakes/op` (seen: 1.60 vs 0.88 at T=8, `ticket:4750`).

### 2.2 `lock_futex.c` `stpb`

**VERIFIED by reading** against `lock_spin.c`: same TTAS structure, same back-off (start 1,
double, cap 16, back-off state persists across failed attempts), same pause count. Differences,
all necessary: it takes the lock with CAS 0 -> 1 (the futex word can be 2, an exchange to 1
would erase the "sleepers" mark), it checks the TSC deadline once per poll, and it parks
exactly like `stp` (same `exchange(2)` loop). The comment "about 230 ns at the cap" matches
`lock_spin.c` and the first study's `pause_ns` = 13.9 (16 x 13.9 = 222 ns); **INFERENCE**
that this still holds under `powersave` (not re-measured). `FL_BACKOFF_MAX` (lock.h) and
`SPIN_BACKOFF_MAX` (lock_spin.c) are both 16 but defined twice; a comment says to keep them
equal. Not changed.

### 2.3 `lock_adaptive.c`

- **`nwait` only touched when `ocap > 0`. VERIFIED.** The increment is guarded by
  `unlikely(s->ocap_tsc) && budget`; every decrement is guarded by `counted`. With
  `ocap=0` the disassembly contains no `lock xadd` before the spin loop.
- **`nwait` counts only spinners and is decremented on every exit path. VERIFIED.** Reading:
  the increment happens immediately before the spin phase; the decrement is on the spin-success
  return (both `bo` branches) and after the loop on timeout. A forced-park (`ta`, budget 0) is
  never counted. Dynamic check (scratch copy with a print in `ada_destroy`): `nwait == 0` at
  destroy after 1.2 s runs of `ada:beta=8,ocap=2350`, `...,bo=1`, `ocap=1,bo=1` and plain
  `ada:beta=8`, at T=8 and T=32 (8 of 8).
- **Rule as specified: `n >= ncpu` with `n` including me** equals "spinners + holder > CPUs".
  `ncpu` is `sched_getaffinity` of the thread that creates the lock. **VERIFIED** that
  `bench` creates the lock before pinning workers and that `topo_cpu_order` uses the same
  affinity mask, so `ncpu` equals the CPU set the workers use (16). Under a CPU **quota**
  `ncpu` stays 16 (the cap does not see the quota; by design, `ta` covers that).
- **How often the cap fires. VERIFIED (measurement, `bench`, pinned, think 1 us, T=32,
  `ada:beta=8,ocap=2350`, 1.5 s):** capped = 65 of 2.5 M slow paths at hold 100 ns, and 0
  at hold 1 us and 10 us. In `test_locks` (no think time) T=32 it was 19,677 of 1.37 M
  (1.4 %). **INFERENCE**: with 16 CPUs and a think time, fewer than 16 threads are inside
  their spin phase at once, so the rule as written is almost inert on the E12 steady
  workloads. This does not break the code, but it means H6 may be decided by "ocap changes
  nothing". The experiment will report the capped share per workload (Phase 2 text should say so).
- **Policy A is unaffected by the cap. VERIFIED by reading `pol_update`:** `budget_tsc` is
  recomputed from `w_hat`; the cap is applied to a local copy only. The regret logs
  (`cost_real`) use the capped budget (`o->b_ns`), which is what actually happened.
- **`bo=0, ocap=0, tdet unset: identical behaviour. VERIFIED (disassembly).** See section 5.
- **`tdet=2`. VERIFIED by reading and by a throttled run.** A new period is detected via
  `nr_periods` change; usage since that poll is compared with `theta * quota`. On a real
  cgroup (`CPUQuota=200%/400%`, 16 threads, 3 s) `nr_periods` advanced 30 times (100 ms
  period), and `tdet=2` produced 776 and 150 triggers (quota 200 % and 400 %) against
  1,990 and 360 for the old rate detector. The cause of the difference is **INFERENCE**: the old
  detector compares a 1 ms rate with the quota rate, so a short burst triggers it. One limitation, **not a bug for the planned experiments, not changed:**
  the kernel stops incrementing `nr_periods` while the group is idle, so after an idle gap
  `period_usage0` is stale (**INFERENCE**: a false trigger can fire early by at most the usage
  carried over, which is small because the period before the gap was idle). The code comment
  "can only delay a trigger, never cause a false one" is true for the start-of-period
  undercount but not for this stale case.
- **`helper_cpu_ms`. VERIFIED.** `ada_report` runs before `ada_destroy` (bench.c:574 vs :662),
  so the helper is alive when `pthread_getcpuclockid` is called. Observed 27.8 to 33.1 ms of
  helper CPU per ~3.2 s run (about 0.9 to 1.0 % of one CPU at the 1 ms poll).

### 2.4 Other files

`lock_registry.c` matches the spec name by exact length (`stp` vs `stpb` cannot collide;
VERIFIED by running `stpb:100` and `stp:4750` in the same binary). `policy.c`: `ocap`
is rejected for non-Policy-A kinds (checked last, so `base=` order does not matter);
`pol_default` zeroes the new fields (it `memset`s). `ta:...` default base is hedge, so
`ta:ocap=...` without `base=ada` is rejected (VERIFIED by reading `pol_parse`).
`bench.c` aggregates and prints `capped`; `tests/test_locks.c` runs the new specs.

### 2.5 Changes made

**None.** I found no defect that needed a change under "fix real bugs, do not redesign".
The observations above are recorded, not changed.

## 3. Build

`make clean && make all && make tsan` (gcc 16.2.1 20260810, `-Wall -Wextra`):
**VERIFIED zero warnings and zero errors** in both builds (build logs searched for
`warning|error`, no match).

## 4. Tests (VERIFIED, run on this machine, 2026-12-17)

| Test | Result |
|---|---|
| `./build/test_locks` (21 specs x T=2/8/32, 2 M acquisitions each) | **63/63 PASS**, zero overlaps (`phase1-test-locks.log`) |
| `./build-tsan/test_locks --total 200000 --watchdog 300` | **63/63 PASS**, **0** ThreadSanitizer warnings (`phase1-tsan.log`) |
| `make test-shim` (park, spin, stp:4750, ada, hedge, 8 threads) | all `counter_ok True` |
| shim `FL_SHIM_LOCK=ticket:4750`, T=8 and T=32 | `counter_ok True` both |
| shim `FL_SHIM_LOCK="ada:beta=8,ocap=2350"`, T=8 and T=32 | `counter_ok True` both |
| `systemd-run --user --scope -p CPUQuota=50% -- ./build/test_locks "ta:base=ada,beta=8,tdet=2"` | **3/3 PASS** (T=2/8/32; `forced` 35 k/195 k/226 k, so the detector triggered) |

## 5. Branch cost of the patch on the `ada` slow path (bo=0, ocap=0)

Method: `objdump -d` of `ada_lock` in the unpatched `main` build and the patched build
(same compiler and flags). **VERIFIED.**

- **Fast path** (first 14 instructions: `cmpxchg`, `ret`, prologue): identical except relocated
  TLS offsets and jump targets.
- **Spin loop** (`pause; mov; test; cmpxchg; rdtsc; shl; or; cmp; jb`): **identical, instruction
  for instruction. No new branch inside the loop.**
- **Straight-line path from the first `rdtsc` to the first `pause`:** 27 instructions before,
  31 after (+4 static); executed conditional branches on that path: **4 before, 7 after**
  (+3), plus 1 unconditional `jmp`.
- **At exit** (spin success or timeout): +1 `test sil,sil; jne` (`counted`).
- So **about 4 extra, perfectly predictable conditional branches per slow path** (your
  estimate was about 4; the spec allowed 1). They are: `ocap_tsc != 0`, `cfg.bo`, an
  `arm == -1` split that the compiler introduced (it no longer knows `arm` statically
  because the `ocap` block can merge paths), and `counted` at exit. All are thread-constant, so
  the predictor sees one outcome each.
- **Measured effect. VERIFIED measurement, INFERENCE on cause.** `bench`, `ada`, 8 alternating
  runs of 1 s, baseline (`main`) vs patched, powersave governor:

  | Workload | Baseline median ops/s | Patched median ops/s | Ratio | Ranges overlap? |
  |---|---|---|---|---|
  | T=2, hold 100, think 100 | 4,324,916 | 4,268,913 | 0.987 | no (base 4.305-4.336 M, new 4.237-4.291 M) |
  | T=8, hold 100, think 1000 | 3,532,960 | 3,586,788 | 1.015 | no (base 3.525-3.539 M, new 3.575-3.597 M) |
  | T=16, hold 1000, think 1000 | 487,088 | 411,292 | 0.844 | yes (base 404-546 k, new 405-443 k) |

  The two low-noise cells differ in sign (-1.3 %, +1.5 %), so I attribute them to code layout
  and frequency rather than to the branches. T=16 is a noisy adaptive regime (ranges overlap).
  **Judgement: acceptable.** The extra work is a handful of cycles on a path that already
  executes two `rdtsc` (about 20 ns each) and, when it fails, a futex call of microseconds;
  the spin loop and the uncontended path are unchanged. If the paper needs "no change at all" it
  should say "the default `ada` path differs from the frozen code by four predictable
  branches per slow path and no change in the loop", not "identical code".

## 6. Overhead: uncontended lock+unlock (ns)

Method: same as `src/calib.c` `cmd_timer` (100,000 warm-up pairs, then 5,000,000 pairs timed
with `tsc_ordered`), via a scratchpad driver (`calib.c` has a fixed lock list and is not on
the allowed-files list), compiled with the project's `CFLAGS`. 5 runs each; median (range).
Raw lines: `phase1-overhead.jsonl`.

| Lock | Patched build, median (range) | Unpatched `main` build, median (range) | First study (`results/overhead`, 3 runs) |
|---|---|---|---|
| park | 4.55 (4.36-4.84) | 4.50 (4.41-4.88) | 2.93-3.21 |
| stp:4750 | 4.57 (4.50-4.60) | 4.41 (4.32-4.89) | (stp:1000) 3.40-3.53 |
| **stpb:4750** | **4.42** (4.35-4.60) | n/a | n/a |
| **ticket:0** | **7.73** (7.72-7.74) | n/a | n/a |
| ada (default) | 5.08 (4.83-5.18) | 4.85 (4.82-4.98) | 3.38-3.42 |
| **ada bo=1,ocap=2350** | **5.02** (4.60-5.07) | n/a | n/a |
| none (loop only) | 4.76 / 2.86 (bimodal) | 4.76 / 2.86 | 2.22-2.79 |

An extra 8 interleaved runs of `ada`: baseline median 4.79, patched 4.82 (ranges overlap).

**Caveat (required): the machine is on governor `powersave` / EPP `power`, not
`performance`.** The `none` row is bimodal (4.76 vs 2.86 ns for the same empty loop within one
session), which shows that the clock moved between runs. **INFERENCE:** the absolute values here
are about 1.4x those of the first study for that reason, and only comparisons inside one
table row group (same session, interleaved) are meaningful. Read the table as: the new locks'
fast paths cost the same as `park`/`stp` (`stpb`, `ada`+options), except **`ticket:0` is about 3 ns
slower** (**INFERENCE**: two seq_cst read-modify-writes plus the CAS loop and the packed-word
arithmetic, versus one CAS and one atomic subtract). No threshold was applied.

## 7. `ticket:<ns>` costing about 8 us per operation at T >= 8: inherent or a bug?

**Verdict: inherent to FIFO plus parking (a lock convoy). It is not a bug in the lock.**
**VERIFIED** with `bench`, hold 1 us, think 1 us, 1.5 s per cell, counter check passed in all:

| Lock | T | ns/op | spin_acq / slow | wakes / op |
|---|---|---|---|---|
| ticket:0 | 8 | 5,130 | 0.00 | 0.88 |
| ticket:4750 | 8 | 5,069 | 0.00 | 0.88 |
| ticket:37850 | 8 | 1,368 | 1.00 | 0.00 |
| ticket:5000000 | 8 | 1,362 | 1.00 | 0.00 |
| stp:4750 (barging allowed) | 8 | 1,207 | 0.94 | 0.59 |
| ticket:4750 | 16 | 6,702 | 0.00 | 0.88 |
| ticket:37850 | 16 | 6,723 | 0.00 | 0.88 |
| ticket:200000 | 16 | 2,409 | 0.99 | 0.00 |
| ticket:0 / ticket:4750 | 2 | 4,651 / 1,153 | 0.00 / 1.00 | 0.88 / 0.00 |

Mechanism (**INFERENCE from the table**): in a FIFO lock the next ticket holder is always the
thread that has waited longest. When the queue is deeper than the spin budget covers, that thread
has already given up spinning and is parked, so **every hand-off is a futex wake plus a scheduler
wake-up** (wakes/op = 0.88, about equal to slow/op; spin success 0 %). The lock then idles for one
wake-up latency (about 4 to 7 us on this machine) per operation, which is the 5 to 8 us
per op seen. A barging lock avoids this because a spinning thread can take the lock while the woken
thread is still being scheduled. Evidence that this is a property and not a defect: the same
lock with a budget long enough to cover the queue wait (`ticket:37850` at T=8,
`ticket:200000` at T=16) runs at 1.4 to 2.4 us/op with zero wakes, and the counter check and
TSan pass. The queue wait grows with T (T x hold), so the budget that avoids the convoy grows with T.
Expect `ticket:4750` in E13 to behave like `ticket:0` at T >= 8 (cost about 5 to 8 us/op); that is
the point of a fair baseline, and the paper must not read it as a bug.

## 8. Things the next phases should know

1. **ocap rarely fires** on pinned T=32 steady workloads with think time (section 2.3). The
   H6 text and the E12 analysis should report the capped share.
2. **`tdet=2` limitation** after idle gaps (section 2.3).
3. **`ticket:4750` is convoy-bound** at T >= 8 (section 7); `ticket:0` and `ticket:4750` are
   effectively the same lock there.
4. **Governor caveat** applies to every number in this file.
