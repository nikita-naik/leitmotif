"""Loads a runbook folder. The engine knows nothing about any particular request type."""
import importlib.util
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


class Runbook:
    def __init__(self, folder):
        self.folder = Path(folder)
        _, head, self.text = (self.folder / "runbook.md").read_text(encoding="utf-8").split("---\n", 2)
        self.spec = yaml.safe_load(head)
        self.name, self.title = self.spec["name"], self.spec["title"]
        self.agents, self.stages = self.spec["agents"], self.spec.get("stages", [])
        self.conclusions = self.spec["conclusions"]
        self.intake = yaml.safe_load((self.folder / "intake.yaml").read_text(encoding="utf-8"))
        self.queries = {p.stem: p.read_text(encoding="utf-8") for p in sorted((self.folder / "queries").glob("*.sql"))}
        self.tests = {}
        fixed = self.folder / "causal_tests.py"
        if fixed.exists():
            spec = importlib.util.spec_from_file_location(f"tests_{self.name.replace('-', '_')}", fixed)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            self.tests = module.TESTS

    def cases(self):
        return yaml.safe_load((self.folder / "tests" / "cases.yaml").read_text(encoding="utf-8")) or []


def load_all(root=ROOT / "runbooks"):
    return {b.name: b for b in (Runbook(p.parent) for p in sorted(Path(root).glob("*/runbook.md"))
                                if not p.parent.name.startswith("_"))}


def match(question, books):
    """The runbook whose keywords fit best, or None, which means ask a person."""
    words = set("".join(c if c.isalnum() else " " for c in question.lower()).split())
    scored = sorted(((len(words & set(b.spec["match"])), n) for n, b in books.items()), reverse=True)
    return books[scored[0][1]] if scored and scored[0][0] >= 2 else None
