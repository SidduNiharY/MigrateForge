use crate::error::{MigrateError, Result};
use crate::models::{DeprecationHit, Language, ScanPatternsRequest, ScanPatternsResult};
use crate::parser::{node_text, normalize_rel_path, parse_source};
use globset::{Glob, GlobMatcher};
use grep_regex::RegexMatcher;
use grep_searcher::sinks::UTF8;
use grep_searcher::Searcher;
use ignore::WalkBuilder;
use std::collections::{BTreeMap, BTreeSet, HashSet};
use std::fs;
use std::path::{Path, PathBuf};
use tree_sitter::Node;

const SKIP_DIRS: &[&str] = &[
    ".git",
    "node_modules",
    "vendor",
    "vendors",
    "third_party",
    "bower_components",
    ".venv",
    "venv",
    "__pycache__",
    "target",
    "dist",
    "build",
    ".next",
    ".mypy_cache",
    ".pytest_cache",
    ".ruff_cache",
];

const VENDOR_DIRS: &[&str] = &[
    "vendor",
    "vendors",
    "third_party",
    "bower_components",
    "node_modules",
    "dist",
    "build",
];

const VENDOR_LIB_PATTERNS: &[(&str, &str, &str)] = &[
    ("jquery", "jquery", "jquery"),
    ("bootstrap", "bootstrap", "bootstrap"),
    ("chart.js", "chart.js", "chart.js"),
    ("chart.min", "chart.js", "chart.js"),
    ("chart-", "chart.js", "chart.js"),
    ("chartjs", "chart.js", "chart.js"),
    ("lodash", "lodash", "lodash"),
    ("underscore", "lodash", "underscore"),
    ("moment", "dayjs", "moment"),
    ("axios", "axios", "axios"),
    ("datatables", "datatables.net", "datatables"),
    (
        "font-awesome",
        "@fortawesome/fontawesome-free",
        "font-awesome",
    ),
    (
        "fontawesome",
        "@fortawesome/fontawesome-free",
        "fontawesome",
    ),
    ("popper", "@popperjs/core", "popper"),
    ("slick", "slick-carousel", "slick"),
    ("d3", "d3", "d3"),
    ("select2", "select2", "select2"),
];

pub fn should_skip_dir(name: &str) -> bool {
    SKIP_DIRS.contains(&name)
}

pub fn is_minified_asset(path: &Path) -> bool {
    let fname = path
        .file_name()
        .and_then(|n| n.to_str())
        .unwrap_or("")
        .to_ascii_lowercase();
    fname.ends_with(".min.js")
        || fname.ends_with(".min.css")
        || fname.ends_with(".min.mjs")
        || fname.ends_with(".bundle.js")
        || fname.ends_with(".chunk.js")
}

#[derive(Debug, Clone, Default)]
pub struct VendorScanSummary {
    pub detected_vendor_libs: Vec<String>,
    pub vendor_npm_mappings: BTreeMap<String, String>,
    pub skipped_vendor_files: usize,
}

fn match_vendor_lib(token: &str) -> Option<(&'static str, &'static str)> {
    let lower = token.to_ascii_lowercase();
    for &(needle, npm_pkg, canonical) in VENDOR_LIB_PATTERNS {
        if lower.contains(needle) {
            let name = match canonical {
                "chart" => "chart.js",
                other => other,
            };
            return Some((name, npm_pkg));
        }
    }
    None
}

/// Scans vendor directories and minified assets across `root` (without AST-parsing them)
/// to record skipped vendor/minified file counts and canonical vendor libraries for Wave 1 npm mapping.
pub fn detect_vendor_libraries(root: &Path) -> VendorScanSummary {
    if !root.exists() || !root.is_dir() {
        return VendorScanSummary::default();
    }

    let mut detected: BTreeSet<String> = BTreeSet::new();
    let mut mappings: BTreeMap<String, String> = BTreeMap::new();
    let mut skipped_vendor_files: usize = 0;

    fn walk_for_vendor(
        dir: &Path,
        in_vendor_dir: bool,
        depth: usize,
        detected: &mut BTreeSet<String>,
        mappings: &mut BTreeMap<String, String>,
        skipped: &mut usize,
    ) {
        if depth > 6 {
            return;
        }
        let Ok(entries) = fs::read_dir(dir) else {
            return;
        };
        for entry in entries.flatten() {
            let path = entry.path();
            let name = entry.file_name().to_string_lossy().to_string();
            if name == ".git" || name == "target" || name == ".venv" || name == "__pycache__" {
                continue;
            }
            let Ok(ft) = entry.file_type() else {
                continue;
            };
            if ft.is_dir() {
                let child_is_vendor = in_vendor_dir || VENDOR_DIRS.contains(&name.as_str());
                // Avoid traversing deep inside huge node_modules trees; only inspect top level packages
                if name == "node_modules" {
                    if let Ok(pkgs) = fs::read_dir(&path) {
                        for pkg in pkgs.flatten() {
                            let pkg_name = pkg.file_name().to_string_lossy().to_string();
                            *skipped += 1;
                            if let Some((lib, npm)) = match_vendor_lib(&pkg_name) {
                                detected.insert(lib.to_string());
                                mappings.insert(lib.to_string(), npm.to_string());
                            }
                        }
                    }
                    continue;
                }
                walk_for_vendor(
                    &path,
                    child_is_vendor,
                    depth + 1,
                    detected,
                    mappings,
                    skipped,
                );
            } else if ft.is_file() {
                let minified = is_minified_asset(&path);
                if in_vendor_dir || minified {
                    *skipped += 1;
                    if let Some((lib, npm)) = match_vendor_lib(&name) {
                        detected.insert(lib.to_string());
                        mappings.insert(lib.to_string(), npm.to_string());
                    } else if let Some(parent_name) = path
                        .parent()
                        .and_then(|p| p.file_name())
                        .and_then(|n| n.to_str())
                    {
                        if let Some((lib, npm)) = match_vendor_lib(parent_name) {
                            detected.insert(lib.to_string());
                            mappings.insert(lib.to_string(), npm.to_string());
                        }
                    }
                }
            }
        }
    }

    walk_for_vendor(
        root,
        false,
        0,
        &mut detected,
        &mut mappings,
        &mut skipped_vendor_files,
    );

    VendorScanSummary {
        detected_vendor_libs: detected.into_iter().collect(),
        vendor_npm_mappings: mappings,
        skipped_vendor_files,
    }
}

const LEGACY_TYPING_NAMES: &[&str] = &[
    "Optional",
    "List",
    "Dict",
    "Union",
    "Tuple",
    "Set",
    "FrozenSet",
];

const INLINE_HTML_EVENTS: &[&str] = &[
    "onclick",
    "onchange",
    "onsubmit",
    "oninput",
    "onkeyup",
    "onkeydown",
    "onkeypress",
    "onmouseover",
    "onmouseout",
    "onload",
    "onfocus",
    "onblur",
];

pub fn rule_matches_ruleset(rule_id: &str, ruleset_id: &str) -> bool {
    let rs = ruleset_id.trim().to_ascii_lowercase();
    if rs.is_empty() || rs == "all" || rs == "default" {
        return true;
    }
    match rs.as_str() {
        "python" | "in_place_upgrade" | "multihop-cascade" | "06-multihop-cascade" => {
            rule_id.starts_with("pydantic.")
                || rule_id.starts_with("sqlalchemy.")
                || rule_id.starts_with("fastapi.")
                || rule_id.starts_with("python.")
        }
        "pydantic-v1-to-v2" | "pydantic" | "01-pydantic-v1-to-v2" => {
            rule_id.starts_with("pydantic.")
        }
        "sqlalchemy-14-to-20" | "sqlalchemy" | "02-sqlalchemy-14-to-20" => {
            rule_id.starts_with("sqlalchemy.")
        }
        "fastapi-lifespan" | "fastapi" | "03-fastapi-lifespan" => rule_id.starts_with("fastapi."),
        "datetime-utc" | "datetime" | "04-datetime-utc" => rule_id.starts_with("python.datetime."),
        "typing-py312" | "typing" | "05-typing-py312" => {
            rule_id.starts_with("python.typing.") || rule_id == "python.pkg_resources"
        }
        "web"
        | "framework_modernization"
        | "html-to-react-vite"
        | "html-to-nextjs-app"
        | "jquery-dom-to-react-zustand"
        | "08-html-css-js-to-react-vite"
        | "09-html-css-js-to-nextjs-app"
        | "10-jquery-dom-to-react-zustand" => rule_id.starts_with("web."),
        "react-anti-patterns" | "react" => {
            rule_id.starts_with("web.dom.")
                || rule_id.starts_with("web.jquery.")
                || rule_id == "web.html.inline_handler"
                || rule_id == "web.js.var_declaration"
        }
        _ => rule_id.contains(&rs),
    }
}

pub fn collect_source_files(
    root: &Path,
    languages: &[Language],
    path_glob: Option<&str>,
) -> Result<Vec<(PathBuf, String, Language)>> {
    if !root.exists() {
        return Err(MigrateError::InvalidRequest(format!(
            "root_path does not exist: {}",
            root.display()
        )));
    }

    let glob_matcher: Option<GlobMatcher> = match path_glob {
        Some(pattern) if !pattern.trim().is_empty() => {
            let glob = Glob::new(pattern).map_err(|e| MigrateError::InvalidGlob {
                pattern: pattern.to_string(),
                message: e.to_string(),
            })?;
            Some(glob.compile_matcher())
        }
        _ => None,
    };

    let allowed: HashSet<Language> = languages.iter().copied().collect();
    let mut results = Vec::new();

    if root.is_file() {
        if let Some(lang) = Language::from_path(root) {
            if allowed.is_empty() || allowed.contains(&lang) {
                let rel = root
                    .file_name()
                    .and_then(|n| n.to_str())
                    .unwrap_or("")
                    .to_string();
                results.push((root.to_path_buf(), rel, lang));
            }
        }
        return Ok(results);
    }

    let walker = WalkBuilder::new(root)
        .hidden(false)
        .git_ignore(true)
        .git_global(false)
        .git_exclude(false)
        .filter_entry(|entry| {
            if entry.depth() == 0 {
                return true;
            }
            if entry.file_type().is_some_and(|ft| ft.is_dir()) {
                if let Some(name) = entry.file_name().to_str() {
                    return !should_skip_dir(name);
                }
            }
            true
        })
        .build();

    for entry in walker.flatten() {
        if !entry.file_type().is_some_and(|ft| ft.is_file()) {
            continue;
        }
        let abs_path = entry.into_path();
        if is_minified_asset(&abs_path) {
            continue;
        }
        let Some(lang) = Language::from_path(&abs_path) else {
            continue;
        };
        if !allowed.is_empty() && !allowed.contains(&lang) {
            continue;
        }
        let rel = abs_path
            .strip_prefix(root)
            .unwrap_or(&abs_path)
            .to_string_lossy()
            .to_string();
        let rel = normalize_rel_path(&rel);
        if let Some(ref matcher) = glob_matcher {
            if !matcher.is_match(&rel) {
                continue;
            }
        }
        results.push((abs_path, rel, lang));
    }

    results.sort_by(|a, b| a.1.cmp(&b.1));
    Ok(results)
}

pub fn scan_patterns(req: &ScanPatternsRequest) -> Result<ScanPatternsResult> {
    let root = Path::new(&req.root_path);
    let files = collect_source_files(root, &req.languages, req.path_glob.as_deref())?;
    let mut hits = Vec::new();
    let files_scanned = files.len();

    for (abs_path, rel_path, lang) in files {
        let Ok(source) = fs::read_to_string(&abs_path) else {
            continue;
        };
        let mut file_hits = scan_source_str(&rel_path, lang, &source, &req.ruleset_id)?;
        hits.append(&mut file_hits);
    }

    hits.sort_by(|a, b| {
        a.file_path
            .cmp(&b.file_path)
            .then(a.line_start.cmp(&b.line_start))
            .then(a.rule_id.cmp(&b.rule_id))
    });

    let total_hits = hits.len();
    Ok(ScanPatternsResult {
        ruleset_id: req.ruleset_id.clone(),
        root_path: req.root_path.clone(),
        files_scanned,
        total_hits,
        hits,
    })
}

pub fn scan_source_str(
    file_path: &str,
    lang: Language,
    source: &str,
    ruleset_id: &str,
) -> Result<Vec<DeprecationHit>> {
    let tree = parse_source(lang, source)?;
    let root = tree.root_node();
    let mut hits = Vec::new();
    let mut scope_stack: Vec<String> = Vec::new();
    let meta = HitMeta {
        ruleset_id,
        file_path,
        lang,
        source,
    };

    match lang {
        Language::Python => {
            walk_python(root, &meta, &mut scope_stack, &mut hits);
        }
        Language::Html => {
            walk_html(root, &meta, &mut hits);
        }
        Language::Js | Language::Ts | Language::Tsx => {
            walk_js_ts(root, &meta, &mut scope_stack, &mut hits);
        }
        Language::Css => {}
    }

    Ok(hits)
}

fn current_fqn(file_path: &str, scope_stack: &[String]) -> String {
    let module_stem = file_path
        .trim_end_matches(".py")
        .trim_end_matches(".tsx")
        .trim_end_matches(".ts")
        .trim_end_matches(".jsx")
        .trim_end_matches(".js")
        .trim_end_matches(".html")
        .replace('/', ".");
    if scope_stack.is_empty() {
        module_stem
    } else {
        format!("{}.{}", module_stem, scope_stack.join("."))
    }
}

struct HitMeta<'a> {
    ruleset_id: &'a str,
    file_path: &'a str,
    lang: Language,
    source: &'a str,
}

fn push_hit(
    hits: &mut Vec<DeprecationHit>,
    meta: &HitMeta<'_>,
    symbol_fqn: String,
    node: Node<'_>,
    rule_id: &str,
    replacement_hint: &str,
) {
    if !rule_matches_ruleset(rule_id, meta.ruleset_id) {
        return;
    }
    let snippet_raw = node_text(node, meta.source).trim();
    let snippet = if snippet_raw.len() > 160 {
        format!("{}...", &snippet_raw[..157])
    } else {
        snippet_raw.to_string()
    };
    hits.push(DeprecationHit {
        file_path: meta.file_path.to_string(),
        language: meta.lang,
        symbol_fqn,
        line_start: node.start_position().row + 1,
        line_end: node.end_position().row + 1,
        rule_id: rule_id.to_string(),
        matched_snippet: snippet,
        replacement_hint: replacement_hint.to_string(),
    });
}

fn walk_python(
    node: Node<'_>,
    meta: &HitMeta<'_>,
    scope_stack: &mut Vec<String>,
    hits: &mut Vec<DeprecationHit>,
) {
    let kind = node.kind();
    let source = meta.source;
    let file_path = meta.file_path;

    // Never match inside comments or strings
    if kind == "comment" || kind == "string" {
        return;
    }

    let mut pushed_scope = false;

    match kind {
        "class_definition" => {
            if let Some(name_node) = node.child_by_field_name("name") {
                let class_name = node_text(name_node, source);
                if class_name == "Config" && !scope_stack.is_empty() {
                    let fqn = format!("{}.Config", current_fqn(file_path, scope_stack));
                    push_hit(
                        hits,
                        meta,
                        fqn,
                        node,
                        "pydantic.v1.class_config",
                        "Replace nested `class Config:` with `model_config = ConfigDict(...)`",
                    );
                }
                scope_stack.push(class_name.to_string());
                pushed_scope = true;
            }
        }
        "function_definition" => {
            if let Some(name_node) = node.child_by_field_name("name") {
                scope_stack.push(node_text(name_node, source).to_string());
                pushed_scope = true;
            }
        }
        "decorator" => {
            let text = node_text(node, source);
            let fqn = current_fqn(file_path, scope_stack);
            if let Some(expr) = decorator_expression(node) {
                let target_name = match expr.kind() {
                    "call" => expr
                        .child_by_field_name("function")
                        .map(|f| node_text(f, source))
                        .unwrap_or(""),
                    _ => node_text(expr, source),
                };
                let leaf = target_name.rsplit('.').next().unwrap_or(target_name);
                match leaf {
                    "validator" => {
                        push_hit(
                            hits,
                            meta,
                            fqn,
                            node,
                            "pydantic.v1.validator",
                            "Replace `@validator(...)` with `@field_validator(...)` and `@classmethod`",
                        );
                    }
                    "root_validator" => {
                        push_hit(
                            hits,
                            meta,
                            fqn,
                            node,
                            "pydantic.v1.root_validator",
                            "Replace `@root_validator` with `@model_validator(mode=\"before\"|\"after\")`",
                        );
                    }
                    "on_event" if text.contains(".on_event") => {
                        push_hit(
                            hits,
                            meta,
                            fqn,
                            node,
                            "fastapi.on_event",
                            "Replace `@app.on_event(...)` with `@asynccontextmanager async def lifespan(app: FastAPI):`",
                        );
                    }
                    _ => {}
                }
            }
        }
        "call" => {
            if let Some(func) = node.child_by_field_name("function") {
                let fqn = current_fqn(file_path, scope_stack);
                match func.kind() {
                    "attribute" => {
                        let attr_name = func
                            .child_by_field_name("attribute")
                            .map(|a| node_text(a, source))
                            .unwrap_or("");
                        let obj_text = func
                            .child_by_field_name("object")
                            .map(|o| node_text(o, source))
                            .unwrap_or("");
                        match attr_name {
                            "dict" => {
                                push_hit(
                                    hits,
                                    meta,
                                    fqn,
                                    node,
                                    "pydantic.v1.dict_call",
                                    "Replace `.dict(...)` with `.model_dump(...)`",
                                );
                            }
                            "parse_obj" => {
                                push_hit(
                                    hits,
                                    meta,
                                    fqn,
                                    node,
                                    "pydantic.v1.parse_obj",
                                    "Replace `.parse_obj(...)` with `.model_validate(...)`",
                                );
                            }
                            "query" => {
                                push_hit(
                                    hits,
                                    meta,
                                    fqn,
                                    node,
                                    "sqlalchemy.v14.session_query",
                                    "Replace `session.query(...)` with SQLAlchemy 2.0 `session.execute(select(...))`",
                                );
                            }
                            "declarative_base" => {
                                push_hit(
                                    hits,
                                    meta,
                                    fqn,
                                    node,
                                    "sqlalchemy.v14.declarative_base",
                                    "Replace `declarative_base()` with `class Base(DeclarativeBase): pass`",
                                );
                            }
                            "utcnow" if obj_text.ends_with("datetime") => {
                                push_hit(
                                    hits,
                                    meta,
                                    fqn,
                                    node,
                                    "python.datetime.utcnow",
                                    "Replace `datetime.utcnow()` with `datetime.now(UTC)`",
                                );
                            }
                            "utcfromtimestamp" if obj_text.ends_with("datetime") => {
                                push_hit(
                                    hits,
                                    meta,
                                    fqn,
                                    node,
                                    "python.datetime.utcfromtimestamp",
                                    "Replace `datetime.utcfromtimestamp(ts)` with `datetime.fromtimestamp(ts, tz=UTC)`",
                                );
                            }
                            _ => {}
                        }
                    }
                    "identifier" => {
                        let fn_name = node_text(func, source);
                        if fn_name == "declarative_base" {
                            push_hit(
                                hits,
                                meta,
                                fqn,
                                node,
                                "sqlalchemy.v14.declarative_base",
                                "Replace `declarative_base()` with `class Base(DeclarativeBase): pass`",
                            );
                        }
                    }
                    _ => {}
                }
            }
        }
        "import_from_statement" => {
            let fqn = current_fqn(file_path, scope_stack);
            let module_name = node
                .child_by_field_name("module_name")
                .map(|m| node_text(m, source))
                .unwrap_or("");
            if module_name == "typing" {
                let mut cursor = node.walk();
                let mut found_legacy = Vec::new();
                for child in node.children(&mut cursor) {
                    if child.kind() == "dotted_name" || child.kind() == "aliased_import" {
                        if Some(child) == node.child_by_field_name("module_name") {
                            continue;
                        }
                        let imported = if child.kind() == "aliased_import" {
                            child
                                .child_by_field_name("name")
                                .map(|n| node_text(n, source))
                                .unwrap_or("")
                        } else {
                            node_text(child, source)
                        };
                        if LEGACY_TYPING_NAMES.contains(&imported) {
                            found_legacy.push(imported);
                        }
                    }
                }
                if !found_legacy.is_empty() {
                    push_hit(
                        hits,
                        meta,
                        fqn,
                        node,
                        "python.typing.legacy_import",
                        "Replace legacy `typing.Optional/List/Dict/Union` with PEP 604/585 (`X | None`, `list[...]`, `dict[...]`, `A | B`)",
                    );
                }
            } else if module_name == "pkg_resources" || module_name.starts_with("pkg_resources.") {
                push_hit(
                    hits,
                    meta,
                    fqn,
                    node,
                    "python.pkg_resources",
                    "Replace `pkg_resources` with standard library `importlib.metadata` / `importlib.resources`",
                );
            } else if module_name.starts_with("sqlalchemy") {
                let import_text = node_text(node, source);
                if import_text.contains("declarative_base") {
                    push_hit(
                        hits,
                        meta,
                        fqn,
                        node,
                        "sqlalchemy.v14.declarative_base",
                        "Replace `declarative_base` import with `from sqlalchemy.orm import DeclarativeBase`",
                    );
                }
            }
        }
        "import_statement" => {
            let fqn = current_fqn(file_path, scope_stack);
            let mut cursor = node.walk();
            for child in node.children(&mut cursor) {
                if child.kind() == "dotted_name" || child.kind() == "aliased_import" {
                    let mod_name = if child.kind() == "aliased_import" {
                        child
                            .child_by_field_name("name")
                            .map(|n| node_text(n, source))
                            .unwrap_or("")
                    } else {
                        node_text(child, source)
                    };
                    if mod_name == "pkg_resources" || mod_name.starts_with("pkg_resources.") {
                        push_hit(
                            hits,
                            meta,
                            fqn.clone(),
                            node,
                            "python.pkg_resources",
                            "Replace `import pkg_resources` with `import importlib.metadata`",
                        );
                    }
                }
            }
        }
        "attribute" => {
            let obj = node
                .child_by_field_name("object")
                .map(|o| node_text(o, source))
                .unwrap_or("");
            let attr = node
                .child_by_field_name("attribute")
                .map(|a| node_text(a, source))
                .unwrap_or("");
            if obj == "typing" && LEGACY_TYPING_NAMES.contains(&attr) {
                push_hit(
                    hits,
                    meta,
                    current_fqn(file_path, scope_stack),
                    node,
                    "python.typing.legacy_usage",
                    "Replace `typing.Optional/List/Dict/Union` with PEP 604/585 built-in syntax",
                );
            } else if obj.ends_with("datetime") && matches!(attr, "utcnow" | "utcfromtimestamp") {
                let is_call_fn = node
                    .parent()
                    .filter(|p| p.kind() == "call")
                    .and_then(|p| p.child_by_field_name("function"))
                    .is_some_and(|f| f == node);
                if !is_call_fn {
                    let (rule_id, hint) = if attr == "utcnow" {
                        (
                            "python.datetime.utcnow",
                            "Replace `datetime.utcnow` with `lambda: datetime.now(UTC)`",
                        )
                    } else {
                        (
                            "python.datetime.utcfromtimestamp",
                            "Replace `datetime.utcfromtimestamp` with `datetime.fromtimestamp(..., tz=UTC)`",
                        )
                    };
                    push_hit(
                        hits,
                        meta,
                        current_fqn(file_path, scope_stack),
                        node,
                        rule_id,
                        hint,
                    );
                }
            }
        }
        _ => {}
    }

    let mut cursor = node.walk();
    for child in node.children(&mut cursor) {
        walk_python(child, meta, scope_stack, hits);
    }

    if pushed_scope {
        scope_stack.pop();
    }
}

fn decorator_expression(decorator: Node<'_>) -> Option<Node<'_>> {
    let mut cursor = decorator.walk();
    let found = decorator
        .children(&mut cursor)
        .find(|child| child.is_named());
    found
}

fn walk_html(node: Node<'_>, meta: &HitMeta<'_>, hits: &mut Vec<DeprecationHit>) {
    if node.kind() == "comment" {
        return;
    }

    if node.kind() == "attribute" {
        let mut cursor = node.walk();
        for child in node.children(&mut cursor) {
            if child.kind() == "attribute_name" {
                let attr_name = node_text(child, meta.source).to_ascii_lowercase();
                if INLINE_HTML_EVENTS.contains(&attr_name.as_str()) {
                    push_hit(
                        hits,
                        meta,
                        format!("{}#{}", meta.file_path, attr_name),
                        node,
                        "web.html.inline_handler",
                        "Replace inline HTML event handler with declarative React event prop (`onClick={...}` / `onChange={...}`)",
                    );
                }
            }
        }
    }

    let mut cursor = node.walk();
    for child in node.children(&mut cursor) {
        walk_html(child, meta, hits);
    }
}

fn walk_js_ts(
    node: Node<'_>,
    meta: &HitMeta<'_>,
    scope_stack: &mut Vec<String>,
    hits: &mut Vec<DeprecationHit>,
) {
    let kind = node.kind();
    let source = meta.source;
    let file_path = meta.file_path;

    if kind == "comment" || kind == "string" || kind == "template_string" {
        return;
    }

    let mut pushed_scope = false;

    match kind {
        "function_declaration" | "class_declaration" | "method_definition" => {
            if let Some(name_node) = node.child_by_field_name("name") {
                scope_stack.push(node_text(name_node, source).to_string());
                pushed_scope = true;
            }
        }
        "variable_declarator" => {
            if let (Some(name_node), Some(val_node)) = (
                node.child_by_field_name("name"),
                node.child_by_field_name("value"),
            ) {
                if matches!(val_node.kind(), "arrow_function" | "function_expression") {
                    scope_stack.push(node_text(name_node, source).to_string());
                    pushed_scope = true;
                }
            }
        }
        "call_expression" => {
            if let Some(func) = node.child_by_field_name("function") {
                let fqn = current_fqn(file_path, scope_stack);
                match func.kind() {
                    "member_expression" => {
                        let obj = func
                            .child_by_field_name("object")
                            .map(|o| node_text(o, source))
                            .unwrap_or("");
                        let prop = func
                            .child_by_field_name("property")
                            .map(|p| node_text(p, source))
                            .unwrap_or("");
                        if (obj == "document" || obj.ends_with(".document"))
                            && prop == "getElementById"
                        {
                            push_hit(
                                hits,
                                meta,
                                fqn,
                                node,
                                "web.dom.get_element_by_id",
                                "Replace `document.getElementById(...)` with React state/props or `useRef`",
                            );
                        } else if (obj == "document" || obj.ends_with(".document"))
                            && matches!(prop, "querySelector" | "querySelectorAll")
                        {
                            push_hit(
                                hits,
                                meta,
                                fqn,
                                node,
                                "web.dom.query_selector",
                                "Replace `document.querySelector(...)` with declarative React components and state",
                            );
                        } else if matches!(obj, "$" | "jQuery")
                            && matches!(prop, "ajax" | "get" | "post" | "getJSON")
                        {
                            push_hit(
                                hits,
                                meta,
                                fqn,
                                node,
                                "web.jquery.ajax",
                                "Replace `$.ajax(...)` with typed `fetch(...)` inside an async hook or store action",
                            );
                        }
                    }
                    "identifier" => {
                        let name = node_text(func, source);
                        if matches!(name, "$" | "jQuery") {
                            push_hit(
                                hits,
                                meta,
                                fqn,
                                node,
                                "web.jquery.selector",
                                "Replace jQuery `$(...)` DOM manipulation with declarative React state and JSX",
                            );
                        }
                    }
                    _ => {}
                }
            }
        }
        "member_expression" => {
            let prop = node
                .child_by_field_name("property")
                .map(|p| node_text(p, source))
                .unwrap_or("");
            if matches!(prop, "innerHTML" | "outerHTML") {
                push_hit(
                    hits,
                    meta,
                    current_fqn(file_path, scope_stack),
                    node,
                    "web.dom.inner_html",
                    "Replace `.innerHTML` mutation with safe declarative JSX rendering",
                );
            }
        }
        "jsx_attribute" => {
            let mut cursor = node.walk();
            for child in node.children(&mut cursor) {
                if matches!(child.kind(), "property_identifier" | "identifier") {
                    let attr_name = node_text(child, source);
                    if attr_name == "dangerouslySetInnerHTML" {
                        push_hit(
                            hits,
                            meta,
                            current_fqn(file_path, scope_stack),
                            node,
                            "web.dom.inner_html",
                            "Remove `dangerouslySetInnerHTML` and render structured JSX elements safely",
                        );
                    } else if INLINE_HTML_EVENTS.contains(&attr_name) {
                        push_hit(
                            hits,
                            meta,
                            current_fqn(file_path, scope_stack),
                            node,
                            "web.html.inline_handler",
                            "Use camelCase React event handler props (`onClick`, `onChange`) instead of lowercase inline HTML attributes",
                        );
                    }
                }
            }
        }
        "variable_declaration" => {
            if let Some(first) = node.child(0) {
                if node_text(first, source) == "var" {
                    push_hit(
                        hits,
                        meta,
                        current_fqn(file_path, scope_stack),
                        node,
                        "web.js.var_declaration",
                        "Replace `var` declaration with block-scoped `const` or `let`",
                    );
                }
            }
        }
        _ => {}
    }

    let mut cursor = node.walk();
    for child in node.children(&mut cursor) {
        walk_js_ts(child, meta, scope_stack, hits);
    }

    if pushed_scope {
        scope_stack.pop();
    }
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct ReferenceMatch {
    pub file_path: String,
    pub line_number: usize,
    pub line_text: String,
}

/// Parallel-ready ripgrep-engine (`grep-searcher`) reference lookup across a repository.
pub fn find_references(root_path: &Path, pattern: &str) -> Result<Vec<ReferenceMatch>> {
    let matcher = RegexMatcher::new(pattern).map_err(|e| {
        MigrateError::InvalidRequest(format!("invalid regex pattern '{}': {}", pattern, e))
    })?;
    let mut searcher = Searcher::new();
    let mut matches = Vec::new();

    let walker = WalkBuilder::new(root_path)
        .hidden(false)
        .git_ignore(true)
        .filter_entry(|entry| {
            if entry.depth() == 0 {
                return true;
            }
            if entry.file_type().is_some_and(|ft| ft.is_dir()) {
                if let Some(name) = entry.file_name().to_str() {
                    return !should_skip_dir(name);
                }
            }
            true
        })
        .build();

    for entry in walker.flatten() {
        if !entry.file_type().is_some_and(|ft| ft.is_file()) {
            continue;
        }
        let abs_path = entry.into_path();
        let rel = normalize_rel_path(
            &abs_path
                .strip_prefix(root_path)
                .unwrap_or(&abs_path)
                .to_string_lossy(),
        );
        let _ = searcher.search_path(
            &matcher,
            &abs_path,
            UTF8(|line_num, line| {
                matches.push(ReferenceMatch {
                    file_path: rel.clone(),
                    line_number: line_num as usize,
                    line_text: line.trim().to_string(),
                });
                Ok(true)
            }),
        );
    }

    matches.sort_by(|a, b| {
        a.file_path
            .cmp(&b.file_path)
            .then(a.line_number.cmp(&b.line_number))
    });
    Ok(matches)
}
