# Databricks notebook source
# MAGIC %md
# MAGIC # 🥉 Bronze Layer — Ingesta ventas_bronze
# MAGIC Ingesta de datos raw desde DBFS hacia Delta Lake.

# COMMAND ----------

SCHEMA     = "apex_demo"
BRONZE_TBL = "apex_demo.ventas_bronze"

spark.sql(f"CREATE SCHEMA IF NOT EXISTS {SCHEMA}")
print(f"✅ Schema '{SCHEMA}' listo")

# COMMAND ----------

from pyspark.sql import functions as F

df = (spark.read
    .option("header", "true")
    .option("inferSchema", "true")
    .csv("dbfs:/FileStore/apex_demo/ventas_bronze.csv"))

print(f"Registros raw: {df.count()}")
df.printSchema()

# COMMAND ----------

(df.withColumn("_ingested_at", F.current_timestamp())
   .withColumn("_source", F.lit("ventas_bronze.csv"))
   .write
   .format("delta")
   .mode("overwrite")
   .saveAsTable(BRONZE_TBL))

print(f"✅ Tabla Bronze lista: {BRONZE_TBL} ({df.count()} filas)")
