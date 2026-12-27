pub mod error;
pub mod git_ops;
pub mod graph;
pub mod models;
pub mod parser;
pub mod planner;
pub mod scanner;
pub mod verifier;

pub use error::{MigrateError, Result};
pub use git_ops::{
    apply_wave_diff, commit_wave, commit_wave_request, diff_workspace, prepare_workspace,
};
pub use graph::{deduplicate_html_fragments, extract_dependency_graph};
pub use models::*;
pub use parser::{parse_source, tree_sitter_language};
pub use planner::{compute_migration_waves, compute_sccs};
pub use scanner::{
    detect_vendor_libraries, find_references, scan_patterns, scan_source_str, VendorScanSummary,
};
pub use verifier::verify_wave_diff;
