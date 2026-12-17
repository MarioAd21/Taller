"""Presupuesto de cada orden y su relacion con el inventario."""
import inventario

ESQUEMA = """
CREATE TABLE IF NOT EXISTS lineas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    numero_orden INTEGER NOT NULL,
    repuesto_id INTEGER,          -- vacio en mano de obra u otros cobros
    descripcion TEXT NOT NULL,
    cantidad INTEGER NOT NULL,
    valor INTEGER NOT NULL,       -- precio por unidad al momento de agregarlo
    descontado INTEGER NOT NULL DEFAULT 0,
    costo INTEGER NOT NULL DEFAULT 0
);
"""

# Mas renglones no caben en la ficha impresa de una hoja.
MAXIMO_LINEAS = 11

# Con la orden en estos estados los repuestos ya salieron del inventario.
ESTADOS_USADOS = ("Reparada", "Entregada")
# El cliente acepto, pero los repuestos todavia estan (o faltan) en el taller.
ESTADOS_COMPROMETIDOS = ("Aprobada", "Esperando repuesto", "En reparación")


class ErrorPresupuesto(Exception):
    """El mensaje se muestra tal cual a la persona."""


def lineas(conn, numero):
    return conn.execute(
        "SELECT l.*, r.codigo, r.cantidad AS stock, r.ubicacion FROM lineas l "
        "LEFT JOIN repuestos r ON r.id = l.repuesto_id "
        "WHERE l.numero_orden = ? ORDER BY l.id",
        (numero,),
    ).fetchall()


def totales(filas, abono, ajustado=None):
    """(subtotal, total). Sin nada agregado quedan vacios, como en el papel.

    Si se ajusto el precio a mano, ese valor reemplaza a la suma.
    """
    if ajustado is not None:
        return ajustado, max(ajustado - abono, 0)
    if not filas:
        return None, None
    subtotal = sum(f["cantidad"] * f["valor"] for f in filas)
    return subtotal, max(subtotal - abono, 0)


def _comprobar_abierta(conn, numero):
    estado = conn.execute(
        "SELECT estado FROM ordenes WHERE numero_orden = ?", (numero,)
    ).fetchone()["estado"]
    if estado in ESTADOS_USADOS:
        raise ErrorPresupuesto(
            f"La orden está «{estado}». Para cambiar el presupuesto, cambie antes su estado."
        )


def agregar(conn, numero, repuesto_id, descripcion, cantidad, valor, costo=0):
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        _comprobar_abierta(conn, numero)
        total = conn.execute(
            "SELECT COUNT(*) FROM lineas WHERE numero_orden = ?", (numero,)
        ).fetchone()[0]
        if total >= MAXIMO_LINEAS:
            raise ErrorPresupuesto(f"La ficha admite hasta {MAXIMO_LINEAS} renglones")
        conn.execute(
            "INSERT INTO lineas (numero_orden, repuesto_id, descripcion, cantidad, valor, costo) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (numero, repuesto_id, descripcion, cantidad, valor, costo),
        )


def quitar(conn, numero, linea_id):
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        _comprobar_abierta(conn, numero)
        conn.execute("DELETE FROM lineas WHERE id = ? AND numero_orden = ?", (linea_id, numero))


def rechazada(conn, numero):
    """True si la ultima decision sobre la orden fue el rechazo del cliente."""
    decisiones = ("Rechazada", "Aprobada", *ESTADOS_COMPROMETIDOS, "Reparada")
    marcas = ", ".join("?" * len(decisiones))
    fila = conn.execute(
        f"SELECT estado FROM historial WHERE numero_orden = ? AND estado IN ({marcas}) "
        "ORDER BY id DESC LIMIT 1",
        (numero, *decisiones),
    ).fetchone()
    return fila is not None and fila["estado"] == "Rechazada"


def ajustar_stock(conn, numero, estado):
    """Descuenta o devuelve repuestos segun el nuevo estado.

    Se llama dentro de la transaccion que cambia el estado: si algo falta,
    no se guarda nada.
    """
    usar = estado in ESTADOS_USADOS
    if estado == "Entregada" and rechazada(conn, numero):
        usar = False  # se devuelve el artefacto sin instalar los repuestos
    pendientes = conn.execute(
        "SELECT * FROM lineas WHERE numero_orden = ? AND repuesto_id IS NOT NULL "
        "AND descontado = ?",
        (numero, 0 if usar else 1),
    ).fetchall()
    for linea in pendientes:
        tipo = "Salida" if usar else "Entrada"
        nota = f"Orden {numero:05d}" if usar else f"Devuelto, orden {numero:05d}"
        if not inventario.anotar_movimiento(
            conn, linea["repuesto_id"], tipo, linea["cantidad"], nota
        ):
            raise ErrorPresupuesto(
                f"No hay stock suficiente de «{linea['descripcion']}». Registre la "
                "entrada o el conteo en Repuestos y vuelva a guardar."
            )
        conn.execute(
            "UPDATE lineas SET descontado = ? WHERE id = ?", (int(usar), linea["id"])
        )


def faltantes(conn):
    """Repuestos que las ordenes aprobadas necesitan y no alcanzan."""
    marcas = ", ".join("?" * len(ESTADOS_COMPROMETIDOS))
    return conn.execute(
        "SELECT r.id, r.codigo, r.nombre, r.cantidad, SUM(l.cantidad) AS necesarios, "
        "GROUP_CONCAT(DISTINCT printf('%05d', l.numero_orden)) AS ordenes "
        "FROM lineas l JOIN repuestos r ON r.id = l.repuesto_id "
        "JOIN ordenes o ON o.numero_orden = l.numero_orden "
        f"WHERE o.estado IN ({marcas}) GROUP BY r.id "
        "HAVING necesarios > r.cantidad ORDER BY r.nombre",
        ESTADOS_COMPROMETIDOS,
    ).fetchall()
