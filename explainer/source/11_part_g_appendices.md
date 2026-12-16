# Part G: Appendices

---

## Appendix A: Exhaustive Glossary of Systems Terms

- **Acquire Semantics:** A memory ordering constraint on a load operation ensuring that no subsequent memory reads or writes in program order can be reordered before this operation.
- **Adjacent-Line Prefetcher:** A CPU hardware prefetcher that automatically fetches a 128-byte aligned pair of 64-byte cache lines whenever a cache miss occurs.
- **Atomic Operation:** A machine instruction that executes as an indivisible unit from the perspective of all other CPU cores, preventing data races.
- **Barging:** When an active or spinning thread acquires an uncontended lock while a previously sleeping thread is in the process of being awakened from the kernel.
- **C-States (CPU Idle States):** Hardware power-saving states ($C0$ active, $C1$ halt, $C2/C3$ deep sleep) that power down internal core units when idle. Waking requires physical transition latency.
- **CFS Bandwidth Control:** The Linux Completely Fair Scheduler subsystem enforcing CPU resource quotas on control groups (`cgroups v2`) via `cpu.max`.
- **Coordinated Omission:** A measurement distortion where load generators pause during system outages, failing to record requests that should have arrived and artificially truncating the latency tail.
- **Critical Section:** A block of code accessing shared resources that must be protected by mutual exclusion.
- **Deadlock:** A state where two or more threads are permanently blocked, each waiting for a lock held by another.
- **EXP3 (Exponential-Weight Algorithm for Exploration and Exploitation):** An adversarial multi-armed bandit algorithm that updates chosen arms using importance-weighted cost estimators.
- **False Sharing:** When independent variables modified by different CPU cores reside on the same physical cache line, causing unnecessary interconnect invalidation traffic.
- **Fast Userspace Mutex (futex):** A Linux synchronization mechanism combining a user-space 32-bit integer for uncontended fast paths with an operating system kernel wait queue for contention.
- **Hedge Algorithm:** A multi-armed online learning algorithm (Freund & Schapire, 1997) that maintains an exponential weight distribution over candidate actions using full-information feedback.
- **Invariant TSC:** An x86 hardware Time Stamp Counter (`rdtsc`) that ticks at a constant frequency independent of CPU core operating frequency, Turbo Boost, or power-saving states.
- **Jain's Fairness Index:** A mathematical metric measuring the equity of resource allocation across $n$ contending threads, ranging from $1/n$ (worst) to $1.0$ (perfect fairness).
- **Lock-Holder Preemption:** When the operating system scheduler deschedules a thread that currently holds a lock, causing all contending threads to stall.
- **Lost Wake-Up:** A concurrency race condition where a thread receives an unlock notification before entering the kernel sleep queue, resulting in perpetual deadlock.
- **Memory Barrier / Fence:** A CPU instruction (`lfence`, `sfence`, `mfence`) that constrains instruction reordering across the barrier.
- **Mutual Exclusion:** The property ensuring that at most one thread executes within a critical section at any given time.
- **Non-Parametric Bootstrap:** A statistical technique that estimates confidence intervals by resampling observed data with replacement without assuming a normal Gaussian distribution.
- **Non-Stationary Workload:** An application workload whose concurrency, critical section duration, or arrival rates shift dynamically over time.
- **P-State (Performance State):** Dynamic CPU voltage and frequency scaling levels governed by governors (e.g., `powersave` vs. `performance`).
- **Release Semantics:** A memory ordering constraint on a store operation ensuring that all preceding memory reads and writes are committed and visible before the store takes effect.
- **Simultaneous Multithreading (SMT):** Hardware architecture allowing multiple logical execution threads to share a single physical CPU core's execution pipelines.
- **Ski-Rental Problem:** An online optimization problem modeling decisions with continuous operational costs versus fixed termination penalties.
- **Spin-Then-Park:** A two-phase synchronization primitive where a thread spins in user space for a bounded time budget before entering the kernel to sleep.
- **Test-and-Test-and-Set (TTAS):** A spinlock algorithm that polls an atomic variable using relaxed shared loads, executing an atomic write only when the lock appears free.
- **ThreadSanitizer (TSan):** A compiler-based instrumentation framework that tracks memory access shadow bytes to detect data races at run time.

---

## Appendix B: Command Reference and Execution Cheatsheet

### 1. Build and Test Commands
```bash
# Build all release binaries and shared libraries into build/
make

# Execute lock correctness test suite (all locks, T=2, 8, 32)
make test

# Execute correctness test suite under ThreadSanitizer
make test-tsan

# Execute automated 15-check harness validation suite
make validate

# Snapshot machine hardware and OS state into results/manifests/
make manifest

# Clean compilation artifacts
make clean
```

### 2. Microbenchmark Commands
```bash
# Calibrate TSC frequency and work-loop rate
./build/calib tsc-hz

# Measure timer overhead, pause cost, and uncontended lock latency
./build/calib timer

# Verify cross-CPU TSC synchronization ping-pong
./build/calib tsc-sync 2 4

# Measure adaptive policy execution overhead
./build/calib policy

# Run wakebench: sleeper on CPU 2, waker on CPU 4, 1 ms idle delay
./build/wakebench --sleeper 2 --waker 4 --idle-us 1000 --samples 20000 --out wake.csv
```

### 3. Lock Benchmark Commands
```bash
# Steady workload: 8 threads, 1 us hold, 1 us think, 2 seconds duration
./build/bench --lock stp:4750 --threads 8 --hold-ns 1000 --think-ns 1000

# Phase-changing workload (Schedule S1): hold shift 100ns -> 20us -> 100ns
./build/bench --lock park --threads 4 \
    --phase 100:1000:4:1500 --phase 20000:1000:4:1500 --phase 100:1000:4:1500 \
    --windows-out windows.csv --hist-out hist.csv

# Run under container CPU quota (200% quota, 100ms period)
systemd-run --user --scope --quiet -p CPUQuota=200% -p CPUQuotaPeriodSec=100ms -- \
    ./build/bench --lock ta --threads 16 --hold-ns 1000 --think-ns 1000
```

### 4. Real-Application SQLite Interposition Commands
```bash
# Run SQLite benchmark with native glibc mutexes
./build/sqlbench --threads 8 --duration-ms 2000

# Run SQLite benchmark intercepted by the futex-lab shim (Policy A)
FL_SHIM_LOCK=ada LD_PRELOAD=./build/libflshim.so \
    ./build/sqlbench --threads 8 --duration-ms 2000
```

---

## Appendix C: Complete File Index and Coverage Matrix

| File Path | Description & Structural Responsibility | Explaining Chapter |
|---|---|---|
| `Makefile` | Build configuration, compiler flags, release & TSan targets | Chapter 14 |
| `requirements.txt` | Pinned Python statistical dependencies (`scipy`, `matplotlib`) | Chapter 14, 22 |
| `.gitignore` | Exclusion rules for build artifacts and virtual environments | Chapter 14 |
| `src/common.h` | Inlined `cpu_relax` (`pause`), `spin_work`, cacheline constants | Chapter 15 |
| `src/tsc.h`, `tsc.c` | Invariant TSC timing, `tsc_ordered()`, calibration against `CLOCK_MONOTONIC_RAW` | Chapter 15 |
| `src/futex.h` | Thin private Linux futex system call wrappers | Chapter 15 |
| `src/topo.h`, `topo.c` | CPU topology inspection and deterministic cores-first thread pinning | Chapter 15 |
| `src/hist.h`, `hist.c` | Fixed-memory log-linear latency histogram (<= 0.8% bucket width) | Chapter 15 |
| `src/lock.h` | Uniform polymorphic lock interface and thread-local stats (`lk_stats`) | Chapter 16 |
| `src/lock_registry.c` | Lock specification string parser and 128-byte aligned allocator | Chapter 16 |
| `src/lock_futex.c` | Three-state futex lock (`park` and static `stp:<ns>`) | Chapter 16 |
| `src/lock_spin.c` | Test-and-Test-and-Set spinlock with bounded exponential backoff | Chapter 16 |
| `src/lock_pthread.c` | glibc default and adaptive (`PTHREAD_MUTEX_ADAPTIVE_NP`) wrappers | Chapter 16 |
| `src/policy.h`, `policy.c` | Online learning policies (Policy A, Hedge, EXP3) and cost models | Chapter 17 |
| `src/lock_adaptive.c` | Adaptive futex lock, in-lock wake measurement, throttle-aware helper | Chapter 17 |
| `src/cgroup.h`, `cgroup.c` | Linux cgroup v2 `cpu.max` and `cpu.stat` file reader | Chapter 17 |
| `src/bench.c` | Multithreaded lock benchmark harness and phase driver | Chapter 18 |
| `src/wakebench.c` | Futex wake-up latency microbenchmark (RQ1) | Chapter 18 |
| `src/calib.c` | System calibration tool (timer overhead, work loops, tsc sync) | Chapter 18 |
| `src/shim.c` | LD_PRELOAD interposition library for pthread mutexes | Chapter 19 |
| `src/sqlbench.c` | SQLite 3 multithreaded benchmark with 1 shared connection | Chapter 19 |
| `tests/test_locks.c` | Correctness test suite with overlap detector and deadlock watchdog | Chapter 20 |
| `scripts/manifest.py` | Hardware, OS, kernel, and git commit environment collector | Chapter 21 |
| `scripts/validate.py` | Automated 15-point harness validation test suite | Chapter 21 |
| `scripts/experiments.py` | Pre-registered experiment matrix definitions (E1-E10, T3) | Chapter 21 |
| `scripts/run_experiments.py` | Seeded runner, clean-tree enforcer, and checkpoint manager | Chapter 21 |
| `scripts/choose_budgets.py` | Rule deriving static budgets $b_1..b_4$ from E1 median | Chapter 21 |
| `scripts/choose_policy.py` | Rule selecting adaptive parameter $\beta$ from T3 tuning | Chapter 21 |
| `scripts/stats.py` | Non-parametric bootstrap, pooled histogram quantiles, order CIs | Chapter 22 |
| `scripts/analyze.py` | Analytical pipeline generating result tables for E1-E8, T3 | Chapter 22 |
| `scripts/supplement.py` | Mann-Whitney U and Hodges-Lehmann effect size calculator | Chapter 22 |
| `scripts/figures.py` | Publication plotting pipeline for Figures 1-10 and Tables 8-9 | Chapter 22, 26 |
| `scripts/generate_pdf.py` | Headless Chromium PDF compilation pipeline | Chapter 22 |
| `config/budgets.json` | Frozen static budgets derived from E1 data ($b_1..b_4$) | Chapter 21, 22 |
| `config/policy.json` | Frozen adaptive policy parameters selected by T3 | Chapter 21, 22 |
| `README.md` | Canonical living record, status summaries, reproduction guide | Chapter 28 |
| `BUILD_PHASE.md` | Original build plan, architecture, harness validation checklist | Chapter 28 |
| `RESEARCH_PHASE.md` | Research questions, hypotheses H1-H4, statistical protocol | Chapter 23, 24, 28 |
| `PROGRESS.md` | Immutable chronological diary, timestamps, deviations D1-D22 | Chapter 3, 28 |
| `TIMELINE.md` | One-night compressed plan, scope cuts, cut order | Chapter 3, 28 |
| `docs/report.md` | Academic paper draft compiled at Phase 4 | Chapter 27, 28 |
| `docs/literature.md` | Bibliographic details of 25 candidate literature sources | Chapter 28, App. E |
| `docs/validation.md` | Output report of the automated validation suite | Chapter 21, 28 |
| `docs/figures/tables.md` | Tables 8 (Fairness) and 9 (Hypothesis summary) | Chapter 26 |
| `docs/figures/fig*.svg` / `*.csv` | Publication SVGs and CSV data twins for Figures 1-10 | Chapter 26 |
| `docs/results/*.md` | Result tables for E1-E9, T3, and supplement | Chapter 22, 25 |
| `results/` (10,113 files) | Append-only raw experimental outputs, logs, and session manifests | Chapter 21, 25 |

---

## Appendix D: Observations, Anomalies, and Open Issues

In strict adherence to Rule 8 ("Report problems, do not hide them"), this appendix documents all bugs, contradictions between documentation and code, stale claims, and architectural limitations discovered during the codebase audit:

### 1. Missing `CLAUDE.md` File
- **Observation:** Prompt instructions state: *"Documents in the repository: `BUILD_PHASE.md`, `RESEARCH_PHASE.md`, `CLAUDE.md`, `PROGRESS.md`, `README.md`."*
- **Audit Finding:** The file `CLAUDE.md` does not exist in the working directory, nor has it ever existed in any commit in the git history.
- **Status:** Unresolved in repository. Governance was maintained via `PROGRESS.md` and `TIMELINE.md`.

### 2. Discrepancy in Timeline Terminology ("Events E00 to E10")
- **Observation:** The prompt refers to *"the events E00 to E10 from `BUILD_PHASE.md`"*.
- **Audit Finding:** In `BUILD_PHASE.md` §9, the roadmap is organized by **Weeks 0 to 10** ("Week 0" study period to "Week 10" artifact packaging). In `RESEARCH_PHASE.md` and `PROGRESS.md`, experiments are designated **E1 through E10** (plus session T3), and deviations are designated **D1 through D22**.
- **Status:** Documented and reconciled in Chapter 3 and Appendix C.

### 3. Whitespace Splitting Bug in `LD_PRELOAD` Path
- **Observation:** The project checkout resides in `/home/jetly/Documents/OS PROJECT/`.
- **Audit Finding:** When launching Experiment E9 under the shim, the Linux dynamic linker `LD_PRELOAD` treats spaces as path delimiters, attempting to load `/home/jetly/Documents/OS` and `PROJECT/build/libflshim.so`.
- **Resolution:** Formally recorded in `PROGRESS.md:111` (Deviation D20); resolved by passing relative path `LD_PRELOAD=./build/libflshim.so`.

### 4. Condition Variable Incompatibility in LD_PRELOAD Shim
- **Observation:** Applications utilizing `pthread_cond_wait()` cannot run under `src/shim.c`.
- **Audit Finding:** Glibc implements condition variable mutex manipulation through internal private symbols that bypass the dynamic linker. Calling `pthread_cond_wait` under the shim aborts the application (`src/shim.c:216-226`).
- **Impact:** The shim is limited to applications using pure mutex synchronization (e.g., SQLite in serialized mode).

### 5. Conservatism in Policy B Imputed Wait Times
- **Observation:** In `src/policy.c:182-185`, when a thread parks, the imputed wait time for longer budgets is computed as $w_{\text{est}} = \text{rel\_tsc} - t_0$.
- **Audit Finding:** Because barging threads may acquire and release the lock while the sleeper is parked, $\text{rel\_tsc}$ corresponds to the *last* release before the sleeper was awakened, not the *first* release. Consequently, $w_{\text{est}}$ is a conservative upper bound that overestimates how long a spinner would have waited.

---

## Appendix E: Candidate Literature and Verification Guide

The following 25 candidate literature entries are transcribed from `RESEARCH_PHASE.md` §4 and `docs/literature.md`. In strict compliance with academic pre-registration integrity rules, **all entries are classified as candidates to locate and verify**; none are cited as verified findings read by the team.

### Primary Candidates from Initial Proposal (`RESEARCH_PHASE.md` §4.1)
1. **[L1] Drepper, Ulrich.** *Futexes Are Tricky.* Red Hat White Paper, 2004/2008/2011. Relevant for: Three-state futex lock ("mutex3") used in `src/lock_futex.c`.
2. **[L2] Franke, H., Russell, R., Kirkwood, M.** *Fuss, Futexes and Furwocks: Fast Userlevel Locking in Linux.* Ottawa Linux Symposium, 2002. Relevant for: Origin and architectural design of Linux futexes.
3. **[L3] Linux Kernel Documentation.** *CFS Bandwidth Control* and *Control Group v2* (`Documentation/scheduler/sched-bwc.rst`, `cgroup-v2.rst`). Relevant for: Cgroup quota semantics and throttling counters.
4. **[L4] Karlin, A. R., Li, K., Manasse, M. S., Owicki, S.** *Empirical Studies of Competitive Spinning for a Shared-Memory Multiprocessor.* ACM SOSP, 1991. Relevant for: Spin-then-block competitive analysis and ski-rental framing.
5. **[L5] Guiroux, H., Lachaize, R., Quéma, V.** *Multicore Locks: The Case Is Not Closed Yet.* USENIX ATC, 2016. Relevant for: Lock comparison methodology and interposition techniques.
6. **[L6] Guerraoui, R., Guiroux, H., Lachaize, R.** *Lock–Unlock: Is That All? A Pragmatic Analysis of Locking in Software Systems.* ACM TOCS, 2019. Relevant for: Tail latency and extended lock interfaces.
7. **[L7] David, T., Guerraoui, R., Trigonakis, V.** *Everything You Always Wanted to Know About Synchronization but Were Afraid to Ask.* ACM SOSP, 2013. Relevant for: Hardware-level cacheline transfer and SMT interference costs.
8. **[L8] Falsafi, B., Guerraoui, R., Picorel, J., Trigonakis, V.** *Unlocking Energy.* USENIX ATC, 2016. Relevant for: Energy consumption of spinning vs. sleeping.
9. **[L9] Mellor-Crummey, J. M., Scott, M. L.** *Algorithms for Scalable Synchronization on Shared-Memory Multiprocessors.* ACM TOCS, 1991. Relevant for: Queue locks, fairness, and starvation.
10. **[L10] Auer, P., Cesa-Bianchi, N., Freund, Y., Schapire, R. E.** *The Nonstochastic Multiarmed Bandit Problem.* SIAM Journal on Computing, 2002. Relevant for: Adversarial bandits, EXP3, and regret bounds.
11. **[L11] Freund, Y., Schapire, R. E.** *A Decision-Theoretic Generalization of On-Line Learning and an Application to Boosting.* JCSS, 1997. Relevant for: The Hedge algorithm (Multiplicative Weights).
12. **[L12] Borodin, A., El-Yaniv, R.** *Online Computation and Competitive Analysis.* Cambridge University Press, 1998. Relevant for: Ski-rental competitive ratio proofs.
13. **[L13] Lattimore, T., Szepesvári, C.** *Bandit Algorithms.* Cambridge University Press, 2020. Relevant for: Adversarial and non-stationary bandit algorithms.
14. **[L14] Arpaci-Dusseau, R. H., Arpaci-Dusseau, A. C.** *Operating Systems: Three Easy Pieces.* Arpaci-Dusseau Books. Relevant for: Concurrency fundamentals, condition variables, and two-phase locking.
15. **[L15] Mytkowicz, T., Diwan, A., Hauswirth, M., Sweeney, P. F.** *Producing Wrong Data Without Doing Anything Obviously Wrong!* ACM ASPLOS, 2009. Relevant for: Measurement bias and execution order randomization.
16. **[L16] Hoefler, T., Belli, R.** *Scientific Benchmarking of Parallel Computing Systems.* ACM/IEEE SC, 2015. Relevant for: Non-parametric statistical reporting and bootstrap confidence intervals.
17. **[L17] Tene, Gil.** *How NOT to Measure Latency.* (Recorded presentation). Relevant for: Coordinated omission and latency distribution recording.

### Literature Found by Empirical Gap Search (`RESEARCH_PHASE.md` §4.2)
18. **[G1] Lim, B.-H., Agarwal, A.** *Reactive Synchronization Algorithms for Multiprocessors.* ACM ASPLOS, 1994. Relevant for: Adaptive synchronization protocols switching by contention.
19. **[G2] Dice, Dave.** *Malthusian Locks.* ACM EuroSys, 2017. Relevant for: Concurrency throttling and thread starvation.
20. **[G3] Patel, Y., et al.** *Avoiding Scheduler Subversion using Scheduler-Cooperative Locks.* ACM EuroSys, 2020. Relevant for: Lock usage versus scheduler priorities and fairness.
21. **[G4] Garivier, A., Moulines, E.** *On Upper-Confidence Bound Policies for Switching Bandit Problems.* ALT, 2011. Relevant for: Discounted and sliding-window bandit algorithms under non-stationarity.
22. **[G5] Uhlig, V., et al.** *Towards Scalable Multiprocessor Virtual Machines.* USENIX VM, 2004. Relevant for: Lock-holder preemption in virtualized environments.
23. **[G6] Ugedal, Odin, et al.** *Mitigating Unnecessary Throttling in Linux CFS Bandwidth Control.* SBAC-PAD, 2022. Relevant for: Linux CFS bandwidth controller latency and throttling periods.
24. **[G7] Linux Kernel Mailing List Archives.** *Discussions on Adaptive Futex Spinning (2010–2024).* LKML threads by Darren Hart (2010), Waiman Long (2014), and André Almeida (2024). Relevant for: Kernel-level owner-aware adaptive spinning (`FUTEX_LOCK`).
25. **[G8] Linux Kernel RFC Series.** *Priority Inheritance and CFS Bandwidth Control (2024–2025).* LKML discussions on deferring CFS throttling when holding kernel mutexes. Relevant for: Kernel-side solutions to lock-holder throttling.
