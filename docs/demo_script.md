# Guión de Demo — Data Quality Agent para Apex

## Setup previo (antes de mostrar)
- [ ] Cuenta Azure activa y AI Foundry project creado
- [ ] Agente creado (`python agent/agent_setup.py`)
- [ ] CSV generado (`python data/generate_sample_data.py`)
- [ ] Variables de entorno configuradas (`.env`)

---

## Guión (10-15 min)

### 1. Contexto (2 min)
> "En Apex uno de los desafíos más comunes es asegurar que los datos que pasan de Bronze a Silver cumplan estándares de calidad. Hoy les voy a mostrar un agente de IA que hace esa validación automáticamente, en lenguaje natural."

### 2. Mostrar el CSV Bronze (1 min)
Abrir `ventas_bronze.csv` y mostrar rápidamente que tiene:
- Nulos en cliente_nombre y vendedor_id
- Montos negativos
- Fechas inválidas (2024-13-01)
- Duplicados

> "Este es un dataset típico de capa Bronze — datos crudos tal como llegan del sistema fuente, con todos sus problemas."

### 3. Ejecutar el agente (5 min)
```bash
python agent/run_demo.py --file data/ventas_bronze.csv
```

Mostrar cómo el agente:
1. Analiza el dataset automáticamente
2. Detecta TODOS los problemas sin haberlos mencionado
3. Calcula el % de calidad
4. Genera recomendaciones

### 4. Pregunta libre (3 min)
```bash
python agent/run_demo.py --file data/ventas_bronze.csv --interactive
```

Preguntar en vivo:
- "¿Qué registros son seguros para Gold?"
- "¿Hay algún patrón en los errores? ¿Son del mismo vendedor?"

### 5. Cierre (2 min)
> "Esto es el nivel 1. En producción, el agente estaría conectado directamente a las tablas Delta Lake de Databricks via Function Calling, ejecutando estas validaciones automáticamente cada vez que un pipeline ADF termina de ingerir datos."

---

## Preguntas frecuentes que pueden hacer

**P: ¿Cómo escalaría esto a millones de registros?**
R: El agente haría sampling estadístico (10k registros representativos) o usaría Databricks SQL directamente vía function calling, sin traer todos los datos.

**P: ¿Se puede automatizar sin intervención humana?**
R: Sí — con Azure Logic Apps o un pipeline ADF con webhook, el agente se ejecuta automáticamente post-ingesta y envía el reporte por email/Teams si el quality score baja de un umbral.

**P: ¿Qué modelo usa?**
R: GPT-4o vía Azure OpenAI — los datos NUNCA salen de tu tenant de Azure, cumple GDPR/CCPA.
