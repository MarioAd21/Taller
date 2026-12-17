"""Quien esta usando cada PC: vista general o la de un tecnico.

No es un control de acceso con clave: solo ordena lo que ve cada uno. Se recuerda
en ese navegador hasta que se cierra o se pulsa "Cambiar usuario".
"""
from flask import abort, g, redirect, render_template, request, url_for

import alertas
import opciones

# Lo unico que se puede abrir desde la vista de tecnico.
DEL_TECNICO = {
    "mis_ordenes", "ver_orden", "guardar_taller", "agregar_linea", "quitar_linea",
    "repuestos", "ver_repuesto", "imagen_repuesto", "bodega",
}
LIBRES = {"entrar", "static", None}


def suya(orden):
    """Un tecnico ve sus ordenes y las que todavia no tienen tecnico."""
    return (orden["tecnico"] or "") in ("", g.tecnico)


def registrar(app, db):
    @app.before_request
    def elegir_vista():
        valor = request.cookies.get("perfil", "")
        g.tecnico = next(
            (t for i, t in enumerate(opciones.TECNICOS) if valor == f"t{i}"), None
        )
        g.general = valor == "general"
        if request.endpoint in LIBRES:
            return None
        if not g.general and not g.tecnico:
            return redirect(url_for("entrar"))
        if g.tecnico:
            if request.endpoint not in DEL_TECNICO:
                return redirect(url_for("mis_ordenes"))
            numero = (request.view_args or {}).get("numero")
            if numero is not None:
                orden = db().execute(
                    "SELECT tecnico FROM ordenes WHERE numero_orden = ?", (numero,)
                ).fetchone()
                if orden and not suya(orden):
                    return redirect(url_for("mis_ordenes"))
        return None

    @app.context_processor
    def vista():
        tecnico = g.get("tecnico")
        atrasadas = alertas.atrasadas(db())
        if tecnico:
            atrasadas = [o for o in atrasadas if suya(o)]
        return {
            "tecnico_actual": tecnico,
            "cuantas_atrasadas": len(atrasadas),
            "respaldo_atrasado": not tecnico and app.respaldo.estado()["atrasado"],
        }

    @app.route("/entrar", methods=["GET", "POST"])
    def entrar():
        if request.method == "GET":
            return render_template("entrar.html", preguntar="tecnico" in request.args)
        perfil = request.form.get("perfil", "")
        validos = {"general": "panel"}
        validos.update({f"t{i}": "mis_ordenes" for i in range(len(opciones.TECNICOS))})
        if perfil not in validos:
            abort(400)
        respuesta = redirect(url_for(validos[perfil]))
        respuesta.set_cookie("perfil", perfil, httponly=True, samesite="Lax")
        return respuesta

    @app.route("/mis-ordenes")
    def mis_ordenes():
        if not g.tecnico:
            return redirect(url_for("panel"))
        conn = db()
        abiertas = conn.execute(
            "SELECT * FROM ordenes WHERE estado != 'Entregada' ORDER BY numero_orden"
        ).fetchall()
        abiertas = alertas.con_dias(conn, abiertas)
        # Primero lo atrasado, despues lo que lleva mas tiempo esperando.
        abiertas.sort(key=lambda o: ({"urgente": 0, "atencion": 1, "": 2}[o["alerta"]], -o["dias"]))
        return render_template(
            "mis_ordenes.html",
            mias=[o for o in abiertas if o["tecnico"] == g.tecnico],
            libres=[o for o in abiertas if not o["tecnico"]],
        )
