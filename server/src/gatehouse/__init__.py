"""Gatehouse: a control room for coding agents, gated on the operator's GO."""

from importlib.metadata import version

__all__ = ["__version__"]

__version__: str = version("gatehouse")
