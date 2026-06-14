"""Minimal REST host for the projectifAI Microsoft 365 agent actions."""

from __future__ import annotations

import argparse
import json
import os
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .agent import build_devops_payload, build_payload, run_reminders, sync_devops


def load_dotenv(path: Path, allowed_prefixes: tuple[str, ...] = ("PROJECTIFAI_",)) -> None:
    if not path.exists():
        return
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if allowed_prefixes and not key.startswith(allowed_prefixes):
            continue
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def default_args(command: str, body: dict[str, Any]) -> argparse.Namespace:
    return argparse.Namespace(
        command=command,
        paths=body.get("paths") or ["samples/project_docs"],
        output=body.get("output") or "runtime/projectifAI_agent_report.json",
        markdown_output=body.get("markdownOutput") or "runtime/projectifAI_agent_report.md",
        now=body.get("now"),
        print_summary=False,
        foundry_search_endpoint=body.get("foundrySearchEndpoint"),
        foundry_knowledge_base=body.get("foundryKnowledgeBase"),
        foundry_api_key=body.get("foundryApiKey"),
        foundry_bearer_token=body.get("foundryBearerToken"),
        foundry_query_source_authorization=body.get("foundryQuerySourceAuthorization"),
        foundry_output_mode=body.get("foundryOutputMode") or "extractiveData",
        foundry_reasoning_effort=body.get("foundryReasoningEffort") or "low",
        project_name=body.get("projectName") or "Imported Project",
        area_path=body.get("areaPath"),
        iteration_path=body.get("iterationPath"),
        people_skills=body.get("peopleSkills") or "samples/people_skills.json",
        devops_bridge_url=body.get("devopsBridgeUrl"),
        deadline_threshold_hours=int(body.get("deadlineThresholdHours") or 48),
        min_risk=body.get("minRisk") or "medium",
        dry_run=bool(body.get("dryRun", True)),
        channel=body.get("channel") or "file",
        outbox=body.get("outbox") or "runtime/outbox",
        state_file=body.get("stateFile") or "runtime/reminder_state.json",
        default_recipient=body.get("defaultRecipient") or "team@example.com",
        contacts=body.get("contacts"),
        teams_webhook_url=body.get("teamsWebhookUrl"),
        graph_access_token=body.get("graphAccessToken"),
        graph_sender_user_id=body.get("graphSenderUserId") or "me",
        smtp_host=body.get("smtpHost"),
        smtp_port=int(body.get("smtpPort") or 587),
        smtp_username=body.get("smtpUsername"),
        smtp_password=body.get("smtpPassword"),
        smtp_sender=body.get("smtpSender"),
    )


def parse_now(value: str | None) -> datetime:
    now = datetime.fromisoformat(value) if value else datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now


def write_reports(payload: dict[str, Any], args: argparse.Namespace) -> None:
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


class projectifAIHandler(BaseHTTPRequestHandler):
    server_version = "projectifAI-agent/0.3"

    def do_GET(self) -> None:  # noqa: N802
        if self.path in {"/", "/health"}:
            self.send_json({"ok": True, "agent": "projectifAI"})
            return
        if self.path == "/openapi.yaml":
            self.send_file(Path("appPackage") / "openapi.yaml", "application/yaml; charset=utf-8")
            return
        self.send_json({"ok": False, "error": "not found"}, status=404)

    def do_POST(self) -> None:  # noqa: N802
        try:
            length = int(self.headers.get("Content-Length") or "0")
            body = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
            if self.path == "/scan":
                args = default_args("scan", body)
                payload = build_payload(args, parse_now(args.now))
                write_reports(payload, args)
                self.send_json(payload)
                return
            if self.path == "/remind":
                args = default_args("remind", body)
                now = parse_now(args.now)
                payload = build_payload(args, now)
                payload["reminder_run"] = run_reminders(payload, args, now)
                write_reports(payload, args)
                self.send_json(payload)
                return
            if self.path == "/plan":
                args = default_args("plan", body)
                payload = build_devops_payload(args, parse_now(args.now))
                write_reports(payload, args)
                self.send_json(payload)
                return
            if self.path == "/devops/sync":
                args = default_args("sync-devops", body)
                now = parse_now(args.now)
                payload = build_devops_payload(args, now)
                payload["devops_sync"] = sync_devops(payload, args)
                write_reports(payload, args)
                self.send_json(payload)
                return
            self.send_json({"ok": False, "error": "not found"}, status=404)
        except Exception as exc:  # noqa: BLE001 - HTTP boundary should return JSON.
            self.send_json({"ok": False, "error": str(exc)}, status=500)

    def send_json(self, payload: dict[str, Any], status: int = 200) -> None:
        raw = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def send_file(self, path: Path, content_type: str) -> None:
        if not path.exists():
            self.send_json({"ok": False, "error": "not found"}, status=404)
            return
        raw = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def main() -> int:
    load_dotenv(Path(".env"))
    load_dotenv(Path("..") / ".env")
    parser = argparse.ArgumentParser(description="Run projectifAI REST action host")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    server = ThreadingHTTPServer((args.host, args.port), projectifAIHandler)
    print(f"projectifAI action host listening on http://{args.host}:{args.port}")
    server.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

