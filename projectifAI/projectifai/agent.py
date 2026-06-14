"""projectifAI document scanner and Azure DevOps planning runner."""

from __future__ import annotations

import argparse
import csv
import html
import json
import os
import re
import sys
import urllib.request
import zipfile
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from typing import Iterable
from xml.etree import ElementTree

from .foundry_iq import FoundryIQClient, FoundryIQConfig
from .reminders import (
    FileOutboxChannel,
    GraphMailChannel,
    Reminder,
    ReminderState,
    SmtpChannel,
    TeamsWebhookChannel,
)


SUPPORTED_EXTENSIONS = {".csv", ".docx", ".htm", ".html", ".json", ".md", ".txt"}
TIMELINE_WORDS = ("action item", "abgabe", "aufgabe", "deadline", "deliverable", "due", "faellig", "input", "meilenstein", "milestone", "owner", "review", "task", "todo")
BLOCKER_WORDS = ("blocked", "blocker", "fehlt", "missing", "offen", "pending", "tbd", "unassigned", "waiting for", "wartet auf")
OWNER_RE = re.compile(r"\b(?:owner|verantwortlich|assignee|assigned to|zustaendig)\s*[:=-]\s*([A-Za-z0-9_.@ -]{2,80})", re.IGNORECASE)
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
DATE_PATTERNS = (
    re.compile(r"\b(20\d{2})[-/](\d{1,2})[-/](\d{1,2})(?:[ T](\d{1,2}):(\d{2}))?\b"),
    re.compile(r"\b(\d{1,2})\.(\d{1,2})\.(20\d{2})(?:\s+(\d{1,2}):(\d{2}))?\b"),
)
RELATIVE_DAY_RE = re.compile(r"\b(heute|morgen|montag|dienstag|mittwoch|donnerstag|freitag|samstag|sonntag)\b(?:\s+(\d{1,2}):(\d{2}))?", re.IGNORECASE)
WEEKDAYS = {"montag": 0, "dienstag": 1, "mittwoch": 2, "donnerstag": 3, "freitag": 4, "samstag": 5, "sonntag": 6}


@dataclass
class DocumentChunk:
    path: str
    line: int
    text: str


@dataclass
class KnowledgeHit:
    source: str
    line: int
    relevance: float
    text: str


@dataclass
class TimelineFinding:
    id: str
    title: str
    owner: str | None
    due_at: str | None
    status: str
    risk: str
    risk_reasons: list[str] = field(default_factory=list)
    missing_inputs: list[str] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    evidence: list[str] = field(default_factory=list)
    knowledge_hits: list[KnowledgeHit] = field(default_factory=list)
    reminder: str = ""


@dataclass
class SkillProfile:
    name: str
    role: str
    skills: list[str] = field(default_factory=list)
    capacity: str = "unknown"
    contact: str | None = None


@dataclass
class DevOpsWorkItem:
    id: str
    type: str
    title: str
    description: str
    area_path: str
    iteration_path: str | None
    priority: int
    state: str
    due_at: str | None
    required_skills: list[str] = field(default_factory=list)
    suggested_assignees: list[dict[str, object]] = field(default_factory=list)
    source_evidence: list[str] = field(default_factory=list)
    acceptance_criteria: list[str] = field(default_factory=list)


class LocalProjectKnowledge:
    def __init__(self, chunks: list[DocumentChunk]) -> None:
        self.chunks = chunks

    def lookup(self, query: str, limit: int = 3) -> list[KnowledgeHit]:
        terms = {token.lower() for token in re.split(r"[^A-Za-z0-9]+", query) if len(token) >= 4}
        hits: list[KnowledgeHit] = []
        for chunk in self.chunks:
            lower = chunk.text.lower()
            relevance = sum(1 for term in terms if term in lower)
            if any(word in lower for word in ("policy", "regel", "security", "review", "freeze", "submission", "permission")):
                relevance += 2
            if relevance > 0:
                hits.append(KnowledgeHit(chunk.path, chunk.line, float(relevance), shorten(chunk.text, 280)))
        hits.sort(key=lambda item: (-item.relevance, item.source, item.line))
        return hits[:limit]


class KnowledgeProvider:
    def __init__(self, local: LocalProjectKnowledge, foundry: FoundryIQClient | None) -> None:
        self.local = local
        self.foundry = foundry

    def lookup(self, query: str, limit: int = 3) -> list[KnowledgeHit]:
        if self.foundry is None:
            return self.local.lookup(query, limit)
        foundry_hits = self.foundry.retrieve(query)
        hits = [
            KnowledgeHit(source=hit.source, line=0, relevance=hit.relevance or 100.0, text=shorten(hit.text, 280))
            for hit in foundry_hits[:limit]
        ]
        return hits or self.local.lookup(query, limit)


def shorten(value: str, limit: int) -> str:
    value = re.sub(r"\s+", " ", value).strip()
    return value if len(value) <= limit else value[: limit - 3].rstrip() + "..."


def iter_documents(root: Path) -> Iterable[Path]:
    if root.is_file():
        if root.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield root
        return
    for path in root.rglob("*"):
        if path.is_file() and path.suffix.lower() in SUPPORTED_EXTENSIONS:
            yield path


def read_docx(path: Path) -> str:
    with zipfile.ZipFile(path) as archive:
        raw_xml = archive.read("word/document.xml")
    root = ElementTree.fromstring(raw_xml)
    parts: list[str] = []
    for node in root.iter():
        if node.tag.endswith("}t") and node.text:
            parts.append(node.text)
        elif node.tag.endswith("}p"):
            parts.append("\n")
    return html.unescape(" ".join(parts))


def read_csv(path: Path) -> str:
    rows: list[str] = []
    with path.open("r", encoding="utf-8", errors="replace", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames:
            for index, row in enumerate(reader, start=2):
                pairs = [f"{key}: {value}" for key, value in row.items() if value]
                if pairs:
                    rows.append(f"row {index}: " + "; ".join(pairs))
        else:
            handle.seek(0)
            for index, row in enumerate(csv.reader(handle), start=1):
                rows.append(f"row {index}: " + "; ".join(row))
    return "\n".join(rows)


def read_document(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".docx":
        return read_docx(path)
    if suffix == ".json":
        return json.dumps(json.loads(path.read_text(encoding="utf-8", errors="replace")), ensure_ascii=False, indent=2)
    if suffix == ".csv":
        return read_csv(path)
    return path.read_text(encoding="utf-8", errors="replace")


def strip_markup(line: str) -> str:
    line = re.sub(r"<[^>]+>", " ", line)
    line = re.sub(r"^\s*[-*#>\d.)\[]+\s*", "", line)
    return html.unescape(re.sub(r"\s+", " ", line)).strip()


def load_chunks(paths: list[Path]) -> list[DocumentChunk]:
    chunks: list[DocumentChunk] = []
    for root in paths:
        for path in iter_documents(root):
            try:
                text = read_document(path)
            except Exception as exc:
                print(f"skip {path}: {exc}", file=sys.stderr)
                continue
            for line_no, raw_line in enumerate(text.splitlines(), start=1):
                line = strip_markup(raw_line)
                if line:
                    chunks.append(DocumentChunk(str(path), line_no, line))
    return chunks


def parse_due_at(text: str, today: date) -> datetime | None:
    for pattern in DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue
        groups = match.groups()
        if len(groups[0]) == 4:
            year, month, day = int(groups[0]), int(groups[1]), int(groups[2])
        else:
            day, month, year = int(groups[0]), int(groups[1]), int(groups[2])
        return datetime.combine(date(year, month, day), time(int(groups[3] or 17), int(groups[4] or 0)), tzinfo=timezone.utc)
    relative = RELATIVE_DAY_RE.search(text)
    if not relative:
        return None
    token = relative.group(1).lower()
    if token == "heute":
        due_day = today
    elif token == "morgen":
        due_day = today + timedelta(days=1)
    else:
        due_day = today + timedelta(days=(WEEKDAYS[token] - today.weekday()) % 7)
    return datetime.combine(due_day, time(int(relative.group(2) or 17), int(relative.group(3) or 0)), tzinfo=timezone.utc)


def extract_owner(text: str) -> str | None:
    match = OWNER_RE.search(text)
    if not match:
        return None
    owner = re.split(r"\s+(?:due|bis|deadline|status|deliverable|input)\b", match.group(1), maxsplit=1, flags=re.IGNORECASE)[0].strip(" .;,-")
    return None if owner.lower() in {"tbd", "missing", "none", "unassigned", "offen"} else owner or None


def title_from_line(text: str) -> str:
    explicit = re.search(r"\b(deliverable|task|action item|todo|blocker)\s*[:=-]\s*([^;|]+)", text, flags=re.IGNORECASE)
    if explicit:
        return shorten(f"{explicit.group(1).title()}: {explicit.group(2).strip(' .;,-')}", 120)
    cleaned = re.sub(r"\b(?:owner|verantwortlich|assignee|assigned to|zustaendig)\s*[:=-]\s*[A-Za-z0-9_.@ -]{2,80}", "", text, flags=re.IGNORECASE)
    cleaned = re.sub(r"\b(?:due|deadline|bis|faellig)\s*[:=-]?\s*[^;|,]+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\bstatus\s*[:=-]\s*[^;|,]+", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"(;\s*)+", "; ", cleaned).strip(" -:;,.")
    return shorten(cleaned or text, 120)


def is_timeline_candidate(text: str) -> bool:
    lower = text.lower()
    if lower.startswith(("if ", "any ", "the ", "no submission changes", "prototype clickpaths")):
        return False
    has_action_shape = bool(re.search(r"\b(deliverable|action item|task|todo|blocker|open input)\b", lower))
    has_missing_input = any(word in lower for word in BLOCKER_WORDS) and any(word in lower for word in ("owner", "input", "deliverable", "review", "screenshot", "document"))
    return has_action_shape or has_missing_input or (any(word in lower for word in TIMELINE_WORDS) and parse_due_at(text, date.today()) is not None)


def classify_missing_inputs(text: str) -> list[str]:
    lower = text.lower()
    if not any(word in lower for word in BLOCKER_WORDS):
        return []
    missing: list[str] = []
    if "input" in lower or "waiting for" in lower or "wartet auf" in lower:
        missing.append("external input missing")
    if "tbd" in lower or "unassigned" in lower:
        missing.append("assignment or decision still TBD")
    if "fehlt" in lower or "missing" in lower:
        missing.append("required deliverable or information missing")
    return missing or ["blocker mentioned without resolution"]


def risk_for(due_at: datetime | None, owner: str | None, missing_inputs: list[str], blockers: list[str], now: datetime) -> tuple[str, list[str]]:
    score = 0
    reasons: list[str] = []
    if owner is None:
        score += 2
        reasons.append("owner missing")
    if due_at is None:
        score += 1
        reasons.append("deadline missing or not machine-readable")
    else:
        hours = (due_at - now).total_seconds() / 3600
        if hours < 0:
            score += 4
            reasons.append("deadline already passed")
        elif hours <= 24:
            score += 3
            reasons.append("deadline within 24 hours")
        elif hours <= 72:
            score += 2
            reasons.append("deadline within 72 hours")
    if missing_inputs:
        score += 2
        reasons.extend(missing_inputs)
    if blockers:
        score += 2
        reasons.append("explicit blocker found")
    if score >= 5:
        return "high", reasons
    if score >= 2:
        return "medium", reasons
    return "low", reasons or ["no immediate risk signal"]


def make_id(index: int, title: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    return f"projectifAI-{index:03d}-{slug[:54] or 'timeline-item'}"


def draft_reminder(finding: TimelineFinding) -> str:
    ask = "Please confirm status, missing input, and next concrete delivery time."
    if finding.risk == "high":
        ask = "Please respond today: this item is blocking or close to deadline."
    elif finding.risk == "low":
        ask = "No automated reminder is required yet; projectifAI will keep watching this item."
    context = finding.knowledge_hits[0].text if finding.knowledge_hits else "No Foundry IQ context returned."
    return "\n".join(
        [
            ask,
            f"Item: {finding.title}",
            f"Due: {finding.due_at or 'missing'}",
            f"Risk: {finding.risk} ({'; '.join(finding.risk_reasons[:3])})",
            f"Missing input: {'; '.join(finding.missing_inputs) if finding.missing_inputs else 'none detected'}",
            f"Foundry IQ context: {context}",
        ]
    )


SKILL_KEYWORDS = {
    "api": ["api", "backend", "integration", "mcp", "server", "webhook"],
    "azure-devops": ["azure devops", "ado", "boards", "epic", "feature", "user story", "work item"],
    "data-analysis": ["analysis", "extract", "mapping", "document", "requirements"],
    "frontend": ["frontend", "ui", "ux", "copilot", "teams"],
    "security": ["security", "permission", "privacy", "secret", "tenant", "auth"],
    "testing": ["test", "qa", "acceptance", "validation", "smoke"],
}


def infer_required_skills(text: str) -> list[str]:
    lower = text.lower()
    skills = [skill for skill, terms in SKILL_KEYWORDS.items() if any(term in lower for term in terms)]
    return skills or ["project-management"]


def load_skill_profiles(path: str | None) -> list[SkillProfile]:
    if not path:
        return []
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, list):
        raise SystemExit("--people-skills must point to a JSON list")
    profiles: list[SkillProfile] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        profiles.append(
            SkillProfile(
                name=str(item.get("name") or "Unknown"),
                role=str(item.get("role") or "Contributor"),
                skills=[str(skill).lower() for skill in item.get("skills", [])],
                capacity=str(item.get("capacity") or "unknown"),
                contact=str(item.get("contact")) if item.get("contact") else None,
            )
        )
    return profiles


def match_profiles(required_skills: list[str], profiles: list[SkillProfile], limit: int = 3) -> list[dict[str, object]]:
    matches: list[dict[str, object]] = []
    required = {skill.lower() for skill in required_skills}
    for profile in profiles:
        profile_skills = set(profile.skills)
        overlap = sorted(required & profile_skills)
        score = len(overlap)
        if profile.capacity.lower() in {"high", "available", "open"}:
            score += 1
        if score <= 0:
            continue
        matches.append(
            {
                "name": profile.name,
                "role": profile.role,
                "contact": profile.contact,
                "matched_skills": overlap,
                "capacity": profile.capacity,
                "score": score,
            }
        )
    matches.sort(key=lambda item: (-int(item["score"]), str(item["name"])))
    return matches[:limit]


def build_devops_structure(
    findings: list[TimelineFinding],
    people: list[SkillProfile],
    project_name: str,
    area_path: str | None,
    iteration_path: str | None,
) -> dict[str, object]:
    normalized_area = area_path or project_name
    epic_id = f"projectifai-epic-{re.sub(r'[^a-z0-9]+', '-', project_name.lower()).strip('-') or 'project'}"
    epic = DevOpsWorkItem(
        id=epic_id,
        type="Epic",
        title=f"{project_name} delivery structure",
        description="Top-level work structure generated from project documents and knowledge base evidence.",
        area_path=normalized_area,
        iteration_path=iteration_path,
        priority=1,
        state="New",
        due_at=None,
        required_skills=["project-management", "azure-devops"],
        suggested_assignees=match_profiles(["project-management", "azure-devops"], people),
        acceptance_criteria=["Source document scope is represented as Azure DevOps work items.", "Owners and skill matches are reviewed before sync."],
    )
    work_items: list[DevOpsWorkItem] = [epic]
    for index, finding in enumerate(findings, start=1):
        required = infer_required_skills(" ".join([finding.title, " ".join(finding.evidence), " ".join(finding.risk_reasons)]))
        priority = {"high": 1, "medium": 2, "low": 3}[finding.risk]
        item_type = "Task" if finding.owner or finding.due_at else "User Story"
        work_items.append(
            DevOpsWorkItem(
                id=f"projectifai-{index:03d}",
                type=item_type,
                title=finding.title,
                description=f"Generated from document evidence. Risk: {finding.risk}. Reasons: {', '.join(finding.risk_reasons)}.",
                area_path=normalized_area,
                iteration_path=iteration_path,
                priority=priority,
                state="New",
                due_at=finding.due_at,
                required_skills=required,
                suggested_assignees=match_profiles(required, people),
                source_evidence=finding.evidence,
                acceptance_criteria=[
                    "Task scope is confirmed by the product or project owner.",
                    "Required skills and assignee recommendation are reviewed.",
                    "Definition of done is added before implementation starts.",
                ],
            )
        )
    return {
        "project_name": project_name,
        "area_path": normalized_area,
        "iteration_path": iteration_path,
        "work_item_count": len(work_items),
        "work_items": [asdict(item) for item in work_items],
    }


def build_devops_payload(args: argparse.Namespace, now: datetime) -> dict[str, object]:
    payload = build_payload(args, now)
    people = load_skill_profiles(getattr(args, "people_skills", None))
    findings = [
        TimelineFinding(
            id=str(item["id"]),
            title=str(item["title"]),
            owner=str(item["owner"]) if item.get("owner") else None,
            due_at=str(item["due_at"]) if item.get("due_at") else None,
            status=str(item["status"]),
            risk=str(item["risk"]),
            risk_reasons=[str(value) for value in item.get("risk_reasons", [])],
            missing_inputs=[str(value) for value in item.get("missing_inputs", [])],
            blockers=[str(value) for value in item.get("blockers", [])],
            evidence=[str(value) for value in item.get("evidence", [])],
        )
        for item in payload["findings"]
        if isinstance(item, dict)
    ]
    payload["devops_structure"] = build_devops_structure(
        findings=findings,
        people=people,
        project_name=getattr(args, "project_name", None) or "Imported Project",
        area_path=getattr(args, "area_path", None),
        iteration_path=getattr(args, "iteration_path", None),
    )
    payload["people_skill_source"] = getattr(args, "people_skills", None)
    return payload


def sync_devops(payload: dict[str, object], args: argparse.Namespace) -> dict[str, object]:
    structure = payload.get("devops_structure") or {}
    if getattr(args, "dry_run", True):
        return {"mode": "dry-run", "synced": 0, "candidate_count": structure.get("work_item_count", 0)}
    bridge_url = getattr(args, "devops_bridge_url", None) or os.getenv("PROJECTIFAI_DEVOPS_MCP_BRIDGE_URL")
    if not bridge_url:
        raise SystemExit("DevOps sync requires --devops-bridge-url or PROJECTIFAI_DEVOPS_MCP_BRIDGE_URL")
    raw = json.dumps({"devops_structure": structure}).encode("utf-8")
    request = urllib.request.Request(
        bridge_url.rstrip("/") + "/work-items/import",
        data=raw,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = response.read().decode("utf-8")
    return {"mode": "mcp-bridge", "status": "submitted", "response": json.loads(body) if body else {}}


def extract_findings(chunks: list[DocumentChunk], knowledge: KnowledgeProvider, now: datetime) -> list[TimelineFinding]:
    findings: list[TimelineFinding] = []
    for chunk in chunks:
        if not is_timeline_candidate(chunk.text):
            continue
        owner = extract_owner(chunk.text)
        due_at = parse_due_at(chunk.text, now.date())
        missing = classify_missing_inputs(chunk.text)
        blockers = [chunk.text] if any(word in chunk.text.lower() for word in BLOCKER_WORDS) else []
        risk, reasons = risk_for(due_at, owner, missing, blockers, now)
        title = title_from_line(chunk.text)
        finding = TimelineFinding(
            id=make_id(len(findings) + 1, title),
            title=title,
            owner=owner,
            due_at=due_at.isoformat() if due_at else None,
            status="needs_attention" if risk in {"medium", "high"} else "watch",
            risk=risk,
            risk_reasons=reasons,
            missing_inputs=missing,
            blockers=blockers,
            evidence=[f"{chunk.path}:{chunk.line}: {chunk.text}"],
            knowledge_hits=knowledge.lookup(title + " " + chunk.text),
        )
        finding.reminder = draft_reminder(finding)
        findings.append(finding)
    findings.sort(key=lambda item: ({"high": 0, "medium": 1, "low": 2}[item.risk], item.due_at or "9999"))
    return findings


def summarize(findings: list[TimelineFinding]) -> dict[str, object]:
    counts = {"high": 0, "medium": 0, "low": 0}
    for item in findings:
        counts[item.risk] += 1
    return {
        "finding_count": len(findings),
        "risk_counts": counts,
        "missing_owner_count": sum(1 for item in findings if item.owner is None),
        "missing_deadline_count": sum(1 for item in findings if item.due_at is None),
        "missing_input_count": sum(1 for item in findings if item.missing_inputs),
        "top_risks": [item.id for item in findings[:5] if item.risk in {"high", "medium"}],
    }


def render_markdown(payload: dict[str, object]) -> str:
    findings = payload["findings"]
    summary = payload["summary"]
    assert isinstance(findings, list)
    assert isinstance(summary, dict)
    lines = [
        "# projectifAI Agent Report",
        "",
        f"Generated at: `{payload['generated_at']}`",
        "",
        "## Summary",
        "",
        f"- Findings: `{summary['finding_count']}`",
        f"- High risk: `{summary['risk_counts']['high']}`",
        f"- Medium risk: `{summary['risk_counts']['medium']}`",
        f"- Missing owners: `{summary['missing_owner_count']}`",
        f"- Missing deadlines: `{summary['missing_deadline_count']}`",
        f"- Missing inputs/blockers: `{summary['missing_input_count']}`",
        "",
        "## Findings",
        "",
    ]
    for item in findings:
        lines.extend(
            [
                f"### {item['risk'].upper()} - {item['title']}",
                "",
                f"- Owner: `{item['owner'] or 'missing'}`",
                f"- Due: `{item['due_at'] or 'missing'}`",
                f"- Reasons: {', '.join(item['risk_reasons'])}",
                f"- Missing inputs: {', '.join(item['missing_inputs']) if item['missing_inputs'] else 'none detected'}",
                "",
                "Evidence:",
            ]
        )
        for evidence in item["evidence"]:
            lines.append(f"- `{evidence}`")
        if item["knowledge_hits"]:
            lines.extend(["", "Foundry IQ / project context:"])
            for hit in item["knowledge_hits"][:3]:
                lines.append(f"- `{hit['source']}` {hit['text']}")
        lines.extend(["", "Reminder draft:", "", "```text", item["reminder"], "```", ""])
    devops = payload.get("devops_structure")
    if isinstance(devops, dict):
        lines.extend(["", "## Azure DevOps Structure", ""])
        lines.append(f"- Project: `{devops.get('project_name')}`")
        lines.append(f"- Area path: `{devops.get('area_path')}`")
        lines.append(f"- Iteration path: `{devops.get('iteration_path') or 'not set'}`")
        lines.append(f"- Work items: `{devops.get('work_item_count')}`")
        lines.extend(["", "| Type | Priority | Title | Suggested assignees |", "| --- | ---: | --- | --- |"])
        for work_item in devops.get("work_items", []):
            if not isinstance(work_item, dict):
                continue
            assignees = ", ".join(str(match.get("name")) for match in work_item.get("suggested_assignees", []) if isinstance(match, dict))
            lines.append(f"| {work_item.get('type')} | {work_item.get('priority')} | {work_item.get('title')} | {assignees or 'review needed'} |")
    return "\n".join(lines).rstrip() + "\n"


def foundry_client_from_env(args: argparse.Namespace) -> FoundryIQClient | None:
    endpoint = args.foundry_search_endpoint or os.getenv("PROJECTIFAI_FOUNDRY_SEARCH_ENDPOINT")
    kb_name = args.foundry_knowledge_base or os.getenv("PROJECTIFAI_FOUNDRY_KNOWLEDGE_BASE")
    api_key = args.foundry_api_key or os.getenv("PROJECTIFAI_FOUNDRY_API_KEY")
    bearer = args.foundry_bearer_token or os.getenv("PROJECTIFAI_FOUNDRY_BEARER_TOKEN")
    query_auth = args.foundry_query_source_authorization or os.getenv("PROJECTIFAI_FOUNDRY_QUERY_SOURCE_AUTHORIZATION")
    if not endpoint or not kb_name:
        return None
    return FoundryIQClient(
        FoundryIQConfig(
            search_service_endpoint=endpoint,
            knowledge_base_name=kb_name,
            api_key=api_key,
            bearer_token=bearer,
            query_source_authorization=query_auth,
            output_mode=args.foundry_output_mode,
            reasoning_effort=args.foundry_reasoning_effort,
        )
    )


def build_payload(args: argparse.Namespace, now: datetime) -> dict[str, object]:
    paths = [Path(item) for item in args.paths]
    chunks = load_chunks(paths)
    knowledge = KnowledgeProvider(LocalProjectKnowledge(chunks), foundry_client_from_env(args))
    findings = extract_findings(chunks, knowledge, now)
    return {
        "agent": "projectifAI",
        "generated_at": now.isoformat(),
        "scanned_paths": [str(path) for path in paths],
        "scanned_chunk_count": len(chunks),
        "foundry_iq": {
            "enabled": foundry_client_from_env(args) is not None,
            "search_endpoint": args.foundry_search_endpoint or os.getenv("PROJECTIFAI_FOUNDRY_SEARCH_ENDPOINT"),
            "knowledge_base": args.foundry_knowledge_base or os.getenv("PROJECTIFAI_FOUNDRY_KNOWLEDGE_BASE"),
            "api_version": "2026-04-01",
        },
        "summary": summarize(findings),
        "findings": [asdict(item) for item in findings],
    }


def load_contacts(path: str | None) -> dict[str, str]:
    if not path:
        return {}
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise SystemExit("--contacts must point to a JSON object mapping owner names to recipients")
    return {str(key).lower(): str(value) for key, value in payload.items()}


def resolve_recipient(owner: object, contacts: dict[str, str], default_recipient: str) -> str:
    raw_owner = str(owner or "").strip()
    if raw_owner and EMAIL_RE.match(raw_owner):
        return raw_owner
    if raw_owner.lower() in contacts:
        return contacts[raw_owner.lower()]
    return default_recipient


def should_send(item: dict[str, object], now: datetime, threshold_hours: int, min_risk: str) -> bool:
    risk_rank = {"low": 0, "medium": 1, "high": 2}
    if risk_rank[str(item["risk"])] < risk_rank[min_risk]:
        return False
    due_raw = item.get("due_at")
    if not due_raw:
        return str(item["risk"]) == "high"
    due = datetime.fromisoformat(str(due_raw))
    return (due - now).total_seconds() / 3600 <= threshold_hours


def channel_from_args(args: argparse.Namespace):
    if args.channel == "file":
        return FileOutboxChannel(Path(args.outbox))
    if args.channel == "teams-webhook":
        url = args.teams_webhook_url or os.getenv("PROJECTIFAI_TEAMS_WEBHOOK_URL")
        if not url:
            raise SystemExit("--teams-webhook-url or PROJECTIFAI_TEAMS_WEBHOOK_URL is required")
        return TeamsWebhookChannel(url)
    if args.channel == "graph-mail":
        token = args.graph_access_token or os.getenv("PROJECTIFAI_GRAPH_ACCESS_TOKEN")
        if not token:
            raise SystemExit("--graph-access-token or PROJECTIFAI_GRAPH_ACCESS_TOKEN is required")
        return GraphMailChannel(token, args.graph_sender_user_id)
    if args.channel == "smtp":
        password = args.smtp_password or os.getenv("PROJECTIFAI_SMTP_PASSWORD")
        if not all([args.smtp_host, args.smtp_username, password, args.smtp_sender]):
            raise SystemExit("SMTP requires --smtp-host, --smtp-username, --smtp-sender, and password")
        return SmtpChannel(args.smtp_host, args.smtp_port, args.smtp_username, password, args.smtp_sender)
    raise SystemExit(f"unknown channel: {args.channel}")


def run_reminders(payload: dict[str, object], args: argparse.Namespace, now: datetime) -> dict[str, object]:
    state = ReminderState(Path(args.state_file))
    channel = channel_from_args(args)
    contacts = load_contacts(args.contacts)
    sent: list[dict[str, str]] = []
    skipped: list[str] = []
    for item in payload["findings"]:
        assert isinstance(item, dict)
        if not should_send(item, now, args.deadline_threshold_hours, args.min_risk):
            skipped.append(str(item["id"]))
            continue
        key = f"{item['id']}:{item.get('due_at') or 'no-due'}:{item['risk']}"
        if state.has_sent(key):
            skipped.append(str(item["id"]))
            continue
        recipient = resolve_recipient(item.get("owner"), contacts, args.default_recipient)
        reminder = Reminder(
            finding_id=str(item["id"]),
            recipient=recipient,
            subject=f"projectifAI {str(item['risk']).upper()} - {item['title']}",
            body=str(item["reminder"]),
            risk=str(item["risk"]),
        )
        if args.dry_run:
            result = f"dry-run:{args.channel}"
        else:
            result = channel.send(reminder)
            state.mark_sent(key, result)
        sent.append({"id": str(item["id"]), "recipient": recipient, "result": result})
    return {"sent": sent, "skipped": skipped}


def add_foundry_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--foundry-search-endpoint", default=None, help="Azure AI Search endpoint hosting the Foundry IQ knowledge base.")
    parser.add_argument("--foundry-knowledge-base", default=None, help="Foundry IQ knowledge base name.")
    parser.add_argument("--foundry-api-key", default=None, help="Azure AI Search API key for Foundry IQ retrieval.")
    parser.add_argument("--foundry-bearer-token", default=None, help="Bearer token for role-based Foundry IQ retrieval.")
    parser.add_argument("--foundry-query-source-authorization", default=None, help="User token passed via x-ms-query-source-authorization.")
    parser.add_argument("--foundry-output-mode", default="extractiveData", choices=["answerSynthesis", "extractiveData"])
    parser.add_argument("--foundry-reasoning-effort", default="low", choices=["minimum", "low", "medium"])


def add_devops_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-name", default="Imported Project")
    parser.add_argument("--area-path", default=None)
    parser.add_argument("--iteration-path", default=None)
    parser.add_argument("--people-skills", default="samples/people_skills.json", help="JSON list of people, skills, contacts, and capacity.")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="projectifAI document-to-DevOps planning agent")
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="Scan project documents and write reports.")
    scan.add_argument("paths", nargs="+")
    scan.add_argument("--output", default="runtime/projectifAI_agent_report.json")
    scan.add_argument("--markdown-output", default="runtime/projectifAI_agent_report.md")
    scan.add_argument("--now", default=None)
    scan.add_argument("--print-summary", action="store_true")
    add_foundry_args(scan)

    plan = sub.add_parser("plan", help="Create an Azure DevOps-ready work-item structure with skill matches.")
    plan.add_argument("paths", nargs="+")
    plan.add_argument("--output", default="runtime/projectifai_devops_plan.json")
    plan.add_argument("--markdown-output", default="runtime/projectifai_devops_plan.md")
    plan.add_argument("--now", default=None)
    plan.add_argument("--print-summary", action="store_true")
    add_foundry_args(plan)
    add_devops_args(plan)

    sync = sub.add_parser("sync-devops", help="Dry-run or submit generated work items to a configured DevOps MCP bridge.")
    sync.add_argument("paths", nargs="+")
    sync.add_argument("--output", default="runtime/projectifai_devops_plan.json")
    sync.add_argument("--markdown-output", default="runtime/projectifai_devops_plan.md")
    sync.add_argument("--now", default=None)
    sync.add_argument("--dry-run", action="store_true", default=True)
    sync.add_argument("--execute", dest="dry_run", action="store_false", help="Submit to the configured bridge instead of dry-run.")
    sync.add_argument("--devops-bridge-url", default=None)
    sync.add_argument("--print-summary", action="store_true")
    add_foundry_args(sync)
    add_devops_args(sync)

    remind = sub.add_parser("remind", help="Scan and send automated reminders for urgent findings.")
    remind.add_argument("paths", nargs="+")
    remind.add_argument("--output", default="runtime/projectifAI_agent_report.json")
    remind.add_argument("--markdown-output", default="runtime/projectifAI_agent_report.md")
    remind.add_argument("--now", default=None)
    remind.add_argument("--deadline-threshold-hours", type=int, default=48)
    remind.add_argument("--min-risk", default="medium", choices=["low", "medium", "high"])
    remind.add_argument("--dry-run", action="store_true", help="Evaluate reminders without sending.")
    remind.add_argument("--channel", default="file", choices=["file", "teams-webhook", "graph-mail", "smtp"])
    remind.add_argument("--outbox", default="runtime/outbox")
    remind.add_argument("--state-file", default="runtime/reminder_state.json")
    remind.add_argument("--default-recipient", default="team@example.com")
    remind.add_argument("--contacts", default=None, help="JSON object mapping owner names to email addresses or channel recipients.")
    remind.add_argument("--teams-webhook-url", default=None)
    remind.add_argument("--graph-access-token", default=None)
    remind.add_argument("--graph-sender-user-id", default="me")
    remind.add_argument("--smtp-host", default=None)
    remind.add_argument("--smtp-port", type=int, default=587)
    remind.add_argument("--smtp-username", default=None)
    remind.add_argument("--smtp-password", default=None)
    remind.add_argument("--smtp-sender", default=None)
    remind.add_argument("--print-summary", action="store_true")
    add_foundry_args(remind)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    now = datetime.fromisoformat(args.now) if args.now else datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    if args.command in {"plan", "sync-devops"}:
        payload = build_devops_payload(args, now)
    else:
        payload = build_payload(args, now)
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    Path(args.markdown_output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.markdown_output).write_text(render_markdown(payload), encoding="utf-8")
    result = None
    if args.command == "remind":
        result = run_reminders(payload, args, now)
        payload["reminder_run"] = result
        Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.command == "sync-devops":
        result = sync_devops(payload, args)
        payload["devops_sync"] = result
        Path(args.output).write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    if args.print_summary:
        print(json.dumps({"summary": payload["summary"], "devops_structure": payload.get("devops_structure", {}).get("work_item_count"), "result": result}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


