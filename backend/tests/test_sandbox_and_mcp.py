"""Tests for Rust MCP client local fallback, Tarjan SCC wave planner, anti-cheat diff guard,
and Two-Stage SandboxRunner.
"""

from __future__ import annotations

from pathlib import Path

from app.core.config import Settings
from app.orchestration.mcp_client import RustRepoMCPClient
from app.orchestration.sandbox import LocalMockSandboxRunner
from app.schemas.migration import FrontendTargetOptions, MigrationBlueprintConfig, TargetRepoSource


async def test_tarjan_scc_condensation_and_leaf_first_ordering(test_settings: Settings) -> None:
    client = RustRepoMCPClient(test_settings, prefer_remote=False)
    # Graph: gateway -> order_service -> shared; plus mutual cycle between cycle_a <-> cycle_b
    graph_data = {
        "nodes": [
            {"id": "shared/schemas.py", "label": "Module"},
            {"id": "order_service/api.py", "label": "Module"},
            {"id": "api_gateway/main.py", "label": "Module"},
            {"id": "cycle_a.py", "label": "Module"},
            {"id": "cycle_b.py", "label": "Module"},
        ],
        "edges": [
            {"rel_type": "IMPORTS", "source": "order_service/api.py", "target": "shared/schemas.py"},
            {"rel_type": "IMPORTS", "source": "api_gateway/main.py", "target": "order_service/api.py"},
            {"rel_type": "IMPORTS", "source": "cycle_a.py", "target": "cycle_b.py"},
            {"rel_type": "IMPORTS", "source": "cycle_b.py", "target": "cycle_a.py"},
            {"rel_type": "IMPORTS", "source": "cycle_a.py", "target": "shared/schemas.py"},
        ],
    }
    waves = await client.compute_migration_waves(
        track="in_place_upgrade",
        blueprint=MigrationBlueprintConfig(track="in_place_upgrade", preset_id="pydantic-v1-to-v2"),
        root_path="/tmp/nonexistent",
        max_files_per_wave=3,
        hits=[],
        graph_data=graph_data,
    )
    # shared/schemas.py MUST be in Wave 1 (leaf dependency)
    assert "shared/schemas.py" in waves[0].files
    # cycle_a.py and cycle_b.py MUST be condensed into the same SCC wave
    cycle_wave = next(w for w in waves if "cycle_a.py" in w.files)
    assert "cycle_b.py" in cycle_wave.files
    assert any(set(g) == {"cycle_a.py", "cycle_b.py"} for g in cycle_wave.scc_groups)
    # api_gateway/main.py must come strictly after order_service/api.py
    order_idx = next(w.wave_index for w in waves if "order_service/api.py" in w.files)
    gw_idx = next(w.wave_index for w in waves if "api_gateway/main.py" in w.files)
    assert order_idx < gw_idx


async def test_anti_cheat_diff_policy_blocks_suppressions_and_dom_leaks() -> None:
    # 1. Blocks # type: ignore and # noqa
    py_cheat = (
        "diff --git a/shared/schemas.py b/shared/schemas.py\n"
        "--- a/shared/schemas.py\n"
        "+++ b/shared/schemas.py\n"
        "@@ -1 +1 @@\n"
        "+x: int = 'bad'  # type: ignore\n"
    )
    res_py = RustRepoMCPClient.local_verify_wave_diff(
        wave_files=["shared/schemas.py"],
        target_dir=None,
        git_diff=py_cheat,
        track="in_place_upgrade",
    )
    assert res_py["passed"] is False
    assert res_py["no_new_suppressions"] is False

    # 2. Blocks @ts-ignore and raw DOM innerHTML leak in Track B
    web_cheat = (
        "diff --git a/modernized/src/App.tsx b/modernized/src/App.tsx\n"
        "--- /dev/null\n"
        "+++ b/modernized/src/App.tsx\n"
        "@@ -0,0 +1,3 @@\n"
        "+// @ts-ignore\n"
        "+document.getElementById('root')!.innerHTML = '<div/>';\n"
    )
    res_web = RustRepoMCPClient.local_verify_wave_diff(
        wave_files=["modernized/src/App.tsx"],
        target_dir="modernized",
        git_diff=web_cheat,
        track="framework_modernization",
    )
    assert res_web["passed"] is False
    assert res_web["remaining_ast_violations"] >= 2

    # 3. Blocks out-of-scope edits and test deletions
    out_of_scope = (
        "diff --git a/tests/test_schemas.py b/tests/test_schemas.py\n"
        "--- a/tests/test_schemas.py\n"
        "+++ /dev/null\n"
        "@@ -1 +0,0 @@\n"
        "-def test_important(): pass\n"
    )
    res_scope = RustRepoMCPClient.local_verify_wave_diff(
        wave_files=["shared/schemas.py"],
        target_dir=None,
        git_diff=out_of_scope,
        track="in_place_upgrade",
    )
    assert res_scope["passed"] is False
    assert "tests/test_schemas.py" in res_scope["deleted_tests"]


async def test_track_b_sandbox_generates_real_png_screenshots(test_settings: Settings) -> None:
    mcp = RustRepoMCPClient(test_settings, prefer_remote=False)
    ws = await mcp.prepare_workspace(
        source=TargetRepoSource(
            source_type="demo_scenario",
            scenario_id="scenario/08-html-css-js-to-react-vite",
        ),
        migration_id="mig-sbx-08",
    )
    bp = MigrationBlueprintConfig(
        track="framework_modernization",
        preset_id="html-to-react-vite",
        frontend_options=FrontendTargetOptions(include_cutover_wave=True),
    )
    waves = await mcp.compute_migration_waves(
        track="framework_modernization",
        blueprint=bp,
        root_path=ws["workspace_path"],
        max_files_per_wave=5,
        hits=[],
        graph_data={"nodes": [], "edges": []},
    )
    assert len(waves) == 5
    assert waves[-1].wave_kind == "cutover"

    sandbox = LocalMockSandboxRunner(test_settings)
    pre = await sandbox.preflight_hydrate(
        migration_id="mig-sbx-08",
        workspace_path=ws["workspace_path"],
        blueprint=bp,
    )
    assert pre.hydrated is True
    assert pre.stage2_network_mode == "none"

    verif = await sandbox.verify_wave(
        migration_id="mig-sbx-08",
        workspace_path=ws["workspace_path"],
        wave=waves[2],  # components wave
        blueprint=bp,
        git_diff="",
        anti_cheat_result={"passed": True, "no_new_suppressions": True, "remaining_ast_violations": 0},
        wave_cost_usd=0.0,
    )
    assert verif.tests_passed is True
    assert verif.zero_console_errors is True
    assert len(verif.screenshot_pairs) == 2
    png_file = Path(test_settings.artifacts_dir) / "mig-sbx-08" / "wave_3" / "legacy_desktop.png"
    assert png_file.exists()
    assert png_file.read_bytes().startswith(b"\x89PNG")
