"""Lectura de apuntes Markdown/Obsidian.

Reconoce:
- Bloques de código con ``` o ~~~ (su contenido nunca se interpreta).
- Matemáticas LaTeX: ``$...$`` (en línea) y ``$$...$$`` (display), respetando ``\\$``.
- Bloques etiquetados de cuatro formas:
    1. Callouts de Obsidian:      > [!definicion] Espacio vectorial
    2. Encabezados:               ### Teorema 2.1 (Bolzano)
    3. Etiqueta en negrita:       **Definición (Límite).** Decimos que ...
    4. Preguntas:                 P: ¿...?  /  R: ...      o      pregunta :: respuesta
"""

from __future__ import annotations

import fnmatch
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

# --------------------------------------------------------------------------- #
# Tipos de bloque
# --------------------------------------------------------------------------- #

KIND_ALIASES: dict[str, set[str]] = {
    "definition": {"definicion", "definition", "def", "concepto"},
    "theorem": {
        "teorema",
        "theorem",
        "proposicion",
        "proposition",
        "lema",
        "lemma",
        "corolario",
        "corollary",
        "propiedad",
        "property",
    },
    "formula": {"formula", "formulas"},
    "mistake": {"error", "errores", "mistake", "pitfall"},
    "intuition": {"intuicion", "intuition"},
    "example": {"ejemplo", "example", "ej"},
    "question": {"pregunta", "question", "faq", "q"},
    "proof": {"demostracion", "proof", "prueba"},
}

_ALIAS_TO_KIND = {alias: kind for kind, aliases in KIND_ALIASES.items() for alias in aliases}


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def normalize_label(label: str) -> str | None:
    """'Definición' -> 'definition'; devuelve None si no es una etiqueta conocida."""
    return _ALIAS_TO_KIND.get(_strip_accents(label).lower().strip())


@dataclass
class MathSpan:
    content: str
    display: bool


@dataclass
class CodeBlock:
    language: str
    code: str
    line: int


@dataclass
class Block:
    kind: str  # definition | theorem | formula | mistake | intuition | example | question | proof
    title: str
    content: str
    line: int
    source: str = ""
    section: str = ""
    proof: str = ""  # demostración asociada (para teoremas)


@dataclass
class Note:
    path: str
    title: str
    tags: list[str] = field(default_factory=list)
    blocks: list[Block] = field(default_factory=list)
    code_blocks: list[CodeBlock] = field(default_factory=list)
    math: list[MathSpan] = field(default_factory=list)

    def by_kind(self, kind: str) -> list[Block]:
        return [b for b in self.blocks if b.kind == kind]


# --------------------------------------------------------------------------- #
# Tokenización: código y matemáticas
# --------------------------------------------------------------------------- #

_FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})\s*([\w+#.-]*)")
_FENCED_BLOCK_RE = re.compile(r"^[ \t]*(?P<fence>`{3,}|~{3,})[^\n]*\n.*?^[ \t]*(?P=fence)[ \t]*$", re.M | re.S)
_INLINE_CODE_RE = re.compile(r"(?P<ticks>`+)(?!`).+?(?<!`)(?P=ticks)(?!`)", re.S)
_DISPLAY_MATH_RE = re.compile(r"(?<!\\)\$\$(?P<body>.+?)(?<!\\)\$\$", re.S)
# $x$: sin espacio tras el $ inicial ni antes del final, y no seguido de dígito
# (así "cuesta $5 y $6" no se toma como fórmula).
_INLINE_MATH_RE = re.compile(r"(?<![\\$])\$(?![\s$])(?P<body>(?:\\.|[^$\\\n])+?)(?<![\s\\])\$(?![$\d])")

_PLACEHOLDER = "\x00{}\x00"
_PLACEHOLDER_RE = re.compile(r"\x00(\d+)\x00")


@dataclass
class _Segment:
    kind: str  # code_block | code | display | inline
    raw: str
    body: str


def tokenize(text: str) -> tuple[str, list[_Segment]]:
    """Sustituye código y matemáticas por marcadores. Devuelve (texto, segmentos)."""
    segments: list[_Segment] = []

    def keep(kind: str, body_group: str | None = None):
        def repl(m: re.Match) -> str:
            body = m.group(body_group) if body_group else m.group(0)
            segments.append(_Segment(kind, m.group(0), body))
            return _PLACEHOLDER.format(len(segments) - 1)

        return repl

    text = _FENCED_BLOCK_RE.sub(keep("code_block"), text)
    text = _INLINE_CODE_RE.sub(keep("code"), text)
    text = _DISPLAY_MATH_RE.sub(keep("display", "body"), text)
    text = _INLINE_MATH_RE.sub(keep("inline", "body"), text)
    return text, segments


def restore(text: str, segments: list[_Segment], render=None) -> str:
    """Deshace tokenize(); `render(segment)` permite transformar cada segmento."""
    render = render or (lambda s: s.raw)
    # Un segmento puede contener marcadores de otros tokenizados antes
    # (p. ej. código en línea dentro de $$...$$): se sustituye hasta que no queden.
    for _ in range(len(segments) + 1):
        new = _PLACEHOLDER_RE.sub(lambda m: render(segments[int(m.group(1))]), text)
        if new == text:
            break
        text = new
    return text


def extract_math(text: str) -> list[MathSpan]:
    """Fórmulas LaTeX fuera de bloques de código, en orden de aparición."""
    masked, segments = tokenize(text)
    out = []
    for m in _PLACEHOLDER_RE.finditer(masked):
        seg = segments[int(m.group(1))]
        if seg.kind in ("display", "inline"):
            out.append(MathSpan(restore(seg.body, segments).strip(), seg.kind == "display"))
    return out


def latex_to_mathjax(text: str) -> str:
    """$x$ -> \\(x\\) y $$x$$ -> \\[x\\] (formato MathJax de Anki); el código queda intacto."""
    masked, segments = tokenize(text)

    def render(seg: _Segment) -> str:
        if seg.kind == "inline":
            return r"\(" + seg.body + r"\)"
        if seg.kind == "display":
            return r"\[" + seg.body.strip() + r"\]"
        return seg.raw

    return restore(masked, segments, render)


# --------------------------------------------------------------------------- #
# Frontmatter y etiquetas
# --------------------------------------------------------------------------- #

_TAG_RE = re.compile(r"(?<![\w&#/])#([A-Za-zÀ-ÿ_][\w/\-À-ÿ]*)")


def _parse_frontmatter(text: str) -> tuple[dict[str, object], str, int]:
    """YAML mínimo (clave: valor, listas en línea o con guiones). Devuelve (datos, resto, líneas)."""
    if not text.startswith("---"):
        return {}, text, 0
    lines = text.splitlines()
    end = next((i for i in range(1, len(lines)) if lines[i].strip() in ("---", "...")), None)
    if end is None:
        return {}, text, 0
    data: dict[str, object] = {}
    key = None
    for raw in lines[1:end]:
        if re.match(r"^\s*-\s+", raw) and key:
            data.setdefault(key, [])
            if isinstance(data[key], list):
                data[key].append(raw.split("-", 1)[1].strip().strip("'\""))
            continue
        m = re.match(r"^([\w-]+)\s*:\s*(.*)$", raw)
        if not m:
            continue
        key, value = m.group(1), m.group(2).strip()
        if value.startswith("[") and value.endswith("]"):
            data[key] = [v.strip().strip("'\"") for v in value[1:-1].split(",") if v.strip()]
        elif value:
            data[key] = value.strip("'\"")
        else:
            data[key] = []
    return data, "\n".join(lines[end + 1 :]), end + 1


# --------------------------------------------------------------------------- #
# Detección de bloques
# --------------------------------------------------------------------------- #

_HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_CALLOUT_RE = re.compile(r"^\s*>\s*\[!([\w-]+)\][+-]?\s*(.*)$")
_BOLD_RE = re.compile(r"^\s*(\*\*|__)(?P<label>.+?)\1\s*(?P<rest>.*)$")
# "Teorema 2.1 (Bolzano): resto" / "Definición: Límite" / "Lema."
_LABEL_RE = re.compile(
    r"^(?P<label>[^\W\d_]+)\.?\s*(?P<num>\d+(?:\.\d+)*)?\.?\s*"
    r"(?:\((?P<paren>[^)]*)\))?\s*(?P<sep>[:.\-—–])?\s*(?P<rest>.*)$"
)
_QUESTION_RE = re.compile(r"^\s*(?:P|Q|Pregunta|Question)\s*[:.]\s+(?P<q>.+)$", re.I)
_ANSWER_RE = re.compile(r"^\s*(?:R|A|Respuesta|Answer)\s*[:.]\s+(?P<a>.*)$", re.I)
_INLINE_QA_RE = re.compile(r"^\s*(?:[-*]\s+)?(?P<q>[^:`]+?)\s+::\s+(?P<a>.+)$")


def _parse_label(text: str) -> tuple[str, str, str] | None:
    """Devuelve (tipo, título, resto) si `text` empieza por una etiqueta conocida."""
    m = _LABEL_RE.match(text.strip())
    if not m:
        return None
    kind = normalize_label(m.group("label"))
    if not kind:
        return None
    paren, rest, num = m.group("paren"), m.group("rest").strip(), m.group("num")
    title = (paren or "").strip()
    if not title and rest and kind != "question":
        if kind in ("mistake", "intuition") and not m.group("sep"):
            # "Error habitual", "Errores frecuentes": la frase es solo la etiqueta;
            # el título será el concepto (encabezado padre o título de la nota)
            title = ""
        elif m.group("sep") or num:
            # "Definición: Límite" -> el título es lo que sigue
            title = rest
        elif kind == "definition":
            # "Definición de límite" -> "límite"
            title = re.sub(r"^(?:de(?:l| la| los| las)?)\s+", "", rest, flags=re.I)
        else:
            # "Teorema de Bolzano", "Ejemplo trabajado": el título es la frase entera
            title = f"{m.group('label')} {rest}"
        rest = ""
    if not title and num:
        title = f"{m.group('label')} {num}"
    return kind, title.strip().rstrip(".:"), rest


def _strip_callout_line(line: str) -> str:
    return re.sub(r"^\s*>\s?", "", line, count=1)


def _clean(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", text).strip()


class _Lines:
    """Vista de las líneas que marca cuáles están dentro de bloques de código o $$."""

    def __init__(self, text: str):
        self.lines = text.splitlines()
        self.in_code = [False] * len(self.lines)
        self.in_display = [False] * len(self.lines)
        self.code_blocks: list[tuple[int, str, str]] = []  # (índice inicio, lenguaje, código)
        fence = None
        start, lang, buf = 0, "", []
        display = False
        for i, line in enumerate(self.lines):
            if fence:
                self.in_code[i] = True
                if line.strip().startswith(fence) and not line.strip()[len(fence) :].strip():
                    self.code_blocks.append((start, lang, "\n".join(buf)))
                    fence = None
                else:
                    buf.append(line)
                continue
            m = _FENCE_RE.match(line)
            if m:
                fence, start, lang, buf = m.group(1), i, m.group(2), []
                self.in_code[i] = True
                continue
            self.in_display[i] = display
            # contamos $$ no escapados fuera de código en línea
            count = len(re.findall(r"(?<!\\)\$\$", re.sub(r"`[^`]*`", "", line)))
            if count % 2:
                display = not display
                self.in_display[i] = True

    def __len__(self):
        return len(self.lines)


def parse_text(text: str, source: str = "") -> Note:
    meta, body, offset = _parse_frontmatter(text)
    view = _Lines(body)
    lines = view.lines

    tags: list[str] = []
    fm_tags = meta.get("tags") or meta.get("tag") or []
    if isinstance(fm_tags, str):
        fm_tags = [t.strip() for t in re.split(r"[,\s]+", fm_tags) if t.strip()]
    tags.extend(t.lstrip("#") for t in fm_tags)

    title = str(meta.get("title", "")) if meta.get("title") else ""
    note = Note(path=source, title=title)

    blocks: list[Block] = []
    stack: list[tuple[int, str]] = []
    section = ""
    i = 0
    n = len(lines)

    def is_heading(j: int) -> re.Match | None:
        return None if view.in_code[j] or view.in_display[j] else _HEADING_RE.match(lines[j])

    while i < n:
        line = lines[i]
        lineno = i + 1 + offset

        if view.in_code[i]:
            i += 1
            continue

        if not view.in_display[i] and not _HEADING_RE.match(line):
            tags.extend(_TAG_RE.findall(tokenize(line)[0]))

        # 1) Encabezados
        h = is_heading(i)
        if h:
            level, text_h = len(h.group(1)), h.group(2)
            if level == 1 and not note.title:
                note.title = text_h
            label = _parse_label(text_h)
            # Pila de encabezados: la "sección" de un bloque es su encabezado padre,
            # no un apartado hermano (## Intuición no es contexto de ## Definición).
            while stack and stack[-1][0] >= level:
                stack.pop()
            section = stack[-1][1] if stack else ""
            if not label:
                stack.append((level, text_h))
            if label:
                kind, t, rest = label
                j = i + 1
                while j < n and not is_heading(j):
                    j += 1
                content = "\n".join(([rest] if rest else []) + lines[i + 1 : j])
                if kind == "question":
                    t = t or rest
                    content = "\n".join(lines[i + 1 : j])
                blocks.append(Block(kind, t, _clean(content), lineno, source, section))
                i = j
                continue
            i += 1
            continue

        section = stack[-1][1] if stack else ""

        # 2) Callouts de Obsidian
        c = _CALLOUT_RE.match(line) if not view.in_display[i] else None
        if c:
            kind = normalize_label(c.group(1))
            j = i + 1
            while j < n and lines[j].lstrip().startswith(">"):
                j += 1
            if kind:
                content = "\n".join(_strip_callout_line(x) for x in lines[i + 1 : j])
                blocks.append(Block(kind, c.group(2).strip(), _clean(content), lineno, source, section))
                i = j
                continue

        # 3) Etiqueta en negrita al inicio de un párrafo
        b = _BOLD_RE.match(line) if not view.in_display[i] else None
        if b:
            label = _parse_label(b.group("label"))
            if label:
                kind, t, rest_label = label
                rest = " ".join(x for x in (rest_label, b.group("rest").strip()) if x)
                j = i + 1
                while j < n and (lines[j].strip() or view.in_display[j]) and not is_heading(j):
                    if _BOLD_RE.match(lines[j]) and _parse_label(_BOLD_RE.match(lines[j]).group("label")):
                        break
                    j += 1
                content = "\n".join([rest] + lines[i + 1 : j])
                blocks.append(Block(kind, t, _clean(content), lineno, source, section))
                i = j
                continue

        # 4) Preguntas P:/R:
        q = _QUESTION_RE.match(line)
        if q:
            j = i + 1
            while j < n and not lines[j].strip():
                j += 1
            a = _ANSWER_RE.match(lines[j]) if j < n else None
            if a:
                k = j + 1
                while (
                    k < n
                    and (lines[k].strip() or view.in_display[k])
                    and not is_heading(k)
                    and not _QUESTION_RE.match(lines[k])
                ):
                    k += 1
                answer = "\n".join([a.group("a")] + lines[j + 1 : k])
                blocks.append(Block("question", q.group("q").strip(), _clean(answer), lineno, source, section))
                i = k
                continue

        # 5) pregunta :: respuesta (una línea)
        qa = _INLINE_QA_RE.match(line) if not view.in_display[i] else None
        if qa:
            blocks.append(Block("question", qa.group("q").strip(), qa.group("a").strip(), lineno, source, section))

        i += 1

    # Las demostraciones se asocian al teorema inmediatamente anterior.
    final: list[Block] = []
    for blk in blocks:
        if blk.kind == "proof" and final and final[-1].kind == "theorem" and not final[-1].proof:
            final[-1].proof = blk.content
        else:
            final.append(blk)

    for blk in final:
        blk.section = blk.section or note.title
    note.blocks = final
    note.code_blocks = [CodeBlock(lang, code, s + 1 + offset) for s, lang, code in view.code_blocks]
    note.math = extract_math(body)
    if not note.title:
        note.title = Path(source).stem if source else ""
    seen: set[str] = set()
    note.tags = [t for t in tags if not (t in seen or seen.add(t))]
    return note


def parse_file(path: str | Path) -> Note:
    path = Path(path)
    return parse_text(path.read_text(encoding="utf-8"), str(path))


IGNORED_DIRS = {".obsidian", ".trash", ".git", "node_modules", "__pycache__"}


def iter_markdown(path: str | Path, exclude: tuple[str, ...] = ()) -> list[Path]:
    """Archivos .md de una carpeta. `exclude` son patrones glob sobre el nombre del
    archivo (sin distinguir mayúsculas); un archivo pasado directamente nunca se excluye."""
    path = Path(path)
    if path.is_file():
        return [path]
    pats = [p.lower() for p in exclude if p]
    return sorted(
        p
        for p in path.rglob("*.md")
        if not any(part in IGNORED_DIRS for part in p.relative_to(path).parts)
        and not any(fnmatch.fnmatch(p.name.lower(), pat) for pat in pats)
    )


def parse_path(path: str | Path, exclude: tuple[str, ...] = ()) -> list[Note]:
    """Un archivo .md o una carpeta (recursiva, ignora .obsidian/.trash y `exclude`)."""
    return [parse_file(p) for p in iter_markdown(path, exclude)]
