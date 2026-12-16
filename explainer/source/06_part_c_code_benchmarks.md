## Chapter 18: Benchmark Harness and Microbenchmarks

---

### 18.1 The Benchmark Harness (`src/bench.c`)

#### Purpose
`src/bench.c` (`src/bench.c:1-663`) is the core execution driver. It spawns $T$ worker threads, applies pinning, executes scheduled workload phases, samples acquisition latencies into thread-private histograms, and validates mutual exclusion invariants.

```
+---------------------------------------------------------------------------------------------------+
|                                  BENCHMARK HARNESS WORKER LOOP                                    |
|                                                                                                   |
|             +---------------------------------------------------------------+                     |
|             | 1. Thread Pinning: pin_self(cpu)                              |                     |
|             | 2. Preallocate thread-private buffers: hist, win, wst         |                     |
|             | 3. Double Barrier Synchronization: bar_ready -> bar_go        |                     |
|             +-------------------------------+-------------------------------+                     |
|                                             |                                                     |
|                                             v                                                     |
|                             +-------------------------------+                                     |
|                             |      MAIN MEASUREMENT LOOP    |                                     |
|                             +---------------+---------------+                                     |
|                                             |                                                     |
|                       +---------------------+---------------------+                               |
|                       |                                           |                               |
|                       v                                           v                               |
|            [ TIMED ACQUISITION ]                        [ CRITICAL SECTION WORK ]                 |
|       t0 = tsc_ordered();                          cs_data[0][0]++; (Shared counter)              |
|       ops->lock(l);                                spin_work(ph->hold_iters); (Work loop)         |
|       t1 = tsc_ordered();                          ops->unlock(l);                                |
|       latency = t1 - t0;                                          |                               |
|                       |                                           v                               |
|                       v                                 [ THINK TIME WORK ]                       |
|           hist_add(&ts->hist, latency);                 spin_work(ph->think_iters);               |
|           ts->win[w]++; charge_window();                                                          |
+---------------------------------------------------------------------------------------------------+
```

#### Detailed Code Walkthrough
- **Two-Stage Barrier Synchronization (`src/bench.c:158-160`):**
  - **[WHAT THE CODE DOES]**: Worker threads wait on two consecutive POSIX barriers:
    ```c
    pthread_barrier_wait(&bar_ready);
    pthread_barrier_wait(&bar_go);
    ```
  - **[WHY IT WAS DONE]**: Barrier 1 (`bar_ready`) ensures all threads have completed thread initialization, memory allocation, and CPU core pinning. The main thread then records initial system state (CPU temperatures, cgroup statistics) and sets `g.start_tsc` before releasing Barrier 2 (`bar_go`). All threads begin executing simultaneously with microsecond synchronization.
- **Acquire Latency Measurement (`src/bench.c:183-187`):**
  - **[WHAT THE CODE DOES]**:
    ```c
    uint64_t t0 = 0, t1 = 0;
    if (timing)
        t0 = tsc_ordered();
    ops->lock(l);
    if (timing)
        t1 = tsc_ordered();
    ```
  - Samples latency with fenced TSC reads immediately before and after `ops->lock()`.
- **The Mutual Exclusion Assertion (`counter_ok` in `src/bench.c:188-190, 574-577`):**
  - **[WHAT THE CODE DOES]**: Inside the critical section, each thread increments a shared non-atomic counter:
    ```c
    cs_data[0][0]++;
    ```
  - At the conclusion of the run, the main thread computes the sum of all measured and unmeasured acquisitions across all threads:
    ```c
    uint64_t ops_all = 0;
    for (int i = 0; i < cfg.threads; i++)
        ops_all += ts[i].ops_total;
    bool counter_ok = (cs_data[0][0] == ops_all);
    ```
  - **[WHY IT WAS DONE]**: If the lock allows even a single race condition, concurrent non-atomic increments will clobber each other, causing `cs_data[0][0] != ops_all`. If `counter_ok` is false, the benchmark immediately aborts with non-zero exit status, guaranteeing that race conditions are never silently recorded as valid data.
- **Windowed Throughput & Slow-Path Tracking (`src/bench.c:199-206`):**
  - Acquisition counts are recorded in discrete 10 ms time windows (`ts->win[w]++`), enabling time-series plotting of throughput across phase transitions.
- **Drift Covariates Tracking (`src/bench.c:222-250, 615-620`):**
  - Reads CPU package temperature (`Tctl`) via sysfs hwmon (`/sys/class/hwmon/hwmon*/temp1_input`) immediately before and after the run.
  - Re-evaluates work-loop calibration (`iters_per_ns_after`) immediately post-run. If CPU thermal throttling slows the core clock, the drift is documented in the run's JSON metadata.

---

### 18.2 Wake-Up Latency Microbenchmark (`src/wakebench.c`)

#### Purpose
`src/wakebench.c` (`src/wakebench.c:1-335`) isolates and quantifies the pure overhead of waking a parked thread from the Linux kernel wait queue across different CPU placements, idle sleep depths, and background loads (answering Research Question RQ1).

```
+---------------------------------------------------------------------------------------------------+
|                                  WAKEBENCH TIMING ARCHITECTURE                                    |
|                                                                                                   |
|             Sleeper Thread (Pinned to CPU A)               Waker Thread (Pinned to CPU B)         |
|                                                                                                   |
|             1. Signals readiness via sh.ready                                                     |
|             2. Calls futex_wait(&sh.seq, i)                3. Waits for sh.ready                  |
|             3. Enters Kernel Wait Queue                    4. Executes idle_delay(idle_us)        |
|                (CPU A enters C-state)                         (Sleeps or spins)                   |
|                                                            5. Stamps TSC: wake_at = tsc_now()     |
|                                                            6. Calls sys_futex(FUTEX_WAKE)         |
|                                                                       |                           |
|             7. Kernel sends IPI to CPU A <----------------------------+                           |
|             8. CPU A exits C-state                                                                |
|             9. Sleeper returns to user space                                                      |
|            10. Stamps TSC: woke_at = tsc_ordered()                                                |
|                                                                                                   |
|                       WAKE LATENCY SAMPLE = woke_at[i] - wake_at[i]                               |
+---------------------------------------------------------------------------------------------------+
```

#### Detailed Code Walkthrough
- **The Measurement Loop (`src/wakebench.c:74-88, 113-176`):**
  - **Sleeper:** Pins to `sleeper_cpu` (CPU 2). Sets `sh.ready = i + 1`, calls `futex_wake(&sh.ready, 1)`, and immediately blocks in `futex_wait(&sh.seq, i)`. Upon return, it records `woke_at[i] = tsc_ordered()`.
  - **Waker:** Pins to `waker_cpu`. Waits for `sh.ready == i + 1`. Executes `idle_delay(cfg.idle_us)` to allow the sleeper's core to sink into an architectural power-saving C-state. It then stamps `wake_at[i] = tsc_now()`, advances `sh.seq = i + 1`, and calls `futex_wake(&sh.seq, 1)`.
- **Sample Formula (`src/wakebench.c:203`):**
  $$\text{wake\_ns} = \text{tsc\_to\_ns}(\text{woke\_at}[i] - \text{wake\_at}[i])$$
  This captures the complete kernel wake path: system call entry, hash queue lookup, scheduling, Inter-Processor Interrupt (IPI) delivery, C-state exit latency, context restoration, and return to user space.
- **Handling Missed Wakes (`src/wakebench.c:161-163, 201-205`):**
  - If `futex_wake` returns 0, the sleeper had not yet entered the kernel when the wake arrived. The sample is flagged as `missed` and excluded from latency percentiles.

---

### 18.3 Calibration and System Validation (`src/calib.c`)

#### Purpose
`src/calib.c` (`src/calib.c:1-276`) provides stand-alone diagnostic subcommands:
1. `calib tsc-hz`: Calibrates the invariant TSC frequency against `CLOCK_MONOTONIC_RAW` and measures the work-loop rate (`iters_per_ns`).
2. `calib timer`: Measures microarchitectural timing costs:
   - Fenced TSC pair (`lfence; rdtsc; lfence`): ~20 ns.
   - Unfenced TSC pair (`rdtsc`): ~10 ns.
   - `cpu_relax()` (`PAUSE`): ~14 ns.
   - Uncontended `futex_wake` with no waiters: ~295 ns.
   - Uncontended lock + unlock for every lock primitive (2.87 ns for `park`, ~3.2 ns for adaptive).
3. `calib tsc-sync A B`: Performs a cross-CPU ping-pong test to verify that the TSC is strictly synchronized across physical cores and sockets without phase skew.
4. `calib policy`: Measures the execution overhead of Policy A, Hedge, and EXP3 decision and update functions single-threaded without a lock.

---

## Chapter 19: Real-Application Interposition

### 19.1 The LD_PRELOAD Interposition Shim (`src/shim.c`)

#### Purpose
`src/shim.c` (`src/shim.c:1-252`) compiles into the shared library `build/libflshim.so`. It dynamically intercepts standard POSIX threading mutex calls (`pthread_mutex_init`, `pthread_mutex_lock`, `pthread_mutex_unlock`, `pthread_mutex_destroy`) and transparently substitutes `futex-lab` locks into unmodified compiled applications.

```
+---------------------------------------------------------------------------------------------------+
|                                 LD_PRELOAD SHIM INTERCEPTION FLOW                                 |
|                                                                                                   |
|     Application (e.g., SQLite 3)                    LD_PRELOAD Shim (libflshim.so)                |
|                                                                                                   |
|     Calls pthread_mutex_lock(&m) ---------> 1. Intercepts call in user space.                     |
|                                             2. Inspects mutex memory layout:                      |
|                                                Reads pointer at offset 24: slot(&m).              |
|                                             3. If NULL: Allocates lock_create() via CAS.          |
|                                             4. Handles Recursive Mutex Semantics:                 |
|                                                - If current thread already owner:                 |
|                                                  count++; return 0;                               |
|                                             5. Invokes Custom Futex-Lab Primitive:                |
|                                                g_ops->lock(s->lock);                              |
|                                                atomic_store(&s->owner, current_thread);           |
|                                                s->count = 1; return 0;                            |
+---------------------------------------------------------------------------------------------------+
```

#### Detailed Code Walkthrough
- **Transparent Object Association Without Hash Tables (`src/shim.c:78-116`):**
  - **[WHAT THE CODE DOES]**: Glibc’s x86-64 `pthread_mutex_t` structure is 40 bytes. Bytes 24..31 represent the internal `__list` field (used only for robust mutexes).
  - The shim casts this field to an atomic pointer:
    ```c
    static inline _Atomic(struct shim_mutex *) *slot(pthread_mutex_t *m)
    {
        return (_Atomic(struct shim_mutex *) *)((char *)m + 24);
    }
    ```
  - When an application locks a statically initialized mutex (`PTHREAD_MUTEX_INITIALIZER`), the pointer is initially `NULL`. The shim allocates a `struct shim_mutex` on first use and installs it using `atomic_compare_exchange_strong` (`src/shim.c:112-115`).
  - **[WHY IT WAS DONE]**: Eliminates the need for a global hash table mapping mutex pointers to custom locks. Hash tables create a centralized bottleneck that degrades multi-threaded scaling.
- **Recursive Mutex Emulation (`src/shim.c:138-151`):**
  - Many applications (including SQLite) require recursive mutexes (`PTHREAD_MUTEX_RECURSIVE`).
  - The shim inspects glibc's `__kind` attribute at offset 16 (`src/shim.c:110`). If recursive, it tracks the owner's thread ID and increments an internal recursion `count`.
- **Condition Variable Guard (`src/shim.c:216-238`):**
  - **[WHAT THE CODE DOES]**: If the target application calls `pthread_cond_wait`, the shim prints an error and aborts (`src/shim.c:218-220`).
  - **[WHY IT WAS DONE]**: Documented in comments: Glibc's `pthread_cond_wait` releases and re-acquires mutexes through internal private libc entry points that bypass `LD_PRELOAD`. Intercepting mutexes while allowing glibc's condition variables to run causes memory corruption. Applications evaluated under the shim must avoid heavy condition variable usage.

---

### 19.2 The SQLite Benchmark (`src/sqlbench.c`)

#### Purpose
`src/sqlbench.c` (`src/sqlbench.c:1-313`) evaluates lock algorithms on a real-world software system: **SQLite 3 (v3.53.4)**.

#### Experimental Design
- **Single Shared Connection:** Operates in SQLite's serialized mode (`SQLITE_OPEN_FULLMUTEX`). All $T$ worker threads share a single in-memory database connection (`sqlite3 *db`).
- **Heavy Contention:** Every database API invocation (`sqlite3_prepare_v2`, `sqlite3_bind_*`, `sqlite3_step`, `sqlite3_reset`) acquires the connection's internal recursive mutex.
- **Workload Mixture:** 10,000 table rows. Each operation randomly performs:
  - 90% Point Reads: `SELECT v FROM t WHERE k = ?`
  - 10% Point Writes: `UPDATE t SET v = v + 1 WHERE k = ?`
- **Correctness Assertion:** At the end of the run, the benchmark executes `SELECT SUM(v) FROM t`. The sum must equal the exact number of executed `UPDATE` statements across all threads (`counter_ok` in `src/sqlbench.c:9-10, 271-274`).

---

## Chapter 20: Test Suite and Verification (`tests/test_locks.c`)

### 20.1 Correctness Assertions and Race Detection
`tests/test_locks.c` (`tests/test_locks.c:1-168`) tests mutual exclusion invariants across all lock variants under heavy thread contention.

#### Verification Mechanics
1. **The Overlap Detector (`tests/test_locks.c:63-69`):**
   - Inside the critical section, each thread atomically sets an `in_cs` flag:
     ```c
     if (atomic_exchange_explicit(&sh.in_cs, 1, memory_order_relaxed) != 0)
         atomic_fetch_add_explicit(&sh.overlaps, 1, memory_order_relaxed);
     sh.counter++;
     // ... critical work ...
     atomic_store_explicit(&sh.in_cs, 0, memory_order_relaxed);
     ```
   - If two threads enter the critical section concurrently, `atomic_exchange` returns `1`, and `overlaps` increments.
   - A passing test requires **strictly zero overlaps** across millions of acquisitions.
2. **Non-Atomic Counter Verification:**
   - Variable `sh.counter` is intentionally a plain, non-atomic `uint64_t`. Under GCC's ThreadSanitizer (`-fsanitize=thread`), any synchronization flaw immediately triggers a ThreadSanitizer data-race report.
3. **Deadlock Watchdog Alarm (`tests/test_locks.c:45-54`):**
   - Registers a POSIX `SIGALRM` handler via `alarm(watchdog_sec)`.
   - If a lost wake-up or deadlock causes the test to hang, the watchdog fires, logs the failing lock configuration, and terminates the process with exit code 3.

---

### Questions an Examiner Might Ask (Harness and Tooling)

**Q1: How does the benchmark harness ensure that timing measurements do not perturb the lock's performance?**  
*Answer grounded in code:* In `src/bench.c:137-141`, each thread pre-allocates all latency histogram buffers, window throughput arrays, and counter structures *before* the start barrier. During the timed run, threads write exclusively to thread-local private heap memory, generating zero cross-core cacheline invalidations.

**Q2: Why does the LD_PRELOAD shim store its lock pointer inside `pthread_mutex_t` at offset 24?**  
*Answer grounded in code:* In `src/shim.c:8-12, 78-81`, bytes 24..31 of glibc's 64-bit `pthread_mutex_t` correspond to the internal `__list` pointer used only for robust mutexes. Storing the custom lock pointer directly inside the mutex structure allows $O(1)$ zero-cost lookup on every lock call, avoiding global hash tables that create multi-core scaling bottlenecks.

**Q3: What does a watchdog alarm expiration in `test_locks.c` indicate?**  
*Answer grounded in code:* In `tests/test_locks.c:45-54`, the watchdog handler `on_alarm()` triggers only if a test run hangs without completing its iteration quota. In a futex-based lock, this indicates a **lost wake-up race condition**, where all contending threads entered `FUTEX_WAIT` after a wake-up signal was lost, deadlocking the system.
