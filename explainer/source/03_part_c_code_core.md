# Part C: Code Walkthrough (File by File)

---

## Chapter 14: Repository Map and Build System

### 14.1 Repository Layout and File Structure
The `futex-lab` codebase is organized into modular directories separating core C synchronization primitives, microbenchmarks, test suites, Python automation scripts, and analytical documentation:

```
futex-lab/
├── Makefile                # Build orchestration for release, debug, and TSan targets
├── requirements.txt        # Pinned Python statistical dependencies (matplotlib, scipy)
├── config/                 # Frozen pre-registered parameters
│   ├── budgets.json        # Static spin budgets derived from Experiment E1
│   └── policy.json         # Adaptive policy parameters chosen by Tuning Session T3
├── src/                    # Core systems software in C11
│   ├── common.h            # CPU pause, spin-work calibrated loop, cacheline alignment
│   ├── tsc.h, tsc.c        # Invariant TSC timing and CLOCK_MONOTONIC_RAW calibration
│   ├── futex.h             # Private Linux futex system call wrappers
│   ├── topo.h, topo.c      # CPU topology discovery, cores-first thread pinning
│   ├── hist.h, hist.c      # Fixed-memory log-linear latency histogram (<= 0.8% bins)
│   ├── lock.h              # Common polymorphic lock interface and thread statistics
│   ├── lock_registry.c     # Lock registry, spec string parser, 128-byte aligned allocation
│   ├── lock_futex.c        # Three-state futex lock (park-only and static spin-then-park)
│   ├── lock_spin.c         # Test-and-test-and-set spinlock with exponential backoff
│   ├── lock_pthread.c      # glibc default and adaptive mutex wrappers
│   ├── policy.h, policy.c  # Online learning policies (Policy A, Hedge, EXP3)
│   ├── lock_adaptive.c     # Adaptive spin-then-park locks and throttle-aware helper
│   ├── cgroup.h, cgroup.c  # Linux cgroup v2 bandwidth interface reader
│   ├── bench.c             # Multi-threaded lock benchmark harness
│   ├── wakebench.c         # Futex wake-up latency microbenchmark
│   ├── calib.c             # Timer overhead, work-loop calibration, TSC consistency checks
│   ├── shim.c              # LD_PRELOAD interposition library for pthread_mutex
│   └── sqlbench.c          # Real-world application benchmark (SQLite 3 serialized mode)
├── tests/                  # Correctness and race detection
│   └── test_locks.c        # High-concurrency overlap detector and watchdog test
├── scripts/                # Python orchestration, statistics, and figures
│   ├── manifest.py         # Hardware, OS, compiler, and git environment collector
│   ├── validate.py         # Automated harness validation checklist (BUILD_PHASE.md §7.2)
│   ├── experiments.py      # Pre-registered experiment matrices (E1-E10, T3)
│   ├── run_experiments.py  # Seeded runner with dirty-tree check and resumption
│   ├── choose_budgets.py   # Pre-registered rule selecting static budgets from E1
│   ├── choose_policy.py    # Pre-registered rule selecting adaptive beta from T3
│   ├── stats.py            # Non-parametric bootstrap, pooled histograms, order statistics
│   ├── analyze.py          # Analytical pipeline generating result tables for E1-E8, T3
│   ├── supplement.py       # Mann-Whitney U tests and Hodges-Lehmann effect sizes
│   ├── figures.py          # SVG plotting pipeline for Figures 1-10 and Tables 8-9
│   └── generate_pdf.py     # Headless Chromium PDF compilation pipeline
├── results/                # Append-only raw experimental outputs (10,113 data files)
└── docs/                   # Generated reports, paper draft, and literature catalog
    ├── report.md           # Phase 4 academic paper draft
    ├── literature.md       # Catalog of 25 candidate literature sources
    ├── validation.md       # Automated output of scripts/validate.py
    ├── figures/            # Light/dark SVGs, CSV data twins, and tables
    └── results/            # Result summaries for each experiment (e1.md to e9.md)
```

---

### 14.2 The Build System (`Makefile`)

#### Purpose
The `Makefile` (`Makefile:1-64`) manages compilation of the C binaries and shared libraries using GNU `gcc` with strict diagnostic warnings and optimization flags.

#### Key Compilation Targets
- `make` (or `make all`): Builds all six primary executables into `build/`:
  1. `build/bench`: The main multi-threaded lock benchmarking harness (`Makefile:19-20`).
  2. `build/wakebench`: The futex wake-up latency microbenchmark (`Makefile:19-20`).
  3. `build/calib`: Calibration and validation tool (`Makefile:19-20`).
  4. `build/test_locks`: The correctness and overlap test suite (`Makefile:30-31`).
  5. `build/sqlbench`: SQLite 3 benchmark linking `-lsqlite3 -ldl` (`Makefile:23-24`).
  6. `build/libflshim.so`: The dynamic LD_PRELOAD shared object compiled with `-fPIC -shared -fvisibility=hidden` (`Makefile:27-28`).
- `make test`: Compiles and executes `./build/test_locks` across all locks and thread counts (`Makefile:38-39`).
- `make test-tsan`: Compiles `build-tsan/test_locks` with `-fsanitize=thread` and runs it with a 300-second watchdog alarm to detect data races (`Makefile:33-34, 50-51`).
- `make validate`: Runs `scripts/validate.py` to execute the full 15-check harness validation suite (`Makefile:53-54`).
- `make clean`: Removes the `build/` and `build-tsan/` directories (`Makefile:62-63`).

#### Compiler Flags and Rationale
```makefile
# Makefile:1-4
CC          := gcc
CFLAGS      := -std=gnu11 -O2 -g -Wall -Wextra -pthread -D_GNU_SOURCE
TSAN_CFLAGS := -std=gnu11 -O1 -g -Wall -Wextra -pthread -D_GNU_SOURCE -fsanitize=thread
LDLIBS      := -lm
```
- **[WHAT THE CODE DOES]**: Specifies C11 with GNU extensions (`-std=gnu11`), optimization level 2 (`-O2`), debug symbols (`-g`), all warnings enabled (`-Wall -Wextra`), POSIX thread support (`-pthread`), and GNU libc extensions (`-D_GNU_SOURCE`).
- **[WHY IT WAS DONE]**: Optimization `-O2` ensures inline assembly and functions (like `cpu_relax` and `spin_work`) compile to minimal instruction sequences matching production deployments. TSan requires `-O1` or `-O2` to instrument memory accesses without completely destroying timing fidelity.
- **[PITFALL]**: If compiling without `-pthread` or `-D_GNU_SOURCE`, glibc disables non-portable mutex attributes such as `PTHREAD_MUTEX_ADAPTIVE_NP` and CPU affinity interfaces (`sched_setaffinity`).

---

## Chapter 15: Core Support & Timing Layer

### 15.1 System Primitives and Common Utilities (`src/common.h`)

#### Purpose
`src/common.h` (`src/common.h:1-40`) defines cacheline alignment constants, CPU pipeline relax hints, a compiler-opaque calibrated work loop, and fatal error handlers.

```c
// From src/common.h:9-26
#define CACHELINE 64
/* Shared objects are aligned and padded to two lines so the adjacent-line
 * prefetcher never couples one object with its neighbour. */
#define PAD_BYTES 128

#define likely(x)   __builtin_expect(!!(x), 1)
#define unlikely(x) __builtin_expect(!!(x), 0)

static inline void cpu_relax(void) { __builtin_ia32_pause(); }

/* Calibrated busy work. The empty asm makes `i` opaque on every iteration,
 * so the compiler can neither delete the loop nor collapse it into one step.
 * Runs at roughly one iteration per core cycle. */
static inline void spin_work(uint64_t iters)
{
    for (uint64_t i = 0; i < iters; i++)
        __asm__ __volatile__("" : "+r"(i));
}
```

#### Detailed Code Walkthrough
- **Line 9–12 (`CACHELINE`, `PAD_BYTES`):**
  - **[WHAT THE CODE DOES]**: Defines `CACHELINE` as 64 bytes and `PAD_BYTES` as 128 bytes.
  - **[WHY IT WAS DONE]**: Documented in comments: x86 adjacent-line prefetchers automatically fetch 128-byte pairs. Padding shared structures to 128 bytes prevents hardware prefetchers from falsely sharing cachelines across adjacent variables.
- **Line 17 (`cpu_relax`):**
  - **[WHAT THE CODE DOES]**: Emits the x86 `PAUSE` instruction (`__builtin_ia32_pause()`).
  - **[BACKGROUND THEORY]**: In a spinloop, executing `PAUSE` tells the processor pipeline that the code is busy-waiting. This prevents memory order violation pipeline flushes when exiting the loop and reduces electrical power consumption.
- **Line 22–26 (`spin_work`):**
  - **[WHAT THE CODE DOES]**: Executes a `for` loop from 0 to `iters`. On each iteration, it executes `__asm__ __volatile__("" : "+r"(i));`.
  - **[WHY IT WAS DONE]**: In microbenchmarks, compilers frequently optimize away synthetic empty loops (`for (int i=0; i<N; i++);`). The `"+r"(i)` constraint tells the compiler that the inline assembly reads and modifies variable `i` in an unknown way. The compiler is strictly forbidden from unrolling, collapsing, or deleting the loop.
  - **[WHAT THE CODE DOES]**: Each iteration consists of a single loop-carried increment and branch, executing at approximately one cycle per iteration.

---

### 15.2 Invariant Time Stamp Counter (`src/tsc.h` & `src/tsc.c`)

#### Purpose
`src/tsc.h` and `src/tsc.c` provide nanosecond-resolution timing using the x86 Time Stamp Counter (`rdtsc`). They calibrate the hardware TSC frequency against the Linux kernel's `CLOCK_MONOTONIC_RAW` clocksource.

```c
// From src/tsc.h:19-30
/* Cheap read; may be reordered with neighbouring instructions. */
static inline uint64_t tsc_now(void) { return __rdtsc(); }

/* Read fenced on both sides: earlier instructions have completed and later
 * ones have not started. Used for latency timestamps. */
static inline uint64_t tsc_ordered(void)
{
    _mm_lfence();
    uint64_t t = __rdtsc();
    _mm_lfence();
    return t;
}
```

#### Detailed Code Walkthrough
- **`tsc_now()` vs. `tsc_ordered()` (`src/tsc.h:19-30`):**
  - **[WHAT THE CODE DOES]**: `tsc_now()` executes a raw `__rdtsc()` instruction. `tsc_ordered()` surrounds `__rdtsc()` with `_mm_lfence()` before and after.
  - **[BACKGROUND THEORY]**: Modern out-of-order processors can execute `__rdtsc()` speculatively before earlier memory loads complete, or delay it until after subsequent operations. Surrounding `__rdtsc()` with `lfence` instructions guarantees that:
    1. All preceding instructions in program order have retired before the timestamp is sampled.
    2. No subsequent instruction in program order begins execution until the timestamp read is committed.
  - **[WHY IT WAS DONE]**: In `src/bench.c:184-187`, latency measurement samples `t0 = tsc_ordered()` immediately before `lock()` and `t1 = tsc_ordered()` immediately after. Fencing ensures that only the lock acquisition duration is captured, completely excluding critical section work.

- **TSC Frequency Calibration (`src/tsc.c:22-44`):**
  - **[WHAT THE CODE DOES]**: Checks if the environment variable `FL_TSC_HZ` is set (`src/tsc.c:27-29`). If not set, it executes 5 calibration rounds. In each round, it sleeps for 50 milliseconds using `nanosleep`, measures the delta in both `CLOCK_MONOTONIC_RAW` and `tsc_ordered()`, and computes the ratio ticks/second (`src/tsc.c:31-38`). It sorts the 5 estimates and selects the median (`est[2]` in `src/tsc.c:40`).
  - **[WHY IT WAS DONE]**: `CLOCK_MONOTONIC_RAW` is an un-adjusted hardware clock not subject to NTP slew adjustments. Taking the median of 5 independent 50 ms intervals filters out scheduler noise, determining the CPU's exact invariant frequency (3.194 GHz on the project's Ryzen 7 6800H; see `README.md:190`).
  - **[WHAT THE CODE DOES]**: Caches `tsc_ns_per_tick = 1e9 / tsc_hz`, allowing zero-cost integer multiplication to convert cycles to nanoseconds (`src/tsc.h:32-33`).

---

### 15.3 Futex System Call Wrappers (`src/futex.h`)

#### Purpose
`src/futex.h` (`src/futex.h:1-30`) encapsulates the Linux `SYS_futex` system call, exposing minimal inline wrappers for private waiting and waking.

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

#### Detailed Code Walkthrough
- **`futex_wait` (`src/futex.h:18-21`):**
  - **[WHAT THE CODE DOES]**: Invokes `SYS_futex` with operation `FUTEX_WAIT_PRIVATE`. Passes `expected` as the comparison value and `NULL` for timeout.
  - **[BACKGROUND THEORY]**: The kernel atomically verifies that `*addr == expected`. If equal, the thread sleeps until an explicit wake or signal arrives. If `*addr != expected`, it returns immediately with `-1` (`errno = EAGAIN`).
- **`futex_wake` (`src/futex.h:23-26`):**
  - **[WHAT THE CODE DOES]**: Invokes `SYS_futex` with operation `FUTEX_WAKE_PRIVATE`, passing `n` as the maximum number of sleeping threads to wake (typically `n = 1` for mutexes).
  - **[BACKGROUND THEORY]**: The kernel inspects the wait queue for `addr`, dequeues up to `n` waiting tasks, and marks their state as `TASK_RUNNING`. Returns the number of threads actually awakened.

---

### 15.4 Hardware Topology Discovery and Cores-First Pinning (`src/topo.h` & `src/topo.c`)

#### Purpose
`src/topo.h` and `src/topo.c` inspect Linux sysfs (`/sys/devices/system/cpu/`) to detect physical CPU cores and SMT siblings, providing a deterministic **cores-first thread pinning order**.

#### Detailed Code Walkthrough
- **Sysfs Inspection (`src/topo.c:39-51`):**
  - **[WHAT THE CODE DOES]**: Reads `/sys/devices/system/cpu/cpuX/topology/thread_siblings_list` to parse CPU affinity groups.
- **Cores-First Pinning Algorithm (`src/topo.c:53-101`):**
  - **[WHAT THE CODE DOES]**: Groups logical CPUs by physical core. When arranging thread placements:
    1. It assigns the first logical CPU of every physical core (Level 0).
    2. It moves the core containing CPU 0 to the very end of the list (`src/topo.c:86-93`).
    3. It then assigns the second logical CPU (the SMT siblings) of every physical core (Level 1).
  - **[WHY IT WAS DONE]**: Documented in `src/topo.h:4-7` and `README.md:228-230`: CPU 0 handles the vast majority of Linux kernel hardware interrupts and timer ticks. Placing CPU 0 last ensures that benchmarks running at $T \le 7$ threads completely avoid interrupt interference.
  - **[WHAT THE CODE DOES]** (Hypothetical Illustration): On the 8-core / 16-thread test machine, the cores-first order generated by `topo_cpu_order()` is:
    $$\text{Physical Cores: } [2, 4, 6, 8, 10, 12, 14, 0] \longrightarrow \text{SMT Siblings: } [3, 5, 7, 9, 11, 13, 15, 1]$$
- **`pin_self(int cpu)` (`src/topo.c:113-120`):**
  - **[WHAT THE CODE DOES]**: Binds the calling thread to a specific CPU core using `pthread_setaffinity_np()`.

---

### 15.5 High-Dynamic-Range Log-Linear Latency Histograms (`src/hist.h` & `src/hist.c`)

#### Purpose
`src/hist.h` and `src/hist.c` implement a fixed-memory, log-linear latency histogram (inspired by Gil Tene's HdrHistogram) tracking lock acquisition durations in raw TSC cycles.

```c
// From src/hist.h:12-21
#define HIST_SUB_BITS 8
#define HIST_SUB      (1u << HIST_SUB_BITS)          /* 256 */
#define HIST_HALF     (1u << (HIST_SUB_BITS - 1))    /* 128 */
#define HIST_BUCKETS  ((64 - HIST_SUB_BITS + 2) * HIST_HALF)

struct hist {
    uint64_t n, sum, max;
    uint64_t min;      /* valid only when n > 0 */
    uint64_t b[HIST_BUCKETS];
};
```

#### Detailed Code Walkthrough
- **Bucket Index Calculation (`src/hist.h:23-30`):**
  - **[WHAT THE CODE DOES]**: If value $v < 256$, it maps to exact bucket index $v$.
  - If $v \ge 256$, it computes the most significant bit using the CPU count-leading-zeros instruction `__builtin_clzll(v)`:
    ```c
    unsigned msb = 63u - (unsigned)__builtin_clzll(v);
    unsigned e = msb - HIST_SUB_BITS + 1;
    return e * HIST_HALF + (unsigned)(v >> e);
    ```
  - **[BACKGROUND THEORY]**: Every power-of-two range $[2^k, 2^{k+1})$ is divided into 128 uniform sub-buckets. This guarantees that bucket width never exceeds $1/128 \approx 0.78\%$ of the sampled value.
  - **[WHY IT WAS DONE]**: Provides $O(1)$ constant-time insertion without dynamic allocations or locks. Fixed memory footprint is approximately 59 KB per histogram (`HIST_BUCKETS = 7424` buckets $\times 8$ bytes).
- **`hist_add(struct hist *h, uint64_t v)` (`src/hist.h:32-41`):**
  - **[WHAT THE CODE DOES]**: Increments bucket counter `h->b[idx]`, updates `h->min`, `h->max`, `h->n`, and `h->sum`.
- **Quantile Computation (`src/hist.c:38-51`):**
  - **[WHAT THE CODE DOES]**: Computes nearest-rank quantiles by calculating target rank $r = \lceil q \cdot n \rceil$, walking the bucket array, accumulating counts, and returning the midpoint of the winning bucket $(\text{lo} + \text{hi})/2$, clamped to $[\min, \max]$.

---

### Questions an Examiner Might Ask (Core Support Layer)

**Q1: Why does `tsc_ordered()` use `_mm_lfence()` before and after `__rdtsc()`, instead of `__rdtscp()`?**  
*Answer grounded in code:* `rdtscp` waits until previous instructions have executed, but it does *not* prevent subsequent instructions from executing early. To create a strict bidirectional execution fence that completely isolates the `lock()` call, `src/tsc.h:24-30` uses `lfence; rdtsc; lfence`, guaranteeing that zero instructions before or after bleed into the timed interval.

**Q2: How does the work loop in `spin_work()` avoid being removed by compiler optimization?**  
*Answer grounded in code:* In `src/common.h:22-26`, the loop contains `__asm__ __volatile__("" : "+r"(i));`. The `volatile` qualifier prevents the compiler from deleting the asm block, and the `"+r"(i)` constraint tells GCC that `i` is read and modified in register storage, forcing the compiler to execute every loop iteration.

**Q3: What guarantees that two adjacent threads do not suffer from false sharing in the benchmark harness?**  
*Answer grounded in code:* In `src/bench.c:84-95`, each thread's state structure `struct tstate` is explicitly padded and aligned to 128 bytes (`_Static_assert(sizeof(struct tstate) % PAD_BYTES == 0)`). This exceeds the 64-byte hardware cacheline size and prevents the adjacent-line prefetcher from bridging neighboring structures.
