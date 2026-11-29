# Reconnaissance locale gratuite — validation du 29 novembre 2026

## Tests réellement exécutés

| Vérification | Résultat / portée |
|---|---|
| `npm test` | 57 tests réussis, exports et protocole conservés, intégrité ZIP vérifiée par un lecteur indépendant. |
| `npm run test:browser` | Navigation, traitement vidéo, revue avant formulaire et TCX réussis avec réponse IA simulée ; cette ligne seule ne prouve aucune lecture réelle. |
| Tests Python locaux | 18 tests réussis : schéma partagé identique, authentification, expiration, refus d’images invalides, image vide, limites, exclusion des analyses concurrentes, régressions du compteur METERS, exclusion des fragments de cartouches et métadonnées de diagnostic sans identifiants. |
| Ancien JPEG réel du rameur | Lecture réelle des 5 totaux/réglages et de PAUSE, sans moyenne inventée. Le fichier porte **10:08, 1449 m, 78 calories, 232 coups, niveau 6**. Cadence et puissance nulles reconnues comme instantanées. |
| Photo originale `IMG_0205.HEIC` fournie dans `IMG_0205.zip` | Lecture réelle : **15:21, 2312 m, 126 kcal, 377 coups, niveau 6, PAUSE** ; cadence 0, puissance 0 et allure 0:00 classées instantanées ; aucune fréquence cardiaque ni moyenne inventée. Le HEIC est décodé sans retouche des chiffres par libheif, puis le vrai frontend redimensionne et encode les images. |
| JPEG exact du diagnostic Safari | L'échec a été reproduit avec le moteur précédent et les mêmes octets que sur le serveur ARM. Après correction, la vraie API lit les huit valeurs attendues, et les vrais modules du formulaire/TCX conservent **2312 m, 921 s et 126 kcal**. Aucun redimensionnement, réencodage ni fournisseur simulé dans ce rejeu. |
| Vraie vidéo `IMG_0204(2).mp4` | Vrai décodage navigateur, extraction automatique puis vrai OCR de toutes les images retenues. Nombres **138, 81, 15:19, 1.356** retrouvés. CALS, TIME et KM reconnus ; le libellé de 81 reste non confirmé. |
| Docker/HTTPS/navigateur mobile | Vrai serveur OCR, réseau interne sans accès Internet, limite 512 Mo sans swap / 0,75 cœur / 64 tâches, revue avant formulaire, moyennes laissées vides et TCX téléchargé. Aucun fournisseur simulé dans ce parcours. Aucun arrêt pour dépassement mémoire observé. |
| Ressources et ARM64 | Environ 365 Mo maximum mesurés sur le processus de développement. Wheels CPython 3.12 Linux ARM64 téléchargés pour NumPy, OpenCV headless, Pillow, ONNX Runtime, Shapely et pyclipper. Cela ne constitue pas une exécution réelle sur le Cortex-A73. |

Les médias restent hors Git. Références de provenance :

- Ancienne photo : SHA-256 `46e677146bf9f93771abbd9b67c8427c740e4e1125f242cee7f26bf22e4ca749`.
- Photo originale IMG_0205.HEIC : SHA-256 `dd73f5e9a5672f705815fb6f9719b2ea9ee3b6b06ef1c758086a8b35150847f6` ; 4284 × 5712 pixels après décodage.
- JPEG Safari reçu dans APP-SPORT-diagnostic.zip : SHA-256 `c3896d39b9ed3970601ba89bb41eb4280ad2596821fd62f91607fac1a1526eab` ; 303198 octets, 1200 × 1600 pixels. Empreinte identique à celle calculée sur le serveur ARM. Le moteur précédent avait l'empreinte `5e1497314b37025ead60630e011120a19879af7dfdf4d24ee01fb6678496cb4f` dans les deux environnements.
- Vidéo : SHA-256 `13e05a418027fd200ceb3ec633f01bbc0fd2f863ba1130f6e3b4d0e95622be00`.

Les rapports des essais réels se trouvent dans `real-vision-results/local-ocr.json` (ancienne photo) et `real-vision-results/local-ocr-img0205.json` (photo originale), ignorés par Git. Le moteur ne contient aucune des valeurs attendues de ces séances. Le seul profil géométrique mémorisé décrit des libellés et des positions de console.

## Limites à conserver dans toute présentation

Le ZIP reçu contient `IMG_0205.HEIC`, et non un JPEG. Le test porte désormais sur ce vrai fichier. Pour Chromium, le harness utilise un PNG décodé depuis ce HEIC avec `heif-convert` ; il ne vérifie pas le décodeur HEIC natif de Safari ni son rendu des couleurs. L'image originale reste hors Git. Le parcours vérifie 2312 m dans le JSON, puis dans le formulaire et le TCX, ainsi que 921 secondes et 126 kcal dans le TCX. Les valeurs instantanées nulles restent absentes des champs de moyennes.

**Le test tapis n’est pas entièrement validé sur les libellés/unités.** Le 81 reste dans les lectures non classées ; il ne devient jamais une FC moyenne. CALS est transcrit mais son unité reste `unknown`, donc les calories doivent être confirmées/saisies manuellement avant export. Les nombres lisibles ne suffisent pas à déclarer toute la séance reconnue.

Le rythme de traitement sur l’ARM, les nouvelles photos et Safari iPhone physique restent à tester sur l’installation privée. Les essais navigateur sont sous Chromium tactile. Le certificat local a été vérifié avec sa CA dans le harness ; la confiance OS du téléphone relève de l’installation déjà réalisée par l’utilisateur.

Les tests sans Internet utilisent les modèles inclus dans l’image. RapidOCR est installé sans ses dépendances automatiques après installation explicite de celles-ci, avec OpenCV **headless** en remplacement de la variante graphique. Cela évite l’installation de bibliothèques GUI sur ce serveur sans écran. Le build de développement a utilisé le bundle CA du proxy cloud en secret BuildKit, sans désactiver TLS ni embarquer de certificat interne.

Pas d’appel OpenAI, pas de coût API, pas d’activité créée ou supprimée dans Garmin. `tcx.js` et `fit.js` sont inchangés. Le parcours de compte utilisateur adapte ensuite `session.js` pour présenter l’export de secours et protéger les valeurs pendant l’envoi ; voir [ACCOUNTS.md](ACCOUNTS.md). Aucun déploiement sur TESLAMATE-PDO n’a été exécuté depuis le cloud ; la mise à jour doit être lancée dans le terminal de ce serveur. `main` et `gh-pages` restent inchangées.

## Correction du build après installation

Le journal de TESLAMATE-PDO a montré un échec `permission denied` lorsque le client Docker parcourait `deploy/private/data`, créé avec des permissions privées. Les builds utilisent maintenant des contextes de sources séparés (`build/web`, `build/ocr`, `build/vision`) préparés depuis une liste explicite, avec des exclusions Docker en complément. Les données et secrets ne sont ni déplacés ni rendus lisibles. Deux tests de régression couvrent les trois constructions avec des fichiers/dossiers privés inaccessibles et le refus d’un fichier inattendu dans un contexte généré.

## Parcours automatique et connexion mémorisée

Ajout : cookie local Secure/HttpOnly/SameSite Strict de sept jours, accès court renouvelé automatiquement, déconnexion et invalidation par rotation de clé. La clé personnelle n’est pas enregistrée dans le stockage JavaScript. La prise/sélection locale de photos déclenche une seule analyse ; une nouvelle sélection remplace la précédente. Le traitement payant OpenAI reste manuel avec consentement explicite.

Le test `tests/local-ocr/automatic-browser.mjs` utilise le vrai serveur d’authentification, un proxy HTTPS et une réponse OCR **simulée**. Il vérifie 2312 m dans le formulaire et le TCX, l’absence du placeholder 5 km, l’analyse automatique, le remplacement des images, le renouvellement d’accès, la connexion après rechargement sans ressaisie, les attributs du cookie et la déconnexion. Les tests Python vérifient aussi expiration, falsification, séparation des cookies/appels API et rotation de clé. La lecture réelle d'IMG_0205 est vérifiée séparément par `real-browser.mjs --img0205`.

Le parcours Docker avec médias réels a été adapté à l’analyse automatique et à la reconnexion après rechargement. Les limites de lecture décrites plus haut restent applicables. Aucun export ni import n’est lancé à la prise de photo.

## Lecture du compteur METERS

Le cadrage numérique du profil rameur commençait à 78 % de la largeur de l'écran. Il pouvait couper le premier chiffre si le nombre commençait un peu plus à gauche. La zone commence maintenant à 75 %, dans l'espace séparant TIME et METERS. Le lecteur de distance conserve les segments horizontaux fins et refuse un nombre dont les segments touchent les bords latéraux de la zone. Une distance non reconnue produit un message explicite et reste vide ; aucune valeur de repli n'est ajoutée.

La régression est reproduite avec des compteurs **synthétiques** portant six nombres arbitraires : le vrai détecteur d'écran et le vrai lecteur numérique sont utilisés, seuls les libellés sont simulés. Un test distinct refuse un 8 coupé pouvant ressembler à un 3. Ils complètent le test sur la vraie photo originale, sans le remplacer.

Le test réel a révélé une autre cause : le bas des cartouches blancs METERS et STROKES débordait dans les zones numériques à cause de la perspective. La correction précédente seule laissait donc encore ces deux valeurs vides. Le moteur repère maintenant le composant blanc entier du cartouche et commence la zone numérique en dessous. Il enlève seulement les marges verticales vides avant de lire les chiffres, sans effacer de segments. Les horloges conservent leur seuil spécifique pour préserver le séparateur. Une régression synthétique couvre aussi un cartouche qui déborde ; le vrai test vérifie les huit lectures de la séance originale et l'absence de FC.

## Diagnostic Safari reçu et rejoué

La capture fournie après installation de `c3abbea` montrait encore METERS illisible, alors que les autres valeurs étaient lues. Les essais Chromium à partir du HEIC décodé par libheif n'avaient donc pas suffi à reproduire le problème. Le ZIP a ensuite fourni l'image exacte envoyée par Safari : l'échec a été reproduit localement avec ce JPEG et le même moteur, sans changement de taille ni de qualité.

Essais complémentaires sur la vraie photo décodée : 60 variantes (5 tailles, 3 interpolations, 4 qualités JPEG) et 27 variantes de luminosité/saturation/contraste retrouvent toutes la distance. Pour ces variantes, seuls les petits libellés sont simulés ; les chiffres, la détection d'écran et les limites de lecture sont réellement traités. Cela ne reproduit ni le décodeur HEIC de Safari ni le JPEG exact envoyé par l'iPhone.

Le bouton local **Enregistrer le diagnostic (ZIP)** exporte uniquement les images déjà transmises, leur résultat, l'agent navigateur et les métadonnées explicitement produites par le backend : empreinte du moteur, architecture, versions et SHA-256/dimensions des entrées. La création du ZIP ne fait aucun appel réseau. Le test navigateur vérifie que l'image extraite est identique octet pour octet à la requête, que son SHA-256 correspond à celui reçu par le vrai serveur et que l'export ne déclenche aucune nouvelle analyse. Les tests vérifient l'absence de clé et la validité CRC avec `zipfile`, lecteur indépendant du code frontend. Les secrets ne sont pas lus par le générateur d'archive.

**Cause identifiée sur le vrai JPEG :** le fond clair du cartouche METERS est plus bleuté que dans le décodage libheif. Le seuil de neutralité gris/blanc fragmentait son composant ; sa largeur devenait insuffisante pour repérer le bord inférieur, donc le chiffre était encore mélangé au libellé. La détection des cartouches tolère désormais cette teinte. Le masque des chiffres, leurs motifs, les unités, la séparation instantané/moyenne et le refus des chiffres coupés restent inchangés. Aucune valeur attendue n'est ajoutée au moteur. La régression synthétique utilise aussi des cartouches bleutés et des nombres arbitraires.

`tests/local-ocr/safari-diagnostic-real.py` vérifie l'empreinte du JPEG réel contre celle du serveur, l'échec archivé, le résultat de la vraie API après correction, le mappage du formulaire et le XML du TCX. Son rapport privé est `real-vision-results/safari-diagnostic.json`. Le parcours Docker `real-browser.mjs --safari-jpeg` vérifie séparément le réimport de ce JPEG dans le frontend Chromium, avec son réencodage habituel, puis les valeurs du formulaire et du TCX. Cette vérification du JPEG réellement issu de Safari ne constitue pas encore une nouvelle exécution sur l'iPhone ou le serveur ARM physique après installation de la correction.
