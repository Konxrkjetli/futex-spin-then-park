#!/usr/bin/env python3
"""Analysis of Phase 2 experiments (standard library only).

usage: scripts/analyze.py {e1,e2,e3,e4,e5,t3,e6,e7,e8,e9,e11,e12,e13,e14,e15,e16,e17,all}

Writes readable tables to docs/results/<exp>.md and machine-readable output to
results/analysis/<exp>.json. Confirmatory verdicts (H1, H2) follow the
pre-registered rules in RESEARCH_PHASE.md 5.6 and 6.1; everything else is
labelled exploratory.
"""
import csv
import gzip
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import stats  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RES = ROOT / "results"
DOCS = ROOT / "docs" / "results"


def load_runs(exp):
    path = RES / exp / "runs.jsonl"
    if not path.exists():
        raise SystemExit(f"no data for {exp}")
    runs = {}
    for line in path.read_text().splitlines():
        r = json.loads(line)
        runs[r["run_id"]] = r          # last record wins if a run was redone
    return list(runs.values())


def budgets():
    return json.loads((ROOT / "config" / "budgets.json").read_text())["budgets_ns"]


def static_family():
    return ["park", *[f"stp:{b}" for b in budgets()], "spin"]


ALL_EXTRA = ["pthread", "pthread-adaptive"]


def fmt_ns(x):
    if x != x:
        return "–"
    if x >= 1e6:
        return f"{x/1e6:.2f} ms"
    if x >= 1e3:
        return f"{x/1e3:.2f} µs"
    return f"{x:.0f} ns"


def write(exp, md_lines, data):
    DOCS.mkdir(parents=True, exist_ok=True)
    (RES / "analysis").mkdir(parents=True, exist_ok=True)
    (DOCS / f"{exp}.md").write_text("\n".join(md_lines) + "\n")
    (RES / "analysis" / f"{exp}.json").write_text(json.dumps(data, indent=1) + "\n")
    print(f"wrote docs/results/{exp}.md and results/analysis/{exp}.json")


def verdict(value, threshold, ci, higher_is_support=True):
    """Pre-registered rule: point estimate decides, CI containing the
    threshold makes it inconclusive."""
    lo, hi = ci
    if lo <= threshold <= hi:
        return "inconclusive"
    met = value >= threshold if higher_is_support else value <= threshold
    return "met" if met else "not met"


# ---- E1 / H1 -----------------------------------------------------------------

def wake_rows(exp):
    """Per-condition summary of a wakebench experiment (E1, E15), pooled over runs."""
    runs = load_runs(exp)
    conds = {}
    for r in runs:
        conds.setdefault(r["meta"]["condition"], []).append(r)

    rows = {}
    for cid, rs in sorted(conds.items()):
        samples, run_medians, syscall, blocked, idle = [], [], [], [], {}
        valid = missed = 0
        for r in sorted(rs, key=lambda x: x["meta"]["rep"]):
            res = r["result"]
            valid += res["valid"]
            missed += res["missed"]
            run_s = []
            with gzip.open(RES / exp / "runs" / f"{r['run_id']}.csv.gz", "rt") as f:
                for row in csv.DictReader(f):
                    if row["woke"] == "1":
                        run_s.append(float(row["wake_ns"]))
                        syscall.append(float(row["waker_syscall_ns"]))
                        blocked.append(float(row["blocked_ns"]))
            run_s.sort()
            run_medians.append(stats.quantile_sorted(run_s, 0.5))
            samples += run_s
            for st in res["sleeper_cpuidle"]:
                idle[st["state"]] = idle.get(st["state"], 0) + st["entries"]
        samples.sort()
        syscall.sort()
        blocked.sort()
        med = stats.quantile_sorted(samples, 0.5)
        lo, hi = stats.median_ci(samples)
        tot_idle = sum(idle.values()) or 1
        m = rs[0]["meta"]
        rows[cid] = {
            "placement": m["placement"], "idle_us": m["idle_us"], "load": m["load"],
            "confirmatory": m["confirmatory"], "runs": len(rs), "valid": valid, "missed": missed,
            "median_ns": med, "median_ci": [lo, hi], "run_medians": run_medians,
            "p90": stats.quantile_sorted(samples, 0.9), "p99": stats.quantile_sorted(samples, 0.99),
            "p999": stats.quantile_sorted(samples, 0.999), "max": samples[-1],
            "p99_over_p50": stats.quantile_sorted(samples, 0.99) / med,
            "waker_syscall_p50": stats.quantile_sorted(syscall, 0.5),
            "blocked_p50": stats.quantile_sorted(blocked, 0.5),
            "idle_share": {k: v / tot_idle for k, v in idle.items()},
        }
    return rows


def spread(rows):
    """H1 metric: slowest / fastest condition median, conservative 95% interval."""
    fast = min(rows, key=lambda k: rows[k]["median_ns"])
    slow = max(rows, key=lambda k: rows[k]["median_ns"])
    ratio = rows[slow]["median_ns"] / rows[fast]["median_ns"]
    ci = (rows[slow]["median_ci"][0] / rows[fast]["median_ci"][1],
          rows[slow]["median_ci"][1] / rows[fast]["median_ci"][0])
    return fast, slow, ratio, ci


def analyze_e1():
    rows = wake_rows("e1")
    conf = {k: v for k, v in rows.items() if v["confirmatory"]}
    fast, slow, ratio, ci = spread(conf)
    v = verdict(ratio, 2.0, ci)
    # Robustness (not part of the verdict): the most pessimistic ratio using
    # per-run medians, which does not assume independent samples.
    worst = min(conf[slow]["run_medians"]) / max(conf[fast]["run_medians"])
    h1 = {"fastest": fast, "slowest": slow, "ratio": ratio, "ci": ci, "threshold": 2.0,
          "worst_case_run_ratio": worst,
          "verdict": {"met": "SUPPORTED", "not met": "REFUTED"}.get(v, "INCONCLUSIVE")}

    order = {"smt-sibling": 0, "other-core": 1, "same-cpu": 2}
    md = ["# E1: futex wake-up latency (RQ1, H1)", "",
          "Generated by `scripts/analyze.py e1`. Pooled over runs; medians with distribution-free 95% intervals.",
          "", "| Condition | Runs | Valid | Missed | Median [95% CI] | Run medians | p90 | p99 | p99.9 | max | p99/p50 | Waker syscall p50 | Sleeper idle-state entries |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for cid, r in sorted(rows.items(), key=lambda kv: (kv[1]["load"], order[kv[1]["placement"]], kv[1]["idle_us"])):
        idle = ", ".join(f"{k} {v:.0%}" for k, v in r["idle_share"].items() if v >= 0.01)
        md.append(f"| {cid}{'' if r['confirmatory'] else ' (descriptive)'} | {r['runs']} | {r['valid']} | {r['missed']} | "
                  f"{fmt_ns(r['median_ns'])} [{fmt_ns(r['median_ci'][0])}, {fmt_ns(r['median_ci'][1])}] | "
                  f"{', '.join(fmt_ns(x) for x in r['run_medians'])} | {fmt_ns(r['p90'])} | {fmt_ns(r['p99'])} | "
                  f"{fmt_ns(r['p999'])} | {fmt_ns(r['max'])} | {r['p99_over_p50']:.2f} | "
                  f"{fmt_ns(r['waker_syscall_p50'])} | {idle} |")
    md += ["", "## H1 (confirmatory)", "",
           f"- Fastest unloaded condition: **{fast}** (median {fmt_ns(conf[fast]['median_ns'])})",
           f"- Slowest unloaded condition: **{slow}** (median {fmt_ns(conf[slow]['median_ns'])})",
           f"- Ratio slowest/fastest = **{ratio:.2f}**, conservative 95% interval [{ci[0]:.2f}, {ci[1]:.2f}], threshold 2.0",
           f"- **Verdict: H1 {h1['verdict']}** (pre-registered rule, RESEARCH_PHASE.md 6.1)",
           f"- Robustness check (not part of the verdict): lowest per-run median of the slowest condition / "
           f"highest per-run median of the fastest condition = **{worst:.2f}**", "",
           "Caveat: the per-condition median intervals assume independent samples; the spread of the per-run medians is shown for comparison."]
    write("e1", md, {"conditions": rows, "h1": h1})
    return h1


# ---- bench helpers ---------------------------------------------------------------

def phase_metrics(r, harness_phase):
    p = r["result"]["phases"][harness_phase]
    return p["throughput_ops_s"]


def run_hist(exp, r):
    return stats.load_hists(RES / exp / "runs" / f"{r['run_id']}.hist.csv")


def group(runs, *keys):
    g = {}
    for r in runs:
        g.setdefault(tuple(r["meta"][k] for k in keys), []).append(r)
    return g


def steady_table(exp, runs, title, note, locks=None, best_table=True):
    g = group(runs, "hold_ns", "threads", "lock")
    holds = sorted({k[0] for k in g})
    threads = sorted({k[1] for k in g})
    locks = locks or static_family() + ALL_EXTRA
    data, md = {}, [f"# {title}", "", note, ""]
    best_rows = ["| hold \\ T | " + " | ".join(str(t) for t in threads) + " |",
                 "|---|" + "---|" * len(threads)]
    for h in holds:
        cells = []
        for t in threads:
            stat = {}
            for l in locks:
                rs = g.get((h, t, l), [])
                if not rs:
                    continue
                thr = [r["result"]["throughput_ops_s"] for r in rs]
                hists = [run_hist(exp, r)[0] for r in rs]
                pooled = stats.merge(hists)
                stat[l] = {"runs": len(rs), "thr_mean": stats.mean(thr),
                           "thr_cv": (stats.mean([(x - stats.mean(thr)) ** 2 for x in thr]) ** 0.5) / stats.mean(thr),
                           "p50": stats.hist_quantile(pooled, 0.5), "p99": stats.hist_quantile(pooled, 0.99),
                           "p999": stats.hist_quantile(pooled, 0.999),
                           "jain": stats.mean([r["result"]["phases"][0]["jain"] for r in rs]),
                           "cpu_util": stats.mean([r["result"]["cpu_util"] for r in rs]),
                           "vcsw_per_op": stats.mean([r["result"]["vcsw"] / max(r["result"]["ops_measured"], 1) for r in rs]),
                           "drift": stats.mean([r["result"]["iters_per_ns_after"] / r["result"]["iters_per_ns"] - 1 for r in rs])}
            data[f"h{h}_t{t}"] = stat
            best = max(stat, key=lambda l: stat[l]["thr_mean"])
            best_s = max((l for l in stat if l in static_family()), key=lambda l: stat[l]["thr_mean"])
            cells.append(f"{best} ({stat[best]['thr_mean']/1e6:.2f} M/s)" + ("" if best == best_s else f"; static: {best_s}"))
        best_rows.append(f"| {fmt_ns(h)} | " + " | ".join(cells) + " |")
    if best_table:
        md += ["## Highest-throughput lock per configuration (exploratory)", ""] + best_rows + [""]
    for key, stat in data.items():
        md += [f"### {key.replace('h', 'hold ').replace('_t', ' ns, T=')}", "",
               "| Lock | Throughput (M ops/s) | CV | p50 | p99 | p99.9 | Jain | CPU (cores) | vol. csw/op | drift |",
               "|---|---|---|---|---|---|---|---|---|---|"]
        for l, s in sorted(stat.items(), key=lambda kv: -kv[1]["thr_mean"]):
            md.append(f"| {l} | {s['thr_mean']/1e6:.3f} | {s['thr_cv']:.1%} | {fmt_ns(s['p50'])} | {fmt_ns(s['p99'])} | "
                      f"{fmt_ns(s['p999'])} | {s['jain']:.3f} | {s['cpu_util']:.2f} | {s['vcsw_per_op']:.3f} | {s['drift']:+.1%} |")
        md.append("")
    return md, data


def analyze_e2():
    runs = load_runs("e2")
    md, data = steady_table("e2", runs, "E2: steady sweep (RQ2, exploratory)",
                            "Generated by `scripts/analyze.py e2`. Mean throughput over runs; latency quantiles from pooled histograms. "
                            "Think time 1 µs, cores-first pinning, 5 runs per cell.")
    write("e2", md, data)


def analyze_e3():
    runs = load_runs("e3")
    md, data = steady_table("e3", runs, "E3: unpinned subset (exploratory)",
                            "Generated by `scripts/analyze.py e3`. Same as E2 but threads unpinned; compare with the matching E2 cells.")
    pinned = json.loads((RES / "analysis" / "e2.json").read_text()) if (RES / "analysis" / "e2.json").exists() else {}
    if pinned:
        md += ["## Unpinned vs pinned (E3 / matching E2 cell)", "",
               "| Config | Lock | Throughput ratio | p99 ratio | Unpinned vol. csw/op | Pinned vol. csw/op |",
               "|---|---|---|---|---|---|"]
        for key, stat in data.items():
            for l, s in stat.items():
                p = pinned.get(key, {}).get(l)
                if p:
                    md.append(f"| {key} | {l} | {s['thr_mean'] / p['thr_mean']:.2f} | {s['p99'] / p['p99']:.2f} | "
                              f"{s['vcsw_per_op']:.3f} | {p['vcsw_per_op']:.3f} |")
        md.append("")
    write("e3", md, data)


# ---- E4 / H2 -----------------------------------------------------------------

def logical_series(exp, rs, logical):
    """Per logical phase: list of run throughputs and list of run histograms."""
    lmap = rs[0]["meta"]["logical_phases"]
    idx = lmap.index(logical)
    thr = [r["result"]["phases"][idx]["throughput_ops_s"] for r in rs]
    hists = [run_hist(exp, r).get(idx, {}) for r in rs]
    return thr, hists


def analyze_e4():
    runs = load_runs("e4")
    S = static_family()
    g = group(runs, "schedule", "threads", "lock")
    md = ["# E4: phase-changing workloads (RQ2, H2)", "",
          "Generated by `scripts/analyze.py e4`. Transition windows (first 100 ms after each shift) excluded. "
          "Throughput = mean over runs; p99 from pooled histograms; intervals by bootstrap over runs (2,000 resamples).", ""]
    data = {"cases": [], "phases": {}}

    for sched in ("S1", "S2"):
        for t in sorted({k[1] for k in g if k[0] == sched}):
            md += [f"## {sched}, T={t}", "", "| Lock | Phase 0 thr | Phase 1 thr | Phase 2 thr | Phase 0 p99 | Phase 1 p99 | Phase 2 p99 |",
                   "|---|---|---|---|---|---|---|"]
            for l in S + ALL_EXTRA:
                rs = g.get((sched, t, l))
                if not rs:
                    continue
                cells_t, cells_p = [], []
                for L in (0, 1, 2):
                    thr, hists = logical_series("e4", rs, L)
                    p99 = stats.pooled_quantile(hists, 0.99)
                    data["phases"][f"{sched}_t{t}_{l}_L{L}"] = {"thr_mean": stats.mean(thr), "p99": p99, "runs": len(rs)}
                    cells_t.append(f"{stats.mean(thr)/1e6:.3f} M/s")
                    cells_p.append(fmt_ns(p99))
                md.append(f"| {l} | " + " | ".join(cells_t + cells_p) + " |")
            md.append("")

    # H2: S1 transitions 0->1 and 1->2 at T in {8, 16}
    md += ["## H2 (confirmatory)", "",
           "Case meets H2 if loss ≥ 25% **or** p99 ratio ≥ 2. Each metric is judged by the pre-registered rule "
           "(point estimate decides; a 95% interval containing the threshold makes that metric inconclusive). "
           "A case is met if either metric is met, not met if both are not met, otherwise inconclusive.", "",
           "| Case | A* (best before) | Best after | Loss [95% CI] | p99 ratio [95% CI] | Result |", "|---|---|---|---|---|---|"]
    met = notmet = inconc = 0
    for t in sorted({k[1] for k in g if k[0] == "S1"}):
        series = {l: {L: logical_series("e4", g[("S1", t, l)], L) for L in (0, 1, 2)} for l in S if ("S1", t, l) in g}
        for pre, post in ((0, 1), (1, 2)):
            def best_before():
                cands = sorted(series, key=lambda l: -stats.mean(series[l][pre][0]))
                top = stats.mean(series[cands[0]][pre][0])
                tied = [l for l in cands if stats.mean(series[l][pre][0]) >= 0.99 * top]
                return min(tied, key=lambda l: stats.pooled_quantile(series[l][pre][1], 0.99))
            a = best_before()
            best_after = max(series, key=lambda l: stats.mean(series[l][post][0]))
            loss = 1 - stats.mean(series[a][post][0]) / max(stats.mean(series[l][post][0]) for l in series)
            ratio = stats.pooled_quantile(series[a][post][1], 0.99) / min(stats.pooled_quantile(series[l][post][1], 0.99) for l in series)
            locks = list(series)
            loss_ci = stats.bootstrap(
                lambda *gs: 1 - stats.mean(gs[locks.index(a)]) / max(stats.mean(x) for x in gs),
                [series[l][post][0] for l in locks])
            ratio_ci = stats.bootstrap(
                lambda *gs: stats.pooled_quantile(gs[locks.index(a)], 0.99) / min(stats.pooled_quantile(x, 0.99) for x in gs),
                [series[l][post][1] for l in locks])
            vl, vr = verdict(loss, 0.25, loss_ci), verdict(ratio, 2.0, ratio_ci)
            res = "met" if "met" in (vl, vr) else ("not met" if vl == vr == "not met" else "inconclusive")
            met += res == "met"
            notmet += res == "not met"
            inconc += res == "inconclusive"
            case = f"S1 T={t} phase {pre}→{post}"
            data["cases"].append({"case": case, "a_star": a, "best_after": best_after, "loss": loss, "loss_ci": loss_ci,
                                  "loss_verdict": vl, "p99_ratio": ratio, "p99_ratio_ci": ratio_ci, "ratio_verdict": vr,
                                  "result": res})
            md.append(f"| {case} | {a} | {best_after} | {loss:.1%} [{loss_ci[0]:.1%}, {loss_ci[1]:.1%}] ({vl}) | "
                      f"{ratio:.2f} [{ratio_ci[0]:.2f}, {ratio_ci[1]:.2f}] ({vr}) | **{res}** |")
    n = met + notmet + inconc
    overall = ("SUPPORTED" if met == n else "REFUTED" if notmet == n else
               "PARTIALLY SUPPORTED" if met > 0 else "INCONCLUSIVE")
    data["h2"] = {"met": met, "not_met": notmet, "inconclusive": inconc, "verdict": overall}
    md += ["", f"**Verdict: H2 {overall}** ({met} met, {notmet} not met, {inconc} inconclusive of {n} cases)."]
    write("e4", md, data)
    return data["h2"]


# ---- E5 ------------------------------------------------------------------------

def analyze_e5():
    runs = load_runs("e5")
    g = group(runs, "threads", "lock")
    md = ["# E5: randomized workload R1 (RQ2, exploratory)", "",
          "Generated by `scripts/analyze.py e5`. Hold 200 ns, or 20 µs with p = 0.1; exponential think time with mean 2 µs.", ""]
    data = {}
    for t in sorted({k[0] for k in g}):
        md += [f"## T={t}", "", "| Lock | Throughput (M ops/s) | p50 | p99 | p99.9 | Jain | CPU (cores) |", "|---|---|---|---|---|---|---|"]
        rows = []
        for l in static_family() + ALL_EXTRA:
            rs = g.get((t, l))
            if not rs:
                continue
            pooled = stats.merge(run_hist("e5", r)[0] for r in rs)
            s = {"thr_mean": stats.mean([r["result"]["throughput_ops_s"] for r in rs]),
                 "p50": stats.hist_quantile(pooled, 0.5), "p99": stats.hist_quantile(pooled, 0.99),
                 "p999": stats.hist_quantile(pooled, 0.999),
                 "jain": stats.mean([r["result"]["phases"][0]["jain"] for r in rs]),
                 "cpu_util": stats.mean([r["result"]["cpu_util"] for r in rs])}
            data[f"t{t}_{l}"] = s
            rows.append((l, s))
        for l, s in sorted(rows, key=lambda x: -x[1]["thr_mean"]):
            md.append(f"| {l} | {s['thr_mean']/1e6:.3f} | {fmt_ns(s['p50'])} | {fmt_ns(s['p99'])} | {fmt_ns(s['p999'])} | "
                      f"{s['jain']:.3f} | {s['cpu_util']:.2f} |")
        md.append("")
    write("e5", md, data)


# ---- T3: tuning session (RESEARCH_PHASE.md 5.8) -----------------------------------

def run_stats(exp, rs, phases=(0,)):
    """Mean throughput over runs and pooled latency quantiles over the given
    harness phases (used for single-phase steady runs)."""
    thr = [sum(r["result"]["phases"][i]["ops"] for i in phases) /
           sum(r["result"]["phases"][i]["duration_ms"] / 1e3 for i in phases) for r in rs]
    pooled = stats.merge(run_hist(exp, r).get(i, {}) for r in rs for i in phases)
    return {"runs": len(rs), "thr_mean": stats.mean(thr), "p50": stats.hist_quantile(pooled, 0.5),
            "p99": stats.hist_quantile(pooled, 0.99), "p999": stats.hist_quantile(pooled, 0.999)}


def best_static(st):
    """Pre-registered rule: highest throughput; ties within 1% -> lower p99."""
    top = max(v["thr_mean"] for v in st.values())
    tied = [l for l, v in st.items() if v["thr_mean"] >= 0.99 * top]
    return min(tied, key=lambda l: st[l]["p99"])


def pick(scores, final_key):
    """Tuning order (5.8): most holds within both H3 bounds; then highest
    worst-case throughput ratio (within 0.01 counts as a tie); then lowest
    worst-case p99.9 ratio; then final_key."""
    top_ok = max(s["n_ok"] for s in scores.values())
    c = [k for k, s in scores.items() if s["n_ok"] == top_ok]
    best_thr = max(scores[k]["min_thr_ratio"] for k in c)
    c = [k for k in c if scores[k]["min_thr_ratio"] >= best_thr - 0.01]
    best_tail = min(scores[k]["max_tail_ratio"] for k in c)
    c = [k for k in c if scores[k]["max_tail_ratio"] == best_tail]
    return min(c, key=final_key)


def analyze_t3():
    runs = load_runs("t3")
    S = static_family()
    g = group(runs, "hold_ns", "lock")
    holds = sorted({k[0] for k in g})
    cands = sorted({k[1] for k in g} - set(S), key=lambda l: (l.split("-b")[0], float(l.split("-b")[1])))
    data = {"holds": {}, "scores": {}}
    md = ["# T3: tuning session for the adaptive policies (steady, T = 4)", "",
          "Generated by `scripts/analyze.py t3`. Tuning set allowed by prereg-v1 (steady, T = 4 only); "
          "selection rule in RESEARCH_PHASE.md 5.8. 5 runs per cell; throughput = mean over runs; "
          "p99/p99.9 from histograms pooled over runs. Ratios are against the best static lock at that hold.", ""]
    for h in holds:
        st = {l: run_stats("t3", g[(h, l)]) for l in S}
        bstar = best_static(st)
        cs = {}
        for c in cands:
            x = run_stats("t3", g[(h, c)])
            x["thr_ratio"] = x["thr_mean"] / st[bstar]["thr_mean"]
            x["tail_ratio"] = x["p999"] / st[bstar]["p999"]
            x["ok"] = x["thr_ratio"] >= 0.85 and x["tail_ratio"] <= 1.2
            cs[c] = x
        data["holds"][str(h)] = {"static": st, "best_static": bstar, "candidates": cs}
        md += [f"## hold {fmt_ns(h)}: best static **{bstar}** ({st[bstar]['thr_mean']/1e6:.3f} M ops/s, "
               f"p99 {fmt_ns(st[bstar]['p99'])}, p99.9 {fmt_ns(st[bstar]['p999'])})", "",
               "| Lock | Throughput (M ops/s) | p99 | p99.9 | thr ratio | p99.9 ratio | within H3 bounds |",
               "|---|---|---|---|---|---|---|"]
        for l in S:
            md.append(f"| {l} | {st[l]['thr_mean']/1e6:.3f} | {fmt_ns(st[l]['p99'])} | {fmt_ns(st[l]['p999'])} | | | |")
        for c in cands:
            x = cs[c]
            md.append(f"| {c} | {x['thr_mean']/1e6:.3f} | {fmt_ns(x['p99'])} | {fmt_ns(x['p999'])} | "
                      f"{x['thr_ratio']:.3f} | {x['tail_ratio']:.2f} | {'yes' if x['ok'] else 'no'} |")
        md.append("")
    for c in cands:
        per = [data["holds"][str(h)]["candidates"][c] for h in holds]
        data["scores"][c] = {"kind": c.split("-b")[0], "beta": float(c.split("-b")[1]),
                             "n_ok": sum(x["ok"] for x in per),
                             "min_thr_ratio": min(x["thr_ratio"] for x in per),
                             "max_tail_ratio": max(x["tail_ratio"] for x in per)}
    sc = data["scores"]
    win = {k: pick({c: v for c, v in sc.items() if v["kind"] == k}, lambda c: sc[c]["beta"])
           for k in ("ada", "hedge")}
    base = pick({win["ada"]: sc[win["ada"]], win["hedge"]: sc[win["hedge"]]},
                lambda c: 0 if sc[c]["kind"] == "ada" else 1)
    data["selected"] = {"ada": win["ada"], "hedge": win["hedge"], "ta_base": sc[base]["kind"]}
    md += ["## Scores and selection", "",
           "| Candidate | Holds within both bounds | Worst throughput ratio | Worst p99.9 ratio |", "|---|---|---|---|"]
    for c in cands:
        mark = " **(selected)**" if c in win.values() else ""
        md.append(f"| {c}{mark} | {sc[c]['n_ok']}/{len(holds)} | {sc[c]['min_thr_ratio']:.3f} | {sc[c]['max_tail_ratio']:.2f} |")
    md += ["", f"- Policy A: **{win['ada']}**; Policy B: **{win['hedge']}**; EXP3 uses Policy B's beta.",
           f"- Throttle-aware base policy: **{sc[base]['kind']}** (better of the two winners by the same order; full tie goes to ada).",
           "", "Tuning results are in-sample for T = 4 steady workloads and are not evidence for H3."]
    write("t3", md, data)
    return data


# ---- Phase 3 helpers --------------------------------------------------------------

ADAPTIVE = ["ada", "hedge", "exp3", "ta"]
E2_T = [4, 8, 16, 32]
H3_POLICIES = ["ada", "hedge"]
K_ARMS = 6


def span_phases(r):
    """Harness phases inside the H3 span (transition windows excluded)."""
    lm = r["meta"].get("logical_phases")
    return [i for i, L in enumerate(lm) if L is not None] if lm else [0]


def span_run(exp, r):
    """(throughput over the span, histogram pooled over the span's phases)."""
    ph = span_phases(r)
    res = r["result"]["phases"]
    thr = sum(res[i]["ops"] for i in ph) / sum(res[i]["duration_ms"] / 1e3 for i in ph)
    h = run_hist(exp, r)
    return thr, stats.merge(h.get(i, {}) for i in ph)


def combine(*vs):
    """C1: met only if every bound is met; not met if any bound is not met."""
    if "not met" in vs:
        return "not met"
    return "met" if all(v == "met" for v in vs) else "inconclusive"


def overall(results):
    n = len(results)
    met, nm = results.count("met"), results.count("not met")
    return ("SUPPORTED" if met == n else "REFUTED" if nm == n else
            "PARTIALLY SUPPORTED" if met > 0 else "INCONCLUSIVE")


def boot_eval(evaluate, sizes):
    """Point estimate and 2,000 bootstrap evaluations; runs are resampled
    with replacement independently for each lock (C2)."""
    point = evaluate({l: list(range(n)) for l, n in sizes.items()})
    rng = random.Random(stats.SEED)
    reps = []
    for _ in range(stats.BOOT):
        reps.append(evaluate({l: [rng.randrange(n) for _ in range(n)] for l, n in sizes.items()}))
    return point, reps


def run_extras(r, phases):
    """Per-run exploratory metrics over the given harness phases."""
    res = r["result"]
    ph = [res["phases"][i] for i in phases]
    ls = res["lock_stats"]
    # Worst thread's p99; a thread with no acquisition at all in a phase
    # waited the whole phase, so it counts as the phase length.
    worst = -1.0
    for p in ph:
        for x in p.get("per_thread_p99_ns", [])[:p["active"]]:
            worst = max(worst, x if x >= 0 else p["duration_ms"] * 1e6)
    jain = stats.mean([p["jain"] for p in ph])
    k = K_ARMS
    arms = ls.get("cost_arm_ms", [0] * k)[:k]
    pol_regret = (ls["cost_real_ms"] - min(arms)) / ls["slow"] * 1e6 if ls.get("slow") and any(arms) else float("nan")
    starved = any(min(p["per_thread_ops"][:p["active"]]) == 0 for p in ph)
    return {"jain": jain, "worst_thread_p99": worst, "cpu_util": res["cpu_util"], "starved": starved,
            "budget_mean_ns": ls.get("budget_mean_ns", 0.0),
            "forced_frac": ls.get("forced", 0) / ls["slow"] if ls.get("slow") else 0.0,
            "wake_mean_ns": ls.get("wake_mean_ns", 0.0), "wake_n": ls.get("wake_n", 0),
            "policy_regret_ns_per_slow": pol_regret,
            "arm_share": [a / max(sum(ls.get("arm_n", [0])[:k]), 1) for a in ls.get("arm_n", [0] * k)[:k]],
            "cgroup": res.get("cgroup"), "lock_report": res.get("lock_report")}


def mean_of(xs):
    xs = [x for x in xs if x == x]
    return stats.mean(xs) if xs else float("nan")


def median_of(xs):
    xs = sorted(x for x in xs if x == x)
    return stats.quantile_sorted(xs, 0.5) if xs else float("nan")


def phase_budget(exp, r, phase):
    """Mean spin budget per slow path within one harness phase, from the
    per-window counters (lock_stats only covers the whole run)."""
    slow = bud = 0.0
    with open(RES / exp / "runs" / f"{r['run_id']}.win.csv") as f:
        for w in csv.DictReader(f):
            if int(w["phase"]) == phase:
                slow += int(w["slow"])
                bud += float(w["budget_ns_sum"])
    return bud / slow if slow else float("nan")


def windows_series(exp, rs):
    """Mean over runs of per-window ops and slow-path counters."""
    acc = None
    for r in rs:
        with open(RES / exp / "runs" / f"{r['run_id']}.win.csv") as f:
            rows = list(csv.DictReader(f))
        if acc is None:
            acc = [{"t_ms": float(w["t_ms"]), "phase": int(w["phase"]), "ops": 0.0, "slow": 0.0,
                    "parks": 0.0, "forced": 0.0, "budget": 0.0} for w in rows]
        for a, w in zip(acc, rows):
            a["ops"] += int(w["ops"]) / len(rs)
            a["slow"] += int(w["slow"]) / len(rs)
            a["parks"] += int(w["parks"]) / len(rs)
            a["forced"] += int(w["forced"]) / len(rs)
            a["budget"] += float(w["budget_ns_sum"]) / len(rs)
    return acc


# ---- E6 / H3 -----------------------------------------------------------------

def analyze_e6():
    runs = load_runs("e6")
    S = static_family()
    g = group(runs, "schedule", "threads", "lock")
    locks_all = S + ALL_EXTRA + ADAPTIVE
    workloads = [(sc, t) for sc in ("S1", "S2", "R1") for t in (8, 16)]
    md = ["# E6: adaptive vs static locks on the H3 workloads (RQ3, H3)", "",
          "Generated by `scripts/analyze.py e6`. One session, static and adaptive locks interleaved in random order, "
          "10 runs per lock and workload. Span = whole run minus the 100 ms transition windows. Throughput = mean over runs "
          "of span ops / span time; p99/p99.9 from histograms pooled over the span and all runs. Intervals: bootstrap over runs "
          "(2,000 resamples), best static B* recomputed in each resample (C2).", ""]
    data = {"h3": {}, "workloads": {}}
    verdict_rows = []
    case_results = {a: [] for a in H3_POLICIES}
    win_rows, reg_rows = [], []

    for sc, t in workloads:
        wl = f"{sc}_t{t}"
        span = {l: [span_run("e6", r) for r in sorted(g[(sc, t, l)], key=lambda r: r["meta"]["rep"])]
                for l in locks_all if (sc, t, l) in g}
        comp = S + [a for a in ADAPTIVE if a in span]
        thr = {l: [x[0] for x in span[l]] for l in comp}
        ts = {l: stats.TailSet([x[1] for x in span[l]], 0.99) for l in comp}

        def evaluate(idx):
            m = {l: stats.mean([thr[l][i] for i in idx[l]]) for l in comp}
            top = max(m[l] for l in S)
            tied = [l for l in S if m[l] >= 0.99 * top]
            b = min(tied, key=lambda l: ts[l].quantile(idx[l], 0.99))
            pb = ts[b].quantile(idx[b], 0.999)
            out = {"bstar": b}
            for a in comp:
                if a not in S:
                    out[a] = (m[a] / m[b], ts[a].quantile(idx[a], 0.999) / pb)
            return out

        point, reps = boot_eval(evaluate, {l: len(thr[l]) for l in comp})
        bstar = point["bstar"]

        # Sensitivity (exploratory, not the pre-registered rule): B* held at
        # the point-estimate choice in every resample, as A* was in C1.
        def evaluate_fixed(idx, b=bstar):
            m = {l: stats.mean([thr[l][i] for i in idx[l]]) for l in [b] + H3_POLICIES}
            pb = ts[b].quantile(idx[b], 0.999)
            return {a: (m[a] / m[b], ts[a].quantile(idx[a], 0.999) / pb) for a in H3_POLICIES}

        fpoint, freps = boot_eval(evaluate_fixed, {l: len(thr[l]) for l in [bstar] + H3_POLICIES})
        sens = {}
        for a in H3_POLICIES:
            tci = stats.percentile_interval([r[a][0] for r in freps])
            lci = stats.percentile_interval([r[a][1] for r in freps])
            sens[a] = {"thr_ci": tci, "tail_ci": lci,
                       "result": combine(verdict(fpoint[a][0], 0.85, tci),
                                         verdict(fpoint[a][1], 1.2, lci, higher_is_support=False))}
        bstar_share = sum(r["bstar"] == bstar for r in reps) / len(reps)
        wd = {"bstar": bstar, "bstar_share_in_bootstrap": bstar_share, "locks": {}, "phases": {},
              "sensitivity_fixed_bstar": sens}

        for a in [x for x in comp if x not in S]:
            tr, tl = point[a]
            tci = stats.percentile_interval([r[a][0] for r in reps])
            lci = stats.percentile_interval([r[a][1] for r in reps])
            vt, vl = verdict(tr, 0.85, tci), verdict(tl, 1.2, lci, higher_is_support=False)
            res = combine(vt, vl)
            wd["locks"][a] = {"thr_ratio": tr, "thr_ci": tci, "thr_verdict": vt,
                              "tail_ratio": tl, "tail_ci": lci, "tail_verdict": vl, "result": res,
                              "confirmatory": a in H3_POLICIES}
            if a in H3_POLICIES:
                case_results[a].append(res)
                verdict_rows.append(f"| {sc} T={t} | {a} | {bstar} ({bstar_share:.0%}) | {tr:.3f} [{tci[0]:.3f}, {tci[1]:.3f}] ({vt}) | "
                                    f"{tl:.2f} [{lci[0]:.2f}, {lci[1]:.2f}] ({vl}) | **{res}** |")

        # descriptive table over the span, every lock
        rows = []
        for l in [x for x in locks_all if x in span]:
            rs = sorted(g[(sc, t, l)], key=lambda r: r["meta"]["rep"])
            pooled = stats.merge(x[1] for x in span[l])
            ex = [run_extras(r, span_phases(r)) for r in rs]
            row = {"thr_mean": stats.mean([x[0] for x in span[l]]), "p50": stats.hist_quantile(pooled, 0.5),
                   "p99": stats.hist_quantile(pooled, 0.99), "p999": stats.hist_quantile(pooled, 0.999),
                   "wait_weighted_p50": stats.weighted_quantile(pooled, 0.5),
                   "wait_weighted_p99": stats.weighted_quantile(pooled, 0.99),
                   "jain": mean_of([e["jain"] for e in ex]),
                   "worst_thread_p99": median_of([e["worst_thread_p99"] for e in ex]),
                   "cpu_util": mean_of([e["cpu_util"] for e in ex]),
                   "budget_mean_ns": mean_of([e["budget_mean_ns"] for e in ex]),
                   "forced_frac": mean_of([e["forced_frac"] for e in ex]),
                   "wake_mean_ns": mean_of([e["wake_mean_ns"] for e in ex if e["wake_n"]]),
                   "policy_regret_ns_per_slow": mean_of([e["policy_regret_ns_per_slow"] for e in ex]),
                   "starved_runs": sum(e["starved"] for e in ex), "runs": len(ex),
                   "arm_share": [mean_of([e["arm_share"][k] for e in ex]) for k in range(K_ARMS)]}
            wd["locks"].setdefault(l, {}).update(row)
            rows.append((l, row))

            # per logical phase (exploratory)
            lm = rs[0]["meta"].get("logical_phases")
            if lm:
                for L in sorted({x for x in lm if x is not None}):
                    i = lm.index(L)
                    pthr = stats.mean([r["result"]["phases"][i]["throughput_ops_s"] for r in rs])
                    ph = stats.merge(run_hist("e6", r).get(i, {}) for r in rs)
                    wd["phases"].setdefault(str(L), {})[l] = {
                        "thr_mean": pthr, "p99": stats.hist_quantile(ph, 0.99), "p999": stats.hist_quantile(ph, 0.999),
                        "jain": stats.mean([r["result"]["phases"][i]["jain"] for r in rs]),
                        "budget_mean_ns": mean_of([phase_budget("e6", r, i) for r in rs])}

            # windows: regret against B* and adaptation time series
            ws = windows_series("e6", rs)
            for w in ws:
                win_rows.append({"workload": wl, "lock": l, "t_ms": w["t_ms"], "phase": w["phase"],
                                 "ops": round(w["ops"], 1),
                                 "budget_mean_ns": round(w["budget"] / w["slow"], 1) if w["slow"] else "",
                                 "park_per_slow": round(w["parks"] / w["slow"], 4) if w["slow"] else "",
                                 "forced_frac": round(w["forced"] / w["slow"], 4) if w["slow"] else ""})
            wd["locks"][l]["_windows"] = ws

        base = wd["locks"][bstar]["_windows"]
        for l in wd["locks"]:
            ws = wd["locks"][l].pop("_windows")
            if l == bstar:
                continue
            cum_b = cum_l = 0.0
            for wb, wl_ in zip(base, ws):
                cum_b += wb["ops"]
                cum_l += wl_["ops"]
                reg_rows.append({"workload": wl, "lock": l, "bstar": bstar, "t_ms": wb["t_ms"],
                                 "cum_ops_bstar": round(cum_b, 1), "cum_ops_lock": round(cum_l, 1),
                                 "regret_ops": round(cum_b - cum_l, 1)})
            wd["locks"][l]["final_regret_frac"] = (cum_b - cum_l) / cum_b if cum_b else float("nan")
        data["workloads"][wl] = wd

        md += [f"## {sc}, T={t} (B* = {bstar}; chosen in {bstar_share:.0%} of bootstrap resamples)", "",
               "| Lock | Throughput (M ops/s) | vs B* | p50 | p99 | p99.9 | p99.9 vs B* | Wait-weighted p50 / p99 | Jain | Worst-thread p99 (median run) | Runs with a starved thread | CPU (cores) | Mean budget | Regret vs B* |",
               "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        b = wd["locks"][bstar]
        for l, row in sorted(rows, key=lambda x: -x[1]["thr_mean"]):
            reg = wd["locks"][l].get("final_regret_frac")
            bud = fmt_ns(row["budget_mean_ns"]) if l in ADAPTIVE else "–"
            md.append(f"| {l}{' (B*)' if l == bstar else ''} | {row['thr_mean']/1e6:.3f} | {row['thr_mean']/b['thr_mean']:.3f} | "
                      f"{fmt_ns(row['p50'])} | {fmt_ns(row['p99'])} | {fmt_ns(row['p999'])} | {row['p999']/b['p999']:.2f} | "
                      f"{fmt_ns(row['wait_weighted_p50'])} / {fmt_ns(row['wait_weighted_p99'])} | {row['jain']:.3f} | "
                      f"{fmt_ns(row['worst_thread_p99'])} | {row['starved_runs']}/{row['runs']} | {row['cpu_util']:.2f} | {bud} | "
                      f"{'–' if reg is None else f'{reg:+.1%}'} |")
        md.append("")
        if wd["phases"]:
            md += ["Per phase (exploratory; transition windows excluded): throughput in M ops/s, p99.9.", "",
                   "| Lock | " + " | ".join(f"Phase {L} thr | Phase {L} p99.9" for L in sorted(wd["phases"])) + " |",
                   "|---|" + "---|---|" * len(wd["phases"])]
            for l in [x for x in locks_all if x in span]:
                cells = []
                for L in sorted(wd["phases"]):
                    x = wd["phases"][L][l]
                    best = max(wd["phases"][L][s_]["thr_mean"] for s_ in S)
                    cells += [f"{x['thr_mean']/1e6:.3f} ({x['thr_mean']/best:.2f})", fmt_ns(x["p999"])]
                md.append(f"| {l} | " + " | ".join(cells) + " |")
            md += ["", "(ratio in brackets: vs the best static lock in that phase)", ""]
        md += ["Policy internals (exploratory): share of slow paths per arm "
               "{0, 2.35, 4.75, 9.45, 37.85, 151.3} µs, and regret in the policy's own cost model "
               "(cost paid minus the best fixed arm in hindsight, per slow path).", "",
               "| Lock | Mean budget | Arm shares | Cost-model regret / slow path | Forced parks |", "|---|---|---|---|---|"]
        for l in [x for x in ADAPTIVE if x in span]:
            x = wd["locks"][l]
            shares = " / ".join(f"{v:.0%}" for v in x["arm_share"]) if l in ("hedge", "exp3") else "–"
            md.append(f"| {l} | {fmt_ns(x['budget_mean_ns'])} | {shares} | {fmt_ns(x['policy_regret_ns_per_slow'])} | {x['forced_frac']:.1%} |")
        md.append("")

    for a in H3_POLICIES:
        rs_ = case_results[a]
        data["h3"][a] = {"met": rs_.count("met"), "not_met": rs_.count("not met"),
                         "inconclusive": rs_.count("inconclusive"), "verdict": overall(rs_)}
    md += ["## H3 (confirmatory)", "",
           "Per workload: throughput ratio ≥ 0.85 **and** p99.9 ratio ≤ 1.2 against B*, the best static lock over the span. "
           "Each bound is judged by the pre-registered rule (point estimate decides; a 95% interval containing the threshold makes "
           "it inconclusive); bounds combine per C1.", "",
           "| Workload | Policy | B* (bootstrap share) | Throughput ratio [95% CI] | p99.9 ratio [95% CI] | Result |",
           "|---|---|---|---|---|---|"] + verdict_rows + [""]
    for a in H3_POLICIES:
        h = data["h3"][a]
        md.append(f"- **Policy {'A (ada)' if a == 'ada' else 'B (hedge)'}: H3 {h['verdict']}** "
                  f"({h['met']} met, {h['not_met']} not met, {h['inconclusive']} inconclusive of 6)")
    md += ["", "Exploratory rows (exp3, ta) in the tables above are not part of the verdict.", "",
           "### Sensitivity: B* held fixed (exploratory, not the pre-registered rule)", "",
           "Same point estimates; intervals with B* held at the point-estimate choice in every resample "
           "(the treatment C1 gave A* in H2). Shows how much of the interval width comes from B* switching.", "",
           "| Workload | Policy | Throughput ratio CI | p99.9 ratio CI | Result with B* fixed |", "|---|---|---|---|---|"]
    for wl, wd in data["workloads"].items():
        for a in H3_POLICIES:
            x = wd["sensitivity_fixed_bstar"][a]
            md.append(f"| {wl} | {a} | [{x['thr_ci'][0]:.3f}, {x['thr_ci'][1]:.3f}] | "
                      f"[{x['tail_ci'][0]:.2f}, {x['tail_ci'][1]:.2f}] | {x['result']} |")
    write("e6", md, data)
    write_csv("e6_windows", win_rows)
    write_csv("e6_regret", reg_rows)
    return data["h3"]


def write_csv(name, rows):
    if not rows:
        return
    path = RES / "analysis" / f"{name}.csv"
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {path}")


# ---- E7 / H4 -----------------------------------------------------------------

def analyze_e7():
    runs = load_runs("e7")
    S = static_family()
    g = group(runs, "hold_ns", "quota_pct", "lock")
    locks_all = S + ALL_EXTRA + ["ada", "hedge", "ta"]
    md = ["# E7: throttled runs (H4)", "",
          "Generated by `scripts/analyze.py e7`. Steady workload, T = 16, think 1 µs, 2 s, pinned; each run in its own systemd "
          "scope with `CPUQuota` (period 100 ms). p99.9 from histograms pooled over runs; intervals by bootstrap over runs "
          "(2,000 resamples), the minimum over S recomputed in each resample (C2). The `none` rows are an exploratory "
          "unthrottled reference (scope without a quota, 5 runs).", ""]
    data = {"cases": {}, "h4": {}}
    results, vrows = [], []
    for h in sorted({k[0] for k in g}):
        for q in [200, 400, None]:
            if not any(k[0] == h and k[1] == q for k in g):
                continue
            case = f"hold{h}_q{q if q else 'none'}"
            rows = {}
            for l in locks_all:
                rs = g.get((h, q, l))
                if not rs:
                    continue
                pooled = stats.merge(run_hist("e7", r)[0] for r in rs)
                ex = [run_extras(r, [0]) for r in rs]
                cg = [dict(e["cgroup"], dur_s=r["result"]["duration_ms"] / 1e3)
                      for e, r in zip(ex, rs) if e["cgroup"]]
                ta = [e["lock_report"]["ta"] for e in ex if e["lock_report"] and "ta" in e["lock_report"]]
                rows[l] = {"runs": len(rs), "thr_mean": stats.mean([r["result"]["throughput_ops_s"] for r in rs]),
                           "p50": stats.hist_quantile(pooled, 0.5), "p99": stats.hist_quantile(pooled, 0.99),
                           "p999": stats.hist_quantile(pooled, 0.999),
                           "wait_weighted_p99": stats.weighted_quantile(pooled, 0.99),
                           "jain": mean_of([e["jain"] for e in ex]),
                           "worst_thread_p99": median_of([e["worst_thread_p99"] for e in ex]),
                           "cpu_util": mean_of([e["cpu_util"] for e in ex]),
                           "forced_frac": mean_of([e["forced_frac"] for e in ex]),
                           "budget_mean_ns": mean_of([e["budget_mean_ns"] for e in ex]),
                           "throttled_periods_frac": mean_of([c["nr_throttled"] / c["nr_periods"] for c in cg if c["nr_periods"]]),
                           # cpu.stat throttled_usec is summed over CPUs
                           "throttled_cpu_ms_per_s": mean_of([c["throttled_usec"] / 1e3 / c["dur_s"] for c in cg]),
                           "usage_cores": mean_of([c["usage_usec"] / 1e6 / c["dur_s"] for c in cg]),
                           "starved_runs": sum(e["starved"] for e in ex),
                           "ta_triggers": mean_of([x["triggers"] for x in ta]) if ta else None,
                           "ta_events": mean_of([x["throttle_events"] for x in ta]) if ta else None,
                           "ta_backoffs": mean_of([x["backoffs"] for x in ta]) if ta else None,
                           "ta_hold_peak": mean_of([x["hold_peak"] for x in ta]) if ta else None,
                           "ta_park_ms": mean_of([x["park_ms"] for x in ta]) if ta else None,
                           "_tail": stats.TailSet([run_hist("e7", r)[0] for r in rs], 0.999)}
            cd = {"hold_ns": h, "quota_pct": q, "locks": rows}
            if q is not None:
                comp = S + ["ta"]

                def evaluate(idx):
                    p = {l: rows[l]["_tail"].quantile(idx[l], 0.999) for l in comp}
                    return (p["spin"] / p["ta"], p["ta"] / min(p[s_] for s_ in S),
                            min(S, key=lambda s_: p[s_]))

                point, reps = boot_eval(evaluate, {l: rows[l]["runs"] for l in comp})
                aci = stats.percentile_interval([r[0] for r in reps])
                bci = stats.percentile_interval([r[1] for r in reps])
                va, vb = verdict(point[0], 2.0, aci), verdict(point[1], 1.10, bci, higher_is_support=False)
                res = combine(va, vb)
                results.append(res)
                cd["h4"] = {"spin_over_ta": point[0], "spin_over_ta_ci": aci, "a_verdict": va,
                            "ta_over_best_static": point[1], "ta_over_best_static_ci": bci, "b_verdict": vb,
                            "best_static_tail": point[2], "result": res}
                vrows.append(f"| hold {fmt_ns(h)}, quota {q}% | {point[0]:.2f} [{aci[0]:.2f}, {aci[1]:.2f}] ({va}) | "
                             f"{point[2]} | {point[1]:.2f} [{bci[0]:.2f}, {bci[1]:.2f}] ({vb}) | **{res}** |")
            for l in rows:
                rows[l].pop("_tail")
            data["cases"][case] = cd
            md += [f"## hold {fmt_ns(h)}, quota {str(q) + '%' if q else 'none (exploratory reference)'}", "",
                   "| Lock | Throughput (M ops/s) | p50 | p99 | p99.9 | Wait-weighted p99 | Jain | Worst-thread p99 | Runs with a starved thread | CPU used (cores) | Throttled periods | Throttled CPU-ms/s | Forced parks | Mean budget |",
                   "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
            for l, x in sorted(rows.items(), key=lambda kv: kv[1]["p999"]):
                md.append(f"| {l} | {x['thr_mean']/1e6:.3f} | {fmt_ns(x['p50'])} | {fmt_ns(x['p99'])} | {fmt_ns(x['p999'])} | "
                          f"{fmt_ns(x['wait_weighted_p99'])} | {x['jain']:.3f} | {fmt_ns(x['worst_thread_p99'])} | "
                          f"{x['starved_runs']}/{x['runs']} | "
                          f"{x['usage_cores']:.2f} | {x['throttled_periods_frac']:.0%} | {x['throttled_cpu_ms_per_s']:.0f} | "
                          f"{x['forced_frac']:.0%} | {fmt_ns(x['budget_mean_ns']) if l in ADAPTIVE else '–'} |")
            t = rows.get("ta")
            if t and t["ta_triggers"] is not None:
                md += [f"`ta` detector, mean per run over the process lifetime (incl. warm-up): {t['ta_triggers']:.0f} triggers "
                       f"({t['ta_events']:.0f} on a throttle event, the rest on usage ≥ 90% of quota), {t['ta_backoffs']:.1f} back-offs, "
                       f"peak hold {t['ta_hold_peak']:.1f} periods, park mode {t['ta_park_ms']:.0f} ms.", ""]
            md.append("")
    data["h4"] = {"met": results.count("met"), "not_met": results.count("not met"),
                  "inconclusive": results.count("inconclusive"), "verdict": overall(results)}
    md += ["## H4 (confirmatory)", "",
           "Per case: (a) p99.9(spin) / p99.9(ta) ≥ 2 **and** (b) p99.9(ta) ≤ 1.10 × the lowest static p99.9 under the same quota. "
           "Bounds combine per C1.", "",
           "| Case | (a) spin / ta [95% CI] | Lowest-p99.9 static | (b) ta / best static [95% CI] | Result |",
           "|---|---|---|---|---|"] + vrows + ["",
           f"**Verdict: H4 {data['h4']['verdict']}** ({data['h4']['met']} met, {data['h4']['not_met']} not met, "
           f"{data['h4']['inconclusive']} inconclusive of {len(results)} cases)."]
    write("e7", md, data)
    return data["h4"]


# ---- E8: steady sweep of the adaptive locks (exploratory) -------------------------

def analyze_e8():
    runs = load_runs("e8")
    locks = ADAPTIVE + ["park", "spin"]
    md, data = steady_table("e8", runs, "E8: adaptive locks on the steady grid (exploratory)",
                            "Generated by `scripts/analyze.py e8`. 3 runs per cell. T = 4 cells are the tuning set "
                            "(in-sample). Compared with E2 (a different session) below; park and spin are anchors "
                            "re-run here to show session drift.", locks=locks, best_table=False)
    e2 = json.loads((RES / "analysis" / "e2.json").read_text())
    md += ["## Against E2 (different session; exploratory)", "",
           "Throughput of each lock divided by the best static lock of E2 in the same cell; anchors show E8/E2 for the same lock.", "",
           "| Cell | E2 best static | " + " | ".join(ADAPTIVE) + " | park E8/E2 | spin E8/E2 |",
           "|---|---|" + "---|" * (len(ADAPTIVE) + 2)]
    comp = {}
    for key, stat in data.items():
        ref = e2.get(key)
        if not ref:
            continue
        sref = {l: v for l, v in ref.items() if l in static_family()}
        b = max(sref, key=lambda l: sref[l]["thr_mean"])
        comp[key] = {"e2_best": b, **{l: stat[l]["thr_mean"] / sref[b]["thr_mean"] for l in ADAPTIVE if l in stat},
                     "park_anchor": stat["park"]["thr_mean"] / ref["park"]["thr_mean"],
                     "spin_anchor": stat["spin"]["thr_mean"] / ref["spin"]["thr_mean"]}
        c = comp[key]
        md.append(f"| {key} | {b} | " + " | ".join(f"{c[l]:.2f}" for l in ADAPTIVE if l in c) +
                  f" | {c['park_anchor']:.2f} | {c['spin_anchor']:.2f} |")
    data["vs_e2"] = comp
    g = group(runs, "hold_ns", "threads", "lock")
    md += ["", "## Wake-up latency measured inside the lock (exploratory, RQ1)", "",
           "Mean of the in-lock samples (releaser's stamp before FUTEX_WAKE to the woken waiter's return), `ada`, "
           "averaged over runs. E1 medians for comparison: 2.7–5.7 µs at 20 µs–1 ms idle, 12–31 µs at 10 ms idle.", "",
           "| hold \\ T | " + " | ".join(str(t) for t in E2_T) + " |", "|---|" + "---|" * len(E2_T)]
    wake = {}
    for h in sorted({k[0] for k in g}):
        cells = []
        for t in E2_T:
            rs = g.get((h, t, "ada"), [])
            v = mean_of([r["result"]["lock_stats"]["wake_mean_ns"] for r in rs if r["result"]["lock_stats"]["wake_n"]])
            n = sum(r["result"]["lock_stats"]["wake_n"] for r in rs)
            wake[f"h{h}_t{t}"] = {"wake_mean_ns": v, "samples": n}
            cells.append(f"{fmt_ns(v)} (n={n})")
        md.append(f"| {fmt_ns(h)} | " + " | ".join(cells) + " |")
    data["in_lock_wake_ada"] = wake
    write("e8", md, data)


# ---- E9: SQLite through the LD_PRELOAD shim (exploratory) ---------------------

def analyze_e9():
    runs = load_runs("e9")
    g = group(runs, "threads", "lock")
    locks = ["native"] + static_family() + ADAPTIVE
    threads = sorted({k[0] for k in g})
    md = ["# E9: SQLite with one shared connection, glibc mutex vs futex-lab locks (exploratory)", "",
          "Generated by `scripts/analyze.py e9`. SQLite in serialized mode, one in-memory database and one connection shared "
          "by T threads; 90% point SELECT, 10% UPDATE; 2 s, 5 runs per cell, pinned. `native` = glibc's (recursive) mutex; "
          "the others run through `build/libflshim.so`. Latency = one bind+step+reset (includes the work inside SQLite). "
          "Every run passed SUM(v) == #UPDATEs.", ""]
    data = {}
    for t in threads:
        md += [f"## T={t}", "", "| Lock | Throughput (M ops/s) | vs native | p50 | p99 | p99.9 | Jain | CPU (cores) | Slow paths / op | Parks / op | Mean budget |",
               "|---|---|---|---|---|---|---|---|---|---|---|"]
        rows = {}
        for l in locks:
            rs = g.get((t, l))
            if not rs:
                continue
            pooled = stats.merge(run_hist("e9", r)[0] for r in rs)
            ops = sum(r["result"]["ops_measured"] for r in rs)
            ls = [r["result"]["lock_stats"] for r in rs]
            rows[l] = {"runs": len(rs), "thr_mean": stats.mean([r["result"]["throughput_ops_s"] for r in rs]),
                       "p50": stats.hist_quantile(pooled, 0.5), "p99": stats.hist_quantile(pooled, 0.99),
                       "p999": stats.hist_quantile(pooled, 0.999),
                       "jain": stats.mean([r["result"]["phases"][0]["jain"] for r in rs]),
                       "cpu_util": stats.mean([r["result"]["cpu_util"] for r in rs]),
                       "slow_per_op": sum(x["slow"] for x in ls) / ops if ops else float("nan"),
                       "parks_per_op": sum(x["parks"] for x in ls) / ops if ops else float("nan"),
                       "budget_mean_ns": mean_of([x["budget_mean_ns"] for x in ls]),
                       "counter_ok": all(r["result"]["counter_ok"] for r in rs)}
        data[f"t{t}"] = rows
        nat = rows["native"]["thr_mean"]
        for l, x in sorted(rows.items(), key=lambda kv: -kv[1]["thr_mean"]):
            native = l == "native"
            slow = "–" if native else f"{x['slow_per_op']:.2f}"
            parks = "–" if native else f"{x['parks_per_op']:.2f}"
            bud = fmt_ns(x["budget_mean_ns"]) if l in ADAPTIVE else "–"
            md.append(f"| {l} | {x['thr_mean']/1e6:.3f} | {x['thr_mean']/nat:.2f} | {fmt_ns(x['p50'])} | {fmt_ns(x['p99'])} | "
                      f"{fmt_ns(x['p999'])} | {x['jain']:.3f} | {x['cpu_util']:.2f} | {slow} | {parks} | {bud} |")
        md.append("")
    write("e9", md, data)


# ---- Revision 1 (prereg-v2, RESEARCH_PHASE.md section 5.11): E11-E17 ---------------
# Rules are those of section 5.11 D/E, section 6.1 and C1/C2; nothing here changes a
# threshold. Where the text is ambiguous the most literal reading is the verdict and the
# alternative is a sensitivity row (stated next to the table).

R1_BAND = (0.98, 1.02)           # H6 (ii)
R1_E6_WORKLOADS = [(sc, t) for sc in ("S1", "S2", "R1") for t in (8, 16)]


def r1_split(runs):
    """Split an experiment's runs into phase, steady, throttled and SQLite groups."""
    out = {"phase": [], "steady": [], "throttled": [], "sql": []}
    for r in runs:
        m = r["meta"]
        if m.get("app") == "sqlite":
            out["sql"].append(r)
        elif "schedule" in m:
            out["phase"].append(r)
        elif "quota_pct" in m:
            out["throttled"].append(r)
        else:
            out["steady"].append(r)
    return out


def r1_rep_sorted(rs):
    return sorted(rs, key=lambda r: r["meta"]["rep"])


def r1_quartiles(v):
    v = sorted(x for x in v if x == x)
    if not v:
        return float("nan"), float("nan"), float("nan")
    return (stats.quantile_sorted(v, 0.25), stats.quantile_sorted(v, 0.5), stats.quantile_sorted(v, 0.75))


def r1_cell(exp, rs, phases_of=span_phases):
    """Descriptive row for one lock in one cell (runs rs), over the harness phases phases_of(r)."""
    rs = r1_rep_sorted(rs)
    thr, hists, ex = [], [], []
    for r in rs:
        ph = phases_of(r)
        res = r["result"]["phases"]
        thr.append(sum(res[i]["ops"] for i in ph) / sum(res[i]["duration_ms"] / 1e3 for i in ph))
        h = run_hist(exp, r)
        hists.append(stats.merge(h.get(i, {}) for i in ph))
        ex.append(run_extras(r, ph))
    pooled = stats.merge(hists)
    row = {"runs": len(rs), "thr": thr, "hists": hists, "thr_mean": stats.mean(thr),
           "cpu_cores": mean_of([e["cpu_util"] for e in ex]),
           "p50": stats.hist_quantile(pooled, 0.5), "p99": stats.hist_quantile(pooled, 0.99),
           "p999": stats.hist_quantile(pooled, 0.999),
           "ww_p99": stats.weighted_quantile(pooled, 0.99),
           "worst_thread_p99": median_of([e["worst_thread_p99"] for e in ex]),
           "starved_runs": sum(e["starved"] for e in ex), "jain": mean_of([e["jain"] for e in ex])}
    row["thr_per_core_s"] = row["thr_mean"] / row["cpu_cores"] if row["cpu_cores"] else float("nan")
    for name, q in (("p50", 0.5), ("p99", 0.99), ("p999", 0.999)):
        a, b, c = r1_quartiles([stats.hist_quantile(h, q) for h in hists])
        row["run_" + name] = {"q25": a, "median": b, "q75": c}
    ls = [r["result"]["lock_stats"] for r in rs]
    slow = sum(x.get("slow", 0) for x in ls)
    row["slow"] = slow
    row["capped"] = sum(x.get("capped", 0) for x in ls)
    row["capped_share"] = row["capped"] / slow if slow else float("nan")
    row["parks_per_slow"] = sum(x.get("parks", 0) for x in ls) / slow if slow else float("nan")
    row["forced_frac"] = mean_of([e["forced_frac"] for e in ex])
    row["budget_mean_ns"] = mean_of([e["budget_mean_ns"] for e in ex])
    row["_ex"] = ex
    return row


def r1_pub(row):
    """JSON-friendly copy of a cell row (drops per-run histograms)."""
    return {k: v for k, v in row.items() if k not in ("hists", "_ex")}


def r1_ratio(num, den):
    """Ratio of mean throughputs with a 2,000-resample bootstrap over runs (independent per lock)."""
    def ev(idx):
        return stats.mean([num[i] for i in idx["n"]]) / stats.mean([den[i] for i in idx["d"]])
    point, reps = boot_eval(ev, {"n": len(num), "d": len(den)})
    return point, stats.percentile_interval(reps)


def r1_band_verdict(point, ci, lo=R1_BAND[0], hi=R1_BAND[1]):
    """Band rule for H6 (ii): the point estimate decides; an interval that contains a violated
    (or the nearest) bound makes it inconclusive."""
    if lo <= point <= hi:
        return "met" if ci[0] >= lo and ci[1] <= hi else "inconclusive"
    if point < lo:
        return "not met" if ci[1] < lo else "inconclusive"
    return "not met" if ci[0] > hi else "inconclusive"


def r1_hyp_verdict(parts):
    """Combine the parts of a hypothesis (each 'met' / 'not met' / 'inconclusive'): supported if all
    met; partially supported if some but not all met; refuted if all not met; else inconclusive."""
    return overall(parts)


def r1_fmt_row(l, x, extra=""):
    return (f"| {l} | {x['thr_mean']/1e6:.3f} | {x['thr_per_core_s']/1e6:.3f} | {x['cpu_cores']:.2f} | "
            f"{fmt_ns(x['p50'])} | {fmt_ns(x['p99'])} | {fmt_ns(x['p999'])} | "
            f"{fmt_ns(x['run_p999']['median'])} ({fmt_ns(x['run_p999']['q25'])}–{fmt_ns(x['run_p999']['q75'])}) | "
            f"{fmt_ns(x['ww_p99'])} | {fmt_ns(x['worst_thread_p99'])} | {x['starved_runs']}/{x['runs']} |{extra}")


R1_HEAD = ("| Lock | Throughput (M ops/s) | Throughput per core-second (M) | CPU (cores) | p50 | p99 | p99.9 (pooled) | "
           "p99.9 per run: median (IQR) | Wait-weighted p99 | Worst-thread p99 (median run) | Starved runs |")
R1_SEP = "|---|---|---|---|---|---|---|---|---|---|---|"


def r1_table(md, rows, order, extra_head="", extra=None):
    md += [R1_HEAD + extra_head, R1_SEP + ("---|" * extra_head.count("|") if extra_head else "")]
    for l in order:
        if l in rows:
            md.append(r1_fmt_row(l, rows[l], extra(l, rows[l]) if extra else ""))
    md.append("")


def r1_heldout(thr, candidates, evals, key=None):
    """Held-out view: choose the best of `candidates` on runs 0-4 (highest mean throughput), then
    evaluate each lock in `evals` against that choice on runs 5-9. Needs 10 runs per lock."""
    if any(len(thr[l]) < 10 for l in list(candidates) + list(evals)):
        return None
    sel = max(candidates, key=lambda l: stats.mean(thr[l][:5]))
    return {"selected_on_runs_0_4": sel,
            "ratios_runs_5_9": {a: stats.mean(thr[a][5:10]) / stats.mean(thr[sel][5:10]) for a in evals}}


# ---- E11 / H5 -------------------------------------------------------------------------

def analyze_e11():
    runs = load_runs("e11")
    sp = r1_split(runs)
    locks = ["spin", "stp:9450", "stp:37850", "stpb:9450", "stpb:37850", "ada", "ada-bo"]
    md = ["# E11: spin-loop confound (H5)", "",
          "Generated by `scripts/analyze.py e11` under `prereg-v2` (RESEARCH_PHASE.md 5.11). One session, seven locks interleaved. "
          "S1 at T = 8, 16 (10 runs each); steady hold 100 ns and 1 µs at T = 16 (5 runs each). Span = whole run minus "
          "transition windows. Intervals: bootstrap over runs (2,000 resamples), runs resampled independently per lock.", ""]
    data = {"cells": {}}

    gp = group(sp["phase"], "threads", "lock")
    gs = group(sp["steady"], "hold_ns", "lock")
    cells = {}
    for t in (8, 16):
        cells[f"S1_t{t}"] = {l: r1_cell("e11", gp[(t, l)]) for l in locks if (t, l) in gp}
    for h in (100, 1000):
        cells[f"steady_h{h}_t16"] = {l: r1_cell("e11", gs[(h, l)]) for l in locks if (h, l) in gs}
    # H5 cell: the two 100 ns logical phases (0 and 2) of S1 at T = 16, taken together
    def ph100(r):
        lm = r["meta"]["logical_phases"]
        return [i for i, L in enumerate(lm) if L in (0, 2)]

    def ph_one(L):
        return lambda r: [r["meta"]["logical_phases"].index(L)]

    h5cells = {"both_100ns_phases": ph100, "phase0_only": ph_one(0), "phase2_only": ph_one(2)}
    h5 = {}
    for name, fn in h5cells.items():
        a = r1_cell("e11", gp[(16, "stpb:37850")], fn)
        b = r1_cell("e11", gp[(16, "spin")], fn)
        point, ci = r1_ratio(a["thr"], b["thr"])
        h5[name] = {"stpb37850_over_spin": point, "ci": ci, "result": verdict(point, 0.95, ci),
                    "thr_stpb": a["thr_mean"], "thr_spin": b["thr_mean"]}
    res = h5["both_100ns_phases"]["result"]
    h5v = {"met": "SUPPORTED", "not met": "REFUTED", "inconclusive": "INCONCLUSIVE"}[res]
    data["h5"] = {"verdict": h5v, "threshold": 0.95, **h5}

    md += ["## H5 (confirmatory)", "",
           "*In the 100 ns phases of S1 at T = 16, `stpb:37850` reaches ≥ 0.95 × the throughput of `spin`.* "
           "Primary reading (literal): both 100 ns phases (phases 0 and 2, transition windows excluded) pooled as one span; "
           "throughput per run = ops in span / span time. The per-phase rows are sensitivity rows, not the verdict.", "",
           "| Span | stpb:37850 (M ops/s) | spin (M ops/s) | Ratio [95% CI] | Rule result |", "|---|---|---|---|---|"]
    for name, x in h5.items():
        md.append(f"| {name}{' (primary)' if name == 'both_100ns_phases' else ''} | {x['thr_stpb']/1e6:.3f} | {x['thr_spin']/1e6:.3f} | "
                  f"{x['stpb37850_over_spin']:.3f} [{x['ci'][0]:.3f}, {x['ci'][1]:.3f}] | {x['result']} |")
    md += ["", f"**Verdict: H5 {h5v}.**", ""]

    for cname, rows in cells.items():
        md += [f"## {cname}", ""]
        r1_table(md, rows, locks)
        data["cells"][cname] = {l: r1_pub(x) for l, x in rows.items()}
    # the H5 spans for every lock (descriptive)
    md += ["## S1 T=16, both 100 ns phases, all locks (descriptive)", ""]
    sp100 = {l: r1_cell("e11", gp[(16, l)], ph100) for l in locks if (16, l) in gp}
    r1_table(md, sp100, locks)
    data["cells"]["S1_t16_100ns_phases"] = {l: r1_pub(x) for l, x in sp100.items()}
    # budgets / forced parks for adaptive locks
    md += ["Adaptive locks: mean spin budget and share of slow paths that ended in a forced park (exploratory).", "",
           "| Cell | Lock | Mean budget | Forced parks |", "|---|---|---|---|"]
    for cname, rows in cells.items():
        for l in ("ada", "ada-bo"):
            if l in rows:
                md.append(f"| {cname} | {l} | {fmt_ns(rows[l]['budget_mean_ns'])} | {rows[l]['forced_frac']:.1%} |")
    write("e11", md, data)
    return data["h5"]


# ---- E12 / H6 -------------------------------------------------------------------------

def analyze_e12():
    runs = load_runs("e12")
    sp = r1_split(runs)
    locks = ["ada-b1", "ada", "ada-ocap", "ada-ocap-bo", "stp:37850", "stp:2350"]
    md = ["# E12: Policy A ablation (H6)", "",
          "Generated by `scripts/analyze.py e12` under `prereg-v2` (5.11). Six locks interleaved in one session. Six E6 workloads "
          "(10 runs), steady T = 32 at four holds (5 runs), SQLite through the shim at T = 16, 32 (5 runs). "
          "`ada` = frozen Policy A (β = 8); `ada-ocap` adds the oversubscription cap (2,350 ns); `-bo` adds the back-off spin loop.", ""]
    data = {"e6_workloads": {}, "steady_t32": {}, "sqlite": {}}
    gp = group(sp["phase"], "schedule", "threads", "lock")
    gs = group(sp["steady"], "hold_ns", "lock")
    gq = group(sp["sql"], "threads", "lock")

    # ---- part (ii): the six E6 workloads
    ii_rows, ii_status = [], []
    held = {}
    cells = {}
    for sc, t in R1_E6_WORKLOADS:
        cells[(sc, t)] = {l: r1_cell("e12", gp[(sc, t, l)]) for l in locks if (sc, t, l) in gp}
    for (sc, t), rows in cells.items():
        a, b = rows["ada-ocap"], rows["ada"]
        point, ci = r1_ratio(a["thr"], b["thr"])
        st = r1_band_verdict(point, ci)
        ii_status.append(st)
        ii_rows.append(f"| {sc} T={t} | {a['thr_mean']/1e6:.3f} | {b['thr_mean']/1e6:.3f} | {point:.3f} [{ci[0]:.3f}, {ci[1]:.3f}] | {st} |")
        data["e6_workloads"][f"{sc}_t{t}"] = {"ocap_over_ada": point, "ci": ci, "result": st,
                                              "locks": {l: r1_pub(x) for l, x in rows.items()}}
        thr = {l: rows[l]["thr"] for l in rows}
        held[f"{sc}_t{t}"] = r1_heldout(thr, ["stp:2350", "stp:37850"], ["ada", "ada-ocap", "ada-ocap-bo"])
    part_ii = combine(*ii_status) if all(s in ("met", "not met", "inconclusive") for s in ii_status) else "inconclusive"

    # ---- part (i): four steady T = 32 cells
    i_rows, i_status = [], []
    for h in (100, 1000, 10000, 50000):
        rows = {l: r1_cell("e12", gs[(h, l)]) for l in locks if (h, l) in gs}
        o = rows["ada-ocap"]["thr"]
        s2, s3 = rows["stp:2350"]["thr"], rows["stp:37850"]["thr"]

        def ev(idx, o=o, s2=s2, s3=s3):
            return (stats.mean([o[i] for i in idx["o"]]) /
                    max(stats.mean([s2[i] for i in idx["a"]]), stats.mean([s3[i] for i in idx["b"]])))
        point, reps = boot_eval(ev, {"o": len(o), "a": len(s2), "b": len(s3)})
        ci = stats.percentile_interval(reps)
        st = verdict(point, 0.95, ci)
        i_status.append(st)
        best = "stp:2350" if rows["stp:2350"]["thr_mean"] >= rows["stp:37850"]["thr_mean"] else "stp:37850"
        i_rows.append(f"| hold {fmt_ns(h)} | {rows['ada-ocap']['thr_mean']/1e6:.3f} | {best} ({rows[best]['thr_mean']/1e6:.3f}) | "
                      f"{point:.3f} [{ci[0]:.3f}, {ci[1]:.3f}] | {st} |")
        data["steady_t32"][f"h{h}"] = {"ocap_over_best_fixed": point, "ci": ci, "best_fixed": best, "result": st,
                                       "locks": {l: r1_pub(x) for l, x in rows.items()}}
    part_i = combine(*i_status)

    verdict_all = r1_hyp_verdict([part_i, part_ii])
    # literal-reading alternative: supported if both hold, partially if exactly one 'holds'
    # (inconclusive counts as not holding), refuted if neither holds
    holds = [part_i == "met", part_ii == "met"]
    literal = "SUPPORTED" if all(holds) else "PARTIALLY SUPPORTED" if any(holds) else "REFUTED"
    data["h6"] = {"part_i": part_i, "part_ii": part_ii, "verdict": verdict_all, "verdict_literal_alt": literal,
                  "part_i_cells": i_status, "part_ii_cells": ii_status}

    md += ["## H6 (confirmatory)", "",
           "*(i) On the four steady T = 32 cells, `ada-ocap` reaches ≥ 0.95 × the best of {`stp:2350`, `stp:37850`} in every cell; "
           "and (ii) on the six E6 workloads its throughput is within 0.98-1.02 × that of plain `ada`.* "
           "The best fixed lock is recomputed in each bootstrap resample. Part rule: C1 (met in every cell / not met if any cell is "
           "not met / inconclusive otherwise). Cell rule for (ii): point estimate in [0.98, 1.02] and interval inside the band = met; "
           "point outside and interval entirely outside the violated bound = not met; otherwise inconclusive.", "",
           "### Part (i): steady T = 32", "",
           "| Cell | ada-ocap (M ops/s) | Best fixed (M ops/s) | Ratio [95% CI] | Cell result (threshold 0.95) |", "|---|---|---|---|---|"]
    md += i_rows + ["", f"Part (i): **{part_i}**", "", "### Part (ii): six E6 workloads", "",
                    "| Workload | ada-ocap (M ops/s) | ada (M ops/s) | Ratio [95% CI] | Cell result (band 0.98-1.02) |", "|---|---|---|---|---|"]
    md += ii_rows + ["", f"Part (ii): **{part_ii}**", "",
                     f"**Verdict: H6 {verdict_all}** (part (i) {part_i}, part (ii) {part_ii}). "
                     f"Alternative literal reading (\"supported if both hold, partially if exactly one holds, refuted if neither holds\", "
                     f"with 'inconclusive' counting as not holding): {literal}.", ""]

    # ---- descriptive tables
    for (sc, t), rows in cells.items():
        md += [f"## {sc}, T={t}", ""]
        def extra(l, x):
            return f" {x['capped_share']:.2%} |" if "ocap" in l else " – |"
        r1_table(md, rows, locks, " Slow paths capped |", extra)
        if held[f"{sc}_t{t}"]:
            h_ = held[f"{sc}_t{t}"]
            md.append(f"Held-out view (exploratory): best of {{stp:2350, stp:37850}} chosen on runs 0-4 = {h_['selected_on_runs_0_4']}; "
                      "throughput ratios on runs 5-9: " + ", ".join(f"{a} {v:.3f}" for a, v in h_["ratios_runs_5_9"].items()) + ".")
            md.append("")
        data["e6_workloads"][f"{sc}_t{t}"]["held_out"] = held[f"{sc}_t{t}"]
    for h in (100, 1000, 10000, 50000):
        md += [f"## Steady T=32, hold {fmt_ns(h)}", ""]
        rows = {l: r1_cell("e12", gs[(h, l)]) for l in locks if (h, l) in gs}
        def extra(l, x):
            return f" {x['capped_share']:.2%} |" if "ocap" in l else " – |"
        r1_table(md, rows, locks, " Slow paths capped |", extra)

    # ---- SQLite (exploratory)
    md += ["## SQLite through the shim (exploratory)", "",
           "Latency = one bind+step+reset. The shim's `lock_stats` has no `capped` counter, so the cap's activity is not measured here.", ""]
    for t in (16, 32):
        md += [f"### T={t}", ""]
        rows = {}
        for l in locks:
            rs = gq.get((t, l))
            if not rs:
                continue
            rs = r1_rep_sorted(rs)
            hists = [run_hist("e12", r)[0] for r in rs]
            pooled = stats.merge(hists)
            thr = [r["result"]["throughput_ops_s"] for r in rs]
            cpu = mean_of([r["result"]["cpu_util"] for r in rs])
            a, b, c = r1_quartiles([stats.hist_quantile(h, 0.999) for h in hists])
            rows[l] = {"thr": thr, "thr_mean": stats.mean(thr), "cpu_cores": cpu,
                       "thr_per_core_s": stats.mean(thr) / cpu if cpu else float("nan"),
                       "p50": stats.hist_quantile(pooled, 0.5), "p99": stats.hist_quantile(pooled, 0.99),
                       "p999": stats.hist_quantile(pooled, 0.999), "ww_p99": stats.weighted_quantile(pooled, 0.99),
                       "run_p999": {"q25": a, "median": b, "q75": c},
                       "counter_ok": all(r["result"]["counter_ok"] for r in rs), "runs": len(rs)}
        md += ["| Lock | Throughput (M ops/s) | per core-second (M) | CPU (cores) | p50 | p99 | p99.9 (pooled) | p99.9 per run: median (IQR) | Wait-weighted p99 |",
               "|---|---|---|---|---|---|---|---|---|"]
        for l, x in rows.items():
            md.append(f"| {l} | {x['thr_mean']/1e6:.3f} | {x['thr_per_core_s']/1e6:.3f} | {x['cpu_cores']:.2f} | {fmt_ns(x['p50'])} | "
                      f"{fmt_ns(x['p99'])} | {fmt_ns(x['p999'])} | {fmt_ns(x['run_p999']['median'])} "
                      f"({fmt_ns(x['run_p999']['q25'])}–{fmt_ns(x['run_p999']['q75'])}) | {fmt_ns(x['ww_p99'])} |")
        md.append("")
        data["sqlite"][f"t{t}"] = {l: {k: v for k, v in x.items() if k != "thr"} for l, x in rows.items()}
    write("e12", md, data)
    return data["h6"]


# ---- E13 / H7 -------------------------------------------------------------------------

def analyze_e13():
    runs = load_runs("e13")
    sp = r1_split(runs)
    locks = ["ticket:0", "ticket:4750", "park", "stp:37850"]
    md = ["# E13: fair FIFO baseline (H7)", "",
          "Generated by `scripts/analyze.py e13` under `prereg-v2` (5.11). Four locks interleaved. Six E6 workloads (10 runs) and the "
          "E7 case hold 10 µs, T = 16, quota none (5 runs) / 400% / 200% (10 runs), period 100 ms. "
          "Starved = in some non-transition phase an active thread completed zero acquisitions (`scripts/analyze.py` definition).", ""]
    data = {"cells": {}}
    gp = group(sp["phase"], "schedule", "threads", "lock")
    gt = group(sp["throttled"], "quota_pct", "lock")
    cells = {}
    for sc, t in R1_E6_WORKLOADS:
        cells[f"{sc}_t{t}"] = {l: r1_cell("e13", gp[(sc, t, l)]) for l in locks if (sc, t, l) in gp}
    for q in (None, 400, 200):
        cells[f"E7_hold10us_q{q if q else 'none'}"] = {l: r1_cell("e13", gt[(q, l)], lambda r: [0]) for l in locks if (q, l) in gt}
    counts = {}
    for cname, rows in cells.items():
        for l in ("ticket:0", "ticket:4750"):
            counts.setdefault(l, {})[cname] = (rows[l]["starved_runs"], rows[l]["runs"])
    zero = all(c[0] == 0 for l in counts for c in counts[l].values())
    h7v = "SUPPORTED" if zero else "REFUTED"
    data["h7"] = {"verdict": h7v, "starved_runs": {l: {c: list(v) for c, v in d.items()} for l, d in counts.items()}}
    md += ["## H7 (confirmatory)", "",
           "*`ticket:0` and `ticket:4750` have zero runs with a starved thread on every E13 workload.* No interval applies; the verdict is the count.", "",
           "| Workload | ticket:0 starved runs | ticket:4750 starved runs | park | stp:37850 |", "|---|---|---|---|---|"]
    for cname, rows in cells.items():
        md.append(f"| {cname} | " + " | ".join(f"{rows[l]['starved_runs']}/{rows[l]['runs']}" if l in rows else "–" for l in locks) + " |")
    md += ["", f"**Verdict: H7 {h7v}.**", ""]
    for cname, rows in cells.items():
        md += [f"## {cname}", ""]
        r1_table(md, rows, locks)
        data["cells"][cname] = {l: r1_pub(x) for l, x in rows.items()}
        thr = {l: rows[l]["thr"] for l in rows}
        ho = r1_heldout(thr, ["park", "stp:37850"], ["ticket:0", "ticket:4750"])
        if ho and not cname.startswith("E7"):
            md.append(f"Held-out view (exploratory): best anchor on runs 0-4 = {ho['selected_on_runs_0_4']}; throughput ratios on runs 5-9: "
                      + ", ".join(f"{a} {v:.3f}" for a, v in ho["ratios_runs_5_9"].items()) + ".")
            md.append("")
            data["cells"][cname]["_held_out"] = ho
    write("e13", md, data)
    return data["h7"]


# ---- E14 / H8 -------------------------------------------------------------------------

def analyze_e14():
    runs = load_runs("e14")
    sp = r1_split(runs)
    locks = ["ta2", "ta", "park", "stp:37850", "spin"]
    S3 = ["park", "stp:37850", "spin"]
    g = group(sp["throttled"], "hold_ns", "quota_pct", "lock")
    md = ["# E14: throttle detector v2 (H8)", "",
          "Generated by `scripts/analyze.py e14` under `prereg-v2` (5.11). Five locks interleaved; steady T = 16, think 1 µs, 2 s, one systemd scope per run "
          "(`CPUQuota`, period 100 ms). Intervals: bootstrap over runs (2,000), the minimum over the static locks {park, stp:37850, spin} "
          "recomputed in each resample (C2).", ""]
    data = {"cases": {}}
    case_res, vrows, detail = [], [], []
    for h in (1000, 10000):
        for q in (200, 400, None):
            rows = {l: r1_cell("e14", g[(h, q, l)], lambda r: [0]) for l in locks if (h, q, l) in g}
            tails = {l: stats.TailSet([run_hist("e14", r)[0] for r in r1_rep_sorted(g[(h, q, l)])], 0.999) for l in rows}
            case = f"hold{h}_q{q if q else 'none'}"
            cd = {"hold_ns": h, "quota_pct": q, "locks": {l: r1_pub(x) for l, x in rows.items()}}
            # detector counters and throttling per lock
            for l, x in rows.items():
                rs = r1_rep_sorted(g[(h, q, l)])
                cg = [r["result"].get("cgroup") for r in rs]
                cd["locks"][l]["throttled_periods_frac"] = mean_of([c["nr_throttled"] / c["nr_periods"] for c in cg if c and c["nr_periods"]])
                cd["locks"][l]["throttled_runs"] = sum(1 for c in cg if c and c["nr_throttled"] > 0)
                ta = [r["result"]["lock_report"]["ta"] for r in rs if r["result"].get("lock_report") and "ta" in r["result"]["lock_report"]]
                if ta:
                    cd["locks"][l]["ta"] = {k: mean_of([x_[k] for x_ in ta]) for k in
                                            ("triggers", "imminent", "throttle_events", "backoffs", "hold_peak", "park_ms", "helper_cpu_ms")}
            if q is not None:
                comp = ["ta2"] + S3

                def ev(idx):
                    p = {l: tails[l].quantile(idx[l], 0.999) for l in comp}
                    return p["spin"] / p["ta2"], p["ta2"] / min(p[s_] for s_ in S3), min(S3, key=lambda s_: p[s_])
                point, reps = boot_eval(ev, {l: rows[l]["runs"] for l in comp})
                aci = stats.percentile_interval([r_[0] for r_ in reps])
                bci = stats.percentile_interval([r_[1] for r_ in reps])
                va, vb = verdict(point[0], 2.0, aci), verdict(point[1], 1.10, bci, higher_is_support=False)
                res = combine(va, vb)
                case_res.append(res)
                cd["h4_bounds"] = {"spin_over_ta2": point[0], "spin_over_ta2_ci": aci, "a_verdict": va,
                                   "ta2_over_best_static": point[1], "ta2_over_best_static_ci": bci, "b_verdict": vb,
                                   "best_static": point[2], "result": res}
                vrows.append(f"| hold {fmt_ns(h)}, quota {q}% | {point[0]:.2f} [{aci[0]:.2f}, {aci[1]:.2f}] ({va}) | {point[2]} | "
                             f"{point[1]:.2f} [{bci[0]:.2f}, {bci[1]:.2f}] ({vb}) | **{res}** |")
            data["cases"][case] = cd
            detail.append((case, h, q, rows, cd))

    nm, nn, ni = case_res.count("met"), case_res.count("not met"), case_res.count("inconclusive")
    part_a = "met" if nm >= 3 else "not met" if nm + ni < 3 else "inconclusive"

    # conjunct (b): hold 10 us, quota 400%, ta2 runs with no throttling in the measured window
    rs = r1_rep_sorted(g[(10000, 400, "ta2")])
    brun = []
    for r in rs:
        cg = r["result"].get("cgroup") or {}
        ta = r["result"]["lock_report"]["ta"]
        brun.append({"run": r["run_id"], "nr_throttled": cg.get("nr_throttled"), "park_ms": ta["park_ms"],
                     "helper_cpu_ms": ta["helper_cpu_ms"], "triggers": ta["triggers"], "imminent": ta["imminent"],
                     "duration_ms": r["result"]["duration_ms"]})
    unthr = [x for x in brun if x["nr_throttled"] == 0]
    if not unthr:
        part_b = "untestable"
    else:
        part_b = "met" if all(x["park_ms"] == 0 for x in unthr) else "not met"
    sens = {"mean_park_ms_all_runs": mean_of([x["park_ms"] for x in brun]),
            "mean_park_ms_unthrottled": mean_of([x["park_ms"] for x in unthr]) if unthr else None,
            "unthrottled_runs": len(unthr), "runs": len(brun),
            "max_park_frac_unthrottled": max([x["park_ms"] / x["duration_ms"] for x in unthr], default=None),
            "frac_unthrottled_runs_park_le_1pct": (sum(1 for x in unthr if x["park_ms"] / x["duration_ms"] <= 0.01) / len(unthr)) if unthr else None}
    if part_b == "untestable":
        v8 = {"met": "SUPPORTED (decided on (a); (b) untestable)", "not met": "REFUTED (decided on (a); (b) untestable)",
              "inconclusive": "INCONCLUSIVE ((a) inconclusive; (b) untestable)"}[part_a]
    else:
        v8 = overall([part_a, part_b])
    data["h8"] = {"verdict": v8, "part_a": part_a, "cases_met": nm, "cases_not_met": nn, "cases_inconclusive": ni,
                  "case_results": case_res, "part_b": part_b, "part_b_runs": brun, "part_b_sensitivity": sens}

    md += ["## H8 (confirmatory)", "",
           "*(a) `ta2` meets both H4 bounds in ≥ 3 of the 4 throttled cases; and (b) in the hold 10 µs / quota 400% case, `ta2` spends 0 ms in "
           "park mode in every run in which the group is never throttled.* H4 bounds: (1) p99.9(`spin`) / p99.9(`ta2`) ≥ 2; (2) p99.9(`ta2`) ≤ 1.10 × "
           "the lowest p99.9 among {park, stp:37850, spin} in E14. Bounds combine per C1; the case count uses cases whose result is `met`.", "",
           "| Case | (1) spin / ta2 [95% CI] | Lowest-p99.9 static | (2) ta2 / best static [95% CI] | Result |", "|---|---|---|---|---|"]
    md += vrows + ["", f"Part (a): {nm} met, {nn} not met, {ni} inconclusive of 4 → **{part_a}**.", "",
                   "### Part (b)", "",
                   "Literal reading: for each `ta2` run of the hold 10 µs / quota 400% case with `nr_throttled` = 0 over the measured window "
                   "(cgroup counters around the measured window), `park_ms` must be 0. `park_ms` is counted over the lock's lifetime "
                   "(including warm-up), so a throttle event in the warm-up could make it non-zero in a run unthrottled in the window (INFERENCE: the "
                   "two windows differ).", "",
                   "| Run | nr_throttled (window) | park_ms (lifetime) | triggers | imminent | helper_cpu_ms |", "|---|---|---|---|---|---|"]
    for x in brun:
        md.append(f"| {x['run']} | {x['nr_throttled']} | {x['park_ms']} | {x['triggers']} | {x['imminent']} | {x['helper_cpu_ms']} |")
    md += ["", f"Unthrottled runs: {len(unthr)} of {len(brun)} → part (b): **{part_b}**.", "",
           f"Sensitivity rows (not the verdict): mean `park_ms` over all runs {sens['mean_park_ms_all_runs']:.1f} ms; over unthrottled runs "
           f"{'n/a' if sens['mean_park_ms_unthrottled'] is None else format(sens['mean_park_ms_unthrottled'], '.1f')} ms; "
           f"largest park share of run duration among unthrottled runs "
           f"{'n/a' if sens['max_park_frac_unthrottled'] is None else format(sens['max_park_frac_unthrottled'], '.1%')}.", "",
           f"**Verdict: H8 {v8}.**", ""]
    for case, h, q, rows, cd in detail:
        md += [f"## hold {fmt_ns(h)}, quota {str(q) + '%' if q else 'none (exploratory reference)'}", ""]
        def extra(l, x, cd=cd):
            c = cd["locks"][l]
            tp = c.get("throttled_periods_frac")
            return f" {'–' if tp != tp else format(tp, '.0%')} | {c['throttled_runs']}/{x['runs']} |"
        r1_table(md, rows, locks, " Throttled periods | Runs with a throttle |", extra)
        tl = [(l, cd["locks"][l]["ta"]) for l in ("ta2", "ta") if "ta" in cd["locks"].get(l, {})]
        if tl:
            md += ["Detector counters, mean per run (lifetime incl. warm-up):", "",
                   "| Lock | Triggers | Imminent | Throttle events | Back-offs | Peak hold | Park mode (ms) | Helper CPU (ms) |", "|---|---|---|---|---|---|---|---|"]
            for l, t_ in tl:
                md.append(f"| {l} | {t_['triggers']:.0f} | {t_['imminent']:.0f} | {t_['throttle_events']:.1f} | {t_['backoffs']:.1f} | "
                          f"{t_['hold_peak']:.1f} | {t_['park_ms']:.0f} | {t_['helper_cpu_ms']:.1f} |")
            md.append("")
        if q is not None and all(l in rows for l in S3) and all(len(rows[l]["thr"]) >= 10 for l in S3 + ["ta2"]):
            def p999(l, sl):
                return stats.pooled_quantile(rows[l]["hists"][sl], 0.999)
            sel = min(S3, key=lambda l: p999(l, slice(0, 5)))
            ho = p999("ta2", slice(5, 10)) / p999(sel, slice(5, 10))
            md.append(f"Held-out view (exploratory): lowest-p99.9 static on runs 0-4 = {sel}; ta2 p99.9 / {sel} p99.9 on runs 5-9 = {ho:.2f}.")
            md.append("")
            cd["held_out"] = {"selected_on_runs_0_4": sel, "ta2_over_selected_runs_5_9": ho}
    write("e14", md, data)
    return data["h8"]


def _not_run(exp, title, why):
    write(exp, [f"# {exp.upper()}: {title}", "", f"**NOT RUN.** {why}", "",
                "No verdict is given and no data exists for this experiment."],
          {"status": "NOT RUN", "reason": why})


def analyze_e15():
    """Exploratory (prereg-v2 5.11 C): the 12 unloaded E1 conditions with every cpuidle state
    whose exit latency is above 1 us disabled, compared with E1. No hypothesis, no verdict."""
    rows = wake_rows("e15")
    base = {k: v for k, v in wake_rows("e1").items() if not v["load"]}
    if set(rows) != set(base):
        raise SystemExit(f"e15 conditions differ from unloaded E1: {sorted(set(rows) ^ set(base))}")
    e1_args = {r["meta"]["condition"]: r["args"] for r in load_runs("e1")}
    e15_runs = load_runs("e15")
    same_args = all(r["args"] == e1_args[r["meta"]["condition"]] for r in e15_runs)

    env = {}
    for exp in ("e1", "e15"):
        s = json.loads(sorted((RES / exp).glob("session-*.json"))[0].read_text())
        m = s["manifest_start"]
        env[exp] = {"session": s["session"], "commit": s["commit"], "kernel": m["kernel"],
                    "cpufreq": m["cpufreq"], "cpuidle_states": m["cpuidle_states"]}
    off = [st["name"] for st in env["e15"]["cpuidle_states"] if st["disabled"] == "1"]
    deep = sum(st["entries"] for r in e15_runs for st in r["result"]["sleeper_cpuidle"]
               if st["state"] in off)

    cmp = {}
    for cid, r in rows.items():
        b = base[cid]
        cmp[cid] = {"median_ratio": r["median_ns"] / b["median_ns"],
                    "median_ratio_ci": (r["median_ci"][0] / b["median_ci"][1],
                                        r["median_ci"][1] / b["median_ci"][0]),
                    "p99_ratio": r["p99"] / b["p99"], "p999_ratio": r["p999"] / b["p999"]}
    lower = sorted(c for c, x in cmp.items() if x["median_ratio_ci"][1] < 1)
    higher = sorted(c for c, x in cmp.items() if x["median_ratio_ci"][0] > 1)
    sp = {}
    for name, rr in (("e1", base), ("e15", rows)):
        fast, slow, ratio, ci = spread(rr)
        sp[name] = {"fastest": fast, "slowest": slow, "ratio": ratio, "ci": ci}

    order = {"smt-sibling": 0, "other-core": 1, "same-cpu": 2}
    idle_txt = lambda r: ", ".join(f"{k} {v:.0%}" for k, v in r["idle_share"].items() if v >= 0.01)
    states = lambda e: ", ".join(f"{st['name']} {st['latency_us']} µs{' (off)' if st['disabled'] == '1' else ''}"
                                 for st in env[e]["cpuidle_states"])
    md = ["# E15: idle-state sensitivity (exploratory)", "",
          "Generated by `scripts/analyze.py e15`. **Exploratory** (prereg-v2 §5.11 C): no hypothesis and no verdict.",
          "The 12 unloaded E1 conditions, 3 runs each, with every cpuidle state whose exit latency is above 1 µs",
          "disabled on all CPUs (`scripts/revision1_root.sh e15`). Pooled over runs; medians with distribution-free",
          "95% intervals, as E1. E15/E1 interval = (E15 low / E1 high, E15 high / E1 low), the H1 construction.", "",
          "## Setup", "",
          f"- E15 session `{env['e15']['session']}`, commit `{env['e15']['commit'][:7]}`, kernel `{env['e15']['kernel']}`, "
          f"governor {env['e15']['cpufreq']['governor'][0]}, EPP {env['e15']['cpufreq']['epp'][0]}, boost {env['e15']['cpufreq']['boost']}.",
          f"- E1 session `{env['e1']['session']}`, commit `{env['e1']['commit'][:7]}`, kernel `{env['e1']['kernel']}`, "
          f"governor {env['e1']['cpufreq']['governor'][0]}, EPP {env['e1']['cpufreq']['epp'][0]}, boost {env['e1']['cpufreq']['boost']}.",
          f"- Idle states in E15 (cpu0, from the manifest): {states('e15')}. In E1: {states('e1')}.",
          f"- Sleeper-CPU entries into the disabled states ({', '.join(off)}) over all E15 runs: **{deep}**.",
          f"- Benchmark arguments identical to E1 for every run: **{'yes' if same_args else 'NO'}**.", "",
          "## Per condition", "",
          "| Condition | Runs | Valid | Missed | E15 median [95% CI] | E1 median [95% CI] | E15/E1 median [95% interval] | "
          "E15 run medians | E15 p99 | E1 p99 | E15 p99.9 | E1 p99.9 | E15 sleeper idle states | E1 sleeper idle states |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for cid, r in sorted(rows.items(), key=lambda kv: (order[kv[1]["placement"]], kv[1]["idle_us"])):
        b, c = base[cid], cmp[cid]
        md.append(f"| {cid} | {r['runs']} | {r['valid']} | {r['missed']} | "
                  f"{fmt_ns(r['median_ns'])} [{fmt_ns(r['median_ci'][0])}, {fmt_ns(r['median_ci'][1])}] | "
                  f"{fmt_ns(b['median_ns'])} [{fmt_ns(b['median_ci'][0])}, {fmt_ns(b['median_ci'][1])}] | "
                  f"{c['median_ratio']:.2f} [{c['median_ratio_ci'][0]:.2f}, {c['median_ratio_ci'][1]:.2f}] | "
                  f"{', '.join(fmt_ns(x) for x in r['run_medians'])} | {fmt_ns(r['p99'])} | {fmt_ns(b['p99'])} | "
                  f"{fmt_ns(r['p999'])} | {fmt_ns(b['p999'])} | {idle_txt(r)} | {idle_txt(b)} |")
    md += ["", f"Median lower than E1 with the interval below 1 in **{len(lower)}** of 12 conditions"
           f"{': ' + ', '.join(lower) if lower else ''}; higher with the interval above 1 in **{len(higher)}**"
           f"{': ' + ', '.join(higher) if higher else ''}.", "",
           "## Spread across the 12 unloaded conditions (descriptive)", "",
           "The H1 metric (slowest / fastest condition median). H1 is not re-tested; this only shows how much of the",
           "E1 spread remains with the deep idle states off.", "",
           "| Data | Fastest | Slowest | Slowest / fastest [95% interval] |", "|---|---|---|---|"]
    for name, label in (("e1", "E1 (all idle states)"), ("e15", "E15 (deep states off)")):
        s, rr = sp[name], (base if name == "e1" else rows)
        md.append(f"| {label} | {s['fastest']} ({fmt_ns(rr[s['fastest']]['median_ns'])}) | "
                  f"{s['slowest']} ({fmt_ns(rr[s['slowest']]['median_ns'])}) | "
                  f"{s['ratio']:.2f} [{s['ci'][0]:.2f}, {s['ci'][1]:.2f}] |")
    md += ["", "## Caveats", "",
           "- E1 and E15 were run two months apart, on different kernels and commits, in different sessions. "
           "A difference between them mixes the idle-state change with those; no same-session control with "
           "the states enabled exists. The wakebench measurement loop is unchanged since E1 "
           "(commit `7a3a20b` only added cgroup counters read before and after the run).",
           "- 3 runs per condition. The pooled intervals assume independent samples, as in E1; the per-run "
           "medians are shown for comparison."]
    write("e15", md, {"status": "exploratory", "conditions": rows, "vs_e1": cmp,
                      "lower_than_e1": lower, "higher_than_e1": higher, "spread": sp, "env": env,
                      "disabled_states": off, "deep_state_entries": deep, "same_args_as_e1": same_args})
    return sp


E16_LOCKS = [("park", "park"), ("stp-37850", "stp:37850"), ("ada", "ada"), ("ticket-4750", "ticket:4750")]
E16_NOSPIN = {"park", "ticket-4750"}   # a failed wake-up is visible as a short run (spin ≤ 4.75 µs)
E16_SHORT_NS = 15_000                   # < the 20 µs hold: the woken thread cannot have held the lock
E16_HEAD_NS = 2_000                     # > think 1 µs + one lock attempt


def e16_wakes(label, meta):
    """Per wake-up of a sleeping worker inside the phase: (wakee, waker, t_wake, delay to run,
    run length, state at switch-out, waker stayed on its CPU until the wakee ran)."""
    lo, hi = meta["phase_ns"]
    wk = {int(t): i for t, i in meta["workers"].items()}
    with gzip.open(RES / "e16" / f"{label}.sched.csv.gz", "rt") as f:
        ev = [(int(r["t_ns"]), r["kind"], int(r["a"]), int(r["b"]), r["state"]) for r in csv.DictReader(f)]
    on = {}                      # worker -> on CPU now
    pending = {}                 # wakee -> [t_wake, waker, waker_left]
    running = {}                 # wakee -> [t_wake, waker, waker_left, t_run]
    out, while_running = [], 0
    for t, kind, a, b, st in ev:
        if kind == "wk":
            if b not in wk:
                continue
            if on.get(b):
                while_running += lo <= t <= hi
                continue
            if lo <= t <= hi and b not in pending:
                pending[b] = [t, a, False]
            continue
        if a in wk:                                   # a switched out
            on[a] = False
            for p in pending.values():
                if p[1] == a:
                    p[2] = True
            if a in running:
                tw, waker, left, tr = running.pop(a)
                out.append({"thread": wk[a], "waker": wk.get(waker, -1), "t": tw, "delay": tr - tw,
                            "run": t - tr, "state": st, "waker_stayed": waker in wk and not left})
        if b in wk:                                   # b switched in
            on[b] = True
            if b in pending:
                running[b] = pending.pop(b) + [t]
    return out, while_running


def e16_summary(ws, acq=None):
    d = sorted(w["delay"] for w in ws)
    n = len(ws)
    s = {"wakes": n}
    if n:
        s.update({"delay_p50": stats.quantile_sorted(d, 0.5), "delay_p90": stats.quantile_sorted(d, 0.9),
                  "delay_p99": stats.quantile_sorted(d, 0.99),
                  "delay_over_think": sum(x > 1000 for x in d) / n})
        fail = [w for w in ws if w["run"] < E16_SHORT_NS and w["state"].startswith("S")]
        s["failed_direct"] = len(fail) / n
        s["failed_n"] = len(fail)
        s["run_max"] = max(w["run"] for w in ws)
        s["preempted"] = sum(not w["state"].startswith("S") for w in ws) / n
        rel = [w for w in fail if w["waker_stayed"] and w["delay"] >= E16_HEAD_NS]
        s["releaser_of_failed"] = len(rel) / len(fail) if fail else float("nan")
    if acq is not None:
        s["acq"] = acq
        s["futile_bound"] = max(0.0, 1 - acq / n) if n else float("nan")
    return s


def e16_call(share, n, lo=0.1, hi=0.5):
    if n < 20 or share != share:
        return "unclear"
    return "confirmed" if share >= hi else "refuted" if share < lo else "unclear"


def analyze_e16():
    """Exploratory (prereg-v2 5.11 C, REVISION_PROMPTS Phase 6): who gets the lock after a wake-up,
    from `perf sched record` of one S1 T = 8 run per lock. Reads the extracts written by
    scripts/e16_extract.py. Rule written 2026-12-20 after the per-thread counts in the bench
    JSON were seen and before any trace metric was computed; not pre-registered."""
    data, md_rows, thr_rows, verdicts = {}, [], [], {}
    for label, spec in E16_LOCKS:
        res = json.loads((RES / "e16" / f"{label}.json").read_text())
        meta = json.loads((RES / "e16" / f"{label}.sched.json").read_text())
        ph = res["phases"][meta["phase"]]
        acq = ph["per_thread_ops"][:ph["active"]]
        ws, while_running = e16_wakes(label, meta)
        victim = min(range(len(acq)), key=lambda i: (acq[i], i))
        per = [e16_summary([w for w in ws if w["thread"] == i], acq[i]) for i in range(len(acq))]
        v = per[victim]
        share = v["failed_direct"] if label in E16_NOSPIN else v["futile_bound"]
        barging = e16_call(share, v["wakes"])
        releaser = (e16_call(v["releaser_of_failed"], round(v["failed_direct"] * v["wakes"]))
                    if label == "park" else "not identifiable")
        verdicts[spec] = {"barging": barging, "releaser_reacquires": releaser,
                          "futile_share": share, "futile_measure": "direct" if label in E16_NOSPIN else "lower bound"}
        data[spec] = {"victim": victim, "victim_cpu": res["cpus"][victim], "threads": per,
                      "all": e16_summary(ws), "wakes_while_running": while_running,
                      "align": {k: meta[k] for k in ("measured_ns", "nominal_ns", "phase_ns", "events")},
                      "jain": ph["jain"], "throughput_ops_s": ph["throughput_ops_s"],
                      "iters_per_ns": res["iters_per_ns"], "iters_per_ns_after": res["iters_per_ns_after"],
                      "verdict": verdicts[spec]}
        pct = lambda x: "–" if x != x else f"{x:.1%}"
        a = data[spec]["all"]
        md_rows.append(f"| `{spec}` | {ph['throughput_ops_s']/1e3:.1f} k | {ph['jain']:.3f} | {victim} (cpu {res['cpus'][victim]}) | "
                       f"{v['acq']} / {max(acq)} | {v['wakes']} | {pct(v['futile_bound'])} | "
                       f"{pct(v['failed_direct']) + f' ({v["failed_n"]})' if label in E16_NOSPIN else 'n/a'} | "
                       f"{pct(v['releaser_of_failed']) if label == 'park' else 'n/a'} | "
                       f"{fmt_ns(v.get('delay_p50', float('nan')))} / {fmt_ns(v.get('delay_p99', float('nan')))} | "
                       f"{pct(v.get('delay_over_think', float('nan')))} | **{barging}** | **{releaser}** |")
        for i, s in enumerate(per):
            thr_rows.append(f"| `{spec}` | {i}{' (victim)' if i == victim else ''} | {s['acq']} | {s['wakes']} | "
                            f"{s['wakes'] / s['acq']:.2f} | " if s["acq"] else
                            f"| `{spec}` | {i}{' (victim)' if i == victim else ''} | 0 | {s['wakes']} | – | ")
            thr_rows[-1] += (f"{pct(s.get('failed_direct', float('nan'))) if label in E16_NOSPIN else 'n/a'} | "
                             f"{pct(s.get('releaser_of_failed', float('nan'))) if label == 'park' else 'n/a'} | "
                             f"{fmt_ns(s.get('delay_p50', float('nan')))} | {fmt_ns(s.get('delay_p99', float('nan')))} | "
                             f"{fmt_ns(s.get('run_max', float('nan')))} |")

    park = verdicts["park"]
    if park["barging"] == "confirmed" and park["releaser_reacquires"] == "confirmed":
        overall = "confirmed"
    elif park["barging"] == "refuted" or park["releaser_reacquires"] == "refuted":
        overall = "refuted"
    else:
        overall = "unclear"
    data["overall"] = {"releaser_reacquires_before_woken_runs": overall,
                       "rule": "decided on park, the only lock whose trace shows who holds the lock"}

    md = ["# E16: barging trace (exploratory)", "",
          "Generated by `scripts/analyze.py e16` from the extracts of `scripts/e16_extract.py`. **Exploratory**",
          "(prereg-v2 §5.11 C): one S1 T = 8 run per lock under `perf sched record`, seed 1. No hypothesis.",
          "", "## Question", "",
          "The first study explained starvation by barging: when a lock holder releases and wakes a parked",
          "waiter, the releaser (or a spinner) takes the lock again before the woken thread runs, so the woken",
          "thread finds it held and parks again. Does the scheduler trace show that?", "",
          "## Method", "",
          "- Window: harness phase 2 of S1 (hold 20 µs, think 1 µs, 8 threads, 1400 ms), the phase where all",
          "  three non-FIFO locks are unfair. Trace time is aligned to the harness by the leader thread's two",
          "  timer wake-ups at the start and end of the measured window (bench.c `sleep_until_tsc`); measured",
          "  length vs nominal is in the JSON (all within 0.05 ms of 4500 ms).",
          "- Victim = the thread with the fewest acquisitions in that phase. No thread had zero acquisitions in",
          "  a non-transition phase in any E16 run, so by the definition in `analyze.py` none is *starved*;",
          "  the victim is the closest case.",
          "- Per wake-up of a sleeping worker (`sched_waking`): delay to its next switch-in, its run length to",
          "  the next switch-out, and whether the waker stayed on its CPU in between.",
          f"- *Failed wake-up* (park, ticket): the woken thread ran < {E16_SHORT_NS // 1000} µs (less than one 20 µs hold) and",
          "  went back to sleep. Not usable for `stp:37850`/`ada`, which spin up to ~38-47 µs after waking.",
          "- *Futile lower bound* (all locks): 1 − acquisitions / wake-ups. Each wake-up that ends in an",
          "  acquisition accounts for at least one acquisition, so at least this share of wake-ups gained nothing.",
          f"- *Releaser re-acquired* (park only): among failed wake-ups, the waker (= the releaser: `park` wakes",
          f"  only in unlock) stayed on its CPU from the wake-up until the woken thread ran, and that took ≥ {E16_HEAD_NS // 1000} µs.",
          "  `park` never spins (`spin_acq` = 0), so a thread that stays on its CPU past think time + one attempt",
          "  holds the lock. For spinning locks the waker stays on its CPU either way, so the taker is not",
          "  identifiable from scheduler events.",
          "- Rule (written 2026-12-20, after the per-thread counts in the bench JSON were seen and before any",
          "  trace metric was computed; **not pre-registered**): on the victim, barging *confirmed* if ≥ 20",
          "  wake-ups and ≥ 50% of them futile (direct measure for park/ticket, lower bound for stp/ada);",
          "  *refuted* if < 10%; *unclear* otherwise. Releaser mechanism (park): the same thresholds on the",
          "  releaser share of failed wake-ups. Overall answer decided on park.", "",
          "## Result", "",
          f"**Releaser re-acquires before the woken thread runs: {overall.upper()}** (decided on `park`).", "",
          "| Lock | Phase throughput | Jain | Victim | Victim acq / max thread | Victim wake-ups | Futile (lower bound) | Failed (direct, count) | Releaser re-acquired (of failed) | Wake-to-run p50 / p99 | Wake-to-run > think (1 µs) | Barging | Releaser |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|---|", *md_rows, "",
          "## Per thread (phase 2)", "",
          "| Lock | Thread | Acquisitions | Wake-ups | Wake-ups per acquisition | Failed (direct) | Releaser re-acquired (of failed) | Wake-to-run p50 | p99 | Longest run after a wake-up |",
          "|---|---|---|---|---|---|---|---|---|---|", *thr_rows, "",
          "A long run after a wake-up is a streak: the thread took the lock and kept re-acquiring it after each",
          "release without sleeping in between.", "",
          "## Caveats", "",
          "- One run per lock (as pre-registered); T = 8, where the earlier experiments found little strict",
          "  starvation (E13: starved runs were at T = 16). The victims here are disadvantaged, not starved.",
          "- Machine state was not recorded by the root script. Calibration was "
          f"{data['park']['iters_per_ns']:.2f} iterations/ns (E13: 3.13), so the clock was higher than in E11-E14; tracing",
          "  adds cost to every context switch. Throughput is not comparable with E13.",
          "- Deep idle states were enabled (normal setting), so wake-to-run delays include idle exit (see E15).",
          "- The perf traces are not in git (1.5 GB); SHA-256 in `results/e16/perf-data.sha256`."]
    write("e16", md, data)
    return data["overall"]


def analyze_e17():
    _not_run("e17", "turbo-off robustness (exploratory, optional)", "Skipped: the project lead decided on 2026-12-20 not to run this optional experiment (it needs `cpufreq/boost` = 0, root).")


ANALYSES = {"e1": analyze_e1, "e2": analyze_e2, "e3": analyze_e3, "e4": analyze_e4, "e5": analyze_e5,
            "t3": analyze_t3, "e6": analyze_e6, "e7": analyze_e7, "e8": analyze_e8, "e9": analyze_e9,
            "e11": analyze_e11, "e12": analyze_e12, "e13": analyze_e13, "e14": analyze_e14,
            "e15": analyze_e15, "e16": analyze_e16, "e17": analyze_e17}

if __name__ == "__main__":
    which = sys.argv[1:] or ["all"]
    for w in (ANALYSES if which == ["all"] else which):
        ANALYSES[w]()
