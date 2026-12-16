"""Compatibilidade com o nome antigo do módulo; use ``jetracing.main``."""

from .main import main
from .ui.app import App

CADToGCodeConverter = ModernCADToGCodeConverter = App

if __name__ == "__main__":
    main()
