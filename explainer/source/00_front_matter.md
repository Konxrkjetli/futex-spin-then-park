# When Should a Thread Wait?
## An Experimental Study of Linux Futex-Based Synchronization Under Changing Contention

### *Learning When to Park: Competitive Spin-Then-Wait Locking on Linux Futexes Under Non-Stationary Contention and CPU Throttling*

---

**A Comprehensive Technical Tutor, Code Walkthrough, and Defense Guide**  
**Author:** Pair-Programming Documentation & Academic Systems Tutor  
**Target Audience:** Undergraduate Operating Systems Students, Systems Researchers, and Software Engineers  
**Platform:** Arch Linux (Omarchy) | Linux Kernel 7.2 | x86-64 (AMD Zen 3+)  
**Version:** 1.0 (Post-Phase 4 Build & Analysis Freeze)  
**Date:** October 2026  

---

> [!IMPORTANT]
> **Status of this Document and Research Findings**  
> This study book documents the engineering design, operating system internals, theoretical algorithms, and codebase architecture of the `futex-lab` research project.
> 
> In strict compliance with academic pre-registration integrity rules:
> 1. **Hypotheses H1 through H4 are presented as PROPOSED. All experimental verdicts are treated as PENDING.**
> 2. Where data file structures, log formats, or analytical methods are discussed, they describe the *schema and computational rules* committed in the repository, without asserting empirical superiority or drawing unverified conclusions about which lock is universally better.
> 3. Any numerical values used in algorithmic step-by-step walkthroughs are explicitly labelled as **hypothetical illustrations, not measured data**.
> 4. All citations of prior academic literature are taken exclusively from the candidate bibliography compiled in `RESEARCH_PHASE.md` and `docs/literature.md`, and are explicitly designated as **candidates to locate and verify**.

---

## How to Read This Book

To ensure absolute rigor and clarity, this book adheres to strict pedagogical and epistemological principles:

### 1. The Three-Statement Distinction
Every technical discussion throughout this book clearly separates three distinct categories of statements:
- **[WHAT THE CODE DOES]**: Statements verified directly by line-by-line inspection of the source code in this repository, citing specific files and line numbers (e.g., `src/lock_futex.c:46-82`).
- **[WHY IT WAS DONE]**: Rationale recorded in the project's living governance documents (`PROGRESS.md`, `TIMELINE.md`, `BUILD_PHASE.md`, `RESEARCH_PHASE.md`, `README.md`, commit messages, or inline comments). If a rationale was not explicitly recorded, it is marked as **[INFERENCE (NOT RECORDED)]**.
- **[BACKGROUND THEORY]**: General computer science, computer systems architecture, and operating systems knowledge established in textbooks and systems literature.

### 2. Standard Callout Conventions
Throughout each chapter, you will encounter standardized callout boxes:

> [!NOTE]
> **Key Idea**: Essential concepts, mental models, and primary takeaways that form the foundation of the chapter.

> [!CAUTION]
> **Pitfall**: Concurrency bugs, race conditions, memory ordering traps, hardware artifacts, and measurement errors that must be guarded against.

> [!TIP]
> **Why This Design**: Specific engineering decisions made by the team to balance correctness, measurement fidelity, and performance overhead.

> [!WARNING]
> **Inference (Not Recorded)**: An analytical deductions or design explanations developed to explain code structure where no explicit rationale was written in the commit history.

> [!IMPORTANT]
> **Proposed / Pending**: Explicit reminders that an empirical claim or research hypothesis remains under evaluation.

---

## Master Table of Contents

- [Part A: Orientation](#part-a-orientation)
  - [Chapter 1: How to Read and Study This Book](#chapter-1-how-to-read-and-study-this-book)
  - [Chapter 2: The Project in One Page (and the Bathroom Analogy)](#chapter-2-the-project-in-one-page-and-the-bathroom-analogy)
  - [Chapter 3: Project Lifecycle, Timeline, and Management](#chapter-3-project-lifecycle-timeline-and-management)
- [Part B: Concept Primer (First Principles)](#part-b-concept-primer)
  - [Chapter 4: Concurrency, Race Conditions, and Critical Sections](#chapter-4-concurrency-race-conditions-and-critical-sections)
  - [Chapter 5: Atomic Operations and Memory Ordering](#chapter-5-atomic-operations-and-memory-ordering)
  - [Chapter 6: Linux Futexes in Depth](#chapter-6-linux-futexes-in-depth)
  - [Chapter 7: Spinning vs. Sleeping & Scheduler Dynamics](#chapter-7-spinning-vs-sleeping--scheduler-dynamics)
  - [Chapter 8: Hardware Architecture Effects: Caches, SMT, and C-States](#chapter-8-hardware-architecture-effects-caches-smt-and-c-states)
  - [Chapter 9: Tail Latency, Percentiles, and Fairness](#chapter-9-tail-latency-percentiles-and-fairness)
  - [Chapter 10: Control Groups (cgroups v2) and CPU Quota Throttling](#chapter-10-control-groups-cgroups-v2-and-cpu-quota-throttling)
  - [Chapter 11: The Ski-Rental Problem and Competitive Analysis](#chapter-11-the-ski-rental-problem-and-competitive-analysis)
  - [Chapter 12: Multi-Armed Bandits, Regret, and Online Learning](#chapter-12-multi-armed-bandits-regret-and-online-learning)
  - [Chapter 13: Measurement Rigor and Non-Parametric Statistics](#chapter-13-measurement-rigor-and-non-parametric-statistics)
- [Part C: Code Walkthrough (File by File)](#part-c-code-walkthrough)
  - [Chapter 14: Repository Map and Build System](#chapter-14-repository-map-and-build-system)
  - [Chapter 15: Core Support & Timing Layer](#chapter-15-core-support--timing-layer)
  - [Chapter 16: Lock Architecture & Non-Adaptive Locks](#chapter-16-lock-architecture--non-adaptive-locks)
  - [Chapter 17: Adaptive Locks & Online Policies](#chapter-17-adaptive-locks--online-policies)
  - [Chapter 18: Benchmark Harness and Microbenchmarks](#chapter-18-benchmark-harness-and-microbenchmarks)
  - [Chapter 19: Real-Application Interposition](#chapter-19-real-application-interposition)
  - [Chapter 20: Test Suite and Verification](#chapter-20-test-suite-and-verification)
  - [Chapter 21: Experiment Automation & Parameter Selection](#chapter-21-experiment-automation--parameter-selection)
  - [Chapter 22: Statistical Analysis & Visualization Pipeline](#chapter-22-statistical-analysis--visualization-pipeline)
- [Part D: The Research Layer](#part-d-the-research-layer)
  - [Chapter 23: Research Questions and Empirical Gap](#chapter-23-research-questions-and-empirical-gap)
  - [Chapter 24: Pre-Registered Hypotheses H1–H4 and Evaluation Criteria](#chapter-24-pre-registered-hypotheses-h1h4-and-evaluation-criteria)
  - [Chapter 25: Experimental Methodology and Workload Matrix](#chapter-25-experimental-methodology-and-workload-matrix)
  - [Chapter 26: Planned Figures, Tables, and Data Visualizations](#chapter-26-planned-figures-tables-and-data-visualizations)
  - [Chapter 27: Paper Structure, Limitations, and Threats to Validity](#chapter-27-paper-structure-limitations-and-threats-to-validity)
- [Part E: Documentation & Process Files](#part-e-documentation--process-files)
  - [Chapter 28: Process and Governance Documents](#chapter-28-process-and-governance-documents)
- [Part F: Defense & Presentation Support](#part-f-defense--presentation-support)
  - [Chapter 29: Ten-Minute Oral Defense Guide](#chapter-29-ten-minute-oral-defense-guide)
  - [Chapter 30: Comprehensive Question & Answer Bank (40+ Questions)](#chapter-30-comprehensive-question--answer-bank)
  - [Chapter 31: Common Misconceptions in Synchronization and Benchmarking](#chapter-31-common-misconceptions-in-synchronization-and-benchmarking)
  - [Chapter 32: Guided Student Study and Practical Exercise Plan](#chapter-32-guided-student-study-and-practical-exercise-plan)
- [Part G: Appendices](#part-g-appendices)
  - [Appendix A: Exhaustive Glossary of Systems Terms](#appendix-a-exhaustive-glossary-of-systems-terms)
  - [Appendix B: Command Reference and Execution Cheatsheet](#appendix-b-command-reference-and-execution-cheatsheet)
  - [Appendix C: Complete File Index and Coverage Matrix](#appendix-c-complete-file-index-and-coverage-matrix)
  - [Appendix D: Observations, Anomalies, and Open Issues](#appendix-d-observations-anomalies-and-open-issues)
  - [Appendix E: Candidate Literature and Verification Guide](#appendix-e-candidate-literature-and-verification-guide)
