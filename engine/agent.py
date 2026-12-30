"""One agent: a model, a brief, and only the tools its runbook gives it."""
import json

from tools.toolbox import Refused


class NeedsPerson(Exception):
    """Something hit a limit or can't be settled. Stop and hand over."""


class Budget:
    def __init__(self, limit):
        self.limit, self.used = limit, 0

    def spend(self, usage):
        self.used += (getattr(usage, "input_tokens", 0) or 0) + (getattr(usage, "output_tokens", 0) or 0)
        if self.used > self.limit:
            raise NeedsPerson(f"This request passed its limit of {self.limit:,} tokens.")


def submit_spec(runbook):
    claim = {"type": "object", "properties": {
        "text": {"type": "string", "description": "One plain sentence. Every number must appear in the evidence cited. Never write evidence or ticket IDs in it: describe a past answer by its date."},
        "kind": {"type": "string", "enum": ["finding", "cause", "reported", "unknown", "history"]},
        "evidence": {"type": "array", "items": {"type": "string"}, "description": "Evidence IDs, or a past ticket ID."}},
        "required": ["text", "kind", "evidence"]}
    return {"name": "submit_answer", "description": "Submit the answer for checking. Problems come back to you to fix.",
            "input_schema": {"type": "object", "properties": {
                "conclusion": {"type": "string", "enum": list(runbook.conclusions)},
                "segment": {"type": "string", "description": "The segment you tested, if the conclusion names one."},
                "headline": {"type": "string", "description": "The slide title. The finding in one sentence, under 90 characters."},
                "for_the_decision": {"type": "string", "description": "One sentence on what this means for the decision the requester named, and what it doesn't settle. Under 120 characters."}, "claims": {"type": "array", "items": claim},
                "recommendation": {"type": "string", "enum": ["keep", "cut", "none"], "description": "For a decision about spend. keep or cut need value_for_money. Otherwise none."},
                "least_sure": {"type": "string"}, "not_checked": {"type": "string"}},
                "required": ["conclusion", "headline", "for_the_decision", "recommendation", "claims", "least_sure", "not_checked"]}}


def slide_spec():
    text = lambda d: {"type": "string", "description": d}
    return {"name": "submit_slide", "description": "Submit the slide design for checking. Problems come back to you to fix.",
            "input_schema": {"type": "object", "properties": {
                "title": text("The finding in one sentence, under 90 characters."),
                "takeaway": text("What it means for the decision, and what it doesn't settle. Under 120 characters."),
                "breakdown": {"type": "string", "enum": ["by_channel", "by_device"], "description": "The split that makes the point best."},
                "mark_day": text("The day to mark on the daily chart, YYYY-MM-DD, or empty for none."),
                "mark_label": text("What happened that day, in up to three words."),
                "big_number": {"type": "string", "enum": ["share_of_change", "total_change", "cost_per_signup"], "description": "The figure to show large."},
                "why": text("One sentence on why you designed it this way.")},
                "required": ["title", "takeaway", "breakdown", "mark_day", "mark_label", "big_number", "why"]}}


SUBMIT = {"submit_answer": submit_spec, "submit_slide": lambda _: slide_spec()}


def run(role, runbook, client, settings, toolbox, prompt, system, log, budget, on_submit=None):
    spec, limits = runbook.agents[role], settings["limits"]
    submit = next((t for t in spec["tools"] if t in SUBMIT), None)
    tools = toolbox.specs(spec["tools"]) + ([SUBMIT[submit](runbook)] if submit else [])
    allowed = {t["name"] for t in tools}
    messages = [{"role": "user", "content": prompt}]
    for _ in range(limits["turns_per_agent"]):
        reply = client.messages.create(model=settings["model"], max_tokens=settings["max_tokens_per_reply"],
                                       system=system, tools=tools, messages=messages)
        budget.spend(getattr(reply, "usage", None))
        if reply.stop_reason == "max_tokens":
            raise NeedsPerson(f"The {role} agent's reply was cut off.")
        text = " ".join(b.text for b in reply.content if b.type == "text").strip()
        calls = [b for b in reply.content if b.type == "tool_use"]
        messages.append({"role": "assistant", "content": reply.content})
        if not calls:
            if on_submit is None:
                log(role, "finding", {"text": text})
                return text
            messages.append({"role": "user", "content": f"Use {submit} to finish." + (" If you can't explain the change, conclude 'unknown'." if submit == "submit_answer" else "")})
            continue
        if text: log(role, "thinking", {"text": text})
        results = []
        for call in calls:
            bad = False
            try:
                if call.name not in allowed: raise Refused(f"You don't have a tool called {call.name}.")
                if call.name == submit:
                    problems = on_submit(call.input)
                    if not problems: return call.input
                    content, bad = json.dumps({"accepted": False, "problems": problems}), True
                else:
                    eid = toolbox.use(spec["prefix"], call.name, call.input)
                    log(role, "tool", {"tool": call.name, "args": call.input, "evidence": toolbox.ev.get(eid)})
                    content = toolbox.ev.as_text(eid)
            except (Refused, TypeError, KeyError, AttributeError) as e:
                content, bad = str(e), True
                log(role, "refused", {"tool": call.name, "args": call.input, "why": str(e)})
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": content, "is_error": bad})
        messages.append({"role": "user", "content": results})
    raise NeedsPerson(f"The {role} agent ran out of turns.")
