# Part D: The Research Layer

---

## Chapter 23: Research Questions and Empirical Gap

### 23.1 The Research Questions
The `futex-lab` project investigates the boundaries of synchronization efficiency on modern multi-core Linux systems through three primary research questions formulated in `RESEARCH_PHASE.md` §2:

- **Research Question 1 (RQ1 - Empirical Wake-Up Cost Distribution):**  
  *What does the wake-up cost distribution of Linux futex wake-ups look like across physical CPU core placement, idle sleep depth (C-states), scheduler background load, and containerized cgroup CPU quota throttling?*
- **Research Question 2 (RQ2 - Cost of Static Inelasticity):**  
  *How much throughput and tail-latency penalty do static spin budgets incur when critical section hold times, thread concurrency levels, or contention patterns shift dynamically during a run?*
- **Research Question 3 (RQ3 - Feasibility and Bounds of Online Adaptation):**  
  *Can an online learning policy dynamically adjust its spin budget to stay within a bounded competitive factor of the best static budget in hindsight, and does this theoretical guarantee hold in practice under realistic multi-core systems dynamics, including CPU quota throttling?*

---

### 23.2 The Empirical Gap and Novelty Scope
Adaptive spinning and futex contention are mature topics in operating systems. As documented in `RESEARCH_PHASE.md` §1.1 and `docs/literature.md`:
> [!WARNING]
> **Novelty Gap Not Confirmed by Literature Search**: The project explicitly notes that a generic "futex vs. mutex" comparison has zero research novelty. The proposed narrower gap targets three specific real-world system behaviors:
> 1. Classic spin-then-block theory (Karlin et al., 1991) treats blocking cost as a fixed constant $C$. On modern Linux systems, $C$ is a dynamic distribution driven by hardware C-states and scheduler load.
> 2. Standard kernel-level adaptive locks (e.g., Linux kernel `FUTEX_LOCK` or Solaris adaptive mutexes) rely on **lock-owner run-state awareness** (spinning only if the lock holder is actively executing on another CPU). In contrast, user-space futex locks lack direct kernel scheduler introspection.
> 3. Modern containerized microservices run under strict Linux cgroup bandwidth limits, where spinning creates priority inversion and throttles lock holders.

Before publishing or claiming formal scientific contribution, the team committed in `RESEARCH_PHASE.md` §4 to independently locate, read, and verify primary sources to confirm that this gap is genuinely open.

---

## Chapter 24: Pre-Registered Hypotheses H1–H4 and Evaluation Criteria

> [!IMPORTANT]
> **Status: PROPOSED. ALL RESULTS PENDING.**  
> In accordance with academic pre-registration integrity rules, the hypotheses below reproduce the exact text, operational definitions, and quantitative rejection thresholds frozen at tag `prereg-v1` (`RESEARCH_PHASE.md` §3.2, §5.6) and `prereg-v1-p3` (`RESEARCH_PHASE.md` §5.8). No results are affirmed as proven facts in this handbook.

---

### Hypothesis H1: Wake-Up Latency Distribution Spread
- **Statement (prereg-v1):**  
  *The median futex wake-up latency in the slowest of the 12 unloaded placement $\times$ idle conditions (Experiment E1) is at least **$2\times$** the median in the fastest condition.*
- **Pre-Registered Operational Rule:**  
  Let $m_{\text{slow}}$ and $m_{\text{fast}}$ be the median wake-up latencies of the slowest and fastest conditions among the 12 unloaded configurations in E1. Compute the ratio:
  $$R_{\text{H1}} = \frac{m_{\text{slow}}}{m_{\text{fast}}}$$
  - **Supported if:** Point estimate $R_{\text{H1}} \ge 2.0$ and the conservative 95% order-statistic interval $[\text{lo}(m_{\text{slow}}) / \text{hi}(m_{\text{fast}}), \text{hi}(m_{\text{slow}}) / \text{lo}(m_{\text{fast}})]$ does not span 2.0.
  - **Refuted if:** Point estimate $R_{\text{H1}} < 2.0$ and interval does not span 2.0.
  - **Inconclusive if:** The 95% confidence interval contains 2.0.
- **Scientific Significance:** If H1 holds, it empirically disproves the textbook assumption that blocking cost is a constant, proving that static spin budgets cannot be globally optimal across CPU placements and idle depths.

---

### Hypothesis H2: Static Lock Inelasticity Under Workload Shifts
- **Statement (prereg-v1):**  
  *After a critical section hold-time shift (100 ns $\longleftrightarrow$ 20 µs), the static policy that was best before the shift either loses $\ge \mathbf{25\%}$ throughput relative to the best static policy after the shift, or has $\ge \mathbf{2\times}$ the lowest static $p99$ tail latency after the shift.*
- **Pre-Registered Operational Rule:**  
  Evaluated across the 4 transition cases in Workload S1 (shifts $0 \to 1$ and $1 \to 2$ at $T \in \{8, 16\}$). Let $A^*$ be the static policy with highest throughput before the shift. In the post-shift phase:
  $$\text{Throughput Loss} = 1 - \frac{\text{Throughput}(A^*, \text{post})}{\max_{s \in \mathcal{S}} \text{Throughput}(s, \text{post})}$$
  $$\text{Tail Ratio} = \frac{p99(A^*, \text{post})}{\min_{s \in \mathcal{S}} p99(s, \text{post})}$$
  - **Case Met if:** Point estimate satisfies $\text{Loss} \ge 0.25$ **OR** $\text{Tail Ratio} \ge 2.0$ (and 95% bootstrap CI does not span the threshold).
  - **Overall Verdict:** Supported if met in all 4 cases; partially supported if met in 1–3 cases; refuted if met in 0 cases.
- **Scientific Significance:** Demonstrates that static synchronization policies are inherently brittle when application workloads change dynamically.

---

### Hypothesis H3: Online Policy Competitive Bounds
- **Statement (prereg-v1):**  
  *Each adaptive policy (Policy A and Policy B, evaluated independently) reaches $\ge \mathbf{0.85\times}$ the throughput of the best single static policy over the whole run, with $p99.9 \le \mathbf{1.20\times}$ that policy's $p99.9$, on every workload in the H3 set.*
- **Pre-Registered Operational Rule:**  
  Evaluated across the 6 confirmatory workloads in Experiment E6: schedules S1, S2, and R1 at $T \in \{8, 16\}$.
  Let $B^*$ be the best single static lock over the entire run (highest throughput; ties within 1% broken by lower $p99$).
  For each adaptive policy:
  $$\text{Throughput Ratio} = \frac{\text{Throughput}(\text{adaptive})}{\text{Throughput}(B^*)} \ge 0.85$$
  $$\text{Tail Ratio} = \frac{p99.9(\text{adaptive})}{p99.9(B^*)} \le 1.20$$
  - **Case Met if:** Both conditions hold simultaneously.
  - **Overall Verdict:** Supported if met across all 6 workloads; partially supported if met on some; refuted if met on none.
- **Scientific Significance:** Tests whether an online learning lock can compete against a clairvoyant offline oracle that knew the best fixed policy in advance.

---

### Hypothesis H4: Throttle-Aware Tail Latency Protection
- **Statement (prereg-v1):**  
  *Under cgroup CPU quota throttling, the throttle-aware variant (`ta`) has (a) $\ge \mathbf{2\times}$ lower $p99.9$ tail latency than spin-only, and (b) $p99.9$ within $\mathbf{1.10\times}$ of the best static policy under the same quota.*
- **Pre-Registered Operational Rule:**  
  Evaluated across the 4 cases in Experiment E7 (holds 1 µs and 10 µs at quotas 200% and 400%, $T = 16$):
  $$\text{Condition (a): } \frac{p99.9(\text{spin})}{p99.9(\text{ta})} \ge 2.0$$
  $$\text{Condition (b): } \frac{p99.9(\text{ta})}{\min_{s \in \mathcal{S}} p99.9(s)} \le 1.10$$
  - **Case Met if:** Both (a) and (b) hold simultaneously.
  - **Overall Verdict:** Supported if met in all 4 cases; partially supported if met in some; refuted if met in none.
- **Scientific Significance:** Verifies whether user-space cgroup bandwidth introspection can eliminate throttling-induced tail latency collapse without losing to static parking.

---

## Chapter 25: Experimental Methodology and Workload Matrix

### 25.1 Workload Families
The experimental harness generates four distinct workload classes:
1. **Steady-State Workloads:** Fixed hold time $h \in \{100\,\text{ns}, 1\,\mu\text{s}, 10\,\mu\text{s}, 50\,\mu\text{s}\}$, think time $1\,\mu\text{s}$, duration 2 s, across thread counts $T \in \{4, 8, 16, 32\}$.
2. **Phase-Changing Workloads:**
   - **Schedule S1 (Hold Duration Shifts):**
     $$\text{Phase 1: } h = 100\,\text{ns} \ (1.5\,\text{s}) \longrightarrow \text{Phase 2: } h = 20\,\mu\text{s} \ (1.5\,\text{s}) \longrightarrow \text{Phase 3: } h = 100\,\text{ns} \ (1.5\,\text{s})$$
     *(The first 100 ms of Phase 2 and Phase 3 are transition windows, excluded from steady metrics).*
   - **Schedule S2 (Concurrency Surges):**
     $$\text{Phase 1: } T/4 \text{ threads} \ (1.5\,\text{s}) \longrightarrow \text{Phase 2: } T \text{ threads} \ (1.5\,\text{s}) \longrightarrow \text{Phase 3: } T/4 \text{ threads} \ (1.5\,\text{s})$$
3. **Randomized Workloads (Schedule R1):** Bursty contention: bimodal hold time ($h = 200\,\text{ns}$ with probability $0.9$; $h = 20\,\mu\text{s}$ with probability $0.1$), combined with exponential think time (mean $2\,\mu\text{s}$), duration 3 s.
4. **Throttled Workloads:** Steady workloads executed under systemd scopes with `CPUQuota=200%` and `400%` (period 100 ms).

### 25.2 System Controls and Experimental Hygiene
- **Hardware Isolation:** Execution on performance governor (`cpupower frequency-set -g performance`).
- **Thermal Tracking:** CPU package temperatures recorded pre- and post-run.
- **Interleaved Randomization:** Confirmatory sessions execute static and adaptive locks in a seeded pseudo-random sequence to prevent session-to-session thermal or background drift from biasing comparisons.

---

## Chapter 26: Planned Figures, Tables, and Data Visualizations

The pre-registered research protocol committed to 10 publication figures and tables (`docs/figures/`):

| Target | Description | Conceptual Purpose |
|---|---|---|
| **Figure 1** | Wake-Up Latency Distributions (CDFs) | Plots cumulative distribution functions of futex wake-up latency across CPU placements and idle sleep depths. Evaluates RQ1 and H1. |
| **Figure 2** | Best-Lock Empirical Heatmap | 2D grid of thread count ($T \in \{4, 8, 16, 32\}$) vs. hold time ($100\,\text{ns} \dots 50\,\mu\text{s}$), mapping which static lock maximizes throughput. |
| **Figure 3** | Throughput Time Series Across Phase Shifts | 10 ms windowed throughput curves showing lock adaptation and recovery across hold-time transitions ($100\,\text{ns} \leftrightarrow 20\,\mu\text{s}$). |
| **Figure 4a** | H3 Performance Ratios | Bar charts of throughput ratios ($\ge 0.85$) and $p99.9$ tail latency ratios ($\le 1.20$) for Policy A and Policy B relative to best static oracle. |
| **Figure 4b** | Cumulative Regret Trajectories | Cumulative regret $\mathcal{R}_T$ over time in the policies' internal ski-rental cost model relative to the best fixed arm in hindsight. |
| **Figure 5** | Oversubscription Tail Latencies | Tail latency ($p99$ and $p99.9$) behavior when thread count exceeds physical cores ($T = 16, 32$ on an 8-core CPU). |
| **Figure 6** | Throttling Tail Latency Under CPU Quota | Compares $p99.9$ tail latency of spin-only, park-only, adaptive, and throttle-aware locks under 200% and 400% cgroup quotas. |
| **Figure 7** | Real Application: SQLite Mutex Interposition | End-to-end SQLite transaction throughput and latency under `libflshim.so`. |
| **Figure 10** | Microbenchmarking Policy Overhead | Nanosecond execution cost of Policy A, Hedge, and EXP3 decision and update functions. |
| **Table 8** | Fairness & Starvation Summary | Reports Jain's fairness index $\mathcal{J}$ and counts of starved threads across locks. |
| **Table 9** | Hypothesis Verdict Summary | Consolidated matrix reporting threshold, point estimate, 95% bootstrap CI, and pre-registered verdict for H1–H4. |

---

## Chapter 27: Paper Structure, Limitations, and Threats to Validity

### 27.1 Proposed Research Paper Structure
As outlined in `RESEARCH_PHASE.md` §8 and drafted in `docs/report.md`:
1. **Abstract:** Problem definition, ski-rental breakdown, online learning approach, primary findings, and key limitations.
2. **Introduction:** Motivation, the multi-core latency landscape, container throttling, and formal contributions.
3. **Background & Related Work:** Linux futex mechanics, competitive spinning, adversarial bandits, and owner-aware kernel spinning.
4. **System Architecture & Lock Design:** The three-state futex lock, Policy A (EWMA), Policy B (Hedge with counterfactual feedback), and the throttle-aware cgroup detector.
5. **Experimental Methodology:** Invariant TSC benchmarking, cores-first pinning, workload generators, and the pre-registered non-parametric statistics protocol.
6. **Empirical Results:** Evaluation of RQ1 (wake-up distributions), RQ2 (static inelasticity), RQ3 (online adaptation), and H4 (cgroup throttling).
7. **Exploratory Analysis:** Barging, thread starvation, and real-world SQLite interposition.
8. **Threats to Validity & Limitations:** Candid discussion of hardware constraints and experimental boundaries.
9. **Conclusion & Artifact Availability:** Summary of insights and reproduction instructions.

---

### 27.2 Limitations and Threats to Validity
Any rigorous defense must proactively articulate its threats to validity (`RESEARCH_PHASE.md` §9):
1. **Single-Platform Generality:** All experiments were conducted on a single laptop hardware platform (AMD Ryzen 7 6800H, 8 physical cores, 16 threads, single NUMA node). Findings may differ on Intel multi-socket NUMA servers or ARM architectures.
2. **CPU Turbo Boost Drift:** In accordance with recorded Deviation D11 (`PROGRESS.md:102`), CPU boost remained enabled. Although thermal covariates were tracked, core clock frequencies exhibited 4–7% drops under sustained multi-thread load.
3. **Synthetic Workloads vs. Production Applications:** Most data comes from synthetic calibrated spin loops. Real software exhibits non-uniform critical sections, complex memory allocation, and I/O interruptions.
4. **Condition Variable Shim Limitation:** The LD_PRELOAD interposition library cannot intercept glibc condition variables (`pthread_cond_wait`), restricting evaluation to applications with pure mutex synchronization (such as SQLite serialized mode).
5. **Censored Feedback Conservatism:** In Policy B, when a thread parks, the imputed wait time for longer budgets $w_{\text{est}} = \text{rel\_tsc} - t_0$ is an upper bound because other threads may have barged in the interim. This may cause Hedge to overestimate the cost of long spin budgets.

---

### Chapter Summary
- Hypotheses H1 through H4 are formal, falsifiable propositions with pre-registered numerical rejection thresholds committed in git before data collection.
- Workloads span steady, hold-shifting (S1), thread-surging (S2), bursty bimodal (R1), and container-throttled regimes.
- Ten publication figures and two tables visualize wake-up distributions, static efficiency heatmaps, phase transitions, regret curves, and fairness indices.
- Threats to validity include single-machine constraints, boost-frequency drift, and lack of condition variable interposition.

### Check Your Understanding
1. *Why are transition windows (the first 100 ms following a workload shift) excluded from steady-state metric calculations?*
2. *Under Hypothesis H3, what constitutes a supported verdict for an adaptive lock?*
3. *Why does the presence of barging make the imputed wait time $w_{\text{est}}$ in Policy B an upper bound?*
