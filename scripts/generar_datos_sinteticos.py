from pathlib import Path
import random
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

BASE_DIR = Path(r"C:\proyectos\tesis_rag_mcp")
OUT_DIR = BASE_DIR / "data_raw_sintetica"
OUT_DIR.mkdir(parents=True, exist_ok=True)

COMISARIAS = [
    "Comisaria Santa Elizabeth",
    "Comisaria Canto Rey",
    "Comisaria Zarate",
    "Comisaria Bayovar",
    "Comisaria Huayrona",
    "Comisaria Mariscal Caceres",
    "Comisaria Caja de Agua",
    "Comisaria 10 de Octubre",
]

PLACAS = [f"EPP-{100 + i}" for i in range(16)]
GRIFOS = ["Grifo Central SJL", "Estacion Proceres", "Grifo Wiesse", "Estacion Canto Grande"]
NACIONALIDADES = ["Peruana", "Venezolana", "Colombiana", "Otras"]
ARMAS = ["Arma de fuego", "Arma blanca", "Objeto contundente"]
BANDAS = [
    "Los Gallegos del Este",
    "La Nueva Generacion de Wiesse",
    "Los Cobradores de Canto Grande",
    "Banda del Cono Este",
]

start_dt = datetime(2026, 7, 1, 0, 0, 0)

# 1. Combustible (estructura de 46 columnas estilo reporte transaccional)
cols_46 = [
    "id_transaccion", "fecha_hora_trx", "fecha_trx", "hora_trx", "ruc_estacion",
    "razon_social_estacion", "codigo_estacion", "nombre_estacion", "distrito_estacion",
    "provincia_estacion", "departamento_estacion", "nro_terminal", "nro_lote",
    "nro_autorizacion", "cod_respuesta", "estado_trx", "tipo_tarjeta",
    "codigo_unidad_ejecutora", "nombre_unidad", "division_policial", "comisaria",
    "placa_vehiculo", "tipo_vehiculo", "tipo_combustible", "codigo_producto",
    "descripcion_producto", "cantidad_galones", "precio_unitario_soles",
    "monto_total_soles", "odometro_reportado_km", "odometro_anterior_km",
    "recorrido_declarado_km", "rendimiento_km_gal", "turno_servicio",
    "dni_conductor_hash", "nombre_conductor_anon", "modalidad_abastecimiento",
    "observacion_operativa", "alerta_control", "mes_proceso", "anio_proceso",
    "fuente_reporte", "estado_conciliacion", "motivo_observacion", "usuario_carga",
    "fecha_carga_sistema"
]

filas_comb = []
for i in range(1, 241):
    dt = start_dt + timedelta(hours=int(np.random.exponential(8)))
    com = random.choice(COMISARIAS)
    placa = random.choice(PLACAS)
    grifo = random.choice(GRIFOS)
    gal = round(float(np.random.uniform(6.5, 18.0)), 2)
    precio = 15.80 if i % 4 != 0 else 11.40
    monto = round(gal * precio, 2)
    odo_ant = random.randint(25000, 95000)
    # Inyectar algunas inconsistencias intencionales para auditoría
    anomalia = (i % 17 == 0)
    recorrido = random.randint(5, 18) if anomalia else round(gal * random.uniform(14, 24), 1)
    odo_act = round(odo_ant + recorrido, 1)
    rend = round(recorrido / gal, 2) if gal > 0 else 0.0

    fila = {
        "id_transaccion": f"TRX-{i:06d}",
        "fecha_hora_trx": dt.strftime("%Y-%m-%d %H:%M:%S"),
        "fecha_trx": dt.strftime("%Y-%m-%d"),
        "hora_trx": dt.strftime("%H:%M:%S"),
        "ruc_estacion": f"20{random.randint(100000000, 999999999)}"[:11],
        "razon_social_estacion": f"{grifo.upper()} S.A.C.",
        "codigo_estacion": f"EST-{GRIFOS.index(grifo)+1:03d}",
        "nombre_estacion": grifo,
        "distrito_estacion": "San Juan de Lurigancho",
        "provincia_estacion": "Lima",
        "departamento_estacion": "Lima",
        "nro_terminal": f"POS-{random.randint(100, 999)}",
        "nro_lote": f"LT-{random.randint(10, 99)}",
        "nro_autorizacion": f"AUT-{random.randint(100000, 999999)}",
        "cod_respuesta": "00",
        "estado_trx": "APROBADA",
        "tipo_tarjeta": "FLOTA_INSTITUCIONAL",
        "codigo_unidad_ejecutora": "008_DIRTIC_SINT",
        "nombre_unidad": "Region Policial Lima - DIVPOL Este 1",
        "division_policial": "DIVPOL Este 1",
        "comisaria": com,
        "placa_vehiculo": placa,
        "tipo_vehiculo": "Patrullero Inteligente" if int(placa[-3:]) % 2 == 0 else "Camioneta Operativa",
        "tipo_combustible": "Gasohol Regular" if i % 4 != 0 else "GNV_SINT",
        "codigo_producto": "PROD-01" if i % 4 != 0 else "PROD-02",
        "descripcion_producto": "Combustible Vehicular Sintetico",
        "cantidad_galones": gal,
        "precio_unitario_soles": precio,
        "monto_total_soles": monto,
        "odometro_reportado_km": odo_act,
        "odometro_anterior_km": odo_ant,
        "recorrido_declarado_km": recorrido,
        "rendimiento_km_gal": rend,
        "turno_servicio": "Manana" if 6 <= dt.hour < 14 else ("Tarde" if 14 <= dt.hour < 22 else "Noche"),
        "dni_conductor_hash": f"HASH_{random.randint(100000, 999999)}",
        "nombre_conductor_anon": f"Efectivo_Sint_{random.randint(1, 60):02d}",
        "modalidad_abastecimiento": "Directo_Estacion",
        "observacion_operativa": "Fuera de rango esperado" if anomalia else "Abastecimiento regular",
        "alerta_control": "REVISAR_RENDIMIENTO" if anomalia else "NORMAL",
        "mes_proceso": dt.strftime("%m"),
        "anio_proceso": dt.strftime("%Y"),
        "fuente_reporte": "REPORTE_TRANSACCIONAL_46COL_SINT",
        "estado_conciliacion": "PENDIENTE",
        "motivo_observacion": "Baja relacion km/galon frente a patron" if anomalia else "",
        "usuario_carga": "admin_sint",
        "fecha_carga_sistema": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    filas_comb.append([fila[c] for c in cols_46])

df_comb = pd.DataFrame(filas_comb, columns=cols_46)
assert len(df_comb.columns) == 46
df_comb.to_csv(OUT_DIR / "combustible_46col_sintetico.csv", index=False, encoding="utf-8-sig")

# 2. Patrullaje y GPS (estilo SICOOP / puntos críticos)
filas_patr = []
for i in range(1, 301):
    dt = start_dt + timedelta(hours=i * 6)
    com = random.choice(COMISARIAS)
    placa = random.choice(PLACAS)
    km_gps = round(float(np.random.uniform(35.0, 140.0)), 1)
    cumpl = round(float(np.random.uniform(65.0, 100.0)), 1)
    if "Santa Elizabeth" in com and i % 5 == 0:
        cumpl = round(float(np.random.uniform(45.0, 68.0)), 1)
    filas_patr.append({
        "id_patrullaje": f"PAT-{i:06d}",
        "fecha": dt.strftime("%Y-%m-%d"),
        "turno": "Manana" if 6 <= dt.hour < 14 else ("Tarde" if 14 <= dt.hour < 22 else "Noche"),
        "division_policial": "DIVPOL Este 1",
        "comisaria": com,
        "sector_o_punto_critico": "Sector Santa Elizabeth" if "Santa Elizabeth" in com else f"Punto Critico SJL-{random.randint(1, 25):02d}",
        "placa_vehiculo": placa,
        "km_recorridos_gps": km_gps,
        "pct_cumplimiento_cuadrante": cumpl,
        "microincidentes_registrados": random.randint(0, 4) if "Santa Elizabeth" in com else random.randint(0, 2),
    })

pd.DataFrame(filas_patr).to_csv(OUT_DIR / "patrullaje_gps_sintetico.csv", index=False, encoding="utf-8-sig")

# 3. Delitos / Incidentes (homicidios y extorsiones)
filas_del = []
for i in range(1, 181):
    dt = start_dt + timedelta(days=random.randint(0, 90), hours=random.randint(0, 23))
    com = random.choice(COMISARIAS)
    es_homicidio = (i % 6 == 0)
    tipologia = "Homicidio" if es_homicidio else ("Extorsion a transportistas" if i % 2 == 0 else "Hurto / Microincidente")
    arma = "Arma de fuego" if (es_homicidio and i % 5 != 0) else ("Arma blanca" if es_homicidio else "No aplica")
    nac = "Venezolana" if (es_homicidio and i % 3 == 0) else ("Peruana" if i % 4 != 0 else "Colombiana")
    banda = random.choice(BANDAS) if tipologia == "Extorsion a transportistas" else "No identificada"
    filas_del.append({
        "id_incidente": f"INC-{i:06d}",
        "fecha_hora": dt.strftime("%Y-%m-%d %H:%M:%S"),
        "trimestre": f"T{((dt.month - 1)//3) + 1}-{dt.year}",
        "division_policial": "DIVPOL Este 1",
        "comisaria": com,
        "tipologia": tipologia,
        "arma_utilizada": arma,
        "nacionalidad_presunto_autor": nac,
        "banda_asociada": banda,
        "victima_transportista": 1 if tipologia == "Extorsion a transportistas" else 0,
    })

pd.DataFrame(filas_del).to_csv(OUT_DIR / "incidentes_delitos_sintetico.csv", index=False, encoding="utf-8-sig")

# 4. Notas informativas de inteligencia (corpus textual para RAG)
notas = []
for i in range(1, 41):
    com = random.choice(COMISARIAS)
    banda = random.choice(BANDAS)
    texto = (
        f"Nota Informativa Sintetica Nro {i:03d}-2026-DIVPOL-E1. "
        f"Jurisdiccion: {com} (San Juan de Lurigancho). "
        f"Se reporta amenaza extorsiva y cobro de cupos a empresas de transporte urbano y colectiveros "
        f"vinculados presuntamente a la banda '{banda}', con mensajes intimidatorios en corredores de "
        f"Av. Proceres de la Independencia, Canto Grande y Wiesse. Se recomienda coordinar patrullaje "
        f"y verificacion de rutas operativas."
    )
    notas.append({
        "id_nota": f"NOTA-{i:04d}",
        "fecha": (start_dt + timedelta(days=i * 2)).strftime("%Y-%m-%d"),
        "division_policial": "DIVPOL Este 1",
        "comisaria": com,
        "banda_mencionada": banda,
        "delito_foco": "Extorsion a transportistas",
        "contenido_nota": texto,
    })

pd.DataFrame(notas).to_csv(OUT_DIR / "notas_inteligencia_sintetico.csv", index=False, encoding="utf-8-sig")
print("Datasets sinteticos generados correctamente en:", OUT_DIR)