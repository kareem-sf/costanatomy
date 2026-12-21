"""CostAnatomy — Dissect every rate down to its raw origin.

Zero-dependency, pure Python 3 standard library deterministic cost-cycle engine.
"""

__version__ = "0.0.1"

from .engine import analyze_cost_graph, load_and_analyze, ValidationError

__all__ = ["__version__", "analyze_cost_graph", "load_and_analyze", "ValidationError"]
