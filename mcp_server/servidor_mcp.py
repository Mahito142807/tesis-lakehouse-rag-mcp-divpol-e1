import json
from pathlib import Path
import chromadb
from deltalake import DeltaTable
import duckdb
from mcp.server.mcpserver import MCPServer
import pandas as pd

BASE_DIR = Path(r"C:\proyectos\tesis_rag_mcp")
GOLD_RESUMEN = BASE_DIR / "lakehouse" / "gold" / "resumen_operativo_comisaria"
SILVER_COMB = BASE_DIR / "lakehouse" / "silver" / "combustible"
SILVER_PATR = BASE_DIR / "lakehouse" / "silver" / "patrullaje"
SILVER_INC = BASE_DIR / "lakehouse" / "silver" / "incidentes"
SILVER_SUJETOS = BASE_DIR / "lakehouse" / "silver" / "sujetos_vinculados"
CHROMA_DIR = BASE_DIR / "rag" / "chroma_db"

mcp = MCPServer("DIVPOL-Este1-Lakehouse-RAG")


def _delta_a_pandas(delta_path: Path) -> pd.DataFrame:
  """Lee los archivos Parquet activos de una tabla Delta sin usar pyarrow.dataset (_acero)."""
  dt = DeltaTable(str(delta_path))
  uris = dt.file_uris()
  frames = []
  for uri in uris:
    ruta_local = uri.replace("file:///", "").replace("/", "\\")
    frames.append(pd.read_parquet(ruta_local))
  return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def _get_duckdb_with_tables() -> duckdb.DuckDBPyConnection:
  con = duckdb.connect()
  con.register("gold_resumen", _delta_a_pandas(GOLD_RESUMEN))
  con.register("silver_comb", _delta_a_pandas(SILVER_COMB))
  con.register("silver_patr", _delta_a_pandas(SILVER_PATR))
  con.register("silver_inc", _delta_a_pandas(SILVER_INC))
  if SILVER_SUJETOS.exists():
    con.register("silver_sujetos", _delta_a_pandas(SILVER_SUJETOS))
  return con


def _consultar_resumen_comisarias_impl(comisaria: str = "") -> str:
  con = _get_duckdb_with_tables()
  if comisaria.strip():
    df = con.execute(
        """
            SELECT * FROM gold_resumen
            WHERE lower(comisaria) LIKE lower(?)
            ORDER BY comisaria
            """,
        [f"%{comisaria.strip()}%"],
    ).df()
  else:
    df = con.execute("SELECT * FROM gold_resumen ORDER BY comisaria").df()
  return df.to_json(orient="records", force_ascii=False)


def _auditar_alertas_combustible_impl(limite_rendimiento: float = 10.0) -> str:
  con = _get_duckdb_with_tables()
  df = con.execute(
      """
        SELECT
            id_transaccion,
            fecha_trx,
            comisaria_clean AS comisaria,
            placa_clean AS placa,
            nombre_estacion,
            cantidad_galones,
            monto_total_soles,
            recorrido_declarado_km,
            rendimiento_calculado,
            alerta_control,
            motivo_observacion
        FROM silver_comb
        WHERE flag_anomalia_rendimiento = 1 OR rendimiento_calculado < ?
        ORDER BY rendimiento_calculado ASC
        LIMIT 50
        """,
      [limite_rendimiento],
  ).df()
  return df.to_json(orient="records", force_ascii=False)


def _analizar_incidencia_delictiva_impl(
    agrupar_por: str = "banda_asociada",
) -> str:
  con = _get_duckdb_with_tables()
  columnas_validas = {
      "banda_asociada",
      "tipologia",
      "comisaria_clean",
      "nacionalidad_presunto_autor",
      "arma_utilizada",
  }
  col = (
      agrupar_por if agrupar_por in columnas_validas else "banda_asociada"
  )

  filtro_extra = ""
  if col == "banda_asociada":
    filtro_extra = "WHERE banda_asociada <> 'No identificada'"

  df = con.execute(f"""
        SELECT
            {col} AS categoria,
            COUNT(*) AS total_casos,
            SUM(CASE WHEN tipologia = 'Homicidio' THEN 1 ELSE 0 END) AS homicidios,
            SUM(victima_transportista) AS casos_extorsion
        FROM silver_inc
        {filtro_extra}
        GROUP BY 1
        ORDER BY total_casos DESC
    """).df()
  return df.to_json(orient="records", force_ascii=False)


def _consultar_sujetos_extorsion_impl(
    situacion: str = "",
    rol: str = "",
    banda: str = "",
    nacionalidad: str = "",
) -> str:
  con = _get_duckdb_with_tables()
  condiciones = ["1=1"]
  params = []

  if situacion.strip():
    s_low = situacion.strip().lower()
    if s_low in ["detenido", "capturado"]:
      condiciones.append(
          "lower(situacion_juridica) IN ('detenido', 'prisión preventiva')"
      )
    elif s_low in ["buscado", "requisitoriado"]:
      condiciones.append(
          "lower(situacion_juridica) IN ('requisitoriado / buscado', 'no"
          " habido')"
      )
    else:
      condiciones.append("lower(situacion_juridica) LIKE lower(?)")
      params.append(f"%{situacion.strip()}%")

  if rol.strip():
    condiciones.append("lower(rol_organizacion) LIKE lower(?)")
    params.append(f"%{rol.strip()}%")

  if banda.strip():
    condiciones.append("lower(banda_asociada) LIKE lower(?)")
    params.append(f"%{banda.strip()}%")

  if nacionalidad.strip():
    n_low = nacionalidad.strip().lower()
    if n_low in ["extranjera", "extranjero", "extranjeros"]:
      condiciones.append("lower(nacionalidad) <> 'peruana'")
    else:
      condiciones.append("lower(nacionalidad) LIKE lower(?)")
      params.append(f"%{nacionalidad.strip()}%")

  where_sql = " AND ".join(condiciones)
  df = con.execute(
      f"""
        SELECT
            id_sujeto,
            alias,
            nombre_ficticio,
            nacionalidad,
            rol_organizacion,
            banda_asociada,
            situacion_juridica,
            delito_imputado,
            comisaria_clean AS comisaria,
            fecha_ultimo_registro
        FROM silver_sujetos
        WHERE {where_sql}
        ORDER BY
            CASE WHEN rol_organizacion = 'Cabecilla' THEN 1 ELSE 2 END,
            fecha_ultimo_registro DESC
        """,
      params,
  ).df()
  return df.to_json(orient="records", force_ascii=False)


def _estadistica_sujetos_impl(
    agrupar_por: str = "nacionalidad", situacion: str = ""
) -> str:
  con = _get_duckdb_with_tables()
  columnas_validas = {
      "nacionalidad",
      "situacion_juridica",
      "banda_asociada",
      "rol_organizacion",
      "comisaria_clean",
  }
  col = agrupar_por if agrupar_por in columnas_validas else "nacionalidad"

  where_sql = "1=1"
  params = []
  if situacion.strip():
    s_low = situacion.strip().lower()
    if s_low in ["detenido", "capturado"]:
      where_sql = (
          "lower(situacion_juridica) IN ('detenido', 'prisión preventiva')"
      )
    elif s_low in ["buscado", "requisitoriado"]:
      where_sql = (
          "lower(situacion_juridica) IN ('requisitoriado / buscado', 'no"
          " habido')"
      )
    else:
      where_sql = "lower(situacion_juridica) LIKE lower(?)"
      params.append(f"%{situacion.strip()}%")

  df = con.execute(
      f"""
        SELECT
            {col} AS dimension,
            COUNT(*) AS total_identificados,
            SUM(CASE WHEN situacion_juridica IN ('Detenido', 'Prisión preventiva') THEN 1 ELSE 0 END) AS detenidos,
            SUM(CASE WHEN situacion_juridica IN ('Requisitoriado / Buscado', 'No habido') THEN 1 ELSE 0 END) AS buscados_o_rq
        FROM silver_sujetos
        WHERE {where_sql}
        GROUP BY 1
        ORDER BY total_identificados DESC
        """,
      params,
  ).df()
  return df.to_json(orient="records", force_ascii=False)


def _buscar_notas_inteligencia_impl(consulta: str, top_k: int = 5) -> str:
  client = chromadb.PersistentClient(path=str(CHROMA_DIR))
  collection = client.get_collection(name="notas_inteligencia_divpol_e1")
  res = collection.query(query_texts=[consulta], n_results=max(1, min(top_k, 15)))

  salida = []
  docs = res.get("documents", [[]])[0]
  metas = res.get("metadatas", [[]])[0]
  dists = res.get("distances", [[]])[0]
  for doc, meta, dist in zip(docs, metas, dists):
    salida.append(
        {"distancia_coseno": round(float(dist), 4), **meta, "extracto": doc}
    )
  return json.dumps(salida, ensure_ascii=False)


@mcp.tool()
def consultar_resumen_comisarias(comisaria: str = "") -> str:
  """Consulta la tabla Gold consolidada por comisaria de DIVPOL Este 1 (combustible, GPS e incidentes)."""
  return _consultar_resumen_comisarias_impl(comisaria=comisaria)


@mcp.tool()
def auditar_alertas_combustible(limite_rendimiento: float = 10.0) -> str:
  """Lista abastecimientos de combustible con alertas o rendimiento menor al umbral indicado."""
  return _auditar_alertas_combustible_impl(
      limite_rendimiento=limite_rendimiento
  )


@mcp.tool()
def analizar_incidencia_delictiva(agrupar_por: str = "banda_asociada") -> str:
  """Calcula rankings y conteos reales de incidencia delictiva en Silver (por banda_asociada, tipologia, comisaria_clean, etc.)."""
  return _analizar_incidencia_delictiva_impl(agrupar_por=agrupar_por)


@mcp.tool()
def consultar_sujetos_extorsion(
    situacion: str = "",
    rol: str = "",
    banda: str = "",
    nacionalidad: str = "",
) -> str:
  """Lista cabecillas o integrantes detenidos, requisitoriados o buscados por extorsión, filtrando por situación, rol, banda o nacionalidad (incluye 'extranjera')."""
  return _consultar_sujetos_extorsion_impl(
      situacion=situacion, rol=rol, banda=banda, nacionalidad=nacionalidad
  )


@mcp.tool()
def estadistica_sujetos_extorsion(
    agrupar_por: str = "nacionalidad", situacion: str = ""
) -> str:
  """Devuelve conteos agrupados de sujetos vinculados a extorsión (por nacionalidad, situación, banda o rol)."""
  return _estadistica_sujetos_impl(
      agrupar_por=agrupar_por, situacion=situacion
  )


@mcp.tool()
def buscar_notas_inteligencia(consulta: str, top_k: int = 5) -> str:
  """Busca notas informativas de inteligencia relacionadas con bandas, rutas o extorsiones mediante RAG."""
  return _buscar_notas_inteligencia_impl(consulta=consulta, top_k=top_k)

def _consultar_sujetos_extorsion_impl(
    situacion: str = "",
    rol: str = "",
    banda: str = "",
    nacionalidad: str = "",
) -> str:
  con = _get_duckdb_with_tables()
  condiciones = ["1=1"]
  params = []

  if situacion.strip():
    s_low = situacion.strip().lower()
    if s_low in ["detenido", "capturado"]:
      condiciones.append(
          "lower(situacion_juridica) IN ('detenido', 'prisión preventiva')"
      )
    elif s_low in ["buscado", "requisitoriado"]:
      condiciones.append(
          "lower(situacion_juridica) IN ('requisitoriado / buscado', 'no"
          " habido')"
      )
    else:
      condiciones.append("lower(situacion_juridica) LIKE lower(?)")
      params.append(f"%{situacion.strip()}%")

  if rol.strip():
    condiciones.append("lower(rol_organizacion) LIKE lower(?)")
    params.append(f"%{rol.strip()}%")

  if banda.strip():
    condiciones.append("lower(banda_asociada) LIKE lower(?)")
    params.append(f"%{banda.strip()}%")

  if nacionalidad.strip():
    n_low = nacionalidad.strip().lower()
    if n_low in ["extranjera", "extranjero", "extranjeros"]:
      condiciones.append("lower(nacionalidad) <> 'peruana'")
    else:
      condiciones.append("lower(nacionalidad) LIKE lower(?)")
      params.append(f"%{nacionalidad.strip()}%")

  where_sql = " AND ".join(condiciones)
  df = con.execute(
      f"""
        SELECT
            id_sujeto,
            alias,
            nombre_ficticio,
            nacionalidad,
            rol_organizacion,
            banda_asociada,
            situacion_juridica,
            delito_imputado,
            comisaria_clean AS comisaria,
            fecha_ultimo_registro
        FROM silver_sujetos
        WHERE {where_sql}
        ORDER BY
            CASE WHEN rol_organizacion = 'Cabecilla' THEN 1 ELSE 2 END,
            fecha_ultimo_registro DESC
        """,
      params,
  ).df()
  return df.to_json(orient="records", force_ascii=False)


def _estadistica_sujetos_impl(
    agrupar_por: str = "nacionalidad", situacion: str = ""
) -> str:
  con = _get_duckdb_with_tables()
  columnas_validas = {
      "nacionalidad",
      "situacion_juridica",
      "banda_asociada",
      "rol_organizacion",
      "comisaria_clean",
  }
  col = agrupar_por if agrupar_por in columnas_validas else "nacionalidad"

  where_sql = "1=1"
  params = []
  if situacion.strip():
    s_low = situacion.strip().lower()
    if s_low in ["detenido", "capturado"]:
      where_sql = (
          "lower(situacion_juridica) IN ('detenido', 'prisión preventiva')"
      )
    elif s_low in ["buscado", "requisitoriado"]:
      where_sql = (
          "lower(situacion_juridica) IN ('requisitoriado / buscado', 'no"
          " habido')"
      )
    else:
      where_sql = "lower(situacion_juridica) LIKE lower(?)"
      params.append(f"%{situacion.strip()}%")

  df = con.execute(
      f"""
        SELECT
            {col} AS dimension,
            COUNT(*) AS total_identificados,
            SUM(CASE WHEN situacion_juridica IN ('Detenido', 'Prisión preventiva') THEN 1 ELSE 0 END) AS detenidos,
            SUM(CASE WHEN situacion_juridica IN ('Requisitoriado / Buscado', 'No habido') THEN 1 ELSE 0 END) AS buscados_o_rq
        FROM silver_sujetos
        WHERE {where_sql}
        GROUP BY 1
        ORDER BY total_identificados DESC
        """,
      params,
  ).df()
  return df.to_json(orient="records", force_ascii=False)


@mcp.tool()
def consultar_sujetos_extorsion(
    situacion: str = "",
    rol: str = "",
    banda: str = "",
    nacionalidad: str = "",
) -> str:
  """Lista cabecillas o integrantes detenidos, requisitoriados o buscados por extorsión, filtrando por situación, rol, banda o nacionalidad (incluye 'extranjera')."""
  return _consultar_sujetos_extorsion_impl(
      situacion=situacion, rol=rol, banda=banda, nacionalidad=nacionalidad
  )


@mcp.tool()
def estadistica_sujetos_extorsion(
    agrupar_por: str = "nacionalidad", situacion: str = ""
) -> str:
  """Devuelve conteos agrupados de sujetos vinculados a extorsión (por nacionalidad, situación, banda o rol)."""
  return _estadistica_sujetos_impl(
      agrupar_por=agrupar_por, situacion=situacion
  )


if __name__ == "__main__":
  mcp.run()