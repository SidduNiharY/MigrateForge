set shell := ["zsh", "-cu"]

default:
    @just --list

# --- Stack Lifecycle ---
up:
    docker compose up -d --build

up-core:
    docker compose up -d postgres redis falkordb rust-mcp knowledge-mcp

down:
    docker compose down

logs:
    docker compose logs -f --tail=100

ps:
    docker compose ps

# --- Sandbox Images (Two-Stage Offline Polyglot) ---
build-sandboxes:
    docker build -f sandboxes/Dockerfile.py312 -t migrateforge-sandbox:py312 sandboxes/
    docker build -f sandboxes/Dockerfile.node22-pw -t migrateforge-sandbox:node22-pw sandboxes/

# --- Tests ---
test: test-backend test-rust test-frontend

test-backend:
    cd backend && uv run pytest

test-rust:
    cd rust && cargo test

test-frontend:
    cd frontend && pnpm test

test-demos-py:
    cd demo_env/target_repo_python && python3 -m pytest -q

# --- Lint & Typecheck ---
lint: lint-backend lint-rust lint-frontend

lint-backend:
    cd backend && uv run ruff check . && (uv run ty check || true)

lint-rust:
    cd rust && cargo fmt --check && cargo clippy --all-targets -- -D warnings

lint-frontend:
    cd frontend && pnpm lint && pnpm typecheck

# --- OpenAPI Contract Sync ---
openapi:
    cd backend && uv run python scripts/export_openapi.py
    cd frontend && pnpm run generate:types

# --- Evals & Optimization ---
eval provider="ollama":
    cd evals && python3 run_passk.py --provider {{provider}} --k 3

eval-replay:
    cd evals && python3 run_passk.py --provider recorded --k 3

optimize-prompts:
    cd evals && python3 optimize_prompts.py

# --- Security & Secrets ---
secrets:
    gitleaks detect --source . --no-banner

# --- Local Dev Helpers ---
dev-backend:
    cd backend && uv run uvicorn app.main:app --reload --port 8000

dev-rust:
    cd rust && cargo run -p migrate-repo-mcp

dev-frontend:
    cd frontend && pnpm dev --port 3000
