# Part E: Documentation & Process Files

---

## Chapter 28: Process and Governance Documents

### 28.1 The Information Architecture of the Repository
The `futex-lab` repository maintains an explicit separation between planning, execution tracking, architectural specification, scientific pre-registration, and reporting:

```
+---------------------------------------------------------------------------------------------------+
|                                 DOCUMENTATION HIERARCHY & FLOW                                    |
|                                                                                                   |
|             PLANNING & DESIGN                                TRACKING & HYGIENE                   |
|       +---------------------------+                     +---------------------------+             |
|       |       BUILD_PHASE.md      |                     |        PROGRESS.md        |             |
|       | (Engineering architecture)|                     | (Live execution ledger)   |             |
|       +-------------+-------------+                     +-------------+-------------+             |
|                     |                                                 |                           |
|                     +-----------------------+-------------------------+                           |
|                                             |                                                     |
|                                             v                                                     |
|       +---------------------------+   COMMIT & TAGS     +---------------------------+             |
|       |     RESEARCH_PHASE.md     | ------------------> |        TIMELINE.md        |             |
|       | (Hypotheses, stats plan)  |  prereg-v1          | (One-night roadmap & cuts)|             |
|       +-------------+-------------+  prereg-v1-p3       +-------------+-------------+             |
|                     |                data-freeze-v1                   |                           |
|                     +-----------------------+-------------------------+                           |
|                                             |                                                     |
|                                             v                                                     |
|                               +---------------------------+                                       |
|                               |         README.md         |                                       |
|                               | (Canonical public record) |                                       |
|                               +-------------+-------------+                                       |
|                                             |                                                     |
|                                             v                                                     |
|                               +---------------------------+                                       |
|                               |       docs/report.md      |                                       |
|                               | (Academic paper draft)    |                                       |
|                               +---------------------------+                                       |
+---------------------------------------------------------------------------------------------------+
```

---

### 28.2 Individual Document Responsibilities

#### 1. `README.md` (The Living System Record)
- **Role:** The primary public entry point and canonical status record.
- **Key Contents:**
  - Executive summary of the problem statement and research scope (`README.md:1-22`).
  - High-level project status table indicating completion of Phases 1 through 4 (`README.md:24-34`).
  - Detailed quick-start instructions, build commands, and execution examples (`README.md:59-107`).
  - Comprehensive architectural descriptions of lock variants, including fast-path/slow-path mechanics and per-thread statistics (`README.md:149-186`).
  - Reproduction instructions detailing how to regenerate all figures and result tables from scratch (`README.md:§14`).

#### 2. `BUILD_PHASE.md` (The Architectural Blueprint)
- **Role:** Original 10-week engineering plan for building the systems software.
- **Key Contents:**
  - Core systems terminology (thread, mutex, critical section, spinning, parking, futex, tail latency) (`BUILD_PHASE.md:40-60`).
  - Architectural requirements: 128-byte cacheline padding, zero shared-memory writes in harness hot loops, invariant TSC clocking (`BUILD_PHASE.md:86-134`).
  - Formal specifications of the three-state futex lock word states (`BUILD_PHASE.md:146-166`).
  - The 15-item **Harness Validation Checklist** that must pass before any scientific experiments are performed (`BUILD_PHASE.md:240-250`).

#### 3. `RESEARCH_PHASE.md` (The Pre-Registered Scientific Protocol)
- **Role:** Immutable scientific pre-registration document.
- **Key Contents:**
  - Formal problem statement, research questions RQ1–RQ3, and novelty gap boundaries (`RESEARCH_PHASE.md:19-44`).
  - Original qualitative hypotheses (§3.1) and refined quantitative hypotheses H1–H4 (§3.2) with operational definitions and rejection criteria.
  - The pre-registered static spin-budget rule ($b_1..b_4 = \{0.5, 1, 2, 8\} \times m$) (`RESEARCH_PHASE.md:185-190`).
  - The Phase 3 adaptive protocol (§5.8), tuning criteria (Session T3), and the H4 cgroup quota evaluation rules.
  - Pre-registered statistical decision logic: point estimates decide, but confidence intervals spanning thresholds enforce an **inconclusive** verdict (`RESEARCH_PHASE.md:463-485`).

#### 4. `PROGRESS.md` (The Live Execution Ledger)
- **Role:** Immutable chronological diary of repository events.
- **Key Contents:**
  - Live checklist tracking tasks completed across Phases 1 through 4 (`PROGRESS.md:21-86`).
  - Formal register of **Deviations (D1 through D22)**, logging the exact rationale and timestamp for every departure from the original roadmap (`PROGRESS.md:89-115`).
  - High-resolution event log detailing timestamps down to the minute, from the initial `git init` on 14 Oct 21:45 IST through final data freeze on 16 Oct 23:18 IST (`PROGRESS.md:116-176`).

#### 5. `TIMELINE.md` (The Scope-Compression Agreement)
- **Role:** The operational roadmap that adapted the 10-week plan into an overnight sprint.
- **Key Contents:**
  - Explicit scope cuts (reducing repetitions from 30 to 5/10; dropping second machine and energy measurements; cutting condition variables) (`TIMELINE.md:11-25`).
  - Phase window gates defining the exit criteria to leave each phase (`TIMELINE.md:27-37`).
  - Explicit, pre-agreed **cut order** in case machine execution time overran schedule buffers (`TIMELINE.md:121-130`).

---

### 28.3 Documentation in the `docs/` Subdirectory

1. **`docs/report.md` (Academic Paper Draft):**  
   A publication-grade academic report formatted for systems conferences (e.g., USENIX ATC / ACM EuroSys). Synthesizes motivation, related work, lock algorithms, experimental methodology, and empirical evaluations.
2. **`docs/literature.md` (Candidate Literature Catalog):**  
   Bibliographic records for 25 candidate literature sources (L1–L17 from the original proposal; G1–G8 from the gap search), verified against Crossref and publisher pages. Explicitly flags that sources are candidates to be read and verified before citing.
3. **`docs/validation.md` (Automated Harness Validation Report):**  
   The generated output of `scripts/validate.py`, recording timestamps, system manifests, and pass/fail verdicts for all 15 validation checks.
4. **`docs/figures/` (Publication Figures & Data Twins):**  
   Contains vector SVG files (`fig1` through `fig7`, `fig10`) in both Light and Dark themes, accompanied by twin CSV data tables (`fig*.csv`) and Markdown tables (`tables.md` for Tables 8 and 9).
5. **`docs/results/` (Experiment Summary Tables):**  
   Markdown tables generated by `scripts/analyze.py`, providing human-readable results for each individual experiment: `e1.md` (wake-up distributions), `e2.md` (steady grid), `e3.md` (unpinned subset), `e4.md` (phase changes), `e5.md` (randomized R1), `t3.md` (adaptive tuning), `e6.md` (H3 confirmatory), `e7.md` (H4 throttling), `e8.md` (adaptive steady grid), `e9.md` (SQLite application), and `supplement.md` (Mann-Whitney U statistics).

---

### 28.4 The Raw Results Store (`results/` Directory Structure)

The `results/` directory contains 10,113 raw data files structured as an append-only, immutable scientific archive:

```
results/
├── manifests/                    # System manifest JSON snapshots
├── validation/                   # Pilot validation run logs
├── e1/ ... e10/                  # Experiment-specific directories
│   ├── session-<timestamp>.json  # Session metadata: git commit SHA, calibrated TSC, run order
│   ├── runs.jsonl                # Append-only JSON lines log of every completed run
│   └── runs/                     # Individual per-run data files:
│       ├── <run_id>.json         # Tool output, rusage stats, drift covariates, counter_ok
│       ├── <run_id>.hist.csv     # Log-linear latency histogram (for bench runs)
│       ├── <run_id>.win.csv      # 10 ms windowed throughput time-series (for bench runs)
│       └── <run_id>.csv.gz       # Compressed raw timestamp pairs (for wakebench runs)
└── analysis/                     # Aggregated JSON analyses produced by analyze.py
```

> [!NOTE]
> **Key Idea: Reproducibility Invariant**: Every run output file in `results/` contains the full parameter configuration, git commit SHA, and machine manifest. Any result row in the entire research project can be traced directly back to the physical hardware state and source code that produced it.

---

### Chapter Summary
- The repository enforces a disciplined governance architecture separating architectural blueprints (`BUILD_PHASE.md`), pre-registered hypotheses (`RESEARCH_PHASE.md`), chronological execution ledgers (`PROGRESS.md`), and living documentation (`README.md`).
- Deviations D1 through D22 document all scope changes and engineering adjustments with complete academic transparency.
- The `results/` directory stores raw, un-aggregated data across 10,113 files using immutable, append-only JSONL and per-run logs.

### Check Your Understanding
1. *Where are the pre-registered thresholds for Hypotheses H1–H4 defined, and why were they tagged in git before experiment data collection?*
2. *What is the purpose of `runs.jsonl` within an experiment's result directory?*
3. *What information is recorded in a machine manifest JSON file?*
