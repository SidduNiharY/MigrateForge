---
name: migrate-sqlalchemy-20
description: Migrate SQLAlchemy 1.4 declarative_base and session.query calls to SQLAlchemy 2.0 DeclarativeBase, Mapped[], and select() statements.
track: in_place_upgrade
preset_id: sqlalchemy-14-to-20
languages: [python]
---

# Skill: Migrate SQLAlchemy 1.4 → 2.0

## Workflow
1. Convert base/model definitions first (`declarative_base()` → `class Base(DeclarativeBase)`).
2. Convert `Column(...)` attributes to `Mapped[...]` + `mapped_column(...)` where applicable.
3. Replace `session.query(Model)` chains with `select(Model)` executed via `session.execute(...)` / `session.scalars(...)`.
4. Verify transaction boundaries (`with session.begin():` or explicit `commit()`/`rollback()`).
5. Verify zero remaining `declarative_base` or `.query(` AST hits plus full `pytest`, `ruff`, and strict `ty`.

## Old → New Mapping
| SQLAlchemy 1.4 | SQLAlchemy 2.0 |
| :--- | :--- |
| `from sqlalchemy.ext.declarative import declarative_base; Base = declarative_base()` | `from sqlalchemy.orm import DeclarativeBase; class Base(DeclarativeBase): pass` |
| `id = Column(Integer, primary_key=True)` | `id: Mapped[int] = mapped_column(Integer, primary_key=True)` |
| `session.query(User).filter(User.id == uid).first()` | `session.scalars(select(User).where(User.id == uid)).first()` |
| `session.query(User).filter_by(email=e).all()` | `session.scalars(select(User).filter_by(email=e)).all()` |
| `session.query(User).get(uid)` | `session.get(User, uid)` |
| `session.query(func.count(User.id)).scalar()` | `session.scalar(select(func.count(User.id)))` |

## Hard Guardrails
- Never silence typing errors with `# type: ignore`.
- Preserve query ordering, filtering, and `None`/not-found semantics.
