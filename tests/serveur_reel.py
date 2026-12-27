"""Le serveur Cockpit complet (uvicorn, vrai port, base temporaire), pour les tests qui passent par le réseau."""

import tempfile
import threading
import time
from pathlib import Path

import uvicorn

import configuration
import principal
import stockage


class ServeurReel:
    """Le serveur Cockpit dans un fil, sur un port libre, avec une base temporaire."""

    def __enter__(self):
        self._tmp = tempfile.TemporaryDirectory()
        self._anciens = configuration.BASE, configuration.COFFRE, configuration.FSHUB      # jamais la vraie clé ni le vrai cache FsHub
        racine = Path(self._tmp.name)
        configuration.BASE, configuration.COFFRE, configuration.FSHUB = racine / "cockpit.sqlite", racine / "secrets.json", racine / "fshub"
        configuration_uvicorn = uvicorn.Config(principal.app, host="127.0.0.1", port=0, log_level="error")
        self.serveur = uvicorn.Server(configuration_uvicorn)
        self.fil = threading.Thread(target=self.serveur.run, daemon=True)
        self.fil.start()
        limite = time.monotonic() + 15
        while not self.serveur.started:
            if time.monotonic() > limite:
                raise RuntimeError("le serveur n'a pas démarré")
            time.sleep(0.05)
        self.url = f"http://127.0.0.1:{self.serveur.servers[0].sockets[0].getsockname()[1]}"
        return self

    def __exit__(self, *_):
        self.serveur.should_exit = True
        self.fil.join(timeout=15)
        configuration.BASE, configuration.COFFRE, configuration.FSHUB = self._anciens
        self._tmp.cleanup()

    def connexion(self):
        return stockage.ouvrir(configuration.BASE)
