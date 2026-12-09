# Plan de implementación del piloto local v0.3

Actualizado el 2 de diciembre de 2026. El objetivo es que un docente prepare y asigne un recurso, y que el estudiante correcto pueda abrirlo y responder desde su cuenta de prueba.

| Fase | Implementación | Evidencia para cerrar |
|---|---|---|
| 1. Aislamiento en la API | Ejecutar los recorridos existentes de asignación, privacidad, solicitudes y retirada de permisos con identidades sintéticas en PostgreSQL temporal. | Completada el 2 de diciembre. Diez pruebas aprobadas con las migraciones del proyecto y pgvector. Las pruebas sustituyen la identidad autenticada e inspeccionan los permisos de la API. |
| 2. Sesiones y regresiones | Recorrer el ingreso y cierre de sesión de un docente y dos estudiantes en navegador. Probar cambio de cuenta en el mismo navegador, dos sesiones independientes y enlaces guardados. Conciliar las seis pruebas frontend y dos backend pendientes de la revisión inicial con el comportamiento acordado. | Completada el 2 de diciembre. Dos recorridos en Chromium (1280 y 390 px) verifican cambio de cuenta, retroceso, recarga, actividad privada, historial y sesión docente independiente. Frontend 185/185. Backend unitario 603 aprobadas y una omitida. |
| 3. Destinatario y entrega | Conservar la selección al pasar de simulación a preparación y asignación. Identificar al estudiante con una clave estable y mostrar su nombre, paralelo, materia y recurso antes de enviar. Para una selección grupal, resolver y mostrar los destinatarios efectivos antes de confirmar. | Completada el 2 de diciembre. Cancelar deja cero entregas. Confirmar dos veces produce una entrega por destinatario. Una selección caducada requiere elegir de nuevo. El profesor puede consultar las entregas y el alumno abrir la suya. |
| 4. Evaluación académica | Acordar con el docente casos y fuentes para dos asignaturas. Evaluar los seis tipos de recurso y comparar tres modelos con los mismos casos en las tres condiciones de fuentes. | En curso. [Protocolo y fuentes](../docs/piloto-v03/README.md), 12 solicitudes y 108 ejecuciones planificadas. Registrar modelo, fuentes, calidad docente, tiempo, tokens y costo disponible. Comprobar citas y revisar que las pistas conserven el reto. Documentar incidencias del piloto y la decisión de aceptación. |

## Secuencia de trabajo

Mantener los cambios de cada fase en una revisión independiente. Ejecutar las pruebas sobre una base temporal, conservar los resultados y repetir los recorridos de las fases anteriores al cambiar navegación, destinatarios o permisos. La fase 4 tiene protocolo, casos y matriz preparados. Siguen pendientes las ejecuciones con modelos y la revisión docente. Registrar cualquier diferencia entre un fallo del producto y una expectativa de prueba que haya quedado desactualizada antes de modificarla.

Las pruebas de la fase 1 corresponden a `test_assignment_lifecycle_permissions_and_private_attempts` en `backend/tests/integracion/test_assignments.py` y al módulo `backend/tests/integracion/test_student_content.py`.

## Hito institucional posterior

Retomar el despliegue, los correos universitarios, la matrícula y el acceso institucional cuando existan aprobación y datos autorizados. El piloto local utiliza cuentas sintéticas individuales. Reservar el perfil compartido para demostraciones.


## Reproducir las fases 2 y 3

Desde la raíz del repositorio, con Docker, las dependencias del backend y frontend y Chromium de Playwright instalados:

```powershell
.venv/Scripts/python.exe infraestructura/scripts/validar-cuentas-piloto.py
```

El script crea PostgreSQL temporal en un puerto local libre, aplica las migraciones y sirve la compilación Angular con la API. Genera tres cuentas sintéticas y elimina los datos de prueba al terminar. Playwright realiza el ingreso, el cierre y la navegación por la interfaz. El docente cancela y confirma desde el formulario, revisa el seguimiento y el estudiante abre su actividad. El intento de práctica se registra mediante la API autenticada. Un tercer recorrido verifica la lista de un paralelo y el rechazo de una confirmación desactualizada. El ensayo utiliza bancos de práctica locales. El recorrido con generación real queda para el piloto académico.
