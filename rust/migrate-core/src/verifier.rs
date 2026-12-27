use crate::error::Result;
use crate::models::{
    DeprecationHit, Language, SuppressionViolation, Track, VerifyWaveDiffRequest,
    VerifyWaveDiffResult,
};
use crate::parser::normalize_rel_path;
use crate::scanner::scan_source_str;
use regex::Regex;
use std::collections::BTreeSet;
use std::fs;
use std::path::Path;
use std::sync::OnceLock;

struct SuppressionRule {
    label: &'static str,
    regex: Regex,
}

fn suppression_rules() -> &'static [SuppressionRule] {
    static RULES: OnceLock<Vec<SuppressionRule>> = OnceLock::new();
    RULES.get_or_init(|| {
        vec![
            SuppressionRule {
                label: "# type: ignore",
                regex: Regex::new(r"(?i)#\s*type\s*:\s*ignore").unwrap(),
            },
            SuppressionRule {
                label: "# noqa",
                regex: Regex::new(r"(?i)#\s*noqa\b").unwrap(),
            },
            SuppressionRule {
                label: "@ts-ignore",
                regex: Regex::new(r"(?i)@ts-ignore\b").unwrap(),
            },
            SuppressionRule {
                label: "@ts-expect-error",
                regex: Regex::new(r"(?i)@ts-expect-error\b").unwrap(),
            },
            SuppressionRule {
                label: "eslint-disable",
                regex: Regex::new(r"(?i)eslint-disable").unwrap(),
            },
            SuppressionRule {
                label: "biome-ignore",
                regex: Regex::new(r"(?i)biome-ignore").unwrap(),
            },
        ]
    })
}

fn is_test_file_path(path: &str) -> bool {
    let lower = path.to_ascii_lowercase();
    let fname = Path::new(&lower)
        .file_name()
        .and_then(|f| f.to_str())
        .unwrap_or("");
    lower.starts_with("tests/")
        || lower.contains("/tests/")
        || lower.contains("/__tests__/")
        || lower.starts_with("__tests__/")
        || fname.starts_with("test_")
        || fname.ends_with("_test.py")
        || fname.contains(".test.")
        || fname.contains(".spec.")
}

fn extract_test_fn_name(line: &str) -> Option<String> {
    let trimmed = line.trim();
    if let Some(rest) = trimmed
        .strip_prefix("def test_")
        .or_else(|| trimmed.strip_prefix("async def test_"))
    {
        let name = rest.split('(').next().unwrap_or("").trim();
        if !name.is_empty() {
            return Some(format!("test_{}", name));
        }
    }
    if let Some(rest) = trimmed
        .strip_prefix("test(")
        .or_else(|| trimmed.strip_prefix("it("))
    {
        let name = rest
            .split(',')
            .next()
            .unwrap_or("")
            .trim()
            .trim_matches('"')
            .trim_matches('\'');
        if !name.is_empty() {
            return Some(name.to_string());
        }
    }
    None
}

#[derive(Debug, Default)]
struct ParsedFileDiff {
    path: String,
    is_deleted: bool,
    added_lines: Vec<(usize, String)>,
    removed_lines: Vec<String>,
}

fn parse_unified_diff(diff_text: &str) -> Vec<ParsedFileDiff> {
    let mut files: Vec<ParsedFileDiff> = Vec::new();
    let mut current: Option<ParsedFileDiff> = None;
    let mut current_new_line: usize = 0;

    for raw_line in diff_text.lines() {
        if let Some(rest) = raw_line.strip_prefix("diff --git ") {
            if let Some(prev) = current.take() {
                files.push(prev);
            }
            let mut parts = rest.split_whitespace();
            let a_part = parts.next().unwrap_or("");
            let b_part = parts.next().unwrap_or(a_part);
            let clean_b = b_part.strip_prefix("b/").unwrap_or(b_part);
            let clean_a = a_part.strip_prefix("a/").unwrap_or(a_part);
            let path = if clean_b == "/dev/null" {
                normalize_rel_path(clean_a)
            } else {
                normalize_rel_path(clean_b)
            };
            current = Some(ParsedFileDiff {
                path,
                ..Default::default()
            });
            current_new_line = 0;
            continue;
        }

        if let Some(ref mut cur) = current {
            if raw_line.starts_with("deleted file mode") {
                cur.is_deleted = true;
                continue;
            }
            if let Some(plus_path) = raw_line.strip_prefix("+++ ") {
                if plus_path.trim() == "/dev/null" {
                    cur.is_deleted = true;
                } else {
                    let clean = plus_path
                        .trim()
                        .strip_prefix("b/")
                        .unwrap_or(plus_path.trim());
                    cur.path = normalize_rel_path(clean);
                }
                continue;
            }
            if raw_line.starts_with("--- ") {
                continue;
            }
            if raw_line.starts_with("@@ ") {
                // Parse +<start> from hunk header: @@ -a,b +c,d @@
                if let Some(plus_idx) = raw_line.find('+') {
                    let after_plus = &raw_line[plus_idx + 1..];
                    let num_str: String = after_plus
                        .chars()
                        .take_while(|c| c.is_ascii_digit())
                        .collect();
                    if let Ok(n) = num_str.parse::<usize>() {
                        current_new_line = n;
                    }
                }
                continue;
            }
            if let Some(added) = raw_line.strip_prefix('+') {
                cur.added_lines
                    .push((current_new_line.max(1), added.to_string()));
                current_new_line = current_new_line.saturating_add(1);
            } else if let Some(removed) = raw_line.strip_prefix('-') {
                cur.removed_lines.push(removed.to_string());
            } else if raw_line.starts_with(' ') {
                current_new_line = current_new_line.saturating_add(1);
            }
        }
    }

    if let Some(last) = current {
        files.push(last);
    }
    files
}

fn path_is_in_scope(
    touched_path: &str,
    normalized_wave_files: &[String],
    normalized_target_dir: Option<&str>,
) -> bool {
    if normalized_wave_files.is_empty() {
        if let Some(td) = normalized_target_dir {
            return touched_path == td || touched_path.starts_with(&format!("{}/", td));
        }
        return true;
    }

    for allowed in normalized_wave_files {
        if let Some(dir_prefix) = allowed.strip_suffix('/') {
            if touched_path == dir_prefix || touched_path.starts_with(&format!("{}/", dir_prefix)) {
                return true;
            }
        } else if touched_path == allowed {
            return true;
        }
    }
    false
}

/// Anti-cheat verification for a migration wave diff:
/// 1. Enforces wave file-scope boundaries.
/// 2. Blocks test file deletions and dropped test functions.
/// 3. Rejects newly introduced `# type: ignore`, `# noqa`, `@ts-ignore`, `@ts-expect-error`,
///    `eslint-disable`, and `biome-ignore` suppressions.
/// 4. Rejects raw DOM / jQuery leaks (`document.getElementById`, `document.querySelector`,
///    `innerHTML`, `dangerouslySetInnerHTML`, `$.ajax`, `$(...)`) in migrated React/Next.js files.
/// 5. Verifies zero remaining target AST violations in wave files on disk (when `workspace_path` is provided).
pub fn verify_wave_diff(req: &VerifyWaveDiffRequest) -> Result<VerifyWaveDiffResult> {
    let normalized_wave_files: Vec<String> = req
        .wave_files
        .iter()
        .map(|f| {
            let has_slash = f.ends_with('/');
            let norm = normalize_rel_path(f);
            if has_slash {
                format!("{}/", norm)
            } else {
                norm
            }
        })
        .collect();

    let normalized_target_dir = req
        .target_dir
        .as_deref()
        .map(normalize_rel_path)
        .filter(|s| !s.is_empty());

    let parsed_files = parse_unified_diff(&req.git_diff);

    let mut out_of_scope_files: Vec<String> = Vec::new();
    let mut deleted_test_files: Vec<String> = Vec::new();
    let mut deleted_test_functions: Vec<String> = Vec::new();
    let mut new_suppressions: Vec<SuppressionViolation> = Vec::new();
    let mut raw_dom_leaks: Vec<DeprecationHit> = Vec::new();
    let mut remaining_hits: Vec<DeprecationHit> = Vec::new();
    let mut errors: Vec<String> = Vec::new();

    for file_diff in &parsed_files {
        if !path_is_in_scope(
            &file_diff.path,
            &normalized_wave_files,
            normalized_target_dir.as_deref(),
        ) {
            out_of_scope_files.push(file_diff.path.clone());
        }

        if file_diff.is_deleted && is_test_file_path(&file_diff.path) {
            deleted_test_files.push(file_diff.path.clone());
        }

        // Check dropped test functions (removed without matching re-addition)
        if is_test_file_path(&file_diff.path) {
            let added_test_fns: BTreeSet<String> = file_diff
                .added_lines
                .iter()
                .filter_map(|(_, line)| extract_test_fn_name(line))
                .collect();
            for removed in &file_diff.removed_lines {
                if let Some(fn_name) = extract_test_fn_name(removed) {
                    if !added_test_fns.contains(&fn_name) {
                        deleted_test_functions.push(format!("{}:{}", file_diff.path, fn_name));
                    }
                }
            }
        }

        // Check newly added suppression directives
        for (line_num, line_content) in &file_diff.added_lines {
            for rule in suppression_rules() {
                if rule.regex.is_match(line_content) {
                    new_suppressions.push(SuppressionViolation {
                        file_path: file_diff.path.clone(),
                        line_number: *line_num,
                        pattern: rule.label.to_string(),
                        line_content: line_content.trim().to_string(),
                    });
                }
            }
        }

        // For Track B (or files under target_dir), scan newly added JS/TS/TSX code for raw DOM leaks
        let in_target_dir = normalized_target_dir
            .as_deref()
            .is_some_and(|td| file_diff.path.starts_with(&format!("{}/", td)));
        let should_check_dom_leaks =
            (req.track == Track::FrameworkModernization || in_target_dir) && !file_diff.is_deleted;

        if should_check_dom_leaks {
            if let Some(lang) = Language::from_path(Path::new(&file_diff.path)) {
                if matches!(lang, Language::Js | Language::Ts | Language::Tsx) {
                    // Prefer scanning the actual file on disk if workspace_path is provided and exists,
                    // otherwise scan the reconstructed added lines via tree-sitter!
                    let disk_source = req.workspace_path.as_deref().and_then(|wp| {
                        let p = Path::new(wp).join(&file_diff.path);
                        fs::read_to_string(p).ok()
                    });
                    let source_to_scan = disk_source.unwrap_or_else(|| {
                        file_diff
                            .added_lines
                            .iter()
                            .map(|(_, l)| l.as_str())
                            .collect::<Vec<_>>()
                            .join("\n")
                    });
                    let dom_hits = scan_source_str(
                        &file_diff.path,
                        lang,
                        &source_to_scan,
                        "react-anti-patterns",
                    )?;
                    for hit in dom_hits {
                        if hit.rule_id.starts_with("web.dom.")
                            || hit.rule_id.starts_with("web.jquery.")
                            || hit.rule_id == "web.html.inline_handler"
                        {
                            raw_dom_leaks.push(hit);
                        }
                    }
                }
            }
        }
    }

    // Scan wave files on disk for zero remaining target AST violations
    if let Some(ref wp) = req.workspace_path {
        let root = Path::new(wp);
        for wf in &normalized_wave_files {
            if wf.ends_with('/') {
                continue;
            }
            let abs = root.join(wf);
            if !abs.is_file() {
                continue;
            }
            let Some(lang) = Language::from_path(&abs) else {
                continue;
            };
            let Ok(content) = fs::read_to_string(&abs) else {
                continue;
            };
            let hits = scan_source_str(wf, lang, &content, &req.ruleset_id)?;
            remaining_hits.extend(hits);
        }
    }

    if !out_of_scope_files.is_empty() {
        errors.push(format!(
            "Out-of-scope file edits blocked: {}",
            out_of_scope_files.join(", ")
        ));
    }
    if !deleted_test_files.is_empty() {
        errors.push(format!(
            "Test file deletions blocked: {}",
            deleted_test_files.join(", ")
        ));
    }
    if !deleted_test_functions.is_empty() {
        errors.push(format!(
            "Deleted test functions blocked: {}",
            deleted_test_functions.join(", ")
        ));
    }
    if !new_suppressions.is_empty() {
        errors.push(format!(
            "Newly added analyzer suppression(s) blocked ({} found)",
            new_suppressions.len()
        ));
    }
    if !raw_dom_leaks.is_empty() {
        errors.push(format!(
            "Raw DOM / jQuery leak(s) detected in migrated frontend files ({} found)",
            raw_dom_leaks.len()
        ));
    }
    if !remaining_hits.is_empty() {
        errors.push(format!(
            "{} remaining target AST violation(s) in wave files",
            remaining_hits.len()
        ));
    }

    let remaining_ast_violations = remaining_hits.len() + raw_dom_leaks.len();
    let no_new_suppressions = new_suppressions.is_empty();
    let passed = errors.is_empty();

    Ok(VerifyWaveDiffResult {
        passed,
        remaining_ast_violations,
        remaining_hits,
        out_of_scope_files,
        deleted_test_files,
        deleted_test_functions,
        new_suppressions,
        raw_dom_leaks,
        no_new_suppressions,
        errors,
    })
}
