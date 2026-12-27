"""Bi-Temporal FalkorDB openCypher client (with in-memory graph mirror fallback)
for Python & Web dependency nodes, edges, and wave migration state.
"""

from __future__ import annotations

import importlib
from contextlib import suppress
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from app.core.config import Settings
from app.core.telemetry import get_logger


@dataclass(slots=True)
class GraphNode:
    """Bi-temporal node in the dependency & migration graph."""

    run_id: str
    label: str  # Module, Symbol, DeprecatedAPI, Page, Stylesheet, Script, DOMBinding, Component, Route, MigrationWave, Commit
    node_id: str
    properties: dict[str, Any] = field(default_factory=dict)
    valid_from: datetime = field(default_factory=lambda: datetime.now(UTC))
    valid_to: datetime | None = None
    ingested_at: datetime = field(default_factory=lambda: datetime.now(UTC))


@dataclass(slots=True)
class GraphEdge:
    """Bi-temporal directed relationship between two nodes."""

    run_id: str
    rel_type: str  # IMPORTS, CALLS, USES_DEPRECATED, LOADS_SCRIPT, LINKS_STYLE, BINDS_DOM, CONTAINS_FRAGMENT, RENDERS, INCLUDES, MIGRATED
    source_id: str
    target_id: str
    properties: dict[str, Any] = field(default_factory=dict)
    valid_from: datetime = field(default_factory=lambda: datetime.now(UTC))
    valid_to: datetime | None = None
    ingested_at: datetime = field(default_factory=lambda: datetime.now(UTC))


class FalkorGraphClient:
    """Bi-temporal FalkorDB openCypher client with deterministic in-memory fallback."""

    def __init__(self, settings: Settings, *, try_connect: bool = False) -> None:
        self._settings = settings
        self._logger = get_logger("migrateforge.falkordb")
        self._graph: Any | None = None
        self._nodes: dict[tuple[str, str], GraphNode] = {}
        self._edges: list[GraphEdge] = []

        if try_connect:
            self._try_connect_falkordb()

    def _try_connect_falkordb(self) -> None:
        try:
            fk_mod = importlib.import_module("falkordb")
            db = fk_mod.FalkorDB(host=self._settings.falkordb_host, port=self._settings.falkordb_port)
            self._graph = db.select_graph(self._settings.falkordb_graph_name)
            self._graph.query("RETURN 1")
        except Exception as exc:
            self._logger.info("falkordb_using_in_memory_mirror", reason=str(exc))
            self._graph = None

    @property
    def is_live(self) -> bool:
        return self._graph is not None

    def upsert_node(
        self,
        *,
        run_id: str,
        label: str,
        node_id: str,
        properties: dict[str, Any] | None = None,
        valid_from: datetime | None = None,
    ) -> GraphNode:
        """Create or update a bi-temporal node."""
        now = valid_from or datetime.now(UTC)
        props = dict(properties or {})
        props.setdefault("migration_status", "pending")
        node = GraphNode(
            run_id=run_id,
            label=label,
            node_id=node_id,
            properties=props,
            valid_from=now,
            ingested_at=datetime.now(UTC),
        )
        self._nodes[(run_id, node_id)] = node

        if self._graph is not None:
            with suppress(Exception):
                self._graph.query(
                    f"MERGE (n:{label} {{run_id: $run_id, node_id: $node_id}}) "
                    "SET n.valid_from = $valid_from, n.migration_status = $status",
                    {
                        "run_id": run_id,
                        "node_id": node_id,
                        "valid_from": now.isoformat(),
                        "status": str(props.get("migration_status", "pending")),
                    },
                )
        return node

    def add_edge(
        self,
        *,
        run_id: str,
        rel_type: str,
        source_id: str,
        target_id: str,
        properties: dict[str, Any] | None = None,
        valid_from: datetime | None = None,
    ) -> GraphEdge:
        """Add a bi-temporal edge between two nodes."""
        now = valid_from or datetime.now(UTC)
        edge = GraphEdge(
            run_id=run_id,
            rel_type=rel_type,
            source_id=source_id,
            target_id=target_id,
            properties=dict(properties or {}),
            valid_from=now,
            ingested_at=datetime.now(UTC),
        )
        self._edges.append(edge)

        if self._graph is not None:
            with suppress(Exception):
                self._graph.query(
                    f"MATCH (a {{run_id: $run_id, node_id: $src}}), "
                    f"(b {{run_id: $run_id, node_id: $dst}}) "
                    f"MERGE (a)-[r:{rel_type}]->(b) "
                    "SET r.valid_from = $valid_from",
                    {
                        "run_id": run_id,
                        "src": source_id,
                        "dst": target_id,
                        "valid_from": now.isoformat(),
                    },
                )
        return edge

    def hydrate_from_extraction(
        self,
        *,
        run_id: str,
        nodes: list[dict[str, Any]],
        edges: list[dict[str, Any]],
    ) -> dict[str, int]:
        """Hydrate Python or Web nodes & edges emitted by Rust extract_dependency_graph."""
        for n in nodes:
            node_id = str(n.get("id") or n.get("node_id") or n.get("path"))
            label = str(n.get("label") or n.get("kind") or "Module")
            props = {k: v for k, v in n.items() if k not in ("id", "node_id", "label")}
            self.upsert_node(run_id=run_id, label=label, node_id=node_id, properties=props)

        for e in edges:
            self.add_edge(
                run_id=run_id,
                rel_type=str(e.get("rel_type") or e.get("relation") or e.get("type") or "IMPORTS"),
                source_id=str(e.get("source") or e.get("source_id")),
                target_id=str(e.get("target") or e.get("target_id")),
                properties={
                    k: v
                    for k, v in e.items()
                    if k not in ("rel_type", "relation", "type", "source", "source_id", "target", "target_id")
                },
            )
        return {"nodes_upserted": len(nodes), "edges_added": len(edges)}

    def mark_wave_migrated(
        self,
        *,
        run_id: str,
        wave_index: int,
        wave_kind: str,
        files: list[str],
        commit_sha: str,
        at_time: datetime | None = None,
    ) -> dict[str, Any]:
        """Bi-temporally close pending status and mark wave entities migrated."""
        ts = at_time or datetime.now(UTC)
        wave_node_id = f"wave:{wave_index}"
        commit_node_id = f"commit:{commit_sha}"

        self.upsert_node(
            run_id=run_id,
            label="MigrationWave",
            node_id=wave_node_id,
            properties={
                "wave_index": wave_index,
                "wave_kind": wave_kind,
                "status": "approved",
                "migration_status": "migrated",
            },
            valid_from=ts,
        )
        self.upsert_node(
            run_id=run_id,
            label="Commit",
            node_id=commit_node_id,
            properties={"sha": commit_sha, "timestamp": ts.isoformat()},
            valid_from=ts,
        )

        # Close prior USES_DEPRECATED edges for migrated files
        for edge in self._edges:
            if (
                edge.run_id == run_id
                and edge.rel_type == "USES_DEPRECATED"
                and edge.source_id in files
                and edge.valid_to is None
            ):
                edge.valid_to = ts

        for f in files:
            existing = self._nodes.get((run_id, f))
            if existing is not None:
                existing.properties["migration_status"] = "migrated"
                existing.properties["migrated_in_wave"] = wave_index
                existing.valid_from = ts
            else:
                self.upsert_node(
                    run_id=run_id,
                    label="Module",
                    node_id=f,
                    properties={"path": f, "migration_status": "migrated", "migrated_in_wave": wave_index},
                    valid_from=ts,
                )
            self.add_edge(run_id=run_id, rel_type="INCLUDES", source_id=wave_node_id, target_id=f, valid_from=ts)
            self.add_edge(run_id=run_id, rel_type="MIGRATED", source_id=commit_node_id, target_id=f, valid_from=ts)

        return {
            "run_id": run_id,
            "wave_index": wave_index,
            "commit_sha": commit_sha,
            "migrated_files": files,
            "valid_from": ts.isoformat(),
        }

    def query_impact(
        self,
        *,
        run_id: str,
        target_files: list[str],
        as_of: datetime | None = None,
    ) -> dict[str, Any]:
        """Return upstream dependencies, downstream callers/DOM bindings, and migration status."""
        target_set = set(target_files)
        active_edges = [
            e
            for e in self._edges
            if e.run_id == run_id
            and (
                as_of is None
                or (e.valid_from <= as_of and (e.valid_to is None or e.valid_to > as_of))
            )
        ]

        upstream: list[dict[str, Any]] = []
        downstream: list[dict[str, Any]] = []
        dom_bindings: list[dict[str, Any]] = []

        for e in active_edges:
            if e.source_id in target_set:
                target_node = self._nodes.get((run_id, e.target_id))
                entry = {
                    "source": e.source_id,
                    "rel_type": e.rel_type,
                    "target": e.target_id,
                    "target_status": (
                        target_node.properties.get("migration_status", "pending")
                        if target_node
                        else "unknown"
                    ),
                }
                if e.rel_type == "BINDS_DOM":
                    dom_bindings.append(entry)
                else:
                    upstream.append(entry)
            if e.target_id in target_set and e.rel_type in {"IMPORTS", "CALLS", "LOADS_SCRIPT", "LINKS_STYLE"}:
                src_node = self._nodes.get((run_id, e.source_id))
                downstream.append(
                    {
                        "caller": e.source_id,
                        "rel_type": e.rel_type,
                        "target": e.target_id,
                        "caller_status": (
                            src_node.properties.get("migration_status", "pending")
                            if src_node
                            else "unknown"
                        ),
                    }
                )

        migrated_nodes = sorted(
            n.node_id
            for (r, _), n in self._nodes.items()
            if r == run_id
            and n.label not in {"MigrationWave", "Commit"}
            and n.properties.get("migration_status") == "migrated"
        )

        return {
            "run_id": run_id,
            "target_files": target_files,
            "upstream_dependencies": upstream,
            "downstream_callers": downstream,
            "dom_bindings": dom_bindings,
            "already_migrated_nodes": migrated_nodes,
        }

    def get_run_snapshot(self, run_id: str) -> dict[str, Any]:
        """Return all nodes & active edges for a run."""
        nodes = [
            {
                "node_id": n.node_id,
                "label": n.label,
                "properties": n.properties,
                "valid_from": n.valid_from.isoformat(),
                "valid_to": n.valid_to.isoformat() if n.valid_to else None,
            }
            for (r, _), n in self._nodes.items()
            if r == run_id
        ]
        edges = [
            {
                "rel_type": e.rel_type,
                "source_id": e.source_id,
                "target_id": e.target_id,
                "valid_from": e.valid_from.isoformat(),
                "valid_to": e.valid_to.isoformat() if e.valid_to else None,
            }
            for e in self._edges
            if e.run_id == run_id
        ]
        return {"run_id": run_id, "nodes": nodes, "edges": edges}
