"""Revisión de apuntes (parse --avisos)."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from studyforge.avisos import CODIGOS, revisar_path, revisar_texto
from studyforge.cli import app

EJEMPLO = Path(__file__).parent.parent / "ejemplos" / "calculo-limites.md"


def codigos(text: str) -> list[tuple[int, str]]:
    return [(a.line, a.codigo) for a in revisar_texto(text)]


def test_ejemplo_sin_avisos():
    assert revisar_path(EJEMPLO) == []


def test_callout_desconocido():
    assert codigos("> [!idea] Algo\n> texto") == [(1, "callout-desconocido")]


@pytest.mark.parametrize("tipo", ["definicion", "Teorema", "tip", "warning", "NOTE"])
def test_callouts_conocidos_no_avisan(tipo):
    assert codigos(f"> [!{tipo}] X\n> y") == []


def test_pregunta_sin_respuesta():
    assert codigos("P: ¿Qué es?\n\nOtro párrafo") == [(1, "pregunta-sin-respuesta")]
    assert codigos("P: ¿Qué es?") == [(1, "pregunta-sin-respuesta")]


def test_pregunta_con_respuesta_tras_linea_vacia():
    assert codigos("P: ¿Qué es?\n\nR: Esto") == []


def test_bloque_vacio():
    assert codigos("### Teorema 1 (Vacío)\n## Otra sección\ntexto") == [(1, "bloque-vacio")]


def test_codigo_sin_cerrar():
    assert codigos("texto\n```python\nx = 1") == [(2, "codigo-sin-cerrar")]


def test_formula_sin_cerrar():
    assert codigos("a\n$$\nx + y") == [(2, "formula-sin-cerrar")]


def test_formula_cerrada_en_la_misma_linea():
    assert codigos("$$ x $$\n$$\ny\n$$") == []


def test_no_avisa_dentro_de_codigo_ni_de_formulas():
    text = "```\n> [!idea] x\nP: ¿?\n```\n$$\nP: ¿dentro?\n$$"
    assert codigos(text) == []


def test_lineas_cuentan_el_frontmatter():
    assert codigos("---\ntitle: x\n---\n> [!idea] y") == [(4, "callout-desconocido")]


def test_avisos_ordenados_y_codigos_documentados():
    avisos = revisar_texto("### Lema 2\n\n## S\n> [!raro] x\nP: ¿?\n```")
    assert [a.line for a in avisos] == sorted(a.line for a in avisos)
    assert {a.codigo for a in avisos} <= set(CODIGOS)


class TestCLI:
    runner = CliRunner()

    def test_sin_avisos(self):
        r = self.runner.invoke(app, ["parse", str(EJEMPLO), "--avisos", "--estricto"])
        assert r.exit_code == 0, r.output
        assert "Sin avisos" in r.output

    def test_con_avisos(self, tmp_path):
        (tmp_path / "a.md").write_text("> [!idea] x\n> y\n\n**Definición (A).** a", encoding="utf-8")
        r = self.runner.invoke(app, ["parse", str(tmp_path), "--avisos"])
        assert r.exit_code == 0, r.output
        assert "callout-desconocido" in r.output
        r = self.runner.invoke(app, ["parse", str(tmp_path), "--avisos", "--estricto"])
        assert r.exit_code == 1
