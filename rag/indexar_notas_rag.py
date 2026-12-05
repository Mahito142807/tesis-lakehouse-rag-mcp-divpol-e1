from pathlib import Path
import chromadb
import pandas as pd

BASE_DIR = Path(r"C:\proyectos\tesis_rag_mcp")
NOTAS_CSV = BASE_DIR / "data_raw_sintetica" / "notas_inteligencia_sintetico.csv"
CHROMA_DIR = BASE_DIR / "rag" / "chroma_db"
CHROMA_DIR.mkdir(parents=True, exist_ok=True)

df_notas = pd.read_csv(NOTAS_CSV, dtype=str).fillna("")

client = chromadb.PersistentClient(path=str(CHROMA_DIR))
collection = client.get_or_create_collection(
    name="notas_inteligencia_divpol_e1",
    metadata={"hnsw:space": "cosine"},
)

ids = df_notas["id_nota"].tolist()
documents = df_notas["contenido_nota"].tolist()
metadatas = [
    {
        "id_nota": row["id_nota"],
        "fecha": row["fecha"],
        "division_policial": row["division_policial"],
        "comisaria": row["comisaria"],
        "banda_mencionada": row["banda_mencionada"],
        "delito_foco": row["delito_foco"],
    }
    for _, row in df_notas.iterrows()
]

collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
print(
    f"Coleccion RAG indexada en {CHROMA_DIR}. Total documentos:"
    f" {collection.count()}"
)