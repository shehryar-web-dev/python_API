"""TaskMan — a FastAPI backend built as a learning vehicle for backend concepts.

The package is a *modular monolith*: cross-cutting infrastructure lives in the
top-level sub-packages (``core``, ``db``, ``cache``, ``realtime``, ``worker``)
and each business domain is a self-contained package under ``app.modules``.
"""

__version__ = "0.1.0"
