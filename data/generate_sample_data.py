"""
Genera datos de muestra con problemas de calidad intencionales
para el demo del Data Quality Agent en AI Foundry.

Simula datos de ventas de una empresa como Apex.
"""
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import random
import os

random.seed(42)
np.random.seed(42)

# ─────────────────────────────────────────────
# BRONZE — datos crudos con errores intencionales
# ─────────────────────────────────────────────
def generate_bronze():
    n = 200
    base_date = datetime(2024, 1, 1)

    data = {
        "order_id": list(range(1001, 1001 + n)),
        "cliente_id": [f"CLI{random.randint(1,50):03d}" for _ in range(n)],
        "cliente_nombre": [random.choice([
            "Lima Trading SA", "Cusco Corp", "Arequipa Distribuidores",
            "Puno Retail", "Ica Supply Co", "Trujillo Mayorista"
        ]) for _ in range(n)],
        "producto": [random.choice([
            "Laptop Dell", "Mouse Logitech", "Teclado HP",
            "Monitor LG", "Headset Jabra", "Webcam Logitech"
        ]) for _ in range(n)],
        "categoria": [random.choice(["Hardware", "Periféricos", "Accesorios"]) for _ in range(n)],
        "cantidad": [random.randint(1, 50) for _ in range(n)],
        "precio_unitario": [round(random.uniform(20, 1500), 2) for _ in range(n)],
        "monto_total": None,  # se calcula abajo
        "fecha_venta": [(base_date + timedelta(days=random.randint(0, 90))).strftime("%Y-%m-%d") for _ in range(n)],
        "region": [random.choice(["Norte", "Sur", "Centro", "Oriente"]) for _ in range(n)],
        "vendedor_id": [f"VEN{random.randint(1,10):02d}" for _ in range(n)],
        "canal": [random.choice(["Online", "Presencial", "Teléfono"]) for _ in range(n)],
    }

    df = pd.DataFrame(data)
    df["monto_total"] = df["cantidad"] * df["precio_unitario"]

    # ── Inyectar errores intencionales ──

    # 1. Valores nulos (5% en campos críticos)
    null_idx = random.sample(range(n), 10)
    df.loc[null_idx[:5], "cliente_nombre"] = None
    df.loc[null_idx[5:], "vendedor_id"] = None

    # 2. Duplicados exactos (3 registros)
    dup_rows = df.iloc[[10, 25, 40]].copy()
    df = pd.concat([df, dup_rows], ignore_index=True)

    # 3. Montos negativos (errores de captura)
    df.loc[[5, 15, 30], "monto_total"] = [-500.0, -120.5, -999.99]
    df.loc[[5, 15, 30], "precio_unitario"] = [-50.0, -12.05, -99.99]

    # 4. Outliers extremos
    df.loc[[2, 88], "monto_total"] = [9_999_999.99, 8_500_000.00]

    # 5. Fechas inválidas
    df.loc[[7, 33], "fecha_venta"] = ["2024-13-01", "2024-02-30"]

    # 6. Categoría con typos
    df.loc[[12, 45, 67], "categoria"] = ["Hardwre", "Perifericos", "HARDWARE"]

    # 7. order_id duplicado (distinto contenido)
    df.loc[len(df)-1, "order_id"] = df.loc[0, "order_id"]

    df.to_csv(os.path.join(os.path.dirname(__file__), "ventas_bronze.csv"), index=False)
    print(f"✅ ventas_bronze.csv generado — {len(df)} filas, {len(df.columns)} columnas")
    print(f"   Errores inyectados: nulos, duplicados, negativos, outliers, fechas inválidas, typos")
    return df


# ─────────────────────────────────────────────
# SILVER — datos limpios (referencia para comparar)
# ─────────────────────────────────────────────
def generate_silver(df_bronze: pd.DataFrame):
    df = df_bronze.copy()

    # Limpiar nulos
    df["cliente_nombre"].fillna("DESCONOCIDO", inplace=True)
    df["vendedor_id"].fillna("VEN00", inplace=True)

    # Eliminar duplicados
    df.drop_duplicates(subset=["order_id"], keep="first", inplace=True)
    df.drop_duplicates(inplace=True)

    # Eliminar montos negativos
    df = df[df["monto_total"] > 0]
    df = df[df["precio_unitario"] > 0]

    # Cap outliers (máximo razonable: $50,000)
    df = df[df["monto_total"] <= 50_000]

    # Corregir fechas inválidas → drop
    df["fecha_venta"] = pd.to_datetime(df["fecha_venta"], errors="coerce")
    df.dropna(subset=["fecha_venta"], inplace=True)
    df["fecha_venta"] = df["fecha_venta"].dt.strftime("%Y-%m-%d")

    # Normalizar categoría
    df["categoria"] = df["categoria"].str.strip().str.title()
    df["categoria"] = df["categoria"].replace({
        "Hardwre": "Hardware",
        "Perifericos": "Periféricos",
    })

    df.to_csv(os.path.join(os.path.dirname(__file__), "ventas_silver.csv"), index=False)
    print(f"✅ ventas_silver.csv generado — {len(df)} filas")
    return df


if __name__ == "__main__":
    df_bronze = generate_bronze()
    df_silver = generate_silver(df_bronze)
    print(f"\n📊 Resumen:")
    print(f"   Bronze: {len(df_bronze)} filas")
    print(f"   Silver: {len(df_silver)} filas")
    print(f"   Registros descartados: {len(df_bronze) - len(df_silver)}")
