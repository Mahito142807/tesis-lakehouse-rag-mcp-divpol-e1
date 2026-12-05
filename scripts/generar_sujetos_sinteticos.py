from pathlib import Path
import random
from deltalake import write_deltalake
from faker import Faker
import pandas as pd

fake = Faker("es_ES")
random.seed(42)

BASE_DIR = Path(r"C:\proyectos\tesis_rag_mcp")
RAW_CSV = BASE_DIR / "data_raw_sintetica" / "sujetos_vinculados_sintetico.csv"
BRONZE_DIR = BASE_DIR / "lakehouse" / "bronze" / "sujetos_vinculados"
SILVER_DIR = BASE_DIR / "lakehouse" / "silver" / "sujetos_vinculados"

for d in [BRONZE_DIR, SILVER_DIR]:
  d.mkdir(parents=True, exist_ok=True)

bandas = [
    "Banda del Cono Este",
    "Los Gallegos del Este",
    "Los Malditos de Bayovar",
    "Los Injertos de Canto Grande",
    "Tren de Aragua - Facción Este",
]
roles = [
    "Cabecilla",
    "Lugarteniente",
    "Cobrador de cupos",
    "Sicario",
    "Coordinador logístico",
]
situaciones = [
    "Detenido",
    "Requisitoriado / Buscado",
    "Prisión preventiva",
    "No habido",
]
nacionalidades = ["Peruana", "Venezolana", "Colombiana", "Ecuatoriana"]
comisarias = [
    "Comisaria 10 de Octubre",
    "Comisaria Bayovar",
    "Comisaria Caja de Agua",
    "Comisaria Canto Rey",
    "Comisaria Huayrona",
    "Comisaria Mariscal Caceres",
    "Comisaria Santa Elizabeth",
    "Comisaria Zarate",
]
alias_pool = [
    "El Chato",
    "Sombra",
    "Culebra",
    "Negro",
    "Cholo",
    "Piraña",
    "Tío",
    "Flaco",
    "Loco",
    "Gato",
    "Nene",
    "Zorro",
    "Toro",
    "Mono",
    "Ruso",
]

registros = []
for i in range(1, 36):
  rol = random.choices(roles, weights=[0.20, 0.20, 0.30, 0.15, 0.15])[0]
  nac = random.choices(nacionalidades, weights=[0.45, 0.35, 0.15, 0.05])[0]
  registros.append({
      "id_sujeto": f"SUJ-{i:03d}",
      "alias": f"'{random.choice(alias_pool)} {fake.first_name()}'",
      "nombre_ficticio": fake.name(),
      "nacionalidad": nac,
      "rol_organizacion": rol,
      "banda_asociada": random.choice(bandas),
      "situacion_juridica": random.choice(situaciones),
      "delito_imputado": random.choice([
          "Extorsión agravada",
          "Extorsión y sicariato",
          "Organización criminal",
      ]),
      "comisaria_clean": random.choice(comisarias),
      "fecha_ultimo_registro": str(
          fake.date_between(start_date="-6m", end_date="today")
      ),
  })

df = pd.DataFrame(registros)
df.to_csv(RAW_CSV, index=False, encoding="utf-8")
write_deltalake(str(BRONZE_DIR), df, mode="overwrite")
write_deltalake(str(SILVER_DIR), df, mode="overwrite")
print(
    "Tabla 'sujetos_vinculados' (Bronze & Silver) creada con éxito. Registros:",
    len(df),
)