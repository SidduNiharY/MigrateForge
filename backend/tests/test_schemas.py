"""Unit tests for Pydantic V2 schemas matching DESIGN.md Section 5."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.schemas import (
    A2ATaskCreateRequest,
    AgentCard,
    AGUIEvent,
    DependencyWave,
    DeprecationHit,
    FrontendTargetOptions,
    MigrationBlueprintConfig,
    MigrationSpec,
    ProviderRoutingConfig,
    ScreenshotComparison,
    TargetRepoSource,
    WaveApprovalDecision,
    WaveVerificationResult,
)


def test_target_repo_source_validation() -> None:
    src = TargetRepoSource(
        source_type="demo_scenario",
        scenario_id="scenario/01-pydantic-v1-to-v2",
    )
    assert src.base_ref == "HEAD"

    with pytest.raises(ValidationError):
        TargetRepoSource(source_type="demo_scenario")
    with pytest.raises(ValidationError):
        TargetRepoSource(source_type="local_path")
    with pytest.raises(ValidationError):
        TargetRepoSource(source_type="git_url")


def test_blueprint_auto_populates_frontend_options() -> None:
    bp = MigrationBlueprintConfig(
        track="framework_modernization",
        preset_id="html-to-react-vite",
    )
    assert bp.frontend_options is not None
    assert bp.frontend_options.framework == "react_vite"
    assert bp.frontend_options.output_dir == "modernized"
    assert bp.frontend_options.include_cutover_wave is False


def test_full_migration_spec_and_wave_contracts() -> None:
    spec = MigrationSpec(
        migration_id="mig-001",
        target=TargetRepoSource(
            source_type="demo_scenario",
            scenario_id="scenario/08-html-css-js-to-react-vite",
        ),
        blueprint=MigrationBlueprintConfig(
            track="framework_modernization",
            preset_id="html-to-react-vite",
            frontend_options=FrontendTargetOptions(
                framework="react_vite",
                language="ts",
                styling="tailwind",
                state_lib="zustand",
                include_cutover_wave=True,
            ),
        ),
        routing=ProviderRoutingConfig(
            fast_provider="ollama",
            fast_model="qwen2.5:7b",
            coding_provider="anthropic",
            coding_model="claude-sonnet-4-20250514",
            max_run_budget_usd=3.5,
        ),
    )
    assert spec.routing.allow_cloud_override_on_restricted is False

    hit = DeprecationHit(
        file_path="app.js",
        language="js",
        symbol_fqn="app.js:12",
        line_start=12,
        line_end=12,
        rule_id="web-dom-get-element",
        matched_snippet="document.getElementById('cart')",
        replacement_hint="Use React state",
    )
    wave = DependencyWave(
        wave_index=1,
        wave_kind="scaffold",
        files=["modernized/package.json"],
        depends_on_waves=[],
        deprecation_hits=[hit],
    )
    verif = WaveVerificationResult(
        wave_index=1,
        track="framework_modernization",
        baseline_checked=True,
        remaining_ast_violations=0,
        static_checks_passed=True,
        tests_passed=True,
        zero_console_errors=True,
        no_new_suppressions=True,
        screenshot_pairs=[
            ScreenshotComparison(
                viewport="desktop",
                route="/",
                legacy_image_url="/api/migrations/mig-001/artifacts/wave_1/legacy_desktop.png",
                migrated_image_url="/api/migrations/mig-001/artifacts/wave_1/migrated_desktop.png",
                visual_diff_score=0.04,
            )
        ],
        wave_cost_usd=0.012,
        git_diff="+export default function App() {}",
    )
    decision = WaveApprovalDecision(action="approve", reviewer_notes="Looks clean")
    ev = AGUIEvent(type="WAVE_DAG", run_id="mig-001", seq=1, payload={"waves": [wave.model_dump()]})
    card = AgentCard()
    a2a_req = A2ATaskCreateRequest(
        migration={
            "target": spec.target.model_dump(),
            "blueprint": spec.blueprint.model_dump(),
        }
    )

    assert verif.screenshot_pairs[0].viewport == "desktop"
    assert decision.action == "approve"
    assert ev.type == "WAVE_DAG"
    assert card.name == "MigrateForge"
    assert a2a_req.skill_id == "run-wave-migration"
