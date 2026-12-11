from pathlib import Path
import duckdb
import pandas as pd

try:
    from deltalake import write_deltalake
    HAS_DELTALAKE = True
except ImportError:
    HAS_DELTALAKE = False

RUTA_BASE = Path(__file__).resolve().parent.parent
RUTA_RAW = RUTA_BASE / "data_raw_sintetica"
RUTA_LAKE = RUTA_BASE / "lakehouse"

ARCHIVOS_10 = {
    "operativos": "02_operativos_realizados_sintetico.csv",
    "detenidos_flagrancia": "03_detenidos_flagrancia_sintetico.csv",
    "detenidos_requisitoriados": "04_detenidos_requisitoriados_sintetico.csv",
    "retenidos_menores": "05_retenidos_menores_sintetico.csv",
    "bandas_criminales": "07_bandas_criminales_sintetico.csv",
    "incautacion_dinero": "11_incautacion_dinero_sintetico.csv",
    "incautacion_explosivos": "12_incautacion_explosivos_sintetico.csv",
    "incautacion_celulares": "13_incautacion_celulares_sintetico.csv",
    "homicidios": "14_homicidios_sintetico.csv",
    "puestos_fijos": "anexo10_puestos_fijos_sintetico.csv",
}


def _guardar_tabla(df: pd.DataFrame, carpeta_destino: Path, nombre_tabla: str) -> None:
    carpeta_destino.mkdir(parents=True, exist_ok=True)
    pq_path = carpeta_destino / f"{nombre_tabla}.parquet"
    df.to_parquet(pq_path, index=False)
    if HAS_DELTALAKE:
        delta_path = carpeta_destino / f"{nombre_tabla}_delta"
        write_deltalake(str(delta_path), df, mode="overwrite")


def ejecutar_etl_10_formatos() -> None:
    bronze_dir = RUTA_LAKE / "bronze"
    silver_dir = RUTA_LAKE / "silver"
    gold_dir = RUTA_LAKE / "gold"

    dfs_bronze: dict[str, pd.DataFrame] = {}
    for clave, nombre_csv in ARCHIVOS_10.items():
        ruta_csv = RUTA_RAW / nombre_csv
        if not ruta_csv.exists():
            continue
        df = pd.read_csv(ruta_csv, encoding="utf-8-sig")
        df["fuente_formato"] = clave
        dfs_bronze[clave] = df
        _guardar_tabla(df, bronze_dir, f"fmt_{clave}")

    # Silver normalizado por eje operativo
    df_op = dfs_bronze.get("operativos", pd.DataFrame()).copy()
    if not df_op.empty:
        df_op["fecha_evento"] = pd.to_datetime(df_op["fecha_evento"], errors="coerce")
        df_op["total_detenidos_op"] = (
            pd.to_numeric(df_op.get("detenidos_varones", 0), errors="coerce").fillna(0)
            + pd.to_numeric(df_op.get("detenidos_mujeres", 0), errors="coerce").fillna(0)
        )
        _guardar_tabla(df_op, silver_dir, "silver_operativos_10f")

    df_pf = dfs_bronze.get("puestos_fijos", pd.DataFrame()).copy()
    if not df_pf.empty:
        _guardar_tabla(df_pf, silver_dir, "silver_puestos_fijos_10f")

    df_hom = dfs_bronze.get("homicidios", pd.DataFrame()).copy()
    if not df_hom.empty:
        df_hom["fecha_evento"] = pd.to_datetime(df_hom["fecha_evento"], errors="coerce")
        _guardar_tabla(df_hom, silver_dir, "silver_homicidios_10f")

    df_bandas = dfs_bronze.get("bandas_criminales", pd.DataFrame()).copy()
    if not df_bandas.empty:
        df_bandas["fecha_evento"] = pd.to_datetime(df_bandas["fecha_evento"], errors="coerce")
        _guardar_tabla(df_bandas, silver_dir, "silver_bandas_10f")

    # Consolidado de incautaciones (dinero + explosivos + celulares)
    inc_partes = []
    df_din = dfs_bronze.get("incautacion_dinero", pd.DataFrame()).copy()
    if not df_din.empty:
        df_din["fecha_evento"] = pd.to_datetime(df_din["fecha_evento"], errors="coerce")
        df_din["categoria_incautacion"] = "DINERO"
        df_din["cantidad_items"] = 1
        inc_partes.append(df_din)

    df_exp = dfs_bronze.get("incautacion_explosivos", pd.DataFrame()).copy()
    if not df_exp.empty:
        df_exp["fecha_evento"] = pd.to_datetime(df_exp["fecha_evento"], errors="coerce")
        df_exp["categoria_incautacion"] = "EXPLOSIVOS_GRANADAS"
        df_exp["cantidad_items"] = pd.to_numeric(df_exp.get("cantidad", 1), errors="coerce").fillna(1)
        inc_partes.append(df_exp)

    df_cel = dfs_bronze.get("incautacion_celulares", pd.DataFrame()).copy()
    if not df_cel.empty:
        df_cel["fecha_evento"] = pd.to_datetime(df_cel["fecha_evento"], errors="coerce")
        df_cel["categoria_incautacion"] = "CELULARES"
        df_cel["cantidad_items"] = 1
        inc_partes.append(df_cel)

    if inc_partes:
        df_inc = pd.concat(inc_partes, ignore_index=True)
        _guardar_tabla(df_inc, silver_dir, "silver_incautaciones_10f")
    else:
        df_inc = pd.DataFrame()

    # Gold: resumen operativo por comisaría en DIVPOL Este 1 - SJL vía DuckDB
    con = duckdb.connect()
    if not df_op.empty:
        con.register("v_op", df_op)
    if not df_hom.empty:
        con.register("v_hom", df_hom)
    if not df_bandas.empty:
        con.register("v_bandas", df_bandas)
    if not df_inc.empty:
        con.register("v_inc", df_inc)
    if not df_pf.empty:
        con.register("v_pf", df_pf)

    resumen = con.execute("""
        WITH comisarias AS (
            SELECT DISTINCT comisaria_unidad FROM v_op
            UNION
            SELECT DISTINCT comisaria_unidad FROM v_hom
            UNION
            SELECT DISTINCT comisaria_unidad FROM v_pf
        )
        SELECT
            c.comisaria_unidad,
            COALESCE(op.total_operativos, 0) AS total_operativos,
            COALESCE(op.detenidos_en_op, 0) AS detenidos_en_op,
            COALESCE(pf.total_puestos_fijos, 0) AS total_puestos_fijos,
            COALESCE(hom.total_homicidios, 0) AS total_homicidios,
            COALESCE(b.registros_bandas, 0) AS registros_bandas,
            COALESCE(inc.total_incautaciones_items, 0) AS total_incautaciones_items,
            COALESCE(inc.total_soles, 0.0) AS total_soles_incautados
        FROM comisarias c
        LEFT JOIN (
            SELECT comisaria_unidad, COUNT(*) AS total_operativos, SUM(total_detenidos_op) AS detenidos_en_op
            FROM v_op GROUP BY 1
        ) op ON c.comisaria_unidad = op.comisaria_unidad
        LEFT JOIN (
            SELECT comisaria_unidad, COUNT(*) AS total_puestos_fijos
            FROM v_pf GROUP BY 1
        ) pf ON c.comisaria_unidad = pf.comisaria_unidad
        LEFT JOIN (
            SELECT comisaria_unidad, COUNT(*) AS total_homicidios
            FROM v_hom GROUP BY 1
        ) hom ON c.comisaria_unidad = hom.comisaria_unidad
        LEFT JOIN (
            SELECT comisaria_unidad, COUNT(*) AS registros_bandas
            FROM v_bandas GROUP BY 1
        ) b ON c.comisaria_unidad = b.comisaria_unidad
        LEFT JOIN (
            SELECT
                comisaria_unidad,
                SUM(cantidad_items) AS total_incautaciones_items,
                SUM(COALESCE(monto_soles, 0.0)) AS total_soles
            FROM v_inc GROUP BY 1
        ) inc ON c.comisaria_unidad = inc.comisaria_unidad
        ORDER BY c.comisaria_unidad
    """).df()

    _guardar_tabla(resumen, gold_dir, "gold_resumen_10_formatos_sjl")
    print(f"ETL 10 formatos completado. Comisarías resumidas: {len(resumen)}")
    print(resumen.to_string(index=False))


if __name__ == "__main__":
    ejecutar_etl_10_formatos()