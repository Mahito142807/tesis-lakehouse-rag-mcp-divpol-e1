from pathlib import Path
import random
import pandas as pd

RUTA_BASE = Path(__file__).resolve().parent.parent
RUTA_SALIDA = RUTA_BASE / "data_raw_sintetica"

COMISARIAS = [
    "COMISARIA PNP SANTA ELIZABETH",
    "COMISARIA PNP CANTO REY",
    "COMISARIA PNP LA HUAYRONA",
    "COMISARIA PNP BAYOVAR",
    "COMISARIA PNP MARISCAL CACERES",
    "COMISARIA PNP ZARATE",
    "COMISARIA PNP CAJA DE AGUA",
]

PUESTOS = [
    ("AV. PROCERES DE LA INDEPENDENCIA - PARADERO WIESSE", "LINEA 40, TRANSPORTE SJL S.A."),
    ("AV. GRAN CHIMU - PUENTE NUEVO", "LINEA 23, EL RAPIDO"),
    ("AV. CANTO GRANDE - SAN CARLOS", "LINEA 18, HUASCAR"),
    ("AV. MALECON CHECA - LAS FLORES", "LINEA 35, CANTO REY"),
    ("AV. WIESSE - PARADERO BAYOVAR", "LINEA 40, SOL DE ORO"),
]

BANDAS = [
    ("LOS COBRADORES DEL ESTE", "GOTA A GOTA / EXTORSION", "SI"),
    ("LOS RAQUETEROS DE WIESSE", "ROBO AGRAVADO", "NO"),
    ("LA BANDA DE CANTO GRANDE", "EXTORSION A TRANSPORTE", "SI"),
    ("LOS CHACALES DE ZARATE", "RECEPTACION", "NO"),
]

DELITOS = [
    ("PATRIMONIO", "EXTORSION", "EXTORSION AGRAVADA"),
    ("PATRIMONIO", "ROBO AGRAVADO", "ROBO CON ARMA"),
    ("SEGURIDAD PUBLICA", "PELIGRO COMUN", "EXPLOSIVOS"),
    ("VIDA CUERPO Y SALUD", "HOMICIDIO", "HOMICIDIO CALIFICADO"),
]


def generar_10_formatos_csv(n_base: int = 35, seed: int = 2026) -> dict[str, Path]:
    RUTA_SALIDA.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    notas = [f"NI-SINT-DIVPOLE1-{202500 + rng.randint(100, 999)}-{i:02d}" for i in range(1, n_base + 1)]
    fechas = pd.date_range("2025-01-01", "2025-12-31", freq="D").strftime("%Y-%m-%d").tolist()

    out = {}
    out["02_operativos_realizados_sintetico.csv"] = pd.DataFrame([
        {
            "nro": i + 1,
            "fecha_evento": rng.choice(fechas),
            "direccion": "REGION POLICIAL LIMA",
            "divpol": "DIVPOL ESTE 1",
            "comisaria_unidad": rng.choice(COMISARIAS),
            "detenidos_varones": rng.randint(0, 4),
            "detenidos_mujeres": rng.randint(0, 2),
            "departamento": "LIMA",
            "provincia": "LIMA METROPOLITANA",
            "distrito": "SAN JUAN DE LURIGANCHO",
            "delito": rng.choice(DELITOS)[1],
            "modalidad": rng.choice(["PATRULLAJE INTEGRADO", "CONTROL DE IDENTIDAD", "INTERVENCION FOCALIZADA"]),
            "nota_informativa": notas[i % len(notas)],
            "es_sintetico": True,
        }
        for i in range(n_base)
    ])

    filas_03 = []
    for i in range(n_base):
        d = rng.choice(DELITOS)
        b = rng.choice(BANDAS)
        filas_03.append({
            "fecha_evento": rng.choice(fechas),
            "hora_evento": f"{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}",
            "edad": rng.randint(18, 55),
            "genero": rng.choice(["MASCULINO", "FEMENINO"]),
            "nacionalidad": rng.choice(["PERU", "VENEZUELA", "COLOMBIA"]),
            "mas_buscados": rng.choice(["SI", "NO"]),
            "departamento": "LIMA",
            "provincia": "LIMA METROPOLITANA",
            "distrito": "SAN JUAN DE LURIGANCHO",
            "latitud": round(rng.uniform(-12.035, -11.955), 6),
            "longitud": round(rng.uniform(-77.035, -76.975), 6),
            "delito_general": d[0],
            "delito_especifico": d[1],
            "subtipo_delito": d[2],
            "motivo_detencion": rng.choice(["FLAGRANCIA", "DETENCION PRELIMINAR"]),
            "divpol": "DIVPOL ESTE 1",
            "comisaria_unidad": rng.choice(COMISARIAS),
            "nota_informativa": notas[i % len(notas)],
            "banda_criminal": b[0],
            "organizacion_criminal": "NINGUNA" if b[2] == "NO" else "RED SINTETICA ESTE",
            "modalidad_banda": b[1],
            "es_gota_a_gota": b[2],
            "situacion_juridica": rng.choice(["DETENIDO", "PRISION PREVENTIVA", "CITADO"]),
            "es_sintetico": True,
        })
    out["03_detenidos_flagrancia_sintetico.csv"] = pd.DataFrame(filas_03)

    out["04_detenidos_requisitoriados_sintetico.csv"] = pd.DataFrame([
        {
            "fecha_evento": rng.choice(fechas),
            "hora_evento": f"{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}",
            "edad": rng.randint(20, 58),
            "genero": rng.choice(["MASCULINO", "FEMENINO"]),
            "nacionalidad": rng.choice(["PERU", "VENEZUELA"]),
            "mas_buscados": rng.choice(["SI", "NO"]),
            "departamento": "LIMA",
            "provincia": "LIMA METROPOLITANA",
            "distrito": "SAN JUAN DE LURIGANCHO",
            "latitud": round(rng.uniform(-12.035, -11.955), 6),
            "longitud": round(rng.uniform(-77.035, -76.975), 6),
            "delito_general": rng.choice(DELITOS)[0],
            "motivo_detencion": "REQUISITORIA",
            "divpol": "DIVPOL ESTE 1",
            "comisaria_unidad": rng.choice(COMISARIAS),
            "nota_informativa": notas[i % len(notas)],
            "banda_criminal": rng.choice(BANDAS)[0],
            "autoridad_judicial": f"{rng.randint(1, 15)} JUZGADO PENAL LIMA ESTE",
            "es_sintetico": True,
        }
        for i in range(max(15, n_base // 2))
    ])

    out["05_retenidos_menores_sintetico.csv"] = pd.DataFrame([
        {
            "nro": i + 1,
            "fecha_evento": rng.choice(fechas),
            "hora_evento": f"{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}",
            "edad": rng.randint(14, 17),
            "genero": rng.choice(["M", "F"]),
            "nacionalidad": rng.choice(["PERU", "VENEZUELA"]),
            "departamento": "LIMA",
            "provincia": "LIMA METROPOLITANA",
            "distrito": "SAN JUAN DE LURIGANCHO",
            "delito_general": rng.choice(["HURTO AGRAVADO", "ROBO AGRAVADO", "MICROCOMERCIALIZACION"]),
            "motivo_detencion": rng.choice(["FLAGRANCIA", "RETENCION PREVENTIVA"]),
            "divpol": "DIVPOL ESTE 1",
            "comisaria_unidad": rng.choice(COMISARIAS),
            "nota_informativa": notas[i % len(notas)],
            "es_sintetico": True,
        }
        for i in range(max(12, n_base // 3))
    ])

    filas_07 = []
    for bi, (banda, mod_b, gota) in enumerate(BANDAS):
        for m in range(rng.randint(2, 4)):
            filas_07.append({
                "fecha_evento": rng.choice(fechas),
                "hora_evento": f"{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}",
                "edad": rng.randint(20, 48),
                "genero": rng.choice(["MASCULINO", "FEMENINO"]),
                "nacionalidad": rng.choice(["PERU", "VENEZUELA", "COLOMBIA"]),
                "departamento": "LIMA",
                "provincia": "LIMA METROPOLITANA",
                "distrito": "SAN JUAN DE LURIGANCHO",
                "latitud": round(rng.uniform(-12.035, -11.955), 6),
                "longitud": round(rng.uniform(-77.035, -76.975), 6),
                "delito_general": "EXTORSION" if gota == "SI" else "ROBO AGRAVADO",
                "motivo_detencion": "FLAGRANCIA",
                "divpol": "DIVPOL ESTE 1",
                "comisaria_unidad": rng.choice(COMISARIAS),
                "nota_informativa": notas[(bi * 3 + m) % len(notas)],
                "banda_criminal": banda,
                "organizacion_criminal": "RED SINTETICA ESTE" if gota == "SI" else "BANDA LOCAL",
                "modalidad_banda": mod_b,
                "es_gota_a_gota": gota,
                "es_registro_cabecera_banda": "SI" if m == 0 else "NO",
                "es_sintetico": True,
            })
    out["07_bandas_criminales_sintetico.csv"] = pd.DataFrame(filas_07)

    out["11_incautacion_dinero_sintetico.csv"] = pd.DataFrame([
        {
            "nro": i + 1,
            "fecha_evento": rng.choice(fechas),
            "tipo_dinero": rng.choice(["LEGAL", "FALSO"]),
            "vinculado_banda": rng.choice(["SI", "NO"]),
            "departamento": "LIMA",
            "provincia": "LIMA METROPOLITANA",
            "distrito": "SAN JUAN DE LURIGANCHO",
            "monto_soles": round(rng.uniform(150.0, 8500.0), 2),
            "monto_dolares": round(rng.choice([0.0, 0.0, rng.uniform(100.0, 2500.0)]), 2),
            "monto_euros": 0.0,
            "delito_general": rng.choice(["EXTORSION", "DELITOS MONETARIOS", "ROBO AGRAVADO"]),
            "divpol": "DIVPOL ESTE 1",
            "comisaria_unidad": rng.choice(COMISARIAS),
            "nota_informativa": notas[i % len(notas)],
            "es_sintetico": True,
        }
        for i in range(max(15, n_base // 2))
    ])

    out["12_incautacion_explosivos_sintetico.csv"] = pd.DataFrame([
        {
            "nro": i + 1,
            "fecha_evento": rng.choice(fechas),
            "cantidad": rng.randint(1, 3),
            "tipo_explosivo": rng.choice(["GRANADA TIPO PINA", "CARTUCHO DE EMULSION", "MECHA LENTA / DETONADOR"]),
            "divpol": "DIVPOL ESTE 1",
            "comisaria_unidad": rng.choice(COMISARIAS),
            "departamento": "LIMA",
            "provincia": "LIMA METROPOLITANA",
            "distrito": "SAN JUAN DE LURIGANCHO",
            "latitud": round(rng.uniform(-12.035, -11.955), 6),
            "longitud": round(rng.uniform(-77.035, -76.975), 6),
            "nota_informativa": notas[i % len(notas)],
            "delito_general": rng.choice(["EXTORSION", "PELIGRO COMUN"]),
            "es_sintetico": True,
        }
        for i in range(max(10, n_base // 3))
    ])

    out["13_incautacion_celulares_sintetico.csv"] = pd.DataFrame([
        {
            "nro": i + 1,
            "divpol": "DIVPOL ESTE 1",
            "comisaria_unidad": rng.choice(COMISARIAS),
            "fecha_evento": rng.choice(fechas),
            "marca": rng.choice(["SAMSUNG", "XIAOMI", "REDMI", "MOTOROLA", "ZTE"]),
            "modelo": rng.choice(["GALAXY A15", "NOTE 13", "G24", "BLADE A71"]),
            "imei_fisico": f"350000{rng.randint(100000000, 999999999)}",
            "imei_logico": f"350000{rng.randint(100000000, 999999999)}",
            "delito_general": rng.choice(["EXTORSION", "ROBO AGRAVADO", "HURTO"]),
            "situacion_movil": "INCAUTADO",
            "nota_informativa": notas[i % len(notas)],
            "departamento": "LIMA",
            "provincia": "LIMA METROPOLITANA",
            "distrito": "SAN JUAN DE LURIGANCHO",
            "latitud": round(rng.uniform(-12.035, -11.955), 6),
            "longitud": round(rng.uniform(-77.035, -76.975), 6),
            "es_sintetico": True,
        }
        for i in range(max(18, n_base // 2))
    ])

    out["14_homicidios_sintetico.csv"] = pd.DataFrame([
        {
            "fecha_evento": rng.choice(fechas),
            "hora_evento": f"{rng.randint(0, 23):02d}:{rng.randint(0, 59):02d}",
            "region_policial": "REGION POLICIAL LIMA",
            "divpol": "DIVPOL ESTE 1",
            "comisaria_unidad": rng.choice(COMISARIAS),
            "victima_edad": rng.randint(19, 55),
            "victima_genero": rng.choice(["MASCULINO", "FEMENINO"]),
            "victima_nacionalidad": rng.choice(["PERU", "VENEZUELA"]),
            "victima_antecedentes": rng.choice(["SIN REGISTRO", "CON ANTECEDENTES"]),
            "victima_banda": rng.choice(["NO", "EN INVESTIGACION"]),
            "victima_actividad": rng.choice(["TRANSPORTISTA", "COMERCIANTE", "OBRERO", "INDEPENDIENTE"]),
            "delito_especifico": "HOMICIDIO CALIFICADO",
            "modalidad": rng.choice(["SICARIATO", "POR ENCARGO", "EN ROBO"]),
            "movil_hecho": rng.choice(["EXTORSION", "AJUSTE DE CUENTAS", "ROBO"]),
            "medio_empleado": rng.choice(["ARMA DE FUEGO", "ARMA BLANCA"]),
            "zona_cadaver": rng.choice(["VIA PUBLICA", "INMUEBLE"]),
            "distrito": "SAN JUAN DE LURIGANCHO",
            "provincia": "LIMA METROPOLITANA",
            "departamento": "LIMA",
            "autor_genero": rng.choice(["MASCULINO", "NO IDENTIFICADO"]),
            "autor_nacionalidad": rng.choice(["PERU", "VENEZUELA", "NO IDENTIFICADO"]),
            "autor_banda": rng.choice(["EN INVESTIGACION", rng.choice(BANDAS)[0]]),
            "autor_situacion": rng.choice(["NO HABIDO", "EN INVESTIGACION", "DETENIDO"]),
            "nota_informativa": notas[i % len(notas)],
            "es_sintetico": True,
        }
        for i in range(max(10, n_base // 3))
    ])

    filas_10 = []
    for turno, horario in [("TURNO MANANA", "07:00 A 15:00 HORAS"), ("TURNO TARDE", "15:00 A 23:00 HORAS")]:
        for idx_p, (pf, emp) in enumerate(PUESTOS):
            filas_10.append({
                "nro": idx_p + 1,
                "turno": turno,
                "horario": horario,
                "comisaria_unidad": COMISARIAS[idx_p % len(COMISARIAS)],
                "puesto_fijo": pf,
                "distrito": "SAN JUAN DE LURIGANCHO",
                "empresas_transporte": emp,
                "grado_efectivo": rng.choice(["S1 PNP", "S2 PNP", "S3 PNP"]),
                "observaciones": "COBERTURA PREVENTIVA SINTETICA - CONTROL DE RUTAS",
                "es_sintetico": True,
            })
    out["anexo10_puestos_fijos_sintetico.csv"] = pd.DataFrame(filas_10)

    for nombre, df in out.items():
        df.to_csv(RUTA_SALIDA / nombre, index=False, encoding="utf-8-sig")
    return out


if __name__ == "__main__":
    res = generar_10_formatos_csv()
    print(f"Generados {len(res)} CSV en {RUTA_SALIDA}")