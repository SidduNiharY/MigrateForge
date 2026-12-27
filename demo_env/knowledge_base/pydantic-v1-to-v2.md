---
title: Pydantic V1 to V2 Migration Guide
clearance: public
preset_id: pydantic-v1-to-v2
version: "2.10"
---

# Pydantic V1 → V2 Breaking-Change Guide

## Old → New API Table
| Deprecated V1 API | V2 Replacement | Notes |
| :--- | :--- | :--- |
| `class Config: orm_mode = True` | `model_config = ConfigDict(from_attributes=True)` | Import `ConfigDict` from `pydantic`. |
| `class Config: allow_population_by_field_name = True` | `model_config = ConfigDict(populate_by_name=True)` | Combine multiple flags in one `ConfigDict`. |
| `class Config: extra = "forbid"` | `model_config = ConfigDict(extra="forbid")` | Rejects unknown keys. |
| `@validator("x", pre=True)` | `@field_validator("x", mode="before")` + `@classmethod` | Always pair with `@classmethod`. |
| `@validator("x")` | `@field_validator("x")` + `@classmethod` | Default `mode="after"`. |
| `@root_validator` | `@model_validator(mode="after")` | Returns `self` instead of `values` dict. |
| `model.dict()` | `model.model_dump()` | Supports `mode="json"`. |
| `model.json()` | `model.model_dump_json()` | Fast Rust-backed JSON serialization. |
| `Model.parse_obj(data)` | `Model.model_validate(data)` | Validates dict or object. |
| `Model.parse_raw(text)` | `Model.model_validate_json(text)` | Validates raw JSON string/bytes. |
| `Model.schema()` | `Model.model_json_schema()` | Emits JSON Schema Draft 2020-12. |
| `Field(..., regex=...)` | `Field(..., pattern=...)` | `regex` keyword removed in V2. |

## Behavioral Caveats
- `field_validator` receives the single field value, not the full `values` dict.
- Cross-field invariants belong in `@model_validator(mode="after")` inspecting `self`.
