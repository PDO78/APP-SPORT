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

**Reconnaissance OpenAI :** ce déploiement rend l’interface et la passerelle Garmin accessibles en privé. Il ne configure pas à lui seul la clé OpenAI ni le backend IA. `vision-config.js` conserve sa configuration actuelle ; si elle est vide, l’analyse IA reste explicitement indisponible et la saisie manuelle fonctionne. Le backend IA devra autoriser l’origine privée exacte s’il est configuré séparément. Aucun test réel OpenAI ou import Garmin n’est revendiqué ici.

## Tests automatisés

```sh
python3 -m unittest discover -s tests -p private_setup_test.py -v
node tests/private-deploy.mjs
```

Le test Docker nécessite l’image de la passerelle `app-sport-garmin:test` construite depuis `garmin-service/`. Il construit Caddy, crée un réseau et deux conteneurs temporaires, vérifie le certificat avec sa vraie CA, le proxy, les erreurs d’authentification et l’absence d’exposition des secrets. Il teste la navigation mobile et la connexion au service dans Chromium (exception TLS de test pour le parcours UI seulement : la confiance OS n’est pas testée). Tous ses conteneurs/réseaux temporaires sont supprimés à la fin. Il n’appelle pas Garmin.

Vérifications exécutées le 29 novembre 2026 : **4 tests de préparation réussis**, image Caddy construite, test Docker/TLS et parcours mobile réussis. Les mots de passe avec dollars, guillemets, antislash final et retour à la ligne ont été vérifiés dans le vrai environnement d’un conteneur Compose. Le service privé utilise des identifiants fictifs dans ces essais, aucun appel Garmin n’est effectué. Le certificat doit encore être installé et testé sur les appareils physiques. Aucun déploiement sur TESLAMATE-PDO n’a été effectué depuis l’environnement cloud.
