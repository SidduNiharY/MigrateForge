"""Export MigrateForge FastAPI OpenAPI 3.1 JSON schema to backend/openapi.json."""

from __future__ import annotations

import json
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]


def export_openapi(output_path: Path | None = None) -> Path:
    if str(BACKEND_ROOT) not in sys.path:
        sys.path.insert(0, str(BACKEND_ROOT))

    from app.api.app import create_app
    from app.core.config import Settings

    target = output_path or (BACKEND_ROOT / "openapi.json")
    settings = Settings(
        environment="test",
        database_url="sqlite+aiosqlite:///:memory:",
        prefer_remote_mcp=False,
        connect_falkordb=False,
    )
    app = create_app(settings=settings)
    schema = app.openapi()
    target.write_text(json.dumps(schema, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return target


if __name__ == "__main__":
    out = export_openapi()
    print(f"Exported OpenAPI 3.1 schema to {out}")
