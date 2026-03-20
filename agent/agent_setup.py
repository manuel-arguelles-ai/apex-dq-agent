"""
Configura el Data Quality Agent en Azure AI Foundry.
Ejecutar UNA SOLA VEZ para crear el agente.

Requisitos:
    pip install azure-ai-projects azure-identity
    
Variables de entorno:
    AZURE_AI_FOUNDRY_PROJECT_ENDPOINT — endpoint del proyecto AI Foundry
"""

import os
from pathlib import Path
from azure.ai.projects import AIProjectClient
from azure.ai.agents.models import CodeInterpreterTool
from azure.identity import DefaultAzureCredential

# ── Config ──
ENDPOINT = os.environ.get("AZURE_AI_FOUNDRY_PROJECT_ENDPOINT")
MODEL    = os.environ.get("AZURE_OPENAI_MODEL", "gpt-4o")
AGENT_NAME = "apex-data-quality-agent"

# Cargar instrucciones desde archivo
INSTRUCTIONS_PATH = Path(__file__).parent / "instructions.md"
with open(INSTRUCTIONS_PATH) as f:
    SYSTEM_PROMPT = f.read()


def create_agent():
    if not ENDPOINT:
        raise ValueError("❌ Falta AZURE_AI_FOUNDRY_PROJECT_ENDPOINT en variables de entorno")

    print(f"🔌 Conectando a AI Foundry: {ENDPOINT}")
    client = AIProjectClient(
        endpoint=ENDPOINT,
        credential=DefaultAzureCredential()
    )

    print(f"🤖 Creando agente '{AGENT_NAME}' con modelo {MODEL}...")
    agent = client.agents.create_agent(
        model=MODEL,
        name=AGENT_NAME,
        instructions=SYSTEM_PROMPT,
        tools=CodeInterpreterTool().definitions,
        # temperature=0.2,  # más determinístico para análisis de datos
    )

    print(f"✅ Agente creado exitosamente")
    print(f"   ID: {agent.id}")
    print(f"   Nombre: {agent.name}")
    print(f"\n💾 Guarda este ID en tu .env:")
    print(f"   AGENT_ID={agent.id}")

    return agent


if __name__ == "__main__":
    create_agent()
