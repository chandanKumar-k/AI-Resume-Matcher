"""In-memory, searchable PDF report with text wrapping and page breaks."""
import re
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Table, TableStyle

from coach import changes

NAVY, BLUE, TEAL, MUTED = "#172849", "#344BA6", "#0D7568", "#475979"
LABEL = {"supported": "In context", "listed": "Listed", "missing": "Missing"}


def fonts():
    for directory, normal, bold in [
        ("C:/Windows/Fonts", "arial", "arialbd"),
        ("/usr/share/fonts/truetype/dejavu", "DejaVuSans", "DejaVuSans-Bold"),
        ("/System/Library/Fonts/Supplemental", "Arial", "Arial Bold"),
    ]:
        files = [Path(directory, name + ".ttf") for name in (normal, bold)]
        if all(f.is_file() for f in files):
            for key, file in zip(("ML", "ML-B"), files):
                pdfmetrics.registerFont(TTFont(key, str(file)))
            return "ML", "ML-B"
    return "Helvetica", "Helvetica-Bold"


REG, BOLD = fonts()


def frame(c, doc):
    width, height = A4
    c.saveState()
    c.setFillColor(colors.HexColor(NAVY))
    c.rect(0, height - 53, width, 53, fill=1, stroke=0)
    c.setFillColor(colors.HexColor("#67E1C6"))
    c.rect(43, height - 34, 4, 16, fill=1, stroke=0)
    c.setFillColor(colors.white)
    c.setFont(BOLD, 15)
    c.drawString(55, height - 32, "Matchlens")
    c.setFont(REG, 9)
    c.drawRightString(width - 43, height - 31, "RESUME REVIEW     /     LOCAL ANALYSIS")
    c.setFillColor(colors.HexColor(MUTED))
    c.setFont(REG, 8)
    c.drawString(43, 28, "Private  /  Check excerpts before sharing this report.")
    c.drawRightString(width - 43, 28, f"Matchlens     /     {doc.page}")
    c.restoreState()


def para(text, size=9.5, color=MUTED, bold=False, before=0, after=5, keep=False):
    text = re.sub(r"[\x00-\x08\x0b-\x1f]", " ", str(text))
    style = ParagraphStyle("line", fontName=BOLD if bold else REG, textColor=colors.HexColor(color),
                           fontSize=size, leading=size*1.43, spaceBefore=before, spaceAfter=after,
                           keepWithNext=keep, splitLongWords=True, allowOrphans=1, allowWidows=1)
    return Paragraph(escape(text).replace("\n","<br/>"), style)


def make_pdf(report, old=None):
    out = BytesIO()
    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=37, rightMargin=37, topMargin=67,
                            bottomMargin=47, title="Matchlens | Resume review", author="Matchlens")
    flow = [para(report.get("title") or "Resume review", 19, NAVY, True, after=13)]
    add = flow.append

    def section(text):
        add(para(text, 13, BLUE, True, 12, 6, True))

    def item(title, text, color=NAVY):
        add(para(title, 10, color, True, 5, 1, True))
        add(para(text))

    t = report["totals"]
    metrics = [(str(report["score"])+"%" if report["score"] is not None else "N/A", "Skill coverage")]
    metrics += [(f"{t[k]['found']} / {t[k]['total']}", k.capitalize()) for k in ("required", "preferred")]
    metrics.append((str(t["supported"]), "In context"))
    bar = Table([[[para(v, 16, TEAL if i==0 else NAVY, True, after=0), para(k,9)]
                  for i,(v,k) in enumerate(metrics)]], colWidths=[(doc.width-12)/4]*4, spaceAfter=10)
    bar.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),colors.HexColor("#EDF3FB")),
                             ("LEFTPADDING",(0,0),(-1,-1),12), ("TOPPADDING",(0,0),(-1,-1),8),
                             ("BOTTOMPADDING",(0,0),(-1,-1),8)]))
    add(bar)
    add(para(f"{report['points']} of {report['possible']} points. Required skills count twice and preferred skills once. "
             "Both listed and contextual mentions count. Extra terms do not affect coverage."))
    add(para("Coverage measures detected terms. Verify project links and related clues before editing your resume. "
             "This report cannot predict a hiring decision."))
    section("Next steps")
    for key, title, action in [
        ("missing", "Check required gaps", "Show an example only if you have used the skill."),
        ("listed", "Connect skills to a project", "Describe the work and a result you can verify.")]:
        skills = [r["skill"] for r in report["skills"] if r["status"]==key and (key=="listed" or r["priority"]=="required")]
        if skills:
            item(title, ", ".join(skills[:8])+". "+action)
    if not any(r["status"]=="listed" or (r["priority"]=="required" and r["status"]=="missing") for r in report["skills"]):
        add(para("Review the individual job lines and confirm experience, scope and other constraints."))
    if old:
        section("Draft comparison")
        add(para(changes(old,report)))
    review = report["review"]
    section("Readability and structure")
    for check in review["checks"]:
        item(("OK   /   " if check["ok"] else "Review   /   ")+check["title"], check["detail"],
             TEAL if check["ok"] else NAVY)
    if review["edits"]:
        section("Bullet suggestions")
        add(para("Replace all bracketed text with verified details."))
        for edit in review["edits"]:
            item(edit["reason"], edit["original"])
            add(para("Draft   /   "+edit["draft"],color=TEAL))
    for priority in ("required", "preferred"):
        rows = [s for s in report["skills"] if s["priority"]==priority]
        if rows:
            section(priority.title()+" skills")
        for row in rows:
            hint = row["hint"]
            item(row["skill"]+"    /    "+LABEL[row["status"]],
                 (row["source"]+"   ·   "+row["evidence"]) if row["evidence"] else
                 ("Verify this clue   /   "+hint["text"]+"   ·   "+hint["why"] if hint else "No explicit mention found."))
    if report["tracking"]:
        section("Additional terms   /   Excluded from coverage")
        for row in report["tracking"]:
            item(row["skill"]+"    /    "+LABEL[row["status"]], row["evidence"] or "No mention found.")
    section("Job lines and resume evidence")
    add(para("Excerpt ranking uses " + ("TF-IDF and MiniLM." if report["model"] else "TF-IDF.")))
    for line in report["requirements"]:
        item(line["job"], line["evidence"] or "Review manually.")
    doc.build(flow, onFirstPage=frame, onLaterPages=frame)
    return out.getvalue()

