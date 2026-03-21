"""
level2_databricks_demo.py — Demo Level 2: Pipeline completo Databricks → Azure AI Foundry

Flujo:
  1. Sube ventas_bronze.csv a DBFS
  2. Ejecuta transformación Bronze→Silver vía Databricks SQL Warehouse
  3. Exporta Silver a CSV
  4. Corre el agente AI Foundry sobre los datos Silver
  5. Muestra el reporte de calidad final

Requisitos:
  - pip install azure-ai-agents azure-identity databricks-sdk python-dotenv
  - Variables: AZURE_AI_FOUNDRY_PROJECT_ENDPOINT, DATABRICKS_HOST, DATABRICKS_TOKEN
"""

import os, sys, time, json, csv, io, base64
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

# ─── CONFIG ─────────────────────────────────────────────────────────────────
AZURE_ENDPOINT  = os.environ["AZURE_AI_FOUNDRY_PROJECT_ENDPOINT"]
DB_HOST         = os.environ.get("DATABRICKS_HOST", "https://dbc-5c46f062-96ed.cloud.databricks.com")
DB_TOKEN        = os.environ.get("DATABRICKS_TOKEN")
DB_WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "7c602ce52fdb8984")

BRONZE_CSV      = Path(__file__).parent.parent / "data" / "ventas_bronze.csv"
VOLUME_PATH     = "/Volumes/main/apex_demo/raw_data/ventas_bronze.csv"
SCHEMA          = "main.apex_demo"
BRONZE_TBL      = f"{SCHEMA}.ventas_bronze"
SILVER_TBL      = f"{SCHEMA}.ventas_silver"


# ─── HELPERS ─────────────────────────────────────────────────────────────────
def db_headers():
    return {"Authorization": f"Bearer {DB_TOKEN}", "Content-Type": "application/json"}


def db_req(method, path, **kwargs):
    import requests
    url = f"{DB_HOST}{path}"
    r = getattr(requests, method)(url, headers=db_headers(), **kwargs)
    r.raise_for_status()
    return r.json()


def foundry_credential():
    from azure.identity import ClientSecretCredential, AzureCliCredential
    client_id     = os.environ.get("AZURE_CLIENT_ID")
    client_secret = os.environ.get("AZURE_CLIENT_SECRET")
    tenant_id     = os.environ.get("AZURE_TENANT_ID")
    if client_id and client_secret and tenant_id:
        print("🔑 Usando Service Principal")
        return ClientSecretCredential(tenant_id, client_id, client_secret)
    print("🔑 Usando Azure CLI")
    return AzureCliCredential()


# ─── STEP 1: SUBIR CSV A UC VOLUME ──────────────────────────────────────────
def upload_bronze_to_volume():
    """Sube el CSV Bronze a un UC Volume (DBFS root deshabilitado en CE moderno)."""
    print("\n📤 STEP 1: Creando schema + volume y subiendo ventas_bronze.csv...")
    import requests

    headers_noct = {"Authorization": f"Bearer {DB_TOKEN}"}

    # Crear schema y volume (vía SQL)
    for stmt in [
        "CREATE SCHEMA IF NOT EXISTS main.apex_demo",
        "CREATE VOLUME IF NOT EXISTS main.apex_demo.raw_data",
    ]:
        run_sql(stmt)

    # Subir CSV usando Files API (UC Volume)
    content = BRONZE_CSV.read_bytes()
    r = requests.put(
        f"{DB_HOST}/api/2.0/fs/files{VOLUME_PATH}",
        headers={"Authorization": f"Bearer {DB_TOKEN}"},
        data=content,
        params={"overwrite": "true"},
    )
    if r.status_code not in (200, 204):
        raise RuntimeError(f"Upload falló {r.status_code}: {r.text[:200]}")
    print(f"   ✅ Subido a UC Volume: {VOLUME_PATH} ({len(content)} bytes)")
    return VOLUME_PATH


# ─── STEP 2: TRANSFORMACIÓN SQL BRONZE→SILVER ───────────────────────────────
def ensure_warehouse_running(warehouse_id=DB_WAREHOUSE_ID, max_wait=300):
    """Asegura que el SQL Warehouse esté RUNNING antes de ejecutar SQL."""
    import requests
    headers = {"Authorization": f"Bearer {DB_TOKEN}"}
    r = requests.get(f"{DB_HOST}/api/2.0/sql/warehouses/{warehouse_id}", headers=headers)
    state = r.json().get("state")

    if state == "RUNNING":
        return
    if state in ("STOPPED", "STOPPING"):
        print(f"   ▶️  Arrancando SQL Warehouse ({warehouse_id})...")
        requests.post(f"{DB_HOST}/api/2.0/sql/warehouses/{warehouse_id}/start", headers=headers)

    print(f"   ⏳ Esperando warehouse RUNNING (puede tardar ~3 min en CE)...", flush=True)
    elapsed = 0
    while elapsed < max_wait:
        time.sleep(10)
        elapsed += 10
        r = requests.get(f"{DB_HOST}/api/2.0/sql/warehouses/{warehouse_id}", headers=headers)
        state = r.json().get("state")
        print(f"   {state} ({elapsed}s)...", flush=True)
        if state == "RUNNING":
            print("   ✅ Warehouse RUNNING")
            return
    raise TimeoutError(f"Warehouse no arrancó en {max_wait}s")


def run_sql(statement, warehouse_id=DB_WAREHOUSE_ID):
    """Ejecuta un SQL statement en el warehouse y espera resultado."""
    import requests
    ensure_warehouse_running(warehouse_id)

    resp = db_req("post", "/api/2.0/sql/statements", json={
        "statement": statement,
        "warehouse_id": warehouse_id,
        "wait_timeout": "60s",
        "on_wait_timeout": "CONTINUE"
    })
    stmt_id = resp["statement_id"]
    state   = resp["status"]["state"]

    # Poll si sigue corriendo
    while state in ("PENDING", "RUNNING"):
        time.sleep(3)
        resp  = db_req("get", f"/api/2.0/sql/statements/{stmt_id}")
        state = resp["status"]["state"]
        print(f"   ⏳ {state}...", flush=True)

    if state != "SUCCEEDED":
        error = resp["status"].get("error", {})
        raise RuntimeError(f"SQL falló ({state}): {error.get('message','unknown')}")

    return resp


def bronze_to_silver_pipeline():
    print("\n⚙️  STEP 2: Ejecutando pipeline Bronze → Silver en Databricks SQL...")

    # Crear tabla Bronze desde CSV en UC Volume
    print("   Cargando CSV → Bronze Delta Table...")
    run_sql(f"""
        CREATE OR REPLACE TABLE {BRONZE_TBL}
        USING CSV
        OPTIONS (
            path = '{VOLUME_PATH}',
            header = 'true',
            inferSchema = 'true'
        )
    """)

    bronze_count = run_sql(f"SELECT COUNT(*) as total FROM {BRONZE_TBL}")
    total_bronze = bronze_count["result"]["data_array"][0][0]
    print(f"   ✅ Bronze: {total_bronze} registros")

    # Transformar Bronze → Silver
    print("   Transformando Bronze → Silver...")
    run_sql(f"""
        CREATE OR REPLACE TABLE {SILVER_TBL} AS
        SELECT DISTINCT
            order_id,
            COALESCE(cliente_nombre, 'DESCONOCIDO') AS cliente_nombre,
            COALESCE(vendedor_id, 'VEN00')          AS vendedor_id,
            categoria,
            cantidad,
            precio_unitario,
            monto_total,
            fecha_venta,
            region,
            current_timestamp()                     AS _ingested_at,
            'silver'                                AS _source_layer
        FROM {BRONZE_TBL}
        WHERE monto_total > 0
          AND precio_unitario > 0
          AND monto_total <= 50000
          AND fecha_venta IS NOT NULL
          AND TRY_CAST(fecha_venta AS DATE) IS NOT NULL
    """)

    silver_count = run_sql(f"SELECT COUNT(*) as total FROM {SILVER_TBL}")
    total_silver = int(silver_count["result"]["data_array"][0][0])
    print(f"   ✅ Silver: {total_silver} registros (de {total_bronze})")
    print(f"   ✅ Descartados: {int(total_bronze) - total_silver} registros con errores")
    return total_bronze, total_silver


# ─── STEP 3: EXPORTAR SILVER A CSV ──────────────────────────────────────────
def export_silver_to_csv():
    print("\n📥 STEP 3: Exportando Silver a CSV para análisis Foundry...")
    resp = run_sql(f"""
        SELECT 
            order_id, cliente_nombre, vendedor_id, categoria,
            cantidad, precio_unitario, monto_total, fecha_venta, region
        FROM {SILVER_TBL}
        LIMIT 500
    """)

    cols   = [c["name"] for c in resp["manifest"]["schema"]["columns"]]
    rows   = resp["result"]["data_array"] or []

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(cols)
    writer.writerows(rows)
    csv_content = output.getvalue()

    silver_path = BRONZE_CSV.parent / "ventas_silver_databricks.csv"
    silver_path.write_text(csv_content)
    print(f"   ✅ Silver exportado: {silver_path.name} ({len(rows)} filas)")
    return silver_path


# ─── STEP 4: AGENTE AI FOUNDRY ANALIZA SILVER ───────────────────────────────
def run_foundry_agent(silver_csv_path: Path):
    print("\n🤖 STEP 4: Azure AI Foundry Agent analizando datos Silver...")
    from azure.ai.agents import AgentsClient
    from azure.ai.agents.models import CodeInterpreterTool, FilePurpose

    with AgentsClient(endpoint=AZURE_ENDPOINT, credential=foundry_credential()) as client:
        # Subir el CSV Silver
        with open(silver_csv_path, "rb") as f:
            file = client.files.upload_and_poll(file=f, purpose=FilePurpose.AGENTS)
        print(f"   ✅ Silver CSV subido a Foundry: {file.id}")

        # Crear agente
        tools = CodeInterpreterTool(file_ids=[file.id])
        agent = client.create_agent(
            model="gpt-4o",
            name="apex-dq-level2",
            instructions="""Eres un Data Quality Analyst para pipelines Medallion en Apex Digital M5.
Te entrego datos de la capa SILVER (ya transformados por Databricks).
Tu tarea:
1. Analiza el dataset con pandas
2. Valida que las transformaciones Bronze→Silver fueron correctas
3. Detecta cualquier problema residual de calidad
4. Calcula métricas de negocio por categoría y región
5. Genera un reporte ejecutivo en español con:
   - Score de calidad Silver
   - Top 3 categorías por ventas
   - Top 3 regiones por monto
   - Distribución de tickets promedio
   - Recomendaciones para la capa Gold
Siempre muestra el código Python que usas.""",
            tools=tools.definitions,
            tool_resources=tools.resources,
        )
        print(f"   ✅ Agente creado: {agent.id}")

        # Crear thread y correr
        thread = client.threads.create()
        client.messages.create(
            thread_id=thread.id,
            role="user",
            content=f"Analiza el dataset Silver adjunto (procesado por Databricks desde Bronze). Genera el reporte completo de calidad y métricas de negocio."
        )

        run = client.runs.create_and_process(thread_id=thread.id, agent_id=agent.id)
        print(f"   ✅ Run completado: {run.status}")

        # Obtener respuesta completa — incluye run steps (Code Interpreter outputs)
        full_report_parts = []

        # 1. Capturar todos los mensajes del assistant (puede haber varios turnos)
        messages = list(client.messages.list(thread_id=thread.id))
        for msg in reversed(messages):
            if msg.role == "assistant":
                for block in msg.content:
                    if hasattr(block, "text"):
                        full_report_parts.append(block.text.value)

        # 2. Capturar outputs de Code Interpreter en run steps
        try:
            run_steps = list(client.run_steps.list(thread_id=thread.id, run_id=run.id))
            for step in run_steps:
                if hasattr(step, "step_details"):
                    details = step.step_details
                    if hasattr(details, "tool_calls"):
                        for tc in details.tool_calls:
                            if hasattr(tc, "code_interpreter"):
                                ci = tc.code_interpreter
                                if hasattr(ci, "outputs"):
                                    for out in ci.outputs:
                                        if hasattr(out, "logs") and out.logs:
                                            full_report_parts.append(
                                                f"```\n{out.logs}\n```"
                                            )
        except Exception as e:
            print(f"   ℹ️ Run steps no disponibles: {e}")

        report = "\n\n".join(full_report_parts)
        print("\n" + "═"*60)
        print("📊 REPORTE SILVER — AZURE AI FOUNDRY + DATABRICKS")
        print("═"*60)
        print(report)
        print("═"*60)

        # Guardar reporte
        report_path = silver_csv_path.parent / "reporte_silver_level2.txt"
        report_path.write_text(report)
        print(f"\n✅ Reporte guardado: {report_path.name}")

        # Cleanup
        try:
            client.delete_agent(agent.id)
            client.files.delete(file.id)
        except Exception as e:
            print(f"   ⚠️ Cleanup: {e}")


# ─── FALLBACK: SIMULACIÓN LOCAL (pandas) ────────────────────────────────────
def run_local_bronze_to_silver():
    """
    Fallback cuando Databricks CE no tiene capacidad.
    Replica la lógica Bronze→Silver usando pandas localmente.
    """
    print("\n⚙️  STEP 2 (LOCAL FALLBACK): Simulando pipeline Bronze→Silver con pandas...")
    print("   ℹ️  Databricks CE con RESOURCE_EXHAUSTED — usando simulación local")
    try:
        import pandas as pd
        import numpy as np
    except ImportError:
        raise ImportError("pip install pandas numpy")

    df = pd.read_csv(BRONZE_CSV)
    total_bronze = len(df)
    print(f"   Bronze: {total_bronze} registros")

    df_silver = (df
        .drop_duplicates()
        .dropna(subset=["order_id"])
        .assign(
            cliente_nombre=df["cliente_nombre"].fillna("DESCONOCIDO"),
            vendedor_id=df["vendedor_id"].fillna("VEN00"),
        )
        .query("monto_total > 0 and precio_unitario > 0 and monto_total <= 50000")
        .pipe(lambda d: d[pd.to_datetime(d["fecha_venta"], errors="coerce").notna()])
    )

    total_silver = len(df_silver)
    print(f"   Silver: {total_silver} registros ({total_bronze - total_silver} descartados)")

    silver_path = BRONZE_CSV.parent / "ventas_silver_local.csv"
    df_silver.to_csv(silver_path, index=False)
    print(f"   ✅ Silver exportado: {silver_path.name}")
    return total_bronze, total_silver, silver_path


# ─── MAIN ────────────────────────────────────────────────────────────────────
def check_warehouse_available(warehouse_id=DB_WAREHOUSE_ID):
    """Retorna True si el warehouse está RUNNING o puede arrancar."""
    import requests
    try:
        r = requests.get(
            f"{DB_HOST}/api/2.0/sql/warehouses/{warehouse_id}",
            headers={"Authorization": f"Bearer {DB_TOKEN}"},
            timeout=10
        )
        health = r.json().get("health", {})
        state  = r.json().get("state", "UNKNOWN")
        if health.get("failure_reason", {}).get("parameters", {}).get(
            "databricks_error_message", ""
        ).startswith("RESOURCE_EXHAUSTED"):
            return False
        return state in ("RUNNING", "STARTING", "STOPPED")
    except Exception:
        return False


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Apex DQ Agent — Level 2 Demo")
    parser.add_argument("--local", action="store_true",
                        help="Usar modo local (pandas) sin Databricks")
    args = parser.parse_args()

    print("🚀 APEX DQ AGENT — Level 2 Demo: Databricks + Azure AI Foundry")
    print("="*60)

    use_databricks = not args.local and DB_TOKEN and check_warehouse_available()

    if use_databricks:
        print("   🔵 Modo: Databricks SQL Warehouse")
        # Step 1: Upload bronze CSV to UC Volume
        upload_bronze_to_volume()
        # Step 2: Bronze → Silver en Databricks SQL
        total_bronze, total_silver = bronze_to_silver_pipeline()
        # Step 3: Exportar Silver
        silver_path = export_silver_to_csv()
    else:
        if args.local:
            print("   🟡 Modo: Local (--local flag)")
        else:
            print("   🟡 Modo: Local fallback (Databricks CE sin capacidad disponible)")
        # Fallback local
        total_bronze, total_silver, silver_path = run_local_bronze_to_silver()

    # Step 4: AI Foundry analiza Silver (siempre)
    run_foundry_agent(silver_path)

    print("\n✅ Demo Level 2 completado!")
    mode = "Databricks SQL" if use_databricks else "Local (pandas)"
    print(f"   Procesado por: {mode}")
    print(f"   Registros: {total_bronze} Bronze → {total_silver} Silver")
    print(f"   Azure AI Foundry generó reporte de calidad Silver")


if __name__ == "__main__":
    main()
