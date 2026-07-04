"""Cross-cutting infrastructure with no business logic.

Everything in here (config, security primitives, logging, error handling,
middleware, rate limiting, pagination) is domain-agnostic and reusable by any
module. Keeping it separate from ``app.modules`` is the first lesson in
separation of concerns.
"""
