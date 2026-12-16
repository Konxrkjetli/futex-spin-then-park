## Chapter 21: Experiment Automation & Parameter Selection

---

### 21.1 Environment Capture: Machine Manifest (`scripts/manifest.py`)

#### Purpose
`scripts/manifest.py` (`scripts/manifest.py:1-175`) snapshots the complete hardware, OS, kernel, compiler, and git environment. Every experimental run output is tagged with the unique `machine_id` and git commit hash, guaranteeing end-to-end scientific traceability.

#### Key Extracted Environment Fields
- **Hardware Profile:** CPU model (`lscpu`), physical socket count, physical core count, SMT siblings (`scripts/manifest.py:53-63`), invariant TSC frequency, and CPU cache topology (L1d, L1i, L2, L3).
- **Kernel Configuration:** Linux kernel version (`uname -r`), kernel command-line arguments (`/proc/cmdline` for CPU isolation or nohz flags), and active governor / Energy Performance Preference (EPP) state.
- **Power & Thermal:** AC mains power status (`/sys/class/power_supply/`), battery percentage, and CPU idle C-states (`/sys/devices/system/cpu/cpu0/cpuidle/state*`).
- **Toolchain & Version Control:** GCC version, glibc version, and exact git commit SHA (`git rev-parse HEAD`).

---

### 21.2 Automated Validation Suite (`scripts/validate.py`)

#### Purpose
`scripts/validate.py` (`scripts/validate.py:1-233`) automates the formal **harness validation checklist** required by `BUILD_PHASE.md` §7.2. Before any experimental data was collected, this script confirmed that the harness and hardware environment satisfied all 15 scientific integrity criteria.

#### The 15 Validation Invariants
As recorded in `docs/validation.md`:
1. **Lock Correctness:** `test_locks` completes with exact shared counters and 0 overlaps across all locks at $T \in \{2, 8, 32\}$.
2. **ThreadSanitizer Clean:** Zero data races reported under TSan.
3. **Timer Overhead Measured:** Fenced TSC ordered pair costs ~20 ns (min 10 ns); `clock_gettime` costs ~21 ns; `pause` costs ~14 ns.
4. **Cross-CPU TSC Consistency:** Ping-pong latency checks across cores (minima > 0, skew < 10 ns) verify that the invariant TSC is synchronized.
5. **Work Loop Accuracy:** Duration of `spin_work()` scales linearly with requested iterations (tested at 100 ns, 1 µs, 10 µs, 50 µs), proving the compiler did not optimize it away.
6. **No-Lock Single-Thread Sanity:** Uncontended baseline (`none` lock) achieves ~1.0M ops/s at 1 µs hold time.
7. **Proportional Hold Scaling:** Increasing hold time from 1 µs to 10 µs reduces throughput by $10\times$ ($\pm 5\%$).
8. **Repeatability:** Coefficient of variation (CV) across 5 repeated runs is $\le 5\%$ (recorded CV: 0.8% for park, 2.7% for spin).
9. **No False Sharing:** Measuring throughput with critical section padding at 1 line vs. 8 lines reveals no throughput penalty.
10. **Context Switch Sanity:** Involuntary context switches remain near zero; voluntary context switches are near zero for `spin` and high for `park`.
11. **Wakebench Smoke Check:** Produces valid wake-up distributions.
12. **Thermal Stability:** Package temperature drift tracked during execution.
13. **Warm-up Effectiveness:** Resetting counters after 200 ms eliminates cold-cache distortion.
14. **JSON Schema Validity:** Benchmark output parses cleanly against expected keys.
15. **CPU Governor Verification:** Confirms performance governor active.

---

### 21.3 Pre-Registered Experiment Matrix (`scripts/experiments.py`)

#### Purpose
`scripts/experiments.py` (`scripts/experiments.py:1-371`) encodes the formal pre-registered experimental configurations committed at tag `prereg-v1` (`RESEARCH_PHASE.md` §5.7) and `prereg-v1-p3` (`RESEARCH_PHASE.md` §5.8).

#### The Complete Experiment Suite (E1 through E10, T3)
1. **Experiment E1 (Wake-Up Latency):** Microbenchmark `wakebench` across 12 unloaded conditions: CPU placement $\{smt, other, same\} \times \text{idle} \{20\,\mu\text{s}, 100\,\mu\text{s}, 1\,\text{ms}, 10\,\text{ms}\}$, plus 2 loaded conditions with a CPU hog on the sleeper's core. (Serves RQ1 and H1).
2. **Experiment E2 (Steady Workload Sweep):** 8 locks $\times$ hold $\{100\,\text{ns}, 1\,\mu\text{s}, 10\,\mu\text{s}, 50\,\mu\text{s}\} \times T \in \{4, 8, 16, 32\}$, pinned, 5 runs of 2 s each. (Serves RQ2, generates best-lock map).
3. **Experiment E3 (Unpinned Subset):** Unpinned thread sensitivity test on 8 locks $\times$ hold $\{1\,\mu\text{s}, 10\,\mu\text{s}\} \times T \in \{8, 32\}$, 3 runs.
4. **Experiment E4 (Phase-Changing Contention):** Evaluates non-stationary workload shifts (10 runs, 10 ms windows):
   - **Schedule S1 (Hold Shift):** Hold 100 ns $\to$ 20 µs $\to$ 100 ns at $T \in \{8, 16\}$. (Serves H2).
   - **Schedule S2 (Thread Surges):** Hold 1 µs, active threads $T/4 \to T \to T/4$.
5. **Experiment E5 (Randomized Workload R1):** Bursty contention: bimodal hold (200 ns baseline, 20 µs with $p = 0.1$) with exponential think time (mean 2 µs) at $T \in \{8, 16\}$, 10 runs.
6. **Session T3 (Adaptive Tuning):** Tuning session on steady workloads at $T = 4$ only, comparing candidate scaling factors $\beta \in \{1, 2, 4, 8, 16\}$ for `ada` and `hedge` to select frozen parameters.
7. **Experiment E6 (H3 Confirmatory Session):** Head-to-head comparison of static family vs. adaptive locks (`ada`, `hedge`, `exp3`, `ta`) across S1, S2, and R1 at $T \in \{8, 16\}$ in interleaved random order. (Serves H3).
8. **Experiment E7 (H4 CPU Throttling):** Steady hold $\{1\,\mu\text{s}, 10\,\mu\text{s}\}$ at $T = 16$ executed inside systemd transient scopes under CPU quotas of 200% and 400% (period 100 ms). (Serves H4).
9. **Experiment E8 (Adaptive Steady Grid):** Exploratory evaluation of adaptive locks across the full 16-cell steady grid.
10. **Experiment E9 (SQLite Real Application):** Serialized SQLite 3 benchmark under the `LD_PRELOAD` shim across $T \in \{4, 8, 16, 32\}$.
11. **Experiment E10 (Wake-Up Latency Under CPU Quota):** Exploratory microbenchmark measuring `wakebench` latency across CPU quota levels (none, 100%, 50%) under idle and loaded conditions.

---

### 21.4 The Experiment Runner (`scripts/run_experiments.py`)

#### Purpose
`scripts/run_experiments.py` (`scripts/run_experiments.py:1-153`) automates the execution of experiment batches while enforcing scientific controls.

#### Core Execution Features
- **Git Cleanliness Assertion (`scripts/run_experiments.py:67-69`):**
  - Before executing any experiment, it runs `git status --porcelain` on code and configuration paths.
  - If uncommitted changes exist, the runner **refuses to run** (unless overridden with `--allow-dirty`). This guarantees that every recorded result is strictly tied to a reproducible commit SHA.
- **Seeded Randomization:**
  - To eliminate systematic drift bias caused by CPU heating or background operating system tasks, configurations are shuffled in a pseudo-random order determined by a pre-registered seed (`scripts/run_experiments.py:55-56`).
- **Resumption Checkpoints:**
  - Before launching a run, it checks if `results/<exp>/runs/<run_id>.json` already exists. If present, it skips execution, enabling seamless resumption of interrupted batches.

---

### 21.5 Pre-Registered Parameter Selection Rules

#### Static Budget Selection (`scripts/choose_budgets.py`)
- **[PRE-REGISTERED RULE]**: `RESEARCH_PHASE.md` §5.6 specifies:
  $$\text{Let } m = \text{median wake-up latency of E1 condition } \texttt{other-core / idle 100 µs / unloaded}$$
  $$\text{Static budgets } b_1, b_2, b_3, b_4 = \{0.5, 1, 2, 8\} \times m, \quad \text{rounded to 50 ns}$$
- **[WHAT THE CODE DOES]**: `scripts/choose_budgets.py:20-44` parses E1 data, computes $m = 4728.9\text{ ns}$, and writes `config/budgets.json`:
  $$b_1 = 2350\text{ ns}, \quad b_2 = 4750\text{ ns}, \quad b_3 = 9450\text{ ns}, \quad b_4 = 37850\text{ ns}$$

#### Adaptive Policy Selection (`scripts/choose_policy.py`)
- **[PRE-REGISTERED RULE]**: `RESEARCH_PHASE.md` §5.8 states:
  - Candidates $\beta \in \{1, 2, 4, 8, 16\}$ for `ada` and `hedge` are evaluated on the T3 tuning set (steady $T = 4$).
  - For each hold, a candidate *passes* if throughput ratio $\ge 0.85$ and $p99.9$ tail ratio $\le 1.20$ relative to the best static lock.
  - Selection order: (1) most holds passed, (2) highest worst-case throughput ratio, (3) lowest worst-case tail ratio, (4) smaller $\beta$.
- **[WHAT THE CODE DOES]**: `scripts/choose_policy.py` processes T3 data and outputs `config/policy.json`:
  - `ada`: $\beta = 8.0$ (passed 4/4 holds).
  - `hedge`: $\beta = 8.0$ (passed 2/4 holds).
  - `ta`: Base policy set to `ada` with $\beta = 8.0$.
  - Frozen at git tag `prereg-v1-p3` before any E6/E7 confirmatory data collection.

---

## Chapter 22: Statistical Analysis & Visualization Pipeline

### 22.1 Non-Parametric Bootstrap Engine (`scripts/stats.py`)

#### Purpose
`scripts/stats.py` (`scripts/stats.py:1-168`) implements all statistical routines using the Python standard library.

#### Key Analytical Algorithms
1. **Order-Statistic Confidence Interval for Medians (`scripts/stats.py:25-36`):**
   - For sample size $n$, computes the distribution-free binomial confidence interval using order statistics:
     $$\text{half} = \frac{z \sqrt{n}}{2} \quad (z = 1.96 \text{ for } 95\% \text{ CI})$$
     $$j = \left\lfloor \frac{n}{2} - \text{half} \right\rfloor, \quad k = \left\lceil \frac{n}{2} + \text{half} + 1 \right\rceil$$
   - The 95% CI is bounded by sorted values $[v_j, v_k]$.
2. **Bootstrap Over Independent Runs (`scripts/stats.py:48-56`):**
   - Resamples runs with replacement independently within each lock group across 2,000 resamples (`BOOT = 2000`).
3. **Pooled Log-Linear Histogram Quantiles (`scripts/stats.py:78-93, 98-168`):**
   - Class `TailSet` aligns raw histogram buckets into a shared grid above a floor threshold, enabling fast vectorized quantile extraction across thousands of resampled runs.

---

### 22.2 The Experiment Analysis Pipeline (`scripts/analyze.py`)

#### Purpose
`scripts/analyze.py` (`scripts/analyze.py:1-976`) flattens raw per-run JSON and CSV records into structured Markdown summaries (`docs/results/<exp>.md`) and machine-readable data files (`results/analysis/<exp>.json`).

#### Pre-Registered Verdict Evaluation Rule
`scripts/analyze.py:66-74` encodes the exact pre-registered decision logic:
```python
def verdict(value, threshold, ci, higher_is_support=True):
    """Pre-registered rule: point estimate decides, CI containing the
    threshold makes it inconclusive."""
    lo, hi = ci
    if lo <= threshold <= hi:
        return "inconclusive"
    met = value >= threshold if higher_is_support else value <= threshold
    return "met" if met else "not met"
```
1. **Point Estimate Decides:** A case is provisionally supported if the point estimate meets the numerical threshold.
2. **Interval Can Veto:** If the 95% bootstrap confidence interval spans the threshold, the case is marked **inconclusive**. It is counted as neither met nor missed.

---

### 22.3 Non-Parametric Hypothesis Tests (`scripts/supplement.py`)

#### Purpose
`scripts/supplement.py` (`scripts/supplement.py:1-176`) computes supplementary non-parametric statistics for pre-declared comparisons (using `scipy.stats`):
- **Mann–Whitney $U$ Test:** Two-sided test for stochastic dominance between groups.
- **Probability of Superiority ($A$):**
  $$A = \frac{U}{n_1 n_2} = P(X > Y) + \frac{1}{2} P(X = Y)$$
- **Hodges–Lehmann Estimator:** Median of all pairwise differences $X_i - Y_j$ (computed on log scale for latencies).
- **Holm-Bonferroni Correction:** Step-down procedure adjusting $p$-values within each hypothesis family to control Family-Wise Error Rate (FWER).

---

### 22.4 Visualization and PDF Generation (`scripts/figures.py` & `scripts/generate_pdf.py`)

#### Plotting Engine (`scripts/figures.py`)
- Generates Figures 1 through 7 and Figure 10 (`docs/figures/fig*.svg`), outputting both Light and Dark SVG files alongside twin CSV data files (`docs/figures/fig*.csv`).
- **Colorblind-Safe Palette:** Colors follow locks consistently across all figures (e.g., Policy A = blue `#2a78d6`, Hedge = orange `#eb6834`, Throttle-Aware = aqua `#1baf7a`, Spin = yellow `#eda100`, Park = magenta `#e87ba4`), validated with adjacent color vision deficiency (CVD) $\Delta E \ge 9.2$.

#### PDF Generation (`scripts/generate_pdf.py`)
- Translates Markdown into styled semantic HTML with embedded CSS and executes headless Chromium (`chromium --headless --print-to-pdf`) to compile vector-crisp documentation.

---

### Questions an Examiner Might Ask (Automation and Statistics)

**Q1: Why does the runner refuse to execute if git has uncommitted changes?**  
*Answer grounded in code:* In `scripts/run_experiments.py:67-69`, the runner checks `git status --porcelain` on code paths. If dirty, it exits. This guarantees that every output file records an immutable commit SHA (`scripts/run_experiments.py:77`), ensuring that experimental results can be reproduced against the exact version of the C algorithms that generated them.

**Q2: How does the pre-registered verdict rule prevent p-hacking?**  
*Answer grounded in code:* In `scripts/analyze.py:66-74`, the decision boundaries (thresholds and confidence interval rules) were committed and tagged in git *prior* to data collection. The script enforces an objective rule: if the 95% bootstrap interval includes the threshold, the result is automatically flagged as "inconclusive", preventing researchers from retroactively massaging data.

**Q3: Why are latencies analyzed using pooled histograms rather than averaging per-run tail quantiles?**  
*Answer grounded in code:* Documented in `scripts/supplement.py:9-10` and `RESEARCH_PHASE.md` §5.9: computing $p99.9$ on small sample sizes (10 runs) exhibits extreme run-to-run variance. Pooling per-thread log-linear histograms across runs creates an aggregate distribution of millions of acquisitions, allowing stable estimation of extreme tail quantiles.
