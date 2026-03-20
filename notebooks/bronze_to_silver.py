# Databricks notebook source
# Este notebook simula el pipeline Bronze → Silver en Databricks Community Edition
# Pégalo en un notebook de Databricks celda por celda

# COMMAND ----------
# MAGIC %md
# MAGIC # Pipeline Medallion — Bronze → Silver
# MAGIC ## Apex AI Foundry Demo
# MAGIC Este notebook ingiere datos crudos (Bronze), los valida y genera la capa Silver.

# COMMAND ----------
# Celda 1: Configuración
CATALOG    = "main"       # En Community Edition usar "main" o hive_metastore
SCHEMA     = "apex_demo"
BRONZE_TBL = f"{SCHEMA}.ventas_bronze"
SILVER_TBL = f"{SCHEMA}.ventas_silver"

print(f"Tablas: {BRONZE_TBL} → {SILVER_TBL}")

# COMMAND ----------
# Celda 2: Crear schema si no existe
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
print(f"✅ Schema '{SCHEMA}' listo")

# COMMAND ----------
# Celda 3: Subir CSV a DBFS y crear tabla Bronze
# NOTA: Primero sube ventas_bronze.csv a DBFS desde la UI de Databricks:
#   Data → Add Data → Upload File → /FileStore/apex_demo/ventas_bronze.csv

from pyspark.sql import functions as F
from pyspark.sql.types import *

df_bronze_raw = (spark.read
    .option("header", "true")
    .option("inferSchema", "true")
    .csv("/FileStore/apex_demo/ventas_bronze.csv"))

print(f"Registros raw: {df_bronze_raw.count()}")
df_bronze_raw.printSchema()

# COMMAND ----------
# Celda 4: Guardar como tabla Delta Bronze (sin transformaciones)
(df_bronze_raw.write
    .format("delta")
    .mode("overwrite")
    .saveAsTable(BRONZE_TBL))

print(f"✅ Tabla Bronze creada: {BRONZE_TBL}")

# COMMAND ----------
# Celda 5: Transformaciones Bronze → Silver
from pyspark.sql.functions import (
    col, when, trim, initcap, to_date, abs as spark_abs,
    current_timestamp, lit
)

# Cargar Bronze
df = spark.table(BRONZE_TBL)

df_silver = (df
    # 1. Eliminar duplicados exactos
    .dropDuplicates()
    
    # 2. Eliminar duplicados por order_id (keep first)
    .dropDuplicates(["order_id"])
    
    # 3. Rellenar nulos en campos no críticos
    .withColumn("cliente_nombre",
        when(col("cliente_nombre").isNull(), "DESCONOCIDO")
        .otherwise(col("cliente_nombre")))
    .withColumn("vendedor_id",
        when(col("vendedor_id").isNull(), "VEN00")
        .otherwise(col("vendedor_id")))
    
    # 4. Filtrar montos negativos
    .filter(col("monto_total") > 0)
    .filter(col("precio_unitario") > 0)
    
    # 5. Cap outliers (máx $50,000 por pedido)
    .filter(col("monto_total") <= 50_000)
    
    # 6. Parsear y validar fechas (eliminar inválidas)
    .withColumn("fecha_venta", to_date(col("fecha_venta"), "yyyy-MM-dd"))
    .filter(col("fecha_venta").isNotNull())
    
    # 7. Normalizar categoría
    .withColumn("categoria", initcap(trim(col("categoria"))))
    
    # 8. Agregar metadatos de auditoría
    .withColumn("_ingested_at", current_timestamp())
    .withColumn("_source_layer", lit("silver"))
    .withColumn("_source_table", lit(BRONZE_TBL))
)

print(f"Bronze: {df.count()} filas")
print(f"Silver: {df_silver.count()} filas")
print(f"Descartados: {df.count() - df_silver.count()} registros con problemas")

# COMMAND ----------
# Celda 6: Guardar Silver
(df_silver.write
    .format("delta")
    .mode("overwrite")
    .saveAsTable(SILVER_TBL))

print(f"✅ Tabla Silver creada: {SILVER_TBL}")

# COMMAND ----------
# Celda 7: Exportar Silver a CSV para el agente AI Foundry
export_path = "/FileStore/apex_demo/ventas_silver_export"
(df_silver.drop("_ingested_at", "_source_layer", "_source_table")
    .coalesce(1)
    .write
    .option("header", "true")
    .mode("overwrite")
    .csv(export_path))

print(f"✅ Silver exportado a: {export_path}")
print("   Descarga desde: File → DBFS → FileStore → apex_demo")

# COMMAND ----------
# Celda 8: Métricas de calidad básicas (para mostrar en demo)
from pyspark.sql.functions import count, sum as spark_sum, avg, min, max

print("=== MÉTRICAS BRONZE ===")
df.select([
    F.count(F.when(F.col(c).isNull(), c)).alias(c)
    for c in df.columns
]).show()

print("\n=== DISTRIBUCIÓN POR CATEGORÍA (Silver) ===")
df_silver.groupBy("categoria").agg(
    count("*").alias("registros"),
    spark_sum("monto_total").alias("total_ventas"),
    avg("monto_total").alias("ticket_promedio")
).orderBy("total_ventas", ascending=False).show()
