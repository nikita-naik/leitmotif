"""Slack and email, simulated. Email is written as real .eml files that open as one thread."""
import threading
from email.message import EmailMessage
from pathlib import Path


class Slack:
    def __init__(self, log):
        self.log, self.messages, self._lock = log, [], threading.Lock()

    def post(self, sender, text, to=None, files=(), topic=None):
        with self._lock:
            self.messages.append({"from": sender, "to": to, "text": text})
        self.log(sender, "slack", {"to": to, "text": text, "attachments": [Path(f).name for f in files], **({"topic": topic} if topic else {})})


class EmailThread:
    def __init__(self, folder, ticket, subject, requester, log):
        self.folder, self.ticket, self.subject, self.to, self.log, self.n = Path(folder), ticket, subject, requester, log, 0

    def send(self, text, attachments=()):
        self.n += 1
        m = EmailMessage()
        m["From"], m["To"] = "Leitmotif <leitmotif@halfstep.example>", self.to
        m["Subject"] = ("Re: " if self.n > 1 else "") + self.subject
        m["Message-ID"] = f"<{self.ticket}.{self.n}@halfstep.example>"
        if self.n > 1:
            m["In-Reply-To"] = f"<{self.ticket}.{self.n - 1}@halfstep.example>"
            m["References"] = " ".join(f"<{self.ticket}.{i}@halfstep.example>" for i in range(1, self.n))
        m.set_content(text)
        for path in attachments:
            path = Path(path)
            kind = {"svg": ("image", "svg+xml"), "md": ("text", "markdown"),
                    "pptx": ("application", "vnd.openxmlformats-officedocument.presentationml.presentation")}.get(path.suffix[1:], ("application", "octet-stream"))
            m.add_attachment(path.read_bytes(), maintype=kind[0], subtype=kind[1], filename=path.name)
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / f"{self.n:02d}.eml").write_bytes(bytes(m))
        self.log("Leitmotif", "email", {"to": self.to, "text": text, "attachments": [Path(a).name for a in attachments]})
