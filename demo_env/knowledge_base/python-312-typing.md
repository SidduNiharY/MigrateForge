---
title: Python 3.12 Typing and Packaging Modernization Guide
clearance: public
preset_id: typing-py312
version: "3.12"
---

# Python 3.12 Typing & `importlib.metadata` Guide

## Old → New API Table
| Legacy API | Python 3.12 Replacement | Notes |
| :--- | :--- | :--- |
| `Optional[T]` | `T \| None` | PEP 604 union syntax. |
| `Union[A, B]` | `A \| B` | PEP 604 union syntax. |
| `List[T]` | `list[T]` | PEP 585 built-in generic. |
| `Dict[K, V]` | `dict[K, V]` | PEP 585 built-in generic. |
| `datetime.utcnow()` | `datetime.now(UTC)` | Timezone-aware UTC (`from datetime import UTC`). |
| `datetime.utcfromtimestamp(ts)` | `datetime.fromtimestamp(ts, tz=UTC)` | Replaces deprecated naive UTC helper. |
| `pkg_resources.get_distribution(name).version` | `importlib.metadata.version(name)` | Stdlib replacement with zero `setuptools` runtime cost. |
