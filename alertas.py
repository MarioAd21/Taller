"""Dias que lleva cada orden en su estado actual y avisos de atraso.

Se cuentan dias corridos desde el ultimo cambio de estado. Al llegar al plazo de
opciones.PLAZOS la orden se marca en amarillo, y al doble del plazo en rojo.
"""
from datetime import date

import opciones


def con_dias(conn, ordenes, hoy=None):
    """Copia de las ordenes con 'dias' en el estado actual y 'alerta'."""
    hoy = hoy or date.today()
    desde = dict(conn.execute(
        "SELECT numero_orden, fecha FROM historial WHERE id IN "
        "(SELECT MAX(id) FROM historial GROUP BY numero_orden)"
    ).fetchall())
    resultado = []
    for fila in ordenes:
        orden = dict(fila)
        fecha = desde.get(orden["numero_orden"]) or orden["fecha"]
        orden["dias"] = max((hoy - date.fromisoformat(fecha)).days, 0)
        plazo = opciones.PLAZOS.get(orden["estado"])
        if not plazo or orden["dias"] < plazo[0]:
            orden["alerta"] = orden["aviso"] = ""
        else:
            orden["alerta"] = "urgente" if orden["dias"] >= 2 * plazo[0] else "atencion"
            orden["aviso"] = plazo[1]
        resultado.append(orden)
    return resultado


def atrasadas(conn, hoy=None):
    """Ordenes pasadas de plazo, primero las rojas y las que mas esperan."""
    abiertas = conn.execute("SELECT * FROM ordenes WHERE estado != 'Entregada'").fetchall()
    lista = [o for o in con_dias(conn, abiertas, hoy) if o["alerta"]]
    lista.sort(key=lambda o: (o["alerta"] != "urgente", -o["dias"], o["numero_orden"]))
    return lista
