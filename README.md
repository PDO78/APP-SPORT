# APP-SPORT — reconnaissance photo/vidéo et export Garmin

Application smartphone en français, interface statique compatible GitHub Pages, iPhone et Android. Le déploiement privé pour serveur ARM 2 Go utilise par défaut un **OCR local gratuit**, sans clé API. Le mode multimodal **OpenAI Responses API**, derrière un **Cloudflare Worker authentifié**, reste une option séparée. Le navigateur ne charge pas Tesseract.js : le mode gratuit associe lecture de segments, Tesseract natif et modèle OCR mobile ONNX sur le serveur. Les fichiers de l’ancien moteur sont conservés pour l’historique et certains tests de support ; ils ne constituent pas un repli silencieux.

L’interface et ses pages photo, vidéo, navigation et saisie manuelle sont conservées. La vidéo est parcourue localement pour extraire des images stables et représentatives ; elles sont interprétées **ensemble dans une seule demande**. Le résultat JSON et ses images sources sont affichés avant tout calcul ou reprise du formulaire. Les valeurs instantanées, moyennes, cumulées et réglages restent séparés. Les valeurs absentes/illisibles ou contradictoires restent non renseignées. La correction manuelle reste disponible.

**Les exports ne sont pas modifiés : `tcx.js`, `fit.js` et `session.js` restent identiques à la version de départ.** Aucun export ni transfert Garmin n’est déclenché par la reconnaissance.

## Configuration du mode OpenAI optionnel

Lire [docs/AI-VISION.md](docs/AI-VISION.md) pour les secrets Cloudflare, comptes APP-SPORT, quotas, modèle, déploiement de préproduction et tests réels. `vision-config.js` ne contient qu’une URL publique de Worker : **aucune clé API ne doit apparaître dans le frontend ou GitHub**.

Par défaut `backendURL` est vide : la reconnaissance IA est explicitement indisponible tant que le backend sécurisé n’est pas configuré. La saisie manuelle et les exports restent utilisables. Le compte d’analyse APP-SPORT est distinct de Garmin. Le jeton temporaire reste uniquement en mémoire et un consentement à l’envoi des images est requis.

## Validation

Le formulaire affiche la durée en **minutes et secondes**, sans décimales ambiguës. Le bouton **Filmer en haute définition** demande la caméra arrière en HD et l'autofocus continu lorsqu'il est disponible ; l'import d'une vidéo originale reste recommandé si l'aperçu est flou. Voir [la capture mobile et ses limites de validation](docs/MOBILE-CAPTURE.md).

- `npm ci`, puis `npm test` : tests unitaires existants + protocole IA, authentification et quotas transactionnels dans le runtime Worker local. Le fournisseur IA est **simulé**.
- `npm run test:browser` : parcours mobile, authentification, consentement, revue JSON avant reprise, correction manuelle, export TCX, vidéo groupée, annulation et erreurs. Le fournisseur IA est **simulé**, ces tests ne prouvent pas la reconnaissance des médias réels.
- `npm run worker:check` : compilation Worker sans déploiement (voir les variables de répertoire temporaires dans la documentation si l’environnement interdit les caches utilisateur).
- `npm run test:vision:real -- /chemin/des/medias` : tests avec les vrais `IMG_0205.jpeg` et `IMG_0204.mp4`, un Worker et l’API opérationnels. Aucun mock dans ce programme. Il refuse de partir si un prérequis manque.

**Vidéo réelle reçue et découpée : 12 images vérifiées visuellement.** Libellés observés : 138 CALS, 81 BPM (sans mention de moyenne), 15:19 TIME et 1.356 KM. Un repli temporel corrige la perte des écrans en cas de tremblements. Reproduire avec `node tests/vision/extract-real.mjs /chemin/video.mp4` ; aucun appel IA dans ce test. **Tests réels OpenAI non exécutés** : configuration Worker/OpenAI manquante et photo originale non accessible comme fichier (visible dans le chat). Voir [le rapport détaillé](docs/AI-VALIDATION.md).

Cette phase se développe sur `feature/ai-vision`. Aucune fusion dans `main` ni publication automatique. La base Capacitor iOS/Android est conservée, mais aucun binaire natif n’est compilé ou distribué par cette phase. Les essais sur appareils physiques restent nécessaires après configuration du backend.

## Envoi direct dans le compte de l'utilisateur

Après vérification de la séance, choisir Garmin ou Strava puis connecter le compte destinataire. Garmin utilise l'adresse et le mot de passe saisis par l'utilisateur, avec un code de vérification si demandé. Strava utilise sa page officielle de connexion OAuth et nécessite une configuration Client ID/Secret sur le serveur. Aucun téléchargement FIT n'est nécessaire pour l'envoi direct. Les jetons sont chiffrés sur le serveur ; aucun mot de passe utilisateur n'est enregistré par ce parcours.

L'envoi et son suivi sont isolés par plateforme et compte utilisateur. Une réponse incertaine ne devient jamais une réussite et ne déclenche pas de renvoi. Le TCX/FIT de secours et les imports manuels restent disponibles dans une section facultative. Strava reçoit un résumé manuel sans GPS ; les calories connues figurent dans la description, car son API de création manuelle n'accepte pas ce champ.

Voir [la connexion aux comptes, la configuration OAuth et les tests](docs/ACCOUNTS.md). Le parcours nécessite le serveur privé HTTPS sur la même origine. Les anciennes routes par clé sont conservées pour compatibilité et désactivées par défaut dans Compose, décrites dans [GARMIN-SERVICE.md](docs/GARMIN-SERVICE.md). Les plateformes sont simulées dans les tests : aucun import réel n'est revendiqué.

## Installation privée à la maison

Le déploiement [deploy/private](deploy/private/README.md) héberge l’interface et la passerelle sous une même origine HTTPS locale, sans ouvrir de port de box ni exposer l’API Python sur l’hôte. Son installateur copie la configuration Garmin du conteneur existant sans l’afficher et utilise des jetons séparés. Un certificat de confiance local doit être installé sur le téléphone. Le troisième conteneur assure par défaut une reconnaissance locale gratuite et limitée en ressources. Connexion : pdo et clé du service personnel. Les résultats réels et leurs limites sont détaillés dans [LOCAL-OCR-VALIDATION.md](docs/LOCAL-OCR-VALIDATION.md). OpenAI reste activable par une surcharge Compose explicite.
