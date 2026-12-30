"""Everything an agent learns gets an ID and a type: data, test, document, person or history."""
import json
import threading


class Evidence:
    def __init__(self):
        self.items, self._lock, self._count = {}, threading.Lock(), {}

    def add(self, prefix, kind, source, content):
        with self._lock:
            n = self._count[prefix] = self._count.get(prefix, 0) + 1
            eid = f"{prefix}{n}"
            self.items[eid] = {"id": eid, "kind": kind, "source": source, "content": content}
        return eid

    def get(self, eid):
        return self.items.get(eid)

    def of(self, ids):
        return [self.items[i] for i in ids if i in self.items]

    def as_text(self, eid):
        e = self.items[eid]
        return json.dumps({"evidence_id": eid, "type": e["kind"], "source": e["source"], "content": e["content"]}, ensure_ascii=False)
