# TutorIA 0.4 interna · Fase 1 · Gestión de paralelos y actividades

Plan del 11 de diciembre de 2026. El desarrollo continúa directamente en `main`, con `245dad5` como referencia inicial. Estado inicial de la fase: planificación. Las casillas se marcan únicamente al registrar evidencia.

El objetivo es que un docente pueda administrar sus paralelos, asignar actividades y consultar los resultados originales aunque cambie la matrícula. El desarrollo usará cuentas sintéticas locales. La numeración 0.4 organiza mejoras internas. La aceptación de la [0.3](Version-0.3.md), el [piloto](../docs/piloto-v03/README.md) y la evaluación final siguen el alcance de la [rúbrica](Rubrica-versiones.md).

## 1. Preparar un entorno recuperable

- [ ] Registrar el estado de las migraciones y ejecutar las pruebas de referencia del frontend, backend y recorridos de cuentas. Anotar resultados, omisiones y fallos previos.
- [ ] Antes de modificar datos, respaldar PostgreSQL y los documentos en almacenamiento privado. Restaurar en un entorno aislado con base, volúmenes y puertos propios. Verificar recuentos de usuarios, actividades, intentos y entregas, y abrir una muestra de documentos.
- [ ] Registrar las listas actuales de G3 y G24, las asignaciones individuales y los totales por lote. Usar estos datos para comprobar compatibilidad y conservar la instalación de demostración.

## 2. Administrar paralelos por docente y asignatura

- [ ] Incorporar paralelos con identificador estable, docente propietario, asignatura, código y fecha opcional de archivo. Evitar códigos activos duplicados para el mismo docente y asignatura. Permitir el mismo código en otros cursos.
- [ ] Registrar altas y bajas de estudiantes sintéticos con fechas y evitar dos matrículas activas para la misma persona y paralelo. Validar la propiedad y el rol en cada operación del servidor.
- [ ] Sustituir la restricción fija a G3 y G24 de [RecipientSelection](../backend/app/modulos/actividades/schemas.py) y los selectores de asignación y planificación por consultas al mismo catálogo. Mantener la lectura de códigos anteriores. Revisar con el docente cualquier relación ambigua antes de asociar datos históricos.
- [ ] Añadir la vista «Mis paralelos» para crear, editar, archivar y consultar miembros. Mostrar el efecto y pedir confirmación al retirar estudiantes o archivar. Conservar el acceso histórico según los permisos vigentes.

**Aceptación.** Con dos docentes, crear paralelos del mismo código en distintas cuentas. Verificar que cada docente solo pueda consultar o cambiar los propios, incluso mediante llamadas directas a la API. Comprobar que G3 y G24 siguen disponibles al repetir la inicialización.

## 3. Buscar y asignar con destinatarios verificables

- [ ] Buscar por nombre o correo en el paralelo completo antes de paginar. Mantener cinco filas por página y el [paginador compartido](../frontend/src/app/compartido/actividades/paginador.ts) debajo de la lista. Reiniciar en la primera página al cambiar de filtro.
- [ ] Mostrar asignatura, paralelo y número total de destinatarios antes de confirmar. Si cambia la matrícula entre revisión y envío, solicitar otra revisión. Conservar el envío individual.
- [ ] Adaptar la [asignación por lote](../backend/app/modulos/actividades/router.py) para guardar los destinatarios confirmados en una transacción. Conservar `batch_id` y el nombre original del paralelo. Un reintento del mismo envío debe devolver el mismo lote.

**Aceptación.** Localizar por correo al último estudiante de un grupo de 34 desde la primera página. Confirmar una actividad individual y otra grupal. Probar doble clic, cambio simultáneo de matrícula y fallo parcial. Las altas o bajas posteriores solo afectan a asignaciones futuras. El seguimiento y cierre deben contar el lote original incluso con filtros.

## 4. Gestionar actividades y entregas

Reglas propuestas para validar con el tutor antes de aplicar al piloto.

| Acción | Comportamiento esperado |
|---|---|
| Editar | Permitir título e instrucciones mientras esté abierta y sin entregas. Si llega una entrega durante la edición, rechazar el cambio y actualizar el detalle. |
| Fijar plazo | Fecha opcional en hora de Ecuador continental, almacenada en UTC. Mostrarla a ambos roles. Validar el vencimiento en servidor al guardar y distinguirlo del cierre manual. Las actividades anteriores mantienen el plazo libre. |
| Ampliar plazo | Permitir ampliación sin alterar resultados. Reabrir una actividad vencida requiere actualizar o retirar el plazo. |
| Duplicar | Preparar un borrador nuevo sin copiar entregas, notas ni destinatarios. Revalidar el recurso y exigir confirmación de envío. |
| Archivar | Archivar actividades cerradas o canceladas. Ofrecer filtro de archivadas y restauración al estado anterior. Mantener las entregas consultables. |

- [ ] Implementar las reglas en el servicio, la API y las vistas de ambos roles. Mantener coherencia entre el detalle individual y el resumen del paralelo.
- [ ] Probar antes, durante y después del vencimiento, cierre con entregas pendientes, duplicación de un recurso retirado y restauración. Comprobar que el estudiante puede recuperar sus resultados al volver a entrar.

## 5. Verificar los cambios en `main`

- [ ] Ejecutar pruebas unitarias, integración PostgreSQL y compilación Angular. Probar migración sobre copia de la 0.3 y sobre una base vacía. Comparar los recuentos iniciales y verificar que se conservan identificadores, notas y permisos.
- [ ] Repetir el recorrido de un docente y dos estudiantes en escritorio y móvil. Uno entrega y el otro queda pendiente. Cerrar con un filtro activo, comprobar los totales reales y revisar el historial de cada cuenta tras cambiar de sesión.
- [ ] Registrar por bloque el commit, entorno, casos, resultado esperado y observado, incidencias y evidencia anonimizada. Resolver regresiones y revisar las reglas con el tutor antes del piloto.

**Si hay una regresión**, pausar el siguiente bloque y reproducirla en la copia. Volver al código base en el entorno aislado con una base compatible. Si hace falta recuperar datos, restaurar el respaldo en otro volumen y cotejarlo antes de decidir el cambio. Conservar el volumen original y cualquier entrega posterior al respaldo.

## Trabajo posterior

El panel académico, las recomendaciones adaptativas y la comparación de modelos se planificarán por separado. El dominio, el servidor, CAS, la matrícula institucional y el contrato ADAPTIA dependen de las autorizaciones correspondientes. El piloto académico requiere materiales e instrumentos aprobados.
