"""Tries every suspect in every case against the fixed tests. No AI involved, so it's free to run.

A suspect is a channel, a device or the conversion rate, on each possible day, or a reason the weeks can't be compared.
"""
from engine.checks import outcome
from sample_company.make_data import CHANNELS, PREV, WEEK, build

SEGMENTS = [f"channel:{c}" for c in CHANNELS] + ["device:web", "device:mobile", "rate:conversion"]
DAYS = [f"2026-11-{n}" for n in range(16, 23)]


def suspects_that_pass(case, book):
    co, passed, tried = build(case), set(), set()
    for name, rule in book.conclusions.items():
        if name == "unknown":
            continue
        for segment in SEGMENTS if rule.get("backed_by") else [None]:
            for day in DAYS if segment else [None]:
                tried.add((segment or name, day))
                if all(outcome(book.tests[t](co.db, week=WEEK, prev=PREV, segment=segment, from_day=day), want) for t, want in rule["tests"].items()):
                    passed.add(segment or name)
    return passed, len(tried)


def sweep(book):
    cases, clean, tried = book.cases(), 0, 0
    for case in cases:
        want = case["expected"]
        passed, n = suspects_that_pass(case, book)
        tried += n
        clean += passed == (set() if want["conclusion"] == "unknown" else {want.get("segment", want["conclusion"])})
    return {"cases": len(cases), "clean": clean, "tried": tried}
