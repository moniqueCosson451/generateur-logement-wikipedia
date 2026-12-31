"""Noms officiels des communes et charnières grammaticales issues du COG."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from types import MappingProxyType

DATA = Path(__file__).resolve().parent / "data"


class ErreurCOG(Exception):
    """Référentiel géographique indisponible ou incohérent."""


class CommuneAbsenteCOG(ErreurCOG):
    pass


@dataclass(frozen=True)
class CommuneCOG:
    code: str
    dep: str
    tncc: int
    nccenr: str
    libelle: str

    @property
    def avec_a(self) -> str:
        # Articles contractés : à + le = au ; à + les = aux.
        # TNCC 6 porte déjà l'article Aux, comme Aux Marais.
        if self.tncc == 2:
            return f"au {self.nccenr}"
        if self.tncc in (4, 6):
            return f"aux {self.nccenr}"
        return f"à {self.libelle}"

    @property
    def avec_de(self) -> str:
        prefixes = ("de ", "d'", "du ", "de la ", "des ", "de l'", "des ", "de Las ", "de Los ")
        return prefixes[self.tncc] + self.nccenr


@lru_cache(maxsize=1)
def infos_cog() -> dict:
    try:
        info = json.loads((DATA / "cog_source.json").read_text(encoding="utf-8"))
        if not isinstance(info["millesime"], int) or not isinstance(info["communes"], int):
            raise ValueError("Métadonnées COG invalides")
        return info
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ErreurCOG("Métadonnées du COG absentes ou invalides. Vérifiez le dossier data.") from exc


@lru_cache(maxsize=1)
def communes_cog():
    info = infos_cog()
    try:
        chemin = DATA / "cog_communes.csv"
        if hashlib.sha256(chemin.read_bytes()).hexdigest() != info["sha256_table"]:
            raise ValueError("La table ne correspond pas à ses métadonnées")
        table = {}
        with chemin.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                code = row["COM"]
                dep = row["DEP"]
                tncc = int(row["TNCC"])
                if code in table or not 0 <= tncc <= 8 or not dep or not row["NCCENR"] or not row["LIBELLE"]:
                    raise ValueError("Donnée COG incompatible")
                table[code] = CommuneCOG(code, dep, tncc, row["NCCENR"], row["LIBELLE"])
        if len(table) != info["communes"]:
            raise ValueError("Le référentiel des communes est incomplet")
        return MappingProxyType(table)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ErreurCOG("Table des communes du COG absente ou incohérente. Vérifiez le dossier data.") from exc


def commune_cog(code: str) -> CommuneCOG:
    code = code.strip().upper()
    try:
        return communes_cog()[code]
    except KeyError as exc:
        annee = infos_cog()["millesime"]
        raise CommuneAbsenteCOG(
            f"Le code {code} ne correspond pas à une commune actuelle du COG {annee}. "
            "Vérifiez le code Insee ou actualisez le référentiel si la commune est récente."
        ) from exc


@dataclass(frozen=True)
class DepartementCOG:
    code: str
    tncc: int
    libelle: str

    @property
    def avec_article(self) -> str:
        # Le LIBELLE des départements, contrairement aux communes,
        # ne comprend généralement pas l'article grammatical.
        if self.libelle == "La Réunion":
            return "la Réunion"
        if self.libelle in ("Paris", "Mayotte"):
            return self.libelle
        if self.tncc in (0, 1):
            # Pour les noms de département sans article COG, éviter une
            # construction incertaine : « pour le département d'Indre-et-Loire ».
            return ("le département de " if self.tncc == 0 else "le département d'") + self.libelle
        prefix = ("", "", "le ", "la ", "les ", "l'", "aux ", "Las ", "Los ")[self.tncc]
        return prefix + self.libelle


@lru_cache(maxsize=1)
def departements_cog():
    info = infos_cog()
    try:
        chemin = DATA / "cog_departements.csv"
        if hashlib.sha256(chemin.read_bytes()).hexdigest() != info["sha256_departements"]:
            raise ValueError("Empreinte des départements invalide")
        table = {}
        with chemin.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                code = row["DEP"]
                tncc = int(row["TNCC"])
                if code in table or not 0 <= tncc <= 8 or not row["LIBELLE"]:
                    raise ValueError("Département invalide")
                table[code] = DepartementCOG(code, tncc, row["LIBELLE"])
        if len(table) != info["departements"] or not {c.dep for c in communes_cog().values()} <= set(table):
            raise ValueError("Référentiel départemental incomplet")
        return MappingProxyType(table)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ErreurCOG("Table des départements absente ou incohérente. Vérifiez le dossier data.") from exc


def departement_cog(code: str) -> DepartementCOG:
    try:
        return departements_cog()[code]
    except KeyError as exc:
        raise ErreurCOG(f"Département {code} introuvable dans le COG.") from exc
