# Part A: Orientation

---

## Chapter 1: How to Read and Study This Book

### 1.1 The Purpose of This Book
This study book was written for an undergraduate Operating Systems student who needs to **deeply understand, explain, present, and defend** the `futex-lab` research project. Whether preparing for a final oral defense, explaining the codebase to an examiner, or onboarding as a systems engineer onto low-level concurrency code, this book provides both the foundational theoretical intuition and the rigorous, line-by-line code mechanics.

### 1.2 Pedagogical Approach
Learning operating systems concurrency requires balancing two extremes:
1. **High-level conceptual models** (e.g., critical sections as mutual exclusion locks) which hide hardware realpolitik.
2. **Raw assembly and kernel system calls** (e.g., `rdtsc`, `pause`, `sys_futex`) which can be overwhelming without a conceptual compass.

This book bridges the two by explaining **every concept from first principles** before presenting the code that uses it. Every technical chapter begins with intuitive mental models and analogies, progresses to hardware and kernel mechanics, walks through concrete annotated code excerpts, and concludes with a summary and self-test questions.

### 1.3 Epistemological Rigor: The Three-Statement Rule
In scientific systems programming, imprecise language leads to broken invariants and invalid empirical conclusions. Throughout this book, every claim is classified into one of three categories:
- **[WHAT THE CODE DOES]**: Grounded directly in line-by-line verification of the repository's C, Python, and shell source code. Every code claim specifies the file and line range (e.g., `src/lock_adaptive.c:50-136`).
- **[WHY IT WAS DONE]**: Grounded in the project's living governance documents (`PROGRESS.md`, `TIMELINE.md`, `BUILD_PHASE.md`, `RESEARCH_PHASE.md`, `README.md`) or git commit messages. If a specific architectural choice lacks an explicit recorded justification in the repository, it is explicitly flagged as **[INFERENCE (NOT RECORDED)]**.
- **[BACKGROUND THEORY]**: Foundational computer science, systems architecture, and mathematical principles drawn from academic textbooks and published literature.

---

## Chapter 2: The Project in One Page (and the Bathroom Analogy)

### 2.1 The Core Scientific Question
In concurrent multithreaded software running on symmetric multiprocessing (SMP) hardware, multiple threads frequently require access to the same shared memory structure. Mutual exclusion locks (mutexes) ensure that only one thread executes inside the critical section at any instant.

When a thread attempts to acquire a lock that is currently held by another thread, it faces an inescapable dilemma:
> **Should the waiting thread spin in user space burning CPU execution cycles waiting for the lock to become free, or should it immediately park (sleep) in the operating system kernel?**

Traditional textbook systems theory provides a classic answer: the **Ski-Rental Problem**. If the latency of entering the operating system kernel, sleeping, and later being awakened is a known, constant cost $C$, an online algorithm can achieve an optimal 2-competitive ratio by spinning for exactly time $C$ before parking.

However, modern computer systems violate the core assumptions of classic competitive analysis:
1. **The cost of blocking is a variable distribution, not a constant.** When a thread sleeps on Linux via the `futex` system call, the CPU core may transition into deep power-saving hardware C-states (C1, C2, C3). Waking a thread up requires inter-processor interrupts (IPIs) and hardware voltage/clock ramp-ups that vary by more than an order of magnitude depending on CPU placement and idle duration.
2. **Workload contention is non-stationary.** Applications dynamically shift between short critical sections (tens of nanoseconds) and long critical sections (tens of microseconds), or experience sudden surges in contending threads. A fixed, static spin budget chosen for one phase causes catastrophic latency spikes or CPU waste in another.
3. **Containerized CPU throttling changes everything.** When threads execute inside containerized control groups (`cgroups v2`) under CPU bandwidth quotas (e.g., Kubernetes resource limits), spinning burns through the container's allowable CPU quota. A thread spinning on an unavailable lock starves the very thread that is holding the lock, creating severe priority inversions and tail latency collapse.

The `futex-lab` project builds, benchmarks, and investigates a family of synchronization primitives on Linux, culminating in online learning adaptive locks:
- **Policy A (`ada`)**: An estimate-and-set policy that continuously tracks the true, in-lock wake-up latency via an exponentially weighted moving average (EWMA).
- **Policy B (`hedge`)**: A multi-armed bandit algorithm (Hedge / Multiplicative Weights) that treats candidate spin budgets as arms and learns from counterfactual, censored feedback.
- **Throttle-Aware Adaptive Lock (`ta`)**: A lock variant that monitors the Linux cgroup hierarchy via a background helper to suppress spinning when CPU quota exhaustion is recent or imminent.

```
+---------------------------------------------------------------------------------------------------+
|                                       THE CENTRAL DILEMMA                                         |
|                                                                                                   |
|                                     Thread finds Lock Taken                                       |
|                                                |                                                  |
|                       +------------------------+------------------------+                         |
|                       |                                                 |                         |
|                       v                                                 v                         |
|               [ OPTION 1: SPIN ]                               [ OPTION 2: PARK ]                 |
|            (User-space Busy Waiting)                          (Kernel Descheduling)               |
|                       |                                                 |                         |
|           +-----------+-----------+                         +-----------+-----------+             |
|           |                       |                         |                       |             |
|           v                       v                         v                       v             |
|       PROS:                   CONS:                     PROS:                   CONS:             |
|   Zero context switch     Wastes CPU cycles;        Frees core for other    High latency to       |
|   latency; instant        Burns container cgroup    work; Allows core to    wake up (~2-30 us);   |
|   acquisition if hold     quota; Starves other      drop into low-power     Kernel context switch |
|   time is short.          threads on same core.     C-states.               overhead.             |
+---------------------------------------------------------------------------------------------------+
```

---

### 2.2 The Bathroom Analogy (Plain-Language Explanation)

To explain this research project to someone with zero operating systems background, imagine a busy family household: **one bathroom and four children getting ready for school**.

```
+---------------------------------------------------------------------------------------+
|                                THE BATHROOM ANALOGY                                   |
|                                                                                       |
|               +-------------------------------------------------------+               |
|               |                 SHARED BATHROOM                       |               |
|               |              (The Critical Section)                   |               |
|               |                                                       |               |
|               |          Child A (Currently Brushing Teeth)           |               |
|               +-------------------------------------------------------+               |
|                                           |                                           |
|                                     [LOCKED DOOR]                                     |
|                                           |                                           |
|                     +---------------------+---------------------+                     |
|                     |                                           |                     |
|                     v                                           v                     |
|              CHILD B: SPINS                             CHILD C: PARKS                |
|      (Stands at door, knocks continuously)       (Goes back to bedroom, sleeps)       |
|                     |                                           |                     |
|       If Child A just washing hands:              Child A unlocks door and calls out: |
|       Child B grabs handle instantly!             "Bathroom is free!"                 |
|                                                                                       |
|       If Child A taking a 20-minute shower:       Child C must wake up, stretch,      |
|       Child B exhausts all energy knocking,       put slippers on, and walk down      |
|       running late for the bus!                   the hallway (Wake-up latency!).     |
+---------------------------------------------------------------------------------------+
```

1. **The Shared Resource:** The bathroom is the **shared memory structure**. Only one child can be inside at a time (**mutual exclusion**). The time spent inside is the **critical section hold time**.
2. **Spinning (Busy-Waiting):** Child B arrives, finds the door locked, and chooses to stand outside in the hallway, staring at the handle and rattling it every second.
   - *The Upside:* If Child A was merely washing their hands and opens the door after 5 seconds, Child B slips in immediately with zero delay.
   - *The Downside:* If Child A is taking a 25-minute bath, Child B stands outside exhausting their energy and wasting time they could have spent eating breakfast.
3. **Parking (Sleeping in Kernel):** Child C arrives, sees the door locked, immediately walks back to their bedroom, gets into bed, and pulls the blanket over their head. They tell Child A: *"Yell loudly when you're done!"*
   - *The Upside:* Child C wastes no energy standing in the hallway.
   - *The Downside:* When Child A yells *"I'm done!"*, Child C is fast asleep. It takes time for the sound to travel, for Child C to wake up from deep sleep, put on slippers, and walk back down the hall (**wake-up latency**).
4. **Hardware Sleep States (C-States):** If Child C was only dozing lightly for 10 seconds, they wake up quickly. But if Child C has been asleep for 30 minutes in a warm bed, waking them up is difficult and sluggish.
5. **CPU Quotas & Throttling (The Shared Electricity Allowance):** Imagine the household has a prepaid solar battery that shuts off power for the rest of the hour if daily electricity usage exceeds a threshold. Child B standing outside with an electric hairdryer running burns up the family's electricity allowance. When the circuit breaker trips, **the whole house goes dark**—including the bathroom light for Child A! Now Child A cannot finish, and everyone is late for school.
6. **Adaptive Locking (The Smart Child):** An adaptive child learns over time. If they notice family members are only washing hands, they spin. If someone draws a full bath, they immediately go sleep. If the household electricity battery is almost empty, they refuse to turn on the hairdryer and sit quietly.

---

## Chapter 3: Project Lifecycle, Timeline, and Management

### 3.1 The Original 10-Week Plan vs. The One-Night Execution
In `BUILD_PHASE.md` §9 and `RESEARCH_PHASE.md` §11, the project was originally conceptualized as an academic 10-week investigation divided into distinct weekly milestones:
- **Week 0:** Study period, systems setup, invariant TSC timing validation, and baseline environment characterization.
- **Weeks 1–2:** Futex wrappers, non-adaptive locks, correctness testing under ThreadSanitizer, and the wake-up latency microbenchmark.
- **Weeks 3–4:** Steady and phase-changing workload harness development, static lock sweeps.
- **Weeks 5–6:** Adaptive locks (Policy A and Policy B), parameter tuning on steady workloads, and empirical regret evaluation.
- **Week 7:** Cgroup v2 CPU quota throttling experiments and the throttle-aware lock variant.
- **Week 8:** LD_PRELOAD interposition shim and real-world SQLite integration.
- **Weeks 9–10:** Final data freeze, non-parametric statistical analysis, paper drafting, and artifact packaging.

**The Timeline Compression:**
As documented in `TIMELINE.md` and `PROGRESS.md`, the team compressed the full execution into an intensive **four-phase marathon** conducted between October 14 and October 16, 2026. To preserve scientific validity under this accelerated schedule, the team pre-registered hypotheses and evaluation rules before collecting experimental data.

| Phase | Scheduled Window (IST) | Actual Completion | Key Milestones Achieved |
|---|---|---|---|
| **Phase 1: Foundation** | 14 Oct, 22:00 – 01:00 | 14 Oct, 22:15 | Clean C codebase, common lock interface, futex/spin/pthread locks, harness validation checklist (15/15 pass), TSC synchronization check. |
| **Phase 2: Pre-registration & Static Locks** | 15 Oct, 01:00 – 03:30 | 14 Oct, 23:59 | Pre-registration tagged `prereg-v1`; E1 wake-up benchmark collected; static spin budgets derived; E2–E5 sweeps executed; data committed. |
| **Phase 3: Adaptive Locks & Throttling** | 15 Oct, 03:30 – 06:30 | 16 Oct, 00:09 | Policy A, Policy B (Hedge), EXP3, and throttle-aware locks built; tuning session T3 frozen at tag `prereg-v1-p3`; E6 (H3), E7 (H4), and E8 sweeps executed. |
| **Phase 4: Analysis & Write-up** | 16 Oct, 06:30 – 09:30 | 16 Oct, 23:18 | Non-parametric statistical analysis (`analyze.py`, `supplement.py`), Figures 1–10 generated, SQLite E9 shim benchmark executed, literature cataloged, data frozen at tag `data-freeze-v1`. |

---

### 3.2 Methodological Governance Documents
The project maintained rigor by enforcing separation of responsibilities across five core markdown files:

```
+---------------------------------------------------------------------------------------------------+
|                                  PROJECT GOVERNANCE ARCHITECTURE                                  |
|                                                                                                   |
|       +------------------------------------+      +------------------------------------+          |
|       |           BUILD_PHASE.md           |      |          RESEARCH_PHASE.md         |          |
|       |  - Engineering architecture        |      |  - Core research questions (RQ1-3) |          |
|       |  - Lock algorithm specs            |      |  - Pre-registered hypotheses (H1-4)|          |
|       |  - Harness validation checklist    |      |  - Statistical analysis plan       |          |
|       +-----------------+------------------+      +-----------------+------------------+          |
|                         |                                           |                             |
|                         +---------------------+---------------------+                             |
|                                               |                                                   |
|                                               v                                                   |
|                               +-------------------------------+                                   |
|                               |          TIMELINE.md          |                                   |
|                               |  - Scope compression plan     |                                   |
|                               |  - Execution gates            |                                   |
|                               |  - Explicit cut order         |                                   |
|                               +---------------+---------------+                                   |
|                                               |                                                   |
|                                               v                                                   |
|                               +-------------------------------+                                   |
|                               |          PROGRESS.md          |                                   |
|                               |  - Real-time timestamped log  |                                   |
|                               |  - Formal deviations (D1-D22) |                                   |
|                               |  - Checkpoints & review gates |                                   |
|                               +---------------+---------------+                                   |
|                                               |                                                   |
|                                               v                                                   |
|                               +-------------------------------+                                   |
|                               |           README.md           |                                   |
|                               |  - Living repository record   |                                   |
|                               |  - Reproduction instructions  |                                   |
|                               |  - Canonical system status    |                                   |
|                               +-------------------------------+                                   |
+---------------------------------------------------------------------------------------------------+
```

1. **`BUILD_PHASE.md`:** The architectural blueprint specifying lock interfaces, cacheline alignments, thread pinning, harness invariants, and correctness requirements.
2. **`RESEARCH_PHASE.md`:** The scientific protocol defining research questions, hypothesis definitions, exact numerical rejection thresholds, statistical procedures, and pre-registered verdict rules.
3. **`TIMELINE.md`:** The bridge document that adapted the 10-week roadmap into an overnight schedule, recording explicit scope cut orders.
4. **`PROGRESS.md`:** The immutable chronological ledger of every command run, timestamp, unexpected obstacle, and formal deviation from the protocol.
5. **`README.md`:** The public living record, detailing hardware specifications, quick-start commands, build targets, and reproduction workflows.

---

### 3.3 Recorded Deviations (D1 through D22)
To maintain complete scientific honesty, every departure from the initial plan was formally documented in `PROGRESS.md`. Key deviations include:
- **D1 (Schedule Compression):** 10-week roadmap compressed into a continuous execution window (`PROGRESS.md:92`).
- **D2 (Repetition Counts):** Sample repetitions set to 5 for broad sweeps and 10 for confirmatory evaluations instead of 30, due to total machine-hour limits (`PROGRESS.md:94`).
- **D3/D4 (Hardware Scope Constraints):** Single-socket laptop (AMD Ryzen 7 6800H) meant multi-socket NUMA and energy measurements (RAPL) were cut; SMT was maintained active throughout (`PROGRESS.md:95-96`).
- **D5 (Hedge with Full Information):** Policy B was updated from a bandit (EXP3) to Hedge with counterfactual censored feedback, recognizing that a spin-then-park lock can deduce what shorter spin budgets would have cost (`PROGRESS.md:97`).
- **D7 (Spinlock Backoff Cap):** Capped exponential backoff at 16 `pause` instructions (~230 ns) instead of 64, because `pause` latency on AMD Zen 3+ was measured at 14 ns (`PROGRESS.md:99`).
- **D9 (Drift Covariates):** Thermal throttling caused a 4–7% clock drop during sustained load; CPU package temperature (`Tctl`) and post-run work rates (`iters_per_ns_after`) were added to every benchmark output to track thermal drift (`PROGRESS.md:101`).
- **D12 (Bootstrap Resamples):** Pure-Python statistical analysis constrained bootstrap iterations to 2,000 resamples rather than 10,000 (`PROGRESS.md:103`).
- **D15 (Hedge Cost Normalization):** Initial tuning showed range-normalization caused near-zero weight separation; revised to shift-and-divide by blocking cost $C$ prior to frozen data collection (`PROGRESS.md:106`).
- **D20 (Preload Path Whitespace Bug):** Initial E9 SQLite run failed because `LD_PRELOAD` splits on spaces in the path (`/home/jetly/Documents/OS PROJECT/`); resolved by referencing `./build/libflshim.so` via relative path (`PROGRESS.md:111`).

---

### Chapter Summary
- The central question of synchronization on modern Linux systems is **when a thread should spin in user space and when it should sleep in the kernel**.
- Classic ski-rental theory assumes a constant blocking cost $C$, but modern Linux environments exhibit **highly variable wake-up latency distributions**, **non-stationary workloads**, and **cgroup CPU quota throttling**.
- The project executed across four rigorous phases governed by pre-registration tags (`prereg-v1`, `prereg-v1-p3`, `data-freeze-v1`) to prevent p-hacking and retroactive threshold tuning.
- All deviations (D1–D22) are formally recorded in `PROGRESS.md`.

### Check Your Understanding
1. *Why does container CPU throttling fundamentally break the logic of spinning on a lock?*
2. *What is the difference between a pre-registered hypothesis and an exploratory analysis?*
3. *Why did the team record CPU package temperature (`Tctl`) before and after every benchmark run?*
