## Chapter 17: Adaptive Locks & Online Policies

---

### 17.1 Mathematical Foundation and the Cost Model (`src/policy.h`)

#### The Shared Ski-Rental Cost Formulation
In classical competitive analysis, a waiter that finds a lock occupied at time $t_0$ and would acquire it by spinning after wait duration $w$ pays a cost governed by its chosen spin budget $b$:
$$\text{Cost}(b) = \begin{cases} w, & \text{if } w \le b \quad \text{(Acquired by spinning)} \\ b + C, & \text{if } w > b \quad \text{(Spun for } b \text{, then paid the penalty of blocking } C \text{)} \end{cases}$$

In `futex-lab`, the blocking penalty $C$ is formulated dynamically in `src/policy.h:10-21`:
$$C = \beta \cdot \widehat{W}$$
- $\widehat{W}$ is the thread's running estimate of the true **futex wake-up latency**, measured directly inside the lock during real execution.
- $\beta$ is a tuned scaling factor. While classic textbook ski-rental assumes $\beta = 1.0$ (spinning for exactly the duration of a block), in real operating systems, parking incurs additional implicit costs: the releaser's system call overhead (`FUTEX_WAKE`), CPU scheduler runqueue delays, lost turn in the lock queue, and cache line invalidation. A scaling factor $\beta > 1$ accounts for these system realities.

```
+---------------------------------------------------------------------------------------------------+
|                                 ONLINE ADAPTIVE LOCK ARCHITECTURE                                 |
|                                                                                                   |
|             Thread A (Releaser)                             Thread B (Woken Waiter)               |
|                                                                                                   |
|     1. Releases Lock Word (word = 0)                                                              |
|     2. Samples TSC: rel_tsc = tsc_now()                                                           |
|     3. Invokes sys_futex(FUTEX_WAKE) -------- IPI ---------> 4. Wakes up in user space            |
|                                                              5. Reads now = tsc_now()             |
|                                                              6. wake_sample = now - rel_tsc       |
|                                                              7. Updates EWMA:                     |
|                                                                 W_hat += alpha*(wake - W_hat)     |
|                                                              8. Sets Blocking Cost:               |
|                                                                 C = beta * W_hat                  |
|                                                                                                   |
|                               +------------------------------+                                    |
|                               |     ONLINE POLICY ENGINE     |                                    |
|                               +--------------+---------------+                                    |
|                                              |                                                    |
|                      +-----------------------+-----------------------+                            |
|                      |                                               |                            |
|                      v                                               v                            |
|             [ POLICY A: ada ]                               [ POLICY B: hedge ]                   |
|           (Estimate-and-Set)                             (Multi-Armed Bandit)                     |
|         budget = clamp(C, 0, max)                       P(arm_k) ~ exp(-eta * Loss_k)             |
|                                                         Counterfactual Update on ALL arms!        |
+---------------------------------------------------------------------------------------------------+
```

---

### 17.2 Policy Algorithms (`src/policy.c`)

#### 1. Policy A: Estimate-and-Set (`ada`)
Policy A (`src/policy.c:172-174`) dynamically assigns the spin budget directly to the estimated blocking cost:
$$b = \text{clamp}(\beta \cdot \widehat{W}, 0, b_{\max})$$
where $b_{\max}$ is the largest arm ($151.3 \ \mu\text{s}$). If the estimated wake-up cost is $5 \ \mu\text{s}$ and $\beta = 8$, the thread spins for up to $40 \ \mu\text{s}$ before parking.

#### 2. Policy B: Discounted Hedge with Censored Feedback (`hedge`)
Policy B treats the choice of spin budget as an online learning problem over $K = 6$ discrete candidate budgets (**arms**):
$$\mathcal{A} = \{0, \ 2350, \ 4750, \ 9450, \ 37850, \ 151300\} \text{ nanoseconds}$$
*(Arms are derived from Experiment E1: $\{0, \frac{1}{2}m, m, 2m, 8m, 32m\}$ where $m = 4728.9\text{ ns}$ is the reference wake-up median; see `config/budgets.json`)*.

##### The Hedge Update Rule
The policy maintains a cumulative estimated loss $L[i]$ for each arm $i \in \{0, \dots, K-1\}$. To handle non-stationary workloads where contention shifts over time, losses are discounted over an effective horizon $N = 1024$ acquisitions (`src/policy.h:50`):
$$\gamma = 1 - \frac{1}{N} = 1 - \frac{1}{1024} \approx 0.999023$$
$$\eta = \sqrt{\frac{8 \ln K}{N}} = \sqrt{\frac{8 \ln 6}{1024}} \approx 0.11825$$

##### Counterfactual Censored Feedback Engine
Unlike a classic bandit that only learns from the arm it pulled, a spin-then-park lock reconstructs the **counterfactual cost of all 6 arms** on every single acquisition (`src/policy.c:178-190`):

```c
// From src/policy.c:178-190
double c[POL_MAX_ARMS], cmin = INFINITY;
const double real = o->spun ? o->w_ns : o->b_ns + C;
for (int i = 0; i < K; i++) {
    const double b = s->cfg.arms_ns[i];
    if (o->spun || b > o->b_ns)
        c[i] = o->w_ns <= b ? o->w_ns : b + C;
    else
        c[i] = b + C;   /* parked with budget >= b: this arm parks too */
    lk_stats.cost_arm[i] += c[i];
    if (c[i] < cmin)
        cmin = c[i];
}
```

- **Case 1: Acquired by Spinning (`o->spun == true`):** The thread spun and got the lock after exact time $w = \text{o->w\_ns}$.
  - Any arm with budget $b \ge w$ would have acquired by spinning, paying exactly $w$.
  - Any arm with budget $b < w$ would have timed out spinning for $b$, then parked, paying $b + C$.
  - *Feedback is 100% exact for all arms!*
- **Case 2: Acquired by Parking (`o->spun == false`):** The thread spun for its chosen budget $b_{\text{used}}$ and then parked.
  - Any shorter budget $b \le b_{\text{used}}$ would also have failed to acquire by spinning and parked, paying exactly $b + C$.
  - Any longer budget $b > b_{\text{used}}$ might have succeeded if $w \le b$. The wait time is estimated from the releaser's unlock timestamp: $w_{\text{est}} = \text{rel\_tsc} - t_0$. Because other threads may have barged in the meantime, $w_{\text{est}}$ is an upper bound on what a spinner would have seen (**censored feedback**).

##### Loss Normalization and Weight Recomputation
To prevent numeric underflow and ensure scale-invariance, costs are shifted by the round minimum $c_{\min}$ and divided by unit cost $C$ (`src/policy.c:194`):
$$L_t[i] = \gamma \cdot L_{t-1}[i] + \min\left(\frac{c[i] - c_{\min}}{C}, 1.0\right)$$
The probability distribution is updated using the standard softmax rule:
$$p_t(i) = \frac{e^{-\eta (L_t[i] - \min_j L_t[j])}}{\sum_{k=0}^{K-1} e^{-\eta (L_t[k] - \min_j L_t[j])}}$$
To minimize microbenchmarking overhead, probabilities are recomputed only once every 16 slow paths (`#define RECOMPUTE 16` in `src/policy.c:14, 202-203`).

---

#### 3. EXP3 Comparison Lock (`exp3`)
Policy `exp3` (`src/policy.c:195-199`) implements the textbook adversarial bandit algorithm (Auer et al., 2002; candidate source L10). It discards counterfactual feedback and updates *only* the chosen arm using importance weighting:
$$L_t[a_t] = \gamma \cdot L_{t-1}[a_t] + \frac{\min\left(\frac{\text{real}}{2C}, 1.0\right)}{p_t(a_t)}$$
This variant exists to isolate and quantify the empirical advantage of the counterfactual feedback engine.

---

### 17.3 The Adaptive Lock Implementation (`src/lock_adaptive.c`)

#### Purpose
`src/lock_adaptive.c` wraps the three-state futex state machine with the online policy engine.

```c
// From src/lock_adaptive.c:39-45
struct ada_lock {
    alignas(PAD_BYTES) _Atomic uint32_t word;
    alignas(PAD_BYTES) _Atomic uint64_t rel_tsc;      /* written by releasers that wake */
    alignas(CACHELINE) _Atomic uint64_t park_until;   /* ta: park mode until this TSC */
    alignas(PAD_BYTES) struct policy_cfg cfg;         /* read-only after init */
    struct ta_helper *ta;
};
```

#### Detailed Code Walkthrough
- **Fast Path (`src/lock_adaptive.c:55-58`):**
  - Identical to `lock_futex.c`: single CAS $0 \to 1$. Zero policy overhead when uncontended!
- **In-Lock Wake Latency Measurement (`src/lock_adaptive.c:103-134, 143-146`):**
  - When releasing a lock with parked waiters, the releaser stamps the TSC immediately before waking:
    ```c
    atomic_store_explicit(&l->word, 0, memory_order_release);
    atomic_store_explicit(&l->rel_tsc, tsc_now(), memory_order_relaxed);
    futex_wake(&l->word, 1);
    ```
  - When the sleeping thread wakes in `ada_lock`, it reads `now = tsc_now()` and checks `rs = atomic_load(&l->rel_tsc)`.
  - If valid ($t_{\text{park}} \le rs \le \text{now}$), the true wake-up latency is:
    $$\text{wake} = \text{now} - rs$$
  - It records this sample in `o->wake_ns` and updates the thread's running EWMA.
- **Updating the Policy Off the Critical Section (`src/lock_adaptive.c:148-153`):**
  ```c
  static void ada_unlock(void *p)
  {
      struct ada_lock *l = p;

      // 1. Release the lock and wake waiters FIRST
      if (atomic_fetch_sub_explicit(&l->word, 1, memory_order_release) != 1) {
          atomic_store_explicit(&l->word, 0, memory_order_release);
          atomic_store_explicit(&l->rel_tsc, tsc_now(), memory_order_relaxed);
          lk_stats.wakes++;
          futex_wake(&l->word, 1);
      }
      // 2. Policy update happens AFTER release!
      if (pst.pending) {
          pst.pending = false;
          pol_update(&pst, &pst.obs);
      }
  }
  ```
  - **[WHY IT WAS DONE]**: If policy math (EWMA, exponentiations, counterfactual array updates) ran inside the critical section, it would artificially lengthen the hold time and degrade application throughput. By placing `pol_update` *after* the lock word is released, the policy bookkeeping runs entirely in parallel with other threads' critical sections!

---

### 17.4 The Throttle-Aware Lock & Cgroup Monitor (`src/cgroup.c` & `src/lock_adaptive.c`)

#### Purpose
The throttle-aware variant (`ta`) prevents the catastrophic lock-holder preemption pathology described in Chapter 10. A dedicated background helper thread continuously monitors the container's cgroup CPU bandwidth status and forces the spin budget to zero whenever throttling is detected.

```
+---------------------------------------------------------------------------------------------------+
|                                 THROTTLE-AWARE (ta) MONITORING LOOP                               |
|                                                                                                   |
|    Dedicated Helper Thread (ta_main)                                                              |
|    - Polls /sys/fs/cgroup/.../cpu.stat every 1 ms using pread() at offset 0.                       |
|                                                                                                   |
|                                 +-----------------------+                                         |
|                                 | Read cgroup cpu.stat  |                                         |
|                                 +-----------+-----------+                                         |
|                                             |                                                     |
|                                             v                                                     |
|                           +-----------------------------------+                                   |
|                           |      EVALUATE TRIGGER CRITERIA    |                                   |
|                           +-----------------------------------+                                   |
|                                             |                                                     |
|                    +------------------------+------------------------+                            |
|                    |                                                 |                            |
|                    v                                                 v                            |
|        [ Criterion 1: Recent ]                           [ Criterion 2: Imminent ]                |
|         cur.nr_throttled >                                CPU usage rate over last 1 ms           |
|         prev.nr_throttled                                 >= 0.9 * (quota / period)               |
|                    |                                                 |                            |
|                    +------------------------+------------------------+                            |
|                                             |                                                     |
|                                      YES (Triggered!)                                             |
|                                             |                                                     |
|                                             v                                                     |
|                             +-------------------------------+                                     |
|                             |      ACTIVATE PARK MODE       |                                     |
|                             |  - Sets park_until = now +    |                                     |
|                             |    hold * period_tsc          |                                     |
|                             |  - Doubles hold if repeated   |                                     |
|                             |    (1 -> 2 -> 4 ... -> 64)    |                                     |
|                             +-------------------------------+                                     |
|                                             |                                                     |
|                                             v                                                     |
|                 Waiters checking park_until force spin budget to 0!                              |
|                 Threads immediately park in kernel, preserving quota for lock holder!             |
+---------------------------------------------------------------------------------------------------+
```

#### Detailed Code Walkthrough
- **Reading Cgroup v2 Files Without Reopening (`src/cgroup.c:49-73`):**
  - **[WHAT THE CODE DOES]**: `cg_open_stat()` opens `/sys/fs/cgroup/<path>/cpu.stat` once at initialization (`O_RDONLY | O_CLOEXEC`).
  - `cg_read_stat_fd()` calls `pread(fd, buf, sizeof buf - 1, 0)`.
  - **[WHY IT WAS DONE]**: In Linux sysfs/cgroupfs, executing `pread()` at offset 0 forces the kernel to regenerate the synthetic status string without closing and reopening the file descriptor, eliminating file table allocation churn.
- **The Throttle-Aware Background Thread (`ta_main` in `src/lock_adaptive.c:186-252`):**
  - Polls every 1 millisecond (`sleep_ns(cfg->poll_us * 1e3)`).
  - Evaluates two trigger conditions (`src/lock_adaptive.c:224-226`):
    1. **Recent Throttling:** `cur.nr_throttled > prev.nr_throttled`. (The kernel throttled the group during the last 1 ms).
    2. **Imminent Throttling:** The CPU consumption rate over the last interval exceeded 90% of the quota limit:
       $$\text{rate} \ge \theta \cdot \frac{\text{quota}}{\text{period}} \quad (\theta = 0.9)$$
  - **Park Mode & Exponential Backoff (`src/lock_adaptive.c:227-243`):**
    - When triggered, it calculates `until = now + hold * period_tsc` and writes `atomic_store(&l->park_until, until)`.
    - If a trigger occurs within one period after park mode ends (meaning a probe back into spinning immediately triggered throttling again), `hold` doubles ($1 \to 2 \to 4 \to \dots \to 64$ periods max).
- **Waiters Forcing Budget 0 (`src/lock_adaptive.c:67-71`):**
  - In `ada_lock`, contending threads read `l->park_until`:
    ```c
    if (s->cfg.ta && t0 < atomic_load_explicit(&l->park_until, memory_order_relaxed)) {
        budget = 0;
        arm = s->cfg.kind == POL_A ? -1 : 0;
        lk_stats.forced++;
    }
    ```
  - Contending threads immediately bypass user-space spinning and park in the kernel, preserving remaining quota so the lock holder can finish its critical section!

---

### Questions an Examiner Might Ask (Adaptive Locks)

**Q1: How can Policy B (Hedge) compute counterfactual costs for arms it did not choose without violating causality?**  
*Answer grounded in code:* In `src/policy.c:178-190`, when a thread acquires by spinning, its exact wait time $w$ is known. For any budget $b \ge w$, the thread would have succeeded by spinning (cost $w$). For any budget $b < w$, it would have spun for $b$ and parked (cost $b + C$). Because the lock interface tracks whether the acquisition was a spin or park, the mathematical cost function can be evaluated for all budgets simultaneously.

**Q2: Why does `ada_unlock()` perform the policy update after releasing the lock?**  
*Answer grounded in code:* In `src/lock_adaptive.c:142-153`, the lock word is cleared and `futex_wake()` is invoked *first*. Only after the lock is free does the thread check `pst.pending` and call `pol_update()`. This ensures that mathematical policy updates (EWMAs, softmax exponentiations) execute outside the mutual exclusion zone, adding zero overhead to the critical section.

**Q3: How does the throttle-aware lock avoid wasting CPU while monitoring cgroups?**  
*Answer grounded in code:* In `src/lock_adaptive.c:197-208`, if no CPU quota is configured (`cpu.max == "max"`), the helper thread enters a slow polling loop sleeping for 100 ms. If a quota is active, it uses `clock_nanosleep()` to sleep between 1 ms polls, and reads `cpu.stat` using `pread()` on an open file descriptor, consuming less than 0.1% of one core.
