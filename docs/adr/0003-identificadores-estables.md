# ADR 0003: identificadores estables de tarjeta

- Estado: propuesto
- Fecha: 9/12/2026

## Contexto

Los apuntes se corrigen continuamente. Si cada exportación generase tarjetas nuevas, Anki acumularía duplicados y el quiz perdería el progreso.

## Decisión

El id de una tarjeta es `sha1(nombre_archivo | tipo | anverso)[:16]` y se usa tanto como `guid` de genanki como clave primaria en SQLite.

- Se excluye el reverso: corregir una respuesta actualiza la tarjeta y conserva su historial.
- Se excluye la posición en el archivo: reordenar apuntes no cambia nada.
- Se usa el nombre del archivo y no la ruta completa: mover la bóveda de carpeta no invalida los ids.
- El `MODEL_ID` y el id de mazo también son fijos (derivado del nombre del mazo), para que Anki no cree tipos de nota nuevos en cada importación.

## Consecuencias

- Cambiar el texto de la pregunta crea una tarjeta nueva y deja la anterior huérfana en Anki; es el comportamiento esperado, porque la pregunta ya no es la misma.
- Dos archivos con el mismo nombre en carpetas distintas y una pregunta idéntica comparten id; `notes_to_cards` los deduplica.
- 16 caracteres hexadecimales (64 bits) hacen despreciable la probabilidad de colisión para el tamaño de una bóveda personal.
