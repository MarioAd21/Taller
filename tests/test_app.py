import io
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

import dinero
import opciones
import taller_db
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
        editado = self.web.post("/repuestos/1", data={**nuevo, "nombre": "Correa nueva"})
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

        self.assertEqual(escanear("Ver").location, "/repuestos/1")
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
                self.assertEqual(web.post("/orden/nueva", data=ORDEN).location,
                                 "/orden/10000?nueva=1")
                # Al reiniciar el programa sigue, no vuelve a empezar.
                web = crear_app(ruta).test_client()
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


if __name__ == "__main__":
    unittest.main()
