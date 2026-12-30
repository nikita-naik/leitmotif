"""What agents can do. Every result becomes evidence with an ID."""
import re
import sqlite3
import threading

SPECS = {
    "run_query": ("Run one of the approved queries.", {"name": "string"}),
    "run_test": ("Run one of the fixed tests. Some need a segment, and persistence also needs from_day (YYYY-MM-DD).",
                 {"name": "string", "segment": "string?", "from_day": "string?"}),
    "search_documents": ("Search company notes and industry headlines. Returns the best matches.", {"words": "string"}),
    "search_history": ("Look up past answers about this metric, and the corrections people made.", {}),
    "ask_person": ("Send one short, factual question to a colleague in the directory. A greeting and introduction are added for you.", {"person": "string", "question": "string"}),
    "request_data": ("Ask a colleague for numbers that aren't in the tables, such as spend. Write it as a polite, complete question, such as 'Could you share ... ?'. If they have them, they become evidence "
                     "and the tests can use them. A greeting and introduction are added for you.", {"person": "string", "question": "string"}),
}


class Refused(Exception):
    """A tool said no. The agent sees why and can try something else."""


class Toolbox:
    def __init__(self, company, runbook, request, evidence, history, directory, channel, may_message):
        self.co, self.book, self.req, self.ev = company, runbook, request, evidence
        self.history, self.directory, self.channel, self.may_message = history, directory, channel, may_message
        self.lock, self.asked, self.met = threading.Lock(), {}, set()
        self.p = {"week": request["week_start"], "prev": request["prev_start"]}

    def specs(self, names):
        out = []
        for n in names:
            if n not in SPECS: continue
            text, fields = SPECS[n]
            props = {k: {"type": "string"} for k in fields}
            if n == "run_query": props["name"]["enum"] = list(self.book.queries)
            if n == "run_test": props["name"]["enum"] = list(self.book.tests)
            if n in ("ask_person", "request_data"): props["person"]["enum"] = list(self.directory)
            out.append({"name": n, "description": text, "input_schema": {
                "type": "object", "properties": props, "required": [k for k, t in fields.items() if not t.endswith("?")]}})
        return out

    def use(self, prefix, name, args):
        kind, source, content = getattr(self, name)(**args)
        return self.ev.add(prefix, kind, source, content)

    def run_query(self, name):
        if name not in self.book.queries: raise Refused(f"There is no approved query called {name}.")
        with self.lock:
            cur = self.co.db.execute(self.book.queries[name], self.p)
            cols = [c[0] for c in cur.description]
            return "data", name, [dict(zip(cols, r)) for r in cur.fetchall()]

    def run_test(self, name, segment=None, from_day=None):
        if name not in self.book.tests: raise Refused(f"There is no test called {name}.")
        try:
            with self.lock:
                return "test", name, self.book.tests[name](self.co.db, segment=segment, from_day=from_day, **self.p)
        except (ValueError, KeyError, sqlite3.Error) as e:
            raise Refused(str(e))

    def search_documents(self, words):
        want = set(re.findall(r"[a-z]{3,}", words.lower()))
        score = lambda d: len(want & set(re.findall(r"[a-z]{3,}", (d["title"] + " " + d["text"]).lower())))
        hits = sorted((d for d in self.co.documents if score(d)), key=score, reverse=True)[:3]
        return ("document", "notes", hits) if hits else ("nothing_found", "notes", [])

    def search_history(self):
        items = self.history.related(self.book.name, self.req["metric"])
        for h in items: self._remember(h)
        return "history", "past answers", [{k: h[k] for k in ("id", "date", "question", "answer", "lesson")} for h in items]

    def _remember(self, h):
        """Past answers can be cited by their own ticket ID."""
        with self.ev._lock:
            self.ev.items.setdefault(h["id"], {"id": h["id"], "kind": "history", "source": h["id"], "content": h})

    def introduce(self, person, message):
        if not message.strip().endswith("?"):
            raise Refused("Write to people as you'd speak to them: a complete, polite question that ends with a question mark.")
        """Colleagues always know who is asking, for whom and why. Added by code, so an agent can't forget."""
        name, sam = self.directory[person]["name"], self.req.get("requester", "Sam")
        with self.lock:
            met = person in self.met
            self.met.add(person)
        if met:
            return f"Hi again {name}, it's Leit, still on the analysis for {sam}. {message}"
        return f"Hi {name}, I'm Leit, running an exploratory analysis for {sam}: “{self.req['question']}” {message}"

    def ask_person(self, person, question):
        who = self.directory.get(person)
        if not who: raise Refused(f"{person} isn't in the directory.")
        if who.get("external"): raise Refused(f"{who['name']} is outside the company. A person has to contact them.")
        file = self.co.files.get(person)
        if file and any(w in question.lower() for w in file["about"]):
            return self.request_data(person, question)   # they'd just send the file
        message = self.introduce(person, question)
        if not self.may_message(who["name"], message): raise Refused("The analyst didn't approve this message.")
        self.channel.post("Leitmotif", message, to=who["name"])
        reply = self.co.replies.get(person)
        if reply is None:
            self.channel.post("Leitmotif", "A quick reminder about my question above.", to=who["name"])
            return "no_reply", who["name"], {"question": question, "reply": None, "note": "No reply after one reminder."}
        with self.lock:
            self.asked[person] = self.asked.get(person, 0) + 1
            if self.asked[person] > 1:               # simulated colleagues don't repeat themselves
                reply = "Nothing else changed on my side that week. That's everything I know."
        self.channel.post(who["name"], reply, to="Leitmotif")
        return "person", who["name"], {"question": question, "reply": reply}

    def request_data(self, person, question):
        who = self.directory.get(person)
        if not who: raise Refused(f"{person} isn't in the directory.")
        if who.get("external"): raise Refused(f"{who['name']} is outside the company. A person has to contact them.")
        message = self.introduce(person, question)
        if not self.may_message(who["name"], message): raise Refused("The analyst didn't approve this message.")
        self.channel.post("Leitmotif", message, to=who["name"], topic="data")
        file = self.co.files.get(person)
        if not file or self.co.replies.get(person) is None:
            self.channel.post(who["name"], "Sorry, I don't have those numbers.", to="Leitmotif", topic="data")
            return "nothing_found", who["name"], []
        with self.lock:
            cols = list(file["rows"][0])
            self.co.db.execute(f"DELETE FROM {file['table']}")
            self.co.db.executemany(f"INSERT INTO {file['table']} VALUES({','.join('?' * len(cols))})", [tuple(x.values()) for x in file["rows"]])
        self.channel.post(who["name"], "Here you go. This is what I have, by week.", to="Leitmotif", files=[file["name"]], topic="data")
        return "data", f"{file['name']} from {who['name']}", file["rows"]
