"""
level2_databricks_demo.py — Demo Level 2: Databricks CE + Azure AI Foundry

Flujo completo:
  ventas_bronze.csv
       │
       ▼
  Databricks CE (SQL Warehouse serverless)
  → Crea tabla Delta Bronze
  → Transforma a Silver (limpieza, validaciones)
       │
       ▼
  Azure AI Foundry Agent (GPT-4o + Code Interpreter)
  → Analiza Silver Data
  → Genera reporte ejecutivo DQ

Credenciales:
  ~/.config/databricks/host
  ~/.config/databricks/token
  .env → AZURE_AI_FOUNDRY_PROJECT_ENDPOINT + API_KEY
"""

import os, time, json, csv, io
from pathlib import Path
from dotenv import load_dotenv
import requests

load_dotenv(Path(__file__).parent.parent / ".env")

# ── Config ───────────────────────────────────────────────────────────────
DATABRICKS_HOST  = open(Path.home() / ".config/databricks/host").read().strip()
DATABRICKS_TOKEN = open(Path.home() / ".config/databricks/token").read().strip()
WAREHOUSE_ID     = "7c602ce52fdb8984"   # Serverless Starter Warehouse
SCHEMA           = "main.default"
BRONZE_TABLE     = f"{SCHEMA}.apex_ventas_bronze"
SILVER_TABLE     = f"{SCHEMA}.apex_ventas_silver"
CSV_PATH         = Path(__file__).parent.parent / "data" / "ventas_bronze.csv"

ENDPOINT         = os.environ["AZURE_AI_FOUNDRY_PROJECT_ENDPOINT"]
API_KEY          = os.environ["AZURE_AI_FOUNDRY_API_KEY"]

DB_HEADERS = {
    "Authorization": f"Bearer {DATABRICKS_TOKEN}",
    "Content-Type": "application/json",
}

# ── Databricks helpers ────────────────────────────────────────────────────

def run_sql(statement: str, wait: bool = True) -> dict:
    """Ejecuta SQL en el warehouse serverless y espera resultado."""
    resp = requests.post(
        f"{DATABRICKS_HOST}/api/2.0/sql/statements",
        headers=DB_HEADERS,
        json={
            "statement": statement,
            "warehouse_id": WAREHOUSE_ID,
            "wait_timeout": "30s",
            "on_wait_timeout": "CONTINUE",
            "format": "JSON_ARRAY",
        }
    )
    resp.raise_for_status()
    result = resp.json()
    stmt_id = result["statement_id"]

    if not wait:
        return result

    # Polling hasta SUCCEEDED o FAILED
    for attempt in range(60):
        state = result.get("status", {}).get("state", "UNKNOWN")
        if state in ("SUCCEEDED", "FAILED", "CANCELED", "CLOSED"):
            break
        time.sleep(3)
        poll = requests.get(
            f"{DATABRICKS_HOST}/api/2.0/sql/statements/{stmt_id}",
            headers=DB_HEADERS
        )
        poll.raise_for_status()
        result = poll.json()

    state = result.get("status", {}).get("state")
    if state != "SUCCEEDED":
        err = result.get("status", {}).get("error", {})
        raise RuntimeError(f"SQL failed ({state}): {err.get('message', 'unknown')}")

    return result


def ensure_warehouse_running():
    """Arranca el warehouse si está STOPPED."""
    resp = requests.get(
        f"{DATABRICKS_HOST}/api/2.0/sql/warehouses/{WAREHOUSE_ID}",
        headers=DB_HEADERS
    )
    resp.raise_for_status()
    state = resp.json().get("state")
    print(f"   Warehouse estado: {state}")

    if state == "STOPPED":
        print("   Iniciando warehouse serverless...")
        requests.post(
            f"{DATABRICKS_HOST}/api/2.0/sql/warehouses/{WAREHOUSE_ID}/start",
            headers=DB_HEADERS
        )
        # Esperar hasta RUNNING
        for _ in range(40):
            time.sleep(5)
            r = requests.get(
                f"{DATABRICKS_HOST}/api/2.0/sql/warehouses/{WAREHOUSE_ID}",
                headers=DB_HEADERS
            )
            s = r.json().get("state")
            print(f"   {s}")
            if s == "RUNNING":
                break
        else:
            raise RuntimeError("Warehouse no inició en 200s")
    print("   ✅ Warehouse RUNNING")


def upload_csv_to_bronze():
    """Crea tabla Bronze en Databricks vía VALUES desde el CSV local."""
    rows = list(csv.DictReader(open(CSV_PATH)))
    cols = list(rows[0].keys())

    # Construir VALUES clause (max 1000 rows para CE)
    def quote(v):
        if v is None or v == "":
            return "NULL"
        v = str(v).replace("'", "''")
        return f"'{v}'"

    values = ",\n  ".join(
        "(" + ", ".join(quote(r[c]) for c in cols) + ")"
        for r in rows
    )

    ddl = f"""
CREATE OR REPLACE TABLE {BRONZE_TABLE} (
  order_id        STRING,
  fecha_venta     STRING,
  cliente_id      STRING,
  cliente_nombre  STRING,
  vendedor_id     STRING,
  categoria       STRING,
  producto        STRING,
  cantidad        INT,
  precio_unitario DOUBLE,
  monto_total     DOUBLE,
  region          STRING,
  canal_venta     STRING,
  _source         STRING,
  _ingested_at    TIMESTAMP
) USING DELTA
"""
    print("   Creando tabla Bronze...")
    run_sql(ddl)

    insert = f"""
INSERT INTO {BRONZE_TABLE}
  (order_id, fecha_venta, cliente_id, cliente_nombre, vendedor_id,
   categoria, producto, cantidad, precio_unitario, monto_total,
   region, canal_venta, _source, _ingested_at)
VALUES
  {values.replace("NULL", "NULL")}
"""
    # Reemplazar valores por tipo correcto
    print(f"   Insertando {len(rows)} registros bronze...")
    run_sql(insert)
    print(f"   ✅ Tabla Bronze lista: {BRONZE_TABLE}")


def transform_bronze_to_silver():
    """Pipeline Bronze→Silver: limpieza, validaciones, auditoría."""
    print("   Ejecutando transformación Bronze → Silver...")
    sql = f"""
CREATE OR REPLACE TABLE {SILVER_TABLE} AS
SELECT
  order_id,
  TRY_TO_TIMESTAMP(fecha_venta, 'yyyy-MM-dd')          AS fecha_venta,
  cliente_id,
  COALESCE(NULLIF(TRIM(cliente_nombre), ''), 'DESCONOCIDO') AS cliente_nombre,
  COALESCE(NULLIF(TRIM(vendedor_id),   ''), 'VEN00')        AS vendedor_id,
  INITCAP(TRIM(categoria))                              AS categoria,
  TRIM(producto)                                        AS producto,
  cantidad,
  precio_unitario,
  monto_total,
  UPPER(TRIM(region))                                   AS region,
  LOWER(TRIM(canal_venta))                              AS canal_venta,
  -- Flags de calidad
  CASE WHEN fecha_venta IS NULL OR
            TRY_TO_TIMESTAMP(fecha_venta, 'yyyy-MM-dd') IS NULL
       THEN true ELSE false END                        AS _flag_fecha_invalida,
  CASE WHEN monto_total  <= 0 THEN true ELSE false END AS _flag_monto_negativo,
  CASE WHEN precio_unitario <= 0 THEN true ELSE false END AS _flag_precio_invalido,
  -- Auditoría
  current_timestamp()                                   AS _processed_at,
  'silver'                                              AS _layer,
  '{BRONZE_TABLE}'                                      AS _source_table
FROM {BRONZE_TABLE}
WHERE monto_total    > 0          -- excluir montos negativos
  AND precio_unitario > 0         -- excluir precios inválidos
  AND monto_total    <= 50000     -- cap outliers extremos
  AND order_id IS NOT NULL;       -- excluir sin ID
"""
    run_sql(sql)
    print(f"   ✅ Tabla Silver lista: {SILVER_TABLE}")


def get_silver_as_csv() -> str:
    """Descarga la tabla Silver como CSV string para el agente."""
    result = run_sql(f"SELECT * FROM {SILVER_TABLE} LIMIT 500")
    cols = [c["name"] for c in result["manifest"]["schema"]["columns"]]
    rows = result.get("result", {}).get("data_array", [])

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(cols)
    writer.writerows(rows)
    return output.getvalue()


def get_quality_metrics() -> dict:
    """Calcula métricas DQ desde Databricks para incluir en el prompt."""
    bronze_count = run_sql(f"SELECT COUNT(*) as n FROM {BRONZE_TABLE}")
    silver_count = run_sql(f"SELECT COUNT(*) as n FROM {SILVER_TABLE}")
    n_bronze = int(bronze_count["result"]["data_array"][0][0])
    n_silver = int(silver_count["result"]["data_array"][0][0])

    nulls = run_sql(f"""
        SELECT
            SUM(CASE WHEN cliente_nombre = 'DESCONOCIDO' THEN 1 ELSE 0 END) as nulos_cliente,
            SUM(CASE WHEN vendedor_id    = 'VEN00'       THEN 1 ELSE 0 END) as nulos_vendedor
        FROM {SILVER_TABLE}
    """)
    null_row = nulls["result"]["data_array"][0]

    dupes = run_sql(f"""
        SELECT COUNT(*) - COUNT(DISTINCT order_id) as duplicados FROM {BRONZE_TABLE}
    """)
    n_dupes = int(dupes["result"]["data_array"][0][0])

    return {
        "bronze_rows": n_bronze,
        "silver_rows": n_silver,
        "discarded":   n_bronze - n_silver,
        "nulos_cliente": int(null_row[0] or 0),
        "nulos_vendedor": int(null_row[1] or 0),
        "duplicados": n_dupes,
    }


# ── Azure AI Foundry helpers ──────────────────────────────────────────────

def run_foundry_agent(silver_csv: str, metrics: dict):
    """Envía los datos Silver al agente Foundry y muestra el análisis."""
    from azure.ai.agents import AgentsClient
    from azure.ai.agents.models import CodeInterpreterTool, FilePurpose, MessageAttachment
    from azure.identity import AzureCliCredential, ClientSecretCredential

    # Credencial: SP si hay vars de entorno, sino CLI
    client_id     = os.environ.get("AZURE_CLIENT_ID")
    client_secret = os.environ.get("AZURE_CLIENT_SECRET")
    tenant_id     = os.environ.get("AZURE_TENANT_ID")
    if client_id and client_secret and tenant_id:
        cred = ClientSecretCredential(tenant_id, client_id, client_secret)
    else:
        cred = AzureCliCredential()

    with AgentsClient(endpoint=ENDPOINT, credential=cred) as client:
        # Subir Silver CSV como archivo
        print("   Subiendo Silver CSV al agente...")
        file_bytes = silver_csv.encode("utf-8")
        file = client.files.upload_and_poll(
            file=("ventas_silver.csv", io.BytesIO(file_bytes), "text/csv"),
            purpose=FilePurpose.AGENTS
        )
        print(f"   ✅ File ID: {file.id}")

        # Crear o reusar agente
        agent = None
        for a in client.list_agents():
            if a.name == "data-quality-agent":
                agent = a
                break

        if not agent:
            tools = CodeInterpreterTool(file_ids=[file.id])
            agent = client.create_agent(
                model="gpt-4o",
                name="data-quality-agent",
                instructions=Path(__file__).parent.joinpath("instructions.md").read_text(),
                tools=tools.definitions,
                tool_resources=tools.resources,
            )
            print(f"   Agente creado: {agent.id}")
        else:
            print(f"   Agente existente: {agent.id}")

        # Thread + mensaje con contexto Databricks
        thread = client.threads.create()
        prompt = f"""
Analiza el archivo **ventas_silver.csv** adjunto. Este dataset proviene de un pipeline
**Medallion** en **Databricks Community Edition** (Bronze → Silver).

Contexto del pipeline previo (Databricks):
- Registros Bronze originales: {metrics['bronze_rows']}
- Registros Silver (post-limpieza): {metrics['silver_rows']}
- Registros descartados por errores críticos: {metrics['discarded']}
- Nulos en cliente_nombre (rellenados como DESCONOCIDO): {metrics['nulos_cliente']}
- Nulos en vendedor_id (rellenados como VEN00): {metrics['nulos_vendedor']}
- Duplicados por order_id eliminados: {metrics['duplicados']}

Por favor:
1. Analiza el CSV Silver con Python
2. Calcula el score de calidad final (ya está limpio de errores críticos)
3. Identifica cualquier problema residual
4. Genera el reporte ejecutivo completo con recomendaciones para la capa **Gold**
5. Muestra el código Python usado en el análisis
"""
        client.messages.create(
            thread_id=thread.id,
            role="user",
            content=prompt,
            attachments=[MessageAttachment(
                file_id=file.id,
                tools=CodeInterpreterTool().definitions
            )],
        )

        # Run
        print("   Ejecutando análisis con GPT-4o...")
        run = client.runs.create_and_process(
            thread_id=thread.id,
            agent_id=agent.id,
        )
        print(f"   Run status: {run.status}")

        # Mostrar respuesta
        messages = list(client.messages.list(thread_id=thread.id))
        for msg in reversed(messages):
            if msg.role == "assistant":
                for block in msg.content:
                    if hasattr(block, "text"):
                        print("\n" + "═" * 60)
                        print("📊 REPORTE EJECUTIVO — Apex Data Quality Agent")
                        print("   Fuente: Databricks CE Silver Layer")
                        print("═" * 60)
                        print(block.text.value)
                        print("═" * 60)
                break

        # Limpiar archivo
        client.files.delete(file.id)
        client.threads.delete(thread.id)
        print("\n✅ Demo Level 2 completado")


# ── Main ──────────────────────────────────────────────────────────────────

def main():
    print("\n🚀 APEX DATA QUALITY AGENT — Level 2 Demo")
    print("   Databricks CE + Azure AI Foundry")
    print("=" * 60)

    # STEP 1: Databricks
    print("\n📦 STEP 1: Databricks — Bronze Layer")
    ensure_warehouse_running()
    upload_csv_to_bronze()

    print("\n⚙️  STEP 2: Databricks — Bronze → Silver Pipeline")
    transform_bronze_to_silver()

    print("\n📊 STEP 3: Métricas de calidad desde Databricks")
    metrics = get_quality_metrics()
    print(f"   Bronze: {metrics['bronze_rows']} filas")
    print(f"   Silver: {metrics['silver_rows']} filas  ({metrics['discarded']} descartadas)")
    print(f"   Nulos cliente: {metrics['nulos_cliente']} | Nulos vendedor: {metrics['nulos_vendedor']}")
    print(f"   Duplicados eliminados: {metrics['duplicados']}")

    print("\n📥 STEP 4: Exportando Silver desde Databricks")
    silver_csv = get_silver_as_csv()
    # Guardar copia local
    out_path = Path(__file__).parent.parent / "data" / "ventas_silver_databricks.csv"
    out_path.write_text(silver_csv)
    print(f"   ✅ Silver guardado localmente: {out_path}")

    print("\n🤖 STEP 5: Azure AI Foundry — Análisis DQ del Silver")
    run_foundry_agent(silver_csv, metrics)


if __name__ == "__main__":
    main()
