"""Listas del taller. Para agregar o quitar personas u opciones, edite aqui."""

# Numero de la primera orden del sistema (sigue despues del talonario en papel).
PRIMER_NUMERO = 10000

TECNICOS = ["Nector Ruminot", "Edison Perez", "Cristian Gomez"]

RECEPCIONISTAS = ["Maria Villalobos", "Mario Antipan (hijo)", "Mario Antipan (padre)"]

PRODUCTOS = [
    "LAVADORA", "SECADORA", "LAVADORA/SECADORA", "COCINA", "HORNO EMPOTRADO",
    "HORNO ELECTRICO", "CAFETERA", "LICUADORA", "CALEFONT", "ESTUFA A GAS",
    "ESTUFA A MECHA", "CALEFACTOR", "ESTUFA FAN HEATHER", "OTRO",
]

COMUNAS = [
    "Temuco", "Padre Las Casas", "Labranza", "Villarrica", "Pucón",
    "Nueva Imperial", "Carahue", "Freire", "Pitrufquén", "Gorbea",
    "Loncoche", "Lautaro", "Victoria", "Angol", "Otro",
]

# Estados de una orden, en el orden en que normalmente ocurren.
ESTADOS = [
    "Recibida", "En revisión", "Revisada", "Presupuestada", "Aprobada", "Rechazada",
    "Esperando repuesto", "En reparación", "Reparada", "Entregada",
]

# Categorias del inventario de repuestos.
CATEGORIAS = [
    "Lavadora", "Secadora", "Calefón", "Cocina", "Horno", "Estufa",
    "Licuadora", "Cafetera", "General / Otros",
]

# Texto del contador de cada estado en la pantalla de inicio y su color.
CONTADORES = {
    "Recibida": ("Recibidas, por revisar", "celeste"),
    "En revisión": ("En revisión", "celeste"),
    "Revisada": ("Revisadas, pendientes de presupuesto", "amarillo"),
    "Presupuestada": ("Presupuestadas, esperando al cliente", "amarillo"),
    "Aprobada": ("Pendientes de reparación", "azul"),
    "Rechazada": ("Rechazadas por el cliente", "rojo"),
    "Esperando repuesto": ("Esperando repuesto", "amarillo"),
    "En reparación": ("En reparación", "azul"),
    "Reparada": ("Reparadas, por entregar", "verde"),
    "Entregada": ("Entregadas", "gris"),
}

# Dias que puede estar una orden en cada estado antes de avisar, y que hay que hacer.
# Cambie los numeros segun el ritmo del taller.
PLAZOS = {
    "Recibida": (2, "Falta revisar"),
    "En revisión": (3, "Terminar la revisión"),
    "Revisada": (2, "Falta el presupuesto"),
    "Presupuestada": (3, "Llamar al cliente"),
    "Aprobada": (3, "Falta comenzar la reparación"),
    "Rechazada": (15, "Avisar que retire"),
    "Esperando repuesto": (7, "Revisar el pedido del repuesto"),
    "En reparación": (5, "Terminar la reparación"),
    "Reparada": (15, "Avisar que retire"),
}
