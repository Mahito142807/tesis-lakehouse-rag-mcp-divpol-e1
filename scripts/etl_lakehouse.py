from datetime import datetime
from pathlib import Path
from deltalake import write_deltalake
import duckdb
import numpy as np
import pandas as pd

BASE_DIR = Path(r"C:\proyectos\tesis_rag_mcp")
RAW_DIR = BASE_DIR / "data_raw_sintetica"
BRONZE_DIR = BASE_DIR / "lakehouse" / "bronze"
SILVER_DIR = BASE_DIR / "lakehouse" / "silver"
GOLD_DIR = BASE_DIR / "lakehouse" / "gold"

for d in [BRONZE_DIR, SILVER_DIR, GOLD_DIR]:
  d.mkdir(parents=True, exist_ok=True)

ts_ingesta = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# --- 1. BRONZE ---
df_comb_raw = pd.read_csv(RAW_DIR / "combustible_46col_sintetico.csv", dtype=str)
df_patr_raw = pd.read_csv(RAW_DIR / "patrullaje_gps_sintetico.csv", dtype=str)
df_del_raw = pd.read_csv(RAW_DIR / "incidentes_delitos_sintetico.csv", dtype=str)

for df, nombre in [
    (df_comb_raw, "combustible_46col_sintetico.csv"),
    (df_patr_raw, "patrullaje_gps_sintetico.csv"),
    (df_del_raw, "incidentes_delitos_sintetico.csv"),
]:
  df["fecha_ingesta_bronze"] = ts_ingesta
  df["archivo_origen"] = nombre

write_deltalake(
    str(BRONZE_DIR / "combustible"), df_comb_raw, mode="overwrite"
)
write_deltalake(str(BRONZE_DIR / "patrullaje"), df_patr_raw, mode="overwrite")
write_deltalake(str(BRONZE_DIR / "incidentes"), df_del_raw, mode="overwrite")

# --- 2. SILVER ---
comb = df_comb_raw.copy()
for col in [
    "cantidad_galones",
    "precio_unitario_soles",
    "monto_total_soles",
    "odometro_reportado_km",
    "odometro_anterior_km",
    "recorrido_declarado_km",
    "rendimiento_km_gal",
]:
  comb[col] = pd.to_numeric(comb[col], errors="coerce").fillna(0.0)

comb["fecha_trx_dt"] = pd.to_datetime(comb["fecha_trx"], errors="coerce")
comb["comisaria_clean"] = comb["comisaria"].str.strip()
comb["placa_clean"] = comb["placa_vehiculo"].str.strip().str.upper()
comb["rendimiento_calculado"] = np.where(
    comb["cantidad_galones"] > 0,
    (comb["recorrido_declarado_km"] / comb["cantidad_galones"]).round(2),
    0.0,
)
comb["flag_anomalia_rendimiento"] = np.where(
    (comb["rendimiento_calculado"] < 10.0)
    | (comb["alerta_control"] != "NORMAL"),
    1,
    0,
)

patr = df_patr_raw.copy()
for col in [
    "km_recorridos_gps",
    "pct_cumplimiento_cuadrante",
    "microincidentes_registrados",
]:
  patr[col] = pd.to_numeric(patr[col], errors="coerce").fillna(0.0)
patr["fecha_dt"] = pd.to_datetime(patr["fecha"], errors="coerce")
patr["comisaria_clean"] = patr["comisaria"].str.strip()
patr["placa_clean"] = patr["placa_vehiculo"].str.strip().str.upper()

inc = df_del_raw.copy()
inc["fecha_hora_dt"] = pd.to_datetime(inc["fecha_hora"], errors="coerce")
inc["fecha_dt"] = pd.to_datetime(inc["fecha_hora_dt"].dt.date)
inc["comisaria_clean"] = inc["comisaria"].str.strip()
inc["victima_transportista"] = (
    pd.to_numeric(inc["victima_transportista"], errors="coerce")
    .fillna(0)
    .astype(int)
)

write_deltalake(str(SILVER_DIR / "combustible"), comb, mode="overwrite")
write_deltalake(str(SILVER_DIR / "patrullaje"), patr, mode="overwrite")
write_deltalake(str(SILVER_DIR / "incidentes"), inc, mode="overwrite")

# --- 3. GOLD (Conciliacion analitica con DuckDB) ---
con = duckdb.connect()
con.register("s_comb", comb)
con.register("s_patr", patr)
con.register("s_inc", inc)

df_gold_comisaria = con.execute("""
    WITH c AS (
        SELECT
            comisaria_clean AS comisaria,
            COUNT(*) AS total_trx_combustible,
            ROUND(SUM(cantidad_galones), 2) AS total_galones,
            ROUND(SUM(monto_total_soles), 2) AS total_soles,
            SUM(flag_anomalia_rendimiento) AS alertas_combustible
        FROM s_comb
        GROUP BY 1
    ),
    p AS (
        SELECT
            comisaria_clean AS comisaria,
            COUNT(*) AS registros_patrullaje,
            ROUND(SUM(km_recorridos_gps), 1) AS km_gps_total,
            ROUND(AVG(pct_cumplimiento_cuadrante), 1) AS cumplimiento_promedio_pct,
            SUM(microincidentes_registrados) AS microincidentes_total
        FROM s_patr
        GROUP BY 1
    ),
    i AS (
        SELECT
            comisaria_clean AS comisaria,
            COUNT(*) AS total_incidentes,
            SUM(CASE WHEN tipologia = 'Homicidio' THEN 1 ELSE 0 END) AS homicidios,
            SUM(CASE WHEN tipologia = 'Homicidio' AND arma_utilizada = 'Arma de fuego' THEN 1 ELSE 0 END) AS homicidios_arma_fuego,
            SUM(CASE WHEN tipologia = 'Homicidio' AND arma_utilizada = 'Arma de fuego' AND nacionalidad_presunto_autor = 'Venezolana' THEN 1 ELSE 0 END) AS homicidios_af_venezolana,
            SUM(victima_transportista) AS casos_extorsion_transportistas
        FROM s_inc
        GROUP BY 1
    )
    SELECT
        COALESCE(c.comisaria, p.comisaria, i.comisaria) AS comisaria,
        COALESCE(c.total_trx_combustible, 0) AS total_trx_combustible,
        COALESCE(c.total_galones, 0.0) AS total_galones,
        COALESCE(c.total_soles, 0.0) AS total_soles,
        COALESCE(c.alertas_combustible, 0) AS alertas_combustible,
        COALESCE(p.registros_patrullaje, 0) AS registros_patrullaje,
        COALESCE(p.km_gps_total, 0.0) AS km_gps_total,
        COALESCE(p.cumplimiento_promedio_pct, 0.0) AS cumplimiento_promedio_pct,
        COALESCE(p.microincidentes_total, 0) AS microincidentes_total,
        COALESCE(i.total_incidentes, 0) AS total_incidentes,
        COALESCE(i.homicidios, 0) AS homicidios,
        COALESCE(i.homicidios_arma_fuego, 0) AS homicidios_arma_fuego,
        COALESCE(i.homicidios_af_venezolana, 0) AS homicidios_af_venezolana,
        COALESCE(i.casos_extorsion_transportistas, 0) AS casos_extorsion_transportistas
    FROM c
    FULL OUTER JOIN p ON c.comisaria = p.comisaria
    FULL OUTER JOIN i ON COALESCE(c.comisaria, p.comisaria) = i.comisaria
    ORDER BY comisaria
""").df()

write_deltalake(
    str(GOLD_DIR / "resumen_operativo_comisaria"),
    df_gold_comisaria,
    mode="overwrite",
)
print(
    "Lakehouse Bronze / Silver / Gold generado correctamente. Filas Gold:",
    len(df_gold_comisaria),
)