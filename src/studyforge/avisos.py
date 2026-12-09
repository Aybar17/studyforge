"""Revisión de apuntes: construcciones que el parser ignora o interpreta a medias.

Cada aviso señala archivo y línea para que se pueda corregir el apunte. No cambia
lo que extrae `parse_text`; solo explica lo que se ha quedado fuera.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from .parser import (
    _ANSWER_RE,
    _CALLOUT_RE,
    _FENCE_RE,
    _QUESTION_RE,
    _parse_frontmatter,
    iter_markdown,
    normalize_label,
    parse_text,
)

# Tipos de callout que Obsidian trae de serie; no son apuntes para tarjetas,
# así que no se avisa de ellos.
OBSIDIAN_CALLOUTS = {
    "note", "abstract", "summary", "tldr", "info", "todo", "tip", "hint", "important",
    "success", "check", "done", "question", "help", "faq", "warning", "caution",
    "attention", "failure", "fail", "missing", "danger", "bug", "example", "quote", "cite",
}  # fmt: skip

CODIGOS = {
    "callout-desconocido": "Callout con un tipo que no es una etiqueta de studyforge ni de Obsidian",
    "pregunta-sin-respuesta": "Pregunta P: sin una línea R: a continuación",
    "bloque-vacio": "Bloque etiquetado sin contenido",
    "codigo-sin-cerrar": "Bloque de código sin valla de cierre",
    "formula-sin-cerrar": "Fórmula $$ sin cerrar",
}


@dataclass(frozen=True)
class Aviso:
    path: str
    line: int
    codigo: str
    mensaje: str


def revisar_texto(text: str, source: str = "") -> list[Aviso]:
    """Avisos de un apunte, ordenados por línea."""
    _, body, offset = _parse_frontmatter(text)
    lines = body.splitlines()
    avisos: list[Aviso] = []

    def aviso(i: int, codigo: str, detalle: str) -> None:
        avisos.append(Aviso(source, i + 1 + offset, codigo, detalle))

    fence: str | None = None
    fence_line = 0
    display_line: int | None = None
    for i, line in enumerate(lines):
        if fence:
            if line.strip().startswith(fence) and not line.strip()[len(fence) :].strip():
                fence = None
            continue
        m = _FENCE_RE.match(line)
        if m:
            fence, fence_line = m.group(1), i
            continue
        if len(re.findall(r"(?<!\\)\$\$", re.sub(r"`[^`]*`", "", line))) % 2:
            display_line = i if display_line is None else None
        if display_line is not None and display_line != i:
            continue

        c = _CALLOUT_RE.match(line)
        if c:
            tipo = c.group(1)
            if not normalize_label(tipo) and tipo.lower() not in OBSIDIAN_CALLOUTS:
                aviso(i, "callout-desconocido", f"[!{tipo}] no genera tarjeta")

        if _QUESTION_RE.match(line):
            j = i + 1
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j >= len(lines) or not _ANSWER_RE.match(lines[j]):
                aviso(i, "pregunta-sin-respuesta", line.strip()[:60])

    if fence:
        aviso(fence_line, "codigo-sin-cerrar", f"valla {fence} abierta hasta el final del archivo")
    if display_line is not None:
        aviso(display_line, "formula-sin-cerrar", "$$ abierto hasta el final del archivo")

    for block in parse_text(text, source).blocks:
        if not block.content.strip() and block.kind != "question":
            avisos.append(Aviso(source, block.line, "bloque-vacio", f"{block.kind}: {block.title or 'sin título'}"))

    return sorted(avisos, key=lambda a: a.line)


def revisar_path(path: str | Path, exclude: tuple[str, ...] = ()) -> list[Aviso]:
    """Avisos de un archivo .md o de todos los de una carpeta."""
    out: list[Aviso] = []
    for p in iter_markdown(path, exclude):
        out.extend(revisar_texto(p.read_text(encoding="utf-8"), str(p)))
    return out
