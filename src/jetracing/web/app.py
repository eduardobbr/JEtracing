"""Interface web do JEtracing (Flask), sobre o mesmo núcleo do desktop."""

import logging
import os
import tempfile
from typing import Any, Dict, Tuple

from flask import (
    Flask,
    Response,
    jsonify,
    render_template,
    request,
    send_from_directory,
)

from ..core.finish import durations
from ..core.postprocessor import generate_gcode
from ..core.settings import JobSettings
from ..core.toolpath import plan_job, prepare
from ..importers import SUPPORTED_EXTENSIONS, load_drawing
from ..importers.json_shapes import shapes_to_contours

log = logging.getLogger("jetracing.web")
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024


def _error(message: str, status: int = 400) -> Tuple[Response, int]:
    """Monta uma resposta de erro.

    Args:
        message (str): Texto para o usuário.
        status (int): Código HTTP.

    Returns:
        tuple: Resposta e código.
    """
    return jsonify({"error": message}), status


def _payload() -> Dict[str, Any]:
    """Lê o JSON da requisição.

    Returns:
        dict: Dados.

    Raises:
        ValueError: Se não for um objeto JSON.
    """
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise ValueError("Dados inválidos.")
    return data


@app.errorhandler(413)
def too_large(_error_info) -> Tuple[Response, int]:
    """Informa que o arquivo passou do limite.

    Returns:
        tuple: Resposta e código.
    """
    return _error("O arquivo é maior que 16 MB.", 413)


@app.errorhandler(500)
def unexpected(_error_info) -> Tuple[Response, int]:
    """Responde em JSON também quando há falha interna.

    Returns:
        tuple: Resposta e código.
    """
    return _error("Erro interno. Os detalhes estão no log do servidor.", 500)


@app.route("/")
def index() -> str:
    """Página principal.

    Returns:
        str: HTML.
    """
    return render_template("index.html", extensions=",".join(SUPPORTED_EXTENSIONS))


@app.route("/brand/<name>")
def brand(name: str):
    """Entrega a logo e o ícone, os mesmos usados no desktop.

    Args:
        name (str): Nome do arquivo em ``assets``.

    Returns:
        Response: Imagem, ou 404.
    """
    folder = os.path.join(os.path.dirname(os.path.dirname(__file__)), "assets")
    return send_from_directory(folder, name)


@app.route("/api/upload", methods=["POST"])
def upload_file():
    """Importa um desenho.

    Returns:
        Response: Contornos em mm e avisos.
    """
    file = request.files.get("file")
    if file is None or not file.filename:
        return _error("Nenhum arquivo foi enviado.")
    # Reason: só a extensão vem do usuário; o nome em disco é sempre único.
    ext = os.path.splitext(file.filename)[1].lower()
    ext = "." + "".join(c for c in ext if c.isalnum())[:10]
    handle, path = tempfile.mkstemp(suffix=ext)
    os.close(handle)
    try:
        file.save(path)
        result = load_drawing(path)
    except ValueError as exc:
        return _error(str(exc))
    finally:
        os.remove(path)
    return jsonify(
        {
            "success": True,
            "shapes": [c.to_dict() for c in result.contours],
            "warnings": result.warnings,
            "filename": os.path.basename(file.filename.replace("\\", "/")),
        }
    )


@app.route("/api/generate", methods=["POST"])
def generate():
    """Gera o trajeto e o G-code.

    Returns:
        Response: G-code, movimentos, avisos e estatísticas.
    """
    try:
        data = _payload()
        # Reason: aceita também os parâmetros soltos da versão anterior.
        settings = JobSettings.from_dict(data.get("settings") or data)
        contours = shapes_to_contours(data.get("shapes"))
        plan = plan_job(contours, settings)
        gcode = generate_gcode(plan, settings, str(data.get("filename") or ""))
    except (ValueError, TypeError, AttributeError) as exc:
        return _error(str(exc))
    return jsonify(
        {
            "success": True,
            "gcode": gcode,
            "line_count": gcode.count("\n"),
            "contours": [c.to_dict() for c in prepare(contours, settings)],
            "moves": [
                ["out" if m.out else m.kind, m.x, m.y, seconds, m.pause]
                for m, seconds in zip(plan.moves, durations(plan.moves, settings))
            ],
            "warnings": plan.warnings,
            "stats": plan.stats,
        }
    )


def run() -> None:
    """Inicia o servidor local.

    Reason: por padrão só este computador acessa. Para liberar na rede, defina
    ``JETRACING_HOST=0.0.0.0``; o modo debug nunca é ligado.
    """
    app.run(
        host=os.environ.get("JETRACING_HOST", "127.0.0.1"),
        port=int(os.environ.get("JETRACING_PORT", "5001")),
        debug=False,
    )


if __name__ == "__main__":
    run()
