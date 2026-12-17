"""Experiment matrix, as pre-registered in RESEARCH_PHASE.md section 5.7
(Phase 3 additions: section 5.8).

Each experiment is a function returning a list of run specs:
    {"id": unique run id, "tool": "bench" | "wakebench", "args": [...], "meta": {...}}
The runner (run_experiments.py) shuffles, executes and records them.
Changing anything here after tag prereg-v1 is a deviation and must be logged.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUDGETS_FILE = ROOT / "config" / "budgets.json"
POLICY_FILE = ROOT / "config" / "policy.json"

THINK_NS = 1000
WARMUP_MS = 200
WINDOW_MS = 10
TRANSITION_MS = 100
PHASE_MS = 1500


def static_family():
    """park, stp:b1..b4, spin; budgets come from config/budgets.json (E1 + rule)."""
    if not BUDGETS_FILE.exists():
        raise SystemExit("config/budgets.json missing: run E1 and scripts/choose_budgets.py first")
    budgets = json.loads(BUDGETS_FILE.read_text())["budgets_ns"]
    return ["park", *[f"stp:{b}" for b in budgets], "spin"]


def all_locks():
    return static_family() + ["pthread", "pthread-adaptive"]


# ---- E1: wake-up latency ------------------------------------------------

E1_SLEEPER = 2
E1_PLACEMENTS = {"smt-sibling": 3, "other-core": 4, "same-cpu": 2}
E1_IDLE_US = [20, 100, 1000, 10000]
E1_RUNS = 3


def e1_samples(idle_us):
    return 7000 if idle_us >= 10000 else 33400


def e1():
    runs = []
    conds = [(p, w, idle, False) for p, w in E1_PLACEMENTS.items() for idle in E1_IDLE_US]
    conds += [("smt-sibling", 3, 1000, True), ("other-core", 4, 1000, True)]
    for place, waker, idle, load in conds:
        for rep in range(E1_RUNS):
            cid = f"{place}_idle{idle}us{'_load' if load else ''}"
            args = ["--sleeper", E1_SLEEPER, "--waker", waker, "--idle-us", idle,
                    "--samples", e1_samples(idle), "--label", cid]
            if load:
                args.append("--load")
            runs.append({"id": f"{cid}_r{rep}", "tool": "wakebench", "args": args,
                         "meta": {"condition": cid, "placement": place, "idle_us": idle,
                                  "load": load, "rep": rep,
                                  "confirmatory": not load}})
    return runs


# ---- E2: steady sweep ---------------------------------------------------

E2_HOLDS = [100, 1000, 10000, 50000]
E2_THREADS = [4, 8, 16, 32]
E2_RUNS = 5
E2_MS = 2000


def steady_run(exp, lock, hold, threads, rep, ms, pin="cores"):
    rid = f"{exp}_{lock.replace(':', '-')}_h{hold}_t{threads}_{pin}_r{rep}"
    return {"id": rid, "tool": "bench",
            "args": ["--lock", lock, "--threads", threads, "--hold-ns", hold,
                     "--think-ns", THINK_NS, "--duration-ms", ms, "--warmup-ms", WARMUP_MS,
                     "--window-ms", WINDOW_MS, "--pin", pin, "--seed", rep + 1],
            "meta": {"lock": lock, "hold_ns": hold, "threads": threads, "pin": pin, "rep": rep}}


def e2():
    return [steady_run("e2", l, h, t, r, E2_MS)
            for l in all_locks() for h in E2_HOLDS for t in E2_THREADS for r in range(E2_RUNS)]


# ---- E3: unpinned subset ------------------------------------------------

def e3():
    return [steady_run("e3", l, h, t, r, E2_MS, pin="none")
            for l in all_locks() for h in (1000, 10000) for t in (8, 32) for r in range(3)]


# ---- E4: phase-changing (S1 hold shift, S2 thread shift) ----------------

def schedule(spans, threads):
    """spans: list of (hold_ns, active). Each span becomes a 100 ms transition
    phase (except the first) plus the remainder of PHASE_MS. Returns --phase
    arguments and the logical-phase map (harness phase -> logical index or
    None for transitions)."""
    args, logical = [], []
    for i, (hold, active) in enumerate(spans):
        if i == 0:
            args += ["--phase", f"{hold}:{THINK_NS}:{active}:{PHASE_MS}"]
            logical.append(0)
        else:
            args += ["--phase", f"{hold}:{THINK_NS}:{active}:{TRANSITION_MS}"]
            logical.append(None)
            args += ["--phase", f"{hold}:{THINK_NS}:{active}:{PHASE_MS - TRANSITION_MS}"]
            logical.append(i)
    return args, logical


def s1(threads):
    return schedule([(100, threads), (20000, threads), (100, threads)], threads)


def s2(threads):
    return schedule([(1000, threads // 4), (1000, threads), (1000, threads // 4)], threads)


E4_THREADS = [8, 16]
E4_RUNS = 10


def phase_run(exp, sched_name, lock, threads, rep):
    args, logical = (s1 if sched_name == "S1" else s2)(threads)
    rid = f"{exp}_{sched_name}_{lock.replace(':', '-')}_t{threads}_r{rep}"
    return {"id": rid, "tool": "bench",
            "args": ["--lock", lock, "--threads", threads, "--warmup-ms", WARMUP_MS,
                     "--window-ms", WINDOW_MS, "--pin", "cores", "--seed", rep + 1, *args],
            "meta": {"lock": lock, "schedule": sched_name, "threads": threads, "rep": rep,
                     "logical_phases": logical}}


def e4():
    return [phase_run("e4", s, l, t, r)
            for s in ("S1", "S2") for l in all_locks() for t in E4_THREADS for r in range(E4_RUNS)]


# ---- E5: randomized ------------------------------------------------------

def random_run(exp, lock, threads, rep):
    rid = f"{exp}_R1_{lock.replace(':', '-')}_t{threads}_r{rep}"
    return {"id": rid, "tool": "bench",
            "args": ["--lock", lock, "--threads", threads, "--hold-ns", 200,
                     "--hold-long-ns", 20000, "--hold-long-p", 0.1,
                     "--think-ns", 2000, "--think-exp", "--duration-ms", 3000,
                     "--warmup-ms", WARMUP_MS, "--window-ms", WINDOW_MS, "--pin", "cores",
                     "--seed", rep + 1],
            "meta": {"lock": lock, "schedule": "R1", "threads": threads, "rep": rep}}


def e5():
    return [random_run("e5", l, t, r) for l in all_locks() for t in (8, 16) for r in range(10)]


# ---- Phase 3: adaptive locks (RESEARCH_PHASE.md 5.8) ------------------------

def policy_common():
    """Parameters shared by every adaptive lock, derived from E1 and the static
    budgets: prior wake latency = E1 reference median m; arms = {0, b1..b4,
    32 m rounded to 50 ns}."""
    b = json.loads(BUDGETS_FILE.read_text())
    m = b["reference_median_ns"]
    arms = [0, *b["budgets_ns"], int(round(32 * m / 50.0)) * 50]
    return {"w0_ns": m, "arms_ns": arms, "window": 1024, "alpha": 0.0625, "wcap_ns": 1e6}


def policy_spec(kind, beta, base=None, ta=None):
    c = policy_common()
    parts = []
    if kind == "ta":
        parts.append(f"base={base}")
    parts += [f"beta={beta:g}", f"w0={c['w0_ns']:g}", "arms=" + "/".join(f"{a:g}" for a in c["arms_ns"]),
              f"window={c['window']:g}", f"alpha={c['alpha']:g}", f"wcap={c['wcap_ns']:g}"]
    if kind == "ta":
        parts += [f"poll={ta['poll_us']:g}", f"theta={ta['theta']:g}",
                  f"hmin={ta['hold_min']}", f"hmax={ta['hold_max']}"]
    return f"{kind}:" + ",".join(parts)


# Throttle-aware detector parameters, fixed by design before any throttled
# data (not tuned): 1 ms polls, "imminent" at 90% of the quota, park-mode
# hold-off from 1 to 64 quota periods.
TA_PARAMS = {"poll_us": 1000, "theta": 0.9, "hold_min": 1, "hold_max": 64}


def tuned_locks():
    """(label, spec) of the frozen adaptive locks from config/policy.json."""
    if not POLICY_FILE.exists():
        raise SystemExit("config/policy.json missing: run t3 and scripts/choose_policy.py first")
    pol = json.loads(POLICY_FILE.read_text())
    ta = pol["ta"]
    return {"ada": policy_spec("ada", pol["ada"]["beta"]),
            "hedge": policy_spec("hedge", pol["hedge"]["beta"]),
            "exp3": policy_spec("exp3", pol["exp3"]["beta"]),
            "ta": policy_spec("ta", ta["beta"], base=ta["base"], ta=ta)}


def lock_entries(names):
    """[(label, spec)] for static/baseline names and tuned adaptive labels."""
    tuned = None
    out = []
    for n in names:
        if n in ("ada", "hedge", "exp3", "ta"):
            tuned = tuned or tuned_locks()
            out.append((n, tuned[n]))
        else:
            out.append((n, n))
    return out


def with_spec(run, label, spec):
    """Replace --lock in a run built for `label` by the full spec."""
    args = run["args"]
    args[args.index("--lock") + 1] = spec
    run["meta"]["lock"] = label
    run["meta"]["spec"] = spec
    return run


# ---- T3: tuning session (steady, T = 4 only) ------------------------------

T3_BETAS = [1, 2, 4, 8, 16]
T3_RUNS = 5


def t3_candidates():
    out = []
    for kind in ("ada", "hedge"):
        for b in T3_BETAS:
            out.append((f"{kind}-b{b}", policy_spec(kind, b)))
    return out


def t3():
    locks = [(l, l) for l in static_family()] + t3_candidates()
    runs = []
    for label, spec in locks:
        for h in E2_HOLDS:
            for r in range(T3_RUNS):
                runs.append(with_spec(steady_run("t3", label, h, 4, r, E2_MS), label, spec))
    return runs


# ---- E6: H3 session (S1, S2, R1 at T in {8, 16}) ---------------------------

E6_RUNS = 10


def e6_locks():
    names = static_family() + ["pthread", "pthread-adaptive", "ada", "hedge", "exp3", "ta"]
    return lock_entries(names)


def e6():
    runs = []
    for label, spec in e6_locks():
        for t in E4_THREADS:
            for r in range(E6_RUNS):
                for sched in ("S1", "S2"):
                    runs.append(with_spec(phase_run("e6", sched, label, t, r), label, spec))
                runs.append(with_spec(random_run("e6", label, t, r), label, spec))
    return runs


# ---- E7: throttled (H4) ------------------------------------------------------

E7_HOLDS = [1000, 10000]
E7_QUOTAS = [200, 400]          # CPUQuota percent, period 100 ms
E7_THREADS = 16
E7_RUNS = 10
E7_REF_RUNS = 5                 # exploratory unthrottled reference (no quota)


def e7_locks():
    return lock_entries(static_family() + ["pthread", "pthread-adaptive", "ada", "hedge", "ta"])


def scope_wrap(quota):
    w = ["systemd-run", "--user", "--scope", "--quiet", "--collect"]
    if quota is not None:
        w += ["-p", f"CPUQuota={quota}%", "-p", "CPUQuotaPeriodSec=100ms"]
    return w + ["--"]


def e7():
    runs = []
    for label, spec in e7_locks():
        for h in E7_HOLDS:
            for quota, nruns in [(q, E7_RUNS) for q in E7_QUOTAS] + [(None, E7_REF_RUNS)]:
                for r in range(nruns):
                    run = with_spec(steady_run("e7", label, h, E7_THREADS, r, E2_MS), label, spec)
                    qtag = f"q{quota}" if quota else "qnone"
                    run["id"] = run["id"].replace("e7_", f"e7_{qtag}_", 1)
                    run["wrap"] = scope_wrap(quota)
                    run["meta"].update({"quota_pct": quota, "period_ms": 100,
                                        "confirmatory": quota is not None})
                    runs.append(run)
    return runs


# ---- E8: adaptive locks on the steady grid (exploratory) ---------------------

E8_RUNS = 3


def e8():
    runs = []
    for label, spec in lock_entries(["ada", "hedge", "exp3", "ta", "park", "spin"]):
        for h in E2_HOLDS:
            for t in E2_THREADS:
                for r in range(E8_RUNS):
                    runs.append(with_spec(steady_run("e8", label, h, t, r, E2_MS), label, spec))
    return runs


# ---- E9: real application (SQLite via the LD_PRELOAD shim; exploratory) -----

E9_THREADS = [4, 8, 16, 32]
E9_RUNS = 5
# Relative to the runner's cwd (the repository root): LD_PRELOAD splits its
# list on spaces, and the absolute path of this checkout contains one.
SHIM = "./build/libflshim.so"


def e9():
    runs = []
    locks = [("native", None)] + lock_entries(static_family() + ["ada", "hedge", "exp3", "ta"])
    for label, spec in locks:
        for t in E9_THREADS:
            for r in range(E9_RUNS):
                rid = f"e9_{label.replace(':', '-')}_t{t}_r{r}"
                run = {"id": rid, "tool": "sqlbench",
                       "args": ["--threads", t, "--rows", 10000, "--write-pct", 10, "--duration-ms", 2000,
                                "--warmup-ms", WARMUP_MS, "--window-ms", WINDOW_MS, "--pin", "cores",
                                "--seed", r + 1],
                       "meta": {"lock": label, "spec": spec or "native", "threads": t, "rep": r,
                                "app": "sqlite"}}
                if spec:
                    run["wrap"] = ["env", f"LD_PRELOAD={SHIM}", f"FL_SHIM_LOCK={spec}"]
                runs.append(run)
    return runs


# ---- E10: wake-up latency under CPU quota (RQ1 throttling condition; exploratory) ----

E10_QUOTAS = [None, 100, 50]     # CPUQuota percent, period 100 ms
E10_RUNS = 3


def e10():
    runs = []
    for quota in E10_QUOTAS:
        for load in (False, True):
            for rep in range(E10_RUNS):
                cid = f"other-core_idle1000us{'_load' if load else ''}_q{quota or 'none'}"
                args = ["--sleeper", E1_SLEEPER, "--waker", E1_PLACEMENTS["other-core"], "--idle-us", 1000,
                        "--samples", 10000, "--label", cid]
                if load:
                    args.append("--load")
                runs.append({"id": f"{cid}_r{rep}", "tool": "wakebench", "args": args, "wrap": scope_wrap(quota),
                             "meta": {"condition": cid, "placement": "other-core", "idle_us": 1000, "load": load,
                                      "quota_pct": quota, "period_ms": 100, "rep": rep}})
    return runs


# ---- Revision 1 (prereg-v2, RESEARCH_PHASE.md section 5.11): E11-E17 ----------
# Written after tag prereg-v2 and before any E11-E17 data. Run totals are fixed
# by 5.11 C: E11 = 210, E12 = 540, E13 = 340, E14 = 250 (E15 = 36, E16 = 4,
# E17 = 40). Locks are interleaved within each experiment by the runner's
# seeded shuffle.

OCAP_NS = 2350      # = b1 = 1/2 x the E1 reference median, rounded to 50 ns; not tuned
R1_RUNS_PHASE = 10  # S1/S2/R1 cells (as E4/E6)
R1_RUNS_STEADY = 5  # steady cells and SQLite cells


def r1_specs():
    """label -> lock spec for the revision-1 locks (5.11 B)."""
    frozen = tuned_locks()
    ada = policy_spec("ada", 8)
    ta = policy_spec("ta", 8, base="ada", ta=TA_PARAMS)
    assert ada == frozen["ada"] and ta == frozen["ta"], "frozen specs differ from config/policy.json"
    return {"ada": ada,
            "ada-b1": policy_spec("ada", 1),
            "ada-bo": ada + ",bo=1",
            "ada-ocap": ada + f",ocap={OCAP_NS}",
            "ada-ocap-bo": ada + f",ocap={OCAP_NS},bo=1",
            "ta": ta,
            "ta2": ta + ",tdet=2"}


def r1_entries(names):
    """[(label, spec)]: revision-1 labels via r1_specs(), anything else as in lock_entries."""
    table = r1_specs()
    return [(n, table[n]) if n in table else (n, n) for n in names]


def r1_phase_cells(exp, label, spec):
    """The six E6 workloads (S1, S2, R1 x T in {8, 16}), 10 runs each: 60 runs."""
    runs = []
    for t in E4_THREADS:
        for r in range(R1_RUNS_PHASE):
            for sched in ("S1", "S2"):
                runs.append(with_spec(phase_run(exp, sched, label, t, r), label, spec))
            runs.append(with_spec(random_run(exp, label, t, r), label, spec))
    return runs


def r1_throttled_run(exp, label, spec, hold, quota, rep):
    """One E7-style run (T = 16, period 100 ms, one scope per run)."""
    run = with_spec(steady_run(exp, label, hold, E7_THREADS, rep, E2_MS), label, spec)
    qtag = f"q{quota}" if quota else "qnone"
    run["id"] = run["id"].replace(f"{exp}_", f"{exp}_{qtag}_", 1)
    run["wrap"] = scope_wrap(quota)
    run["meta"].update({"quota_pct": quota, "period_ms": 100, "confirmatory": quota is not None})
    return run


def r1_sql_run(exp, label, spec, threads, rep):
    """One SQLite run through the shim (E9 pattern)."""
    run = {"id": f"{exp}_sql_{label.replace(':', '-')}_t{threads}_r{rep}", "tool": "sqlbench",
           "args": ["--threads", threads, "--rows", 10000, "--write-pct", 10, "--duration-ms", 2000,
                    "--warmup-ms", WARMUP_MS, "--window-ms", WINDOW_MS, "--pin", "cores",
                    "--seed", rep + 1],
           "meta": {"lock": label, "spec": spec, "threads": threads, "rep": rep, "app": "sqlite"}}
    run["wrap"] = ["env", f"LD_PRELOAD={SHIM}", f"FL_SHIM_LOCK={spec}"]
    return run


def e11():
    """Spin-loop confound (H5): S1 at T = 8, 16 (10 runs); steady hold 100 ns, 1 us at T = 16 (5 runs)."""
    runs = []
    names = ["spin", "stp:9450", "stp:37850", "stpb:9450", "stpb:37850", "ada", "ada-bo"]
    for label, spec in r1_entries(names):
        for t in E4_THREADS:
            for r in range(R1_RUNS_PHASE):
                runs.append(with_spec(phase_run("e11", "S1", label, t, r), label, spec))
        for h in (100, 1000):
            for r in range(R1_RUNS_STEADY):
                runs.append(with_spec(steady_run("e11", label, h, 16, r, E2_MS), label, spec))
    return runs


def e12():
    """Policy A ablation (H6): six E6 workloads, steady T = 32 at four holds, SQLite at T = 16, 32."""
    runs = []
    names = ["ada-b1", "ada", "ada-ocap", "ada-ocap-bo", "stp:37850", "stp:2350"]
    for label, spec in r1_entries(names):
        runs += r1_phase_cells("e12", label, spec)
        for h in E2_HOLDS:
            for r in range(R1_RUNS_STEADY):
                runs.append(with_spec(steady_run("e12", label, h, 32, r, E2_MS), label, spec))
        for t in (16, 32):
            for r in range(R1_RUNS_STEADY):
                runs.append(r1_sql_run("e12", label, spec, t, r))
    return runs


def e13():
    """Fair baseline (H7): six E6 workloads; E7 hold 10 us at quota none (5), 400 (10), 200 (10)."""
    runs = []
    for label, spec in r1_entries(["ticket:0", "ticket:4750", "park", "stp:37850"]):
        runs += r1_phase_cells("e13", label, spec)
        for quota, n in ((None, E7_REF_RUNS), (400, E7_RUNS), (200, E7_RUNS)):
            for r in range(n):
                runs.append(r1_throttled_run("e13", label, spec, 10000, quota, r))
    return runs


def e14():
    """Throttle detector v2 (H8): the full E7 matrix for ta2, ta, park, stp:37850, spin."""
    runs = []
    for label, spec in r1_entries(["ta2", "ta", "park", "stp:37850", "spin"]):
        for h in E7_HOLDS:
            for quota, n in [(q, E7_RUNS) for q in E7_QUOTAS] + [(None, E7_REF_RUNS)]:
                for r in range(n):
                    runs.append(r1_throttled_run("e14", label, spec, h, quota, r))
    return runs


def e15():
    """Idle-state sensitivity (exploratory): the 12 unloaded E1 conditions, 3 runs. Needs cpuidle
    states disabled (root); run only through scripts/revision1_root.sh."""
    runs = [r for r in e1() if not r["meta"]["load"]]
    for r in runs:
        r["id"] = "e15_" + r["id"]
        r["meta"]["confirmatory"] = False
    return runs


def e16_commands():
    """[(label, spec, bench args)] for the barging trace: one S1 T = 8 run each, seed 1.
    Executed under `perf sched record` by scripts/revision1_root.sh (root)."""
    out = []
    for label, spec in r1_entries(["park", "stp:37850", "ada", "ticket:4750"]):
        run = with_spec(phase_run("e16", "S1", label, 8, 0), label, spec)
        out.append((label, spec, run["args"]))
    return out


def e17():
    """Turbo-off robustness (exploratory, optional): E6 S1 T = 16 and R1 T = 16, 5 runs each.
    Registered only with FL_E17=1; requires cpufreq/boost = 0 (set by the user, root)."""
    runs = []
    for label, spec in r1_entries(["ada", "stp:37850", "spin", "stpb:37850"]):
        for r in range(R1_RUNS_STEADY):
            runs.append(with_spec(phase_run("e17", "S1", label, 16, r), label, spec))
            runs.append(with_spec(random_run("e17", label, 16, r), label, spec))
    return runs


def estimate_s(run):
    """Estimated wall time of one run in seconds (warm-up + measured span + 0.35 s overhead; the
    overhead is calibrated on the E6/E7/E9 sessions, which averaged 4.5 / 2.5 / 2.5 s per run)."""
    a = [str(x) for x in run["args"]]
    if run["tool"] == "wakebench":   # samples x (idle time + wake round trip)
        return float(a[a.index("--samples") + 1]) * (float(a[a.index("--idle-us") + 1]) + 10) / 1e6 + 1.0
    ms = 0.0
    if "--duration-ms" in a:
        ms += float(a[a.index("--duration-ms") + 1])
    ms += sum(float(a[i + 1].split(":")[3]) for i, x in enumerate(a) if x == "--phase")
    if "--warmup-ms" in a:
        ms += float(a[a.index("--warmup-ms") + 1])
    return ms / 1000.0 + 0.35


EXPERIMENTS = {"e1": e1, "e2": e2, "e3": e3, "e4": e4, "e5": e5,
               "t3": t3, "e6": e6, "e7": e7, "e8": e8, "e9": e9, "e10": e10,
               "e11": e11, "e12": e12, "e13": e13, "e14": e14, "e15": e15}
import os  # noqa: E402
if os.environ.get("FL_E17") == "1":
    EXPERIMENTS["e17"] = e17

REVISION_EXPECTED = {"e11": 210, "e12": 540, "e13": 340, "e14": 250, "e15": 36, "e17": 40}


def _main(argv):
    """python3 scripts/experiments.py [counts]   run counts and estimated durations of E11-E17
       python3 scripts/experiments.py e16-args   one line per E16 run: label<TAB>quoted bench args"""
    import shlex
    if argv and argv[0] == "e16-args":
        for label, spec, args in e16_commands():
            print(label.replace(":", "-") + "\t" + " ".join(shlex.quote(str(x)) for x in args))
        return 0
    bad = 0
    total_s = total_n = 0
    print(f"{'exp':5} {'runs':>5} {'expected':>8} {'est. min':>8}  tools")
    for name, fn in [("e11", e11), ("e12", e12), ("e13", e13), ("e14", e14),
                     ("e15", e15), ("e17", e17)]:
        runs = fn()
        ids = [r["id"] for r in runs]
        assert len(ids) == len(set(ids)), f"{name}: duplicate run ids"
        sec = sum(estimate_s(r) for r in runs)
        tools = {}
        for r in runs:
            tools[r["tool"]] = tools.get(r["tool"], 0) + 1
        exp_n = REVISION_EXPECTED[name]
        flag = "" if len(runs) == exp_n else "  MISMATCH"
        bad += len(runs) != exp_n
        if name in ("e11", "e12", "e13", "e14"):
            total_s += sec
            total_n += len(runs)
        print(f"{name:5} {len(runs):5d} {exp_n:8d} {sec / 60:8.1f}  {tools}{flag}")
    print(f"e11-e14 total: {total_n} runs, estimated {total_s / 3600:.2f} h "
          f"(E15 needs root, E16 = 4 traced runs, E17 optional)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(_main(sys.argv[1:]))

