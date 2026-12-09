"""Parser: LaTeX, bloques etiquetados y recorrido de carpetas."""

from pathlib import Path

import pytest

from studyforge.anki_exporter import (
    block_to_card,
)
from studyforge.parser import (
    extract_math,
    latex_to_mathjax,
    normalize_label,
    parse_file,
    parse_path,
    parse_text,
    restore,
    tokenize,
)

EJEMPLO = Path(__file__).parent.parent / "ejemplos" / "calculo-limites.md"


# =========================================================================== #
# Parser: LaTeX
# =========================================================================== #


class TestLatex:
    def test_inline_y_display(self):
        spans = extract_math(r"Sea $f(x)=x^2$ y $$\int_0^1 f = \frac13$$ fin")
        assert [(s.content, s.display) for s in spans] == [("f(x)=x^2", False), (r"\int_0^1 f = \frac13", True)]

    def test_display_multilinea(self):
        spans = extract_math("$$\na + b\n= c\n$$")
        assert len(spans) == 1 and spans[0].display and spans[0].content == "a + b\n= c"

    def test_dolar_escapado_no_es_formula(self):
        assert extract_math(r"Cuesta \$5 y \$6") == []

    def test_precios_no_son_formulas(self):
        assert extract_math("Cuesta $5 y $6 en total") == []

    def test_ignora_codigo(self):
        text = "`echo $HOME$` y\n```bash\nx=$a$\n```\npero $y$ sí"
        assert [s.content for s in extract_math(text)] == ["y"]

    def test_formula_con_dolar_escapado_dentro(self):
        assert [s.content for s in extract_math(r"$a \$ b$")] == [r"a \$ b"]

    def test_conversion_mathjax(self):
        assert latex_to_mathjax(r"$x$ y $$y^2$$") == r"\(x\) y \[y^2\]"

    def test_conversion_respeta_codigo(self):
        assert latex_to_mathjax("`$x$` y $z$") == r"`$x$` y \(z\)"

    def test_delimitadores_mathjax_previos_se_respetan(self):
        assert latex_to_mathjax(r"\(a\) y \[b\]") == r"\(a\) y \[b\]"


# =========================================================================== #
# Parser: bloques
# =========================================================================== #


class TestBloques:
    def test_normalize_label(self):
        assert normalize_label("Definición") == "definition"
        assert normalize_label("LEMA") == "theorem"
        assert normalize_label("Fórmula") == "formula"
        assert normalize_label("Errores") == "mistake"
        assert normalize_label("Intuición") == "intuition"
        assert normalize_label("Observación") is None

    def test_callout(self):
        note = parse_text("> [!definicion] Grupo\n> Un conjunto con una operación $*$\n> asociativa.")
        (b,) = note.blocks
        assert (b.kind, b.title) == ("definition", "Grupo")
        assert b.content == "Un conjunto con una operación $*$\nasociativa."

    def test_callout_desconocido_se_ignora(self):
        assert parse_text("> [!note] Nada\n> texto").blocks == []

    def test_encabezado_con_numero_y_parentesis(self):
        note = parse_text("### Teorema 2.1 (Bolzano)\nSi $f$ es continua...\n\n### Otra cosa\nx")
        (b,) = note.blocks
        assert (b.kind, b.title, b.content) == ("theorem", "Bolzano", "Si $f$ es continua...")

    def test_encabezado_con_dos_puntos(self):
        (b,) = parse_text("## Definición: Derivada\nEl límite del cociente.").blocks
        assert (b.kind, b.title) == ("definition", "Derivada")

    @pytest.mark.parametrize(
        "heading,title",
        [
            ("## Ejemplo trabajado", "Ejemplo trabajado"),
            ("## Teorema de Bolzano", "Teorema de Bolzano"),
            ("## Definición de límite", "límite"),
            ("## Definición", ""),
        ],
    )
    def test_titulo_de_encabezado(self, heading, title):
        (b,) = parse_text(f"{heading}\ntexto").blocks
        assert b.title == title

    def test_plantilla_concepto_usa_titulo_de_la_nota(self):
        note = parse_text("# Axiomas\n\n## Relacionados\nx\n\n## Definición\nReglas básicas.\n\n## Ejemplo\ny")
        card = block_to_card(note.blocks[0])
        assert card.front == "¿Qué es <b>Axiomas</b>?" and card.back == "Reglas básicas."
        assert block_to_card(note.blocks[1]).front == "Ejemplo: <b>Axiomas</b>"

    def test_error_e_intuicion_de_plantilla(self):
        note = parse_text("# Límite\n## Intuición\nAcercarse.\n## Error habitual\nSustituir sin más.")
        intu, err = note.blocks
        assert (intu.kind, intu.title, err.kind, err.title) == ("intuition", "", "mistake", "")
        assert block_to_card(err).front == "¿Qué error habitual hay que evitar con <b>Límite</b>?"
        assert block_to_card(intu).front == "Explica la intuición de <b>Límite</b>"
        assert block_to_card(err).back == "Sustituir sin más."

    def test_error_con_titulo_explicito(self):
        (b,) = parse_text("**Error: dividir por cero.** Comprueba que $x \\neq 0$.").blocks
        assert (b.kind, b.title) == ("mistake", "dividir por cero")

    def test_ejemplo_titulado_lleva_contexto(self):
        (b,) = parse_text("# Clase 01\n## Ejemplo trabajado\nx").blocks
        assert block_to_card(b).front == "<b>Ejemplo trabajado</b> <i>(Clase 01)</i>"

    def test_seccion_es_el_padre(self):
        note = parse_text("# T\n## Límites\n**Definición.** a\n### Notas\n## Continuidad\n### Teorema\nb")
        assert [b.section for b in note.blocks] == ["Límites", "Continuidad"]

    def test_negrita(self):
        (b,) = parse_text("**Definición (Límite).** Decimos que $L$ es el límite\nsi...\n\nOtro párrafo").blocks
        assert b.title == "Límite"
        assert b.content == "Decimos que $L$ es el límite\nsi..."

    def test_negrita_no_corta_dentro_de_display(self):
        text = "**Teorema (Fórmula).** Se cumple\n$$\na = b\n\nc = d\n$$\n\nFuera"
        (b,) = parse_text(text).blocks
        assert "c = d" in b.content and "Fuera" not in b.content

    def test_preguntas_p_r(self):
        (b,) = parse_text("P: ¿Qué es $e$?\nR: El límite de $(1+1/n)^n$.").blocks
        assert (b.kind, b.title, b.content) == ("question", "¿Qué es $e$?", "El límite de $(1+1/n)^n$.")

    def test_pregunta_en_linea(self):
        (b,) = parse_text("- Capital de Francia :: París").blocks
        assert (b.title, b.content) == ("Capital de Francia", "París")

    def test_etiquetas_en_codigo_no_cuentan(self):
        text = "```\n**Teorema (falso).** no\n> [!definicion] tampoco\n```\n"
        note = parse_text(text)
        assert note.blocks == []
        assert len(note.code_blocks) == 1 and "falso" in note.code_blocks[0].code

    def test_demostracion_se_asocia_al_teorema(self):
        note = parse_text("### Teorema (T)\nEnunciado\n### Demostración\nPorque sí.")
        (b,) = note.blocks
        assert b.proof == "Porque sí."

    def test_frontmatter_y_etiquetas(self):
        note = parse_text("---\ntitle: Tema 1\ntags:\n  - calculo\n---\nTexto #importante y `#no`")
        assert note.title == "Tema 1"
        assert note.tags == ["calculo", "importante"]

    def test_archivo_de_ejemplo(self):
        note = parse_file(EJEMPLO)
        kinds = [b.kind for b in note.blocks]
        assert kinds.count("definition") == 2
        assert kinds.count("theorem") == 1
        assert kinds.count("example") == 1
        assert kinds.count("question") == 2
        assert note.code_blocks[0].language == "python"
        assert note.tags[:2] == ["calculo", "tema2"]
        assert any(m.display for m in note.math)

    def test_parse_path_ignora_obsidian(self, tmp_path):
        (tmp_path / ".obsidian").mkdir()
        (tmp_path / ".obsidian" / "x.md").write_text("**Definición (X).** x", encoding="utf-8")
        (tmp_path / "a.md").write_text("**Definición (A).** a", encoding="utf-8")
        notes = parse_path(tmp_path)
        assert [Path(n.path).name for n in notes] == ["a.md"]


def test_excluir_por_patron(tmp_path):
    (tmp_path / "Cálculo I - Historial.md").write_text("**Error útil:** x", encoding="utf-8")
    (tmp_path / "Concepto.md").write_text("## Definición\nx", encoding="utf-8")
    assert len(parse_path(tmp_path)) == 2
    notes = parse_path(tmp_path, ("*historial*",))
    assert [Path(n.path).name for n in notes] == ["Concepto.md"]
    # un archivo pasado directamente no se excluye
    assert len(parse_path(tmp_path / "Cálculo I - Historial.md", ("*historial*",))) == 1


def test_codigo_dentro_de_formula_display_se_restaura():
    # Regresión: el código en línea se tokenizaba antes que $$...$$ y quedaba un marcador.
    text = "$$`a`$$"
    masked, segments = tokenize(text)
    assert restore(masked, segments) == text
    assert extract_math(text)[0].content == "`a`"
    assert latex_to_mathjax(text) == r"\[`a`\]"
