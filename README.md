# studyforge

Convierte apuntes en Markdown/Obsidian en tarjetas Anki con LaTeX y ofrece un modo examen en terminal con repetición espaciada SM-2.

[![CI](https://github.com/Aybar17/studyforge/actions/workflows/ci.yml/badge.svg)](https://github.com/Aybar17/studyforge/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.12-blue)
![Licencia](https://img.shields.io/badge/licencia-MIT-green)
![Estilo](https://img.shields.io/badge/estilo-ruff-black)

## Problema

Los apuntes de una carrera de matemáticas o datos ya contienen el material de repaso: definiciones, teoremas, errores habituales y preguntas. Pasarlos a mano a Anki es lento, rompe las fórmulas y duplica tarjetas cada vez que se corrige un apunte. studyforge lee la bóveda tal como está escrita, sin plantillas especiales, y genera:

- un mazo `.apkg` (y un `.csv` importable) con fórmulas en el formato MathJax de Anki;
- un quiz en terminal que programa cada tarjeta con SM-2 y guarda el progreso en SQLite;
- estadísticas de acierto, carga de los próximos 7 días y tarjetas más falladas.

## Enfoque técnico

### Análisis del Markdown

El texto se tokeniza antes de buscar bloques: los bloques de código, el código en línea y las fórmulas (`$…$`, `$$…$$`) se sustituyen por marcadores, de modo que un `**Teorema**` o un `$` dentro de código nunca se interpreta. Después, una pasada por líneas reconoce cuatro formas de bloque:

| Forma | Ejemplo |
|---|---|
| Callout de Obsidian | `> [!definicion] Espacio vectorial` |
| Encabezado | `### Teorema 2.1 (Bolzano)` |
| Negrita al inicio de párrafo | `**Definición (Límite).** Decimos que…` |
| Pregunta/respuesta | `P: ¿…?` + `R: …` o `pregunta :: respuesta` |

Las etiquetas se normalizan (con o sin tildes, español o inglés) a ocho tipos: definición, teorema, fórmula, error habitual, intuición, ejemplo, pregunta y demostración. Una demostración se adjunta al teorema inmediatamente anterior.

Detalles que evitan falsos positivos:

- `\$` y precios como `$5` no abren fórmula: el `$` de cierre no puede ir seguido de un dígito ni precedido de espacio.
- Los `$$` de varias líneas se siguen por línea, así que un `#` dentro de una fórmula no se toma como encabezado.
- Al recorrer carpetas se ignoran `.obsidian`, `.trash`, `*historial*` y `prompt*` (configurable con `-x`).

### Identidad estable de las tarjetas

`id = sha1(nombre_archivo | tipo | anverso)[:16]`. El id no depende del orden ni de la respuesta: corregir el reverso de una tarjeta actualiza la nota en Anki (mismo `guid`) y conserva su progreso en el quiz. Cambiar la pregunta crea una tarjeta nueva, que es lo esperado.

### SM-2

Cada respuesta tiene una calidad $q \in \{0,\dots,5\}$. El factor de facilidad se actualiza como

$$EF' = \max\bigl(1.3,\; EF + 0.1 - (5-q)\,(0.08 + 0.02\,(5-q))\bigr)$$

y el intervalo en días como

$$I(1) = 1,\qquad I(2) = 6,\qquad I(n) = \operatorname{round}\bigl(I(n-1)\cdot EF\bigr)\ \text{para } n>2.$$

Con $q < 3$ la tarjeta vuelve al día siguiente y las repeticiones se reinician. El estado es inmutable (`SM2State` congelado) y la función `sm2` es pura, lo que permite probar sus invariantes con secuencias aleatorias.

## Arquitectura

```
                 ┌───────────────────────────── src/studyforge ─────────────────────────────┐
 bóveda .md ───► │ parser.py          anki_exporter.py              quiz_engine.py          │
                 │ tokenize()  ──►    block_to_card()   ──► Card ──► QuizStore (SQLite)      │
                 │ parse_text()       md_to_anki_html()              sm2() · QuizSession     │
                 │ → Note/Block       export_apkg / export_csv       stats()                 │
                 └──────────────▲──────────────────────▲─────────────────────▲──────────────┘
                                └────────────── cli.py (Typer + Rich) ───────┘
                                  parse · flashcards · quiz · stats
```

| Módulo | Responsabilidad | Depende de |
|---|---|---|
| `parser.py` | Markdown → `Note` con `Block`, fórmulas y código | stdlib |
| `avisos.py` | Construcciones que el parser ignora, con línea | `parser` |
| `anki_exporter.py` | `Block` → `Card` (HTML + MathJax), `.apkg` y `.csv` | `parser`, `genanki` |
| `quiz_engine.py` | SM-2, persistencia SQLite, sesión interactiva | `anki_exporter.Card`, `rich` |
| `cli.py` | Comandos y presentación | todos |

El parser no importa nada del resto: se puede reutilizar para otro destino (por ejemplo, exportar a JSON) sin arrastrar Anki ni la terminal. La sesión de quiz recibe `input_fn`, `console`, `rng` y `today` por inyección, así que se prueba sin teclado ni reloj.

## Resultados

### Rendimiento del parser

`scripts/benchmark_parser.py` genera notas sintéticas de 10 a 4000 bloques (callouts, negritas, preguntas, LaTeX y código) y mide la mediana de 7 ejecuciones de `parse_text`.

![Tiempo de análisis frente al tamaño de la nota](assets/parser_scaling.png)

El coste crece de forma lineal: unos 16 µs por bloque, ≈ 60 000 bloques/s en un portátil con Windows y Python 3.12. Una bóveda de un cuatrimestre (unos cientos de bloques) se analiza en milisegundos. Datos: [`assets/benchmark_parser.csv`](assets/benchmark_parser.csv).

### Carga de repaso con SM-2 (simulación)

`scripts/simular_sm2.py` usa el `QuizStore` real para simular 120 días con 200 tarjetas y tres perfiles de respuesta supuestos.

![Simulación de carga diaria de repaso](assets/simulacion_sm2.png)

Con un 90 % de acierto la carga cae a unos 4 repasos diarios tras el primer mes; con un 55 % se estabiliza cerca de 58. Los picos de los días 7 y 22 aparecen porque todas las tarjetas se introducen el mismo día y siguen la misma secuencia de intervalos (1, 6, ~15 días). Datos: [`assets/simulacion_sm2.csv`](assets/simulacion_sm2.csv).

## Instalación y uso

```bash
git clone https://github.com/Aybar17/studyforge && cd studyforge
python -m pip install -e ".[dev]"
studyforge flashcards ejemplos -m "Grado::Cálculo I" -o salida
```

Otros comandos:

```bash
studyforge parse ruta/a/boveda --detalle     # resumen por archivo y bloques detectados
studyforge parse ruta/a/boveda --avisos      # lo que el parser ignora, con archivo y línea
studyforge quiz ruta/a/boveda -n 15          # modo examen (q para salir)
studyforge stats                             # aciertos, pendientes, próximos 7 días
```

Opciones útiles: `flashcards --formato apkg|csv|ambos --ejemplos --demostraciones`; `quiz --todas --nuevas N --semilla N --db ruta.db` (`--nuevas` limita las tarjetas nunca estudiadas por día). La base de datos por defecto es `~/.studyforge/studyforge.db`.

`--avisos` señala callouts con tipo desconocido, preguntas `P:` sin `R:`, bloques etiquetados vacíos y vallas de código o `$$` sin cerrar; con `--estricto` termina con código 1 si encuentra alguno, útil para revisar una bóveda en CI.

## Desarrollo

```bash
pytest --cov                      # 90 tests, cobertura ≈ 95 %
ruff check . && ruff format --check .
pip install -e ".[bench]"
python scripts/benchmark_parser.py
python scripts/simular_sm2.py
```

La integración continua ejecuta ruff y pytest en Ubuntu y Windows con Python 3.10 y 3.12.

```
src/studyforge/     paquete
tests/              tests por módulo (parser, sm2, export, quiz, cli)
scripts/            benchmark y simulación reproducibles → assets/
ejemplos/           apunte de muestra
docs/adr/           decisiones de diseño
```

## Decisiones de diseño y hoja de ruta

- [ADR 0001: parser por líneas con tokenización previa](docs/adr/0001-parser-por-lineas-con-tokenizacion.md)
- [ADR 0002: SM-2 y SQLite para el quiz](docs/adr/0002-sm2-y-sqlite.md)
- [ADR 0003: identificadores estables de tarjeta](docs/adr/0003-identificadores-estables.md)
- [ROADMAP.md](ROADMAP.md) y [CHANGELOG.md](CHANGELOG.md)

## Licencia

MIT © José Luis Aybar
