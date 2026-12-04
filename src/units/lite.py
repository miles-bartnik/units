"""Lightweight entry point for the dependency-free conversion API."""

from .core import Unit, conversion_factor, convert_unit_value

__all__ = ["Unit", "conversion_factor", "convert_unit_value"]