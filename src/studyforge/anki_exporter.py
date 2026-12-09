"""Bloques de apuntes -> tarjetas Anki (.apkg con genanki y .csv importable).

Las fórmulas se convierten a los delimitadores MathJax que entiende Anki:
``$x$`` -> ``\\(x\\)`` y ``$$x$$`` -> ``\\[x\\]``. El HTML se escapa (``<`` dentro de
una fórmula pasa a ``&lt;``, que MathJax vuelve a leer como ``<``).
"""

from __future__ import annotations

import csv
import hashlib
import html
import re
from dataclasses import dataclass, field
from pathlib import Path

from .parser import Block, Note, _Segment, _strip_accents, restore, tokenize

KIND_LABEL = {
    "definition": "Definición",
    "theorem": "Teorema",
    "formula": "Fórmula",
    "mistake": "Error habitual",
    "intuition": "Intuición",
    "example": "Ejemplo",
    "question": "Pregunta",
}

DEFAULT_KINDS = ("definition", "theorem", "formula", "mistake", "intuition", "question")

# IDs fijos: si cambian, Anki crearía un tipo de nota nuevo en cada importación.
MODEL_ID = 1_607_392_319
CSS = """
.card { font-family: system-ui, sans-serif; font-size: 20px; text-align: left;
        color: #222; background: #fff; line-height: 1.45; }
.nightMode .card, .card.nightMode { color: #eee; background: #2b2b2b; }
.tipo { font-size: 13px; text-transform: uppercase; letter-spacing: .06em; color: #888; }
.fuente { margin-top: 1.2em; font-size: 12px; color: #999; }
pre { background: rgba(127,127,127,.12); padding: .6em; border-radius: 6px; overflow-x: auto; }
code { font-family: ui-monospace, Consolas, monospace; font-size: .9em; }
"""


@dataclass
class Card:
    front: str  # HTML
    back: str  # HTML
    kind: str
    source: str = ""
    tags: list[str] = field(default_factory=list)

    @property
    def id(self) -> str:
        """Identificador estable (no depende del orden ni de la respuesta)."""
        key = f"{Path(self.source).name}|{self.kind}|{self.front}"
        return hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]


# --------------------------------------------------------------------------- #
# Markdown -> HTML para Anki
# --------------------------------------------------------------------------- #

_BOLD = re.compile(r"(\*\*|__)(?=\S)(.+?)(?<=\S)\1")
_ITALIC = re.compile(r"(?<![*\w])([*_])(?=\S)(.+?)(?<=\S)\1(?![*\w])")
_WIKILINK = re.compile(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]")
_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")


def md_to_anki_html(text: str) -> str:
    """Markdown ligero -> HTML seguro para un campo de Anki, con LaTeX para MathJax."""
    masked, segments = tokenize(text)
    masked = html.escape(masked, quote=False)
    masked = _WIKILINK.sub(r"\1", masked)
    masked = _LINK.sub(r"\1", masked)
    masked = _BOLD.sub(r"<b>\2</b>", masked)
    masked = _ITALIC.sub(r"<i>\2</i>", masked)
    masked = re.sub(r"^\s*[-*+]\s+", "• ", masked, flags=re.M)
    masked = masked.strip().replace("\n", "<br>")

    def render(seg: _Segment) -> str:
        if seg.kind == "inline":
            return r"\(" + html.escape(seg.body, quote=False) + r"\)"
        if seg.kind == "display":
            return r"\[" + html.escape(seg.body.strip(), quote=False) + r"\]"
        if seg.kind == "code":
            return "<code>" + html.escape(seg.raw.strip("`"), quote=False) + "</code>"
        # bloque de código: quitamos la valla
        lines = seg.raw.splitlines()
        lang = lines[0].strip().lstrip("`~").strip()
        body = "\n".join(lines[1:-1])
        cls = f' class="language-{html.escape(lang)}"' if lang else ""
        return f"<pre><code{cls}>" + html.escape(body, quote=False) + "</code></pre>"

    return restore(masked, segments, render)


def _strip_accents_lower(text: str) -> str:
    return _strip_accents(text).lower()


def _first_bold(text: str) -> str:
    m = _BOLD.search(text)
    return m.group(2) if m else ""


def _anki_tag(text: str) -> str:
    return re.sub(r"\s+", "_", text.strip()).replace('"', "")


# --------------------------------------------------------------------------- #
# Bloques -> tarjetas
# --------------------------------------------------------------------------- #


def block_to_card(block: Block, note_tags: list[str] | None = None, include_proof: bool = False) -> Card:
    label = KIND_LABEL.get(block.kind, block.kind.capitalize())
    title = block.title or _first_bold(block.content) or block.section

    if block.kind == "question":
        front = md_to_anki_html(block.title)
    elif block.kind == "definition":
        front = f"¿Qué es <b>{md_to_anki_html(title)}</b>?" if title else "Enuncia la definición"
    elif block.kind == "theorem":
        front = f"Enuncia: <b>{md_to_anki_html(title)}</b>" if title else "Enuncia el teorema"
    elif block.kind == "mistake":
        front = (
            f"¿Qué error habitual hay que evitar con <b>{md_to_anki_html(title)}</b>?"
            if title
            else "¿Qué error habitual hay que evitar?"
        )
    elif block.kind == "intuition":
        front = f"Explica la intuición de <b>{md_to_anki_html(title)}</b>" if title else "Explica la intuición"
    elif title and _strip_accents_lower(title).startswith(_strip_accents_lower(label)):
        front = f"<b>{md_to_anki_html(title)}</b>"  # "Ejemplo trabajado", sin repetir "Ejemplo:"
    else:
        front = f"{label}: <b>{md_to_anki_html(title)}</b>" if title else label
    if block.kind != "question" and block.section and block.section != title:
        front += f" <i>({html.escape(block.section)})</i>"

    back = md_to_anki_html(block.content)
    if include_proof and block.proof:
        back += "<hr><b>Demostración.</b><br>" + md_to_anki_html(block.proof)

    stem = Path(block.source).stem if block.source else ""
    tags = [_anki_tag(t) for t in (note_tags or [])]
    tags += [f"studyforge::{block.kind}"]
    if stem:
        tags.append(_anki_tag(f"apunte::{stem}"))
    return Card(front=front, back=back, kind=block.kind, source=block.source, tags=tags)


def notes_to_cards(
    notes: list[Note],
    kinds: tuple[str, ...] = DEFAULT_KINDS,
    include_proof: bool = False,
) -> list[Card]:
    cards: list[Card] = []
    seen: set[str] = set()
    for note in notes:
        for block in note.blocks:
            if block.kind not in kinds:
                continue
            card = block_to_card(block, note.tags, include_proof)
            if card.id not in seen:  # evita duplicados exactos
                seen.add(card.id)
                cards.append(card)
    return cards


# --------------------------------------------------------------------------- #
# Exportación
# --------------------------------------------------------------------------- #


def export_csv(cards: list[Card], path: str | Path, anki_header: bool = True) -> Path:
    """CSV UTF-8 (anverso, reverso, etiquetas). Con `anki_header`, Anki ≥2.1.55 lo
    importa sin preguntar el separador ni si hay HTML."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="") as fh:
        if anki_header:
            fh.write("#separator:Comma\n#html:true\n#tags column:3\n")
        writer = csv.writer(fh, quoting=csv.QUOTE_MINIMAL)
        if not anki_header:
            writer.writerow(["anverso", "reverso", "etiquetas"])
        for c in cards:
            writer.writerow([c.front, c.back, " ".join(c.tags)])
    return path


def deck_id(name: str) -> int:
    return int(hashlib.md5(name.encode("utf-8")).hexdigest()[:8], 16) % (1 << 30) + (1 << 30)


def _model():
    import genanki

    return genanki.Model(
        MODEL_ID,
        "studyforge (básico + MathJax)",
        fields=[{"name": "Anverso"}, {"name": "Reverso"}, {"name": "Tipo"}, {"name": "Fuente"}],
        templates=[
            {
                "name": "Tarjeta 1",
                "qfmt": '<div class="tipo">{{Tipo}}</div>{{Anverso}}',
                "afmt": '{{FrontSide}}<hr id="answer">{{Reverso}}<div class="fuente">{{Fuente}}</div>',
            }
        ],
        css=CSS,
    )


def export_apkg(cards: list[Card], path: str | Path, deck_name: str = "studyforge") -> Path:
    import genanki

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    model = _model()
    deck = genanki.Deck(deck_id(deck_name), deck_name)
    for c in cards:
        deck.add_note(
            genanki.Note(
                model=model,
                fields=[c.front, c.back, KIND_LABEL.get(c.kind, c.kind), html.escape(Path(c.source).name)],
                tags=c.tags,
                guid=genanki.guid_for(c.id),  # estable: reimportar actualiza en vez de duplicar
            )
        )
    genanki.Package(deck).write_to_file(str(path))
    return path
