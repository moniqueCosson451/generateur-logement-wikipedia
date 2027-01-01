#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Générateur Logement, v3. Données Insee Melodi, COG local.
Sans argument : Tkinter. --code 59232 : sortie wikicode UTF-8.
L'application Flask importe produire(). Aucun accès en écriture à Wikipédia.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import gzip
import json
import queue
import re
import sys
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from cog import commune_cog, departement_cog, infos_cog, CommuneCOG, ErreurCOG, CommuneAbsenteCOG

D = Decimal
BASE = "https://www.insee.fr/fr/statistiques/2011101"
API = "https://api.insee.fr/melodi/data/DS_RP_LOGEMENT_PRINC"
DATASET = "DS_RP_LOGEMENT_PRINC"
CATEGORIES = ("Résidences principales", "Résidences secondaires et logements occasionnels", "Logements vacants")
CAT_CODES = ("DW_MAIN", "DW_SEC_DW_OCC", "DW_VAC")
TYPE_CODES = ("1", "2", "3T6")
MONTHS = ("", "janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
FIXES = dict(CARS="_T", NRG_SRC="_T", CARPARK="_T", NOR="_T", L_STAY="_T", RP_MEASURE="DWELLINGS", FREQ="A")
TOL = D("0.001")  # La source diffuse des effectifs pondérés à cinq décimales.


class DonneesInseeError(Exception):
    """Données indispensables absentes ou incohérentes : ne pas inventer."""


class CodeCommuneInconnu(DonneesInseeError):
    pass


def valider_code(s: str) -> str:
    code = s.strip().upper()
    if not re.fullmatch(r"(?:[0-9]{5}|2[AB][0-9]{3})", code):
        raise DonneesInseeError("Saisissez un code Insee de commune à cinq caractères (ex. 59232 ou 2A004), et non un code postal.")
    return code


def chercher_commune(code: str) -> CommuneCOG:
    try:
        return commune_cog(code)
    except CommuneAbsenteCOG as exc:
        raise CodeCommuneInconnu(str(exc)) from exc
    except ErreurCOG as exc:
        raise DonneesInseeError(str(exc)) from exc


def a_commune(code: str) -> str:
    return chercher_commune(code).avec_a


def url_territoire(geo: str) -> str:
    return BASE + "?geo=" + ("FE-1" if geo == "FRANCE-F" else geo) + "#chiffre-cle-3"


def telecharger_melodi(geos: tuple[str, ...]) -> dict:
    # Pas de TIME_PERIOD : la dernière édition et les années de comparaison
    # sont détectées à partir des observations. Aucune clé API nécessaire.
    params = {"GEO": list(geos), **FIXES, "maxResult": 20000}
    url = API + "?" + urlencode(params, doseq=True)
    for essai in range(2):
        try:
            req = Request(url, headers={"Accept": "application/json", "Accept-Encoding": "gzip",
                "User-Agent": "LogementWikipediaPrototype/3.0 (consultation manuelle des statistiques Insee)"})
            with urlopen(req, timeout=22) as resp:
                data = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    data = gzip.decompress(data)
                return json.loads(data, parse_float=Decimal)
        except HTTPError as exc:
            if exc.code == 429:
                raise DonneesInseeError("L'API Insee limite momentanément les consultations. Réessayez dans une minute.") from exc
            erreur = exc
            if exc.code not in (500, 502, 503, 504):
                break
        except (URLError, TimeoutError, OSError, ValueError) as exc:
            erreur = exc
        if essai == 0:
            time.sleep(1)
    raise DonneesInseeError(f"Impossible de consulter l'API Melodi : {erreur}. Réessayez ultérieurement.") from erreur


def valeur_decimale(o: dict) -> Decimal | None:
    if o.get("attributes", {}).get("OBS_STATUS") != "A":
        return None  # Les valeurs non définitives / indisponibles ne sont pas assimilées à zéro.
    raw = o.get("measures", {}).get("OBS_VALUE_NIVEAU", {}).get("value")
    if raw is None:
        return None
    try:
        n = D(str(raw))
        if not n.is_finite() or n < 0:
            raise ValueError
        return n
    except (ValueError, ArithmeticError) as exc:
        raise DonneesInseeError("Valeur Melodi non numérique ou négative.") from exc


class Observations:
    def __init__(self, data: dict, geos: tuple[str, ...]):
        if not isinstance(data, dict) or not re.fullmatch(r"DS_RP_LOGEMENT_PRINC(?:_\d{4})?", str(data.get("identifier", ""))) or not isinstance(data.get("observations"), list):
            raise DonneesInseeError("Réponse inattendue de l'API Melodi.")
        if data.get("paging", {}).get("next") or len(data["observations"]) >= 20000:
            raise DonneesInseeError("Réponse Melodi paginée : ne pas utiliser de données partielles.")
        self.index = {}
        editions = set()
        for o in data["observations"]:
            x = o.get("dimensions", {})
            if not all(x.get(k) == v for k,v in FIXES.items()):
                continue
            g = re.fullmatch(r"(\d{4})-(.+)", str(x.get("GEO", "")))
            if not g or g[2] not in geos:
                continue
            if not re.fullmatch(r"\d{4}", str(x.get("TIME_PERIOD", ""))):
                raise DonneesInseeError("Millésime Melodi non reconnu.")
            ed, geo, year = int(g[1]), g[2], int(x["TIME_PERIOD"])
            # Éviter de mélanger plusieurs géographies ou périodes.
            editions.add(ed)
            key = (ed, geo, year, x.get("OCS"), x.get("TDW"), x.get("TSH"), x.get("BUILD_END"))
            if key in self.index:
                raise DonneesInseeError(f"Observation Melodi dupliquée pour {geo}, {year}.")
            self.index[key] = valeur_decimale(o)
        if not editions:
            raise DonneesInseeError("Aucune donnée de logement disponible dans Melodi pour ces territoires.")
        self.geographie = max(editions)
        if self.geographie != infos_cog()["millesime"]:
            raise DonneesInseeError(f"Les données Insee utilisent la géographie {self.geographie}, mais le COG local est celui de {infos_cog()['millesime']}. Actualisez les deux fichiers COG.")
        # Dernier millésime réellement publié dans la réponse, non l'année du COG.
        self.annee = max(k[2] for k in self.index if k[0] == self.geographie)
        ident = data["identifier"]
        if ident != DATASET and int(ident[-4:]) != self.annee:
            raise DonneesInseeError("Millésime de l’identifiant Melodi différent des observations.")
        for geo in geos:
            if not any(k[:3] == (self.geographie, geo, self.annee) for k in self.index):
                raise DonneesInseeError(f"Données {self.annee} indisponibles pour {geo}. Aucun mélange de millésimes.")
    def get(self, geo, year, ocs="_T", tdw="_T", tsh="_T", build="_T", *, required=True):
        v = self.index.get((self.geographie, geo, year, ocs, tdw, tsh, build))
        if required and v is None:
            raise DonneesInseeError(f"Donnée Insee indispensable absente : {geo}, {year}, {ocs}/{tdw}/{tsh}/{build}.")
        return v
    def years(self, geo):
        return sorted({k[2] for k in self.index if k[:2] == (self.geographie, geo)}, reverse=True)


def part(n: Decimal, total: Decimal) -> Decimal:
    if total <= 0 or n < 0 or n > total + TOL:
        raise DonneesInseeError("Effectifs Insee incohérents pour un pourcentage.")
    return min(D(100), D(100) * n / total)


def verifier_somme(valeurs, total, contexte):
    if abs(sum(valeurs) - total) > TOL:
        raise DonneesInseeError(f"Effectifs Insee incohérents : {contexte}.")


@dataclass(frozen=True)
class Anciennete:
    limite: int
    effectif: Decimal
    avant1946: Decimal
    avant1971: Decimal
    avant1991: Decimal

    @property
    def profil(self):
        if self.avant1946 >= 50:
            return "A"
        if self.avant1971 >= 50:
            return "B"
        if self.avant1991 >= 50:
            return "C"
        return "D"


@dataclass(frozen=True)
class Territoire:
    geo: str
    nom: str
    article: str
    annee: int
    geographie: int
    parts: tuple[Decimal, Decimal, Decimal]
    total: Decimal
    historique: tuple[tuple[int, Decimal], ...] = ()
    types: tuple[Decimal, Decimal, Decimal] | None = None
    effectifs_types: tuple[Decimal, Decimal, Decimal] | None = None
    proprietaires: Decimal | None = None
    historique_proprietaires: tuple[int, Decimal] | None = None
    anciennete: Anciennete | None = None
    locataires: Decimal | None = None
    hlm: Decimal | None = None

    @property
    def url(self):
        return url_territoire(self.geo)


def statut_occupation(obs, geo, annee, total_rp, code, *, required=False):
    if total_rp is None or total_rp == 0:
        return None
    count = obs.get(geo, annee, ocs="DW_MAIN", tsh=code, required=required)
    return part(count, total_rp) if count is not None else None


def proprietaires(obs, geo, annee, total_rp, *, required):
    return statut_occupation(obs, geo, annee, total_rp, "100", required=required)


def lire_anciennete(obs, geo, annee, total_rp):
    # Champ LOG T8 : seuil N−2, à vérifier dans les codes diffusés.
    # Les quatre classes historiques sont bornées par 1945, 1970 et 1990 inclus.
    limite = annee - 2
    base = obs.get(geo, annee, ocs="DW_MAIN", build=f"Y_LT{limite}", required=False)
    if base is None or base == 0:
        return None
    if base > total_rp + TOL:
        raise DonneesInseeError("Le total LOG T8 dépasse le nombre de résidences principales.")
    codes = ("Y_LT1919", "Y1919T1945", "Y1946T1970", "Y1971T1990")
    effectifs = [obs.get(geo, annee, ocs="DW_MAIN", build=c, required=False) for c in codes]
    if any(v is None for v in effectifs):
        return None
    sums = [sum(effectifs[:n]) for n in (2,3,4)]
    if sums[-1] > base + TOL:
        raise DonneesInseeError("Effectifs LOG T8 incohérents.")
    # Contrôler aussi les deux périodes restantes lorsqu'elles sont publiées.
    tail = [obs.get(geo, annee, ocs="DW_MAIN", build=c, required=False) for c in ("Y1991T2005", "Y2006TAAAA")]
    if all(v is not None for v in tail):
        verifier_somme([*effectifs,*tail], base, "LOG T8")
    return Anciennete(limite, base, *(part(n, base) for n in sums))


def lire_territoire(obs, geo, nom, article, *, commune=False):
    year = obs.annee
    total = obs.get(geo, year)
    if total == 0:
        # Une typologie en pourcentages n'est pas définie si aucun logement.
        # Le cas est explicite plutôt que de présenter des 0 % erronés.
        raise DonneesInseeError(f"Aucun logement recensé pour {nom} en {year} : pourcentages non calculables.")
    cat = tuple(obs.get(geo, year, ocs=c) for c in CAT_CODES)
    verifier_somme(cat, total, f"LOG T1 - {nom}")
    parts = tuple(part(n, total) for n in cat)
    prop = proprietaires(obs, geo, year, cat[0], required=True)
    # LOG T10 : 200 = locataires (y compris sous-locataires),
    # 221 = locataires de logements HLM loués vides.
    loc = statut_occupation(obs, geo, year, cat[0], "200")
    hlm = statut_occupation(obs, geo, year, cat[0], "221")
    if loc is not None and hlm is not None and hlm > loc + TOL:
        raise DonneesInseeError("La part des HLM loués vides dépasse celle des locataires.")
    if not commune:
        return Territoire(geo, nom, article, year, obs.geographie, parts, total, proprietaires=prop, locataires=loc, hlm=hlm)
    hist = []
    for y in obs.years(geo):
        if y >= year:
            continue
        v = obs.get(geo, y, required=False)
        if v is not None:
            hist.append((y, v))
        if len(hist) == 2:
            break
    old = None
    if hist:
        y = hist[0][0]
        p = proprietaires(obs, geo, y, obs.get(geo, y, ocs="DW_MAIN", required=False), required=False)
        if p is not None:
            old = (y, p)
    types = tuple(obs.get(geo, year, tdw=c) for c in TYPE_CODES)
    verifier_somme(types, total, f"LOG T3 - {nom}")
    return Territoire(geo, nom, article, year, obs.geographie, parts, total,
        tuple(hist), tuple(part(n,total) for n in types), types, prop, old,
        lire_anciennete(obs,geo,year,cat[0]), locataires=loc, hlm=hlm)


def recuperer(code: str) -> tuple[Territoire, Territoire, Territoire]:
    code = valider_code(code)
    c = chercher_commune(code)
    try:
        d = departement_cog(c.dep)
    except ErreurCOG as exc:
        raise DonneesInseeError(str(exc)) from exc
    geos = (f"COM-{code}", f"DEP-{c.dep}", "FRANCE-F")
    obs = Observations(telecharger_melodi(geos), geos)
    return (lire_territoire(obs, geos[0], c.libelle, c.libelle, commune=True),
            lire_territoire(obs, geos[1], d.libelle, d.avec_article),
            lire_territoire(obs, geos[2], "France entière", "la France entière"))


def format_nombre(n: Decimal) -> str:
    # Les effectifs résultent de pondérations : comme le Dossier complet,
    # arrondir à l'entier pour le texte, mais jamais avant les calculs.
    brut = str(int(n.quantize(D("1"), rounding=ROUND_HALF_UP)))
    return "{{formatnum:" + brut + "}}" if int(brut) > 1000 else brut


def arrondi_pct(n):
    return n.quantize(D("0.1"), rounding=ROUND_HALF_UP)


def pourcentage(n):
    return f"{arrondi_pct(n):.1f}".replace(".", ",")


def pourcentage_texte(n):
    """Une décimale, sans zéro décimal final dans le texte courant."""
    valeur = pourcentage(n)
    return valeur[:-2] if valeur.endswith(",0") else valeur


def date_fr(jour):
    first = "{{1er}}" if jour.day == 1 else str(jour.day)
    return f"{first} {MONTHS[jour.month]} {jour.year}"


def reference(t, lieu, jour, nom):
    return f"<ref name={nom} group=Insee>" + "{{lien web|titre=Chiffres-clés - Logement en " + str(t.annee) + f" {lieu}|url={t.url}|consulté le={date_fr(jour)}" + "}}.</ref>"


def reprendre(nom):
    return f"<ref name={nom} group=Insee/>"


REF_COMMUNE = reprendre("LOGT1")


def phrase_comparaison(com, dep, france):
    # Comparer les chiffres affichés à une décimale, pour ne jamais annoncer
    # une supériorité invisible dans le tableau. Retenir un seul indicateur,
    # celui dont l'écart relatif à la France est le plus marqué.
    labels = ("des résidences principales", "des résidences secondaires", "des logements vacants")
    cp, dp, fp = (tuple(arrondi_pct(v) for v in t.parts) for t in (com, dep, france))
    same = [i for i in range(3) if (cp[i]-dp[i])*(cp[i]-fp[i])>0]
    i = max(same or range(3), key=lambda k: abs(cp[k]-fp[k])/max(fp[k], D(1)))
    def sens(a,b): return "plus élevée" if a>b else "moins élevée" if a<b else "identique à celle"
    # La nouvelle rédaction ne répète pas les valeurs déjà dans le tableau.
    a,b = cp[i]-dp[i], cp[i]-fp[i]
    if a*b>0:
        return f"La part {labels[i]} est {sens(cp[i],dp[i])} que dans le département et que dans la France entière."
    if a==0 and b==0:
        # Lorsque les trois distributions affichées sont les mêmes, aucun
        # qualificatif de supériorité artificiel.
        if cp==dp==fp:
            return "Les parts des différentes catégories de logements sont identiques à celles du département et de la France entière, à la précision affichée."
    def expression(a, lieu, complement):
        return ("identique à celle " + complement) if a==0 else (("plus élevée" if a>0 else "moins élevée") + " que " + lieu)
    return f"La part {labels[i]} est {expression(a,'dans le département','du département')}, mais {expression(b,'dans la France entière','de la France entière')}."


def pourcentage_anciennete(n: Decimal) -> str:
    """LOG T8 dans le texte seulement : 1 décimale si < 5 %, entier sinon.
    Le seuil est appliqué à la valeur non arrondie.
    """
    precision = D("0.1") if n < 5 else D("1")
    return format(n.quantize(precision, rounding=ROUND_HALF_UP), "f").replace(".", ",")


def phrase_anciennete(a):
    # Toutes les parts sont calculées sur les effectifs non arrondis, pas
    # à partir des parts déjà affichées. Le total peut donc différer de 100 %.
    p = pourcentage_anciennete
    p46,p71,p91 = map(p,(a.avant1946,a.avant1971,a.avant1991))
    apres = p(100-a.avant1991)
    de46a70 = p(a.avant1971-a.avant1946)
    de71a90 = p(a.avant1991-a.avant1971)
    de46a90 = p(a.avant1991-a.avant1946)
    fin = a.limite-1
    lead = f"Le parc de résidences principales construites avant {a.limite} est "
    suite = "Parmi ces résidences, "
    if a.profil == "A":
        return lead + "relativement ancien. " + suite + f"{p46} % ont été achevées avant 1946, {de46a90} % entre 1946 et 1990 et {apres} % entre 1991 et {fin}."
    if a.profil == "B":
        return (lead + "majoritairement antérieur à 1971. " + suite + f"{p71} % ont été achevées avant 1971 ({p46} % avant 1946 et {de46a70} % entre 1946 et 1970), "
                f"{de71a90} % entre 1971 et 1990 et {apres} % entre 1991 et {fin}.")
    if a.profil == "C":
        return (lead + "majoritairement antérieur à 1991. " + suite + f"{p91} % ont été achevées avant 1991 ({p71} % avant 1971 et {de71a90} % entre 1971 et 1990) "
                f"et {apres} % entre 1991 et {fin}.")
    return (lead + "relativement récent. " + suite +
            f"{apres} % ont été achevées entre 1991 et {fin}, "
            f"contre {de46a90} % entre 1946 et 1990 et {p46} % avant 1946.")


def phrase_types(types, effectifs):
    text = f"{pourcentage_texte(types[0])} % sont des maisons"
    # Les autres types sont mentionnés s'ils représentent au moins 1 %.
    if effectifs[2] > 0 and types[2] >= 1:
        return text + f", {pourcentage_texte(types[1])} % des appartements et {pourcentage_texte(types[2])} % d'autres types de logements."
    return text + f" et {pourcentage_texte(types[1])} % des appartements."


def phrase_proprietaires(com, dep, france):
    if com.proprietaires is None:
        return ""
    text = f"{pourcentage_texte(com.proprietaires)} % des résidences principales sont occupées par leur propriétaire"
    if com.historique_proprietaires:
        year, value = com.historique_proprietaires
        text += f" ({pourcentage_texte(value)} % en {year})"
    comparaisons = [f"{pourcentage_texte(t.proprietaires)} % pour {t.article}" for t in (dep, france) if t.proprietaires is not None]
    if comparaisons:
        text += ", contre " + " et ".join(comparaisons)
    return text + "."


def phrase_locataires(com, dep, france):
    text = ""
    if com.locataires is not None:
        text = f"{pourcentage_texte(com.locataires)} % des résidences principales sont occupées par des locataires"
    if com.hlm is not None:
        hlm = f"{pourcentage_texte(com.hlm)} % sont des logements [[Habitation à loyer modéré|HLM]] loués vides"
        text += " et " + hlm if text else f"{pourcentage_texte(com.hlm)} % des résidences principales sont des logements [[Habitation à loyer modéré|HLM]] loués vides"
        comparaisons = [f"{pourcentage_texte(t.hlm)} % pour {t.article}" for t in (dep, france) if t.hlm is not None]
        if comparaisons:
            text += ", contre " + " et ".join(comparaisons)
    return text + "." if text else ""


def phrase_evolution(com):
    """Variation depuis le plus ancien millésime disponible, hors arrondi."""
    if not com.historique:
        return ""
    ancien, base = min(com.historique, key=lambda x: x[0])
    duree = com.annee - ancien
    if base <= 0 or duree <= 0:
        return ""
    mots = ("", "un", "deux", "trois", "quatre", "cinq", "six", "sept", "huit", "neuf", "dix", "onze", "douze", "treize", "quatorze", "quinze", "seize")
    nombre = mots[duree] if duree < len(mots) else str(duree)
    periode = f"en {nombre} {'an' if duree == 1 else 'ans'}"
    variation = 100 * (com.total - base) / base
    if variation == 0:
        return f"soit un nombre de logements stable {periode}"
    if arrondi_pct(variation) == 0:
        return f"soit une quasi-stabilité {periode}"
    sens = "hausse" if variation > 0 else "baisse"
    return f"soit une {sens} de {pourcentage_texte(abs(variation))} % {periode}"


def generer_wikicode(com, dep, france, jour=None):
    if len({(t.annee,t.geographie) for t in (com,dep,france)}) != 1:
        raise DonneesInseeError("Millésimes ou géographies incompatibles.")
    if com.types is None or com.effectifs_types is None:
        raise DonneesInseeError("Typologie de la commune indisponible.")
    jour = jour or date.today()
    year = com.annee
    lieu = a_commune(com.geo.split("-",1)[1])
    rcom = reference(com,lieu,jour,"LOGT1")
    rdep = reference(dep,"pour "+dep.article,jour,"LOGT1DEP")
    rfr = reference(france,"pour la France entière",jour,"LOGT1FR")
    p1 = f"En {year}, la commune compte {format_nombre(com.total)} logements"
    if com.historique:
        p1 += ", contre " + " et ".join(f"{format_nombre(v)} en {y}" for y,v in com.historique)
        evolution = phrase_evolution(com)
        if evolution:
            p1 += ", " + evolution
    p1 += (f". {pourcentage_texte(com.parts[0])} % sont des [[résidence principale|résidences principales]], "
           f"{pourcentage_texte(com.parts[1])} % des [[résidence secondaire|résidences secondaires]] "
           f"et {pourcentage_texte(com.parts[2])} % des logements vacants. " + phrase_types(com.types,com.effectifs_types))
    p2 = phrase_comparaison(com,dep,france)
    owner = phrase_proprietaires(com,dep,france)
    if owner:
        p2 += " " + owner
    p2 = p2.rstrip(".") + "{{,}}".join((rcom, rdep, rfr)) + "."
    green = "background: #DDFFDD; color:#000000;"
    lines = ["=== Logement ===",p1+" "+p2,"",
        '{| class="wikitable centre" style="text-align:center;font-size:90%;"',
        f"|+ Le logement {lieu} en {year}.","|-",
        f'! scope="col" style="{green}" | Part (en %)',
        f'! scope="col" style="{green}" | {com.nom}{REF_COMMUNE}',
        f'! scope="col" style="{green}" | {dep.nom}{reprendre("LOGT1DEP")}',
        f'! scope="col" style="{green}" | France entière{reprendre("LOGT1FR")}']
    for i,label in enumerate(CATEGORIES):
        lines.extend(("|-",f'! scope="row" style="{green} text-align:left;" | {label}',
            *(f'| {pourcentage(t.parts[i])}' for t in (com,dep,france))))
    lines.extend(("|}",""))
    if com.anciennete is not None:
        lines.extend((phrase_anciennete(com.anciennete).rstrip(".")+REF_COMMUNE+".",""))
    locataires = phrase_locataires(com,dep,france)
    if locataires:
        refs = [REF_COMMUNE]
        if com.hlm is not None:
            if dep.hlm is not None:
                refs.append(reprendre("LOGT1DEP"))
            if france.hlm is not None:
                refs.append(reprendre("LOGT1FR"))
        lines.extend((locataires.rstrip(".")+"{{,}}".join(refs)+".",""))
    return "\n".join(lines)


def produire(code: str):
    com,dep,fr=recuperer(code)
    return generer_wikicode(com,dep,fr),com,dep,fr


def interface() -> None:
    """Fenêtre simple : le seul champ à renseigner est le code Insee."""
    import tkinter as tk
    from tkinter import ttk, messagebox

    root = tk.Tk()
    root.title("Wikipédia — Logement")
    root.resizable(False, False)
    panel = ttk.Frame(root, padding=18)
    panel.grid(sticky="nsew")
    ttk.Label(panel, text="Code Insee de la commune :").grid(row=0, column=0, sticky="w")
    code_var = tk.StringVar()
    entry = ttk.Entry(panel, textvariable=code_var, width=15)
    entry.grid(row=1, column=0, sticky="w", pady=(5, 12))
    resultats = queue.Queue()
    wikicode = ""
    status = tk.StringVar(value="Saisissez le code Insee de la commune.")
    busy = False

    def copier(texte):
        root.clipboard_clear()
        root.clipboard_append(texte)
        root.update_idletasks()

    def apercu():
        if not wikicode:
            return
        texte_apercu = wikicode
        window = tk.Toplevel(root)
        window.title("Wikicode généré")
        window.geometry("760x480")
        frame = ttk.Frame(window, padding=10)
        frame.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(frame)
        scroll.pack(side="right", fill="y")
        view = tk.Text(frame, wrap="word", yscrollcommand=scroll.set)
        view.pack(fill="both", expand=True)
        scroll.config(command=view.yview)
        view.insert("1.0", texte_apercu)
        view.config(state="disabled")
        ttk.Button(window, text="Copier à nouveau", command=lambda: copier(texte_apercu)).pack(pady=(0, 10))

    def worker(code):
        try:
            resultats.put(("ok", produire(code)))
        except Exception as exc:
            resultats.put(("error", str(exc)))

    def surveiller():
        nonlocal busy, wikicode
        try:
            kind, data = resultats.get_nowait()
        except queue.Empty:
            root.after(100, surveiller)
            return
        busy = False
        entry.config(state="normal")
        bouton.config(state="normal")
        if kind == "error":
            status.set("Échec : le presse-papiers n'a pas été modifié.")
            messagebox.showerror("Génération impossible", data, parent=root)
            return
        wikicode, com, dep, fr = data
        try:
            copier(wikicode)
        except tk.TclError as exc:
            status.set("Wikicode généré, mais copie impossible. Consultez l'aperçu.")
            messagebox.showerror("Presse-papiers", str(exc), parent=root)
        else:
            status.set(f"{com.nom} — {dep.nom}\nDonnées {com.annee} : wikicode copié.\nCollez-le dans Wikipédia (Ctrl+V ou Cmd+V).")
        voir.config(state="normal")

    def lancer(event=None):
        nonlocal busy, wikicode
        if busy:
            return
        try:
            code = valider_code(code_var.get())
        except DonneesInseeError as exc:
            messagebox.showerror("Code Insee", str(exc), parent=root)
            return
        code_var.set(code)
        busy = True
        wikicode = ""
        voir.config(state="disabled")
        entry.config(state="disabled")
        bouton.config(state="disabled")
        status.set("Consultation de l’API Melodi…")
        threading.Thread(target=worker, args=(code,), daemon=True).start()
        root.after(100, surveiller)

    bouton = ttk.Button(panel, text="Générer et copier le wikicode", command=lancer)
    bouton.grid(row=2, column=0, sticky="ew")
    ttk.Label(panel, textvariable=status, wraplength=365, justify="left").grid(
        row=3, column=0, sticky="w", pady=(12, 8)
    )
    voir = ttk.Button(panel, text="Afficher le wikicode", command=apercu, state="disabled")
    voir.grid(row=4, column=0, sticky="ew")
    root.bind("<Return>", lancer)
    entry.focus_set()
    root.mainloop()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--code", help="Mode texte : code Insee de la commune.")
    args = parser.parse_args()
    if args.code is not None:
        try:
            wiki, *_ = produire(args.code)
        except Exception as exc:
            print(f"Erreur : {exc}", file=sys.stderr)
            return 1
        # Préserver les accents, y compris si la sortie est redirigée vers un fichier.
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(wiki, end="")
        return 0
    try:
        interface()
    except ImportError:
        print("Tkinter est indisponible. Installez Tkinter ou utilisez --code.", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Impossible d'ouvrir la fenêtre : {exc}. Le mode --code reste disponible.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
