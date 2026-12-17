# Taller - Central Repuestos Villalobos

Sistema de órdenes de trabajo para el servicio técnico.

## Instalación (solo en el PC que guarda los datos)

1. Instalar Python 3.
2. En esta carpeta: `python -m pip install -r requirements.txt`

## Uso

Abrir `Taller.bat`. Se abre una ventana negra (no cerrarla mientras se trabaja) y el navegador.
La ventana muestra la dirección que deben escribir los demás PC de la red.
La primera vez, Windows puede preguntar por el firewall: permitir solo en redes privadas.

No hay claves de acceso: cualquiera conectado a la red del local puede ver las órdenes.
No usarlo en un wifi que se comparta con clientes.

Las páginas de la carpeta `templates` no se abren con doble clic (se ven con códigos
`{% ... %}`): solo funcionan a través del programa.

## Inicio y dinero

Los ingresos son lo cobrado: el abono al recibir la orden y el saldo al marcarla **Entregada**.
La ganancia resta el costo de los repuestos usados (campo «Precio de costo» de cada repuesto).
Las ventas de mesón no se registran todavía.

## Presupuesto

En cada orden se agregan repuestos (escaneando o buscando) y cobros como mano de obra.
El total descuenta el abono de la revisión. El stock se descuenta al dejar la orden en
**Reparada** o **Entregada**, y vuelve si se cambia a otro estado.

## Repuestos

En **Repuestos** se registra cada producto con su cantidad y stock mínimo. Las filas en rojo
(quedan igual o menos que el mínimo) forman la lista de lo que hay que pedir.

### Códigos de barra

Si el código se deja vacío, el sistema crea uno (R00001, R00002...). Desde cada repuesto se
imprimen etiquetas de 50 x 25 mm (imprimir al 100 %). En **Escanear** se puede ver, sumar o
restar un repuesto con la pistola. La pistola debe enviar Enter después de cada lectura.

## Datos

Todo queda en la carpeta `datos` (base de datos y fotos de repuestos). No se sube a GitHub:
**hay que respaldar la carpeta** (copiarla a un pendrive o a la nube con el sistema cerrado).

## Listas

Técnicos, recepcionistas, artefactos y comunas se editan en `opciones.py`.

## Pruebas

`python -m unittest`

La carpeta `diseño web` es la maqueta original y no la usa el sistema.
