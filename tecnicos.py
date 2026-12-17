"""Desglose semanal del trabajo de cada tecnico, para calcular su pago.

Una reparacion cuenta en la semana en que la orden quedo Reparada (o Entregada),
y para el tecnico que la tenia en ese momento. Si el cliente rechazo el
presupuesto, solo cuenta la revision, en la semana del rechazo.
El pago es un porcentaje, propio de cada tecnico, de lo que queda al restar los
repuestos del total de la reparacion. La revision ya es parte de ese total.
"""
from datetime import date, timedelta

from flask import redirect, render_template, request, url_for

import opciones
import presupuesto

ESQUEMA = """
CREATE TABLE IF NOT EXISTS porcentaje_pago (
    tecnico TEXT PRIMARY KEY,
    porcentaje INTEGER NOT NULL DEFAULT 0
);
"""

TERMINADA = ("Reparada", "Entregada")
DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def porcentajes(conn):
    guardados = dict(conn.execute("SELECT tecnico, porcentaje FROM porcentaje_pago").fetchall())
    return {t: guardados.get(t, 0) for t in opciones.TECNICOS}


def _trabajo(conn, orden):
    """(fecha, tecnico, rechazada) si la orden genera pago, o None."""
    pasos = conn.execute(
        "SELECT estado, fecha, tecnico FROM historial WHERE numero_orden = ? ORDER BY id",
        (orden["numero_orden"],),
    ).fetchall()
    if presupuesto.rechazada(conn, orden["numero_orden"]):
        paso = [p for p in pasos if p["estado"] == "Rechazada"][-1]
        return paso["fecha"], paso["tecnico"] or orden["tecnico"], True
    if orden["estado"] not in TERMINADA:
        return None
    # El primer paso del ultimo tramo terminado: Entregada no la mueve de semana,
    # y si volvio a reparacion cuenta cuando se termino de nuevo.
    paso = None
    for p in reversed(pasos):
        if p["estado"] not in TERMINADA:
            break
        paso = p
    if paso is None:
        return None
    return paso["fecha"], paso["tecnico"] or orden["tecnico"], False


def semana(conn, cualquier_dia):
    lunes = cualquier_dia - timedelta(days=cualquier_dia.weekday())
    domingo = lunes + timedelta(days=6)
    reglas = porcentajes(conn)
    resumen = {
        t: {"trabajos": [], "reparadas": 0, "total": 0, "repuestos": 0, "queda": 0, "pago": 0,
            "porcentaje": reglas[t]}
        for t in opciones.TECNICOS
    }
    sin_tecnico = []

    ordenes = conn.execute(
        "SELECT * FROM ordenes WHERE estado IN ('Reparada', 'Entregada') "
        "OR numero_orden IN (SELECT numero_orden FROM historial WHERE estado = 'Rechazada') "
        "ORDER BY numero_orden"
    ).fetchall()
    for o in ordenes:
        trabajo = _trabajo(conn, o)
        if not trabajo:
            continue
        fecha, tecnico, rechazada = trabajo
        if not lunes.isoformat() <= fecha <= domingo.isoformat():
            continue
        # Lo cobrado: el precio ajustado si lo hay; si no, lo presupuestado,
        # y nunca menos que la revision.
        lineas = [] if rechazada else conn.execute(
            "SELECT descripcion, cantidad, valor, repuesto_id FROM lineas "
            "WHERE numero_orden = ? ORDER BY id",
            (o["numero_orden"],),
        ).fetchall()
        suma = max(sum(f["cantidad"] * f["valor"] for f in lineas), o["valor_revision"])
        ajustado = not rechazada and o["total_ajustado"] is not None
        total = o["total_ajustado"] if ajustado else suma
        piezas = [f for f in lineas if f["repuesto_id"] is not None]
        repuestos = sum(p["cantidad"] * p["valor"] for p in piezas)
        if tecnico not in resumen:
            sin_tecnico.append(o["numero_orden"])
            continue
        r = resumen[tecnico]
        queda = max(total - repuestos, 0)
        pago = round(queda * r["porcentaje"] / 100)
        r["trabajos"].append({
            "orden": o, "fecha": fecha, "dia": DIAS[date.fromisoformat(fecha).weekday()],
            "rechazada": rechazada, "total": total, "ajustado": ajustado, "suma": suma, "piezas": piezas,
            "repuestos": repuestos, "queda": queda, "pago": pago,
        })
        r["reparadas"] += not rechazada
        r["total"] += total
        r["repuestos"] += repuestos
        r["queda"] += queda
        r["pago"] += pago

    for r in resumen.values():
        r["trabajos"].sort(key=lambda t: (t["fecha"], t["orden"]["numero_orden"]))
    return {"lunes": lunes, "domingo": domingo, "tecnicos": resumen, "sin_tecnico": sin_tecnico}


def registrar(app, db):
    @app.route("/tecnicos")
    def pago_tecnicos():
        try:
            dia = date.fromisoformat(request.args.get("semana", ""))
        except ValueError:
            dia = date.today()
        # Fuera de este rango sumar o restar semanas se saldria del calendario.
        if not 2000 <= dia.year <= 2999:
            dia = date.today()
        datos = semana(db(), dia)
        # Con ?tecnico= se revisa a una sola persona.
        elegido = request.args.get("tecnico", "")
        if elegido not in opciones.TECNICOS:
            elegido = ""
        visibles = {
            n: t for n, t in datos["tecnicos"].items() if not elegido or n == elegido
        }
        return render_template(
            "tecnicos.html", s=datos, elegido=elegido, visibles=visibles,
            anterior=datos["lunes"] - timedelta(days=7),
            siguiente=datos["lunes"] + timedelta(days=7),
            total=sum(t["pago"] for t in visibles.values()),
        )

    @app.route("/tecnicos/porcentajes", methods=["POST"])
    def guardar_porcentajes():
        conn = db()
        with conn:
            for i, tecnico in enumerate(opciones.TECNICOS):
                texto = request.form.get(f"porcentaje_{i}", "").strip()
                if not (texto.isascii() and texto.isdigit() and int(texto) <= 100):
                    return "El porcentaje va de 0 a 100. Vuelva atrás y corrija.", 400
                conn.execute(
                    "INSERT INTO porcentaje_pago VALUES (?, ?) ON CONFLICT(tecnico) "
                    "DO UPDATE SET porcentaje = excluded.porcentaje",
                    (tecnico, int(texto)),
                )
        return redirect(url_for(
            "pago_tecnicos", semana=request.form.get("semana") or None,
            tecnico=request.form.get("tecnico") or None,
        ))
