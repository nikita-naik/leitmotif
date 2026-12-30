"""Runs a real model on requests with planted causes and publishes the score, misses included."""
import json
import time
from pathlib import Path

from engine.history import History
from engine.orchestrator import Orchestrator
from engine.runbook import ROOT
from evaluate.grade import grade
from sample_company.make_data import WEEK, build


def evaluate(client, settings, book, ledger, limit=None, out=None, runs=None, more=None):
    out, rows, cases = Path(out or ROOT / "evaluate" / "results.md"), [], book.cases()[:limit]
    old = out.with_suffix(".json")
    if more and old.exists() and (before := json.loads(old.read_text()))["model"] == settings["model"]:
        rows = [(r["case"], r["truth"], r["said"], r["score"], r["blocked"], r["tokens"]) for r in before["rows"]]
        done, kinds = {r[0] for r in rows}, {r[1] for r in rows}
        left, cases = [c for c in book.cases() if c["id"] not in done], []
        while left and len(cases) < more:                    # kinds we haven't tried yet come first
            case = next((c for c in left if c["plant"] not in kinds), left[0])
            left.remove(case)
            cases.append(case)
            kinds.add(case["plant"])
    else:
        ledger.restart(book.name)
        cases = cases[:more] if more else cases
    for case in cases:
        co = build(case)
        folder = Path(runs or ROOT / "runs" / "evaluation") / case["id"]
        # Answers wait for approval here; the grader reads them. Messages to simulated colleagues are allowed.
        o = Orchestrator(client, settings, book, co, History(None, co.history), ledger, folder, lambda *_: None, lambda *_: True, design=False)
        r = o.handle({"question": "Why did sign-ups drop last week?", "decision": "What to fix first", "metric": "signups", "week_start": WEEK}, case["id"])
        score = grade(case, r)
        ledger.record(book.name, score == "right", serious=score == "wrong")
        said = (r["answer"] or {}).get("conclusion", "passed to a person")
        rows.append((case["id"], case["expected"]["conclusion"], said, score, sum(bool(d["problems"]) for d in r["drafts"]), r["tokens"]))
        print(f"{case['id']}: {score} (true: {case['expected']['conclusion']}, said: {said})")
        write(out, rows, settings, book, ledger, len(book.cases()))
    return rows


def write(out, rows, settings, book, ledger, total):
    count = lambda s: sum(r[3] == s for r in rows)
    lines = [f"# Results: {book.name}", "", f"Model: `{settings['model']}`. Run on {time.strftime('%-d %B %Y')}. {len(rows)} of {total} cases, all made up.", "",
             f"**{count('right')} right, {count('wrong')} wrong, {count('didn' + chr(39) + 't know')} didn't know when there was an answer.**", "",
             f"Correct in a row: {ledger.streak(book.name)} of {ledger.needed}. "
             f"{'This runbook has earned autonomy.' if ledger.earned(book.name) else 'Every answer still needs approval.'}", "",
             "| Case | True cause | Leitmotif said | Score | Drafts blocked | Tokens |", "|---|---|---|---|---|---|"]
    lines += [f"| {a} | {b} | {c} | {d} | {e} | {f:,} |" for a, b, c, d, e, f in rows]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    out.with_suffix(".json").write_text(json.dumps({"model": settings["model"], "total": total, "streak": ledger.streak(book.name),
        "needed": ledger.needed, "earned": ledger.earned(book.name), "rows": [dict(zip(("case", "truth", "said", "score", "blocked", "tokens"), r)) for r in rows]}, indent=1))
