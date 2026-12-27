use crate::error::Result;
use crate::graph::{deduplicate_html_fragments, extract_dependency_graph, infer_html_route};
use crate::models::{
    ComputeWavesRequest, ComputeWavesResult, DependencyGraph, DependencyWave, DeprecationHit,
    ExtractGraphRequest, FrontendTargetOptions, GraphSummary, ScanPatternsRequest,
    SharedHtmlFragment, Track, WaveKind,
};
use crate::scanner::{detect_vendor_libraries, scan_patterns, VendorScanSummary};
use std::cmp::Reverse;
use std::collections::{BTreeMap, BTreeSet, BinaryHeap, HashMap};
use std::path::Path;

/// Deterministic Tarjan's Strongly Connected Components (SCC) algorithm.
pub fn compute_sccs(
    nodes: &[String],
    adjacency: &BTreeMap<String, Vec<String>>,
) -> Vec<Vec<String>> {
    struct TarjanState<'a> {
        adj: &'a BTreeMap<String, Vec<String>>,
        index: usize,
        indices: HashMap<String, usize>,
        lowlink: HashMap<String, usize>,
        stack: Vec<String>,
        on_stack: BTreeSet<String>,
        sccs: Vec<Vec<String>>,
    }

    fn strongconnect(v: &str, st: &mut TarjanState<'_>) {
        st.indices.insert(v.to_string(), st.index);
        st.lowlink.insert(v.to_string(), st.index);
        st.index += 1;
        st.stack.push(v.to_string());
        st.on_stack.insert(v.to_string());

        let mut neighbors = st.adj.get(v).cloned().unwrap_or_default();
        neighbors.sort();
        neighbors.dedup();

        for w in neighbors {
            if !st.indices.contains_key(&w) {
                strongconnect(&w, st);
                let low_v = st.lowlink[v];
                let low_w = st.lowlink[&w];
                if low_w < low_v {
                    st.lowlink.insert(v.to_string(), low_w);
                }
            } else if st.on_stack.contains(&w) {
                let low_v = st.lowlink[v];
                let idx_w = st.indices[&w];
                if idx_w < low_v {
                    st.lowlink.insert(v.to_string(), idx_w);
                }
            }
        }

        if st.lowlink[v] == st.indices[v] {
            let mut scc = Vec::new();
            while let Some(w) = st.stack.pop() {
                st.on_stack.remove(&w);
                let done = w == v;
                scc.push(w);
                if done {
                    break;
                }
            }
            scc.sort();
            st.sccs.push(scc);
        }
    }

    let mut sorted_nodes: Vec<String> = nodes.to_vec();
    sorted_nodes.sort();
    sorted_nodes.dedup();

    let mut state = TarjanState {
        adj: adjacency,
        index: 0,
        indices: HashMap::new(),
        lowlink: HashMap::new(),
        stack: Vec::new(),
        on_stack: BTreeSet::new(),
        sccs: Vec::new(),
    };

    for node in &sorted_nodes {
        if !state.indices.contains_key(node) {
            strongconnect(node, &mut state);
        }
    }

    state.sccs.sort();
    state.sccs
}

pub fn compute_migration_waves(req: &ComputeWavesRequest) -> Result<ComputeWavesResult> {
    let max_files = req.max_files_per_wave.max(1);
    let root = Path::new(&req.root_path);
    let default_ruleset = req
        .ruleset_id
        .clone()
        .or_else(|| req.blueprint.as_ref().and_then(|b| b.preset_id.clone()))
        .unwrap_or_else(|| match req.track {
            Track::InPlaceUpgrade => "python".to_string(),
            Track::FrameworkModernization => "web".to_string(),
            Track::Custom => "all".to_string(),
        });

    let vendor_summary = detect_vendor_libraries(root);

    let graph = extract_dependency_graph(&ExtractGraphRequest {
        track: req.track,
        root_path: req.root_path.clone(),
        ruleset_id: Some(default_ruleset.clone()),
    })?;

    let scan = scan_patterns(&ScanPatternsRequest {
        root_path: req.root_path.clone(),
        ruleset_id: default_ruleset,
        languages: Vec::new(),
        path_glob: None,
    })?;

    let mut hits_by_file: BTreeMap<String, Vec<DeprecationHit>> = BTreeMap::new();
    for hit in &scan.hits {
        hits_by_file
            .entry(hit.file_path.clone())
            .or_default()
            .push(hit.clone());
    }

    let graph_summary = GraphSummary {
        node_count: graph.nodes.len(),
        edge_count: graph.edges.len(),
        files_scanned: graph.files_scanned,
    };

    match req.track {
        Track::InPlaceUpgrade => plan_track_a_waves(
            &graph,
            &hits_by_file,
            max_files,
            graph_summary,
            vendor_summary,
        ),
        Track::FrameworkModernization => {
            let shared_fragments = deduplicate_html_fragments(root)?;
            let frontend_opts = req
                .blueprint
                .as_ref()
                .and_then(|b| b.frontend_options.clone())
                .unwrap_or_default();
            plan_track_b_waves(
                &graph,
                &hits_by_file,
                &frontend_opts,
                max_files,
                graph_summary,
                vendor_summary,
                shared_fragments,
            )
        }
        Track::Custom => {
            let has_pages = graph.nodes.iter().any(|n| n.label == "Page");
            if has_pages {
                let shared_fragments = deduplicate_html_fragments(root)?;
                let frontend_opts = req
                    .blueprint
                    .as_ref()
                    .and_then(|b| b.frontend_options.clone())
                    .unwrap_or_default();
                let mut res = plan_track_b_waves(
                    &graph,
                    &hits_by_file,
                    &frontend_opts,
                    max_files,
                    graph_summary,
                    vendor_summary,
                    shared_fragments,
                )?;
                res.track = Track::Custom;
                Ok(res)
            } else {
                let mut res = plan_track_a_waves(
                    &graph,
                    &hits_by_file,
                    max_files,
                    graph_summary,
                    vendor_summary,
                )?;
                res.track = Track::Custom;
                Ok(res)
            }
        }
    }
}

/// Infer feature domain prefix from a relative repo path.
/// Skips generic asset wrappers (`src/`, `pages/`, `views/`, `js/`, `scripts/`, `styles/`, `css/`, `public/`, `static/`).
pub fn infer_feature_domain(rel_path: &str) -> String {
    let parts: Vec<&str> = rel_path
        .trim_matches('/')
        .split('/')
        .filter(|s| !s.is_empty())
        .collect();

    if parts.len() <= 1 {
        return "core".to_string();
    }

    let generic_wrappers = [
        "src",
        "app",
        "pages",
        "views",
        "templates",
        "js",
        "scripts",
        "css",
        "styles",
        "assets",
        "public",
        "static",
        "web",
        "html",
    ];

    // Inspect directory segments (excluding filename at the end)
    for &seg in &parts[..parts.len() - 1] {
        let lower = seg.to_ascii_lowercase();
        if !generic_wrappers.contains(&lower.as_str()) {
            return lower;
        }
    }
    "core".to_string()
}

/// Track A (in_place_upgrade): Tarjan SCC condensation + leaf-first Kahn topological waves.
pub fn plan_track_a_waves(
    graph: &DependencyGraph,
    hits_by_file: &BTreeMap<String, Vec<DeprecationHit>>,
    max_files_per_wave: usize,
    graph_summary: GraphSummary,
    vendor_summary: VendorScanSummary,
) -> Result<ComputeWavesResult> {
    let mut all_modules: BTreeSet<String> = BTreeSet::new();
    let mut id_to_path: HashMap<String, String> = HashMap::new();

    for node in &graph.nodes {
        if node.label == "Module" {
            if let Some(p) = node.properties.get("path").and_then(|v| v.as_str()) {
                all_modules.insert(p.to_string());
                id_to_path.insert(node.id.clone(), p.to_string());
            }
        }
    }
    for file in hits_by_file.keys() {
        all_modules.insert(file.clone());
    }

    let mut imports_adj: BTreeMap<String, Vec<String>> = BTreeMap::new();
    for m in &all_modules {
        imports_adj.insert(m.clone(), Vec::new());
    }
    for edge in &graph.edges {
        if edge.relation == "IMPORTS" {
            if let (Some(src), Some(dst)) =
                (id_to_path.get(&edge.source), id_to_path.get(&edge.target))
            {
                if src != dst {
                    imports_adj
                        .entry(src.clone())
                        .or_default()
                        .push(dst.clone());
                }
            }
        }
    }

    let nodes_vec: Vec<String> = all_modules.iter().cloned().collect();
    let sccs = compute_sccs(&nodes_vec, &imports_adj);
    let scc_cycle_count = sccs.iter().filter(|c| c.len() > 1).count();

    let mut file_to_scc: HashMap<String, usize> = HashMap::new();
    for (scc_idx, members) in sccs.iter().enumerate() {
        for m in members {
            file_to_scc.insert(m.clone(), scc_idx);
        }
    }

    let n_scc = sccs.len();
    let mut exec_dependents: Vec<BTreeSet<usize>> = vec![BTreeSet::new(); n_scc];
    let mut exec_prereqs: Vec<BTreeSet<usize>> = vec![BTreeSet::new(); n_scc];

    for (importer, imported_list) in &imports_adj {
        let a_scc = file_to_scc[importer];
        for imported in imported_list {
            let b_scc = file_to_scc[imported];
            if a_scc != b_scc {
                exec_dependents[b_scc].insert(a_scc);
                exec_prereqs[a_scc].insert(b_scc);
            }
        }
    }

    let mut in_degree: Vec<usize> = exec_prereqs.iter().map(|p| p.len()).collect();
    let mut ready: BinaryHeap<Reverse<(String, usize)>> = BinaryHeap::new();
    for (scc_idx, &deg) in in_degree.iter().enumerate() {
        if deg == 0 {
            let key = sccs[scc_idx].first().cloned().unwrap_or_default();
            ready.push(Reverse((key, scc_idx)));
        }
    }

    let mut layers: Vec<Vec<usize>> = Vec::new();
    let mut visited = 0usize;

    while !ready.is_empty() {
        let mut current_layer = Vec::new();
        while let Some(Reverse((_, scc_idx))) = ready.pop() {
            current_layer.push(scc_idx);
            visited += 1;
        }
        let mut next_ready = Vec::new();
        for &scc_idx in &current_layer {
            for &dep in &exec_dependents[scc_idx] {
                in_degree[dep] -= 1;
                if in_degree[dep] == 0 {
                    next_ready.push(dep);
                }
            }
        }
        for scc_idx in next_ready {
            let key = sccs[scc_idx].first().cloned().unwrap_or_default();
            ready.push(Reverse((key, scc_idx)));
        }
        layers.push(current_layer);
    }

    debug_assert_eq!(visited, n_scc, "condensed SCC graph must be a DAG");

    let mut waves: Vec<DependencyWave> = Vec::new();
    let mut scc_to_wave: HashMap<usize, usize> = HashMap::new();

    for (layer_idx, layer) in layers.into_iter().enumerate() {
        let mut current_files: Vec<String> = Vec::new();
        let mut current_sccs: Vec<usize> = Vec::new();
        let mut current_cycles: Vec<Vec<String>> = Vec::new();

        let flush_wave = |waves: &mut Vec<DependencyWave>,
                          scc_to_wave: &mut HashMap<usize, usize>,
                          files: &mut Vec<String>,
                          scc_ids: &mut Vec<usize>,
                          cycles: &mut Vec<Vec<String>>,
                          layer_num: usize| {
            if files.is_empty() {
                return;
            }
            let wave_index = waves.len() + 1;
            let mut dep_waves: BTreeSet<usize> = BTreeSet::new();
            for &sid in scc_ids.iter() {
                scc_to_wave.insert(sid, wave_index);
                for &prereq in &exec_prereqs[sid] {
                    if let Some(&w) = scc_to_wave.get(&prereq) {
                        if w < wave_index {
                            dep_waves.insert(w);
                        }
                    }
                }
            }
            let mut wave_hits = Vec::new();
            for f in files.iter() {
                if let Some(h) = hits_by_file.get(f) {
                    wave_hits.extend(h.clone());
                }
            }
            let domain = files
                .first()
                .map(|f| infer_feature_domain(f))
                .unwrap_or_else(|| "core".to_string());
            let desc = if !cycles.is_empty() {
                format!(
                    "In-place upgrade wave {} ({} files, {} cyclic SCC group(s))",
                    wave_index,
                    files.len(),
                    cycles.len()
                )
            } else {
                format!(
                    "In-place upgrade wave {} ({} leaf-ordered file(s))",
                    wave_index,
                    files.len()
                )
            };
            waves.push(DependencyWave {
                wave_index,
                wave_kind: WaveKind::InPlace,
                files: std::mem::take(files),
                depends_on_waves: dep_waves.into_iter().collect(),
                scc_groups: std::mem::take(cycles),
                deprecation_hits: wave_hits,
                description: desc,
                domain_id: Some(domain),
                parallel_group: Some((layer_num + 1) as u32),
                is_milestone: true,
                scoped_routes: Vec::new(),
            });
            scc_ids.clear();
        };

        for scc_idx in layer {
            let members = &sccs[scc_idx];
            if !current_files.is_empty() && current_files.len() + members.len() > max_files_per_wave
            {
                flush_wave(
                    &mut waves,
                    &mut scc_to_wave,
                    &mut current_files,
                    &mut current_sccs,
                    &mut current_cycles,
                    layer_idx,
                );
            }
            current_files.extend(members.iter().cloned());
            current_sccs.push(scc_idx);
            if members.len() > 1 {
                current_cycles.push(members.clone());
            }
            if current_files.len() >= max_files_per_wave {
                flush_wave(
                    &mut waves,
                    &mut scc_to_wave,
                    &mut current_files,
                    &mut current_sccs,
                    &mut current_cycles,
                    layer_idx,
                );
            }
        }
        flush_wave(
            &mut waves,
            &mut scc_to_wave,
            &mut current_files,
            &mut current_sccs,
            &mut current_cycles,
            layer_idx,
        );
    }

    let total_files: usize = waves.iter().map(|w| w.files.len()).sum();
    let total_hits: usize = waves.iter().map(|w| w.deprecation_hits.len()).sum();

    Ok(ComputeWavesResult {
        track: Track::InPlaceUpgrade,
        total_waves: waves.len(),
        total_files,
        total_hits,
        scc_cycle_count,
        waves,
        graph_summary,
        detected_vendor_libs: vendor_summary.detected_vendor_libs,
        vendor_npm_mappings: vendor_summary.vendor_npm_mappings,
        skipped_vendor_files: vendor_summary.skipped_vendor_files,
        shared_fragments: Vec::new(),
    })
}

/// Track B (framework_modernization): Feature-domain sharded, dependency-ordered side-by-side waves:
/// Wave 1 (scaffold) -> Wave 2+ (logic_state per domain) -> Wave 3+ (deduplicated components)
/// -> Wave 4+ (pages_routes per domain with scoped_routes & milestones) -> optional Cutover wave.
/// Strictly honors `max_files_per_wave` across every sub-wave.
#[allow(clippy::too_many_arguments)]
pub fn plan_track_b_waves(
    graph: &DependencyGraph,
    hits_by_file: &BTreeMap<String, Vec<DeprecationHit>>,
    opts: &FrontendTargetOptions,
    max_files_per_wave: usize,
    graph_summary: GraphSummary,
    vendor_summary: VendorScanSummary,
    shared_fragments: Vec<SharedHtmlFragment>,
) -> Result<ComputeWavesResult> {
    let out = opts.output_dir.trim_matches('/');
    let out = if out.is_empty() { "modernized" } else { out };
    let ext = if opts.language == "js" { "jsx" } else { "tsx" };
    let logic_ext = if opts.language == "js" { "js" } else { "ts" };
    let is_next_app = opts.framework == "nextjs_app";
    let is_next_pages = opts.framework == "nextjs_pages";

    let mut pages: Vec<String> = Vec::new();
    let mut scripts: Vec<String> = Vec::new();
    let mut stylesheets: Vec<String> = Vec::new();
    let mut graph_components: Vec<String> = Vec::new();

    for node in &graph.nodes {
        match node.label.as_str() {
            "Page" => {
                if let Some(p) = node.properties.get("path").and_then(|v| v.as_str()) {
                    pages.push(p.to_string());
                }
            }
            "Script" => {
                if let Some(p) = node.properties.get("path").and_then(|v| v.as_str()) {
                    scripts.push(p.to_string());
                }
            }
            "Stylesheet" => {
                if let Some(p) = node.properties.get("path").and_then(|v| v.as_str()) {
                    stylesheets.push(p.to_string());
                }
            }
            "Component" => {
                if let Some(n) = node.properties.get("name").and_then(|v| v.as_str()) {
                    graph_components.push(n.to_string());
                }
            }
            _ => {}
        }
    }
    pages.sort();
    pages.dedup();
    scripts.sort();
    scripts.dedup();
    stylesheets.sort();
    stylesheets.dedup();
    graph_components.sort();
    graph_components.dedup();

    let mut waves: Vec<DependencyWave> = Vec::new();

    // ------------------------------------------------------------------------
    // Phase 1: Scaffold & design tokens (chunked <= max_files_per_wave)
    // ------------------------------------------------------------------------
    let mut scaffold_files = vec![format!("{}/package.json", out)];
    if opts.language == "ts" {
        scaffold_files.push(format!("{}/tsconfig.json", out));
    }
    if is_next_app || is_next_pages {
        scaffold_files.push(format!("{}/next.config.mjs", out));
        if is_next_app {
            scaffold_files.push(format!("{}/src/app/layout.{}", out, ext));
            scaffold_files.push(format!("{}/src/app/globals.css", out));
        } else {
            scaffold_files.push(format!("{}/src/pages/_app.{}", out, ext));
            scaffold_files.push(format!("{}/src/styles/globals.css", out));
        }
    } else {
        scaffold_files.push(format!("{}/vite.config.{}", out, logic_ext));
        scaffold_files.push(format!("{}/index.html", out));
        scaffold_files.push(format!("{}/src/main.{}", out, ext));
        scaffold_files.push(format!("{}/src/styles/tokens.css", out));
    }

    let mut scaffold_hits = Vec::new();
    for s in &stylesheets {
        if let Some(h) = hits_by_file.get(s) {
            scaffold_hits.extend(h.clone());
        }
    }
    let scaffold_chunks: Vec<&[String]> = scaffold_files.chunks(max_files_per_wave).collect();
    let mut scaffold_wave_ids = Vec::new();
    for (idx, chunk) in scaffold_chunks.iter().enumerate() {
        let wave_index = waves.len() + 1;
        let is_last = idx + 1 == scaffold_chunks.len();
        let deps = if idx == 0 {
            Vec::new()
        } else {
            vec![wave_index - 1]
        };
        scaffold_wave_ids.push(wave_index);
        waves.push(DependencyWave {
            wave_index,
            wave_kind: WaveKind::Scaffold,
            files: chunk.to_vec(),
            depends_on_waves: deps,
            scc_groups: Vec::new(),
            deprecation_hits: if idx == 0 {
                std::mem::take(&mut scaffold_hits)
            } else {
                Vec::new()
            },
            description: format!(
                "Wave {}: Scaffold {} ({}, {}, {}) and map {} vendor lib(s)",
                wave_index,
                opts.framework,
                opts.language,
                opts.styling,
                opts.state_lib,
                vendor_summary.detected_vendor_libs.len()
            ),
            domain_id: Some("core".to_string()),
            parallel_group: None,
            is_milestone: is_last,
            scoped_routes: vec!["/".to_string()],
        });
    }
    let last_scaffold_wave = *scaffold_wave_ids.last().unwrap_or(&1);

    // ------------------------------------------------------------------------
    // Phase 2: Shared Logic & State — sharded by feature domain
    // ------------------------------------------------------------------------
    let mut scripts_by_domain: BTreeMap<String, Vec<(String, Option<String>)>> = BTreeMap::new();
    let state_file = if opts.state_lib == "zustand" {
        format!("{}/src/store/useAppStore.{}", out, logic_ext)
    } else {
        format!("{}/src/context/AppContext.{}", out, ext)
    };
    scripts_by_domain
        .entry("core".to_string())
        .or_default()
        .push((state_file, None));

    let mut seen_logic_targets: BTreeSet<String> = BTreeSet::new();
    for script in &scripts {
        let domain = infer_feature_domain(script);
        let stem = Path::new(script)
            .file_stem()
            .and_then(|s| s.to_str())
            .unwrap_or("app");
        let target = if domain == "core" {
            format!("{}/src/lib/{}.{}", out, stem, logic_ext)
        } else {
            format!("{}/src/lib/{}/{}.{}", out, domain, stem, logic_ext)
        };
        if seen_logic_targets.insert(target.clone()) {
            scripts_by_domain
                .entry(domain)
                .or_default()
                .push((target, Some(script.clone())));
        }
    }

    let logic_parallel_group = if scripts_by_domain.len() > 1 {
        Some(1u32)
    } else {
        None
    };
    let mut logic_last_wave_by_domain: BTreeMap<String, usize> = BTreeMap::new();
    let mut all_logic_terminal_waves: Vec<usize> = Vec::new();

    for (domain, entries) in scripts_by_domain {
        let chunks: Vec<&[(String, Option<String>)]> = entries.chunks(max_files_per_wave).collect();
        let mut prev_wave = last_scaffold_wave;
        for (idx, chunk) in chunks.iter().enumerate() {
            let wave_index = waves.len() + 1;
            let is_last = idx + 1 == chunks.len();
            let mut chunk_files = Vec::new();
            let mut chunk_hits = Vec::new();
            for (target, legacy_src) in *chunk {
                chunk_files.push(target.clone());
                if let Some(src) = legacy_src {
                    if let Some(h) = hits_by_file.get(src) {
                        chunk_hits.extend(h.clone());
                    }
                }
            }
            waves.push(DependencyWave {
                wave_index,
                wave_kind: WaveKind::LogicState,
                files: chunk_files,
                depends_on_waves: vec![prev_wave],
                scc_groups: Vec::new(),
                deprecation_hits: chunk_hits,
                description: format!(
                    "Wave {}: Extract [{}] logic & {} state ({} file(s))",
                    wave_index,
                    domain,
                    opts.state_lib,
                    chunk.len()
                ),
                domain_id: Some(domain.clone()),
                parallel_group: logic_parallel_group,
                is_milestone: is_last,
                scoped_routes: Vec::new(),
            });
            prev_wave = wave_index;
        }
        logic_last_wave_by_domain.insert(domain, prev_wave);
        all_logic_terminal_waves.push(prev_wave);
    }

    // ------------------------------------------------------------------------
    // Phase 3: Deduplicated Reusable UI Components — sharded by domain
    // ------------------------------------------------------------------------
    let mut comp_by_domain: BTreeMap<String, Vec<String>> = BTreeMap::new();
    if !shared_fragments.is_empty() {
        for frag in &shared_fragments {
            let mut frag_domains: BTreeSet<String> =
                frag.files.iter().map(|f| infer_feature_domain(f)).collect();
            let domain = if frag_domains.len() > 1 {
                "shared".to_string()
            } else {
                frag_domains
                    .pop_first()
                    .unwrap_or_else(|| "shared".to_string())
            };
            let target = if domain == "shared" || domain == "core" {
                format!("{}/src/components/{}.{}", out, frag.component_name, ext)
            } else {
                format!(
                    "{}/src/components/{}/{}.{}",
                    out, domain, frag.component_name, ext
                )
            };
            let list = comp_by_domain.entry(domain).or_default();
            if !list.contains(&target) {
                list.push(target);
            }
        }
    } else if !graph_components.is_empty() {
        let list = comp_by_domain.entry("shared".to_string()).or_default();
        for comp in &graph_components {
            list.push(format!("{}/src/components/{}.{}", out, comp, ext));
        }
    } else {
        let list = comp_by_domain.entry("shared".to_string()).or_default();
        list.push(format!("{}/src/components/Layout.{}", out, ext));
        list.push(format!("{}/src/components/Navbar.{}", out, ext));
        list.push(format!("{}/src/components/Footer.{}", out, ext));
    }

    let comp_parallel_group = if comp_by_domain.len() > 1 {
        Some(2u32)
    } else {
        None
    };
    let mut comp_last_wave_by_domain: BTreeMap<String, usize> = BTreeMap::new();
    let mut shared_comp_terminal_waves: Vec<usize> = Vec::new();

    for (domain, files) in comp_by_domain {
        let chunks: Vec<&[String]> = files.chunks(max_files_per_wave).collect();
        let mut base_deps: BTreeSet<usize> = BTreeSet::new();
        base_deps.insert(last_scaffold_wave);
        if let Some(&w) = logic_last_wave_by_domain.get(&domain) {
            base_deps.insert(w);
        }
        if let Some(&w) = logic_last_wave_by_domain.get("core") {
            base_deps.insert(w);
        }
        let mut prev_wave: Option<usize> = None;
        for (idx, chunk) in chunks.iter().enumerate() {
            let wave_index = waves.len() + 1;
            let is_last = idx + 1 == chunks.len();
            let deps = match prev_wave {
                Some(p) => vec![p],
                None => base_deps.iter().copied().collect(),
            };
            waves.push(DependencyWave {
                wave_index,
                wave_kind: WaveKind::Components,
                files: chunk.to_vec(),
                depends_on_waves: deps,
                scc_groups: Vec::new(),
                deprecation_hits: Vec::new(),
                description: format!(
                    "Wave {}: Synthesize deduplicated [{}] UI components ({} file(s))",
                    wave_index,
                    domain,
                    chunk.len()
                ),
                domain_id: Some(domain.clone()),
                parallel_group: comp_parallel_group,
                is_milestone: is_last,
                scoped_routes: Vec::new(),
            });
            prev_wave = Some(wave_index);
        }
        if let Some(last_w) = prev_wave {
            if domain == "shared" || domain == "core" {
                shared_comp_terminal_waves.push(last_w);
            }
            comp_last_wave_by_domain.insert(domain, last_w);
        }
    }

    // ------------------------------------------------------------------------
    // Phase 4: Pages & Routes — sharded by feature domain with scoped_routes
    // ------------------------------------------------------------------------
    let mut pages_by_domain: BTreeMap<String, Vec<(String, Option<String>, String)>> =
        BTreeMap::new();

    if pages.is_empty() {
        let default_page = if is_next_app {
            format!("{}/src/app/page.{}", out, ext)
        } else if is_next_pages {
            format!("{}/src/pages/index.{}", out, ext)
        } else {
            format!("{}/src/pages/HomePage.{}", out, ext)
        };
        pages_by_domain
            .entry("core".to_string())
            .or_default()
            .push((default_page, None, "/".to_string()));
    } else {
        for page in &pages {
            let domain = infer_feature_domain(page);
            let route = infer_html_route(page);
            let stem = Path::new(page)
                .file_stem()
                .and_then(|s| s.to_str())
                .unwrap_or("index");
            let target = if is_next_app {
                if route == "/" {
                    format!("{}/src/app/page.{}", out, ext)
                } else {
                    format!("{}/src/app{}/page.{}", out, route, ext)
                }
            } else if is_next_pages {
                let rel_no_ext = page.trim_end_matches(".html").trim_end_matches(".htm");
                format!(
                    "{}/src/pages/{}.{}",
                    out,
                    rel_no_ext.to_ascii_lowercase(),
                    ext
                )
            } else {
                let pascal = to_pascal_case(stem);
                let page_name = if stem == "index" {
                    if domain == "core" {
                        "HomePage".to_string()
                    } else {
                        format!("{}IndexPage", to_pascal_case(&domain))
                    }
                } else {
                    format!("{}Page", pascal)
                };
                if domain == "core" {
                    format!("{}/src/pages/{}.{}", out, page_name, ext)
                } else {
                    format!("{}/src/pages/{}/{}.{}", out, domain, page_name, ext)
                }
            };
            pages_by_domain
                .entry(domain)
                .or_default()
                .push((target, Some(page.clone()), route));
        }
    }

    if !is_next_app && !is_next_pages {
        pages_by_domain
            .entry("core".to_string())
            .or_default()
            .push((format!("{}/src/App.{}", out, ext), None, "/".to_string()));
    }

    let pages_parallel_group = if pages_by_domain.len() > 1 {
        Some(3u32)
    } else {
        None
    };

    let mut page_terminal_waves: Vec<usize> = Vec::new();
    for (domain, entries) in pages_by_domain {
        let chunks: Vec<&[(String, Option<String>, String)]> =
            entries.chunks(max_files_per_wave).collect();
        let mut base_deps: BTreeSet<usize> = BTreeSet::new();
        base_deps.insert(last_scaffold_wave);
        if let Some(&w) = logic_last_wave_by_domain.get(&domain) {
            base_deps.insert(w);
        }
        if let Some(&w) = logic_last_wave_by_domain.get("core") {
            base_deps.insert(w);
        }
        for &cw in &shared_comp_terminal_waves {
            base_deps.insert(cw);
        }
        if let Some(&cw) = comp_last_wave_by_domain.get(&domain) {
            base_deps.insert(cw);
        }
        if base_deps.len() == 1 {
            for &lw in &all_logic_terminal_waves {
                base_deps.insert(lw);
            }
        }

        let mut prev_wave: Option<usize> = None;
        for (idx, chunk) in chunks.iter().enumerate() {
            let wave_index = waves.len() + 1;
            let is_last = idx + 1 == chunks.len();
            let deps = match prev_wave {
                Some(p) => vec![p],
                None => base_deps.iter().copied().collect(),
            };
            let mut chunk_files = Vec::new();
            let mut chunk_hits = Vec::new();
            let mut routes: BTreeSet<String> = BTreeSet::new();
            for (target, legacy_page, route) in *chunk {
                chunk_files.push(target.clone());
                routes.insert(route.clone());
                if let Some(lp) = legacy_page {
                    if let Some(h) = hits_by_file.get(lp) {
                        chunk_hits.extend(h.clone());
                    }
                }
            }
            waves.push(DependencyWave {
                wave_index,
                wave_kind: WaveKind::PagesRoutes,
                files: chunk_files,
                depends_on_waves: deps,
                scc_groups: Vec::new(),
                deprecation_hits: chunk_hits,
                description: format!(
                    "Wave {}: Wire [{}] pages & routes ({} file(s), sub-wave {}/{})",
                    wave_index,
                    domain,
                    chunk.len(),
                    idx + 1,
                    chunks.len()
                ),
                domain_id: Some(domain.clone()),
                parallel_group: pages_parallel_group,
                is_milestone: is_last,
                scoped_routes: routes.into_iter().collect(),
            });
            prev_wave = Some(wave_index);
        }
        if let Some(last_w) = prev_wave {
            page_terminal_waves.push(last_w);
        }
    }

    // ------------------------------------------------------------------------
    // Optional Phase 5: Cutover Wave
    // ------------------------------------------------------------------------
    if opts.include_cutover_wave {
        let wave_index = waves.len() + 1;
        let mut cutover_files = vec![format!("{}/", out)];
        // Include up to max_files_per_wave - 1 top-level legacy roots so Cutover stays <= max_files_per_wave
        for p in pages.iter().chain(scripts.iter()).chain(stylesheets.iter()) {
            if cutover_files.len() >= max_files_per_wave {
                break;
            }
            if !cutover_files.contains(p) {
                cutover_files.push(p.clone());
            }
        }
        waves.push(DependencyWave {
            wave_index,
            wave_kind: WaveKind::Cutover,
            files: cutover_files,
            depends_on_waves: page_terminal_waves,
            scc_groups: Vec::new(),
            deprecation_hits: Vec::new(),
            description: format!(
                "Wave {}: Final cutover promoting {}/ to root and retiring legacy assets",
                wave_index, out
            ),
            domain_id: Some("cutover".to_string()),
            parallel_group: None,
            is_milestone: true,
            scoped_routes: vec!["/".to_string()],
        });
    }

    let total_files: usize = waves.iter().map(|w| w.files.len()).sum();
    let total_hits: usize = waves.iter().map(|w| w.deprecation_hits.len()).sum();

    Ok(ComputeWavesResult {
        track: Track::FrameworkModernization,
        total_waves: waves.len(),
        total_files,
        total_hits,
        scc_cycle_count: 0,
        waves,
        graph_summary,
        detected_vendor_libs: vendor_summary.detected_vendor_libs,
        vendor_npm_mappings: vendor_summary.vendor_npm_mappings,
        skipped_vendor_files: vendor_summary.skipped_vendor_files,
        shared_fragments,
    })
}

fn to_pascal_case(s: &str) -> String {
    s.split(|c: char| !c.is_alphanumeric())
        .filter(|part| !part.is_empty())
        .map(|part| {
            let mut chars = part.chars();
            match chars.next() {
                Some(first) => format!("{}{}", first.to_ascii_uppercase(), chars.as_str()),
                None => String::new(),
            }
        })
        .collect()
}
