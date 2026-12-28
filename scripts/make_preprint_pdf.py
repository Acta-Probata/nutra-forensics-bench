#!/usr/bin/env python3
"""Render a markdown preprint to a sober academic PDF with headless Chromium.

    python3 scripts/make_preprint_pdf.py paper/preprint_v1.1.md paper/preprint_v1.1.pdf

The converter handles exactly the constructs used by the manuscript: title, metadata lines,
section and subsection headings, paragraphs, bullet lists, pipe tables, fenced code blocks,
inline code, bold and italic. CSS: A4, 2 cm margins, 10.5 pt serif body, 8.4 pt tables with
repeating headers, rows kept whole, page numbers in the footer.
"""

from __future__ import annotations

import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CSS = """
@page { size: A4; margin: 20mm 18mm 22mm 18mm;
        @bottom-center { content: counter(page) " / " counter(pages); font-size: 9pt; color: #555; } }
html { font-size: 10.5pt; }
body { font-family: "DejaVu Serif", Georgia, "Times New Roman", serif; line-height: 1.42; color: #111; }
h1 { font-size: 17pt; line-height: 1.25; margin: 0 0 6pt 0; text-align: left; }
h2 { font-size: 13pt; margin: 16pt 0 5pt 0; border-bottom: 0.6pt solid #999; padding-bottom: 2pt; page-break-after: avoid; }
h3 { font-size: 11pt; margin: 12pt 0 4pt 0; page-break-after: avoid; }
p { margin: 0 0 6pt 0; text-align: justify; hyphens: auto; }
p.meta { font-size: 9.5pt; color: #333; margin-bottom: 2pt; text-align: left; }
ul { margin: 0 0 6pt 0; padding-left: 14pt; }
li { margin-bottom: 3pt; text-align: justify; }
code { font-family: "DejaVu Sans Mono", Menlo, Consolas, monospace; font-size: 8.8pt; }
pre { font-family: "DejaVu Sans Mono", monospace; font-size: 8.5pt; background: #f4f4f4; border: 0.5pt solid #ccc;
      padding: 5pt 6pt; white-space: pre-wrap; page-break-inside: avoid; margin: 4pt 0 8pt 0; }
table { width: 100%; border-collapse: collapse; font-size: 8.3pt; margin: 4pt 0 9pt 0; }
thead { display: table-header-group; }
tr { page-break-inside: avoid; }
th, td { border: 0.5pt solid #9a9a9a; padding: 2.6pt 3pt; vertical-align: top; text-align: left; word-wrap: break-word; }
th { background: #ececec; font-weight: bold; }
a { color: #111; text-decoration: none; border-bottom: 0.4pt dotted #666; }
.page-break { page-break-before: always; }
"""


def inline(text: str) -> str:
    text = html.escape(text)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\*)\*([^*]+)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', text)
    return text


def convert(markdown: str) -> str:
    lines = markdown.split("\n")
    out: list[str] = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("```"):
            j = i + 1
            block = []
            while j < len(lines) and not lines[j].startswith("```"):
                block.append(lines[j])
                j += 1
            out.append("<pre>" + html.escape("\n".join(block)) + "</pre>")
            i = j + 1
            continue
        if line.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append(lines[i])
                i += 1
            out.append(render_table(rows))
            continue
        if line.startswith("# "):
            out.append(f"<h1>{inline(line[2:].strip())}</h1>")
        elif line.startswith("## "):
            out.append(f"<h2>{inline(line[3:].strip())}</h2>")
        elif line.startswith("### "):
            out.append(f"<h3>{inline(line[4:].strip())}</h3>")
        elif line.startswith("- "):
            items = []
            while i < len(lines) and lines[i].startswith("- "):
                items.append(f"<li>{inline(lines[i][2:].strip())}</li>")
                i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
            continue
        elif line.strip() == "" or re.fullmatch(r"-{3,}", line.strip()):
            pass
        else:
            out.append(f"<p>{inline(line.strip())}</p>")
        i += 1
    return "\n".join(out)


def split_row(row: str) -> list[str]:
    cells = row.strip().strip("|").split("|")
    return [cell.strip() for cell in cells]


def render_table(rows: list[str]) -> str:
    header = split_row(rows[0])
    body_rows = rows[2:] if len(rows) > 1 and set(rows[1].replace("|", "").replace("-", "").replace(":", "").strip()) == set() else rows[1:]
    parts = ["<table><thead><tr>" + "".join(f"<th>{inline(cell)}</th>" for cell in header) + "</tr></thead><tbody>"]
    for row in body_rows:
        cells = split_row(row)
        parts.append("<tr>" + "".join(f"<td>{inline(cell)}</td>" for cell in cells) + "</tr>")
    parts.append("</tbody></table>")
    return "".join(parts)


def main() -> int:
    if len(sys.argv) != 3:
        print("usage: make_preprint_pdf.py <input.md> <output.pdf>", file=sys.stderr)
        return 2
    source = Path(sys.argv[1]).resolve()
    target = Path(sys.argv[2]).resolve()
    markdown = source.read_text(encoding="utf-8")
    body = convert(markdown)
    document = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>{html.escape(source.stem)}</title><style>{CSS}</style></head>
<body>{body}</body></html>"""
    with tempfile.TemporaryDirectory() as tmp:
        page = Path(tmp) / (source.stem + ".html")
        page.write_text(document, encoding="utf-8")
        binary = Path.home() / ".cache" / "ms-playwright" / "chromium-1208" / "chrome-linux64" / "chrome"
        command = [
            str(binary) if binary.exists() else "chromium",
            "--headless=new", "--disable-gpu", "--no-sandbox", "--no-pdf-header-footer",
            f"--print-to-pdf={target}", page.as_uri(),
        ]
        result = subprocess.run(command, capture_output=True, text=True, timeout=180)
        if result.returncode != 0 or not target.exists():
            print(result.stdout[-800:], result.stderr[-800:], file=sys.stderr)
            return 1
    print(f"{target} ({target.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
