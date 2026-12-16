#!/usr/bin/env python3
"""Build script for the futex-lab Comprehensive Technical Tutor & Defense Handbook.

Concatenates the modular Markdown chapters in explainer/source/, converts them
into an academically styled HTML publication document, and compiles a
publication-grade PDF via headless Chromium with running headers and page numbers.
"""
import html
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EXPLAINER_DIR = ROOT / "explainer"
SOURCE_DIR = EXPLAINER_DIR / "source"
HTML_PATH = EXPLAINER_DIR / "book.html"
PDF_PATH = EXPLAINER_DIR / "futex_project_explainer.pdf"


def md_to_html(md_text):
    html_lines = []
    in_code = False
    code_lang = ""
    code_buf = []
    in_table = False
    table_buf = []
    in_ul = False
    in_ol = False
    in_callout = False
    callout_type = ""
    callout_buf = []

    def process_inline(text):
        # Escape HTML entities
        text = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        # Display Math: $$ ... $$
        text = re.sub(r"\$\$([^\$]+)\$\$", r'<span class="math-display">\1</span>', text)
        # Inline Math: $ ... $
        text = re.sub(r"\$([^\$]+)\$", r'<span class="math-inline">\1</span>', text)
        # Code backticks
        text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
        # Bold & Italic
        text = re.sub(r"\*\*\*([^\*]+)\*\*\*", r"<strong><em>\1</em></strong>", text)
        text = re.sub(r"\*\*([^\*]+)\*\*", r"<strong>\1</strong>", text)
        text = re.sub(r"\*([^\*]+)\*", r"<em>\1</em>", text)
        # Links
        text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
        return text

    def close_lists():
        nonlocal in_ul, in_ol
        if in_ul:
            html_lines.append("</ul>")
            in_ul = False
        if in_ol:
            html_lines.append("</ol>")
            in_ol = False

    def flush_callout():
        nonlocal in_callout, callout_type, callout_buf
        if not in_callout:
            return
        content_html = "\n".join(f"<p>{process_inline(l)}</p>" for l in callout_buf if l.strip())
        type_class = callout_type.lower()
        title_map = {
            "note": "Key Idea",
            "caution": "Pitfall & Risk",
            "tip": "Why This Design",
            "warning": "Inference (Not Recorded in Repository)",
            "important": "Proposed Threshold (Results Pending)",
        }
        title = title_map.get(type_class, callout_type.capitalize())
        html_lines.append(
            f'<div class="callout callout-{type_class}">'
            f'<div class="callout-header"><span class="callout-badge">{callout_type.upper()}</span> '
            f'<span class="callout-title">{title}</span></div>'
            f'<div class="callout-body">{content_html}</div>'
            f'</div>'
        )
        in_callout = False
        callout_type = ""
        callout_buf = []

    def flush_table():
        nonlocal in_table, table_buf
        if not table_buf:
            return
        out = ['<div class="table-wrapper"><table>']
        header_done = False
        for row in table_buf:
            raw_cells = [c.strip() for c in row.strip().strip("|").split("|")]
            # Check if separator row
            if all(re.match(r"^:?-{2,}:?$", c) for c in raw_cells if c):
                header_done = True
                continue
            tag = "th" if not header_done else "td"
            cells_html = "".join(f"<{tag}>{process_inline(c)}</{tag}>" for c in raw_cells)
            row_html = f"<tr>{cells_html}</tr>"
            if not header_done:
                out.append(f"<thead>{row_html}</thead><tbody>")
            else:
                out.append(row_html)
        if header_done:
            out.append("</tbody>")
        out.append("</table></div>")
        html_lines.append("\n".join(out))
        table_buf = []
        in_table = False

    lines = md_text.splitlines()
    for line in lines:
        stripped = line.strip()

        # Code block boundaries
        if stripped.startswith("```"):
            if in_code:
                in_code = False
                code_raw = "\n".join(code_buf).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
                numbered_lines = []
                for i, l in enumerate(code_raw.splitlines(), 1):
                    numbered_lines.append(f'<span class="line-num">{i:3d} </span>{l}')
                code_html = "\n".join(numbered_lines)
                html_lines.append(f'<pre class="code-block language-{code_lang}"><code>{code_html}</code></pre>')
                code_buf = []
            else:
                close_lists()
                if in_table:
                    flush_table()
                if in_callout:
                    flush_callout()
                in_code = True
                code_lang = stripped[3:].strip()
            continue

        if in_code:
            code_buf.append(line)
            continue

        # Callout blocks: > [!TYPE]
        m_callout = re.match(r"^>\s*\[!([A-Z]+)\]", stripped)
        if m_callout:
            close_lists()
            if in_table:
                flush_table()
            if in_callout:
                flush_callout()
            in_callout = True
            callout_type = m_callout.group(1).lower()
            callout_buf = []
            continue

        if in_callout:
            if stripped.startswith(">"):
                callout_buf.append(stripped[1:].strip())
                continue
            elif stripped == "":
                callout_buf.append("")
                continue
            else:
                flush_callout()

        # Markdown tables
        if stripped.startswith("|") and stripped.endswith("|"):
            close_lists()
            if not in_table:
                in_table = True
                table_buf = []
            table_buf.append(line)
            continue
        elif in_table:
            flush_table()

        # Headings
        if line.startswith("#"):
            close_lists()
            level = len(line.split()[0])
            title = line.lstrip("#").strip()
            # Generate deterministic anchor
            anchor_id = re.sub(r"[^a-zA-Z0-9_-]", "", title.lower().replace(" ", "-").replace(":", "").replace("?", ""))
            # Check for part dividers
            is_part = title.startswith("Part ")
            part_class = ' class="part-header"' if is_part else ''
            page_break = '<div class="page-break"></div>' if is_part or level == 1 else ''
            html_lines.append(f'{page_break}<h{level} id="{anchor_id}"{part_class}>{process_inline(title)}</h{level}>')
            continue

        # Standard Blockquotes
        if line.startswith(">"):
            close_lists()
            quote_text = line.lstrip(">").strip()
            html_lines.append(f"<blockquote><p>{process_inline(quote_text)}</p></blockquote>")
            continue

        # Unordered list items
        if line.startswith("- ") or line.startswith("* "):
            if in_ol:
                html_lines.append("</ol>")
                in_ol = False
            if not in_ul:
                html_lines.append("<ul>")
                in_ul = True
            content = line[2:].strip()
            html_lines.append(f"<li>{process_inline(content)}</li>")
            continue

        # Ordered list items
        if re.match(r"^\d+\.\s", line):
            if in_ul:
                html_lines.append("</ul>")
                in_ul = False
            if not in_ol:
                html_lines.append("<ol>")
                in_ol = True
            content = re.sub(r"^\d+\.\s", "", line).strip()
            html_lines.append(f"<li>{process_inline(content)}</li>")
            continue

        close_lists()

        # Horizontal rule
        if stripped == "---":
            html_lines.append("<hr/>")
            continue

        # Regular paragraph
        if stripped:
            html_lines.append(f"<p>{process_inline(line)}</p>")
        else:
            html_lines.append('<div class="spacer"></div>')

    close_lists()
    if in_table:
        flush_table()
    if in_callout:
        flush_callout()

    return "\n".join(html_lines)


def build_full_html(body_html):
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>futex-lab: Comprehensive Technical Tutor & Defense Handbook</title>
<style>
  @page {{
    size: A4;
    margin: 22mm 18mm 22mm 18mm;
  }}

  * {{
    box-sizing: border-box;
  }}

  body {{
    font-family: Charter, Georgia, "Times New Roman", serif;
    font-size: 9.5pt;
    line-height: 1.6;
    color: #1a1a1a;
    background-color: #ffffff;
    margin: 0;
    padding: 0;
  }}

  .page-break {{
    page-break-before: always;
    break-before: page;
  }}

  h1, h2, h3, h4, h5, h6 {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    color: #0f172a;
    font-weight: 700;
    line-height: 1.25;
    margin-top: 1.6em;
    margin-bottom: 0.5em;
    page-break-after: avoid;
    break-after: avoid;
  }}

  h1 {{
    font-size: 19pt;
    border-bottom: 2px solid #1e3a8a;
    padding-bottom: 6px;
    margin-top: 1.2em;
    color: #1e3a8a;
  }}

  h1.part-header {{
    font-size: 24pt;
    text-align: center;
    border-bottom: 3px double #1e3a8a;
    padding-bottom: 12px;
    margin-top: 3em;
    margin-bottom: 2em;
    color: #1e3a8a;
    letter-spacing: 0.05em;
    text-transform: uppercase;
  }}

  h2 {{
    font-size: 14pt;
    border-bottom: 1px solid #cbd5e1;
    padding-bottom: 4px;
    margin-top: 1.8em;
    color: #1e40af;
  }}

  h3 {{
    font-size: 11.5pt;
    margin-top: 1.4em;
    color: #0f172a;
  }}

  h4 {{
    font-size: 10pt;
    font-weight: 600;
    color: #334155;
  }}

  p {{
    margin-top: 0;
    margin-bottom: 0.75em;
    text-align: justify;
    text-justify: inter-word;
  }}

  a {{
    color: #1d4ed8;
    text-decoration: none;
  }}

  /* Master Title Page */
  .title-page {{
    text-align: center;
    padding-top: 4em;
    padding-bottom: 4em;
    page-break-after: always;
  }}

  .main-title {{
    font-size: 26pt;
    font-weight: 800;
    color: #0f172a;
    line-height: 1.2;
    margin-bottom: 0.4em;
  }}

  .sub-title {{
    font-size: 14pt;
    color: #2563eb;
    font-style: italic;
    margin-bottom: 2.5em;
  }}

  .title-meta {{
    font-size: 10.5pt;
    color: #475569;
    margin-top: 3em;
    line-height: 1.8;
  }}

  /* Callout Boxes */
  .callout {{
    margin: 1.2em 0;
    border-radius: 4px;
    border-left: 4.5px solid;
    background-color: #f8fafc;
    padding: 10px 14px;
    page-break-inside: avoid;
    break-inside: avoid;
    box-shadow: 0 1px 3px rgba(0,0,0,0.04);
  }}

  .callout-header {{
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 8.5pt;
    font-weight: 700;
    margin-bottom: 5px;
    display: flex;
    align-items: center;
    gap: 8px;
  }}

  .callout-badge {{
    padding: 1px 6px;
    border-radius: 3px;
    color: #ffffff;
    font-size: 7.5pt;
    letter-spacing: 0.05em;
    text-transform: uppercase;
  }}

  .callout-body p:last-child {{
    margin-bottom: 0;
  }}

  /* Note (Key Idea) */
  .callout-note {{
    border-left-color: #2563eb;
    background-color: #eff6ff;
  }}
  .callout-note .callout-badge {{ background-color: #2563eb; }}
  .callout-note .callout-title {{ color: #1e40af; }}

  /* Caution (Pitfall) */
  .callout-caution {{
    border-left-color: #dc2626;
    background-color: #fef2f2;
  }}
  .callout-caution .callout-badge {{ background-color: #dc2626; }}
  .callout-caution .callout-title {{ color: #991b1b; }}

  /* Tip (Why This Design) */
  .callout-tip {{
    border-left-color: #059669;
    background-color: #f0fdf4;
  }}
  .callout-tip .callout-badge {{ background-color: #059669; }}
  .callout-tip .callout-title {{ color: #065f46; }}

  /* Warning (Inference) */
  .callout-warning {{
    border-left-color: #d97706;
    background-color: #fffbeb;
  }}
  .callout-warning .callout-badge {{ background-color: #d97706; }}
  .callout-warning .callout-title {{ color: #92400e; }}

  /* Important (Proposed / Pending) */
  .callout-important {{
    border-left-color: #7c3aed;
    background-color: #f5f3ff;
  }}
  .callout-important .callout-badge {{ background-color: #7c3aed; }}
  .callout-important .callout-title {{ color: #5b21b6; }}

  /* Blockquote */
  blockquote {{
    margin: 1em 0;
    padding: 8px 16px;
    border-left: 4px solid #94a3b8;
    background-color: #f8fafc;
    color: #334155;
    font-style: italic;
  }}

  /* Tables */
  .table-wrapper {{
    margin: 1.2em 0;
    width: 100%;
    overflow-x: auto;
    page-break-inside: avoid;
    break-inside: avoid;
  }}

  table {{
    width: 100%;
    border-collapse: collapse;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    font-size: 8.5pt;
    line-height: 1.45;
  }}

  th, td {{
    padding: 6px 9px;
    border: 1px solid #cbd5e1;
    text-align: left;
    vertical-align: top;
  }}

  th {{
    background-color: #f1f5f9;
    color: #0f172a;
    font-weight: 700;
  }}

  tr:nth-child(even) td {{
    background-color: #f8fafc;
  }}

  /* Code Blocks */
  code {{
    font-family: "JetBrains Mono", Consolas, Menlo, Monaco, "Courier New", monospace;
    font-size: 8.5pt;
    background-color: #f1f5f9;
    padding: 1px 4px;
    border-radius: 3px;
    color: #0f172a;
  }}

  pre.code-block {{
    background-color: #0f172a;
    color: #f8fafc;
    padding: 10px 12px;
    border-radius: 4px;
    overflow-x: auto;
    font-size: 8pt;
    line-height: 1.45;
    margin: 1em 0;
    page-break-inside: avoid;
    break-inside: avoid;
    box-shadow: 0 1px 3px rgba(0,0,0,0.1);
  }}

  pre.code-block code {{
    background-color: transparent;
    color: inherit;
    padding: 0;
    font-size: inherit;
  }}

  .line-num {{
    color: #64748b;
    user-select: none;
    margin-right: 8px;
    font-size: 7.5pt;
  }}

  /* Math Blocks */
  .math-display {{
    display: block;
    text-align: center;
    font-family: "Cambria Math", "Latin Modern Math", KaTeX_Main, serif;
    font-size: 10pt;
    margin: 0.8em 0;
    color: #0f172a;
  }}

  .math-inline {{
    font-family: "Cambria Math", "Latin Modern Math", KaTeX_Main, serif;
    font-style: italic;
  }}

  /* Lists */
  ul, ol {{
    margin-top: 0;
    margin-bottom: 0.8em;
    padding-left: 24px;
  }}

  li {{
    margin-bottom: 0.35em;
  }}

  hr {{
    border: none;
    border-top: 1px solid #e2e8f0;
    margin: 1.8em 0;
  }}

  .spacer {{
    height: 0.4em;
  }}
</style>
</head>
<body>
{body_html}
</body>
</html>
"""


def main():
    print("=" * 70)
    print("Building futex-lab Comprehensive Technical Tutor & Defense Handbook")
    print("=" * 70)

    # 1. Collect and concatenate source Markdown chapters
    source_files = sorted(SOURCE_DIR.glob("*.md"))
    if not source_files:
        sys.exit(f"Error: No source markdown files found in {SOURCE_DIR}")

    print(f"Reading {len(source_files)} source chapters from {SOURCE_DIR.relative_to(ROOT)}:")
    full_markdown_parts = []
    for sf in source_files:
        print(f"  - {sf.name}")
        content = sf.read_text(encoding="utf-8")
        full_markdown_parts.append(content)

    combined_markdown = "\n\n".join(full_markdown_parts)
    print(f"Total source characters: {len(combined_markdown):,}")

    # 2. Parse Markdown to HTML
    print("Converting Markdown to rich semantic HTML with callouts and code numbering...")
    body_html = md_to_html(combined_markdown)
    full_html = build_full_html(body_html)

    HTML_PATH.write_text(full_html, encoding="utf-8")
    print(f"Wrote HTML publication source: {HTML_PATH.relative_to(ROOT)} ({len(full_html):,} bytes)")

    # 3. Compile PDF via headless Chromium with running headers & footers
    header_html = """<div style="font-size: 7.5pt; width: 100%; display: flex; justify-content: space-between; border-bottom: 1px solid #cbd5e1; padding-bottom: 2px; font-family: -apple-system, sans-serif; color: #64748b; margin: 0 18mm;">
  <span>futex-lab: Comprehensive Technical Tutor & Defense Handbook</span>
  <span>Linux Futex Synchronization Under Contention</span>
</div>"""

    footer_html = """<div style="font-size: 7.5pt; width: 100%; display: flex; justify-content: space-between; border-top: 1px solid #cbd5e1; padding-top: 2px; font-family: -apple-system, sans-serif; color: #64748b; margin: 0 18mm;">
  <span>Undergraduate Operating Systems Research Project</span>
  <span>Page <span class="pageNumber"></span> of <span class="totalPages"></span></span>
</div>"""

    print(f"Compiling PDF via headless Chromium to {PDF_PATH.name}...")
    cmd = [
        "chromium",
        "--headless",
        "--disable-gpu",
        "--no-sandbox",
        "--user-data-dir=/tmp/chromium-explainer-build",
        f"--print-to-pdf={PDF_PATH}",
        "--display-header-footer",
        f"--header-template={header_html}",
        f"--footer-template={footer_html}",
        str(HTML_PATH),
    ]

    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        print("Chromium stderr:\n", res.stderr)
        sys.exit(f"Chromium compilation failed with exit code {res.returncode}")

    if not PDF_PATH.exists():
        sys.exit("Error: PDF output file was not created.")

    size_mb = PDF_PATH.stat().st_size / (1024 * 1024)
    print(f"Successfully compiled {PDF_PATH.relative_to(ROOT)} ({size_mb:.2f} MB)")

    # Inspect PDF metadata
    pdfinfo_res = subprocess.run(["pdfinfo", str(PDF_PATH)], capture_output=True, text=True)
    if pdfinfo_res.returncode == 0:
        for line in pdfinfo_res.stdout.splitlines():
            if line.startswith("Pages:") or line.startswith("Page size:"):
                print("  " + line)
    print("=" * 70)


if __name__ == "__main__":
    main()
