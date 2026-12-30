"""Past answers and what people said about them. New answers are checked against both."""
import json
from pathlib import Path


class History:
    def __init__(self, path, sample=(), lessons_only=False):
        self.path = Path(path) if path else None
        own = json.loads(self.path.read_text(encoding="utf-8")) if self.path and self.path.exists() else []
        self.items, self.lessons_only = list(sample) + own, lessons_only

    def related(self, runbook, metric):
        return [h for h in self.items if h["runbook"] == runbook and h["metric"] == metric
                and (not self.lessons_only or h.get("sample") or h.get("lesson"))]

    def add(self, item):
        self.items.append(item)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            own = [h for h in self.items if not h.get("sample")]
            self.path.write_text(json.dumps(own, indent=2, ensure_ascii=False), encoding="utf-8")


def lesson_from(text, conclusion, needs_query=None):
    """An analyst's correction, stored so the next answer has to respect it."""
    return {"text": text, "for_conclusions": [conclusion], "needs_query": needs_query}
