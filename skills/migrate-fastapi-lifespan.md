---
name: migrate-fastapi-lifespan
description: Migrate deprecated FastAPI @app.on_event("startup"/"shutdown") hooks to asynccontextmanager lifespan handlers.
track: in_place_upgrade
preset_id: fastapi-lifespan
languages: [python]
---

# Skill: Migrate FastAPI Lifespan

## Workflow
1. Collect all `@app.on_event("startup")` and `@app.on_event("shutdown")` handlers for the service.
2. Consolidate them into a single `@asynccontextmanager async def lifespan(app: FastAPI) -> AsyncIterator[None]:` function.
3. Place startup logic before `yield` and shutdown logic in a `finally:` block after `yield`.
4. Pass `lifespan=lifespan` when constructing `FastAPI(...)` and remove all `@app.on_event(...)` decorators.
5. Verify with `TestClient` context manager (`with TestClient(app) as client:`) in `pytest`.

## Old → New Mapping
| Deprecated FastAPI | Modern FastAPI |
| :--- | :--- |
| `@app.on_event("startup") async def on_start(): ...` | Before `yield` inside `lifespan(app)` |
| `@app.on_event("shutdown") async def on_stop(): ...` | Inside `finally:` after `yield` inside `lifespan(app)` |
| `app = FastAPI()` | `app = FastAPI(lifespan=lifespan)` |

## Hard Guardrails
- Ensure shutdown cleanup runs even if an exception occurs during serving (`try: yield finally:`).
- Zero `@app.on_event` AST hits may remain.
