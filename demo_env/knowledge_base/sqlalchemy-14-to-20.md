---
title: SQLAlchemy 1.4 to 2.0 Migration Guide
clearance: public
preset_id: sqlalchemy-14-to-20
version: "2.0"
---

# SQLAlchemy 1.4 → 2.0 Breaking-Change Guide

## Old → New API Table
| Legacy 1.4 API | SQLAlchemy 2.0 Replacement | Notes |
| :--- | :--- | :--- |
| `from sqlalchemy.ext.declarative import declarative_base` | `from sqlalchemy.orm import DeclarativeBase` | Define `class Base(DeclarativeBase): pass`. |
| `id = Column(Integer, primary_key=True)` | `id: Mapped[int] = mapped_column(Integer, primary_key=True)` | Better type safety under `ty`/mypy. |
| `session.query(Model).filter(cond).first()` | `session.scalars(select(Model).where(cond)).first()` | Import `select` from `sqlalchemy`. |
| `session.query(Model).filter_by(k=v).all()` | `session.scalars(select(Model).filter_by(k=v)).all()` | Returns typed `Sequence[Model]`. |
| `session.query(Model).get(pk)` | `session.get(Model, pk)` | Legacy `Query.get()` removed in 2.0. |
| `session.query(func.count(Model.id)).scalar()` | `session.scalar(select(func.count(Model.id)))` | Direct scalar execution. |

## Behavioral Caveats
- Always check for `None` when calling `.first()` or `session.get()`.
- Keep explicit `session.commit()` or `with session.begin():` boundaries.
