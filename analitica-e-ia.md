# Analítica de datos e IA en el reporte de entrenamiento

Propuesta para discutir. El reporte debería poder explicar por qué una misma caída de rendimiento significa algo distinto cuando alguien retoma después de una pausa, está recuperándose o acaba de pasar de volumen a déficit. Para eso propongo **calcular el contexto con el histórico y darle al LLM un resumen estructurado**. El LLM usa esa evidencia para decidir qué importa en la sesión y expresarlo en lenguaje natural.

Queda pendiente revisar la estructura del documento para que el flujo propuesto se entienda desde los datos de entrada hasta el veredicto.

`Performance Change` compara con la última sesión de la misma rutina. La versión del Worker que motivó esta propuesta también calcula comparaciones por ejercicio y vistas de varios períodos. Escribe el veredicto antes de redactar esas vistas y envía dos sesiones completas y un bloque de perfil como parte del contexto principal. Podemos reemplazar parte de ese detalle por evidencia preparada para el veredicto. [Historial que usa el reporte](docs/architecture/data-storage.md#qué-historial-usa-cada-sección-del-reporte)

## Qué resuelve la analítica y qué resuelve el LLM

| Capa | Qué le corresponde | Qué entrega |
| --- | --- | --- |
| Datos registrados | Guardar series, cargas, orden, fechas y lo que el atleta declare sobre su plan o su momento. | Observaciones con fecha y fuente. |
| Analítica determinista | Definir qué se puede comparar, calcular diferencias y tendencias, cruzar fases y medir la cobertura. Una estimación también puede ser determinista si conocemos su fórmula y sus límites. | Hechos y estimaciones reproducibles, con referencia, método y tamaño de muestra. |
| LLM | Elegir los hechos que cambian la lectura, explicar señales que apuntan en direcciones distintas y expresar en lenguaje natural qué se sabe y qué queda abierto. | Un veredicto que conecta sesión, trayectoria y objetivo con referencias a la evidencia. |

Un buen ejemplo de ese reparto es una sesión con `−25%` frente a la anterior. El código puede descubrir que la anterior fue un máximo, que hoy los ejercicios comparables siguen dentro de su rango reciente y que la trayectoria de seis meses es ascendente. El LLM puede escribir «Bajaste frente a tu mejor sesión, aunque tus ejercicios de referencia siguen dentro de lo habitual y la trayectoria de seis meses sigue al alza». El porcentaje conserva su significado y el veredicto explica qué peso darle.

## Contexto que merece entrar al análisis

| Contexto | Qué podemos preparar antes de llamar al modelo | Qué cambia en la lectura |
| --- | --- | --- |
| **Continuidad o regreso** | Días desde la última sesión registrada, días desde la última exposición al ejercicio y sesiones desde el regreso cuando esté identificado. Usar el historial previo a la pausa y las primeras sesiones del regreso como referencias distintas. | Un intervalo cuenta como pausa de registro mientras falte confirmación. Si el regreso está confirmado, importa la evolución desde que retomó. |
| **Recuperación declarada** | Guardar con fecha un estado reportado por el atleta y, si existe, una modificación planificada del entrenamiento. Calcular si cayó un ejercicio o varios y si el patrón se repite. | Una sesión con menos trabajo puede estar cumpliendo el plan. Varias caídas comparables son una señal para examinar junto con otros datos. El pulso en sesión informa sobre demanda cardiovascular. |
| **Déficit, mantenimiento, volumen y transiciones** | Registrar la fase nutricional **declarada**, cuándo empezó y cuál era la anterior. Calcular por separado la tendencia del peso y la cobertura de ingesta si hay datos. | Pasar de volumen a déficit cambia la referencia para interpretar estabilidad y progreso. El objetivo declarado y el balance energético observado tienen distinta evidencia. Una caída de peso por sí sola deja abierto su origen. |
| **Trayectoria y plan de entrenamiento** | Por ejercicio, reutilizar comparaciones por series y cargas para calcular el rango reciente, la dirección a seis meses, la cantidad de exposiciones y si cambió el protocolo o el equipo. Incorporar el objetivo de la sesión cuando esté registrado. | Permite distinguir una caída frente a un pico, una caída por debajo de lo habitual y una sesión distinta por diseño. |

Las fases son **independientes**. Una persona puede estar retomando, entrenar con carga reducida por recuperación y haber pasado de volumen a déficit en la misma semana. Cada dato debe tener su propia vigencia. La literatura respalda tratar el regreso como un contexto distinto y distinguir rendimiento de cambios en masa magra al estudiar un déficit. Los resultados de grupo sirven para orientar las comparaciones individuales. [Ensayo de interrupción y vuelta al entrenamiento](https://doi.org/10.1111/sms.14739) · [Metaanálisis sobre déficit y entrenamiento de fuerza](https://doi.org/10.1111/sms.14075)

### Peso, edad, estatura y género

| Variable | Decisión propuesta |
| --- | --- |
| **Peso corporal** | Prioridad alta si hay mediciones con fecha. Su tendencia puede contextualizar cambios de fase y el peso vigente puede ayudar en ejercicios de peso corporal cuando la métrica lo requiera. Guardar cobertura y antigüedad de las mediciones. |
| **Edad** | Usarla cuando una métrica concreta la necesite. Para contextualizar el pulso, preferir una frecuencia cardíaca máxima medida y usar la estimación por edad como respaldo. Pasar al LLM la referencia resultante y si fue estimada. [Estudio de la estimación por edad](https://doi.org/10.1016/S0735-1097(00)01054-8) |
| **Estatura y dimensiones corporales** | Prioridad baja para explicar el cambio de rendimiento de una sesión. Si el problema es la comparabilidad, registrar primero la máquina, su ajuste o un cambio de recorrido. Usar medidas corporales cuando exista una métrica concreta que las requiera. |
| **Género y sexo** | El género puede servir como preferencia de trato si el atleta la comparte. Si una referencia poblacional requiere una variable de sexo, definir qué mide, pedirla de forma explícita y aplicar la referencia solo donde corresponda. Para juzgar una sesión, la referencia principal sería el historial de la misma persona. |

Daría prioridad de producto a **peso con fecha, continuidad, objetivo de la sesión y cambios de fase**. Para cada dato personal, incluir en el prompt solo el campo derivado o la preferencia que tenga un uso concreto en esa sección.

## Qué enviar al LLM

Conservar el registro completo como fuente. Calcular un resumen con corte a la sesión, guardarlo por versión de entrenamiento y versión del cálculo, y usar sus hechos en el reporte y los gráficos. Si se corrige una sesión o una fase anterior, se recalculan las referencias afectadas. Para comprobar qué habría concluido el sistema en una fecha pasada, usar tanto la fecha de vigencia del dato como la fecha en que estuvo disponible.

Ejemplo sintético de lo que podría leer el veredicto. Las claves son identificadores de evidencia. En la base, cada hecho conserva su fuente, método y el intervalo que lo respalda.

```json
{
  "session_delta": {"pct": -25, "reference": "previous_same_routine", "eligible_exercises": 5},
  "recent_baseline": {"position": "within_usual_range", "prior_sessions": 6, "previous_was_peak": true},
  "long_trend": {"direction": "up", "window_days": 182, "prior_comparable_sessions": 18},
  "training_continuity": {"days_since_last_logged_session": 4},
  "nutrition_phase": {"current": "deficit", "previous": "surplus", "days_since_change": 12, "source": "athlete_reported"},
  "recovery": {"status": "unknown"}
}
```

- **Calcular al ritmo del dato.** Actualizar referencias por ejercicio cuando llegue una exposición o cambie el historial. Reutilizar el resumen para las distintas vistas y añadir al veredicto únicamente los hechos pertinentes.
- **Expresar la calidad de la evidencia.** Distinguir dato registrado, declaración, estimación y dato desconocido. Las series en otra máquina, una ventana con pocas exposiciones y una fase sin fecha reducen lo que se puede afirmar.
- **Pedir prosa con referencias.** El LLM devuelve el texto y las claves de los hechos que lo sustentan. El código comprueba el formato y sustituye las referencias numéricas. Las afirmaciones delicadas necesitan controles de evidencia específicos. La validez del JSON y de sus claves cubre la estructura. [Validación del agente local](fitness_agent/coach/schema.py#L141)
- **Reservar las consultas adicionales para dudas decisivas.** Si la referencia habitual y la sesión anterior dan lecturas opuestas, recuperar los ejercicios que explican la diferencia. El resto del histórico sigue disponible en la base. Mantener una llamada de síntesis como punto de partida y medir el coste total del reporte por etapa sobre el presupuesto compartido de **10.000 neuronas diarias**. Comparar bytes de entrada, tokens efectivos, neuronas y reservas para la misma sesión antes y después. [Cuota y tarifas de Cloudflare](https://developers.cloudflare.com/workers-ai/platform/pricing/)

El flujo puede tener nodos para comparabilidad, trayectoria y contexto del atleta, seguidos de una síntesis y una validación. Los tres primeros trabajan con datos estructurados y pueden ejecutarse en código. El agente local ya usa LangGraph. En el Worker bastaría empezar con funciones TypeScript y una rama de consulta puntual. Un grafo explícito gana valor si necesitamos reanudar análisis por etapa o manejar varias rutas que cambien el veredicto. [Grafo local](fitness_agent/coach/graph.py) · [Flujos con LangGraph](https://docs.langchain.com/oss/javascript/langgraph/workflows-agents)

## Cómo sabríamos si mejora

Comparar el veredicto actual con uno generado a partir del resumen compacto. Usar primero casos históricos evaluados con los datos disponibles a la fecha y pares de ejemplos sintéticos que cambien un solo dato. Los casos deberían cubrir una sesión floja después de un máximo, un regreso declarado frente a una brecha sin confirmar, una reducción planificada durante recuperación, una transición a déficit y varias caídas en ejercicios comparables.

Evaluaría si mantiene exactas las cifras, elige una referencia pertinente, cambia la conclusión cuando cambia la evidencia y expresa incertidumbre cuando faltan datos. Para el formato actual, la salida es un juicio contextual. Si más adelante se decide añadir recomendaciones directas, una caída aislada y varios entrenamientos comparables en retroceso deben llevar a lecturas distintas. La comparación inicial puede hacerse localmente con evidencia calculada en modo determinista y revisión manual. [Flujo local del repo](README.md#lift-intelligence-by-email)

### Un veredicto que reconozca el progreso

Probar que el veredicto siga siendo útil cuando el atleta progresa, se estanca, retoma o acumula varias caídas, y cuando un ejercicio se hace al inicio, en medio o al final de la rutina. Si cambió el orden de ejecución, comprobar qué series siguen siendo comparables y mencionar el cambio cuando ayude a entender el resultado.

Si hoy rinde por debajo de la sesión anterior tras meses de mejora, conservar la caída en la comparación puntual y darle su lugar a la trayectoria. Reconocer avances concretos cuando los datos los respalden, por ejemplo, seguir por encima del nivel habitual de meses atrás o mantener carga y repeticiones en otros ejercicios. Si el retroceso se repite en sesiones comparables, explicarlo con claridad y señalar qué dato ayudaría a entenderlo. El tono debe ser constructivo en ambos casos.
