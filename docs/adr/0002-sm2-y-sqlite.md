# ADR 0002: SM-2 y SQLite para el quiz

- Estado: propuesto
- Fecha: 9/12/2026

## Contexto

El modo examen tiene que decidir qué tarjetas preguntar cada día y recordar el progreso entre sesiones, sin servidor y sin depender de que Anki esté abierto.

## Opciones

- Algoritmo: SM-2, FSRS o un sistema Leitner por cajas.
- Persistencia: JSON en disco, SQLite o reutilizar la colección de Anki.

## Decisión

Uso SM-2 y SQLite.

SM-2 se describe en pocas líneas, no necesita parámetros entrenados y su comportamiento se puede verificar a mano (intervalos 1, 6, `round(I·EF)`). FSRS programa mejor, pero necesita un historial de repasos para ajustar sus pesos y su implementación es bastante más opaca; lo dejo como mejora en la hoja de ruta, con el historial ya guardado en la tabla `reviews`.

SQLite viene con Python, admite consultas de estadísticas en SQL (aciertos, próximos 7 días, tarjetas más falladas) y escribe de forma transaccional. Un JSON obligaría a reescribir el archivo entero en cada respuesta. La colección de Anki tiene un esquema interno que cambia entre versiones.

## Consecuencias

- `sm2()` es una función pura sobre un `SM2State` inmutable; sus invariantes (EF ≥ 1,3, intervalo ≥ 1) se prueban con secuencias aleatorias.
- El progreso del quiz y el de Anki son independientes.
- Migrar a FSRS no exige cambiar el esquema de `reviews`.
