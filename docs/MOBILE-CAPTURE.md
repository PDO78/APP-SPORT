# Durée lisible et capture vidéo — 4 décembre 2026

## Durée du rameur

10:08 représente 608 secondes, soit 10,133333… minutes. Le modèle du formulaire utilisait des minutes décimales ; l'affichage laissait croire à une mauvaise lecture. Le formulaire présente désormais deux champs **Minutes / Secondes**, avec un rappel **10 min 08 s (10:08)**. Les décimales restent uniquement dans le modèle interne compatible avec les imports. Une durée inconnue reste vide, une seconde hors de 0–59 est refusée, et modifier la durée annule la confirmation de vérification précédente.

Le code des générateurs TCX et FIT reste inchangé. Les essais vérifient 608 secondes dans les deux formats, y compris après correction manuelle. Le retour OAuth Strava reconstruit les deux champs visibles à partir du brouillon existant. Une nouvelle séance efface les deux champs. La précision d'affichage à la seconde suit celle des exports existants.

## Diagnostic reçu du tapis

Le ZIP transmis le 4 décembre contient **12 JPEG de 360 × 480 pixels**, associés à l'équipement `tapis`, et non au rameur. Aucun total avec libellé et unité confirmés n'était reconnu. Le rejeu du vrai moteur sur ces images laisse les champs non renseignés ; seuls des nombres isolés restent non classés. Ils ne deviennent pas arbitrairement une durée, des calories ou une distance.

Ces images prouvent la faible résolution reçue par l'analyse. Le ZIP n'inclut ni le fichier vidéo original, ni les réglages de caméra de cette ancienne version : il ne suffit pas à isoler une cause physique d'autofocus. Les deux vidéos comparatives originales restent nécessaires pour valider la netteté sur le téléphone. Les médias privés restent hors Git, sous les pièces jointes de cette conversation.

## Nouveau bouton Filmer en haute définition

Le nouveau parcours utilise `getUserMedia` et `MediaRecorder` dans la page HTTPS, plutôt que d'imposer le sélecteur de capture native de Safari :

- Caméra arrière, résolution souhaitée 1920 × 1080 et 30 images/seconde ; résolution réellement négociée affichée dans l'aperçu.
- Autofocus continu demandé uniquement si la caméra annonce ce réglage. Safari peut ne pas l'exposer ; une demande acceptée ne prouve pas une image nette. Aucun point de focus fictif n'est appliqué.
- Aucun microphone. Enregistrement local, jusqu'à une minute ou environ 48 Mo, puis arrêt des pistes. Aucun envoi en direct au serveur. Arrêter et analyser remet la vidéo au découpage existant.
- Annuler, refuser la permission ou quitter la page libère la caméra. Une permission qui arrive après annulation ne rouvre pas une caméra oubliée. La séance reste protégée contre un changement pendant la capture.

L'import d'une vidéo filmée avec **Appareil photo** est conservé et mis en avant. L'ancien outil natif du navigateur reste une option de secours. Lorsque l'appareil ne fournit pas la HD demandée, l'aperçu affiche la résolution limitée et recommande l'import d'un original plus net.

Les images de vidéo conservent jusqu'à 1600 pixels de grand côté, sans agrandir une source plus petite. Un JPEG vidéo déjà conforme est transmis tel quel, sans seconde compression. Le diagnostic ZIP ajoute la provenance caméra/galerie, les dimensions source/extraites et les réglages de focus disponibles, en conservant la liste explicite des métadonnées autorisées. Aucun identifiant de caméra, secret ni jeton n'est exporté.

## Vérifications réellement effectuées

- 61 tests JavaScript réussis, dont les cas de durée 10:08, 15:21, absence de durée et secondes invalides.
- Navigateur mobile : 10:08 affiché dans les deux champs, correction manuelle, export TCX et FIT relus indépendamment à 608 secondes, remise à zéro.
- Caméra simulée par un canvas, avec de vrais `MediaStream`, `MediaRecorder` et décodage vidéo : 1920 × 1080 obtenu, caméra arrière/absence de microphone demandées, réglage continu demandé lorsqu'annoncé, arrêt des pistes, annulation et permissions tardives/refusées.
- Parcours complet caméra simulée → vraie vidéo enregistrée → vrai découpage à 1600 × 900 → revue avant formulaire 10:08 ; la réponse OCR de ce parcours est simulée et ne prouve pas une reconnaissance réelle.
- Navigation, retour OAuth Strava avec brouillon, envoi Garmin/Strava simulé et reconnexion OCR vérifiés avec les nouveaux champs.
- Vrai moteur local sur l'ancienne photo rameur 10:08 et la vraie vidéo IMG_0204(2).mp4 : valeurs de référence, formulaire et TCX vérifiés. Les limites de libellés de cette ancienne vidéo restent celles de LOCAL-OCR-VALIDATION.md.

**La caméra physique de l'iPhone et son autofocus ne sont pas déclarés validés.** Un essai réel du nouveau bouton et les vidéos comparatives sont nécessaires. Aucun compte réel Garmin/Strava n'a été modifié, aucune fusion dans main et aucun déploiement GitHub Pages.

Commandes reproductibles :

```sh
npm test
npm run test:duration:browser
npm run test:camera:browser
GARMIN_TEST_PYTHON=/chemin/venv/bin/python npm run test:accounts:browser
node tests/local-ocr/real-browser.mjs /chemin/ancienne-photo.jpg /chemin/IMG_0204.mp4
```
