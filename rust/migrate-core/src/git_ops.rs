use crate::error::{MigrateError, Result};
use crate::models::{
    ApplyWaveDiffRequest, ApplyWaveDiffResult, CommitWaveRequest, CommitWaveResult,
    PrepareWorkspaceRequest, PrepareWorkspaceResult, SourceType,
};
use crate::parser::normalize_rel_path;
use git2::{DiffFormat, DiffOptions, IndexAddOption, Repository, Signature};
use std::fs;
use std::path::{Path, PathBuf};

/// Prepares an isolated local migration workspace and creates a local migration branch.
///
/// SECURITY INVARIANT: MigrateForge NEVER pushes to remote Git origins.
pub fn prepare_workspace(req: &PrepareWorkspaceRequest) -> Result<PrepareWorkspaceResult> {
    let migration_id = sanitize_identifier(&req.migration_id);
    if migration_id.is_empty() {
        return Err(MigrateError::InvalidRequest(
            "migration_id must contain alphanumeric characters".to_string(),
        ));
    }

    let workspaces_root = req
        .workspaces_root
        .as_deref()
        .map(PathBuf::from)
        .or_else(|| {
            std::env::var("MIGRATEFORGE_WORKSPACES_DIR")
                .ok()
                .map(PathBuf::from)
        })
        .unwrap_or_else(|| std::env::temp_dir().join("migrateforge-workspaces"));

    fs::create_dir_all(&workspaces_root)?;
    let target_dir = workspaces_root.join(&migration_id);

    let repo = match req.source.source_type {
        SourceType::DemoScenario => {
            let demo_root = req
                .demo_env_root
                .as_deref()
                .map(PathBuf::from)
                .or_else(|| {
                    std::env::var("MIGRATEFORGE_DEMO_ENV_DIR")
                        .ok()
                        .map(PathBuf::from)
                })
                .unwrap_or_else(|| PathBuf::from("demo_env"));
            let scenario_id = req.source.scenario_id.as_deref().unwrap_or("");
            let source_path = if let Some(ref lp) = req.source.local_path {
                PathBuf::from(lp)
            } else if scenario_id.contains("08-")
                || scenario_id.contains("storefront")
                || scenario_id.contains("react-vite")
            {
                let specific = demo_root.join("target_repo_web/scenario_08_storefront");
                if specific.exists() {
                    specific
                } else {
                    demo_root.join("target_repo_web")
                }
            } else if scenario_id.contains("09-")
                || scenario_id.contains("catalog")
                || scenario_id.contains("nextjs")
            {
                let specific = demo_root.join("target_repo_web/scenario_09_catalog");
                if specific.exists() {
                    specific
                } else {
                    demo_root.join("target_repo_web")
                }
            } else if scenario_id.contains("10-")
                || scenario_id.contains("dashboard")
                || scenario_id.contains("jquery")
            {
                let specific = demo_root.join("target_repo_web/scenario_10_dashboard");
                if specific.exists() {
                    specific
                } else {
                    demo_root.join("target_repo_web")
                }
            } else if scenario_id.contains("html") {
                demo_root.join("target_repo_web")
            } else {
                demo_root.join("target_repo_python")
            };
            prepare_from_local_source(&source_path, &target_dir)?
        }
        SourceType::LocalPath => {
            let local_path = req.source.local_path.as_deref().ok_or_else(|| {
                MigrateError::InvalidRequest(
                    "source.local_path is required when source_type=local_path".to_string(),
                )
            })?;
            prepare_from_local_source(Path::new(local_path), &target_dir)?
        }
        SourceType::GitUrl => {
            let git_url = req.source.git_url.as_deref().ok_or_else(|| {
                MigrateError::InvalidRequest(
                    "source.git_url is required when source_type=git_url".to_string(),
                )
            })?;
            if target_dir.exists() {
                fs::remove_dir_all(&target_dir)?;
            }
            Repository::clone(git_url, &target_dir)?
        }
    };

    ensure_initial_commit(&repo)?;

    // Optionally resolve base_ref (e.g., scenario branch or commit SHA)
    let base_ref = req.source.base_ref.trim();
    if !base_ref.is_empty() && base_ref != "HEAD" {
        if let Ok(obj) = repo.revparse_single(base_ref) {
            repo.checkout_tree(&obj, None)?;
            if repo.find_branch(base_ref, git2::BranchType::Local).is_ok() {
                let _ = repo.set_head(&format!("refs/heads/{}", base_ref));
            } else {
                let _ = repo.set_head_detached(obj.id());
            }
        }
    }

    let head_commit = repo.head()?.peel_to_commit()?;
    let base_commit = head_commit.id().to_string();

    let branch_name = format!("migrateforge/{}", migration_id);
    if repo
        .find_branch(&branch_name, git2::BranchType::Local)
        .is_err()
    {
        repo.branch(&branch_name, &head_commit, false)?;
    }
    repo.set_head(&format!("refs/heads/{}", branch_name))?;
    repo.checkout_head(Some(git2::build::CheckoutBuilder::default().force()))?;

    Ok(PrepareWorkspaceResult {
        migration_id,
        workspace_path: target_dir.display().to_string(),
        branch_name,
        base_commit,
        source_type: req.source.source_type,
        remote_push_disabled: true,
    })
}

fn prepare_from_local_source(source_path: &Path, target_dir: &Path) -> Result<Repository> {
    if !source_path.exists() {
        return Err(MigrateError::Workspace(format!(
            "source path does not exist: {}",
            source_path.display()
        )));
    }
    if target_dir.exists() {
        fs::remove_dir_all(target_dir)?;
    }
    if source_path.join(".git").exists() {
        // Clone locally so history and branches are preserved in isolation
        match Repository::clone(&source_path.display().to_string(), target_dir) {
            Ok(repo) => return Ok(repo),
            Err(_) => {
                // Fall back to clean directory copy + git init
                if target_dir.exists() {
                    let _ = fs::remove_dir_all(target_dir);
                }
            }
        }
    }
    copy_dir_recursive(source_path, target_dir)?;
    let repo = Repository::init(target_dir)?;
    Ok(repo)
}

fn copy_dir_recursive(src: &Path, dst: &Path) -> Result<()> {
    fs::create_dir_all(dst)?;
    for entry in fs::read_dir(src)? {
        let entry = entry?;
        let name = entry.file_name();
        let name_str = name.to_string_lossy();
        if matches!(
            name_str.as_ref(),
            ".git" | "node_modules" | ".venv" | "__pycache__" | "target"
        ) {
            continue;
        }
        let src_path = entry.path();
        let dst_path = dst.join(&name);
        let ft = entry.file_type()?;
        if ft.is_dir() {
            copy_dir_recursive(&src_path, &dst_path)?;
        } else if ft.is_file() {
            fs::copy(&src_path, &dst_path)?;
        }
    }
    Ok(())
}

fn ensure_initial_commit(repo: &Repository) -> Result<()> {
    if repo.head().is_ok() && repo.head()?.peel_to_commit().is_ok() {
        return Ok(());
    }
    let mut index = repo.index()?;
    index.add_all(["*"].iter(), IndexAddOption::DEFAULT, None)?;
    index.write()?;
    let tree_id = index.write_tree()?;
    let tree = repo.find_tree(tree_id)?;
    let sig = Signature::now("MigrateForge", "migrateforge@local")?;
    repo.commit(
        Some("HEAD"),
        &sig,
        &sig,
        "Initial workspace snapshot",
        &tree,
        &[],
    )?;
    Ok(())
}

/// Computes a unified git diff against HEAD (including untracked files in working tree).
pub fn diff_workspace(repo_path: &Path) -> Result<String> {
    let repo = Repository::open(repo_path)?;
    let head_tree = repo.head().ok().and_then(|h| h.peel_to_tree().ok());

    let mut opts = DiffOptions::new();
    opts.include_untracked(true)
        .recurse_untracked_dirs(true)
        .show_untracked_content(true);

    let diff = repo.diff_tree_to_workdir_with_index(head_tree.as_ref(), Some(&mut opts))?;
    let mut out = String::new();
    diff.print(DiffFormat::Patch, |_delta, _hunk, line| {
        let origin = line.origin();
        if matches!(origin, '+' | '-' | ' ') {
            out.push(origin);
        }
        if let Ok(content) = std::str::from_utf8(line.content()) {
            out.push_str(content);
        }
        true
    })?;
    Ok(out)
}

/// Stages specified wave files (or all modified files if `files` is empty) and creates a local commit.
/// Never pushes to any remote.
pub fn commit_wave(
    repo_path: &Path,
    wave_index: usize,
    message: &str,
    files: &[String],
) -> Result<String> {
    let repo = Repository::open(repo_path)?;
    let mut index = repo.index()?;

    if files.is_empty() {
        index.add_all(["*"].iter(), IndexAddOption::DEFAULT, None)?;
    } else {
        for f in files {
            let rel = f.trim_start_matches("./").trim_start_matches('/');
            let full = repo_path.join(rel);
            if full.exists() {
                index.add_path(Path::new(rel))?;
            } else {
                let _ = index.remove_path(Path::new(rel));
            }
        }
    }
    index.write()?;
    let tree_id = index.write_tree()?;
    let tree = repo.find_tree(tree_id)?;
    let sig = Signature::now("MigrateForge", "migrateforge@local")?;

    let commit_msg = if message.trim().is_empty() {
        format!("chore(migrateforge): apply verified wave {}", wave_index)
    } else {
        message.to_string()
    };

    let parents: Vec<git2::Commit<'_>> = match repo.head().and_then(|h| h.peel_to_commit()) {
        Ok(parent) => vec![parent],
        Err(_) => Vec::new(),
    };
    let parent_refs: Vec<&git2::Commit<'_>> = parents.iter().collect();

    let oid = repo.commit(Some("HEAD"), &sig, &sig, &commit_msg, &tree, &parent_refs)?;
    Ok(oid.to_string())
}

/// High-level MCP wrapper for `commit_wave` returning branch + commit metadata (NEVER pushes).
pub fn commit_wave_request(req: &CommitWaveRequest) -> Result<CommitWaveResult> {
    let repo_path = Path::new(&req.workspace_path);
    if !repo_path.exists() {
        return Err(MigrateError::Workspace(format!(
            "workspace_path does not exist: {}",
            req.workspace_path
        )));
    }
    let commit_sha = commit_wave(repo_path, req.wave_index, &req.message, &req.files)?;
    let repo = Repository::open(repo_path)?;
    let branch_name = repo
        .head()
        .ok()
        .and_then(|h| h.shorthand().map(ToString::to_string))
        .unwrap_or_else(|| "HEAD".to_string());

    Ok(CommitWaveResult {
        committed: true,
        commit_sha,
        wave_index: req.wave_index,
        branch_name,
        remote_push_disabled: true,
    })
}

#[derive(Debug)]
struct PatchHunk {
    old_start: usize,
    lines: Vec<(char, String)>,
}

#[derive(Debug)]
struct FilePatch {
    rel_path: String,
    is_new: bool,
    is_deleted: bool,
    hunks: Vec<PatchHunk>,
}

fn validate_safe_rel_path(rel: &str) -> Result<String> {
    let norm = normalize_rel_path(rel);
    if norm.is_empty()
        || norm.starts_with('/')
        || norm.split('/').any(|seg| seg == ".." || seg == ".git")
    {
        return Err(MigrateError::InvalidRequest(format!(
            "unsafe patch path rejected: {}",
            rel
        )));
    }
    Ok(norm)
}

fn parse_unified_patch(diff_text: &str) -> Result<Vec<FilePatch>> {
    let mut patches: Vec<FilePatch> = Vec::new();
    let mut current: Option<FilePatch> = None;
    let mut current_hunk: Option<PatchHunk> = None;

    for raw_line in diff_text.lines() {
        if let Some(rest) = raw_line.strip_prefix("diff --git ") {
            if let Some(h) = current_hunk.take() {
                if let Some(ref mut p) = current {
                    p.hunks.push(h);
                }
            }
            if let Some(p) = current.take() {
                patches.push(p);
            }
            let mut parts = rest.split_whitespace();
            let a_part = parts.next().unwrap_or("");
            let b_part = parts.next().unwrap_or(a_part);
            let clean_b = b_part.strip_prefix("b/").unwrap_or(b_part);
            let clean_a = a_part.strip_prefix("a/").unwrap_or(a_part);
            let rel_path = if clean_b == "/dev/null" {
                validate_safe_rel_path(clean_a)?
            } else {
                validate_safe_rel_path(clean_b)?
            };
            current = Some(FilePatch {
                rel_path,
                is_new: false,
                is_deleted: false,
                hunks: Vec::new(),
            });
            continue;
        }

        let Some(ref mut patch) = current else {
            continue;
        };

        if raw_line.starts_with("new file mode") {
            patch.is_new = true;
        } else if raw_line.starts_with("deleted file mode") {
            patch.is_deleted = true;
        } else if let Some(minus) = raw_line.strip_prefix("--- ") {
            if minus.trim() == "/dev/null" {
                patch.is_new = true;
            }
        } else if let Some(plus) = raw_line.strip_prefix("+++ ") {
            if plus.trim() == "/dev/null" {
                patch.is_deleted = true;
            } else {
                let clean = plus.trim().strip_prefix("b/").unwrap_or(plus.trim());
                patch.rel_path = validate_safe_rel_path(clean)?;
            }
        } else if raw_line.starts_with("@@ ") {
            if let Some(h) = current_hunk.take() {
                patch.hunks.push(h);
            }
            let old_start = raw_line
                .split_whitespace()
                .nth(1)
                .and_then(|s| s.strip_prefix('-'))
                .and_then(|s| s.split(',').next())
                .and_then(|n| n.parse::<usize>().ok())
                .unwrap_or(1);
            current_hunk = Some(PatchHunk {
                old_start,
                lines: Vec::new(),
            });
        } else if raw_line.starts_with("\\ No newline at end of file") {
            continue;
        } else if let Some(ref mut hunk) = current_hunk {
            if let Some(first) = raw_line.chars().next() {
                if matches!(first, '+' | '-' | ' ') {
                    hunk.lines.push((first, raw_line[1..].to_string()));
                }
            }
        }
    }

    if let Some(h) = current_hunk.take() {
        if let Some(ref mut p) = current {
            p.hunks.push(h);
        }
    }
    if let Some(p) = current.take() {
        patches.push(p);
    }
    Ok(patches)
}

fn apply_hunks_to_content(original: &str, hunks: &[PatchHunk]) -> Result<String> {
    let mut lines: Vec<String> = if original.is_empty() {
        Vec::new()
    } else {
        original.lines().map(ToString::to_string).collect()
    };
    let mut line_offset: isize = 0;

    for hunk in hunks {
        let target_idx = if hunk.old_start == 0 {
            0usize
        } else {
            ((hunk.old_start as isize - 1) + line_offset).max(0) as usize
        };

        let expected_old: Vec<&str> = hunk
            .lines
            .iter()
            .filter(|(op, _)| *op == ' ' || *op == '-')
            .map(|(_, l)| l.as_str())
            .collect();
        let replacement: Vec<String> = hunk
            .lines
            .iter()
            .filter(|(op, _)| *op == ' ' || *op == '+')
            .map(|(_, l)| l.clone())
            .collect();

        let match_pos = if matches_at(&lines, target_idx, &expected_old) {
            Some(target_idx)
        } else {
            let start = target_idx.saturating_sub(15);
            let end = (target_idx + 15).min(lines.len());
            (start..=end).find(|&pos| matches_at(&lines, pos, &expected_old))
        };

        let pos = match_pos.ok_or_else(|| {
            MigrateError::Workspace(format!(
                "hunk failed to apply at line {}: context mismatch",
                hunk.old_start
            ))
        })?;

        let old_len = expected_old.len();
        let new_len = replacement.len();
        lines.splice(pos..(pos + old_len), replacement);
        line_offset += new_len as isize - old_len as isize;
    }

    if lines.is_empty() {
        Ok(String::new())
    } else {
        Ok(format!("{}\n", lines.join("\n")))
    }
}

fn matches_at(lines: &[String], pos: usize, expected: &[&str]) -> bool {
    if pos + expected.len() > lines.len() {
        return false;
    }
    expected
        .iter()
        .enumerate()
        .all(|(i, exp)| lines[pos + i].as_str() == *exp)
}

/// Applies a unified git diff onto `workspace_path` on disk, or reverts working tree to `HEAD` when `revert == true`.
pub fn apply_wave_diff(req: &ApplyWaveDiffRequest) -> Result<ApplyWaveDiffResult> {
    let ws_root = Path::new(&req.workspace_path);
    if !ws_root.exists() {
        return Err(MigrateError::Workspace(format!(
            "workspace_path does not exist: {}",
            req.workspace_path
        )));
    }

    let patches = if req.git_diff.trim().is_empty() {
        Vec::new()
    } else {
        parse_unified_patch(&req.git_diff)?
    };

    if req.revert {
        let mut files_touched = Vec::new();
        if let Ok(repo) = Repository::open(ws_root) {
            let mut checkout = git2::build::CheckoutBuilder::default();
            checkout.force().remove_untracked(true);
            repo.checkout_head(Some(&mut checkout))?;
        }
        for p in &patches {
            files_touched.push(p.rel_path.clone());
            if p.is_new {
                let target = ws_root.join(&p.rel_path);
                if target.exists() {
                    let _ = fs::remove_file(&target);
                }
            }
        }
        return Ok(ApplyWaveDiffResult {
            applied: false,
            reverted: true,
            workspace_path: req.workspace_path.clone(),
            files_touched,
            message: "Reverted workspace to HEAD and cleaned untracked wave artifacts".to_string(),
        });
    }

    if patches.is_empty() {
        return Ok(ApplyWaveDiffResult {
            applied: true,
            reverted: false,
            workspace_path: req.workspace_path.clone(),
            files_touched: Vec::new(),
            message: "No diff hunks to apply".to_string(),
        });
    }

    let mut files_touched = Vec::new();
    for patch in &patches {
        let full_path = ws_root.join(&patch.rel_path);
        if patch.is_deleted {
            if full_path.exists() {
                fs::remove_file(&full_path)?;
            }
        } else if patch.is_new {
            if let Some(parent) = full_path.parent() {
                fs::create_dir_all(parent)?;
            }
            let new_content = apply_hunks_to_content("", &patch.hunks)?;
            fs::write(&full_path, new_content)?;
        } else {
            let existing = if full_path.exists() {
                fs::read_to_string(&full_path)?
            } else {
                String::new()
            };
            if let Some(parent) = full_path.parent() {
                fs::create_dir_all(parent)?;
            }
            let updated = apply_hunks_to_content(&existing, &patch.hunks)?;
            fs::write(&full_path, updated)?;
        }
        files_touched.push(patch.rel_path.clone());
    }

    Ok(ApplyWaveDiffResult {
        applied: true,
        reverted: false,
        workspace_path: req.workspace_path.clone(),
        files_touched: files_touched.clone(),
        message: format!("Applied unified diff to {} file(s)", files_touched.len()),
    })
}

fn sanitize_identifier(raw: &str) -> String {
    raw.chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || c == '-' || c == '_' {
                c
            } else {
                '-'
            }
        })
        .collect::<String>()
        .trim_matches('-')
        .to_string()
}
