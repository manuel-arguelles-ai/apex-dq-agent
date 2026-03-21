# Databricks notebook source
# MAGIC %md
# MAGIC # 🥈 Silver Layer — Pipeline Bronze → Silver
# MAGIC Limpieza, validación y enriquecimiento del dataset de ventas.

# COMMAND ----------

BRONZE_TBL = "apex_demo.ventas_bronze"
SILVER_TBL = "apex_demo.ventas_silver"

# COMMAND ----------

from pyspark.sql import functions as F
from pyspark.sql.functions import col, when, trim, initcap, to_date, current_timestamp, lit

df = spark.table(BRONZE_TBL)
print(f"Bronze: {df.count()} filas")

# COMMAND ----------

df_silver = (df
    # 1. Eliminar duplicados
    .dropDuplicates()
    .dropDuplicates(["order_id"])
    # 2. Rellenar nulos no críticos
    .withColumn("cliente_nombre",
        when(col("cliente_nombre").isNull(), "DESCONOCIDO").otherwise(col("cliente_nombre")))
    .withColumn("vendedor_id",
        when(col("vendedor_id").isNull(), "VEN00").otherwise(col("vendedor_id")))
    # 3. Filtrar errores críticos
    .filter(col("monto_total") > 0)
    .filter(col("precio_unitario") > 0)
    .filter(col("monto_total") <= 50000)
    # 4. Validar y parsear fechas
    .withColumn("fecha_venta", to_date(col("fecha_venta"), "yyyy-MM-dd"))
    .filter(col("fecha_venta").isNotNull())
    # 5. Normalizar texto
    .withColumn("categoria", initcap(trim(col("categoria"))))
    .withColumn("region", F.upper(trim(col("region"))))
    .withColumn("canal_venta", F.lower(trim(col("canal_venta"))))
    # 6. Flags de calidad residual
    .withColumn("_flag_cliente_desconocido",
        when(col("cliente_nombre") == "DESCONOCIDO", True).otherwise(False))
    .withColumn("_flag_vendedor_default",
        when(col("vendedor_id") == "VEN00", True).otherwise(False))
    # 7. Auditoría
    .withColumn("_processed_at", current_timestamp())
    .withColumn("_layer", lit("silver"))
    .withColumn("_source_table", lit(BRONZE_TBL))
)

n_bronze = df.count()
n_silver = df_silver.count()
print(f"Silver: {n_silver} filas | Descartados: {n_bronze - n_silver}")

# COMMAND ----------

(df_silver.write
    .format("delta")
    .mode("overwrite")
    .saveAsTable(SILVER_TBL))

print(f"✅ Tabla Silver creada: {SILVER_TBL}")

# COMMAND ----------

# MAGIC %md ## Métricas DQ

# COMMAND ----------

from pyspark.sql.functions import count, sum as spark_sum, avg

print("=== RESUMEN BRONZE ===")
df.select([F.count(F.when(F.col(c).isNull(), c)).alias(c) for c in df.columns]).show()

print("=== RESUMEN SILVER por CATEGORÍA ===")
df_silver.groupBy("categoria").agg(
    count("*").alias("registros"),
    spark_sum("monto_total").alias("total_ventas"),
    avg("monto_total").alias("ticket_promedio")
).orderBy("total_ventas", ascending=False).show()

print("=== EXPORTAR A CSV (para AI Foundry) ===")
(df_silver
    .drop("_processed_at", "_layer", "_source_table")
    .coalesce(1)
    .write.option("header","true").mode("overwrite")
    .csv("dbfs:/FileStore/apex_demo/ventas_silver_export"))
print("✅ Exportado a: dbfs:/FileStore/apex_demo/ventas_silver_export")
