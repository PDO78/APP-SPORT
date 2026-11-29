# APP-SPORT sur le réseau domestique

Ce déploiement ajoute une application séparée. Il ne modifie ni `rowing-fit-merge`, ni ses volumes, ni les activités Garmin. Une copie des anciens jetons reste disponible pour les outils historiques ; le parcours principal connecte le compte saisi par chaque utilisateur. Aucun port de box, tunnel Internet ou domaine public n’est nécessaire.

## Installation sur TESLAMATE-PDO

Après connexion SSH, depuis une copie de la branche `feature/ai-vision` :

```sh
python3 deploy/private/setup.py --host 192.168.1.110 --source-container rowing-fit-merge
```

L’installateur nécessite Python 3, Docker Compose et les droits Docker déjà utilisés par `pdo`. Il récupère sans les afficher les deux variables Garmin du conteneur source, crée une clé APP-SPORT distincte dans `.env` (600), copie ses jetons dans le **nouveau** dossier `deploy/private/data`, construit puis lance trois conteneurs séparés. Les nouveaux fichiers sont exclus de Git. Il refuse d’écraser une configuration existante. En cas de build interrompu après préparation, reprendre avec les commandes de la section suivante ; ne pas relancer la copie ni supprimer les données.

L’application sera disponible à **https://192.168.1.110:8443**. Seule l’IPv4 privée indiquée est publiée. L’API Python n’a aucun port publié sur l’hôte. Le frontend et l’API partagent la même origine HTTPS, évitant un appel GitHub Pages vers du HTTP local. Le JavaScript de connexion est configuré automatiquement, sans clé embarquée.

La machine conserve ses connexions Internet sortantes vers Garmin. Les téléphones doivent être sur le Wi-Fi privé ou sur un VPN qui donne accès à cette adresse. Vérifier que le routeur n’a aucune redirection vers 8443 ; le script n’en crée pas. TLS ne remplace pas la segmentation réseau de votre routeur.

## HTTPS local : installer le certificat de confiance

Caddy génère une autorité locale. Une alerte de certificat est donc attendue **tant que son certificat racine n’est pas installé** sur chaque appareil. Ne pas saisir de clé d’accès avant cette installation ; ne pas désactiver les vérifications TLS.

Sur le serveur :

```sh
cd deploy/private
docker compose cp web:/data/caddy/pki/authorities/local/root.crt ./app-sport-ca.crt
openssl x509 -in app-sport-ca.crt -noout -fingerprint -sha256
```

Dans **un nouveau terminal Windows de votre PC** (pas dans SSH), adapter le chemin si le dépôt est installé ailleurs :

```powershell
scp pdo@192.168.1.110:~/APP-SPORT-private/deploy/private/app-sport-ca.crt "$env:USERPROFILE\Downloads\app-sport-ca.crt"
```

Le fichier `.crt` est un certificat **public**, jamais la clé privée Caddy. Le transférer du PC au téléphone par un moyen de confiance. Vérifier sa provenance/empreinte : installer une autorité permet de faire confiance aux certificats qu’elle signe.

- **iPhone :** ouvrir le certificat, installer le profil dans Réglages → Général → VPN et gestion de l’appareil ; puis activer sa confiance dans Général → Informations → Réglages des certificats. Les libellés peuvent varier suivant iOS.
- **Android :** Réglages → Sécurité → Chiffrement et identifiants → Installer un certificat → Certificat d’autorité (libellés variables). Chrome doit ensuite reconnaître ce certificat. Des appareils professionnels peuvent interdire cette opération.
- **PC Windows :** importer le certificat dans les autorités de certification racines de confiance pour l’utilisateur courant si vous souhaitez aussi tester dans le navigateur du PC.

Ouvrir ensuite l’adresse HTTPS dans Safari/Chrome **sans alerte de certificat**. Une fois la confiance installée, les API de caméra/vidéo et les requêtes protégées utilisent un contexte HTTPS. Le fonctionnement physique iPhone/Android reste à tester.

## Connexion au compte utilisateur et maintenance

Dans le formulaire vérifié, choisir Garmin ou Strava. Pour Garmin, saisir son adresse et son mot de passe, puis le code de vérification si demandé. Le compte destinataire est affiché avant **Enregistrer la séance**. Aucun FIT n’est à télécharger. Pour Strava, une configuration OAuth initiale est nécessaire : voir [ACCOUNTS.md](../../docs/ACCOUNTS.md). Les mots de passe utilisateurs ne sont pas stockés ; les jetons sont chiffrés sur le serveur et les connexions expirent après sept jours.

### Clé de reconnaissance OCR (distincte des comptes utilisateurs)

Pour afficher **sur votre terminal privé uniquement** la nouvelle clé à saisir dans APP-SPORT :

```sh
python3 -c 'import json; from pathlib import Path; print(next(json.loads(l.split("=",1)[1]) for l in Path(".env").read_text().splitlines() if l.startswith("APP_SPORT_API_KEY=")))'
```

Ne pas envoyer cette sortie dans le chat. Cette clé sert à la reconnaissance OCR locale. Elle n’est plus demandée pour la connexion au compte Garmin dans le parcours principal. Aucun import de séance n’est exécuté par l’installation. Les anciennes routes de la [passerelle personnelle](../../docs/GARMIN-SERVICE.md) sont conservées dans le code et désactivées par défaut dans ce déploiement ; le compte utilisateur saisi est le seul destinataire du nouveau parcours.

Pour reprendre après préparation ou mettre à jour le code, depuis `deploy/private` :

```sh
python3 prepare_build.py
docker compose build
docker compose run --rm --no-deps --user 0 --cap-add CHOWN --cap-add FOWNER --cap-add DAC_OVERRIDE --entrypoint python garmin -c "import os; from pathlib import Path; p=Path('/data'); os.chown(p,10001,10001); os.chmod(p,0o700); [(os.chown(x,10001,10001),os.chmod(x,0o700 if x.is_dir() else 0o600)) for x in p.rglob('*') if not x.is_symlink()]"
docker compose up -d
```

Pour arrêter **uniquement cette nouvelle application** : `docker compose down`. Ne pas ajouter `-v` : les volumes Caddy conservent la même autorité de confiance. Sauvegarder le nouveau dossier de données et les volumes Caddy dans votre espace privé.

## Reconnaissance locale gratuite — serveur ARM 2 Go

Le déploiement par défaut utilise désormais un moteur local : lecture géométrique des chiffres à sept segments, Tesseract natif pour les libellés du profil rameur et modèle OCR mobile ONNX (RapidOCR) pour les écrans défilants du tapis. Le framework PaddlePaddle n’est pas installé. Les modèles sont inclus dans l’image Docker ; aucune image ne quitte la maison et aucune clé OpenAI n’est requise.

Le conteneur OCR est placé sur un réseau Docker interne **sans accès Internet**. Seul Caddy fait le lien avec le navigateur. Ses limites sont 512 Mo sans swap supplémentaire, 0,75 cœur, 64 processus/threads maximum, une seule analyse à la fois, des bibliothèques réglées sur un thread et un délai de 150 secondes. La vidéo reste découpée automatiquement sur le téléphone ; les images sont traitées séquentiellement dans une seule demande serveur. L’export et l’envoi Garmin ne sont jamais déclenchés par la reconnaissance.

### Mise à jour depuis l’installation existante

Dans le terminal du serveur :

```sh
cd "$HOME/APP-SPORT-private" &&
git pull --ff-only &&
python3 deploy/private/prepare_build.py &&
cd deploy/private &&
docker compose up -d --build
```

Aucun script OpenAI n’est nécessaire. Conserver les volumes existants : le certificat reste valide et les jetons Garmin ne sont pas remplacés. Recharger ensuite Safari à `https://192.168.1.110:8443`.

Dans **Reconnaissance locale gratuite**, utiliser l’identifiant **pdo** et **la clé APP-SPORT du service personnel**, utilisée auparavant pour la passerelle personnelle. Ce n’est ni le mot de passe SSH, ni celui de Garmin, ni une clé OpenAI. Pour l’afficher uniquement sur le terminal privé, depuis `deploy/private` :

```sh
python3 -c 'import json; from pathlib import Path; print(next(json.loads(l.split("=",1)[1]) for l in Path(".env").read_text().splitlines() if l.startswith("APP_SPORT_API_KEY=")))'
```

Ne pas copier cette clé dans le chat. La première connexion associe ce navigateur pendant **sept jours** avec un cookie signé, **Secure, HttpOnly et SameSite=Strict**, limité aux routes `/v1/`. La clé personnelle n’est jamais placée dans localStorage ou sessionStorage. L’accès court de 15 minutes reste en mémoire et est renouvelé automatiquement à partir du cookie, sans ressaisie. La déconnexion efface la mémorisation ; la rotation de la clé du serveur invalide les autorisations. Utiliser Safari hors navigation privée pour conserver la connexion après fermeture.

En mode local, **prendre ou choisir une photo déclenche l’analyse automatiquement**, sans bouton d’analyse ni case de consentement répétée. L’interface annonce le traitement sur le serveur privé. Une nouvelle sélection remplace les images précédentes ; sélectionner plusieurs photos ensemble pour analyser plusieurs écrans de la même séance. Les vidéos conservent leur extraction et analyse automatiques. Les résultats sont toujours présentés avant la reprise dans le formulaire ; la vérification avant export ou Garmin reste obligatoire. Les images et les valeurs de séance ne sont pas sauvegardées par le cookie. Le bouton « Relancer la reconnaissance » reste disponible pour une reprise volontaire.

Les exemples numériques des champs vides ont été supprimés : le « 5 » à côté de km était un placeholder, jamais une donnée de séance enregistrée. Le rameur utilise les mètres par défaut et le formulaire conserve l’unité de la valeur réellement reconnue ; si la distance n’est pas reconnue, le champ reste vide avec un message explicite. Les images ne sont pas conservées par l’API ; seuls les compteurs de limites persistent dans le nouveau volume `ocr-data`.

### Fiabilité et limites connues

Un petit libellé non confirmé reste inconnu, même lorsque le nombre est lisible. Aucune correction automatique de caractères ressemblants n’est faite. Une distance en km sans décimale confirmée sur ce profil est refusée : le moteur ne transforme pas 1.356 en 1356 km et ne réinsère pas de point. Le moteur ne transforme pas une fréquence affichée en moyenne, ne reconstitue pas de vitesse et ne choisit pas la plus grande mesure lorsqu’il y a conflit. Le profil elliptique n’est pas activé dans ce moteur local. Les autres consoles et les écrans sans profil confirmé peuvent rester incomplets ; la saisie manuelle demeure disponible.

Sur la vraie vidéo fournie, les quatre nombres 138, 81, 15:19 et 1.356 sont retrouvés. Les libellés CALS, TIME et KM sont reconnus. **Le libellé de 81 n’est pas suffisamment confirmé par le moteur et CALS ne prouve pas à lui seul une unité kcal : ces éléments restent à contrôler manuellement. Le test demandé sur tous les libellés/unités n’est donc pas déclaré entièrement réussi.**

Sur l’ancienne photo du rameur fournie, les cinq totaux/réglages, PAUSE, cadence instantanée zéro et puissance instantanée zéro sont reconnus. Les moyennes restent vides. Cette ancienne photo porte d’autres valeurs que IMG_0205.jpeg ; elle ne remplace pas son test.

La mémoire maximale mesurée sur la machine de développement est d’environ 365 Mo. Un parcours complet a aussi été exécuté dans Docker avec les limites de 512 Mo / 0,75 cœur et sans accès Internet. Les wheels Linux ARM64 des dépendances natives ont été téléchargés pour vérifier leur disponibilité ; l’exécution sur votre Cortex-A73 et son temps de traitement restent à mesurer après installation. Il est normal que la vidéo soit plus lente qu’une photo.

Vérification de configuration sans analyse :

```sh
curl --cacert app-sport-ca.crt https://192.168.1.110:8443/vision-health
docker compose stats --no-stream vision
```

Le statut doit indiquer `engine:local` et `external_api:false`. Cela confirme le mode, pas la qualité d’une photo. Les limites applicatives sont 2 analyses/minute, 20/jour et 60 images/jour ; elles protègent la petite machine. Aucune requête d’export ou d’import n’entre dans cette analyse.

### Une valeur reste illisible sur le téléphone

Après l'analyse, ouvrir **Aide au dépannage de la lecture**, puis **Enregistrer le diagnostic (ZIP)**. Le fichier `APP-SPORT-diagnostic.zip` se trouve dans les téléchargements du navigateur, accessibles depuis Fichiers sur iPhone. Il contient les octets exacts des images envoyées (sans nouveau redimensionnement), le résultat, le navigateur, le hash du moteur, les versions des bibliothèques et les empreintes des images reçues par le serveur. Aucun cookie, clé, mot de passe ni jeton de connexion n'est exporté. L'archive est créée sur le téléphone à la demande ; aucun transfert supplémentaire ni nouvelle analyse ne sont déclenchés. Ne la partager que volontairement, puisqu'elle contient les photos de la séance.

Cette archive permet de comparer le vrai JPEG de Safari à celui utilisé dans les essais Chromium. Le fichier HEIC original seul ne suffit pas à reproduire les différences entre décodeurs et moteurs de rendu. Si le problème est toujours présent, joindre ce ZIP au dépannage, puis conserver la correction manuelle pour la séance concernée.

### Option OpenAI conservée séparément

Pour une machine/utilisation où l’on souhaite explicitement cette option payante :

```sh
python3 configure_vision.py
python3 prepare_build.py
docker compose -f compose.yaml -f compose.openai.yaml up -d --build
```

Cette configuration utilise le Worker existant avec workerd/Miniflare dans un conteneur privé. Elle nécessite une clé OpenAI, autorise la connexion sortante à OpenAI et envoie les images au fournisseur avec `store:false`. Le mot de passe de ce mode reste celui créé avec le script, distinct de la clé personnelle du mode local. Le mode local gratuit reste le défaut sans ce fichier de surcharge. Les volumes du mode payant ne sont pas supprimés lors du passage au mode gratuit.

## Tests automatisés

```sh
python3 -m unittest discover -s tests -p private_setup_test.py -v
python3 -m unittest discover -s tests/local-ocr -v
node tests/local-ocr/real-browser.mjs /chemin/ancienne-photo.jpg /chemin/IMG_0204.mp4
node tests/local-ocr/real-browser.mjs /chemin/IMG_0205.HEIC /chemin/IMG_0204.mp4 --img0205
python3 tests/local-ocr/safari-diagnostic-real.py /chemin/APP-SPORT-diagnostic.zip
node tests/local-ocr/real-browser.mjs /chemin/image-1.jpg /chemin/IMG_0204.mp4 --safari-jpeg
npm test
npm run test:browser
```

Le test navigateur réel nécessite les images Docker `app-sport-private-ocr:test` et les médias de référence ; il ne simule aucune reconnaissance. Il utilise la vraie vidéo, un vrai serveur OCR, TLS et un réseau Docker interne. L'option `--img0205` vérifie le SHA-256 du HEIC original extrait du ZIP, puis le décode en PNG avec `heif-convert` (outil nécessaire sur la machine de test uniquement) pour Chromium. Le vrai frontend redimensionne ce PNG et le transmet en JPEG au serveur. Cela ne valide pas le décodeur HEIC natif de Safari sur un téléphone physique. Sans cette option, la référence est l'ancienne photo. Le test avec réponse OpenAI simulée reste disponible dans `tests/private-deploy.mjs` pour le mode optionnel. Les exceptions TLS de Chromium dans les harness ne constituent pas une validation de confiance sur l’iPhone ; la vérification HTTPS avec la vraie CA est également exécutée.

Voir [le rapport de validation locale](../../docs/LOCAL-OCR-VALIDATION.md). Aucun import réel Garmin ni appel payant n’a été effectué dans ces tests. Les secrets et médias privés ne sont pas committés.

Le rejeu Python du diagnostic utilise les octets exacts du JPEG Safari et la vraie API/OCR, avec vérification des empreintes, du formulaire et du TCX. Il nécessite les dépendances Python OCR et TestClient dans l'environnement de test. L'option navigateur `--safari-jpeg` attend `image-1.jpg` extrait de ce ZIP : elle le réimporte dans le frontend Chromium, donc le réencode normalement. Ces deux essais distinguent le rejeu exact de l'entrée serveur et le parcours d'import via le navigateur ; ils ne simulent aucune réponse OCR.

## Contextes de construction et permissions

`prepare_build.py` crée des contextes séparés sous `deploy/private/build/` en copiant une liste explicite de fichiers publics. Les fichiers `.env`, les jetons et `deploy/private/data` restent en dehors de ces contextes. L’installateur initial prépare ces sources automatiquement ; après un `git pull`, lancer `python3 deploy/private/prepare_build.py` avant `docker compose up -d --build`. Aucun droit du dossier de données ne doit être ouvert pour résoudre un problème de build.

Régression ajoutée : `python3 -m unittest discover -s tests -p private_context_test.py -v`. Le test verrouille des dossiers/fichiers privés, prépare puis construit les trois contextes et vérifie que seules les sources publiques sont transmises. Il vérifie aussi qu’un fichier inattendu dans un dossier généré n’est ni lu ni supprimé.
