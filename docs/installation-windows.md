# Installer les PNJ parlants sur Windows

Ce guide installe l'application sur un PC Windows 10 ou 11 équipé d'une carte graphique NVIDIA ou AMD, pour jouer **sans réseau** une fois l'installation faite.

Comptez environ une heure, avec une bonne connexion : il faut télécharger environ 10 Go (Docker, le modèle local, les voix).

Ce qui sera installé :

| Élément | Rôle |
|---|---|
| uv (et Python, qu'il installe lui-même) | fait tourner l'application (le serveur, les voix, la reconnaissance vocale) |
| Ollama | sert le modèle de langage qui fait parler les PNJ |
| Docker Desktop (carte NVIDIA seulement) | fait tourner Ollama dans un conteneur, sans rien installer d'autre sur la machine |

Sous Windows, Docker ne sait pas utiliser une carte AMD : avec une carte AMD, Ollama s'installe directement sur le PC, sans Docker. Pour connaître votre carte : Gestionnaire des tâches > Performance > GPU.

Toutes les commandes se tapent dans **PowerShell** : menu Démarrer, tapez « PowerShell », puis Entrée.

---

## 1. uv (gestionnaire Python)

[uv](https://docs.astral.sh/uv/) installe Python 3.13 et les dépendances de l'application, bien plus vite que `pip`.

1. Installez uv :

   ```powershell
   winget install astral-sh.uv
   ```

   Sans `winget` : `powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"`.
2. Fermez PowerShell, rouvrez-le, puis vérifiez :

   ```powershell
   uv --version
   ```

Sans uv, installez Python 3.13 (`winget install Python.Python.3.13`, ou [python.org](https://www.python.org/downloads/windows/) en cochant **« Add python.exe to PATH »**) : `lancer.bat` passera alors par `pip`, plus lentement.

## 2. L'application

1. Copiez le dossier du projet sur le PC, par exemple dans `C:\PNJ`.
2. Placez-vous dedans et créez l'environnement Python (`lancer.bat` le fait aussi s'il n'existe pas ; un `.venv` existant n'est jamais modifié, le lanceur signale seulement les dépendances manquantes) :

   ```powershell
   cd C:\PNJ
   uv sync --extra tout
   .venv\Scripts\Activate.ps1
   ```

   Sans uv : `py -3.13 -m venv .venv`, `.venv\Scripts\Activate.ps1`, puis `pip install -e ".[tout]"`.

   Si PowerShell refuse d'exécuter `Activate.ps1` (« l'exécution de scripts est désactivée »), autorisez les scripts pour votre compte, puis recommencez :

   ```powershell
   Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
   ```

   Si l'installation des voix (`piper-tts`, `pocket-tts`) échoue, installez le reste avec `uv sync --extra stt` : l'application fonctionnera avec la voix du navigateur.
3. Si vous choisissez les voix Piper (voir l'étape 3), téléchargez-les :

   ```powershell
   mkdir voices
   cd voices
   python -m piper.download_voices fr_FR-siwis-medium fr_FR-tom-medium fr_FR-upmc-medium fr_FR-mls-medium
   cd ..
   ```
4. Téléchargez le modèle de reconnaissance vocale (environ 500 Mo), qui comprend ce que vous dites au micro sans passer par internet :

   ```powershell
   python -c "from faster_whisper import download_model; download_model('small', 'modeles-stt/small')"
   ```

## 3. La configuration

1. Créez votre fichier de configuration à partir du modèle :

   ```powershell
   copy config.toml.example config.toml
   notepad config.toml
   ```
2. Dans le Bloc-notes :
   - `cle_api` (section `[claude]`) : votre clé API Anthropic, entre guillemets. Elle ne sert que si vous choisissez Claude (`creation` ou `dialogue` = `"claude"` dans `[moteurs]`) ; vous pouvez la laisser vide avec le modèle local.
   - `creation` et `dialogue` (section `[moteurs]`) : `"local"` par défaut, les PNJ sont créés et parlent avec le modèle local, sans réseau ; `"claude"` passe par l'API Anthropic (réseau et clé API).
   - `moteur` (section `[voix]`) : `"pocket"` (le plus naturel sans réseau, conseillé), `"piper"` (plus léger) ou `"edge"` (le plus naturel, mais seulement avec le réseau). Le comparatif est dans le [README](../README.md#synthèse-vocale).
   - Facultatif, `moteur` (section `[portraits]`) : `"en_ligne"` pour donner un portrait aux PNJ pendant la préparation (avec le réseau, rien à installer), ou `"local"` pour les générer sur le PC (installez d'abord l'option : `uv sync --extra tout --extra portraits`). Voir le [README](../README.md#portraits-des-pnj-facultatif).
3. Enregistrez et fermez.

Ensuite, la plupart des réglages se changent aussi dans l'application : bouton **MJ** en haut à droite (mode MJ), puis page **Options**, partie « Le serveur » (moteurs, modèle, voix, reconnaissance, portraits…), sans rouvrir le fichier ni relancer. En mode joueur, la page Options ne montre que les réglages de la partie, les moteurs en bref et l'état de la machine, et l'onglet « Préparer l’univers » est caché. Pour les modifier depuis un autre appareil que le PC, définissez-y un **mot de passe du MJ** : il sert aussi à préparer l'univers depuis un autre appareil. Pour utiliser un autre `config.toml` que celui du dossier courant, définissez la variable d'environnement `PNJ_CONFIG` (chemin du fichier). Si vous préférez LM Studio à Ollama (sans Docker), voir le [README](../README.md#modèle-local-pour-les-dialogues-sans-réseau).

`config.toml` contient votre clé : ne le partagez pas. C'est `config.toml.example` qui se partage.

### Portraits locaux sur une carte AMD (facultatif)

La génération locale d'images utilise PyTorch. Sous Windows, l'installation standard prend la version processeur ; pour utiliser une carte AMD, il faut la remplacer par PyTorch avec ROCm. Cette procédure a été testée sur Windows 11 avec Python 3.13 et une Radeon RX 6600 XT.

1. Mettez à jour le pilote AMD Software: Adrenalin Edition, puis ouvrez PowerShell dans le dossier du projet.
2. Installez l'option portraits :

   ```powershell
   uv sync --extra tout --extra portraits
   ```

3. Remplacez PyTorch CPU par les paquets AMD ROCm 10.0.0 (la variante `device-all` installe les noyaux pour plusieurs architectures et prend beaucoup de place ; l'installation et le modèle SDXL ont utilisé environ 13 Go lors du test) :

   ```powershell
   uv pip install --reinstall --python .\.venv\Scripts\python.exe --index-url https://stable.repo.amd.com/rocm/whl-next/ "torch[device-all]==2.13.0+rocm10.0.0" "torchvision[device-all]==0.28.0+rocm10.0.0" "torchaudio==2.11.0.2+rocm10.0.0"
   ```

4. Vérifiez que PyTorch détecte la carte :

   ```powershell
   .\.venv\Scripts\python.exe -c "import torch; print('PyTorch:', torch.__version__); print('ROCm:', torch.version.hip); print('GPU disponible:', torch.cuda.is_available()); print(torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'GPU non détecté')"
   ```

   La commande doit afficher `True` et `AMD Radeon RX 6600 XT`. ROCm expose ici la carte AMD par l'API `torch.cuda` de PyTorch.
5. Dans `config.toml`, choisissez le moteur local et un modèle SDXL :

   ```toml
   [portraits]
   moteur = "local"

   [portraits.local]
   modele = "RunDiffusion/Juggernaut-XL-v9"
   appareil = "auto"
   delester = true
   ```

   Avec 8 Go de VRAM, gardez `delester = true` pour SDXL. Le premier portrait télécharge le modèle (environ 7 Go) et le VAE ; le test RX 6600 XT a généré une image de 1024 px en 28 étapes en environ 130 secondes. `liberer_ollama = true` (valeur par défaut) décharge le modèle de dialogue avant le portrait et aide à libérer la VRAM.

Un prochain `uv sync` réinstalle PyTorch CPU : répétez alors l'étape 3. La matrice de compatibilité AMD ne garantit pas toutes les cartes et tous les pilotes ; cette procédure n'a été validée que sur la RX 6600 XT. La génération testée a aussi affiché un avertissement MIOpen sur une bibliothèque d'optimisation absente, sans empêcher la création du PNG. Voir les [instructions AMD de ComfyUI](https://docs.comfy.org/installation/manual_install) et la [compatibilité ROCm](https://rocm.docs.amd.com/en/docs-10.0.0/compatibility/compatibility-matrix.html).

## 4. Le modèle local

Suivez **4A** pour une carte NVIDIA, **4B** pour une carte AMD.

### 4A. Carte NVIDIA : Ollama dans Docker

1. **Mettez à jour le pilote NVIDIA** depuis [nvidia.com/drivers](https://www.nvidia.com/drivers) ou l'application NVIDIA. Sous Windows, c'est tout ce qu'il faut pour que Docker accède à la carte graphique : rien à installer en plus.
2. **Installez WSL 2**, dont Docker a besoin. Ouvrez PowerShell **en administrateur** (clic droit sur PowerShell, « Exécuter en tant qu'administrateur ») :

   ```powershell
   wsl --install
   ```

   Redémarrez le PC quand c'est demandé.
3. **Installez Docker Desktop** :

   ```powershell
   winget install Docker.DockerDesktop
   ```

   Ou téléchargez-le sur [docker.com](https://www.docker.com/products/docker-desktop/). Lancez-le une première fois et acceptez les conditions. Dans **Settings > General**, cochez **« Start Docker Desktop when you sign in »** : le modèle local sera disponible dès l'ouverture de la session.
4. **Démarrez Ollama et téléchargez le modèle** (environ 5 Go), depuis le dossier du projet :

   ```powershell
   cd C:\PNJ
   docker compose up -d
   docker compose exec ollama ollama pull qwen3:8b
   ```

   Avec une carte de 4 Go (ex. NVIDIA T400), `qwen3:8b` ne tient pas : prenez `qwen3:4b-instruct` et `contexte = 2048`, voir le [README](../README.md#modèle-local-pour-les-dialogues-sans-réseau), « Petite carte graphique ».
5. **Vérifiez que la carte graphique est utilisée** :

   ```powershell
   docker compose logs ollama
   ```

   Une ligne doit mentionner **CUDA** et le nom de votre carte. (Cela concerne Ollama : PyTorch, utilisé par les portraits locaux, est installé en version processeur sous Windows, voir le [README](../README.md#portraits-des-pnj-facultatif), « Windows et carte NVIDIA ».) Si elle parle seulement de CPU, voir [Dépannage](#dépannage).

### 4B. Carte AMD : Ollama installé sur le PC

N'installez pas Docker : il ne servirait à rien ici, et un Ollama dans Docker prendrait le même port que celui installé sur le PC.

Ollama gère sous Windows les cartes Radeon récentes (RX 6000, 7000 et 9000, et certaines Radeon PRO) ; la liste exacte est sur [docs.ollama.com/gpu](https://docs.ollama.com/gpu). Pour une carte plus ancienne ou une puce graphique intégrée, voir [Dépannage](#dépannage).

1. **Mettez à jour le pilote AMD** (AMD Software: Adrenalin Edition) depuis [amd.com/support](https://www.amd.com/fr/support/download/drivers.html), puis redémarrez le PC.
2. **Installez Ollama** :

   ```powershell
   winget install Ollama.Ollama
   ```

   Ou téléchargez-le sur [ollama.com/download](https://ollama.com/download). Ollama démarre ensuite tout seul à l'ouverture de la session (icône de lama près de l'horloge).
3. **Fermez PowerShell, rouvrez-le, puis téléchargez le modèle** (environ 5 Go) :

   ```powershell
   ollama pull qwen3:8b
   ```
4. **Vérifiez que la carte graphique est utilisée** : ouvrez le journal d'Ollama.

   ```powershell
   notepad $env:LOCALAPPDATA\Ollama\server.log
   ```

   Une ligne doit mentionner **ROCm** et le nom de votre carte. Si elle parle seulement de CPU, voir [Dépannage](#dépannage).

Dans la suite de ce guide, remplacez `docker compose exec ollama ollama` par `ollama` tout court : par exemple `ollama ps` au lieu de `docker compose exec ollama ollama ps`.

## 5. Lancer une partie

Double-cliquez sur **`lancer.bat`** dans le dossier du projet. Il prépare le modèle local seulement si `config.toml` en utilise un (`"local"` dans `[moteurs]`) : il prend Ollama installé sous Windows s'il existe (carte AMD), et le démarre s'il ne répond pas ; sinon, avec une carte NVIDIA, il démarre Ollama dans Docker. Il lance ensuite l'application. En tout-Claude, Docker et Ollama sont inutiles. Si l'installation de l'environnement échoue (réseau coupé, par exemple), `lancer.bat` supprime le dossier `.venv` incomplet : relancez-le simplement une fois le problème réglé.

Ouvrez ensuite **http://localhost:5000** dans Chrome ou Edge, sur ce PC. Si vous avez changé le `port` dans `config.toml`, remplacez 5000 par votre port.

Au premier dialogue, le modèle se charge sur la carte graphique : la première réplique peut prendre une dizaine de secondes, les suivantes sont rapides. Pour le vérifier, `docker compose exec ollama ollama ps` doit afficher **100% GPU**.

**Premier essai** : sur l'accueil, cliquez sur **Exemple : Pré-Novice** pour charger un univers prêt à jouer (3 lieux, 5 PNJ), puis sur **Un PNJ de l'univers au hasard**.

L'accueil, la partie, les options (couper la parole au PNJ, scène à plusieurs PNJ…) et le partage d'un univers en zip sont décrits dans le [README](../README.md#jouer). Pour couper le PNJ simplement en parlant, prenez un casque.

### Jouer depuis les téléphones des amis

Le navigateur n'autorise le micro qu'en HTTPS (ou sur `localhost`). Pour les autres appareils :

1. Dans `config.toml`, section `[serveur]`, mettez `https = true`, puis relancez `lancer.bat`.
2. Au premier lancement, Windows demande d'autoriser Python sur le réseau : acceptez pour les **réseaux privés**.
3. Trouvez l'adresse du PC avec `ipconfig` (ligne « Adresse IPv4 », par exemple `192.168.1.20`).
4. Sur les téléphones, ouvrez `https://192.168.1.20:5000` et acceptez l'avertissement de sécurité : il est normal avec un certificat créé sur le PC.

Sans internet, les appareils doivent quand même être sur le même Wi-Fi : un routeur ou une box suffit, même sans connexion.

Si l'univers a des **aventuriers** (les personnages des joueurs, créés dans la préparation : voir le [README](../README.md#aventuriers-et-jets-de-dés-facultatifs)), chaque joueur choisit le sien sur son téléphone, dans « Vous jouez » ; sinon, il est simplement « le voyageur ».

Les téléphones peuvent jouer, mais pas modifier l'univers (scénario, lieux, PNJ, aventuriers, import, « Nouvelle table ») ni lire les secrets des PNJ et les notes du MJ. Pour préparer l'univers depuis un autre appareil (une tablette, par exemple), définissez un **mot de passe du MJ** dans la page Options du PC : l'appareil le demandera dans une petite fenêtre. Sur le PC lui-même, rien n'est demandé.

Pour jouer seul sur le PC, sans téléphones, vous pouvez mettre `hote = "127.0.0.1"` dans la section `[serveur]` de `config.toml` : le serveur n'est alors plus joignable depuis le réseau (et Windows ne demande pas d'autorisation).

## 6. Avant de partir sans réseau

Avec le réseau, vérifiez que tout est sur le PC :

- [ ] Les PNJ sont créés et enregistrés : page **http://localhost:5000/creation.html**, ou en lot avec `pnj-banque 20`. La création passe par le moteur `[moteurs] creation` : avec `"claude"`, elle demande le réseau ; avec `"local"` (défaut), seulement le modèle local. Pour un premier essai, chargez plutôt l'univers d'exemple depuis l'accueil (voir [Lancer une partie](#5-lancer-une-partie)).
- [ ] Le modèle local est téléchargé : `docker compose exec ollama ollama list` (carte AMD : `ollama list`) affiche `qwen3:8b`.
- [ ] Les voix sont téléchargées : avec `moteur = "pocket"`, l'application a été lancée une fois avec le réseau et la fenêtre n'affiche aucune « voix indisponible » ; avec `moteur = "piper"`, les voix sont dans `voices\`. Le moteur `edge` ne marche pas sans réseau.
- [ ] Le modèle de reconnaissance vocale est dans `modeles-stt\small\` (étape 2.4), et `config.toml` contient la section `[reconnaissance]` avec `moteur = "local"`.
- [ ] Facultatif : les portraits voulus sont générés (page de préparation, onglet PNJ). Ils sont enregistrés sur le PC et s'affichent sans réseau.
- [ ] **Test complet en coupant le Wi-Fi ou le câble réseau** : lancez `lancer.bat`, jouez un PNJ et posez-lui une question.

Au lancement, si la fenêtre affiche « modèle Whisper absent », la reconnaissance vocale passe par les serveurs de Google (Chrome) ou Microsoft (Edge) et ne marchera pas sans réseau : téléchargez le modèle (étape 2.4).

---

## Dépannage

| Problème | Solution |
|---|---|
| `docker` n'est pas reconnu | Docker Desktop n'est pas lancé ou PowerShell a été ouvert avant l'installation : lancez Docker Desktop, puis rouvrez PowerShell. |
| `lancer.bat` dit « Docker ne répond pas » | Docker Desktop démarre encore : attendez que son icône indique « Engine running », puis relancez. |
| Les logs d'Ollama ne parlent que de CPU, ou les réponses sont très lentes | Mettez à jour le pilote NVIDIA, redémarrez le PC, puis `docker compose down` et `docker compose up -d`. Vérifiez aussi que Docker Desktop utilise WSL 2 (Settings > General > « Use the WSL 2 based engine »). |
| Carte AMD : le journal d'Ollama ne parle que de CPU, ou les réponses sont très lentes | Mettez à jour le pilote AMD et redémarrez le PC. Si votre carte n'est pas dans la [liste d'Ollama](https://docs.ollama.com/gpu) (RX 5000 ou plus ancienne, puce intégrée), essayez le mode Vulkan, encore expérimental : `setx OLLAMA_VULKAN 1`, puis quittez Ollama (clic droit sur l'icône du lama, « Quit Ollama ») et relancez-le depuis le menu Démarrer. |
| « Modèle local injoignable » dans l'application | Le conteneur est arrêté : `docker compose up -d`. Carte AMD : Ollama n'est pas lancé, démarrez-le depuis le menu Démarrer. |
| « Modèle local absent » | Le modèle n'est pas téléchargé : `docker compose exec ollama ollama pull qwen3:8b` (carte AMD : `ollama pull qwen3:8b`), avec le réseau. |
| « Modèle Whisper absent » au lancement | Le modèle de reconnaissance vocale n'est pas téléchargé (étape 2.4), ou `modele` dans la section `[reconnaissance]` de `config.toml` ne correspond pas au dossier de `modeles-stt\`. |
| `POST /api/stt` échoue avec `metadata_errors` | Environnement `.venv` créé avant que `pyproject.toml` n'écarte PyAV 19, incompatible avec faster-whisper (`lancer.bat` ne modifie jamais un `.venv` complet). Depuis le dossier du projet, exécutez `uv pip install "av<19"` (sans uv : `.venv\Scripts\python.exe -m pip install "av<19"`), puis relancez l'application. |
| « Micro refusé » | Ouvrez la page sur `localhost`, ou en `https://` depuis un autre appareil, puis autorisez le micro dans le navigateur. |
| Voix robotique du navigateur à la place de celle du PNJ | Pocket TTS : lancez l'application une fois avec le réseau pour télécharger le modèle et les voix. Piper : les voix ne sont pas dans `voices\` (étape 2.3). Edge : le réseau est coupé. |
| « Pocket TTS : voix … indisponible » au lancement | Cette voix n'a pas encore été téléchargée : relancez l'application avec le réseau. |
| Options : la carte graphique est absente ou mal décrite (rubrique État) | Double-cliquez sur `scripts\diagnostic-gpu.bat` dans le dossier du projet : il ne modifie rien et écrit `diagnostic-gpu.txt` à la racine du dossier (sans nom de machine ni d'utilisateur). Joignez ce fichier à votre signalement. |
| Changer de modèle | `docker compose exec ollama ollama pull gemma3:12b`, puis choisissez-le dans la liste **Modèle de l’IA** de la partie (colonne de droite) ou dans les options, sans relancer ; ou `modele = "gemma3:12b"` dans la section `[local]` de `config.toml`. |

**Désinstaller le modèle local** : `docker compose down -v` arrête Ollama et supprime les modèles téléchargés. Docker Desktop se désinstalle ensuite comme n'importe quel programme. Carte AMD : `ollama rm qwen3:8b` supprime le modèle, puis Ollama se désinstalle comme n'importe quel programme.
