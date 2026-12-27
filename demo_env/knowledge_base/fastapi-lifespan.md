---
title: FastAPI Lifespan Migration Guide
clearance: public
preset_id: fastapi-lifespan
version: "0.115"
---

# FastAPI `on_event` → `lifespan` Migration Guide

## Old → New API Table
| Deprecated API | Modern Replacement | Notes |
| :--- | :--- | :--- |
| `@app.on_event("startup")` | Code before `yield` in `@asynccontextmanager async def lifespan(app: FastAPI)` | Runs once before accepting requests. |
| `@app.on_event("shutdown")` | Code in `finally:` after `yield` in `lifespan` | Guarantees cleanup on exit. |
| `app = FastAPI()` | `app = FastAPI(lifespan=lifespan)` | Pass context manager to constructor. |

## Reference Pattern
```python
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from fastapi import FastAPI

@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # startup
    try:
        yield
    finally:
        # shutdown
        pass

app = FastAPI(lifespan=lifespan)
```
