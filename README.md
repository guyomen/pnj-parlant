# PNJ parlants

Claude Haiku ou un modèle local invente un PNJ et joue son rôle, Pocket TTS, Piper ou Edge lui donne une voix, et vous lui parlez au micro depuis le navigateur. faster-whisper reconnaît votre voix sur la machine, sans réseau.

## Installation (PC sous Linux)

Sous Windows, suivez plutôt le guide pas à pas [docs/installation-windows.md](docs/installation-windows.md).

```bash
uv sync --extra tout                 # .venv (Python 3.13) + le paquet pnj_parlant, avec voix et reconnaissance locales
source .venv/bin/activate            # sans uv : python3 -m venv .venv, activer, puis pip install -e ".[tout]"
cp config.toml.example config.toml   # puis renseignez cle_api = "sk-ant-..."

# Voix françaises Piper, si vous choisissez ce moteur de voix (une ou plusieurs, tirées au sort)
mkdir -p voices && cd voices
python -m piper.download_voices fr_FR-siwis-medium fr_FR-tom-medium fr_FR-upmc-medium fr_FR-mls-medium
cd ..

# Modèle Whisper pour la reconnaissance vocale (environ 500 Mo)
python -c "from faster_whisper import download_model; download_model('small', 'modeles-stt/small')"

pnj-parlant                          # ou : python -m pnj_parlant
```

Ouvrez ensuite http://localhost:5000 dans Chrome ou Edge.

## Accès depuis une autre machine (ex. le téléphone d'un joueur)

Le navigateur n'autorise le micro qu'en HTTPS ou sur `localhost`. Mettez donc `https = true` dans la section `[serveur]` de [`config.toml`](config.toml), relancez `pnj-parlant`, puis ouvrez `https://<ip-du-pc>:5000` et acceptez l'avertissement de certificat.

Par défaut le serveur écoute sur toutes les interfaces (`hote = "0.0.0.0"`), pour les téléphones du Wi-Fi. Pour jouer seul sur le PC, `hote = "127.0.0.1"` suffit : aucun autre appareil ne peut alors l'atteindre.

**Ce que peut faire un autre appareil que le PC du serveur** : jouer (parler aux PNJ, en créer pendant la partie, changer de lieu), mais pas modifier l'univers. Toute écriture (scénario, lieux, thèmes et styles, PNJ de la banque, portraits, import, export, univers d'exemple, « Nouvelle table », moteur de voix) demande le **mot de passe du MJ** (voir [Configuration](#configuration)) : la page le demande dans une petite fenêtre et le garde le temps de l'onglet. Sans mot de passe défini, l'univers ne se modifie que depuis le PC. Les secrets des PNJ et les notes du MJ (scénario et lieux) ne sont envoyés qu'avec le mot de passe : le téléphone d'un joueur ne les voit pas, et le serveur relit le secret du PNJ dans la banque au moment du dialogue. Après cinq mauvais mots de passe, l'appareil doit attendre (5 s, puis 10 s, 20 s… jusqu'à 5 minutes). Sur le PC lui-même, rien n'est demandé.

## Comment ça marche

- `POST /api/npc/generate` : Haiku renvoie une fiche JSON (nom, métier, humeur, rumeurs, secret, salutation, timbre, débit). Humeur, trait et initiale du nom sont tirés au sort côté Python pour éviter les PNJ qui se ressemblent.
- `POST /api/npc/talk` : la fiche devient le prompt système, l'historique est renvoyé par le navigateur (serveur sans état). La réplique arrive en streaming, avec Claude comme avec le modèle local : le serveur la découpe en phrases et envoie chacune dès qu'elle est complète (une ligne JSON par phrase). Le navigateur affiche et fait lire la première phrase pendant que le modèle écrit la suite, et prépare la voix de la phrase suivante pendant la lecture.
- Scène à plusieurs PNJ : chaque PNJ reçoit toute la conversation, ses propres répliques d'un côté, celles des autres préfixées par leur nom. Des séquences d'arrêt empêchent un petit modèle d'écrire aussi les répliques des autres.
- `POST /api/tts` : le moteur de voix choisi (voir [Synthèse vocale](#synthèse-vocale)) lit la phrase avec la voix attribuée au PNJ, tirée parmi celles de son genre. Le texte entre parenthèses (« (Il se gratte la tête.) ») est lu par une voix neutre de narrateur et affiché en italique. En cas d'échec, le navigateur lit le texte lui-même (`speechSynthesis`), avec une hauteur adaptée au timbre.
- `POST /api/stt` : faster-whisper transcrit l'enregistrement du micro (webm/opus envoyé par le navigateur), en français, avec le nom et le métier du PNJ comme indice de vocabulaire. Le navigateur coupe l'enregistrement après une seconde de silence.

## Jouer

L'**accueil** (http://localhost:5000) propose trois entrées :

- **Charger un univers** : un exemple fourni en un clic (voir [Pré-Novice](#univers-dexemple--pré-novice)), ou un univers exporté (fichier zip, ou son dossier décompressé). Le chargement remplace l'univers, les lieux et les PNJ de la banque, sauf si « Garder les PNJ actuels » est cochée.
- **Discuter avec un PNJ** : un PNJ de l'univers au hasard, ou un PNJ inventé par le modèle d'après un métier.
- **Créer son univers** : la page de préparation (voir plus bas).

**Nouvelle table**, à côté du résumé de l'univers, repart de zéro : le texte de l'univers, son thème, les lieux, les PNJ de la banque, les aventuriers et la conversation en cours sont supprimés (après confirmation ; exportez d'abord l'univers pour le garder).

**Bandeau d'alertes** : sous la barre du haut, sur toutes les pages, un bandeau signale ce qui ne marche pas alors que le serveur tourne, avec la marche à suivre : paquet absent (tomlkit, moteur de voix, faster-whisper, option portraits), voix ou modèle Whisper manquants, Ollama ou LM Studio arrêtés, modèle local absent, clé API Claude manquante. Il affiche aussi les erreurs en cours de route : serveur injoignable, moteur indisponible pendant une réplique ou une création, micro refusé, synthèse vocale du serveur en échec (la voix du navigateur prend le relais). Les mêmes problèmes s'affichent dans la console au démarrage. Chaque message se ferme d'un clic (×) ; un problème fermé ne revient pas avant la fermeture de l'onglet, sauf si son message change.

La barre du haut, la même sur toutes les pages, mène à l'accueil, à la **partie**, à la préparation de l'univers et aux **options**. La conversation en cours est gardée dans le navigateur : on la retrouve en revenant de l'accueil, des options ou de la préparation, et même après avoir rechargé la page ou relancé le serveur. Au rechargement, les fiches des PNJ sont relues sur le serveur : une fiche modifiée entre-temps en préparation est reprise (la conversation, les compagnons et les voix changées en partie sont gardés ; un PNJ supprimé de la banque reste tel qu'il était). Une sauvegarde illisible est effacée, avec un message.

Dans la partie, **Créer un PNJ** en invente un d'après son métier ; ou choisissez un PNJ de la banque et cliquez sur **Jouer**. Parlez-lui avec **Parler** (ou la barre d'espace, dans la partie), ou tapez votre question.

- **Vous jouez** (en haut de la colonne de gauche, seulement si l'univers a des [aventuriers](#aventuriers-et-jets-de-dés-facultatifs)) : choisissez votre personnage, ou restez « un voyageur anonyme ». Le choix est gardé dans ce navigateur : chaque joueur choisit le sien sur son appareil.
- **Jet** (avec un aventurier, option « Jets de dés ») : choisissez une caractéristique, une compétence ou une capacité, et éventuellement un dé bonus ou malus, puis **Lancer le dé**. Le résultat s'affiche dans la conversation et le PNJ en tient compte à sa prochaine réplique : dites ce que vous tentez (« Fais-moi confiance, je viens en ami »), avant ou après le jet.
- **Stop** (ou Échap) fait taire le PNJ ; il ne se souvient que de ce qu'il a eu le temps de dire.
- **Longueur des réponses** : **Courte** (une phrase), **Normale** (`phrases_max` de `config.toml`) ou **Détaillée**.
- **Exporter la conversation** l'enregistre dans un fichier texte lisible ; **Importer une conversation** la reprend là où elle s'était arrêtée (même lieu, mêmes PNJ). Un PNJ absent de la banque est recréé par le modèle d'après ce qu'il a dit.
- Sous la discussion : l'utilisation du contexte (barre de progression si sa limite est connue) et le cumul des tokens de la scène. Ollama utilise `[local] contexte` ; pour Claude, définissez `contexte` dans `[claude]` selon la fenêtre du modèle.
- **Modèle de l’IA** (en bas de la colonne de droite, en mode MJ, seulement si les dialogues passent par Ollama ou LM Studio) : la liste des modèles installés, sur le modèle en cours. Un autre choix s'applique aussitôt, sans relancer, et s'enregistre dans `config.toml` (`modele` de `[local]` ou de `[lmstudio]`, comme dans les options ; avec Ollama, il sert aussi à la création des PNJ si elle passe par Ollama). Avec LM Studio, « Modèle chargé dans LM Studio » reprend celui qui y est chargé. La liste est grisée pendant qu'un PNJ parle. Hors du PC du serveur, elle demande le mot de passe du MJ (gardé jusqu'à la fermeture de l'onglet) ; sans mot de passe défini, elle ne se change que depuis le PC.

**Mode MJ** : le bouton **MJ**, tout à droite de la barre du haut, ouvre le mode MJ ; un nouveau clic revient en mode joueur. Avec un mot de passe du MJ, il le demande (sur tous les appareils, le PC compris) ; sans mot de passe, il s'ouvre directement sur le PC du serveur et reste fermé aux autres appareils. Le mode est gardé jusqu'à la fermeture de l'onglet. En mode MJ seulement apparaissent l'onglet **Préparer l’univers**, les cartes « Charger un univers » et « Créer son univers » de l'accueil, le bouton **Nouvelle table**, la liste **Modèle de l’IA** de la partie et tous les réglages du serveur dans la page Options ; en mode joueur, l'accueil ne propose que de discuter avec un PNJ. C'est un confort d'affichage : le serveur garde ses propres protections (mot de passe du MJ pour toute modification).

La page **Options** a trois parties (rubriques à gauche, en haut sur téléphone) :

- **Cette partie** : les réglages de ce navigateur (chaque joueur a les siens, sans mot de passe), dans le tableau ci-dessous.
- **Le serveur** : en mode joueur, les moteurs utilisés en bref (« Informations ») ; en mode MJ, les réglages de `config.toml`, modifiables à chaud sans ouvrir le fichier (voir [Configuration](#configuration)).
- **État** : Ollama ou LM Studio (actif ou pas) et carte graphique ; en mode MJ, avec les moteurs, le modèle chargé et la mémoire vidéo. Une carte NVIDIA est lue par `nvidia-smi` (activité et mémoire vidéo) ; sinon, sous Linux, une carte AMD est lue par son pilote (activité et mémoire vidéo), et sous Windows, une carte AMD ou Intel est lue par les compteurs de performance de Windows (activité et mémoire vidéo, quelle que soit la langue du système ; la première mesure prend moins d'une seconde, les suivantes quelques millisecondes). Si la carte est mal reconnue, lancez `python scripts/diagnostic_gpu.py` (sous Windows, double-clic sur `scripts\diagnostic-gpu.bat`) : sans rien installer ni modifier, il écrit `diagnostic-gpu.txt` (sans nom de machine ni d'utilisateur), à joindre à votre signalement.

| Option de la partie | Effet |
|---|---|
| « Parler » interrompt le PNJ | Pendant qu'il parle, **Parler** lui coupe la parole et vous écoute aussitôt. Décochée : il faut attendre la fin ou cliquer sur Stop. |
| Jets de dés | Activée par défaut, utile seulement quand vous jouez un aventurier : affiche la ligne **Jet** sous la conversation. |
| Couper le PNJ dès que vous parlez | Désactivée par défaut. Le micro reste ouvert pendant que le PNJ parle : dès que vous parlez, il se tait et votre phrase devient la question. Prenez un casque : avec des haut-parleurs, la voix du PNJ peut le couper elle-même (surtout la voix de secours du navigateur). |
| Plusieurs PNJ dans la scène | Jusqu'à 3 PNJ par défaut (**Ajouter à la scène**) ; `pnj_max` dans `[dialogue]` (ou la page Options) change cette limite, de 1 à 6. Au-delà de 3, les petits modèles locaux suivent mal une scène chargée (réponses plus lentes, PNJ qui se confondent) : un message le rappelle. Répond le PNJ que vous nommez (nom ou métier), sinon le dernier à avoir parlé ; un PNJ à qui un autre pose une question lui répond. **Laissez-les discuter** fait répondre un autre PNJ. |
| Interventions spontanées | À plusieurs : un autre PNJ réagit parfois de lui-même (probabilité `intervention` dans `[dialogue]`). |
| Faire entrer un PNJ | À plusieurs : le modèle invente un nouveau venu d'après la conversation (« la fille de l'aubergiste »), ou au hasard si le champ est vide. |

## Préparer le scénario et les PNJ (pour jouer sans réseau)

Ouvrez **http://localhost:5000/creation.html** (« Préparer l'univers » dans la barre du haut, ou « Créer son univers » sur l'accueil). La création passe par le moteur choisi dans `[moteurs] creation` (`"local"` par défaut, sur ce PC ; `"claude"` demande le réseau et une clé API) : si c'est Claude, faites-la avant de partir.

La page a cinq onglets : **Scénario**, **Lieux**, **PNJ**, **Aventuriers** (avec le nombre de lieux, de PNJ et d'aventuriers) et **Apparence**. Rien n'est perdu en passant de l'un à l'autre ; un point rouge signale un onglet dont les modifications ne sont pas enregistrées.

1. **Scénario** :
   - **Univers** : lieux, factions, personnages connus, événements. Connu de tous les PNJ, il est aussi transmis pendant les dialogues.
   - **Notes du MJ** : l'intrigue et ses secrets. Elles servent seulement à créer des PNJ cohérents et ne sont jamais transmises pendant les dialogues, pour qu'un PNJ ne révèle pas ce qu'il n'est pas censé savoir.
   - **Partager l'univers** : export et import (voir plus bas).
2. **Lieux** : voir plus bas.
3. **PNJ** : la banque à gauche (groupée par lieu), et à droite :
   - **Demander un PNJ au modèle** : métier, nom, genre (tous facultatifs) et son rôle dans le scénario. Claude propose une fiche qui ne cite que des noms présents dans le scénario ou vos consignes.
   - **La fiche**, par rubriques (identité, caractère, rôle dans le scénario, voix) : relisez-la, ajustez-la, écoutez sa voix (choisissez-en une autre si elle ne convient pas), puis **enregistrez-la dans la banque**. Cliquez sur un PNJ de la banque pour le modifier, sur ✕ pour le supprimer ; **Nouveau PNJ** repart d'une fiche vierge.

4. **Aventuriers** : les personnages des joueurs, facultatifs (voir plus bas).

Sur la page de jeu, choisissez un PNJ dans la banque et cliquez sur **Jouer** (voir [Jouer](#jouer)).

### Aventuriers et jets de dés (facultatifs)

Sans aventurier, rien ne change : le joueur est « le voyageur », et on peut discuter avec un PNJ au hasard dès l'accueil. L'onglet **Aventuriers** de la page de préparation décrit les personnages des joueurs :

- **Nom**, **classe, profil, peuple** (texte libre, ex. « paladin humain »), **genre** et **apparence** : le PNJ voit l'apparence et l'allure, et parle de « la voyageuse » pour une aventurière. Il ne connaît le nom qu'une fois que l'aventurier s'est présenté. Un **portrait** se génère comme celui d'un PNJ (si un moteur de portraits est configuré).
- **Système de jeu** (facultatif) :
  - **Donjons & Dragons (5e édition)** : les six caractéristiques (scores, modificateur affiché à côté), le niveau (bonus de maîtrise) et les dix-huit compétences, chacune sans maîtrise, avec maîtrise ou avec expertise (maîtrise doublée).
  - **Chroniques Oubliées Fantasy (2e édition)** : les sept caractéristiques (Agilité, Constitution, Force, Perception, Charisme, Intelligence, Volonté), dont la valeur est le bonus au d20 ; une caractéristique **supérieure** donne un dé bonus. Les **capacités** de vos voies (ex. « Baratin », Charisme, +5) deviennent des jets à part.

Le PNJ ne voit jamais de chiffres : seulement ce qui se remarque (« d'une force impressionnante », « d'un charisme saisissant ») et les talents sociaux marquants (« doué en persuasion », « remarquable en intimidation », « piètre en tromperie »), dont il tient compte selon son caractère.

En partie, le jet de dé est un d20 plus le bonus calculé par le serveur ; avec un dé bonus (avantage) on lance deux d20 et on garde le meilleur, avec un dé malus (désavantage) le pire. Le PNJ reçoit seulement une appréciation : réussite critique (20 naturel), excellent (20 et plus), bon (15 à 19), moyen (10 à 14), mauvais (5 à 9), très mauvais, ou échec critique (1 naturel). Le chiffre et le détail du dé s'affichent dans la conversation.

Les aventuriers font partie de l'univers : ils sont exportés avec lui, et les créer ou les modifier depuis un autre appareil demande le mot de passe du MJ, comme le reste de la préparation.

### Lieux

Dans la page de préparation, l'onglet **Lieux** décrit les endroits du scénario (auberge, forge, porte nord…), un
par carte : un nom, une **description** (lue par le narrateur quand on y arrive, et connue de tous les PNJ) et des
**notes du MJ** (secrets du lieu : elles servent seulement à créer des PNJ cohérents, jamais pendant les dialogues).
Chaque carte liste les PNJ qui y vivent ; **Créer un PNJ ici** ouvre la demande au modèle avec ce lieu.
Chaque PNJ peut avoir un **lieu habituel**, choisi dans sa fiche ou dans la demande de création.

En jeu, le menu **Lieu** indique où se passe la scène. Les PNJ qui s'y trouvent apparaissent dessous :
**Aborder** les fait entrer dans la scène. Pour changer de lieu, choisissez-le dans le menu, ou dites-le
(« allons à la forge ») : la page propose d'y aller. Les PNJ de la scène restent sur place, sauf ceux dont la
case « Vous accompagne » est cochée ; on les retrouve là où on les a laissés. Chaque PNJ sait où il se trouve
et connaît les lieux du scénario.

Tout est stocké dans `pnj/` : `_scenario.json` pour le scénario (univers, notes du MJ, thème et style de portrait choisis), `_lieux.json` pour les lieux, `_styles.json` pour les thèmes et styles créés ou modifiés pour l'univers, puis un fichier JSON par PNJ (et son portrait) et un par aventurier (`_aventurier-<id>.json`, et son portrait), lisibles et modifiables à la main.

### Apparence : thèmes et styles de portrait

L'onglet **Apparence** de la page de préparation règle l'allure de l'univers :

- **Thème graphique** : les couleurs de toutes les pages pour tous les joueurs. Cinq thèmes prédéfinis (Vert-de-gris, Parchemin, Sylve, Givre, Donjon), en clair ou en sombre selon le réglage de chaque appareil. Un clic choisit un thème (enregistré aussitôt). **Modifier** ouvre l'éditeur : nom, résumé, « selon l'appareil » (une palette claire et une sombre) ou toujours sombre / toujours clair, et les neuf couleurs de chaque palette (fond, cartes, texte, texte secondaire, traits, couleur principale, couleur d'appoint, sceau « Parler » et son texte). L'aperçu se fait en direct sur toute la page, et une alerte signale un texte peu lisible (contraste inférieur à 4,5, ou à 3 pour l'anneau de focus). **Nouveau thème** part du thème choisi.
- **Style des portraits** (si un moteur de portraits est configuré) : voir [Portraits des PNJ](#portraits-des-pnj-facultatif). **Modifier** change le nom, le résumé et la description anglaise envoyée au générateur ; **Nouveau style** en crée un (ex. aquarelle, gravure).

Un thème ou un style prédéfini modifié peut être rétabli ; un thème ou un style créé peut être supprimé. Les thèmes et styles modifiés ou créés appartiennent à l'univers : ils partent dans le zip exporté et sont effacés par « Nouvelle table ».

### Partager un univers

Dans l'onglet Scénario de la page de préparation, **Exporter l'univers** télécharge un zip (scénario, thème, lieux, PNJ de la banque et aventuriers). **Importer un zip** ou **Importer un dossier** (le même, décompressé) le recharge, ici ou sur un autre PC ; l'accueil fait de même avec « Charger un univers » (si une conversation est en cours, il demande s'il faut l'effacer ; « Annuler » la garde). L'import remplace l'univers, les lieux et les PNJ en place (exportez-les d'abord pour les garder), sauf si « Garder les PNJ actuels » est cochée : les PNJ importés s'ajoutent alors à la banque. L'import écrit d'abord les nouveaux fichiers et ne supprime les anciens PNJ qu'ensuite : une erreur de disque ne laisse pas la banque à moitié vide.

### Univers d'exemple : Pré-Novice

Pour essayer sans rien préparer, l'accueil propose **Exemple : Pré-Novice**, un univers comique prêt à jouer : une ville d'aventuriers débutants fauchés, Lyse, la déesse du Feu que personne ne croit (ses miracles servent surtout à nettoyer les fours, d'où leur nom de pyro-Lyse), et un général du Roi Démon qui voudrait surtout dormir. Il comprend 3 lieux (la guilde, le temple, le fort de la colline) et 5 PNJ, sans voix enregistrée : chaque PNJ reçoit une voix de son genre, toujours la même, selon le moteur de voix de la machine. Les notes du MJ, dans la page de préparation, donnent l'intrigue et ses solutions.

Les exemples sont dans [`src/pnj_parlant/exemples/`](src/pnj_parlant/exemples/), un dossier par univers au format de `pnj/`, plus un `_infos.json` (nom et résumé affichés sur l'accueil).

Pour remplir la banque en lot (le scénario est pris en compte) :

```bash
pnj-banque 20                       # 20 PNJ aux métiers tirés au sort
pnj-banque 5 --metier "aubergiste"  # 5 aubergistes
```

Si la voix d'un PNJ n'existe pas sur la machine qui l'ouvre, ou vient d'un autre moteur de voix, une autre voix du même genre est choisie, toujours la même pour ce PNJ.

## Modèle local pour les dialogues (sans réseau)

Les répliques des PNJ peuvent venir d'un modèle qui tourne sur le PC, servi par [Ollama](https://ollama.com) (dans un conteneur Docker, ou l'application Windows) ou par [LM Studio](https://lmstudio.ai). Le choix se fait dans la section `[moteurs]` de `config.toml` (ou la page Options), séparément pour la création (`creation`) et pour les dialogues (`dialogue`) : `"claude"`, `"local"` (Ollama) ou `"lmstudio"`.

**LM Studio** (sans Docker) : chargez un modèle dans LM Studio, démarrez son serveur local (onglet Developer > Start Server, ou `lms server start`), puis mettez `dialogue = "lmstudio"`. Section `[lmstudio]` : `url` (par défaut `http://localhost:1234`), `modele` (vide = le modèle chargé dans LM Studio), `reflexion = false` (bien plus rapide avec Qwen 3), `temperature`, `delai_max`, et `max_tokens` dans `[lmstudio.generation]` et `[lmstudio.dialogue]`. La taille du contexte affichée sous la discussion est celle du modèle chargé.

La suite de cette section concerne Ollama.

**Installation, une fois, avec le réseau** (PC avec carte NVIDIA) :

1. Installez Docker, le plugin `docker compose` et le [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html), qui donne au conteneur l'accès à la carte graphique. Sous Ubuntu :

   ```bash
   sudo ubuntu-drivers install && sudo reboot   # pilote NVIDIA (Docker ne sait pas utiliser le pilote libre « nouveau »)
   nvidia-smi                                   # après le redémarrage : doit afficher la carte
   sudo nvidia-ctk runtime configure --runtime=docker && sudo systemctl restart docker
   ```
2. Démarrez Ollama et téléchargez le modèle (environ 5 Go) :

   ```bash
   docker compose up -d
   docker compose exec ollama ollama pull qwen3:8b
   ```
3. Vérifiez que le modèle utilise bien la carte graphique : `docker compose exec ollama ollama ps` doit afficher `100% GPU` après une première réplique.

Le conteneur redémarre ensuite avec le PC. `docker compose down` l'arrête ; `docker compose down -v` supprime aussi les modèles téléchargés.

**Petite carte graphique (4 Go, ex. NVIDIA T400)** : `qwen3:8b` ne tient pas. Réglages testés pour que le modèle tourne à 100 % sur le GPU (environ 21 tokens/s, une réplique en 3 à 5 s) :

- Modèle `qwen3:4b-instruct` (2,5 Go) : `docker compose exec ollama ollama pull qwen3:4b-instruct`, puis `modele = "qwen3:4b-instruct"` dans `[local]`. Évitez le tag `qwen3:4b` tout court : il réfléchit toujours, même avec `reflexion = false`, et lit son raisonnement à voix haute.
- `contexte = 2048` dans `[local]`. Ça suffit : une création de PNJ demande au plus environ 1900 tokens, un dialogue avec 12 messages d'historique environ 1200. Un long univers de scénario s'ajoute à chaque requête : passez alors à 3072, au prix d'environ 10 % du modèle sur le processeur.
- La *flash attention* et la mémoire de conversation compressée (`OLLAMA_FLASH_ATTENTION`, `OLLAMA_KV_CACHE_TYPE`) sont déjà réglées dans [docker-compose.yml](docker-compose.yml).
- Le bureau Linux occupe environ 700 Mo de mémoire vidéo. Si l'écran du PC ne sert pas (accès en SSH), coupez-le avec [scripts/ecran.sh](scripts/ecran.sh) :

  ```bash
  ./scripts/ecran.sh couper                 # jusqu'au prochain redémarrage
  ./scripts/ecran.sh couper --permanent     # le PC démarrera aussi sans écran graphique
  ./scripts/ecran.sh rallumer [--permanent] # inverse
  ./scripts/ecran.sh etat                   # mémoire vidéo utilisée, et répartition CPU/GPU du modèle
  ```

  Sans cela, une partie du modèle reste sur le processeur et les répliques sont plus lentes (14 tokens/s mesurés avec l'écran allumé, 21 sans).

**Changer de modèle** : téléchargez-le (`ollama pull`), puis choisissez-le dans la liste **Modèle de l’IA** de la partie (ou changez `modele` dans la section `[local]`). Avec 12 Go de mémoire vidéo, `qwen3:8b`, `gemma3:12b` et `mistral-nemo` tiennent sans problème. Comparez-les sur les mêmes PNJ : la qualité du français varie d'un modèle à l'autre.

**Avant de partir sans réseau**, vérifiez que tout est sur le PC : l'image Docker et le modèle (`docker compose exec ollama ollama list`), les voix (lancez l'application une fois avec le réseau pour Pocket TTS ; `voices/` pour Piper), et la banque de PNJ dans `pnj/`.

## Synthèse vocale

Trois moteurs, au choix dans la section `[voix]` de `config.toml` (`moteur = ...`) :

| Moteur | Où | Qualité en français | Matériel | Voix |
|---|---|---|---|---|
| `pocket` ([Pocket TTS](https://github.com/kyutai-labs/pocket-tts), Kyutai) | local, sans réseau | naturelle | processeur d'un PC ; une phrase prend 1 à 3 s | 22 (12 féminines, 10 masculines) |
| `piper` ([Piper](https://github.com/OHF-Voice/piper1-gpl)) | local, sans réseau | correcte, un peu mécanique | très léger, le plus rapide sur un petit processeur | celles téléchargées dans `voices/` |
| `edge` ([edge-tts](https://github.com/rany2/edge-tts)) | serveurs de Microsoft | la plus naturelle | aucun, mais **réseau obligatoire** | 8 (France, Belgique, Suisse) |

- **Pocket TTS** télécharge son modèle (environ 250 Mo) et ses voix au premier lancement : lancez l'application une fois avec le réseau, et attendez que la console n'affiche plus rien. Une voix qui n'a pas pu être téléchargée est signalée dans la console et n'est pas attribuée. Le débit du PNJ (`lent`, `rapide`) n'est pas appliqué, ni le timbre.
- **Edge** applique le débit et le timbre du PNJ. Sans réseau, c'est la voix du navigateur qui prend le relais. Le service est gratuit mais non officiel : Microsoft peut le changer ou le couper.
- Les genres des voix Pocket et Edge sont fixés dans [voix.py](src/pnj_parlant/voix.py) ; on peut les remplacer dans `config.toml` (voir les commentaires de `config.toml.example`).
- La page de préparation permet d'essayer un autre moteur sans toucher à `config.toml` : le changement vaut pour tout le serveur, jusqu'à son redémarrage.

Les répliques sont lues phrase par phrase, une phrase étant regroupée avec la suivante tant qu'elle fait moins de 40 caractères (« Ah ! »), pour éviter des blancs entre deux sons trop courts.

## Reconnaissance vocale locale

Avec `moteur = "local"` dans la section `[reconnaissance]` de `config.toml`, votre voix est transcrite sur la machine par [faster-whisper](https://github.com/SYSTRAN/faster-whisper) : rien ne part sur internet. Avec `moteur = "navigateur"`, ou si le modèle n'est pas téléchargé, la page utilise la Web Speech API de Chrome ou Edge, qui envoie l'audio à Google ou Microsoft et ne marche donc pas sans réseau.

Le modèle se télécharge une fois, avec le réseau, dans `modeles-stt/` :

```bash
python -c "from faster_whisper import download_model; download_model('small', 'modeles-stt/small')"
```

Pour un autre modèle, remplacez `small` aux deux endroits de la commande et dans `modele`. Sur le processeur d'un PC récent, `small` transcrit une phrase en 1 à 3 secondes ; `base` est deux à trois fois plus rapide mais se trompe plus souvent, ce qui convient mieux à un PC peu puissant. Avec une carte NVIDIA, `appareil = "cuda"` permet `medium` ou `large-v3-turbo`, à condition d'installer CUDA 12 et cuDNN 9 (paquets pip `nvidia-cublas-cu12` et `nvidia-cudnn-cu12`) ; le préchargement de `stt.py` ne couvre que les `.so` de Linux : sous Windows, gardez `appareil = "cpu"` sauf si `cuda` fonctionne chez vous.

## Portraits des PNJ (facultatif)

Chaque PNJ de la banque peut avoir un portrait, généré dans la page de préparation (onglet PNJ, bouton **Générer le portrait** à côté de son identité ; **Refaire** en tire un autre). Il s'affiche dans la fiche du PNJ pendant la partie et en vignette dans la banque. Le portrait part de la fiche telle qu'elle est à l'écran : modifiez l'apparence, puis refaites-le. Le modèle de création (Claude ou Ollama) traduit l'apparence en une courte description anglaise, que les générateurs d'images comprennent mieux.

Avec le moteur local, le bouton **Super** à côté de **Générer le portrait** donne une image plus détaillée : elle est faite comme d'habitude, agrandie une fois et demie, puis retravaillée par le même modèle (img2img : visage, cheveux et vêtements plus fins). C'est deux à trois fois plus long, sans mémoire vidéo de plus. Réglages dans `[portraits.local]` : `super_agrandir` (1,5 ; jusqu'à 2) et `super_force` (0,35 : part de l'image refaite ; plus haut, l'image s'éloigne de la première).

Le **style des portraits** se choisit par univers, dans l'onglet Apparence (carte visible quand un moteur de portraits est configuré) : **Peinture fantasy** (par défaut), **Manga** (animé japonais), **JDR années 80** (encre noir et blanc des premiers livres de jeu de rôle), **Photo** (réaliste) ou **Fait main** (crayon sur papier), ou un style créé pour l'univers (voir [Apparence](#apparence--thèmes-et-styles-de-portrait)). Il est enregistré dès le choix et voyage avec l'univers ; les portraits déjà faits ne changent pas, refaites-les. Sans choix, c'est `style` de `[portraits]` qui s'applique (en anglais).

Les portraits sont rangés à côté des fiches (`pnj/<id>.png`) et partent avec l'univers exporté. La partie n'en génère jamais : elle reste jouable sans réseau. Section `[portraits]` de `config.toml` :

| `moteur` | Comment | Réseau | Vitesse |
|---|---|---|---|
| `"aucun"` (défaut) | pas de portraits | — | — |
| `"local"` | Stable Diffusion sur le PC : [SD-Turbo](https://huggingface.co/stabilityai/sd-turbo) par défaut (licence non commerciale : usage personnel), ou un modèle SDXL, bien plus beau (voir ci-dessous) | seulement pour télécharger le modèle (~2,5 Go pour SD-Turbo, ~7 Go pour SDXL) au premier portrait | SD-Turbo : quelques secondes sur carte NVIDIA, 20 s à 1 min au processeur ; SDXL : 10 à 20 s sur une RTX 3080, ~130 s sur une RX 6600 XT avec ROCm et délestage |
| `"en_ligne"` | [Pollinations](https://pollinations.ai), gratuit et sans clé ; la description du PNJ est envoyée à ce service, et l'image porte un petit filigrane | à chaque portrait | 5 à 15 s ; l'accès gratuit limite à une image toutes les 45 s environ : l'application attend puis réessaie (jusqu'à une minute) |

Le moteur local demande l'option `portraits` (diffusers ; PyTorch vient déjà avec la synthèse vocale) :

```bash
uv sync --extra tout --extra portraits
```

**Windows et carte NVIDIA** : PyPI ne fournit sous Windows que PyTorch pour processeur (`torch ... +cpu`) : avec `appareil = "auto"`, les portraits se font alors au processeur, même avec une carte NVIDIA. Pour utiliser la carte, remplacez PyTorch par une roue CUDA, après l'installation : `uv pip install --reinstall torch --index-url https://download.pytorch.org/whl/cu128` (sans uv : `.venv\Scripts\python.exe -m pip install --force-reinstall torch --index-url https://download.pytorch.org/whl/cu128`), puis vérifiez avec `.venv\Scripts\python.exe -c "import torch; print(torch.cuda.is_available())"` (`True` attendu). Un `uv sync` ultérieur remet la version processeur : refaites alors la commande. Le projet ne change pas la source des paquets (`uv.lock` reste celui de PyPI). Sous Linux, la roue de PyPI contient déjà CUDA.

**Windows et carte AMD (ROCm)** : l'installation PyPI standard utilise aussi PyTorch pour processeur. Une RX 6600 XT a été testée avec la roue AMD ROCm 10.0.0 ; la [procédure pas à pas](docs/installation-windows.md#portraits-locaux-sur-une-carte-amd-facultatif) remplace PyTorch CPU dans `.venv`. Elle demande Windows 11, Python 3.13 et un pilote AMD récent. Le test a produit un portrait SDXL en 1024 px et 28 étapes en environ 130 s avec `delester = true`. Les autres cartes AMD et versions de pilote ne sont pas toutes vérifiées. Comme pour la roue CUDA, `uv sync` remettra PyTorch CPU : réappliquez ensuite la roue ROCm.

**Modèles SDXL** (Stable Diffusion XL de base, ou ses dérivés : [Juggernaut XL](https://huggingface.co/RunDiffusion/Juggernaut-XL-v9), [RealVisXL](https://huggingface.co/SG161222/RealVisXL_V5.0)…) : des portraits en 1024 px bien plus détaillés, pour ~8 Go de mémoire vidéo. Mettez le nom Hugging Face du modèle dans `modele` de `[portraits.local]` (ou dans la page Options), ou le chemin d'un fichier `.safetensors` téléchargé (Civitai…) ; vérifiez la licence de chacun. La **famille** du modèle (`famille`, `"auto"` par défaut : turbo si « turbo » ou « lightning » est dans le nom, SDXL sinon) choisit les réglages par défaut :

| Famille | Étapes | Guidance | Taille | Negative prompt |
|---|---|---|---|---|
| `turbo` (SD-Turbo, SDXL-Turbo) | 2 (`etapes`, 1 à 4) | 0 (sans guidance) | 512 px | sans effet |
| `sdxl` | 28 | 6 | 1024 px | flou, texte, filigrane, cadre, vêtements modernes… (pas de terme d'anatomie : il transformait les squelettes et autres créatures en humains) |

Chaque valeur se remplace dans `[portraits.local.sdxl]` (ou `[portraits.local.turbo]`) : `etapes`, `guidance`, `taille`, `negatif` ; les étapes et la guidance de SDXL sont aussi dans la page Options. Un modèle dont le dépôt n'a pas de fichiers en 16 bits est chargé tel quel. Pour SDXL, le décodeur d'images est remplacé par [sdxl-vae-fp16-fix](https://huggingface.co/madebyollin/sdxl-vae-fp16-fix) (335 Mo, téléchargé avec le modèle) : celui d'origine doit calculer en 32 bits et ne tient plus dans 10 Go de mémoire vidéo au décodage d'une image de 1024 px ; `vae = "aucun"` garde celui du modèle. Mesuré sur une RTX 3080 (10 Go) avec Juggernaut XL : 8,6 s par portrait (18 s avec le chargement), 9 Go de mémoire vidéo au plus.

**Mémoire vidéo** : dialogue et portraits ne servent pas en même temps (les portraits se font pendant la préparation). Avant chaque portrait calculé sur la carte graphique, le serveur décharge donc les modèles chargés dans Ollama (`liberer_ollama = true` ; le prochain dialogue les recharge), une fois la description anglaise écrite. Le modèle d'images reste chargé entre deux portraits, puis rend sa mémoire après 10 minutes sans portrait (`liberer_apres`, en minutes ; 0 = jamais), dès qu'un réglage des portraits change, ou dès la première réplique d'un PNJ avec un modèle de dialogue local (Ollama ou LM Studio). Avant chaque appel au modèle de langage (réplique, création d'un PNJ, description d'un portrait), le modèle d'images quitte la carte pour la mémoire vive, où il reste chargé : le portrait suivant le remet sur la carte en une à deux secondes. Si le modèle de langage n'a quand même pas pu décrire un portrait, la page le signale sous l'image : le portrait est alors tiré de la fiche brute, en français, moins bien compris du générateur (refaites-le). Sur une carte de 4 à 6 Go, `delester = true` garde le modèle en mémoire vive et le fait passer sur la carte par morceaux (plus lent). LM Studio n'est pas déchargé : faites-le depuis LM Studio si la place manque.

Ollama ne génère pas d'images sous Windows ni sous Linux (sa génération d'images expérimentale était réservée à macOS, puis a été retirée). Avec SD-Turbo sur une petite carte (4 Go), vous pouvez aussi mettre `appareil = "cpu"` dans `[portraits.local]`.

## Configuration

Tous les réglages sont dans [`config.toml`](config.toml) : clé API, modèle, `max_tokens` et effort pour la génération et le dialogue, taille de l'historique, moteur et voix de synthèse, reconnaissance vocale, portraits, hôte, port et HTTPS. Un réglage absent du fichier prend sa valeur par défaut (celle de `config.toml.example`) ; `delai_max` dans `[claude]` borne l'attente d'une réponse de Claude (60 s). Après une modification à la main, relancez `pnj-parlant`. Par défaut, le serveur lit `config.toml` dans le dossier courant ; la variable d'environnement `PNJ_CONFIG` (ou `--config chemin`) désigne un autre fichier, les dossiers (`pnj/`, `certs/`…) étant alors relatifs à celui-ci.

Réglages que la page Options ne montre pas : `garder_en_memoire` (`[local]`, durée pendant laquelle Ollama garde le modèle chargé, `"2h"`), `delai_max` (`[local]`, `[lmstudio]` et `[claude]` : secondes d'attente d'une réponse), `precision` et `beam_size` (`[reconnaissance]` : calcul de Whisper, `int8` ou `float16`, et largeur de recherche, 5 par défaut ; 1 va plus vite) et `url` dans `[portraits.en_ligne]` (adresse du service d'images, Pollinations par défaut).

**Depuis la page Options** (partie « Le serveur »), les réglages utiles se changent sans ouvrir le fichier : moteurs de langage, Claude (clé, modèle, effort), Ollama et LM Studio (adresse, modèle, mode réflexion, contexte, température), dialogue (historique, PNJ en scène, phrases par réplique, interventions), voix, reconnaissance vocale, portraits, HTTPS, port et mot de passe du MJ. Les modifications s'accumulent jusqu'à **Enregistrer** : le serveur les vérifie, les écrit dans `config.toml` en gardant vos commentaires et votre mise en forme, et les applique aussitôt, sans redémarrage (sauf le port et HTTPS, signalés « au redémarrage »). La clé API et le mot de passe ne sont jamais renvoyés au navigateur. Le reste (genres des voix Piper, dossiers, `max_tokens`…) se règle dans le fichier.

Ces réglages ne s'affichent qu'en **mode MJ** (bouton **MJ** de la barre du haut) et sont protégés par le **mot de passe du MJ** (`mot_de_passe_mj` dans `[serveur]`, ou la page Options) : avec un mot de passe, il est demandé sur tous les appareils (en ouvrant le mode MJ, gardé le temps de l'onglet ; **Verrouiller** revient en mode joueur) ; sans mot de passe, seul le PC du serveur peut ouvrir le mode MJ et les modifier. Le même mot de passe protège l'univers depuis les autres appareils (voir [Accès depuis une autre machine](#accès-depuis-une-autre-machine-ex-le-téléphone-dun-joueur)). Le mot de passe est rangé en clair dans `config.toml` : c'est une protection pour la table de jeu, pas un coffre-fort.

Le serveur refuse les requêtes trop volumineuses (413) : 60 Mo pour un import d'univers (500 fichiers au plus, zip décompressés compris), 5 Mo pour un enregistrement du micro, 2 Mo pour le reste.

`config.toml` est propre à chaque machine et ignoré par git (il contient la clé API). Le dépôt fournit le modèle [`config.toml.example`](config.toml.example) : copiez-le, puis renseignez `cle_api` (section `[claude]`) seulement si vous choisissez Claude pour la création ou le dialogue. Si elle est vide, l'application lit la variable d'environnement `ANTHROPIC_API_KEY`. Pensez à reporter dans le modèle tout nouveau réglage.

## Organisation du code et tests

L'application est un paquet Python, `pnj_parlant`, installé par `uv sync --extra tout` ou `pip install -e ".[tout]"` (mode éditable :
les modifications du code sont prises en compte sans réinstaller). Les commandes `pnj-parlant` et `pnj-banque`
cherchent `config.toml` dans le dossier courant ; `--config chemin/vers/config.toml` en désigne un autre.
Les dossiers `pnj/`, `voices/`, `modeles-stt/` et `certs/` sont pris à côté de `config.toml`.

```
pyproject.toml              paquet, dépendances (options : voix, stt, tout, portraits, dev) bornées par version majeure, commandes
LICENSE                     GNU GPL 3.0 ou ultérieure
src/pnj_parlant/
  serveur.py                application Flask : contexte (moteurs, banque, réglages à chaud), plafonds de taille, lancement
  routes/                   API, un Blueprint par domaine : options (config, état, réglages), univers (scénario, lieux,
                            import/export), pnj (banque), portraits, aventuriers, voix (synthèse, reconnaissance),
                            dialogue ; acces.py (mot de passe du MJ, @mj), entrees.py (corps JSON, erreurs, tailles)
  aventuriers.py            personnages des joueurs : systèmes de jeu (D&D 5e, COF 2e), fiche, bonus des jets,
                            ce qu'en perçoit le PNJ
  config.py                 lecture de config.toml (et son chemin, pour la page Options)
  dependances.py            dépendances manquantes dans .venv (lancer.bat)
  fiches.py                 création des fiches de PNJ
  dialogue.py               consignes du PNJ, mise en scène de la conversation à un ou plusieurs PNJ
  texte.py                  nettoyage du texte, nombres en lettres, découpage en phrases
  moteurs.py                modèles de langage : Claude, Ollama ou LM Studio
  reglages.py               réglages modifiables dans la page Options (catalogue, validation, écriture de config.toml)
  voix.py                   synthèse vocale (Pocket TTS, Piper, Edge) et attribution des voix
  stt.py                    reconnaissance vocale (faster-whisper)
  portraits.py              portraits des PNJ : Stable Diffusion local (SD-Turbo ou SDXL) ou Pollinations (en ligne)
  banque.py                 banque de PNJ et scénario (fichiers JSON)
  systeme.py                état de la carte graphique et d'Ollama
  generer.py                remplissage de la banque en lot (pnj-banque)
  static/                   pages web : index.html (accueil, partie, options), creation.html, style.css ;
                            js/ : jeu.js, options.js, creation.js (relient chaque page à la logique), modules testés
                            sans navigateur (scene.js, partie.js, tours.js, controles.js, micro.js, fiche.js,
                            apparence.js, univers.js, aventurier.js, api.js, bandeau.js), tete.js (thème posé avant
                            l'affichage) ;
                            fonts/ : Alegreya Sans et IM Fell English (SIL OFL 1.1, texte dans fonts/OFL.txt)
  exemples/                 univers d'exemple proposés sur l'accueil
tests/                      tests Python (pytest) et tests/js/ (Node)
docs/                       installation-windows.md : guide pas à pas Windows
scripts/ecran.sh            libère la mémoire vidéo sous Linux
scripts/diagnostic_gpu.py   rapport sur la carte graphique (diagnostic-gpu.bat sous Windows)
lancer.bat                  lanceur Windows (double-clic)
```

Les tests n'ont besoin ni de réseau, ni de modèle, ni de carte graphique : de faux moteurs remplacent
le modèle de langage, la synthèse et la reconnaissance vocales et le générateur de portraits (voir `tests/faux.py`, importé par les tests avec `from faux import ...`).
La couverture des modules Python est d'environ 97 %.

```bash
uv sync --extra tout --extra dev   # ou : pip install -e ".[dev]"
pytest --cov                # tests Python, avec couverture
ruff check .                # style et erreurs courantes (config dans pyproject.toml)
npm test                    # modules de static/js/ : node --test "tests/js/*.test.mjs" (Node 22 ou plus récent, comme la CI)
python tests/e2e/lancer.py  # parcours complet dans Edge ou Chrome sans écran (lieux, compagnons, import, interruption, accueil, reprise)
                            # ports : PNJ_E2E_PORT_SERVEUR (5917), PNJ_E2E_PORT_OLLAMA (5918), PNJ_E2E_PORT_DEVTOOLS (9333)
```

## Licence

PNJ parlants est distribué sous licence **GNU GPL 3.0 ou ultérieure** (fichier [`LICENSE`](LICENSE)), en cohérence avec Piper, moteur de voix facultatif sous GPL. Les polices de `static/fonts/` restent sous SIL Open Font License 1.1 ([`OFL.txt`](src/pnj_parlant/static/fonts/OFL.txt)). Les modèles de portraits (SD-Turbo, SDXL et ses dérivés), les voix et les modèles de langage gardent chacun leur propre licence.

## Pistes pour la suite

- Contexte de monde plus riche (ville, rumeurs du jour), et inventaire et prix fixes pour les marchands.
- Mesurer la latence et la charge sur le PC de référence.
