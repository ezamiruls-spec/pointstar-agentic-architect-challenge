"""Render the one-page assessment architecture summary.

Install ReportLab 4.4.9 in a separate documentation environment. Run from
the repository root with: python tools/generate_architecture_pdf.py Architecture-Summary.pdf
On systems without Windows fonts, provide the directory containing Segoe UI
regular and bold font files using --font-dir.
"""

import argparse
import os
from math import atan2, cos, sin
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

WIDTH, HEIGHT = landscape(A4)
parser = argparse.ArgumentParser(description="Render the assessment architecture summary.")
parser.add_argument("output", type=Path)
windows = os.environ.get("WINDIR")
parser.add_argument("--font-dir", type=Path, default=Path(windows) / "Fonts" if windows else None)
args = parser.parse_args()
if args.font_dir is None:
    parser.error("Provide --font-dir with the Segoe UI font directory.")
FONTS = args.font_dir
pdfmetrics.registerFont(TTFont("Segoe", str(FONTS / "segoeui.ttf")))
pdfmetrics.registerFont(TTFont("SegoeBold", str(FONTS / "segoeuib.ttf")))

canvas = Canvas(str(args.output), pagesize=(WIDTH, HEIGHT), pageCompression=1)
canvas.setTitle("PointStar Agentic Architect Challenge - Architecture Summary")
canvas.setAuthor("Ezamirul Syakir bin Shekh Abdul Halim")
canvas.setSubject("Developer Intern Assessment architecture and verification")

INK, SUB, LINE = "#172a40", "#405b72", "#8094a7"
BLUE = TEAL = PURPLE = "#183652"
CARD, STROKE = "#ffffff", "#c9cfd5"


def panel(x, y, w, h, fill, border=None, radius=0):
    canvas.setFillColor(HexColor(fill))
    canvas.setStrokeColor(HexColor(border or fill))
    canvas.setLineWidth(0.7)
    canvas.rect(x, HEIGHT - y - h, w, h, fill=1, stroke=bool(border))


def write(x, y, value, size=10, color=INK, bold=False, align="left"):
    font = "SegoeBold" if bold else "Segoe"
    canvas.setFont(font, size)
    canvas.setFillColor(HexColor(color))
    getattr(canvas, {"left": "drawString", "center": "drawCentredString"}[align])(x, HEIGHT - y, value)


def block(x, y, w, value, size=9.1, leading=12.1, color=SUB):
    words = value.split()
    line = ""
    for word in words:
        trial = f"{line} {word}" if line else word
        if pdfmetrics.stringWidth(trial, "Segoe", size) > w and line:
            write(x, y, line, size, color)
            y += leading
            line = word
        else:
            line = trial
    if line:
        write(x, y, line, size, color)
    return y


def connector(points, arrow=True, color=LINE, dashed=False):
    canvas.setStrokeColor(HexColor(color))
    canvas.setLineWidth(0.85)
    if dashed:
        canvas.setDash(2.1, 1.6)
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        canvas.line(x1, HEIGHT - y1, x2, HEIGHT - y2)
    canvas.setDash()
    if arrow:
        x, y = points[-1]
        old_x, old_y = points[-2]
        heading = atan2(y - old_y, x - old_x)
        canvas.setFillColor(HexColor(color))
        shape = canvas.beginPath()
        shape.moveTo(x, HEIGHT - y)
        for tip in (heading + 2.65, heading - 2.65):
            shape.lineTo(x + 4.6 * cos(tip), HEIGHT - (y + 4.6 * sin(tip)))
        shape.close()
        canvas.drawPath(shape, fill=1, stroke=0)


def node(x, y, w, label, fill="#f3f6f9", size=9.2, border=STROKE, color=INK):
    labels = label.split("|")
    panel(x, y, w, 27, fill, border)
    baselines = [y + 17] if len(labels) == 1 else [y + 10.8, y + 21.3]
    for baseline, phrase in zip(baselines, labels):
        assert pdfmetrics.stringWidth(phrase, "SegoeBold", size) <= w - 6, phrase
        write(x + w / 2, baseline, phrase, size, color, bold=True, align="center")


def card(x, title, theme):
    panel(x, 116, 250, 283, CARD, STROKE)
    write(x + 14, 143, title, 12.3, theme, bold=True)
    connector([(x + 14, 151), (x + 236, 151)], arrow=False, color=STROKE)


def decision(x, top, width, height, first, second):
    canvas.setFillColor(HexColor("#f3f4f5"))
    canvas.setStrokeColor(HexColor(BLUE))
    canvas.setLineWidth(0.7)
    points = [(x, top), (x + width / 2, top + height / 2),
              (x, top + height), (x - width / 2, top + height / 2)]
    shape = canvas.beginPath()
    shape.moveTo(points[0][0], HEIGHT - points[0][1])
    for px, py in points[1:]:
        shape.lineTo(px, HEIGHT - py)
    shape.close()
    canvas.drawPath(shape, fill=1, stroke=1)
    write(x, top + 18, first, 8.2, BLUE, bold=True, align="center")
    write(x, top + 28, second, 8.2, BLUE, bold=True, align="center")


canvas.setFillColor(HexColor("#ffffff"))
canvas.rect(0, 0, WIDTH, HEIGHT, fill=1, stroke=0)
write(32, 33, "Architecture Summary", 10, SUB, bold=True)
write(32, 59, "PointStar Agentic Architect Challenge", 24, BLUE, bold=True)
write(32, 78, "Ezamirul Syakir bin Shekh Abdul Halim", 11.2, INK)
write(32, 96, "Objective: triage support emails, summarize web pages, and answer questions from one document.", 9.6, SUB)
connector([(32, 106), (810, 106)], arrow=False, color=STROKE)

# Part 1. The queue is terminal, and the drafting branch alone loads dependencies.
x = 32
card(x, "1. Customer support", BLUE)
center = x + 125
for y1, y2 in [(189, 198), (225, 230)]:
    connector([(center, y1), (center, y2)])
connector([(center, 269), (center, 275), (x + 55, 275), (x + 55, 291)])
connector([(center, 275), (x + 176, 275), (x + 176, 291)])
connector([(x + 176, 318), (x + 176, 323)])
connector([(x + 176, 350), (x + 176, 355)])
node(x + 14, 162, 222, "Validate inbound JSON email")
node(x + 14, 198, 222, "SQLite: deduplicate and count contacts")
decision(center, 230, 222, 39, "Critical mention or fourth", "contact in seven days?")
write(x + 30, 285, "YES", 7.7, BLUE, bold=True)
write(x + 184, 285, "NO", 7.7, BLUE, bold=True)
node(x + 14, 291, 82, "Human queue", "#edf0f2", 8.9, STROKE, BLUE)
block(x + 17, 334, 75, "Record reason. Draft skipped.", 8.5, 10.5)
node(x + 116, 291, 120, "Classify email", size=8.8)
node(x + 116, 323, 120, "Approved FAQ or PDF", size=8.8)
node(x + 116, 355, 120, "Guarded draft / fallback", size=8.8)

# Part 2. Each arrow is a step in the pipeline.
x = 296
card(x, "2. Web summarization", TEAL)
nodes = [
    (162, "Public URL or local fixture"),
    (199, "Fetch HTTP(S) from validated public IP"),
    (236, "Ordered main-content extraction"),
    (273, "Bounded chunks and summaries"),
    (310, "Consolidate within limits"),
    (347, "150-word default cap, compress or clip"),
]
for (current, _), (following, _) in zip(nodes, nodes[1:]):
    connector([(x + 125, current + 27), (x + 125, following)])
for y, label in nodes:
    emphasis = y in {199, 347}
    node(x + 14, y, 222, label, "#edf0f2" if emphasis else "#f7f7f8",
         border=STROKE, color=TEAL if emphasis else INK)

# Part 3. The dashed link represents retrieval before optional arithmetic.
x = 560
card(x, "3. Document intelligence", PURPLE)
middles = [x + 47, x + 125, x + 203]
connector([(x + 125, 189), (x + 125, 202)])
connector([(x + 125, 229), (x + 125, 243), (middles[0], 243), (middles[0], 261)])
connector([(x + 125, 243), (middles[2], 243), (middles[2], 261)])
connector([(x + 125, 243), (x + 125, 261)])
for middle in middles:
    connector([(middle, 288), (middle, 331)], arrow=False)
connector([(middles[0], 331), (middles[2], 331)], arrow=False)
connector([(x + 125, 331), (x + 125, 347)])
connector([(middles[1], 298), (middles[2], 298)], color=PURPLE, dashed=True)
node(x + 14, 162, 222, "Streamlit chat and thread ID")
node(x + 14, 202, 222, "LangGraph: select and validate route", "#edf0f2", 9.3, STROKE, PURPLE)
node(x + 14, 261, 66, "Session memory|or direct reply", size=7.4)
node(x + 92, 261, 66, "Document|retrieval", size=8.3)
node(x + 170, 261, 66, "Restricted|calculator", size=8.3)
panel(x + 134, 303, 60, 17, "#ffffff", radius=2)
write(x + 164, 314, "If needed", 7.7, PURPLE, align="center")
node(x + 14, 347, 222, "Grounded answer or fallback", "#edf0f2", 9.2, STROKE, PURPLE)

# Shared evidence and operational trade-offs.
panel(32, 412, 778, 143, CARD, STROKE)
for axis in (293, 553):
    connector([(axis, 426), (axis, 541)], arrow=False, color=STROKE)

write(46, 433, "Shared infrastructure", 11.5, BLUE, bold=True)
block(46, 450, 230, "Python 3.11, shared mock and Gemini adapter, dotenv configuration, sanitized logging, and pytest.")
block(46, 480, 230, "SQLite and pypdf for support, urllib3 and BeautifulSoup for web, LangGraph and Streamlit for document chat.")
block(46, 515, 230, "No model controls escalation, approved policy text, or calculator arguments.", 9.1)

write(307, 433, "Decisions and failure handling", 11.5, TEAL, bold=True)
block(307, 450, 230, "Incident detection and HTML extraction use heuristics. Coverage depends on wording and page structure. Missing evidence triggers fallback.")
block(307, 488, 230, "Gemini can be unavailable. Support and document routes can fall back locally. Mock mode supports offline demos.")
block(307, 526, 230, "Chat memory is stored in process. Sustained load was not measured.", 9.1)

write(568, 433, "Verified evidence", 11.5, PURPLE, bold=True)
block(568, 450, 225, "153 tests passed in both existing and clean environments. Live Gemini 3.1 Flash-Lite verified for all three parts.")
block(568, 488, 225, "Mock fixture: largest prompt 24,905 to 2,727 characters (about 89% smaller). All 2,183 labeled relevant words retained.")
block(568, 526, 225, "Mock benchmark results are fixture-specific. Live latency was not benchmarked.", 9.1)

connector([(32, 565), (810, 565)], arrow=False, color=STROKE)
write(32, 580, "Developer Intern Assessment | December 2026", 8.3, SUB)
canvas.showPage()
canvas.save()
