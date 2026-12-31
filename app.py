"""Interface web du générateur « Logement » pour Wikipédia.

Démarrage local : python app.py [--ouvrir]
Déploiement WSGI : app:app
"""
from __future__ import annotations

import argparse
from collections import OrderedDict, deque
from dataclasses import dataclass
from threading import Lock, Timer
from time import monotonic
import webbrowser

from flask import Flask, jsonify, render_template, request
from werkzeug.exceptions import RequestEntityTooLarge

from logement_wikipedia import CodeCommuneInconnu, DonneesInseeError, produire, valider_code
from cog import infos_cog


@dataclass(frozen=True)
class Resultat:
    code: str
    commune: str
    departement: str
    annee: int
    wikicode: str

    def dictionnaire(self) -> dict:
        return {
            "code": self.code,
            "commune": self.commune,
            "departement": self.departement,
            "annee": self.annee,
            "wikicode": self.wikicode,
        }


class ServiceOccupe(Exception):
    pass


class Generateur:
    """Cache temporaire et garde-fous contre les consultations en rafale.

    Aucune donnée personnelle, session ou base de données. Le cache ne contient
    que des résultats publics issus de l'Insee, et disparaît au redémarrage.
    Les limites sont appliquées par processus ; voir le Procfile.
    """

    def __init__(
        self, producteur=produire, ttl=600, capacite=256,
        simultanees=2, par_minute=10
    ):
        self.producteur = producteur
        self.ttl = ttl
        self.capacite = capacite
        self.simultanees = simultanees
        self.par_minute = par_minute
        self._lock = Lock()
        self._cache = OrderedDict()
        self._en_cours = set()
        self._departs = deque()

    def generer(self, code: str) -> Resultat:
        maintenant = monotonic()
        with self._lock:
            for cle, (expiration, _) in list(self._cache.items()):
                if expiration <= maintenant:
                    del self._cache[cle]
            if code in self._cache:
                _, resultat = self._cache[code]
                self._cache.move_to_end(code)
                return resultat
            while self._departs and maintenant - self._departs[0] >= 60:
                self._departs.popleft()
            if code in self._en_cours:
                raise ServiceOccupe(
                    "Une génération est déjà en cours pour cette commune. Réessayez dans quelques instants."
                )
            if len(self._en_cours) >= self.simultanees or len(self._departs) >= self.par_minute:
                raise ServiceOccupe(
                    "Le générateur est momentanément très sollicité. Réessayez dans quelques instants."
                )
            self._en_cours.add(code)
            self._departs.append(maintenant)
        try:
            wikicode, com, dep, _ = self.producteur(code)
            resultat = Resultat(code, com.nom, dep.nom, com.annee, wikicode)
            with self._lock:
                self._cache[code] = (monotonic() + self.ttl, resultat)
                self._cache.move_to_end(code)
                while len(self._cache) > self.capacite:
                    self._cache.popitem(last=False)
            return resultat
        finally:
            with self._lock:
                self._en_cours.discard(code)


def create_app(generateur: Generateur | None = None) -> Flask:
    app = Flask(__name__)
    app.config.update(MAX_CONTENT_LENGTH=2048, JSON_SORT_KEYS=False)
    service = generateur if generateur is not None else Generateur()

    @app.context_processor
    def source_cog():
        return {"source_cog": infos_cog()}

    def traiter(saisie):
        """Même validation et même moteur avec ou sans JavaScript."""
        if not isinstance(saisie, str) or len(saisie) > 32:
            return "", None, "Saisissez un code Insee de commune à cinq caractères.", 400
        try:
            code = valider_code(saisie)
        except DonneesInseeError as exc:
            return saisie.strip(), None, str(exc), 400
        try:
            return code, service.generer(code), None, 200
        except ServiceOccupe as exc:
            return code, None, str(exc), 429
        except CodeCommuneInconnu as exc:
            return code, None, str(exc), 400
        except DonneesInseeError as exc:
            return code, None, str(exc), 502
        except Exception:
            app.logger.exception("Échec du générateur pour une commune")
            return code, None, "Une erreur inattendue est survenue. Réessayez ultérieurement.", 500

    @app.after_request
    def headers(response):
        # L'application ne charge aucune ressource externe côté navigateur.
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self'; "
            "connect-src 'self'; img-src 'self'; object-src 'none'; "
            "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if request.endpoint != "static":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.route("/", methods=["GET", "POST"])
    def index():
        if request.method == "POST":
            code, resultat, erreur, status = traiter(request.form.get("code", ""))
            return render_template(
                "index.html", code=code, resultat=resultat, erreur=erreur
            ), status
        # Préremplissage facultatif pour un futur lien, sans lancer de requête à l'Insee.
        try:
            code = valider_code(request.args.get("code", ""))
        except DonneesInseeError:
            code = ""
        return render_template("index.html", code=code, resultat=None, erreur=None)

    @app.post("/api/logement")
    def api_logement():
        payload = request.get_json(silent=True)
        saisie = payload.get("code", "") if isinstance(payload, dict) else ""
        code, resultat, erreur, status = traiter(saisie)
        if resultat is None:
            response = jsonify(erreur=erreur)
            if status == 429:
                response.headers["Retry-After"] = "15"
            return response, status
        return jsonify(resultat.dictionnaire())

    @app.get("/healthz")
    def health():
        return jsonify(status="ok")

    @app.errorhandler(RequestEntityTooLarge)
    def trop_grand(_):
        erreur = "La saisie est trop longue. Indiquez uniquement le code Insee."
        if request.path.startswith("/api/"):
            return jsonify(erreur=erreur), 413
        return render_template(
            "index.html", code="", resultat=None, erreur=erreur
        ), 413

    return app


app = create_app()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ouvrir", action="store_true", help="Ouvrir le navigateur")
    args = parser.parse_args()
    if args.ouvrir:
        timer = Timer(1.2, lambda: webbrowser.open("http://127.0.0.1:8765/"))
        timer.daemon = True
        timer.start()
    # Serveur de développement local seulement. En production : Gunicorn/Toolforge.
    app.run(host="127.0.0.1", port=8765, debug=False, threaded=True)
