import asyncio
import json
from pathlib import Path
import sys

import pandas as pd
import streamlit as st
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

BASE_DIR = Path(r"C:\proyectos\tesis_rag_mcp")
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from app.seccion_10_formatos import render_seccion_10_formatos
from mcp_server.herramientas_10_formatos import (
    _leer_parquet,
    consultar_incautaciones_10f,
    obtener_resumen_10_formatos,
)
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

MESES_MAP = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "novimebre": 11,
    "diciembre": 12,
}


def _safe_json_loads(raw: str, default=None):
    if default is None:
        default = []
    try:
        return json.loads(raw)
    except Exception:
        return default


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
    comisaria_detectada = next((c for c in comisarias_conocidas if c in q), "")
    mes_detectado = next((num for nombre, num in MESES_MAP.items() if nombre in q), None)

    # 0a. Patrullaje GPS / recorridos de patrulleros
    if any(
        k in q
        for k in [
            "patrullero",
            "patrulleros",
            "patrullaje",
            "recorrido",
            "gps",
            "kilometraje",
            "kilómetros",
            "kilometros",
            "unidad movil",
            "unidad móvil",
        ]
    ):
        orden = "asc" if any(w in q for w in ["menos", "menor", "minimo", "mínimo", "bajo"]) else "desc"
        return "consultar_patrullaje_gps", {
            "comisaria": comisaria_detectada,
            "mes": mes_detectado,
            "orden": orden,
        }

    # 0b. Cruce de armas / explosivos incautados frente a homicidios
    if ("arma" in q or "armas" in q or "explosivo" in q or "granada" in q) and "homicidio" in q:
        return "cruzar_armas_incautadas_homicidios_10f", {"comisaria": comisaria_detectada}

    # 0c. Especies incautadas / armas o explosivos
    if any(
        k in q
        for k in [
            "incautad",
            "incautación",
            "incautacion",
            "especie",
            "especies",
            "dinero",
            "explosivo",
            "explosivos",
            "granada",
            "granadas",
            "celular",
            "celulares",
            "arma",
            "armas",
        ]
    ):
        categoria = "TODAS"
        if "dinero" in q or "soles" in q or "dólar" in q or "dolar" in q:
            categoria = "DINERO"
        elif any(w in q for w in ["explosivo", "explosivos", "granada", "granadas", "arma", "armas"]):
            categoria = "EXPLOSIVOS_GRANADAS"
        elif "celular" in q or "celulares" in q:
            categoria = "CELULARES"
        return "consultar_especies_incautadas_10f", {
            "comisaria": comisaria_detectada,
            "categoria": categoria,
        }

    # 1. Detección de situación jurídica
    situacion_detectada = ""
    if "buscado" in q and "detenido" in q:
        situacion_detectada = ""
    elif any(w in q for w in ["detenido", "detenidos", "capturado", "capturados", "captura"]):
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

    # 3. Conteo agrupado de sujetos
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

    # 4. Consultas sobre sujetos, cabecillas, detenidos o RQ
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

    # 4b. Operativos y puestos fijos (10 Formatos)
    if any(k in q for k in ["operativo", "operativos", "puesto fijo", "puestos fijos"]):
        return "resumen_10_formatos_operativos", {"comisaria": comisaria_detectada}

    # 5. Ranking o mayor incidencia delictiva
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
        if "tipologia" in q or "tipología" in q or "delito" in q or "homicidio" in q:
            agrupador = "tipologia"
        elif "comisaria" in q or "comisaría" in q:
            agrupador = "comisaria_clean"
        return "analizar_incidencia_delictiva", {"agrupar_por": agrupador}

    # 6. Combustible y rendimiento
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

    # 7. Notas de inteligencia (RAG)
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
            "robo",
            "asalto",
            "hurto",
            "amenaza",
        ]
    ):
        return "buscar_notas_inteligencia", {"consulta": pregunta, "top_k": 5}

    # 8. Solo si piden explícitamente resumen de comisarías
    if "comisaria" in q or "comisaría" in q or "resumen" in q:
        return "consultar_resumen_comisarias", {"comisaria": comisaria_detectada}

    return "ayuda_consulta", {}


def _responder_patrullaje_gps(comisaria: str, mes: int | None, orden: str = "asc") -> str:
    ruta_pq = BASE_DIR / "lakehouse" / "silver" / "patrullaje_gps.parquet"
    ruta_csv = BASE_DIR / "data_raw_sintetica" / "patrullaje_gps_sintetico.csv"

    if ruta_pq.exists():
        df = pd.read_parquet(ruta_pq)
    elif ruta_csv.exists():
        df = pd.read_csv(ruta_csv)
    else:
        return "No se encontró el archivo de patrullaje GPS (`patrullaje_gps_sintetico.csv`)."

    col_fecha = next((c for c in df.columns if "fecha" in c.lower()), None)
    col_placa = next((c for c in df.columns if "placa" in c.lower() or "unidad" in c.lower()), None)
    col_com = next((c for c in df.columns if "comisaria" in c.lower()), None)
    col_km = next((c for c in df.columns if "km" in c.lower() or "recorrido" in c.lower()), None)

    if not col_placa or not col_km:
        return f"Columnas detectadas en patrullaje GPS: {', '.join(df.columns)}"

    nota_filtro = ""
    if col_fecha:
        df[col_fecha] = pd.to_datetime(df[col_fecha], errors="coerce")
        if mes is not None:
            df_mes = df[df[col_fecha].dt.month == mes]
            if not df_mes.empty:
                df = df_mes
                nota_filtro = f" (filtrado por mes **{mes:02d}**)"
            else:
                min_f = df[col_fecha].min().strftime("%Y-%m-%d")
                max_f = df[col_fecha].max().strftime("%Y-%m-%d")
                nota_filtro = f" *(sin registros en el mes {mes:02d}; mostrando histórico disponible `{min_f}` a `{max_f}`)*"

    if comisaria and col_com:
        df = df[df[col_com].astype(str).str.contains(comisaria, case=False, na=False)]

    if df.empty:
        return "No hay registros de patrullaje GPS para los filtros solicitados."

    df[col_km] = pd.to_numeric(df[col_km], errors="coerce").fillna(0.0)
    grupo_cols = [col_placa] + ([col_com] if col_com else [])
    resumen = (
        df.groupby(grupo_cols, as_index=False)[col_km]
        .sum()
        .sort_values(col_km, ascending=(orden == "asc"))
    )

    top = resumen.iloc[0]
    etiqueta = "menor recorrido" if orden == "asc" else "mayor recorrido"
    com_txt = f" ({top[col_com]})" if col_com else ""
    lineas = [
        f"Patrullero con **{etiqueta}**{nota_filtro}: **{top[col_placa]}**{com_txt} con **{top[col_km]:,.2f} km** acumulados.\n",
        "**Ranking (Top 5 unidades):**",
    ]
    for idx, (_, r) in enumerate(resumen.head(5).iterrows(), start=1):
        c_str = f" | {r[col_com]}" if col_com else ""
        lineas.append(f"{idx}. **{r[col_placa]}**{c_str}: **{r[col_km]:,.2f} km**")
    return "\n".join(lineas)


def _responder_especies_incautadas(comisaria: str, categoria: str, pregunta: str = "") -> str:
    df_full = _leer_parquet("silver/silver_incautaciones_10f.parquet")
    if df_full.empty:
        return "No hay registros de especies incautadas en `silver_incautaciones_10f`."

    if comisaria:
        df_full = df_full[df_full["comisaria_unidad"].str.contains(comisaria, case=False, na=False)]

    q_lower = pregunta.lower()
    pide_armas = any(w in q_lower for w in ["arma", "armas", "explosivo", "explosivos", "granada", "granadas"])

    if pide_armas:
        df_exp = df_full[df_full["categoria_incautacion"] == "EXPLOSIVOS_GRANADAS"]
        total_items = (
            int(pd.to_numeric(df_exp.get("cantidad_items", 1), errors="coerce").fillna(1).sum())
            if not df_exp.empty
            else 0
        )
        lineas = [
            "Consulta de **armas/explosivos incautados** en **Silver (`silver_incautaciones_10f`)**:\n",
            "- *Precisión del modelo:* En los 10 formatos se registran **granadas y explosivos** (`EXPLOSIVOS_GRANADAS`), dinero y celulares; no existe un catálogo separado de armas de fuego ni datos personales (nombres/DNI) de efectivos intervinientes por protección de datos (PII).\n",
            f"- **Total de explosivos/granadas incautados:** **{total_items}** unidades en **{len(df_exp)}** evento(s).",
        ]
        if not df_exp.empty:
            lineas.append("\n**Unidad / Comisaría interviniente y detalle:**")
            for _, row in df_exp.iterrows():
                fec = str(row.get("fecha_evento", ""))[:10]
                com = row.get("comisaria_unidad", "N/D")
                tipo = row.get("tipo_explosivo", "N/D")
                cant = row.get("cantidad_items", 1)
                ni = row.get("nota_informativa", "N/D")
                lineas.append(f"- {fec} | **{com}** | Tipo: **{tipo}** (Cant.: {cant}) | Ref.: `{ni}`")
        return "\n".join(lineas)

    res = consultar_incautaciones_10f(comisaria or "TODAS", categoria or "TODAS")
    resumen = res.get("resumen", [])
    if not resumen:
        return "No hay registros de especies incautadas para el filtro indicado."

    lineas = ["Especies incautadas registradas en **Silver (`silver_incautaciones_10f`)**:\n"]
    for idx, r in enumerate(resumen, start=1):
        lineas.append(
            f"{idx}. **{r['categoria_incautacion']}**: **{int(r['eventos'])}** eventos, "
            f"**{int(r['total_items'])}** ítems/registros, S/ {float(r['total_soles']):,.2f} / "
            f"US$ {float(r['total_dolares']):,.2f}."
        )

    muestra = res.get("muestra", [])
    if muestra:
        lineas.append("\n**Detalle de registros y comisaría interviniente (muestra):**")
        for item in muestra[:6]:
            cat = item.get("categoria_incautacion", "")
            com = item.get("comisaria_unidad", "")
            fec = str(item.get("fecha_evento", ""))[:10]
            ni = item.get("nota_informativa", "")
            if cat == "EXPLOSIVOS_GRANADAS":
                extra = f"Tipo: **{item.get('tipo_explosivo', 'N/D')}** (Cant.: {item.get('cantidad_items', 1)})"
            elif cat == "CELULARES":
                extra = f"Equipo: **{item.get('marca', '')} {item.get('modelo', '')}**"
            else:
                extra = f"Monto: S/ {item.get('monto_soles', 0)} ({item.get('tipo_dinero', '')})"
            lineas.append(f"- {fec} | **{com}** | {extra} | Ref.: `{ni}`")

    return "\n".join(lineas)


def _responder_cruce_armas_homicidios(comisaria: str) -> str:
    df_inc = _leer_parquet("silver/silver_incautaciones_10f.parquet")
    df_hom = _leer_parquet("silver/silver_homicidios_10f.parquet")

    if comisaria:
        if not df_inc.empty:
            df_inc = df_inc[df_inc["comisaria_unidad"].str.contains(comisaria, case=False, na=False)]
        if not df_hom.empty:
            df_hom = df_hom[df_hom["comisaria_unidad"].str.contains(comisaria, case=False, na=False)]

    df_exp = (
        df_inc[df_inc["categoria_incautacion"] == "EXPLOSIVOS_GRANADAS"]
        if not df_inc.empty and "categoria_incautacion" in df_inc.columns
        else pd.DataFrame()
    )

    lineas = [
        "**Evaluación de armas/explosivos incautados frente a homicidios (`silver_incautaciones_10f` vs. `silver_homicidios_10f`):**\n",
        "- *Nota técnica:* En el esquema de los 10 formatos no existe un campo único de serie/calibre que vincule un arma incautada específica con un homicidio concreto; el cruce se realiza por **comisaría/jurisdicción** y **medio empleado**.\n",
    ]

    if not df_exp.empty:
        tipos = df_exp["tipo_explosivo"].dropna().value_counts().to_dict() if "tipo_explosivo" in df_exp.columns else {}
        tipos_txt = ", ".join([f"{k} ({v})" for k, v in tipos.items()]) if tipos else "Sin detalle"
        lineas.append(f"- **Explosivos/granadas incautados:** {len(df_exp)} registro(s) -> {tipos_txt}.")
    else:
        lineas.append("- **Explosivos/granadas incautados:** 0 registros en el filtro actual.")

    if not df_hom.empty:
        medios = df_hom["medio_empleado"].dropna().value_counts().to_dict() if "medio_empleado" in df_hom.columns else {}
        medios_txt = ", ".join([f"**{k}**: {v}" for k, v in medios.items()]) if medios else "Sin medio registrado"
        lineas.append(f"- **Homicidios registrados ({len(df_hom)}):** medios empleados -> {medios_txt}.")
    else:
        lineas.append("- **Homicidios registrados:** 0 registros en el filtro actual.")

    return "\n".join(lineas)


def formatear_respuesta_chat(tool_name: str, datos: list[dict]) -> str:
    if not datos:
        return "La herramienta MCP no devolvió registros para los criterios consultados."

    if tool_name == "estadistica_sujetos_extorsion":
        total_global = sum(r["total_identificados"] for r in datos)
        lineas = [
            f"Conteo agrupado desde **Silver (`sujetos_vinculados`)** vía MCP (Total general: **{total_global}** sujetos):\n"
        ]
        for idx, r in enumerate(datos, start=1):
            lineas.append(
                f"{idx}. **{r['dimension']}**: **{r['total_identificados']}** identificados "
                f"(Detenidos/Prisión: **{r['detenidos']}**, Buscados/RQ: **{r['buscados_o_rq']}**)."
            )
        return "\n".join(lineas)

    if tool_name == "consultar_sujetos_extorsion":
        resumen_nac = {}
        for r in datos:
            nac = r.get("nacionalidad", "No especificada")
            resumen_nac[nac] = resumen_nac.get(nac, 0) + 1
        desglose_txt = ", ".join([f"{k}: **{v}**" for k, v in resumen_nac.items()])

        lineas = [
            f"Se encontraron **{len(datos)}** sujeto(s) vinculado(s) en **Silver (`sujetos_vinculados`)** vía MCP ({desglose_txt}):\n"
        ]
        for r in datos:
            lineas.append(
                f"- **{r['id_sujeto']}** | Alias: **{r['alias']}** ({r['nombre_ficticio']}) | "
                f"Nac.: **{r['nacionalidad']}** | Rol: **{r['rol_organizacion']}** | "
                f"Banda: **{r['banda_asociada']}** | Estado: **{r['situacion_juridica']}** ({r['comisaria']})."
            )
        return "\n".join(lineas)

    if tool_name == "analizar_incidencia_delictiva":
        top = datos[0]
        lineas = [
            f"Según el conteo real en la capa **Silver (`incidentes`)** vía MCP, la mayor incidencia corresponde a **{top['categoria']}** con **{top['total_casos']}** casos registrados:\n"
        ]
        for idx, r in enumerate(datos, start=1):
            lineas.append(
                f"{idx}. **{r['categoria']}**: **{r['total_casos']}** casos totales "
                f"(Extorsión a transportistas: {r['casos_extorsion']}, Homicidios: {r['homicidios']})."
            )
        return "\n".join(lineas)

    if tool_name == "consultar_resumen_comisarias":
        lineas = [f"Se recuperaron **{len(datos)}** comisaría(s) desde la capa **Gold** vía MCP:\n"]
        for r in datos:
            lineas.append(
                f"- **{r['comisaria']}**: {r['total_galones']} gal (S/ {r['total_soles']}), "
                f"**{r['alertas_combustible']}** alertas de combustible, {r['km_gps_total']} km GPS "
                f"({r['cumplimiento_promedio_pct']}% cumplimiento), {r['homicidios']} homicidios y "
                f"{r['casos_extorsion_transportistas']} casos de extorsión a transportistas."
            )
        return "\n".join(lineas)

    if tool_name == "auditar_alertas_combustible":
        lineas = [
            f"Se detectaron **{len(datos)}** abastecimientos observados en la capa **Silver** vía MCP (mostrando los 5 más críticos):\n"
        ]
        for r in datos[:5]:
            lineas.append(
                f"- **{r['id_transaccion']}** ({r['fecha_trx']}) | **{r['placa']}** - {r['comisaria']}: "
                f"{r['cantidad_galones']} gal para {r['recorrido_declarado_km']} km -> rendimiento "
                f"**{r['rendimiento_calculado']} km/gal** ({r['alerta_control']})."
            )
        return "\n".join(lineas)

    if tool_name == "buscar_notas_inteligencia":
        lineas = [f"Se recuperaron **{len(datos)}** notas de inteligencia desde **ChromaDB (RAG)** vía MCP:\n"]
        for r in datos:
            dist = r.get("distancia_coseno")
            sim_txt = f" | dist={dist}" if dist is not None else ""
            lineas.append(
                f"- **{r.get('id_nota', 'NOTA')}** ({r.get('fecha', 'N/D')} | {r.get('comisaria', 'N/D')} | "
                f"Banda: **{r.get('banda_mencionada', 'N/D')}**{sim_txt}): {r.get('extracto', '')}"
            )
        return "\n".join(lineas)

    return json.dumps(datos, ensure_ascii=False, indent=2)


st.title("🛡️ Prototipo Local: Lakehouse + RAG + MCP (DIVPOL Este 1 - SJL)")
st.caption(
    "Entorno 100% local con Python, Delta Lake, DuckDB, ChromaDB y MCP Server (datos sintéticos)"
)

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "📊 Resumen Operativo (Gold)",
    "⛽ Auditoría de Combustible (Silver)",
    "🕵️ Cabecillas y Detenidos (SJL)",
    "🧠 Inteligencia Semántica (RAG)",
    "📋 10 Formatos Operativos",
    "💬 Agente Chat (Cliente MCP)",
])

with tab1:
    filtro_com = st.text_input("Filtrar por comisaría (dejar vacío para ver todas)", "")
    try:
        raw_gold = _consultar_resumen_comisarias_impl(filtro_com)
        df_gold = pd.DataFrame(_safe_json_loads(raw_gold, []))
        if not df_gold.empty:
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Comisarías", len(df_gold))
            c2.metric("Total Galones", f"{df_gold['total_galones'].sum():,.2f}")
            c3.metric("Alertas Combustible", int(df_gold["alertas_combustible"].sum()))
            c4.metric(
                "Extorsión Transportistas",
                int(df_gold["casos_extorsion_transportistas"].sum()),
            )
            st.dataframe(df_gold, use_container_width=True)
        else:
            st.info("No hay registros para el filtro indicado.")
    except Exception as exc:
        st.error(f"Error al consultar la capa Gold: {exc}")

with tab2:
    umbral = st.slider("Umbral mínimo de rendimiento (km/gal)", 2.0, 20.0, 10.0, 0.5)
    try:
        raw_alertas = _auditar_alertas_combustible_impl(umbral)
        df_alertas = pd.DataFrame(_safe_json_loads(raw_alertas, []))
        st.write(f"Registros observados encontrados: **{len(df_alertas)}**")
        if not df_alertas.empty:
            st.dataframe(df_alertas, use_container_width=True)
    except Exception as exc:
        st.error(f"Error al auditar combustible: {exc}")

with tab3:
    st.subheader("Control de Cabecillas, Detenidos y Requisitoriados por Extorsión")
    col_f1, col_f2, col_f3 = st.columns(3)
    filtro_sit = col_f1.selectbox("Situación Jurídica", ["Todos", "Detenido", "Buscado"])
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

    try:
        raw_suj = _consultar_sujetos_extorsion_impl(
            situacion=sit_param, rol=rol_param, nacionalidad=nac_param
        )
        df_suj = pd.DataFrame(_safe_json_loads(raw_suj, []))

        raw_est_nac = _estadistica_sujetos_impl(
            agrupar_por="nacionalidad", situacion=sit_param
        )
        df_est_nac = pd.DataFrame(_safe_json_loads(raw_est_nac, []))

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

            st.dataframe(df_suj, use_container_width=True)
        else:
            st.info("No se encontraron sujetos con los filtros seleccionados.")
    except Exception as exc:
        st.error(f"Error al consultar sujetos vinculados: {exc}")

with tab4:
    st.subheader("Búsqueda Semántica sobre Notas de Inteligencia (ChromaDB / RAG)")
    with st.form("form_rag_semantico"):
        consulta_rag = st.text_input(
            "Consulta semántica sobre notas de inteligencia",
            "extorsion a transportistas y cobro de cupos en Canto Grande o Wiesse",
        )
        top_k = st.slider("Cantidad de notas a recuperar (top_k)", 1, 10, 5)
        ejecutar_rag = st.form_submit_button("Buscar en notas de inteligencia", type="primary")

    if ejecutar_rag:
        texto_q = (consulta_rag or "").strip()
        if not texto_q:
            st.warning("Escribe una consulta antes de buscar.")
        else:
            try:
                raw_rag = _buscar_notas_inteligencia_impl(texto_q, int(top_k))
                resultados = _safe_json_loads(raw_rag, [])
                if not resultados:
                    st.warning(
                        "La búsqueda semántica no devolvió notas. "
                        "Prueba con una frase más descriptiva (ej. 'robo agravado a transeúntes en SJL') "
                        "o verifica que la colección en ChromaDB tenga documentos."
                    )
                else:
                    st.success(f"Se recuperaron **{len(resultados)}** nota(s) más cercanas semánticamente:")
                    for idx, item in enumerate(resultados, start=1):
                        dist = item.get("distancia_coseno")
                        if dist is not None:
                            sim_pct = max(0.0, min(100.0, (1.0 - float(dist)) * 100.0))
                            metric_txt = f"dist={dist} (~{sim_pct:.1f}% similitud)"
                        else:
                            metric_txt = "dist=N/D"

                        titulo = (
                            f"{idx}. {item.get('id_nota', 'NOTA')} | "
                            f"{item.get('comisaria', 'Sin comisaría')} | "
                            f"Banda: {item.get('banda_mencionada', 'N/D')} | {metric_txt}"
                        )
                        with st.expander(titulo, expanded=(idx == 1)):
                            st.write(item.get("extracto", "Sin extracto."))
                            meta_vis = {
                                k: v
                                for k, v in item.items()
                                if k not in ("extracto",)
                            }
                            st.caption(f"Metadatos: {json.dumps(meta_vis, ensure_ascii=False)}")
            except Exception as exc:
                st.error(f"Error al ejecutar la búsqueda semántica en ChromaDB: {exc}")

with tab5:
    render_seccion_10_formatos()

with tab6:
    st.subheader("Consulta en Lenguaje Natural mediante Protocolo MCP (stdio)")
    st.markdown(
        "Ejemplos de consultas:\n"
        "- *'¿Cuál es el patrullero que tiene menos recorrido en noviembre?'*\n"
        "- *'¿Cuántas armas o explosivos fueron incautados y qué comisaría intervino?'*\n"
        "- *'¿Quiénes son los cabecillas buscados o detenidos por extorsión en SJL?'*\n"
        "- *'¿Cuál es la comisaría que tiene más operativos en SJL?'*\n"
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

    prompt = st.chat_input("Escribe tu consulta para el agente de DIVPOL Este 1...")
    if prompt:
        st.session_state.mensajes_mcp.append({"role": "user", "content": prompt})
        with st.chat_message("user"):
            st.markdown(prompt)

        tool_name, args = enrutar_consulta_usuario(prompt)
        with st.chat_message("assistant"):
            if tool_name == "consultar_patrullaje_gps":
                respuesta_texto = _responder_patrullaje_gps(
                    args.get("comisaria", ""), args.get("mes"), args.get("orden", "asc")
                )
                st.markdown(respuesta_texto)
                st.session_state.mensajes_mcp.append({"role": "assistant", "content": respuesta_texto})
            elif tool_name == "resumen_10_formatos_operativos":
                df_10f = obtener_resumen_10_formatos(args.get("comisaria") or "TODAS")
                if df_10f.empty:
                    respuesta_texto = "No hay datos en `gold_resumen_10_formatos_sjl`."
                else:
                    df_ord = df_10f.sort_values("total_operativos", ascending=False)
                    top = df_ord.iloc[0]
                    lineas = [
                        f"Según los **10 formatos operativos** en **Gold (`gold_resumen_10_formatos_sjl`)**, la comisaría con más operativos es **{top['comisaria_unidad']}** con **{int(top['total_operativos'])}** operativos:\n"
                    ]
                    for idx, (_, r) in enumerate(df_ord.iterrows(), start=1):
                        lineas.append(
                            f"{idx}. **{r['comisaria_unidad']}**: **{int(r['total_operativos'])}** operativos, "
                            f"{int(r['detenidos_en_op'])} detenidos en op., {int(r['total_puestos_fijos'])} puestos fijos, "
                            f"{int(r['total_homicidios'])} homicidios y S/ {float(r['total_soles_incautados']):,.2f} incautados."
                        )
                    respuesta_texto = "\n".join(lineas)
                st.markdown(respuesta_texto)
                st.session_state.mensajes_mcp.append({"role": "assistant", "content": respuesta_texto})
            elif tool_name == "consultar_especies_incautadas_10f":
                respuesta_texto = _responder_especies_incautadas(
                    args.get("comisaria", ""), args.get("categoria", "TODAS"), prompt
                )
                st.markdown(respuesta_texto)
                st.session_state.mensajes_mcp.append({"role": "assistant", "content": respuesta_texto})
            elif tool_name == "cruzar_armas_incautadas_homicidios_10f":
                respuesta_texto = _responder_cruce_armas_homicidios(args.get("comisaria", ""))
                st.markdown(respuesta_texto)
                st.session_state.mensajes_mcp.append({"role": "assistant", "content": respuesta_texto})
            elif tool_name == "ayuda_consulta":
                respuesta_texto = (
                    "No identifiqué una categoría específica en tu consulta. Puedo responder sobre:\n"
                    "- **Patrullaje GPS:** recorridos por patrullero, comisaría o mes.\n"
                    "- **Combustible:** alertas de rendimiento (`km/gal`) y abastecimientos.\n"
                    "- **Sujetos y Bandas:** cabecillas, detenidos, requisitoriados, nacionalidad o incidencia delictiva.\n"
                    "- **10 Formatos Operativos:** operativos realizados, puestos fijos, homicidios e incautaciones (dinero, explosivos/granadas, celulares).\n"
                    "- **Notas de Inteligencia (RAG):** búsqueda semántica por zona o modalidad."
                )
                st.markdown(respuesta_texto)
                st.session_state.mensajes_mcp.append({"role": "assistant", "content": respuesta_texto})
            else:
                try:
                    with st.spinner(f"Invocando herramienta MCP `{tool_name}` vía stdio..."):
                        traza = asyncio.run(invocar_mcp_stdio(tool_name, args))
                        datos_parsed = _safe_json_loads(traza["respuesta_cruda"], [])
                        respuesta_texto = formatear_respuesta_chat(tool_name, datos_parsed)
                        traza_resumen = {
                            "herramientas_descubiertas_en_servidor": traza["herramientas_mcp"],
                            "tool_invocada": traza["tool_invocada"],
                            "argumentos_enviados": traza["argumentos"],
                            "total_registros_devueltos": len(datos_parsed),
                            "muestra_payload": datos_parsed[:3],
                        }
                        st.markdown(respuesta_texto)
                        with st.expander("🔍 Ver traza técnica MCP (Protocolo & Payload JSON)"):
                            st.json(traza_resumen)

                    st.session_state.mensajes_mcp.append({
                        "role": "assistant",
                        "content": respuesta_texto,
                        "traza": traza_resumen,
                    })
                except Exception as exc:
                    err_msg = f"Error al invocar la herramienta MCP `{tool_name}`: {exc}"
                    st.error(err_msg)
                    st.session_state.mensajes_mcp.append({"role": "assistant", "content": err_msg})