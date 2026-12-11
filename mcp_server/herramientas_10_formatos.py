from pathlib import Path
import duckdb
import pandas as pd

RUTA_BASE = Path(__file__).resolve().parent.parent
RUTA_LAKE = RUTA_BASE / "lakehouse"


def _leer_parquet(subruta: str) -> pd.DataFrame:
    ruta = RUTA_LAKE / subruta
    if not ruta.exists():
        return pd.DataFrame()
    return pd.read_parquet(ruta)


def obtener_resumen_10_formatos(comisaria: str | None = None) -> pd.DataFrame:
    """Devuelve el consolidado Gold de operativos, puestos fijos, homicidios, bandas e incautaciones."""
    df = _leer_parquet("gold/gold_resumen_10_formatos_sjl.parquet")
    if df.empty or not comisaria or comisaria == "TODAS":
        return df
    return df[df["comisaria_unidad"].str.contains(comisaria, case=False, na=False)]


def consultar_incautaciones_10f(comisaria: str | None = None, categoria: str | None = None) -> dict:
    """Analiza dinero, explosivos/granadas y celulares incautados en DIVPOL Este 1 - SJL."""
    df = _leer_parquet("silver/silver_incautaciones_10f.parquet")
    if df.empty:
        return {"mensaje": "No hay datos de incautaciones cargados.", "registros": []}

    if comisaria and comisaria != "TODAS":
        df = df[df["comisaria_unidad"].str.contains(comisaria, case=False, na=False)]
    if categoria and categoria != "TODAS":
        df = df[df["categoria_incautacion"].str.upper() == categoria.upper()]

    con = duckdb.connect()
    con.register("v_inc", df)
    resumen = con.execute("""
        SELECT
            categoria_incautacion,
            COUNT(*) AS eventos,
            SUM(COALESCE(cantidad_items, 1)) AS total_items,
            ROUND(SUM(COALESCE(monto_soles, 0.0)), 2) AS total_soles,
            ROUND(SUM(COALESCE(monto_dolares, 0.0)), 2) AS total_dolares
        FROM v_inc
        GROUP BY 1
        ORDER BY total_items DESC
    """).df()

    return {
        "resumen": resumen.to_dict(orient="records"),
        "muestra": df.head(15).fillna("").to_dict(orient="records"),
    }


def consultar_bandas_y_homicidios_10f(comisaria: str | None = None) -> dict:
    """Cruza bandas desarticuladas (incluyendo modalidad gota a gota) y homicidios por comisaría."""
    df_b = _leer_parquet("silver/silver_bandas_10f.parquet")
    df_h = _leer_parquet("silver/silver_homicidios_10f.parquet")

    if comisaria and comisaria != "TODAS":
        if not df_b.empty:
            df_b = df_b[df_b["comisaria_unidad"].str.contains(comisaria, case=False, na=False)]
        if not df_h.empty:
            df_h = df_h[df_h["comisaria_unidad"].str.contains(comisaria, case=False, na=False)]

    return {
        "bandas": df_b.fillna("").to_dict(orient="records") if not df_b.empty else [],
        "homicidios": df_h.fillna("").to_dict(orient="records") if not df_h.empty else [],
    }


def consultar_puestos_fijos_10f(comisaria: str | None = None) -> pd.DataFrame:
    """Lista los puestos fijos por turno (mañana/tarde) y empresas de transporte cubiertas."""
    df = _leer_parquet("silver/silver_puestos_fijos_10f.parquet")
    if df.empty or not comisaria or comisaria == "TODAS":
        return df
    return df[df["comisaria_unidad"].str.contains(comisaria, case=False, na=False)]