"""Apoio aos testes da janela: aplicativo isolado e mouse simulado."""

import pytest

from jetracing.main import _prepare_environment

tk = pytest.importorskip("tkinter")


@pytest.fixture
def app(monkeypatch, tmp_path):
    """Aplicativo com diálogos substituídos por uma lista de mensagens."""
    _prepare_environment()
    from jetracing.ui import app as module
    from jetracing.ui import files

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("sem tela")
    shown = []
    # Sim para tudo, menos para tratar o retângulo de fora como placa.
    monkeypatch.setattr(
        module.messagebox, "askyesno", lambda title="", *a, **k: "placa" not in title
    )
    for name in ("showerror", "showwarning", "showinfo"):
        monkeypatch.setattr(
            module.messagebox, name, lambda *a, _n=name, **k: shown.append((_n, a))
        )
    monkeypatch.setattr(module, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(files, "data_dir", lambda: str(tmp_path))
    instance = module.App(root)
    instance.shown = shown
    root.update()
    yield instance
    root.destroy()


def mouse(app, kind, point, shift=False, held=False):
    """Envia um evento do mouse em coordenadas do desenho."""
    x, y = app.viewer.to_screen(point)
    state = (1 if shift else 0) | (256 if held else 0)
    app.viewer.event_generate(kind, x=round(x), y=round(y), state=state)


def click(app, point, shift=False):
    """Simula um clique num ponto do desenho."""
    mouse(app, "<Motion>", point, shift)
    mouse(app, "<ButtonPress-1>", point, shift)
    mouse(app, "<ButtonRelease-1>", point, shift)


def drag(app, start, end, shift=False):
    """Simula um arraste."""
    mouse(app, "<ButtonPress-1>", start, shift)
    middle = ((start[0] + end[0]) / 2, (start[1] + end[1]) / 2)
    mouse(app, "<B1-Motion>", middle, shift, True)
    mouse(app, "<B1-Motion>", end, shift, True)
    mouse(app, "<ButtonRelease-1>", end, shift, True)
