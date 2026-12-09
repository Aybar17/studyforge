"""Simulación de carga de repaso con SM-2.

Modelo: 200 tarjetas nuevas el día 0 y un estudiante que responde con calidad
aleatoria según tres perfiles (probabilidades fijas por calidad). Se cuentan los
repasos diarios durante 120 días con el `QuizStore` real en SQLite en memoria.
Es una simulación: los perfiles son supuestos, no datos de uso.

    python scripts/simular_sm2.py
"""

from __future__ import annotations

import csv
import random
import sys
from datetime import date, timedelta
from pathlib import Path

from studyforge.anki_exporter import Card
from studyforge.quiz_engine import QuizStore

ASSETS = Path(__file__).resolve().parent.parent / "assets"
DIAS = 120
TARJETAS = 200
INICIO = date(2026, 1, 1)

# Probabilidad de cada calidad 0..5
PERFILES = {
    "Constante (90 % acierto)": [0.02, 0.03, 0.05, 0.15, 0.40, 0.35],
    "Irregular (75 % acierto)": [0.05, 0.08, 0.12, 0.25, 0.30, 0.20],
    "Con dificultades (55 % acierto)": [0.10, 0.15, 0.20, 0.25, 0.20, 0.10],
}


def simular(pesos: list[float], seed: int = 17) -> list[int]:
    rng = random.Random(seed)
    cards = [Card(front=f"P{i}", back=f"R{i}", kind="question", source="sim.md") for i in range(TARJETAS)]
    carga = []
    with QuizStore() as store:
        store.sync(cards, today=INICIO)
        for d in range(DIAS):
            hoy = INICIO + timedelta(days=d)
            pendientes = store.due(hoy)
            for c in pendientes:
                store.record(c.id, rng.choices(range(6), weights=pesos)[0], today=hoy)
            carga.append(len(pendientes))
    return carga


def graficar(series: dict[str, list[int]], destino: Path) -> None:
    import matplotlib.pyplot as plt

    from _estilo import SERIES, TEXT_2, aplicar

    aplicar()
    fig, ax = plt.subplots(figsize=(7.5, 4))
    for (nombre, carga), color in zip(series.items(), SERIES, strict=False):
        ax.plot(range(1, DIAS), carga[1:], color=color, label=nombre, linewidth=1.6)
        ax.annotate(
            nombre.split(" (")[0],
            (DIAS - 1, carga[-1]),
            xytext=(4, 0),
            textcoords="offset points",
            va="center",
            color=TEXT_2,
            fontsize=8,
        )
    ax.set_xlim(1, DIAS + 22)
    ax.set_xlabel("Día")
    ax.set_ylabel("Repasos ese día")
    ax.set_title(f"Simulación: carga diaria de repaso con SM-2 ({TARJETAS} tarjetas)")
    ax.legend(loc="upper right", fontsize=8)
    fig.text(
        0.01,
        -0.04,
        "Datos simulados con perfiles de respuesta supuestos (scripts/simular_sm2.py).",
        color=TEXT_2,
        fontsize=8,
    )
    fig.savefig(destino)
    plt.close(fig)


def main() -> int:
    ASSETS.mkdir(exist_ok=True)
    series = {nombre: simular(p) for nombre, p in PERFILES.items()}
    with (ASSETS / "simulacion_sm2.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["dia", *series])
        for d in range(DIAS):
            w.writerow([d, *(s[d] for s in series.values())])
    for nombre, carga in series.items():
        print(f"{nombre:<34} total {sum(carga):>6}  media últimos 30 días {sum(carga[-30:]) / 30:6.1f}")
    graficar(series, ASSETS / "simulacion_sm2.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
