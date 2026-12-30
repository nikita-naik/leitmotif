#!/usr/bin/env python3
"""Leitmotif, from the command line.

  python run.py rehearse            try the engine with a scripted stand-in, no AI key needed
  python run.py demo                run the demo request with a real model; you approve the answer
  python run.py evaluate --cases 3  score a real model on requests with known answers (default: all)
  python run.py evaluate --more 4   add 4 new kinds of case to the last score
  python run.py page                build demo/index.html from your latest real demo run
  python run.py status              how close each runbook is to working without approval
"""
import argparse
import os
import sys
import time
from pathlib import Path

from engine.approvals import Autonomy
from engine.history import History, lesson_from
from engine.orchestrator import Orchestrator, load_settings
from engine.runbook import ROOT, load_all, match
from sample_company.make_data import WEEK, build

QUESTION, DECISION = "Why did sign-ups drop last week?", "Whether to cut the paid search budget"


def echo(e):
    who, k = e["who"], e["kind"]
    line = {"slack": lambda: f"Slack to {e['to']}: {e['text']}", "email": lambda: f"Email to {e['to']}: {e['text'].splitlines()[0]}",
            "triage": lambda: f"{e['verdict']}: {e['why']}", "plan": lambda: f"{', '.join(e['agents'])}. {e['why']}",
            "tool": lambda: f"{e['tool']} {e['args'] or ''} -> {e['evidence']['id']}", "finding": lambda: e["text"], "thinking": lambda: e["text"],
            "design": lambda: "slide design " + ("passed: " + e["design"]["why"] if not e["problems"] else "BLOCKED: " + "; ".join(p["message"] for p in e["problems"])),
            "fallback": lambda: e["why"], "lessons": lambda: "passing on: " + " / ".join(x["text"] for x in e["lessons"]), "refused": lambda: f"{e['tool']} refused: {e['why']}", "blocked": lambda: "BLOCKED\n    - " + "\n    - ".join(p["message"] for p in e["problems"]),
            "output": lambda: f"built {', '.join(e['files'])}. Look in the draft folder before you approve", "passed": lambda: "draft passed every check", "needs_person": lambda: e["why"], "approval": lambda: e["why"]}[k]()
    print(f"[{who}] {line}")


def approve(answer, evidence, mark):
    print("\n" + "=" * 70 + f"\n{answer['headline']}\n")
    for c in answer["claims"]:
        print(f"  - ({c['kind']}) {c['text']}  [{', '.join(c['evidence'])}]")
    print(f"\n  Least sure about: {answer['least_sure']}\n  Couldn't check:   {answer['not_checked']}\n" + "=" * 70)
    t = time.time()
    try:
        yes = input("Send this answer and its slide? Type yes, or anything else to send it back: ").strip().lower() == "yes"
        d = {"approved": yes, "by": "analyst", "fingerprint": mark, "seconds": round(time.time() - t)}
        if not yes:
            note = input("What should it have done? This becomes a lesson for next time: ").strip()
            if note: d["lesson"] = lesson_from(note, answer["conclusion"])
        return d
    except EOFError:
        return None                                  # silence is never a yes


def message_ok(name, question):
    try:
        return input(f"\nThe agent wants to ask {name}: “{question}”\nSend it? (yes/no) ").strip().lower() == "yes"
    except EOFError:
        return False


def real_client():
    if not os.environ.get("ANTHROPIC_API_KEY"):
        sys.exit("Set ANTHROPIC_API_KEY first. Use your own key, never one from work. See README.md.")
    try:
        import anthropic
    except ImportError:
        sys.exit("Run: pip install -r requirements.txt")
    return anthropic.Anthropic()


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["rehearse", "demo", "evaluate", "status", "page"])
    p.add_argument("--cases", type=int, help="how many cases to run")
    p.add_argument("--more", type=int, help="add this many new cases to the last score, new kinds of problem first")
    a = p.parse_args()
    settings, books = load_settings(), load_all()
    ledger = Autonomy(ROOT / "state" / "autonomy.json", settings["autonomy"]["correct_in_a_row"])
    if a.command == "status":
        for n in books:
            print(f"{n}: {'works without approval' if ledger.earned(n) else 'needs approval'}, {ledger.streak(n)} of {ledger.needed} correct in a row")
        return
    if a.command == "page":
        from demo.build_page import build_page
        found = sorted((ROOT / "runs").glob("demo-*/run.json"))
        done = [f for f in found if '"status": "delivered"' in f.read_text(encoding="utf-8")]
        if not done: sys.exit("No delivered demo run yet. Run: python run.py demo")
        return print("Built", build_page(done[-1], settings, books["why-did-it-change"], ledger).relative_to(ROOT), "from", done[-1].parent.name)
    if a.command == "evaluate":
        from evaluate.run_tests import evaluate
        return evaluate(real_client(), settings, books["why-did-it-change"], ledger, a.cases, more=a.more)

    book = match(QUESTION, books)
    company = build(next(c for c in book.cases() if c["id"] == "demo"))
    request = {"question": QUESTION, "decision": DECISION, "metric": "signups", "week_start": WEEK}
    if a.command == "rehearse":
        from tests.rehearsal import client
        folder, label = ROOT / "runs" / "rehearsal", "scripted stand-in (no AI)"
        ledger = Autonomy(ROOT / "runs" / "scratch" / "none.json", settings["autonomy"]["correct_in_a_row"])
        yes = lambda ans, ev, mark: {"approved": True, "by": "rehearsal", "fingerprint": mark, "seconds": 0}
        o = Orchestrator(client(company), settings, book, company, History(None, company.history), ledger, folder, yes, lambda *_: True, label, echo)
    else:
        folder = ROOT / "runs" / time.strftime("demo-%Y%m%d-%H%M%S")
        # The demo asks the same question each time, so it mustn't find its own earlier answer. Lessons still carry over.
        past = History(ROOT / "state" / "history.json", company.history, lessons_only=True)
        o = Orchestrator(real_client(), settings, book, company, past, ledger,
                         folder, approve, message_ok, None, echo)
    r = o.handle(request, ticket=time.strftime("T-%m%d%H%M%S"))
    print(f"\nStatus: {r['status']}. Tokens: {r['tokens']:,}. Saved in {folder.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
