"""Pluggable MigrationStrategy abstraction for Track A, Track B, and Custom Mode."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.schemas.migration import (
    DependencyWave,
    FrontendTargetOptions,
    MigrationBlueprintConfig,
    MigrationTrack,
)


@dataclass(slots=True)
class StrategyContext:
    """Computed metadata describing how a MigrationStrategy plans and verifies waves."""

    track: MigrationTrack
    ruleset_id: str
    skill_slugs: list[str]
    sandbox_kind: str  # "py312" | "node22-pw"
    target_output_dir: str | None
    supports_cutover: bool
    cag_style_guidelines: str


class MigrationStrategy(ABC):
    """Abstract strategy controlling rulesets, skill loading, wave planning, and cutover."""

    @abstractmethod
    def build_context(self, blueprint: MigrationBlueprintConfig) -> StrategyContext:
        """Compute ruleset, skills, sandbox type, and immutable CAG style guidelines."""

    @abstractmethod
    def build_cutover_wave(
        self,
        *,
        blueprint: MigrationBlueprintConfig,
        existing_waves: list[DependencyWave],
    ) -> DependencyWave | None:
        """Optionally produce a final Cutover wave (Track B when include_cutover_wave=True)."""


class InPlaceUpgradeStrategy(MigrationStrategy):
    """Track A: Leaf-first in-place Python package/API upgrades."""

    _PRESET_SKILLS: dict[str, list[str]] = {
        "pydantic-v1-to-v2": ["migrate-pydantic-v2"],
        "sqlalchemy-14-to-20": ["migrate-sqlalchemy-20"],
        "fastapi-lifespan": ["migrate-fastapi-lifespan"],
        "datetime-utc": ["migrate-pydantic-v2"],
        "typing-py312": ["migrate-pydantic-v2"],
        "multihop-cascade": ["migrate-pydantic-v2", "migrate-sqlalchemy-20"],
        "security-rls-pii-cloud-guard": ["migrate-pydantic-v2"],
    }

    def build_context(self, blueprint: MigrationBlueprintConfig) -> StrategyContext:
        preset = blueprint.preset_id or "pydantic-v1-to-v2"
        skills = self._PRESET_SKILLS.get(preset, ["migrate-pydantic-v2"])
        guidelines = (
            "TRACK A — IN-PLACE PYTHON UPGRADE RULES:\n"
            "1. Edit ONLY files listed in the active DependencyWave.\n"
            "2. Eliminate ALL target deprecated AST constructs (ast-grep == 0).\n"
            "3. Preserve exact public runtime behavior and all existing pytest suites.\n"
            "4. NEVER add '# type: ignore', '# noqa', or delete/skip failing tests.\n"
            "5. Use Pydantic V2 ConfigDict/field_validator/model_dump, SQLAlchemy 2.0 Mapped/select, "
            "FastAPI asynccontextmanager lifespan, timezone-aware datetime.now(UTC), and PEP 604/585 typing."
        )
        return StrategyContext(
            track="in_place_upgrade",
            ruleset_id=preset,
            skill_slugs=skills,
            sandbox_kind="py312",
            target_output_dir=None,
            supports_cutover=False,
            cag_style_guidelines=guidelines,
        )

    def build_cutover_wave(
        self,
        *,
        blueprint: MigrationBlueprintConfig,
        existing_waves: list[DependencyWave],
    ) -> DependencyWave | None:
        return None


class FrontendModernizationStrategy(MigrationStrategy):
    """Track B: Side-by-side HTML/CSS/JS & jQuery -> React/Vite or Next.js + optional Cutover."""

    def build_context(self, blueprint: MigrationBlueprintConfig) -> StrategyContext:
        opts = blueprint.frontend_options or FrontendTargetOptions()
        preset = blueprint.preset_id or (
            "html-to-nextjs-app" if opts.framework.startswith("nextjs") else "html-to-react-vite"
        )
        if "jquery" in preset:
            skills = ["migrate-jquery-to-react", "migrate-html-to-react"]
        elif opts.framework.startswith("nextjs"):
            skills = ["migrate-html-to-nextjs"]
        else:
            skills = ["migrate-html-to-react"]

        guidelines = (
            f"TRACK B — FRONTEND MODERNIZATION RULES ({opts.framework} | {opts.language} | "
            f"{opts.styling} | state={opts.state_lib} | output_dir={opts.output_dir}/):\n"
            "1. Generate modernized code side-by-side inside output_dir without breaking legacy files.\n"
            "2. ZERO raw DOM escapes in migrated components (no document.getElementById, "
            "document.querySelector, innerHTML, inline onclick=/onchange=, jQuery $.ajax, or var).\n"
            "3. NEVER add '@ts-ignore', '@ts-expect-error', or 'eslint-disable' suppressions.\n"
            "4. Maintain 100% Playwright behavioral parity and zero browser console/hydration errors.\n"
            "5. For Next.js App Router, keep Server Components default and place 'use client' only on interactive leaves."
        )
        return StrategyContext(
            track="framework_modernization",
            ruleset_id=preset,
            skill_slugs=skills,
            sandbox_kind="node22-pw",
            target_output_dir=opts.output_dir,
            supports_cutover=opts.include_cutover_wave,
            cag_style_guidelines=guidelines,
        )

    def build_cutover_wave(
        self,
        *,
        blueprint: MigrationBlueprintConfig,
        existing_waves: list[DependencyWave],
    ) -> DependencyWave | None:
        opts = blueprint.frontend_options or FrontendTargetOptions()
        if not opts.include_cutover_wave:
            return None
        if any(w.wave_kind == "cutover" for w in existing_waves):
            return None
        next_idx = max((w.wave_index for w in existing_waves), default=0) + 1
        dep_indices = [w.wave_index for w in existing_waves]
        return DependencyWave(
            wave_index=next_idx,
            wave_kind="cutover",
            title=f"Final Cutover: Promote {opts.output_dir}/ to active web root",
            status="pending",
            files=[f"{opts.output_dir}/package.json", "CUTOVER_MANIFEST.json"],
            depends_on_waves=dep_indices,
            scc_groups=[],
            deprecation_hits=[],
        )


class CustomMigrationStrategy(MigrationStrategy):
    """Custom Migration Mode: user-supplied instructions + uploaded migration docs."""

    def build_context(self, blueprint: MigrationBlueprintConfig) -> StrategyContext:
        is_web = blueprint.frontend_options is not None or any(
            kw in (blueprint.custom_instructions or "").lower()
            for kw in ("react", "next", "vite", "typescript", "html", "css", "node")
        )
        instructions = blueprint.custom_instructions or "Follow uploaded custom migration guide."
        guidelines = (
            "CUSTOM MIGRATION MODE RULES:\n"
            f"User Instructions: {instructions}\n"
            "1. Stay strictly within active wave file boundaries.\n"
            "2. Do not delete tests or introduce analyzer suppression comments.\n"
            "3. Verify all configured build, lint, and test gates pass cleanly."
        )
        return StrategyContext(
            track="custom",
            ruleset_id=blueprint.preset_id or "custom-ruleset",
            skill_slugs=[],
            sandbox_kind="node22-pw" if is_web else "py312",
            target_output_dir=(
                blueprint.frontend_options.output_dir if blueprint.frontend_options else None
            ),
            supports_cutover=bool(
                blueprint.frontend_options and blueprint.frontend_options.include_cutover_wave
            ),
            cag_style_guidelines=guidelines,
        )

    def build_cutover_wave(
        self,
        *,
        blueprint: MigrationBlueprintConfig,
        existing_waves: list[DependencyWave],
    ) -> DependencyWave | None:
        if blueprint.frontend_options and blueprint.frontend_options.include_cutover_wave:
            return FrontendModernizationStrategy().build_cutover_wave(
                blueprint=blueprint,
                existing_waves=existing_waves,
            )
        return None


def generate_strangler_fig_proxy_config(
    opts: FrontendTargetOptions,
    *,
    migrated_routes: list[str] | None = None,
    legacy_origin: str = "http://legacy-app:8080",
) -> tuple[str, str]:
    """Deterministically generate a Strangler-Fig proxy config (Next.js rewrites or Vite proxy).

    Routes already-migrated paths to the modernized app while forwarding all other paths
    to `legacy_origin` for safe incremental rollout on 500-1,000 file repositories.
    Returns `(relative_file_path, file_contents)`.
    """
    out = opts.output_dir.rstrip("/")
    routes = sorted(set(migrated_routes or ["/"]))
    routes_comment = ", ".join(routes[:10])

    if opts.framework.startswith("nextjs"):
        ext = "ts" if opts.language == "ts" else "mjs"
        file_path = f"{out}/next.config.{ext}"
        type_ann = ": import('next').NextConfig" if ext == "ts" else ""
        content = (
            f"// Auto-generated Strangler-Fig Proxy (migrated routes: {routes_comment})\n"
            f"const nextConfig{type_ann} = {{\n"
            "  async rewrites() {\n"
            "    return {\n"
            "      fallback: [\n"
            "        {\n"
            '          source: "/:path*",\n'
            f'          destination: "{legacy_origin}/:path*",\n'
            "        },\n"
            "      ],\n"
            "    };\n"
            "  },\n"
            "};\n"
            "export default nextConfig;\n"
        )
        return file_path, content

    ext = "ts" if opts.language == "ts" else "js"
    file_path = f"{out}/vite.config.{ext}"
    bypass_list = ", ".join(f'"{r}"' for r in routes)
    content = (
        f"// Auto-generated Strangler-Fig Vite Proxy (migrated routes: {routes_comment})\n"
        'import { defineConfig } from "vite";\n'
        'import react from "@vitejs/plugin-react";\n\n'
        f"const MIGRATED_ROUTES = new Set([{bypass_list}]);\n\n"
        "export default defineConfig({\n"
        "  plugins: [react()],\n"
        "  server: {\n"
        "    proxy: {\n"
        '      "/": {\n'
        f'        target: "{legacy_origin}",\n'
        "        changeOrigin: true,\n"
        "        bypass(req) {\n"
        '          const urlPath = (req.url || "/").split("?")[0];\n'
        "          if (MIGRATED_ROUTES.has(urlPath) || urlPath.startsWith(\"/src/\") || urlPath.startsWith(\"/@\")) {\n"
        "            return req.url;\n"
        "          }\n"
        "          return undefined;\n"
        "        },\n"
        "      },\n"
        "    },\n"
        "  },\n"
        "});\n"
    )
    return file_path, content


def resolve_strategy(blueprint: MigrationBlueprintConfig) -> MigrationStrategy:
    """Factory returning the appropriate MigrationStrategy for a blueprint."""
    if blueprint.track == "framework_modernization":
        return FrontendModernizationStrategy()
    if blueprint.track == "custom":
        return CustomMigrationStrategy()
    return InPlaceUpgradeStrategy()
