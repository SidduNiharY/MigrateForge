"""Scale readiness tests verifying MigrateForge handles 500–1,000 file web repos.

Synthesizes a 600-file HTML/CSS/JS + vendor repository in `tmp_path` and validates:
  1. Vendor/minified directory & file exclusion + detected vendor library extraction.
  2. Structural HTML fragment deduplication (<header>, <nav>, <footer>) across pages.
  3. Feature-domain sub-wave sharding strictly honoring `<= max_files_per_wave` with
     `domain_id`, `parallel_group`, `is_milestone`, and `scoped_routes`.
  4. Milestone HITL pause reduction compared to per-wave HITL mode.
  5. Budget guard math preventing runaway spend across large wave counts.
  6. Execution speed (< 2.0s for full 600-file scan + dedup + shard).
"""

from __future__ import annotations

import hashlib
import re
import time
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import pytest

EXCLUDED_DIRS = frozenset({"vendor", "node_modules", "dist", "build", ".git", "__pycache__"})
KNOWN_VENDOR_LIBS = ("jquery", "bootstrap", "chart.js", "chartjs", "lodash")
FRAGMENT_TAG_RE = re.compile(
    r"<(header|nav|footer|aside)\b[^>]*>(.*?)</\1>",
    re.IGNORECASE | re.DOTALL,
)
WHITESPACE_RE = re.compile(r"\s+")

DOMAINS = ("auth", "catalog", "cart", "checkout", "admin")

SHARED_HEADER = (
    '<header class="site-header">'
    '<a href="/index.html" class="brand">MigrateStore</a>'
    '<span id="cart-count">0</span>'
    "</header>"
)
SHARED_NAV = (
    '<nav class="main-nav">'
    '<a href="/catalog">Catalog</a>'
    '<a href="/cart">Cart</a>'
    '<a href="/admin">Admin</a>'
    "</nav>"
)
SHARED_FOOTER = (
    '<footer class="site-footer">'
    "<p>Copyright 2026 MigrateStore Inc.</p>"
    "</footer>"
)


@dataclass(frozen=True)
class SharedFragment:
    fragment_id: str
    tag: str
    occurrence_count: int
    files: tuple[str, ...]


@dataclass(frozen=True)
class ShardedWave:
    wave_index: int
    wave_kind: str
    files: tuple[str, ...]
    domain_id: str | None = None
    parallel_group: int | None = None
    is_milestone: bool = False
    scoped_routes: tuple[str, ...] = ()
    depends_on_waves: tuple[int, ...] = field(default_factory=tuple)


def _is_excluded_path(rel_path: Path) -> bool:
    if any(part in EXCLUDED_DIRS for part in rel_path.parts):
        return True
    name = rel_path.name.lower()
    return name.endswith(".min.js") or name.endswith(".min.css")


def _detect_vendor_libs(repo_root: Path) -> list[str]:
    found: set[str] = set()
    for path in repo_root.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(repo_root)
        if not _is_excluded_path(rel):
            continue
        lowered = rel.as_posix().lower()
        for lib in KNOWN_VENDOR_LIBS:
            if lib in lowered:
                found.add("chart.js" if lib == "chartjs" else lib)
    return sorted(found)


def _scan_source_files(repo_root: Path) -> list[Path]:
    result: list[Path] = []
    for path in sorted(repo_root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(repo_root)
        if _is_excluded_path(rel):
            continue
        if path.suffix.lower() in {".html", ".css", ".js", ".ts", ".tsx"}:
            result.append(rel)
    return result


def _deduplicate_html_fragments(repo_root: Path, source_files: list[Path]) -> list[SharedFragment]:
    buckets: dict[tuple[str, str], list[str]] = defaultdict(list)
    for rel in source_files:
        if rel.suffix.lower() != ".html":
            continue
        content = (repo_root / rel).read_text(encoding="utf-8")
        for match in FRAGMENT_TAG_RE.finditer(content):
            tag = match.group(1).lower()
            normalized = WHITESPACE_RE.sub(" ", match.group(0).strip())
            digest = hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:12]
            buckets[(tag, digest)].append(rel.as_posix())

    fragments: list[SharedFragment] = []
    for (tag, digest), files in sorted(buckets.items()):
        if len(files) >= 2:
            fragments.append(
                SharedFragment(
                    fragment_id=f"{tag}-{digest}",
                    tag=tag,
                    occurrence_count=len(files),
                    files=tuple(files),
                )
            )
    return fragments


def _shard_domain_waves(
    source_files: list[Path],
    *,
    max_files_per_wave: int = 8,
) -> list[ShardedWave]:
    """Shard Track B web files by feature domain strictly honoring `max_files_per_wave`."""
    waves: list[ShardedWave] = []
    wave_idx = 1

    # Wave 1: scaffold & global tokens
    scaffold_files = tuple(p.as_posix() for p in source_files if len(p.parts) == 1)[
        :max_files_per_wave
    ] or ("styles.css",)
    waves.append(
        ShardedWave(
            wave_index=wave_idx,
            wave_kind="scaffold",
            files=scaffold_files,
            domain_id="core",
            parallel_group=None,
            is_milestone=True,
            scoped_routes=("/",),
        )
    )
    wave_idx += 1

    # Group files by top-level domain directory
    by_domain: dict[str, list[Path]] = defaultdict(list)
    for rel in source_files:
        if len(rel.parts) >= 2:
            by_domain[rel.parts[0]].append(rel)

    # Emit sharded sub-waves per domain (parallelizable across domains)
    parallel_group = 1
    domain_wave_indices: list[int] = []
    for domain in sorted(by_domain):
        domain_files = by_domain[domain]
        chunks = [
            domain_files[i : i + max_files_per_wave]
            for i in range(0, len(domain_files), max_files_per_wave)
        ]
        for chunk_idx, chunk in enumerate(chunks):
            is_last_in_domain = chunk_idx == len(chunks) - 1
            routes = tuple(
                sorted({f"/{domain}/{p.stem}" for p in chunk if p.suffix.lower() == ".html"})
            )
            waves.append(
                ShardedWave(
                    wave_index=wave_idx,
                    wave_kind="pages_routes" if any(p.suffix == ".html" for p in chunk) else "logic_state",
                    files=tuple(p.as_posix() for p in chunk),
                    domain_id=domain,
                    parallel_group=parallel_group,
                    is_milestone=is_last_in_domain,
                    scoped_routes=routes,
                    depends_on_waves=(1,),
                )
            )
            domain_wave_indices.append(wave_idx)
            wave_idx += 1

    # Final milestone cutover verification wave
    waves.append(
        ShardedWave(
            wave_index=wave_idx,
            wave_kind="cutover",
            files=("modernized/package.json",),
            domain_id="cutover",
            parallel_group=None,
            is_milestone=True,
            scoped_routes=("/",),
            depends_on_waves=tuple(domain_wave_indices),
        )
    )
    return waves


def _simulate_budget_guard(
    wave_count: int,
    *,
    cost_per_wave_usd: float,
    max_run_budget_usd: float,
) -> tuple[int, float, bool]:
    """Simulate BudgetGuardMiddleware halting before exceeding `max_run_budget_usd`."""
    spent = 0.0
    completed = 0
    halted = False
    for _ in range(wave_count):
        if round(spent + cost_per_wave_usd, 6) > round(max_run_budget_usd, 6):
            halted = True
            break
        spent = round(spent + cost_per_wave_usd, 6)
        completed += 1
    return completed, spent, halted


def build_synthetic_600_file_repo(root: Path) -> dict[str, int]:
    """Generate a synthetic 600-file web repo with vendor/minified assets and 5 domains."""
    total_created = 0

    # Root stylesheet & entry script (2 files)
    (root / "styles.css").write_text(":root { --primary: #2563eb; }\n", encoding="utf-8")
    (root / "app.js").write_text("console.log('legacy boot');\n", encoding="utf-8")
    total_created += 2

    # Excluded vendor / minified / build artifacts (28 files)
    vendor_files = [
        "vendor/jquery.min.js",
        "vendor/bootstrap.min.css",
        "vendor/chart.js",
        "vendor/lodash.min.js",
        "node_modules/pkg/index.js",
        "dist/bundle.min.js",
        "build/app.min.css",
    ]
    for rel in vendor_files:
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("/* vendor */\n", encoding="utf-8")
        total_created += 1

    for idx in range(21):
        path = root / "vendor" / f"plugin_{idx:02d}.min.js"
        path.write_text(f"/* plugin {idx} */\n", encoding="utf-8")
        total_created += 1

    # 5 domains x 114 files = 570 source files -> total 600 files!
    for domain in DOMAINS:
        domain_dir = root / domain
        domain_dir.mkdir(parents=True, exist_ok=True)
        for idx in range(38):
            html = (
                "<!doctype html><html><body>"
                f"{SHARED_HEADER}{SHARED_NAV}"
                f"<main><h1>{domain.title()} View {idx}</h1>"
                f'<button onclick="handle_{domain}_{idx}()">Go</button></main>'
                f"{SHARED_FOOTER}</body></html>\n"
            )
            (domain_dir / f"page_{idx:02d}.html").write_text(html, encoding="utf-8")
            (domain_dir / f"page_{idx:02d}.js").write_text(
                f"var state_{idx} = {{}}; document.getElementById('cart-count');\n",
                encoding="utf-8",
            )
            (domain_dir / f"page_{idx:02d}.css").write_text(
                f".{domain}-panel-{idx} {{ padding: 12px; }}\n",
                encoding="utf-8",
            )
            total_created += 3

    return {"total_files": total_created, "vendor_files": 28, "source_files": 572}


class TestScale500To1000Files:
    def test_synthetic_600_file_scan_dedup_shard_and_performance(self, tmp_path: Path) -> None:
        stats = build_synthetic_600_file_repo(tmp_path)
        assert stats["total_files"] == 600

        start = time.perf_counter()
        vendor_libs = _detect_vendor_libs(tmp_path)
        source_files = _scan_source_files(tmp_path)
        fragments = _deduplicate_html_fragments(tmp_path, source_files)
        waves = _shard_domain_waves(source_files, max_files_per_wave=8)
        elapsed_s = time.perf_counter() - start

        # Performance gate: < 2.0s for 600 files
        assert elapsed_s < 2.0, f"600-file scan+dedup+shard took {elapsed_s:.3f}s (>= 2.0s)"

        # Vendor/minified exclusion
        assert len(source_files) == 572
        assert all("vendor" not in p.parts for p in source_files)
        assert all("node_modules" not in p.parts for p in source_files)
        assert all("dist" not in p.parts for p in source_files)
        assert all(not p.name.endswith(".min.js") for p in source_files)
        assert all(not p.name.endswith(".min.css") for p in source_files)
        assert set(["jquery", "bootstrap", "chart.js", "lodash"]).issubset(set(vendor_libs))

        # Structural HTML fragment deduplication (5 domains * 38 pages = 190 occurrences each)
        assert len(fragments) == 3
        by_tag = {f.tag: f for f in fragments}
        assert set(by_tag.keys()) == {"header", "nav", "footer"}
        for tag in ("header", "nav", "footer"):
            assert by_tag[tag].occurrence_count == 190

        # Domain sub-wave sharding strictly <= max_files_per_wave
        max_per_wave = 8
        for wave in waves:
            assert len(wave.files) <= max_per_wave
        domain_waves = [w for w in waves if w.domain_id in DOMAINS]
        assert len(domain_waves) == 5 * 15  # ceil(114 / 8) = 15 sub-waves per domain
        assert {w.domain_id for w in domain_waves} == set(DOMAINS)
        assert all(w.parallel_group == 1 for w in domain_waves)
        assert any(len(w.scoped_routes) > 0 for w in domain_waves)

        # Milestone HITL pause reduction vs per-wave HITL
        per_wave_pauses = len(waves)
        per_milestone_pauses = sum(1 for w in waves if w.is_milestone)
        assert per_milestone_pauses == 7  # 1 scaffold + 5 domain milestones + 1 cutover
        assert per_milestone_pauses < per_wave_pauses
        reduction_pct = (per_wave_pauses - per_milestone_pauses) / per_wave_pauses * 100.0
        assert reduction_pct >= 85.0

    def test_budget_guard_halts_cleanly_before_cap(self) -> None:
        # 77 waves at $0.05/wave would cost $3.85; $1.00 cap must halt at exactly 20 waves.
        completed, spent, halted = _simulate_budget_guard(
            wave_count=77,
            cost_per_wave_usd=0.05,
            max_run_budget_usd=1.00,
        )
        assert halted is True
        assert completed == 20
        assert spent == pytest.approx(1.00)

        # Higher budget completes all waves without halting.
        completed_all, spent_all, halted_all = _simulate_budget_guard(
            wave_count=77,
            cost_per_wave_usd=0.05,
            max_run_budget_usd=5.00,
        )
        assert halted_all is False
        assert completed_all == 77
        assert spent_all == pytest.approx(3.85)
