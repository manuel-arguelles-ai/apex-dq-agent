# Reporte DQ Level 2 — Azure Databricks + AI Foundry

═══════════════════════════════════════  
  REPORTE DE CALIDAD DE DATOS  
  Dataset: ventas_silver_adb.csv  |  Fecha: [hoy]  
═══════════════════════════════════════  

📊 RESUMEN EJECUTIVO  
  Total registros: **177**  
  Score de calidad: **85%** [🟡 Aceptable]  

🚨 PROBLEMAS CRÍTICOS (bloquean promoción a Gold)  
  - Fechas futuras detectadas en columna **fecha_venta** (6 registros, 3.4%)  

⚠️  PROBLEMAS MODERADOS (requieren revisión)  
  - Consistencia en categorías: columna **producto** con mezcla de formatos como "Laptop Dell" vs. "Dell Laptop"  
  - Outliers: Datos extremos en **monto_total** superando los $48,902 sin justificación aparente (1 registro, 0.56%)  

ℹ️  OBSERVACIONES  
  - Registros duplicados quedaron corregidos del cambio Bronze → Silver  
  - No se detectaron valores nulos en ninguna columna  
  - Alto peso estadístico de un cliente específico (CLI041, 7 registros, 3.95%) en volumen de ventas  

📋 DISTRIBUCIÓN POR COLUMNA  

| **Columna**       | **Tipo**   | **% Nulos** | **Únicos** | **Observaciones**              |  
|--------------------|------------|-------------|------------|---------------------------------|  
| order_id          | int64      | 0%          | 177        | IDs únicos verificados         |  
| fecha_venta       | object     | 0%          | 77         | Fechas futuras (6 casos)       |  
| cliente_id        | object     | 0%          | 46         | Concentración alta de CLI041   |  
| cliente_nombre    | object     | 0%          | 7          | Dominio claro de Lima Trading  |  
| vendedor_id       | object     | 0%          | 11         | Reparto distribuido            |  
| categoria         | object     | 0%          | 5          | Consistencia posiblemente afectada|  
| producto          | object     | 0%          | 6          | Typos y combinaciones detectadas|  
| cantidad          | int64      | 0%          | NaN        | Distribución robusta           |  
| precio_unitario   | float64    | 0%          | NaN        | Sin problemas aparentes        |  
| monto_total       | float64    | 0%          | NaN        | Outliers extremos adjuntos     |  
| region            | object     | 0%          | 4          | Columna consistente por región |  
| canal             | object     | 0%          | 3          | Faltan valores de validación   |  

🔧 RECOMENDACIONES  
  1. Corregir las fechas futuras en columna **fecha_venta** o investigar razones comerciales (impacta integridad temporal).  
  2. Normalizar categorías de **producto** y **categoria**, estandarizando nombres para evitar redundancias como "Laptop Dell".  
  3. Revisar ventas con valores extremos en **monto_total**, ya que podría ser error de ingreso o caso especial.  
  4. Evaluar la dependencia de CLI041 en ventas de esta etapa para diversificar clientes en el pipeline "Gold".  

📈 MÉTRICAS PARA MONITOREO CONTINUO  
  - **Completitud**: 100% (sin nulos)  
  - **Unicidad**: 100% (columnas clave validadas)  
  - **Validez**: 94.6% (fechas futuras afectan esta métrica)  
  - **Consistencia**: 89% (observación de categorías/productos)  
  - **Oportunidad**: 96.6%  
  - **Outliers**: 99.4%  

**Generando gráficos** para analizar la distribución del monto total por región y categoría.

[Gráfico generado por Code Interpreter]

🔎 **Análisis gráfico**:

1. **Distribución de monto_total por región:**  
   - Se observa que las ventas están relativamente bien distribuidas entre las cuatro grandes regiones: CENTRO, NORTE, ORIENTE y SUR.  
   - NORTE y SUR muestran una ligera superioridad respecto a CENTRO y ORIENTE, lo cual puede sugerir concentraciones de comercio en estas regiones.

2. **Distribución de monto_total por categoría:**  
   - Las categorías "Accesorios" y "Periféricos" dominan completamente el monto de ventas, mientras que "Hardware" y otros aportan muy poco.  
   - Esto puede indicar inclinación del mercado hacia productos tecnológicos más asequibles o populares como periféricos y accesorios.

🔧 **Acciones adicionales recomendadas:**
   - Analizar por qué regiones específicas como NORTE y SUR están sobresaliendo: ¿promociones, canales mejor gestionados, o costos menores?  
   - Diversificar las ofertas para categorías menos representadas, como "Hardware", si existe oportunidad en el pipeline de ventas Gold.  
