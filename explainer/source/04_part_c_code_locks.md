## Chapter 16: Lock Architecture & Non-Adaptive Locks

---

### 16.1 Common Lock Interface & Polymorphism (`src/lock.h` & `src/lock_registry.c`)

#### Purpose
`src/lock.h` defines the uniform interface through which the benchmark harness interacts with every synchronization primitive. By invoking locks through function pointers, the harness remains completely lock-agnostic, and every lock variant incurs identical indirect-call branch overhead.

```c
// From src/lock.h:18-31
struct lock_ops {
    const char *name;
    const char *arg_name;   /* non-NULL if the spec takes ":<arg>" */
    /* If set, ":<arg>" is optional and parsed by this hook (0 = valid);
     * otherwise a required arg is a number stored in spin_ns. */
    int (*parse)(const char *arg, struct lock_params *p);
    size_t size;
    void (*init)(void *l, const struct lock_params *p);
    void (*lock)(void *l);
    void (*unlock)(void *l);
    void (*destroy)(void *l);   /* may be NULL */
    /* Optional: writes a JSON value describing the lock's own state. */
    void (*report)(void *l, FILE *f);
};
```

#### Detailed Code Walkthrough
- **Per-Thread Slow-Path Statistics (`src/lock.h:36-52`):**
  - **[WHAT THE CODE DOES]**: Defines `struct lock_tstats` declared as thread-local storage (`extern __thread struct lock_tstats lk_stats;`):
    - `slow`: Total acquisitions that missed the uncontended fast path.
    - `spin_acq`: Acquisitions secured while spinning in user space.
    - `parks`: Number of `futex_wait` calls executed.
    - `wakes`: Number of `futex_wake` calls executed on release.
    - `spin_tsc`: Total TSC cycles spent in busy-waiting loops.
    - `budget_tsc`: Sum of chosen spin budgets (adaptive locks).
    - `forced`: Number of slow paths where budget was forced to 0 by cgroup throttling detection.
    - `wake_n`, `wake_tsc`: In-lock wake-up latency sample count and accumulated duration.
  - **[WHY IT WAS DONE]**: In multithreaded benchmarking, updating shared instrumentation counters inside a lock introduces heavy cache invalidation traffic that distorts performance. By keeping all counters strictly thread-local (`__thread`), statistics collection introduces zero cross-core cacheline invalidations.
- **Lock Registry & Memory Allocation (`src/lock_registry.c:26-69`):**
  - **[WHAT THE CODE DOES]**: `lock_lookup(spec, p)` matches string specs (`park`, `spin`, `stp:1000`, `ada`, `hedge`, `ta`, etc.).
  - **[WHAT THE CODE DOES]**: `lock_create(ops, p)` rounds the lock structure size up to a multiple of `PAD_BYTES` (128 bytes) and allocates memory via `aligned_alloc(PAD_BYTES, size)` (`src/lock_registry.c:55-60`).

---

### 16.2 The Three-State Futex Lock (`src/lock_futex.c`)

#### Purpose
`src/lock_futex.c` implements the foundational three-state futex lock based on Ulrich Drepper's canonical "mutex3" design (*Futexes Are Tricky*, 2004/2011; candidate source L1). It forms the engine for two static lock variants:
1. `park`: Spin budget is 0; contended threads immediately enter the kernel to sleep.
2. `stp:<ns>`: Static spin-then-park; contended threads spin up to `<ns>` nanoseconds before entering the kernel.

```c
// From src/lock_futex.c:25-29
struct futex_lock {
    alignas(PAD_BYTES) _Atomic uint32_t word;
    alignas(CACHELINE) uint64_t budget_tsc;   /* read-only after init, off the word's line */
};
_Static_assert(sizeof(struct futex_lock) == PAD_BYTES, "futex_lock layout");
```

#### The Three Architectural States of the Futex Word
The lock word is a 32-bit atomic integer with three valid states:
- **State `0` (Unlocked):** The lock is free. No thread holds the lock, and no waiters are parked in the kernel.
- **State `1` (Locked, Contention-Free):** Exactly one thread holds the lock. No threads are currently sleeping in the kernel.
- **State `2` (Locked, Contended / Sleepers Possible):** Exactly one thread holds the lock, and one or more contending threads may be parked on the kernel wait queue.

```
+---------------------------------------------------------------------------------------------------+
|                                  FUTEX LOCK THREE-STATE MACHINE                                   |
|                                                                                                   |
|                                          +----------------+                                       |
|                                          |   State 0:     |                                       |
|                                          |   UNLOCKED     |                                       |
|                                          +----------------+                                       |
|                                            |            ^                                         |
|                       Fast-Path CAS 0 -> 1 |            | atomic_store 0                          |
|                       (Uncontended lock)   |            | & futex_wake(1)                         |
|                                            v            |                                         |
|                                     +----------------+  |                                         |
|                                     |    State 1:    |  |                                         |
|                                     |    LOCKED      |--+                                         |
|                                     +----------------+                                            |
|                                            |                                                      |
|                          Contention misses |                                                      |
|                          spin budget;      |                                                      |
|                          xchg(word, 2)     |                                                      |
|                                            v                                                      |
|                                     +----------------+                                            |
|                                     |    State 2:    |                                            |
|                                     | LOCKED+WAITERS |                                            |
|                                     +----------------+                                            |
|                                       |            ^                                              |
|                                       +------------+                                              |
|                                    futex_wait(word, 2)                                            |
|                                    while (c != 0) retry                                           |
+---------------------------------------------------------------------------------------------------+
```

---

#### Fast Path vs. Slow Path Walkthrough
Let us examine the exact source code of `flock_lock`:

```c
// From src/lock_futex.c:46-82
static void flock_lock(void *p)
{
    struct futex_lock *l = p;
    uint32_t c = 0;

    // 1. FAST PATH (Pure Userspace)
    if (likely(atomic_compare_exchange_strong_explicit(&l->word, &c, 1,
                                                       memory_order_acquire,
                                                       memory_order_relaxed)))
        return;
    lk_stats.slow++;

    // 2. OPTIONAL USER-SPACE SPINNING (stp variant)
    if (l->budget_tsc) {
        uint64_t t0 = tsc_now(), now, deadline = t0 + l->budget_tsc;
        do {
            cpu_relax();
            c = atomic_load_explicit(&l->word, memory_order_relaxed);
            if (c == 0 &&
                atomic_compare_exchange_weak_explicit(&l->word, &c, 1,
                                                      memory_order_acquire,
                                                      memory_order_relaxed)) {
                lk_stats.spin_acq++;
                lk_stats.spin_tsc += tsc_now() - t0;
                return;
            }
            now = tsc_now();
        } while (now < deadline);
        lk_stats.spin_tsc += now - t0;
    }

    // 3. PARK PATH (Kernel Sleeping)
    c = atomic_exchange_explicit(&l->word, 2, memory_order_acquire);
    while (c != 0) {
        lk_stats.parks++;
        futex_wait(&l->word, 2);
        c = atomic_exchange_explicit(&l->word, 2, memory_order_acquire);
    }
}
```

1. **The Fast Path (`src/lock_futex.c:51-54`):**
   - **[WHAT THE CODE DOES]**: Executes `atomic_compare_exchange_strong_explicit` checking if `l->word == 0`. If true, it atomically updates `l->word = 1` with `memory_order_acquire` and returns immediately.
   - **[WHY IT WAS DONE]**: In the absence of contention, locking requires exactly **one atomic machine instruction** (`lock cmpxchg`) in user space. No kernel system call occurs.
2. **The User-Space Spin Loop (`src/lock_futex.c:57-73`):**
   - **[WHAT THE CODE DOES]**: If `l->budget_tsc > 0`, it computes `deadline = t0 + l->budget_tsc` using the invariant TSC.
   - Inside the loop, it issues `cpu_relax()` (`PAUSE`), performs a relaxed load of `l->word`, and if it observes `0`, attempts a weak CAS from 0 to 1 with acquire ordering.
   - If acquired, it records `spin_acq++`, adds elapsed cycles to `spin_tsc`, and returns without touching the kernel.
   - **[PITFALL (Barging)]**: Notice that a spinning thread grabs the lock by changing `0 -> 1`. Even if other threads are currently sleeping in the kernel (who set the word to 2), the spinner *barges in front of them*.
3. **The Park Path (`src/lock_futex.c:76-81`):**
   - **[WHAT THE CODE DOES]**: Executes `c = atomic_exchange_explicit(&l->word, 2, memory_order_acquire)`.
   - If `c == 0`, the thread actually acquired the lock during the exchange and returns!
   - If `c != 0`, the thread enters the `while (c != 0)` loop: increments `parks++`, calls `futex_wait(&l->word, 2)`, and upon waking, repeats `c = atomic_exchange_explicit(&l->word, 2, memory_order_acquire)`.

---

#### Lock Release Walkthrough (`flock_unlock`)
```c
// From src/lock_futex.c:84-94
static void flock_unlock(void *p)
{
    struct futex_lock *l = p;

    /* 1 -> 0: nobody parked, done. 2 -> 1 means waiters may exist. */
    if (atomic_fetch_sub_explicit(&l->word, 1, memory_order_release) != 1) {
        atomic_store_explicit(&l->word, 0, memory_order_release);
        lk_stats.wakes++;
        futex_wake(&l->word, 1);
    }
}
```

1. **Uncontended Unlock:**
   - **[WHAT THE CODE DOES]**: Executes `atomic_fetch_sub_explicit(&l->word, 1, memory_order_release)`.
   - If `l->word` was `1`, subtracting 1 transitions it to `0`. `fetch_sub` returns `1`. The `if (old != 1)` condition evaluates to `false`.
   - **The unlock completes in user space with zero kernel overhead!**
2. **Contended Unlock:**
   - If sleepers existed, `l->word` was `2`. Subtracting 1 transitions it to `1`, and `fetch_sub` returns `2`.
   - Because `2 != 1`, the thread enters the slow branch:
     - Sets `l->word = 0` with `memory_order_release`.
     - Increments `lk_stats.wakes++`.
     - Calls `futex_wake(&l->word, 1)` to awaken at most one sleeping thread from the kernel wait queue.

---

### 16.3 Step-by-Step Interleaving: 3-Thread Execution Trace

The following table traces a concrete scenario with three threads:
- **Thread 1 ($T_1$):** Initial lock holder.
- **Thread 2 ($T_2$):** Waiter executing `park` (budget = 0).
- **Thread 3 ($T_3$):** Waiter executing `stp` (spinning, barging in).

| Time Step | Thread 1 ($T_1$) Action | Thread 2 ($T_2$) Action | Thread 3 ($T_3$) Action | Lock Word State | Explanation |
|---|---|---|---|---|---|
| $t_0$ | `flock_lock()` | *Idle* | *Idle* | `0 -> 1` | $T_1$ acquires uncontended via CAS 0 $\to$ 1. |
| $t_1$ | Executes CS | `flock_lock()` called | *Idle* | `1` | $T_2$ fails fast-path CAS (word is 1). |
| $t_2$ | Executes CS | `xchg(word, 2)` | *Idle* | `1 -> 2` | $T_2$ marks lock as contended. Returned old val was 1. |
| $t_3$ | Executes CS | `futex_wait(word, 2)` | *Idle* | `2` | $T_2$ enters kernel; kernel confirms word == 2; $T_2$ sleeps. |
| $t_4$ | `flock_unlock()` starts | *Sleeping in kernel* | `flock_lock()` called | `2` | $T_3$ misses fast-path CAS. Enters spinloop. |
| $t_5$ | `fetch_sub(1)` returns 2 | *Sleeping in kernel* | Spins on CPU | `2 -> 1` | $T_1$ sees old val was 2. Enters wake branch. |
| $t_6$ | `store(word, 0)` | *Sleeping in kernel* | Spins on CPU | `1 -> 0` | $T_1$ sets word to 0 before calling wake. |
| $t_7$ | Calls `futex_wake(1)` | Kernel begins wake | **CAS(word, 0, 1)** | **`0 -> 1`** | **BARGING!** $T_3$ sees word is 0, successfully CAS 0 $\to$ 1! |
| $t_8$ | Returns from unlock | Kernel sends IPI | **Enters CS!** | `1` | $T_3$ is working in CS while $T_2$ is still waking up! |
| $t_9$ | *Idle* | $T_2$ resumes in user space | Executes CS | `1` | $T_2$ exits `futex_wait()`. |
| $t_{10}$ | *Idle* | `xchg(word, 2)` | Executes CS | `1 -> 2` | $T_2$ executes exchange: sees word was 1. Not 0! |
| $t_{11}$ | *Idle* | Calls `futex_wait(2)` | Executes CS | `2` | **$T_2$ goes back to sleep!** $T_3$ stole its turn! |

> [!NOTE]
> **Key Idea: Why Barging is Safe:** Notice step $t_{10}$: when the awakened sleeper $T_2$ woke up, the lock was already held by barging spinner $T_3$ (word was 1). $T_2$ executed `xchg(word, 2)`, restoring the word to `2` before calling `futex_wait` again. When $T_3$ eventually unlocks, it will see the `2` and issue another wake-up! No thread is permanently lost.

---

### 16.4 Failure Analysis: The Lost Wake-Up Timeline
What would happen if the kernel did **not** perform the atomic value comparison inside `futex_wait`?

| Step | Thread A (Releaser) | Thread B (Contending Waiter) | Lock Word | Kernel Wait Queue |
|---|---|---|---|---|
| 1 | Holding lock in CS | Misses CAS. Sees word is 1. | `1` | Empty |
| 2 | Holding lock in CS | `xchg(word, 2)` sets word = 2 | `2` | Empty |
| 3 | Holding lock in CS | Preempted just before entering kernel! | `2` | Empty |
| 4 | Finishes CS. Calls `unlock()` | *Preempted / descheduled* | `2` | Empty |
| 5 | `fetch_sub` returns 2. Stores 0. | *Preempted / descheduled* | `0` | Empty |
| 6 | Calls `futex_wake(&l->word, 1)` | *Preempted / descheduled* | `0` | Empty (Nobody to wake!) |
| 7 | Proceeds with other application work | *Preempted / descheduled* | `0` | Empty |
| 8 | *Working elsewhere* | Thread B wakes up and invokes `futex_wait()` | `0` | **Thread B Enqueued!** |
| 9 | *Working elsewhere* | **Thread B SLEEPS INDEFINITELY!** | `0` | **Thread B Asleep** |

**Catastrophic Deadlock:** The lock is completely free (`word == 0`), yet Thread B will sleep forever because the wake-up occurred before it enqueued.
**The Futex Fix:** At Step 8, the real Linux kernel inspects `*addr`. It finds `0 != 2`, immediately aborts the sleep, and returns `EAGAIN`. Thread B retries and acquires the free lock!

---

### 16.5 Test-and-Test-and-Set Spinlock (`src/lock_spin.c`)

#### Purpose
`src/lock_spin.c` (`src/lock_spin.c:1-60`) implements a user-space only Test-and-Test-and-Set (TTAS) spinlock with bounded exponential backoff. Waiters never enter the operating system kernel.

```c
// From src/lock_spin.c:27-49
static void spin_acquire(void *p)
{
    struct spin_lock *l = p;

    if (likely(atomic_exchange_explicit(&l->word, 1, memory_order_acquire) == 0))
        return;
    lk_stats.slow++;

    uint64_t t0 = tsc_now();
    unsigned backoff = 1;
    for (;;) {
        while (atomic_load_explicit(&l->word, memory_order_relaxed) != 0) {
            for (unsigned i = 0; i < backoff; i++)
                cpu_relax();
            if (backoff < SPIN_BACKOFF_MAX)
                backoff <<= 1;
        }
        if (atomic_exchange_explicit(&l->word, 1, memory_order_acquire) == 0)
            break;
    }
    lk_stats.spin_acq++;
    lk_stats.spin_tsc += tsc_now() - t0;
}
```

#### Detailed Code Walkthrough
- **Why Test-and-Test-and-Set (TTAS)?**
  - A naive spinlock repeatedly executes `atomic_exchange` (`TAS`). Every atomic write issues an RFO bus broadcast, invalidating cache lines across all cores.
  - TTAS spins on a **relaxed atomic load** (`src/lock_spin.c:38`). The cache line remains in the **Shared (S)** state in local L1/L2 caches. Cores spin locally without generating interconnect traffic until the holder writes 0.
- **Bounded Exponential Backoff (`src/lock_spin.c:36, 41-42`):**
  - Begins with `backoff = 1`. If the lock is held, it doubles `backoff` up to `SPIN_BACKOFF_MAX = 16`.
  - **[WHY IT WAS DONE]**: In `PROGRESS.md:99` (Deviation D7), backoff was capped at 16 pauses (~230 ns). An unbounded backoff causes waiters to sleep through short critical sections, ruining throughput.
- **Release (`src/lock_spin.c:51-54`):**
  - Executes a single release store: `atomic_store_explicit(&l->word, 0, memory_order_release)`.

---

### 16.6 Glibc Mutex Baselines (`src/lock_pthread.c`)

#### Purpose
`src/lock_pthread.c` (`src/lock_pthread.c:1-46`) wraps the GNU C Library (glibc) `pthread_mutex_t` primitives to serve as external comparative baselines:
1. `pthread`: Standard glibc default mutex (spins a few times on an internal lock before calling `FUTEX_WAIT`).
2. `pthread-adaptive`: Glibc's adaptive mutex initialized via:
   ```c
   // From src/lock_pthread.c:24-30
   pthread_mutexattr_t a;
   pthread_mutexattr_init(&a);
   pthread_mutexattr_settype(&a, PTHREAD_MUTEX_ADAPTIVE_NP);
   pthread_mutex_init(&((struct pt_lock *)p)->m, &a);
   pthread_mutexattr_destroy(&a);
   ```
   Under `PTHREAD_MUTEX_ADAPTIVE_NP`, glibc spins for a fixed iteration count (governed by the internal tunable `glibc.pthread.mutex_spin_count`, typically 100 iterations) before blocking.

---

### Questions an Examiner Might Ask (Lock Implementations)

**Q1: In `flock_unlock()`, why does the thread execute `atomic_store_explicit(&l->word, 0)` before calling `futex_wake()`?**  
*Answer grounded in code:* In `src/lock_futex.c:90-92`, the releaser must make the lock available (`word = 0`) *before* issuing the kernel wake-up. If it called `futex_wake()` while `word` was still 1 or 2, a woken thread would immediately re-test the word, find it occupied, and fail to acquire.

**Q2: What prevents a thread from spinning forever in `lock_spin.c` if the lock holder is preempted?**  
*Answer grounded in code:* Nothing! `lock_spin.c` contains no escape mechanism or kernel fallback. If the thread holding the lock is preempted by the OS or throttled by a cgroup, spinning threads burn 100% of their CPU cycles until the scheduler context-switches them out. This illustrates the acute danger of pure spinlocks under preemption.

**Q3: Why does `flock_lock` use a weak compare-exchange in its spinloop (`atomic_compare_exchange_weak_explicit`)?**  
*Answer grounded in code:* In `src/lock_futex.c:63`, the lock is in a loop. `atomic_compare_exchange_weak` is permitted to fail spuriously on architectures like ARM (LL/SC) but generates faster machine code on x86 because it does not require additional register preservation loops. If it fails, the loop simply repeats.
