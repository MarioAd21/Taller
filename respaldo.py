"""Copia automatica de las ordenes, los repuestos y las fotos.

Se respalda al abrir el programa y cada hora mientras esta abierto. Queda un
archivo por dia (el de hoy se va actualizando) y se guardan los ultimos 30. Las
fotos se copian una sola vez y no se borran.
"""
import json
import os
import shutil
import sqlite3
import threading
from datetime import datetime
from pathlib import Path

from flask import abort, redirect, render_template, request, url_for

DIAS_GUARDADOS = 30
CADA_SEGUNDOS = 3600
_candado = threading.Lock()


class Respaldo:
    def __init__(self, ruta_db):
        self.ruta_db = Path(ruta_db)
        self.datos = self.ruta_db.parent
        self.ajustes = self.datos / "respaldo.json"
        # Fuera de "datos", para que borrar esa carpeta no se lleve las copias.
        self.por_defecto = self.datos.parent / "respaldos"

    def leer(self):
        try:
            return json.loads(self.ajustes.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _anotar(self, **cambios):
        self.ajustes.write_text(
            json.dumps({**self.leer(), **cambios}, ensure_ascii=False), encoding="utf-8"
        )

    @property
    def carpeta(self):
        return Path(self.leer().get("carpeta") or self.por_defecto)

    def elegir_carpeta(self, texto):
        """Guarda el destino. Vacio vuelve al que viene por defecto."""
        with _candado:
            self._anotar(carpeta=texto.strip().strip('"'), ultimo=None, error=None)

    def hacer(self, ahora=None):
        """Respalda ahora. Devuelve True si quedo bien; el error queda anotado."""
        ahora = ahora or datetime.now()
        with _candado:
            try:
                self._copiar(ahora)
            except (OSError, sqlite3.Error) as error:
                self._anotar(error=str(error))
                return False
            self._anotar(ultimo=ahora.isoformat(timespec="minutes"), error=None)
            return True

    def _copiar(self, ahora):
        carpeta = self.carpeta
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / f"taller-{ahora:%Y-%m-%d}.db"
        temporal = destino.with_suffix(".tmp")
        temporal.unlink(missing_ok=True)
        # La copia de SQLite sale completa aunque haya gente guardando.
        origen = sqlite3.connect(self.ruta_db, timeout=10)
        try:
            copia = sqlite3.connect(temporal)
            try:
                origen.backup(copia)
            finally:
                copia.close()
        finally:
            origen.close()
        os.replace(temporal, destino)  # nunca queda un respaldo a medias

        fotos = self.datos / "imagenes"
        if fotos.is_dir():
            (carpeta / "imagenes").mkdir(exist_ok=True)
            for foto in fotos.iterdir():
                copiada = carpeta / "imagenes" / foto.name
                if foto.is_file() and not (
                    copiada.exists() and copiada.stat().st_size == foto.stat().st_size
                ):
                    shutil.copy2(foto, copiada)

        for viejo in sorted(carpeta.glob("taller-????-??-??.db"))[:-DIAS_GUARDADOS]:
            viejo.unlink()

    def estado(self, ahora=None):
        ahora = ahora or datetime.now()
        ajustes = self.leer()
        ultimo = ajustes.get("ultimo")
        ultimo = datetime.fromisoformat(ultimo) if ultimo else None
        carpeta = self.carpeta
        return {
            "carpeta": str(carpeta),
            "elegida": ajustes.get("carpeta") or "",
            "ultimo": ultimo,
            "error": ajustes.get("error"),
            "atrasado": bool(ajustes.get("error"))
            or ultimo is None or (ahora - ultimo).total_seconds() > 24 * 3600,
            # En el mismo disco no protege si ese disco falla.
            "mismo_disco": carpeta.resolve().drive == self.datos.resolve().drive,
        }

    def iniciar(self):
        """Respalda ya y luego cada hora, sin detener el programa."""
        def ciclo():
            self.hacer()
            reloj = threading.Timer(CADA_SEGUNDOS, ciclo)
            reloj.daemon = True
            reloj.start()

        hilo = threading.Thread(target=ciclo, daemon=True)
        hilo.start()


def registrar(app, respaldo):
    def en_este_pc():
        return request.remote_addr in ("127.0.0.1", "::1")

    @app.route("/respaldo", methods=["GET", "POST"])
    def pantalla_respaldo():
        if request.method == "POST":
            if request.form.get("accion") == "carpeta":
                # Elegir donde se escriben archivos solo desde el PC principal.
                if not en_este_pc():
                    abort(403)
                respaldo.elegir_carpeta(request.form.get("carpeta", ""))
            respaldo.hacer()
            return redirect(url_for("pantalla_respaldo"))
        return render_template(
            "respaldo.html", r=respaldo.estado(), en_este_pc=en_este_pc()
        )
