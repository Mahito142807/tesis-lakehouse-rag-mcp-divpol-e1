from datetime import datetime, time
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3

BASE_DIR = Path(r"C:\proyectos\tesis_rag_mcp")
DB_PATH = BASE_DIR / "piloto_division" / "piloto_divpol.sqlite"

COMISARIAS_OFICIALES = [
    "COMISARIA PNP 10 DE OCTUBRE",
    "COMISARIA PNP BAYOVAR",
    "COMISARIA PNP CAJA DE AGUA",
    "COMISARIA PNP CANTO REY",
    "COMISARIA PNP HUAYRONA",
    "COMISARIA PNP MARISCAL CACERES",
    "COMISARIA PNP SANTA ELIZABETH",
    "COMISARIA PNP ZARATE",
]

FORMATOS_PILOTO = [
    "02 - Operativos Realizados",
    "03 - Detenidos Flagrancia",
    "04 - Detenidos Requisitoriados",
    "05 - Retenidos Menores",
    "07 - Bandas Criminales",
    "11 - Incautación Dinero",
    "12 - Incautación Explosivos/Granadas",
    "13 - Incautación Celulares",
    "14 - Homicidios",
    "Anexo 10 - Puestos Fijos",
]

HORA_CIERRE_OFICIAL = time(23, 0, 0)


def _hash_password(password: str, salt: str | None = None) -> str:
    if salt is None:
        salt = os.urandom(16).hex()
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
    return f"{salt}${dk.hex()}"


def _verificar_password(password: str, stored_hash: str) -> bool:
    try:
        salt, hex_hash = stored_hash.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000)
        return hashlib.compare_digest(dk.hex(), hex_hash)
    except Exception:
        return False


def get_conn() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS usuarios_piloto (
            id_usuario INTEGER PRIMARY KEY AUTOINCREMENT,
            usuario TEXT UNIQUE NOT NULL,
            nombre_rol TEXT NOT NULL,
            rol TEXT NOT NULL, -- ESTADISTICO_COMISARIA | JEFE_DIVISION | ADMIN_PILOTO
            comisaria_asignada TEXT, -- NULL o 'TODAS' para Comando/Admin
            password_hash TEXT NOT NULL,
            activo INTEGER NOT NULL DEFAULT 1
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS bitacora_envios (
            id_envio INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp_envio TEXT NOT NULL,
            usuario TEXT NOT NULL,
            rol TEXT NOT NULL,
            comisaria TEXT NOT NULL,
            fecha_operativa TEXT NOT NULL,
            tipo_envio TEXT NOT NULL, -- TIEMPO_REAL | CIERRE_23H
            estado_corte TEXT NOT NULL, -- EN_CURSO | CERRADO_OFICIAL | EXTEMPORANEO
            cantidad_registros INTEGER NOT NULL,
            hash_payload TEXT NOT NULL,
            observacion TEXT
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS produccion_anonimizada (
            id_registro INTEGER PRIMARY KEY AUTOINCREMENT,
            id_envio INTEGER NOT NULL,
            timestamp_ingesta TEXT NOT NULL,
            comisaria TEXT NOT NULL,
            fecha_operativa TEXT NOT NULL,
            formato TEXT NOT NULL,
            tipologia_detalle TEXT NOT NULL,
            cantidad INTEGER NOT NULL,
            monto_soles REAL NOT NULL DEFAULT 0.0,
            estado_corte TEXT NOT NULL,
            usuario_registro TEXT NOT NULL,
            FOREIGN KEY (id_envio) REFERENCES bitacora_envios (id_envio)
        )
        """
    )

    # Usuarios iniciales del piloto (solo para pruebas locales)
    usuarios_semilla = [
        ("coronel_divpol", "Coronel Jefe DIVPOL Este 1", "JEFE_DIVISION", "TODAS", "Divpol2026*"),
        ("admin_piloto", "Administrador del Piloto", "ADMIN_PILOTO", "TODAS", "Admin2026*"),
        ("est_bayovar", "Estadístico Comisaría Bayovar", "ESTADISTICO_COMISARIA", "COMISARIA PNP BAYOVAR", "Bayovar2026*"),
        ("est_zarate", "Estadístico Comisaría Zárate", "ESTADISTICO_COMISARIA", "COMISARIA PNP ZARATE", "Zarate2026*"),
        ("est_cantorey", "Estadístico Comisaría Canto Rey", "ESTADISTICO_COMISARIA", "COMISARIA PNP CANTO REY", "Canto2026*"),
        ("est_huayrona", "Estadístico Comisaría Huayrona", "ESTADISTICO_COMISARIA", "COMISARIA PNP HUAYRONA", "Huayrona2026*"),
    ]

    for u, desc, rol, com, pwd in usuarios_semilla:
        cur.execute("SELECT id_usuario FROM usuarios_piloto WHERE usuario = ?", (u,))
        if cur.fetchone() is None:
            cur.execute(
                """
                INSERT INTO usuarios_piloto (usuario, nombre_rol, rol, comisaria_asignada, password_hash)
                VALUES (?, ?, ?, ?, ?)
                """,
                (u, desc, rol, com, _hash_password(pwd)),
            )

    conn.commit()
    conn.close()


def autenticar_usuario(usuario: str, password: str) -> dict | None:
    init_db()
    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        SELECT id_usuario, usuario, nombre_rol, rol, comisaria_asignada, password_hash, activo
        FROM usuarios_piloto
        WHERE lower(trim(usuario)) = lower(trim(?)) AND activo = 1
        """,
        (usuario,),
    )
    row = cur.fetchone()
    conn.close()
    if row and _verificar_password(password, row["password_hash"]):
        return dict(row)
    return None


def sanitizar_texto_sin_pii(texto: str) -> str:
    """Elimina o enmascara posibles DNI (8 dígitos), correos o patrones sensibles en notas breves."""
    if not texto:
        return "SIN DETALLE"
    limpio = re.sub(r"\b\d{8}\b", "[DNI_OCULTO]", texto)
    limpio = re.sub(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", "[CORREO_OCULTO]", limpio)
    return limpio.strip()[:160]


def validar_y_anonimizar_lote(
    comisaria: str,
    fecha_operativa: str,
    tipo_envio: str,
    items: list[dict],
    hora_actual: time | None = None,
) -> tuple[bool, str, list[dict], str]:
    """
    Valida reglas de negocio/esquema y anonimiza campos sensibles (PII).
    Retorna: (es_valido, mensaje, items_anonimizados, estado_corte)
    """
    if comisaria not in COMISARIAS_OFICIALES:
        return False, "Comisaría fuera del catálogo oficial de DIVPOL Este 1.", [], "RECHAZADO"

    try:
        datetime.strptime(fecha_operativa, "%Y-%m-%d")
    except ValueError:
        return False, "Fecha operativa inválida (formato esperado YYYY-MM-DD).", [], "RECHAZADO"

    if not items:
        return False, "Debe ingresar al menos un registro de producción.", [], "RECHAZADO"

    ahora = hora_actual or datetime.now().time()
    if tipo_envio == "CIERRE_23H":
        estado_corte = "CERRADO_OFICIAL" if ahora <= HORA_CIERRE_OFICIAL else "EXTEMPORANEO"
    else:
        estado_corte = "EN_CURSO"

    items_limpios: list[dict] = []
    for idx, item in enumerate(items, start=1):
        formato = str(item.get("formato", "")).strip()
        if formato not in FORMATOS_PILOTO:
            return False, f"Fila {idx}: formato no válido.", [], "RECHAZADO"

        try:
            cantidad = int(item.get("cantidad", 0))
            monto = float(item.get("monto_soles", 0.0))
        except (TypeError, ValueError):
            return False, f"Fila {idx}: cantidad o monto inválido.", [], "RECHAZADO"

        if cantidad < 0 or monto < 0:
            return False, f"Fila {idx}: no se permiten cantidades o montos negativos.", [], "RECHAZADO"

        # Se excluyen intencionalmente campos PII como dni, nombre_intervenido, telefono o placa_personal
        tipologia = sanitizar_texto_sin_pii(str(item.get("tipologia_detalle", "")))

        items_limpios.append(
            {
                "comisaria": comisaria,
                "fecha_operativa": fecha_operativa,
                "formato": formato,
                "tipologia_detalle": tipologia,
                "cantidad": cantidad,
                "monto_soles": round(monto, 2),
                "estado_corte": estado_corte,
            }
        )

    return True, "Validación y anonimización correctas.", items_limpios, estado_corte


def registrar_envio_piloto(
    usuario: str,
    rol: str,
    comisaria: str,
    fecha_operativa: str,
    tipo_envio: str,
    items: list[dict],
    observacion: str = "",
) -> tuple[bool, str, int | None]:
    init_db()
    ok, msg, items_limpios, estado_corte = validar_y_anonimizar_lote(
        comisaria=comisaria,
        fecha_operativa=fecha_operativa,
        tipo_envio=tipo_envio,
        items=items,
    )
    if not ok:
        return False, msg, None

    ahora_dt = datetime.now()
    ts_str = ahora_dt.strftime("%Y-%m-%d %H:%M:%S")
    payload_str = json.dumps(items_limpios, ensure_ascii=False, sort_keys=True)
    hash_payload = hashlib.sha256(payload_str.encode("utf-8")).hexdigest()[:16]
    obs_limpia = sanitizar_texto_sin_pii(observacion)

    conn = get_conn()
    cur = conn.cursor()
    cur.execute(
        """
        INSERT INTO bitacora_envios (
            timestamp_envio, usuario, rol, comisaria, fecha_operativa,
            tipo_envio, estado_corte, cantidad_registros, hash_payload, observacion
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            ts_str,
            usuario,
            rol,
            comisaria,
            fecha_operativa,
            tipo_envio,
            estado_corte,
            len(items_limpios),
            hash_payload,
            obs_limpia,
        ),
    )
    id_envio = cur.lastrowid

    for r in items_limpios:
        cur.execute(
            """
            INSERT INTO produccion_anonimizada (
                id_envio, timestamp_ingesta, comisaria, fecha_operativa,
                formato, tipologia_detalle, cantidad, monto_soles,
                estado_corte, usuario_registro
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                id_envio,
                ts_str,
                r["comisaria"],
                r["fecha_operativa"],
                r["formato"],
                r["tipologia_detalle"],
                r["cantidad"],
                r["monto_soles"],
                r["estado_corte"],
                usuario,
            ),
        )

    conn.commit()
    conn.close()
    return True, f"Envío #{id_envio} registrado con estado '{estado_corte}' (sin PII).", id_envio