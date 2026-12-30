"""Fixed checks on a draft answer. An agent can't edit these or talk its way past them.

check() returns a list of problems. An empty list means the draft may go to a person.
"""
import json
import re
from datetime import date

CAUSAL = re.compile(r"\b(caus(?:e|ed|es|ing)|because|due to|thanks to|drove|driven by|led to|result(?:ed)? (?:of|in|from)|explains?|explained|responsible for|behind)\b", re.I)
ABSOLUTE = re.compile(r"\b(all of|entire(?:ly)?|whole|fully|completely|only reason|sole(?:ly)?|100%)", re.I)
ROUGHLY = re.compile(r"(?:about|around|roughly|nearly|almost|approximately|some|just over|just under)\s*[−-]?$", re.I)
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()
M = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
DATES = [(re.compile(r"\b(\d{4})-(\d\d)-(\d\d)\b"), lambda m: (int(m[2]), int(m[3]))),
         (re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)? {M}\b(?: \d{{4}})?", re.I), lambda m: (MONTHS.index(m[2].lower()) + 1, int(m[1]))),
         (re.compile(rf"\b{M} (\d{{1,2}})(?:st|nd|rd|th)?\b(?:,? \d{{4}})?", re.I), lambda m: (MONTHS.index(m[1].lower()) + 1, int(m[2])))]
NUMBER = re.compile(r"(?<![\w.])(\d[\d,]*(?:\.\d+)?)(\s?%)?")


TH = r"(?:st|nd|rd|th)?"
SEP = r"\s?(?:to|and|through|until|[-–,])\s?(?:the )?"
BEFORE = re.compile(rf"(?<![\d.,$])(\d{{1,2}}){TH}{SEP}(?=\d{{1,2}}{TH} {M}\b)", re.I)          # 17 to 22 November
AFTER = re.compile(rf"\b({M} \d{{1,2}}{TH}){SEP}(\d{{1,2}}){TH}(?![\d%.,]*[\d%]|\s?(?:sign|visit|week|day|percent))", re.I)   # November 17 to 22
ORDINAL = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\b", re.I)                                 # the 17th


def spoken(iso):
    """2026-11-16 -> 16 November. People see dates and questions, never ticket numbers."""
    try:
        d = date.fromisoformat(iso)
        return f"{d.day} {d:%B}"
    except (TypeError, ValueError):
        return "an earlier date"


def split_dates(text):
    found = set()
    for _ in range(6):                               # give each day in a list or range its own month
        found_after = BEFORE.search(text)
        if found_after:
            month = re.compile(rf"\d{{1,2}}{TH} {M}\b", re.I).search(text, found_after.end())[0].split()[-1]
            text = text[:found_after.start()] + f"{found_after[1]} {month} ; " + text[found_after.end():]
        text = AFTER.sub(lambda m: f"{m[1]} ; {m[1].split()[0]} {m[3]}", text)
    for pattern, read in DATES:
        found |= {read(m) for m in pattern.finditer(text)}
        text = pattern.sub(" ", text)
    found |= {(None, int(m[1])) for m in ORDINAL.finditer(text)}         # no month given: any date with that day will do
    return found, ORDINAL.sub(" ", text)


def numbers_in(text):
    text = re.sub(r"\b[A-Z]-?\d+\b", " ", text)      # evidence and ticket IDs
    for m in NUMBER.finditer(text):
        yield float(m[1].replace(",", "")), len(m[1].partition(".")[2]), bool(m[2]), bool(ROUGHLY.search(text[:m.start()]))


def values_of(content):
    """Every number and date inside a piece of evidence."""
    nums, dates = set(), set()

    def walk(x):
        if isinstance(x, bool) or x is None: return
        if isinstance(x, (int, float)): nums.add(abs(float(x)))
        elif isinstance(x, dict): [walk(v) for kv in x.items() for v in kv]
        elif isinstance(x, (list, tuple)): [walk(v) for v in x]
        else:
            d, rest = split_dates(str(x))
            dates.update(d)
            nums.update(n for n, *_ in numbers_in(rest))
    walk(content)
    return nums, dates


def check_numbers(text, cited, where, request_dates):
    problems, nums, dates = [], set(), set(request_dates)
    for e in cited:
        n, d = values_of(e["content"])
        nums |= n
        dates |= d
    said, rest = split_dates(text)
    days = {d for _, d in dates}
    for month, day in sorted(said - dates, key=str):
        if month or day not in days:
            problems.append(("numbers", f"{where}: the date {day}{' ' + MONTHS[month - 1].title() if month else ''} isn't in the evidence cited."))
    for value, places, percent, rough in numbers_in(rest):
        if value <= 10 and not percent and not places:
            continue                                 # "two weeks", "3 channels"
        ok = any(abs(round(n, places) - value) < 1e-9 or (rough and abs(n - value) <= .05 * n) for n in nums)
        if not ok:
            problems.append(("numbers", f"{where}: {value:g}{'%' if percent else ''} doesn't match any number in the evidence cited."))
    return problems


def as_list(problems):
    """message is for people. fix, when there is one, tells the agent what to do and may use internal names."""
    return [{"check": p[0], "message": p[1], **({"fix": p[2]} if len(p) > 2 else {})} for p in dict.fromkeys(problems)]


def outcome(result, wanted):
    if wanted == "passed": return result.get("passed") is True
    if wanted == "not_passed": return result.get("passed") is False
    return any(i.get("reason") == wanted for i in result.get("issues", []))


def check(answer, evidence, runbook, history=(), request_dates=()):
    problems, claims = [], answer.get("claims") or []
    conclusion, segment = answer.get("conclusion"), answer.get("segment")
    rule = runbook.conclusions.get(conclusion)
    if rule is None:
        return [{"check": "conclusion", "message": f"'{conclusion}' isn't a conclusion this runbook allows."}]
    if not claims:
        return [{"check": "sources", "message": "The answer has no claims, so there is nothing to check."}]
    all_ids = [i for c in claims for i in c.get("evidence", [])]
    cited = evidence.of(all_ids)

    # 1. Sources
    for n, c in enumerate(claims, 1):
        ids = c.get("evidence", [])
        missing = [i for i in ids if not evidence.get(i)]
        if missing:
            problems.append(("sources", f"Claim {n} cites {', '.join(missing)}, which doesn't exist."))
        if not ids and c.get("kind") != "unknown":
            problems.append(("sources", f"Claim {n} has no evidence."))
        kinds = {e["kind"] for e in evidence.of(ids)}
        if kinds == {"person"} and c.get("kind") != "reported":
            problems.append(("sources", f"Claim {n} rests only on what someone said. Mark it as reported or add support."))

    # 2. Numbers
    for n, c in enumerate(claims, 1):
        problems += check_numbers(c["text"], evidence.of(c.get("evidence", [])), f"Claim {n}", request_dates)
    problems += check_numbers(answer.get("headline", ""), cited, "Headline", request_dates)
    problems += check_numbers(answer.get("for_the_decision", ""), cited, "The line about the decision", request_dates)

    # 3. Causes: the tests this conclusion needs, on the segment it names
    unmet = []
    for test, wanted in (rule.get("tests") or {}).items():
        results = [e["content"] for e in cited if e["kind"] == "test" and e["source"] == test
                   and e["content"].get("segment", segment) == segment]
        if not results:
            unmet.append(f"cite the result of {test}" + (f" for {segment}" if segment else ""))
        elif not outcome(results[-1], wanted):
            unmet.append(f"{test} did not give the result this conclusion needs ({wanted})")
    backing = rule.get("backed_by")
    if backing and not any(e["kind"] in backing for e in cited):
        unmet.append(f"cite something from a {' or '.join(backing)}")
    for u in unmet:
        problems.append(("cause", f"'{conclusion}' isn't supported yet: {u}."))
    for n, c in enumerate(claims, 1):
        if CAUSAL.search(c["text"]) and c.get("kind") not in ("cause", "reported", "unknown", "history"):
            problems.append(("cause", f"Claim {n} says something caused the change but is marked '{c.get('kind')}'."))
        if c.get("kind") == "cause" and conclusion == "unknown":
            problems.append(("cause", f"Claim {n} names a cause, but the conclusion is 'unknown'."))
    shares = [e["content"]["share_of_change_pct"] for e in cited if e["kind"] == "test" and "share_of_change_pct" in e["content"]]
    for where, text in [("Headline", answer.get("headline", "")), ("The line about the decision", answer.get("for_the_decision", ""))] + [(f"Claim {n}", c["text"]) for n, c in enumerate(claims, 1) if c.get("kind") == "cause"]:
        if shares and ABSOLUTE.search(text) and max(shares) < 95:
            problems.append(("cause", f"{where} says it explains everything. The evidence says {max(shares)}%."))

    advice = answer.get("recommendation")
    if advice in ("keep", "cut"):
        worth = next((e["content"] for e in reversed(cited) if e["kind"] == "test" and e["source"] == "value_for_money"
                      and e["content"].get("segment") == segment), None)
        if worth is None:
            problems.append(("cause", f"Recommending '{advice}' needs a value_for_money result for {segment}. Cite one, or don't recommend."))
        elif worth["passed"] != (advice == "keep"):
            problems.append(("cause", f"The value_for_money result doesn't support '{advice}'."))

    # 4. History: past answers and the lessons people taught us
    for old in history:
        lesson = old.get("lesson")
        if lesson and conclusion in lesson.get("for_conclusions", []) and lesson.get("needs_query") \
                and not any(e["kind"] == "data" and e["source"] == lesson["needs_query"] for e in cited):
            problems.append(("history", f"We learned this on {spoken(old.get('date'))}: {lesson['text']}", f"Run and cite {lesson['needs_query']}."))
        for week, figure in (old.get("figures") or {}).items():
            now = next((r["signups"] for e in evidence.items.values() if e["source"] == "weekly_totals"
                        for r in e["content"] if r["week_start"] == week), None)
            told = any(c.get("kind") == "history" and any((evidence.get(i) or {}).get("source") == old["id"]
                       for i in c.get("evidence", [])) for c in claims)
            if now and abs(now - figure) / figure > .01 and not told:
                problems.append(("history", f"On {spoken(old.get('date'))} we said there were {figure:,} sign-ups in the week of {spoken(week)}. "
                                            f"Now it's {now:,}. Explain the difference before this goes out.",
                                 f"Add a claim of kind history that cites {old['id']}. Describe the old answer by its date, not its ID."))
    return as_list(problems)


def check_slide(design, answer, evidence, days, request_dates=()):
    """The slide may not say more than the checked answer did."""
    cited = evidence.of([i for c in answer["claims"] for i in c.get("evidence", [])])
    problems = []
    for name, limit in (("title", 95), ("takeaway", 130), ("mark_label", 24)):
        text = design.get(name) or ""
        problems += check_numbers(text, cited, f"The slide's {name.replace('_', ' ')}", request_dates)
        if len(text) > limit:
            problems.append(("slide", f"The {name.replace('_', ' ')} is {len(text)} characters. Keep it under {limit}."))
        shares = [e["content"]["share_of_change_pct"] for e in cited if e["kind"] == "test" and "share_of_change_pct" in e["content"]]
        if shares and ABSOLUTE.search(text) and max(shares) < 95:
            problems.append(("cause", f"The {name} says it explains everything. The evidence says {max(shares)}%."))
        if CAUSAL.search(text) and not any(c.get("kind") == "cause" for c in answer["claims"]):
            problems.append(("cause", f"The {name} names a cause, but the answer doesn't."))
    if design.get("big_number") == "cost_per_signup" and not any(e["source"] == "value_for_money" for e in cited):
        problems.append(("slide", "There is no cost for each sign-up in the evidence cited. Choose another big number."))
    if not design.get("title"):
        problems.append(("slide", "The slide needs a title."))
    if design.get("mark_day") and design["mark_day"] not in days:
        problems.append(("slide", f"{design['mark_day']} isn't one of the days on the chart."))
    return as_list(problems)
