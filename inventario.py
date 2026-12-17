"""Inventario de repuestos: catalogo, stock y lista de pedidos."""
import re
import unicodedata
import uuid
from datetime import date
from pathlib import Path

from barcode import Code128
from flask import abort, redirect, render_template, request, send_from_directory, url_for

import opciones

ESQUEMA = """
CREATE TABLE IF NOT EXISTS repuestos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT NOT NULL UNIQUE COLLATE NOCASE,
    nombre TEXT NOT NULL,
    categoria TEXT NOT NULL,
    precio INTEGER NOT NULL DEFAULT 0,
    costo INTEGER NOT NULL DEFAULT 0,
    cantidad INTEGER NOT NULL DEFAULT 0 CHECK (cantidad >= 0),
    minimo INTEGER NOT NULL DEFAULT 0,
    ubicacion TEXT, dimensiones TEXT, compatibilidad TEXT, descripcion TEXT,
    imagen TEXT
);

-- Cada vez que cambia el stock, para saber que paso con cada repuesto.
CREATE TABLE IF NOT EXISTS movimientos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repuesto_id INTEGER NOT NULL REFERENCES repuestos(id),
    fecha TEXT NOT NULL,
    tipo TEXT NOT NULL,
    cambio INTEGER NOT NULL,
    quedan INTEGER NOT NULL,
    nota TEXT
);

-- Fotos adicionales; la principal queda en repuestos.imagen.
CREATE TABLE IF NOT EXISTS fotos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    repuesto_id INTEGER NOT NULL REFERENCES repuestos(id),
    archivo TEXT NOT NULL
);
"""

CAMPOS = (
    "codigo", "nombre", "categoria", "precio", "costo", "minimo",
    "ubicacion", "dimensiones", "compatibilidad", "descripcion",
)
TIPOS = ("Entrada", "Salida", "Conteo")
# Solo letras, numeros y guion, y corto para que las barras quepan en la etiqueta.
CODIGO_VALIDO = re.compile(r"[A-Za-z0-9-]{1,15}")


def sin_acentos(texto):
    """Para buscar "maria" y encontrar "María"."""
    partes = unicodedata.normalize("NFKD", texto or "")
    return "".join(c for c in partes if not unicodedata.combining(c)).casefold()


def lista_modelos(texto, buscado=""):
    """Separa los modelos compatibles; los que coinciden con la busqueda van primero."""
    modelos = [m.strip() for m in re.split(r"[,;\n]", texto or "") if m.strip()]
    if buscado:
        clave = sin_acentos(buscado)
        modelos.sort(key=lambda m: clave not in sin_acentos(m))
    return modelos


def numero(texto):
    """Entero positivo escrito como 15000 o 15.000. None si no es un numero."""
    limpio = texto.strip().replace("$", "").replace(".", "")
    if limpio.isascii() and limpio.isdigit() and len(limpio) <= 9:
        return int(limpio)
    return None


def leer_repuesto(form):
    datos = {c: form.get(c, "").strip() for c in CAMPOS}
    datos["ubicacion"] = ", ".join(form.getlist("ubicacion"))
    errores = [
        f"Falta: {nombre}"
        for c, nombre in (("nombre", "Nombre"), ("categoria", "Categoría"))
        if not datos[c]
    ]
    if datos["codigo"] and not CODIGO_VALIDO.fullmatch(datos["codigo"]):
        errores.append("El código admite hasta 15 letras, números o guiones, sin espacios")
    if datos["categoria"] and datos["categoria"] not in opciones.CATEGORIAS:
        errores.append("Categoría desconocida")
    for campo, nombre in (("precio", "Precio"), ("costo", "Precio de costo"), ("minimo", "Stock mínimo")):
        valor = numero(datos[campo] or "0")
        if valor is None:
            errores.append(f"{nombre}: escriba solo números")
        else:
            datos[campo] = valor
    return datos, errores


def separar_lugares(texto):
    """Un repuesto puede estar en varios lugares, separados por coma."""
    partes = (" ".join(p.split()) for p in re.split(r"[,;\n]", texto or ""))
    return [p for p in partes if p]


def lugares(conn):
    """Lugares de la bodega que ya tienen algun repuesto, en orden natural."""
    todos = {}
    for fila in conn.execute("SELECT ubicacion FROM repuestos"):
        for lugar in separar_lugares(fila["ubicacion"]):
            todos.setdefault(sin_acentos(lugar), lugar)
    # "Estante 2" va antes que "Estante 10".
    return [
        todos[clave] for clave in sorted(
            todos, key=lambda t: [int(x) if x.isdigit() else x for x in re.split(r"([0-9]+)", t)]
        )
    ]


def ordenar_lugares(conn, texto):
    """Sin repetidos y, si el lugar ya existe, escrito igual que antes."""
    existentes = {sin_acentos(u): u for u in lugares(conn)}
    propios = {}
    for lugar in separar_lugares(texto):
        clave = sin_acentos(lugar)
        propios.setdefault(clave, existentes.get(clave, lugar))
    return ", ".join(propios.values())


def esta_en(repuesto, lugar, completo):
    """True si el repuesto esta en ese lugar (o en uno que contenga el texto)."""
    buscado = sin_acentos(lugar)
    claves = [sin_acentos(u) for u in separar_lugares(repuesto["ubicacion"])]
    return buscado in claves if completo else any(buscado in c for c in claves)


def codigo_libre(conn):
    """Codigo automatico R00001, R00002... que no este en uso."""
    n = conn.execute("SELECT COALESCE(MAX(id), 0) FROM repuestos").fetchone()[0] + 1
    while conn.execute("SELECT 1 FROM repuestos WHERE codigo = ?", (f"R{n:05d}",)).fetchone():
        n += 1
    return f"R{n:05d}"


def barras(codigo):
    """Dibujo del codigo de barras Code 128: (ancho total, [(inicio, ancho), ...])."""
    modulos = Code128(codigo).build()[0]
    margen = 10  # zona blanca que el lector necesita a cada lado
    trazos = [(m.start() + margen, len(m.group())) for m in re.finditer("1+", modulos)]
    return len(modulos) + 2 * margen, trazos


def extension_imagen(contenido):
    """Reconoce la imagen por su contenido, no por el nombre del archivo."""
    if contenido.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if contenido.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if contenido[:4] == b"RIFF" and contenido[8:12] == b"WEBP":
        return ".webp"
    return None


def mover_stock(conn, repuesto_id, tipo, cantidad, nota):
    """Entrada suma, Salida resta, Conteo fija el total. False si no alcanza."""
    with conn:
        # Toma el bloqueo de escritura antes de leer: dos PC no pueden pisarse.
        conn.execute("BEGIN IMMEDIATE")
        return anotar_movimiento(conn, repuesto_id, tipo, cantidad, nota)


def anotar_movimiento(conn, repuesto_id, tipo, cantidad, nota):
    """Como mover_stock, dentro de una transaccion ya abierta."""
    actual = conn.execute(
        "SELECT cantidad FROM repuestos WHERE id = ?", (repuesto_id,)
    ).fetchone()["cantidad"]
    quedan = {
        "Entrada": actual + cantidad,
        "Salida": actual - cantidad,
        "Conteo": cantidad,
    }[tipo]
    if quedan < 0:
        return False
    conn.execute("UPDATE repuestos SET cantidad = ? WHERE id = ?", (quedan, repuesto_id))
    conn.execute(
        "INSERT INTO movimientos (repuesto_id, fecha, tipo, cambio, quedan, nota) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (repuesto_id, date.today().isoformat(), tipo, quedan - actual, quedan, nota),
    )
    return True


def registrar(app, db, carpeta_imagenes, faltantes):
    carpeta_imagenes = Path(carpeta_imagenes)
    app.add_template_filter(lista_modelos, "modelos")
    app.add_template_filter(separar_lugares, "lugares")

    def buscar(repuesto_id):
        fila = db().execute("SELECT * FROM repuestos WHERE id = ?", (repuesto_id,)).fetchone()
        if fila is None:
            abort(404)
        return dict(fila)

    def fotos_de(repuesto):
        """Nombres de archivo de todas sus fotos, la principal primero."""
        if not repuesto.get("id"):
            return []
        otras = db().execute(
            "SELECT archivo FROM fotos WHERE repuesto_id = ? ORDER BY id", (repuesto["id"],)
        )
        return [a for a in [repuesto.get("imagen")] if a] + [f["archivo"] for f in otras]

    def formulario(datos, errores=(), codigo=200):
        return render_template(
            "repuesto.html", r=datos, errores=errores, lugares=lugares(db()),
            fotos=fotos_de(datos),
        ), codigo

    def ficha(datos, errores=(), codigo=200):
        movimientos = db().execute(
            "SELECT * FROM movimientos WHERE repuesto_id = ? ORDER BY id DESC LIMIT 30",
            (datos["id"],),
        ).fetchall()
        ancho, trazos = barras(datos["codigo"])
        return render_template(
            "repuesto_ficha.html", r=datos, errores=errores, movimientos=movimientos, fotos=fotos_de(datos),
            ancho=ancho, trazos=trazos,
        ), codigo

    def guardar(repuesto_id=None):
        """Crea o modifica un repuesto con lo que llego en el formulario."""
        anterior = buscar(repuesto_id) if repuesto_id else {}
        datos, errores = leer_repuesto(request.form)
        datos["ubicacion"] = ordenar_lugares(db(), datos["ubicacion"])

        inicial = 0
        if not repuesto_id:
            inicial = numero(request.form.get("cantidad", "").strip() or "0")
            if inicial is None:
                errores.append("Cantidad: escriba solo números")

        nuevas = []
        for archivo in request.files.getlist("imagen"):
            if not archivo.filename:
                continue
            contenido = archivo.read()
            extension = extension_imagen(contenido)
            if extension:
                nuevas.append((uuid.uuid4().hex + extension, contenido))
            else:
                errores.append(f"«{archivo.filename}»: la foto debe ser PNG, JPG o WEBP")

        repetido = db().execute(
            "SELECT id FROM repuestos WHERE codigo = ?", (datos["codigo"],)
        ).fetchone()
        if repetido and repetido["id"] != repuesto_id:
            errores.append(f"Ya existe un repuesto con el código {datos['codigo']}")

        if errores:
            intento = {**anterior, **datos, "cantidad_inicial": request.form.get("cantidad", "")}
            return formulario(intento, errores, 400)

        for nombre, contenido in nuevas:
            carpeta_imagenes.mkdir(parents=True, exist_ok=True)
            (carpeta_imagenes / nombre).write_bytes(contenido)
        nombres = [nombre for nombre, _ in nuevas]
        valores = dict(datos)
        # Sin foto principal, la primera que se sube pasa a serlo.
        if nombres and not anterior.get("imagen"):
            valores["imagen"] = nombres.pop(0)

        conn = db()
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if not valores["codigo"]:
                valores["codigo"] = codigo_libre(conn)
            if repuesto_id:
                cambios = ", ".join(f"{c} = ?" for c in valores)
                conn.execute(
                    f"UPDATE repuestos SET {cambios} WHERE id = ?",
                    [*valores.values(), repuesto_id],
                )
            else:
                columnas = ", ".join(valores)
                marcas = ", ".join("?" * len(valores))
                repuesto_id = conn.execute(
                    f"INSERT INTO repuestos ({columnas}) VALUES ({marcas})",
                    list(valores.values()),
                ).lastrowid
            conn.executemany(
                "INSERT INTO fotos (repuesto_id, archivo) VALUES (?, ?)",
                [(repuesto_id, nombre) for nombre in nombres],
            )
        if inicial:
            mover_stock(conn, repuesto_id, "Entrada", inicial, "Stock inicial")
        return redirect(url_for("ver_repuesto", repuesto_id=repuesto_id, guardado=1))

    @app.route("/repuestos")
    def repuestos():
        texto = request.args.get("q", "").strip()
        categoria = request.args.get("categoria", "")
        modelo = request.args.get("modelo", "").strip()
        lugar = " ".join(request.args.get("lugar", "").split())
        por_pedir = "por_pedir" in request.args
        condiciones, valores = [], []
        if texto:
            # Al escanear una etiqueta se abre directamente ese repuesto.
            exacto = db().execute(
                "SELECT id FROM repuestos WHERE codigo = ?", (texto,)
            ).fetchone()
            if exacto and not categoria and not modelo and not lugar and not por_pedir:
                return redirect(url_for("ver_repuesto", repuesto_id=exacto["id"]))
            condiciones.append(
                "instr(sin_acentos(codigo || ' ' || nombre || ' ' || "
                "coalesce(compatibilidad, '') || ' ' || coalesce(ubicacion, '')), sin_acentos(?)) > 0"
            )
            valores.append(texto)
        if modelo:
            condiciones.append(
                "instr(sin_acentos(coalesce(compatibilidad, '')), sin_acentos(?)) > 0"
            )
            valores.append(modelo)
        todos = lugares(db())
        if lugar:
            # Un lugar completo busca solo ese ("Estante 1" no trae el "Estante 10").
            completo = any(sin_acentos(u) == sin_acentos(lugar) for u in todos)
            ids = [
                r["id"] for r in db().execute("SELECT id, ubicacion FROM repuestos")
                if esta_en(r, lugar, completo)
            ]
            condiciones.append(f"id IN ({', '.join('?' * len(ids)) or 'NULL'})")
            valores.extend(ids)
        if categoria:
            condiciones.append("categoria = ?")
            valores.append(categoria)
        if por_pedir:
            condiciones.append("cantidad <= minimo")
        donde = "WHERE " + " AND ".join(condiciones) if condiciones else ""
        lista = db().execute(
            f"SELECT * FROM repuestos {donde} ORDER BY nombre COLLATE NOCASE", valores
        ).fetchall()
        faltan = db().execute(
            "SELECT COUNT(*) FROM repuestos WHERE cantidad <= minimo"
        ).fetchone()[0]
        return render_template(
            "repuestos.html", repuestos=lista, q=texto, categoria=categoria, modelo=modelo,
            lugar=lugar, lugares=todos,
            por_pedir=por_pedir, faltan=faltan, comprometidos=faltantes(db()),
        )

    @app.route("/repuestos/bodega")
    def bodega():
        repuestos = db().execute(
            "SELECT * FROM repuestos ORDER BY nombre COLLATE NOCASE"
        ).fetchall()
        grupos = [(u, [r for r in repuestos if esta_en(r, u, True)]) for u in lugares(db())]
        sueltos = [r for r in repuestos if not separar_lugares(r["ubicacion"])]
        return render_template("bodega.html", grupos=grupos, sueltos=sueltos)

    @app.route("/repuestos/nuevo", methods=["GET", "POST"])
    def nuevo_repuesto():
        if request.method == "POST":
            return guardar()
        return formulario({"codigo": request.args.get("codigo", "")})

    @app.route("/repuestos/escanear", methods=["GET", "POST"])
    def escanear():
        modo = request.values.get("modo", "Ver")
        if modo not in ("Ver", "Entrada", "Salida"):
            modo = "Ver"
        error = desconocido = leido = None
        if request.method == "POST":
            codigo = request.form.get("codigo", "").strip()
            fila = db().execute(
                "SELECT id FROM repuestos WHERE codigo = ?", (codigo,)
            ).fetchone()
            if not fila:
                desconocido = codigo
            elif modo == "Ver" or mover_stock(db(), fila["id"], modo, 1, "Escaneado"):
                # Redirigir evita contar dos veces al recargar la pagina.
                return redirect(url_for("escanear", modo=modo, leido=fila["id"]))
            else:
                error = f"No quedan unidades de {codigo}"
                leido = buscar(fila["id"])
        elif request.args.get("leido", type=int):
            leido = buscar(request.args.get("leido", type=int))
        return render_template(
            "escanear.html", modo=modo, leido=leido, error=error, desconocido=desconocido
        )

    @app.route("/repuestos/<int:repuesto_id>/etiquetas")
    def etiquetas(repuesto_id):
        repuesto = buscar(repuesto_id)
        cantidad = request.args.get("cantidad", 1, type=int)
        ancho, trazos = barras(repuesto["codigo"])
        return render_template(
            "etiquetas.html", r=repuesto, cantidad=max(1, min(cantidad, 200)),
            ancho=ancho, trazos=trazos,
        )

    @app.route("/repuestos/<int:repuesto_id>")
    def ver_repuesto(repuesto_id):
        return ficha(buscar(repuesto_id))

    @app.route("/repuestos/<int:repuesto_id>/editar", methods=["GET", "POST"])
    def editar_repuesto(repuesto_id):
        if request.method == "POST":
            return guardar(repuesto_id)
        return formulario(buscar(repuesto_id))

    @app.route("/repuestos/<int:repuesto_id>/stock", methods=["POST"])
    def cambiar_stock(repuesto_id):
        datos = buscar(repuesto_id)
        tipo = request.form.get("tipo")
        cantidad = numero(request.form.get("cantidad", ""))
        nota = request.form.get("nota", "").strip()
        if tipo not in TIPOS or cantidad is None or (tipo != "Conteo" and cantidad == 0):
            return ficha(datos, ["Escriba una cantidad válida"], 400)
        if not mover_stock(db(), repuesto_id, tipo, cantidad, nota):
            return ficha(datos, [f"No alcanza: solo quedan {datos['cantidad']}"], 400)
        return redirect(url_for("ver_repuesto", repuesto_id=repuesto_id, guardado=1))

    @app.route("/repuestos/<int:repuesto_id>/foto", methods=["POST"])
    def cambiar_foto(repuesto_id):
        repuesto = buscar(repuesto_id)
        archivo = request.form.get("archivo", "")
        accion = request.form.get("accion", "")
        if archivo not in fotos_de(repuesto) or accion not in ("principal", "quitar"):
            abort(400)
        conn = db()
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            resto = [a for a in fotos_de(repuesto) if a != archivo]
            orden = [archivo, *resto] if accion == "principal" else resto
            conn.execute(
                "UPDATE repuestos SET imagen = ? WHERE id = ?",
                (orden[0] if orden else None, repuesto_id),
            )
            conn.execute("DELETE FROM fotos WHERE repuesto_id = ?", (repuesto_id,))
            conn.executemany(
                "INSERT INTO fotos (repuesto_id, archivo) VALUES (?, ?)",
                [(repuesto_id, a) for a in orden[1:]],
            )
        if accion == "quitar":
            (carpeta_imagenes / archivo).unlink(missing_ok=True)
        return redirect(url_for("editar_repuesto", repuesto_id=repuesto_id, _anchor="fotos"))

    @app.route("/imagenes/<nombre>")
    def imagen_repuesto(nombre):
        return send_from_directory(carpeta_imagenes.resolve(), nombre)
