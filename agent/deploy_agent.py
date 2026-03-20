"""
deploy_agent.py — Despliega o actualiza el Data Quality Agent en Azure AI Foundry.
Lee la config desde agent_config.yaml y las instrucciones desde instructions.md.

Uso local:
    python agent/deploy_agent.py

Uso en CI/CD (GitHub Actions):
    AZURE_CLIENT_ID=... AZURE_CLIENT_SECRET=... AZURE_TENANT_ID=... python agent/deploy_agent.py
"""

import os, yaml
from pathlib import Path
from dotenv import load_dotenv
from azure.ai.agents import AgentsClient
from azure.ai.agents.models import CodeInterpreterTool
from azure.identity import DefaultAzureCredential, AzureCliCredential, ChainedTokenCredential

load_dotenv(Path(__file__).parent.parent / ".env")

ENDPOINT     = os.environ["AZURE_AI_FOUNDRY_PROJECT_ENDPOINT"]
CONFIG_PATH  = Path(__file__).parent / "agent_config.yaml"
INST_PATH    = Path(__file__).parent / "instructions.md"

def get_credential():
    """Encadena credenciales: Service Principal → Azure CLI → Default"""
    try:
        from azure.identity import ClientSecretCredential
        client_id     = os.environ.get("AZURE_CLIENT_ID")
        client_secret = os.environ.get("AZURE_CLIENT_SECRET")
        tenant_id     = os.environ.get("AZURE_TENANT_ID")
        if client_id and client_secret and tenant_id:
            print("🔑 Usando Service Principal (CI/CD)")
            return ClientSecretCredential(tenant_id, client_id, client_secret)
    except Exception:
        pass
    try:
        cred = AzureCliCredential()
        cred.get_token("https://cognitiveservices.azure.com/.default")
        print("🔑 Usando Azure CLI credential")
        return cred
    except Exception:
        pass
    print("🔑 Usando DefaultAzureCredential")
    return DefaultAzureCredential()

def deploy():
    config = yaml.safe_load(CONFIG_PATH.read_text())
    defn   = config["definition"]

    # Las instrucciones detalladas viven en instructions.md
    instructions = INST_PATH.read_text()

    model   = defn.get("model", "gpt-4o")
    name    = config.get("name", "data-quality-agent")
    version = config.get("version", "1")
    desc    = config.get("description", "")

    print(f"\n🚀 Desplegando agente: {name} v{version}")
    print(f"   Modelo:   {model}")
    print(f"   Endpoint: {ENDPOINT}\n")

    tools = CodeInterpreterTool()

    with AgentsClient(endpoint=ENDPOINT, credential=get_credential()) as client:
        # Verificar si ya existe el agente
        existing = None
        for agent in client.list_agents():
            if agent.name == name:
                existing = agent
                break

        if existing:
            updated = client.update_agent(
                agent_id=existing.id,
                model=model,
                name=name,
                instructions=instructions,
                description=desc,
                tools=tools.definitions,
                tool_resources=tools.resources,
            )
            print(f"✅ Agente actualizado: {updated.id}")
            return updated.id
        else:
            created = client.create_agent(
                model=model,
                name=name,
                instructions=instructions,
                description=desc,
                tools=tools.definitions,
                tool_resources=tools.resources,
            )
            print(f"✅ Agente creado: {created.id}")
            return created.id

if __name__ == "__main__":
    deploy()
