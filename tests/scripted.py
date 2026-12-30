"""A stand-in for the AI model that follows a script. It exists to test the engine.

It makes no decisions, so a rehearsal says nothing about how well a real model does.
"""
from types import SimpleNamespace as NS


class ScriptedClient:
    def __init__(self, scripts):
        self.scripts = {k: list(v) for k, v in scripts.items()}
        self.messages, self.seen = NS(create=self.create), []

    def create(self, system, **kw):
        role = system.split("You are the ", 1)[1].split(" agent", 1)[0]
        self.seen.append((role, system, kw))
        step = self.scripts[role].pop(0)
        if isinstance(step, str):
            return NS(content=[NS(type="text", text=step)], stop_reason="end_turn", usage=None)
        calls = [NS(type="tool_use", id=f"{role}-{len(self.seen)}-{i}", name=n, input=a) for i, (n, a) in enumerate(step)]
        return NS(content=calls, stop_reason="tool_use", usage=None)
