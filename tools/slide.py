"""One slide the requester can put on screen in their meeting.

facts() gathers what goes on it from the checked answer and its evidence. svg() draws it for the web and
pptx() writes the same thing as a PowerPoint file with charts people can edit. No new numbers enter here.
"""
from datetime import date
from html import escape

INK, ACCENT, TINT, MUTED = "1A1528", "FF6B57", "F3F0F8", "625B73"      # DEEP is ACCENT dark enough to read as text on white
DEEP, PALE, QUIET, WHITE = "C93B28", "CFC8DD", "7A7190", "FFFFFF"
W, H = 1280, 720


def facts(request, answer, evidence):
    items = list(evidence.items.values())
    last = lambda source: next((e for e in reversed(items) if e["source"] == source), None)
    design = answer.get("slide") or {}
    title, _, rest = (design.get("title") or answer["headline"]).partition(";")
    decision = design.get("takeaway") or answer.get("for_the_decision") or rest.strip()
    kind, _, value = (answer.get("segment") or "").partition(":")
    split = design["breakdown"][3:] if design.get("breakdown") else kind if kind in ("channel", "device") else "channel"
    days, parts, share = last("by_day"), last(f"by_{split}"), last("rival_explanations")
    tidy = lambda s: s.replace("_", " ").capitalize()
    start = next((e["content"]["from_day"] for e in reversed(items) if e["source"] == "persistence" and e["content"].get("passed")), None)
    label = tidy(answer["conclusion"])
    if design:
        start, label = design.get("mark_day"), design.get("mark_label") or label
    total = sum(r["change"] for r in parts["content"])
    f = {"title": title.strip().rstrip("."), "decision": decision[:1].upper() + decision[1:], "asked": request["decision"],
         "days": [{"label": f"{date.fromisoformat(r['day']):%a} {int(r['day'][-2:])}", "now": r["signups_now"], "before": r["signups_before"],
                   "note": label if r["day"] == start else ""} for r in days["content"]],
         "parts_title": f"Where the {abs(total):,} {'lost' if total < 0 else 'extra'} sign-ups came from",
         "parts": [{"label": tidy(r[split]), "value": r["change"], "main": r[split] == value} for r in parts["content"]],
         "unsure": answer.get("least_sure", ""), "not_checked": answer.get("not_checked", ""),
         "source": f"Made-up data: sign-ups by day and by {split}"}
    if design.get("big_number") != "total_change" and share and share["content"].get("passed") and share["content"]["segment"] == answer.get("segment"):
        f["stat"], f["stat_label"] = f"{share['content']['share_of_change_pct']}%", f"of the change was in {tidy(value).lower()}"
    else:
        now, before = sum(r["now"] for r in f["days"]), sum(r["before"] for r in f["days"])
        f["stat"], f["stat_label"] = f"{100 * (now - before) / before:+.1f}%", "sign-ups against the week before"
    worth = last("value_for_money")
    if worth and design.get("big_number", "cost_per_signup") == "cost_per_signup":
        w = worth["content"]
        f["money"] = {"cost": w["saved_per_signup_lost"], "limit": w["most_we_pay_per_signup"], "saved": w["spend_saved"], "lost": w["signups_lost"], "lost_label": f"{tidy(value)} sign-ups lost",
                      "share": f"{share['content']['share_of_change_pct']}% of the whole drop was in {tidy(value).lower()}" if share else ""}
        f["source"] += ", and spend from the paid search team"
    return f


def wrap(text, width, size):
    lines, line = [], ""
    for word in text.split():
        if line and len(line + " " + word) * size * .53 > width:
            lines.append(line)
            line = word
        else:
            line = (line + " " + word).strip()
    return lines + [line]


def columns(f):
    """Each day is one column. When the week fell, the cap is what was lost; when it rose, what was gained."""
    fell = sum(d["now"] - d["before"] for d in f["days"]) < 0
    rows = [{"base": d["now"] if fell else d["before"], "cap": max(0, (d["before"] - d["now"]) * (1 if fell else -1)), **d} for d in f["days"]]
    return rows, ("This week", "Lost against the week before", "−") if fell else ("Week before", "Gained this week", "+")


def signed(n):
    return f"{n:+,}".replace("-", "−")


def svg(f):
    out = []

    def text(x, y, s, size, color=INK, weight=400, anchor="start"):
        return f'<text x="{x:.0f}" y="{y:.0f}" font-size="{size}" fill="#{color}" font-weight="{weight}" text-anchor="{anchor}">{escape(str(s))}</text>'

    def rect(x, y, w, h, color, r=0):
        return f'<rect x="{x:.1f}" y="{y:.1f}" width="{max(w, 1):.1f}" height="{max(h, 1):.1f}" rx="{r}" fill="#{color}"/>'

    def block(x, y, s, width, size, color=INK, weight=400):
        return "".join(text(x, y + i * size * 1.22, line, size, color, weight) for i, line in enumerate(wrap(s, width, size)))

    def piece(name, *parts):
        out.append(f'<g class="piece" data-piece="{name}">{"".join(parts)}</g>')

    # the company's mark: a few piano keys
    mark = rect(56, 34, 34, 24, INK, 3) + "".join(rect(59 + i * 7.4, 37, 6, 18, WHITE, 1) for i in range(4)) + "".join(rect(63.5 + i * 7.4, 37, 4, 10, INK) for i in range(3))
    piece("title", mark, text(100, 53, "Halfstep", 18, INK, 700), block(56, 112, f["title"], 760, 37 if len(f["title"]) <= 84 else 32, weight=700))

    rows, (base_name, cap_name, sign) = columns(f)
    top, floor, step = max(r["base"] + r["cap"] for r in rows), 526, 760 / 7
    bars = [rect(56, 229, 14, 14, INK, 3), text(78, 242, base_name, 17, MUTED), rect(190, 229, 14, 14, ACCENT, 3), text(212, 242, cap_name, 17, MUTED)]
    for i, r in enumerate(rows):
        mid, h, cap = 56 + step * (i + .5), 205 * r["base"] / top, 205 * r["cap"] / top
        if r["cap"]:
            bars.append(rect(mid - 36, floor - h - cap, 72, cap + 8, ACCENT, 6))
        bars += [rect(mid - 36, floor - h, 72, h, INK, 0 if r["cap"] else 6), text(mid, floor - h + 27, f"{r['base']:,}", 18, WHITE, 700, "middle"),
                 text(mid, floor + 26, r["label"], 17, MUTED, anchor="middle")]
        if r["cap"]:
            inside = cap >= 24
            bars.append(text(mid, floor - h - cap / 2 + 6 if inside else floor - h - cap - 7, f"{sign}{r['cap']:,}", 16, INK if inside else DEEP, 700, "middle"))
        if r["note"]:
            w = len(r["note"]) * 8.6 + 26
            y = floor - h - cap - 42
            bars += [rect(mid - w / 2, y, w, 28, DEEP, 14), text(mid, y + 19, r["note"], 15, WHITE, 700, "middle"),
                     f'<path d="M{mid - 6:.1f} {y + 27:.1f}h12l-6 8z" fill="#{DEEP}"/>']
    piece("days", *bars)

    px, m = 900, f.get("money")
    if m:
        scale = 340 / (max(m["cost"], m["limit"]) * 1.12)
        side = [rect(860, 0, 420, H, INK), text(px, 74, "What the pause bought us", 21, WHITE, 700),
                text(px - 4, 186, f"${m['cost']:,.2f}", 88, ACCENT, 700), text(px, 224, "saved for each sign-up we lost", 18, PALE),
                rect(px, 262, 340, 14, "352D49", 7), rect(px, 262, m["cost"] * scale, 14, ACCENT, 7), rect(px + m["limit"] * scale - 1.5, 252, 3, 34, WHITE),
                text(px + m["limit"] * scale, 308, f"${m['limit']:,} is what a sign-up is worth to us", 15, WHITE, 700, "end")]
        for i, (label, value) in enumerate((("Spend saved", f"${m['saved']:,}"), (m["lost_label"], f"{m['lost']:,}"))):
            side += [rect(px, 344 + i * 58, 340, 1, "4A4063"), text(px, 382 + i * 58, label, 18, PALE), text(1240, 384 + i * 58, value, 26, WHITE, 700, "end")]
        side += [rect(px, 460, 340, 1, "4A4063"), block(px, 492, m["share"], 340, 16, PALE)]
    else:
        big = max(abs(p["value"]) for p in f["parts"]) or 1
        side = [rect(860, 0, 420, H, INK), block(px, 74, f["parts_title"], 340, 21, WHITE, 700),
                text(px - 5, 236, f["stat"], 128 if len(f["stat"]) <= 3 else 92, ACCENT, 700), block(px, 276, f["stat_label"], 340, 18, PALE)]
        for i, p in enumerate(f["parts"]):
            y = 344 + i * 54
            side += [text(px, y, p["label"], 18, WHITE if p["main"] else PALE, 700 if p["main"] else 400), text(1240, y, signed(p["value"]), 18, WHITE if p["main"] else PALE, 700, "end"),
                     rect(px, y + 11, 340, 10, "352D49", 5), rect(px, y + 11, max(10, 340 * abs(p["value"]) / big), 10, ACCENT if p["main"] else QUIET, 5)]
    piece("parts", *side)
    size = 21 if len(f["decision"]) <= 125 else 17
    piece("decision", rect(56, 574, 760, 104, TINT, 12), text(80, 604, "For your decision: " + f["asked"][:1].lower() + f["asked"][1:], 16, DEEP, 700),
          block(80, 634, f["decision"], 715, size, weight=700))
    piece("sources", *([text(px, 588, "Least sure about", 14, ACCENT, 700), block(px, 610, f["unsure"], 340, 14, PALE)] if f["unsure"] else []), text(56, 704, f["source"], 13, MUTED))
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="IBM Plex Sans,Arial,Helvetica,sans-serif" role="img" aria-label="{escape(f["title"])}">'
            f'<rect width="{W}" height="{H}" fill="#fff"/>{"".join(out)}</svg>')


def pptx(f, path):
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
    from pptx.oxml import parse_xml
    from pptx.util import Emu, Pt
    px = lambda n: Emu(int(n * 9525))
    rgb = RGBColor.from_string
    deck = Presentation()
    deck.core_properties.author = deck.core_properties.last_modified_by = "Leitmotif"
    deck.core_properties.title, deck.core_properties.comments = f["title"], ""
    deck.slide_width, deck.slide_height = px(W), px(H)
    slide = deck.slides.add_slide(deck.slide_layouts[5])          # title only
    shapes = slide.shapes

    def write(frame, s, size, color=INK, bold=False, first=True, align=PP_ALIGN.LEFT):
        p = frame.paragraphs[0] if first else frame.add_paragraph()
        r = p.add_run()
        r.text, r.font.size, r.font.bold, r.font.name, r.font.color.rgb = s, Pt(size), bold, "Arial", rgb(color)
        p.alignment = align

    def flush(tf, anchor=MSO_ANCHOR.TOP):
        tf.word_wrap, tf.vertical_anchor = True, anchor
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0

    def box(x, y, w, h, s, size, color=INK, bold=False, name=None, align=PP_ALIGN.LEFT):
        t = shapes.add_textbox(px(x), px(y), px(w), px(h))
        t.name = name or s[:30]
        flush(t.text_frame)
        write(t.text_frame, s, size, color, bold, align=align)

    def shape(kind, x, y, w, h, color, name, corner=None):
        a = shapes.add_shape(kind, px(x), px(y), px(w), px(h))
        a.name, a.shadow.inherit = name, False
        a.fill.solid()
        a.fill.fore_color.rgb = rgb(color)
        a.line.fill.background()
        if corner is not None:
            a.adjustments[0] = corner
        return a

    def fill(thing, color):
        thing.format.fill.solid()
        thing.format.fill.fore_color.rgb = rgb(color)

    def frame(chart, x, y, w, h, size, color):
        """Pin the plot area, so shapes placed beside the bars line up with them."""
        chart.font.size, chart.font.name, chart.font.color.rgb = Pt(size), "Arial", rgb(color)
        chart.has_legend = chart.has_title = False
        chart.value_axis.visible = chart.value_axis.has_major_gridlines = chart.category_axis.has_major_gridlines = False
        chart.value_axis.minimum_scale = 0
        chart.category_axis.format.line.fill.background()
        area = chart._chartSpace.chart.plotArea
        for old in area.findall("{*}layout"):
            area.remove(old)
        ns = 'xmlns:c="http://schemas.openxmlformats.org/drawingml/2006/chart"'
        area.insert(0, parse_xml(f'<c:layout {ns}><c:manualLayout><c:layoutTarget val="inner"/><c:xMode val="edge"/><c:yMode val="edge"/>'
                                 f'<c:x val="{x}"/><c:y val="{y}"/><c:w val="{w}"/><c:h val="{h}"/></c:manualLayout></c:layout>'))

    shape(MSO_SHAPE.RECTANGLE, 860, 0, 420, H, INK, "Panel")
    shape(MSO_SHAPE.ROUNDED_RECTANGLE, 56, 34, 34, 24, INK, "Mark", .12)
    for i in range(4):
        shape(MSO_SHAPE.RECTANGLE, 59 + i * 7.4, 37, 6, 18, WHITE, "White key")
    for i in range(3):
        shape(MSO_SHAPE.RECTANGLE, 63.5 + i * 7.4, 37, 4, 10, INK, "Black key")
    box(100, 36, 200, 24, "Halfstep", 13.5, bold=True)
    t = shapes.title
    t.left, t.top, t.width, t.height = px(56), px(76), px(770), px(140)
    flush(t.text_frame)
    write(t.text_frame, f["title"], 27 if len(f["title"]) <= 84 else 23, bold=True)

    rows, (base_name, cap_name, sign) = columns(f)
    for x, color, label in ((56, INK, base_name), (190, ACCENT, cap_name)):
        shape(MSO_SHAPE.ROUNDED_RECTANGLE, x, 229, 14, 14, color, "Key: " + label, .2)
        box(x + 22, 227, 260, 20, label, 12.5, MUTED)
    data = CategoryChartData()
    data.categories = [r["label"] for r in rows]
    data.add_series(base_name, [r["base"] for r in rows])
    data.add_series(cap_name, [r["cap"] for r in rows])
    g = shapes.add_chart(XL_CHART_TYPE.COLUMN_STACKED, px(56), px(300), px(760), px(262), data)
    g.name = "Sign-ups each day"
    top = max(r["base"] + r["cap"] for r in rows)
    frame(g.chart, 0, .08, 1, .78, 12.5, MUTED)
    g.chart.value_axis.maximum_scale = top
    plot = g.chart.plots[0]
    plot.gap_width, plot.overlap = 50, 100
    for s, color, ink, where, fmt in zip(plot.series, (INK, ACCENT), (WHITE, INK), (XL_LABEL_POSITION.INSIDE_END, XL_LABEL_POSITION.CENTER), ("#,##0", f'"{sign}"#,##0;;')):
        fill(s, color)
        d = s.data_labels
        d.show_value, d.position, d.number_format, d.number_format_is_linked = True, where, fmt, False
        d.font.size, d.font.bold, d.font.name, d.font.color.rgb = Pt(12.5), True, "Arial", rgb(ink)
    for i, r in enumerate(rows):
        if r["note"]:
            mid, w = 56 + 760 / 7 * (i + .5), len(r["note"]) * 8.6 + 26
            y = 300 + 262 * .08 + 262 * .78 * (1 - (r["base"] + r["cap"]) / top) - 36
            pill = shape(MSO_SHAPE.ROUNDED_RECTANGLE, mid - w / 2, y, w, 28, DEEP, "Marked day", .5)
            flush(pill.text_frame, MSO_ANCHOR.MIDDLE)
            pill.text_frame.word_wrap = False
            write(pill.text_frame, r["note"], 11.5, WHITE, True, align=PP_ALIGN.CENTER)

    m = f.get("money")
    if m:
        scale = 340 / (max(m["cost"], m["limit"]) * 1.12)
        box(900, 54, 340, 30, "What the pause bought us", 15.5, WHITE, True)
        box(896, 98, 350, 104, f"${m['cost']:,.2f}", 63, ACCENT, True, "Main figure")
        box(900, 208, 340, 26, "saved for each sign-up we lost", 13.5, PALE)
        shape(MSO_SHAPE.ROUNDED_RECTANGLE, 900, 262, 340, 14, "352D49", "Scale", .5)
        shape(MSO_SHAPE.ROUNDED_RECTANGLE, 900, 262, m["cost"] * scale, 14, ACCENT, "Saved for each sign-up lost", .5)
        shape(MSO_SHAPE.RECTANGLE, 898.5 + m["limit"] * scale, 252, 3, 34, WHITE, "What a sign-up is worth")
        box(900, 294, m["limit"] * scale, 22, f"${m['limit']:,} is what a sign-up is worth to us", 11, WHITE, True, align=PP_ALIGN.RIGHT)
        for i, (label, value) in enumerate((("Spend saved", f"${m['saved']:,}"), (m["lost_label"], f"{m['lost']:,}"))):
            shape(MSO_SHAPE.RECTANGLE, 900, 344 + i * 58, 340, 1, "4A4063", "Line")
            box(900, 364 + i * 58, 230, 26, label, 13.5, PALE)
            box(1130, 358 + i * 58, 110, 34, value, 19.5, WHITE, True, align=PP_ALIGN.RIGHT)
        shape(MSO_SHAPE.RECTANGLE, 900, 460, 340, 1, "4A4063", "Line")
        box(900, 476, 340, 44, m["share"], 12, PALE)
    else:
        box(900, 56, 340, 56, f["parts_title"], 15.5, WHITE, True)
        box(896, 118, 350, 130, f["stat"], 92 if len(f["stat"]) <= 3 else 66, ACCENT, True, "Main figure")
        box(900, 260, 340, 48, f["stat_label"], 13.5, PALE)
        data = CategoryChartData()
        data.categories = [p["label"] for p in f["parts"]]
        data.add_series(f["parts_title"], [p["value"] for p in f["parts"]])
        down = all(p["value"] <= 0 for p in f["parts"])
        g = shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED, px(900), px(316), px(340), px(238), data)
        g.name = f["parts_title"]
        frame(g.chart, .29, 0, .53, 1, 13, WHITE)
        axis = g.chart.value_axis
        if down:                                                      # losses still read left to right
            from pptx.enum.chart import XL_TICK_LABEL_POSITION
            axis.reverse_order = True
            axis.minimum_scale, axis.maximum_scale = min(p["value"] for p in f["parts"]), 0
            g.chart.category_axis.tick_label_position = XL_TICK_LABEL_POSITION.HIGH
        else:
            axis.minimum_scale = min(0, min(p["value"] for p in f["parts"]))
        g.chart.category_axis.reverse_order = True
        plot = g.chart.plots[0]
        plot.gap_width, plot.has_data_labels = 70, True
        d = plot.data_labels
        d.show_value, d.position, d.number_format, d.number_format_is_linked = True, XL_LABEL_POSITION.OUTSIDE_END, '+#,##0;"−"#,##0;0', False
        d.font.size, d.font.bold, d.font.name, d.font.color.rgb = Pt(13), True, "Arial", rgb(WHITE)
        plot.series[0].invert_if_negative = False
        for i, p in enumerate(f["parts"]):
            fill(plot.series[0].points[i], ACCENT if p["main"] else QUIET)

    card = shape(MSO_SHAPE.ROUNDED_RECTANGLE, 56, 574, 760, 104, TINT, "For your decision", .12)
    flush(card.text_frame, MSO_ANCHOR.MIDDLE)
    card.text_frame.margin_left = card.text_frame.margin_right = px(24)
    write(card.text_frame, "For your decision: " + f["asked"][:1].lower() + f["asked"][1:], 12, DEEP, True)
    write(card.text_frame, f["decision"], 15.5 if len(f["decision"]) <= 125 else 13, bold=True, first=False)
    if f["unsure"]:
        box(900, 574, 340, 20, "Least sure about", 10.5, ACCENT, True)
        box(900, 596, 340, 96, f["unsure"], 10.5, PALE, name="Least sure about, detail")
    box(56, 690, 760, 18, f["source"], 10, MUTED)
    slide.notes_slide.notes_text_frame.text = f"Least sure about: {f['unsure']}\n\nCouldn't check: {f['not_checked']}"
    deck.save(path)
