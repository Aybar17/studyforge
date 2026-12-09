"""Exportación a Anki (.apkg) y CSV."""

import csv
import sqlite3
import zipfile
from pathlib import Path

from studyforge.anki_exporter import (
    Card,
    block_to_card,
    deck_id,
    export_apkg,
    export_csv,
    md_to_anki_html,
    notes_to_cards,
)
from studyforge.parser import (
    Block,
    parse_file,
)

EJEMPLO = Path(__file__).parent.parent / "ejemplos" / "calculo-limites.md"


# =========================================================================== #
# Exportación
# =========================================================================== #


class TestExport:
    def test_html_mathjax_y_escape(self):
        out = md_to_anki_html(r"Si $a < b$ y **x** entonces $$\sum_i x_i$$")
        assert r"\(a &lt; b\)" in out
        assert r"\[\sum_i x_i\]" in out
        assert "<b>x</b>" in out

    def test_html_escapa_texto(self):
        assert "&lt;script&gt;" in md_to_anki_html("<script>alert(1)</script>")

    def test_html_bloque_codigo(self):
        out = md_to_anki_html("```python\nx = 1 < 2\n```")
        assert out == '<pre><code class="language-python">x = 1 &lt; 2</code></pre>'

    def test_tarjeta_definicion(self):
        card = block_to_card(Block("definition", "Límite", "Para todo $\\varepsilon$", 1, "a/tema.md"), ["calculo"])
        assert card.front == "¿Qué es <b>Límite</b>?"
        assert card.back == r"Para todo \(\varepsilon\)"
        assert "calculo" in card.tags and "apunte::tema" in card.tags

    def test_id_estable(self):
        b = Block("question", "¿2+2?", "4", 1, "x.md")
        assert block_to_card(b).id == block_to_card(Block("question", "¿2+2?", "cuatro", 9, "x.md")).id

    def test_filtrado_por_tipo(self):
        notes = [parse_file(EJEMPLO)]
        assert {c.kind for c in notes_to_cards(notes)} == {"definition", "theorem", "question"}
        assert len(notes_to_cards(notes, ("definition", "theorem", "question", "example"))) == 6

    def test_csv(self, tmp_path):
        cards = notes_to_cards([parse_file(EJEMPLO)])
        path = export_csv(cards, tmp_path / "out.csv")
        lines = path.read_text(encoding="utf-8").splitlines()
        assert lines[:3] == ["#separator:Comma", "#html:true", "#tags column:3"]
        rows = list(csv.reader(lines[3:]))
        assert len(rows) == len(cards)
        assert all(len(r) == 3 for r in rows)
        assert any(r"\[0 &lt; |x - a|" in r[1] for r in rows)

    def test_csv_sin_cabecera_anki(self, tmp_path):
        path = export_csv([Card("a", "b", "question")], tmp_path / "x.csv", anki_header=False)
        assert path.read_text(encoding="utf-8").splitlines()[0] == "anverso,reverso,etiquetas"

    def test_apkg(self, tmp_path):
        cards = notes_to_cards([parse_file(EJEMPLO)])
        path = export_apkg(cards, tmp_path / "mazo.apkg", "Grado::Cálculo I")
        with zipfile.ZipFile(path) as z:
            assert "collection.anki2" in z.namelist()
            z.extract("collection.anki2", tmp_path)
        con = sqlite3.connect(tmp_path / "collection.anki2")
        flds = [r[0] for r in con.execute("SELECT flds FROM notes")]
        con.close()
        assert len(flds) == len(cards)
        assert any(r"\(\lim_{x \to a} f(x) = L\)" in f for f in flds)

    def test_deck_id_estable(self):
        assert deck_id("A") == deck_id("A") != deck_id("B")
