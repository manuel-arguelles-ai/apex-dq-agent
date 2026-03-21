# Apex Data Quality Agent 🔍

Demo de un agente de calidad de datos construido con **Azure AI Foundry** (GPT-4o + Code Interpreter), simulando el pipeline **Medallion** de Apex Digital M5.

## ¿Qué hace?

Recibe un dataset CSV de la capa **Bronze**, lo analiza con Python (pandas/numpy) y genera un **reporte ejecutivo de calidad** que el equipo de Data Engineering puede usar para decidir qué registros pasan a **Silver**.

```
ventas_bronze.csv (203 rows, 7 tipos de error)
        │
        ▼
 Azure AI Foundry Agent
  ┌─────────────────────┐
  │  GPT-4o             │
  │  + Code Interpreter │  ──→  Reporte DQ (Score: 82% ACEPTABLE)
  └─────────────────────┘
        │
        ▼
 ventas_silver.csv (177 rows limpios)
```

## Errores detectados automáticamente

| Categoría     | Ejemplo                          | Registros |
|---------------|----------------------------------|-----------|
| Completitud   | Nulos en `cliente_nombre`        | 5 (2.5%)  |
| Unicidad      | Duplicados exactos               | 2 (1.0%)  |
| Validez       | Precios negativos                | 3 (1.5%)  |
| Validez       | Fechas inválidas (`fecha_venta`) | 2 (1.0%)  |
| Outliers      | `monto_total` > 3σ              | 2 (1.0%)  |

**Score final: 82% ACEPTABLE**

## Stack

- **Azure AI Foundry** — plataforma de agentes (tier S0, East US 2)
- **GPT-4o** — modelo de análisis (50K TPM)
- **Code Interpreter** — ejecuta Python para análisis real de datos
- **Python SDK** (`azure-ai-agents`) — integración programática
- **GitHub Actions** — CI/CD: cada cambio al agente → auto-deploy a Azure

## Estructura del repo

```
apex-foundry-demo/
├── agent/
│   ├── agent_config.yaml    ← config versionada del agente (GitOps)
│   ├── instructions.md      ← system prompt detallado
│   ├── deploy_agent.py      ← crea/actualiza el agente en Azure
│   └── run_demo_sdk.py      ← corre el demo end-to-end
├── data/
│   ├── ventas_bronze.csv    ← dataset con errores inyectados
│   ├── ventas_silver.csv    ← dataset limpio (post-transformación)
│   └── generate_sample_data.py
├── notebooks/
│   └── bronze_to_silver.py  ← Databricks: limpieza Bronze→Silver
├── .github/workflows/
│   └── deploy-agent.yml     ← CI/CD: auto-deploy en push a main
├── .env.example
└── requirements.txt
```

## Setup rápido

```bash
# 1. Clonar e instalar
git clone https://github.com/manuelarguelles/apex-dq-agent
cd apex-dq-agent
pip install -r requirements.txt

# 2. Configurar credenciales
cp .env.example .env
# Editar .env con tu endpoint de Azure AI Foundry

# 3. Autenticar con Azure CLI
az login

# 4. Correr el demo
python agent/run_demo_sdk.py
```

## GitOps — Cómo versionar cambios

Cualquier cambio al agente se hace **en código**, no en el portal:

```bash
# Actualizar el system prompt
vim agent/instructions.md

# Commit y push → GitHub Actions despliega automáticamente
git add agent/
git commit -m "feat: add outlier detection threshold config"
git push origin main
# → workflow deploy-agent.yml se activa → agente actualizado en Azure
```

## Secrets de GitHub Actions

| Secret | Descripción |
|--------|-------------|
| `AZURE_AI_FOUNDRY_PROJECT_ENDPOINT` | Endpoint del proyecto en Foundry |
| `AZURE_CLIENT_ID` | Service Principal App ID |
| `AZURE_CLIENT_SECRET` | Service Principal secret |
| `AZURE_TENANT_ID` | Azure AD tenant ID |

---

**Apex Digital M5 Demo** · Manuel Argüelles · 2026

---

## Level 2 — Azure Databricks + AI Foundry (21 Mar 2026)

Pipeline completo: **Databricks Premium → AI Foundry Agent**

```
ventas_bronze.csv (203 filas)
        │
        ▼
Azure Databricks Premium (westus2)
  SQL Serverless 2X-Small
  → Bronze Delta Table (203 filas)
  → Silver Delta Table (177 filas, 26 descartados)
        │
        ▼
Azure AI Foundry Agent (GPT-4o + Code Interpreter)
  → Score: 85% ACEPTABLE
  → Reporte ejecutivo con gráficos
  → Recomendaciones para Gold
```

### Workspace Premium
- **Host:** adb-7405617419570518.18.azuredatabricks.net
- **Región:** westus2
- **Warehouse:** apex-serverless (Serverless SQL 2X-Small)
- **Catálogo:** apex_dq_premium.apex_demo

### Resultados Silver
| Métrica | Valor |
|---------|-------|
| Bronze → Silver | 203 → 177 filas |
| Descartados | 26 (fechas inválidas, montos negativos, outliers) |
| Score DQ | 85% ACEPTABLE |
| Total ventas | $2,898,226 |
| Ticket promedio | $16,374 |

### CI/CD
Service Principal `apex-dq-agent-cicd` con roles:
- Azure AI Developer
- Cognitive Services OpenAI Contributor

GitHub Secrets: `AZURE_AI_FOUNDRY_PROJECT_ENDPOINT`, `AZURE_CLIENT_ID`, `AZURE_CLIENT_SECRET`, `AZURE_TENANT_ID`
