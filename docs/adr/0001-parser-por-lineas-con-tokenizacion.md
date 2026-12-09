# ADR 0001: parser por líneas con tokenización previa

- Estado: propuesto
- Fecha: 9/12/2026

## Contexto

Mis apuntes mezclan cuatro formas de marcar contenido (callouts de Obsidian, encabezados, negritas y pares pregunta/respuesta), LaTeX en línea y en bloque, y fragmentos de código que a menudo contienen `$`, `#` o `**`. Necesito extraer bloques sin falsos positivos y sin exigir una sintaxis nueva.

## Opciones

1. Un parser CommonMark completo (markdown-it-py, mistune) y recorrer el AST.
2. Expresiones regulares sobre el documento completo.
3. Tokenizar código y fórmulas con marcadores y después recorrer el texto por líneas con una pila de encabezados.

## Decisión

Elijo la opción 3. Los parsers CommonMark no conocen los callouts de Obsidian ni las convenciones `P:`/`R:` y `::`, y tratan `$…$` como texto, así que habría que reescribir esa parte igualmente. Las expresiones regulares sobre todo el documento no pueden saber en qué sección está un bloque.

La tokenización garantiza que nada dentro de código o de una fórmula se interpreta; la pasada por líneas mantiene la sección padre de cada bloque, que uso para dar contexto al anverso de la tarjeta.

## Consecuencias

- El parser solo depende de la biblioteca estándar y se prueba de forma aislada.
- Coste lineal en el tamaño de la nota (≈ 16 µs por bloque, ver `assets/benchmark_parser.csv`).
- Cada forma nueva de bloque exige una regla explícita y su test; no hay soporte general para HTML incrustado ni tablas como bloques.
