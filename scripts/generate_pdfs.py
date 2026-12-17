r"""Regenerate six A4 submission PDFs from Markdown and saved project results.

Run from the project root: .\.venv\Scripts\python scripts\generate_pdfs.py
The source Markdown, models, dataset and result artifacts are never modified.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

import pymupdf as fitz
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mistune
import pandas as pd
from PIL import Image as PILImage, ImageOps, ImageDraw
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Image, KeepTogether, LongTable, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle, Flowable)
from reportlab.platypus.tableofcontents import TableOfContents


ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OUT = DOCS / "pdf"
TMP = ROOT / "tmp" / "pdfs"
NAVY = colors.HexColor("#17324D")
NAVY_DARK = colors.HexColor("#10283E")
EMERALD = colors.HexColor("#257C68")
PALE = colors.HexColor("#EDF5F2")
PALE_BLUE = colors.HexColor("#EDF2F7")
INK = colors.HexColor("#22354A")
MUTED = colors.HexColor("#5E7081")
BORDER = colors.HexColor("#D6E2E8")
PAGE_W, PAGE_H = A4
SIDE = 54
CONTENT_W = PAGE_W - 2 * SIDE


def register_fonts():
    font_dir = Path(matplotlib.get_data_path()) / "fonts" / "ttf"
    for name, file in (("DejaVu", "DejaVuSans.ttf"),
                       ("DejaVu-Bold", "DejaVuSans-Bold.ttf"),
                       ("DejaVu-Oblique", "DejaVuSans-Oblique.ttf"),
                       ("DejaVuMono", "DejaVuSansMono.ttf")):
        pdfmetrics.registerFont(TTFont(name, str(font_dir / file)))
    pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-Bold",
                                  italic="DejaVu-Oblique", boldItalic="DejaVu-Bold")


def styles():
    base = dict(fontName="DejaVu", textColor=INK, allowWidows=0, allowOrphans=0)
    return {
        "body": ParagraphStyle("Body", fontSize=9.1, leading=14.1, spaceAfter=7, **base),
        "h1": ParagraphStyle("H1", fontName="DejaVu-Bold", fontSize=19,
                              leading=25, textColor=NAVY, spaceBefore=14, spaceAfter=10,
                              keepWithNext=True),
        "h2": ParagraphStyle("H2", fontName="DejaVu-Bold", fontSize=13.2,
                              leading=18.5, textColor=NAVY, spaceBefore=17, spaceAfter=8,
                              keepWithNext=True),
        "h3": ParagraphStyle("H3", fontName="DejaVu-Bold", fontSize=10.4,
                              leading=15, textColor=EMERALD, spaceBefore=12, spaceAfter=6,
                              keepWithNext=True),
        "caption": ParagraphStyle("Caption", fontName="DejaVu-Oblique", fontSize=8,
                                   leading=11, textColor=MUTED, alignment=TA_CENTER,
                                   spaceBefore=5, spaceAfter=10),
        "table": ParagraphStyle("TableCell", fontSize=7.4, leading=10.2,
                                 spaceAfter=0, **base),
        "table_head": ParagraphStyle("TableHead", fontName="DejaVu-Bold",
                                      fontSize=7.5, leading=10.3, textColor=colors.white),
        "code": ParagraphStyle("Code", fontName="DejaVuMono", fontSize=7.6,
                                leading=11.2, textColor=NAVY_DARK, leftIndent=8,
                                rightIndent=8, spaceAfter=3),
        "question": ParagraphStyle("Question", fontSize=9.1, leading=14.2,
                                    spaceAfter=0, **base),
        "number": ParagraphStyle("Number", fontName="DejaVu-Bold", fontSize=10,
                                  leading=14, textColor=EMERALD, alignment=TA_CENTER),
        "toc0": ParagraphStyle("TOC0", fontName="DejaVu", fontSize=10,
                                leading=16, leftIndent=0, firstLineIndent=0,
                                rightIndent=20, textColor=INK, spaceBefore=4),
        "toc1": ParagraphStyle("TOC1", fontName="DejaVu", fontSize=9,
                                leading=14, leftIndent=18, firstLineIndent=0,
                                rightIndent=20, textColor=MUTED, spaceBefore=2),
    }


class AcademicDoc(SimpleDocTemplate):
    def __init__(self, path, title, **kwargs):
        super().__init__(str(path), pagesize=A4, leftMargin=SIDE, rightMargin=SIDE,
                         topMargin=66, bottomMargin=58, title=title,
                         author="[STUDENT NAME]", **kwargs)
        self.short_title = title
        self.heading_count = 0

    def beforeDocument(self):
        self.heading_count = 0

    def afterFlowable(self, flowable):
        level = getattr(flowable, "toc_level", None)
        if level is not None:
            self.heading_count += 1
            key = f"section-{self.heading_count}"
            self.canv.bookmarkPage(key)
            self.notify("TOCEntry", (level, flowable.getPlainText(), self.page, key))


def body_canvas(canvas, doc):
    canvas.saveState()
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.7)
    canvas.line(SIDE, PAGE_H - 42, PAGE_W - SIDE, PAGE_H - 42)
    canvas.setFillColor(EMERALD)
    canvas.rect(SIDE, PAGE_H - 43.5, 34, 3, fill=1, stroke=0)
    canvas.setFont("DejaVu-Bold", 7.4)
    canvas.setFillColor(NAVY)
    canvas.drawString(SIDE, PAGE_H - 33, "SOLAR + BATTERY ENERGY MANAGER")
    canvas.setFont("DejaVu", 7.2)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(PAGE_W - SIDE, PAGE_H - 33, doc.short_title[:49])
    canvas.line(SIDE, 45, PAGE_W - SIDE, 45)
    canvas.drawString(SIDE, 31, "University of Lahore  |  BS Embedded Systems")
    canvas.drawRightString(PAGE_W - SIDE, 31, f"Page {doc.page}")
    canvas.restoreState()


def cover_canvas(canvas, doc):
    canvas.saveState()
    canvas.setFillColor(NAVY_DARK)
    canvas.rect(0, PAGE_H - 306, PAGE_W, 306, fill=1, stroke=0)
    canvas.setFillColor(EMERALD)
    canvas.rect(SIDE, PAGE_H - 322, 98, 5, fill=1, stroke=0)
    canvas.setFillColor(colors.white)
    canvas.setFont("DejaVu-Bold", 12)
    canvas.drawString(SIDE, PAGE_H - 82, "UNIVERSITY OF LAHORE")
    canvas.setFont("DejaVu", 10)
    canvas.drawString(SIDE, PAGE_H - 105, "BS Embedded Systems  |  Semester 7th")
    canvas.setFont("DejaVu-Bold", 22)
    canvas.drawString(SIDE, PAGE_H - 183, "Solar + Battery")
    canvas.drawString(SIDE, PAGE_H - 215, "Energy Manager")
    canvas.setFont("DejaVu", 12)
    canvas.drawString(SIDE, PAGE_H - 247, "Using Tabular Q-Learning")
    canvas.setFillColor(NAVY)
    canvas.setFont("DejaVu-Bold", 10.5)
    rows = [
        ("Course", "Deep & Reinforcement Learning"),
        ("Instructor", "Ms. Roufa Asghar"),
        ("Student name", "[STUDENT NAME]"),
        ("Registration number", "[REGISTRATION NUMBER]"),
        ("Second student, if applicable", "[NAME / REGISTRATION NUMBER]"),
        ("Submission date", "10 December 2026"),
    ]
    y = PAGE_H - 385
    for label, value in rows:
        canvas.setFont("DejaVu-Bold", 9)
        canvas.setFillColor(MUTED)
        canvas.drawString(SIDE, y, label.upper())
        canvas.setFont("DejaVu", 10)
        canvas.setFillColor(INK)
        canvas.drawString(SIDE + 180, y, value)
        canvas.setStrokeColor(BORDER)
        canvas.line(SIDE, y - 11, PAGE_W - SIDE, y - 11)
        y -= 42
    canvas.setFont("DejaVu-Oblique", 8.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(SIDE, 78, "Project report  |  Synthetic dataset  |  Reproducible saved results")
    canvas.restoreState()


class VectorDiagram(Flowable):
    """Vector flowchart with directional arrows and readable text."""

    def __init__(self, nodes, edges, width=CONTENT_W, height=430):
        super().__init__()
        self.nodes = nodes
        self.edges = edges
        self.width = width
        self.height = height

    def draw(self):
        canvas = self.canv
        boxes = {}
        for node_id, x, y, label, kind, box_w in self.nodes:
            bw = self.width * box_w
            bh = 45 if self.height >= 360 else 30
            cx, cy = self.width * x, self.height * (1 - y)
            boxes[node_id] = (cx - bw / 2, cy - bh / 2, bw, bh, label, kind)
        canvas.setLineWidth(1.15)
        canvas.setStrokeColor(colors.HexColor("#7F9BA8"))
        for source, target in self.edges:
            sx, sy, sw, sh, _, _ = boxes[source]
            tx, ty, tw, th, _, _ = boxes[target]
            scx, scy = sx + sw / 2, sy + sh / 2
            tcx, tcy = tx + tw / 2, ty + th / 2
            if abs(tcy - scy) >= abs(tcx - scx) * 0.8:
                x1, y1 = scx, (sy if tcy < scy else sy + sh)
                x2, y2 = tcx, (ty + th if tcy < scy else ty)
            else:
                x1, y1 = (sx + sw if tcx > scx else sx), scy
                x2, y2 = (tx if tcx > scx else tx + tw), tcy
            canvas.line(x1, y1, x2, y2)
            dx, dy = x2 - x1, y2 - y1
            length = max((dx * dx + dy * dy) ** 0.5, 1)
            ux, uy = dx / length, dy / length
            px, py = -uy, ux
            canvas.setFillColor(colors.HexColor("#7F9BA8"))
            arrow = canvas.beginPath()
            arrow.moveTo(x2, y2)
            arrow.lineTo(x2 - 6 * ux + 3 * px, y2 - 6 * uy + 3 * py)
            arrow.lineTo(x2 - 6 * ux - 3 * px, y2 - 6 * uy - 3 * py)
            arrow.close()
            canvas.drawPath(arrow, fill=1, stroke=0)
        for x, y, w, h, label, kind in boxes.values():
            if kind == "dark":
                fill, stroke, text_color = NAVY, NAVY, colors.white
            elif kind == "green":
                fill, stroke, text_color = PALE, EMERALD, NAVY_DARK
            elif kind == "warm":
                fill, stroke, text_color = colors.HexColor("#FFF5E8"), colors.HexColor("#D29956"), NAVY_DARK
            else:
                fill, stroke, text_color = PALE_BLUE, BORDER, NAVY_DARK
            canvas.setFillColor(fill)
            canvas.setStrokeColor(stroke)
            canvas.roundRect(x, y, w, h, 7, fill=1, stroke=1)
            style = ParagraphStyle("diagram", fontName="DejaVu-Bold" if kind == "dark" else "DejaVu",
                                   fontSize=7.4 if self.height >= 360 else 6.35,
                                   leading=9.6 if self.height >= 360 else 7.5,
                                   textColor=text_color, alignment=TA_CENTER)
            paragraph = Paragraph(label, style)
            _, ph = paragraph.wrap(w - 8, h - 5)
            if ph > h - 5:
                raise ValueError(f"Diagram label exceeds box: {label}")
            paragraph.drawOn(canvas, x + 4, y + (h - ph) / 2)


def diagram_data(name):
    # Layout follows the existing Mermaid architecture and the saved date split.
    if name == "system":
        nodes = [
            ("csv", .19, .08, "Hourly CSV", "blue", .27),
            ("split", .81, .08, "Saved date split<br/>and thresholds", "blue", .31),
            ("env", .50, .22, "24-hour battery environment", "dark", .42),
            ("base", .16, .39, "Solar-only baseline", "green", .28),
            ("train", .50, .39, "Manual Q-learning<br/>training", "green", .29),
            ("exp", .84, .39, "Penalty experiment", "green", .28),
            ("models", .50, .56, "Default Q-tables<br/>and histories", "blue", .28),
            ("xmodels", .84, .56, "Six experiment<br/>Q-tables", "blue", .28),
            ("eval", .28, .73, "Unseen-day evaluation", "green", .32),
            ("results", .72, .73, "Result CSVs<br/>and plots", "blue", .30),
            ("dash", .50, .91, "Streamlit dashboard", "dark", .36),
        ]
        edges = [("csv", "env"), ("split", "env"), ("env", "base"), ("env", "train"),
                 ("env", "exp"), ("train", "models"), ("exp", "xmodels"),
                 ("base", "eval"), ("models", "eval"), ("xmodels", "results"),
                 ("eval", "results"), ("models", "dash"), ("results", "dash")]
    elif name == "energy":
        nodes = [
            ("solar", .18, .08, "Solar generation", "warm", .27),
            ("load", .50, .08, "Household load", "blue", .27),
            ("grid", .82, .08, "Grid / outage flag", "blue", .27),
            ("first", .50, .23, "Solar serves load first", "dark", .40),
            ("surplus", .20, .39, "Surplus solar", "warm", .27),
            ("residual", .80, .39, "Residual demand", "blue", .27),
            ("charge", .18, .56, "Charge action:<br/>solar then available grid", "green", .30),
            ("discharge", .50, .56, "Discharge action:<br/>battery serves load", "green", .30),
            ("idle", .82, .56, "Idle action:<br/>no battery transfer", "green", .28),
            ("battery", .18, .73, "Battery: 10 kWh;<br/>3 kWh/h limits", "blue", .30),
            ("finish", .50, .73, "Grid serves remaining load<br/>when available", "blue", .30),
            ("unmet", .82, .73, "Outage: remaining load<br/>is unmet", "warm", .28),
            ("reward", .50, .91, "Reward = negative grid cost<br/>minus penalty × unmet kWh", "dark", .45),
        ]
        edges = [("solar", "first"), ("load", "first"), ("first", "surplus"),
                 ("first", "residual"), ("surplus", "charge"), ("residual", "discharge"),
                 ("residual", "idle"), ("grid", "residual"),
                 ("charge", "battery"), ("discharge", "battery"), ("discharge", "finish"),
                 ("idle", "finish"), ("finish", "reward"), ("unmet", "reward")]
    elif name == "training":
        nodes = [
            ("new", .50, .06, "New zero-filled 4,320 × 3 Q-table<br/>for seed 0, 1 or 2", "dark", .53),
            ("day", .50, .18, "Sample a training day;<br/>reset battery to 5 kWh", "blue", .42),
            ("state", .50, .31, "Observe six state coordinates", "green", .42),
            ("choose", .50, .44, "Epsilon-greedy action:<br/>random or highest Q", "green", .42),
            ("step", .50, .57, "Simulate one hour;<br/>collect reward and next state", "blue", .42),
            ("update", .50, .70, "Q update: bootstrap unless terminal", "green", .50),
            ("record", .50, .83, "After 24 hours: log metrics;<br/>decay epsilon", "blue", .45),
            ("save", .50, .95, "After 10,000 episodes: save model,<br/>history and metadata", "dark", .52),
        ]
        edges = [("new", "day"), ("day", "state"), ("state", "choose"),
                 ("choose", "step"), ("step", "update"), ("update", "record"),
                 ("record", "save")]
    elif name == "split":
        nodes = [
            ("csv", .50, .08, "7,704 hourly rows / 321 unique dates", "dark", .54),
            ("shuffle", .50, .24, "Shuffle unique dates once with seed 42", "green", .52),
            ("train", .23, .45, "256 training days<br/>6,144 hourly rows", "blue", .36),
            ("test", .77, .45, "65 unseen test days<br/>1,560 hourly rows", "blue", .36),
            ("threshold", .23, .67, "Fit solar/load bin thresholds<br/>from training rows only", "green", .39),
            ("official", .77, .67, "Greedy final evaluation<br/>on test days only", "green", .39),
            ("saved", .50, .88, "Persist dates and thresholds in data/split.json", "dark", .56),
        ]
        edges = [("csv", "shuffle"), ("shuffle", "train"), ("shuffle", "test"),
                 ("train", "threshold"), ("test", "official"), ("threshold", "saved")]
    elif name == "nine":
        nodes = [
            ("fixed", .50, .08, "Same split, physics and other hyperparameters", "dark", .63),
            ("p50", .17, .29, "Penalty 50<br/>metadata-checked reuse", "green", .29),
            ("p100", .50, .29, "Penalty 100<br/>separate training", "green", .29),
            ("p200", .83, .29, "Penalty 200<br/>separate training", "green", .29),
            ("m50", .17, .52, "Seeds 0, 1, 2<br/>three Q-tables", "blue", .29),
            ("m100", .50, .52, "Seeds 0, 1, 2<br/>three Q-tables", "blue", .29),
            ("m200", .83, .52, "Seeds 0, 1, 2<br/>three Q-tables", "blue", .29),
            ("eval", .50, .75, "Same 65 unseen test days<br/>greedy evaluation", "green", .48),
            ("metrics", .50, .93, "Compare cost, unmet load and savings;<br/>mean ± seed SD", "dark", .57),
        ]
        edges = [("fixed", "p50"), ("fixed", "p100"), ("fixed", "p200"),
                 ("p50", "m50"), ("p100", "m100"), ("p200", "m200"),
                 ("m50", "eval"), ("m100", "eval"), ("m200", "eval"),
                 ("eval", "metrics")]
    elif name == "dashboard":
        nodes = [
            ("user", .50, .08, "Select date, penalty and seed", "dark", .48),
            ("data", .18, .27, "Hourly CSV + saved split<br/>date classification", "blue", .31),
            ("model", .82, .27, "One of nine saved Q-tables", "blue", .31),
            ("base", .20, .48, "Baseline day replay", "green", .31),
            ("agent", .80, .48, "Greedy agent day replay", "green", .31),
            ("daily", .50, .69, "Daily charts and live 24-hour replay", "green", .52),
            ("files", .20, .87, "Saved result CSVs<br/>and actual PNG plots", "blue", .31),
            ("results", .80, .87, "Results tab:<br/>65-day evidence", "dark", .31),
        ]
        edges = [("user", "data"), ("user", "model"), ("data", "base"),
                 ("model", "agent"), ("base", "daily"), ("agent", "daily"),
                 ("files", "results")]
    else:
        raise ValueError(f"Unknown diagram: {name}")
    return nodes, edges


def make_diagram(name, height=430):
    nodes, edges = diagram_data(name)
    return VectorDiagram(nodes, edges, width=CONTENT_W, height=height)


def inline_markup(tokens):
    """Convert only the inline Markdown constructs present in the source documents."""
    pieces = []
    for token in tokens:
        kind = token["type"]
        if kind == "text":
            value = token.get("raw", "").replace("[x]", "☑").replace("[ ]", "☐")
            pieces.append(html.escape(value))
        elif kind == "strong":
            pieces.append("<b>" + inline_markup(token.get("children", [])) + "</b>")
        elif kind == "emphasis":
            pieces.append("<i>" + inline_markup(token.get("children", [])) + "</i>")
        elif kind == "codespan":
            pieces.append('<font name="DejaVuMono" size="8">' +
                          html.escape(token.get("raw", "")) + "</font>")
        elif kind in ("softbreak", "linebreak"):
            pieces.append("<br/>")
        elif kind == "link":
            label = inline_markup(token.get("children", []))
            url = token.get("attrs", {}).get("url", "")
            if url.startswith(("https://", "http://")):
                pieces.append(f'<link href="{html.escape(url, quote=True)}" color="#257C68">{label}</link>')
            else:
                pieces.append(label)
        elif kind == "image":
            pieces.append(inline_markup(token.get("children", [])))
        elif "children" in token:
            pieces.append(inline_markup(token["children"]))
        else:
            pieces.append(html.escape(token.get("raw", "")))
    return "".join(pieces)


def plain_text(tokens):
    return re.sub(r"<[^>]+>", "", inline_markup(tokens))


def table_flowable(token, style):
    head, body = token["children"]
    rows = [[inline_markup(cell.get("children", [])) for cell in head["children"]]]
    rows += [[inline_markup(cell.get("children", [])) for cell in row["children"]]
             for row in body["children"]]
    columns = len(rows[0])
    lengths = [min(30, max(9, max(len(re.sub(r"<[^>]+>", "", row[col])) for row in rows)))
               for col in range(columns)]
    widths = [CONTENT_W * length / sum(lengths) for length in lengths]
    if min(widths) < 42:
        widths = [CONTENT_W / columns] * columns
    matrix = []
    for row_index, row in enumerate(rows):
        cell_style = style["table_head"] if row_index == 0 else style["table"]
        matrix.append([Paragraph(value, cell_style) for value in row])
    table = LongTable(matrix, colWidths=widths, repeatRows=1, hAlign="LEFT")
    commands = [("BACKGROUND", (0, 0), (-1, 0), NAVY),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 7),
                ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("LINEBELOW", (0, 0), (-1, 0), 0.6, NAVY)]
    for row_index in range(1, len(rows)):
        commands.append(("BACKGROUND", (0, row_index), (-1, row_index),
                         PALE_BLUE if row_index % 2 == 0 else colors.white))
        commands.append(("LINEBELOW", (0, row_index), (-1, row_index), 0.35, BORDER))
    table.setStyle(TableStyle(commands))
    return table


def image_flowables(image_token, source_file, style):
    url = image_token.get("attrs", {}).get("url", "")
    image_path = (source_file.parent / url).resolve()
    if not image_path.is_file() or not image_path.is_relative_to(ROOT.resolve()):
        raise FileNotFoundError(f"Markdown image missing: {url}")
    with PILImage.open(image_path) as bitmap:
        pixel_w, pixel_h = bitmap.size
    scale = min(CONTENT_W / pixel_w, 290 / pixel_h)
    figure = Image(str(image_path), width=pixel_w * scale, height=pixel_h * scale)
    figure.hAlign = "CENTER"
    caption = inline_markup(image_token.get("children", []))
    return KeepTogether([Spacer(1, 7), figure, Paragraph("Figure. " + caption, style["caption"])])


EQUATIONS = {
    "reward": r"$r_t = -g_t p_t - \lambda u_t$",
    "q": r"$Q(s,a) \leftarrow Q(s,a) + \alpha\,[r + \gamma\cdot\max_{a'}\,Q(s',a') - Q(s,a)]$",
    "terminal": r"$Q(s_T,a_T) \leftarrow Q(s_T,a_T) + \alpha\,[r_T - Q(s_T,a_T)]$",
}


def equation_flowable(key, max_width=CONTENT_W):
    TMP.mkdir(parents=True, exist_ok=True)
    path = TMP / f"equation_{key}.png"
    fig = plt.figure(figsize=(8.2, .72), dpi=300)
    fig.patch.set_alpha(0)
    fig.text(.02, .48, EQUATIONS[key], fontsize=17, color="#17324D",
             va="center", ha="left")
    fig.savefig(path, bbox_inches="tight", pad_inches=.08, transparent=True, dpi=300)
    plt.close(fig)
    with PILImage.open(path) as bitmap:
        width, height = bitmap.size
    scale = min(max_width / width, 54 / height)
    image = Image(str(path), width=width * scale, height=height * scale)
    image.hAlign = "CENTER"
    return image


def code_flowables(raw, style):
    rows = []
    for line in raw.rstrip("\n").splitlines():
        rows.append([Paragraph(html.escape(line) or " ", style["code"])])
    table = Table(rows, colWidths=[CONTENT_W], hAlign="LEFT")
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), PALE_BLUE),
                               ("BOX", (0, 0), (-1, -1), .4, BORDER),
                               ("LEFTPADDING", (0, 0), (-1, -1), 9),
                               ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                               ("TOPPADDING", (0, 0), (-1, -1), 2),
                               ("BOTTOMPADDING", (0, 0), (-1, -1), 2)]))
    return [Spacer(1, 4), table, Spacer(1, 9)]


def list_flowables(token, kind, style):
    output = []
    ordered = token.get("attrs", {}).get("ordered", False)
    for index, item in enumerate(token.get("children", []), start=1):
        parts = item.get("children", [])
        body = " ".join(inline_markup(part.get("children", [])) for part in parts)
        if kind == "viva" and ordered:
            card = Table([[Paragraph(f"{index:02d}", style["number"]),
                           Paragraph(body, style["question"])]],
                         colWidths=[35, CONTENT_W - 35])
            card.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1),
                                       PALE if index % 2 else PALE_BLUE),
                                      ("BOX", (0, 0), (-1, -1), .45, BORDER),
                                      ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                      ("LEFTPADDING", (0, 0), (-1, -1), 9),
                                      ("RIGHTPADDING", (0, 0), (-1, -1), 9),
                                      ("TOPPADDING", (0, 0), (-1, -1), 8),
                                      ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
            output.extend([KeepTogether([card, Spacer(1, 6)])])
            if index == 9:
                output.extend([Paragraph("Reward equation", style["h3"]),
                               equation_flowable("reward"), Spacer(1, 8)])
            if index == 11:
                output.extend([Paragraph("One-step Q-learning update", style["h3"]),
                               equation_flowable("q"),
                               Paragraph("At the terminal hour, omit the future-value term.", style["caption"]),
                               equation_flowable("terminal"), Spacer(1, 8)])
        else:
            prefix = f"{index}. " if ordered else "•  "
            bullet_style = ParagraphStyle(f"bullet-{index}", parent=style["body"],
                                          leftIndent=17, firstLineIndent=-13, spaceAfter=5)
            output.append(Paragraph(prefix + body, bullet_style))
    return output


def title_block(title, subtitle, style):
    return [Paragraph(title, style["h1"]),
            Paragraph(subtitle, ParagraphStyle("Subtitle", parent=style["body"],
                                               textColor=MUTED, spaceAfter=14))]


def markdown_story(source_file, kind, style):
    markdown = mistune.create_markdown(renderer="ast", plugins=["table"])
    tokens = markdown(source_file.read_text(encoding="utf-8"))
    output = []
    mermaid_index = 0
    architecture_sections = 0
    if kind == "viva":
        definitions = Table([
            [Paragraph("STATE", style["table_head"]), Paragraph("ACTION", style["table_head"]),
             Paragraph("REWARD", style["table_head"]), Paragraph("EPISODE", style["table_head"])],
            [Paragraph("What the agent observes", style["table"]),
             Paragraph("Charge, discharge or idle", style["table"]),
             Paragraph("Grid cost and unmet-load penalty", style["table"]),
             Paragraph("One 24-hour day", style["table"])],
        ], colWidths=[CONTENT_W / 4] * 4)
        definitions.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), NAVY),
                                         ("BACKGROUND", (0, 1), (-1, 1), PALE),
                                         ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                         ("BOX", (0, 0), (-1, -1), .5, BORDER),
                                         ("LEFTPADDING", (0, 0), (-1, -1), 7),
                                         ("RIGHTPADDING", (0, 0), (-1, -1), 7),
                                         ("TOPPADDING", (0, 0), (-1, -1), 8),
                                         ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
        output.extend([definitions, Spacer(1, 12)])
    for token in tokens:
        token_type = token["type"]
        if token_type == "blank_line":
            continue
        if token_type == "heading":
            level = token.get("attrs", {}).get("level", 2)
            text = inline_markup(token.get("children", []))
            if level == 1:
                continue  # The document title is drawn separately.
            if kind == "architecture" and level == 2:
                if architecture_sections == 1:
                    output.extend([PageBreak(), Paragraph("Training and testing dataset split", style["h2"]),
                                   make_diagram("split"),
                                   Paragraph("Figure. Fixed seed-42 split by date; bin thresholds are fitted only on training rows.", style["caption"])])
                if architecture_sections > 0:
                    output.append(PageBreak())
                architecture_sections += 1
            paragraph = Paragraph(text, style["h2"] if level == 2 else style["h3"])
            if kind == "report" and level in (2, 3):
                paragraph.toc_level = level - 2
            output.append(paragraph)
        elif token_type == "paragraph":
            children = token.get("children", [])
            if len(children) == 1 and children[0]["type"] == "image":
                output.append(image_flowables(children[0], source_file, style))
            else:
                text = inline_markup(children)
                if kind == "report" and any(text.startswith(prefix) for prefix in
                                            ("<b>Student name:", "<b>Registration number:",
                                             "<b>Second student", "<b>Course and institution:")):
                    continue  # Confirmed cover details and editable student placeholders replace this metadata.
                output.append(Paragraph(text, style["body"]))
        elif token_type == "table":
            output.extend([Spacer(1, 4), table_flowable(token, style), Spacer(1, 10)])
        elif token_type == "list":
            output.extend(list_flowables(token, kind, style))
        elif token_type == "block_code":
            info = token.get("attrs", {}).get("info", "")
            raw = token.get("raw", "")
            if info == "mermaid":
                mapping = ["system", "energy", "training", "nine", "dashboard"]
                diagram_name = "system" if kind == "report" else mapping[mermaid_index]
                output.extend([make_diagram(diagram_name, height=275 if kind == "report" else 430),
                               Paragraph("Figure. " + {
                                   "system": "System components and saved artifact flow.",
                                   "energy": "Solar priority, battery actions and outage accounting.",
                                   "training": "Manual Q-learning update and episode workflow.",
                                   "nine": "Three penalties multiplied by three independent seeds.",
                                   "dashboard": "Read-only interaction with saved models and results.",
                               }[diagram_name], style["caption"])])
                mermaid_index += 1
            elif kind == "report" and raw.startswith("reward ="):
                output.extend([equation_flowable("reward"), Spacer(1, 9)])
            elif kind == "report" and raw.startswith("Q[s,a]"):
                output.extend([equation_flowable("q"), Spacer(1, 9)])
            else:
                output.extend(code_flowables(raw, style))
        elif token_type == "block_quote":
            output.append(Paragraph(inline_markup(token.get("children", [])), style["body"]))
    if kind == "viva":
        output.extend([
            Spacer(1, 9), Paragraph("Quick revision summary", style["h2"]),
            Paragraph("<b>State/action:</b> 4,320 state categories × 3 actions = 12,960 Q-values. "
                      "<b>Training:</b> 10,000 episodes for each of seeds 0, 1 and 2; "
                      "256 training days and 65 unseen test days. "
                      "<b>Result:</b> penalty 50 lowered cost but increased unmet load; "
                      "penalty 200 lowered both means versus the specified baseline on this synthetic test set. "
                      "Neither result proves real-world or formal optimality.", style["body"]),
        ])
    return output


DOCUMENTS = [
    ("PROJECT_REPORT.md", "01_Final_Project_Report.pdf", "Final project report", "report",
     "Methodology, saved results and limitations"),
    ("ARCHITECTURE.md", "02_System_Architecture.pdf", "System architecture", "architecture",
     "Six vector diagrams of the implemented pipeline"),
    ("VIVA_GUIDE.md", "03_Viva_Preparation_Guide.pdf", "Viva preparation guide", "viva",
     "Twenty-five concise project questions and answers"),
    ("DEMO_SCRIPT.md", "04_Demo_Video_Script.pdf", "Demo video script", "demo",
     "A four-minute walkthrough grounded in saved results"),
    ("SUBMISSION_CHECKLIST.md", "05_Submission_Checklist.pdf", "Submission checklist", "checklist",
     "Package contents and remaining manual tasks"),
    ("../README.md", "06_Project_Setup_and_User_Manual.pdf", "Project setup and user manual", "manual",
     "Installation, existing-model use, commands and artifacts"),
]


def check_source_results():
    """Fail on stale Markdown numbers instead of silently publishing mismatched results."""
    report = (DOCS / "PROJECT_REPORT.md").read_text(encoding="utf-8")
    base = pd.read_csv(ROOT / "results" / "results.csv").set_index("policy")
    experiment = pd.read_csv(ROOT / "results" / "experiment_results.csv")
    values = [
        f"{base.loc['baseline', 'mean_daily_cost_pkr']:.2f}",
        f"{base.loc['baseline', 'mean_daily_unmet_kwh']:.4f}",
        f"{base.loc['qlearning', 'mean_daily_cost_pkr']:.2f}",
        f"{base.loc['qlearning', 'mean_daily_unmet_kwh']:.4f}",
        f"{base.loc['qlearning', 'std_across_seeds_daily_cost_pkr']:.2f}",
        f"{base.loc['qlearning', 'std_across_seeds_daily_unmet_kwh']:.4f}",
    ]
    for row in experiment.itertuples():
        values.extend([f"{row.mean_daily_cost_pkr:.2f}",
                       f"{row.mean_daily_unmet_kwh:.4f}",
                       f"{row.std_across_seeds_daily_cost_pkr:.2f}",
                       f"{row.std_across_seeds_daily_unmet_kwh:.4f}"])
    missing = sorted({value for value in values if value not in report})
    if missing:
        raise ValueError(f"Report Markdown does not match saved CSV figures: {missing}")
    return values


def build_document(source, destination, title, kind, subtitle, style):
    doc = AcademicDoc(destination, title)
    content = markdown_story(source, kind, style)
    if kind == "report":
        toc = TableOfContents()
        toc.levelStyles = [style["toc0"], style["toc1"]]
        story = [Spacer(1, 1), PageBreak(), Paragraph("Contents", style["h1"]),
                 Paragraph("Numbered sections and supporting evidence", style["body"]),
                 toc, PageBreak()] + content
        doc.multiBuild(story, onFirstPage=cover_canvas, onLaterPages=body_canvas)
    else:
        story = title_block(title, subtitle, style) + content
        doc.multiBuild(story, onFirstPage=body_canvas, onLaterPages=body_canvas)


def verify_and_render():
    """Check A4 geometry, content, embedded figures and render every page for visual QA."""
    render_dir = TMP / "rendered"
    render_dir.mkdir(parents=True, exist_ok=True)
    counts = {}
    for _, filename, _, kind, _ in DOCUMENTS:
        path = OUT / filename
        with fitz.open(path) as pdf:
            if pdf.page_count < 1:
                raise ValueError(f"Empty PDF: {path}")
            counts[filename] = pdf.page_count
            extracted = "\n".join(page.get_text() for page in pdf)
            if "flowchart LR" in extracted or "flowchart TD" in extracted or "```" in extracted:
                raise ValueError(f"Raw Markdown or Mermaid found in {filename}")
            for page_index, page in enumerate(pdf):
                if abs(page.rect.width - PAGE_W) > .6 or abs(page.rect.height - PAGE_H) > .6:
                    raise ValueError(f"Non-A4 page in {filename}")
                if not page.get_text().strip():
                    raise ValueError(f"Page {page_index + 1} has no readable text: {filename}")
                for block in page.get_text("dict")["blocks"]:
                    if block.get("type") != 0:
                        continue
                    for line in block.get("lines", []):
                        for span in line.get("spans", []):
                            x0, y0, x1, y1 = span["bbox"]
                            if x0 < -1 or y0 < -1 or x1 > PAGE_W + 1 or y1 > PAGE_H + 1:
                                raise ValueError(f"Clipped text on page {page_index + 1}: {filename}")
                pixmap = page.get_pixmap(matrix=fitz.Matrix(1.35, 1.35), alpha=False)
                pixmap.save(render_dir / f"{path.stem}-p{page_index + 1:02d}.png")
            if kind == "report":
                if sum(len(page.get_images(full=True)) for page in pdf) < 4:
                    raise ValueError("Report is missing embedded plots or rendered equations.")
                for value in ("370.83", "267.95", "0.2611", "0.5391", "274.71", "0.0895"):
                    if value not in extracted:
                        raise ValueError(f"Expected saved result {value} missing from report PDF.")
                for detail in ("University of Lahore", "BS Embedded Systems",
                               "Ms. Roufa Asghar", "10 December 2026", "[STUDENT NAME]"):
                    if detail not in extracted:
                        raise ValueError(f"Cover detail missing: {detail}")
            if kind == "architecture" and pdf.page_count < 6:
                raise ValueError("Architecture PDF needs one readable page per diagram.")
        # Compact contact sheets keep every rendered page available for visual inspection.
        pages = sorted(render_dir.glob(f"{path.stem}-p*.png"))
        thumb_w, thumb_h = 220, 322
        columns = 3
        rows = (len(pages) + columns - 1) // columns
        sheet = PILImage.new("RGB", (columns * (thumb_w + 18) + 18,
                                      rows * (thumb_h + 28) + 18), "#E7EEF1")
        draw = ImageDraw.Draw(sheet)
        for index, page_file in enumerate(pages):
            with PILImage.open(page_file) as bitmap:
                thumb = ImageOps.contain(bitmap, (thumb_w, thumb_h))
            x = 18 + (index % columns) * (thumb_w + 18)
            y = 18 + (index // columns) * (thumb_h + 28)
            sheet.paste(thumb, (x, y))
            draw.text((x + 4, y + thumb_h + 2), f"Page {index + 1}", fill="#17324D")
        sheet.save(TMP / f"contact_{path.stem}.png")
    return counts


def main():
    register_fonts()
    OUT.mkdir(parents=True, exist_ok=True)
    TMP.mkdir(parents=True, exist_ok=True)
    check_source_results()
    style = styles()
    for source_name, output_name, title, kind, subtitle in DOCUMENTS:
        source = (DOCS / source_name).resolve()
        build_document(source, OUT / output_name, title, kind, subtitle, style)
    counts = verify_and_render()
    for name, count in counts.items():
        print(f"{name}: {count} A4 pages")
    print("Saved-result figures, equations and rendered page geometry verified.")


if __name__ == "__main__":
    main()
