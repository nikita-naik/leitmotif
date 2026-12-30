"""Finished outputs, built from checked claims and cited evidence. No new numbers can enter here."""
from pathlib import Path

from engine.checks import spoken
from tools import slide

KINDS = {"finding": "Finding", "cause": "Cause", "reported": "Reported by a colleague", "unknown": "Not known", "history": "Compared with a past answer"}


def summary(request, answer, evidence, approval):
    lines = [f"# {answer['headline']}", "", f"**Question:** {request['question']}  ", f"**Decision it's for:** {request['decision']}  ",
             f"**Status:** {approval}", ""]
    if answer.get("for_the_decision"):
        lines += [answer["for_the_decision"], ""]
    for c in answer["claims"]:
        src = ", ".join(f"past answer from {spoken(e['content'].get('date'))}" if e["kind"] == "history" and isinstance(e["content"], dict) else f"{e['id']} ({e['kind']}: {e['source']})" for e in evidence.of(c.get("evidence", [])))
        lines.append(f"- **{KINDS.get(c['kind'], c['kind'])}.** {c['text']}" + (f" _{src}_" if src else ""))
    lines += ["", f"**Least sure about:** {answer.get('least_sure') or 'Nothing noted.'}", "",
              f"**Couldn't check:** {answer.get('not_checked') or 'Nothing noted.'}", ""]
    return "\n".join(lines)


def make(folder, request, answer, evidence, approval):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    files = [folder / "summary.md"]
    files[0].write_text(summary(request, answer, evidence, approval), encoding="utf-8")
    f = slide.facts(request, answer, evidence)
    (folder / "slide.svg").write_text(slide.svg(f), encoding="utf-8")
    try:
        slide.pptx(f, folder / "slide.pptx")
        files.insert(0, folder / "slide.pptx")
    except ImportError:                              # python-pptx isn't installed: the web version still works
        files.insert(0, folder / "slide.svg")
    return files
