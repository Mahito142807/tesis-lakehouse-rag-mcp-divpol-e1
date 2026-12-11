import streamlit as st
from mcp_server.herramientas_10_formatos import (
    obtener_resumen_10_formatos,
    consultar_incautaciones_10f,
    consultar_bandas_y_homicidios_10f,
    consultar_puestos_fijos_10f,
)


def render_seccion_10_formatos() -> None:
    st.subheader("Inteligencia Operativa Integral (10 Formatos PNP - DIVPOL Este 1)")
    st.caption("Datos 100 % sintéticos alineados a los formatos oficiales de operativos, detenidos, bandas, puestos fijos, incautaciones y homicidios.")

    df_res = obtener_resumen_10_formatos()
    if df_res.empty:
        st.warning("Aún no se ha ejecutado `python scripts\\etl_10_formatos.py`.")
        return

    comisarias = ["TODAS"] + sorted(df_res["comisaria_unidad"].dropna().unique().tolist())
    sel_com = st.selectbox("Filtrar por Comisaría / Unidad (DIVPOL Este 1):", comisarias, key="sel_com_10f")

    df_filtrado = obtener_resumen_10_formatos(sel_com)

    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Operativos", int(df_filtrado["total_operativos"].sum()))
    c2.metric("Detenidos en Op.", int(df_filtrado["detenidos_en_op"].sum()))
    c3.metric("Puestos Fijos", int(df_filtrado["total_puestos_fijos"].sum()))
    c4.metric("Homicidios", int(df_filtrado["total_homicidios"].sum()))
    c5.metric("Soles Incautados", f"S/ {df_filtrado['total_soles_incautados'].sum():,.2f}")

    st.markdown("#### Consolidado por Comisaría (Capa Gold)")
    st.dataframe(df_filtrado, use_container_width=True, hide_index=True)

    tab1, tab2, tab3 = st.tabs(["Incautaciones (Dinero / Explosivos / Celulares)", "Bandas y Homicidios", "Puestos Fijos (Anexo 10)"])

    with tab1:
        inc = consultar_incautaciones_10f(sel_com)
        if inc.get("resumen"):
            st.dataframe(inc["resumen"], use_container_width=True, hide_index=True)
            st.markdown("**Detalle de registros recientes:**")
            st.dataframe(inc["muestra"], use_container_width=True, hide_index=True)

    with tab2:
        bh = consultar_bandas_y_homicidios_10f(sel_com)
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown("**Integrantes de Bandas Desarticuladas**")
            st.dataframe(bh["bandas"], use_container_width=True, hide_index=True)
        with col_b:
            st.markdown("**Registros de Homicidios**")
            st.dataframe(bh["homicidios"], use_container_width=True, hide_index=True)

    with tab3:
        df_pf = consultar_puestos_fijos_10f(sel_com)
        st.dataframe(df_pf, use_container_width=True, hide_index=True)