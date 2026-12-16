# Revision 1: status log

One entry per phase (date, phase, commit, result). Specification:
`REVISION_PROMPTS.md`.

| Date | Phase | Commit | Result |
|---|---|---|---|
| 2026-12-16 | 0: safety, branch, machine facts | `5c416c8` (main) | DONE. Docs committed on main; branch `revision-1` created from `5c416c8`; `make clean && make all && make test` 39/39 passed on the unpatched code. |
| 2026-12-16 | 1, step 0: housekeeping | `0a20924` | DONE. Root-disk UUID redacted in `machine.md`; "Comparison with first study" section added (first study: kernel 7.2.5-3, governor `performance`, EPP `performance`, boost 1; now: 7.2.8-9, `powersave`, `power`, boost 1); `docs/revision1/` committed. |
| 2026-12-16 | 1, steps 1–8: apply, review and test the patch | none | **FAILED (blocked).** `revision1-draft.patch` does not exist in the repository root, anywhere in the repository, or anywhere under the home directory. Nothing to apply; no lock code changed (hard rule 3 forbids writing it independently). |
| 2026-12-16 | 2–7 | none | **SKIPPED**, as the unattended-run policy requires: Phase 1 did not pass, so the run went straight to the final report. No `prereg-v2` tag, no new experiment data, no `data-freeze-v2` tag, no zip. |

## Resume point

Phase 1, step 1 (`git apply --3way revision1-draft.patch`). Step 0 is done
(`0a20924`). Before resuming:

1. Put `revision1-draft.patch` and the full `REVISION_PROMPTS.md` (323 lines)
   in the repository root. Both stay untracked.
2. Note that `docs/REVISION_PROMPTS.md` in the repository is an empty file.
