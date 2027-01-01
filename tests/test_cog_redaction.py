"""COG, parsing Melodi et rédaction : tests reproductibles hors connexion."""
from datetime import date
from decimal import Decimal as D
from pathlib import Path
from unittest.mock import patch
from dataclasses import replace
import copy
import json
import unittest

from cog import communes_cog, departements_cog, infos_cog
from logement_wikipedia import (
    Anciennete, CodeCommuneInconnu, DonneesInseeError, Observations,
    a_commune, chercher_commune, format_nombre, generer_wikicode, recuperer,
    phrase_anciennete, phrase_comparaison, lire_anciennete, pourcentage, pourcentage_anciennete,
    produire, phrase_types, phrase_evolution, phrase_locataires, pourcentage_texte, valider_code,
)
GEOS=("COM-37042","DEP-37","FRANCE-F")
DATA=json.loads((Path(__file__).parent/"fixtures/melodi_candes.json").read_text(encoding="utf-8"),parse_float=D)


class TestCOG(unittest.TestCase):
    def test_table_complete(self):
        self.assertEqual(len(communes_cog()),infos_cog()["communes"])
        self.assertEqual(len(departements_cog()),infos_cog()["departements"])
    def test_charniere(self):
        for code,attendu in {"27016":"aux Andelys","76351":"au Havre","45234":"à Orléans","60703":"aux Marais","2A004":"à Ajaccio"}.items():
            self.assertEqual(a_commune(code),attendu)
        for code,attendu in {"43":"la Haute-Loire","45":"le Loiret","27":"l'Eure","37":"le département d'Indre-et-Loire","974":"la Réunion","75":"Paris"}.items():
            self.assertEqual(departements_cog()[code].avec_article,attendu)
    def test_corse_dom(self):
        self.assertEqual(chercher_commune("2A004").dep,"2A")
        self.assertEqual(chercher_commune("97411").dep,"974")
    def test_code_inconnu(self):
        with patch("logement_wikipedia.telecharger_melodi") as req:
            with self.assertRaises(CodeCommuneInconnu):recuperer("99999")
            req.assert_not_called()
    def test_formatnum(self):
        for v,s in [("0","0"),("1000","1000"),("1001","{{formatnum:1001}}"),("67875.4","{{formatnum:67875}}"),("67875.5","{{formatnum:67876}}")]:
            self.assertEqual(format_nombre(D(v)),s)


class TestMelodi(unittest.TestCase):
    def setUp(self):
        self.data=copy.deepcopy(DATA)
    def territories(self):
        with patch("logement_wikipedia.telecharger_melodi",return_value=self.data) as req:
            t=recuperer("37042")
            req.assert_called_once_with(GEOS)
            return t
    def test_candes_et_une_interrogation(self):
        com,dep,fr=self.territories()
        self.assertEqual((com.annee,com.geographie),(2023,2026))
        self.assertEqual([y for y,_ in com.historique],[2017,2012])
        self.assertEqual(com.anciennete.effectif,D("96.06742"))
        self.assertEqual(com.anciennete.profil,"A")
        self.assertEqual(pourcentage(com.anciennete.avant1946),"54,7")
        self.assertEqual(pourcentage(fr.proprietaires),"57,5")
        wiki=generer_wikicode(com,dep,fr,date(2026,12,28))
        self.assertIn("En 2023, la commune compte 196 logements, contre 190 en 2017 et 193 en 2012, soit une hausse de 1,7 % en onze ans.",wiki)
        self.assertIn("69,8 % des résidences principales sont occupées par leur propriétaire (68,7 % en 2017)",wiki)
        self.assertTrue(wiki.startswith("=== Logement ===\n"))
        for label in ("Résidences principales", "Résidences secondaires et logements occasionnels", "Logements vacants"):
            self.assertIn(f"| {label}\n",wiki)
        self.assertIn("| Part (en %)",wiki)
        self.assertNotIn("Part des ménages propriétaires",wiki)
        self.assertEqual(wiki.split("|}")[0].count('scope="row"'),3)
        self.assertIn("55 % ont été achevées avant 1946, 32 % entre 1946 et 1990 et 14 % entre 1991 et 2020",wiki.split("|}")[-1])
        self.assertEqual(wiki.count("<ref name=LOGT1 group=Insee>"),1)
        self.assertEqual(wiki.count("<ref name=LOGT1DEP group=Insee>"),1)
        self.assertEqual(wiki.count("<ref name=LOGT1FR group=Insee>"),1)
        self.assertIn("geo=FE-1#chiffre-cle-3",wiki)
        self.assertIn("le département d'Indre-et-Loire",wiki)
    def test_futurs_millesimes_sans_annee_figee(self):
        for o in self.data["observations"]:
            x=o["dimensions"]; x["GEO"]=x["GEO"].replace("2026-","2027-")
            x["TIME_PERIOD"]=str(int(x["TIME_PERIOD"])+1)
            if x["BUILD_END"]=="Y_LT2021":x["BUILD_END"]="Y_LT2022"
        with patch("logement_wikipedia.infos_cog",return_value={"millesime":2027}):
            com,dep,fr=self.territories()
        wiki=generer_wikicode(com,dep,fr)
        self.assertIn("En 2024",wiki)
        self.assertIn("construites avant 2022",wiki)
        self.assertNotIn("limites de 2027",wiki)
        self.assertIn("en onze ans",wiki)
        self.assertIn("en 2018",wiki)
    def test_identifiant_versionne(self):
        self.data["identifier"]="DS_RP_LOGEMENT_PRINC_2023"
        self.assertEqual(self.territories()[0].annee,2023)
        self.data["identifier"]="DS_RP_LOGEMENT_PRINC_2024"
        with self.assertRaises(DonneesInseeError):self.territories()
    def test_geographie_incompatible(self):
        with patch("logement_wikipedia.infos_cog",return_value={"millesime":2027}):
            with self.assertRaises(DonneesInseeError): self.territories()
    def test_millesime_territoire_incompatible(self):
        self.data["observations"]=[o for o in self.data["observations"] if not (o["dimensions"]["GEO"]=="2026-DEP-37" and o["dimensions"]["TIME_PERIOD"]=="2023")]
        with self.assertRaises(DonneesInseeError):self.territories()
    def test_donnees_duplications(self):
        self.data["observations"].append(self.data["observations"][0])
        with self.assertRaises(DonneesInseeError):self.territories()
    def test_donnees_page_suivante(self):
        self.data["paging"]["next"]="https://api.insee.fr/..."
        with self.assertRaises(DonneesInseeError):self.territories()
    def test_age_absent_ne_bloque_pas(self):
        self.data["observations"]=[o for o in self.data["observations"] if not (o["dimensions"]["GEO"]=="2026-COM-37042" and o["dimensions"]["BUILD_END"]=="Y_LT2021")]
        com,dep,fr=self.territories()
        self.assertIsNone(com.anciennete)
        self.assertNotIn("Le parc de résidences principales",generer_wikicode(com,dep,fr))
        self.assertIn("occupées par des locataires",generer_wikicode(com,dep,fr))
    def test_zero_effectif(self):
        for o in self.data["observations"]:
            x=o["dimensions"]
            if x["GEO"]=="2026-COM-37042" and x["BUILD_END"]=="Y_LT2021":o["measures"]["OBS_VALUE_NIVEAU"]["value"]=0
        self.assertIsNone(self.territories()[0].anciennete)
    def test_absence_proprietaire_ancien(self):
        for o in self.data["observations"]:
            x=o["dimensions"]
            if x["GEO"]=="2026-COM-37042" and x["TIME_PERIOD"]=="2017" and x["TSH"]=="100":o["attributes"]["OBS_STATUS"]="M"
        com,dep,fr=self.territories()
        self.assertIsNone(com.historique_proprietaires)
        self.assertNotIn("(68,7 % en 2017)",generer_wikicode(com,dep,fr))
    def test_source_age_sans_seuil(self):
        a,b,c=self.territories()
        for profil,p46,p71,p91,mot in [('A',50,60,70,'avant 1946'),('B',10,50,80,'avant 1971'),('C',10,20,50,'avant 1991'),('D',10,20,49,'entre 1991 et 2020')]:
            age=Anciennete(2021,D(1),D(p46),D(p71),D(p91))
            self.assertEqual(age.profil,profil)
            paragraphe=generer_wikicode(replace(a,anciennete=age),b,c).split("|}")[-1]
            self.assertIn(mot,paragraphe)
            qualifies = {"A":"relativement ancien", "B":"majoritairement antérieur à 1971", "C":"majoritairement antérieur à 1991", "D":"relativement récent"}
            self.assertIn(f"Le parc de résidences principales construites avant 2021 est {qualifies[profil]}. Parmi ces résidences, ",paragraphe)
            self.assertNotIn("en 2023",paragraphe.lower())
            self.assertIn("construites avant 2021",paragraphe)
    def test_precision_anciennete(self):
        for v,attendu in [("0","0,0"),("1.61","1,6"),("4.94","4,9"),("4.99","5,0"),("5","5"),("7.4","7"),("54.5","55"),("99.5","100")]:
            self.assertEqual(pourcentage_anciennete(D(v)),attendu)
        self.assertEqual(pourcentage(D("54.7")),"54,7")  # Aucun changement pour le tableau.
    def test_enrichissement_quatre_profils(self):
        for v,extraits in [
            (("54.73684","61.05263","86.31579"),["55 % ont été achevées avant 1946","32 % entre 1946 et 1990","14 % entre 1991 et 2020"]),
            (("48.779685","68.668041","89.403840"),["69 % ont été achevées avant 1971","49 % avant 1946","20 % entre 1946 et 1970","21 % entre 1971 et 1990","11 % entre 1991 et 2020"]),
            (("10.349044","35.308044","65.716030"),["66 % ont été achevées avant 1991","35 % avant 1971","30 % entre 1971 et 1990","34 % entre 1991 et 2020"]),
            (("1.613602","3.371457","9.032138"),["91 % ont été achevées entre 1991 et 2020","7 % entre 1946 et 1990","1,6 % avant 1946"]),
        ]:
            texte=phrase_anciennete(Anciennete(2021,D(1),*map(D,v)))
            for fragment in extraits:self.assertIn(fragment,texte)
    def test_evolution_historique(self):
        com,_,_=self.territories()
        for total,hist,attendu in [
            ("1083.32", ((2017,D(1070)),(2012,D(1060))), "soit une hausse de 2,2 % en onze ans"),
            ("978", ((2012,D(1000)),), "soit une baisse de 2,2 % en onze ans"),
            ("1000", ((2012,D(1000)),), "soit un nombre de logements stable en onze ans"),
            ("1000.1", ((2012,D(1000)),), "soit une quasi-stabilité en onze ans"),
            ("110", ((2017,D(100)),), "soit une hausse de 10 % en six ans"),
            ("110", ((2012,D(0)),), ""),
            ("110", (), ""),
        ]:
            with self.subTest(total=total,hist=hist):
                self.assertEqual(phrase_evolution(replace(com,total=D(total),historique=hist)),attendu)
    def test_present_et_paragraphe_unique(self):
        com,dep,fr=self.territories()
        com=replace(com,types=(D(90),D(9),D(1)),effectifs_types=(D(90),D(9),D(1)))
        wiki=generer_wikicode(com,dep,fr)
        intro=wiki.split("\n\n{|",1)[0].splitlines()
        self.assertEqual(len(intro),2)
        self.assertIn(" % sont des [[résidence principale|résidences principales]]",intro[1])
        self.assertIn(" % sont des maisons",intro[1])
        self.assertIn("d'autres types de logements. La part",intro[1])
        self.assertNotIn("</ref>. La part",intro[1])
        self.assertIn("pour la France entière<ref name=LOGT1 group=Insee>",intro[1])
        self.assertNotIn("dans ses limites",wiki)
        self.assertNotIn("étaient",wiki)
    def test_locataires_hlm(self):
        com,dep,fr=self.territories()
        self.assertEqual(pourcentage(com.locataires),"27,1")
        self.assertEqual(pourcentage(com.hlm),"14,6")
        self.assertEqual(pourcentage(dep.hlm),"16,3")
        self.assertEqual(pourcentage(fr.hlm),"14,6")
        wiki=generer_wikicode(com,dep,fr)
        self.assertIn("27,1 % des résidences principales sont occupées par des locataires et 14,6 % sont des logements [[Habitation à loyer modéré|HLM]] loués vides, contre 16,3 % pour le département d'Indre-et-Loire et 14,6 % pour la France entière",wiki)
        self.assertIn("\n\n27,1 %",wiki.split("|}")[-1])
        self.assertEqual(phrase_locataires(replace(com,locataires=None,hlm=None),dep,fr),"")
        self.assertTrue(phrase_locataires(replace(com,hlm=None),dep,fr).endswith("locataires."))
        self.assertNotIn("contre",phrase_locataires(com,replace(dep,hlm=None),replace(fr,hlm=None)))
        self.assertIn("0 % sont des logements",phrase_locataires(replace(com,hlm=D(0)),dep,fr))
    def test_separateurs_references(self):
        com,dep,fr=self.territories()
        wiki=generer_wikicode(com,dep,fr)
        self.assertEqual(wiki.count("{{,}}"),4)
        self.assertEqual(wiki.splitlines()[1].count("</ref>{{,}}<ref"),2)
        self.assertIn("<ref name=LOGT1 group=Insee/>{{,}}<ref name=LOGT1DEP group=Insee/>{{,}}<ref name=LOGT1FR group=Insee/>.",wiki)
        self.assertEqual(generer_wikicode(com,replace(dep,hlm=None),fr).count("{{,}}"),3)
        self.assertEqual(generer_wikicode(replace(com,hlm=None),dep,fr).count("{{,}}"),2)
        self.assertNotIn("{{,}}.",wiki)
    def test_statuts_absents(self):
        for o in self.data["observations"]:
            d=o["dimensions"]
            if d["GEO"]=="2026-COM-37042" and d["TIME_PERIOD"]=="2023" and d["TSH"] in ("200","221"):
                o["attributes"]["OBS_STATUS"]="M"
        com,dep,fr=self.territories()
        self.assertIsNone(com.locataires)
        self.assertIsNone(com.hlm)
        self.assertNotIn("occupées par des locataires",generer_wikicode(com,dep,fr))
    def test_format_texte_et_types_minoritaires(self):
        self.assertEqual(pourcentage_texte(D("58.0")),"58")
        self.assertEqual(pourcentage_texte(D("41.6")),"41,6")
        self.assertEqual(phrase_types((D("58"),D("41.6"),D("0.5")),(D(58),D(42),D(1))),"58 % sont des maisons et 41,6 % des appartements.")
    def test_comparaison_et_autres_logements(self):
        com,dep,fr=self.territories()
        def t(obj,x):return replace(obj,parts=tuple(D(v) for v in x))
        self.assertIn("plus élevée que dans le département et que dans la France entière",phrase_comparaison(com,dep,fr))
        c=t(com,["80","10","10"]); d=t(dep,["82","9","9"]); f=t(fr,["79","11","10"])
        self.assertIn("mais",phrase_comparaison(c,d,f))
        self.assertIn("identiques",phrase_comparaison(c,t(dep,c.parts),t(fr,c.parts)))
        self.assertIn("d'autres types de logements",phrase_types((D(90),D(9),D(1)),(D(90),D(9),D(1))))
    def test_flask_vrai_moteur_hors_ligne(self):
        from app import create_app
        with patch("logement_wikipedia.telecharger_melodi",return_value=self.data):
            r=create_app().test_client().post("/api/logement",json={"code":"37042"})
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json["commune"],"Candes-Saint-Martin")
        self.assertIn("55 % ont été achevées avant 1946",r.json["wikicode"])


if __name__=="__main__":unittest.main()
