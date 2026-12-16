# Part F: Defense & Presentation Support

---

## Chapter 29: Ten-Minute Oral Defense Guide

### 29.1 Presentation Strategy and Pacing
In an undergraduate thesis defense or conference presentation, you have approximately **ten minutes** to communicate the problem, methodology, engineering design, and scientific rigor. 

| Slide | Suggested Topic | Pacing | Key Message to Deliver |
|---|---|---|---|
| **Slide 1** | Title & Research Question | 0:00 – 1:00 | *"When should a waiting thread spin in user space, and when should it park in the Linux kernel?"* |
| **Slide 2** | The Problem: Failure of Textbook Assumptions | 1:00 – 2:15 | Classic ski-rental assumes constant blocking cost; real Linux systems exhibit variable C-states, shifting contention, and container throttling. |
| **Slide 3** | The Bathroom Analogy | 2:15 – 3:15 | Quick, intuitive mental model: standing outside knocking (spinning) vs. sleeping in bed (parking) vs. burning the family electricity allowance (throttling). |
| **Slide 4** | System Architecture & The 3-State Futex Lock | 3:15 – 4:45 | Drepper mutex3 state machine; how `futex_wait` prevents lost wakeups via the atomic value check; user-space uncontended fast path. |
| **Slide 5** | Online Learning: Policy A & Policy B (Hedge) | 4:45 – 6:15 | Dynamic blocking cost $C = \beta \cdot \widehat{W}$; in-lock wake measurement; Hedge with discounted horizon $N=1024$; counterfactual censored feedback engine. |
| **Slide 6** | The Throttle-Aware Lock (`ta`) | 6:15 – 7:30 | Why spinning destroys container throughput under CPU quotas; background cgroup monitor thread; forcing budget 0 to protect lock holders. |
| **Slide 7** | Experimental Rigor & Pre-Registration | 7:30 – 8:30 | Tagged pre-registration (`prereg-v1`, `prereg-v1-p3`); invariant TSC timing; cores-first pinning; non-parametric bootstrap statistics. |
| **Slide 8** | Research Hypotheses & Status | 8:30 – 9:15 | Formal presentation of Hypotheses H1 through H4 with exact numerical thresholds; emphasize that results are proposed and pending. |
| **Slide 9** | Threats to Validity & Limitations | 9:15 – 9:45 | Single AMD Zen 3+ laptop; boost clock drift; lack of condition variable support in LD_PRELOAD shim; candidate literature status. |
| **Slide 10**| Conclusion & Defense Takeaways | 9:45 – 10:00 | Systems synchronization requires adaptive, context-aware primitives; open-source artifact availability. |

---

### 29.2 Slide-by-Slide Script & Talking Points

#### Slide 1: Introduction & Research Question
> *"Good morning. Today I am presenting our research project: 'When Should a Thread Wait? An Experimental Study of Linux Futex-Based Synchronization Under Changing Contention.'*  
> *In multithreaded systems, synchronization is essential to prevent data corruption. But when a thread finds a lock taken, it faces a fundamental trade-off: spin in user space burning CPU cycles hoping the lock frees up quickly, or block in the operating system kernel. Our research investigates how this choice behaves under real-world Linux dynamics—specifically hardware power-saving idle states, non-stationary contention shifts, and containerized CPU quota throttling."*

#### Slide 2: The Problem: Breakdown of Textbook Theory
> *"Textbook computer science provides a classic answer: the Ski-Rental problem. If blocking in the operating system costs a constant duration C, spinning for exactly C guarantees you never spend more than twice the optimal offline choice.*  
> *However, we identified three critical reasons why this textbook model breaks down on modern systems:*  
> *First, blocking cost is not a constant. Depending on whether the sleeping core enters hardware low-power C-states, wake-up latency varies by an order of magnitude.*  
> *Second, real applications are non-stationary. Workloads alternate between short and long critical sections, making static spin budgets brittle.*  
> *Third, in cloud container environments like Kubernetes, cgroups enforce strict CPU quotas. A spinning thread burns container quota, starving the very thread holding the lock!"*

#### Slide 4: System Architecture & Three-State Futex Lock
> *"To study this, we built a zero-dependency, lock-free C11 research platform. At its core is the three-state futex lock: state 0 is unlocked, state 1 is locked with no waiters, and state 2 indicates locked with waiters potentially sleeping in the kernel.*  
> *The uncontended path requires a single atomic Compare-And-Swap instruction in user space, completely bypassing the operating system.*  
> *Crucially, the Linux futex system call solves the classic lost wake-up race condition through an atomic expected-value check: the kernel verifies the lock word matches state 2 before descheduling the thread. If the holder released the lock before the waiter slept, the system call aborts immediately."*

#### Slide 5: Online Learning Policies
> *"To adapt dynamically, we designed two online policies. Policy A continuously measures the real wake-up latency inside the lock using timestamp deltas between releaser and waiter, scaling it by a tuned parameter beta.*  
> *Policy B models the decision as a Multi-Armed Bandit using the Hedge algorithm across six candidate budgets. Unlike traditional bandits that only learn from the chosen action, our spin-then-park lock leverages counterfactual censored feedback: on every acquisition, we mathematically deduce what all other budgets would have cost, updating the entire probability distribution with discounted history to adapt to workload shifts."*

#### Slide 6: The Throttle-Aware Lock
> *"To solve container throttling, we created the throttle-aware lock variant, 'ta'. A dedicated background helper thread monitors the container's cgroup v2 cpu.stat file. When throttling is recent or imminent, it activates park mode, forcing the spin budget to zero.*  
> *Contending threads immediately sleep, yielding the physical CPU so the lock holder can finish its critical section without triggering a container freeze."*

#### Slide 7: Scientific Rigor & Pre-Registration
> *"To prevent p-hacking or retroactive threshold manipulation, our entire research protocol—including hypotheses H1 through H4, exact rejection thresholds, and statistical procedures—was formally pre-registered and tagged in git before collecting experiment data.*  
> *All timing relies on the x86 invariant Time Stamp Counter fenced with lfence instructions. Threads are pinned in a deterministic cores-first order, and statistics use 2,000 non-parametric bootstrap resamples."*

---

## Chapter 30: Comprehensive Question & Answer Bank (40+ Questions)

### Category 1: Systems Fundamentals & Concurrency

#### Q1: What is a data race, and how does it differ from a race condition?
**Answer:** A data race is a low-level memory error occurring when two or more threads concurrently access the same memory location, at least one access is a write, and the threads use no synchronization. A race condition is a higher-level semantic flaw where the correctness of a program depends on the relative timing or interleaving of threads. All data races cause undefined behavior in C11, but a program can be free of data races yet still contain race conditions if locks are acquired in the wrong sequence.

#### Q2: What is the purpose of the `cpu_relax()` instruction in `src/common.h`?
**Answer:** `cpu_relax()` executes `__builtin_ia32_pause()` (`src/common.h:17`), which compiles to the x86 `PAUSE` machine instruction. In a spinloop, `PAUSE` introduces a small hardware pipeline delay (~14 ns on AMD Zen 3+), preventing memory order pipeline stalls upon loop exit and substantially reducing CPU electrical power dissipation.

#### Q3: Why is `spin_work()` implemented with inline assembly instead of an empty loop?
**Answer:** An optimizing C compiler (such as GCC with `-O2`) detects that an empty loop (`for (uint64_t i = 0; i < n; i++);`) produces no observable side effects and completely deletes it from the compiled binary. In `src/common.h:22-26`, `__asm__ __volatile__("" : "+r"(i));` forces the compiler to treat variable `i` as modified by unknown assembly, forcing the CPU to execute every loop iteration as calibrated busy work.

#### Q4: What is the difference between `memory_order_relaxed`, `memory_order_acquire`, and `memory_order_release`?
**Answer:** `memory_order_relaxed` guarantees only atomic read or write of the target word, providing zero ordering constraints. `memory_order_acquire` (applied to loads) guarantees that no subsequent memory operations in program order can be reordered before the load. `memory_order_release` (applied to stores) guarantees that all preceding memory operations are committed and visible before the store takes effect.

#### Q5: What is sequential consistency, and why does this codebase avoid it?
**Answer:** Sequential consistency (`memory_order_seq_cst`) requires a globally uniform execution order of operations across all CPU cores. On x86 processors, this requires executing heavy bus-locking barrier instructions (such as `MFENCE` or `lock`-prefixed instructions on stores), which flush CPU store buffers and stall the processor pipeline. The codebase achieves full synchronization safety at higher performance by pairing acquire loads with release stores.

#### Q6: What is the ABA problem in lock-free programming, and does it affect this codebase?
**Answer:** The ABA problem occurs in atomic algorithms where a memory location changes from $A$ to $B$ and back to $A$, causing a naive Compare-And-Swap to succeed even though state changed. In `src/lock_futex.c`, the lock word transitions between 0, 1, and 2. Because the word transitions monotonically under the lock holder's control, and waiters re-evaluate state in a loop upon waking, ABA transitions cannot compromise mutual exclusion.

---

### Category 2: Linux Futex Mechanics

#### Q7: What is a Linux futex?
**Answer:** A futex (Fast Userspace Mutex) is an operating system synchronization mechanism consisting of a standard 32-bit user-space integer and a kernel-managed wait queue. Uncontended lock and unlock operations execute entirely in user space via atomic instructions; the Linux kernel is invoked only when a thread needs to sleep (`FUTEX_WAIT`) or wake a sleeper (`FUTEX_WAKE`).

#### Q8: Why does the codebase use `FUTEX_WAIT_PRIVATE` instead of standard `FUTEX_WAIT`?
**Answer:** In `src/futex.h:20, 26`, the code specifies `FUTEX_WAIT_PRIVATE` and `FUTEX_WAKE_PRIVATE`. Standard futexes hash the virtual address across a system-wide table to support inter-process synchronization via shared memory. Private futexes optimize for single-process multithreading by scoping the wait queue to the process, bypassing global kernel locks and improving system call throughput.

#### Q9: Exactly how does `futex_wait` prevent lost wake-ups?
**Answer:** The caller invokes `futex_wait(&l->word, 2)`. Inside the kernel, under an internal hash-bucket spinlock, the kernel dereferences `&l->word` and compares it against expected value `2`. If the lock holder released the lock before the waiter entered the kernel, the word is now `0`. Because $0 \ne 2$, the kernel aborts the sleep immediately and returns `EAGAIN`, allowing the waiter to acquire the free lock in user space.

#### Q10: What does `futex_wake(&l->word, 1)` do if no threads are sleeping on the address?
**Answer:** The Linux kernel looks up the wait queue associated with the physical memory address. Finding it empty, it wakes zero threads, releases its internal hash spinlock, and returns `0` to the caller. This is handled gracefully by `flock_unlock` (`src/lock_futex.c:91-93`).

#### Q11: In `flock_unlock()`, why does the thread execute `atomic_store_explicit(&l->word, 0)` before calling `futex_wake()`?
**Answer:** In `src/lock_futex.c:90-92`, the releaser must transition the lock word to `0` (unlocked) *before* issuing the kernel wake-up. If it called `futex_wake()` while the word was still `2`, an awakened thread would return to user space, observe `word == 2`, fail to acquire, and go right back to sleep.

#### Q12: What is "barging", and why does the futex lock permit it?
**Answer:** Barging occurs when a thread arriving at an uncontended moment steals the lock (via CAS 0 $\to$ 1) while a previously sleeping thread is in the process of waking up from the kernel. The three-state futex lock explicitly permits barging because it maximizes system throughput by keeping the CPU core productive rather than idling until the sleeper wakes.

#### Q13: If barging occurs, why doesn't the awakened sleeper deadlock?
**Answer:** In `src/lock_futex.c:80-81`, when the sleeper wakes, it executes `c = atomic_exchange_explicit(&l->word, 2, memory_order_acquire)`. If a barging thread grabbed the lock, the word was `1`. The exchange resets the word back to `2` (marking that waiters exist) and returns `1`. Because $c \ne 0$, the sleeper re-enters `futex_wait(&l->word, 2)` and goes back to sleep. When the barging thread unlocks, it will see `word == 2` and issue another wake-up.

---

### Category 3: Hardware & Systems Architecture

#### Q14: Why are shared structures padded to 128 bytes (`PAD_BYTES`) rather than 64 bytes (`CACHELINE`)?
**Answer:** While x86 cache lines are 64 bytes, modern processors (such as AMD Zen 3+ and Intel Core) incorporate hardware adjacent-line prefetchers that automatically fetch pairs of lines (128 bytes total). As noted in `src/common.h:10-12`, padding to 128 bytes prevents prefetchers from falsely sharing adjacent cachelines across threads.

#### Q15: What is false sharing, and how was it ruled out in this project?
**Answer:** False sharing occurs when two threads on different cores modify distinct, independent variables that reside on the same physical cache line, causing constant cache invalidations. In `scripts/validate.py` check 9, the team measured throughput while varying critical-section padding between 1 and 8 cache lines; throughput remained unchanged, confirming zero false sharing.

#### Q16: How does the invariant TSC differ from `rdtscp` or `clock_gettime`?
**Answer:** The invariant TSC (`constant_tsc`, `nonstop_tsc`) ticks at a fixed hardware frequency independent of CPU core operating frequency, Turbo Boost, or sleep states. Unlike `clock_gettime`, which requires a system call (~21 ns), `rdtsc` reads a CPU register in ~10 ns. Unlike `rdtscp`, which is only partially ordered, `src/tsc.h:24-30` pairs `__rdtsc()` with bidirectional `_mm_lfence()` instructions to create an airtight execution barrier.

#### Q17: What is the "cores-first" pinning order, and why is CPU 0 placed last?
**Answer:** In `src/topo.c:53-101`, logical CPUs are mapped such that physical cores are assigned first, followed by SMT siblings. Physical core 0 is rotated to the very end of the assignment list because CPU 0 handles the majority of operating system interrupts, kernel timers, and driver bottom-halves. Placing CPU 0 last protects benchmark runs from OS housekeeping interference.

#### Q18: What are CPU C-states, and how do they impact futex wake-up latency?
**Answer:** C-states are low-power hardware idle states. In C0, the core executes instructions. In C1 (Halt), the clock is stopped (~1 µs exit latency). In C2/C3 (Deep Sleep), power rails are gated and caches flushed (tens of microseconds exit latency). When a thread parks and the core sleeps, waking it up incurs a physical hardware delay to restore power and clocks.

---

### Category 4: Adaptive Algorithms & Bandits

#### Q19: What is the mathematical formulation of the Ski-Rental cost model in `src/policy.h`?
**Answer:** In `src/policy.h:10-14`, if a waiter would acquire the lock after wait duration $w$, a spin budget $b$ incurs cost:
$$\text{cost}(b) = \begin{cases} w, & \text{if } w \le b \\ b + C, & \text{if } w > b \end{cases}$$
where $C = \beta \cdot \widehat{W}$, with $\widehat{W}$ being the thread's running EWMA estimate of in-lock wake-up latency.

#### Q20: How does Policy A (`ada`) decide its spin budget?
**Answer:** In `src/policy.c:172-174`, Policy A sets its spin budget directly to the estimated blocking penalty:
$$b = \text{clamp}(\beta \cdot \widehat{W}, 0, b_{\max})$$
where $b_{\max} = 151.3 \ \mu\text{s}$. If wake-up latency is estimated at 5 µs and $\beta = 8$, the thread spins for up to 40 µs before parking.

#### Q21: What are the candidate arms in Policy B (`hedge`), and where did those numbers come from?
**Answer:** In `src/policy.c:21`, the 6 arms are $\{0, \ 2350, \ 4750, \ 9450, \ 37850, \ 151300\}\text{ ns}$. Arms 1 through 4 correspond to $\{0.5, 1, 2, 8\} \times m$, where $m = 4728.9\text{ ns}$ is the reference median wake-up latency measured in Experiment E1 (`config/budgets.json`). Arm 5 is $32 \times m$.

#### Q22: What is "censored feedback" in Policy B?
**Answer:** When a thread parks after spinning for budget $b_{\text{used}}$, it does not directly observe the true wait time $w$. For arms with $b \le b_{\text{used}}$, the algorithm knows they also would have parked (cost $b + C$). For longer arms ($b > b_{\text{used}}$), the wait time is estimated from the releaser's unlock timestamp: $w_{\text{est}} = \text{rel\_tsc} - t_0$. Because barging threads may have intervened, $w_{\text{est}}$ is an upper bound on what a spinner would have experienced.

#### Q23: Why does Policy B use a discounted horizon $N = 1024$?
**Answer:** Standard Hedge assumes stationary loss distributions. To adapt to phase shifts and workload transitions, `src/policy.c:194` applies a discount factor $\gamma = 1 - 1/N \approx 0.999023$. This exponentially discounts older cost observations, allowing the policy to adapt to changing contention within approximately 1,024 acquisitions.

#### Q24: How does EXP3 differ from Hedge in this codebase?
**Answer:** In `src/policy.c:195-199`, EXP3 uses pure bandit feedback: it ignores counterfactual calculations and updates *only* the chosen arm using importance weighting ($L[a_t] \mathrel{+}= \text{cost} / (2C \cdot p[a_t])$). It serves as an exploratory baseline to measure the empirical value of counterfactual feedback.

---

### Category 5: Container Throttling & Cgroups

#### Q25: How does Linux cgroups v2 enforce CPU bandwidth control?
**Answer:** Via `/sys/fs/cgroup/<path>/cpu.max`, which defines `quota` and `period` in microseconds. For every period (e.g., 100 ms), the kernel tracks total CPU execution time across all threads in the cgroup. Once cumulative runtime reaches `quota`, the CFS scheduler deschedules all threads in the cgroup until the next period begins.

#### Q26: Why does spinning cause catastrophic tail latency under cgroup quotas?
**Answer:** When 16 threads run in a container with a 2-core quota (`CPUQuota=200%`), 15 spinning threads burn CPU cycles at 15× real-time speed. The container exhausts its 200 ms quota in just 13 ms. The kernel throttles the container, descheduling the lock holder mid-critical section and freezing all threads for the remaining 87 ms of the period.

#### Q27: How does the throttle-aware lock (`ta`) detect throttling without invoking system calls on the critical path?
**Answer:** In `src/lock_adaptive.c:186-252`, a dedicated background pthread (`ta_main`) polls `/sys/fs/cgroup/.../cpu.stat` once every millisecond. Contending threads on the critical path merely perform a relaxed atomic read of a shared memory variable, `l->park_until` (`src/lock_adaptive.c:67`), adding zero system call overhead to locking.

#### Q28: What criteria cause the throttle-aware helper to trigger park mode?
**Answer:** In `src/lock_adaptive.c:224-226`, park mode is triggered if:
1. `cur.nr_throttled > prev.nr_throttled` (a throttle event occurred in the last 1 ms).
2. CPU consumption rate over the last 1 ms exceeded $90\%$ of the allowable quota ($\text{rate} \ge \theta \cdot \text{quota}/\text{period}$ with $\theta = 0.9$).

#### Q29: What happens when park mode is activated in `ta`?
**Answer:** The helper thread writes `l->park_until = now + hold * period_tsc`. While `now < park_until`, contending threads force their spin budget to 0 and immediately sleep in the kernel. This stops CPU consumption, leaving the remaining quota for the lock holder to complete its work.

---

### Category 6: Measurement Methodology & Statistics

#### Q30: What is coordinated omission, and does this benchmark suffer from it?
**Answer:** Coordinated omission occurs when a load generator issues requests at fixed intervals but waits for the previous request to finish before sending the next. If the system stalls for 1 second, the generator pauses, omitting the thousands of requests that should have arrived during the outage. The `bench` harness is a closed-loop system where each thread models a dedicated worker with think time; it measures individual lock acquisition latencies without unmeasured queueing delays.

#### Q31: Why does the analysis pipeline use 2,000 bootstrap resamples instead of Student's t-test?
**Answer:** Latencies on multi-core systems are multimodal and heavily right-skewed, severely violating the Gaussian normality assumption required by Student's t-test. The non-parametric bootstrap (`scripts/stats.py:48-56`) makes no distributional assumptions, generating empirical sampling distributions through resampling with replacement.

#### Q32: What is the "point estimate decides, interval can veto" rule?
**Answer:** In `RESEARCH_PHASE.md` §6.1 and `scripts/analyze.py:66-74`, a hypothesis threshold is evaluated against the empirical point estimate. However, if the 95% bootstrap confidence interval includes the threshold value, the result is marked **inconclusive**. This prevents declaring support when experimental variance is too high.

#### Q33: Why did the team choose to keep CPU Turbo Boost enabled (Deviation D11)?
**Answer:** Documented in `PROGRESS.md:102` and `README.md:237-240`: Disabling boost requires root permissions (`/sys/devices/system/cpu/cpufreq/boost`) and does not represent real-world server environments where boost is universally active. To maintain scientific integrity under boost, the team tracked CPU package temperatures (`Tctl`) and post-run work calibration rates to monitor thermal clock drift.

---

### Category 7: Software Engineering & Verification

#### Q34: How does the LD_PRELOAD shim intercept mutex calls without a global hash table?
**Answer:** In `src/shim.c:8-12, 78-81`, the shim exploits the x86-64 memory layout of glibc's `pthread_mutex_t`. Bytes 24..31 represent the internal `__list` pointer (used only for robust mutexes). The shim stores a pointer to its custom lock object directly in this unused slot, providing $O(1)$ zero-cost lookup on every lock acquisition.

#### Q35: Why does `src/shim.c` explicitly abort if `pthread_cond_wait()` is called?
**Answer:** In `src/shim.c:216-226`, glibc's `pthread_cond_wait` implementation releases and re-acquires the mutex using private internal glibc functions that bypass `LD_PRELOAD`. Intercepting the mutex outside while glibc manipulates internal state inside corrupts synchronization. Aborting immediately prevents undefined application corruption.

#### Q36: How does `sqlbench.c` verify mutual exclusion correctness on SQLite?
**Answer:** In `src/sqlbench.c:9-10, 271-274`, worker threads execute 10% `UPDATE t SET v = v + 1` queries. At the conclusion of the test, the benchmark executes `SELECT SUM(v) FROM t`. If mutual exclusion failed and updates were lost, `SUM(v)` will not match the total update counter, failing `counter_ok`.

#### Q37: What is ThreadSanitizer, and what does `make test-tsan` prove?
**Answer:** ThreadSanitizer (TSan) is a compiler-based instrumentation tool (`-fsanitize=thread`) that tracks memory access history and shadow memory tags to detect data races at run time. Passing `make test-tsan` proves that no two threads accessed shared memory concurrently without synchronization barriers.

---

### Category 8: Academic Defense & Examiner Challenges

#### Q38: "If Policy B uses Hedge over 6 arms, doesn't updating 6 arms on every acquisition add excessive overhead?"
**Answer:** In `src/policy.c:178-190`, the counterfactual update evaluates a simple closed-form arithmetic check (`o->w_ns <= b ? o->w_ns : b + C`) across 6 floats in registers. Furthermore, the expensive softmax exponentiations and probability updates are executed only once every 16 slow paths (`RECOMPUTE = 16`). As measured in `calib policy` (`README.md:148`), the entire choose/update sequence costs ~10.5 ns / ~27.9 ns, which is executed completely outside the critical section.

#### Q39: "Why didn't you evaluate on a multi-socket NUMA server?"
**Answer:** As recorded in `PROGRESS.md:95` (Deviation D3) and `RESEARCH_PHASE.md` §9, machine availability was constrained to a single mobile workstation (AMD Ryzen 7 6800H). Multi-socket NUMA scaling remains an explicitly declared limitation and a primary candidate for future research.

#### Q40: "Can an application experience deadlock if a thread crashes while holding a futex lock?"
**Answer:** Yes. Neither standard futexes nor our custom locks automatically release upon thread death. In Linux, robust futexes (`FUTEX_WAIT_REQUEUE_PI` / robust lists) address this by registering a kernel list that automatically unlocks holding mutexes upon task termination. Robust futexes were excluded from project scope (`BUILD_PHASE.md:32-37`).

---

## Chapter 31: Common Misconceptions in Synchronization and Benchmarking

```
+---------------------------------------------------------------------------------------------------+
|                              COMMON SYNCHRONIZATION MISCONCEPTIONS                                |
|                                                                                                   |
|    MISCONCEPTION 1: "Spinlocks are always faster than mutexes for short holds."                   |
|    REALITY:          If the lock holder is preempted or throttled, spinning threads waste        |
|                     millions of cycles and ruin tail latency.                                     |
|                                                                                                   |
|    MISCONCEPTION 2: "Futexes are slow because they involve the Linux kernel."                     |
|    REALITY:          The uncontended futex path is a single userspace atomic CAS instruction.     |
|                     The kernel is only entered when threads actually contend.                     |
|                                                                                                   |
|    MISCONCEPTION 3: "A lock that maximizes throughput is objectively the best lock."              |
|    REALITY:          High throughput in futex locks is frequently achieved through thread barging |
|                     and starvation, causing catastrophic p99.9 tail latency spikes.               |
|                                                                                                   |
|    MISCONCEPTION 4: "Spinning on an atomic variable is just a memory read."                       |
|    REALITY:          Repeated atomic CAS writes generate heavy RFO bus invalidations across       |
|                     CPU cores, saturating memory interconnect bandwidth.                          |
+---------------------------------------------------------------------------------------------------+
```

1. **Misconception: "Spinning is always faster for critical sections shorter than a context switch."**  
   *Reality:* This textbook rule assumes the lock holder is continuously executing on a physical CPU core. If the lock holder is context-switched out, preempted by the scheduler, or throttled by a cgroup CPU quota, spinning waiters burn cycles doing zero productive work.
2. **Misconception: "A futex lock is slow because system calls are expensive."**  
   *Reality:* When uncontended, a futex lock executes *zero* system calls. In `src/lock_futex.c:51-54`, uncontended acquisition is a single userspace `lock cmpxchg` instruction executing in ~2.87 ns. The kernel is only engaged when true contention occurs.
3. **Misconception: "Throughput is the only metric that matters in lock benchmarking."**  
   *Reality:* Maximizing throughput often comes at the expense of severe fairness degradation and tail latency explosions. The classic futex lock achieves high throughput via thread barging, leaving sleeping threads starved in the kernel.
4. **Misconception: "Testing under high load automatically validates correctness."**  
   *Reality:* High load alone does not detect subtle memory ordering violations. ThreadSanitizer (`make test-tsan`), explicit overlap counters, and mutual exclusion assertions (`counter_ok`) are required to guarantee that synchronization invariants hold.

---

## Chapter 32: Guided Student Study and Practical Exercise Plan

### 32.1 Recommended Study Progression
For a student preparing to defend this project, follow this four-stage study path:
- **Day 1: Theoretical Foundations:** Master Chapters 4 through 13. Focus on memory ordering (acquire/release), the lost wake-up race condition, and the ski-rental analogy.
- **Day 2: Core Code Mastery:** Walk line-by-line through `src/common.h`, `src/futex.h`, `src/tsc.h`, and `src/lock_futex.c`. Practice drawing the three-state futex state machine from memory.
- **Day 3: Adaptive Locks & Throttling:** Study `src/policy.c` and `src/lock_adaptive.c`. Be prepared to explain how Policy B computes counterfactual costs for all arms, and how `ta_main` detects cgroup throttling.
- **Day 4: Defense & Question Practice:** Rehearse the 10-minute presentation (Chapter 29) aloud, and quiz yourself using the 40-question bank (Chapter 30).

---

### 32.2 Hands-On Code Exercises

#### Exercise 1: Tracing the Three-State Futex Lock
- **File:** `src/lock_futex.c`
- **Task:** Trace the execution of two threads ($T_A$ and $T_B$) where $T_A$ holds the lock in state 1. $T_B$ calls `flock_lock()`. What line of code transitions the word from 1 to 2? What line transitions it back to 0?
- **Verification:** Confirm against `src/lock_futex.c:76` and `src/lock_futex.c:90`.

#### Exercise 2: Simulating the Lost Wake-Up Race
- **File:** `src/lock_futex.c`
- **Task:** Suppose line 79 was modified to call `syscall(SYS_futex, &l->word, FUTEX_WAIT_PRIVATE, 0, ...)`. Why would this immediately cause a deadlock or failure?
- **Verification:** Because `l->word` is set to 2 at line 76. The kernel would find $2 \ne 0$ and immediately abort with `EAGAIN`.

#### Exercise 3: Inspecting Machine Capabilities
- **Command:** Run `scripts/manifest.py --stdout | jq .`
- **Task:** Identify your machine's CPU model, core layout, invariant TSC frequency, and active CPU idle C-states.
