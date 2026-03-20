"""
Demo del Data Quality Agent via Python SDK (azure-ai-agents).
Usa API Key directa.

Uso:
    python agent/run_demo_sdk.py
"""

import os, time
from pathlib import Path
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

from azure.ai.agents import AgentsClient
from azure.ai.agents.models import CodeInterpreterTool, FilePurpose, MessageRole
from azure.identity import AzureCliCredential

ENDPOINT = os.environ["AZURE_AI_FOUNDRY_PROJECT_ENDPOINT"]
API_KEY  = os.environ["AZURE_AI_FOUNDRY_API_KEY"]
MODEL    = os.environ.get("AZURE_OPENAI_MODEL", "gpt-4o")
CSV_PATH = Path(__file__).parent.parent / "data" / "ventas_bronze.csv"

INSTRUCTIONS = """Eres un Data Quality Analyst especializado en pipelines de datos empresariales con arquitectura Medallion (Bronze → Silver → Gold).

Cuando recibes un dataset:
1. Lo analizas con Python (pandas, numpy)
2. Detectas: nulos, duplicados, negativos, fechas inválidas, outliers (>3σ), typos en categorías
3. Calculas un score de calidad
4. Generas un reporte estructurado en español

FORMATO DEL REPORTE:
═══ REPORTE DE CALIDAD DE DATOS ═══
Score de calidad: XX% [BUENO/ACEPTABLE/CRÍTICO]
Total registros: X

PROBLEMAS CRÍTICOS (bloquean Silver):
- [descripción exacta con conteo y %]

PROBLEMAS MODERADOS:
- [descripción]

DISTRIBUCIÓN POR COLUMNA:
columna | tipo | nulos% | observación

RECOMENDACIONES:
1. [acción concreta]

Muestra siempre el código Python usado. Sé específico con números."""


def run_demo():
    print(f"\n{'='*60}")
    print("  APEX DATA QUALITY AGENT — Demo SDK")
    print(f"{'='*60}\n")

    with AgentsClient(endpoint=ENDPOINT, credential=AzureCliCredential()) as client:

        # 1. Subir el CSV
        print(f"📤 Subiendo: {CSV_PATH.name}")
        with open(CSV_PATH, "rb") as f:
            file = client.files.upload_and_poll(file=f, purpose=FilePurpose.AGENTS)
        print(f"   ✅ File ID: {file.id}")

        # 2. Crear agente con Code Interpreter + archivo
        print(f"🤖 Creando agente con Code Interpreter...")
        tools = CodeInterpreterTool(file_ids=[file.id])
        agent = client.create_agent(
            model=MODEL,
            name="apex-dq-demo",
            instructions=INSTRUCTIONS,
            tools=tools.definitions,
            tool_resources=tools.resources,
        )
        print(f"   ✅ Agent ID: {agent.id}")

        # 3. Crear thread
        thread = client.threads.create()
        print(f"   ✅ Thread: {thread.id}\n")

        # 4. Primera pregunta — análisis completo
        pregunta = "Analiza el dataset adjunto y dame el reporte completo de calidad de datos. Incluye el código Python que usaste."
        print(f"❓ {pregunta}\n")

        client.messages.create(
            thread_id=thread.id,
            role=MessageRole.USER,
            content=pregunta,
        )

        # 5. Ejecutar
        print("⏳ Procesando (puede tomar 30-60 segundos)...")
        run = client.runs.create_and_process(thread_id=thread.id, agent_id=agent.id)

        if run.status == "failed":
            print(f"❌ Error: {run.last_error}")
        else:
            msgs = client.messages.list(thread_id=thread.id)
            for msg in msgs:
                if msg.role == MessageRole.AGENT:
                    for block in msg.content:
                        if hasattr(block, "text"):
                            print(f"\n{'─'*60}")
                            print(block.text.value)
                            print(f"{'─'*60}")
                    break

        # 6. Limpieza
        client.delete_agent(agent.id)
        client.files.delete(file.id)
        print("\n✅ Agente y archivo eliminados.")


if __name__ == "__main__":
    run_demo()
