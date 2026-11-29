# APP-SPORT sur le réseau domestique

Ce déploiement ajoute une application séparée. Il ne modifie ni `rowing-fit-merge`, ni ses volumes, ni les activités Garmin. Une copie des jetons est utilisée. Aucun port de box, tunnel Internet ou domaine public n’est nécessaire.

## Installation sur TESLAMATE-PDO

Après connexion SSH, depuis une copie de la branche `feature/ai-vision` :

```sh
python3 deploy/private/setup.py --host 192.168.1.110 --source-container rowing-fit-merge
```

L’installateur nécessite Python 3, Docker Compose et les droits Docker déjà utilisés par `pdo`. Il récupère sans les afficher les deux variables Garmin du conteneur source, crée une clé APP-SPORT distincte dans `.env` (600), copie ses jetons dans le **nouveau** dossier `deploy/private/data`, construit puis lance deux conteneurs séparés. Les nouveaux fichiers sont exclus de Git. Il refuse d’écraser une configuration existante. En cas de build interrompu après préparation, reprendre avec les commandes de la section suivante ; ne pas relancer la copie ni supprimer les données.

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

## Connexion Garmin et maintenance

Pour afficher **sur votre terminal privé uniquement** la nouvelle clé à saisir dans APP-SPORT :

```sh
python3 -c 'import json; from pathlib import Path; print(next(json.loads(l.split("=",1)[1]) for l in Path(".env").read_text().splitlines() if l.startswith("APP_SPORT_API_KEY=")))'
```

Ne pas envoyer cette sortie dans le chat. Dans APP-SPORT, sélectionner Garmin, saisir cette clé, vérifier les valeurs et confirmer l’envoi. Aucun import de séance n’est exécuté par l’installation. Les restrictions et états d’import restent ceux de [la passerelle Garmin](../../docs/GARMIN-SERVICE.md).

Pour reprendre après préparation ou mettre à jour le code, depuis `deploy/private` :

```sh
docker compose build
docker compose run --rm --no-deps --user 0 --cap-add CHOWN --cap-add FOWNER --cap-add DAC_OVERRIDE --entrypoint python garmin -c "import os; from pathlib import Path; p=Path('/data'); os.chown(p,10001,10001); os.chmod(p,0o700); [(os.chown(x,10001,10001),os.chmod(x,0o700 if x.is_dir() else 0o600)) for x in p.rglob('*') if not x.is_symlink()]"
docker compose up -d
```

Pour arrêter **uniquement cette nouvelle application** : `docker compose down`. Ne pas ajouter `-v` : les volumes Caddy conservent la même autorité de confiance. Sauvegarder le nouveau dossier de données et les volumes Caddy dans votre espace privé.

## Activer l’analyse des photos et vidéos

Le service `vision` exécute **le Worker existant** avec workerd via Miniflare, dans un conteneur personnel privé. Il conserve l’authentification APP-SPORT, le contrat JSON, le prompt, les quotas SQLite persistants, le contrôle de taille des images et les délais d’expiration du backend Cloudflare. Ce n’est pas un déploiement sur l’infrastructure Cloudflare ni une recommandation de service public multiutilisateur. Aucun port du service IA n’est publié ; Caddy relaie uniquement les routes nécessaires. Le proxy remplace l’en-tête d’adresse client pour les limites de connexion.

Sur le serveur, depuis la racine du dépôt :

```sh
git pull --ff-only
python3 deploy/private/configure_vision.py
cd deploy/private
docker compose up -d --build
```

Le script demande, **dans ce terminal privé uniquement** :

1. Un identifiant APP-SPORT IA (`pdo` par défaut).
2. Une phrase secrète d’au moins 12 caractères et sa confirmation. Ce n’est pas le mot de passe Garmin ; la phrase choisie sera utilisée dans le formulaire de reconnaissance.
3. Une clé OpenAI à saisir sans affichage, créée sur https://platform.openai.com/api-keys. Le compte API doit avoir du crédit/budget disponible ; un abonnement ChatGPT ne fournit pas automatiquement ce crédit API.

Le script conserve le mot de passe uniquement sous forme PBKDF2 salée et écrit la clé OpenAI dans `.vision.env` (permissions 600, fichier ignoré par Git). Il n’affiche jamais la clé et ne fait aucun appel payant. Ne pas partager le fichier, sa sortie d’inspection Docker ou une capture de saisie. Reconfigurer puis redémarrer `vision` révoque les anciennes sessions IA. Le serveur doit pouvoir accéder à `api.openai.com:443` en sortie.

Le modèle par défaut est `gpt-4.1`, avec Responses API, images en détail élevé et JSON Schema strict. Aucune valeur attendue de vos séances n’est envoyée au modèle. Les limites par défaut sont 3 analyses/minute, 20/jour et 60 images/jour par utilisateur, 12 images/analyse ; les erreurs fournisseur consomment aussi la réservation pour limiter les dépenses. Les compteurs sont conservés dans le volume `vision-data` : ne pas le supprimer avec `down -v`.

Vérifier la présence de configuration, **sans déclencher d’analyse ni afficher de secret** :

```sh
curl --cacert app-sport-ca.crt https://192.168.1.110:8443/vision-health
```

`configured:true` confirme la présence des paramètres, pas encore la validité de la clé, du budget ou d’une lecture de photo. Si aucun fichier `.vision.env` n’a été créé, le service démarre mais retourne une erreur de configuration à l’analyse.

Sur l’iPhone, recharger Safari (aucune réinstallation du certificat n’est nécessaire : le volume Caddy est conservé). Dans « Reconnaissance IA », se connecter avec l’identifiant et la phrase APP-SPORT choisis, cocher le consentement, puis choisir une photo ou vidéo. La clé OpenAI ne doit jamais être saisie dans le navigateur. La vidéo est découpée localement et toutes les images retenues partent dans **une seule demande**. Le JSON est affiché avant reprise du formulaire ; corriger les valeurs et confirmer avant tout export ou envoi Garmin. Une analyse ne crée aucune activité Garmin.

Les appels réels sont payants selon la tarification OpenAI. Les images quittent le réseau domestique pour être traitées par OpenAI ; la machine reste inaccessible depuis Internet. L’installation transmet `store:false` et ne journalise pas les images ni leurs résultats. Les valeurs absentes restent nulles, les moyennes restent séparées des instantanées. Un échec ou une réponse invalide ne remplit pas le formulaire.

## Tests automatisés

```sh
python3 -m unittest discover -s tests -p private_setup_test.py -v
node tests/private-deploy.mjs
```

Le test Docker nécessite l’image de la passerelle `app-sport-garmin:test` construite depuis `garmin-service/`. Il construit Caddy, crée un réseau et deux conteneurs temporaires, vérifie le certificat avec sa vraie CA, le proxy, les erreurs d’authentification et l’absence d’exposition des secrets. Il teste la navigation mobile et la connexion au service dans Chromium (exception TLS de test pour le parcours UI seulement : la confiance OS n’est pas testée). Tous ses conteneurs/réseaux temporaires sont supprimés à la fin. Il n’appelle pas Garmin.

Vérifications exécutées le 29 novembre 2026 : **6 tests de préparation réussis**, image Caddy construite, test Docker/TLS et parcours mobile réussis. Les mots de passe avec dollars, guillemets, antislash final et retour à la ligne ont été vérifiés dans le vrai environnement d’un conteneur Compose. Le service privé utilise des identifiants fictifs dans ces essais, aucun appel Garmin n’est effectué. Le certificat doit encore être installé et testé sur les appareils physiques. Aucun déploiement sur TESLAMATE-PDO n’a été effectué depuis l’environnement cloud.

Validation de cette extension : le test Docker utilise les vrais conteneurs HTTPS, Python et workerd ; OpenAI est simulé pour vérifier l’envoi groupé de deux images et la revue avant formulaire sans dépense. Les tests existants de vidéo/navigation/TCX sont conservés. Le montage de la CA interne du proxy cloud a été utilisé uniquement pendant le build de test (secret BuildKit), sans désactiver TLS ni ajouter de certificat au dépôt. Les fichiers réels du rameur et du tapis n’ont pas été reconnus via une vraie clé OpenAI dans cet environnement : cette validation reste à effectuer sur le serveur privé après configuration.
