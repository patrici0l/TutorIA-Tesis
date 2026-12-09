# TutorIA: punto de reentrada para ADAPTIA

Este documento pertenece al proyecto de Patricio y se conserva dentro de su
repositorio. Registra qué aporta TutorIA, su contrato, evidencia y pendientes.
Corte documental: **27/11/2026**.

## Estado del componente

La integración sobre `main` de TutorIA (`ec330f0`) ofrece dos operaciones autenticadas. El motor envía los ocho campos con `POST /api/v1/tutoria/generate-content`. Tras un timeout puede recuperar la traza y el borrador con `GET /api/v1/tutoria/generations/{generation_id}` usando la misma sesión. El GET solo lee y funciona con la generación desactivada. El docente revisa el borrador antes de publicarlo.

La guía incluye el [diagrama y los ejemplos de consumo](docs/api/adaptia.md) y el [OpenAPI importable](docs/api/openapi-adaptia.json). El Swagger dedicado se encuentra en `/api/v1/tutoria/docs`. La migración [0020](backend/alembic/versions/0020_merge_adaptia_student.py) reúne los dos historiales publicados.

La conexión desde Moodle se comprobó con LLM apagado: una solicitud válida devolvió
503 y una dificultad inválida, 422. La salida exitosa del manual es un fixture
controlado de interfaz. Falta la primera generación externa con clave y cuota
verificadas; modelo preparado: gemini-3.1-flash-lite.

## Comprobaciones del 27/11/2026

El cliente HTTP que utiliza P4 aceptó el borrador de TutorIA en un entorno temporal con proveedor controlado. Con la generación desactivada, la consulta por la misma sesión devolvió el borrador idéntico y una sesión distinta recibió 404. Hubo una sola llamada al proveedor. Se verificaron ambas migraciones a `0020` con datos ficticios previos y pasaron 42 pruebas de integración de TutorIA, cuota y acceso del estudiante en PostgreSQL embebido con pgvector.

Pasaron las 49 pruebas unitarias del contrato. La suite unitaria completa tuvo 623 aprobadas, una omitida y 16 fallos de documentos e indexación en el entorno macOS de prueba. Los mismos 16 casos fallaron al ejecutar la suite sobre una copia limpia de `main` en ese entorno.

Hernán puede incorporar el GET para conciliar intentos de resultado incierto. La prueba del cliente no abarcó una publicación en Moodle. Para una generación real permanecen pendientes la política y la plantilla académicas, así como la configuración de clave y cuota del proveedor.

## Fuentes dentro de este repositorio

- [Contrato, campos, configuración, errores e idempotencia](docs/api/adaptia.md).
- [Configuración inicial y arranque](README.md).
- [Manual visual: índice y límites](docs/api/manual-moodle-tutoria.md).
- [Módulo de integración](backend/app/modulos/integracion_adaptia).
- [Migración aditiva 0018](backend/alembic/versions/0018_adaptia_integration.py).
- [Pruebas unitarias del contrato](backend/tests/unitarios/test_adaptia_integration.py).
- [Pruebas de persistencia](backend/tests/integracion/test_adaptia_database.py).

La clave del proveedor permanece en configuración privada del backend; es distinta
del token interno de ADAPTIA. Consumo desconocido se conserva como null. Las pruebas
controladas y el 503 no acreditan una respuesta pedagógica de Gemini.

## Avance del 19/11/2026: total de tokens desconocido

Se corrigió el servicio ADAPTIA para conservar null cuando el adaptador no informa
total_tokens. Antes sumaba entrada y salida y podía omitir otras categorías. Las
mediciones parciales se conservan en la traza y un cero explícito sigue siendo cero.

Validación dirigida: 90 casos unitarios de ADAPTIA/proveedor y 11 de integración con
PostgreSQL aislado aprobados, incluidos persistencia y replay con total desconocido.
La regresión reprodujo dos fallos antes de la corrección. Ruff aprobado. Estos
resultados usan proveedor controlado y no acreditan una llamada real a Gemini.

Backend reconstruido y actualizado localmente. Se verificó su hash de código y
estado saludable; el smoke por el proxy confirmó API, PostgreSQL/pgvector y Swagger,
y el smoke desde PHP de Moodle conservó 503/422 con correlación. LLM sigue apagado
y la clave Gemini vacía. No se modificaron bases ni se ejecutaron migraciones nuevas.

## Próximo paso

Configurar la clave y confirmar acceso/cuota; después verificar una solicitud
ficticia y guardar su respuesta, correlación y consumo conocido. Publicación real
en cursos y ampliación del contrato a RAG quedan para otra iteración.

## Actualizar ambos niveles

Registrar aquí los avances propios de TutorIA, conservando el contrato detallado
en docs/api/adaptia.md. En el workspace completo, actualizar además
**ADAPTIA/integracion/ESTADO-ACTUAL.md** y **BITACORA.md** con el efecto sobre Moodle
y los demás proyectos. Esa carpeta general no es necesaria para leer este documento
en una copia independiente del repositorio.
