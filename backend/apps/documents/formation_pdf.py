"""IP of Webby-Soft SRL. Print an individual GTC without replacing identity characters."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from unicodedata import category

from fontTools.ttLib import TTFont  # type: ignore[import-untyped]
from fpdf import FPDF

from backend.apps.documents.markdown import parse_markdown_blocks


@lru_cache(maxsize=256)
def _coverage(path: Path) -> frozenset[int]:
    with TTFont(path, lazy=True, fontNumber=0) as font:
        return frozenset(font.getBestCmap() or {})


def _fonts(text: str) -> list[Path]:
    roots = [
        Path(__file__).with_name("fonts"),
        Path("/usr/share/fonts/truetype"),
        Path("/usr/share/fonts/opentype"),
    ]
    if extra := os.environ.get("BANXUM_DOCUMENT_FONT_DIR"):
        roots.insert(0, Path(extra))
    missing = {ord(c) for c in text if not c.isspace() and category(c) != "Cf"}
    result: list[Path] = []
    for pattern in (
        "DejaVuSans.ttf",
        "NotoSans-Regular.ttf",
        "NotoSans*-Regular.ttf",
        "NotoSans*-Regular.ttc",
        "NotoSerif*-Regular.ttf",
    ):
        for root in roots:
            for path in sorted(root.rglob(pattern)):
                covered = _coverage(path)
                if missing.isdisjoint(covered):
                    continue
                result.append(path)
                missing.difference_update(covered)
                if not missing:
                    return result
    raise ValueError("The installed document fonts cannot print all characters in this agreement.")


class _AgreementPdf(FPDF):
    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", size=8)
        self.set_text_color(90)
        self.cell(0, 5, f"BANXUM | {self.page_no()}", align="R")


def render_unicode_agreement(
    *, title: str, body: str, reference: str, source_hash: str, labels: list[str]
) -> bytes:
    evidence = [*labels, f"Acceptance: {reference}", f"Accepted source SHA-256: {source_hash}"]
    pdf = _AgreementPdf()
    pdf.set_title(title)
    pdf.set_auto_page_break(auto=True, margin=18)
    pdf.set_margins(18, 18, 18)
    fonts = _fonts("\n".join([title, body, *evidence]))
    for index, path in enumerate(fonts):
        pdf.add_font(f"Gtc{index}", fname=path)
    pdf.set_font("Gtc0", size=10)
    pdf.set_fallback_fonts([f"Gtc{i}" for i in range(1, len(fonts))], exact_match=False)
    pdf.set_text_shaping()
    pdf.add_page()

    def line(text: str, size: int = 10) -> None:
        pdf.set_font("Gtc0", size=size)
        pdf.set_text_color(35)
        pdf.multi_cell(0, size * 0.53, text, new_x="LMARGIN", new_y="NEXT")

    line(title, 17)
    for block in parse_markdown_blocks(body):
        pdf.ln(2)
        if block.kind == "table":
            # Keep each label beside its value. Long legal particulars can wrap across lines.
            with pdf.table(first_row_as_headings=False, text_align="LEFT", line_height=5) as table:
                for row in block.rows:
                    table.row(row)
        elif block.items:
            for item in block.items:
                line(f"{item.marker} {''.join(run.text for run in item.runs)}")
        elif block.runs:
            line("".join(run.text for run in block.runs), 13 if block.kind == "heading" else 10)
    pdf.ln(4)
    line("Acceptance evidence", 13)
    for evidence_line in evidence:
        line(evidence_line)
    return bytes(pdf.output())
