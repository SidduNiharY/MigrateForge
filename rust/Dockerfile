# syntax=docker/dockerfile:1.7

FROM rust:1.85-bookworm AS builder

WORKDIR /build

RUN apt-get update && apt-get install -y --no-install-recommends \
    pkg-config \
    libssl-dev \
    cmake \
    clang \
    && rm -rf /var/lib/apt/lists/*

# Copy workspace manifests first for dependency layer caching
COPY Cargo.toml Cargo.lock* ./
COPY migrate-core/Cargo.toml migrate-core/Cargo.toml
COPY migrate-repo-mcp/Cargo.toml migrate-repo-mcp/Cargo.toml
COPY migrateforge-cli/Cargo.toml migrateforge-cli/Cargo.toml

# Create dummy sources to pre-build dependencies
RUN mkdir -p migrate-core/src migrate-repo-mcp/src migrateforge-cli/src \
    && echo "pub fn _stub() {}" > migrate-core/src/lib.rs \
    && echo "fn main() {}" > migrate-repo-mcp/src/main.rs \
    && echo "fn main() {}" > migrateforge-cli/src/main.rs \
    && cargo build --release --workspace \
    && rm -rf migrate-core/src migrate-repo-mcp/src migrateforge-cli/src

# Copy real source files and build release binaries
COPY migrate-core/src migrate-core/src
COPY migrate-repo-mcp/src migrate-repo-mcp/src
COPY migrateforge-cli/src migrateforge-cli/src

RUN touch migrate-core/src/lib.rs migrate-repo-mcp/src/main.rs migrateforge-cli/src/main.rs \
    && cargo build --release --workspace \
    && strip target/release/migrate-repo-mcp target/release/migrateforge

FROM debian:bookworm-slim AS runtime

RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates \
    curl \
    wget \
    libssl3 \
    git \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 --shell /bin/false migrateforge

WORKDIR /app

COPY --from=builder /build/target/release/migrate-repo-mcp /usr/local/bin/migrate-repo-mcp
COPY --from=builder /build/target/release/migrateforge /usr/local/bin/migrateforge

RUN mkdir -p /app/workspaces /app/demo_env && chown -R migrateforge:migrateforge /app

USER migrateforge

ENV RUST_LOG=info,migrate_repo_mcp=info,migrate_core=info
ENV MCP_BIND_ADDR=0.0.0.0:8081
ENV MIGRATEFORGE_WORKSPACES_DIR=/app/workspaces
ENV MIGRATEFORGE_DEMO_ENV_DIR=/app/demo_env

EXPOSE 8081

HEALTHCHECK --interval=15s --timeout=5s --start-period=5s --retries=3 \
    CMD curl -fsS http://127.0.0.1:8081/healthz || exit 1

ENTRYPOINT ["/usr/local/bin/migrate-repo-mcp"]
