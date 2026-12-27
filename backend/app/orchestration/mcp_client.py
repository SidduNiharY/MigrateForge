"""Async HTTP MCP client for Rust `migrate-repo-mcp` (port 8081)
with deterministic local Python fallback adapter for offline/unit-test execution.
"""

from __future__ import annotations

import ast
import hashlib
import re
import subprocess
from collections import defaultdict, deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, cast

import httpx

from app.core.config import Settings
from app.core.security import PersonaContext, sign_persona_headers
from app.core.telemetry import get_logger
from app.schemas.migration import (
    DependencyWave,
    DeprecationHit,
    FrontendTargetOptions,
    LanguageKind,
    MigrationBlueprintConfig,
    MigrationTrack,
    SharedHtmlFragment,
    TargetRepoSource,
)

VENDOR_SKIP_DIRS: frozenset[str] = frozenset(
    {
        "vendor",
        "vendors",
        "node_modules",
        "dist",
        "build",
        ".next",
        "modernized",
        ".venv",
        "__pycache__",
        ".git",
    }
)

KNOWN_VENDOR_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("jquery", re.compile(r"jquery(?:[-.0-9]+)?(?:\.min)?\.js", re.IGNORECASE)),
    ("bootstrap", re.compile(r"bootstrap(?:[-.0-9]+)?(?:\.bundle)?(?:\.min)?\.(?:js|css)", re.IGNORECASE)),
    ("chart.js", re.compile(r"chart(?:\.umd)?(?:[-.0-9]+)?(?:\.min)?\.js", re.IGNORECASE)),
    ("lodash", re.compile(r"lodash(?:[-.0-9]+)?(?:\.min)?\.js", re.IGNORECASE)),
    ("moment", re.compile(r"moment(?:[-.0-9]+)?(?:\.min)?\.js", re.IGNORECASE)),
    ("axios", re.compile(r"axios(?:[-.0-9]+)?(?:\.min)?\.js", re.IGNORECASE)),
    ("d3", re.compile(r"\bd3(?:[-.0-9]+)?(?:\.min)?\.js", re.IGNORECASE)),
    ("fontawesome", re.compile(r"font-?awesome(?:[-.0-9]+)?(?:\.min)?\.(?:js|css)", re.IGNORECASE)),
]

_HTML_FRAGMENT_RE = re.compile(
    r"<(?P<tag>header|nav|footer|aside|form)\b[^>]*>.*?</(?P=tag)>",
    re.IGNORECASE | re.DOTALL,
)
_HTML_MODAL_RE = re.compile(
    r"<div\b[^>]*(?:class|id)=[\"'][^\"']*modal[^\"']*[\"'][^>]*>.*?</div>",
    re.IGNORECASE | re.DOTALL,
)


@dataclass(slots=True)
class WavePlanBundle:
    """Complete wave plan including vendor detection and deduplicated HTML fragments."""

    waves: list[DependencyWave] = field(default_factory=list)
    detected_vendor_libs: list[str] = field(default_factory=list)
    shared_fragments: list[SharedHtmlFragment] = field(default_factory=list)


def is_vendor_or_minified(rel_path: Path) -> bool:
    """Return True if path resides inside a vendor/build directory or is a minified asset."""
    if any(part in VENDOR_SKIP_DIRS for part in rel_path.parts):
        return True
    name_lower = rel_path.name.lower()
    return name_lower.endswith(".min.js") or name_lower.endswith(".min.css")


def detect_vendor_libs(root: Path) -> list[str]:
    """Scan workspace filenames & HTML script/link tags to detect vendor libraries."""
    if not root.exists():
        return []
    found: set[str] = set()
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        rel_str = path.relative_to(root).as_posix()
        for lib, pat in KNOWN_VENDOR_PATTERNS:
            if pat.search(rel_str):
                found.add(lib)
        if path.suffix.lower() == ".html" and not is_vendor_or_minified(path.relative_to(root)):
            text = path.read_text(encoding="utf-8", errors="ignore")[:8000]
            for lib, pat in KNOWN_VENDOR_PATTERNS:
                if pat.search(text):
                    found.add(lib)
    return sorted(found)


def deduplicate_html_fragments(root: Path) -> list[SharedHtmlFragment]:
    """Hash repeated <header>, <nav>, <footer>, <aside>, <form>, and modal blocks across HTML files."""
    if not root.exists():
        return []
    buckets: dict[tuple[str, str], list[str]] = defaultdict(list)
    for path in sorted(root.rglob("*.html")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if is_vendor_or_minified(rel):
            continue
        rel_str = rel.as_posix()
        text = path.read_text(encoding="utf-8", errors="ignore")
        seen_in_file: set[tuple[str, str]] = set()
        for m in _HTML_FRAGMENT_RE.finditer(text):
            tag = m.group("tag").lower()
            normalized = re.sub(r"\s+", " ", m.group(0)).strip()
            digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:10]
            key = (tag, digest)
            if key not in seen_in_file:
                seen_in_file.add(key)
                buckets[key].append(rel_str)
        for m in _HTML_MODAL_RE.finditer(text):
            normalized = re.sub(r"\s+", " ", m.group(0)).strip()
            digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:10]
            key = ("modal", digest)
            if key not in seen_in_file:
                seen_in_file.add(key)
                buckets[key].append(rel_str)

    fragments: list[SharedHtmlFragment] = []
    for (tag, digest), files in sorted(buckets.items(), key=lambda kv: (-len(kv[1]), kv[0])):
        if len(files) >= 2:
            fragments.append(
                SharedHtmlFragment(
                    fragment_id=f"{tag}_{digest}",
                    tag=tag,
                    occurrence_count=len(files),
                    files=sorted(files),
                )
            )
    return fragments


def _extract_domain_id(rel_path: str) -> str:
    """Derive a clean feature-domain id from a file's directory prefix."""
    parts = [p for p in Path(rel_path).parts if p not in (".", "")]
    if len(parts) <= 1:
        return "root"
    first = parts[0].lower()
    if first in {"pages", "views", "src", "js", "scripts", "styles", "css", "app"} and len(parts) >= 3:
        return parts[1].lower()
    return first


def _chunk_list(items: list[str], size: int) -> list[list[str]]:
    step = max(1, size)
    return [items[i : i + step] for i in range(0, len(items), step)]


def _parse_unified_diff_files(git_diff: str) -> list[tuple[str, str, list[tuple[str, str]]]]:
    """Parse unified diff into (old_path, new_path, [(op, line), ...]) per file."""
    entries: list[tuple[str, str, list[tuple[str, str]]]] = []
    old_path = ""
    new_path = ""
    ops: list[tuple[str, str]] = []
    in_hunk = False

    def flush() -> None:
        nonlocal old_path, new_path, ops, in_hunk
        if new_path or old_path:
            entries.append((old_path, new_path, list(ops)))
        old_path = ""
        new_path = ""
        ops = []
        in_hunk = False

    for line in git_diff.splitlines():
        if line.startswith("diff --git "):
            flush()
            continue
        if line.startswith("--- "):
            raw = line[4:].strip()
            old_path = "" if raw == "/dev/null" else raw.removeprefix("a/")
            continue
        if line.startswith("+++ "):
            raw = line[4:].strip()
            new_path = "" if raw == "/dev/null" else raw.removeprefix("b/")
            continue
        if line.startswith("@@"):
            in_hunk = True
            continue
        if in_hunk and line:
            prefix = line[0]
            if prefix in {"+", "-", " "}:
                ops.append((prefix, line[1:]))
    flush()
    return entries

# Anti-cheat suppression & raw-DOM-leak detectors (mirrors Rust verify_wave_diff)
ANTI_CHEAT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("py_type_ignore", re.compile(r"#\s*type:\s*ignore\b")),
    ("py_noqa", re.compile(r"#\s*noqa\b")),
    ("ts_ignore", re.compile(r"@ts-ignore\b")),
    ("ts_expect_error", re.compile(r"@ts-expect-error\b")),
    ("eslint_disable", re.compile(r"eslint-disable\b")),
]

RAW_DOM_LEAK_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("raw_dom_get_element_by_id", re.compile(r"\bdocument\.getElementById\s*\(")),
    ("raw_dom_query_selector", re.compile(r"\bdocument\.querySelector(?:All)?\s*\(")),
    ("raw_dom_inner_html", re.compile(r"\.innerHTML\s*=")),
    ("inline_html_handler", re.compile(r"\bon(?:click|change|submit)\s*=")),
    ("legacy_jquery", re.compile(r"\$\.(?:ajax|get|post)\s*\(")),
]

PYTHON_DEPRECATION_RULES: dict[str, list[tuple[str, re.Pattern[str], str]]] = {
    "pydantic-v1-to-v2": [
        ("pydantic-v1-class-config", re.compile(r"^\s*class\s+Config\s*:", re.MULTILINE), "Use model_config = ConfigDict(...)"),
        ("pydantic-v1-validator", re.compile(r"@validator\s*\("), "Replace with @field_validator(...)"),
        ("pydantic-v1-root-validator", re.compile(r"@root_validator\b"), "Replace with @model_validator(mode='after'|'before')"),
        ("pydantic-v1-dict", re.compile(r"\.dict\s*\("), "Replace .dict() with .model_dump()"),
        ("pydantic-v1-parse-obj", re.compile(r"\.parse_obj\s*\("), "Replace .parse_obj() with .model_validate()"),
    ],
    "sqlalchemy-14-to-20": [
        ("sa14-declarative-base", re.compile(r"\bdeclarative_base\s*\("), "Inherit from sqlalchemy.orm.DeclarativeBase"),
        ("sa14-session-query", re.compile(r"\.query\s*\("), "Use session.execute(select(...))"),
    ],
    "fastapi-lifespan": [
        ("fastapi-on-event", re.compile(r"@app\.on_event\s*\("), "Replace with asynccontextmanager lifespan"),
    ],
    "datetime-utc": [
        ("datetime-utcnow", re.compile(r"\bdatetime\.utcnow\s*\("), "Use datetime.now(UTC)"),
        ("datetime-utcfromtimestamp", re.compile(r"\bdatetime\.utcfromtimestamp\s*\("), "Use datetime.fromtimestamp(ts, tz=UTC)"),
    ],
    "typing-py312": [
        ("typing-legacy-generics", re.compile(r"\bfrom\s+typing\s+import\b.*(?:Optional|List|Dict|Union)"), "Use PEP 604 (X | None) and PEP 585 (list[T], dict[K, V])"),
        ("pkg-resources", re.compile(r"\bimport\s+pkg_resources\b|\bfrom\s+pkg_resources\b"), "Use importlib.metadata"),
    ],
}

WEB_LEGACY_RULES: list[tuple[str, re.Pattern[str], str]] = [
    ("web-dom-get-element", re.compile(r"\bdocument\.getElementById\s*\("), "Replace imperative DOM query with React state/ref"),
    ("web-dom-query-selector", re.compile(r"\bdocument\.querySelector(?:All)?\s*\("), "Replace DOM selector with declarative JSX"),
    ("web-inner-html", re.compile(r"\.innerHTML\s*="), "Replace innerHTML mutation with declarative JSX rendering"),
    ("web-inline-handler", re.compile(r"\bon(?:click|change|submit)\s*="), "Replace inline HTML handler with React onClick/onChange"),
    ("web-jquery-ajax", re.compile(r"\$\.(?:ajax|get|post)\s*\(|\$\s*\("), "Replace jQuery DOM/Ajax with fetch + Zustand/React state"),
    ("web-var-decl", re.compile(r"\bvar\s+[a-zA-Z_$]"), "Replace var with const/let or typed React state"),
]

DEMO_SCENARIO_SUBDIRS: dict[str, str] = {
    "scenario/01-pydantic-v1-to-v2": "target_repo_python",
    "scenario/02-sqlalchemy-14-to-20": "target_repo_python",
    "scenario/03-fastapi-lifespan": "target_repo_python",
    "scenario/04-datetime-utc": "target_repo_python",
    "scenario/05-typing-py312": "target_repo_python",
    "scenario/06-multihop-cascade": "target_repo_python",
    "scenario/07-security-rls-pii-cloud-guard": "target_repo_python",
    "scenario/08-html-css-js-to-react-vite": "target_repo_web/scenario_08_storefront",
    "scenario/09-html-css-js-to-nextjs-app": "target_repo_web/scenario_09_catalog",
    "scenario/10-jquery-dom-to-react-zustand": "target_repo_web/scenario_10_dashboard",
}


def _tarjan_scc(nodes: list[str], adj: dict[str, list[str]]) -> list[list[str]]:
    """Tarjan's Strongly Connected Components algorithm."""
    index = 0
    indices: dict[str, int] = {}
    lowlink: dict[str, int] = {}
    stack: list[str] = []
    on_stack: set[str] = set()
    sccs: list[list[str]] = []

    def strongconnect(v: str) -> None:
        nonlocal index
        indices[v] = index
        lowlink[v] = index
        index += 1
        stack.append(v)
        on_stack.add(v)

        for w in adj.get(v, []):
            if w not in indices:
                strongconnect(w)
                lowlink[v] = min(lowlink[v], lowlink[w])
            elif w in on_stack:
                lowlink[v] = min(lowlink[v], indices[w])

        if lowlink[v] == indices[v]:
            comp: list[str] = []
            while True:
                w = stack.pop()
                on_stack.remove(w)
                comp.append(w)
                if w == v:
                    break
            sccs.append(sorted(comp))

    for n in sorted(nodes):
        if n not in indices:
            strongconnect(n)
    return sccs


class RustRepoMCPClient:
    """Calls Rust `migrate-repo-mcp` (8081) over Streamable HTTP with clean local fallback."""

    def __init__(
        self,
        settings: Settings,
        *,
        prefer_remote: bool = True,
        timeout_sec: float = 10.0,
    ) -> None:
        self._settings = settings
        self._url = settings.rust_mcp_url
        self._prefer_remote = prefer_remote
        self._timeout = timeout_sec
        self._logger = get_logger("migrateforge.rust_mcp_client")
        self._rpc_id = 0

    async def _call_remote_tool(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        persona: PersonaContext | None = None,
    ) -> dict[str, Any] | None:
        if not self._prefer_remote:
            return None
        self._rpc_id += 1
        headers = (
            sign_persona_headers(
                tenant_id=persona.tenant_id,
                clearance=persona.clearance,
                user_id=persona.user_id,
                secret=self._settings.persona_signing_secret.get_secret_value(),
            )
            if persona
            else {}
        )
        payload = {
            "jsonrpc": "2.0",
            "id": self._rpc_id,
            "method": "tools/call",
            "params": {"name": tool_name, "arguments": arguments},
        }
        try:
            async with httpx.AsyncClient(timeout=self._timeout) as client:
                resp = await client.post(self._url, json=payload, headers=headers)
                if resp.status_code != 200:
                    return None
                data = resp.json()
                if "error" in data:
                    return None
                result = data.get("result") or {}
                if isinstance(result.get("structuredContent"), dict):
                    return result["structuredContent"]
                content = result.get("content") or []
                if content and isinstance(content[0], dict):
                    if "data" in content[0] and isinstance(content[0]["data"], dict):
                        return content[0]["data"]
                    if "text" in content[0]:
                        import json

                        try:
                            parsed = json.loads(content[0]["text"])
                            if isinstance(parsed, dict):
                                return parsed
                        except Exception:
                            pass
                if isinstance(result, dict):
                    return result
        except Exception as exc:
            self._logger.debug("rust_mcp_fallback_local", tool=tool_name, reason=str(exc))
        return None

    async def prepare_workspace(
        self,
        *,
        source: TargetRepoSource,
        migration_id: str,
        persona: PersonaContext | None = None,
    ) -> dict[str, Any]:
        """Attach demo/local repo or clone remote Git URL locally (never auto-push)."""
        remote = await self._call_remote_tool(
            "prepare_workspace",
            {"source": source.model_dump(mode="json"), "migration_id": migration_id},
            persona=persona,
        )
        if remote and remote.get("workspace_path"):
            return remote

        # Local deterministic resolution
        demo_base = Path(self._settings.demo_env_dir)
        if source.source_type == "demo_scenario" and source.scenario_id:
            rel = DEMO_SCENARIO_SUBDIRS.get(source.scenario_id, "target_repo_python")
            resolved = (demo_base / rel).resolve()
        elif source.source_type == "local_path" and source.local_path:
            resolved = Path(source.local_path).expanduser().resolve()
        else:
            # Isolated local workspace path for git_url (never pushes remotely)
            resolved = (Path(self._settings.workspace_root) / ".migrateforge" / "workspaces" / migration_id).resolve()

        return {
            "migration_id": migration_id,
            "workspace_path": str(resolved),
            "exists": resolved.exists(),
            "branch": f"migrateforge/{migration_id}",
            "base_ref": source.base_ref,
            "remote_push_allowed": False,
        }

    async def scan_patterns(
        self,
        *,
        root_path: str,
        ruleset_id: str,
        track: MigrationTrack,
        persona: PersonaContext | None = None,
    ) -> list[DeprecationHit]:
        """Scan Python or Web files for deprecated constructs / raw DOM anti-patterns."""
        languages = (
            ["html", "css", "js", "ts", "tsx"]
            if track == "framework_modernization"
            else ["python"]
        )
        remote = await self._call_remote_tool(
            "scan_patterns",
            {
                "root_path": root_path,
                "ruleset_id": ruleset_id,
                "languages": languages,
                "path_glob": "**/*",
            },
            persona=persona,
        )
        if remote and isinstance(remote.get("hits"), list):
            return [DeprecationHit.model_validate(h) for h in remote["hits"]]

        return self._local_scan_patterns(Path(root_path), ruleset_id=ruleset_id, track=track)

    def _local_scan_patterns(
        self,
        root: Path,
        *,
        ruleset_id: str,
        track: MigrationTrack,
    ) -> list[DeprecationHit]:
        hits: list[DeprecationHit] = []
        if not root.exists():
            return self._synthetic_hits_for_missing_root(ruleset_id=ruleset_id, track=track)

        if track == "framework_modernization":
            exts = {".html": "html", ".css": "css", ".js": "js", ".ts": "ts", ".tsx": "tsx"}
            for path in sorted(root.rglob("*")):
                if not path.is_file() or path.suffix.lower() not in exts:
                    continue
                rel_path = path.relative_to(root)
                if is_vendor_or_minified(rel_path):
                    continue
                rel = rel_path.as_posix()
                lang = exts[path.suffix.lower()]
                text = path.read_text(encoding="utf-8", errors="ignore")
                lines = text.splitlines()
                for rule_id, pat, hint in WEB_LEGACY_RULES:
                    for idx, line in enumerate(lines, start=1):
                        if pat.search(line):
                            hits.append(
                                DeprecationHit(
                                    file_path=rel,
                                    language=cast(LanguageKind, lang),
                                    symbol_fqn=f"{rel}:{idx}",
                                    line_start=idx,
                                    line_end=idx,
                                    rule_id=rule_id,
                                    matched_snippet=line.strip()[:160],
                                    replacement_hint=hint,
                                )
                            )
            return hits

        # Track A / Custom Python scan
        rules = PYTHON_DEPRECATION_RULES.get(ruleset_id)
        if rules is None:
            # Combine all Python rules for multihop/security/custom
            rules = [item for group in PYTHON_DEPRECATION_RULES.values() for item in group]

        for path in sorted(root.rglob("*.py")):
            if any(part in {".venv", "__pycache__", "tests"} for part in path.parts):
                continue
            rel = path.relative_to(root).as_posix()
            text = path.read_text(encoding="utf-8", errors="ignore")
            lines = text.splitlines()
            for rule_id, pat, hint in rules:
                for idx, line in enumerate(lines, start=1):
                    if pat.search(line):
                        hits.append(
                            DeprecationHit(
                                file_path=rel,
                                language="python",
                                symbol_fqn=f"{rel.removesuffix('.py').replace('/', '.')}:L{idx}",
                                line_start=idx,
                                line_end=idx,
                                rule_id=rule_id,
                                matched_snippet=line.strip()[:160],
                                replacement_hint=hint,
                            )
                        )
        return hits

    @staticmethod
    def _synthetic_hits_for_missing_root(
        *,
        ruleset_id: str,
        track: MigrationTrack,
    ) -> list[DeprecationHit]:
        if track == "framework_modernization":
            return [
                DeprecationHit(
                    file_path="app.js",
                    language="js",
                    symbol_fqn="app.js:12",
                    line_start=12,
                    line_end=12,
                    rule_id="web-dom-get-element",
                    matched_snippet="document.getElementById('product-list').innerHTML = html;",
                    replacement_hint="Replace imperative DOM mutation with React component state",
                )
            ]
        return [
            DeprecationHit(
                file_path="shared/schemas.py",
                language="python",
                symbol_fqn="shared.schemas:OrderSchema",
                line_start=14,
                line_end=16,
                rule_id=f"{ruleset_id}-config",
                matched_snippet="class Config: orm_mode = True",
                replacement_hint="Use model_config = ConfigDict(from_attributes=True)",
            )
        ]

    async def extract_dependency_graph(
        self,
        *,
        track: MigrationTrack,
        root_path: str,
        persona: PersonaContext | None = None,
    ) -> dict[str, Any]:
        """Extract Python or Web dependency graph nodes & edges for FalkorDB."""
        remote = await self._call_remote_tool(
            "extract_dependency_graph",
            {"track": track, "root_path": root_path},
            persona=persona,
        )
        if remote and isinstance(remote.get("nodes"), list):
            return remote

        return self._local_extract_graph(track=track, root=Path(root_path))

    def _local_extract_graph(self, *, track: MigrationTrack, root: Path) -> dict[str, Any]:
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []

        if not root.exists():
            if track == "framework_modernization":
                return {
                    "nodes": [
                        {"id": "index.html", "label": "Page", "path": "index.html", "route": "/"},
                        {"id": "styles.css", "label": "Stylesheet", "path": "styles.css"},
                        {"id": "app.js", "label": "Script", "path": "app.js"},
                    ],
                    "edges": [
                        {"rel_type": "LOADS_SCRIPT", "source": "index.html", "target": "app.js"},
                        {"rel_type": "LINKS_STYLE", "source": "index.html", "target": "styles.css"},
                    ],
                }
            return {
                "nodes": [
                    {"id": "shared/schemas.py", "label": "Module", "path": "shared/schemas.py"},
                    {"id": "order_service/api.py", "label": "Module", "path": "order_service/api.py"},
                ],
                "edges": [
                    {"rel_type": "IMPORTS", "source": "order_service/api.py", "target": "shared/schemas.py"}
                ],
            }

        if track == "framework_modernization":
            script_re = re.compile(r'<script[^>]+src=["\']([^"\']+)["\']', re.IGNORECASE)
            style_re = re.compile(r'<link[^>]+href=["\']([^"\']+\.css)["\']', re.IGNORECASE)
            dom_re = re.compile(r"(?:getElementById|querySelector(?:All)?)\(\s*['\"]([^'\"]+)['\"]\s*\)")

            for path in sorted(root.rglob("*")):
                if not path.is_file():
                    continue
                rel_path = path.relative_to(root)
                if is_vendor_or_minified(rel_path):
                    continue
                rel = rel_path.as_posix()
                suf = path.suffix.lower()
                text = path.read_text(encoding="utf-8", errors="ignore")
                if suf == ".html":
                    route = "/" if path.name == "index.html" else f"/{path.stem}"
                    nodes.append({"id": rel, "label": "Page", "path": rel, "route": route})
                    for s in script_re.findall(text):
                        clean = s.lstrip("./")
                        edges.append({"rel_type": "LOADS_SCRIPT", "source": rel, "target": clean})
                    for c in style_re.findall(text):
                        clean = c.lstrip("./")
                        edges.append({"rel_type": "LINKS_STYLE", "source": rel, "target": clean})
                elif suf == ".css":
                    nodes.append({"id": rel, "label": "Stylesheet", "path": rel})
                elif suf in {".js", ".ts", ".tsx"}:
                    nodes.append({"id": rel, "label": "Script", "path": rel})
                    for selector in sorted(set(dom_re.findall(text))):
                        dom_id = f"dom:{rel}:{selector}"
                        nodes.append(
                            {
                                "id": dom_id,
                                "label": "DOMBinding",
                                "selector": selector,
                                "file_path": rel,
                            }
                        )
                        edges.append({"rel_type": "BINDS_DOM", "source": rel, "target": dom_id})
            return {"nodes": nodes, "edges": edges}

        # Python AST import extraction
        py_files: dict[str, str] = {}
        for path in sorted(root.rglob("*.py")):
            if any(part in {".venv", "__pycache__", "tests"} for part in path.parts):
                continue
            rel = path.relative_to(root).as_posix()
            mod_name = rel.removesuffix(".py").replace("/", ".").removesuffix(".__init__")
            py_files[mod_name] = rel
            nodes.append({"id": rel, "label": "Module", "path": rel, "module": mod_name})

        for _mod_name, rel in py_files.items():
            text = (root / rel).read_text(encoding="utf-8", errors="ignore")
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                imported_targets: list[str] = []
                if isinstance(node, ast.Import):
                    imported_targets = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imported_targets = [node.module]
                for imp in imported_targets:
                    for cand_mod, cand_rel in py_files.items():
                        if cand_rel != rel and (imp == cand_mod or imp.startswith(f"{cand_mod}.") or cand_mod.startswith(f"{imp}.")):
                            edges.append({"rel_type": "IMPORTS", "source": rel, "target": cand_rel})
        return {"nodes": nodes, "edges": edges}

    async def compute_migration_plan(
        self,
        *,
        track: MigrationTrack,
        blueprint: MigrationBlueprintConfig,
        root_path: str,
        max_files_per_wave: int,
        hits: list[DeprecationHit],
        graph_data: dict[str, Any],
        persona: PersonaContext | None = None,
    ) -> WavePlanBundle:
        """Compute waves plus vendor lib detection and deduplicated shared HTML fragments."""
        remote = await self._call_remote_tool(
            "compute_migration_waves",
            {
                "track": track,
                "blueprint": blueprint.model_dump(mode="json"),
                "root_path": root_path,
                "max_files_per_wave": max_files_per_wave,
            },
            persona=persona,
        )
        if remote and isinstance(remote.get("waves"), list) and remote["waves"]:
            waves = [DependencyWave.model_validate(w) for w in remote["waves"]]
            vendor_libs = [str(v) for v in remote.get("detected_vendor_libs", [])]
            fragments = [
                SharedHtmlFragment.model_validate(f)
                for f in remote.get("shared_fragments", [])
            ]
            return WavePlanBundle(
                waves=waves,
                detected_vendor_libs=vendor_libs,
                shared_fragments=fragments,
            )

        root = Path(root_path)
        if track == "framework_modernization":
            vendor_libs = detect_vendor_libs(root)
            fragments = deduplicate_html_fragments(root)
            waves = self._local_plan_track_b_waves(
                blueprint=blueprint,
                graph_data=graph_data,
                hits=hits,
                max_files_per_wave=max_files_per_wave,
                shared_fragments=fragments,
            )
            return WavePlanBundle(
                waves=waves,
                detected_vendor_libs=vendor_libs,
                shared_fragments=fragments,
            )

        waves = self._local_plan_track_a_waves(
            graph_data=graph_data,
            hits=hits,
            max_files_per_wave=max_files_per_wave,
        )
        return WavePlanBundle(waves=waves, detected_vendor_libs=[], shared_fragments=[])

    async def compute_migration_waves(
        self,
        *,
        track: MigrationTrack,
        blueprint: MigrationBlueprintConfig,
        root_path: str,
        max_files_per_wave: int,
        hits: list[DeprecationHit],
        graph_data: dict[str, Any],
        persona: PersonaContext | None = None,
    ) -> list[DependencyWave]:
        """Compute cycle-safe SCC-condensed Kahn waves (Track A) or sharded waves (Track B)."""
        bundle = await self.compute_migration_plan(
            track=track,
            blueprint=blueprint,
            root_path=root_path,
            max_files_per_wave=max_files_per_wave,
            hits=hits,
            graph_data=graph_data,
            persona=persona,
        )
        return bundle.waves

    def _local_plan_track_a_waves(
        self,
        *,
        graph_data: dict[str, Any],
        hits: list[DeprecationHit],
        max_files_per_wave: int,
    ) -> list[DependencyWave]:
        """Tarjan SCC condensation + Kahn leaf-first wave planner for Track A."""
        hits_by_file: dict[str, list[DeprecationHit]] = defaultdict(list)
        for h in hits:
            hits_by_file[h.file_path].append(h)

        all_modules = sorted(
            {
                str(n["id"])
                for n in graph_data.get("nodes", [])
                if n.get("label") == "Module"
            }
            | set(hits_by_file.keys())
        )
        if not all_modules:
            return []

        # Edge A -> B means A imports B; so B is a leaf dependency that must migrate BEFORE A
        imports_adj: dict[str, list[str]] = defaultdict(list)
        for e in graph_data.get("edges", []):
            if e.get("rel_type") == "IMPORTS":
                src, dst = str(e["source"]), str(e["target"])
                if src in all_modules and dst in all_modules and src != dst:
                    imports_adj[src].append(dst)

        sccs = _tarjan_scc(all_modules, imports_adj)
        node_to_scc: dict[str, int] = {}
        for idx, comp in enumerate(sccs):
            for m in comp:
                node_to_scc[m] = idx

        # Condensed DAG: edge dep_scc -> dependent_scc (migrate dep_scc first!)
        dag_adj: dict[int, set[int]] = defaultdict(set)
        in_degree: dict[int, int] = {i: 0 for i in range(len(sccs))}
        for src, dsts in imports_adj.items():
            s_id = node_to_scc[src]
            for dst in dsts:
                d_id = node_to_scc[dst]
                if s_id != d_id and s_id not in dag_adj[d_id]:
                    dag_adj[d_id].add(s_id)
                    in_degree[s_id] += 1

        # Layered Kahn sort (level 0 = leaf dependencies with in_degree 0)
        queue: deque[int] = deque(sorted(i for i, deg in in_degree.items() if deg == 0))
        levels: list[list[int]] = []
        visited: set[int] = set()
        while queue:
            level_size = len(queue)
            current_level: list[int] = []
            for _ in range(level_size):
                u = queue.popleft()
                visited.add(u)
                current_level.append(u)
                for v in sorted(dag_adj[u]):
                    in_degree[v] -= 1
                    if in_degree[v] == 0:
                        queue.append(v)
            levels.append(current_level)

        # Fallback if anything unvisited
        remaining = [i for i in range(len(sccs)) if i not in visited]
        if remaining:
            levels.append(remaining)

        waves: list[DependencyWave] = []
        scc_to_wave: dict[int, int] = {}
        wave_counter = 1

        for level_sccs in levels:
            # Partition files in this level into chunks respecting max_files_per_wave
            batch_files: list[str] = []
            batch_sccs: list[int] = []
            for s_idx in level_sccs:
                comp = sccs[s_idx]
                if batch_files and len(batch_files) + len(comp) > max_files_per_wave:
                    deps = sorted(
                        {
                            scc_to_wave[d]
                            for bs in batch_sccs
                            for m in sccs[bs]
                            for dep_file in imports_adj.get(m, [])
                            for d in [node_to_scc[dep_file]]
                            if d in scc_to_wave and scc_to_wave[d] != wave_counter
                        }
                    )
                    waves.append(
                        DependencyWave(
                            wave_index=wave_counter,
                            wave_kind="in_place",
                            title=f"Wave {wave_counter}: In-Place Upgrade ({', '.join(batch_files[:2])})",
                            status="pending",
                            files=list(batch_files),
                            depends_on_waves=deps,
                            scc_groups=[sccs[bs] for bs in batch_sccs if len(sccs[bs]) > 1],
                            deprecation_hits=[h for f in batch_files for h in hits_by_file.get(f, [])],
                        )
                    )
                    for bs in batch_sccs:
                        scc_to_wave[bs] = wave_counter
                    wave_counter += 1
                    batch_files = []
                    batch_sccs = []
                batch_files.extend(comp)
                batch_sccs.append(s_idx)

            if batch_files:
                deps = sorted(
                    {
                        scc_to_wave[d]
                        for bs in batch_sccs
                        for m in sccs[bs]
                        for dep_file in imports_adj.get(m, [])
                        for d in [node_to_scc[dep_file]]
                        if d in scc_to_wave and scc_to_wave[d] != wave_counter
                    }
                )
                waves.append(
                    DependencyWave(
                        wave_index=wave_counter,
                        wave_kind="in_place",
                        title=f"Wave {wave_counter}: In-Place Upgrade ({', '.join(batch_files[:2])})",
                        status="pending",
                        files=list(batch_files),
                        depends_on_waves=deps,
                        scc_groups=[sccs[bs] for bs in batch_sccs if len(sccs[bs]) > 1],
                        deprecation_hits=[h for f in batch_files for h in hits_by_file.get(f, [])],
                    )
                )
                for bs in batch_sccs:
                    scc_to_wave[bs] = wave_counter
                wave_counter += 1

        if waves:
            waves[0].is_milestone = True
            waves[-1].is_milestone = True
        return waves

    def _local_plan_track_b_waves(
        self,
        *,
        blueprint: MigrationBlueprintConfig,
        graph_data: dict[str, Any],
        hits: list[DeprecationHit],
        max_files_per_wave: int = 5,
        shared_fragments: list[SharedHtmlFragment] | None = None,
    ) -> list[DependencyWave]:
        """Feature-domain sharded Track B planner honoring max_files_per_wave (4 stages + optional Cutover)."""
        opts = blueprint.frontend_options or FrontendTargetOptions()
        out = opts.output_dir.rstrip("/")
        ext = "tsx" if opts.language == "ts" else "jsx"
        code_ext = "ts" if opts.language == "ts" else "js"
        fragments = shared_fragments or []

        pages = sorted(
            {
                str(n["path"])
                for n in graph_data.get("nodes", [])
                if n.get("label") == "Page"
            }
        ) or ["index.html"]
        styles = sorted(
            {
                str(n["path"])
                for n in graph_data.get("nodes", [])
                if n.get("label") == "Stylesheet"
            }
        ) or ["styles.css"]
        scripts = sorted(
            {
                str(n["path"])
                for n in graph_data.get("nodes", [])
                if n.get("label") == "Script"
            }
        ) or ["app.js"]

        config_file = (
            f"{out}/next.config.{code_ext}"
            if opts.framework.startswith("nextjs")
            else f"{out}/vite.config.{code_ext}"
        )
        state_file = (
            f"{out}/src/store/useAppStore.{code_ext}"
            if opts.state_lib == "zustand"
            else f"{out}/src/context/AppContext.{ext}"
        )

        # Compact single-domain mode (<= max_files_per_wave pages and scripts) keeps classic 4-wave layout
        page_domains: dict[str, list[str]] = defaultdict(list)
        for p in pages:
            page_domains[_extract_domain_id(p)].append(p)
        script_domains: dict[str, list[str]] = defaultdict(list)
        for s in scripts:
            script_domains[_extract_domain_id(s)].append(s)

        large_repo_mode = (
            len(pages) > max_files_per_wave
            or len(scripts) > max_files_per_wave
            or len(page_domains) > 1
            or len(fragments) > max_files_per_wave
        )

        if not large_repo_mode:
            route_files = (
                [f"{out}/src/app/layout.{ext}", f"{out}/src/app/page.{ext}"]
                if opts.framework == "nextjs_app"
                else [f"{out}/src/pages/{Path(p).stem.title()}Page.{ext}" for p in pages[:max_files_per_wave]]
            )
            routes = ["/" if Path(p).name == "index.html" else f"/{Path(p).stem}" for p in pages]
            waves = [
                DependencyWave(
                    wave_index=1,
                    wave_kind="scaffold",
                    title=f"Wave 1: Scaffold & Design Tokens ({opts.framework} + {opts.styling})",
                    status="pending",
                    files=[f"{out}/package.json", config_file, f"{out}/src/styles/tokens.css"][:max_files_per_wave],
                    depends_on_waves=[],
                    scc_groups=[],
                    deprecation_hits=[h for h in hits if h.file_path in styles],
                    domain_id="core",
                    parallel_group=None,
                    is_milestone=True,
                    scoped_routes=["/"],
                ),
                DependencyWave(
                    wave_index=2,
                    wave_kind="logic_state",
                    title=f"Wave 2: Shared Logic & State ({opts.state_lib})",
                    status="pending",
                    files=[state_file, f"{out}/src/lib/api.{code_ext}"][:max_files_per_wave],
                    depends_on_waves=[1],
                    scc_groups=[],
                    deprecation_hits=[h for h in hits if h.file_path in scripts],
                    domain_id="root",
                    parallel_group=1,
                    is_milestone=False,
                    scoped_routes=routes[:2],
                ),
                DependencyWave(
                    wave_index=3,
                    wave_kind="components",
                    title="Wave 3: Reusable UI Components",
                    status="pending",
                    files=[
                        f"{out}/src/components/Navbar.{ext}",
                        f"{out}/src/components/ItemCard.{ext}",
                        f"{out}/src/components/Footer.{ext}",
                    ][:max_files_per_wave],
                    depends_on_waves=[1, 2],
                    scc_groups=[],
                    deprecation_hits=[],
                    domain_id="shared",
                    parallel_group=2,
                    is_milestone=False,
                    scoped_routes=routes[:2],
                ),
                DependencyWave(
                    wave_index=4,
                    wave_kind="pages_routes",
                    title="Wave 4: Pages & Routing",
                    status="pending",
                    files=route_files[:max_files_per_wave],
                    depends_on_waves=[2, 3],
                    scc_groups=[],
                    deprecation_hits=[h for h in hits if h.file_path in pages],
                    domain_id="root",
                    parallel_group=3,
                    is_milestone=True,
                    scoped_routes=routes,
                ),
            ]
            if opts.include_cutover_wave:
                waves.append(
                    DependencyWave(
                        wave_index=5,
                        wave_kind="cutover",
                        title=f"Wave 5: Final Cutover ({out}/ -> active root)",
                        status="pending",
                        files=[f"{out}/package.json", "CUTOVER_MANIFEST.json"][:max_files_per_wave],
                        depends_on_waves=[1, 2, 3, 4],
                        scc_groups=[],
                        deprecation_hits=[],
                        domain_id="cutover",
                        parallel_group=None,
                        is_milestone=True,
                        scoped_routes=routes,
                    )
                )
            return waves

        # Large-Repo Feature-Domain Sub-Wave Sharding (500-1,000+ file scale)
        waves = []
        hits_by_file: dict[str, list[DeprecationHit]] = defaultdict(list)
        for h in hits:
            hits_by_file[h.file_path].append(h)

        # Wave 1: Scaffold & Tokens (Milestone)
        waves.append(
            DependencyWave(
                wave_index=1,
                wave_kind="scaffold",
                title=f"Wave 1: Scaffold, Tokens & Proxy ({opts.framework} + {opts.styling})",
                status="pending",
                files=[f"{out}/package.json", config_file, f"{out}/src/styles/tokens.css"][:max_files_per_wave],
                depends_on_waves=[],
                scc_groups=[],
                deprecation_hits=[h for s in styles[:max_files_per_wave] for h in hits_by_file.get(s, [])],
                domain_id="core",
                parallel_group=None,
                is_milestone=True,
                scoped_routes=["/"],
            )
        )
        wave_idx = 2

        # Stage 2: Logic & State sharded per domain (parallel_group=1)
        logic_wave_by_domain: dict[str, list[int]] = defaultdict(list)
        all_logic_waves: list[int] = []
        for domain in sorted(script_domains.keys()):
            domain_scripts = script_domains[domain]
            target_logic_files = [
                f"{out}/src/domains/{domain}/lib/{Path(s).stem}.{code_ext}" for s in domain_scripts
            ]
            chunks = _chunk_list(target_logic_files, max_files_per_wave)
            raw_chunks = _chunk_list(domain_scripts, max_files_per_wave)
            for c_i, (chunk_files, raw_files) in enumerate(zip(chunks, raw_chunks, strict=False)):
                waves.append(
                    DependencyWave(
                        wave_index=wave_idx,
                        wave_kind="logic_state",
                        title=f"Wave {wave_idx}: Logic & State [{domain} #{c_i + 1}]",
                        status="pending",
                        files=chunk_files,
                        depends_on_waves=[1],
                        scc_groups=[],
                        deprecation_hits=[h for rf in raw_files for h in hits_by_file.get(rf, [])],
                        domain_id=domain,
                        parallel_group=1,
                        is_milestone=False,
                        scoped_routes=[f"/{domain}"],
                    )
                )
                logic_wave_by_domain[domain].append(wave_idx)
                all_logic_waves.append(wave_idx)
                wave_idx += 1
        if all_logic_waves:
            waves[-1].is_milestone = True

        # Stage 3: Deduplicated Shared Components + Domain Components (parallel_group=2)
        component_files = [
            f"{out}/src/components/shared/{frag.tag.title()}_{frag.fragment_id[:8]}.{ext}"
            for frag in fragments
        ]
        if not component_files:
            component_files = [
                f"{out}/src/components/Navbar.{ext}",
                f"{out}/src/components/Footer.{ext}",
            ]
        comp_wave_ids: list[int] = []
        for c_i, chunk_files in enumerate(_chunk_list(component_files, max_files_per_wave)):
            waves.append(
                DependencyWave(
                    wave_index=wave_idx,
                    wave_kind="components",
                    title=f"Wave {wave_idx}: Deduplicated Shared Components [#{c_i + 1}]",
                    status="pending",
                    files=chunk_files,
                    depends_on_waves=[1, *all_logic_waves[:3]],
                    scc_groups=[],
                    deprecation_hits=[],
                    domain_id="shared",
                    parallel_group=2,
                    is_milestone=False,
                    scoped_routes=["/"],
                )
            )
            comp_wave_ids.append(wave_idx)
            wave_idx += 1
        if comp_wave_ids:
            waves[-1].is_milestone = True

        # Stage 4: Pages & Routes sharded per feature domain (parallel_group=3)
        all_route_waves: list[int] = []
        all_routes: list[str] = []
        for domain in sorted(page_domains.keys()):
            domain_pages = page_domains[domain]
            target_route_files = [
                (
                    f"{out}/src/app/{domain}/{Path(p).stem}/page.{ext}"
                    if opts.framework == "nextjs_app"
                    else f"{out}/src/pages/{domain}/{Path(p).stem.title()}Page.{ext}"
                )
                for p in domain_pages
            ]
            chunks = _chunk_list(target_route_files, max_files_per_wave)
            raw_chunks = _chunk_list(domain_pages, max_files_per_wave)
            deps = sorted(set([*logic_wave_by_domain.get(domain, [1]), *comp_wave_ids[:2]]))
            for c_i, (chunk_files, raw_files) in enumerate(zip(chunks, raw_chunks, strict=False)):
                sub_routes = [
                    "/" if Path(rf).name == "index.html" and domain == "root" else f"/{rf.removesuffix('.html')}"
                    for rf in raw_files
                ]
                all_routes.extend(sub_routes)
                is_domain_final = c_i == len(chunks) - 1
                waves.append(
                    DependencyWave(
                        wave_index=wave_idx,
                        wave_kind="pages_routes",
                        title=f"Wave {wave_idx}: Pages & Routes [{domain} #{c_i + 1}]",
                        status="pending",
                        files=chunk_files,
                        depends_on_waves=deps,
                        scc_groups=[],
                        deprecation_hits=[h for rf in raw_files for h in hits_by_file.get(rf, [])],
                        domain_id=domain,
                        parallel_group=3,
                        is_milestone=is_domain_final,
                        scoped_routes=sub_routes,
                    )
                )
                all_route_waves.append(wave_idx)
                wave_idx += 1

        if opts.include_cutover_wave:
            waves.append(
                DependencyWave(
                    wave_index=wave_idx,
                    wave_kind="cutover",
                    title=f"Wave {wave_idx}: Final Cutover ({out}/ -> active root)",
                    status="pending",
                    files=[f"{out}/package.json", "CUTOVER_MANIFEST.json"][:max_files_per_wave],
                    depends_on_waves=all_route_waves[-4:] if all_route_waves else [1],
                    scc_groups=[],
                    deprecation_hits=[],
                    domain_id="cutover",
                    parallel_group=None,
                    is_milestone=True,
                    scoped_routes=all_routes[:20],
                )
            )
        return waves

    async def apply_wave_diff(
        self,
        *,
        workspace_path: str,
        git_diff: str,
        revert: bool = False,
        persona: PersonaContext | None = None,
    ) -> dict[str, Any]:
        """Apply (or revert) a unified git diff to disk via Rust MCP or safe local applier."""
        remote = await self._call_remote_tool(
            "apply_wave_diff",
            {"workspace_path": workspace_path, "git_diff": git_diff, "revert": revert},
            persona=persona,
        )
        if remote and "applied" in remote:
            return remote

        return self.local_apply_wave_diff(
            workspace_path=Path(workspace_path),
            git_diff=git_diff,
            revert=revert,
            protected_demo_dir=Path(self._settings.demo_env_dir).resolve(),
        )

    @staticmethod
    def local_apply_wave_diff(
        *,
        workspace_path: Path,
        git_diff: str,
        revert: bool = False,
        protected_demo_dir: Path | None = None,
    ) -> dict[str, Any]:
        """Apply or revert a unified diff on disk while protecting immutable demo_env/."""
        ws = workspace_path.resolve()
        if not ws.exists() or not ws.is_dir():
            return {"applied": False, "reason": "workspace_not_found", "files_changed": []}

        # Protect immutable bundled demo_env/ from direct mutation
        if protected_demo_dir is not None:
            try:
                ws.relative_to(protected_demo_dir)
                return {
                    "applied": False,
                    "skipped_immutable_demo": True,
                    "files_changed": [],
                }
            except ValueError:
                pass

        parsed = _parse_unified_diff_files(git_diff)
        changed: list[str] = []

        for old_rel, new_rel, ops in parsed:
            rel_target = new_rel or old_rel
            if not rel_target:
                continue
            target = (ws / rel_target).resolve()
            try:
                target.relative_to(ws)
            except ValueError:
                continue

            added_lines = [text for op, text in ops if op == "+"]
            removed_lines = [text for op, text in ops if op == "-"]

            if not revert:
                if not old_rel and new_rel:
                    # New file creation
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("\n".join(added_lines) + "\n", encoding="utf-8")
                    changed.append(rel_target)
                elif target.exists():
                    existing = target.read_text(encoding="utf-8", errors="ignore")
                    old_block = "\n".join(removed_lines)
                    new_block = "\n".join(added_lines)
                    if old_block and old_block in existing:
                        updated = existing.replace(old_block, new_block, 1)
                    elif added_lines:
                        updated = existing.rstrip("\n") + "\n" + new_block + "\n"
                    else:
                        updated = existing
                    target.write_text(updated, encoding="utf-8")
                    changed.append(rel_target)
                else:
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_text("\n".join(added_lines) + "\n", encoding="utf-8")
                    changed.append(rel_target)
            else:
                if not old_rel and new_rel:
                    if target.exists():
                        target.unlink()
                        changed.append(rel_target)
                elif target.exists():
                    existing = target.read_text(encoding="utf-8", errors="ignore")
                    old_block = "\n".join(removed_lines)
                    new_block = "\n".join(added_lines)
                    if new_block and new_block in existing:
                        restored = existing.replace(new_block, old_block, 1)
                        target.write_text(restored, encoding="utf-8")
                        changed.append(rel_target)

        return {"applied": True, "reverted": revert, "files_changed": changed}

    async def commit_wave(
        self,
        *,
        workspace_path: str,
        wave_index: int,
        message: str,
        files: list[str],
        persona: PersonaContext | None = None,
    ) -> dict[str, Any]:
        """Commit an approved wave locally via Rust MCP or local git fallback (NEVER pushes)."""
        remote = await self._call_remote_tool(
            "commit_wave",
            {
                "workspace_path": workspace_path,
                "wave_index": wave_index,
                "message": message,
                "files": files,
            },
            persona=persona,
        )
        if remote and remote.get("commit_sha"):
            return remote

        return self.local_commit_wave(
            workspace_path=Path(workspace_path),
            wave_index=wave_index,
            message=message,
            files=files,
            protected_demo_dir=Path(self._settings.demo_env_dir).resolve(),
        )

    @staticmethod
    def local_commit_wave(
        *,
        workspace_path: Path,
        wave_index: int,
        message: str,
        files: list[str],
        protected_demo_dir: Path | None = None,
    ) -> dict[str, Any]:
        """Create a local git commit if workspace is a mutable git repo; never pushes remotely."""
        ws = workspace_path.resolve()
        synthetic_sha = hashlib.sha1(f"{ws}:wave:{wave_index}:{message}".encode()).hexdigest()[:12]
        if protected_demo_dir is not None:
            try:
                ws.relative_to(protected_demo_dir)
                return {"committed": False, "commit_sha": synthetic_sha, "skipped_immutable_demo": True}
            except ValueError:
                pass

        if not (ws / ".git").exists():
            return {"committed": False, "commit_sha": synthetic_sha, "reason": "not_a_git_repo"}

        try:
            existing_files = [f for f in files if (ws / f).exists()]
            if existing_files:
                subprocess.run(["git", "add", "--", *existing_files], cwd=ws, check=True, capture_output=True)
            else:
                subprocess.run(["git", "add", "-A"], cwd=ws, check=True, capture_output=True)

            status_res = subprocess.run(
                ["git", "status", "--porcelain"], cwd=ws, check=True, capture_output=True, text=True
            )
            if not status_res.stdout.strip():
                rev = subprocess.run(
                    ["git", "rev-parse", "--short=12", "HEAD"],
                    cwd=ws,
                    capture_output=True,
                    text=True,
                )
                return {
                    "committed": False,
                    "commit_sha": rev.stdout.strip() or synthetic_sha,
                    "reason": "nothing_to_commit",
                }

            subprocess.run(
                [
                    "git",
                    "-c",
                    "user.name=MigrateForge",
                    "-c",
                    "user.email=migrateforge@local",
                    "commit",
                    "-m",
                    message,
                ],
                cwd=ws,
                check=True,
                capture_output=True,
            )
            rev = subprocess.run(
                ["git", "rev-parse", "--short=12", "HEAD"],
                cwd=ws,
                check=True,
                capture_output=True,
                text=True,
            )
            return {"committed": True, "commit_sha": rev.stdout.strip() or synthetic_sha}
        except Exception as exc:
            return {"committed": False, "commit_sha": synthetic_sha, "reason": str(exc)}

    async def verify_wave_diff(
        self,
        *,
        wave_files: list[str],
        target_dir: str | None,
        git_diff: str,
        ruleset_id: str,
        track: MigrationTrack,
        persona: PersonaContext | None = None,
    ) -> dict[str, Any]:
        """Anti-cheat diff verification (blocks suppressions, test deletions, scope escapes, raw DOM leaks)."""
        remote = await self._call_remote_tool(
            "verify_wave_diff",
            {
                "wave_files": wave_files,
                "target_dir": target_dir,
                "git_diff": git_diff,
                "ruleset_id": ruleset_id,
                "track": track,
            },
            persona=persona,
        )
        if remote and "passed" in remote:
            return remote

        return self.local_verify_wave_diff(
            wave_files=wave_files,
            target_dir=target_dir,
            git_diff=git_diff,
            track=track,
        )

    @staticmethod
    def local_verify_wave_diff(
        *,
        wave_files: list[str],
        target_dir: str | None,
        git_diff: str,
        track: MigrationTrack,
    ) -> dict[str, Any]:
        """Deterministic anti-cheat diff policy validator."""
        violations: list[str] = []
        suppression_hits: list[str] = []
        raw_dom_hits: list[str] = []
        deleted_tests: list[str] = []
        out_of_scope_files: list[str] = []

        allowed_set = set(wave_files)
        current_file: str | None = None

        for line in git_diff.splitlines():
            if line.startswith("+++ b/"):
                current_file = line[6:].strip()
                in_target_dir = bool(target_dir and current_file.startswith(f"{target_dir.rstrip('/')}/"))
                if current_file != "/dev/null" and current_file not in allowed_set and not in_target_dir:
                    out_of_scope_files.append(current_file)
                continue
            if line.startswith("--- a/"):
                old_file = line[6:].strip()
                if "test" in old_file.lower():
                    current_file = old_file
                continue
            if line == "+++ /dev/null" and current_file and "test" in current_file.lower():
                deleted_tests.append(current_file)
                continue

            if line.startswith("+") and not line.startswith("+++"):
                added_code = line[1:]
                for rule_name, pat in ANTI_CHEAT_PATTERNS:
                    if pat.search(added_code):
                        suppression_hits.append(f"{rule_name}: {added_code.strip()}")
                if track == "framework_modernization":
                    for dom_name, pat in RAW_DOM_LEAK_PATTERNS:
                        if pat.search(added_code):
                            raw_dom_hits.append(f"{dom_name}: {added_code.strip()}")

        if out_of_scope_files:
            violations.append(f"Out-of-scope file edits blocked: {sorted(set(out_of_scope_files))}")
        if deleted_tests:
            violations.append(f"Test deletion blocked: {sorted(set(deleted_tests))}")
        if suppression_hits:
            violations.append(f"Analyzer suppressions blocked: {suppression_hits}")
        if raw_dom_hits:
            violations.append(f"Raw DOM/jQuery leaks in migrated React/Next.js code blocked: {raw_dom_hits}")

        return {
            "passed": len(violations) == 0,
            "no_new_suppressions": len(suppression_hits) == 0,
            "remaining_ast_violations": len(raw_dom_hits),
            "violations": violations,
            "out_of_scope_files": sorted(set(out_of_scope_files)),
            "deleted_tests": sorted(set(deleted_tests)),
        }
