# Prototipo Lakehouse + RAG + MCP - DIVPOL Este 1 (SJL)

Prototipo local de investigacion para tesis de Maestria en Ingenieria de Sistemas (UNFV), orientado al analisis operativo y de incidencia delictiva en DIVPOL Este 1 - San Juan de Lurigancho.

> **Nota:** Todos los conjuntos de datos y registros incluidos en este repositorio son **100%% sinteticos** con fines academicos y de validacion tecnica.

## Arquitectura General
- **Data Lakehouse (Bronze / Silver / Gold):** Almacenamiento local con Delta Lake y consultas analiticas con DuckDB.
- **RAG (Retrieval-Augmented Generation):** Indexacion semantica de notas de inteligencia en ChromaDB.
- **Servidor MCP (Model Context Protocol):** Exposicion de herramientas para consulta analitica, sujetos/extorsion, combustible, inteligencia y resumen por comisaria.
- **Interfaz Visual:** Tablero interactivo en Streamlit (`app/dashboard_tesis.py`).

## Ejecucion Local (Windows)
1. Activar el entorno virtual `.venv` e instalar dependencias necesarias.
2. Generar datos sinteticos y ejecutar el pipeline ETL / indexacion RAG.
3. Iniciar el tablero: `python -m streamlit run app/dashboard_tesis.py`
