# Proceso de Construcción — Apex AI Foundry Demo
> Documentación paso a paso de QUÉ se hace y POR QUÉ

---

## Contexto
**Objetivo:** Construir un demo de agente de IA que analice calidad de datos en lenguaje natural, usando el stack de Azure que usa Apex (Azure AI Foundry + GPT-4o + Databricks).

**Para quién:** Manuel Argüelles, preparando demo para entrevista de Data Architect Sr en Apex Digital M5.

**Por qué este demo:**
- Apex usa Azure + Databricks + pipeline Medallion (Bronze/Silver/Gold)
- Manuel identificó como deuda técnica la falta de un framework de calidad de datos
- Un agente que valide automáticamente datos entre capas resuelve exactamente ese gap
- Demuestra conocimiento técnico del stack + pensamiento arquitectónico

---

## Cuentas usadas
| Cuenta | Email | Para qué |
|--------|-------|---------|
| Azure Free Trial | nix.assistant.2026@gmail.com | AI Foundry, GPT-4o ($200 crédito) |
| Databricks Community | nix.assistant.2026@gmail.com | Delta Lake, notebooks, pipeline simulado |

---

## FASE 1 — Preparación de datos ✅ COMPLETADO
**Qué:** Generar datos de muestra que simulen un dataset Bronze real de Apex.

**Por qué:** El demo necesita datos con problemas reales (nulos, duplicados, outliers, fechas inválidas) para que el agente tenga algo que analizar. En producción estos datos vendrían de sistemas SAP/Salesforce/ERP.

**Resultado:**
- `data/ventas_bronze.csv` — 203 filas, 7 tipos de errores inyectados
- `data/ventas_silver.csv` — 177 filas limpias (referencia)
- Script: `data/generate_sample_data.py`

---

## FASE 2 — Creación de cuentas ✅ COMPLETADO
**Qué:** Crear cuenta Azure Free Trial y confirmar Databricks Community Edition.

**Por qué:** Para ejecutar el demo sin costo y sin depender de la infraestructura de Apex. El free trial de Azure ($200/30 días) cubre perfectamente el costo del demo (~$0.50 en tokens GPT-4o).

**Resultado:**
- Azure: nix.assistant.2026@gmail.com — $200 créditos activos ✅
- Databricks: workspace ID 7474651252939132 ✅

---

## FASE 3 — Azure AI Foundry Setup 🔄 EN PROGRESO
**Qué:** Crear un Hub y Proyecto en Azure AI Foundry, luego desplegar el modelo GPT-4o.

**Por qué:**
- **Hub** = contenedor de recursos compartidos (compute, conexiones, storage). Es el nivel organizacional.
- **Project** = workspace de trabajo donde se crean agentes, se suben archivos y se hacen experiments.
- **GPT-4o deployment** = instancia del modelo que el agente va a usar para razonar y ejecutar código.
- Sin el deployment, el agente no tiene cerebro.

### Paso 3.1 — Crear Hub + Project en AI Foundry
- URL: https://ai.azure.com
- Región recomendada: East US (más servicios disponibles, menor latencia)
- Tier: Standard (incluido en free trial)

### Paso 3.2 — Deploy GPT-4o
- Modelo: gpt-4o (versión 2024-11-20 o más reciente)
- Por qué GPT-4o y no otro: Es el único que soporta Code Interpreter de forma nativa en AI Foundry Agent Service. Los modelos más pequeños no tienen esa capacidad.
- Quota: 10K TPM es suficiente para el demo

### Paso 3.3 — Copiar Project Endpoint
- Formato: `https://<account>.services.ai.azure.com/api/projects/<project-id>`
- Este endpoint es lo que conecta el código Python con el agente en la nube

---

## FASE 4 — Databricks Pipeline (pendiente)
**Qué:** Subir el CSV Bronze a DBFS y ejecutar el notebook de transformación Bronze→Silver.

**Por qué:** Simula el pipeline real de Apex. En lugar de analizar un CSV local, el agente analizará datos que pasaron por un proceso ETL real en Spark. Esto hace el demo mucho más creíble para un audience técnico.

**Pasos:**
1. Data → DBFS → Upload → `/FileStore/apex_demo/ventas_bronze.csv`
2. Crear notebook nuevo → pegar contenido de `notebooks/bronze_to_silver.py`
3. Crear cluster (DBR 14.x, Single Node para Community Edition)
4. Ejecutar celdas → genera tabla Delta Bronze y Silver
5. Exportar Silver como CSV → descargar para el agente

---

## FASE 5 — Configurar y ejecutar el agente (pendiente)
**Qué:** Configurar el .env con el endpoint, crear el agente y correr el demo.

**Por qué:** Es el paso final donde todo se conecta. El agente recibe el CSV (Bronze o Silver), lo analiza con Code Interpreter, y genera el reporte de calidad.

**Comandos:**
```bash
cd ~/clawd/projects/apex-foundry-demo
pip install -r requirements.txt

# Configurar variables
cp .env.example .env
# Editar .env con AZURE_AI_FOUNDRY_PROJECT_ENDPOINT y AGENT_ID

# Crear agente (una sola vez)
python agent/agent_setup.py

# Correr demo
python agent/run_demo.py --file data/ventas_bronze.csv
```

---

## Decisiones de diseño
| Decisión | Alternativa descartada | Razón |
|----------|----------------------|-------|
| GPT-4o con Code Interpreter | LLM local (Ollama) | Code Interpreter ejecuta Python real, no simulado |
| Azure AI Foundry | OpenAI API directa | AI Foundry mantiene datos en tenant Azure (compliance enterprise) |
| CSV simulado | Datos reales de Apex | Privacidad + disponibilidad. Los datos simulados tienen los mismos patrones |
| Databricks Community | Spark local | Community Edition es la versión gratuita del mismo producto que usa Apex |
| Python SDK | Portal web (no-code) | Demuestra capacidad técnica, no solo clicks |
