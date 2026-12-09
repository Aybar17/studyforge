"""Escalabilidad del parser: tiempo de parse_text frente al tamaño de la nota.

Genera notas sintéticas con N bloques (mezcla de callouts, encabezados, negritas,
preguntas, LaTeX y código), mide la mediana de varias repeticiones y guarda
`assets/benchmark_parser.csv` y `assets/parser_scaling.png`.

    python scripts/benchmark_parser.py [--repeticiones 7]
"""

from __future__ import annotations

import argparse
import csv
import platform
import statistics
import sys
import time
from pathlib import Path

from studyforge.parser import parse_text

ASSETS = Path(__file__).resolve().parent.parent / "assets"
TAMANOS = [10, 25, 50, 100, 250, 500, 1000, 2000, 4000]

PLANTILLAS = [
    "> [!definicion] Concepto {i}\n> Sea $x_{i} \\in \\mathbb{{R}}$ tal que $$\\sum_{{k=1}}^{{n}} a_k = {i}$$\n",
    "**Teorema {i} (Resultado {i}).** Si $f$ es continua en $[a, b]$ se cumple la propiedad {i}.\n",
    "**Definición (Objeto {i}).** Un objeto es válido si $g({i}) > 0$.\n",
    "P: ¿Qué ocurre en el caso {i}?\nR: Se aplica el criterio con $\\varepsilon = 1/{i}$.\n",
    "```python\ndef f_{i}(x):\n    return x ** {i}  # $no es LaTeX$\n```\n",
    "Pregunta rápida {i} :: respuesta {i}\n",
]


def nota_sintetica(n_bloques: int) -> str:
    partes = ["---\ntitle: Benchmark\ntags: [bench]\n---\n\n# Benchmark\n"]
    for i in range(n_bloques):
        if i % 20 == 0:
            partes.append(f"## Sección {i // 20}\n")
        partes.append(PLANTILLAS[i % len(PLANTILLAS)].format(i=i))
    return "\n".join(partes)


def medir(texto: str, repeticiones: int) -> float:
    tiempos = []
    for _ in range(repeticiones):
        t0 = time.perf_counter()
        parse_text(texto)
        tiempos.append(time.perf_counter() - t0)
    return statistics.median(tiempos)


def graficar(filas: list[dict], destino: Path) -> None:
    import matplotlib.pyplot as plt

    from _estilo import SERIES, TEXT_2, aplicar

    aplicar()
    x = [f["bloques"] for f in filas]
    y = [f["mediana_ms"] for f in filas]
    fig, ax = plt.subplots(figsize=(7, 3.8))
    ax.plot(x, y, color=SERIES[0], marker="o", markersize=5)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Bloques por nota (escala log)")
    ax.set_ylabel("Mediana de parse_text (ms, log)")
    ax.set_title("Tiempo de análisis frente al tamaño de la nota")
    ultimo = filas[-1]
    ax.text(
        0.98,
        0.06,
        f"{ultimo['bloques']} bloques ({ultimo['kib']:.0f} KiB): {ultimo['mediana_ms']:.0f} ms\n"
        f"≈ {ultimo['bloques_por_s']:,} bloques/s, crecimiento lineal",
        transform=ax.transAxes,
        ha="right",
        va="bottom",
        color=TEXT_2,
        fontsize=9,
    )
    fig.text(0.01, -0.04, f"Python {platform.python_version()} · {platform.system()}", color=TEXT_2, fontsize=8)
    fig.savefig(destino)
    plt.close(fig)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--repeticiones", type=int, default=7)
    ap.add_argument("--sin-grafica", action="store_true")
    args = ap.parse_args(argv)

    ASSETS.mkdir(exist_ok=True)
    filas = []
    for n in TAMANOS:
        texto = nota_sintetica(n)
        detectados = len(parse_text(texto).blocks)
        seg = medir(texto, args.repeticiones)
        filas.append(
            {
                "bloques": n,
                "detectados": detectados,
                "kib": round(len(texto.encode("utf-8")) / 1024, 1),
                "mediana_ms": round(seg * 1000, 3),
                "bloques_por_s": round(n / seg),
            }
        )
        print(f"{n:>5} bloques  {filas[-1]['kib']:>7} KiB  {filas[-1]['mediana_ms']:>9.2f} ms")

    with (ASSETS / "benchmark_parser.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    if not args.sin_grafica:
        graficar(filas, ASSETS / "parser_scaling.png")
    return 0


if __name__ == "__main__":
    sys.exit(main())
