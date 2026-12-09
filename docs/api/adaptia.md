# Consumir TutorIA desde el motor de Hernán

TutorIA recibe una decisión pedagógica ya tomada por el motor y devuelve un borrador en español con explicación, ejemplo y ejercicio. El flujo P4 parte de una plantilla aprobada y un envío explícito. El motor fija la dificultad y selecciona los datos pedagógicos. La revisión y publicación del borrador corresponden a Moodle.

| Operación del backend | Cuándo usarla |
| --- | --- |
| `POST /api/v1/tutoria/generate-content` | Una vez por envío confirmado. Devuelve el borrador o un error correlacionado. |
| `GET /api/v1/tutoria/generations/{generation_id}` | Recuperar la traza y el resultado guardado, incluso si se perdió la respuesta del POST. |

El cuerpo de ocho campos procede del kickoff de Patricio y del cliente de P4. La sesión de aprendizaje de Hernán vincula la decisión con el intento en Moodle. El modo directo entrega texto y conserva la dificultad de 1 a 10. Los eventos de cámara, imágenes FER, diagnósticos, identificadores personales, claves y el registro completo de la sesión quedan fuera del cuerpo.

```mermaid
sequenceDiagram
    participant M as Motor / pasarela de Hernán
    participant T as API de Patricio (TutorIA)
    participant B as PostgreSQL
    participant P as Proveedor de IA
    M->>M: Confirmar el envío y conservar ambos identificadores
    M->>T: POST generate-content con los ocho campos
    T->>B: Reservar una generación y comprobar la cuota
    T->>P: Solicitar contenido
    P-->>T: Devolver contenido o fallo
    T->>B: Guardar estado, uso conocido y resultado
    alt El motor recibe la respuesta
        T-->>M: Borrador o error con correlación
    else Se perdió la respuesta
        M->>T: GET generations/{generation_id} con la misma sesión
        T->>B: Leer el registro
        B-->>T: Estado y resultado disponible
        T-->>M: Traza o 404 si no hay coincidencia
    end
    opt Hay un borrador validado
        M->>M: Enviar a revisión docente
    end
```

El [manual visual de Moodle](manual-moodle-tutoria.md) ilustra el formulario y la conexión anterior. Las rutas vigentes para esta versión figuran abajo.

## Configuración del servicio

En el archivo privado `licencias/secure_data.env` para Docker, o `licencias/backend.env` para ejecución directa:

```dotenv
ADAPTIA_ENABLED=true
ADAPTIA_SERVICE_TOKEN=<secreto-aleatorio-de-32-a-512-caracteres-ASCII-sin-espacios>
```

El token identifica al backend de ADAPTIA. Es independiente de las claves del proveedor y de la sesión de profesor; se guarda en los dos servidores que se comunican. No se incluye en este repositorio ni en el navegador de los estudiantes.

La integración está deshabilitada por defecto. Activarla no activa llamadas a un proveedor. Para generar de verdad, el operador debe configurar también `LLM_ENABLED`, proveedor, modelo, clave y confirmación de presupuesto según el proveedor ya soportado por TutorIA. Las pruebas usan un proveedor controlado; no requieren una clave real ni consumen cuota externa.

Después de cambiar la configuración, reconstruir el backend y aplicar las migraciones hasta `0020_merge_adaptia_student` antes de atender llamadas:

```sh
docker compose --env-file licencias/secure_data.env build backend
docker compose --env-file licencias/secure_data.env run --rm migrate
docker compose --env-file licencias/secure_data.env up -d --no-deps --wait backend
```

Se conserva la base de datos y sus volúmenes. La nueva tabla `generaciones_adaptia` registra solicitudes, hashes, estado, proveedor, uso conocido y respuesta. No guarda el token de servicio ni la clave del proveedor.

La revisión `0020_merge_adaptia_student` reúne la rama anterior de integración (`0018_adaptia_integration`) y la de contenidos del estudiante (`0019_student_content`). Para cualquiera de las dos bases se aplica `alembic upgrade head` mediante el servicio de migración de arriba.

## Probar desde Swagger

Abrir [Swagger de TutorIA para ADAPTIA](http://localhost:4200/api/v1/tutoria/docs). El servidor entrega el esquema en `/api/v1/tutoria/openapi.json`. También se puede importar [la copia del contrato OpenAPI](openapi-adaptia.json) en un cliente HTTP. El catálogo general de la aplicación está en `/api/v1/docs`.

1. Pulsar **Authorize** e introducir el token de servicio en **ADAPTIABearer**. Swagger añade el prefijo Bearer.
2. Antes del envío, persistir un `X-Request-ID` único para la generación y el `X-Session-ID` que permitirá consultarla. Ambos aceptan de 1 a 128 letras ASCII, dígitos, guiones o guiones bajos. El POST asigna valores cuando faltan. Si la respuesta se pierde, el llamador necesitará los dos valores originales.
3. Abrir el POST, pulsar **Try it out**, usar un perfil sintético e indicar las dos cabeceras. Con el LLM apagado, una solicitud nueva y válida devuelve HTTP 503 y `AI_SERVICE_UNAVAILABLE`.
4. Para consultar un intento, abrir el GET. Poner el `X-Request-ID` del POST en el parámetro de ruta `generation_id` y el identificador de su sesión en `X-Session-ID`. La consulta puede llevar su propio `X-Request-ID`.

## Solicitud

El cuerpo admite hasta 16 384 bytes y exige los ocho campos. El servidor selecciona el proveedor y el modelo.

| Origen en el P4 de Hernán | Campos enviados |
| --- | --- |
| Sesión de aprendizaje | `student_id` seudonimizado. |
| Plantilla aprobada seleccionada por la decisión | `topic`, `difficulty`, `preferred_modality` y `context`. |
| Perfil mínimo actual de Moodle | `performance_history`, `known_concepts` y `gaps` se envían como `[]`. |

El ejemplo de curl de abajo usa el perfil mínimo. Este otro ejemplo ilustra el formato que acepta TutorIA cuando el consumidor sí dispone de evidencia para completar las listas.

```json
{
  "student_id": "stud_hash_abc123xyz",
  "topic": "derivadas",
  "difficulty": 5,
  "preferred_modality": "visual",
  "context": "Explicar la derivada como tasa de cambio con un ejemplo guiado.",
  "performance_history": [
    {"topic": "regla de la potencia", "score": 60, "time": "2026-11-19T10:00:00Z"}
  ],
  "known_concepts": ["funciones"],
  "gaps": ["regla de la potencia"]
}
```

| Parámetro obligatorio | Tipo y límites | Qué envía el motor |
| --- | --- | --- |
| `student_id` | Texto de 8 a 128 caracteres. Admite letras ASCII, dígitos, guiones y guiones bajos. | El seudónimo del estudiante en la sesión. |
| `topic` | Texto de 1 a 160 caracteres. | El tema curricular de la plantilla. |
| `difficulty` | Entero de 1 a 10 inclusive. | El nivel elegido en la plantilla. TutorIA conserva ese valor. |
| `preferred_modality` | Uno de `visual`, `textual` o `auditory`. | La presentación del texto. Por ejemplo, `auditory` pide un guion para leer en voz alta. |
| `context` | Texto de 3 a 2 000 caracteres. | Las indicaciones pedagógicas de la plantilla. |
| `performance_history` | Lista de hasta 50 eventos. Cada evento exige `topic` (1–160 caracteres), `score` (número entre 0 y 100) y `time` (enviar fecha y hora ISO 8601 con zona horaria). | `[]` en el perfil mínimo de Moodle. |
| `known_concepts` | Lista de hasta 20 textos de 1 a 160 caracteres cada uno. | Conceptos conocidos con evidencia. El perfil mínimo envía `[]`. |
| `gaps` | Lista de hasta 20 textos de 1 a 160 caracteres cada uno. | Dificultades identificadas con evidencia. El perfil mínimo envía `[]`. |

Las tres listas deben estar presentes incluso si están vacías. Enviar campos adicionales da HTTP 422 con `INVALID_REQUEST`.

## Respuesta exitosa

Ejemplo ilustrativo; las mediciones de una llamada real proceden del proveedor, no de estos valores:

```json
{
  "success": true,
  "data": {
    "content": "Idea\nLa derivada mide el cambio...\n\nEjemplo\nSi f(x)=x² entonces f'(x)=2x.\n\nPractica\nCalcula la derivada de x³.",
    "structure": {
      "title": "Derivadas",
      "sections": [
        {"type": "explanation", "title": "Idea", "text": "La derivada mide el cambio..."},
        {"type": "example", "title": "Ejemplo", "text": "Si f(x)=x² entonces f'(x)=2x."},
        {"type": "exercise", "title": "Practica", "text": "Calcula la derivada de x³."}
      ]
    },
    "metadata_generation": {
      "model_used": "modelo-configurado",
      "tokens_used": null,
      "generation_time_ms": 1200
    }
  },
  "metadata": {
    "timestamp": "2026-11-19T10:00:01Z",
    "processing_time_ms": 1250,
    "api_version": "v1.0",
    "mode": "direct",
    "replayed": false
  },
  "tracking": {
    "request_id": "req_adaptia_001",
    "student_id_hash": "stud_hash_abc123xyz",
    "session_id": "session_adaptia_001"
  }
}
```

`tokens_used` conserva el total informado por el adaptador. Si ese total falta,
permanece `null`, aunque se conozcan entrada y salida: no se suman como si fueran
el total, porque pueden faltar otras categorías. Las mediciones parciales se
conservan en la traza. Un total explícito de cero sí se conserva como cero.
Gemini distingue entrada, candidatos, razonamiento y total en su
[contrato oficial de uso](https://aistudio.google.com/api-reference/generate-content#Resource:GenerateContentResponse).

`content` se compone en el servidor a partir de las secciones validadas. Los textos
deben mostrarse como texto, no como HTML confiable; la validación estructural no
acredita exactitud pedagógica.

## Recuperar un intento desde el backend

En P4, la pasarela calcula dos identificadores de TutorIA con la función `upstream_id(actor, valor)` de `tutoria_client.py`. Usa los valores enviados en las cabeceras del POST. Cuando la pasarela ya recibió una respuesta, los expone en `tracking.upstream_request_id` y `tracking.session_id`. El UUID local de Moodle se conserva en `tracking.request_id` de la pasarela. Para un cliente directo, los dos valores originales son los enviados por ese cliente.

Ejemplo desde un backend con `TUTORIA_URL` (origen del servicio), `TUTORIA_SERVICE_TOKEN`, `GENERATION_ID` y `SESSION_ID` configurados. La primera orden envía una solicitud sintética y la segunda solo la consulta. Después de un timeout, ejecutar únicamente la segunda.

```sh
curl --silent --show-error --include \
  -H "Authorization: Bearer ${TUTORIA_SERVICE_TOKEN}" \
  -H "X-Request-ID: ${GENERATION_ID}" -H "X-Session-ID: ${SESSION_ID}" \
  -H 'Content-Type: application/json' \
  --data '{"student_id":"stud_demo_001","topic":"Fracciones","difficulty":4,"preferred_modality":"visual","context":"Usar partes de una pizza para introducir medios.","performance_history":[],"known_concepts":[],"gaps":[]}' \
  "${TUTORIA_URL}/api/v1/tutoria/generate-content"

curl --silent --show-error --include \
  -H "Authorization: Bearer ${TUTORIA_SERVICE_TOKEN}" \
  -H "X-Session-ID: ${SESSION_ID}" \
  "${TUTORIA_URL}/api/v1/tutoria/generations/${GENERATION_ID}"
```

| Respuesta de consulta | Decisión para Hernán |
| --- | --- |
| HTTP 200 y `data.status=generating` | Existe una reserva. Mantener el intento pendiente y volver a consultar más tarde. |
| HTTP 200 y `data.status=succeeded` | `data.result` contiene el mismo objeto `data` del POST. Recuperar el borrador para revisión. |
| HTTP 200 y `data.status=failed` | Conservar `data.error_code` y las mediciones disponibles. El resultado es nulo y puede haber consumo. |
| HTTP 404 y `GENERATION_NOT_FOUND` | Verificar ambos identificadores. Puede faltar la reserva o corresponder a otra sesión. Mantener el envío como indeterminado si hubo un corte de red. |

La consulta requiere integración y token válidos. Funciona con el LLM apagado y no reserva cuota. `success:true` confirma la lectura. En `data` se incluyen las fechas, proveedor, modelo solicitado, versión y SHA-256 del prompt y uso conocido. Un contador nulo significa desconocido. La API no calcula un importe monetario. `data.generation_request_id` identifica el POST y `tracking.request_id` identifica la consulta. Si una ejecución se interrumpe antes de guardar el estado final, puede seguir figurando en curso hasta que una reserva posterior la marque como fallida.

## Reintentos y cuota compartida

| Situación con el mismo X-Request-ID | Resultado |
| --- | --- |
| Mismo cuerpo y éxito ya guardado | HTTP200, mismo contenido y `metadata.replayed:true`; sin llamar al proveedor. |
| Otro cuerpo | HTTP409; no se envía. |
| Solicitud todavía en curso | HTTP409; no se inicia una segunda generación. |
| Solicitud anterior fallida | HTTP409. Un nuevo envío requiere otro ID y puede consumir cuota. |

El servidor confirma la reserva en PostgreSQL antes de llamar al proveedor. Un fallo posterior también cuenta como intento: puede haber consumo aunque no llegue una respuesta. Los replays no crean otra reserva. `metadata_generation` conserva la medición de la generación original; no volver a contabilizarla como gasto de un replay.

La integración y la web comparten límite diario, exclusión de solicitudes simultáneas y espera mínima entre envíos. Se mantiene la política existente de TutorIA; abrir otro endpoint no crea otro cupo. Las reservas interrumpidas durante más de 90 segundos se cierran como fallidas, sin reenvío automático ni cambio de proveedor.

## Errores

Los errores de ambas operaciones incluyen `success:false`, `error`, `metadata` y `tracking`, con `X-Request-ID` en la cabecera de respuesta. No incluyen entradas crudas, claves ni errores internos del proveedor.

| HTTP | Código | Causa |
| --- | --- | --- |
|400/422|`INVALID_REQUEST`|Correlación, JSON o campos inválidos.|
|401|`AUTHENTICATION_FAILED`|Bearer ausente o incorrecto.|
|404|`GENERATION_NOT_FOUND`|La consulta no encontró la combinación de generación y sesión.|
|409|`INVALID_REQUEST`|Conflicto o estado no reutilizable de X-Request-ID.|
|413|`INVALID_REQUEST`|Cuerpo demasiado grande.|
|429|`RATE_LIMIT_EXCEEDED`|Cupo o espera entre generaciones.|
|502/503|`AI_SERVICE_UNAVAILABLE`|Integración/proveedor apagado, fallo del proveedor, salida inválida o trazabilidad no disponible.|
|500|`INTERNAL_SERVER_ERROR`|Fallo no previsto, sin detalles sensibles.|

## Datos que conserva TutorIA

Cada reserva guarda una copia de los ocho campos, el identificador de sesión, el identificador seudónimo del estudiante, hashes, estado y la respuesta o código de fallo. El GET devuelve el borrador y la traza técnica. El borrado de una sesión en Moodle solo afecta los datos bajo control de Moodle. La política de retención y el procedimiento de borrado de las copias en TutorIA están pendientes de acuerdo entre Patricio y Hernán.

## Alcance de esta iteración

Los fixtures `backend/tests/fixtures/adaptia_requests.json` conservan tres solicitudes sintéticas de la demostración de ADAPTIA y una con la plantilla ficticia del P4 de Hernán para verificar el contrato. Las pruebas de integración usan PostgreSQL real y un proveedor controlado para comprobar persistencia, correlación, replay, concurrencia y cuota.

El backend de Moodle dispone ahora de un cliente separado para esta API y la clase
PHP del plugin puede invocarlo explícitamente. El POST provisional501 de la pasarela
se sustituyó por esa conexión. Usa un token de TutorIA independiente del token interno
Moodle→ADAPTIA, timeout70s y una red privada entre backends. El overlay opcional
`infraestructura/docker/compose.adaptia.yml` conecta este backend a la red externa
`adaptia-tutoria`, con alias `tutoria-api`.

La pasarela conserva el identificador de Moodle y registra en
`tracking.upstream_request_id` el identificador separado por docente que recibe
TutorIA. No reintenta ni transforma un fallo en contenido mock. El flujo docente
**Ejecutar MOCK** conserva su implementación independiente; no utiliza este cliente.
Moodle dispone de un formulario nativo en **Curso → Más → TutorIA · Contenido**, con
permisos de docente, historial propio y solicitudes inmutables. La interfaz conserva
un fallo503 como fallo y no publica contenido automáticamente. Sus comprobaciones de
renderizado de éxito usan un fixture identificado. La generación con proveedor real
sigue pendiente de configuración y prueba explícita.

Se dejan para siguientes iteraciones RAG en este contrato, multimedia, evaluación pedagógica, autenticación institucional y cambios de interfaz que no sean necesarios para el consumo de la API.
