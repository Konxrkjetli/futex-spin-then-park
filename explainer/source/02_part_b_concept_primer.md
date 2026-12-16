# Part B: Concept Primer (First Principles)

---

## Chapter 4: Concurrency, Race Conditions, and Critical Sections

### 4.1 Threads and Shared Memory
A thread is the fundamental execution unit dispatched by the operating system kernel scheduler. In a POSIX multithreaded application on Linux, multiple threads execute within the same virtual address space. They share global variables, heap allocations, and open file descriptors, while maintaining private execution contexts consisting of CPU register states and private thread execution stacks.

When multiple threads concurrently read and write the same shared memory locations without coordination, unpredictable execution interleavings produce non-deterministic software failures known as **race conditions**.

### 4.2 The Classic Data Race
Consider two threads executing a simple integer increment on a shared memory location:

```c
// Shared variable across threads
uint64_t counter = 0;

void increment() {
    counter++;
}
```

At the machine architecture level, `counter++` is not an atomic operation. The CPU executes three discrete instructions:
1. **Load:** Read the current value of `counter` from main memory or CPU cache into a CPU register ($R_1 \leftarrow [\text{counter}]$).
2. **Modify:** Add 1 to the register value ($R_1 \leftarrow R_1 + 1$).
3. **Store:** Write the updated register value back to the memory location ($[\text{counter}] \leftarrow R_1$).

If Thread $A$ and Thread $B$ execute concurrently, their instructions can interleave:

| Time | Thread A Action | Thread B Action | Register A | Register B | Memory `counter` |
|---|---|---|---|---|---|
| $t_1$ | Read `counter` (0) | *Idle* | 0 | - | 0 |
| $t_2$ | *Preempted* | Read `counter` (0) | 0 | 0 | 0 |
| $t_3$ | *Idle* | Increment ($0 + 1 = 1$) | 0 | 1 | 0 |
| $t_4$ | *Idle* | Write back 1 | 0 | 1 | **1** |
| $t_5$ | Increment ($0 + 1 = 1$) | *Idle* | 1 | 1 | 1 |
| $t_6$ | Write back 1 | *Idle* | 1 | 1 | **1** |

Two increments occurred, yet the counter advanced by only 1. One update was silently lost.

### 4.3 Critical Sections and Mutual Exclusion
The sequence of instructions accessing shared state is called the **critical section**. To ensure program correctness, synchronization mechanisms must enforce **mutual exclusion**:
> If thread $T_i$ is executing inside a critical section, no other thread $T_j$ ($j \ne i$) can enter that critical section simultaneously.

Every mutual exclusion lock must guarantee three fundamental properties:
1. **Safety (Mutual Exclusion):** At most one thread holds the lock at any time.
2. **Liveness (Progress):** If the lock is free and threads wish to acquire it, one will succeed without indefinite delay.
3. **Starvation Freedom (Fairness):** Every thread that attempts to acquire the lock eventually succeeds. (As we will discover, many high-performance OS locks sacrifice strict fairness to maximize overall throughput).

---

## Chapter 5: Atomic Operations and Memory Ordering

### 5.1 Hardware Atomic Instructions
To coordinate threads without races, modern CPU architectures provide **atomic read-modify-write (RMW)** machine instructions. An instruction is atomic if it executes as a single, indivisible transaction from the perspective of all other CPU cores on the system bus.

In C11 (`<stdatomic.h>`), the project utilizes three primary atomic primitives:

#### 1. Compare-And-Swap (CAS)
```c
bool atomic_compare_exchange_strong(_Atomic uint32_t *addr, uint32_t *expected, uint32_t desired);
```
- **Semantics:** Reads `*addr`. If `*addr == *expected`, it updates `*addr = desired` and returns `true`. If `*addr != *expected`, it overwrites `*expected = *addr` and returns `false`.
- **x86 Assembly:** `lock cmpxchg [addr], desired`.
- **Project Usage:** Fast-path lock acquisition (`src/lock_futex.c:51-54`).

#### 2. Atomic Exchange (`xchg`)
```c
uint32_t atomic_exchange(_Atomic uint32_t *addr, uint32_t desired);
```
- **Semantics:** Writes `desired` to `*addr` and returns the previous value held in `*addr`.
- **x86 Assembly:** `xchg [addr], desired` (implicitly carries a bus lock on x86).
- **Project Usage:** Marking the lock word as contended (`src/lock_futex.c:76`).

#### 3. Atomic Fetch-and-Subtract (`fetch_sub`)
```c
uint32_t atomic_fetch_sub(_Atomic uint32_t *addr, uint32_t value);
```
- **Semantics:** Subtracts `value` from `*addr` and returns the old value prior to subtraction.
- **x86 Assembly:** `lock xadd [addr], -value`.
- **Project Usage:** Lock release in `flock_unlock` (`src/lock_futex.c:89`).

---

### 5.2 Memory Ordering Semantics
On modern out-of-order processors, compilers and CPU hardware aggressively reorder memory reads and writes to maximize execution pipeline throughput. Without explicit memory ordering constraints, instructions inside a critical section can be reordered outside the lock!

C11 specifies a formal memory model. The `futex-lab` codebase utilizes three memory orders:

```
+---------------------------------------------------------------------------------------------------+
|                                  MEMORY ORDERING IN ACQUIRE/RELEASE                               |
|                                                                                                   |
|             Thread A (Lock Holder)                          Thread B (Next Acquirer)              |
|                                                                                                   |
|      [Ordinary Operations / Think Time]                                                           |
|                     |                                                                             |
|                     v                                                                             |
|      [ LOCK ACQUIRE: memory_order_acquire ]                                                       |
|        - Creates acquire barrier.                                                                 |
|        - No reads/writes below can move above.                                                    |
|                     |                                                                             |
|                     v                                                                             |
|         =========================                                                                 |
|         CRITICAL SECTION WORK                                                                     |
|         counter++; spin_work(hold);                                                               |
|         =========================                                                                 |
|                     |                                                                             |
|                     v                                                                             |
|      [ LOCK RELEASE: memory_order_release ]                                                       |
|        - Creates release barrier.                                                                 |
|        - All writes above are visible in memory.                                                  |
|                     |                                                                             |
|                     +------------------- Synchronizes-With --------------------->+                |
|                                                                                   |               |
|                                                                                   v               |
|                                                                     [ LOCK ACQUIRE: acquire ]     |
|                                                                       - Guaranteed to see all     |
|                                                                         writes from Thread A.     |
+---------------------------------------------------------------------------------------------------+
```

1. **`memory_order_relaxed`:** Guarantees atomicity of the single read or write, but provides **zero synchronization or ordering constraints**. Instructions before or after can be freely reordered by the compiler and CPU.
   - *Code Citation:* Used when reading lock state during spinning (`src/lock_futex.c:61`) or sampling counters.
2. **`memory_order_acquire`:** Applied to read/load operations. Guarantees that **no subsequent memory read or write in program order can be reordered before this operation**.
   - *Code Citation:* Used when acquiring the lock (`src/lock_futex.c:52, 64, 76`). This ensures operations inside the critical section cannot execute before the lock is secured.
3. **`memory_order_release`:** Applied to write/store operations. Guarantees that **all preceding memory reads and writes in program order are committed and globally visible before this operation takes effect**.
   - *Code Citation:* Used when unlocking (`src/lock_futex.c:89-90`). This ensures all shared memory modifications made inside the critical section are visible to whichever thread next acquires the lock.

> [!NOTE]
> **Key Idea: Synchronizes-With**: An atomic store with `memory_order_release` that is subsequently read by an atomic load with `memory_order_acquire` establishes a formal **synchronizes-with** relationship between the two threads, guaranteeing memory visibility across CPU cores without requiring full sequential consistency barriers (`mfence`).

---

## Chapter 6: Linux Futexes in Depth

### 6.1 The History and Motivation for Futexes
Before Linux 2.6, synchronization primitives required an operating system system call for every lock and unlock operation. Entering the kernel requires saving registers, switching privilege rings (Ring 3 to Ring 0), changing page tables, and checking scheduler state. This cost hundreds of CPU cycles even when the lock was completely uncontended!

To solve this, kernel developers Hubertus Franke, Rusty Russell, and Matthew Kirkwood introduced the **Fast Userspace Mutex (futex)** at the 2002 Ottawa Linux Symposium:
> Keep the uncontended path entirely in user space via single-instruction atomic operations. Invoke the operating system kernel *only* when threads actually contend.

### 6.2 The Anatomy of a Futex
A futex is not an allocated kernel object. It consists of:
1. A standard **32-bit integer in user-space virtual memory** (`uint32_t`), aligned to 4 bytes.
2. A **kernel wait queue** keyed by the physical memory address backing that 32-bit word.

The Linux kernel exposes this through a single multiplexed system call:
```c
long syscall(SYS_futex, uint32_t *uaddr, int futex_op, uint32_t val, 
             const struct timespec *timeout, uint32_t *uaddr2, uint32_t val3);
```

In `futex-lab`, all locks run within a single process. Therefore, the codebase exclusively utilizes **private futexes** (`FUTEX_WAIT_PRIVATE` and `FUTEX_WAKE_PRIVATE` in `src/futex.h:18-27`):

```c
// From src/futex.h:18-27
static inline long futex_wait(_Atomic uint32_t *addr, uint32_t expected)
{
    return syscall(SYS_futex, (void *)addr, FUTEX_WAIT_PRIVATE, expected, NULL, NULL, 0);
}

static inline long futex_wake(_Atomic uint32_t *addr, int n)
{
    return syscall(SYS_futex, (void *)addr, FUTEX_WAKE_PRIVATE, n, NULL, NULL, 0);
}
```

> [!TIP]
> **Why Private Futexes (`FUTEX_WAIT_PRIVATE`)?** Standard futexes hash the virtual address across the entire kernel to allow sharing locks across distinct processes via shared memory (`mmap`). Private futexes bypass global hash tables and omit cross-process accounting, providing significantly lower kernel entry overhead when all threads belong to the same process.

---

### 6.3 The Lost Wake-Up Problem and How Futexes Solve It
The fundamental challenge of user-space sleeping primitives is the **lost wake-up race condition**:

```
+---------------------------------------------------------------------------------------------------+
|                                  THE LOST WAKE-UP RACE CONDITION                                  |
|                                (If the kernel value check were missing)                            |
|                                                                                                   |
|             Thread A (Lock Holder)                           Thread B (Waiter)                    |
|                                                                                                   |
|                                                        1. Sees lock is held.                      |
|                                                        2. Decides to sleep in kernel.             |
|                                                                   |                               |
|                                                                   | [ Preempted by OS ]           |
|                                                                   v                               |
|      3. Finishes critical section.                                                                |
|      4. Sets lock word = 0 (unlocked).                                                            |
|      5. Calls FUTEX_WAKE.                                                                         |
|         - Kernel checks wait queue.                                                               |
|         - Wait queue is EMPTY!                                                                    |
|         - Zero threads awakened.                                                                  |
|      6. Proceeds with other work.                                                                 |
|                                                                   |                               |
|                                                        7. Thread B resumes execution.             |
|                                                        8. Enters kernel and sleeps indefinitely!  |
|                                                                                                   |
|                     DEADLOCK: Thread B is sleeping for a lock that is ALREADY FREE!               |
+---------------------------------------------------------------------------------------------------+
```

#### The Kernel-Assisted Atomic Value Check
The `futex` system call eliminates this race condition through an atomic precondition check:
```c
futex_wait(addr, expected);
```
When `futex_wait` enters the kernel:
1. The kernel acquires an internal hash-bucket spinlock protecting the futex wait queue.
2. The kernel dereferences `addr` in user space and compares its current value against `expected`.
3. **If `*addr != expected`:** The lock state changed *before* the thread went to sleep! The kernel immediately aborts the system call, releases the hash-bucket spinlock, and returns `-1` with `errno = EAGAIN`. The thread stays awake and re-evaluates the lock!
4. **If `*addr == expected`:** The thread is safely enqueued onto the wait queue, marks its task state as `TASK_INTERRUPTIBLE`, releases the hash-bucket spinlock, and calls the scheduler (`schedule()`) to sleep.

Because the check and the enqueuing happen under the kernel's internal lock, **a wake-up cannot be lost between user-space state evaluation and kernel parking**.

---

## Chapter 7: Spinning vs. Sleeping & Scheduler Dynamics

### 7.1 The Cost of Spinning
When a thread spins, it remains in the CPU's run queue in the `TASK_RUNNING` state.
- **Microarchitectural Cost:** A tight loop reading a memory variable causes the execution pipeline to consume instructions at maximum rate. The `cpu_relax()` inline function in `src/common.h:17` invokes `__builtin_ia32_pause()`:
  ```c
  static inline void cpu_relax(void) { __builtin_ia32_pause(); }
  ```
  The x86 `PAUSE` instruction introduces a slight architectural pipeline delay (~14 ns on AMD Zen 3+; see `PROGRESS.md:124`), preventing speculative load execution pipeline stalls and drastically reducing CPU core electrical power consumption.
- **Macroscopic Cost:** If the critical section hold time is long, spinning burns millions of CPU cycles that could be utilized by other productive threads, generating thermal heat and triggering dynamic CPU frequency down-clocking.

### 7.2 The Cost of Parking and Context Switches
When a thread parks via `futex_wait`, it relinquishes the core. The Linux Completely Fair Scheduler (CFS) switches execution context:
1. **Voluntary Context Switch:** The CPU saves the thread's architectural register state into the task kernel stack.
2. **Scheduling Selection:** CFS selects the next runnable thread with the smallest virtual runtime (`vruntime`) from its red-black runqueue tree.
3. **Hardware State Transition:** If no other runnable threads exist, the CPU core enters an architectural low-power idle state (**C-state**).
4. **Wake-up Delays:** When `futex_wake` is executed on another core:
   - The waker core executes a kernel system call.
   - The kernel locates the sleeper's task structure on the futex hash queue.
   - The waker issues an **Inter-Processor Interrupt (IPI)** across the system bus to the sleeper's CPU core.
   - The sleeper's core handles the interrupt, exits its hardware C-state, restores processor registers, invalidates Translation Lookaside Buffer (TLB) lines if switching memory contexts, and places the thread back on the scheduler runqueue.

As measured by the `wakebench` microbenchmark in this project, this wake-up latency is not a negligible fixed quantity: it spans from **2.73 µs to 30.72 µs** depending on hardware idle depth and CPU topology (`README.md:101`).

---

## Chapter 8: Hardware Architecture Effects: Caches, SMT, and C-States

### 8.1 Cache Coherence and the MESI Protocol
Multi-core x86 processors enforce cache coherence across private L1/L2 caches using the MESI (Modified, Exclusive, Shared, Invalid) protocol or its AMD counterpart MOESI (Owner):
- When Thread $A$ acquires a lock via CAS, its CPU core brings the cache line into the **Modified (M)** state.
- If Thread $B$ on another physical core spins by executing atomic CAS operations on that same memory address, Thread $B$'s core issues read-for-ownership (RFO) requests across the shared interconnect.
- This forces the cache line to bounce back and forth between core caches (**cacheline ping-pong**), saturating memory bus bandwidth and slowing down Thread $A$'s progress inside the critical section!

### 8.2 False Sharing and Cacheline Alignment
A standard x86 CPU cache line is **64 bytes**. If a lock variable shares a 64-byte line with unrelated variables (e.g., a thread's private iteration counter), writes to the counter invalidate the lock in other cores' caches!

Furthermore, modern processors feature an **adjacent-line prefetcher** that automatically pulls pairs of 64-byte cache lines (128 bytes total) from main memory into L2.

> [!TIP]
> **Why 128-Byte Padding (`PAD_BYTES`)?**  
> To guarantee that adjacent-line prefetchers never link a lock variable with neighboring thread state, `src/common.h:9-12` defines:
> ```c
> #define CACHELINE 64
> #define PAD_BYTES 128
> ```
> Every lock structure and per-thread state structure in `futex-lab` is aligned and padded to 128 bytes using `alignas(PAD_BYTES)` and `aligned_alloc(PAD_BYTES, size)` (`src/lock_registry.c:55-56`).

---

### 8.3 Simultaneous Multithreading (SMT) Dynamics
Simultaneous Multithreading (AMD SMT or Intel Hyper-Threading) presents two logical hardware threads on a single physical CPU core. SMT siblings share:
- The physical execution units (ALUs, FPUs).
- L1 instruction and data caches.
- Execution branch predictors.

If Thread $B$ is spinning in a busy loop on SMT sibling CPU 3 while Thread $A$ is executing critical section work on CPU 2, **Thread $B$'s spinning steals execution pipelines directly from Thread $A$**, actively lengthening the critical section!

### 8.4 CPU Idle C-States and Wake-Up Latency
When an operating system CPU core has no work, it executes the `HLT` or `MWAIT` instruction, allowing hardware power-management controllers to power down internal functional units:
- **C0:** Active execution state.
- **C1 (Halt):** Core clocks are gated. Exit latency: ~1 µs.
- **C2/C3 (Deep Sleep):** Core voltages are reduced; L1/L2 cache contents may be flushed to shared L3. Exit latency: **tens of microseconds**.

If a lock waiter parks in the kernel and the core goes idle for 10 milliseconds, waking that core up requires paying the full hardware C-state exit penalty.

---

## Chapter 9: Tail Latency, Percentiles, and Fairness

### 9.1 The Deception of Averages
In systems engineering, reporting the arithmetic mean of lock acquisition latency is dangerously misleading. Latency distributions are heavily right-skewed with long, heavy tails:
- A lock might achieve an impressive average latency of 50 nanoseconds across 99.9% of requests, while 0.1% of requests experience a 50-millisecond delay.
- In distributed microservice architectures or high-concurrency database systems, a single user transaction requires hundreds of internal lock acquisitions. If any single lock acquisition hits the 99.9th percentile ($p99.9$), the end-to-end user request stalls.

Throughout `futex-lab`, performance is characterized by percentiles:
- **$p50$ (Median):** Typical acquisition latency.
- **$p99$:** Tail latency representing the slowest 1-in-100 operations.
- **$p99.9$:** Extreme tail latency representing the slowest 1-in-1,000 operations.
- **$\max$:** Worst observed latency.

### 9.2 Thread Barging and Lock Starvation
In the classic three-state futex lock (`src/lock_futex.c`), a lock releaser changes the lock word to 0 and invokes `futex_wake(1)` to wake one sleeping thread from the kernel wait queue.
However, waking that sleeper takes thousands of nanoseconds. During that wake-up window, an active thread running on another CPU core can arrive, attempt an atomic CAS 0 $\to$ 1, and **steal the lock before the sleeper ever wakes up!**

This phenomenon is called **barging**:
- *Advantage:* Maximizes system-wide throughput, because the CPU core immediately performs useful critical-section work without idling.
- *Disadvantage:* Causes severe unfairness and thread starvation. A parked thread can be repeatedly barged past, remaining asleep across thousands of acquisition cycles.

### 9.3 Measuring Fairness: Jain's Index
To quantify fairness, the harness records the acquisition counts $x_i$ for each thread $i \in \{1, \dots, n\}$ and computes **Jain's Fairness Index**:
$$\mathcal{J}(x_1, x_2, \dots, x_n) = \frac{\left(\sum_{i=1}^n x_i\right)^2}{n \sum_{i=1}^n x_i^2}$$
- If all threads achieve identical acquisition shares ($x_1 = x_2 = \dots = x_n$), $\mathcal{J} = 1.0$ (perfect fairness).
- If one thread dominates and others starve, $\mathcal{J} \to \frac{1}{n}$.

---

## Chapter 10: Control Groups (cgroups v2) and CPU Quota Throttling

### 10.1 CFS Bandwidth Control Mechanics
Linux control groups (`cgroup v2`) allow cloud administrators and container runtimes (Docker, Kubernetes) to enforce strict CPU resource boundaries via two parameters in `cpu.max`:
1. **`quota`:** The total CPU execution time (in microseconds) the group may consume per period.
2. **`period`:** The enforcement epoch (typically 100,000 µs = 100 ms).

For example, a container allocated 2 CPU cores has `CPUQuota=200%` on a 100 ms period (`cpu.max = "200000 100000"`).

```
+---------------------------------------------------------------------------------------------------+
|                                 CGROUP CPU QUOTA THROTTLING CASCADE                               |
|                                                                                                   |
|     100 ms Enforcement Period                                                                     |
|     +-------------------------------------------------------------+-----------------------------+ |
|     |  CPU Consumption: 16 threads running concurrently           |  QUOTA EXHAUSTED (Throttled)| |
|     |  - Thread 0 holds lock (performing critical work).          |                             | |
|     |  - Threads 1-15 SPINNING furiously on lock word!            |  ALL THREADS FROZEN!        | |
|     |                                                             |  (Thread 0 cannot release   | |
|     |  Threads 1-15 burn 200 ms quota in just 13 milliseconds!    |   the lock until period     | |
|     +-------------------------------------------------------------+   resets!)                  | |
|     |<----------------------- 13 ms ----------------------------->|<--------- 87 ms ----------->| |
|                                                                                                   |
|             Result: Extreme tail latency spikes (p99.9 explodes to tens of milliseconds)!         |
+---------------------------------------------------------------------------------------------------+
```

### 10.2 The Throttling Lock-Holder Preemption Pathology
When multithreaded software runs under CPU quota throttling:
1. Thread $A$ acquires a mutex and enters its critical section.
2. Contending Threads $B_1 \dots B_{15}$ arrive, find the lock taken, and **spin continuously in user space**.
3. Those 15 spinning threads burn CPU cycles at 15× real-time speed.
4. The container exhausts its 200 ms CPU quota in a fraction of the 100 ms period.
5. The Linux CFS scheduler **throttles the entire control group**, descheduling every thread in the container!
6. **Thread $A$ is frozen mid-critical section!** It cannot execute, cannot finish its work, and cannot release the lock until the 100 ms period expires and the kernel grants new quota.

Spinning under CPU quota limits actively accelerates container exhaustion, turning microsecond critical sections into 100-millisecond outages.

---

## Chapter 11: The Ski-Rental Problem and Competitive Analysis

### 11.1 The Classic Online Problem
The Ski-Rental problem is the canonical framework for online decision-making under uncertainty:
- You travel to a ski resort for an unknown vacation duration of $D$ days. Each day, you do not know if you will break an ankle or if tomorrow will bring rain ($D$ is unknown).
- At the ski shop, you face two choices:
  1. **Rent skis:** Costs \$1 per day.
  2. **Buy skis:** Costs \$B once (forever).

If you knew $D$ in advance (**offline clairvoyance**):
- If $D \le B$, the optimal decision is to rent for $D$ days, paying \$D.
- If $D > B$, the optimal decision is to buy on Day 1, paying \$B.
- The offline optimal cost is $\text{OPT} = \min(D, B)$.

### 11.2 The Deterministic 2-Competitive Strategy
An online algorithm must choose without knowing $D$. The optimal deterministic online policy is:
> **Rent skis for $B - 1$ days. If you ski on day $B$, buy the skis immediately.**

Let us evaluate the worst-case ratio of the online algorithm's cost to the offline optimal cost (**competitive ratio**):
- **Case 1 ($D \le B$):** The algorithm rented every day, paying \$D. $\text{OPT} = D$. Ratio = $D / D = 1$.
- **Case 2 ($D \ge B$):** The algorithm rented for $B - 1$ days (\$B - 1) and bought on day $B$ (\$B), paying a total of $\$2B - 1$. The offline clairvoyant would have bought on Day 1, paying \$B.
$$\text{Competitive Ratio} = \frac{2B - 1}{B} < 2$$
The online algorithm never spends more than **twice** the cost of the clairvoyant offline optimum.

### 11.3 Mapping Ski-Rental to Futex Synchronization
In synchronization:
- **Renting skis = Spinning.** You pay a continuous cost of 1 CPU cycle per cycle of wait time $w$.
- **Buying skis = Parking in the kernel.** You pay a one-time fixed penalty $C$ (the context switch and wake-up latency).

Under the classical assumption that blocking cost $C$ is fixed and known:
$$\text{Optimal Static Budget } b = C$$
- If the lock is held for $w \le C$, the waiter spins for $w$ and acquires the lock, paying $w \le C$.
- If the lock is held for $w > C$, the waiter spins for $C$ and then parks, paying $C + C = 2C$.
- The maximum competitive ratio is $\frac{2C}{C} = 2$.

---

## Chapter 12: Multi-Armed Bandits, Regret, and Online Learning

### 12.1 The Multi-Armed Bandit Framework
When blocking cost $C$ and hold time distributions are non-stationary and unknown, fixed competitive analysis fails. We turn to online learning theory: the **Multi-Armed Bandit (MAB)** problem.
- An agent faces $K$ candidate actions (**arms**), representing discrete spin budgets:
  $$\mathcal{A} = \{b_0, b_1, b_2, \dots, b_{K-1}\}$$
- At each round $t = 1, \dots, T$, the agent selects an arm $a_t \in \mathcal{A}$.
- The environment reveals a loss/cost $\ell_t(a_t)$.

### 12.2 External Regret
The performance of an online learning algorithm is evaluated by its **regret** $\mathcal{R}_T$: the difference between the cumulative cost incurred by the algorithm and the cumulative cost of the best single fixed arm in hindsight:
$$\mathcal{R}_T = \sum_{t=1}^T \ell_t(a_t) - \min_{k \in \{0, \dots, K-1\}} \sum_{t=1}^T \ell_t(k)$$
An algorithm is **no-regret** (or Hannan consistent) if its average per-round regret approaches zero as $T \to \infty$:
$$\lim_{T \to \infty} \frac{\mathcal{R}_T}{T} = 0$$

### 12.3 Full-Information vs. Bandit Feedback
- **Bandit Feedback:** The algorithm only observes the cost of the *chosen* arm $a_t$. The costs of all unselected arms remain completely unknown. Algorithms like **EXP3** (Exponential-weight algorithm for Exploration and Exploitation) utilize importance-weighting to construct unbiased cost estimators:
  $$\hat{\ell}_t(k) = \begin{cases} \frac{\ell_t(k)}{p_t(k)}, & \text{if } k = a_t \\ 0, & \text{otherwise} \end{cases}$$
- **Full-Information Feedback:** The algorithm observes the entire cost vector $\vec{\ell}_t = (\ell_t(0), \dots, \ell_t(K-1))$ for all arms. The **Hedge algorithm** (Freund & Schapire, 1997) maintains a probability distribution:
  $$p_{t+1}(k) \propto p_t(k) \cdot e^{-\eta \ell_t(k)}$$

### 12.4 Censored Counterfactual Feedback in Spin-Then-Park Locks
In synchronization, we possess a unique structural advantage: **feedback is not purely bandit feedback!**
When a thread uses spin budget $b$ and finds the lock held for wait time $w$:
1. If the thread acquires by spinning ($w \le b$): The true wait time $w$ is known exactly! The algorithm can compute the **counterfactual cost** of *every other budget $b'$*:
   $$c(b') = \begin{cases} w, & \text{if } w \le b' \\ b' + C, & \text{if } w > b' \end{cases}$$
2. If the thread parked ($w > b$): Any arm with budget $b' \le b$ definitely would have parked, paying $b' + C$. For arms with $b' > b$, the wait time is estimated from the releaser's unlock timestamp (**censored feedback**).

This insight enables `futex-lab` to run the **Hedge algorithm (Policy B)** with full-information counterfactual feedback, converging orders of magnitude faster than a pure bandit algorithm like EXP3.

---

## Chapter 13: Measurement Rigor and Non-Parametric Statistics

### 13.1 Microbenchmarking Hygiene
Benchmarking low-level operating system synchronization primitives is fraught with experimental pitfalls:
1. **Warm-up:** Cold cache lines and dynamic branch predictor training distort initial iterations. All benchmark runs in `futex-lab` execute an unrecorded 200 ms warm-up before activating measurement buffers (`src/bench.c:49`).
2. **Invariant Time Stamp Counter (TSC):** Relying on `gettimeofday` or `clock_gettime` introduces system call overhead (~20 ns) that dwarfs short lock acquisitions. Modern x86 processors provide an invariant TSC (`constant_tsc`, `nonstop_tsc`) that ticks at a constant hardware frequency independent of CPU core P-state or thermal throttling.
3. **Memory Barrier Fencing:** The `rdtsc` instruction is out-of-order! Surrounding `rdtsc` with `lfence` instructions (`_mm_lfence()`) guarantees that preceding instructions have completed and subsequent instructions have not begun before the timestamp is sampled (`src/tsc.h:24-30`).

### 13.2 Non-Parametric Bootstrap Confidence Intervals
System latencies violate the Gaussian normal distribution assumption. Therefore, standard error and Student's t-distributions cannot be used.
The project utilizes **non-parametric bootstrapping** (`scripts/stats.py:48-56`):
1. Given $R$ experimental runs, draw $R$ runs at random **with replacement**.
2. Compute the metric of interest (e.g., pooled $p99.9$ tail latency ratio) on the resampled set.
3. Repeat this process 2,000 times to construct an empirical sampling distribution.
4. Extract the 2.5th and 97.5th percentiles to form the **95% Bootstrap Confidence Interval**.

---

### Chapter Summary
- Race conditions occur when multiple threads interleave non-atomic operations on shared memory; mutual exclusion locks guarantee safety and progress.
- C11 atomic primitives (`cmpxchg`, `xchg`, `fetch_sub`) combined with acquire/release memory barriers establish formal synchronizes-with relationships without full-pipeline bus stalls.
- Linux futexes combine userspace atomic fast paths with kernel-assisted sleep queues, eliminating lost wake-up races via the atomic expected-value check.
- Hardware cacheline ping-pong, adjacent-line prefetching, SMT pipeline contention, and CPU C-state transitions introduce physical latency variations into lock performance.
- Containerized CPU throttling breaks spinning locks by freezing lock holders mid-critical section.
- Ski-rental competitive analysis and multi-armed bandit learning (Hedge) provide theoretical frameworks for learning optimal spin budgets online.

### Check Your Understanding
1. *Why does `futex_wait(&l->word, 2)` take the parameter `2`, and what happens inside the kernel if `l->word` equals `0` when the system call executes?*
2. *Why does the codebase align lock variables to 128 bytes rather than the standard 64-byte x86 cacheline size?*
3. *What is the difference between bandit feedback and full-information counterfactual feedback in the context of a spin-then-park lock?*
