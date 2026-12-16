# Planejamento

## Objetivo

CAD/CAM leve e confiável para corte de EPS/XPS com fio quente no Mach3.

## Princípios

- Nunca perder geometria em silêncio: tudo que é ignorado vira aviso.
- Nunca gerar movimento rápido com o fio dentro do material.
- Qualquer alteração descarta o G-code anterior.
- Desktop e web usam o mesmo núcleo; nenhuma geometria é recalculada na interface.

## Estrutura (`src/jetracing`)

| Pasta | Responsabilidade |
|---|---|
| `core/` | Geometria, hierarquia e kerf, rotas, trajeto, pós-processador, configurações |
| `importers/` | DXF, SVG, JSON e G-code para contornos em mm |
| `ui/` | Desktop em Tkinter |
| `web/` | Flask e JavaScript |
| `gcode_generator.py` | API antiga, mantida por compatibilidade |

## Restrições

- Python 3.8 (Windows 7 experimental) e 3.11; Windows x86 e x64; offline e portátil.
- Dependências do executável fixadas em `requirements-desktop.txt`.
- Dataclasses em vez de pydantic no núcleo, para manter o executável leve.
- Arquivos com menos de 500 linhas, textos da interface em português.
- Ambiente local: `.venv`.
