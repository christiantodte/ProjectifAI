"""Foundry IQ retrieval connector.

Foundry IQ knowledge bases are backed by Azure AI Search knowledge base APIs.
This connector calls the concrete retrieve endpoint:

POST {search_service_endpoint}/knowledgebases/{knowledge_base_name}/retrieve
     ?api-version=2025-11-01-preview
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


DEFAULT_API_VERSION = "2026-04-01"


@dataclass
class FoundryIQConfig:
    search_service_endpoint: str
    knowledge_base_name: str
    api_version: str = DEFAULT_API_VERSION
    api_key: str | None = None
    bearer_token: str | None = None
    query_source_authorization: str | None = None
    output_mode: str = "extractiveData"
    reasoning_effort: str = "low"
    max_runtime_seconds: int = 30
    max_output_size: int = 6000

    @property
    def retrieve_url(self) -> str:
        endpoint = self.search_service_endpoint.rstrip("/")
        kb = self.knowledge_base_name.strip("/")
        return f"{endpoint}/knowledgebases/{kb}/retrieve?api-version={self.api_version}"

    @property
    def mcp_url(self) -> str:
        endpoint = self.search_service_endpoint.rstrip("/")
        kb = self.knowledge_base_name.strip("/")
        return f"{endpoint}/knowledgebases/{kb}/mcp?api-version={self.api_version}"


@dataclass
class FoundryIQHit:
    source: str
    text: str
    relevance: float | None = None
    reference_id: str | None = None


class FoundryIQClient:
    def __init__(self, config: FoundryIQConfig) -> None:
        self.config = config

    def retrieve(self, query: str) -> list[FoundryIQHit]:
        if self.config.api_version == "2026-04-01":
            body = {
                "intents": [
                    {
                        "type": "semantic",
                        "search": query,
                    }
                ]
            }
        else:
            body = {
                "messages": [
                    {
                        "role": "user",
                        "content": [{"type": "text", "text": query}],
                    }
                ],
                "includeActivity": True,
                "retrievalReasoningEffort": {"kind": self.config.reasoning_effort},
                "outputMode": self.config.output_mode,
                "maxRuntimeInSeconds": self.config.max_runtime_seconds,
                "maxOutputSize": self.config.max_output_size,
            }
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.config.api_key:
            headers["api-key"] = self.config.api_key
        if self.config.bearer_token:
            headers["Authorization"] = f"Bearer {self.config.bearer_token}"
        if self.config.query_source_authorization:
            headers["x-ms-query-source-authorization"] = self.config.query_source_authorization

        request = urllib.request.Request(
            self.config.retrieve_url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self.config.max_runtime_seconds + 5) as response:
                payload = json.loads(response.read().decode("utf-8", errors="replace"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(f"Foundry IQ retrieve failed with HTTP {exc.code}: {detail}") from exc
        except (OSError, json.JSONDecodeError) as exc:
            raise RuntimeError(f"Foundry IQ retrieve failed: {exc}") from exc
        return parse_foundry_iq_response(payload)


def parse_foundry_iq_response(payload: dict[str, Any]) -> list[FoundryIQHit]:
    hits: list[FoundryIQHit] = []
    references_by_id: dict[str, dict[str, Any]] = {}
    for reference in payload.get("references") or []:
        if isinstance(reference, dict):
            ref_id = str(reference.get("id") or "")
            if ref_id:
                references_by_id[ref_id] = reference

    for item in payload.get("response") or []:
        if not isinstance(item, dict):
            continue
        for content in item.get("content") or []:
            if not isinstance(content, dict):
                continue
            text = str(content.get("text") or "").strip()
            if not text:
                continue
            ref_id = str(content.get("referenceId") or content.get("ref_id") or "")
            ref = references_by_id.get(ref_id, {})
            source_data = ref.get("sourceData") if isinstance(ref.get("sourceData"), dict) else {}
            source = str(
                source_data.get("title")
                or source_data.get("docKey")
                or ref.get("id")
                or "Foundry IQ"
            )
            relevance = ref.get("relevanceScore") or ref.get("score")
            hits.append(
                FoundryIQHit(
                    source=source,
                    text=text,
                    relevance=float(relevance) if isinstance(relevance, (int, float)) else None,
                    reference_id=ref_id or None,
                )
            )

    if hits:
        return hits

    # Some configurations return extractive references but no synthesized text.
    for reference in payload.get("references") or []:
        if not isinstance(reference, dict):
            continue
        source_data = reference.get("sourceData") if isinstance(reference.get("sourceData"), dict) else {}
        text = str(source_data.get("text") or source_data.get("content") or source_data.get("chunk") or "").strip()
        if not text:
            continue
        hits.append(
            FoundryIQHit(
                source=str(source_data.get("title") or source_data.get("docKey") or "Foundry IQ"),
                text=text,
                relevance=reference.get("relevanceScore") if isinstance(reference.get("relevanceScore"), (int, float)) else None,
                reference_id=str(reference.get("id") or "") or None,
            )
        )
    return hits

