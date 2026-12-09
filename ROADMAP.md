# Hoja de ruta

## v0.1.0: funcionalidad base (publicada)

Parser de Markdown/Obsidian, exportación `.apkg`/`.csv` con MathJax, quiz SM-2 en SQLite y estadísticas.

## v0.2.0: proyecto reproducible (publicada)

Estructura `src/`, tests por módulo, ruff, CI en Ubuntu y Windows, benchmark del parser, simulación de SM-2, ADR y licencia MIT.

## v0.3.0: calidad de la extracción

- [ ] Informe de bloques ambiguos (`parse --avisos`): etiquetas desconocidas en callouts, preguntas sin respuesta.
- [ ] Soporte de callouts anidados y de listas como contenido de bloque.
- [ ] Tests con propiedades (hypothesis) para `tokenize`/`restore`: `restore(tokenize(t)) == t`.

## v0.4.0: planificación

- [ ] FSRS como algoritmo alternativo (`quiz --algoritmo fsrs`) usando el historial de `reviews`.
- [ ] Exportación de estadísticas a CSV y gráfica de retención por tipo de bloque.
- [ ] Límite diario de tarjetas nuevas.

## v1.0.0: estable

- [ ] API pública documentada (`parse_text`, `notes_to_cards`, `QuizStore`) con política de versiones semántica.
- [ ] Publicación en PyPI con el workflow de CI.
- [ ] Documentación de usuario con ejemplos de bóveda completos.
