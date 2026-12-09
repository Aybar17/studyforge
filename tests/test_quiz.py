"""Almacenamiento SQLite y sesión de quiz."""

import io
import random
from datetime import date, timedelta

from studyforge.anki_exporter import (
    Card,
)
from studyforge.quiz_engine import QuizSession, QuizStore, html_to_terminal

HOY = date(2026, 12, 9)


# =========================================================================== #
# Quiz y SQLite
# =========================================================================== #


def _cards():
    return [Card(f"P{i}", f"R{i}", "question", "t.md") for i in range(5)]


class TestQuiz:
    def test_sync_no_duplica(self):
        store = QuizStore()
        assert store.sync(_cards(), HOY) == (5, 0)
        assert store.sync(_cards(), HOY) == (0, 5)
        assert len(store.due(HOY)) == 5

    def test_record_programa_siguiente(self):
        store = QuizStore()
        c = _cards()[0]
        store.sync([c], HOY)
        store.record(c.id, 5, HOY)
        assert store.get(c.id).due == HOY + timedelta(days=1)
        assert store.due(HOY) == []
        store.record(c.id, 5, HOY + timedelta(days=1))
        assert store.get(c.id).due == HOY + timedelta(days=7)

    def test_stats(self):
        store = QuizStore()
        cards = _cards()
        store.sync(cards, HOY)
        store.record(cards[0].id, 5, HOY)
        store.record(cards[1].id, 1, HOY)
        s = store.stats(HOY)
        assert s["reviews"] == 2 and s["correct"] == 1 and s["accuracy"] == 0.5
        assert s["new"] == 3
        assert s["hardest"][0]["front"] == "P1"
        assert s["upcoming"][(HOY + timedelta(days=1)).isoformat()] == 2

    def test_sesion_interactiva(self):
        from rich.console import Console

        store = QuizStore()
        store.sync(_cards(), HOY)
        respuestas = iter(["", "5", "mi intento", "x", "2", "q"])
        session = QuizSession(
            store,
            console=Console(file=io.StringIO()),
            input_fn=lambda _: next(respuestas),
            rng=random.Random(1),
            today=HOY,
        )
        chosen = session.pick(3)
        result = session.run(chosen)
        assert (result.answered, result.correct, result.quit_early) == (2, 1, True)
        # acertada y fallada vencen mañana; la tercera (abandonada) sigue pendiente hoy
        assert len(store.due(HOY)) == 3
        fallada = store.get(chosen[1].id)
        assert fallada.state.repetitions == 0 and fallada.due == HOY + timedelta(days=1)

    def test_pick_cram(self):
        store = QuizStore()
        cards = _cards()
        store.sync(cards, HOY)
        for c in cards[:4]:
            store.record(c.id, 5, HOY)
        session = QuizSession(store, rng=random.Random(0), today=HOY)
        assert len(session.pick(3)) == 1
        assert len(session.pick(3, cram=True)) == 3

    def test_html_to_terminal(self):
        out = html_to_terminal(r"¿Qué es <b>x</b>?<br>\(a &lt; b\)")
        assert "[bold]x[/bold]" in out and "$a < b$" in out


class TestLimiteNuevas:
    @staticmethod
    def _store(n: int = 10) -> tuple[QuizStore, list[Card]]:
        store = QuizStore()
        cards = [Card(front=f"P{i}", back=f"R{i}", kind="question", source="n.md") for i in range(n)]
        store.sync(cards, HOY)
        return store, cards

    def test_tarjeta_nueva_hasta_primera_respuesta(self):
        store, cards = self._store(1)
        assert store.get(cards[0].id).is_new
        store.record(cards[0].id, 0, HOY)
        assert not store.get(cards[0].id).is_new

    def test_limita_nuevas(self):
        store, _ = self._store()
        session = QuizSession(store, rng=random.Random(0), today=HOY)
        assert len(session.pick(10, max_new=3)) == 3
        assert len(session.pick(10, max_new=0)) == 0
        assert len(session.pick(10)) == 10

    def test_repasos_no_cuentan_como_nuevas(self):
        store, cards = self._store()
        ayer = HOY - timedelta(days=1)
        for c in cards[:4]:
            store.record(c.id, 0, ayer)  # falladas ayer: vencen hoy, ya no son nuevas
        session = QuizSession(store, rng=random.Random(0), today=HOY)
        chosen = session.pick(10, max_new=2)
        assert sum(c.is_new for c in chosen) == 2
        assert len(chosen) == 6

    def test_el_limite_es_diario(self):
        store, cards = self._store()
        for c in cards[:2]:
            store.record(c.id, 5, HOY)
        assert store.new_studied_on(HOY) == 2
        session = QuizSession(store, rng=random.Random(0), today=HOY)
        assert len(session.pick(10, max_new=3)) == 1
        manana = QuizSession(store, rng=random.Random(0), today=HOY + timedelta(days=1))
        assert sum(c.is_new for c in manana.pick(10, max_new=3)) == 3

    def test_cram_respeta_el_limite(self):
        store, _ = self._store()
        session = QuizSession(store, rng=random.Random(0), today=HOY)
        assert len(session.pick(10, cram=True, max_new=3)) == 3
