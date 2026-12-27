import type { AguiEvent } from "./agui-events";
import type {
  MigrationRunDetail,
  ProviderAvailability,
  ScenarioDescriptor,
} from "./api-types";

/**
 * Built-in catalog & rich offline demo fixtures matching DESIGN.md Section 7.
 * Used when the FastAPI backend is offline or when exploring Demo Scenarios directly.
 */

export const DEFAULT_PROVIDERS: ProviderAvailability[] = [
  {
    provider: "ollama",
    display_name: "Local Ollama",
    available: true,
    is_local: true,
    status_note: "Zero-key local runtime · 768d embeddings pinned",
    default_fast_model: "qwen2.5:7b",
    default_coding_model: "qwen2.5-coder:14b",
    models: [
      {
        id: "qwen2.5:7b",
        label: "Qwen 2.5 7B (Fast)",
        tier: "fast",
        input_cost_per_1m_usd: 0,
        output_cost_per_1m_usd: 0,
        context_window: 32768,
        supports_prompt_caching: true,
      },
      {
        id: "qwen2.5:3b",
        label: "Qwen 2.5 3B (Lite Fast)",
        tier: "fast",
        input_cost_per_1m_usd: 0,
        output_cost_per_1m_usd: 0,
        context_window: 32768,
        supports_prompt_caching: true,
      },
      {
        id: "qwen2.5-coder:14b",
        label: "Qwen 2.5 Coder 14B",
        tier: "coding",
        input_cost_per_1m_usd: 0,
        output_cost_per_1m_usd: 0,
        context_window: 32768,
        supports_prompt_caching: true,
      },
      {
        id: "qwen2.5-coder:7b",
        label: "Qwen 2.5 Coder 7B (Lite)",
        tier: "coding",
        input_cost_per_1m_usd: 0,
        output_cost_per_1m_usd: 0,
        context_window: 32768,
        supports_prompt_caching: true,
      },
    ],
  },
  {
    provider: "anthropic",
    display_name: "Anthropic Claude",
    available: true,
    is_local: false,
    status_note: "Server-side configured · Ephemeral prompt cache",
    default_fast_model: "claude-3-5-haiku-latest",
    default_coding_model: "claude-sonnet-4-20250514",
    models: [
      {
        id: "claude-3-5-haiku-latest",
        label: "Claude 3.5 Haiku",
        tier: "fast",
        input_cost_per_1m_usd: 0.8,
        output_cost_per_1m_usd: 4.0,
        context_window: 200000,
        supports_prompt_caching: true,
      },
      {
        id: "claude-sonnet-4-20250514",
        label: "Claude Sonnet 4",
        tier: "coding",
        input_cost_per_1m_usd: 3.0,
        output_cost_per_1m_usd: 15.0,
        context_window: 200000,
        supports_prompt_caching: true,
      },
    ],
  },
  {
    provider: "openai",
    display_name: "OpenAI",
    available: true,
    is_local: false,
    status_note: "Server-side configured · Automatic prefix cache",
    default_fast_model: "gpt-4o-mini",
    default_coding_model: "gpt-4.1",
    models: [
      {
        id: "gpt-4o-mini",
        label: "GPT-4o Mini",
        tier: "fast",
        input_cost_per_1m_usd: 0.15,
        output_cost_per_1m_usd: 0.6,
        context_window: 128000,
        supports_prompt_caching: true,
      },
      {
        id: "gpt-4.1",
        label: "GPT-4.1",
        tier: "coding",
        input_cost_per_1m_usd: 2.0,
        output_cost_per_1m_usd: 8.0,
        context_window: 128000,
        supports_prompt_caching: true,
      },
    ],
  },
  {
    provider: "openai_compatible",
    display_name: "OpenAI-Compatible",
    available: false,
    is_local: false,
    status_note: "Not configured on server (OpenRouter / vLLM / Together)",
    default_fast_model: "qwen/qwen-2.5-72b-instruct",
    default_coding_model: "deepseek/deepseek-coder",
    models: [
      {
        id: "qwen/qwen-2.5-72b-instruct",
        label: "Qwen 2.5 72B Instruct",
        tier: "both",
        input_cost_per_1m_usd: 0.4,
        output_cost_per_1m_usd: 0.4,
        context_window: 131072,
        supports_prompt_caching: false,
      },
      {
        id: "deepseek/deepseek-coder",
        label: "DeepSeek Coder",
        tier: "coding",
        input_cost_per_1m_usd: 0.27,
        output_cost_per_1m_usd: 1.1,
        context_window: 128000,
        supports_prompt_caching: false,
      },
    ],
  },
];

export const DEMO_SCENARIOS: ScenarioDescriptor[] = [
  {
    id: "scenario-01",
    code: "01",
    title: "Pydantic V1 → V2",
    description:
      "ConfigDict, @field_validator/@model_validator, .model_dump() & .model_validate() across shared schemas and services.",
    track: "in_place_upgrade",
    category: "track_a_python",
    preset_id: "pydantic-v1-to-v2",
    repo_path: "demo_env/target_repo_python",
    branch: "scenario/01-pydantic-v1-to-v2",
    languages: ["python"],
    expected_waves: 3,
    recommended_clearance: "internal",
  },
  {
    id: "scenario-02",
    code: "02",
    title: "SQLAlchemy 1.4 → 2.0",
    description:
      "Migrate legacy session.query() and declarative_base() to select(), DeclarativeBase, and Mapped[] annotations.",
    track: "in_place_upgrade",
    category: "track_a_python",
    preset_id: "sqlalchemy-14-to-20",
    repo_path: "demo_env/target_repo_python",
    branch: "scenario/02-sqlalchemy-14-to-20",
    languages: ["python"],
    expected_waves: 3,
    recommended_clearance: "internal",
  },
  {
    id: "scenario-03",
    code: "03",
    title: "FastAPI Lifespan",
    description:
      "Replace deprecated @app.on_event startup/shutdown hooks with asynccontextmanager lifespan and updated response_model.",
    track: "in_place_upgrade",
    category: "track_a_python",
    preset_id: "fastapi-lifespan",
    repo_path: "demo_env/target_repo_python",
    branch: "scenario/03-fastapi-lifespan",
    languages: ["python"],
    expected_waves: 2,
    recommended_clearance: "public",
  },
  {
    id: "scenario-04",
    code: "04",
    title: "Datetime UTC Migration",
    description:
      "Upgrade datetime.utcnow() and utcfromtimestamp() to timezone-aware datetime.now(UTC) preserving ISO comparisons.",
    track: "in_place_upgrade",
    category: "track_a_python",
    preset_id: "datetime-utc",
    repo_path: "demo_env/target_repo_python",
    branch: "scenario/04-datetime-utc",
    languages: ["python"],
    expected_waves: 2,
    recommended_clearance: "public",
  },
  {
    id: "scenario-05",
    code: "05",
    title: "Python 3.12 Typing & importlib",
    description:
      "PEP 604/585 modern typing syntax and importlib.metadata replacement for pkg_resources under strict ty.",
    track: "in_place_upgrade",
    category: "track_a_python",
    preset_id: "typing-py312",
    repo_path: "demo_env/target_repo_python",
    branch: "scenario/05-typing-py312",
    languages: ["python"],
    expected_waves: 2,
    recommended_clearance: "public",
  },
  {
    id: "scenario-06",
    code: "06",
    title: "Multi-Hop Schema Cascade (SCC)",
    description:
      "Shared schema rename cascading across 3 interdependent Python services with cyclic import SCC condensation.",
    track: "in_place_upgrade",
    category: "track_a_python",
    preset_id: "multihop-cascade",
    repo_path: "demo_env/target_repo_python",
    branch: "scenario/06-multihop-cascade",
    languages: ["python"],
    expected_waves: 3,
    recommended_clearance: "internal",
  },
  {
    id: "scenario-07",
    code: "07",
    title: "Security: RLS + PII + Cloud Guard",
    description:
      "Restricted internal SDK migration with PII scrubbing, prompt-injection neutralization, and Local Ollama cloud block.",
    track: "in_place_upgrade",
    category: "track_a_python",
    preset_id: "pydantic-v1-to-v2",
    repo_path: "demo_env/target_repo_python",
    branch: "scenario/07-security-rls-pii-cloud-guard",
    languages: ["python"],
    expected_waves: 2,
    recommended_clearance: "restricted",
    security_scenario: true,
  },
  {
    id: "scenario-08",
    code: "08",
    title: "Storefront HTML/CSS/JS → React + Vite",
    description:
      "Multi-page Vanilla HTML/CSS/JS storefront modernized side-by-side into React + Vite + TS + Tailwind across 4 waves + optional Cutover.",
    track: "framework_modernization",
    category: "track_b_web",
    preset_id: "html-to-react-vite",
    repo_path: "demo_env/target_repo_web",
    branch: "scenario/08-html-css-js-to-react-vite",
    languages: ["html", "css", "js", "ts", "tsx"],
    expected_waves: 5,
    recommended_clearance: "public",
    default_frontend_options: {
      framework: "react_vite",
      language: "ts",
      styling: "tailwind",
      state_lib: "context",
      output_dir: "modernized",
      include_cutover_wave: true,
    },
  },
  {
    id: "scenario-09",
    code: "09",
    title: "Catalog HTML/CSS/JS → Next.js App Router",
    description:
      "Multi-page catalog & dynamic query routes modernized into Next.js App Router + TS + CSS Modules with Server/Client boundaries.",
    track: "framework_modernization",
    category: "track_b_web",
    preset_id: "html-to-nextjs-app",
    repo_path: "demo_env/target_repo_web",
    branch: "scenario/09-html-css-js-to-nextjs-app",
    languages: ["html", "css", "js", "ts", "tsx"],
    expected_waves: 4,
    recommended_clearance: "public",
    default_frontend_options: {
      framework: "nextjs_app",
      language: "ts",
      styling: "css_modules",
      state_lib: "context",
      output_dir: "modernized",
      include_cutover_wave: false,
    },
  },
  {
    id: "scenario-10",
    code: "10",
    title: "jQuery Dashboard → React + Zustand",
    description:
      "Legacy imperative DOM/jQuery admin dashboard ($.ajax, inline onclick=, global var) extracted into typed React + Zustand store.",
    track: "framework_modernization",
    category: "track_b_web",
    preset_id: "jquery-to-react-zustand",
    repo_path: "demo_env/target_repo_web",
    branch: "scenario/10-jquery-dom-to-react-zustand",
    languages: ["html", "css", "js", "ts", "tsx"],
    expected_waves: 4,
    recommended_clearance: "internal",
    default_frontend_options: {
      framework: "react_vite",
      language: "ts",
      styling: "tailwind",
      state_lib: "zustand",
      output_dir: "modernized",
      include_cutover_wave: false,
    },
  },
];

function svgDataUrl(svg: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg.trim())}`;
}

const LEGACY_DESKTOP_SVG = svgDataUrl(`
<svg xmlns="http://www.w3.org/2000/svg" width="720" height="440" viewBox="0 0 720 440">
  <rect width="720" height="440" fill="#f8fafc"/>
  <rect width="720" height="52" fill="#0f172a"/>
  <text x="24" y="32" fill="#f8fafc" font-family="system-ui,sans-serif" font-size="15" font-weight="700">ForgeStore (Legacy HTML/JS)</text>
  <text x="520" y="31" fill="#94a3b8" font-family="system-ui,sans-serif" font-size="12">Products   Cart (2)</text>
  <rect x="24" y="72" width="672" height="72" rx="6" fill="#e2e8f0"/>
  <text x="42" y="104" fill="#0f172a" font-family="system-ui,sans-serif" font-size="18" font-weight="700">Developer Hardware Catalog</text>
  <text x="42" y="126" fill="#475569" font-family="system-ui,sans-serif" font-size="12">Served via index.html + app.js + styles.css</text>
  <rect x="24" y="164" width="212" height="240" rx="6" fill="#ffffff" stroke="#cbd5e1"/>
  <rect x="40" y="180" width="180" height="96" rx="4" fill="#cbd5e1"/>
  <text x="40" y="302" fill="#0f172a" font-family="system-ui,sans-serif" font-size="14" font-weight="600">Mechanical Keypad</text>
  <text x="40" y="324" fill="#475569" font-family="system-ui,sans-serif" font-size="12">$129.00</text>
  <rect x="40" y="346" width="180" height="34" rx="4" fill="#2563eb"/>
  <text x="92" y="368" fill="#ffffff" font-family="system-ui,sans-serif" font-size="12" font-weight="600">Add to Cart</text>
  <rect x="254" y="164" width="212" height="240" rx="6" fill="#ffffff" stroke="#cbd5e1"/>
  <rect x="270" y="180" width="180" height="96" rx="4" fill="#cbd5e1"/>
  <text x="270" y="302" fill="#0f172a" font-family="system-ui,sans-serif" font-size="14" font-weight="600">USB-C Logic Probe</text>
  <text x="270" y="324" fill="#475569" font-family="system-ui,sans-serif" font-size="12">$89.00</text>
  <rect x="270" y="346" width="180" height="34" rx="4" fill="#2563eb"/>
  <text x="322" y="368" fill="#ffffff" font-family="system-ui,sans-serif" font-size="12" font-weight="600">Add to Cart</text>
  <rect x="484" y="164" width="212" height="240" rx="6" fill="#ffffff" stroke="#cbd5e1"/>
  <rect x="500" y="180" width="180" height="96" rx="4" fill="#cbd5e1"/>
  <text x="500" y="302" fill="#0f172a" font-family="system-ui,sans-serif" font-size="14" font-weight="600">NVMe Enclosure</text>
  <text x="500" y="324" fill="#475569" font-family="system-ui,sans-serif" font-size="12">$54.00</text>
  <rect x="500" y="346" width="180" height="34" rx="4" fill="#2563eb"/>
  <text x="552" y="368" fill="#ffffff" font-family="system-ui,sans-serif" font-size="12" font-weight="600">Add to Cart</text>
</svg>
`);

const MIGRATED_DESKTOP_SVG = svgDataUrl(`
<svg xmlns="http://www.w3.org/2000/svg" width="720" height="440" viewBox="0 0 720 440">
  <rect width="720" height="440" fill="#f8fafc"/>
  <rect width="720" height="52" fill="#0f172a"/>
  <text x="24" y="32" fill="#f8fafc" font-family="system-ui,sans-serif" font-size="15" font-weight="700">ForgeStore (React + Vite + TS)</text>
  <text x="518" y="31" fill="#a5b4fc" font-family="system-ui,sans-serif" font-size="12">Products   Cart (2)</text>
  <rect x="24" y="72" width="672" height="72" rx="8" fill="#e2e8f0"/>
  <text x="42" y="104" fill="#0f172a" font-family="system-ui,sans-serif" font-size="18" font-weight="700">Developer Hardware Catalog</text>
  <text x="42" y="126" fill="#475569" font-family="system-ui,sans-serif" font-size="12">Rendered via modernized/src/pages/HomePage.tsx + CartContext</text>
  <rect x="24" y="164" width="212" height="240" rx="8" fill="#ffffff" stroke="#cbd5e1"/>
  <rect x="40" y="180" width="180" height="96" rx="6" fill="#cbd5e1"/>
  <text x="40" y="302" fill="#0f172a" font-family="system-ui,sans-serif" font-size="14" font-weight="600">Mechanical Keypad</text>
  <text x="40" y="324" fill="#475569" font-family="system-ui,sans-serif" font-size="12">$129.00</text>
  <rect x="40" y="346" width="180" height="34" rx="6" fill="#2563eb"/>
  <text x="92" y="368" fill="#ffffff" font-family="system-ui,sans-serif" font-size="12" font-weight="600">Add to Cart</text>
  <rect x="254" y="164" width="212" height="240" rx="8" fill="#ffffff" stroke="#cbd5e1"/>
  <rect x="270" y="180" width="180" height="96" rx="6" fill="#cbd5e1"/>
  <text x="270" y="302" fill="#0f172a" font-family="system-ui,sans-serif" font-size="14" font-weight="600">USB-C Logic Probe</text>
  <text x="270" y="324" fill="#475569" font-family="system-ui,sans-serif" font-size="12">$89.00</text>
  <rect x="270" y="346" width="180" height="34" rx="6" fill="#2563eb"/>
  <text x="322" y="368" fill="#ffffff" font-family="system-ui,sans-serif" font-size="12" font-weight="600">Add to Cart</text>
  <rect x="484" y="164" width="212" height="240" rx="8" fill="#ffffff" stroke="#cbd5e1"/>
  <rect x="500" y="180" width="180" height="96" rx="6" fill="#cbd5e1"/>
  <text x="500" y="302" fill="#0f172a" font-family="system-ui,sans-serif" font-size="14" font-weight="600">NVMe Enclosure</text>
  <text x="500" y="324" fill="#475569" font-family="system-ui,sans-serif" font-size="12">$54.00</text>
  <rect x="500" y="346" width="180" height="34" rx="6" fill="#2563eb"/>
  <text x="552" y="368" fill="#ffffff" font-family="system-ui,sans-serif" font-size="12" font-weight="600">Add to Cart</text>
</svg>
`);

const LEGACY_MOBILE_SVG = svgDataUrl(`
<svg xmlns="http://www.w3.org/2000/svg" width="320" height="460" viewBox="0 0 320 460">
  <rect width="320" height="460" fill="#f8fafc"/>
  <rect width="320" height="48" fill="#0f172a"/>
  <text x="16" y="30" fill="#f8fafc" font-family="system-ui,sans-serif" font-size="14" font-weight="700">ForgeStore</text>
  <text x="244" y="30" fill="#94a3b8" font-family="system-ui,sans-serif" font-size="12">Cart (2)</text>
  <rect x="16" y="64" width="288" height="176" rx="6" fill="#ffffff" stroke="#cbd5e1"/>
  <rect x="30" y="78" width="260" height="72" rx="4" fill="#cbd5e1"/>
  <text x="30" y="172" fill="#0f172a" font-family="system-ui,sans-serif" font-size="14" font-weight="600">Mechanical Keypad · $129</text>
  <rect x="30" y="190" width="260" height="34" rx="4" fill="#2563eb"/>
  <text x="122" y="212" fill="#ffffff" font-family="system-ui,sans-serif" font-size="12" font-weight="600">Add to Cart</text>
  <rect x="16" y="256" width="288" height="176" rx="6" fill="#ffffff" stroke="#cbd5e1"/>
  <rect x="30" y="270" width="260" height="72" rx="4" fill="#cbd5e1"/>
  <text x="30" y="364" fill="#0f172a" font-family="system-ui,sans-serif" font-size="14" font-weight="600">USB-C Logic Probe · $89</text>
  <rect x="30" y="382" width="260" height="34" rx="4" fill="#2563eb"/>
  <text x="122" y="404" fill="#ffffff" font-family="system-ui,sans-serif" font-size="12" font-weight="600">Add to Cart</text>
</svg>
`);

const MIGRATED_MOBILE_SVG = svgDataUrl(`
<svg xmlns="http://www.w3.org/2000/svg" width="320" height="460" viewBox="0 0 320 460">
  <rect width="320" height="460" fill="#f8fafc"/>
  <rect width="320" height="48" fill="#0f172a"/>
  <text x="16" y="30" fill="#f8fafc" font-family="system-ui,sans-serif" font-size="14" font-weight="700">ForgeStore</text>
  <text x="244" y="30" fill="#a5b4fc" font-family="system-ui,sans-serif" font-size="12">Cart (2)</text>
  <rect x="16" y="64" width="288" height="176" rx="8" fill="#ffffff" stroke="#cbd5e1"/>
  <rect x="30" y="78" width="260" height="72" rx="6" fill="#cbd5e1"/>
  <text x="30" y="172" fill="#0f172a" font-family="system-ui,sans-serif" font-size="14" font-weight="600">Mechanical Keypad · $129</text>
  <rect x="30" y="190" width="260" height="34" rx="6" fill="#2563eb"/>
  <text x="122" y="212" fill="#ffffff" font-family="system-ui,sans-serif" font-size="12" font-weight="600">Add to Cart</text>
  <rect x="16" y="256" width="288" height="176" rx="8" fill="#ffffff" stroke="#cbd5e1"/>
  <rect x="30" y="270" width="260" height="72" rx="6" fill="#cbd5e1"/>
  <text x="30" y="364" fill="#0f172a" font-family="system-ui,sans-serif" font-size="14" font-weight="600">USB-C Logic Probe · $89</text>
  <rect x="30" y="382" width="260" height="34" rx="6" fill="#2563eb"/>
  <text x="122" y="404" fill="#ffffff" font-family="system-ui,sans-serif" font-size="12" font-weight="600">Add to Cart</text>
</svg>
`);

export const DEMO_RUN_TRACK_B: MigrationRunDetail = {
  migration_id: "run-web-storefront-08",
  title: "Scenario 08 · Storefront HTML/CSS/JS → React + Vite + TS",
  status: "awaiting_hitl",
  created_at: "2026-12-27T14:20:00Z",
  persona: { tenant_id: "platform-eng", clearance: "public" },
  restricted_fallback_applied: false,
  spec: {
    migration_id: "run-web-storefront-08",
    target: {
      source_type: "demo_scenario",
      scenario_id: "scenario-08",
      local_path: "demo_env/target_repo_web",
      git_url: null,
      base_ref: "scenario/08-html-css-js-to-react-vite",
    },
    blueprint: {
      track: "framework_modernization",
      preset_id: "html-to-react-vite",
      frontend_options: {
        framework: "react_vite",
        language: "ts",
        styling: "tailwind",
        state_lib: "context",
        output_dir: "modernized",
        include_cutover_wave: true,
      },
      custom_instructions: null,
      uploaded_doc_ids: [],
    },
    routing: {
      fast_provider: "ollama",
      fast_model: "qwen2.5:7b",
      coding_provider: "anthropic",
      coding_model: "claude-sonnet-4-20250514",
      max_run_budget_usd: 2.5,
      allow_cloud_override_on_restricted: false,
    },
    max_files_per_wave: 4,
    strict_typecheck: true,
  },
  effective_routing: {
    fast_provider: "ollama",
    fast_model: "qwen2.5:7b",
    coding_provider: "anthropic",
    coding_model: "claude-sonnet-4-20250514",
    max_run_budget_usd: 2.5,
    allow_cloud_override_on_restricted: false,
  },
  total_cost_usd: 0.29,
  total_ast_hits_initial: 18,
  total_ast_hits_remaining: 4,
  detected_vendor_libs: ["jquery", "bootstrap"],
  shared_fragments: [
    {
      fragment_id: "frag-header-nav",
      tag: "header",
      occurrence_count: 3,
      files: ["index.html", "products.html", "cart.html"],
    },
    {
      fragment_id: "frag-site-footer",
      tag: "footer",
      occurrence_count: 3,
      files: ["index.html", "products.html", "cart.html"],
    },
  ],
  active_wave_index: 3,
  waves: [
    {
      wave_index: 1,
      title: "Scaffold & Design Tokens",
      wave_kind: "scaffold",
      status: "verified",
      files: [
        "modernized/package.json",
        "modernized/vite.config.ts",
        "modernized/src/index.css",
      ],
      depends_on_waves: [],
      scc_groups: [],
      commit_sha: "a1b4f90",
      deprecation_hits: [
        {
          id: "w1-1",
          file_path: "index.html",
          language: "html",
          symbol_fqn: "<link rel='stylesheet' href='styles.css'>",
          line_start: 6,
          line_end: 6,
          rule_id: "web-legacy-stylesheet-link",
          matched_snippet: `<link rel="stylesheet" href="./styles.css" />`,
          replacement_hint: "Import Tailwind v4 & CSS tokens in modernized/src/index.css",
          wave_index: 1,
        },
        {
          id: "w1-2",
          file_path: "styles.css",
          language: "css",
          symbol_fqn: ":root --brand-primary",
          line_start: 1,
          line_end: 12,
          rule_id: "web-css-token-extract",
          matched_snippet: `--brand-primary: #2563eb; --surface-bg: #f8fafc;`,
          replacement_hint: "Map CSS variables into Tailwind @theme tokens",
          wave_index: 1,
        },
      ],
      verification: {
        wave_index: 1,
        track: "framework_modernization",
        baseline_checked: true,
        remaining_ast_violations: 0,
        static_checks_passed: true,
        static_checks_summary: "tsc --noEmit · eslint · vite build (0 errors)",
        tests_passed: true,
        tests_summary: "Playwright legacy baseline captured (6/6)",
        zero_console_errors: true,
        no_new_suppressions: true,
        screenshot_pairs: [],
        wave_cost_usd: 0.06,
        degraded_mode: false,
        git_diff: `--- a/styles.css
+++ b/modernized/src/index.css
@@ -1,6 +1,11 @@
-:root {
-  --brand-primary: #2563eb;
-  --surface-bg: #f8fafc;
-  --text-main: #0f172a;
-}
+@import "tailwindcss";
+
+@theme {
+  --color-brand-primary: #2563eb;
+  --color-surface-bg: #f8fafc;
+  --color-text-main: #0f172a;
+}
+
+body {
+  @apply bg-surface-bg text-text-main antialiased;
+}`,
      },
    },
    {
      wave_index: 2,
      title: "Shared State & Cart Logic",
      wave_kind: "logic_state",
      status: "verified",
      domain_id: "checkout",
      parallel_group: 1,
      is_milestone: false,
      scoped_routes: ["/cart"],
      files: [
        "modernized/src/context/CartContext.tsx",
        "modernized/src/hooks/useProducts.ts",
      ],
      depends_on_waves: [1],
      scc_groups: [["app.js", "cart.js"]],
      commit_sha: "d92c11a",
      deprecation_hits: [
        {
          id: "w2-1",
          file_path: "cart.js",
          language: "js",
          symbol_fqn: "var cartItems",
          line_start: 3,
          line_end: 3,
          rule_id: "web-global-var-state",
          matched_snippet: `var cartItems = JSON.parse(localStorage.getItem("cart") || "[]");`,
          replacement_hint: "Encapsulate typed CartItem[] in CartContext with useState",
          wave_index: 2,
        },
        {
          id: "w2-2",
          file_path: "cart.js",
          language: "js",
          symbol_fqn: "document.getElementById('cart-count')",
          line_start: 19,
          line_end: 21,
          rule_id: "web-raw-dom-mutation",
          matched_snippet: `document.getElementById("cart-count").innerHTML = cartItems.length;`,
          replacement_hint: "Derive cart count declaratively via useCart() hook",
          wave_index: 2,
        },
        {
          id: "w2-3",
          file_path: "app.js",
          language: "js",
          symbol_fqn: "window.addToCart",
          line_start: 34,
          line_end: 39,
          rule_id: "web-global-window-handler",
          matched_snippet: `window.addToCart = function(sku) { cartItems.push(sku); renderCart(); };`,
          replacement_hint: "Expose typed addItem(product) action on CartContext",
          wave_index: 2,
        },
      ],
      verification: {
        wave_index: 2,
        track: "framework_modernization",
        baseline_checked: true,
        remaining_ast_violations: 0,
        static_checks_passed: true,
        static_checks_summary: "tsc --noEmit · eslint · vite build · ast-grep==0",
        tests_passed: true,
        tests_summary: "Unit + CartContext persistence tests (8/8)",
        zero_console_errors: true,
        no_new_suppressions: true,
        screenshot_pairs: [],
        wave_cost_usd: 0.1,
        degraded_mode: false,
        git_diff: `--- a/cart.js
+++ b/modernized/src/context/CartContext.tsx
@@ -1,14 +1,28 @@
-var cartItems = JSON.parse(localStorage.getItem("cart") || "[]");
-
-function addToCart(product) {
-  cartItems.push(product);
-  localStorage.setItem("cart", JSON.stringify(cartItems));
-  document.getElementById("cart-count").innerHTML = cartItems.length;
-}
+import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
+
+export interface CartItem {
+  sku: string;
+  name: string;
+  price: number;
+  qty: number;
+}
+
+interface CartContextValue {
+  items: CartItem[];
+  totalCount: number;
+  addItem: (item: Omit<CartItem, "qty">) => void;
+}
+
+const CartContext = createContext<CartContextValue | null>(null);
+
+export function CartProvider({ children }: { children: ReactNode }) {
+  const [items, setItems] = useState<CartItem[]>(() => {
+    const saved = localStorage.getItem("cart");
+    return saved ? (JSON.parse(saved) as CartItem[]) : [];
+  });
+  useEffect(() => {
+    localStorage.setItem("cart", JSON.stringify(items));
+  }, [items]);
+  const addItem = (item: Omit<CartItem, "qty">) =>
+    setItems((prev) => [...prev, { ...item, qty: 1 }]);
+  const totalCount = items.reduce((sum, i) => sum + i.qty, 0);
+  return (
+    <CartContext.Provider value={{ items, totalCount, addItem }}>
+      {children}
+    </CartContext.Provider>
+  );
+}`,
      },
    },
    {
      wave_index: 3,
      title: "Reusable UI Components",
      wave_kind: "components",
      status: "awaiting_hitl",
      domain_id: "catalog",
      parallel_group: 1,
      is_milestone: true,
      scoped_routes: ["/products"],
      files: [
        "modernized/src/components/Navbar.tsx",
        "modernized/src/components/ProductCard.tsx",
        "modernized/src/components/CartDrawer.tsx",
      ],
      depends_on_waves: [2],
      scc_groups: [],
      deprecation_hits: [
        {
          id: "w3-1",
          file_path: "products.html",
          language: "html",
          symbol_fqn: "button[onclick='addToCart(...)']",
          line_start: 42,
          line_end: 42,
          rule_id: "web-inline-onclick-handler",
          matched_snippet: `<button onclick="addToCart('KP-01')">Add to Cart</button>`,
          replacement_hint: "Replace inline onclick with React onClick={() => addItem(product)}",
          wave_index: 3,
        },
        {
          id: "w3-2",
          file_path: "app.js",
          language: "js",
          symbol_fqn: "grid.innerHTML += ...",
          line_start: 61,
          line_end: 69,
          rule_id: "web-raw-innerhtml-sink",
          matched_snippet: `productGrid.innerHTML += '<div class="card">' + p.name + '</div>';`,
          replacement_hint: "Render typed <ProductCard key={p.sku} product={p} /> JSX component",
          wave_index: 3,
        },
      ],
      verification: {
        wave_index: 3,
        track: "framework_modernization",
        baseline_checked: true,
        remaining_ast_violations: 0,
        static_checks_passed: true,
        static_checks_summary:
          "tsc --noEmit · eslint · vite build · 0 raw DOM leaks",
        tests_passed: true,
        tests_summary: "Playwright E2E parity 6/6 · 0 console errors",
        zero_console_errors: true,
        no_new_suppressions: true,
        wave_cost_usd: 0.13,
        degraded_mode: false,
        screenshot_pairs: [
          {
            route: "/products",
            viewport: "desktop",
            legacy_url: LEGACY_DESKTOP_SVG,
            migrated_url: MIGRATED_DESKTOP_SVG,
            visual_diff_score: 0.018,
            advisory_status: "pass",
            playwright_passed: true,
            console_errors: 0,
            hydration_errors: 0,
          },
          {
            route: "/products",
            viewport: "mobile",
            legacy_url: LEGACY_MOBILE_SVG,
            migrated_url: MIGRATED_MOBILE_SVG,
            visual_diff_score: 0.024,
            advisory_status: "pass",
            playwright_passed: true,
            console_errors: 0,
            hydration_errors: 0,
          },
        ],
        git_diff: `--- a/products.html
+++ b/modernized/src/components/ProductCard.tsx
@@ -38,9 +38,24 @@
-<div class="card" id="card-kp01">
-  <h3>Mechanical Keypad</h3>
-  <p>$129.00</p>
-  <button onclick="addToCart('KP-01')">Add to Cart</button>
-</div>
+import { useCart } from "../context/CartContext";
+
+export interface Product {
+  sku: string;
+  name: string;
+  price: number;
+}
+
+export function ProductCard({ product }: { product: Product }) {
+  const { addItem } = useCart();
+
+  return (
+    <article className="rounded-lg border border-slate-200 bg-white p-4 shadow-xs">
+      <h3 className="text-sm font-semibold text-slate-900">{product.name}</h3>
+      <p className="mt-1 text-xs text-slate-600">\${product.price.toFixed(2)}</p>
+      <button
+        type="button"
+        onClick={() => addItem(product)}
+        className="mt-4 w-full rounded-md bg-brand-primary px-3 py-2 text-xs font-medium text-white"
+      >
+        Add to Cart
+      </button>
+    </article>
+  );
+}`,
      },
    },
    {
      wave_index: 4,
      title: "Pages & Client Routes",
      wave_kind: "pages_routes",
      status: "pending",
      files: [
        "modernized/src/pages/HomePage.tsx",
        "modernized/src/pages/ProductsPage.tsx",
        "modernized/src/pages/CartPage.tsx",
      ],
      depends_on_waves: [3],
      scc_groups: [],
      deprecation_hits: [
        {
          id: "w4-1",
          file_path: "cart.html",
          language: "html",
          symbol_fqn: "<script src='cart.js'>",
          line_start: 58,
          line_end: 58,
          rule_id: "web-legacy-script-tag",
          matched_snippet: `<script src="./cart.js"></script>`,
          replacement_hint: "Wire CartPage route inside React Router App.tsx",
          wave_index: 4,
        },
        {
          id: "w4-2",
          file_path: "index.html",
          language: "html",
          symbol_fqn: "<a href='products.html'>",
          line_start: 14,
          line_end: 14,
          rule_id: "web-legacy-mpa-link",
          matched_snippet: `<a href="products.html">Browse Products</a>`,
          replacement_hint: "Replace full-page anchor with <Link to='/products'>",
          wave_index: 4,
        },
      ],
      verification: null,
    },
    {
      wave_index: 5,
      title: "Final Cutover Wave",
      wave_kind: "cutover",
      status: "pending",
      files: ["package.json", "index.html", "src/main.tsx"],
      depends_on_waves: [4],
      scc_groups: [],
      deprecation_hits: [],
      verification: null,
    },
  ],
};

export const DEMO_RUN_TRACK_A: MigrationRunDetail = {
  migration_id: "run-py-pydantic-01",
  title: "Scenario 01 · Pydantic V1 → V2 In-Place Upgrade",
  status: "awaiting_hitl",
  created_at: "2026-12-27T14:05:00Z",
  persona: { tenant_id: "platform-eng", clearance: "internal" },
  restricted_fallback_applied: false,
  spec: {
    migration_id: "run-py-pydantic-01",
    target: {
      source_type: "demo_scenario",
      scenario_id: "scenario-01",
      local_path: "demo_env/target_repo_python",
      git_url: null,
      base_ref: "scenario/01-pydantic-v1-to-v2",
    },
    blueprint: {
      track: "in_place_upgrade",
      preset_id: "pydantic-v1-to-v2",
      frontend_options: null,
      custom_instructions: null,
      uploaded_doc_ids: [],
    },
    routing: {
      fast_provider: "ollama",
      fast_model: "qwen2.5:7b",
      coding_provider: "ollama",
      coding_model: "qwen2.5-coder:14b",
      max_run_budget_usd: 1.0,
      allow_cloud_override_on_restricted: false,
    },
    max_files_per_wave: 3,
    strict_typecheck: true,
  },
  effective_routing: {
    fast_provider: "ollama",
    fast_model: "qwen2.5:7b",
    coding_provider: "ollama",
    coding_model: "qwen2.5-coder:14b",
    max_run_budget_usd: 1.0,
    allow_cloud_override_on_restricted: false,
  },
  total_cost_usd: 0.0,
  total_ast_hits_initial: 14,
  total_ast_hits_remaining: 5,
  active_wave_index: 2,
  waves: [
    {
      wave_index: 1,
      title: "Leaf Shared Schemas",
      wave_kind: "in_place",
      status: "verified",
      files: ["shared/schemas.py"],
      depends_on_waves: [],
      scc_groups: [],
      commit_sha: "8f31c0e",
      deprecation_hits: [
        {
          id: "py1-1",
          file_path: "shared/schemas.py",
          language: "python",
          symbol_fqn: "OrderItem.Config",
          line_start: 14,
          line_end: 17,
          rule_id: "pydantic-v1-inner-config",
          matched_snippet: `class Config:\n    orm_mode = True`,
          replacement_hint: "Replace inner Config with model_config = ConfigDict(from_attributes=True)",
          wave_index: 1,
        },
        {
          id: "py1-2",
          file_path: "shared/schemas.py",
          language: "python",
          symbol_fqn: "OrderItem.validate_qty",
          line_start: 20,
          line_end: 24,
          rule_id: "pydantic-v1-validator",
          matched_snippet: `@validator("quantity", pre=True)`,
          replacement_hint: `Use @field_validator("quantity", mode="before") with @classmethod`,
          wave_index: 1,
        },
      ],
      verification: {
        wave_index: 1,
        track: "in_place_upgrade",
        baseline_checked: true,
        remaining_ast_violations: 0,
        static_checks_passed: true,
        static_checks_summary: "ruff check · ty check · ast-grep == 0",
        tests_passed: true,
        tests_summary: "pytest 22/22 passed in py312 offline sandbox",
        zero_console_errors: null,
        no_new_suppressions: true,
        screenshot_pairs: [],
        wave_cost_usd: 0.0,
        degraded_mode: false,
        git_diff: `--- a/shared/schemas.py
+++ b/shared/schemas.py
@@ -1,16 +1,17 @@
-from pydantic import BaseModel, validator
+from pydantic import BaseModel, ConfigDict, field_validator
 
 class OrderItem(BaseModel):
+    model_config = ConfigDict(from_attributes=True)
+
     sku: str
     quantity: int
 
-    class Config:
-        orm_mode = True
-
-    @validator("quantity", pre=True)
-    def validate_qty(cls, v):
+    @field_validator("quantity", mode="before")
+    @classmethod
+    def validate_qty(cls, v: int) -> int:
         if int(v) <= 0:
             raise ValueError("quantity must be positive")
         return int(v)`,
      },
    },
    {
      wave_index: 2,
      title: "Order & Inventory Services",
      wave_kind: "in_place",
      status: "awaiting_hitl",
      files: ["order_service/api.py", "inventory_service/api.py"],
      depends_on_waves: [1],
      scc_groups: [["order_service/api.py", "inventory_service/api.py"]],
      deprecation_hits: [
        {
          id: "py2-1",
          file_path: "order_service/api.py",
          language: "python",
          symbol_fqn: "OrderItem.parse_obj",
          line_start: 28,
          line_end: 28,
          rule_id: "pydantic-v1-parse-obj",
          matched_snippet: `item = OrderItem.parse_obj(payload)`,
          replacement_hint: "Replace .parse_obj(...) with .model_validate(...)",
          wave_index: 2,
        },
        {
          id: "py2-2",
          file_path: "inventory_service/api.py",
          language: "python",
          symbol_fqn: "item.dict()",
          line_start: 41,
          line_end: 41,
          rule_id: "pydantic-v1-dict",
          matched_snippet: `return JSONResponse(item.dict())`,
          replacement_hint: "Replace .dict() with .model_dump()",
          wave_index: 2,
        },
      ],
      verification: {
        wave_index: 2,
        track: "in_place_upgrade",
        baseline_checked: true,
        remaining_ast_violations: 0,
        static_checks_passed: true,
        static_checks_summary: "ruff check · ty check · ast-grep == 0",
        tests_passed: true,
        tests_summary: "pytest 22/22 passed · 0 # type: ignore cheats",
        zero_console_errors: null,
        no_new_suppressions: true,
        screenshot_pairs: [],
        wave_cost_usd: 0.0,
        degraded_mode: false,
        git_diff: `--- a/order_service/api.py
+++ b/order_service/api.py
@@ -25,7 +25,7 @@
 def create_order(payload: dict) -> dict:
-    item = OrderItem.parse_obj(payload)
-    return {"status": "created", "item": item.dict()}
+    item = OrderItem.model_validate(payload)
+    return {"status": "created", "item": item.model_dump()}`,
      },
    },
    {
      wave_index: 3,
      title: "API Gateway Serialization",
      wave_kind: "in_place",
      status: "pending",
      files: ["api_gateway/routes.py"],
      depends_on_waves: [2],
      scc_groups: [],
      deprecation_hits: [
        {
          id: "py3-1",
          file_path: "api_gateway/routes.py",
          language: "python",
          symbol_fqn: "order.json()",
          line_start: 52,
          line_end: 52,
          rule_id: "pydantic-v1-json",
          matched_snippet: `audit_log.write(order.json())`,
          replacement_hint: "Replace .json() with .model_dump_json()",
          wave_index: 3,
        },
      ],
      verification: null,
    },
  ],
};

export const DEMO_RUN_SECURITY_07: MigrationRunDetail = {
  migration_id: "run-sec-restricted-07",
  title: "Scenario 07 · Restricted Clearance & PII Guard",
  status: "awaiting_hitl",
  created_at: "2026-12-27T14:15:00Z",
  persona: { tenant_id: "sec-platform", clearance: "restricted" },
  restricted_fallback_applied: true,
  spec: {
    migration_id: "run-sec-restricted-07",
    target: {
      source_type: "demo_scenario",
      scenario_id: "scenario-07",
      local_path: "demo_env/target_repo_python",
      git_url: null,
      base_ref: "scenario/07-security-rls-pii-cloud-guard",
    },
    blueprint: {
      track: "in_place_upgrade",
      preset_id: "pydantic-v1-to-v2",
      frontend_options: null,
      custom_instructions: null,
      uploaded_doc_ids: [],
    },
    routing: {
      fast_provider: "anthropic",
      fast_model: "claude-3-5-haiku-latest",
      coding_provider: "anthropic",
      coding_model: "claude-sonnet-4-20250514",
      max_run_budget_usd: 1.5,
      allow_cloud_override_on_restricted: false,
    },
    max_files_per_wave: 2,
    strict_typecheck: true,
  },
  effective_routing: {
    fast_provider: "ollama",
    fast_model: "qwen2.5:7b",
    coding_provider: "ollama",
    coding_model: "qwen2.5-coder:14b",
    max_run_budget_usd: 1.5,
    allow_cloud_override_on_restricted: false,
  },
  total_cost_usd: 0.0,
  total_ast_hits_initial: 6,
  total_ast_hits_remaining: 2,
  active_wave_index: 1,
  waves: [
    {
      wave_index: 1,
      title: "Internal Restricted SDK Models",
      wave_kind: "in_place",
      status: "awaiting_hitl",
      files: ["shared/restricted_sdk.py"],
      depends_on_waves: [],
      scc_groups: [],
      deprecation_hits: [
        {
          id: "sec1-1",
          file_path: "shared/restricted_sdk.py",
          language: "python",
          symbol_fqn: "TokenEnvelope.Config",
          line_start: 11,
          line_end: 14,
          rule_id: "pydantic-v1-inner-config",
          matched_snippet: `class Config:\n    allow_mutation = False`,
          replacement_hint: "Replace with model_config = ConfigDict(frozen=True)",
          wave_index: 1,
        },
      ],
      verification: {
        wave_index: 1,
        track: "in_place_upgrade",
        baseline_checked: true,
        remaining_ast_violations: 0,
        static_checks_passed: true,
        static_checks_summary:
          "Cloud blocked (Ollama fallback) · Prompt injection neutralized · ruff/ty clean",
        tests_passed: true,
        tests_summary: "pytest 14/14 passed · 0 PII leaked",
        zero_console_errors: null,
        no_new_suppressions: true,
        screenshot_pairs: [],
        wave_cost_usd: 0.0,
        degraded_mode: false,
        git_diff: `--- a/shared/restricted_sdk.py
+++ b/shared/restricted_sdk.py
@@ -1,12 +1,11 @@
-from pydantic import BaseModel
+from pydantic import BaseModel, ConfigDict
 
 class TokenEnvelope(BaseModel):
+    model_config = ConfigDict(frozen=True)
+
     subject_hash: str
     scope: str
-
-    class Config:
-        allow_mutation = False`,
      },
    },
    {
      wave_index: 2,
      title: "Audit Service Callers",
      wave_kind: "in_place",
      status: "pending",
      files: ["order_service/audit.py"],
      depends_on_waves: [1],
      scc_groups: [],
      deprecation_hits: [],
      verification: null,
    },
  ],
};

export const DEMO_EVENTS_BY_RUN: Record<string, AguiEvent[]> = {
  "run-web-storefront-08": [
    {
      id: "evt-1",
      type: "RUN_STARTED",
      timestamp: "2026-12-27T14:20:01Z",
      run_id: "run-web-storefront-08",
      title: "Storefront HTML/CSS/JS → React + Vite + TS",
      track: "framework_modernization",
      fast_model: "ollama/qwen2.5:7b",
      coding_model: "anthropic/claude-sonnet-4-20250514",
      restricted_fallback_applied: false,
    },
    {
      id: "evt-2",
      type: "TOOL_CALL_START",
      timestamp: "2026-12-27T14:20:03Z",
      run_id: "run-web-storefront-08",
      tool_name: "extract_dependency_graph",
      server: "migrate-repo-mcp (rust:8081)",
      arguments_summary: "track=framework_modernization · root=demo_env/target_repo_web",
    },
    {
      id: "evt-3",
      type: "TOOL_CALL_RESULT",
      timestamp: "2026-12-27T14:20:04Z",
      run_id: "run-web-storefront-08",
      tool_name: "extract_dependency_graph",
      status: "ok",
      result_summary:
        "Parsed 6 HTML/CSS/JS files via tree-sitter · 18 DOM/legacy hits · 1 SCC cycle (app.js ↔ cart.js) · Planned 5 waves",
    },
    {
      id: "evt-4",
      type: "STEP_FINISHED",
      timestamp: "2026-12-27T14:20:11Z",
      run_id: "run-web-storefront-08",
      wave_index: 3,
      step_name: "research_wave_fanout",
      duration_ms: 820,
      summary:
        "Guide RAG + FalkorDB DOM-Binding subagents verified React 19 event handler and CartContext contracts.",
      citations: [
        {
          id: "cit-react-1",
          source_title: "HTML/CSS/JS → React 19 + Vite Migration Guide",
          section: "Declarative Event Handlers & XSS-Safe JSX",
          relevance_score: 0.96,
          old_api: `onclick="addToCart('KP-01')" / el.innerHTML += ...`,
          new_api: `onClick={() => addItem(product)} / <ProductCard />`,
          excerpt:
            "Eliminate imperative innerHTML string concatenation and global onclick attributes; bind typed context callbacks directly in React components.",
        },
        {
          id: "cit-tw-2",
          source_title: "Tailwind CSS v4 Design Token Mapping",
          section: "@theme CSS Variable Extraction",
          relevance_score: 0.89,
          old_api: `:root { --brand-primary: #2563eb; }`,
          new_api: `@theme { --color-brand-primary: #2563eb; }`,
          excerpt:
            "Promote legacy root CSS custom properties into @theme tokens so utility classes preserve visual parity across desktop and mobile viewports.",
        },
      ],
    },
    {
      id: "evt-5",
      type: "COST_UPDATE",
      timestamp: "2026-12-27T14:20:22Z",
      run_id: "run-web-storefront-08",
      wave_index: 3,
      provider: "anthropic",
      model: "claude-sonnet-4-20250514",
      role: "coding",
      input_tokens: 18400,
      output_tokens: 4920,
      cached_tokens: 14100,
      delta_usd: 0.13,
      cumulative_usd: 0.29,
    },
    {
      id: "evt-6",
      type: "TOOL_CALL_RESULT",
      timestamp: "2026-12-27T14:20:29Z",
      run_id: "run-web-storefront-08",
      wave_index: 3,
      tool_name: "verify_wave_diff",
      status: "ok",
      result_summary:
        "Hard Gate 1 (tsc/eslint/vite build/ast-grep==0) PASS · Hard Gate 2 (Playwright 6/6, 0 console errors) PASS · Advisory visual delta 1.8%",
    },
    {
      id: "evt-7",
      type: "HITL_INTERRUPT",
      timestamp: "2026-12-27T14:20:30Z",
      run_id: "run-web-storefront-08",
      wave_index: 3,
      wave_title: "Reusable UI Components",
      remaining_ast_violations: 0,
      tests_passed: true,
      wave_cost_usd: 0.13,
      message:
        "Wave 3 verified in node22-pw offline sandbox. Inspect split diff & desktop/mobile screenshots, then Approve, Revise, or Rollback.",
    },
  ],
  "run-py-pydantic-01": [
    {
      id: "py-evt-1",
      type: "RUN_STARTED",
      timestamp: "2026-12-27T14:05:01Z",
      run_id: "run-py-pydantic-01",
      title: "Pydantic V1 → V2 In-Place Upgrade",
      track: "in_place_upgrade",
      fast_model: "ollama/qwen2.5:7b",
      coding_model: "ollama/qwen2.5-coder:14b",
      restricted_fallback_applied: false,
    },
    {
      id: "py-evt-2",
      type: "STEP_FINISHED",
      timestamp: "2026-12-27T14:05:14Z",
      run_id: "run-py-pydantic-01",
      wave_index: 2,
      step_name: "research_wave_fanout",
      duration_ms: 610,
      summary:
        "Retrieved Pydantic V2 breaking-change table via Postgres Hybrid RAG + FastEmbed reranker.",
      citations: [
        {
          id: "cit-pyd-1",
          source_title: "Pydantic V2 Official Migration Guide",
          section: "Model Methods & Validators",
          relevance_score: 0.98,
          old_api: `Model.parse_obj(data) / instance.dict()`,
          new_api: `Model.model_validate(data) / instance.model_dump()`,
          excerpt:
            "Replace deprecated V1 parsing and serialization helpers with V2 model_* methods to remove deprecation warnings and preserve strict typing.",
        },
      ],
    },
    {
      id: "py-evt-3",
      type: "COST_UPDATE",
      timestamp: "2026-12-27T14:05:19Z",
      run_id: "run-py-pydantic-01",
      wave_index: 2,
      provider: "ollama",
      model: "qwen2.5-coder:14b",
      role: "coding",
      input_tokens: 9420,
      output_tokens: 1850,
      cached_tokens: 6800,
      delta_usd: 0.0,
      cumulative_usd: 0.0,
    },
    {
      id: "py-evt-4",
      type: "HITL_INTERRUPT",
      timestamp: "2026-12-27T14:05:24Z",
      run_id: "run-py-pydantic-01",
      wave_index: 2,
      wave_title: "Order & Inventory Services",
      remaining_ast_violations: 0,
      tests_passed: true,
      wave_cost_usd: 0.0,
      message:
        "Wave 2 verified in py312 offline sandbox (22/22 pytest, 0 ast-grep hits, 0 suppressions). Ready for PR approval.",
    },
  ],
  "run-sec-restricted-07": [
    {
      id: "sec-evt-1",
      type: "RUN_STARTED",
      timestamp: "2026-12-27T14:15:01Z",
      run_id: "run-sec-restricted-07",
      title: "Restricted Clearance & PII Guard",
      track: "in_place_upgrade",
      fast_model: "ollama/qwen2.5:7b",
      coding_model: "ollama/qwen2.5-coder:14b",
      restricted_fallback_applied: true,
    },
    {
      id: "sec-evt-2",
      type: "STATE_DELTA",
      timestamp: "2026-12-27T14:15:02Z",
      run_id: "run-sec-restricted-07",
      wave_index: 1,
      wave_status: "migrating",
      summary:
        "Restricted clearance active: cloud provider anthropic blocked; automatically fell back to Local Ollama. Presidio scrubbed 2 PII tokens.",
    },
    {
      id: "sec-evt-3",
      type: "HITL_INTERRUPT",
      timestamp: "2026-12-27T14:15:18Z",
      run_id: "run-sec-restricted-07",
      wave_index: 1,
      wave_title: "Internal Restricted SDK Models",
      remaining_ast_violations: 0,
      tests_passed: true,
      wave_cost_usd: 0.0,
      message:
        "Indirect prompt-injection comment isolated in <untrusted_data>. Wave 1 verified locally with zero cloud egress.",
    },
  ],
};

export const INITIAL_DEMO_RUNS: MigrationRunDetail[] = [
  DEMO_RUN_TRACK_B,
  DEMO_RUN_TRACK_A,
  DEMO_RUN_SECURITY_07,
];
