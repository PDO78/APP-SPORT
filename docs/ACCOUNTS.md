# Enregistrer une séance dans le compte de l'utilisateur

Le parcours principal est : photo/vidéo ou saisie → vérification des valeurs et du début réel → choix Garmin/Strava → connexion au compte destinataire → **Enregistrer la séance**. Aucun téléchargement FIT n'est nécessaire. Le formulaire reste modifiable avant l'envoi. Le TCX et le FIT de secours restent accessibles dans **Export manuel de secours (facultatif)** ; leur génération n'est pas modifiée.

## Garmin

L'utilisateur saisit son adresse Garmin et son mot de passe dans l'interface HTTPS privée. Si Garmin exige un code de vérification, un champ apparaît sur le téléphone. Les identifiants saisis servent à cette connexion uniquement. Le compte connecté est affiché avant la confirmation de création.

Cette connexion utilise `garminconnect`/Garth, une intégration non officielle qui peut être refusée ou limitée par Garmin. Elle ne réutilise ni `GARMIN_EMAIL`, ni `GARMIN_PASSWORD`, ni les jetons du conteneur historique. Le nouveau parcours fonctionne avec le compte de l'utilisateur, et non celui installé autrefois sur le serveur.

Le résumé FIT est construit en mémoire dans le navigateur, vérifié avec contrôle CRC sur le serveur, puis transmis par un `BytesIO` à Garmin. Il n'est enregistré ni dans les téléchargements du téléphone ni dans un fichier serveur par ce nouveau parcours. Seuls un identifiant de suivi, une empreinte et le résultat de l'import sont conservés pour prévenir les doublons. L'identifiant de l'activité créée est relu pour vérifier type, début, durée, distance et calories.

## Strava : configuration initiale de l'application

Strava utilise OAuth : son identifiant et son mot de passe sont saisis sur **Strava**, jamais dans APP-SPORT. Une application OAuth doit d'abord être déclarée pour disposer de son Client ID et de son Client Secret. Ces identifiants d'application sont distincts du compte et du mot de passe de chaque utilisateur.

1. Ouvrir [les paramètres API Strava](https://www.strava.com/settings/api) et déclarer APP-SPORT, dans la limite des conditions et capacités de connexion accordées par Strava.
2. Le domaine de retour doit correspondre à l'adresse privée utilisée sur le téléphone. Pour l'installation actuelle, renseigner `192.168.1.110` comme domaine de rappel, sans protocole ni port. L'URL de retour utilisée par le service est `https://192.168.1.110:8443/v1/accounts/strava/callback`. Si Strava exige un nom de domaine pour le compte concerné, utiliser une adresse HTTPS autorisée correspondant à l'installation avant d'activer cette option.
3. Sur le serveur, enregistrer les identifiants OAuth avec saisie masquée du secret :

```sh
cd "$HOME/APP-SPORT-private/deploy/private"
python3 configure_strava.py
docker compose up -d --build garmin web
```

Le script conserve les autres valeurs du `.env` et écrit avec des droits `600`. Ne pas publier ce fichier. `APP_SPORT_PUBLIC_URL` peut définir l'origine HTTPS de retour ; à défaut, le service utilise l'origine privée configurée par Compose dans `ALLOWED_ORIGINS`. Le navigateur doit pouvoir atteindre cette origine après le passage sur Strava : rester sur le Wi-Fi/VPN privé. Aucun accès entrant Internet au serveur n'est requis par le protocole OAuth, puisque c'est le navigateur qui revient sur l'adresse privée.

Le bouton Strava demande les autorisations `activity:write` et `activity:read_all`, pour créer la séance puis vérifier uniquement l'activité renvoyée par cet import. Un refus, une autorisation insuffisante, un retour expiré ou un état falsifié ne connectent pas le compte. Les valeurs du formulaire sont gardées dans un brouillon temporaire `sessionStorage` pendant la redirection ; aucune photo, aucun mot de passe et aucun jeton n'y sont enregistrés. La connexion seule ne crée pas d'activité : il reste à confirmer l'enregistrement de la séance vérifiée.

L'import Strava crée une **activité manuelle** avec durée, distance, date et type rameur/course sur tapis/elliptique. Il n'invente pas de GPS, d'échantillons ni de moyenne. L'API de création manuelle ne propose pas de champ de calories : la valeur connue est conservée dans la description, sans prétendre renseigner le compteur de calories calculé par Strava. La date locale et son décalage horaire sont comparés au début UTC du résumé avant l'envoi, puis le début renvoyé par Strava est vérifié.

Sans Client ID/Secret, l'interface indique clairement que Strava n'est pas activé et ne simule pas une connexion. Le nombre de comptes utilisateurs connectables dépend des limites accordées à l'application par Strava.

## Sessions et séparation des comptes

- Cookies opaques Secure/HttpOnly de sept jours, séparés pour Garmin et Strava. Les jetons sont chiffrés par Fernet dans `/data/accounts.sqlite3` (`600`), avec une clé dérivée de `APP_SPORT_API_KEY`. Ils survivent à un redémarrage. Changer cette clé invalide les connexions, sans réutiliser les jetons d'un autre compte.
- Aucun mot de passe utilisateur dans SQLite, les fichiers, le stockage navigateur ou les réponses. Les champs sont vidés après saisie. Le contexte MFA expire après cinq minutes et n'est pas écrit sur disque.
- Origine vérifiée pour les opérations POST, quotas de connexion/envoi, état OAuth aléatoire lié à un cookie et consommé une seule fois. `SameSite=Lax` permet le retour OAuth ; il ne remplace pas ces contrôles d'origine et d'état.
- Historique et déduplication liés au couple plateforme/compte. Un compte ne peut pas consulter l'import d'un autre. Le même résumé peut être envoyé une fois à Garmin et une fois à Strava.
- Une réponse perdue ou incertaine ne provoque aucun nouvel envoi automatique. Le suivi est conservé par compte, même après rechargement ; il faut vérifier l'état ou consulter la plateforme. Aucun remplacement ni suppression d'activité existante.

Les anciennes routes personnelles `/v1/imports` restent dans le code pour compatibilité, mais Compose les désactive par défaut (`APP_SPORT_ENABLE_LEGACY_GARMIN=0`). Elles ne permettent donc pas à un utilisateur OCR d’envoyer vers l’ancien compte du serveur. Leur réactivation éventuelle est une opération administrateur explicite, distincte de la connexion aux comptes utilisateurs. Les secrets/jetons historiques ne sont pas déplacés ou effacés. Le frontend statique sans serveur garde la saisie et l'export manuel ; la connexion aux comptes exige cette version HTTPS privée avec API sur la même origine.

## Validation

```sh
python3 -m unittest discover -s tests/garmin -p '*_test.py'
python3 -m unittest discover -s tests -p private_strava_test.py
GARMIN_TEST_PYTHON=/chemin/venv/bin/python node tests/garmin/accounts-browser.mjs
```

Les tests utilisent la vraie API, les vrais cookies HTTPS, SQLite et des FIT réels. **Garmin et Strava sont simulés.** Ils couvrent connexion/MFA, séparation des comptes, chiffrement, expiration, rotation de clé, déduplication, réponses perdues, état OAuth, scopes, redirection avec brouillon et absence de téléchargement FIT pendant un import. Le TCX de secours est relu après les transferts simulés. Aucun compte réel n'a été connecté et aucune activité réelle n'a été créée pendant ces tests ; la configuration OAuth réelle et les premiers envois restent à valider sur l'installation privée.

Résultats exécutés le 29 novembre 2026 :

| Vérification | Résultat |
|---|---|
| API Garmin/Strava + compatibilité des anciennes routes | 30 tests réussis, fournisseurs simulés ; FIT/CRC, SQLite, cookies et chiffrement réels. |
| Tests JavaScript principaux | 57 réussis, dont génération TCX/FIT et protocole de reconnaissance. |
| Tests OCR locaux | 18 réussis. |
| Configuration OAuth et isolation des contextes Docker | 2 + 2 tests réussis. |
| Navigateur mobile | Connexion Garmin/MFA, changement de compte, confirmation, verrouillage des valeurs pendant l'envoi, déduplication, suivi après interruption/rechargement, retour OAuth avec conservation du brouillon et export TCX réussis. Aucun téléchargement pendant les imports simulés. |
| Régression reconnaissance | Rejeu du JPEG exact Safari : 2312 m, formulaire et TCX conservés ; parcours avec vraie vidéo, connexion OCR mémorisée et navigation également vérifiés. Les limites de libellés du tapis restent celles de LOCAL-OCR-VALIDATION.md. |
| Docker et ARM | Nouvelle image Python construite et démarrée sans réseau pour vérifier la présence des routes. Wheels ARM64 CPython 3.12 de cryptography et de ses dépendances téléchargés. Cela ne prouve pas une nouvelle exécution sur le serveur ARM physique. |

Le code de `tcx.js` et `fit.js` reste inchangé. `session.js` adapte les messages, l'export de secours et les protections lors d'un envoi ou d'une redirection OAuth. Aucune fusion dans main, aucun déploiement GitHub Pages ni écriture dans un compte réel lors de cette validation.
