"""Halfstep: a made-up company that sells online piano lessons.

Every problem here is planted, so we know the true cause and can score the answers.
"""
import random
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta

WEEK, PREV = "2026-11-16", "2026-11-09"
FIRST = date(2026, 10, 26)
CHANNELS = {"paid_search": (2000, .040), "organic": (1800, .050), "email": (600, .080), "partners": (1000, .050)}
WEEKDAY = [1.05, 1.0, 1.0, .98, .92, 1.0, 1.08]
QUIET = "Nothing changed on my side last week."


@dataclass
class Company:
    db: sqlite3.Connection
    documents: list
    replies: dict
    history: list = field(default_factory=list)
    files: dict = field(default_factory=dict)        # numbers a colleague has that the tables don't


def nice(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%B}"


def build(case):
    kind, day, seed = case["plant"], case.get("from_day", "2026-11-17"), case["seed"]
    rng = random.Random(seed)
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.executescript("""
      CREATE TABLE daily(day TEXT, week_start TEXT, channel TEXT, device TEXT, visits INT, signups INT);
      CREATE TABLE data_quality(day TEXT, week_start TEXT, status TEXT, note TEXT);
      CREATE TABLE holidays(day TEXT, week_start TEXT, name TEXT);
      CREATE TABLE promotions(start TEXT, week_start TEXT, name TEXT);
      CREATE TABLE spend(week_start TEXT, channel TEXT, spend INT);
      CREATE TABLE targets(channel TEXT, max_cost_per_signup INT);
      INSERT INTO targets VALUES('paid_search', 30);""")
    end = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    for n in range(28):
        d = FIRST + timedelta(days=n)
        iso, week = d.isoformat(), (d - timedelta(days=d.weekday())).isoformat()
        on = iso >= day
        for ch, (visits, rate) in CHANNELS.items():
            v, r = visits * WEEKDAY[d.weekday()] * rng.gauss(1, .02), rate
            if kind == "campaign_paused" and ch == "paid_search" and on: v *= .35
            if case.get("organic_dip") and ch == "organic" and week == WEEK: v *= .93
            if kind == "partner_ended" and ch == "partners" and on: v *= .08
            if kind == "price_increase" and on: r *= .70
            if kind == "holiday" and day <= iso <= end: v *= .55
            if kind == "promotion_ended" and ch == "email" and week == PREV: v *= 2.3
            if kind == "unknown" and on: v *= .80
            for dev in ("web", "mobile"):
                dr = r * (.40 if kind == "signup_bug" and dev == case["device"] and on else 1)
                dv = round(v / 2 * rng.gauss(1, .01))
                s = dv * dr * rng.gauss(1, .03)
                if kind == "tracking_outage" and day <= iso <= end: s *= .25
                db.execute("INSERT INTO daily VALUES(?,?,?,?,?,?)", (iso, week, ch, dev, dv, round(s)))
        bad = kind == "tracking_outage" and day <= iso <= end
        db.execute("INSERT INTO data_quality VALUES(?,?,?,?)", (iso, week, "partial" if bad else "ok",
                   "Sign-up events were not fully recorded" if bad else ""))
        if kind == "holiday" and day <= iso <= end:
            db.execute("INSERT INTO holidays VALUES(?,?,?)", (iso, week, "National holiday"))
    if kind == "promotion_ended":
        db.execute("INSERT INTO promotions VALUES(?,?,?)", (PREV, PREV, "First month free, email only"))

    docs = [
        {"id": "marketing-targets", "date": "2026-10-05", "title": "Marketing targets for Q4",
         "text": "We are happy to pay up to $30 for each new sign-up from paid search ads. Weekly spend is kept by the paid search team."},
        {"id": "budget-review", "date": "2026-11-12", "title": "Q4 budget review",
         "text": "Finance is reviewing Q4 marketing spend across paid search, email and partners. No decisions yet."},
        {"id": "teacher-newsletter", "date": "2026-11-10", "title": "Teacher newsletter",
         "text": "Four new teachers joined Halfstep this month. The beginner course has a new first lesson."},
        {"id": "headline-ads", "date": "2026-11-13", "kind": "industry headline", "title": "Search ad prices climb ahead of the holidays",
         "text": "Industry headline (made up): online education firms report paying more per click for paid search ads this November."},
        {"id": "headline-apps", "date": "2026-11-18", "kind": "industry headline", "title": "Practice apps chase music learners",
         "text": "Industry headline (made up): two practice apps launched free tiers for piano beginners, with price promotions planned for December."}]
    replies = {p: QUIET for p in ("sienna", "tom", "priya", "lena")}
    known = {
        "campaign_paused": ("sienna", f"Yes, we paused the main search campaign on {nice(day)} while finance reviews the budget.",
                            "Paid search change log", f"{nice(day)}: main paid search campaign paused pending budget review."),
        "partner_ended": ("tom", f"Our agreement with the music shop chain ended on {nice(day)}, so they took our links down.",
                          "Partner tracker", f"Music shop chain: agreement ends {nice(day)}. Links to be removed that day."),
        "signup_bug": ("priya", f"We released a new sign-up form on {case.get('device')} on {nice(day)}. We've had complaints about the submit button.",
                       "Release notes", f"{nice(day)}: new sign-up form released on {case.get('device')}."),
        "price_increase": ("lena", f"The monthly price went up on {nice(day)} for new customers.",
                           "Pricing decision", f"The monthly price for new customers rises on {nice(day)}, on web and mobile."),
    }.get(kind)
    if known:
        who, said, title, text = known
        if case.get("told_by", "both") in ("both", "person"): replies[who] = said
        else: replies[who] = None                        # never answers
        if case.get("told_by", "both") in ("both", "document"):
            docs.append({"id": title.lower().replace(" ", "-"), "date": day, "title": title, "text": text})
    if kind == "promotion_ended":
        replies["lena"] = f"We ran a first month free offer by email in the week of {nice(PREV)}. It ended that Sunday."

    total = db.execute("SELECT SUM(signups) FROM daily WHERE week_start=?", (PREV,)).fetchone()[0]
    history = [{
        "id": "H-011", "date": "2026-09-22", "runbook": "why-did-it-change", "metric": "signups", "sample": True,
        "question": "Why did sign-ups fall in the second week of September?",
        "answer": "We first said paid search. It was the mobile sign-up form.",
        "figures": {},
        "lesson": {"text": "Split by device before naming a channel. We blamed a channel once and it was one device.",
                   "for_conclusions": ["campaign_paused", "partner_ended"], "needs_query": "by_device"}}]
    if case.get("old_figure"):
        history.append({
            "id": "H-014", "date": "2026-11-16", "runbook": "why-did-it-change", "metric": "signups", "sample": True,
            "question": f"How many sign-ups did we get in the week of {nice(PREV)}?",
            "answer": f"{round(total*.96):,} sign-ups. Sent on Monday morning, before late sign-ups were counted.",
            "figures": {PREV: round(total * .96)}, "lesson": None})
    db.commit()
    clicks = dict(db.execute("SELECT week_start, SUM(visits) FROM daily WHERE channel='paid_search' GROUP BY week_start"))
    files = {"sienna": {"name": "paid-search-spend.csv", "table": "spend", "about": ["spend", "spent", "cost"],
                        "rows": [{"week_start": w, "channel": "paid_search", "spend": round(v * .55)} for w, v in sorted(clicks.items())]}}
    return Company(db, docs, replies, history, files)
