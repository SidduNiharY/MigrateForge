use crate::error::{MigrateError, Result};
use crate::models::Language;
use tree_sitter::{Parser, Tree};

pub fn tree_sitter_language(lang: Language) -> tree_sitter::Language {
    match lang {
        Language::Python => tree_sitter_python::LANGUAGE.into(),
        Language::Html => tree_sitter_html::LANGUAGE.into(),
        Language::Css => tree_sitter_css::LANGUAGE.into(),
        Language::Js => tree_sitter_javascript::LANGUAGE.into(),
        Language::Ts => tree_sitter_typescript::LANGUAGE_TYPESCRIPT.into(),
        Language::Tsx => tree_sitter_typescript::LANGUAGE_TSX.into(),
    }
}

pub fn parse_source(lang: Language, source: &str) -> Result<Tree> {
    let mut parser = Parser::new();
    parser
        .set_language(&tree_sitter_language(lang))
        .map_err(|e| MigrateError::Parser {
            language: lang.as_str().to_string(),
            message: e.to_string(),
        })?;
    parser
        .parse(source, None)
        .ok_or_else(|| MigrateError::Parser {
            language: lang.as_str().to_string(),
            message: "tree-sitter returned no syntax tree".to_string(),
        })
}

pub fn node_text<'a>(node: tree_sitter::Node<'_>, source: &'a str) -> &'a str {
    node.utf8_text(source.as_bytes()).unwrap_or("")
}

pub fn normalize_rel_path(path: &str) -> String {
    let trimmed = path.trim().trim_start_matches("./").replace('\\', "/");
    trimmed.trim_start_matches('/').to_string()
}
