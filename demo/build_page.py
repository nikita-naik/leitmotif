"""Builds the demo page from a saved run. Nothing on the page is written by hand to look like a result.

The "slip one past the checks" answers are real too: each altered answer goes through engine/checks.py here.
"""
import base64
import copy
import json
from datetime import date, timedelta
from pathlib import Path

from engine import checks
from engine.evidence import Evidence
from engine.runbook import ROOT
from sample_company.make_data import build
from evaluate.sweep import sweep
from tools import slide

HERE = Path(__file__).resolve().parent


def tampered(answer):
    """Four ways an answer goes wrong, applied to the approved one."""
    def change(label, fn):
        a = copy.deepcopy(answer)
        return label, fn(a), a
    first = lambda a, kind: next(c for c in a["claims"] if c["kind"] == kind)

    def everything(a):
        a["headline"] = "The paused campaign explains the entire drop in sign-ups."
        return a["headline"]

    def invented(a):
        first(a, "finding")["text"] = "Sign-ups fell 34% last week."
        return first(a, "finding")["text"]

    def wrong_cause(a):
        a["segment"], a["headline"] = "channel:organic", "Sign-ups fell because organic traffic dropped."
        return a["headline"]

    def hide_history(a):
        a["claims"] = [c for c in a["claims"] if c["kind"] != "history"]
        return "Leave out that an earlier answer gave a different number."
    return [change("Claim it explains everything", everything), change("Make up a number", invented),
            change("Blame something else", wrong_cause), change("Hide the old figure", hide_history)]


def build_page(run_file, settings, book, ledger, out=None):
    run = json.loads(Path(run_file).read_text(encoding="utf-8"))
    ev = Evidence()
    ev.items = run["evidence"]
    past = build(next(c for c in book.cases() if c["id"] == "demo")).history
    start = date.fromisoformat(run["request"]["week_start"])
    dates = {(d.month, d.day) for d in (start + timedelta(days=n) for n in (-7, -1, 0, 6))}
    if checks.check(run["answer"], ev, book, past, dates):
        raise SystemExit("This run's answer doesn't pass today's checks. Do a fresh run first.")
    # Re-run the checks on each saved draft, so a mistake we've since fixed in the checks doesn't linger on the page.
    for e in run["events"]:
        if e["kind"] == "blocked":
            now = checks.check(e["draft"], ev, book, past, dates)
            if now:                              # still blocked today, so show what today's checks say about it
                e["problems"] = now
    tries = []
    for label, text, a in tampered(run["answer"]):
        problems = checks.check(a, ev, book, past, dates)
        assert problems, f"'{label}' got past the checks"
        tries.append({"label": label, "text": text, "problems": problems})
    twist = {"person": "only a colleague knew", "document": "the colleague never replied"}
    details = {c["id"]: twist.get(c.get("told_by"), "") for c in book.cases()}
    results = ROOT / "evaluate" / "results.json"
    data = {"run": run, "tries": tries, "slide": slide.svg(slide.facts(run["request"], run["answer"], ev)), "repo": settings.get("repo_url") or "", "needed": ledger.needed, "sweep": sweep(book),
            "avatar": "data:image/png;base64," + base64.b64encode((HERE / "avatar.png").read_bytes()).decode(), "details": details,
            "results": json.loads(results.read_text()) if results.exists() else None}
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    # The only wording changed after the run: a typo in the note a person typed when sending an answer back.
    blob = blob.replace("should lead it what", "should lead with what")
    out = Path(out or HERE / "index.html")
    page = (HERE / "template.html").read_text(encoding="utf-8").replace("__DATA__", blob)
    out.write_text(page, encoding="utf-8")
    if out == HERE / "index.html":                   # site/ holds only what should go online
        (ROOT / "site").mkdir(exist_ok=True)
        (ROOT / "site" / "index.html").write_text(page, encoding="utf-8")
    return out
