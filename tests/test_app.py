import io
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

import dinero
import opciones
import alertas
import taller_db
import tecnicos
from APP import crear_app, formatear_rut

ORDEN = {
    "recepcionista": "Maria Villalobos", "fecha": "2026-12-16", "rut": "111111111",
    "nombre": "Cliente de Prueba", "celular": "912345678", "domicilio": "21 de Mayo",
    "numero": "100", "comuna": "Temuco", "producto": "LAVADORA", "numero_serie": "S/N",
    "reclamo": "No centrifuga", "valor_revision": "15.000",
    "villa": "Villa Ejemplo", "sector": "Norte", "email": "prueba@example.com",
}


class PruebasOrdenes(unittest.TestCase):
    def setUp(self):
        # Las pruebas usan ordenes 1, 2, 3; la numeracion real se prueba aparte.
        parche = mock.patch.object(opciones, "PRIMER_NUMERO", 1)
        parche.start()
        self.addCleanup(parche.stop)
        carpeta = tempfile.TemporaryDirectory()
        self.addCleanup(carpeta.cleanup)
        self.ruta = Path(carpeta.name) / "taller.db"
        self.web = crear_app(self.ruta).test_client()
        self.web.set_cookie("perfil", "general")

    def test_rut(self):
        self.assertEqual(formatear_rut("111111111"), "11.111.111-1")
        self.assertEqual(formatear_rut("11.111.111-1"), "11.111.111-1")
        for malo in ("11111111-2", "abc", "", "1", "²²²²²²²-1"):
            self.assertIsNone(formatear_rut(malo), malo)

    def test_guardar_ver_y_recordar_cliente(self):
        respuesta = self.web.post("/orden/nueva", data=ORDEN)
        self.assertEqual(respuesta.status_code, 302)
        hoja = self.web.get(respuesta.location).get_data(as_text=True)
        for texto in ("00001", "Cliente de Prueba", "15.000", "Villa Ejemplo", "prueba@example.com"):
            self.assertIn(texto, hoja)
        cliente = self.web.get("/api/cliente/111111111").get_json()
        self.assertEqual(cliente["domicilio"], "21 de Mayo")
        self.assertEqual(cliente["sector"], "Norte")
        self.assertIn("00001", self.web.get("/").get_data(as_text=True))
        self.assertEqual(self.web.get("/ordenes?numero=1").location, "/orden/1")

    def test_formulario_nuevo_tiene_todos_los_campos(self):
        pagina = self.web.get("/orden/nueva").get_data(as_text=True)
        for campo in taller_db.CAMPOS_ORDEN:
            self.assertEqual(pagina.count(f'name="{campo}"'), 1, campo)

    def test_base_antigua_se_actualiza(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "vieja.db"
            conn = taller_db.conectar(ruta)
            conn.executescript(
                "CREATE TABLE clientes (rut TEXT PRIMARY KEY, nombre TEXT NOT NULL, celular TEXT, "
                "telefono TEXT, domicilio TEXT, numero TEXT, depto TEXT, block TEXT, "
                "comuna TEXT, ciudad TEXT);"
                + taller_db.ESQUEMA.split("-- La orden")[1].split("-- Cada cambio")[0]
                .split("\n", 2)[2]
                .replace(",\n    villa TEXT, sector TEXT, email TEXT", "")
                .replace(",\n    diagnostico TEXT, solucion TEXT, estado_artefacto TEXT", "")
                .replace(",\n    version INTEGER NOT NULL DEFAULT 0", "")
            )
            conn.close()
            web = crear_app(ruta).test_client()
            self.assertEqual(web.post("/orden/nueva", data=ORDEN).status_code, 302)

    def test_orden_sin_rut(self):
        self.assertEqual(self.web.post("/orden/nueva", data={**ORDEN, "rut": ""}).status_code, 302)

    def test_datos_incompletos_o_malos_no_se_guardan(self):
        for cambio in ({"nombre": ""}, {"rut": "11111111-2"}, {"valor_revision": "quince"},
                       {"fecha": "ayer"}, {"producto": "REFRIGERADOR"}):
            respuesta = self.web.post("/orden/nueva", data={**ORDEN, **cambio})
            self.assertEqual(respuesta.status_code, 400, cambio)
        self.assertEqual(self.web.get("/orden/1").status_code, 404)

    def test_buscador(self):
        self.web.post("/orden/nueva", data={**ORDEN, "nombre": "María Pérez"})
        for consulta in ("nombre=maria", "rut=11111111", "rut=11.111", "fecha=2026-12-16",
                         "estado=Recibida"):
            pagina = self.web.get(f"/ordenes?{consulta}").get_data(as_text=True)
            self.assertIn("María Pérez", pagina, consulta)
        for consulta in ("numero=99", "numero=abc", "numero=" + "9" * 30, "nombre=zzz",
                         "estado=Entregada", "numero=1&nombre=zzz"):
            pagina = self.web.get(f"/ordenes?{consulta}").get_data(as_text=True)
            self.assertIn("No se encontraron", pagina, consulta)

    def test_trabajo_del_tecnico(self):
        self.web.post("/orden/nueva", data=ORDEN)
        cambios = {
            "version": "0", "estado": "En revisión", "tecnico": "Edison Perez",
            "diagnostico": "Motor quemado", "solucion": "Cambiar motor",
            "estado_artefacto": "Rayado", "boleta": "123",
        }
        respuesta = self.web.post("/orden/1/taller", data=cambios)
        self.assertEqual(respuesta.status_code, 302)
        hoja = self.web.get("/orden/1").get_data(as_text=True)
        for texto in ("Motor quemado", "Cambiar motor", "Rayado", "En revisión", "Recibida"):
            self.assertIn(texto, hoja)

        # Otro PC que tenia la orden abierta antes no pisa los cambios.
        viejo = self.web.post("/orden/1/taller", data={**cambios, "diagnostico": "Otro"})
        self.assertEqual(viejo.status_code, 400)
        self.assertIn("Otra persona", viejo.get_data(as_text=True))
        self.assertIn("Motor quemado", self.web.get("/orden/1").get_data(as_text=True))

        malo = self.web.post("/orden/1/taller", data={**cambios, "version": "1", "estado": "X"})
        self.assertEqual(malo.status_code, 400)
        self.assertEqual(self.web.post("/orden/9/taller", data=cambios).status_code, 404)

    def test_inventario(self):
        nuevo = {"codigo": "REP-1", "nombre": "Correa", "categoria": "Lavadora",
                 "precio": "8.000", "cantidad": "3", "minimo": "1", "compatibilidad": "Mademsa"}
        self.assertEqual(self.web.post("/repuestos/nuevo", data=nuevo).status_code, 302)
        repetido = self.web.post("/repuestos/nuevo", data={**nuevo, "codigo": "rep-1"})
        self.assertEqual(repetido.status_code, 400)

        def stock(tipo, cantidad):
            return self.web.post("/repuestos/1/stock",
                                 data={"tipo": tipo, "cantidad": cantidad}).status_code

        def por_pedir():
            return "REP-1" in self.web.get("/repuestos?por_pedir=1").get_data(as_text=True)

        self.assertFalse(por_pedir())
        self.assertEqual(stock("Salida", "5"), 400)  # solo quedan 3
        self.assertEqual(stock("Salida", "2"), 302)
        self.assertTrue(por_pedir())
        self.assertEqual(stock("Entrada", "10"), 302)
        self.assertEqual(stock("Conteo", "0"), 302)
        for malo in (("Entrada", "0"), ("Entrada", "-1"), ("Robo", "1")):
            self.assertEqual(stock(*malo), 400, malo)
        ficha = self.web.get("/repuestos/1").get_data(as_text=True)
        self.assertIn("quedan 0", ficha)
        self.assertIn("Stock inicial", ficha)
        self.assertIn("Correa", self.web.get("/repuestos?q=mademsa").get_data(as_text=True))

        # Editar los datos no cambia el stock.
        editado = self.web.post("/repuestos/1/editar", data={**nuevo, "nombre": "Correa nueva"})
        self.assertEqual(editado.status_code, 302)
        self.assertIn("quedan 0", self.web.get("/repuestos/1").get_data(as_text=True))

    def test_imagen_de_repuesto(self):
        base = {"codigo": "REP-2", "nombre": "Perilla", "categoria": "Cocina"}

        def enviar(contenido):
            return self.web.post("/repuestos/nuevo", data={
                **base, "imagen": (io.BytesIO(contenido), "foto.png")})

        self.assertEqual(enviar(b"<script>no es una imagen</script>").status_code, 400)
        foto = b"\x89PNG\r\n\x1a\n" + b"0" * 20
        self.assertEqual(enviar(foto).status_code, 302)
        pagina = self.web.get("/repuestos/1").get_data(as_text=True)
        ruta = pagina.split('src="/imagenes/')[1].split('"')[0]
        with self.web.get(f"/imagenes/{ruta}") as respuesta:
            self.assertEqual(respuesta.data, foto)

    def test_codigos_y_escaneo(self):
        base = {"codigo": "", "nombre": "Correa", "categoria": "Lavadora", "cantidad": "1"}
        self.assertEqual(self.web.post("/repuestos/nuevo", data=base).status_code, 302)
        self.assertIn("R00001", self.web.get("/repuestos/1").get_data(as_text=True))
        for malo in ("con espacio", "ñandú", "X" * 16):
            respuesta = self.web.post("/repuestos/nuevo", data={**base, "codigo": malo})
            self.assertEqual(respuesta.status_code, 400, malo)

        def escanear(modo, codigo="r00001"):
            return self.web.post("/repuestos/escanear", data={"modo": modo, "codigo": codigo})

        visto = self.web.get(escanear("Ver").location).get_data(as_text=True)
        self.assertIn("quedan <b>", visto)
        self.assertIn('href="/repuestos/1">Ver todos los detalles', visto)
        self.assertEqual(self.web.get("/repuestos?q=R00001").location, "/repuestos/1")
        self.assertIn("quedan <b>2</b>", self.web.get(escanear("Entrada").location).get_data(as_text=True))
        escanear("Salida")
        escanear("Salida")
        self.assertIn("No quedan unidades", escanear("Salida").get_data(as_text=True))
        self.assertIn("Crearlo", escanear("Entrada", "NOEXISTE").get_data(as_text=True))
        hoja = self.web.get("/repuestos/1/etiquetas?cantidad=3").get_data(as_text=True)
        self.assertEqual(hoja.count('class="etiqueta"'), 3)

    def test_presupuesto_y_stock(self):
        self.web.post("/orden/nueva", data=ORDEN)
        self.web.post("/repuestos/nuevo", data={
            "codigo": "MOT1", "nombre": "Motor", "categoria": "Lavadora",
            "precio": "95000", "cantidad": "0"})

        def agregar(**datos):
            return self.web.post("/orden/1/lineas", data=datos).status_code

        version = [0]

        def estado(nuevo):
            codigo = self.web.post("/orden/1/taller", data={
                "version": str(version[0]), "estado": nuevo, "tecnico": ""}).status_code
            version[0] += codigo == 302
            return codigo

        def stock():
            pagina = self.web.get("/repuestos/1").get_data(as_text=True)
            return int(pagina.split("Stock: quedan ")[1].split("<")[0])

        self.assertEqual(agregar(codigo="mot1", cantidad="1"), 302)
        self.assertEqual(agregar(descripcion="Mano de obra", cantidad="1", valor="15.000"), 302)
        self.assertEqual(agregar(codigo="NOEXISTE", cantidad="1"), 400)
        self.assertEqual(agregar(descripcion="X", cantidad="0", valor="1"), 400)
        hoja = self.web.get("/orden/1").get_data(as_text=True)
        for texto in ("110.000", "95.000", "Mano de obra"):  # subtotal y total
            self.assertIn(texto, hoja)

        # Aprobada sin stock: aparece en la lista de pedidos.
        self.assertEqual(estado("Aprobada"), 302)
        self.assertIn("Faltan para órdenes aprobadas",
                      self.web.get("/repuestos?por_pedir=1").get_data(as_text=True))
        # No se puede dar por reparada sin el repuesto, y nada cambia.
        self.assertEqual(estado("Reparada"), 400)
        self.assertNotIn("Reparada</td>", self.web.get("/orden/1").get_data(as_text=True))

        self.web.post("/repuestos/1/stock", data={"tipo": "Entrada", "cantidad": "2"})
        self.assertEqual(stock(), 2)
        self.assertEqual(estado("Reparada"), 302)
        self.assertEqual(stock(), 1)
        self.assertEqual(estado("Entregada"), 302)
        self.assertEqual(stock(), 1)  # no se descuenta dos veces
        self.assertEqual(agregar(codigo="MOT1", cantidad="1"), 400)  # presupuesto cerrado
        self.assertEqual(self.web.post("/orden/1/lineas/1/quitar").status_code, 400)

        self.assertEqual(estado("En reparación"), 302)
        self.assertEqual(stock(), 2)  # se devuelve
        self.assertEqual(self.web.post("/orden/1/lineas/1/quitar").status_code, 302)
        self.assertEqual(estado("Reparada"), 302)
        self.assertEqual(stock(), 2)

    def test_contadores(self):
        self.web.post("/orden/nueva", data=ORDEN)
        self.web.post("/orden/nueva", data={**ORDEN, "nombre": "Otra Persona"})
        self.web.post("/orden/2/taller", data={"version": "0", "estado": "Entregada"})
        pagina = self.web.get("/").get_data(as_text=True)
        for estado in opciones.ESTADOS:
            self.assertIn(opciones.CONTADORES[estado][0], pagina)
        self.assertIn("<b>1</b> órdenes en el taller", pagina)
        en_taller = self.web.get("/ordenes?en_taller=1").get_data(as_text=True)
        self.assertNotIn("Otra Persona", en_taller)
        self.assertIn("Cliente de Prueba", en_taller)

    def test_numeracion_parte_en_10000(self):
        with tempfile.TemporaryDirectory() as carpeta:
            ruta = Path(carpeta) / "nueva.db"
            with mock.patch.object(opciones, "PRIMER_NUMERO", 10000):
                web = crear_app(ruta).test_client()
                web.set_cookie("perfil", "general")
                self.assertEqual(web.post("/orden/nueva", data=ORDEN).location,
                                 "/orden/10000?nueva=1")
                # Al reiniciar el programa sigue, no vuelve a empezar.
                web = crear_app(ruta).test_client()
                web.set_cookie("perfil", "general")
                self.assertEqual(web.post("/orden/nueva", data=ORDEN).location,
                                 "/orden/10001?nueva=1")

    def test_dinero(self):
        hoy = date.today().isoformat()
        self.web.post("/repuestos/nuevo", data={
            "codigo": "MOT1", "nombre": "Motor", "categoria": "Lavadora",
            "precio": "95000", "costo": "60000", "cantidad": "5"})
        for numero in (1, 2):
            self.web.post("/orden/nueva", data={**ORDEN, "fecha": hoy})
            self.web.post(f"/orden/{numero}/lineas", data={"codigo": "MOT1", "cantidad": "1"})

        def estado(numero, nuevo, version):
            self.assertEqual(self.web.post(f"/orden/{numero}/taller", data={
                "version": version, "estado": nuevo}).status_code, 302)

        def cifras():
            conn = taller_db.conectar(self.ruta)
            try:
                return dinero.resumen(conn)
            finally:
                conn.close()

        estado(1, "Aprobada", "0")
        self.assertEqual(cifras()["por_cobrar"], 80000)
        self.assertEqual(cifras()["mes"]["ingresos"], 30000)  # solo los dos abonos
        estado(1, "Entregada", "1")
        # La segunda la rechaza el cliente: no se cobra ni se gasta el repuesto.
        estado(2, "Rechazada", "0")
        estado(2, "Entregada", "1")

        r = cifras()
        self.assertEqual(r["mes"]["ingresos"], 110000)
        self.assertEqual(r["mes"]["costo"], 60000)
        self.assertEqual(r["mes"]["ganancia"], 50000)
        self.assertEqual(r["hoy"]["ingresos"], 110000)
        self.assertEqual(r["por_cobrar"], 0)
        self.assertEqual(r["inventario"]["costo"], 4 * 60000)
        self.assertIn("110.000", self.web.get("/").get_data(as_text=True))

    def test_imprime_dos_copias_solo_al_guardar(self):
        destino = self.web.post("/orden/nueva", data=ORDEN).location
        nueva = self.web.get(destino).get_data(as_text=True)
        self.assertEqual(nueva.count('<article class="papel">'), 2)
        self.assertIn("imprimir.js", nueva)
        despues = self.web.get("/orden/1").get_data(as_text=True)
        self.assertEqual(despues.count('<article class="papel">'), 1)
        self.assertNotIn("imprimir.js", despues)

    def test_buscar_repuesto_por_modelo(self):
        for codigo, modelos in (("A1", "Mademsa Efficace, Fensa Premium"), ("B2", "Splendid 7L")):
            self.web.post("/repuestos/nuevo", data={
                "codigo": codigo, "nombre": "Pieza " + codigo, "categoria": "Lavadora",
                "compatibilidad": modelos})
        pagina = self.web.get("/repuestos?modelo=premium").get_data(as_text=True)
        self.assertIn('<span class="modelo">Fensa Premium</span>', pagina)
        self.assertNotIn("Pieza B2", pagina)
        self.assertIn("No se encontraron",
                      self.web.get("/repuestos?modelo=zzz").get_data(as_text=True))

    def test_muchos_modelos_quedan_plegados(self):
        modelos = ", ".join(f"Modelo {n}" for n in range(30)) + "\nSplendid Último"
        self.web.post("/repuestos/nuevo", data={
            "codigo": "A1", "nombre": "Pieza", "categoria": "Lavadora", "compatibilidad": modelos})
        pagina = self.web.get("/repuestos").get_data(as_text=True)
        self.assertIn("+28 más", pagina)
        # El modelo buscado queda a la vista aunque sea el ultimo de la lista.
        filtrada = self.web.get("/repuestos?modelo=ultimo").get_data(as_text=True)
        self.assertLess(filtrada.index("Splendid Último</span>"), filtrada.index("+28 más"))

    def test_ficha_de_repuesto(self):
        self.web.post("/repuestos/nuevo", data={
            "codigo": "A1", "nombre": "Pieza", "categoria": "Lavadora", "precio": "9000",
            "descripcion": "Texto de la pieza", "compatibilidad": "Fensa Premium"})
        ficha = self.web.get("/repuestos/1").get_data(as_text=True)
        for texto in ("$9.000", "Texto de la pieza", "Fensa Premium", 'aria-label="A1"',
                      "Sin foto", "Editar datos"):
            self.assertIn(texto, ficha)
        editar = self.web.get("/repuestos/1/editar").get_data(as_text=True)
        self.assertIn('name="descripcion"', editar)
        self.assertNotIn('name="tipo"', editar)

    def test_pago_semanal_y_filtro_por_tecnico(self):
        for numero in (1, 2, 3):
            self.web.post("/orden/nueva", data=ORDEN)
            self.web.post(f"/orden/{numero}/lineas",
                          data={"descripcion": "Mano de obra", "cantidad": "1", "valor": "40000"})

        self.web.post("/repuestos/nuevo", data={
            "codigo": "A1", "nombre": "Bomba", "categoria": "Lavadora",
            "precio": "22000", "cantidad": "5"})
        self.web.post("/orden/1/lineas", data={"codigo": "A1", "cantidad": "2"})

        def estado(numero, nuevo, version, tecnico="Edison Perez"):
            self.assertEqual(self.web.post(f"/orden/{numero}/taller", data={
                "version": version, "estado": nuevo, "tecnico": tecnico}).status_code, 302)

        estado(1, "Reparada", "0")
        estado(1, "Entregada", "1")          # no se paga dos veces
        estado(2, "Rechazada", "0")          # solo la revision
        estado(3, "En reparación", "0")      # todavia no cuenta
        datos = {"porcentaje_0": "0", "porcentaje_1": "50", "porcentaje_2": "0"}
        self.assertEqual(self.web.post("/tecnicos/porcentajes", data=datos).status_code, 302)
        self.assertEqual(self.web.post("/tecnicos/porcentajes",
                                       data={**datos, "porcentaje_0": "101"}).status_code, 400)

        conn = taller_db.conectar(self.ruta)
        try:
            edison = tecnicos.semana(conn, date.today())["tecnicos"]["Edison Perez"]
            pasada = tecnicos.semana(conn, date.today() - timedelta(days=7))
        finally:
            conn.close()
        self.assertEqual(edison["reparadas"], 1)
        # Orden 1: 40.000 + 44.000 en repuestos. Orden 2 rechazada: solo la revision.
        self.assertEqual(edison["total"], 84000 + 15000)
        self.assertEqual(edison["repuestos"], 44000)
        self.assertEqual(edison["queda"], 40000 + 15000)
        self.assertEqual(edison["pago"], 27500)
        self.assertEqual(pasada["tecnicos"]["Edison Perez"]["pago"], 0)
        for consulta in ("", "?semana=xx", "?semana=0001-01-01", "?semana=9999-12-31"):
            self.assertEqual(self.web.get("/tecnicos" + consulta).status_code, 200, consulta)

        solo = self.web.get("/tecnicos?tecnico=Cristian+Gomez").get_data(as_text=True)
        self.assertIn("Cristian Gomez no tiene trabajos", solo)
        self.assertNotIn("Edison Perez · le corresponde", solo)
        uno = self.web.get("/tecnicos?tecnico=Edison+Perez").get_data(as_text=True)
        self.assertIn("Edison Perez · le corresponde $27.500", uno)

        filtrada = self.web.get("/ordenes?tecnico=Edison+Perez").get_data(as_text=True)
        self.assertIn("/orden/1", filtrada)
        otra = self.web.get("/ordenes?tecnico=Cristian+Gomez").get_data(as_text=True)
        self.assertIn("No se encontraron", otra)

    def test_precio_ajustado(self):
        self.web.post("/orden/nueva", data=ORDEN)
        self.web.post("/orden/1/lineas",
                      data={"descripcion": "Cambio de bomba", "cantidad": "1", "valor": "99000"})
        rechazo = self.web.post("/orden/1/ajuste", data={"total_ajustado": "100"})
        self.assertEqual(rechazo.status_code, 400)
        self.web.post("/orden/1/ajuste",
                      data={"total_ajustado": "80.000", "motivo_ajuste": "cliente frecuente"})
        pagina = self.web.get("/orden/1").get_data(as_text=True)
        papel = pagina[pagina.index('<article class="papel">'):]
        self.assertIn("80.000", papel)
        self.assertIn("Cambio de bomba", papel)
        self.assertNotIn("99.000", papel)
        self.assertNotIn("cliente frecuente", papel)

        self.web.post("/orden/1/taller", data={
            "version": "0", "estado": "Reparada", "tecnico": "Edison Perez"})
        conn = taller_db.conectar(self.ruta)
        try:
            edison = tecnicos.semana(conn, date.today())["tecnicos"]["Edison Perez"]
        finally:
            conn.close()
        self.assertEqual(edison["total"], 80000)

        self.web.post("/orden/1/ajuste", data={"total_ajustado": ""})
        self.assertIn("99.000", self.web.get("/orden/1").get_data(as_text=True))

    def test_avisos_de_atraso(self):
        def recibida_hace(dias):
            fecha = (date.today() - timedelta(days=dias)).isoformat()
            self.web.post("/orden/nueva", data={**ORDEN, "fecha": fecha})

        for dias in (0, 2, 9):
            recibida_hace(dias)
        conn = taller_db.conectar(self.ruta)
        try:
            lista = alertas.atrasadas(conn)
        finally:
            conn.close()
        self.assertEqual([(o["numero_orden"], o["dias"], o["alerta"]) for o in lista],
                         [(3, 9, "urgente"), (2, 2, "atencion")])

        inicio = self.web.get("/").get_data(as_text=True)
        self.assertIn("2 atrasadas", inicio)
        self.assertIn("Falta revisar", inicio)
        filtradas = self.web.get("/ordenes?atrasadas=1").get_data(as_text=True)
        self.assertNotIn('href="/orden/1"', filtradas)
        self.assertIn('href="/orden/3"', filtradas)

        # Al cambiar de estado la cuenta vuelve a cero.
        self.web.post("/orden/3/taller", data={"version": "0", "estado": "En revisión"})
        self.assertIn("1 atrasada<", self.web.get("/").get_data(as_text=True))

    def test_vista_de_tecnico(self):
        for _ in range(3):
            self.web.post("/orden/nueva", data=ORDEN)
        self.web.post("/orden/1/taller", data={"version": "0", "estado": "En revisión",
                                               "tecnico": "Edison Perez"})
        self.web.post("/orden/2/taller", data={"version": "0", "estado": "En revisión",
                                               "tecnico": "Cristian Gomez"})
        self.web.delete_cookie("perfil")
        self.assertEqual(self.web.get("/").location, "/entrar")
        self.assertIn("¿Qué técnico eres?",
                      self.web.get("/entrar?tecnico=1").get_data(as_text=True))
        self.assertEqual(self.web.post("/entrar", data={"perfil": "t1"}).location, "/mis-ordenes")

        mias = self.web.get("/mis-ordenes").get_data(as_text=True)
        self.assertIn('href="/orden/1"', mias)
        self.assertIn('href="/orden/3"', mias)
        self.assertNotIn('href="/orden/2"', mias)
        for ajena in ("/", "/ordenes", "/tecnicos", "/orden/nueva", "/orden/2",
                      "/repuestos/nuevo", "/api/cliente/111111111"):
            self.assertEqual(self.web.get(ajena).location, "/mis-ordenes", ajena)
        self.assertEqual(self.web.post("/orden/1/ajuste", data={"total_ajustado": "1"}).location,
                         "/mis-ordenes")
        hoja = self.web.get("/orden/3").get_data(as_text=True)
        self.assertNotIn('name="total_ajustado"', hoja)

        # Al guardar una libre queda a su nombre, aunque el formulario diga otro.
        self.web.post("/orden/3/taller", data={"version": "0", "estado": "En revisión",
                                               "tecnico": "Nector Ruminot"})
        conn = taller_db.conectar(self.ruta)
        try:
            fila = conn.execute("SELECT tecnico FROM ordenes WHERE numero_orden = 3").fetchone()
        finally:
            conn.close()
        self.assertEqual(fila["tecnico"], "Edison Perez")

    def test_lugar_en_bodega(self):
        for codigo, lugar in (("A1", "Estante 1"), ("B2", "  estante   1 "),
                              ("C3", "Estante 10"), ("D4", "Estante 2"), ("E5", "")):
            self.web.post("/repuestos/nuevo", data={
                "codigo": codigo, "nombre": "Pieza " + codigo, "categoria": "Lavadora",
                "ubicacion": lugar})
        uno = self.web.get("/repuestos?lugar=ESTANTE+1").get_data(as_text=True)
        self.assertIn("Pieza A1", uno)
        self.assertIn("Pieza B2", uno)
        self.assertNotIn("Pieza C3", uno)
        self.assertIn("Pieza C3", self.web.get("/repuestos?q=estante+10").get_data(as_text=True))

        bodega = self.web.get("/repuestos/bodega").get_data(as_text=True)
        orden = [bodega.index(t) for t in ('">Estante 1</h2>', '">Estante 2</h2>',
                                           '">Estante 10</h2>', "Sin lugar asignado (1)")]
        self.assertEqual(orden, sorted(orden))
        self.assertNotIn("estante   1", bodega)
        self.web.set_cookie("perfil", "t0")
        self.assertEqual(self.web.get("/repuestos/bodega").status_code, 200)

    def test_varios_lugares(self):
        self.web.post("/repuestos/nuevo", data={
            "codigo": "A1", "nombre": "Pieza", "categoria": "Lavadora",
            "ubicacion": ["Estante 1", "Cajón 4", "estante 1", ""]})
        for lugar in ("estante+1", "cajon+4", "caj"):
            self.assertIn("A1", self.web.get("/repuestos?lugar=" + lugar).get_data(as_text=True),
                          lugar)
        bodega = self.web.get("/repuestos/bodega").get_data(as_text=True)
        self.assertEqual(bodega.count(">Pieza</td>"), 2)
        editar = self.web.get("/repuestos/1/editar").get_data(as_text=True)
        self.assertEqual(editar.count('value="Estante 1"'), 1 + editar.count('<option value="Estante 1">'))
        self.assertIn('value="Cajón 4"', editar)

    def test_varias_fotos(self):
        png = b"\x89PNG\r\n\x1a\n"
        base = {"codigo": "A1", "nombre": "Pieza", "categoria": "Lavadora"}
        self.web.post("/repuestos/nuevo", data={
            **base, "imagen": [(io.BytesIO(png + b"1"), "a.png"), (io.BytesIO(png + b"2"), "b.png")]})
        self.web.post("/repuestos/1/editar", data={**base, "imagen": (io.BytesIO(png + b"3"), "c.png")})
        carpeta = self.ruta.parent / "imagenes"

        def guardadas():
            editar = self.web.get("/repuestos/1/editar").get_data(as_text=True)
            return [t.split('"')[0] for t in editar.split('name="archivo" value="')[1:]]

        primera, segunda, tercera = guardadas()
        cambiar = lambda archivo, accion: self.web.post(
            "/repuestos/1/foto", data={"archivo": archivo, "accion": accion})
        cambiar(tercera, "principal")
        self.assertEqual(guardadas(), [tercera, primera, segunda])
        cambiar(tercera, "quitar")
        self.assertEqual(guardadas(), [primera, segunda])
        self.assertFalse((carpeta / tercera).exists())
        self.assertEqual(cambiar("../taller.db", "quitar").status_code, 400)

    def test_respaldo(self):
        self.web.post("/orden/nueva", data=ORDEN)
        self.web.post("/repuestos/nuevo", data={
            "codigo": "A1", "nombre": "Pieza", "categoria": "Lavadora",
            "imagen": (io.BytesIO(b"\x89PNG\r\n\x1a\n1"), "a.png")})
        self.assertIn("Sin respaldo", self.web.get("/").get_data(as_text=True))
        destino = self.ruta.parent / "pendrive"
        self.web.post("/respaldo", data={"accion": "carpeta", "carpeta": str(destino)})
        self.assertNotIn("Sin respaldo", self.web.get("/").get_data(as_text=True))

        archivo = destino / f"taller-{date.today().isoformat()}.db"
        conn = taller_db.conectar(archivo)
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM ordenes").fetchone()[0], 1)
        finally:
            conn.close()
        self.assertEqual(len(list((destino / "imagenes").iterdir())), 1)

        # Solo quedan los ultimos 30 dias.
        for dia in range(1, 41):
            (destino / f"taller-2000-01-{dia:02d}.db").write_bytes(b"")
        self.web.post("/respaldo", data={"accion": "ahora"})
        self.assertEqual(len(list(destino.glob("taller-*.db"))), 30)
        self.assertTrue(archivo.exists())

        # Desde otro PC no se puede elegir la carpeta.
        ajeno = self.web.post("/respaldo", data={"accion": "carpeta", "carpeta": "x"},
                              environ_base={"REMOTE_ADDR": "192.168.1.50"})
        self.assertEqual(ajeno.status_code, 403)

        # Si el destino falla se avisa en el menu.
        ocupado = self.ruta.parent / "ocupado"
        ocupado.write_text("es un archivo, no una carpeta")
        self.web.post("/respaldo", data={"accion": "carpeta", "carpeta": str(ocupado)})
        self.assertIn("No se pudo respaldar", self.web.get("/respaldo").get_data(as_text=True))
        self.assertIn("Sin respaldo", self.web.get("/").get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
