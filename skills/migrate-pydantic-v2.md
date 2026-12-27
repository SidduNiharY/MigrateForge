---
name: migrate-pydantic-v2
description: Migrate Pydantic V1 models, validators, config classes, and serialization calls to idiomatic Pydantic V2 with zero suppressions.
track: in_place_upgrade
preset_id: pydantic-v1-to-v2
languages: [python]
---

# Skill: Migrate Pydantic V1 → V2

## Workflow
1. Inspect `ast-grep` hits and caller edges for the active wave before editing.
2. Convert models leaf-first (shared schemas before service APIs).
3. Replace every V1 construct using the mapping table below.
4. Preserve runtime validation semantics (`pre=True` → `mode="before"`, `always=True` → check default handling).
5. Run `ast-grep == 0`, `pytest`, `ruff`, and strict `ty` in the `py312` sandbox.

## Old → New Mapping
| Pydantic V1 | Pydantic V2 |
| :--- | :--- |
| `class Config: orm_mode = True` | `model_config = ConfigDict(from_attributes=True)` |
| `class Config: allow_population_by_field_name = True` | `model_config = ConfigDict(populate_by_name=True)` |
| `class Config: extra = "forbid"` | `model_config = ConfigDict(extra="forbid")` |
| `@validator("field", pre=True)` | `@field_validator("field", mode="before")` + `@classmethod` |
| `@validator("field")` | `@field_validator("field")` + `@classmethod` |
| `@root_validator` | `@model_validator(mode="after")` (or `mode="before"` with `@classmethod`) |
| `model.dict()` | `model.model_dump()` |
| `model.json()` | `model.model_dump_json()` |
| `Model.parse_obj(data)` | `Model.model_validate(data)` |
| `Model.parse_raw(raw)` | `Model.model_validate_json(raw)` |
| `Model.schema()` | `Model.model_json_schema()` |
| `model.copy(update=...)` | `model.model_copy(update=...)` |
| `Field(..., regex=...)` | `Field(..., pattern=...)` |

## Hard Guardrails
- Never add `# type: ignore` or `# noqa`.
- Never delete or skip existing validation tests.
- Always decorate `@field_validator` with `@classmethod`.
