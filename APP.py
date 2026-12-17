"""Sistema de ordenes de trabajo - Central Repuestos Villalobos."""
import os
import socket
import threading
import webbrowser
from datetime import date
from pathlib import Path

from flask import Flask, abort, g, jsonify, redirect, render_template, request, url_for

import dinero
import inventario
import opciones
import presupuesto
import respaldo
import alertas
import perfiles
import taller_db
import tecnicos
from inventario import sin_acentos

CARPETA = Path(__file__).resolve().parent
PUERTO = 5000

OBLIGATORIOS = {
    "recepcionista": "Recibido por",
    "fecha": "Fecha",
    "nombre": "Nombre",
    "celular": "Celular",
    "domicilio": "Domicilio",
    "numero": "Número",
    "comuna": "Comuna",
    "producto": "Tipo de artefacto",
    "numero_serie": "Nº de serie",
    "reclamo": "Falla declarada",
    "valor_revision": "Abono (valor de la revisión)",
}


def formatear_rut(texto):
    """Devuelve el RUT como 12.345.678-5, o None si no es valido."""
    limpio = texto.replace(".", "").replace("-", "").replace(" ", "").upper()
    cuerpo, dv = limpio[:-1], limpio[-1:]
    if not (cuerpo.isascii() and cuerpo.isdigit() and 6 <= len(cuerpo) <= 8):
        return None
    suma = sum(int(n) * (2 + i % 6) for i, n in enumerate(reversed(cuerpo)))
    esperado = {11: "0", 10: "K"}.get(11 - suma % 11, str(11 - suma % 11))
    if dv != esperado:
        return None
    return f"{int(cuerpo):,}".replace(",", ".") + "-" + dv


def pesos(valor):
    return "$" + f"{valor or 0:,}".replace(",", ".")


def miles(valor):
    return pesos(valor)[1:]


def fecha_cl(texto):
    try:
        return date.fromisoformat(texto).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return texto or ""


def solo_rut(texto):
    return (texto or "").replace(".", "").replace("-", "").replace(" ", "").upper()


def es_numero_orden(texto):
    return texto.isascii() and texto.isdigit() and len(texto) <= 9


def leer_formulario(form):
    """Limpia y valida el formulario. Devuelve (datos, errores)."""
    datos = {c: form.get(c, "").strip() for c in taller_db.CAMPOS_ORDEN}
    errores = [f"Falta: {nombre}" for c, nombre in OBLIGATORIOS.items() if not datos[c]]

    if datos["rut"]:
        rut = formatear_rut(datos["rut"])
        if rut:
            datos["rut"] = rut
        else:
            errores.append("El RUT no es válido (revise el dígito verificador)")

    if datos["fecha"]:
        try:
            date.fromisoformat(datos["fecha"])
        except ValueError:
            errores.append("La fecha no es válida")

    valor = datos["valor_revision"].replace("$", "").replace(".", "")
    if valor:
        if valor.isascii() and valor.isdigit() and len(valor) <= 9:
            datos["valor_revision"] = int(valor)
        else:
            errores.append("El valor de la revisión debe ser un número en pesos")

    for campo, lista, nombre in (
        ("recepcionista", opciones.RECEPCIONISTAS, "Recibido por"),
        ("tecnico", opciones.TECNICOS, "Técnico"),
        ("producto", opciones.PRODUCTOS, "Tipo de artefacto"),
    ):
        if datos[campo] and datos[campo] not in lista:
            errores.append(f"{nombre}: opción desconocida")

    return datos, errores


def crear_app(ruta_db=CARPETA / "datos" / "taller.db"):
    app = Flask(__name__)
    app.jinja_env.globals["opciones"] = opciones
    app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024  # varias fotos de repuestos a la vez
    taller_db.crear(ruta_db)
    app.add_template_filter(miles)
    app.add_template_filter(fecha_cl)

    def db():
        if "db" not in g:
            g.db = taller_db.conectar(ruta_db)
            g.db.create_function("sin_acentos", 1, sin_acentos, deterministic=True)
        return g.db

    @app.teardown_appcontext
    def cerrar(_error):
        if "db" in g:
            g.db.close()

    def formulario(datos, errores=()):
        return render_template("orden_form.html", datos=datos, errores=errores)

    def resumen(conn):
        por_estado = dict(
            conn.execute("SELECT estado, COUNT(*) FROM ordenes GROUP BY estado").fetchall()
        )
        return {
            "estados": por_estado,
            # Un artefacto rechazado sigue en el taller hasta que se entrega.
            "en_taller": sum(n for e, n in por_estado.items() if e != "Entregada"),
            "por_pedir": conn.execute(
                "SELECT COUNT(*) FROM repuestos WHERE cantidad <= minimo"
            ).fetchone()[0],
        }

    @app.route("/")
    def panel():
        conn = db()
        ultimas = conn.execute(
            "SELECT * FROM ordenes ORDER BY numero_orden DESC LIMIT 8"
        ).fetchall()
        return render_template(
            "panel.html", ordenes=alertas.con_dias(conn, ultimas), resumen=resumen(conn),
            dinero=dinero.resumen(conn), atrasadas=alertas.atrasadas(conn),
        )

    @app.route("/ordenes")
    def ordenes():
        filtros = {
            c: request.args.get(c, "").strip()
            for c in ("numero", "rut", "nombre", "fecha", "estado", "tecnico")
        }
        numero = filtros["numero"]
        condiciones, valores = [], []
        if numero:
            condiciones.append("numero_orden = ?")
            valores.append(int(numero) if es_numero_orden(numero) else -1)
        if filtros["rut"]:
            condiciones.append("instr(solo_rut(rut), ?) > 0")
            valores.append(solo_rut(filtros["rut"]))
        if filtros["nombre"]:
            condiciones.append("instr(sin_acentos(nombre), ?) > 0")
            valores.append(sin_acentos(filtros["nombre"]))
        for campo in ("fecha", "estado", "tecnico"):
            if filtros[campo]:
                condiciones.append(f"{campo} = ?")
                valores.append(filtros[campo])

        conn = db()
        conn.create_function("solo_rut", 1, solo_rut, deterministic=True)
        if "en_taller" in request.args:
            condiciones.append("estado != 'Entregada'")
        solo_atrasadas = "atrasadas" in request.args
        if solo_atrasadas:
            numeros = [o["numero_orden"] for o in alertas.atrasadas(conn)]
            condiciones.append(f"numero_orden IN ({', '.join('?' * len(numeros)) or 'NULL'})")
            valores.extend(numeros)
        donde = "WHERE " + " AND ".join(condiciones) if condiciones else ""
        encontradas = conn.execute(
            f"SELECT * FROM ordenes {donde} ORDER BY numero_orden DESC LIMIT 100",
            valores,
        ).fetchall()

        # Al buscar solo por numero se abre la ficha directamente.
        if numero and len(encontradas) == 1 and not any(
            v for c, v in filtros.items() if c != "numero"
        ):
            return redirect(url_for("ver_orden", numero=encontradas[0]["numero_orden"]))

        total = conn.execute("SELECT COUNT(*) FROM ordenes").fetchone()[0]
        return render_template(
            "ordenes.html", ordenes=alertas.con_dias(conn, encontradas), total=total,
            solo_atrasadas=solo_atrasadas,
            filtros=filtros, filtrando=bool(condiciones),
        )

    @app.route("/orden/nueva", methods=["GET", "POST"])
    def nueva_orden():
        if request.method == "GET":
            return formulario({"fecha": date.today().isoformat()})
        datos, errores = leer_formulario(request.form)
        if errores:
            return formulario(datos, errores), 400
        numero = taller_db.guardar_orden(db(), datos)
        # Redirigir evita que recargar la pagina guarde la orden dos veces.
        return redirect(url_for("ver_orden", numero=numero, nueva=1))

    def buscar_orden(numero):
        orden = db().execute(
            "SELECT * FROM ordenes WHERE numero_orden = ?", (numero,)
        ).fetchone()
        if orden is None:
            abort(404)
        return dict(orden)

    def hoja(datos, errores=()):
        pasos = taller_db.historial(db(), datos["numero_orden"])
        # La ficha tiene 4 renglones: la recepcion y los 3 cambios mas recientes.
        if len(pasos) > 4:
            pasos = [pasos[0], *pasos[-3:]]
        filas = presupuesto.lineas(db(), datos["numero_orden"])
        subtotal, total = presupuesto.totales(
            filas, datos["valor_revision"], datos["total_ajustado"]
        )
        suma = sum(f["cantidad"] * f["valor"] for f in filas)
        catalogo = db().execute(
            "SELECT codigo, nombre, cantidad, compatibilidad, ubicacion FROM repuestos ORDER BY nombre"
        ).fetchall()
        return render_template(
            "orden_hoja.html", datos=datos, pasos=pasos, errores=errores,
            lineas=filas, subtotal=subtotal, total=total, suma=suma, catalogo=catalogo,
            usados=datos["estado"] in presupuesto.ESTADOS_USADOS,
            nueva="nueva" in request.args, guardada="guardada" in request.args,
        )

    @app.route("/orden/<int:numero>")
    def ver_orden(numero):
        return hoja(buscar_orden(numero))

    @app.route("/orden/<int:numero>/taller", methods=["POST"])
    def guardar_taller(numero):
        orden = buscar_orden(numero)
        datos = {
            c: request.form.get(c, "").strip() for c in taller_db.CAMPOS_TALLER
        }
        if g.tecnico:
            datos["tecnico"] = g.tecnico  # solo puede dejarla a su nombre
        estado = request.form.get("estado", "")
        version = request.form.get("version", "")

        errores = []
        if estado not in opciones.ESTADOS:
            errores.append("Elija un estado de la lista")
        if datos["tecnico"] and datos["tecnico"] not in opciones.TECNICOS:
            errores.append("Técnico: opción desconocida")
        if not errores:
            try:
                guardado = es_numero_orden(version) and taller_db.actualizar_taller(
                    db(), numero, datos, estado, int(version), date.today().isoformat()
                )
            except presupuesto.ErrorPresupuesto as error:
                errores.append(str(error))
            else:
                if not guardado:
                    errores.append(
                        "Otra persona cambió esta orden mientras usted la tenía abierta. "
                        "Copie su texto, recargue la página y vuelva a guardar."
                    )
        if errores:
            # Se conserva lo escrito para no perderlo.
            return hoja({**orden, **datos, "estado": estado, "version": version}, errores), 400
        return redirect(url_for("ver_orden", numero=numero, guardada=1))

    def error_presupuesto(numero, mensaje):
        return hoja({**buscar_orden(numero), "error_linea": mensaje}), 400

    @app.route("/orden/<int:numero>/lineas", methods=["POST"])
    def agregar_linea(numero):
        buscar_orden(numero)
        codigo = request.form.get("codigo", "").strip()
        descripcion = request.form.get("descripcion", "").strip()
        cantidad = inventario.numero(request.form.get("cantidad", ""))
        valor = inventario.numero(request.form.get("valor", ""))
        repuesto = None
        if "codigo" in request.form:
            repuesto = db().execute(
                "SELECT * FROM repuestos WHERE codigo = ?", (codigo,)
            ).fetchone()
            if not repuesto:
                return error_presupuesto(numero, f"No hay un repuesto con el código «{codigo}»")
            descripcion, valor = repuesto["nombre"], repuesto["precio"]
        if not cantidad or valor is None or not descripcion:
            return error_presupuesto(numero, "Complete la descripción, la cantidad y el valor")
        try:
            presupuesto.agregar(
                db(), numero, repuesto and repuesto["id"], descripcion[:60], cantidad, valor,
                repuesto["costo"] if repuesto else 0,
            )
        except presupuesto.ErrorPresupuesto as error:
            return error_presupuesto(numero, str(error))
        return redirect(url_for("ver_orden", numero=numero, _anchor="presupuesto"))

    @app.route("/orden/<int:numero>/lineas/<int:linea>/quitar", methods=["POST"])
    def quitar_linea(numero, linea):
        buscar_orden(numero)
        try:
            presupuesto.quitar(db(), numero, linea)
        except presupuesto.ErrorPresupuesto as error:
            return error_presupuesto(numero, str(error))
        return redirect(url_for("ver_orden", numero=numero, _anchor="presupuesto"))

    @app.route("/orden/<int:numero>/ajuste", methods=["POST"])
    def ajustar_total(numero):
        orden = buscar_orden(numero)
        texto = request.form.get("total_ajustado", "").strip()
        valor = inventario.numero(texto) if texto else None
        if texto and valor is None:
            return error_presupuesto(numero, "El total a cobrar debe ser un número en pesos")
        if valor is not None and valor < orden["valor_revision"]:
            return error_presupuesto(
                numero, "El total a cobrar no puede ser menor que la revisión ya pagada"
            )
        motivo = request.form.get("motivo_ajuste", "").strip()[:100]
        conn = db()
        with conn:
            conn.execute(
                "UPDATE ordenes SET total_ajustado = ?, motivo_ajuste = ? "
                "WHERE numero_orden = ?",
                (valor, motivo if valor is not None else None, numero),
            )
        return redirect(url_for("ver_orden", numero=numero, _anchor="presupuesto"))

    app.respaldo = respaldo.Respaldo(ruta_db)
    respaldo.registrar(app, app.respaldo)
    perfiles.registrar(app, db)
    tecnicos.registrar(app, db)
    inventario.registrar(app, db, Path(ruta_db).parent / "imagenes", presupuesto.faltantes)

    @app.errorhandler(413)
    def archivo_grande(_error):
        return "Las fotos pesan demasiado (máximo 40 MB por vez). Vuelva atrás y suba menos.", 413

    @app.route("/api/cliente/<rut>")
    def cliente(rut):
        rut = formatear_rut(rut)
        fila = rut and db().execute(
            "SELECT * FROM clientes WHERE rut = ?", (rut,)
        ).fetchone()
        if not fila:
            return jsonify(error="No encontrado"), 404
        return jsonify(dict(fila))

    return app


def direccion_en_red():
    """IP de este PC en la red del local, o None si no hay red."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # no envia datos
            return s.getsockname()[0]
        except OSError:
            return None


if __name__ == "__main__":
    from waitress import create_server

    app = crear_app()
    try:
        servidor = create_server(app, host="0.0.0.0", port=PUERTO)
    except OSError:
        # Lo mas comun: el sistema ya esta abierto en otra ventana.
        print(f"No se pudo usar el puerto {PUERTO}. ¿El sistema ya está abierto?")
        webbrowser.open(f"http://127.0.0.1:{PUERTO}")
        raise SystemExit(1)

    ip = direccion_en_red()
    print("Sistema del taller funcionando. NO CIERRE esta ventana.")
    print(f"  En este PC:        http://127.0.0.1:{PUERTO}")
    if ip:
        print(f"  En los demás PC:   http://{ip}:{PUERTO}")
    if not os.environ.get("TALLER_SIN_NAVEGADOR"):
        threading.Timer(0.5, webbrowser.open, [f"http://127.0.0.1:{PUERTO}"]).start()
    app.respaldo.iniciar()
    servidor.run()
