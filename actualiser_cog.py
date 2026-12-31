"""Fabriquer le référentiel léger à partir d'un CSV officiel du COG Insee.

Exemple : python actualiser_cog.py v_commune_2026.csv --departements v_departement_2026.csv --millesime 2026
          --mise-a-jour 2026-02-24 --page https://www.insee.fr/fr/information/8740222
"""
from __future__ import annotations

import argparse
import csv
from datetime import date
import hashlib
import json
from pathlib import Path
import re

CHAMPS = ("COM", "DEP", "TNCC", "NCCENR", "LIBELLE")
ARTICLES = ("", "", "Le ", "La ", "Les ", "L'", "Aux ", "Las ", "Los ")
DOSSIER = Path(__file__).resolve().parent / "data"


def fabriquer(source: Path, source_dep: Path, millesime: int, mise_a_jour: str, page: str) -> int:
    date.fromisoformat(mise_a_jour)
    if not re.fullmatch(r"https://www\.insee\.fr/fr/information/\d+", page):
        raise ValueError("Indiquez la page de publication du COG sur www.insee.fr.")
    communes = {}
    with source.open(encoding="utf-8-sig", newline="") as f:
        lecteur = csv.DictReader(f)
        if not {"TYPECOM", *CHAMPS} <= set(lecteur.fieldnames or ()):
            raise ValueError("Colonnes du COG manquantes.")
        for row in lecteur:
            if row["TYPECOM"] != "COM":
                continue
            code, dep, tncc, nccenr, libelle = (row[k] for k in CHAMPS)
            if code in communes or not re.fullmatch(r"(?:[0-9]{5}|2[AB][0-9]{3})", code):
                raise ValueError(f"Code commune douteux ou dupliqué : {code!r}")
            if not dep or tncc not in tuple(str(i) for i in range(9)) or not nccenr or not libelle:
                raise ValueError(f"Données nominales manquantes : {code!r}")
            if ARTICLES[int(tncc)] + nccenr != libelle:
                raise ValueError(f"TNCC, NCCENR et LIBELLE incohérents pour {code}")
            communes[code] = (code, dep, tncc, nccenr, libelle)
    if len(communes) < 30000:
        raise ValueError("Le fichier ne semble pas couvrir toutes les communes de France.")
    dep_champs = ("DEP", "TNCC", "NCCENR", "LIBELLE")
    departements = {}
    with source_dep.open(encoding="utf-8-sig", newline="") as f:
        lecteur = csv.DictReader(f)
        if not set(dep_champs) <= set(lecteur.fieldnames or ()):
            raise ValueError("Colonnes des départements manquantes.")
        for row in lecteur:
            code, tncc, nccenr, libelle = (row[k] for k in dep_champs)
            if code in departements or not re.fullmatch(r"(?:[0-9]{2,3}|2[AB])", code):
                raise ValueError(f"Code département invalide ou dupliqué : {code!r}")
            if tncc not in tuple(str(i) for i in range(9)) or not libelle or not nccenr:
                raise ValueError(f"Nom de département invalide : {code}")
            departements[code] = (code, tncc, nccenr, libelle)
    if len(departements) < 90 or not {c[1] for c in communes.values()} <= set(departements):
        raise ValueError("Référentiel départemental incomplet pour ce COG.")
    DOSSIER.mkdir(exist_ok=True)
    dep_temp = DOSSIER / "cog_departements.csv.tmp"
    with dep_temp.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(dep_champs)
        w.writerows(departements[c] for c in sorted(departements))
    data = DOSSIER / "cog_communes.csv"
    # Écrire les fichiers dans le même dossier puis remplacer les versions précédentes.
    temp = DOSSIER / "cog_communes.csv.tmp"
    with temp.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(CHAMPS)
        w.writerows(communes[c] for c in sorted(communes))
    info = {
        "millesime": millesime,
        "mise_a_jour": mise_a_jour,
        "source": "Insee — Code officiel géographique",
        "page": page,
        "licence": "Licence Ouverte / Open Licence 2.0 (Etalab)",
        "nom_fichier_original": source.name,
        "sha256_original": hashlib.sha256(source.read_bytes()).hexdigest(),
        "sha256_table": hashlib.sha256(temp.read_bytes()).hexdigest(),
        "communes": len(communes),
        "departements": len(departements),
        "sha256_departements": hashlib.sha256(dep_temp.read_bytes()).hexdigest(),
        "nom_fichier_departements_original": source_dep.name,
        "sha256_departements_original": hashlib.sha256(source_dep.read_bytes()).hexdigest(),
        "filtre": "TYPECOM=COM",
        "champs": list(CHAMPS),
    }
    meta = DOSSIER / "cog_source.json"
    meta_tmp = DOSSIER / "cog_source.json.tmp"
    meta_tmp.write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temp.replace(data)
    dep_temp.replace(DOSSIER / "cog_departements.csv")
    meta_tmp.replace(meta)
    return len(communes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Fichier v_commune_YYYY.csv téléchargé sur l'Insee")
    parser.add_argument("--departements", type=Path, required=True, help="Fichier v_departement_YYYY.csv du même COG")
    parser.add_argument("--millesime", type=int, required=True)
    parser.add_argument("--mise-a-jour", required=True, help="Date indiquée sur la page Insee, YYYY-MM-DD")
    parser.add_argument("--page", required=True, help="URL de la page officielle du COG")
    args = parser.parse_args()
    print(f"{fabriquer(args.source, args.departements, args.millesime, args.mise_a_jour, args.page)} communes enregistrées.")
