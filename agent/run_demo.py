"""
Script principal del demo — Data Quality Agent.
Sube el CSV a AI Foundry y hace preguntas al agente.

Uso:
    python run_demo.py --file ../data/ventas_bronze.csv
    python run_demo.py --file ../data/ventas_bronze.csv --interactive
"""

import os
import time
import argparse
from pathlib import Path
from azure.ai.projects import AIProjectClient
from azure.ai.agents.models import (
    MessageAttachment,
    CodeInterpreterTool,
    AgentEventHandler,
)
from azure.identity import DefaultAzureCredential

# ── Config desde .env ──
ENDPOINT = os.environ.get("AZURE_AI_FOUNDRY_PROJECT_ENDPOINT")
AGENT_ID = os.environ.get("AGENT_ID")
MODEL    = os.environ.get("AZURE_OPENAI_MODEL", "gpt-4o")

# Preguntas predefinidas para el demo
DEMO_QUESTIONS = [
    "Analiza este dataset de ventas y dame el reporte completo de calidad de datos.",
    "¿Cuáles son los registros que NO deberían pasar a la capa Silver y por qué?",
    "Dame las métricas de calidad por columna en formato tabla.",
    "¿Qué porcentaje del dataset está listo para producción sin modificaciones?",
]


def wait_for_run(client, thread_id: str, run_id: str, timeout: int = 120):
    """Espera a que el run termine y retorna el status."""
    start = time.time()
    while time.time() - start < timeout:
        run = client.agents.get_run(thread_id=thread_id, run_id=run_id)
        if run.status in ("completed", "failed", "cancelled", "expired"):
            return run
        print(f"   ⏳ {run.status}...", end="\r")
        time.sleep(2)
    raise TimeoutError("Run no completó en el tiempo esperado")


def get_last_message(client, thread_id: str) -> str:
    """Obtiene el último mensaje del asistente."""
    messages = client.agents.list_messages(thread_id=thread_id)
    for msg in messages.data:
        if msg.role == "assistant":
            for block in msg.content:
                if hasattr(block, "text"):
                    return block.text.value
    return "(sin respuesta)"


def run_demo(csv_path: str, interactive: bool = False):
    if not ENDPOINT:
        raise ValueError("❌ Falta AZURE_AI_FOUNDRY_PROJECT_ENDPOINT")
    if not AGENT_ID:
        raise ValueError("❌ Falta AGENT_ID — ejecuta primero agent_setup.py")

    print(f"\n{'='*60}")
    print("  APEX DATA QUALITY AGENT — Demo")
    print(f"{'='*60}\n")

    client = AIProjectClient(
        endpoint=ENDPOINT,
        credential=DefaultAzureCredential()
    )

    # 1. Subir el CSV como file
    print(f"📤 Subiendo dataset: {csv_path}")
    with open(csv_path, "rb") as f:
        uploaded_file = client.agents.upload_file_and_poll(
            file=f,
            purpose="assistants"
        )
    print(f"   ✅ File ID: {uploaded_file.id}")

    # 2. Crear thread
    thread = client.agents.create_thread()
    print(f"   ✅ Thread: {thread.id}\n")

    questions = DEMO_QUESTIONS if not interactive else []

    if interactive:
        print("💬 Modo interactivo — escribe tus preguntas (q para salir)\n")

    while True:
        # Obtener pregunta
        if interactive:
            question = input("Tu pregunta: ").strip()
            if question.lower() in ("q", "quit", "exit", "salir"):
                break
            if not question:
                continue
        else:
            if not questions:
                break
            question = questions.pop(0)
            print(f"❓ Pregunta: {question}")

        # 3. Enviar mensaje con adjunto (solo en primera pregunta)
        attachment = None
        if uploaded_file and question == DEMO_QUESTIONS[0] if not interactive else False:
            attachment = MessageAttachment(
                file_id=uploaded_file.id,
                tools=CodeInterpreterTool().definitions
            )

        # Para la primera pregunta siempre adjuntamos el archivo
        msg_kwargs = {
            "thread_id": thread.id,
            "role": "user",
            "content": question,
        }
        if uploaded_file:
            msg_kwargs["attachments"] = [
                MessageAttachment(
                    file_id=uploaded_file.id,
                    tools=CodeInterpreterTool().definitions
                )
            ]
            uploaded_file = None  # solo adjuntar una vez

        client.agents.create_message(**msg_kwargs)

        # 4. Ejecutar
        run = client.agents.create_run(
            thread_id=thread.id,
            agent_id=AGENT_ID
        )

        print("   🔄 Procesando", end="")
        completed_run = wait_for_run(client, thread.id, run.id)

        if completed_run.status == "failed":
            print(f"\n   ❌ Error: {completed_run.last_error}")
            continue

        # 5. Mostrar respuesta
        response = get_last_message(client, thread.id)
        print(f"\n{'─'*60}")
        print(response)
        print(f"{'─'*60}\n")

        if not interactive and questions:
            time.sleep(1)

    print("\n✅ Demo completado")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Data Quality Agent Demo")
    parser.add_argument("--file", default="../data/ventas_bronze.csv",
                        help="Ruta al CSV a analizar")
    parser.add_argument("--interactive", action="store_true",
                        help="Modo interactivo (preguntas libres)")
    args = parser.parse_args()

    csv_path = Path(args.file).resolve()
    if not csv_path.exists():
        print(f"❌ No se encontró el archivo: {csv_path}")
        print("   Ejecuta primero: python data/generate_sample_data.py")
        exit(1)

    run_demo(str(csv_path), args.interactive)
