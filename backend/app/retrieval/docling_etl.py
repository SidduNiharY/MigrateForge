"""Docling-powered (with clean Markdown/table fallback) ETL and Contextual Retrieval enrichment."""

from __future__ import annotations

import hashlib
import importlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.core.security import ClearanceLevel


@dataclass(slots=True)
class ParsedChunk:
    """Single contextually enriched migration guide chunk ready for 768d embedding."""

    chunk_id: str
    doc_id: str
    title: str
    source_path: str
    tenant_id: str
    clearance: ClearanceLevel
    track: str
    framework: str
    section_heading: str
    contextual_prefix: str
    content: str
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def enriched_text(self) -> str:
        return f"{self.contextual_prefix}\n\n{self.content}".strip()


def _parse_frontmatter(raw_text: str) -> tuple[dict[str, str], str]:
    """Extract optional YAML-like frontmatter block (--- ... ---) from Markdown files."""
    if not raw_text.startswith("---"):
        return {}, raw_text
    lines = raw_text.splitlines()
    end_idx = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return {}, raw_text

    meta: dict[str, str] = {}
    for line in lines[1:end_idx]:
        if ":" in line:
            k, v = line.split(":", 1)
            meta[k.strip().lower()] = v.strip().strip('"').strip("'")
    body = "\n".join(lines[end_idx + 1 :]).lstrip()
    return meta, body


def _infer_track_and_framework(path_or_title: str) -> tuple[str, str]:
    lowered = path_or_title.lower()
    if any(k in lowered for k in ("nextjs", "next-js", "next.js")):
        return "framework_modernization", "nextjs"
    if any(k in lowered for k in ("react", "jquery", "html-to", "tailwind", "vite")):
        return "framework_modernization", "react"
    if "pydantic" in lowered:
        return "in_place_upgrade", "pydantic"
    if "sqlalchemy" in lowered:
        return "in_place_upgrade", "sqlalchemy"
    if "fastapi" in lowered:
        return "in_place_upgrade", "fastapi"
    if "typing" in lowered or "python" in lowered:
        return "in_place_upgrade", "python312"
    if "restricted" in lowered or "sdk" in lowered:
        return "in_place_upgrade", "internal_sdk"
    return "custom", "custom"


def _split_markdown_preserving_tables(markdown: str, max_chars: int = 1600) -> list[tuple[str, str]]:
    """Split Markdown by headings while keeping pipe-tables intact in their section."""
    sections: list[tuple[str, list[str]]] = []
    current_heading = "Overview"
    current_lines: list[str] = []

    for line in markdown.splitlines():
        heading_match = re.match(r"^(#{1,3})\s+(.+)$", line.strip())
        if heading_match:
            if current_lines:
                sections.append((current_heading, current_lines))
                current_lines = []
            current_heading = heading_match.group(2).strip()
        else:
            current_lines.append(line)
    if current_lines:
        sections.append((current_heading, current_lines))

    chunks: list[tuple[str, str]] = []
    for heading, lines in sections:
        body = "\n".join(lines).strip()
        if not body:
            continue
        if (len(body) <= max_chars or "|" in body) and len(body) <= max_chars * 2:
            # Never split inside a breaking-change table unless huge
            chunks.append((heading, body))
            continue

        # Split non-table prose by paragraph boundaries
        paragraphs = re.split(r"\n\s*\n", body)
        buf: list[str] = []
        buf_len = 0
        for para in paragraphs:
            if buf and buf_len + len(para) > max_chars:
                chunks.append((heading, "\n\n".join(buf)))
                buf = [para]
                buf_len = len(para)
            else:
                buf.append(para)
                buf_len += len(para) + 2
        if buf:
            chunks.append((heading, "\n\n".join(buf)))

    return chunks or [("Overview", markdown.strip())]


class DoclingMigrationETL:
    """Ingests official & custom migration guides via Docling (or Markdown/table parser fallback)."""

    def __init__(self, *, prefer_docling: bool = True) -> None:
        self._converter: Any | None = None
        if prefer_docling:
            try:
                docling_mod = importlib.import_module("docling.document_converter")
                self._converter = docling_mod.DocumentConverter()
            except Exception:
                self._converter = None

    @property
    def uses_docling(self) -> bool:
        return self._converter is not None

    def extract_markdown(self, file_path: Path) -> str:
        """Extract clean Markdown preserving tables from PDF/DOCX/MD files."""
        suffix = file_path.suffix.lower()
        if suffix in {".md", ".markdown", ".txt"}:
            return file_path.read_text(encoding="utf-8")

        if self._converter is not None:
            try:
                result = self._converter.convert(str(file_path))
                return str(result.document.export_to_markdown())
            except Exception:
                pass

        return file_path.read_text(encoding="utf-8", errors="ignore")

    def parse_markdown_document(
        self,
        *,
        doc_id: str,
        title: str,
        raw_markdown: str,
        source_path: str,
        tenant_id: str = "global",
        clearance: ClearanceLevel | str | None = None,
        track: str | None = None,
        framework: str | None = None,
    ) -> list[ParsedChunk]:
        """Parse Markdown into table-preserving chunks with Contextual Retrieval prefixes."""
        meta, body = _parse_frontmatter(raw_markdown)

        resolved_title = meta.get("title", title)
        raw_clearance = (
            clearance.value
            if isinstance(clearance, ClearanceLevel)
            else (clearance or meta.get("clearance"))
        )
        if not raw_clearance:
            raw_clearance = "restricted" if "restricted" in source_path.lower() else "public"
        resolved_clearance = ClearanceLevel(raw_clearance.lower())

        inferred_track, inferred_fw = _infer_track_and_framework(f"{source_path} {resolved_title}")
        resolved_track = track or meta.get("track") or inferred_track
        resolved_framework = framework or meta.get("framework") or inferred_fw
        resolved_tenant = meta.get("tenant_id", tenant_id)

        section_chunks = _split_markdown_preserving_tables(body)
        parsed: list[ParsedChunk] = []

        for idx, (heading, content) in enumerate(section_chunks):
            has_table = bool(re.search(r"^\|.+\|\s*$", content, re.MULTILINE))
            contextual_prefix = (
                f"[Migration Guide: {resolved_title} | Track: {resolved_track} | "
                f"Framework: {resolved_framework} | Section: {heading} | "
                f"Clearance: {resolved_clearance.value}]"
            )
            chunk_hash = hashlib.sha256(
                f"{doc_id}:{idx}:{heading}:{content[:64]}".encode()
            ).hexdigest()[:16]
            parsed.append(
                ParsedChunk(
                    chunk_id=f"{doc_id}::c{idx:03d}_{chunk_hash}",
                    doc_id=doc_id,
                    title=resolved_title,
                    source_path=source_path,
                    tenant_id=resolved_tenant,
                    clearance=resolved_clearance,
                    track=resolved_track,
                    framework=resolved_framework,
                    section_heading=heading,
                    contextual_prefix=contextual_prefix,
                    content=content,
                    metadata={
                        "has_breaking_change_table": has_table,
                        "chunk_index": idx,
                        "frontmatter": meta,
                    },
                )
            )
        return parsed

    def ingest_directory(
        self,
        directory: Path,
        *,
        tenant_id: str = "global",
    ) -> list[ParsedChunk]:
        """Parse all Markdown/PDF/text guides in a directory."""
        if not directory.exists():
            return []
        chunks: list[ParsedChunk] = []
        for path in sorted(directory.glob("*")):
            if path.is_file() and path.suffix.lower() in {".md", ".markdown", ".txt", ".pdf"}:
                raw_md = self.extract_markdown(path)
                doc_id = path.stem
                title = path.stem.replace("-", " ").replace("_", " ").title()
                chunks.extend(
                    self.parse_markdown_document(
                        doc_id=doc_id,
                        title=title,
                        raw_markdown=raw_md,
                        source_path=str(path),
                        tenant_id=tenant_id,
                    )
                )
        return chunks
