# Revision 1: final report (unattended run, 2026-12-16)

**Summary.** The run stopped in Phase 1 because its input,
`revision1-draft.patch`, does not exist on this machine. Phase 1 step 0
(housekeeping) was completed and committed. Phases 2–7 were skipped, as the
unattended-run policy requires when Phase 1 does not pass. No lock code was
changed, no hypotheses were added, no experiments were run, and no tags were
created.

Every claim is labelled VERIFIED (seen directly), UNKNOWN or INFERENCE.

## 1. Phases

| Phase | Status | Commit | Notes |
|---|---|---|---|
| 0: safety, branch, machine facts | DONE | `5c416c8` (main) | VERIFIED. Branch `revision-1` created from `5c416c8`. 39/39 tests passed on the unpatched code (`docs/revision1/phase0-make-test.log`). |
| 1: review and test the patch | **FAILED (blocked)** | `0a20924` (step 0 only) | VERIFIED. Step 0 done: UUID redacted, first-study comparison added, `docs/revision1/` committed. Steps 1–8 not run because `revision1-draft.patch` is missing (see §6). |
| 2: pre-registration addendum | SKIPPED | none | Phase 1 did not pass. Section 5.11 not written; `prereg-v2` not created. |
| 3: wire experiments, smoke test | SKIPPED | none | The new locks it would exercise (`stpb`, `ticket`, `ocap`, `bo`, `tdet=2`) do not exist. |
| 4: run experiments | SKIPPED | none | No E11–E17 data; `data-freeze-v2` not created. |
| 5: analyses A1–A6 (existing data) | SKIPPED | none | The policy says to go straight to the final report after a Phase 1 failure. INFERENCE: A1–A6 use only the frozen E1–E10 data and could run on their own if you allow it. |
| 6: analyse E11–E17, verdicts | SKIPPED | none | No data. |
| 7: package results | SKIPPED | none | No `revision1-results.zip`. |

## 2. Commits and tags

`git log --oneline main..revision-1` (VERIFIED, before this report's commit):

```
0a20924 docs: revision-1 machine facts and phase-0 test log
```

This report and `STATUS.md` are added in the commit "revision 1: final report".

`git tag -n` (VERIFIED). No tags were created in this run:

```
data-freeze-v1  Data freeze: E1-E9, T3 raw data and all analysis outputs (3,356 runs)
prereg-v1       Pre-registration: hypotheses, definitions and matrix frozen before data (2026-10-14 22:35 IST)
prereg-v1-p3    Phase 3 parameters frozen (config/policy.json) before E6-E8 data
```

`prereg-v2` and `data-freeze-v2` do **not** exist. Nothing was pushed.

## 3. Tests, TSan, overhead

| Check | Result |
|---|---|
| `make test` on the unpatched code (Phase 0) | VERIFIED: `ALL PASSED: 39/39 runs passed` (park, spin, stp, pthread, ada, hedge, exp3, ta variants; T = 2, 8, 32). Recorded on governor `powersave`, EPP `power`. |
| Patched build, `test_locks` with new specs | Not run: no patch. UNKNOWN. |
| TSan (`--total 200000 --watchdog 300`) | Not run. UNKNOWN. |
| `make test-shim`, shim with `ticket:4750` / `ada:...,ocap=2350` | Not run. UNKNOWN. |
| Quota test (`ta:base=ada,beta=8,tdet=2` at 50%) | Not run. UNKNOWN. |
| Overhead table (step 6) | Not produced. No numbers exist. |

## 4. Experiments

| Exp. | Planned runs | Completed | Retries | Invalid | Notes |
|---|---|---|---|---|---|
| E11 | ~210 | 0 | – | – | Phase 4 skipped |
| E12 | ~390 | 0 | – | – | Phase 4 skipped |
| E13 | ~240 | 0 | – | – | Phase 4 skipped |
| E14 | ~150 | 0 | – | – | Phase 4 skipped |
| E15 | 36 | 0 | – | – | Not run: would also need root (hard rule 2) |
| E16 | 4 traces | 0 | – | – | Not run: would also need root |
| E17 | optional | 0 | – | – | Not run: would also need root (boost off) |

VERIFIED: `results/` contains only e1–e10, t3 and the first-study support
folders; no `results/e11`–`e17` exist.

## 5. Hypotheses

| Hypothesis | Status |
|---|---|
| H1–H4 | Unchanged from `docs/plan/RESEARCH_PHASE.md` §3.4 (VERIFIED, not edited): H1 SUPPORTED; H2 PARTIALLY SUPPORTED (2/4); H3 PARTIALLY SUPPORTED (A 1/6 met, B 3/6 met); H4 PARTIALLY SUPPORTED (2/4). |
| H5–H8 | Not pre-registered (no §5.11, no `prereg-v2`), not tested. No verdicts. |

## 6. Why Phase 1 is blocked, and what was checked

- VERIFIED: `revision1-draft.patch` is not in the repository root or anywhere in
  the repository.
- VERIFIED: a search of the home directory for `revision1-draft*`,
  `*revision1*.patch` and any `*.patch` newer than 2026-11-01 found nothing.
- VERIFIED: `REVISION_PROMPTS.md` does not embed the patch (no `diff --git`,
  `+++` or `@@` lines).
- I did not write the five features (fair ticket lock, `stpb`, Policy A
  `ocap`/`bo`, `ta tdet=2`, helper CPU time) myself. Hard rule 3 allows lock
  changes only as the draft patch makes them, and Phase 1 is a review of that
  draft, not an implementation task.

## 7. Deviations and notes

1. **Spec file location.** `REVISION_PROMPTS.md` is not in the repository root.
   `docs/REVISION_PROMPTS.md` exists but is **empty** (0 bytes, untracked). The
   specification was read from `~/Downloads/REVISION_PROMPTS.md` (323 lines,
   md5 `ca487de393fa52526e6ad124e6622a36`). That is a read outside the
   repository, done because no in-repository copy had content.
2. **Truncated instruction.** The unattended-run instruction ended at "5.
   Hypotheses". §5 above reports hypothesis status as the closest reading.
3. **Machine state differs from the first study** (VERIFIED, from
   `docs/revision1/machine.md`, "Comparison with first study"). All 16
   first-study snapshots record kernel 7.2.5-3, governor `performance`, EPP
   `performance`, boost 1 and AC power. At Phase 0 the machine was on kernel
   7.2.8-9, `powersave`, EPP `power`, boost 1, and battery (12%). At the start
   of this run AC was connected (battery 13%). The REVISION_PROMPTS Phase 4
   instruction to restore `performance` applies, and needs root (you).
4. **Secrets check.** VERIFIED: no root-disk UUID, private key, API-key or
   password pattern in any tracked file on `revision-1` (`git grep`). The UUID
   appears in no commit in history (`git log --all -S`).
5. Untracked and left as is: `docs/REVISION_PROMPTS.md` (empty). Never committed.

## 8. To resume

1. Put `revision1-draft.patch` and the full `REVISION_PROMPTS.md` in the
   repository root.
2. Keep AC power connected.
3. Re-run from Phase 1 step 1. Step 0 is already committed (`0a20924`), and
   `STATUS.md` records the resume point.
