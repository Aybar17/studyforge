"""Modo examen en terminal con repetición espaciada SM-2 y registro en SQLite."""

from __future__ import annotations

import html
import random
import re
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

from .anki_exporter import Card

# --------------------------------------------------------------------------- #
# SM-2 (SuperMemo 2, Wozniak 1990)
# --------------------------------------------------------------------------- #

MIN_EF = 1.3
DEFAULT_EF = 2.5


@dataclass(frozen=True)
class SM2State:
    repetitions: int = 0
    interval: int = 0  # días
    easiness: float = DEFAULT_EF


def sm2(state: SM2State, quality: int) -> SM2State:
    """Aplica una respuesta de calidad 0-5.

    - q < 3: se reinician las repeticiones y la tarjeta vuelve mañana.
    - q >= 3: intervalos 1, 6 y después I(n) = round(I(n-1) * EF).
    - EF' = EF + (0.1 - (5 - q) * (0.08 + (5 - q) * 0.02)), nunca por debajo de 1.3.
    """
    if not 0 <= quality <= 5:
        raise ValueError("la calidad debe estar entre 0 y 5")
    ef = max(MIN_EF, state.easiness + 0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    if quality < 3:
        return SM2State(0, 1, ef)
    reps = state.repetitions + 1
    if reps == 1:
        interval = 1
    elif reps == 2:
        interval = 6
    else:
        interval = max(1, round(state.interval * state.easiness))
    return SM2State(reps, interval, ef)


# --------------------------------------------------------------------------- #
# Almacenamiento
# --------------------------------------------------------------------------- #

SCHEMA = """
CREATE TABLE IF NOT EXISTS cards (
    id          TEXT PRIMARY KEY,
    front       TEXT NOT NULL,
    back        TEXT NOT NULL,
    kind        TEXT NOT NULL,
    source      TEXT,
    repetitions INTEGER NOT NULL DEFAULT 0,
    interval    INTEGER NOT NULL DEFAULT 0,
    easiness    REAL    NOT NULL DEFAULT 2.5,
    due         TEXT    NOT NULL,
    created     TEXT    NOT NULL
);
CREATE TABLE IF NOT EXISTS reviews (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    card_id   TEXT NOT NULL REFERENCES cards(id),
    reviewed  TEXT NOT NULL,
    quality   INTEGER NOT NULL,
    correct   INTEGER NOT NULL,
    interval  INTEGER NOT NULL,
    easiness  REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cards_due ON cards(due);
CREATE INDEX IF NOT EXISTS idx_reviews_card ON reviews(card_id);
"""


def default_db_path() -> Path:
    return Path.home() / ".studyforge" / "studyforge.db"


@dataclass
class StoredCard:
    id: str
    front: str
    back: str
    kind: str
    source: str
    state: SM2State
    due: date

    @property
    def is_new(self) -> bool:
        """Nunca respondida: cualquier respuesta deja un intervalo de al menos 1 día."""
        return self.state.interval == 0


class QuizStore:
    def __init__(self, path: str | Path = ":memory:"):
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # -- tarjetas ---------------------------------------------------------- #
    def sync(self, cards: Iterable[Card], today: date | None = None) -> tuple[int, int]:
        """Inserta tarjetas nuevas (vencen hoy) y actualiza el texto de las existentes
        sin tocar su progreso. Devuelve (nuevas, actualizadas)."""
        today = today or date.today()
        new = updated = 0
        with self.conn:
            for c in cards:
                cur = self.conn.execute(
                    "UPDATE cards SET front=?, back=?, kind=?, source=? WHERE id=?",
                    (c.front, c.back, c.kind, c.source, c.id),
                )
                if cur.rowcount:
                    updated += 1
                else:
                    self.conn.execute(
                        "INSERT INTO cards (id, front, back, kind, source, due, created) VALUES (?,?,?,?,?,?,?)",
                        (c.id, c.front, c.back, c.kind, c.source, today.isoformat(), today.isoformat()),
                    )
                    new += 1
        return new, updated

    def _row(self, r: sqlite3.Row) -> StoredCard:
        return StoredCard(
            r["id"],
            r["front"],
            r["back"],
            r["kind"],
            r["source"] or "",
            SM2State(r["repetitions"], r["interval"], r["easiness"]),
            date.fromisoformat(r["due"]),
        )

    def get(self, card_id: str) -> StoredCard | None:
        r = self.conn.execute("SELECT * FROM cards WHERE id=?", (card_id,)).fetchone()
        return self._row(r) if r else None

    def due(self, today: date | None = None, ids: set[str] | None = None) -> list[StoredCard]:
        today = today or date.today()
        rows = self.conn.execute("SELECT * FROM cards WHERE due <= ? ORDER BY due", (today.isoformat(),)).fetchall()
        cards = [self._row(r) for r in rows]
        return [c for c in cards if ids is None or c.id in ids]

    def all(self, ids: set[str] | None = None) -> list[StoredCard]:
        cards = [self._row(r) for r in self.conn.execute("SELECT * FROM cards").fetchall()]
        return [c for c in cards if ids is None or c.id in ids]

    # -- respuestas -------------------------------------------------------- #
    def record(self, card_id: str, quality: int, today: date | None = None) -> SM2State:
        today = today or date.today()
        card = self.get(card_id)
        if card is None:
            raise KeyError(card_id)
        new = sm2(card.state, quality)
        due = today + timedelta(days=new.interval)
        with self.conn:
            self.conn.execute(
                "UPDATE cards SET repetitions=?, interval=?, easiness=?, due=? WHERE id=?",
                (new.repetitions, new.interval, new.easiness, due.isoformat(), card_id),
            )
            self.conn.execute(
                "INSERT INTO reviews (card_id, reviewed, quality, correct, interval, easiness) VALUES (?,?,?,?,?,?)",
                (
                    card_id,
                    # la fecha del repaso es `today` (inyectable en tests), con la hora real
                    datetime.combine(today, datetime.now().time()).isoformat(timespec="seconds"),
                    quality,
                    int(quality >= 3),
                    new.interval,
                    new.easiness,
                ),
            )
        return new

    def new_studied_on(self, day: date) -> int:
        """Tarjetas cuya primera respuesta fue el día `day`."""
        return self.conn.execute(
            "SELECT COUNT(*) FROM (SELECT card_id, MIN(reviewed) AS first FROM reviews GROUP BY card_id) "
            "WHERE substr(first, 1, 10) = ?",
            (day.isoformat(),),
        ).fetchone()[0]

    # -- estadísticas ------------------------------------------------------ #
    def stats(self, today: date | None = None) -> dict:
        today = today or date.today()
        q = lambda sql, *a: self.conn.execute(sql, a).fetchone()[0]  # noqa: E731
        total_reviews = q("SELECT COUNT(*) FROM reviews")
        correct = q("SELECT COALESCE(SUM(correct),0) FROM reviews")
        upcoming = {}
        for d in range(1, 8):
            day = today + timedelta(days=d)
            upcoming[day.isoformat()] = q("SELECT COUNT(*) FROM cards WHERE due = ?", day.isoformat())
        by_kind = dict(self.conn.execute("SELECT kind, COUNT(*) FROM cards GROUP BY kind").fetchall())
        hardest = self.conn.execute(
            """SELECT c.front, c.easiness,
                      SUM(1 - r.correct) AS fails, COUNT(r.id) AS n
               FROM cards c JOIN reviews r ON r.card_id = c.id
               GROUP BY c.id HAVING fails > 0
               ORDER BY fails DESC, c.easiness ASC LIMIT 5"""
        ).fetchall()
        return {
            "cards": q("SELECT COUNT(*) FROM cards"),
            "new": q("SELECT COUNT(*) FROM cards c WHERE NOT EXISTS (SELECT 1 FROM reviews r WHERE r.card_id = c.id)"),
            "due_today": q("SELECT COUNT(*) FROM cards WHERE due <= ?", today.isoformat()),
            "reviews": total_reviews,
            "correct": correct,
            "accuracy": (correct / total_reviews) if total_reviews else None,
            "mature": q("SELECT COUNT(*) FROM cards WHERE interval >= 21"),
            "avg_easiness": q("SELECT AVG(easiness) FROM cards"),
            "by_kind": by_kind,
            "upcoming": upcoming,
            "hardest": [dict(r) for r in hardest],
        }


# --------------------------------------------------------------------------- #
# Sesión interactiva
# --------------------------------------------------------------------------- #

GRADES = {
    "0": "En blanco",
    "1": "Mal (me sonaba al verla)",
    "2": "Mal (casi)",
    "3": "Bien, con mucho esfuerzo",
    "4": "Bien, dudando",
    "5": "Perfecto",
}


def html_to_terminal(text: str) -> str:
    """HTML de la tarjeta -> markup de Rich (LaTeX resaltado, sin etiquetas)."""
    from rich.markup import escape

    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"<hr[^>]*>", "\n" + "─" * 20 + "\n", text)
    text = re.sub(r"</?pre[^>]*>", "\n", text)
    parts = re.split(r"(<b>.*?</b>|<i>.*?</i>|<code[^>]*>.*?</code>|\\\(.*?\\\)|\\\[.*?\\\])", text, flags=re.S)
    out = []
    for p in parts:
        if not p:
            continue
        if p.startswith("<b>"):
            out.append("[bold]" + escape(html.unescape(_strip_tags(p))) + "[/bold]")
        elif p.startswith("<i>"):
            out.append("[italic]" + escape(html.unescape(_strip_tags(p))) + "[/italic]")
        elif p.startswith("<code"):
            out.append("[green]" + escape(html.unescape(_strip_tags(p))) + "[/green]")
        elif p.startswith("\\(") or p.startswith("\\["):
            body = html.unescape(p[2:-2]).strip()
            wrap = ("$", "$") if p.startswith("\\(") else ("\n  $$ ", " $$\n")
            out.append("[cyan]" + escape(wrap[0] + body + wrap[1]) + "[/cyan]")
        else:
            out.append(escape(html.unescape(_strip_tags(p))))
    return "".join(out).strip()


def _strip_tags(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text)


@dataclass
class SessionResult:
    answered: int = 0
    correct: int = 0
    quit_early: bool = False


class QuizSession:
    """Lanza preguntas aleatorias. `input_fn` y `console` se inyectan para poder testear."""

    def __init__(
        self,
        store: QuizStore,
        console=None,
        input_fn: Callable[[str], str] = input,
        rng: random.Random | None = None,
        today: date | None = None,
    ):
        from rich.console import Console

        self.store = store
        self.console = console or Console()
        self.input = input_fn
        self.rng = rng or random.Random()
        self.today = today or date.today()

    def pick(
        self, n: int, ids: set[str] | None = None, cram: bool = False, max_new: int | None = None
    ) -> list[StoredCard]:
        """Tarjetas vencidas al azar; con `cram`, completa con no vencidas.

        `max_new` limita las tarjetas nunca estudiadas por día, contando las que ya
        se estudiaron por primera vez hoy en sesiones anteriores.
        """
        due = self.store.due(self.today, ids)
        if max_new is not None:
            allowed = max(0, max_new - self.store.new_studied_on(self.today))
            new = [c for c in due if c.is_new]
            self.rng.shuffle(new)
            due = [c for c in due if not c.is_new] + new[:allowed]
        self.rng.shuffle(due)
        chosen = due[:n]
        if cram and len(chosen) < n:
            taken = {x.id for x in chosen}
            rest = [c for c in self.store.all(ids) if c.id not in taken and not (max_new is not None and c.is_new)]
            self.rng.shuffle(rest)
            chosen += rest[: n - len(chosen)]
        return chosen

    def ask_grade(self) -> int | None:
        while True:
            raw = self.input("Calidad 0-5 (q = salir): ").strip().lower()
            if raw in ("q", "salir", "exit"):
                return None
            if raw in GRADES:
                return int(raw)
            self.console.print("[red]Escribe un número del 0 al 5.[/red]")

    def run(self, cards: list[StoredCard]) -> SessionResult:
        from rich.panel import Panel
        from rich.table import Table

        result = SessionResult()
        legend = Table.grid(padding=(0, 2))
        for k, v in GRADES.items():
            legend.add_row(f"[bold]{k}[/bold]", v)

        for idx, card in enumerate(cards, 1):
            self.console.rule(f"[bold]{idx}/{len(cards)}[/bold] · {card.kind}")
            self.console.print(Panel(html_to_terminal(card.front), title="Pregunta", border_style="blue"))
            attempt = self.input("Tu respuesta (Enter para ver la solución, q = salir): ")
            if attempt.strip().lower() == "q":
                result.quit_early = True
                break
            self.console.print(Panel(html_to_terminal(card.back), title="Respuesta", border_style="green"))
            self.console.print(legend)
            grade = self.ask_grade()
            if grade is None:
                result.quit_early = True
                break
            state = self.store.record(card.id, grade, self.today)
            result.answered += 1
            result.correct += grade >= 3
            nxt = self.today + timedelta(days=state.interval)
            self.console.print(
                f"[dim]Próxima revisión: {nxt.day}/{nxt.month}/{nxt.year} "
                f"(intervalo {state.interval} d, EF {state.easiness:.2f})[/dim]"
            )
        return result
