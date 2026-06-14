"""Reminder delivery channels and duplicate-send state."""

from __future__ import annotations

import json
import smtplib
import urllib.request
from dataclasses import dataclass
from email.message import EmailMessage
from pathlib import Path
from typing import Protocol


@dataclass
class Reminder:
    finding_id: str
    recipient: str
    subject: str
    body: str
    risk: str


class ReminderChannel(Protocol):
    def send(self, reminder: Reminder) -> str:
        ...


class FileOutboxChannel:
    def __init__(self, outbox: Path) -> None:
        self.outbox = outbox

    def send(self, reminder: Reminder) -> str:
        self.outbox.mkdir(parents=True, exist_ok=True)
        safe_id = "".join(ch if ch.isalnum() or ch in "-_" else "-" for ch in reminder.finding_id)
        path = self.outbox / f"{safe_id}.txt"
        path.write_text(
            f"To: {reminder.recipient}\nSubject: {reminder.subject}\nRisk: {reminder.risk}\n\n{reminder.body}\n",
            encoding="utf-8",
        )
        return str(path)


class TeamsWebhookChannel:
    def __init__(self, webhook_url: str) -> None:
        self.webhook_url = webhook_url

    def send(self, reminder: Reminder) -> str:
        payload = {"text": f"**{reminder.subject}**\n\n{reminder.body}"}
        request = urllib.request.Request(
            self.webhook_url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            return f"teams-webhook:{response.status}"


class GraphMailChannel:
    def __init__(self, access_token: str, sender_user_id: str = "me") -> None:
        self.access_token = access_token
        self.sender_user_id = sender_user_id

    def send(self, reminder: Reminder) -> str:
        endpoint = f"https://graph.microsoft.com/v1.0/users/{self.sender_user_id}/sendMail"
        if self.sender_user_id == "me":
            endpoint = "https://graph.microsoft.com/v1.0/me/sendMail"
        payload = {
            "message": {
                "subject": reminder.subject,
                "body": {"contentType": "Text", "content": reminder.body},
                "toRecipients": [{"emailAddress": {"address": reminder.recipient}}],
            },
            "saveToSentItems": True,
        }
        request = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.access_token}",
            },
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=20) as response:
            return f"graph-mail:{response.status}"


class SmtpChannel:
    def __init__(self, host: str, port: int, username: str, password: str, sender: str, use_tls: bool = True) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.sender = sender
        self.use_tls = use_tls

    def send(self, reminder: Reminder) -> str:
        message = EmailMessage()
        message["From"] = self.sender
        message["To"] = reminder.recipient
        message["Subject"] = reminder.subject
        message.set_content(reminder.body)
        with smtplib.SMTP(self.host, self.port, timeout=20) as client:
            if self.use_tls:
                client.starttls()
            client.login(self.username, self.password)
            client.send_message(message)
        return f"smtp:{self.host}"


class ReminderState:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.data = self._load()

    def _load(self) -> dict[str, str]:
        if not self.path.exists():
            return {}
        return json.loads(self.path.read_text(encoding="utf-8"))

    def has_sent(self, key: str) -> bool:
        return key in self.data

    def mark_sent(self, key: str, value: str) -> None:
        self.data[key] = value
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2, sort_keys=True) + "\n", encoding="utf-8")

