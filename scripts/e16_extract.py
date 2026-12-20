#!/usr/bin/env python3
"""E16 (exploratory): extract the bench threads' scheduler events from the perf traces.

usage: scripts/e16_extract.py [LABEL ...]     (default: park stp-37850 ada ticket-4750)

Needs `perf` and results/e16/<label>.data (not in git: 1.5 GB; checksums in
results/e16/perf-data.sha256). For each trace it
  1. reads sched_switch and sched_waking with `perf script`,
  2. finds the worker threads (the 8 bench threads other than the process leader) and
     maps each to its harness index through its pinned CPU (`cpus` in <label>.json),
  3. aligns trace time with the harness: the process leader sleeps until the start of the
     measured window and then until its end (bench.c, sleep_until_tsc); its two timer
     wake-ups whose distance is closest to the nominal duration mark both ends (each late
     by at most the timer slack, 50 us by default),
  4. writes the worker events from 50 ms before to 50 ms after harness phase 2 (hold
     20 us, 1400 ms) to results/e16/<label>.sched.csv.gz, times in ns from the aligned
     measurement start, and the alignment to results/e16/<label>.sched.json.
scripts/analyze.py e16 reads only these outputs. Standard library only.
"""
import csv
import gzip
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "results" / "e16"
LABELS = ["park", "stp-37850", "ada", "ticket-4750"]
PHASE = 2
MARGIN_NS = 50_000_000

HEAD = re.compile(r"^\s*(\d+)\s+\[(\d+)\]\s+(\d+)\.(\d+):\s+sched:(sched_switch|sched_waking):\s(.*)$")
SWITCH = re.compile(r"prev_comm=(.*?) prev_pid=(\d+) .*?prev_state=(\S+) ==> next_comm=(.*?) next_pid=(\d+) ")
WAKING = re.compile(r"comm=(.*?) pid=(\d+) prio=")


def read_events(label):
    """[(t_ns, cpu, kind, a, b, state)]: kind 'sw' (a = prev, b = next) or 'wk' (a = waker,
    b = wakee). Only events that involve a `bench` thread."""
    cmd = ["perf", "script", "-i", str(OUT / f"{label}.data"), "--ns",
           "-F", "tid,cpu,time,event,trace"]
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    ev, bench = [], set()
    for line in p.stdout:
        m = HEAD.match(line)
        if not m:
            continue
        tid, cpu, sec, frac, kind, rest = m.groups()
        t = int(sec) * 1_000_000_000 + int(frac.ljust(9, "0")[:9])
        if kind == "sched_switch":
            s = SWITCH.search(rest)
            if not s or "bench" not in (s.group(1), s.group(4)):
                continue
            for comm, pid in ((s.group(1), s.group(2)), (s.group(4), s.group(5))):
                if comm == "bench":
                    bench.add(int(pid))
            ev.append((t, int(cpu), "sw", int(s.group(2)), int(s.group(5)), s.group(3)))
        else:
            w = WAKING.search(rest)
            if not w or w.group(1) != "bench":
                continue
            bench.add(int(w.group(2)))
            ev.append((t, int(cpu), "wk", int(tid), int(w.group(2)), ""))
    if p.wait() != 0:
        raise SystemExit(f"perf script failed for {label}")
    ev.sort()
    return ev, bench


def workers(ev, bench, cpus):
    """{tid: index} for the worker threads, via the CPU each one is switched in on."""
    seen = {}
    for t, cpu, kind, a, b, st in ev:
        if kind == "sw" and b in bench:
            seen.setdefault(b, {}).setdefault(cpu, 0)
            seen[b][cpu] += 1
    leader = min(bench)
    out = {}
    for tid, c in seen.items():
        if tid == leader:
            continue
        cpu = max(c, key=c.get)
        if cpu in cpus:
            out[tid] = cpus.index(cpu)
    if sorted(out.values()) != list(range(len(cpus))):
        raise SystemExit(f"could not map worker threads to cpus: {out}")
    return out


def align(ev, leader, total_ns):
    """(measurement start, measured length) in trace ns, from the leader's timer wake-ups."""
    wakes = [t for t, cpu, kind, a, b, st in ev if kind == "wk" and b == leader]
    best = None
    for i, t0 in enumerate(wakes):
        for t1 in wakes[i + 1:]:
            d = abs(t1 - t0 - total_ns)
            if best is None or d < best[0]:
                best = (d, t0, t1)
    if best is None:
        raise SystemExit("no leader wake-ups in the trace")
    return best[1], best[2] - best[1]


def extract(label):
    res = json.loads((OUT / f"{label}.json").read_text())
    dur = [round(p["duration_ms"] * 1e6) for p in res["phases"]]
    ev, bench = read_events(label)
    wk = workers(ev, bench, res["cpus"])
    start, measured = align(ev, min(bench), sum(dur))
    p0 = sum(dur[:PHASE])
    p1 = p0 + dur[PHASE]
    lo, hi = start + p0 - MARGIN_NS, start + p1 + MARGIN_NS
    n = 0
    with gzip.open(OUT / f"{label}.sched.csv.gz", "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_ns", "cpu", "kind", "a", "b", "state"])
        for t, cpu, kind, a, b, st in ev:
            if lo <= t <= hi and (a in wk or b in wk):
                w.writerow([t - start, cpu, kind, a, b, st])
                n += 1
    meta = {"label": label, "workers": {str(t): i for t, i in sorted(wk.items(), key=lambda x: x[1])},
            "cpus": res["cpus"], "leader_tid": min(bench), "start_trace_ns": start,
            "measured_ns": measured, "nominal_ns": sum(dur),
            "phase": PHASE, "phase_ns": [p0, p1], "events": n, "events_total": len(ev)}
    (OUT / f"{label}.sched.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(f"{label}: {len(ev)} events, workers {len(wk)}, measured {measured/1e6:.3f} ms "
          f"(nominal {sum(dur)/1e6:.0f}), "
          f"phase {PHASE} {p0/1e6:.0f}-{p1/1e6:.0f} ms, {n} events written")


if __name__ == "__main__":
    for label in sys.argv[1:] or LABELS:
        extract(label)
