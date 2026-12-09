"""Interfaz de línea de comandos: parse, flashcards, quiz y stats."""

from __future__ import annotations

import random
from datetime import date
from enum import Enum
from pathlib import Path
from typing import Optional

import typer
from rich.console import Console
from rich.markup import escape
from rich.table import Table
from rich.tree import Tree

from . import __version__
from .anki_exporter import DEFAULT_KINDS, KIND_LABEL, export_apkg, export_csv, notes_to_cards
from .avisos import CODIGOS, revisar_path
from .parser import parse_path
from .quiz_engine import QuizSession, QuizStore, default_db_path

app = typer.Typer(
    name="studyforge",
    help="Apuntes Markdown/Obsidian → tarjetas Anki, modo examen con SM-2 y estadísticas.",
    no_args_is_help=True,
    rich_markup_mode="rich",
)
console = Console()

KIND_STYLE = {
    "definition": "cyan",
    "theorem": "magenta",
    "formula": "blue",
    "mistake": "red",
    "intuition": "bright_blue",
    "example": "yellow",
    "question": "green",
    "proof": "dim",
}

PLURAL = {
    "definition": "definiciones",
    "theorem": "teoremas",
    "formula": "fórmulas",
    "mistake": "errores habituales",
    "intuition": "intuiciones",
    "example": "ejemplos",
    "question": "preguntas",
}

KINDS_SHOWN = ("definition", "theorem", "formula", "mistake", "intuition", "example", "question")

PathArg = typer.Argument(..., exists=True, help="Uno o varios archivos .md o carpetas (bóveda).")
DEFAULT_EXCLUDE = ["*historial*", "prompt*"]
ExcludeOpt = typer.Option(
    DEFAULT_EXCLUDE,
    "--excluir",
    "-x",
    help="Patrón glob de nombres de archivo a ignorar en carpetas (repetible). "
    "Por defecto: registros de sesiones (*historial*) y prompts. Usa -x '' para no excluir nada.",
)
DbOpt = typer.Option(None, "--db", help="Base de datos SQLite (por defecto ~/.studyforge/studyforge.db).")


class Formato(str, Enum):
    apkg = "apkg"
    csv = "csv"
    ambos = "ambos"


def _fecha(d: date) -> str:
    return f"{d.day}/{d.month}/{d.year}"


def _load(paths: list[Path], exclude: list[str] | None = None):
    notes = [n for p in paths for n in parse_path(p, tuple(exclude or ()))]
    if not notes:
        console.print("[yellow]No hay archivos .md en las rutas indicadas.[/yellow]")
        raise typer.Exit(1)
    return notes


def _version(value: bool):
    if value:
        console.print(f"studyforge {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: bool = typer.Option(False, "--version", callback=_version, is_eager=True, help="Muestra la versión."),
):
    pass


@app.command()
def parse(
    path: list[Path] = PathArg,
    excluir: list[str] = ExcludeOpt,
    detalle: bool = typer.Option(False, "--detalle", "-d", help="Muestra cada bloque detectado."),
    avisos: bool = typer.Option(
        False, "--avisos", "-a", help="Lista lo que el parser ignora: callouts desconocidos, preguntas sin respuesta…"
    ),
    estricto: bool = typer.Option(False, "--estricto", help="Con --avisos, termina con código 1 si hay alguno."),
):
    """Analiza los apuntes y resume definiciones, teoremas, ejemplos, preguntas, fórmulas y código."""
    notes = _load(path, excluir)
    table = Table(title="Apuntes: " + escape(", ".join(p.name for p in path)), header_style="bold")
    table.add_column("Archivo")
    for kind in KINDS_SHOWN:
        table.add_column(PLURAL[kind].capitalize(), justify="right", style=KIND_STYLE[kind])
    table.add_column("LaTeX", justify="right")
    table.add_column("Código", justify="right")

    totals = [0] * (len(KINDS_SHOWN) + 2)
    for note in notes:
        counts = [len(note.by_kind(k)) for k in KINDS_SHOWN]
        counts += [len(note.math), len(note.code_blocks)]
        totals = [a + b for a, b in zip(totals, counts, strict=True)]
        table.add_row(escape(Path(note.path).name), *map(str, counts))
    if len(notes) > 1:
        table.add_section()
        table.add_row("[bold]Total[/bold]", *[f"[bold]{t}[/bold]" for t in totals])
    console.print(table)

    if detalle:
        for note in notes:
            tree = Tree(f"[bold]{escape(note.title)}[/bold] [dim]{escape(note.path)}[/dim]")
            if note.tags:
                tree.add("[dim]etiquetas: " + escape(", ".join(note.tags)) + "[/dim]")
            for b in note.blocks:
                style = KIND_STYLE.get(b.kind, "white")
                label = KIND_LABEL.get(b.kind, b.kind)
                preview = b.content.replace("\n", " ")
                preview = preview[:90] + ("…" if len(preview) > 90 else "")
                node = tree.add(
                    f"[{style}]{label}[/{style}] [bold]{escape(b.title or '—')}[/bold] [dim](l. {b.line})[/dim]"
                )
                node.add(escape(preview))
                if b.proof:
                    node.add("[dim]+ demostración[/dim]")
            console.print(tree)

    if avisos:
        encontrados = [a for p in path for a in revisar_path(p, tuple(excluir or ()))]
        if not encontrados:
            console.print("[green]Sin avisos.[/green]")
            return
        tabla = Table(title=f"Avisos ({len(encontrados)})", header_style="bold")
        tabla.add_column("Archivo")
        tabla.add_column("Línea", justify="right")
        tabla.add_column("Tipo", style="yellow")
        tabla.add_column("Detalle")
        for a in encontrados:
            tabla.add_row(escape(Path(a.path).name), str(a.line), a.codigo, escape(a.mensaje))
        console.print(tabla)
        for codigo in sorted({a.codigo for a in encontrados}):
            console.print(f"[dim]{codigo}: {CODIGOS[codigo]}[/dim]")
        if estricto:
            raise typer.Exit(1)


@app.command()
def flashcards(
    path: list[Path] = PathArg,
    excluir: list[str] = ExcludeOpt,
    salida: Path = typer.Option(Path("salida"), "--salida", "-o", help="Carpeta de salida."),
    mazo: str = typer.Option(
        "studyforge", "--mazo", "-m", help="Nombre del mazo de Anki (admite subniveles: Grado::Cálculo I)."
    ),
    formato: Formato = typer.Option(Formato.ambos, "--formato", "-f"),
    ejemplos: bool = typer.Option(False, "--ejemplos", help="Incluye también los ejemplos."),
    demostraciones: bool = typer.Option(
        False, "--demostraciones", help="Añade la demostración al reverso de los teoremas."
    ),
):
    """Genera tarjetas Anki (.apkg y/o .csv) con LaTeX compatible con MathJax."""
    notes = _load(path, excluir)
    kinds = DEFAULT_KINDS + (("example",) if ejemplos else ())
    cards = notes_to_cards(notes, kinds, include_proof=demostraciones)
    if not cards:
        console.print("[yellow]No se ha detectado ninguna definición, teorema ni pregunta.[/yellow]")
        raise typer.Exit(1)

    base = "".join(c if c.isalnum() or c in "-_" else "_" for c in mazo.replace("::", "-"))
    written = []
    if formato in (Formato.apkg, Formato.ambos):
        written.append(export_apkg(cards, salida / f"{base}.apkg", mazo))
    if formato in (Formato.csv, Formato.ambos):
        written.append(export_csv(cards, salida / f"{base}.csv"))

    by_kind: dict[str, int] = {}
    for c in cards:
        by_kind[c.kind] = by_kind.get(c.kind, 0) + 1
    resumen = ", ".join(f"{n} {PLURAL[k] if n != 1 else KIND_LABEL[k].lower()}" for k, n in by_kind.items())
    console.print(f"[green]✔[/green] {len(cards)} tarjetas ({resumen}) → mazo [bold]{escape(mazo)}[/bold]")
    for p in written:
        console.print(f"  [dim]{escape(str(p))}[/dim]")


@app.command()
def quiz(
    path: list[Path] = PathArg,
    excluir: list[str] = ExcludeOpt,
    n: int = typer.Option(10, "--n", "-n", min=1, help="Número de preguntas."),
    db: Optional[Path] = DbOpt,
    todas: bool = typer.Option(
        False, "--todas", help="Si no hay suficientes vencidas, completa con tarjetas no vencidas."
    ),
    semilla: Optional[int] = typer.Option(None, "--semilla", help="Semilla para repetir el orden."),
    ejemplos: bool = typer.Option(False, "--ejemplos", help="Incluye ejemplos como preguntas."),
    nuevas: Optional[int] = typer.Option(
        None, "--nuevas", min=0, help="Máximo de tarjetas nunca estudiadas por día (por defecto, sin límite)."
    ),
):
    """Modo examen: preguntas aleatorias de tus apuntes con repetición espaciada (SM-2)."""
    notes = _load(path, excluir)
    kinds = DEFAULT_KINDS + (("example",) if ejemplos else ())
    cards = notes_to_cards(notes, kinds)
    with QuizStore(db or default_db_path()) as store:
        new, _ = store.sync(cards)
        if new:
            console.print(f"[dim]{new} tarjetas nuevas añadidas a la base de datos.[/dim]")
        session = QuizSession(store, console=console, rng=random.Random(semilla))
        chosen = session.pick(n, ids={c.id for c in cards}, cram=todas, max_new=nuevas)
        if not chosen:
            console.print(
                "[green]No tienes tarjetas pendientes hoy.[/green] Usa [bold]--todas[/bold] para repasar igualmente."
            )
            raise typer.Exit()
        try:
            result = session.run(chosen)
        except (KeyboardInterrupt, EOFError):
            console.print("\n[yellow]Sesión interrumpida; lo respondido ya está guardado.[/yellow]")
            raise typer.Exit() from None
    if result.answered:
        pct = 100 * result.correct / result.answered
        console.rule("[bold]Resultado[/bold]")
        console.print(f"Aciertos: [bold]{result.correct}/{result.answered}[/bold] ({pct:.0f} %)")


@app.command()
def stats(db: Optional[Path] = DbOpt):
    """Estadísticas de estudio: aciertos, tarjetas pendientes, próximos 7 días y puntos débiles."""
    path = db or default_db_path()
    if not Path(path).exists():
        console.print("[yellow]Aún no hay datos. Ejecuta primero[/yellow] [bold]studyforge quiz[/bold].")
        raise typer.Exit(1)
    with QuizStore(path) as store:
        s = store.stats()

    resumen = Table.grid(padding=(0, 3))
    resumen.add_column(style="bold")
    resumen.add_column(justify="right")
    resumen.add_row("Tarjetas", str(s["cards"]))
    resumen.add_row("Sin estudiar", str(s["new"]))
    resumen.add_row("Pendientes hoy", f"[yellow]{s['due_today']}[/yellow]")
    resumen.add_row("Maduras (≥21 d)", str(s["mature"]))
    resumen.add_row("Repasos", str(s["reviews"]))
    acc = "—" if s["accuracy"] is None else f"{100 * s['accuracy']:.0f} %"
    resumen.add_row("Acierto", f"[green]{acc}[/green]")
    if s["avg_easiness"]:
        resumen.add_row("Facilidad media (EF)", f"{s['avg_easiness']:.2f}")
    console.print(resumen)

    if s["by_kind"]:
        console.print(
            "\n[bold]Por tipo:[/bold] " + ", ".join(f"{KIND_LABEL.get(k, k)} {v}" for k, v in s["by_kind"].items())
        )

    prox = Table(title="Próximos 7 días", header_style="bold")
    prox.add_column("Día")
    prox.add_column("Tarjetas", justify="right")
    prox.add_column("")
    top = max(s["upcoming"].values(), default=0) or 1
    for d, count in s["upcoming"].items():
        prox.add_row(_fecha(date.fromisoformat(d)), str(count), "█" * round(20 * count / top))
    console.print(prox)

    if s["hardest"]:
        dif = Table(title="Más falladas", header_style="bold")
        dif.add_column("Pregunta")
        dif.add_column("Fallos", justify="right", style="red")
        dif.add_column("EF", justify="right")
        from .quiz_engine import html_to_terminal

        for h in s["hardest"]:
            dif.add_row(html_to_terminal(h["front"]), str(h["fails"]), f"{h['easiness']:.2f}")
        console.print(dif)


if __name__ == "__main__":
    app()
