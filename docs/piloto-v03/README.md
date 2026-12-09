# Piloto académico local de TutorIA v0.3

## Pregunta y alcance

¿Con qué frecuencia produce cada modelo un recurso correcto y adecuado al objetivo si recibe una solicitud sola, la misma solicitud con material docente o la solicitud con material docente y un fragmento de Wikipedia?

El diseño inicial comprende seis recursos por asignatura, tres condiciones y tres proveedores. Se propone una ejecución por combinación y dificultad intermedia. Los 108 registros de la matriz son trabajo planificado. Una sola ejecución por celda sirve para detectar problemas del piloto y limita las conclusiones sobre variabilidad o superioridad de modelos.

## Casos y fuentes

| Asignatura | Problema común a los seis recursos | Material docente | Fuente adicional |
|---|---|---|---|
| Cálculo Diferencial | Interpretar la pendiente de la recta entre (1, 7) y (4, 1). | Sesión 02, páginas 3 y 5, definición y ejemplo. | [Pendiente, revisión 170195530](https://es.wikipedia.org/w/index.php?oldid=170195530) |
| Probabilidad y Estadística | Distinguir la población de 240 trabajadores y los 30 encuestados. | Diapositivas 1 PyE, páginas 5 y 9, definiciones y ejemplo empresarial. | [Muestreo, revisión 170918944](https://es.wikipedia.org/w/index.php?oldid=170918944) |

Los mensajes documentales conservan el mismo par de páginas para el mismo problema. La tercera condición añade un párrafo de una revisión fija, con autoría colectiva y licencia. Esta selección manual permite estudiar el efecto del contexto con material idéntico entre proveedores. El rendimiento de la búsqueda automática de fragmentos requiere una evaluación separada. El modo directo usa el contrato del producto para respuestas sin citas. Las condiciones documentales exigen citas y admiten abstención por fuentes insuficientes.

Los casos contienen los objetivos, una respuesta estudiantil ficticia para feedback y una clave orientativa para el revisor. Solo la solicitud educativa y las fuentes de la condición entran en el mensaje al modelo.

## Preparación reproducible

Desde la carpeta backend, ejecutar con el entorno virtual del proyecto. Se requiere conexión a Wikipedia para recuperar las dos revisiones fijadas.

```powershell
../.venv/Scripts/python.exe -m app.modulos.evaluacion.piloto_v03 --cases ../docs/piloto-v03/casos.json --materials "../../DOCUMENTACION/Materias DATA" --output "$env:TEMP/matriz-piloto.json" --prompts "$env:TEMP/mensajes-piloto.json"
(Get-FileHash "$env:TEMP/matriz-piloto.json").Hash -eq (Get-FileHash ../docs/piloto-v03/matriz.json).Hash
```

La matriz conserva una huella por mensaje y un orden pseudoaleatorio fijo. Los extractos docentes se escriben únicamente si se solicita la salida de mensajes.

## Ejecución y revisión docente

1. El docente revisa la pertinencia de los dos problemas, las páginas elegidas y los objetivos. Registrar su decisión y la autorización para enviar los extractos a los proveedores. Fijar identificadores de modelo, límite de salida, parámetros compatibles y presupuesto del lote antes de la primera ejecución.
2. Usar el mensaje identificado por la huella de cada fila. Registrar el identificador de revisión, proveedor, modelo solicitado y devuelto, inicio, latencia, tokens de entrada y salida, costo y moneda cuando se conozcan. Registrar como desconocida cualquier métrica ausente. Guardar también fallos y abstenciones.
3. Entregar al revisor el recurso, el objetivo y las fuentes de su condición bajo el identificador de revisión. Reservar la correspondencia con el proveedor hasta completar la puntuación.
4. Para cada dimensión de la rúbrica existente, registrar **cumple**, **cumple parcialmente** o **no cumple**, con un pasaje concreto que justifique la decisión. Evaluar alcance del objetivo, corrección matemática, dificultad y apoyo, claridad y fidelidad a las fuentes. Marcar la fidelidad documental como **no aplicable** en la condición directa y comprobar que no atribuya fuentes.
5. En las pistas, comprobar que la primera ayuda permita avanzar y que la última conserve algo por resolver. En los cuestionarios, comprobar tres preguntas, cuatro opciones distintas y una respuesta correcta por pregunta. En feedback, comprobar que la corrección responda al error del estudiante. En ejemplos y ejercicios, recalcular el resultado. En explicaciones, pedir que el revisor señale la frase que conecta el concepto con el caso.
6. Informar por materia, recurso y condición el denominador de solicitudes, éxitos evaluables, fallos y abstenciones. Registrar aparte cualquier error de cálculo, cita sin respaldo o pista que revele la solución. El docente decide qué materiales acepta, cuáles requieren revisión y qué casos se reservarán para la evaluación final.
