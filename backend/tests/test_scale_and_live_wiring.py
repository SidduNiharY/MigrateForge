"""Tests for live-wiring fixes and 500-1,000 file scaling upgrades:
- Real disk apply, revert on failed verification retry, and real local git commit on Approve
- Synthetic 600-file HTML/CSS/JS + vendor/minified repo scan, vendor filter, HTML fragment dedup, and domain sharding
- Milestone HITL mode vs per-wave HITL mode
- Parallel domain wave execution bounded by max_parallel_domains
- Strangler-Fig proxy config generation (Next.js rewrites & Vite proxy)
- Live DockerTwoStageSandboxRunner Stage 1/Stage 2 command generation
"""

from __future__ import annotations

import subprocess
import time
from pathlib import Path

from app.core.config import Settings
from app.core.llm_router import MultiProviderLLMRouter
from app.core.security import ClearanceLevel, PersonaContext
from app.orchestration.graph import MigrationOrchestrator
from app.orchestration.mcp_client import RustRepoMCPClient
from app.orchestration.sandbox import DockerTwoStageSandboxRunner, LocalMockSandboxRunner
from app.orchestration.strategies import generate_strangler_fig_proxy_config
from app.schemas.migration import (
    DependencyWave,
    FrontendTargetOptions,
    MigrationBlueprintConfig,
    MigrationSpec,
    TargetRepoSource,
    WaveApprovalDecision,
)
from tests.conftest import RecordedChatModel


def _create_synthetic_600_file_web_repo(root: Path) -> None:
    """Create a synthetic 600-file legacy HTML/CSS/JS + vendor/minified repository."""
    root.mkdir(parents=True, exist_ok=True)
    # Vendor & minified files (should be skipped in scans and detected in detected_vendor_libs)
    vendor = root / "vendor"
    vendor.mkdir(exist_ok=True)
    (vendor / "jquery-3.7.1.min.js").write_text("/* minified jquery */ window.$ = {};", encoding="utf-8")
    (vendor / "bootstrap.min.css").write_text(".btn{display:inline-block}", encoding="utf-8")
    (vendor / "chart.umd.min.js").write_text("/* chart.js */", encoding="utf-8")
    (vendor / "lodash.min.js").write_text("/* lodash */", encoding="utf-8")
    (root / "bundle.min.js").write_text("document.getElementById('minified_should_skip');", encoding="utf-8")

    shared_header = '<header class="site-header"><nav><a href="/">Home</a><a href="/catalog">Catalog</a></nav></header>'
    shared_footer = '<footer class="site-footer"><p>Copyright LegacyCorp 2026</p></footer>'

    domains = ["catalog", "checkout", "account", "admin", "analytics"]
    # 5 domains * (40 HTML + 40 JS + 40 CSS) = 600 source files (+ 5 vendor/minified = 605 total)
    for domain in domains:
        d_dir = root / domain
        d_dir.mkdir(exist_ok=True)
        for i in range(40):
            (d_dir / f"page_{i:02d}.html").write_text(
                f"<!doctype html><html><head><link rel='stylesheet' href='style_{i:02d}.css'></head>"
                f"<body>{shared_header}<main id='root-{domain}-{i}'>"
                f"<button onclick='handle_{i}()'>Go</button></main>{shared_footer}"
                f"<script src='script_{i:02d}.js'></script></body></html>",
                encoding="utf-8",
            )
            (d_dir / f"script_{i:02d}.js").write_text(
                f"var state_{i} = 0;\n"
                f"document.getElementById('root-{domain}-{i}').innerHTML = 'ready';\n",
                encoding="utf-8",
            )
            (d_dir / f"style_{i:02d}.css").write_text(
                f".card-{domain}-{i} {{ padding: 8px; }}\n",
                encoding="utf-8",
            )


async def test_real_disk_read_apply_revert_and_git_commit(
    tmp_path: Path,
    test_settings: Settings,
) -> None:
    """Proves graph.py reads real wave files, reverts failed attempts on disk, and commits on Approve."""
    repo = tmp_path / "live_py_repo"
    repo.mkdir()
    (repo / "models.py").write_text(
        "from pydantic import BaseModel\n\n"
        "class Order(BaseModel):\n"
        "    id: int\n"
        "    class Config:\n"
        "        orm_mode = True\n",
        encoding="utf-8",
    )

    # Initialize local git repo so real local git commit runs on HITL approve
    subprocess.run(["git", "init"], cwd=repo, check=True, capture_output=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local", "add", "models.py"],
        cwd=repo,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@local", "commit", "-m", "initial legacy"],
        cwd=repo,
        check=True,
        capture_output=True,
    )

    good_diff = (
        "diff --git a/models.py b/models.py\n"
        "--- a/models.py\n"
        "+++ b/models.py\n"
        "@@ -4,3 +4,2 @@\n"
        "-    class Config:\n"
        "-        orm_mode = True\n"
        "+    model_config = ConfigDict(from_attributes=True)\n"
    )
    # First coding attempt simulates failure -> sandbox fails attempt 1 -> disk reverts -> attempt 2 succeeds!
    model = RecordedChatModel(
        responses=[
            "Mapping plan for models.py",
            good_diff,
            good_diff,
        ]
    )
    orch = MigrationOrchestrator(
        test_settings,
        llm_router=MultiProviderLLMRouter(test_settings, override_chat_model=model),
        sandbox_runner=LocalMockSandboxRunner(test_settings, fail_until_attempt=1),
    )
    persona = PersonaContext(tenant_id="acme", clearance=ClearanceLevel.INTERNAL)
    spec = MigrationSpec(
        migration_id="mig-disk-live",
        target=TargetRepoSource(source_type="local_path", local_path=str(repo)),
        blueprint=MigrationBlueprintConfig(track="in_place_upgrade", preset_id="pydantic-v1-to-v2"),
        max_files_per_wave=3,
    )

    run = await orch.start_migration(spec=spec, persona=persona)
    assert run.status == "awaiting_hitl"
    assert run.verifications[0].attempt_count == 2
    # Verify actual file contents were fed into the coding LLM prompt inside <untrusted_data>
    coding_prompts = [str(msgs[1].content) for msgs in model.recorded_messages]
    assert any('<untrusted_data source="models.py">' in p and "orm_mode = True" in p for p in coding_prompts)

    # Verify diff was actually applied to disk!
    disk_text = (repo / "models.py").read_text(encoding="utf-8")
    assert "model_config = ConfigDict(from_attributes=True)" in disk_text
    assert "orm_mode = True" not in disk_text

    # Approve wave -> real local git commit created!
    completed = await orch.resume_wave_decision(
        migration_id="mig-disk-live",
        wave_index=1,
        decision=WaveApprovalDecision(action="approve"),
        persona=persona,
    )
    assert completed.status == "completed"
    log_out = subprocess.run(
        ["git", "log", "--oneline"], cwd=repo, check=True, capture_output=True, text=True
    ).stdout
    assert "migrateforge: wave 1" in log_out

    # Also verify direct revert restores original content cleanly
    rev = RustRepoMCPClient.local_apply_wave_diff(
        workspace_path=repo,
        git_diff=good_diff,
        revert=True,
    )
    assert rev["applied"] is True
    assert rev["reverted"] is True
    assert "orm_mode = True" in (repo / "models.py").read_text(encoding="utf-8")


async def test_600_file_vendor_filter_dedup_and_domain_sharding(
    tmp_path: Path,
    test_settings: Settings,
) -> None:
    """Proves 600-file web repo scans + plans cleanly with vendor skip, HTML dedup, and <= max_files_per_wave."""
    repo = tmp_path / "enterprise_600_web"
    _create_synthetic_600_file_web_repo(repo)

    client = RustRepoMCPClient(test_settings, prefer_remote=False)
    bp = MigrationBlueprintConfig(
        track="framework_modernization",
        preset_id="html-to-react-vite",
        frontend_options=FrontendTargetOptions(
            framework="react_vite",
            language="ts",
            styling="tailwind",
            state_lib="zustand",
            include_cutover_wave=True,
        ),
    )

    t0 = time.perf_counter()
    hits = await client.scan_patterns(
        root_path=str(repo),
        ruleset_id="html-to-react-vite",
        track="framework_modernization",
    )
    graph = await client.extract_dependency_graph(
        track="framework_modernization",
        root_path=str(repo),
    )
    bundle = await client.compute_migration_plan(
        track="framework_modernization",
        blueprint=bp,
        root_path=str(repo),
        max_files_per_wave=10,
        hits=hits,
        graph_data=graph,
    )
    elapsed = time.perf_counter() - t0

    assert elapsed < 5.0
    # Vendor & minified files were skipped from hits
    assert all("vendor/" not in h.file_path and not h.file_path.endswith(".min.js") for h in hits)
    # Vendor libraries detected for npm mapping
    assert {"jquery", "bootstrap", "chart.js", "lodash"}.issubset(set(bundle.detected_vendor_libs))
    # Shared <header> and <footer> deduplicated across all 200 HTML pages
    tags = {f.tag for f in bundle.shared_fragments}
    assert "header" in tags and "footer" in tags
    assert all(f.occurrence_count == 200 for f in bundle.shared_fragments if f.tag in {"header", "footer"})
    # Every sub-wave strictly honors max_files_per_wave=10
    assert len(bundle.waves) > 10
    assert all(len(w.files) <= 10 for w in bundle.waves)
    # Parallel domain groups & milestones populated
    domains_seen = {w.domain_id for w in bundle.waves if w.wave_kind == "pages_routes"}
    assert {"catalog", "checkout", "account", "admin", "analytics"}.issubset(domains_seen)
    assert any(w.parallel_group is not None for w in bundle.waves)
    milestones = [w for w in bundle.waves if w.is_milestone]
    assert 0 < len(milestones) < len(bundle.waves)


async def test_milestone_hitl_and_parallel_domain_execution(
    tmp_path: Path,
    test_settings: Settings,
) -> None:
    """Proves hitl_mode='per_milestone' + enable_parallel_domains=True reduces HITL pauses cleanly."""
    repo = tmp_path / "multi_domain_web"
    repo.mkdir()
    for domain in ("catalog", "checkout", "admin"):
        d = repo / domain
        d.mkdir()
        for i in range(4):
            (d / f"view_{i}.html").write_text(
                "<html><header>Shared Nav</header><body><div id='x'></div></body></html>",
                encoding="utf-8",
            )
            (d / f"ctrl_{i}.js").write_text(f"var a = {i};", encoding="utf-8")

    model = RecordedChatModel(responses=["Parallel domain migration output."])
    orch = MigrationOrchestrator(
        test_settings,
        llm_router=MultiProviderLLMRouter(test_settings, override_chat_model=model),
    )
    persona = PersonaContext(tenant_id="acme", clearance=ClearanceLevel.INTERNAL)
    spec = MigrationSpec(
        migration_id="mig-parallel-milestone",
        target=TargetRepoSource(source_type="local_path", local_path=str(repo)),
        blueprint=MigrationBlueprintConfig(
            track="framework_modernization",
            preset_id="html-to-nextjs-app",
            hitl_mode="per_milestone",
            enable_parallel_domains=True,
            max_parallel_domains=3,
            frontend_options=FrontendTargetOptions(
                framework="nextjs_app",
                language="ts",
                styling="tailwind",
                strangler_fig_proxy=True,
                include_cutover_wave=False,
            ),
        ),
        max_files_per_wave=2,
    )

    run = await orch.start_migration(spec=spec, persona=persona)
    assert run.status == "awaiting_hitl"
    assert len(run.waves) >= 8
    assert len(run.shared_fragments) >= 1
    # Verify Wave 1 scaffold diff contains Strangler-Fig Next.js rewrites!
    assert "async rewrites()" in run.verifications[0].git_diff

    pauses = 1
    current = run
    while current.status == "awaiting_hitl" and pauses < 20:
        assert current.current_wave_index is not None
        current = await orch.resume_wave_decision(
            migration_id=spec.migration_id,
            wave_index=current.current_wave_index,
            decision=WaveApprovalDecision(action="approve"),
            persona=persona,
        )
        if current.status == "awaiting_hitl":
            pauses += 1

    assert current.status == "completed"
    assert len(current.approved_waves) == len(current.waves)
    # Parallel batches + milestone HITL means far fewer engineer pauses than total waves!
    assert pauses < len(current.waves)


def test_strangler_fig_proxy_generator_and_docker_sandbox_commands(test_settings: Settings) -> None:
    next_opts = FrontendTargetOptions(
        framework="nextjs_app",
        language="ts",
        strangler_fig_proxy=True,
    )
    next_path, next_cfg = generate_strangler_fig_proxy_config(
        next_opts, migrated_routes=["/", "/catalog"]
    )
    assert next_path == "modernized/next.config.ts"
    assert "async rewrites()" in next_cfg
    assert "fallback:" in next_cfg

    vite_opts = FrontendTargetOptions(
        framework="react_vite",
        language="ts",
        strangler_fig_proxy=True,
    )
    vite_path, vite_cfg = generate_strangler_fig_proxy_config(
        vite_opts, migrated_routes=["/", "/checkout"]
    )
    assert vite_path == "modernized/vite.config.ts"
    assert "server:" in vite_cfg and "proxy:" in vite_cfg

    # Verify DockerTwoStageSandboxRunner Stage 2 scoped vs full milestone commands
    bp = MigrationBlueprintConfig(track="framework_modernization", frontend_options=vite_opts)
    non_milestone = DependencyWave(
        wave_index=2,
        wave_kind="pages_routes",
        files=["modernized/src/pages/checkout/CartPage.tsx"],
        domain_id="checkout",
        is_milestone=False,
        scoped_routes=["/checkout/cart"],
    )
    milestone = non_milestone.model_copy(update={"wave_index": 3, "is_milestone": True})

    scoped_cmd = DockerTwoStageSandboxRunner.build_stage2_verify_command(
        is_web=True, wave=non_milestone, blueprint=bp
    )
    full_cmd = DockerTwoStageSandboxRunner.build_stage2_verify_command(
        is_web=True, wave=milestone, blueprint=bp
    )
    assert "cp -a /workspace-src /tmp/work" in scoped_cmd[2]
    assert "tsc --incremental --noEmit" in scoped_cmd[2]
    assert "--grep" in scoped_cmd[2]
    assert "pnpm build" in full_cmd[2]
    assert "--output=/artifacts" in full_cmd[2]
    assert test_settings.prefer_remote_mcp is False  # test fixture overrides default
    assert Settings(database_url="sqlite+aiosqlite:///:memory:").prefer_remote_mcp is True
    assert Settings(database_url="sqlite+aiosqlite:///:memory:").connect_falkordb is True
