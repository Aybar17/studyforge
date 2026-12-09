"""Interfaz de línea de comandos."""

from pathlib import Path

from typer.testing import CliRunner

from studyforge.cli import app

EJEMPLO = Path(__file__).parent.parent / "ejemplos" / "calculo-limites.md"


# =========================================================================== #
# CLI
# =========================================================================== #


class TestCLI:
    runner = CliRunner()

    def test_parse(self):
        r = self.runner.invoke(app, ["parse", str(EJEMPLO), "--detalle"])
        assert r.exit_code == 0, r.output
        assert "Bolzano" in r.output

    def test_flashcards(self, tmp_path):
        r = self.runner.invoke(app, ["flashcards", str(EJEMPLO), "-o", str(tmp_path), "-m", "Cálculo"])
        assert r.exit_code == 0, r.output
        assert (tmp_path / "Cálculo.apkg").exists() and (tmp_path / "Cálculo.csv").exists()

    def test_quiz_y_stats(self, tmp_path):
        db = tmp_path / "s.db"
        r = self.runner.invoke(
            app, ["quiz", str(EJEMPLO), "--db", str(db), "-n", "2", "--semilla", "3"], input="\n5\n\n1\n"
        )
        assert r.exit_code == 0, r.output
        assert "1/2" in r.output
        r = self.runner.invoke(app, ["stats", "--db", str(db)])
        assert r.exit_code == 0, r.output
        assert "50 %" in r.output


def test_cli_excluye_historial_por_defecto(tmp_path):
    (tmp_path / "Cálculo I - Historial.md").write_text("**Error útil:** x", encoding="utf-8")
    (tmp_path / "Concepto.md").write_text("# C\n## Error habitual\ny", encoding="utf-8")
    out = tmp_path / "out"
    r = CliRunner().invoke(app, ["flashcards", str(tmp_path), "-o", str(out), "-f", "csv"])
    assert r.exit_code == 0, r.output
    assert "1 error habitual" in r.output
    r = CliRunner().invoke(app, ["flashcards", str(tmp_path), "-o", str(out), "-f", "csv", "-x", ""])
    assert "2 errores habituales" in r.output


class TestCLICasosLimite:
    runner = CliRunner()

    def test_version(self):
        from studyforge import __version__

        r = self.runner.invoke(app, ["--version"])
        assert r.exit_code == 0 and __version__ in r.output

    def test_carpeta_sin_markdown(self, tmp_path):
        r = self.runner.invoke(app, ["parse", str(tmp_path)])
        assert r.exit_code == 1
        assert "No hay archivos .md" in r.output

    def test_apuntes_sin_bloques(self, tmp_path):
        (tmp_path / "vacio.md").write_text("# Nada\n\nTexto sin etiquetas.", encoding="utf-8")
        r = self.runner.invoke(app, ["flashcards", str(tmp_path), "-o", str(tmp_path / "out")])
        assert r.exit_code == 1
        assert not (tmp_path / "out").exists()

    def test_stats_sin_base_de_datos(self, tmp_path):
        r = self.runner.invoke(app, ["stats", "--db", str(tmp_path / "no.db")])
        assert r.exit_code == 1

    def test_quiz_sin_pendientes(self, tmp_path):
        db = tmp_path / "s.db"
        args = ["quiz", str(EJEMPLO), "--db", str(db), "-n", "50", "--semilla", "1"]
        r = self.runner.invoke(app, args, input="\n5\n" * 50)
        assert r.exit_code == 0, r.output
        r = self.runner.invoke(app, args)
        assert "No tienes tarjetas pendientes" in r.output

    def test_quiz_salir_con_q(self, tmp_path):
        r = self.runner.invoke(app, ["quiz", str(EJEMPLO), "--db", str(tmp_path / "s.db")], input="q\n")
        assert r.exit_code == 0, r.output
        assert "Resultado" not in r.output

    def test_formato_csv_solo(self, tmp_path):
        r = self.runner.invoke(app, ["flashcards", str(EJEMPLO), "-o", str(tmp_path), "-f", "csv"])
        assert r.exit_code == 0, r.output
        assert list(tmp_path.glob("*.csv")) and not list(tmp_path.glob("*.apkg"))


def test_quiz_opcion_nuevas(tmp_path):
    db = tmp_path / "s.db"
    args = ["quiz", str(EJEMPLO), "--db", str(db), "-n", "10", "--nuevas", "1"]
    r = CliRunner().invoke(app, args, input="\n5\n" * 10)
    assert r.exit_code == 0, r.output
    assert "1/1" in r.output
    r = CliRunner().invoke(app, args)
    assert "No tienes tarjetas pendientes" in r.output
