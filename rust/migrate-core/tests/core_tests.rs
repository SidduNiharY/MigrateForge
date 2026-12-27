use migrate_core::{
    apply_wave_diff, commit_wave, commit_wave_request, compute_migration_waves, compute_sccs,
    diff_workspace, extract_dependency_graph, find_references, prepare_workspace, scan_patterns,
    scan_source_str, verify_wave_diff, ApplyWaveDiffRequest, CommitWaveRequest,
    ComputeWavesRequest, ExtractGraphRequest, FrontendTargetOptions, Language,
    MigrationBlueprintConfig, PrepareWorkspaceRequest, ScanPatternsRequest, SourceType,
    TargetRepoSource, Track, VerifyWaveDiffRequest, WaveKind,
};
use std::collections::{BTreeMap, BTreeSet};
use std::fs;
use std::time::{Duration, Instant};
use tempfile::TempDir;

#[test]
fn python_ast_scan_detects_all_target_deprecations_and_ignores_comments_and_strings() {
    let source = r#"
from typing import Optional, List, Dict, Union
import pkg_resources
from datetime import datetime
from pydantic import BaseModel, validator, root_validator
from sqlalchemy.ext.declarative import declarative_base

# Comments should never trigger: datetime.utcnow() session.query(User) @validator
DOC = "class Config: pass; obj.dict(); obj.parse_obj({}); @app.on_event('startup')"

Base = declarative_base()

class OrderSchema(BaseModel):
    item_id: Optional[str] = None
    tags: List[str] = []
    meta: Dict[str, Union[str, int]] = {}

    class Config:
        orm_mode = True

    @validator("item_id")
    def validate_item(cls, v):
        return v

    @root_validator
    def validate_all(cls, values):
        return values

def create_order(session, payload):
    order = OrderSchema.parse_obj(payload)
    now = datetime.utcnow()
    old = datetime.utcfromtimestamp(1700000000)
    rows = session.query(Base).all()
    return order.dict(), now, old, rows

@app.on_event("startup")
async def on_startup():
    pass
"#;

    let hits = scan_source_str("orders/service.py", Language::Python, source, "all").unwrap();
    let rule_ids: Vec<&str> = hits.iter().map(|h| h.rule_id.as_str()).collect();

    assert!(
        rule_ids.contains(&"pydantic.v1.class_config"),
        "{rule_ids:?}"
    );
    assert!(rule_ids.contains(&"pydantic.v1.validator"), "{rule_ids:?}");
    assert!(
        rule_ids.contains(&"pydantic.v1.root_validator"),
        "{rule_ids:?}"
    );
    assert!(rule_ids.contains(&"pydantic.v1.dict_call"), "{rule_ids:?}");
    assert!(rule_ids.contains(&"pydantic.v1.parse_obj"), "{rule_ids:?}");
    assert!(
        rule_ids.contains(&"sqlalchemy.v14.declarative_base"),
        "{rule_ids:?}"
    );
    assert!(
        rule_ids.contains(&"sqlalchemy.v14.session_query"),
        "{rule_ids:?}"
    );
    assert!(rule_ids.contains(&"fastapi.on_event"), "{rule_ids:?}");
    assert!(rule_ids.contains(&"python.datetime.utcnow"), "{rule_ids:?}");
    assert!(
        rule_ids.contains(&"python.datetime.utcfromtimestamp"),
        "{rule_ids:?}"
    );
    assert!(
        rule_ids.contains(&"python.typing.legacy_import"),
        "{rule_ids:?}"
    );
    assert!(rule_ids.contains(&"python.pkg_resources"), "{rule_ids:?}");

    // Ensure lines 7-8 (comment & string literal) produced zero hits
    for hit in &hits {
        assert_ne!(hit.line_start, 8, "comment should not match: {hit:?}");
        assert_ne!(
            hit.line_start, 9,
            "string literal should not match: {hit:?}"
        );
    }

    // Ensure ruleset filtering isolates Pydantic rules
    let pydantic_only = scan_source_str(
        "orders/service.py",
        Language::Python,
        source,
        "pydantic-v1-to-v2",
    )
    .unwrap();
    assert!(!pydantic_only.is_empty());
    assert!(pydantic_only
        .iter()
        .all(|h| h.rule_id.starts_with("pydantic.")));
}

#[test]
fn web_and_tsx_ast_scan_detects_dom_leaks_inline_handlers_jquery_and_var() {
    let html = r#"
<!doctype html>
<html>
  <body>
    <!-- <button onclick="noop()">ignored</button> -->
    <button id="buy" onclick="addToCart(1)">Buy</button>
    <select onchange="filterItems(this.value)"></select>
  </body>
</html>
"#;
    let html_hits = scan_source_str("index.html", Language::Html, html, "web").unwrap();
    assert_eq!(html_hits.len(), 2);
    assert!(html_hits
        .iter()
        .all(|h| h.rule_id == "web.html.inline_handler"));

    let js = r##"
// document.getElementById("ignored")
const note = "$.ajax('/fake'); var x = 1; el.innerHTML = ''";
var cartCount = 0;
function renderCart() {
    const el = document.getElementById("cart");
    const items = document.querySelector(".cart-items");
    el.innerHTML = "<span>ok</span>";
    $.ajax({ url: "/api/cart" });
    $("#total").text(cartCount);
    return items;
}
"##;
    let js_hits = scan_source_str("cart.js", Language::Js, js, "web").unwrap();
    let js_rules: Vec<&str> = js_hits.iter().map(|h| h.rule_id.as_str()).collect();
    assert!(js_rules.contains(&"web.js.var_declaration"), "{js_rules:?}");
    assert!(
        js_rules.contains(&"web.dom.get_element_by_id"),
        "{js_rules:?}"
    );
    assert!(js_rules.contains(&"web.dom.query_selector"), "{js_rules:?}");
    assert!(js_rules.contains(&"web.dom.inner_html"), "{js_rules:?}");
    assert!(js_rules.contains(&"web.jquery.ajax"), "{js_rules:?}");
    assert!(js_rules.contains(&"web.jquery.selector"), "{js_rules:?}");
    // Comments and strings on lines 2-3 must not match
    assert!(js_hits.iter().all(|h| h.line_start > 3), "{js_hits:?}");

    let tsx = r##"
export function BadComponent({ html }: { html: string }) {
    const node = document.querySelector("#root");
    return <div dangerouslySetInnerHTML={{ __html: html }}>{String(node)}</div>;
}
"##;
    let tsx_hits = scan_source_str("Bad.tsx", Language::Tsx, tsx, "react-anti-patterns").unwrap();
    let tsx_rules: Vec<&str> = tsx_hits.iter().map(|h| h.rule_id.as_str()).collect();
    assert!(
        tsx_rules.contains(&"web.dom.query_selector"),
        "{tsx_rules:?}"
    );
    assert!(tsx_rules.contains(&"web.dom.inner_html"), "{tsx_rules:?}");
}

#[test]
fn track_a_scc_condensation_and_leaf_first_kahn_wave_planner() {
    // Direct Tarjan SCC check
    let nodes = vec![
        "a.py".to_string(),
        "b.py".to_string(),
        "leaf.py".to_string(),
        "top.py".to_string(),
    ];
    let mut adj = BTreeMap::new();
    adj.insert("top.py".to_string(), vec!["a.py".to_string()]);
    adj.insert(
        "a.py".to_string(),
        vec!["b.py".to_string(), "leaf.py".to_string()],
    );
    adj.insert("b.py".to_string(), vec!["a.py".to_string()]);
    adj.insert("leaf.py".to_string(), vec![]);

    let sccs = compute_sccs(&nodes, &adj);
    assert!(sccs.contains(&vec!["a.py".to_string(), "b.py".to_string()]));
    assert!(sccs.contains(&vec!["leaf.py".to_string()]));
    assert!(sccs.contains(&vec!["top.py".to_string()]));

    // End-to-end repo with cyclic imports + leaf + top caller
    let dir = TempDir::new().unwrap();
    fs::write(
        dir.path().join("leaf.py"),
        "from pydantic import BaseModel\nclass Leaf(BaseModel):\n    class Config:\n        orm_mode = True\n",
    )
    .unwrap();
    fs::write(
        dir.path().join("a.py"),
        "import b\nimport leaf\ndef run_a(x):\n    return x.dict()\n",
    )
    .unwrap();
    fs::write(
        dir.path().join("b.py"),
        "import a\ndef run_b(x):\n    return x.dict()\n",
    )
    .unwrap();
    fs::write(
        dir.path().join("top.py"),
        "import a\ndef main(x):\n    return a.run_a(x)\n",
    )
    .unwrap();

    let graph = extract_dependency_graph(&ExtractGraphRequest {
        track: Track::InPlaceUpgrade,
        root_path: dir.path().display().to_string(),
        ruleset_id: Some("pydantic-v1-to-v2".to_string()),
    })
    .unwrap();

    assert!(graph.nodes.iter().any(|n| n.label == "Module"));
    assert!(graph.nodes.iter().any(|n| n.label == "Symbol"));
    assert!(graph.nodes.iter().any(|n| n.label == "DeprecatedAPI"));
    assert!(graph.edges.iter().any(|e| e.relation == "IMPORTS"));
    assert!(graph.edges.iter().any(|e| e.relation == "USES_DEPRECATED"));

    let plan = compute_migration_waves(&ComputeWavesRequest {
        track: Track::InPlaceUpgrade,
        root_path: dir.path().display().to_string(),
        blueprint: None,
        max_files_per_wave: 2,
        ruleset_id: Some("pydantic-v1-to-v2".to_string()),
    })
    .unwrap();

    assert_eq!(plan.scc_cycle_count, 1);
    assert_eq!(plan.total_waves, 3, "waves: {:?}", plan.waves);
    assert_eq!(plan.waves[0].files, vec!["leaf.py"]);
    assert!(plan.waves[0].depends_on_waves.is_empty());

    assert_eq!(plan.waves[1].files, vec!["a.py", "b.py"]);
    assert_eq!(plan.waves[1].depends_on_waves, vec![1]);
    assert_eq!(
        plan.waves[1].scc_groups,
        vec![vec!["a.py".to_string(), "b.py".to_string()]]
    );

    assert_eq!(plan.waves[2].files, vec!["top.py"]);
    assert_eq!(plan.waves[2].depends_on_waves, vec![2]);
}

#[test]
fn track_b_web_graph_and_4_wave_plus_optional_cutover_planner() {
    let dir = TempDir::new().unwrap();
    fs::write(
        dir.path().join("index.html"),
        r#"<!doctype html>
<html>
  <head><link rel="stylesheet" href="styles.css"></head>
  <body>
    <header>Store</header>
    <nav>Links</nav>
    <main><button id="add" onclick="addItem()">Add</button></main>
    <footer>Copyright</footer>
    <script src="app.js"></script>
  </body>
</html>"#,
    )
    .unwrap();
    fs::write(
        dir.path().join("products.html"),
        r#"<html><head><link rel="stylesheet" href="styles.css"></head><body><header>Store</header><script src="cart.js"></script></body></html>"#,
    )
    .unwrap();
    fs::write(
        dir.path().join("styles.css"),
        ":root { --accent: #4f46e5; }\n",
    )
    .unwrap();
    fs::write(
        dir.path().join("app.js"),
        "var items = [];\nfunction addItem() { document.getElementById('add').innerHTML = 'Added'; }\n",
    )
    .unwrap();
    fs::write(
        dir.path().join("cart.js"),
        "function loadCart() { $.ajax({ url: '/cart' }); }\n",
    )
    .unwrap();

    let graph = extract_dependency_graph(&ExtractGraphRequest {
        track: Track::FrameworkModernization,
        root_path: dir.path().display().to_string(),
        ruleset_id: Some("web".to_string()),
    })
    .unwrap();

    for expected_label in [
        "Page",
        "Stylesheet",
        "Script",
        "DOMBinding",
        "Component",
        "Route",
    ] {
        assert!(
            graph.nodes.iter().any(|n| n.label == expected_label),
            "missing node label {expected_label}"
        );
    }
    for expected_rel in [
        "LOADS_SCRIPT",
        "LINKS_STYLE",
        "BINDS_DOM",
        "CONTAINS_FRAGMENT",
    ] {
        assert!(
            graph.edges.iter().any(|e| e.relation == expected_rel),
            "missing edge relation {expected_rel}"
        );
    }

    // Without cutover: 4 waves (scaffold -> logic_state -> components -> pages_routes)
    let plan_4 = compute_migration_waves(&ComputeWavesRequest {
        track: Track::FrameworkModernization,
        root_path: dir.path().display().to_string(),
        blueprint: Some(MigrationBlueprintConfig {
            track: Track::FrameworkModernization,
            preset_id: Some("html-to-react-vite".to_string()),
            frontend_options: Some(FrontendTargetOptions {
                framework: "react_vite".to_string(),
                language: "ts".to_string(),
                styling: "tailwind".to_string(),
                state_lib: "context".to_string(),
                output_dir: "modernized".to_string(),
                include_cutover_wave: false,
            }),
            custom_instructions: None,
            uploaded_doc_ids: Vec::new(),
        }),
        max_files_per_wave: 6,
        ruleset_id: Some("web".to_string()),
    })
    .unwrap();

    assert_eq!(plan_4.total_waves, 4);
    assert_eq!(plan_4.waves[0].wave_kind, WaveKind::Scaffold);
    assert_eq!(plan_4.waves[1].wave_kind, WaveKind::LogicState);
    assert_eq!(plan_4.waves[2].wave_kind, WaveKind::Components);
    assert_eq!(plan_4.waves[3].wave_kind, WaveKind::PagesRoutes);
    assert_eq!(plan_4.waves[1].depends_on_waves, vec![1]);
    assert_eq!(plan_4.waves[2].depends_on_waves, vec![1, 2]);
    assert_eq!(plan_4.waves[3].depends_on_waves, vec![1, 2, 3]);

    // With cutover enabled: 5 waves ending with WaveKind::Cutover
    let plan_5 = compute_migration_waves(&ComputeWavesRequest {
        track: Track::FrameworkModernization,
        root_path: dir.path().display().to_string(),
        blueprint: Some(MigrationBlueprintConfig {
            track: Track::FrameworkModernization,
            preset_id: Some("html-to-nextjs-app".to_string()),
            frontend_options: Some(FrontendTargetOptions {
                framework: "nextjs_app".to_string(),
                language: "ts".to_string(),
                styling: "css_modules".to_string(),
                state_lib: "zustand".to_string(),
                output_dir: "modernized".to_string(),
                include_cutover_wave: true,
            }),
            custom_instructions: None,
            uploaded_doc_ids: Vec::new(),
        }),
        max_files_per_wave: 6,
        ruleset_id: Some("web".to_string()),
    })
    .unwrap();

    assert_eq!(plan_5.total_waves, 5);
    assert_eq!(plan_5.waves[4].wave_kind, WaveKind::Cutover);
    assert_eq!(plan_5.waves[4].depends_on_waves, vec![4]);
    assert!(plan_5.waves[1]
        .files
        .iter()
        .any(|f| f.contains("useAppStore.ts")));
    assert!(plan_5.waves[3]
        .files
        .iter()
        .any(|f| f == "modernized/src/app/page.tsx"));
}

#[test]
fn anti_cheat_verify_wave_diff_rejects_suppressions_dom_leaks_scope_and_test_deletions() {
    // 1. Rejects # type: ignore, # noqa, @ts-ignore, @ts-expect-error, eslint-disable
    let py_cheat_diff = r#"diff --git a/shared/schemas.py b/shared/schemas.py
--- a/shared/schemas.py
+++ b/shared/schemas.py
@@ -1,2 +1,4 @@
 class User:
+    x: int = "bad"  # type: ignore
+    y = 1  # noqa: E501
     pass
"#;
    let res = verify_wave_diff(&VerifyWaveDiffRequest {
        wave_files: vec!["shared/schemas.py".to_string()],
        target_dir: None,
        git_diff: py_cheat_diff.to_string(),
        ruleset_id: "pydantic-v1-to-v2".to_string(),
        track: Track::InPlaceUpgrade,
        workspace_path: None,
    })
    .unwrap();
    assert!(!res.passed);
    assert!(!res.no_new_suppressions);
    assert_eq!(res.new_suppressions.len(), 2);

    // 2. Rejects @ts-ignore, @ts-expect-error, eslint-disable AND raw innerHTML/getElementById in TSX
    let tsx_cheat_diff = r#"diff --git a/modernized/src/components/Cart.tsx b/modernized/src/components/Cart.tsx
new file mode 100644
--- /dev/null
+++ b/modernized/src/components/Cart.tsx
@@ -0,0 +1,8 @@
+export function Cart() {
+  // @ts-ignore
+  // @ts-expect-error
+  /* eslint-disable react-hooks/exhaustive-deps */
+  const el = document.getElementById("cart");
+  el.innerHTML = "<b>hack</b>";
+  return <div />;
+}
"#;
    let res_tsx = verify_wave_diff(&VerifyWaveDiffRequest {
        wave_files: vec!["modernized/src/components/Cart.tsx".to_string()],
        target_dir: Some("modernized".to_string()),
        git_diff: tsx_cheat_diff.to_string(),
        ruleset_id: "web".to_string(),
        track: Track::FrameworkModernization,
        workspace_path: None,
    })
    .unwrap();
    assert!(!res_tsx.passed);
    assert_eq!(res_tsx.new_suppressions.len(), 3);
    assert!(
        res_tsx.raw_dom_leaks.len() >= 2,
        "leaks: {:?}",
        res_tsx.raw_dom_leaks
    );

    // 3. Rejects out-of-scope edits AND test file deletion
    let scope_and_test_diff = r#"diff --git a/other/secret.py b/other/secret.py
--- a/other/secret.py
+++ b/other/secret.py
@@ -1 +1,2 @@
 x = 1
+x = 2
diff --git a/tests/test_orders.py b/tests/test_orders.py
deleted file mode 100644
--- a/tests/test_orders.py
+++ /dev/null
@@ -1,2 +0,0 @@
-def test_order_serialization():
-    assert True
"#;
    let res_scope = verify_wave_diff(&VerifyWaveDiffRequest {
        wave_files: vec!["shared/schemas.py".to_string()],
        target_dir: None,
        git_diff: scope_and_test_diff.to_string(),
        ruleset_id: "all".to_string(),
        track: Track::InPlaceUpgrade,
        workspace_path: None,
    })
    .unwrap();
    assert!(!res_scope.passed);
    assert!(res_scope
        .out_of_scope_files
        .contains(&"other/secret.py".to_string()));
    assert!(res_scope
        .deleted_test_files
        .contains(&"tests/test_orders.py".to_string()));

    // 4. Passes cleanly when diff is in-scope, zero suppressions, and workspace file has 0 AST hits
    let dir = TempDir::new().unwrap();
    fs::create_dir_all(dir.path().join("shared")).unwrap();
    fs::write(
        dir.path().join("shared/schemas.py"),
        "from pydantic import BaseModel, ConfigDict\nclass User(BaseModel):\n    model_config = ConfigDict(from_attributes=True)\n",
    )
    .unwrap();
    let clean_diff = r#"diff --git a/shared/schemas.py b/shared/schemas.py
--- a/shared/schemas.py
+++ b/shared/schemas.py
@@ -1,3 +1,3 @@
-from pydantic import BaseModel
+from pydantic import BaseModel, ConfigDict
 class User(BaseModel):
-    class Config:
+    model_config = ConfigDict(from_attributes=True)
"#;
    let res_clean = verify_wave_diff(&VerifyWaveDiffRequest {
        wave_files: vec!["shared/schemas.py".to_string()],
        target_dir: None,
        git_diff: clean_diff.to_string(),
        ruleset_id: "pydantic-v1-to-v2".to_string(),
        track: Track::InPlaceUpgrade,
        workspace_path: Some(dir.path().display().to_string()),
    })
    .unwrap();
    assert!(res_clean.passed, "errors: {:?}", res_clean.errors);
    assert_eq!(res_clean.remaining_ast_violations, 0);
    assert!(res_clean.no_new_suppressions);
}

#[test]
fn git_workspace_prepare_diff_commit_and_grep_references() {
    let source_dir = TempDir::new().unwrap();
    let workspaces_dir = TempDir::new().unwrap();

    fs::write(
        source_dir.path().join("schemas.py"),
        "from pydantic import BaseModel\nclass Item(BaseModel):\n    class Config:\n        orm_mode = True\n",
    )
    .unwrap();

    let prep = prepare_workspace(&PrepareWorkspaceRequest {
        source: TargetRepoSource {
            source_type: SourceType::LocalPath,
            scenario_id: None,
            local_path: Some(source_dir.path().display().to_string()),
            git_url: None,
            base_ref: "HEAD".to_string(),
        },
        migration_id: "mig-test-01".to_string(),
        workspaces_root: Some(workspaces_dir.path().display().to_string()),
        demo_env_root: None,
    })
    .unwrap();

    assert_eq!(prep.branch_name, "migrateforge/mig-test-01");
    assert!(prep.remote_push_disabled);

    let ws_path = std::path::PathBuf::from(&prep.workspace_path);
    let scan_before = scan_patterns(&ScanPatternsRequest {
        root_path: prep.workspace_path.clone(),
        ruleset_id: "pydantic-v1-to-v2".to_string(),
        languages: vec![Language::Python],
        path_glob: None,
    })
    .unwrap();
    assert_eq!(scan_before.total_hits, 1);

    let refs = find_references(&ws_path, "orm_mode").unwrap();
    assert_eq!(refs.len(), 1);
    assert_eq!(refs[0].file_path, "schemas.py");

    // Apply clean upgrade in isolated workspace
    fs::write(
        ws_path.join("schemas.py"),
        "from pydantic import BaseModel, ConfigDict\nclass Item(BaseModel):\n    model_config = ConfigDict(from_attributes=True)\n",
    )
    .unwrap();

    let diff = diff_workspace(&ws_path).unwrap();
    assert!(diff.contains("ConfigDict"));

    let verify = verify_wave_diff(&VerifyWaveDiffRequest {
        wave_files: vec!["schemas.py".to_string()],
        target_dir: None,
        git_diff: diff,
        ruleset_id: "pydantic-v1-to-v2".to_string(),
        track: Track::InPlaceUpgrade,
        workspace_path: Some(prep.workspace_path.clone()),
    })
    .unwrap();
    assert!(verify.passed, "verify errors: {:?}", verify.errors);

    let sha = commit_wave(
        &ws_path,
        1,
        "feat(wave-1): migrate schemas.py to Pydantic V2",
        &["schemas.py".to_string()],
    )
    .unwrap();
    assert!(!sha.is_empty());
    assert_ne!(sha, prep.base_commit);

    // Diff after commit must be empty
    let post_diff = diff_workspace(&ws_path).unwrap();
    assert!(post_diff.trim().is_empty());
}

#[test]
fn demo_env_repositories_scan_and_plan_cleanly() {
    let manifest_dir = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
    let repo_root = manifest_dir.parent().unwrap().parent().unwrap();
    let py_demo = repo_root.join("demo_env/target_repo_python");
    let web_demo = repo_root.join("demo_env/target_repo_web/scenario_08_storefront");

    if py_demo.exists() {
        let plan = compute_migration_waves(&ComputeWavesRequest {
            track: Track::InPlaceUpgrade,
            root_path: py_demo.display().to_string(),
            blueprint: None,
            max_files_per_wave: 4,
            ruleset_id: Some("all".to_string()),
        })
        .unwrap();
        assert!(
            plan.total_waves >= 2,
            "expected multi-wave Python plan: {plan:?}"
        );
        assert!(
            plan.total_hits >= 10,
            "expected >=10 legacy Python hits: {}",
            plan.total_hits
        );
        // Leaf modules in shared/ should appear in Wave 1 before downstream services
        assert!(
            plan.waves[0].files.iter().any(|f| f.starts_with("shared/")),
            "expected shared/ leaf modules in Wave 1, got {:?}",
            plan.waves[0].files
        );
    }

    if web_demo.exists() {
        let plan = compute_migration_waves(&ComputeWavesRequest {
            track: Track::FrameworkModernization,
            root_path: web_demo.display().to_string(),
            blueprint: Some(MigrationBlueprintConfig {
                track: Track::FrameworkModernization,
                preset_id: Some("html-to-react-vite".to_string()),
                frontend_options: Some(FrontendTargetOptions {
                    framework: "react_vite".to_string(),
                    language: "ts".to_string(),
                    styling: "tailwind".to_string(),
                    state_lib: "context".to_string(),
                    output_dir: "modernized".to_string(),
                    include_cutover_wave: true,
                }),
                custom_instructions: None,
                uploaded_doc_ids: Vec::new(),
            }),
            max_files_per_wave: 6,
            ruleset_id: Some("web".to_string()),
        })
        .unwrap();
        assert_eq!(plan.total_waves, 5);
        assert_eq!(plan.waves[0].wave_kind, WaveKind::Scaffold);
        assert_eq!(plan.waves[4].wave_kind, WaveKind::Cutover);
    }
}

#[test]
fn scale_600_file_web_repo_scans_deduplicates_and_shards_under_2s() {
    let dir = TempDir::new().unwrap();
    let root = dir.path();

    // 1. Create 6 feature domains x (80 HTML + 10 JS + 5 CSS) = 570 app files
    let domains = [
        "auth",
        "catalog",
        "checkout",
        "dashboard",
        "reports",
        "settings",
    ];
    for domain in domains {
        let domain_dir = root.join(domain);
        fs::create_dir_all(&domain_dir).unwrap();

        for i in 0..80 {
            let html = format!(
                r#"<!doctype html>
<html>
  <head><link rel="stylesheet" href="style_{}.css"></head>
  <body>
    <header class="site-header"><a href="/">App</a><nav class="main-nav"><a href="/{}">{}</a></nav></header>
    <main>
      <h1>{} Page {}</h1>
      <div class="modal" role="dialog" id="confirm-modal"><button onclick="confirmAction({})">Confirm</button></div>
    </main>
    <footer class="site-footer"><p>MigrateForge Corp</p></footer>
    <script src="script_{}.js"></script>
  </body>
</html>"#,
                i % 5,
                domain,
                domain,
                domain,
                i,
                i,
                i % 10
            );
            fs::write(domain_dir.join(format!("page_{:02}.html", i)), html).unwrap();
        }

        for i in 0..10 {
            let js = format!(
                "var state_{i} = [];\nfunction init_{i}() {{ const el = document.getElementById('app-{i}'); if (el) el.innerHTML = 'ready'; }}\n"
            );
            fs::write(domain_dir.join(format!("script_{}.js", i)), js).unwrap();
        }

        for i in 0..5 {
            let css = format!(
                ":root {{ --{domain}-accent-{i}: #4f46e5; }}\n.panel-{i} {{ padding: 8px; }}\n"
            );
            fs::write(domain_dir.join(format!("style_{}.css", i)), css).unwrap();
        }
    }

    // 2. Add 34 vendor & minified files across vendor/, dist/, build/, node_modules/ (total > 600 files!)
    fs::create_dir_all(root.join("vendor")).unwrap();
    fs::create_dir_all(root.join("dist")).unwrap();
    fs::create_dir_all(root.join("build")).unwrap();
    fs::create_dir_all(root.join("node_modules/lodash")).unwrap();

    fs::write(
        root.join("vendor/jquery-3.7.1.min.js"),
        "var $=function(){};",
    )
    .unwrap();
    fs::write(
        root.join("vendor/bootstrap.min.css"),
        ".btn{display:inline-block}",
    )
    .unwrap();
    fs::write(root.join("vendor/chart.min.js"), "var Chart=function(){};").unwrap();
    fs::write(root.join("vendor/lodash.min.js"), "var _={};").unwrap();
    fs::write(
        root.join("dist/app.bundle.js"),
        "var bundle=1;document.getElementById('x');",
    )
    .unwrap();
    fs::write(root.join("build/vendor.min.js"), "var built=1;").unwrap();
    fs::write(
        root.join("node_modules/lodash/index.js"),
        "module.exports={};",
    )
    .unwrap();
    for i in 0..27 {
        fs::write(
            root.join(format!("vendor/plugin_{:02}.min.js", i)),
            "var p=1;document.querySelector('.x');",
        )
        .unwrap();
    }

    let max_files = 8usize;
    let start = Instant::now();
    let plan = compute_migration_waves(&ComputeWavesRequest {
        track: Track::FrameworkModernization,
        root_path: root.display().to_string(),
        blueprint: Some(MigrationBlueprintConfig {
            track: Track::FrameworkModernization,
            preset_id: Some("html-to-react-vite".to_string()),
            frontend_options: Some(FrontendTargetOptions {
                framework: "react_vite".to_string(),
                language: "ts".to_string(),
                styling: "tailwind".to_string(),
                state_lib: "zustand".to_string(),
                output_dir: "modernized".to_string(),
                include_cutover_wave: true,
            }),
            custom_instructions: None,
            uploaded_doc_ids: Vec::new(),
        }),
        max_files_per_wave: max_files,
        ruleset_id: Some("web".to_string()),
    })
    .unwrap();
    let elapsed = start.elapsed();

    assert!(
        elapsed < Duration::from_secs(2),
        "600-file scan+plan took {:?}, expected <2s",
        elapsed
    );

    // Vendor & minified exclusion + library detection
    assert!(
        plan.skipped_vendor_files >= 30,
        "expected >=30 skipped vendor/minified files, got {}",
        plan.skipped_vendor_files
    );
    for expected_lib in ["jquery", "bootstrap", "chart.js", "lodash"] {
        assert!(
            plan.detected_vendor_libs.iter().any(|l| l == expected_lib),
            "missing vendor lib {expected_lib} in {:?}",
            plan.detected_vendor_libs
        );
    }
    for wave in &plan.waves {
        for f in &wave.files {
            assert!(
                !f.contains("vendor/") && !f.ends_with(".min.js") && !f.ends_with(".min.css"),
                "vendor/minified file leaked into wave {}: {}",
                wave.wave_index,
                f
            );
        }
    }

    // HTML structural fragment deduplication (480 identical headers/navs/footers/modals -> 1 entry each!)
    assert!(
        plan.shared_fragments.len() <= 8,
        "expected deduplicated fragments, got {}",
        plan.shared_fragments.len()
    );
    let header_frag = plan
        .shared_fragments
        .iter()
        .find(|f| f.tag == "header")
        .expect("header fragment missing");
    assert_eq!(header_frag.occurrence_count, 480);
    let footer_frag = plan
        .shared_fragments
        .iter()
        .find(|f| f.tag == "footer")
        .expect("footer fragment missing");
    assert_eq!(footer_frag.occurrence_count, 480);
    let modal_frag = plan
        .shared_fragments
        .iter()
        .find(|f| f.tag == "modal")
        .expect("modal fragment missing");
    assert_eq!(modal_frag.occurrence_count, 480);

    // Every single wave strictly capped at <= max_files_per_wave
    for wave in &plan.waves {
        assert!(
            wave.files.len() <= max_files,
            "wave {} exceeded max_files_per_wave ({}): {} files",
            wave.wave_index,
            max_files,
            wave.files.len()
        );
    }

    // Parallel feature-domain sharding + milestones + scoped_routes
    let page_waves: Vec<_> = plan
        .waves
        .iter()
        .filter(|w| w.wave_kind == WaveKind::PagesRoutes)
        .collect();
    let page_domains: BTreeSet<&str> = page_waves
        .iter()
        .filter_map(|w| w.domain_id.as_deref())
        .collect();
    for d in domains {
        assert!(
            page_domains.contains(d),
            "missing domain {d} in {page_domains:?}"
        );
    }
    assert!(page_waves.iter().all(|w| w.parallel_group == Some(3)));
    assert!(page_waves.iter().all(|w| !w.scoped_routes.is_empty()));

    let milestone_count = page_waves.iter().filter(|w| w.is_milestone).count();
    assert!(
        milestone_count < page_waves.len(),
        "milestone mode should pause far fewer times ({milestone_count}) than total page waves ({})",
        page_waves.len()
    );
}

#[test]
fn apply_wave_diff_revert_and_commit_wave_request_work_on_disk() {
    let source_dir = TempDir::new().unwrap();
    let workspaces_dir = TempDir::new().unwrap();
    fs::write(
        source_dir.path().join("app.py"),
        "from datetime import datetime\ndef now():\n    return datetime.utcnow()\n",
    )
    .unwrap();

    let prep = prepare_workspace(&PrepareWorkspaceRequest {
        source: TargetRepoSource {
            source_type: SourceType::LocalPath,
            scenario_id: None,
            local_path: Some(source_dir.path().display().to_string()),
            git_url: None,
            base_ref: "HEAD".to_string(),
        },
        migration_id: "apply-test-01".to_string(),
        workspaces_root: Some(workspaces_dir.path().display().to_string()),
        demo_env_root: None,
    })
    .unwrap();

    let patch = r#"diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,3 +1,3 @@
-from datetime import datetime
+from datetime import UTC, datetime
 def now():
-    return datetime.utcnow()
+    return datetime.now(UTC)
diff --git a/new_helper.py b/new_helper.py
new file mode 100644
--- /dev/null
+++ b/new_helper.py
@@ -0,0 +1,2 @@
+def ok() -> bool:
+    return True
"#;

    // 1. Apply diff onto disk
    let applied = apply_wave_diff(&ApplyWaveDiffRequest {
        workspace_path: prep.workspace_path.clone(),
        git_diff: patch.to_string(),
        revert: false,
    })
    .unwrap();
    assert!(applied.applied);
    assert!(!applied.reverted);
    assert_eq!(applied.files_touched.len(), 2);

    let ws_root = std::path::Path::new(&prep.workspace_path);
    assert!(fs::read_to_string(ws_root.join("app.py"))
        .unwrap()
        .contains("datetime.now(UTC)"));
    assert!(ws_root.join("new_helper.py").exists());

    // 2. Revert back to HEAD
    let reverted = apply_wave_diff(&ApplyWaveDiffRequest {
        workspace_path: prep.workspace_path.clone(),
        git_diff: patch.to_string(),
        revert: true,
    })
    .unwrap();
    assert!(reverted.reverted);
    assert!(fs::read_to_string(ws_root.join("app.py"))
        .unwrap()
        .contains("datetime.utcnow()"));
    assert!(!ws_root.join("new_helper.py").exists());

    // 3. Re-apply and commit via commit_wave_request
    apply_wave_diff(&ApplyWaveDiffRequest {
        workspace_path: prep.workspace_path.clone(),
        git_diff: patch.to_string(),
        revert: false,
    })
    .unwrap();
    let commit = commit_wave_request(&CommitWaveRequest {
        workspace_path: prep.workspace_path.clone(),
        wave_index: 1,
        message: "feat(wave-1): migrate datetime.utcnow".to_string(),
        files: vec!["app.py".to_string(), "new_helper.py".to_string()],
    })
    .unwrap();
    assert!(commit.committed);
    assert!(commit.remote_push_disabled);
    assert_eq!(commit.branch_name, "migrateforge/apply-test-01");
    assert_ne!(commit.commit_sha, prep.base_commit);
}
