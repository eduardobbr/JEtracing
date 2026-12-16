"""JEtracing: de desenhos (DXF, SVG, JSON) a G-code para corte com fio quente."""

__version__ = "2.0.0"

from .gcode_generator import GCodeGenerator

__all__ = ["GCodeGenerator"]
