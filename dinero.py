"""Cifras de dinero para la pantalla de inicio.

Se cuenta como ingreso lo efectivamente cobrado:
  - el abono (revision), en la fecha en que se recibe la orden;
  - el saldo, en la fecha en que la orden se marca Entregada.
La ganancia es el ingreso menos el costo de los repuestos entregados.
Las ventas de meson (salidas de inventario sin orden) no tienen cobro registrado.
"""
from datetime import date

import presupuesto

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
POR_COBRAR = ("Aprobada", "Esperando repuesto", "En reparación", "Reparada")


def _vacio():
    return {"revisiones": 0, "saldos": 0, "ingresos": 0, "costo": 0, "ganancia": 0,
            "repuestos": 0, "mano_obra": 0, "entregadas": 0}


def _ultimos_meses(hoy, cantidad=6):
    total = hoy.year * 12 + hoy.month - 1
    return [f"{m // 12}-{m % 12 + 1:02d}" for m in range(total - cantidad + 1, total + 1)]


def resumen(conn, hoy=None):
    hoy = hoy or date.today()
    claves = _ultimos_meses(hoy)
    meses = {c: _vacio() for c in claves}
    dia = _vacio()
    tecnicos = {}
    por_cobrar = esperando = sin_costo = 0

    lineas = {}
    for fila in conn.execute(
        "SELECT l.numero_orden, l.repuesto_id, l.cantidad, l.valor, "
        "COALESCE(NULLIF(l.costo, 0), r.costo, 0) AS costo "
        "FROM lineas l LEFT JOIN repuestos r ON r.id = l.repuesto_id"
    ):
        lineas.setdefault(fila["numero_orden"], []).append(fila)

    entregas = dict(conn.execute(
        "SELECT numero_orden, fecha FROM historial WHERE estado = 'Entregada' ORDER BY id"
    ).fetchall())

    def sumar(fecha, **montos):
        destinos = [meses.get(fecha[:7])]
        if fecha == hoy.isoformat():
            destinos.append(dia)
        for destino in filter(None, destinos):
            for clave, monto in montos.items():
                destino[clave] += monto

    for o in conn.execute("SELECT * FROM ordenes"):
        abono = o["valor_revision"]
        sumar(o["fecha"], revisiones=abono, ingresos=abono, ganancia=abono)

        filas = lineas.get(o["numero_orden"], [])
        if presupuesto.rechazada(conn, o["numero_orden"]):
            continue  # no se repara ni se cobra lo presupuestado
        _, saldo = presupuesto.totales(filas, abono)
        saldo = saldo or 0

        if o["estado"] in POR_COBRAR:
            por_cobrar += saldo
        elif o["estado"] == "Presupuestada":
            esperando += saldo
        elif o["estado"] == "Entregada":
            fecha = entregas.get(o["numero_orden"], o["fecha"])
            usados = [f for f in filas if f["repuesto_id"]]
            costo = sum(f["cantidad"] * f["costo"] for f in usados)
            sin_costo += sum(1 for f in usados if not f["costo"])
            repuestos = sum(f["cantidad"] * f["valor"] for f in usados)
            mano_obra = sum(f["cantidad"] * f["valor"] for f in filas if not f["repuesto_id"])
            sumar(fecha, saldos=saldo, ingresos=saldo, costo=costo, ganancia=saldo - costo,
                  repuestos=repuestos, mano_obra=mano_obra, entregadas=1)
            if fecha[:7] == claves[-1]:
                quien = o["tecnico"] or "Sin técnico"
                dato = tecnicos.setdefault(quien, {"ordenes": 0, "trabajo": 0})
                dato["ordenes"] += 1
                dato["trabajo"] += repuestos + mano_obra

    inventario = conn.execute(
        "SELECT COALESCE(SUM(cantidad * precio), 0) AS venta, "
        "COALESCE(SUM(cantidad * costo), 0) AS costo FROM repuestos"
    ).fetchone()

    mayor = max([m["ingresos"] for m in meses.values()] + [1])
    grafico = [
        {
            "nombre": f"{MESES[int(c[5:]) - 1]} {c[2:4]}",
            "alto": round(100 * meses[c]["ingresos"] / mayor, 1),
            **meses[c],
        }
        for c in claves
    ]
    return {
        "hoy": dia,
        "mes": meses[claves[-1]],
        "anterior": meses[claves[-2]],
        "meses": grafico,
        "tecnicos": sorted(tecnicos.items(), key=lambda t: -t[1]["trabajo"]),
        "por_cobrar": por_cobrar,
        "esperando": esperando,
        "inventario": inventario,
        "sin_costo": sin_costo,
    }
