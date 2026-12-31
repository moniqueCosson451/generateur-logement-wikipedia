# Référentiel des communes

Source : Insee, Code officiel géographique au 1er janvier 2026.
Dernière mise à jour de la diffusion : 24 février 2026.
- Publication : https://www.insee.fr/fr/information/8740222
- Fichier d'origine : https://www.insee.fr/fr/statistiques/fichier/8740222/v_commune_2026.csv
- Fichier des départements : https://www.insee.fr/fr/statistiques/fichier/8740222/v_departement_2026.csv
- Liste des modalités TNCC : https://www.insee.fr/fr/information/8740218

Licence Ouverte / Open Licence 2.0 (Etalab), selon les mentions légales et crédits
de l'Insee : https://www.insee.fr/fr/information/2008466

Le fichier cog_communes.csv est un extrait du fichier officiel, sans
modification des valeurs : lignes TYPECOM=COM uniquement et colonnes COM,
DEP, TNCC, NCCENR, LIBELLE. La version distribuée contient 34 875 communes.
Le fichier cog_departements.csv est un extrait du fichier officiel des 101 départements : DEP, TNCC, NCCENR, LIBELLE. Les métadonnées et empreintes de contrôle des deux fichiers sont dans cog_source.json.

En cas d'évolution annuelle du COG, utiliser actualiser_cog.py avec le nouveau
fichier et la nouvelle page de publication, puis vérifier les tests et
actualiser cette notice. Le COG est distinct du millésime du recensement :
le millésime des statistiques est détecté dans les observations de l'API Melodi. La géographie de l'édition doit correspondre au COG local.


## Données statistiques récupérées à la demande

API Melodi, jeu DS_RP_LOGEMENT_PRINC :
https://catalogue-donnees.insee.fr/fr/catalogue/recherche/DS_RP_LOGEMENT_PRINC

Tables du dossier complet : LOG T1, T2, T3, T7 et T8 :
https://www.insee.fr/fr/statistiques/2011101

Le fichier de test tests/fixtures/melodi_candes.json reproduit un extrait
de la réponse de l'API du 28 décembre 2026 pour Candes-Saint-Martin,
l'Indre-et-Loire et la France entière (géographie 2026, millésime 2023,
années de comparaison 2012 et 2017) ; les observations sont filtrées sur les
dimensions utiles. Il sert exclusivement aux tests hors ligne et ne constitue
pas une base utilisée par le générateur. Aucune valeur n'y est modifiée.
