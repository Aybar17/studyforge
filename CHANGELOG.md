# Changelog

Formato basado en [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/) y versionado semántico.

## [Sin publicar]

## [0.2.0] - 2026-12-09

### Añadido
- Workflow de CI con ruff y pytest en Ubuntu y Windows (Python 3.10 y 3.12).
- `scripts/benchmark_parser.py`: escalabilidad de `parse_text` con resultados en `assets/`.
- `scripts/simular_sm2.py`: simulación de carga diaria de repaso con el `QuizStore` real.
- Tests de casos límite: invariantes de SM-2 con secuencias aleatorias, CLI sin archivos, sin bloques, sin base de datos, salida con `q` y `--version`.
- ADR 0001-0003, ROADMAP y licencia MIT.
- Configuración de ruff y cobertura en `pyproject.toml`; marcador `py.typed`.

### Cambiado
- Estructura `src/studyforge/` en lugar del paquete en la raíz.
- Tests divididos por módulo (`test_parser`, `test_sm2`, `test_export`, `test_quiz`, `test_cli`).
- Código formateado con ruff; `zip(..., strict=True)` y `raise ... from None` en la CLI.

## [0.1.0] - 2026-12-09

Versión previa al repositorio Git; su código forma parte del primer historial publicado.

### Añadido
- Parser de callouts, encabezados, negritas y preguntas, con LaTeX y código protegidos.
- Exportación a `.apkg` (genanki) y `.csv` con cabecera de Anki.
- Quiz en terminal con SM-2 y persistencia en SQLite.
- Comandos `parse`, `flashcards`, `quiz` y `stats`.

[Sin publicar]: https://github.com/Aybar17/studyforge/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/Aybar17/studyforge/releases/tag/v0.2.0
