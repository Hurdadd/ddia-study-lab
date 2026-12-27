# Capítulo 1: Introducción y mapa del capítulo

> Borrador inicial en español para el Issue #13. Conserva los enlaces y términos técnicos clave.

## Idea central
Diseñar sistemas intensivos en datos consiste en equilibrar confiabilidad, escalabilidad y mantenibilidad mientras cambian los datos y el tráfico.

## Ejemplo del pedido en tres almacenes
Cuando un usuario envía un pedido, el sistema puede escribir o reflejar ese evento en tres almacenes distintos (por ejemplo, una base transaccional, un índice de búsqueda y un almacén analítico o caché). Mantenerlos alineados exige aceptar retrasos o reintentos en lugar de asumir que todo ocurre en un solo paso perfecto.

## Glosario breve
- **Trade-off:** concesión o equilibrio entre dos objetivos que compiten (por ejemplo, latencia vs. consistencia).
- **Source of truth:** fuente de verdad; el registro canónico o principal cuando hay copias.
- **Derived data:** datos derivados; copias o vistas calculadas a partir de otra fuente.
