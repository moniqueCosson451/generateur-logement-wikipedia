# Générateur Logement — version web 3.5.1

Prototype pour les contributeurs du Projet:Communes de France. La version 3
adopte le nouveau modèle de rédaction et récupère les chiffres directement
dans l'API Melodi de l'Insee, plutôt que d'analyser les pages HTML du dossier
complet. Le moteur, l'interface Flask et les référentiels sont inclus.

L'application ne modifie aucun article de Wikipédia.

## 1. Tester sur un ordinateur Windows

1. Décompresser l'archive dans un dossier de votre choix.
2. Double-cliquer sur `lancer_test_windows.bat`.
3. Lors du premier lancement, le fichier crée un environnement Python local et
   installe Flask (connexion Internet requise).
4. Une page s'ouvre dans le navigateur à l'adresse **http://127.0.0.1:8765/**.
   Si elle ne s'ouvre pas, saisir cette adresse manuellement.
5. Pour arrêter le serveur, fermer la fenêtre de commande ou faire Ctrl+C.

Python 3.10 ou plus récent est nécessaire uniquement sur l'ordinateur qui fait
le test ou qui héberge le serveur. Lors du futur déploiement, les contributeurs
n'auront aucun logiciel à installer.

### Lancement manuel

Depuis le dossier décompressé, sous Windows :

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py --ouvrir
```

Sous macOS/Linux :

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py --ouvrir
```

Le serveur de développement écoute uniquement sur 127.0.0.1. Ce n'est pas le
serveur à exposer publiquement.

## 2. Utilisation

- Saisir le code Insee de la commune (ex. 59232, 01001 ou 2A004).
- Cliquer sur **Générer le wikicode**. Aucun millésime à renseigner : le moteur
  détecte le dernier millésime dans les observations de Melodi.
- Vérifier le nom de la commune, le département, le millésime et le résultat.
- Cliquer sur **Copier le wikicode** puis coller dans le code source de l'article.
- En cas de refus d'accès au presse-papiers, le texte est sélectionné : Ctrl+C
  (ou Cmd+C) permet de le copier manuellement.

La copie volontaire après obtention du texte est plus fiable dans les
navigateurs que la copie automatique consécutive à une requête réseau.
Pour une URL future de la forme `/?code=59232`, le code est prérempli, sans
déclencher la récupération avant le clic.

Le nouveau wikicode contient :

1. Le nombre de logements, les deux derniers millésimes antérieurs disponibles
   (en 2023 : 2017 et 2012), la variation depuis le plus ancien millésime disponible
   (en hausse, en baisse ou stable), les catégories de logements et les types
   (maisons, appartements, autres si au moins 1 %). La rédaction est au présent ;
   le contrôle de géographie commune demeure, sans mention dans le texte.
2. Une comparaison territoriale succincte portant sur une catégorie (choix
   automatique, à la précision affichée), la part de résidences principales occupées par leur propriétaire
   et son évolution depuis le précédent recensement disponible, dans le même paragraphe.
3. Le tableau comparatif vert (commune, département, France entière), avec les
   trois catégories de logements uniquement.
4. Le paragraphe d'ancienneté des résidences principales, après le tableau,
   sur le champ LOG T8, précédé d’une phrase qualifiant l’ancienneté selon le profil A, B, C ou D. Ce paragraphe ne répète pas le millésime déjà indiqué dans le texte et le tableau. La version 3.2 détaille davantage les périodes et arrondit les parts à l’entier à partir de 5 %, à une décimale en dessous de 5 %. Les parts et sous-totaux sont arrondis indépendamment et peuvent donc ne pas totaliser exactement 100 %.

5. Un dernier paragraphe sur les locataires et les HLM loués vides (LOG T10),
   si disponibles, avec comparaisons HLM département/France. Le dénominateur est
   le nombre de résidences principales, non le nombre de locataires.

Les références successives sont séparées par le modèle Wikipédia `{{,}}` (virgule en exposant).

### Données et règles de la version 3

- API publique : https://api.insee.fr/melodi/data/DS_RP_LOGEMENT_PRINC
  (LOG T1, T2, T3, T8 et T10). Une interrogation groupée par génération, sans
  préciser l'année ; la France entière correspond à FRANCE-F dans Melodi et
  FE-1 dans le lien du dossier complet. La page du dossier complet reste la
  référence consultable sur Wikipédia.
- Les effectifs pondérés sont utilisés sans arrondi pour les calculs des parts ;
  les effectifs rédigés sont arrondis à l'entier comme sur le dossier complet.
  Tout effectif rédigé strictement supérieur à 1 000 utilise
  `{{formatnum:67875}}`. Les pourcentages ont une décimale (zéro final supprimé dans le texte), sauf dans le paragraphe LOG T8 (règle ci-dessus). La catégorie Insee « résidences secondaires et logements occasionnels » est abrégée dans le texte, mais conservée intégralement dans le tableau.
- Les quatre profils d'ancienneté portent sur les résidences principales
  construites avant N-2 (2021 pour le recensement 2023). A : au moins 50 %
  construites avant 1946 ; B : seuil atteint avant 1971 ; C : avant 1991 ;
  D : strictement plus de la moitié achevée de 1991 à la fin de la période couverte. La classification précède l'arrondi.
- Aucun seuil de 200 logements, ni autre seuil d'effectif, ne supprime le
  paragraphe LOG T8. Il est omis uniquement si ces données sont indisponibles
  ou si le dénominateur est nul. Si aucun logement n'est recensé, les
  pourcentages de la section ne sont pas calculables et l'outil signale ce cas.
  L'Insee invite à la prudence pour les petits effectifs, même si le texte
  généré reste simple ; relire avant publication.
- Le référentiel COG 2026 contient les 34 875 communes et les 101 départements.
  Le TNCC et les noms officiels permettent les contractions « aux Andelys »,
  « au Havre », « pour la Haute-Loire ». Les fichiers sont chargés en mémoire.
  Le nom des communes et départements provient du COG ; si sa géographie
  ne correspond pas à celle de Melodi, l'outil demande son actualisation
  pour éviter de mélanger les périmètres et les noms.
- Contrôles : millésime identique pour les territoires, statut définitif (A),
  absence de doublons et de données essentielles manquantes, cohérence des
  totaux. Pas de remplacement d'une donnée absente par un zéro inventé.
  Les données historiques et d'ancienneté manquantes ne sont pas inventées.
  En l’absence de résidences principales, les proportions d’occupation ne sont pas calculées. Mayotte n'est pas couverte par ces données
  2023 ; l'outil signale explicitement l'indisponibilité.
- Un seul nouvel essai sur erreur transitoire de réseau/serveur ; sur réponse
  429 l'utilisateur est invité à attendre. La limite publique annoncée par
  l'Insee est de 30 interrogations par minute :
  https://www.insee.fr/fr/information/1302169?question=comment-utiliser-l-api-melodi

Remplacer l'ancienne section, vérifier les références de groupe Insee, la
pertinence des données aux faibles effectifs et prévisualiser avant publication.
Les références nommées LOGT1, LOGT1DEP et LOGT1FR sont définies une seule fois
dans le texte et réutilisées dans le tableau et le dernier paragraphe.

### Précautions

Pas de compte, de cookie applicatif ou de base de données. Le cache en mémoire
conserve uniquement des résultats de données publiques pendant dix minutes,
avec une capacité maximale de 256 communes. Pour limiter les accès à l'Insee,
une seule instance du serveur de production autorise au plus deux générations
simultanées et dix nouvelles générations par minute. Les résultats déjà
générés peuvent être réutilisés ; la date de consultation est celle conservée
dans le résultat. Les erreurs ne sont pas mises en cache. Les éventuels
journaux d'accès relèvent de l'hébergeur.

Les limites et le cache sont propres à chaque processus. Avant une diffusion
plus large, vérifier la charge, les conditions d'accès de l'Insee, le
fonctionnement depuis le réseau Toolforge et, si nécessaire, la politique
de mise en cache.

## 3. Organisation technique

- `app.py` : application Flask ; page web, API et garde-fous.
- `logement_wikipedia.py` : moteur de génération mis à jour ; aucune
  dépendance à Tkinter pour l’application web.
- `cog.py` : chargement du référentiel, règles grammaticales TNCC.
- `data/cog_communes.csv`, `data/cog_departements.csv`, `data/cog_source.json`, `data/SOURCES.md` : référentiel,
  métadonnées et provenance.
- `actualiser_cog.py` : régénération du référentiel à chaque nouveau COG.
- `templates/index.html` : formulaire et résultat.
- `static/style.css`, `static/app.js` : présentation, génération et copie.
- `requirements.txt` : Flask et Gunicorn (ce dernier sur Linux/macOS).
- `Procfile` : commande WSGI prévue pour le buildpack Toolforge.
- `tests/test_app.py`, `tests/test_cog_redaction.py` : tests unitaires hors connexion.
- `tests/test_frontend.cjs` : tests de logique JavaScript sans navigateur réel.
- `lancer_test_windows.bat` : lancement simplifié du test local.

Les caractères accentués, les virgules décimales, les liens et les balises
MediaWiki restent du texte brut, sans interprétation en HTML.

### Exécuter les tests

Avec les dépendances installées, à la racine du dossier :

```sh
python -m unittest discover -s tests -v
```

Facultatif, si Node.js est installé : `node tests/test_frontend.cjs`.
Ce test simule la copie ; il ne valide pas les permissions d’un navigateur réel.

### Actualiser les noms des communes

Le COG est diffusé annuellement. Télécharger les deux nouveaux fichiers
`v_commune_YYYY.csv` et `v_departement_YYYY.csv` sur la page de publication de l'Insee puis exécuter :

```sh
python actualiser_cog.py v_commune_YYYY.csv --departements v_departement_YYYY.csv --millesime YYYY --mise-a-jour YYYY-MM-DD --page URL_PAGE_COG
```

Remplacer les paramètres indicatifs par les valeurs du millésime officiel.
Les deux CSV et le JSON du dossier data sont régénérés ensemble. Mettre aussi
à jour la notice data/SOURCES.md et relancer tous les tests. Redémarrer
l'application pour charger la nouvelle table. La détection du millésime des
statistiques est, elle, déjà automatique.

## 4. Déploiement futur sur Wikimedia Toolforge

Cette archive est un prototype local **non déployé**. Elle ne contient pas
encore de licence choisie ni d'identifiants d'hébergement. La diffusion
publique sur Toolforge demande un compte développeur Wikimedia et une
adhésion à Toolforge. Les sources doivent être publiées sous une licence
libre agréée par l'Open Source Initiative ; choisir la licence et ajouter
un fichier LICENSE avant de publier le dépôt.

Documentation :
- https://wikitech.wikimedia.org/wiki/Help:Toolforge/Quickstart
- https://wikitech.wikimedia.org/wiki/Help:Toolforge/Build_Service/My_first_Buildpack_Python_tool
- https://wikitech.wikimedia.org/wiki/Help:Toolforge/Rules

Étapes envisagées :

1. Créer le compte développeur et demander l'accès à Toolforge.
2. Créer un compte d'outil (nom à choisir et disponibilité à vérifier).
3. Choisir la licence libre et publier les sources dans un dépôt Git public.
4. Depuis la session SSH Toolforge, devenir l'utilisateur de l'outil.
5. Construire l'image avec la commande documentée :
   `toolforge build start URL_DU_DEPOT_PUBLIC`
   Vérifier son état : `toolforge build show`.
6. Une fois la construction réussie, lancer le service web :
   `toolforge webservice buildservice start --mount=none`.
7. Tester l'URL HTTPS attribuée par Toolforge, notamment la consultation
   réelle de l'Insee, la génération, les limites de charge et la copie.
8. Une fois le test validé, proposer un lien dans la page Outils du projet.

La forme de l'adresse finale sera `https://NOM-OUTIL.toolforge.org/`.
Il s'agit seulement d'un format indicatif ; aucune URL publique n'est
encore créée. Exemple de lien Wikipédia après déploiement, en remplaçant
le nom par celui réellement attribué :

```wikitext
* [https://NOM-OUTIL.toolforge.org/ Générateur de la section Logement] — Wikicode à partir des données de l'Insee.
```

Ne pas publier ce lien indicatif tant que l'outil n'est pas effectivement
hébergé et testé. L'intégration ne nécessite ni gadget ni modification
automatique d'une page Wikipédia.
