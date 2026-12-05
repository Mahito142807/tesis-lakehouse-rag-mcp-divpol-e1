import asyncio
import json
from pathlib import Path
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import pandas as pd
import streamlit as st

BASE_DIR = Path(r"C:\proyectos\tesis_rag_mcp")
if str(BASE_DIR) not in sys.path:
  sys.path.insert(0, str(BASE_DIR))

from mcp_server.servidor_mcp import (
    _auditar_alertas_combustible_impl,
    _buscar_notas_inteligencia_impl,
    _consultar_resumen_comisarias_impl,
    _consultar_sujetos_extorsion_impl,
    _estadistica_sujetos_impl,
)

st.set_page_config(
    page_title="DIVPOL Este 1 - Lakehouse + RAG + MCP",
    page_icon="🛡️",
    layout="wide",
)


async def invocar_mcp_stdio(tool_name: str, arguments: dict) -> dict:
  """Se conecta al servidor MCP local via stdio, lista herramientas e invoca la tool."""
  server_params = StdioServerParameters(
      command=sys.executable,
      args=[str(BASE_DIR / "mcp_server" / "servidor_mcp.py")],
      cwd=str(BASE_DIR),
  )
  async with stdio_client(server_params) as (read, write):
    async with ClientSession(read, write) as session:
      await session.initialize()
      tools_resp = await session.list_tools()
      herramientas_disponibles = [t.name for t in tools_resp.tools]
      result = await session.call_tool(tool_name, arguments=arguments)
      texto_salida = ""
      for item in result.content:
        if hasattr(item, "text"):
          texto_salida += item.text
      return {
          "herramientas_mcp": herramientas_disponibles,
          "tool_invocada": tool_name,
          "argumentos": arguments,
          "respuesta_cruda": texto_salida,
      }


def enrutar_consulta_usuario(pregunta: str) -> tuple[str, dict]:
  """Enrutador semantico/reglas local para seleccionar la herramienta MCP adecuada."""
  q = pregunta.lower().strip()

  comisarias_conocidas = [
      "santa elizabeth",
      "canto rey",
      "zarate",
      "bayovar",
      "huayrona",
      "mariscal caceres",
      "caja de agua",
      "10 de octubre",
  ]
  comisaria_detectada = ""
  for c in comisarias_conocidas:
    if c in q:
      comisaria_detectada = c
      break

  # 1. Detección de situación jurídica (incluyendo RQ / requisitoria)
  situacion_detectada = ""
  if any(
      w in q
      for w in ["detenido", "detenidos", "capturado", "capturados", "captura"]
  ):
    situacion_detectada = "Detenido"
  elif any(
      w in q
      for w in [
          "buscado",
          "buscados",
          "requisitoriado",
          "requisitoriados",
          "requisitoria",
          "no habido",
          "rq",
      ]
  ):
    situacion_detectada = "Buscado"

  # 2. Detección de nacionalidad
  nacionalidad_detectada = ""
  if any(w in q for w in ["extranjera", "extranjero", "extranjeros"]):
    nacionalidad_detectada = "extranjera"
  elif "venezolan" in q:
    nacionalidad_detectada = "Venezolana"
  elif "colombian" in q:
    nacionalidad_detectada = "Colombiana"
  elif "ecuatorian" in q:
    nacionalidad_detectada = "Ecuatoriana"
  elif "peruan" in q:
    nacionalidad_detectada = "Peruana"

  # 3. Conteo o estadística agrupada por nacionalidad / rol / situación de sujetos
  if any(
      k in q
      for k in [
          "conteo por nacionalidad",
          "por nacionalidad",
          "cuantos por pais",
          "cuántos por país",
          "estadistica de sujetos",
          "estadística de sujetos",
          "distribucion por nacionalidad",
          "distribución por nacionalidad",
      ]
  ):
    return "estadistica_sujetos_extorsion", {
        "agrupar_por": "nacionalidad",
        "situacion": situacion_detectada,
    }

  # 4. Consultas sobre sujetos, nacionalidades, cabecillas, detenidos o RQ
  if (
      nacionalidad_detectada
      or situacion_detectada
      or any(
          k in q
          for k in [
              "cabecilla",
              "cabecillas",
              "integrante",
              "integrantes",
              "extorsionador",
              "extorsionadores",
              "nacionalidad",
              "alias",
              "sujeto",
          ]
      )
  ):
    rol = "Cabecilla" if "cabecilla" in q else ""
    return "consultar_sujetos_extorsion", {
        "situacion": situacion_detectada,
        "rol": rol,
        "banda": "",
        "nacionalidad": nacionalidad_detectada,
    }

  # 5. Preguntas de ranking o mayor incidencia delictiva -> SQL en Lakehouse (Silver incidentes)
  if any(
      k in q
      for k in [
          "mayor incidencia",
          "ranking",
          "cuantos",
          "cuántos",
          "total",
          "estadistica",
          "estadística",
          "top",
          "que banda",
          "qué banda",
          "cual es la banda",
          "cuál es la banda",
          "homicidio",
          "delito",
          "delitos",
          "incidencia",
      ]
  ):
    agrupador = "banda_asociada"
    if (
        "tipologia" in q
        or "tipología" in q
        or "delito" in q
        or "homicidio" in q
    ):
      agrupador = "tipologia"
    elif "comisaria" in q or "comisaría" in q:
      agrupador = "comisaria_clean"
    return "analizar_incidencia_delictiva", {"agrupar_por": agrupador}

  # 6. Consultas de combustible y rendimiento -> Auditoria Silver
  if any(
      k in q
      for k in [
          "combustible",
          "galon",
          "galones",
          "rendimiento",
          "alerta",
          "anomalia",
          "anomalía",
          "grifo",
          "odometro",
          "odómetro",
      ]
  ):
    return "auditar_alertas_combustible", {"limite_rendimiento": 10.0}

  # 7. Busqueda semantica en notas de inteligencia -> RAG (ChromaDB)
  if any(
      k in q
      for k in [
          "nota",
          "notas",
          "inteligencia",
          "extorsion",
          "extorsión",
          "cupo",
          "cupos",
          "transportista",
          "wiesse",
          "canto grande",
          "proceres",
          "próceres",
      ]
  ):
    return "buscar_notas_inteligencia", {"consulta": pregunta, "top_k": 5}

  # 8. Resumen operativo consolidado por comisaria -> Capa Gold
  return "consultar_resumen_comisarias", {"comisaria": comisaria_detectada}


def formatear_respuesta_chat(tool_name: str, datos: list[dict]) -> str:
  if not datos:
    return (
        "La herramienta MCP no devolvió registros para los criterios"
        " consultados."
    )

  if tool_name == "estadistica_sujetos_extorsion":
    total_global = sum(r["total_identificados"] for r in datos)
    lineas = [
        f"Conteo agrupado desde **Silver (`sujetos_vinculados`)** vía MCP"
        f" (Total general: **{total_global}** sujetos):\n"
    ]
    for idx, r in enumerate(datos, start=1):
      lineas.append(
          f"{idx}. **{r['dimension']}**: **{r['total_identificados']}**"
          f" identificados (Detenidos/Prisión: **{r['detenidos']}**,"
          f" Buscados/RQ: **{r['buscados_o_rq']}**)."
      )
    return "\n".join(lineas)

  if tool_name == "consultar_sujetos_extorsion":
    resumen_nac = {}
    for r in datos:
      nac = r.get("nacionalidad", "No especificada")
      resumen_nac[nac] = resumen_nac.get(nac, 0) + 1
    desglose_txt = ", ".join(
        [f"{k}: **{v}**" for k, v in resumen_nac.items()]
    )

    lineas = [
        f"Se encontraron **{len(datos)}** sujeto(s) vinculado(s) en **Silver"
        f" (`sujetos_vinculados`)** vía MCP ({desglose_txt}):\n"
    ]
    for r in datos:
      lineas.append(
          f"- **{r['id_sujeto']}** | Alias: **{r['alias']}**"
          f" ({r['nombre_ficticio']}) | Nac.: **{r['nacionalidad']}** | Rol:"
          f" **{r['rol_organizacion']}** | Banda: **{r['banda_asociada']}** |"
          f" Estado: **{r['situacion_juridica']}** ({r['comisaria']})."
      )
    return "\n".join(lineas)

  if tool_name == "analizar_incidencia_delictiva":
    top = datos[0]
    lineas = [
        f"Según el conteo real en la capa **Silver (`incidentes`)** vía MCP,"
        f" la mayor incidencia corresponde a **{top['categoria']}** con"
        f" **{top['total_casos']}** casos registrados:\n"
    ]
    for idx, r in enumerate(datos, start=1):
      lineas.append(
          f"{idx}. **{r['categoria']}**: **{r['total_casos']}** casos totales"
          f" (Extorsión a transportistas: {r['casos_extorsion']}, Homicidios:"
          f" {r['homicidios']})."
      )
    return "\n".join(lineas)

  if tool_name == "consultar_resumen_comisarias":
    lineas = [
        f"Se recuperaron **{len(datos)}** comisaría(s) desde la capa **Gold**"
        " vía MCP:\n"
    ]
    for r in datos:
      lineas.append(
          f"- **{r['comisaria']}**: {r['total_galones']} gal (S/"
          f" {r['total_soles']}), **{r['alertas_combustible']}** alertas de"
          f" combustible, {r['km_gps_total']} km GPS"
          f" ({r['cumplimiento_promedio_pct']}% cumplimiento),"
          f" {r['homicidios']} homicidios y"
          f" {r['casos_extorsion_transportistas']} casos de extorsión a"
          " transportistas."
      )
    return "\n".join(lineas)

  if tool_name == "auditar_alertas_combustible":
    lineas = [
        f"Se detectaron **{len(datos)}** abastecimientos observados en la capa"
        " **Silver** vía MCP (mostrando los 5 más críticos):\n"
    ]
    for r in datos[:5]:
      lineas.append(
          f"- **{r['id_transaccion']}** ({r['fecha_trx']}) | **{r['placa']}**"
          f" - {r['comisaria']}: {r['cantidad_galones']} gal para"
          f" {r['recorrido_declarado_km']} km -> rendimiento"
          f" **{r['rendimiento_calculado']} km/gal** ({r['alerta_control']})."
      )
    return "\n".join(lineas)

  if tool_name == "buscar_notas_inteligencia":
    lineas = [
        f"Se recuperaron **{len(datos)}** notas de inteligencia desde"
        " **ChromaDB (RAG)** vía MCP:\n"
    ]
    for r in datos:
      lineas.append(
          f"- **{r['id_nota']}** ({r['fecha']} | {r['comisaria']} | Banda:"
          f" **{r['banda_mencionada']}**, dist={r['distancia_coseno']}):"
          f" {r['extracto']}"
      )
    return "\n".join(lineas)

  return json.dumps(datos, ensure_ascii=False, indent=2)


st.title("🛡️ Prototipo Local: Lakehouse + RAG + MCP (DIVPOL Este 1 - SJL)")
st.caption(
    "Entorno 100% local con Python, Delta Lake, DuckDB, ChromaDB y MCP Server"
    " (datos sintéticos)"
)

tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "📊 Resumen Operativo (Gold)",
    "⛽ Auditoría de Combustible (Silver)",
    "🕵️ Cabecillas y Detenidos (SJL)",
    "🧠 Inteligencia Semántica (RAG)",
    "💬 Agente Chat (Cliente MCP)",
])

with tab1:
  filtro_com = st.text_input(
      "Filtrar por comisaría (dejar vacío para ver todas)", ""
  )
  raw_gold = _consultar_resumen_comisarias_impl(filtro_com)
  df_gold = pd.DataFrame(json.loads(raw_gold))
  if not df_gold.empty:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Comisarías", len(df_gold))
    c2.metric("Total Galones", f"{df_gold['total_galones'].sum():,.2f}")
    c3.metric("Alertas Combustible", int(df_gold["alertas_combustible"].sum()))
    c4.metric(
        "Extorsión Transportistas",
        int(df_gold["casos_extorsion_transportistas"].sum()),
    )
    st.dataframe(df_gold, width="stretch")
  else:
    st.info("No hay registros para el filtro indicado.")

with tab2:
  umbral = st.slider(
      "Umbral mínimo de rendimiento (km/gal)", 2.0, 20.0, 10.0, 0.5
  )
  raw_alertas = _auditar_alertas_combustible_impl(umbral)
  df_alertas = pd.DataFrame(json.loads(raw_alertas))
  st.write(f"Registros observados encontrados: **{len(df_alertas)}**")
  if not df_alertas.empty:
    st.dataframe(df_alertas, width="stretch")

with tab3:
  st.subheader(
      "Control de Cabecillas, Detenidos y Requisitoriados por Extorsión"
  )
  col_f1, col_f2, col_f3 = st.columns(3)
  filtro_sit = col_f1.selectbox(
      "Situación Jurídica", ["Todos", "Detenido", "Buscado"]
  )
  filtro_rol = col_f2.selectbox(
      "Rol en Organización",
      [
          "Todos",
          "Cabecilla",
          "Lugarteniente",
          "Cobrador de cupos",
          "Sicario",
          "Coordinador logístico",
      ],
  )
  filtro_nac = col_f3.selectbox(
      "Nacionalidad",
      ["Todas", "extranjera", "Peruana", "Venezolana", "Colombiana", "Ecuatoriana"],
  )

  sit_param = "" if filtro_sit == "Todos" else filtro_sit
  rol_param = "" if filtro_rol == "Todos" else filtro_rol
  nac_param = "" if filtro_nac == "Todas" else filtro_nac

  raw_suj = _consultar_sujetos_extorsion_impl(
      situacion=sit_param, rol=rol_param, nacionalidad=nac_param
  )
  df_suj = pd.DataFrame(json.loads(raw_suj))

  raw_est_nac = _estadistica_sujetos_impl(
      agrupar_por="nacionalidad", situacion=sit_param
  )
  df_est_nac = pd.DataFrame(json.loads(raw_est_nac))

  if not df_suj.empty:
    m1, m2, m3 = st.columns(3)
    m1.metric("Sujetos Filtrados", len(df_suj))
    m2.metric(
        "Extranjeros en Filtro",
        int((df_suj["nacionalidad"] != "Peruana").sum()),
    )
    m3.metric(
        "Cabecillas en Filtro",
        int((df_suj["rol_organizacion"] == "Cabecilla").sum()),
    )

    if not df_est_nac.empty:
      st.markdown("**Conteo por Nacionalidad (según situación seleccionada)**")
      st.bar_chart(df_est_nac.set_index("dimension")["total_identificados"])

    st.dataframe(df_suj, width="stretch")
  else:
    st.info("No se encontraron sujetos con los filtros seleccionados.")

with tab4:
  consulta_rag = st.text_input(
      "Consulta semántica sobre notas de inteligencia",
      "extorsion a transportistas y cobro de cupos en Canto Grande o Wiesse",
  )
  top_k = st.slider("Cantidad de notas a recuperar (top_k)", 1, 10, 5)
  if st.button("Buscar en notas de inteligencia"):
    raw_rag = _buscar_notas_inteligencia_impl(consulta_rag, top_k)
    resultados = json.loads(raw_rag)
    for item in resultados:
      with st.expander(
          f"{item.get('id_nota')} | {item.get('comisaria')} | Banda:"
          f" {item.get('banda_mencionada')} | dist={item.get('distancia_coseno')}"
      ):
        st.write(item.get("extracto"))

with tab5:
  st.subheader("Consulta en Lenguaje Natural mediante Protocolo MCP (stdio)")
  st.markdown(
      "Prueba preguntas como:\n"
      "- *'¿Quiénes son los cabecillas buscados o detenidos por extorsión en"
      " SJL?'*\n"
      "- *'¿Cuántos extorsionadores de nacionalidad extranjera tenemos"
      " identificados?'*\n"
      "- *'¿Cuántos fueron capturados y de qué nacionalidad es cada uno?'*\n"
      "- *'Dame un conteo por nacionalidad de los extorsionadores'*\n"
      "- *'¿Cuál es la banda que tiene mayor incidencia?'*"
  )

  if "mensajes_mcp" not in st.session_state:
    st.session_state.mensajes_mcp = []

  for msg in st.session_state.mensajes_mcp:
    with st.chat_message(msg["role"]):
      st.markdown(msg["content"])
      if "traza" in msg:
        with st.expander("🔍 Ver traza técnica MCP (Protocolo & Payload JSON)"):
          st.json(msg["traza"])

  prompt = st.chat_input(
      "Escribe tu consulta para el agente de DIVPOL Este 1..."
  )
  if prompt:
    st.session_state.mensajes_mcp.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
      st.markdown(prompt)

    tool_name, args = enrutar_consulta_usuario(prompt)
    with st.chat_message("assistant"):
      with st.spinner(f"Invocando herramienta MCP `{tool_name}` vía stdio..."):
        traza = asyncio.run(invocar_mcp_stdio(tool_name, args))
        datos_parsed = json.loads(traza["respuesta_cruda"])
        respuesta_texto = formatear_respuesta_chat(tool_name, datos_parsed)
        st.markdown(respuesta_texto)
        with st.expander("🔍 Ver traza técnica MCP (Protocolo & Payload JSON)"):
          st.json({
              "herramientas_descubiertas_en_servidor": traza["herramientas_mcp"],
              "tool_invocada": traza["tool_invocada"],
              "argumentos_enviados": traza["argumentos"],
              "total_registros_devueltos": len(datos_parsed),
              "muestra_payload": datos_parsed[:3],
          })

    st.session_state.mensajes_mcp.append({
        "role": "assistant",
        "content": respuesta_texto,
        "traza": {
            "herramientas_descubiertas_en_servidor": traza["herramientas_mcp"],
            "tool_invocada": traza["tool_invocada"],
            "argumentos_enviados": traza["argumentos"],
            "total_registros_devueltos": len(datos_parsed),
            "muestra_payload": datos_parsed[:3],
        },
    })