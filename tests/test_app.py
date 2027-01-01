"""Tests hors ligne : aucune consultation de l'Insee."""
import unittest
from types import SimpleNamespace
from unittest.mock import Mock

from app import create_app, Generateur
from logement_wikipedia import DonneesInseeError


WIKI = "=== Logement ===\n<ref name=LOGT1 group=Insee/>\n{| class=\"wikitable\"\n|+ Le logement en 2023.\n|}\n"


def simulation(code):
    return WIKI, SimpleNamespace(nom="Commune test", annee=2023), SimpleNamespace(nom="Département test"), None


class ApplicationTest(unittest.TestCase):
    def setUp(self):
        self.producteur = Mock(side_effect=simulation)
        self.service = Generateur(producteur=self.producteur)
        self.client = create_app(self.service).test_client()

    def test_accueil_et_prefill(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        page = self.client.get("/?code=2a004").get_data(as_text=True)
        self.assertIn('value="2A004"', page)
        self.assertIn('name="code"', page)
        self.assertNotIn('name="annee"', page)
        self.producteur.assert_not_called()

    def test_api_et_cache(self):
        r = self.client.post("/api/logement", json={"code": "01001"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json["code"], "01001")
        self.assertEqual(r.json["annee"], 2023)
        self.assertEqual(r.json["wikicode"], WIKI)
        self.assertEqual(self.client.post("/api/logement", json={"code": "01001"}).json, r.json)
        self.producteur.assert_called_once_with("01001")

    def test_corse(self):
        r = self.client.post("/api/logement", json={"code": " 2a004 "})
        self.assertEqual(r.status_code, 200)
        self.producteur.assert_called_once_with("2A004")

    def test_code_invalide(self):
        for x in ("ABCD", "123", "123456", "http://insee.fr/", 59232, None):
            with self.subTest(x=x):
                r = self.client.post("/api/logement", json={"code": x})
                self.assertEqual(r.status_code, 400)
                self.assertIn("erreur", r.json)
        self.producteur.assert_not_called()

    def test_sans_javascript(self):
        r = self.client.post("/", data={"code": "59232"})
        self.assertEqual(r.status_code, 200)
        self.assertIn("Wikicode généré", r.get_data(as_text=True))
        self.assertIn("&lt;ref", r.get_data(as_text=True))

    def test_erreur_insee(self):
        self.producteur.side_effect = DonneesInseeError("Millésimes incompatibles.")
        r = self.client.post("/api/logement", json={"code": "59232"})
        self.assertEqual(r.status_code, 502)
        self.assertIn("Millésimes", r.json["erreur"])
        self.assertNotIn("wikicode", r.json)
        self.producteur.side_effect = simulation
        self.assertEqual(self.client.post("/api/logement", json={"code": "59232"}).status_code, 200)

    def test_limite(self):
        service = Generateur(self.producteur, simultanees=0)
        client = create_app(service).test_client()
        r = client.post("/api/logement", json={"code": "59232"})
        self.assertEqual(r.status_code, 429)
        self.assertEqual(r.headers["Retry-After"], "15")
        self.producteur.assert_not_called()

    def test_limite_par_minute(self):
        client = create_app(Generateur(self.producteur, par_minute=1)).test_client()
        self.assertEqual(client.post("/api/logement", json={"code": "59232"}).status_code, 200)
        self.assertEqual(client.post("/api/logement", json={"code": "59232"}).status_code, 200)
        self.assertEqual(client.post("/api/logement", json={"code": "75056"}).status_code, 429)
        self.producteur.assert_called_once_with("59232")

    def test_saisie_volumineuse(self):
        self.assertEqual(self.client.post("/api/logement", json={"code": "x"*3000}).status_code, 413)
        self.producteur.assert_not_called()

    def test_echappement_html(self):
        self.producteur.side_effect = lambda _: ("</textarea><script>alert(1)</script>", SimpleNamespace(nom="<x>", annee=2023), SimpleNamespace(nom="D"), None)
        body = self.client.post("/", data={"code": "59232"}).get_data(as_text=True)
        self.assertNotIn("</textarea><script>alert(1)</script>", body)
        self.assertIn("&lt;/textarea&gt;&lt;script&gt;alert(1)&lt;/script&gt;", body)

    def test_pas_de_cookie_et_entetes(self):
        r = self.client.get("/")
        self.assertNotIn("Set-Cookie", r.headers)
        self.assertIn("frame-ancestors 'none'", r.headers["Content-Security-Policy"])
        self.assertEqual(r.headers["Cache-Control"], "no-store")


if __name__ == "__main__":
    unittest.main()
