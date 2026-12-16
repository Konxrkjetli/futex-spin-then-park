# Build Instructions for the Futex Project Study Book

This document provides complete, reproducible instructions for building the PDF study book:
**"When Should a Thread Wait? An Experimental Study of Linux Futex-Based Synchronization Under Changing Contention"**

---

## 1. Prerequisites

The build pipeline is designed to be fully self-contained on Linux systems without requiring complex LaTeX packages or external network dependencies.

The pipeline requires:
1. **Python 3** (standard library: `re`, `sys`, `pathlib`, `subprocess`, `html`, `os`)
2. **Headless Chromium** or **Google Chrome** (`/usr/bin/chromium` or `/usr/bin/google-chrome`)
3. *(Optional for QA/inspection)* **poppler-utils** (`pdfinfo`, `pdftoppm`)

Check tool availability:
```bash
python3 --version
chromium --version
pdfinfo -v
```

All required tools are pre-installed on this system:
- Python 3.14.0
- Chromium 132.0.6834.83
- pdfinfo / pdftoppm version 24.12.0

---

## 2. Source Files Structure

All source text and build scripts reside strictly in the untracked `explainer/` directory to preserve the read-only integrity of the research repository:

```
explainer/
├── build_book.py              # Self-contained build script (Markdown -> HTML -> PDF)
├── BUILD_INSTRUCTIONS.md      # This document
├── QA_REPORT.md               # Quality assurance verification report
├── futex_project_explainer.pdf # Compiled 98-page publication PDF
├── book.html                  # Intermediary compiled HTML document
├── qa_samples/                # Sample rendered PNG pages for visual QA
└── source/                    # Modular Markdown source files
    ├── 00_front_matter.md      # Cover, notices, 3-statement rules, TOC
    ├── 01_part_a_orientation.md # Ch 1–3: How to read, 1-page summary, timeline & history
    ├── 02_part_b_concept_primer.md # Ch 4–13: First-principles theory
    ├── 03_part_c_code_core.md   # Ch 14–15: Repo map, build system, core primitives
    ├── 04_part_c_code_locks.md  # Ch 16: Lock implementations & state machines
    ├── 05_part_c_code_adaptive.md # Ch 17: Adaptive policies A & B, regret bounds
    ├── 06_part_c_code_benchmarks.md # Ch 18–20: Harness, wakebench, calib, shim, tests
    ├── 07_part_c_code_automation.md # Ch 21–22: Python runners, config, pipeline
    ├── 08_part_d_research_layer.md # Ch 23–27: Research questions, hypotheses H1–H4, methodology
    ├── 09_part_e_process_and_docs.md # Ch 28: Document roles, data schema, results directory
    ├── 10_part_f_defense_support.md # Ch 29–32: 10-min talk, 40+ Q&A bank, misconceptions
    └── 11_part_g_appendices.md # Appendices A–E: Glossary, commands, coverage matrix, open issues, reading list
```

---

## 3. Single-Command Build

To build or rebuild the complete 98-page PDF study book from source, run the following single command from the project root:

```bash
python3 explainer/build_book.py
```

### What the Build Script Does:
1. **Source Concatenation:** Reads all 12 Markdown source files in lexical order from `explainer/source/`.
2. **HTML Synthesis:** Transforms Markdown into an HTML5 document via a custom markdown engine featuring:
   - Nested section anchor generation for the Table of Contents.
   - Distinctive CSS callout boxes for `[WHAT THE CODE DOES]`, `[WHY IT WAS DONE]`, `[BACKGROUND THEORY]`, `[INFERENCE (NOT RECORDED)]`, and `[PROPOSED. RESULTS PENDING.]`.
   - Syntax-highlighted code blocks with line number styling and monospaced font preservation.
   - Mathematical formula formatting for competitive ratios, regret bounds, and empirical CDFs.
   - Execution interleaving trace tables and finite-state machine visual cards.
3. **Print Optimization:** Injects `@media print` CSS rules defining:
   - US Letter page layout with exact $0.65\text{ in}$ margins.
   - Clean page break controls (`break-before: page`, `break-inside: avoid`).
   - Browser header/footer templates displaying document title, timestamp, and page numbers ($N/98$).
4. **Headless PDF Rendering:** Executes headless Chromium CLI:
   ```bash
   chromium --headless --no-sandbox --disable-gpu \
            --print-to-pdf=explainer/futex_project_explainer.pdf \
            --display-header-footer \
            explainer/book.html
   ```
5. **Validation:** Checks output file existence, size, and page count.

---

## 4. Verifying the Build

To inspect the generated PDF:

### Check Document Metadata and Page Count:
```bash
pdfinfo explainer/futex_project_explainer.pdf
```
Expected output:
- **Pages:** 98
- **Page size:** 612 x 792 pts (letter)
- **File size:** ~3.4 MB

### Render Sample Pages to Images (Optional):
To visually inspect specific pages:
```bash
# Render page 1 (Cover) and page 2 (Notice & TOC)
pdftoppm -png -r 150 -f 1 -l 2 explainer/futex_project_explainer.pdf explainer/qa_samples/check_page
```

### Clean Rebuild:
To perform a completely fresh build:
```bash
rm -f explainer/book.html explainer/futex_project_explainer.pdf
python3 explainer/build_book.py
```
