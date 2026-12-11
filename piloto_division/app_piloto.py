from datetime import date
import sqlite3
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

BASE_DIR = Path(r"C:\proyectos\tesis_rag_mcp")
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

from piloto_division.db_piloto import (
    COMISARIAS_OFICIALES,
    FORMATOS_PILOTO,
    autenticar_usuario,
    get_conn,
    init_db,
    registrar_envio_piloto,
)

st.set_page_config(
    page_title="Piloto DIVPOL Este 1 - Captura, Bitácora y Anonimización",
    page_icon="🛡️",
    layout="wide",
)

init_db()

if "usuario_piloto" not in st.session_state:
    st.session_state.usuario_piloto = None

if "borrador_items" not in st.session_state:
    st.session_state.borrador_items = []


def _cargar_df(query: str, params: tuple = ()) -> pd.DataFrame:
    conn = get_conn()
    try:
        return pd.read_sql_query(query, conn, params=params)
    finally:
        conn.close()


# --- PANTALLA DE LOGIN ---
if st.session_state.usuario_piloto is None:
    st.title("🛡️ Piloto DIVPOL Este 1 (SJL) — Acceso Institucional")
    st.caption(
        "Flujo de captura diaria, corte de las 23:00 h, anonimización PII y consulta divisional"
    )

    with st.form("form_login_piloto"):
        u = st.text_input("Usuario")
        p = st.text_input("Contraseña", type="password")
        enviar = st.form_submit_button("Ingresar al Piloto")

    if enviar:
        user_data = autenticar_usuario(u, p)
        if user_data:
            st.session_state.usuario_piloto = user_data
            st.session_state.borrador_items = []
            st.rerun()
        else:
            st.error("Credenciales inválidas o usuario inactivo.")

    with st.expander("Usuarios de prueba del piloto local"):
        st.markdown(
            "- **Comando (todas las comisarías):** `coronel_divpol` / `Divpol2026*`\n"
            "- **Estadístico Bayovar:** `est_bayovar` / `Bayovar2026*`\n"
            "- **Estadístico Zárate:** `est_zarate` / `Zarate2026*`\n"
            "- **Estadístico Canto Rey:** `est_cantorey` / `Canto2026*`\n"
            "- **Administrador piloto:** `admin_piloto` / `Admin2026*`"
        )
    st.stop()


# --- SESIÓN ACTIVA ---
usr = st.session_state.usuario_piloto
rol = usr["rol"]
com_asignada = usr["comisaria_asignada"]
es_comando = rol in ("JEFE_DIVISION", "ADMIN_PILOTO") or com_asignada == "TODAS"

with st.sidebar:
    st.markdown(f"**Usuario:** `{usr['usuario']}`")
    st.markdown(f"**Perfil:** `{rol}`")
    st.markdown(f"**Ámbito:** `{com_asignada}`")
    st.markdown("**Regla de corte:** Envío continuo + cierre oficial antes de las **23:00 h**.")
    if st.button("Cerrar sesión"):
        st.session_state.usuario_piloto = None
        st.session_state.borrador_items = []
        st.rerun()

st.title("🛡️ Piloto Operativo DIVPOL Este 1 — Producción Diaria y Control")

pestanas = []
if rol in ("ESTADISTICO_COMISARIA", "ADMIN_PILOTO"):
    pestanas.append("📝 Registro y Cierre (23:00 h)")
pestanas.append("📊 Consolidado Anonimizado")
pestanas.append("📜 Bitácora de Envíos")

tabs = st.tabs(pestanas)
idx_tab = 0

# --- PESTAÑA REGISTRO Y CIERRE ---
if rol in ("ESTADISTICO_COMISARIA", "ADMIN_PILOTO"):
    with tabs[idx_tab]:
        idx_tab += 1
        st.subheader("Ingreso de Producción Policial (Sin PII)")

        com_disponibles = COMISARIAS_OFICIALES if es_comando else [com_asignada]
        col1, col2, col3 = st.columns(3)
        com_sel = col1.selectbox("Comisaría", com_disponibles)
        fecha_op = col2.date_input("Fecha Operativa", value=date.today()).strftime("%Y-%m-%d")
        tipo_envio = col3.selectbox(
            "Modalidad de Envío",
            ["TIEMPO_REAL", "CIERRE_23H"],
            format_func=lambda x: "Envío en Tiempo Real (En curso)" if x == "TIEMPO_REAL" else "Cierre Oficial del Día (Antes de 23:00 h)",
        )

        st.markdown("**Agregar ítem al lote actual**")
        c_f1, c_f2, c_f3, c_f4 = st.columns([2.5, 1.2, 1.3, 2.5])
        fmt_sel = c_f1.selectbox("Formato", FORMATOS_PILOTO)
        cant_val = c_f2.number_input("Cantidad", min_value=0, max_value=10000, value=1, step=1)
        monto_val = c_f3.number_input("Monto S/ (si aplica)", min_value=0.0, value=0.0, step=10.0)
        det_val = c_f4.text_input("Tipología / modalidad (sin DNI ni nombres)", placeholder="Ej. Extorsión transportistas / Granadas")

        if st.button("➕ Agregar ítem al envío"):
            st.session_state.borrador_items.append(
                {
                    "formato": fmt_sel,
                    "cantidad": int(cant_val),
                    "monto_soles": float(monto_val),
                    "tipologia_detalle": det_val,
                }
            )

        if st.session_state.borrador_items:
            st.dataframe(pd.DataFrame(st.session_state.borrador_items), width="stretch")
            obs_envio = st.text_input("Observación del envío o cierre (opcional)", "")
            b1, b2 = st.columns(2)
            if b1.button("✅ Validar, Anonimizar y Enviar a División", type="primary"):
                ok, msj, id_env = registrar_envio_piloto(
                    usuario=usr["usuario"],
                    rol=rol,
                    comisaria=com_sel,
                    fecha_operativa=fecha_op,
                    tipo_envio=tipo_envio,
                    items=st.session_state.borrador_items,
                    observacion=obs_envio,
                )
                if ok:
                    st.success(msj)
                    st.session_state.borrador_items = []
                else:
                    st.error(msj)
            if b2.button("🗑️ Limpiar borrador"):
                st.session_state.borrador_items = []
                st.rerun()
        else:
            st.info("Agrega uno o más ítems para preparar el envío o el cierre de las 23:00 h.")


# --- PESTAÑA CONSOLIDADO ANONIMIZADO ---
with tabs[idx_tab]:
    idx_tab += 1
    st.subheader("Producción Consolidada y Anonimizada (Vista por Rol)")

    if es_comando:
        df_prod = _cargar_df("SELECT * FROM produccion_anonimizada ORDER BY id_registro DESC")
    else:
        df_prod = _cargar_df(
            "SELECT * FROM produccion_anonimizada WHERE comisaria = ? ORDER BY id_registro DESC",
            (com_asignada,),
        )

    if df_prod.empty:
        st.info("Aún no hay registros anonimizados cargados en este ámbito.")
    else:
        k1, k2, k3 = st.columns(3)
        k1.metric("Registros Cargados", len(df_prod))
        k2.metric("Cantidad Total Acumulada", int(df_prod["cantidad"].sum()))
        k3.metric("Monto Total (S/)", f"S/ {df_prod['monto_soles'].sum():,.2f}")
        st.dataframe(df_prod, width="stretch")


# --- PESTAÑA BITÁCORA DE ENVÍOS ---
with tabs[idx_tab]:
    st.subheader("Bitácora de Envíos en Tiempo Real y Cierres (23:00 h)")
    if es_comando:
        df_bit = _cargar_df("SELECT * FROM bitacora_envios ORDER BY id_envio DESC")
    else:
        df_bit = _cargar_df(
            "SELECT * FROM bitacora_envios WHERE comisaria = ? ORDER BY id_envio DESC",
            (com_asignada,),
        )

    if df_bit.empty:
        st.info("No hay envíos registrados en la bitácora.")
    else:
        st.dataframe(df_bit, width="stretch")