"""Inicialização do aplicativo desktop."""

import logging
import logging.handlers
import os
import sys
import tempfile
from typing import List, Optional

_MACPORTS_TK = "/opt/local/lib/tk8-quartz/tk8.6"


def _prepare_environment() -> None:
    """Ajusta o processo atual, sem mudar nada no sistema."""
    if sys.base_prefix.startswith("/opt/local/") and "TK_LIBRARY" not in os.environ:
        # Reason: só o Python do MacPorts não encontra o próprio tk.tcl.
        if os.path.isfile(os.path.join(_MACPORTS_TK, "tk.tcl")):
            os.environ["TK_LIBRARY"] = _MACPORTS_TK
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (ImportError, AttributeError, OSError):
            pass  # Reason: não existe no Windows 7.


def _setup_log() -> None:
    """Grava o log na pasta do usuário, com tamanho limitado."""
    from .core.settings import data_dir

    try:
        handler = logging.handlers.RotatingFileHandler(
            os.path.join(data_dir(), "jetracing.log"),
            maxBytes=500000,
            backupCount=1,
            encoding="utf-8",
        )
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger = logging.getLogger("jetracing")
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)


def self_test(report: str) -> int:
    """Verifica o executável: importa, gera e monta a janela.

    Args:
        report (str): Arquivo que recebe o resultado.

    Returns:
        int: 0 se tudo funcionou.
    """
    import tkinter as tk
    import traceback

    try:
        import ezdxf

        from .core.postprocessor import generate_gcode
        from .core.settings import JobSettings
        from .core.text_export import text_contours
        from .core.toolpath import plan_job
        from .importers import load_drawing

        with tempfile.TemporaryDirectory() as folder:
            dxf = os.path.join(folder, "peça.dxf")
            doc = ezdxf.new()
            doc.modelspace().add_circle((50, 50), 20)
            doc.modelspace().add_spline([(0, 0), (5, 5), (10, 0)])
            doc.saveas(dxf)
            svg = os.path.join(folder, "a.svg")
            with open(svg, "w", encoding="utf-8") as handle:
                handle.write('<svg><path d="M0 0 C0 9 9 9 9 0 Z"/></svg>')
            assert text_contours("Ab", 30, (0, 0)), "texto não gerou contornos"
            settings = JobSettings(kerf=1.0)
            for path in (dxf, svg):
                plan = plan_job(load_drawing(path).contours, settings)
                assert "M30" in generate_gcode(plan, settings)
        from .ui.app import App
        from .ui.branding import ASSETS

        assert os.path.isfile(os.path.join(ASSETS, "logo-48.png")), "sem a logo"
        root = tk.Tk()
        App(root)
        root.update()
        root.destroy()
        message, code = "OK", 0
    except Exception:  # noqa: BLE001 - o relatório deve conter qualquer falha.
        message, code = traceback.format_exc(), 1
    with open(report, "w", encoding="utf-8") as handle:
        handle.write(message)
    return code


def main(argv: Optional[List[str]] = None) -> int:
    """Abre o aplicativo.

    Args:
        argv (Optional[List[str]]): Argumentos; um arquivo a abrir, ou
            ``--self-test ARQUIVO``.

    Returns:
        int: Código de saída.
    """
    args = sys.argv[1:] if argv is None else argv
    _prepare_environment()
    if len(args) == 2 and args[0] == "--self-test":
        return self_test(args[1])
    _setup_log()
    import tkinter as tk

    from .ui.app import App

    root = tk.Tk()
    app = App(root)
    if args and not args[0].startswith("-"):
        # Reason: no Windows, arrastar um arquivo sobre o .exe chega aqui.
        root.after(200, lambda: app.open_file(args[0]))
    root.mainloop()
    return 0
