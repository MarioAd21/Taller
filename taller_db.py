"""Base de datos del taller (SQLite)."""
import sqlite3
from pathlib import Path

import inventario
import opciones
import presupuesto
import tecnicos

ESQUEMA = """
CREATE TABLE IF NOT EXISTS clientes (
    rut TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    celular TEXT, telefono TEXT,
    domicilio TEXT, numero TEXT, depto TEXT, block TEXT,
    comuna TEXT, ciudad TEXT,
    villa TEXT, sector TEXT, email TEXT
);

-- La orden guarda su propia copia de los datos del cliente: una orden antigua
-- se reimprime igual aunque el cliente cambie despues de direccion o telefono.
CREATE TABLE IF NOT EXISTS ordenes (
    numero_orden INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'Recibida',
    recepcionista TEXT NOT NULL,
    tecnico TEXT,
    rut TEXT,
    nombre TEXT NOT NULL,
    celular TEXT, telefono TEXT,
    domicilio TEXT, numero TEXT, depto TEXT, block TEXT,
    comuna TEXT, ciudad TEXT,
    producto TEXT NOT NULL,
    marca_modelo TEXT,
    numero_serie TEXT,
    boleta TEXT,
    reclamo TEXT NOT NULL,
    valor_revision INTEGER NOT NULL DEFAULT 0,
    villa TEXT, sector TEXT, email TEXT,
    diagnostico TEXT, solucion TEXT, estado_artefacto TEXT,
    version INTEGER NOT NULL DEFAULT 0
);

-- Cada cambio de estado, para llenar la tabla STATUS / FECHA / TEC. de la ficha.
CREATE TABLE IF NOT EXISTS historial (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    numero_orden INTEGER NOT NULL,
    estado TEXT NOT NULL,
    fecha TEXT NOT NULL,
    tecnico TEXT
);
"""

# Columnas agregadas despues de la primera version.
COLUMNAS_NUEVAS = {
    "clientes": {"villa": "TEXT", "sector": "TEXT", "email": "TEXT"},
    "ordenes": {
        "villa": "TEXT", "sector": "TEXT", "email": "TEXT",
        "diagnostico": "TEXT", "solucion": "TEXT", "estado_artefacto": "TEXT",
        "version": "INTEGER NOT NULL DEFAULT 0",
        # Vacio: se cobra lo que suma el presupuesto. El motivo no se imprime.
        "total_ajustado": "INTEGER", "motivo_ajuste": "TEXT",
    },
    "repuestos": {"costo": "INTEGER NOT NULL DEFAULT 0"},
    "lineas": {"costo": "INTEGER NOT NULL DEFAULT 0"},
}

CAMPOS_TALLER = ("tecnico", "diagnostico", "solucion", "estado_artefacto", "boleta")

CAMPOS_CLIENTE = (
    "rut", "nombre", "celular", "telefono", "domicilio",
    "numero", "depto", "block", "comuna", "ciudad", "villa", "sector", "email",
)
CAMPOS_ORDEN = CAMPOS_CLIENTE + (
    "fecha", "recepcionista", "tecnico", "producto", "marca_modelo",
    "numero_serie", "boleta", "reclamo", "valor_revision",
)


def conectar(ruta):
    conn = sqlite3.connect(ruta, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def crear(ruta):
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    conn = conectar(ruta)
    with conn:
        conn.executescript(ESQUEMA)
        conn.executescript(inventario.ESQUEMA)
        conn.executescript(presupuesto.ESQUEMA)
        conn.executescript(tecnicos.ESQUEMA)
        # Bases creadas con una version anterior.
        for tabla, columnas in COLUMNAS_NUEVAS.items():
            existentes = {f["name"] for f in conn.execute(f"PRAGMA table_info({tabla})")}
            for columna, tipo in columnas.items():
                if columna not in existentes:
                    conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {columna} {tipo}")
        conn.execute(
            "INSERT INTO historial (numero_orden, estado, fecha, tecnico) "
            "SELECT numero_orden, estado, fecha, tecnico FROM ordenes "
            "WHERE numero_orden NOT IN (SELECT numero_orden FROM historial)"
        )
        _fijar_numeracion(conn, opciones.PRIMER_NUMERO)
    conn.close()


def _fijar_numeracion(conn, primero):
    """La proxima orden sera al menos la numero `primero`. Nunca retrocede."""
    conn.execute(
        "INSERT INTO sqlite_sequence (name, seq) SELECT 'ordenes', 0 "
        "WHERE NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name = 'ordenes')"
    )
    conn.execute(
        "UPDATE sqlite_sequence SET seq = MAX(seq, ?) WHERE name = 'ordenes'",
        (primero - 1,),
    )


def guardar_orden(conn, datos):
    """Guarda la orden (y el cliente, si tiene RUT). Devuelve el numero de orden."""
    with conn:
        if datos["rut"]:
            columnas = ", ".join(CAMPOS_CLIENTE)
            marcas = ", ".join("?" * len(CAMPOS_CLIENTE))
            cambios = ", ".join(f"{c}=excluded.{c}" for c in CAMPOS_CLIENTE[1:])
            conn.execute(
                f"INSERT INTO clientes ({columnas}) VALUES ({marcas}) "
                f"ON CONFLICT(rut) DO UPDATE SET {cambios}",
                [datos[c] for c in CAMPOS_CLIENTE],
            )
        columnas = ", ".join(CAMPOS_ORDEN)
        marcas = ", ".join("?" * len(CAMPOS_ORDEN))
        cursor = conn.execute(
            f"INSERT INTO ordenes ({columnas}) VALUES ({marcas})",
            [datos[c] for c in CAMPOS_ORDEN],
        )
        _anotar(conn, cursor.lastrowid, "Recibida", datos["fecha"], datos["tecnico"])
    return cursor.lastrowid


def _anotar(conn, numero, estado, fecha, tecnico):
    conn.execute(
        "INSERT INTO historial (numero_orden, estado, fecha, tecnico) VALUES (?, ?, ?, ?)",
        (numero, estado, fecha, tecnico),
    )


def historial(conn, numero):
    return conn.execute(
        "SELECT * FROM historial WHERE numero_orden = ? ORDER BY id", (numero,)
    ).fetchall()


def actualizar_taller(conn, numero, datos, estado, version, fecha):
    """Guarda el trabajo del tecnico.

    Devuelve False si otra persona guardo la orden despues de que se abrio.
    """
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        anterior = conn.execute(
            "SELECT estado FROM ordenes WHERE numero_orden = ?", (numero,)
        ).fetchone()
        cambios = ", ".join(f"{c} = ?" for c in CAMPOS_TALLER)
        cursor = conn.execute(
            f"UPDATE ordenes SET {cambios}, estado = ?, version = version + 1 "
            "WHERE numero_orden = ? AND version = ?",
            [datos[c] for c in CAMPOS_TALLER] + [estado, numero, version],
        )
        if cursor.rowcount == 0:
            return False
        presupuesto.ajustar_stock(conn, numero, estado)
        if estado != anterior["estado"]:
            _anotar(conn, numero, estado, fecha, datos["tecnico"])
    return True
