use crate::error::Result;
use crate::models::{
    DependencyGraph, ExtractGraphRequest, GraphEdge, GraphNode, Language, SharedHtmlFragment, Track,
};
use crate::parser::{node_text, normalize_rel_path, parse_source};
use crate::scanner::{collect_source_files, scan_source_str};
use serde_json::json;
use std::collections::{BTreeMap, BTreeSet, HashMap};
use std::fs;
use std::path::{Path, PathBuf};
use tree_sitter::Node;

fn make_props(pairs: Vec<(&str, serde_json::Value)>) -> BTreeMap<String, serde_json::Value> {
    pairs.into_iter().map(|(k, v)| (k.to_string(), v)).collect()
}

pub fn extract_dependency_graph(req: &ExtractGraphRequest) -> Result<DependencyGraph> {
    let root = Path::new(&req.root_path);
    match req.track {
        Track::InPlaceUpgrade => extract_python_graph(
            root,
            req.ruleset_id.as_deref().unwrap_or("python"),
            "in_place_upgrade",
        ),
        Track::FrameworkModernization => extract_web_graph(
            root,
            req.ruleset_id.as_deref().unwrap_or("web"),
            "framework_modernization",
        ),
        Track::Custom => {
            // Auto-detect based on predominant files in workspace
            let all_files = collect_source_files(root, &[], None)?;
            let py_count = all_files
                .iter()
                .filter(|(_, _, l)| *l == Language::Python)
                .count();
            let web_count = all_files.iter().filter(|(_, _, l)| l.is_web()).count();
            if web_count > py_count {
                extract_web_graph(root, req.ruleset_id.as_deref().unwrap_or("all"), "custom")
            } else {
                extract_python_graph(root, req.ruleset_id.as_deref().unwrap_or("all"), "custom")
            }
        }
    }
}

fn python_module_name(rel_path: &str) -> String {
    let stripped = rel_path.strip_suffix(".py").unwrap_or(rel_path);
    let stripped = stripped
        .strip_suffix("/__init__")
        .unwrap_or(stripped)
        .trim_matches('/');
    stripped.replace('/', ".")
}

fn resolve_python_import(
    importer_rel: &str,
    import_spec: &str,
    module_to_path: &HashMap<String, String>,
) -> Option<String> {
    let spec = import_spec.trim();
    if spec.is_empty() {
        return None;
    }

    // Handle relative imports: `.schemas`, `..shared.schemas`
    if spec.starts_with('.') {
        let dots = spec.chars().take_while(|&c| c == '.').count();
        let rest = &spec[dots..];
        let importer_dir = Path::new(importer_rel)
            .parent()
            .unwrap_or_else(|| Path::new(""));
        let mut base_parts: Vec<&str> = importer_dir
            .iter()
            .filter_map(|p| p.to_str())
            .filter(|s| !s.is_empty())
            .collect();
        // 1 dot = current package; 2 dots = pop 1 level; etc.
        let pops = dots.saturating_sub(1);
        for _ in 0..pops {
            base_parts.pop();
        }
        if !rest.is_empty() {
            for part in rest.split('.') {
                if !part.is_empty() {
                    base_parts.push(part);
                }
            }
        }
        let candidate = base_parts.join(".");
        return match_longest_module(&candidate, module_to_path);
    }

    match_longest_module(spec, module_to_path)
}

fn match_longest_module(dotted: &str, module_to_path: &HashMap<String, String>) -> Option<String> {
    if let Some(p) = module_to_path.get(dotted) {
        return Some(p.clone());
    }
    // Try progressively stripping suffix (e.g., `shared.schemas.OrderModel` -> `shared.schemas`)
    let mut current = dotted;
    while let Some((prefix, _)) = current.rsplit_once('.') {
        if let Some(p) = module_to_path.get(prefix) {
            return Some(p.clone());
        }
        current = prefix;
    }
    None
}

fn extract_python_graph(
    root: &Path,
    ruleset_id: &str,
    track_label: &str,
) -> Result<DependencyGraph> {
    let files = collect_source_files(root, &[Language::Python], None)?;
    let files_scanned = files.len();

    let mut module_to_path: HashMap<String, String> = HashMap::new();
    for (_, rel, _) in &files {
        let mod_name = python_module_name(rel);
        module_to_path.insert(mod_name.clone(), rel.clone());
        // Also index without leading `src.` if repo uses src layout
        if let Some(stripped) = mod_name.strip_prefix("src.") {
            module_to_path
                .entry(stripped.to_string())
                .or_insert_with(|| rel.clone());
        }
    }

    let mut nodes: BTreeMap<String, GraphNode> = BTreeMap::new();
    let mut edges_set: BTreeSet<(String, String, String)> = BTreeSet::new();
    let mut edges: Vec<GraphEdge> = Vec::new();
    let mut known_symbols: HashMap<String, String> = HashMap::new(); // simple name -> fqn
    let mut pending_calls: Vec<(String, String)> = Vec::new();
    let mut pending_inherits: Vec<(String, String)> = Vec::new();

    for (abs_path, rel_path, _) in &files {
        let mod_id = format!("module:{}", rel_path);
        let mod_name = python_module_name(rel_path);
        nodes.insert(
            mod_id.clone(),
            GraphNode {
                id: mod_id.clone(),
                label: "Module".to_string(),
                properties: make_props(vec![
                    ("path", json!(rel_path)),
                    ("module_name", json!(mod_name)),
                    ("migration_status", json!("pending")),
                ]),
            },
        );

        let Ok(source) = fs::read_to_string(abs_path) else {
            continue;
        };
        let tree = parse_source(Language::Python, &source)?;
        let mut scope_stack = Vec::new();
        let mut raw_imports = Vec::new();

        collect_python_ast_entities(
            tree.root_node(),
            rel_path,
            &mod_name,
            &source,
            &mut scope_stack,
            &mut nodes,
            &mut known_symbols,
            &mut raw_imports,
            &mut pending_calls,
            &mut pending_inherits,
        );

        for imp in raw_imports {
            if let Some(target_rel) = resolve_python_import(rel_path, &imp, &module_to_path) {
                if target_rel != *rel_path {
                    let target_id = format!("module:{}", target_rel);
                    let key = (mod_id.clone(), target_id.clone(), "IMPORTS".to_string());
                    if edges_set.insert(key) {
                        edges.push(GraphEdge {
                            source: mod_id.clone(),
                            target: target_id,
                            relation: "IMPORTS".to_string(),
                            properties: make_props(vec![("import_spec", json!(imp))]),
                        });
                    }
                }
            }
        }

        // Attach DeprecatedAPI nodes and USES_DEPRECATED edges
        let hits = scan_source_str(rel_path, Language::Python, &source, ruleset_id)?;
        for hit in hits {
            let api_id = format!("deprecated:{}", hit.rule_id);
            let library = hit.rule_id.split('.').next().unwrap_or("python");
            nodes.entry(api_id.clone()).or_insert_with(|| GraphNode {
                id: api_id.clone(),
                label: "DeprecatedAPI".to_string(),
                properties: make_props(vec![
                    ("rule_id", json!(hit.rule_id)),
                    ("library", json!(library)),
                    ("replacement_hint", json!(hit.replacement_hint)),
                ]),
            });

            let sym_id = format!("symbol:{}", hit.symbol_fqn);
            let source_id = if nodes.contains_key(&sym_id) {
                sym_id
            } else {
                mod_id.clone()
            };
            let key = (
                source_id.clone(),
                api_id.clone(),
                "USES_DEPRECATED".to_string(),
            );
            if edges_set.insert(key) {
                edges.push(GraphEdge {
                    source: source_id,
                    target: api_id,
                    relation: "USES_DEPRECATED".to_string(),
                    properties: make_props(vec![
                        ("file_path", json!(hit.file_path)),
                        ("line_start", json!(hit.line_start)),
                    ]),
                });
            }
        }
    }

    for (caller_fqn, callee_name) in pending_calls {
        if let Some(callee_fqn) = known_symbols.get(&callee_name) {
            if caller_fqn != *callee_fqn {
                let src = format!("symbol:{}", caller_fqn);
                let dst = format!("symbol:{}", callee_fqn);
                let key = (src.clone(), dst.clone(), "CALLS".to_string());
                if edges_set.insert(key) {
                    edges.push(GraphEdge {
                        source: src,
                        target: dst,
                        relation: "CALLS".to_string(),
                        properties: BTreeMap::new(),
                    });
                }
            }
        }
    }

    for (child_fqn, base_name) in pending_inherits {
        if let Some(parent_fqn) = known_symbols.get(&base_name) {
            if child_fqn != *parent_fqn {
                let src = format!("symbol:{}", child_fqn);
                let dst = format!("symbol:{}", parent_fqn);
                let key = (src.clone(), dst.clone(), "INHERITS".to_string());
                if edges_set.insert(key) {
                    edges.push(GraphEdge {
                        source: src,
                        target: dst,
                        relation: "INHERITS".to_string(),
                        properties: BTreeMap::new(),
                    });
                }
            }
        }
    }

    Ok(DependencyGraph {
        track: track_label.to_string(),
        root_path: root.display().to_string(),
        nodes: nodes.into_values().collect(),
        edges,
        files_scanned,
    })
}

#[allow(clippy::too_many_arguments)]
fn collect_python_ast_entities(
    node: Node<'_>,
    rel_path: &str,
    mod_name: &str,
    source: &str,
    scope_stack: &mut Vec<String>,
    nodes: &mut BTreeMap<String, GraphNode>,
    known_symbols: &mut HashMap<String, String>,
    raw_imports: &mut Vec<String>,
    pending_calls: &mut Vec<(String, String)>,
    pending_inherits: &mut Vec<(String, String)>,
) {
    let kind = node.kind();
    if kind == "comment" || kind == "string" {
        return;
    }

    let mut pushed = false;

    match kind {
        "class_definition" => {
            if let Some(name_node) = node.child_by_field_name("name") {
                let name = node_text(name_node, source);
                scope_stack.push(name.to_string());
                pushed = true;
                let fqn = format!("{}.{}", mod_name, scope_stack.join("."));
                let id = format!("symbol:{}", fqn);
                nodes.insert(
                    id,
                    GraphNode {
                        id: format!("symbol:{}", fqn),
                        label: "Symbol".to_string(),
                        properties: make_props(vec![
                            ("fqn", json!(fqn)),
                            ("kind", json!("class")),
                            ("file_path", json!(rel_path)),
                            ("line_start", json!(node.start_position().row + 1)),
                        ]),
                    },
                );
                known_symbols
                    .entry(name.to_string())
                    .or_insert_with(|| fqn.clone());
                if let Some(superclasses) = node.child_by_field_name("superclasses") {
                    let mut sc_cursor = superclasses.walk();
                    for child in superclasses.children(&mut sc_cursor) {
                        if matches!(child.kind(), "identifier" | "attribute") {
                            let base = node_text(child, source)
                                .rsplit('.')
                                .next()
                                .unwrap_or("")
                                .to_string();
                            if !base.is_empty() {
                                pending_inherits.push((fqn.clone(), base));
                            }
                        }
                    }
                }
            }
        }
        "function_definition" => {
            if let Some(name_node) = node.child_by_field_name("name") {
                let name = node_text(name_node, source);
                let sym_kind = if scope_stack.is_empty() {
                    "function"
                } else {
                    "method"
                };
                scope_stack.push(name.to_string());
                pushed = true;
                let fqn = format!("{}.{}", mod_name, scope_stack.join("."));
                nodes.insert(
                    format!("symbol:{}", fqn),
                    GraphNode {
                        id: format!("symbol:{}", fqn),
                        label: "Symbol".to_string(),
                        properties: make_props(vec![
                            ("fqn", json!(fqn)),
                            ("kind", json!(sym_kind)),
                            ("file_path", json!(rel_path)),
                            ("line_start", json!(node.start_position().row + 1)),
                        ]),
                    },
                );
                known_symbols.entry(name.to_string()).or_insert(fqn);
            }
        }
        "import_statement" => {
            let mut cursor = node.walk();
            for child in node.children(&mut cursor) {
                if child.kind() == "dotted_name" {
                    raw_imports.push(node_text(child, source).to_string());
                } else if child.kind() == "aliased_import" {
                    if let Some(n) = child.child_by_field_name("name") {
                        raw_imports.push(node_text(n, source).to_string());
                    }
                }
            }
        }
        "import_from_statement" => {
            let mut base_module = String::new();
            let mut imported_names = Vec::new();
            let mod_field = node.child_by_field_name("module_name");
            if let Some(mf) = mod_field {
                base_module = node_text(mf, source).to_string();
            }
            let mut cursor = node.walk();
            for child in node.children(&mut cursor) {
                if Some(child) == mod_field {
                    continue;
                }
                if child.kind() == "relative_import" && base_module.is_empty() {
                    base_module = node_text(child, source).to_string();
                } else if child.kind() == "dotted_name" {
                    imported_names.push(node_text(child, source).to_string());
                } else if child.kind() == "aliased_import" {
                    if let Some(n) = child.child_by_field_name("name") {
                        imported_names.push(node_text(n, source).to_string());
                    }
                }
            }
            if !base_module.is_empty() {
                raw_imports.push(base_module.clone());
                for name in imported_names {
                    let combined = if base_module.ends_with('.') {
                        format!("{}{}", base_module, name)
                    } else {
                        format!("{}.{}", base_module, name)
                    };
                    raw_imports.push(combined);
                }
            }
        }
        "call" if !scope_stack.is_empty() => {
            if let Some(func) = node.child_by_field_name("function") {
                let callee = match func.kind() {
                    "identifier" => node_text(func, source),
                    "attribute" => func
                        .child_by_field_name("attribute")
                        .map(|a| node_text(a, source))
                        .unwrap_or(""),
                    _ => "",
                };
                if !callee.is_empty() {
                    let caller_fqn = format!("{}.{}", mod_name, scope_stack.join("."));
                    pending_calls.push((caller_fqn, callee.to_string()));
                }
            }
        }
        _ => {}
    }

    let mut cursor = node.walk();
    for child in node.children(&mut cursor) {
        collect_python_ast_entities(
            child,
            rel_path,
            mod_name,
            source,
            scope_stack,
            nodes,
            known_symbols,
            raw_imports,
            pending_calls,
            pending_inherits,
        );
    }

    if pushed {
        scope_stack.pop();
    }
}

pub fn infer_html_route(rel_path: &str) -> String {
    let path = Path::new(rel_path);
    let stem = path
        .file_stem()
        .and_then(|s| s.to_str())
        .unwrap_or("index")
        .to_ascii_lowercase();
    let parent = path
        .parent()
        .and_then(|p| p.to_str())
        .unwrap_or("")
        .trim_matches('/')
        .to_ascii_lowercase();

    match (parent.is_empty(), stem.as_str()) {
        (true, "index") => "/".to_string(),
        (true, s) => format!("/{}", s),
        (false, "index") => format!("/{}", parent),
        (false, s) => format!("/{}/{}", parent, s),
    }
}

fn resolve_web_asset(page_rel: &str, asset_href: &str) -> Option<String> {
    let href = asset_href.trim().trim_matches('"').trim_matches('\'');
    if href.is_empty()
        || href.starts_with("http://")
        || href.starts_with("https://")
        || href.starts_with("//")
        || href.starts_with("data:")
    {
        return None;
    }
    let clean = href.split('?').next().unwrap_or(href);
    let clean = clean.split('#').next().unwrap_or(clean);
    if let Some(stripped) = clean.strip_prefix('/') {
        return Some(normalize_rel_path(stripped));
    }
    let parent = Path::new(page_rel)
        .parent()
        .unwrap_or_else(|| Path::new(""));
    let joined: PathBuf = parent.join(clean);
    let mut normalized_parts: Vec<String> = Vec::new();
    for comp in joined.components() {
        match comp {
            std::path::Component::Normal(s) => {
                normalized_parts.push(s.to_string_lossy().to_string());
            }
            std::path::Component::ParentDir => {
                normalized_parts.pop();
            }
            _ => {}
        }
    }
    Some(normalized_parts.join("/"))
}

fn extract_web_graph(root: &Path, ruleset_id: &str, track_label: &str) -> Result<DependencyGraph> {
    let web_langs = [
        Language::Html,
        Language::Css,
        Language::Js,
        Language::Ts,
        Language::Tsx,
    ];
    let files = collect_source_files(root, &web_langs, None)?;
    let files_scanned = files.len();

    let mut nodes: BTreeMap<String, GraphNode> = BTreeMap::new();
    let mut edges_set: BTreeSet<(String, String, String)> = BTreeSet::new();
    let mut edges: Vec<GraphEdge> = Vec::new();

    for (abs_path, rel_path, lang) in &files {
        let Ok(source) = fs::read_to_string(abs_path) else {
            continue;
        };

        match lang {
            Language::Html => {
                let route = infer_html_route(rel_path);
                let page_id = format!("page:{}", rel_path);
                nodes.insert(
                    page_id.clone(),
                    GraphNode {
                        id: page_id.clone(),
                        label: "Page".to_string(),
                        properties: make_props(vec![
                            ("path", json!(rel_path)),
                            ("route", json!(route)),
                        ]),
                    },
                );
                let route_id = format!("route:{}", route);
                nodes.insert(
                    route_id.clone(),
                    GraphNode {
                        id: route_id.clone(),
                        label: "Route".to_string(),
                        properties: make_props(vec![
                            ("path", json!(route)),
                            ("source_page", json!(rel_path)),
                        ]),
                    },
                );

                let tree = parse_source(Language::Html, &source)?;
                extract_html_relations(
                    tree.root_node(),
                    rel_path,
                    &page_id,
                    &source,
                    &mut nodes,
                    &mut edges_set,
                    &mut edges,
                );
            }
            Language::Css => {
                let style_id = format!("stylesheet:{}", rel_path);
                let mut custom_props = Vec::new();
                if let Ok(tree) = parse_source(Language::Css, &source) {
                    collect_css_custom_properties(tree.root_node(), &source, &mut custom_props);
                }
                custom_props.sort();
                custom_props.dedup();
                nodes.insert(
                    style_id.clone(),
                    GraphNode {
                        id: style_id,
                        label: "Stylesheet".to_string(),
                        properties: make_props(vec![
                            ("path", json!(rel_path)),
                            ("custom_properties", json!(custom_props)),
                        ]),
                    },
                );
            }
            Language::Js | Language::Ts | Language::Tsx => {
                let script_id = format!("script:{}", rel_path);
                nodes.insert(
                    script_id.clone(),
                    GraphNode {
                        id: script_id.clone(),
                        label: "Script".to_string(),
                        properties: make_props(vec![
                            ("path", json!(rel_path)),
                            ("language", json!(lang.as_str())),
                        ]),
                    },
                );

                let tree = parse_source(*lang, &source)?;
                extract_script_relations(
                    tree.root_node(),
                    rel_path,
                    &script_id,
                    *lang,
                    &source,
                    &mut nodes,
                    &mut edges_set,
                    &mut edges,
                );

                let hits = scan_source_str(rel_path, *lang, &source, ruleset_id)?;
                for hit in hits {
                    let api_id = format!("deprecated:{}", hit.rule_id);
                    nodes.entry(api_id.clone()).or_insert_with(|| GraphNode {
                        id: api_id.clone(),
                        label: "DeprecatedAPI".to_string(),
                        properties: make_props(vec![
                            ("rule_id", json!(hit.rule_id)),
                            ("library", json!("web")),
                            ("replacement_hint", json!(hit.replacement_hint)),
                        ]),
                    });
                    let key = (
                        script_id.clone(),
                        api_id.clone(),
                        "USES_DEPRECATED".to_string(),
                    );
                    if edges_set.insert(key) {
                        edges.push(GraphEdge {
                            source: script_id.clone(),
                            target: api_id,
                            relation: "USES_DEPRECATED".to_string(),
                            properties: make_props(vec![("line_start", json!(hit.line_start))]),
                        });
                    }
                }
            }
            Language::Python => {}
        }
    }

    Ok(DependencyGraph {
        track: track_label.to_string(),
        root_path: root.display().to_string(),
        nodes: nodes.into_values().collect(),
        edges,
        files_scanned,
    })
}

fn html_element_attributes(start_tag: Node<'_>, source: &str) -> BTreeMap<String, String> {
    let mut attrs = BTreeMap::new();
    let mut cursor = start_tag.walk();
    for child in start_tag.children(&mut cursor) {
        if child.kind() == "attribute" {
            let mut name = String::new();
            let mut val = String::new();
            let mut ac = child.walk();
            for part in child.children(&mut ac) {
                match part.kind() {
                    "attribute_name" => name = node_text(part, source).to_ascii_lowercase(),
                    "quoted_attribute_value" | "attribute_value" => {
                        val = node_text(part, source)
                            .trim_matches('"')
                            .trim_matches('\'')
                            .to_string();
                    }
                    _ => {}
                }
            }
            if !name.is_empty() {
                attrs.insert(name, val);
            }
        }
    }
    attrs
}

fn html_tag_name(start_tag: Node<'_>, source: &str) -> String {
    let mut cursor = start_tag.walk();
    for child in start_tag.children(&mut cursor) {
        if child.kind() == "tag_name" {
            return node_text(child, source).to_ascii_lowercase();
        }
    }
    String::new()
}

fn extract_html_relations(
    node: Node<'_>,
    page_rel: &str,
    page_id: &str,
    source: &str,
    nodes: &mut BTreeMap<String, GraphNode>,
    edges_set: &mut BTreeSet<(String, String, String)>,
    edges: &mut Vec<GraphEdge>,
) {
    if matches!(node.kind(), "start_tag" | "self_closing_tag") {
        let tag = html_tag_name(node, source);
        let attrs = html_element_attributes(node, source);

        match tag.as_str() {
            "script" => {
                if let Some(src) = attrs.get("src") {
                    if let Some(resolved) = resolve_web_asset(page_rel, src) {
                        let script_id = format!("script:{}", resolved);
                        nodes.entry(script_id.clone()).or_insert_with(|| GraphNode {
                            id: script_id.clone(),
                            label: "Script".to_string(),
                            properties: make_props(vec![("path", json!(resolved))]),
                        });
                        let key = (
                            page_id.to_string(),
                            script_id.clone(),
                            "LOADS_SCRIPT".to_string(),
                        );
                        if edges_set.insert(key) {
                            edges.push(GraphEdge {
                                source: page_id.to_string(),
                                target: script_id,
                                relation: "LOADS_SCRIPT".to_string(),
                                properties: make_props(vec![("src", json!(src))]),
                            });
                        }
                    }
                }
            }
            "link" => {
                let is_stylesheet = attrs
                    .get("rel")
                    .map(|r| r.to_ascii_lowercase().contains("stylesheet"))
                    .unwrap_or(false);
                if is_stylesheet {
                    if let Some(href) = attrs.get("href") {
                        if let Some(resolved) = resolve_web_asset(page_rel, href) {
                            let style_id = format!("stylesheet:{}", resolved);
                            nodes.entry(style_id.clone()).or_insert_with(|| GraphNode {
                                id: style_id.clone(),
                                label: "Stylesheet".to_string(),
                                properties: make_props(vec![("path", json!(resolved))]),
                            });
                            let key = (
                                page_id.to_string(),
                                style_id.clone(),
                                "LINKS_STYLE".to_string(),
                            );
                            if edges_set.insert(key) {
                                edges.push(GraphEdge {
                                    source: page_id.to_string(),
                                    target: style_id,
                                    relation: "LINKS_STYLE".to_string(),
                                    properties: make_props(vec![("href", json!(href))]),
                                });
                            }
                        }
                    }
                }
            }
            "header" | "nav" | "footer" | "aside" => {
                let comp_name = match tag.as_str() {
                    "header" => "Header",
                    "nav" => "Navbar",
                    "footer" => "Footer",
                    _ => "Sidebar",
                };
                let comp_id = format!("component:{}", comp_name);
                nodes.entry(comp_id.clone()).or_insert_with(|| GraphNode {
                    id: comp_id.clone(),
                    label: "Component".to_string(),
                    properties: make_props(vec![
                        ("name", json!(comp_name)),
                        ("kind", json!("semantic_fragment")),
                        ("source_tag", json!(tag)),
                    ]),
                });
                let key = (
                    page_id.to_string(),
                    comp_id.clone(),
                    "CONTAINS_FRAGMENT".to_string(),
                );
                if edges_set.insert(key) {
                    edges.push(GraphEdge {
                        source: page_id.to_string(),
                        target: comp_id,
                        relation: "CONTAINS_FRAGMENT".to_string(),
                        properties: make_props(vec![("page", json!(page_rel))]),
                    });
                }
            }
            _ => {}
        }

        if let Some(comp_attr) = attrs.get("data-component") {
            if !comp_attr.is_empty() {
                let comp_id = format!("component:{}", comp_attr);
                nodes.entry(comp_id.clone()).or_insert_with(|| GraphNode {
                    id: comp_id.clone(),
                    label: "Component".to_string(),
                    properties: make_props(vec![
                        ("name", json!(comp_attr)),
                        ("kind", json!("data_component")),
                    ]),
                });
                let key = (
                    page_id.to_string(),
                    comp_id.clone(),
                    "CONTAINS_FRAGMENT".to_string(),
                );
                if edges_set.insert(key) {
                    edges.push(GraphEdge {
                        source: page_id.to_string(),
                        target: comp_id,
                        relation: "CONTAINS_FRAGMENT".to_string(),
                        properties: make_props(vec![("page", json!(page_rel))]),
                    });
                }
            }
        }

        // Inline event handler DOM bindings
        for (attr_k, attr_v) in &attrs {
            if attr_k.starts_with("on") && attr_k.len() > 2 {
                let selector = attrs
                    .get("id")
                    .map(|id| format!("#{}", id))
                    .unwrap_or_else(|| tag.clone());
                let dom_id = format!("dom:{}:{}:{}", page_rel, selector, attr_k);
                nodes.entry(dom_id.clone()).or_insert_with(|| GraphNode {
                    id: dom_id.clone(),
                    label: "DOMBinding".to_string(),
                    properties: make_props(vec![
                        ("selector", json!(selector)),
                        ("event_or_api", json!(attr_k)),
                        ("handler", json!(attr_v)),
                        ("file_path", json!(page_rel)),
                    ]),
                });
                let key = (page_id.to_string(), dom_id.clone(), "BINDS_DOM".to_string());
                if edges_set.insert(key) {
                    edges.push(GraphEdge {
                        source: page_id.to_string(),
                        target: dom_id,
                        relation: "BINDS_DOM".to_string(),
                        properties: make_props(vec![("event", json!(attr_k))]),
                    });
                }
            }
        }
    }

    let mut cursor = node.walk();
    for child in node.children(&mut cursor) {
        extract_html_relations(child, page_rel, page_id, source, nodes, edges_set, edges);
    }
}

#[allow(clippy::too_many_arguments)]
fn extract_script_relations(
    node: Node<'_>,
    script_rel: &str,
    script_id: &str,
    lang: Language,
    source: &str,
    nodes: &mut BTreeMap<String, GraphNode>,
    edges_set: &mut BTreeSet<(String, String, String)>,
    edges: &mut Vec<GraphEdge>,
) {
    if matches!(node.kind(), "comment" | "string" | "template_string") {
        return;
    }

    if node.kind() == "call_expression" {
        if let Some(func) = node.child_by_field_name("function") {
            let api_and_selector = match func.kind() {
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
                        && matches!(
                            prop,
                            "getElementById" | "querySelector" | "querySelectorAll"
                        )
                    {
                        let first_arg = first_string_arg(node, source).unwrap_or_default();
                        let selector = if prop == "getElementById" && !first_arg.starts_with('#') {
                            format!("#{}", first_arg)
                        } else {
                            first_arg
                        };
                        Some((format!("document.{}", prop), selector))
                    } else if prop == "addEventListener" {
                        let event =
                            first_string_arg(node, source).unwrap_or_else(|| "event".into());
                        Some((format!("addEventListener:{}", event), obj.to_string()))
                    } else {
                        None
                    }
                }
                "identifier" => {
                    let name = node_text(func, source);
                    if matches!(name, "$" | "jQuery") {
                        first_string_arg(node, source).map(|sel| ("jquery".to_string(), sel))
                    } else {
                        None
                    }
                }
                _ => None,
            };

            if let Some((api, selector)) = api_and_selector {
                if !selector.is_empty() {
                    let dom_id = format!("dom:{}:{}:{}", script_rel, api, selector);
                    nodes.entry(dom_id.clone()).or_insert_with(|| GraphNode {
                        id: dom_id.clone(),
                        label: "DOMBinding".to_string(),
                        properties: make_props(vec![
                            ("selector", json!(selector)),
                            ("event_or_api", json!(api)),
                            ("file_path", json!(script_rel)),
                        ]),
                    });
                    let key = (
                        script_id.to_string(),
                        dom_id.clone(),
                        "BINDS_DOM".to_string(),
                    );
                    if edges_set.insert(key) {
                        edges.push(GraphEdge {
                            source: script_id.to_string(),
                            target: dom_id,
                            relation: "BINDS_DOM".to_string(),
                            properties: make_props(vec![("api", json!(api))]),
                        });
                    }
                }
            }
        }
    }

    // Detect React/TSX components (PascalCase function declarations)
    if matches!(lang, Language::Tsx | Language::Js | Language::Ts)
        && node.kind() == "function_declaration"
    {
        if let Some(name_node) = node.child_by_field_name("name") {
            let name = node_text(name_node, source);
            if name.chars().next().is_some_and(|c| c.is_ascii_uppercase()) {
                let comp_id = format!("component:{}", name);
                nodes.entry(comp_id.clone()).or_insert_with(|| GraphNode {
                    id: comp_id,
                    label: "Component".to_string(),
                    properties: make_props(vec![
                        ("name", json!(name)),
                        ("path", json!(script_rel)),
                        ("kind", json!("react_component")),
                    ]),
                });
            }
        }
    }

    let mut cursor = node.walk();
    for child in node.children(&mut cursor) {
        extract_script_relations(
            child, script_rel, script_id, lang, source, nodes, edges_set, edges,
        );
    }
}

fn collect_css_custom_properties(node: Node<'_>, source: &str, out: &mut Vec<String>) {
    if node.kind() == "property_name" {
        let name = node_text(node, source).trim();
        if name.starts_with("--") {
            out.push(name.to_string());
        }
    }
    let mut cursor = node.walk();
    for child in node.children(&mut cursor) {
        collect_css_custom_properties(child, source, out);
    }
}

fn first_string_arg(call_node: Node<'_>, source: &str) -> Option<String> {
    let args = call_node.child_by_field_name("arguments")?;
    let mut cursor = args.walk();
    for child in args.children(&mut cursor) {
        if child.kind() == "string" {
            let raw = node_text(child, source)
                .trim_matches('"')
                .trim_matches('\'')
                .to_string();
            return Some(raw);
        }
    }
    None
}

fn fnv1a_64(input: &str) -> u64 {
    let mut hash: u64 = 0xcbf29ce484222325;
    for byte in input.as_bytes() {
        hash ^= u64::from(*byte);
        hash = hash.wrapping_mul(0x100000001b3);
    }
    hash
}

fn build_structural_skeleton(node: Node<'_>, source: &str, depth: usize, out: &mut String) {
    if depth > 4 || node.kind() == "comment" {
        return;
    }
    if node.kind() == "element" {
        let mut cursor = node.walk();
        for child in node.children(&mut cursor) {
            if matches!(child.kind(), "start_tag" | "self_closing_tag") {
                let tag = html_tag_name(child, source);
                let attrs = html_element_attributes(child, source);
                out.push('<');
                out.push_str(&tag);
                if let Some(cls) = attrs.get("class") {
                    let mut classes: Vec<&str> = cls.split_whitespace().collect();
                    classes.sort();
                    if !classes.is_empty() {
                        out.push('.');
                        out.push_str(&classes.join("."));
                    }
                }
                if let Some(role) = attrs.get("role") {
                    out.push_str("[role=");
                    out.push_str(role);
                    out.push(']');
                }
                out.push('>');
            } else if child.kind() == "element" {
                build_structural_skeleton(child, source, depth + 1, out);
            }
        }
    }
}

fn classify_structural_fragment(element: Node<'_>, source: &str) -> Option<(String, String)> {
    let mut cursor = element.walk();
    let start_tag = element
        .children(&mut cursor)
        .find(|c| matches!(c.kind(), "start_tag" | "self_closing_tag"))?;
    let tag = html_tag_name(start_tag, source);
    let attrs = html_element_attributes(start_tag, source);

    let is_modal = tag == "dialog"
        || attrs
            .get("role")
            .is_some_and(|r| r.eq_ignore_ascii_case("dialog"))
        || attrs
            .get("class")
            .is_some_and(|c| c.to_ascii_lowercase().contains("modal"))
        || attrs
            .get("id")
            .is_some_and(|id| id.to_ascii_lowercase().contains("modal"));

    if is_modal {
        return Some(("modal".to_string(), "SharedModal".to_string()));
    }

    match tag.as_str() {
        "header" => Some(("header".to_string(), "Header".to_string())),
        "nav" => Some(("nav".to_string(), "Navbar".to_string())),
        "footer" => Some(("footer".to_string(), "Footer".to_string())),
        "aside" => Some(("aside".to_string(), "Sidebar".to_string())),
        "form" => Some(("form".to_string(), "SharedForm".to_string())),
        _ => None,
    }
}

/// Scans all HTML files under `root`, hashes repeated structural fragments
/// (`<header>`, `<nav>`, `<footer>`, `<aside>`, `<form>`, modal blocks),
/// and returns deduplicated `SharedHtmlFragment` entries for Wave 3 component synthesis.
pub fn deduplicate_html_fragments(root: &Path) -> Result<Vec<SharedHtmlFragment>> {
    let html_files = collect_source_files(root, &[Language::Html], None)?;
    // key: (tag, hash_hex) -> (base_component_name, set of files, total occurrences)
    let mut grouped: BTreeMap<(String, String), (String, BTreeSet<String>, usize)> =
        BTreeMap::new();

    for (abs_path, rel_path, _) in &html_files {
        let Ok(source) = fs::read_to_string(abs_path) else {
            continue;
        };
        let Ok(tree) = parse_source(Language::Html, &source) else {
            continue;
        };

        fn visit(
            node: Node<'_>,
            rel_path: &str,
            source: &str,
            grouped: &mut BTreeMap<(String, String), (String, BTreeSet<String>, usize)>,
        ) {
            if node.kind() == "element" {
                if let Some((tag, base_name)) = classify_structural_fragment(node, source) {
                    let mut skeleton = String::with_capacity(128);
                    build_structural_skeleton(node, source, 0, &mut skeleton);
                    let hash_hex = format!("{:08x}", fnv1a_64(&skeleton) & 0xffff_ffff);
                    let entry = grouped
                        .entry((tag, hash_hex))
                        .or_insert_with(|| (base_name, BTreeSet::new(), 0));
                    entry.1.insert(rel_path.to_string());
                    entry.2 += 1;
                }
            }
            let mut cursor = node.walk();
            for child in node.children(&mut cursor) {
                visit(child, rel_path, source, grouped);
            }
        }

        visit(tree.root_node(), rel_path, &source, &mut grouped);
    }

    // Track component name collisions when multiple distinct structures share a tag
    let mut name_counts: BTreeMap<String, usize> = BTreeMap::new();
    let mut raw_entries: Vec<(String, String, String, Vec<String>, usize)> = grouped
        .into_iter()
        .map(|((tag, hash_hex), (base_name, file_set, count))| {
            let files: Vec<String> = file_set.into_iter().collect();
            (tag, hash_hex, base_name, files, count)
        })
        .collect();

    // Sort by occurrence_count DESC, then tag ASC, then hash ASC for deterministic naming
    raw_entries.sort_by(|a, b| b.4.cmp(&a.4).then(a.0.cmp(&b.0)).then(a.1.cmp(&b.1)));

    let mut fragments = Vec::new();
    for (tag, hash_hex, base_name, files, occurrence_count) in raw_entries {
        let idx = name_counts.entry(base_name.clone()).or_insert(0);
        *idx += 1;
        let component_name = if *idx == 1 {
            base_name
        } else {
            format!("{}{}", base_name, idx)
        };
        fragments.push(SharedHtmlFragment {
            fragment_id: format!("frag-{}-{}", tag, hash_hex),
            tag,
            component_name,
            occurrence_count,
            files,
        });
    }

    Ok(fragments)
}
