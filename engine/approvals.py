"""Sign-off and earned autonomy. A yes covers one exact answer, and silence is never a yes."""
import hashlib
import json
from pathlib import Path


def fingerprint(answer):
    return hashlib.sha256(json.dumps(answer, sort_keys=True).encode()).hexdigest()[:16]


class Autonomy:
    def __init__(self, path, needed):
        self.path, self.needed = Path(path), needed
        self.data = json.loads(self.path.read_text()) if self.path.exists() else {}

    def streak(self, runbook):
        return self.data.get(runbook, {}).get("streak", 0)

    def earned(self, runbook):
        return self.data.get(runbook, {}).get("autonomous", False)

    def restart(self, runbook):
        """Begin a new streak, so the same cases can't be counted twice."""
        self.data[runbook] = {"streak": 0, "autonomous": False}

    def record(self, runbook, correct, serious=False):
        """20 correct in a row earns autonomy. A serious error takes it away."""
        r = self.data.setdefault(runbook, {"streak": 0, "autonomous": False})
        r["streak"] = r["streak"] + 1 if correct and not serious else 0
        if r["streak"] >= self.needed: r["autonomous"] = True
        if serious: r["autonomous"] = False
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2))


def may_deliver(answer, decision, autonomy, runbook, external=False, money=False):
    """The only door out. Returns (allowed, reason)."""
    if decision and decision.get("approved") and decision.get("fingerprint") == fingerprint(answer):
        return True, f"approved by {decision['by']}"
    if decision and decision.get("approved"):
        return False, "the answer changed after it was approved"
    if decision:
        return False, "sent back by the analyst"
    if external or money:
        return False, "this always needs a person"
    if autonomy.earned(runbook):
        return True, "this runbook has earned autonomy"
    return False, "waiting for approval"
