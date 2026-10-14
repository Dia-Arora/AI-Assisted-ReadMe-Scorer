"""Build the project presentation from the real reports (needs: pip install python-pptx).

Usage: python presentation/make_deck.py presentation/README_Quality_MLOps_Phase1.pptx
"""
import sys
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT = Path("/Users/diaa/Documents/mlops")
FIG = ROOT / "reports" / "figures"
OUT = Path(sys.argv[1])

NAVY = RGBColor(0x14, 0x23, 0x3A)      # dominant dark
INK = RGBColor(0x22, 0x2B, 0x36)       # body text
MUTED = RGBColor(0x5B, 0x67, 0x75)
TEAL = RGBColor(0x1F, 0x8A, 0x83)      # secondary
AMBER = RGBColor(0xE8, 0x9F, 0x2B)     # accent
TINT = RGBColor(0xEE, 0xF3, 0xF6)      # card background
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
ICE = RGBColor(0xC9, 0xD8, 0xE6)
HEAD, BODY = "Cambria", "Calibri"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]
W = 13.333


# ---------------------------------------------------------------- helpers
def bg(slide, color):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def text(slide, x, y, w, h, runs, size=16, color=INK, font=BODY, bold=False, align=PP_ALIGN.LEFT,
         anchor=MSO_ANCHOR.TOP, italic=False, name=None, spacing=6):
    """runs: str, or list of paragraphs; a paragraph is str or list of (text, opts) tuples."""
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        box.name = name
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    paras = [runs] if isinstance(runs, str) else runs
    for i, para in enumerate(paras):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(spacing)
        parts = [(para, {})] if isinstance(para, str) else para
        for t, opts in parts:
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = opts.get("font", font)
            f.size = Pt(opts.get("size", size))
            f.bold = opts.get("bold", bold)
            f.italic = opts.get("italic", italic)
            f.color.rgb = opts.get("color", color)
    return box


def bullets(slide, x, y, w, h, items, size=16, color=INK, spacing=8):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, item in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.space_after = Pt(spacing)
        parts = [(item, {})] if isinstance(item, str) else item
        # real bullet via XML (python-pptx has no API for bullet chars)
        pPr = p._p.get_or_add_pPr()
        pPr.set("marL", str(int(Inches(0.25))))
        pPr.set("indent", str(-int(Inches(0.25))))
        bu = pPr.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}buChar",
                             {"char": "•"})
        buclr = pPr.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}buClr", {})
        srgb = buclr.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}srgbClr",
                                 {"val": "1F8A83"})
        buclr.append(srgb)
        pPr.append(buclr)
        pPr.append(bu)
        for t, opts in parts:
            r = p.add_run()
            r.text = t
            r.font.name = BODY
            r.font.size = Pt(opts.get("size", size))
            r.font.bold = opts.get("bold", False)
            r.font.color.rgb = opts.get("color", color)
    return box


def card(slide, x, y, w, h, fill=TINT, name=None):
    shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w),
                                 Inches(h))
    shp.adjustments[0] = 0.08
    shp.fill.solid()
    shp.fill.fore_color.rgb = fill
    shp.line.fill.background()
    shp.shadow.inherit = False
    if name:
        shp.name = name
    return shp


def badge(slide, x, y, label, fill=TEAL, d=0.55, size=16):
    c = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(x), Inches(y), Inches(d), Inches(d))
    c.fill.solid()
    c.fill.fore_color.rgb = fill
    c.line.fill.background()
    c.shadow.inherit = False
    tf = c.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.name, r.font.size, r.font.bold, r.font.color.rgb = BODY, Pt(size), True, WHITE
    return c


def title(slide, t, sub=None):
    text(slide, 0.6, 0.45, W - 1.2, 0.8, t, size=34, font=HEAD, bold=True, color=NAVY,
         name="Title")
    if sub:
        text(slide, 0.6, 1.2, W - 1.2, 0.45, sub, size=16, color=MUTED, italic=True,
             name="Subtitle")


def footer(slide, n):
    text(slide, W - 1.4, 7.0, 0.8, 0.3, str(n), size=11, color=MUTED, align=PP_ALIGN.RIGHT)
    text(slide, 0.6, 7.0, 6, 0.3, "AI-Assisted Technical Documentation System", size=11,
         color=MUTED)


def picture(slide, path, x, y, w=None, h=None):
    kw = {}
    if w:
        kw["width"] = Inches(w)
    if h:
        kw["height"] = Inches(h)
    return slide.shapes.add_picture(str(path), Inches(x), Inches(y), **kw)


def stat(slide, x, y, w, value, label, color=NAVY, vsize=40, fill=TINT, h=1.6):
    card(slide, x, y, w, h, fill=fill)
    text(slide, x + 0.25, y + 0.2, w - 0.5, 0.8, value, size=vsize, font=HEAD, bold=True,
         color=color)
    text(slide, x + 0.25, y + h - 0.6, w - 0.5, 0.45, label, size=13, color=MUTED)


def bar_chart(slide, x, y, w, h, cats, vals, ttl, fmt, highlight, max_val=None, color=TEAL):
    data = CategoryChartData()
    data.categories = cats
    data.add_series(ttl, vals)
    gf = slide.shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, Inches(x), Inches(y), Inches(w),
                                Inches(h), data)
    ch = gf.chart
    ch.has_legend = False
    ch.has_title = True
    ch.chart_title.text_frame.text = ttl
    tp = ch.chart_title.text_frame.paragraphs[0]
    tp.runs[0].font.size, tp.runs[0].font.name = Pt(14), BODY
    tp.runs[0].font.color.rgb, tp.runs[0].font.bold = INK, True
    plot = ch.plots[0]
    plot.gap_width = 45
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.number_format, dl.number_format_is_linked = fmt, False
    dl.position = XL_LABEL_POSITION.OUTSIDE_END
    dl.font.size, dl.font.name, dl.font.color.rgb = Pt(12), BODY, INK
    ser = plot.series[0]
    ser.format.fill.solid()
    ser.format.fill.fore_color.rgb = color
    for i in highlight:
        pt = ser.points[i]
        pt.format.fill.solid()
        pt.format.fill.fore_color.rgb = AMBER
    ca = ch.category_axis
    ca.reverse_order = True
    ca.tick_labels.font.size, ca.tick_labels.font.name = Pt(12), BODY
    ca.tick_labels.font.color.rgb = INK
    ca.format.line.color.rgb = ICE
    va = ch.value_axis
    va.visible = False
    va.has_major_gridlines = False
    va.minimum_scale = 0
    if max_val:
        va.maximum_scale = max_val
    return gf


def arrow(slide, x1, y1, x2, y2, color=MUTED):
    c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2),
                                   Inches(y2))
    c.line.color.rgb = color
    c.line.width = Pt(1.75)
    ln = c.line._get_or_add_ln()
    tail = ln.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}tailEnd",
                          {"type": "triangle", "w": "med", "len": "med"})
    ln.append(tail)
    return c


def node(slide, x, y, w, h, label, sub=None, fill=WHITE, border=TEAL, tcolor=NAVY, scolor=MUTED):
    s = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w),
                               Inches(h))
    s.adjustments[0] = 0.15
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    s.line.color.rgb = border
    s.line.width = Pt(1.5)
    s.shadow.inherit = False
    tf = s.text_frame
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = PP_ALIGN.CENTER
    r = p.add_run()
    r.text = label
    r.font.name, r.font.size, r.font.bold, r.font.color.rgb = BODY, Pt(13), True, tcolor
    if sub:
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        r2 = p2.add_run()
        r2.text = sub
        r2.font.name, r2.font.size, r2.font.color.rgb = BODY, Pt(10.5), scolor
    return s


n = 0


def new_slide(dark=False):
    global n
    n += 1
    s = prs.slides.add_slide(BLANK)
    bg(s, NAVY if dark else WHITE)
    if not dark:
        footer(s, n)
    return s


# ================================================================ 1. title
s = new_slide(dark=True)
text(s, 0.8, 1.7, 11.5, 0.5, "PHASE 1 MLOPS PROJECT", size=16, color=AMBER, bold=True)
text(s, 0.8, 2.25, 11.5, 1.6, "AI-Assisted Technical Documentation System", size=46,
     font=HEAD, bold=True, color=WHITE)
text(s, 0.8, 3.9, 11, 0.9, "Predicting README documentation quality with machine learning, "
     "tracked end to end with Git, DVC and MLflow", size=20, color=ICE)
for i, (v, l) in enumerate([("933", "README files modelled"), ("38", "experiments tracked"),
                            ("0.900", "test macro-F1"), ("4.18", "test MAE (0-100 score)")]):
    x = 0.8 + i * 2.95
    text(s, x, 5.3, 2.7, 0.7, v, size=32, font=HEAD, bold=True, color=AMBER)
    text(s, x, 6.0, 2.7, 0.4, l, size=13, color=ICE)
s.notes_slide.notes_text_frame.text = (
    "Introduce the project: we built a machine-learning model that reads a software project's "
    "README file and predicts how good its documentation is. This is Phase 1: data, "
    "experiments and MLOps tooling. The four numbers preview the results we will show.")

# ================================================================ 2. problem
s = new_slide()
title(s, "Why predict README quality?",
      "The README is the first thing a developer reads, and quality varies hugely")
cards = [
    ("1", "The problem", "Poor READMEs slow down onboarding, adoption and contribution. "
     "Checking quality by hand does not scale to thousands of repositories."),
    ("2", "Our goal", "Given a README's text, automatically predict its documentation-quality "
     "score and whether it is good or bad."),
    ("3", "Phase 1 scope", "Data cleaning, EDA, features, baseline models, Git, DVC, MLflow and "
     "tests. The API, frontend, Docker and monitoring come in later phases."),
]
for i, (num, head, body) in enumerate(cards):
    x = 0.6 + i * 4.1
    card(s, x, 2.0, 3.8, 3.9)
    badge(s, x + 0.3, 2.3, num)
    text(s, x + 0.3, 3.05, 3.2, 0.5, head, size=20, font=HEAD, bold=True, color=NAVY)
    text(s, x + 0.3, 3.65, 3.2, 2.1, body, size=15)
text(s, 0.6, 6.2, 12, 0.5, [[("Two tasks on the same data:  ", {"bold": True, "color": NAVY}),
                             ("regression (predict the 0-100 score) and classification "
                              "(good vs bad).", {})]], size=16)
s.notes_slide.notes_text_frame.text = (
    "Explain the motivation and the two prediction tasks. Emphasise that Phase 1 is about a "
    "reproducible ML pipeline, not the user-facing app.")

# ================================================================ 3. dataset
s = new_slide()
title(s, "Dataset: GitHub Documentation (Kaggle)",
      "Three CSV files: documentation.csv, repositories.csv, summary_stats.csv")
stat(s, 0.6, 1.95, 2.85, "2,900", "files in documentation.csv")
stat(s, 3.6, 1.95, 2.85, "986", "repositories")
stat(s, 0.6, 3.75, 2.85, "944", "README.md files", color=TEAL)
stat(s, 3.6, 3.75, 2.85, "14", "file types in total")
picture(s, FIG / "raw_file_types.png", 6.8, 1.9, w=5.95)
text(s, 0.6, 5.65, 5.9, 1.2, [[("Key observation: ", {"bold": True, "color": NAVY}),
                               ("only README.md rows carry a quality score. All 1,956 other "
                                "files score 0, so we keep READMEs only.", {})]], size=15)
s.notes_slide.notes_text_frame.text = (
    "documentation.csv mixes many file types. The quality score (readme_quality_score) is only "
    "meaningful for README.md. repositories.csv adds metadata such as language and stars, used "
    "only in EDA; summary_stats.csv is a per-language summary and is not used for modelling.")

# ================================================================ 4. cleaning
s = new_slide()
title(s, "Cleaning: from 2,900 rows to 933 READMEs",
      "Reproducible script src/clean_data.py; the raw data is never modified")
steps = [("2,900", "Raw documentation.csv", "starting point"),
         ("944", "Keep README files", "−1,956 other file types"),
         ("943", "Drop empty text", "−1 whitespace-only README"),
         ("943", "Drop invalid scores", "−0 (none missing or outside 0-100)"),
         ("933", "One README per repository", "−10 repos collected twice"),
         ("933", "Drop duplicate text", "−0 across different repos")]
for i, (v, head, why) in enumerate(steps):
    x = 0.6 + i * 2.07
    fill = NAVY if i in (0, 5) else TINT
    card(s, x, 2.1, 1.85, 2.9, fill=fill)
    text(s, x + 0.15, 2.35, 1.55, 0.7, v, size=30, font=HEAD, bold=True,
         color=AMBER if i in (0, 5) else NAVY, align=PP_ALIGN.CENTER)
    text(s, x + 0.15, 3.25, 1.55, 0.7, head, size=14, bold=True,
         color=WHITE if i in (0, 5) else NAVY, align=PP_ALIGN.CENTER)
    text(s, x + 0.15, 4.05, 1.55, 0.8, why, size=12, color=ICE if i in (0, 5) else MUTED,
         align=PP_ALIGN.CENTER)
    if i < 5:
        arrow(s, x + 1.86, 3.55, x + 2.06, 3.55)
bullets(s, 0.6, 5.45, 12, 1.4, [
    "Every step's row count and reason is saved to reports/cleaning_log.json",
    "No missing values in documentation.csv; no identical README shared by two different "
    "repositories"], size=15)
s.notes_slide.notes_text_frame.text = (
    "Walk through each cleaning step left to right. The 10 duplicate rows were the same "
    "repository collected twice with identical text, so we kept the latest copy.")

# ================================================================ 5. EDA
s = new_slide()
title(s, "EDA: the score follows README structure",
      "Spearman correlation with the score is 0.77-0.80 for length, headings and code blocks")
picture(s, FIG / "structure_vs_score.png", 0.6, 1.85, w=12.1)
card(s, 0.6, 5.75, 12.1, 1.05)
text(s, 0.85, 5.88, 11.6, 0.85, [[("Honest limitation: ", {"bold": True, "color": NAVY}),
                                  ("the score looks rule-generated, so our models learn to "
                                   "reproduce those rules, not human judgement of "
                                   "documentation quality.", {})]], size=16,
     anchor=MSO_ANCHOR.MIDDLE)
s.notes_slide.notes_text_frame.text = (
    "Longer READMEs with more headings and code blocks get higher scores. Correlations this "
    "strong suggest a rule-based scoring formula. We say clearly that the model predicts this "
    "score, not true human-perceived quality, because nobody validated it against people.")

# ================================================================ 6. target
s = new_slide()
title(s, "Choosing the prediction target",
      "The score is near-continuous (0-95, 87 distinct values, median 62), so we model it two ways")
picture(s, FIG / "score_distribution.png", 0.6, 1.9, w=6.0)
card(s, 7.0, 1.9, 5.7, 1.95)
badge(s, 7.25, 2.15, "R", fill=TEAL)
text(s, 8.0, 2.15, 4.5, 0.45, "Regression", size=20, font=HEAD, bold=True, color=NAVY)
text(s, 8.0, 2.65, 4.5, 1.1, "Predict the 0-100 score directly. Most faithful to the label. "
     "Metrics: MAE, RMSE, R².", size=15)
card(s, 7.0, 4.05, 5.7, 2.65)
badge(s, 7.25, 4.3, "C", fill=AMBER)
text(s, 8.0, 4.3, 4.5, 0.45, "Classification", size=20, font=HEAD, bold=True, color=NAVY)
text(s, 8.0, 4.8, 4.5, 1.8, "Good = score ≥ 61, the median of the training set (balanced "
     "classes: 338 good / 315 bad in train). A convenient cut-off, not a validated standard. "
     "Metrics: accuracy, precision, recall, macro-F1.", size=15)
s.notes_slide.notes_text_frame.text = (
    "We did not invent a 'good' threshold. We used the training-set median so the two classes "
    "are balanced, and we computed it from training data only to avoid leakage. We state "
    "that 61 is not an official quality standard.")

# ================================================================ 7. leakage
s = new_slide()
title(s, "Preventing data leakage",
      "Train / validation / test = 653 / 139 / 141 READMEs (70 / 15 / 15)")
items = [
    ("Group split", "GroupShuffleSplit: one repository is only ever in one split"),
    ("Near-duplicates", "READMEs with character 5-gram cosine ≥ 0.8 (32 pairs) are grouped "
     "together, so look-alikes can't cross splits"),
    ("Train-only fitting", "TF-IDF and scaling live inside scikit-learn Pipelines; the "
     "threshold uses training scores only"),
    ("Test set untouched", "Models are chosen on validation; the test set is scored once at "
     "the end"),
]
for i, (h, b) in enumerate(items):
    y = 1.95 + i * 1.18
    badge(s, 0.6, y + 0.05, str(i + 1))
    text(s, 1.35, y, 5.6, 0.4, h, size=18, bold=True, color=NAVY)
    text(s, 1.35, y + 0.42, 5.6, 0.7, b, size=14)
card(s, 7.4, 1.95, 5.3, 4.7, fill=NAVY)
text(s, 7.75, 2.2, 4.7, 0.5, "Automated checks (check stage)", size=18, bold=True, color=WHITE)
text(s, 7.75, 2.75, 4.7, 1.0, "10 / 10 passed", size=44, font=HEAD, bold=True, color=AMBER)
bullets(s, 7.75, 3.85, 4.7, 2.7, [
    "0 repositories shared between splits",
    "0 identical texts across splits",
    "Highest cross-split similarity 0.76 (< 0.8)",
    "TF-IDF vocabulary = fit on train only",
    "Same 20,014 feature columns everywhere",
    "Retraining with seed 42 gives identical predictions"], size=14, color=WHITE, spacing=4)
s.notes_slide.notes_text_frame.text = (
    "Leakage would make results look better than they really are. src/check_pipeline.py runs "
    "inside dvc repro and fails the pipeline if any check fails. All 10 passed, so the "
    "original split was kept.")

# ================================================================ 8. features & models
s = new_slide()
title(s, "Features and candidate models",
      "Each model is a scikit-learn Pipeline, so preprocessing is fitted on training data only")
card(s, 0.6, 1.95, 5.9, 1.85)
text(s, 0.9, 2.15, 5.4, 0.45, "Text features", size=19, font=HEAD, bold=True, color=TEAL)
text(s, 0.9, 2.65, 5.4, 1.4, "TF-IDF of words and 2-word phrases: up to 20,000 terms, "
     "min_df 2, sublinear term frequency", size=15)
card(s, 0.6, 4.05, 5.9, 2.2)
text(s, 0.9, 4.25, 5.4, 0.45, "14 structure features", size=19, font=HEAD, bold=True,
     color=TEAL)
text(s, 0.9, 4.75, 5.4, 1.4, "Characters, words, lines, headings, code blocks, links, images, "
     "list items, table rows, badges, and install / usage / license / contributing sections "
     "(log-scaled)", size=15)
text(s, 6.9, 1.95, 5.8, 0.45, "Classification (20 runs)", size=19, font=HEAD, bold=True,
     color=NAVY)
bullets(s, 6.9, 2.45, 5.8, 2.0, [
    "Majority-class baseline", "TF-IDF + Logistic Regression / Linear SVM / Naive Bayes",
    "TF-IDF + structure + Logistic Regression",
    "Structure + HistGradientBoosting / LightGBM", "TF-IDF + structure + LightGBM"], size=14,
    spacing=3)
text(s, 6.9, 4.05, 5.8, 0.45, "Regression (18 runs)", size=19, font=HEAD, bold=True,
     color=NAVY)
bullets(s, 6.9, 4.55, 5.8, 1.7, [
    "Mean baseline", "Ridge on TF-IDF, structure, or both",
    "Structure + HistGradientBoosting / LightGBM", "TF-IDF + structure + LightGBM"], size=14,
    spacing=3)
s.notes_slide.notes_text_frame.text = (
    "Small, limited hyperparameter grids: C for linear models, alpha for Ridge and Naive Bayes, "
    "learning rate and number of leaves for LightGBM. Every combination is a separate MLflow "
    "run, 38 in total.")

# ================================================================ 9. architecture
s = new_slide()
title(s, "MLOps pipeline in one command",
      "dvc repro reruns only the stages whose code, data or parameters changed")
y1, h1 = 2.05, 0.95
row = [("data/raw", "3 CSVs (DVC)"), ("inspect", "data report"), ("clean", "933 READMEs"),
       ("split", "653/139/141"), ("train", "38 MLflow runs")]
xs = [0.6 + i * 2.5 for i in range(5)]
for i, (lab, sub) in enumerate(row):
    node(s, xs[i], y1, 2.0, h1, lab, sub, fill=NAVY if i == 0 else WHITE,
         tcolor=WHITE if i == 0 else NAVY, scolor=ICE if i == 0 else MUTED)
    if i < 4:
        arrow(s, xs[i] + 2.0, y1 + h1 / 2, xs[i] + 2.5, y1 + h1 / 2)
node(s, 6.6, 3.55, 1.6, 0.85, "eda", "plots + report")
arrow(s, xs[3] + 1.0, y1 + h1, 7.4, 3.55)
outs = [("evaluate", "test set, once"), ("analyze", "importance + errors"),
        ("check", "leakage tests")]
for i, (lab, sub) in enumerate(outs):
    x = 8.55 + i * 1.5
    node(s, x, 3.55, 1.35, 0.85, lab, sub, border=AMBER)
    arrow(s, xs[4] + 1.0, y1 + h1, x + 0.67, 3.55)
tools = [("Git", "code, params, dvc.lock, small reports"),
         ("DVC", "raw + processed data, models; local remote ~/dvc-storage/mlops"),
         ("MLflow", "params, metrics, training time, data hashes, models; SQLite + mlartifacts"),
         ("PyTest", "23 tests: cleaning, splitting, metrics, LightGBM, prediction shapes")]
for i, (h, b) in enumerate(tools):
    x = 0.6 + i * 3.1
    card(s, x, 4.85, 2.9, 1.9)
    text(s, x + 0.25, 5.05, 2.4, 0.4, h, size=18, font=HEAD, bold=True, color=TEAL)
    text(s, x + 0.25, 5.5, 2.45, 1.2, b, size=13)
s.notes_slide.notes_text_frame.text = (
    "dvc.yaml defines eight stages. Git stores code and small files; DVC stores the large "
    "data and model files and keeps their hashes in Git, so any commit can be restored "
    "exactly. MLflow records every experiment locally, no server needed.")

# ================================================================ 10. classification results
s = new_slide()
title(s, "Classification results (validation set)",
      "Best run of each model family, validation macro-F1; amber = selected model")
cats = ["Majority baseline", "TF-IDF + Naive Bayes", "TF-IDF + LogReg", "TF-IDF + Linear SVM",
        "TF-IDF + struct + LightGBM", "Struct + LightGBM", "Struct + HistGB",
        "TF-IDF + struct + LogReg"]
vals = [0.365, 0.726, 0.791, 0.803, 0.889, 0.890, 0.896, 0.896]
bar_chart(s, 0.6, 1.8, 8.0, 5.0, cats, vals, "Validation macro-F1", "0.000", [7], max_val=1.05)
card(s, 8.9, 1.95, 3.8, 4.75)
text(s, 9.15, 2.15, 3.3, 0.4, "What we see", size=18, font=HEAD, bold=True, color=NAVY)
bullets(s, 9.15, 2.65, 3.35, 4.0, [
    "Adding structure features lifts text models from about 0.80 to about 0.90",
    "Structure-only boosting matches the best model",
    "LightGBM (0.888-0.890) did not beat simpler models",
    "All 20 runs: reports/classification_comparison.csv"], size=14, spacing=6)
s.notes_slide.notes_text_frame.text = (
    "Bars show the best hyperparameter setting of each family. TF-IDF + structure + Logistic "
    "Regression (C=1) and structure HistGradientBoosting tie at 0.896. Training time is under "
    "2.5 seconds for every model.")

# ================================================================ 11. regression results
s = new_slide()
title(s, "Regression results (validation set)",
      "Best run of each model family, validation MAE in score points (lower is better)")
cats = ["Mean baseline", "TF-IDF + Ridge", "Struct + Ridge", "TF-IDF + struct + Ridge",
        "Struct + HistGB", "Struct + LightGBM", "TF-IDF + struct + LightGBM"]
vals = [17.11, 8.93, 5.93, 5.45, 4.38, 4.28, 3.30]
bar_chart(s, 0.6, 1.8, 8.0, 5.0, cats, vals, "Validation MAE", "0.00", [6], max_val=19.5)
card(s, 8.9, 1.95, 3.8, 4.75)
text(s, 9.15, 2.15, 3.3, 0.4, "What we see", size=18, font=HEAD, bold=True, color=NAVY)
bullets(s, 9.15, 2.65, 3.35, 4.0, [
    "Every model beats the baseline (MAE 17.1)",
    "Tree models capture non-linear rules better than Ridge",
    "Adding words to LightGBM cuts MAE from 4.28 to 3.30 (−23%)",
    "Validation R² = 0.957 for the best model"], size=14, spacing=6)
s.notes_slide.notes_text_frame.text = (
    "The TF-IDF + structure LightGBM model (7 leaves, learning rate 0.05, 300 trees) is clearly "
    "best. The next best is the same model with learning rate 0.1 at 3.46.")

# ================================================================ 12. selection
s = new_slide()
title(s, "How the final models were selected",
      "Validation results only; the test set played no part in choosing")
rules = [("1", "Find the best validation score: macro-F1 (classification), MAE (regression)"),
         ("2", "Treat models within 0.01 macro-F1 or 0.1 MAE of the best as a near-tie"),
         ("3", "Among near-ties, choose the simplest model family")]
for i, (num, r) in enumerate(rules):
    y = 1.95 + i * 0.75
    badge(s, 0.6, y, num, d=0.5, size=14)
    text(s, 1.3, y + 0.05, 11.2, 0.5, r, size=16, anchor=MSO_ANCHOR.MIDDLE)
card(s, 0.6, 4.35, 5.95, 2.1)
text(s, 0.9, 4.55, 5.4, 0.4, "Classification", size=14, bold=True, color=AMBER)
text(s, 0.9, 4.9, 5.4, 0.5, "TF-IDF + structure + LogReg (C=1)", size=17,
     font=HEAD, bold=True, color=NAVY)
text(s, 0.9, 5.45, 5.4, 0.9, "Best macro-F1 0.896, tied with HistGB; 7 models within 0.01. "
     "Simplest of them: linear, fast, readable coefficients.", size=14)
card(s, 6.75, 4.35, 5.95, 2.1)
text(s, 7.05, 4.55, 5.4, 0.4, "Regression", size=14, bold=True, color=AMBER)
text(s, 7.05, 4.9, 5.4, 0.5, "TF-IDF + structure + LightGBM", size=17, font=HEAD, bold=True,
     color=NAVY)
text(s, 7.05, 5.45, 5.4, 0.9, "Lowest MAE 3.30; nothing within 0.1, so no tie-break. "
     "Chosen on accuracy, not because it is LightGBM.", size=14)
s.notes_slide.notes_text_frame.text = (
    "This rule is implemented in select_model() in src/train.py, with tolerances in "
    "params.yaml. It prevents choosing a complex model for a tiny, noisy gain on a validation "
    "set of only 139 READMEs.")

# ================================================================ 13. test results
s = new_slide()
title(s, "Final test results (141 untouched READMEs)",
      "Scored once, after selection; validation numbers shown for comparison")
stat(s, 0.6, 1.95, 2.9, "0.900", "test macro-F1 (val 0.896)", color=TEAL)
stat(s, 3.65, 1.95, 2.9, "0.901", "test accuracy (val 0.899)", color=TEAL)
stat(s, 0.6, 3.75, 2.9, "4.18", "test MAE (val 3.30)", color=AMBER)
stat(s, 3.65, 3.75, 2.9, "0.940", "test R² (val 0.957)", color=AMBER)
text(s, 0.6, 5.6, 6.0, 1.2, [[("Per class: ", {"bold": True, "color": NAVY}),
                              ("bad F1 0.894, good F1 0.907. Regression RMSE 5.81. Phase 1 "
                               "regressor scored test MAE 4.92, so round 2 improved it by "
                               "0.74.", {})]], size=14)
picture(s, FIG / "confusion_matrix.png", 6.95, 1.85, h=4.1)
text(s, 6.95, 6.05, 5.7, 0.7, "Test confusion matrix: 127 of 141 correct; 8 bad called good, "
     "6 good called bad", size=13, color=MUTED)
s.notes_slide.notes_text_frame.text = (
    "Test results are close to validation for classification. Regression test MAE is higher "
    "than validation, which is normal variation with only about 140 READMEs per split. Note: "
    "the test set was also scored in Phase 1, but it was never used to choose a model.")

# ================================================================ 14. importance
s = new_slide()
title(s, "Which features matter?",
      "Permutation importance on validation: shuffle one feature and measure the damage")
picture(s, FIG / "importance_structure_permutation.png", 0.6, 1.85, w=7.9)
card(s, 8.8, 1.95, 3.9, 4.6)
bullets(s, 9.05, 2.25, 3.45, 4.2, [
    [("Code blocks", {"bold": True}), (" matter most: shuffling them costs 0.17 F1 and "
                                       "+5.4 MAE", {})],
    [("Headings, links, length", {"bold": True}), (" come next", {})],
    [("Regressor top words: ", {"bold": True}), ("usage, license, install, example, badge", {})],
    [("Classifier top words", {"bold": True}), (" are topics (terraform, vue), a sign of "
                                                "overfitting", {})]], size=16, spacing=14)
text(s, 0.6, 5.0, 7.9, 1.6, "LightGBM gain and Logistic Regression coefficients are saved in "
     "reports/feature_importance_*.csv. The keyword words suggest the score's rules look for "
     "these words anywhere in the README, not only in headings.", size=14, color=MUTED)
s.notes_slide.notes_text_frame.text = (
    "Both models rely on the same structural signals. The useful words for regression are "
    "documentation keywords, which explains why adding TF-IDF helps LightGBM. The "
    "classifier's topic words are a weakness we plan to address.")

# ================================================================ 15. errors
s = new_slide()
title(s, "Error analysis (validation set)",
      "No repository names or README text are exposed; rows are identified by dataset id")
card(s, 0.6, 1.95, 5.95, 3.75)
text(s, 0.9, 2.15, 5.4, 0.45, "Classification: 14 / 139 wrong", size=19, font=HEAD,
     bold=True, color=NAVY)
text(s, 0.9, 2.75, 2.3, 0.9, "13 of 14", size=36, font=HEAD, bold=True, color=AMBER)
text(s, 3.25, 2.8, 3.1, 0.9, "errors have a true score within 10 points of the threshold "
     "(61)", size=14)
bullets(s, 0.9, 3.9, 5.4, 2.8, [
    "Error rate: 23% near the threshold vs 1% further away",
    "Errors are mostly borderline cases created by cutting a continuous score at 61"],
    size=14)
card(s, 6.75, 1.95, 5.95, 3.75)
text(s, 7.05, 2.15, 5.4, 0.45, "Regression: MAE 3.30", size=19, font=HEAD, bold=True,
     color=NAVY)
text(s, 7.05, 2.75, 2.3, 0.9, "5 / 139", size=36, font=HEAD, bold=True, color=AMBER)
text(s, 9.4, 2.8, 3.1, 0.9, "READMEs off by 10+ points, all under-predicted", size=14)
bullets(s, 7.05, 3.9, 5.4, 2.8, [
    "4 of the 5 have no code blocks",
    "One is mostly non-English (42% non-ASCII)",
    "One is a huge list-style README (169k characters)",
    "Top scores (86-100) slightly under-predicted (−2.3)"], size=14, spacing=5)
text(s, 0.6, 6.0, 12.1, 0.6, [[("Takeaway: ", {"bold": True, "color": NAVY}),
                              ("errors come from the hard cut at 61 and from unusual READMEs, "
                               "not from random noise.", {})]], size=16)
s.notes_slide.notes_text_frame.text = (
    "Classification mistakes are concentrated just around the cut-off, which is expected. "
    "Regression mistakes come from unusual READMEs: no code, non-English, or very large "
    "lists. Details are in reports/error_analysis.md.")

# ================================================================ 16. limitations
s = new_slide()
title(s, "Limitations and future work")
lim = ["The score looks rule-generated: we predict it, not human-perceived quality",
       "Threshold 61 is the training median, not a validated standard",
       "Small data: 933 READMEs, 141 in test (about ±5 points of noise)",
       "Only popular repos (≥ 199 stars), only README.md, several languages",
       "Test set viewed in both rounds (never used for selection)"]
fut = ["Validate scores against human ratings for a sample of READMEs",
       "Grouped cross-validation for more stable model selection",
       "Language detection; language-independent features",
       "Detect sections from body keywords, not just headings",
       "Phase 2: FastAPI service, Docker, monitoring"]
for col, (head, items, colr) in enumerate([("Limitations", lim, AMBER),
                                           ("Future work", fut, TEAL)]):
    x = 0.6 + col * 6.15
    card(s, x, 1.6, 5.95, 5.15)
    text(s, x + 0.3, 1.8, 5.3, 0.5, head, size=22, font=HEAD, bold=True, color=colr)
    bullets(s, x + 0.3, 2.5, 5.35, 4.15, items, size=16, spacing=14)
s.notes_slide.notes_text_frame.text = (
    "Being honest about limitations is part of good ML practice. The most important one is "
    "that the label comes from rules, so a high score here does not prove the model "
    "understands documentation quality.")

# ================================================================ 17. conclusion
s = new_slide(dark=True)
text(s, 0.8, 0.8, 11.5, 0.8, "Summary", size=40, font=HEAD, bold=True, color=WHITE)
summary = [
    "Cleaned 2,900 files down to 933 unique READMEs with a logged, reproducible script",
    "Leak-free split by repository and near-duplicates, verified by 10 automated checks",
    "38 tracked experiments; selected models reach test macro-F1 0.900 and MAE 4.18",
    "Full MLOps loop: Git + DVC (data, models) + MLflow (experiments) + 23 PyTest tests",
]
for i, t in enumerate(summary):
    y = 1.9 + i * 0.95
    badge(s, 0.8, y, str(i + 1), fill=AMBER)
    text(s, 1.6, y + 0.05, 10.8, 0.6, t, size=19, color=WHITE, anchor=MSO_ANCHOR.MIDDLE)
card(s, 0.8, 5.85, 11.7, 0.95, fill=RGBColor(0x22, 0x36, 0x52))
text(s, 1.1, 5.95, 11.2, 0.75, [[("Reproduce:  ", {"bold": True, "color": AMBER}),
                                 ("dvc pull  →  dvc repro  →  mlflow ui", {"font": "Courier New",
                                                           "color": WHITE})]], size=17,
     anchor=MSO_ANCHOR.MIDDLE)
s.notes_slide.notes_text_frame.text = (
    "Close with the main achievements and show that anyone can reproduce the results with "
    "three commands. Then invite questions.")

prs.save(OUT)
print("saved", OUT, "slides:", len(prs.slides))
