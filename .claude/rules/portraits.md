---
paths:
  - "src/pnj_parlant/portraits.py"
  - "src/pnj_parlant/routes/portraits.py"
  - "tests/test_portraits.py"
---

# Portraits des PNJ (portraits.py, facultatif)

## Moteurs et prompt
- `[portraits] moteur` : `aucun` (défaut, `Aucun`), `local` (`Local` : Stable Diffusion via diffusers, option
  `portraits` hors de `tout`, chargé à la première génération, verrou, fp16 sur une carte détectée par PyTorch
  (CUDA ou ROCm exposé via `torch.cuda`) / fp32 au processeur ; voir
  « Moteur local » ci-dessous) ou `en_ligne` (`EnLigne` :
  Pollinations, une adresse GET, image vérifiée par ses premiers octets, `type_image`). `PortraitIndisponible` :
  message pour l'utilisateur. Ollama ne génère pas d'images (Windows/Linux) : ne pas le proposer.
- `prompt_portrait(moteurs, npc, style)` → « style, description » (style en tête : il pèse plus). Le moteur de
  création traduit la fiche en anglais (`Moteurs.fiche`, schéma `{prompt}` ; consigne : âge en chiffres, vêtements
  d'époque couvrants, contre les biais des générateurs) ; repli sans modèle : « genre, métier, apparence ».
- Style : `STYLES` (portraits.py : peinture, manga, jdr80, photo, crayon → nom, résumé, prompt anglais, sans nom
  d'illustrateur), plus ceux de l'univers (`_styles.json`, voir `apparence.md`) ; choisi par le scénario
  (`style_portrait`, `style_valide(style, perso)`) ; prompt : `prompt_du_style(choix, perso, defaut)` (univers, puis
  prédéfini, puis `[portraits] style`), via `Contexte.style_portrait()`. Liste pour la page : `/api/styles`.
- Pollinations gratuit : une image / 45 s par IP (HTTP 402 `FREE_LIMIT`, Retry-After) → `attente_demandee`, une
  attente puis un nouvel essai si ≤ `attente_max` (60 s), sinon message « réessayez dans N s ».

## Moteur local (Local) et mémoire vidéo
- Familles `FAMILLES` : `turbo` (2 étapes, guidance 0, 512 px, pas de négatif) et `sdxl` (28, 6, 1024 px, `NEGATIF`).
  `NEGATIF` sans terme d'anatomie (deformed, bad anatomy, mutated hands…) : mesuré sur Juggernaut XL, ils faisaient
  d'Oscar (squelette) un homme ordinaire sur chaque graine ; sans eux, un squelette.
  `famille_du_modele(modele, famille)` : `famille` si connue, sinon « turbo »/« lightning » dans le nom → turbo, sinon
  sdxl. `reglages_generation(cfg)` (pur) : valeurs de la famille ← `etapes`/`taille` de `[portraits.local]` (Turbo
  seulement : anciens config.toml) ← table `[portraits.local.<famille>]` ; bornées (taille multiple de 64), valeur
  illisible → celles de la famille. `arguments()` : `negative_prompt` seulement si guidance > 1.
- Chargement (`_charger`) : `.safetensors`/`.ckpt` → `from_single_file` (StableDiffusionXLPipeline si famille sdxl ou
  « xl » dans le nom, sinon StableDiffusionPipeline) ; sinon `AutoPipelineForText2Image` en `variant="fp16"`, repli
  sans variante (OSError/ValueError : dérivés SDXL sans fichiers fp16). `vae` (AutoencoderKL) : `VAE_SDXL`
  (sdxl-vae-fp16-fix) par défaut pour SDXL (le VAE d'origine repasse en fp32 au décodage : manque de mémoire sur
  10 Go, mesuré), `"aucun"` = celui du modèle. Tuiles : `decodage_par_tuiles(pipe)` via `pipe.vae.enable_tiling()`
  (`enable_vae_tiling` absent de l'img2img de diffusers 0.43).
- Qualité : `qualites` de chaque moteur (`QUALITES` = normale, super pour `Local` ; normale seule pour `Aucun` et
  `EnLigne`), `generer(prompt, graine, qualite="normale")`. Super : seconde passe `_affiner` =
  `AutoPipelineForImage2Image.from_pipe(pipe)` (mêmes poids), image agrandie `super_agrandir` (1,5, borné 1-2,
  `LANCZOS`), `strength` = `super_force` (0,35, borné 0,1-0,8), Turbo : `ceil(2 / force)` étapes au moins
  (`arguments_super`). Routes : `?qualite=` lu par `entrees.qualite_demandee(ctx)` AVANT le prompt (400 si le moteur
  ne la propose pas) ; `/api/config` `portraits_super`. Page : boutons `#portraitSuper` et `#avPortraitSuper`,
  `demandePortrait(chemin, qualite)` (fiche.js : adresse et message d'attente).
  `delester` : `enable_model_cpu_offload` + `enable_vae_tiling`, générateur sur le processeur ; attention slicing
  pour turbo ou délestage (SDXL sur 10 Go : attention entière, plus rapide).
- Pipeline rendu après `liberer_apres` minutes sans portrait (défaut `LIBERER_APRES` = 10, 0 = jamais) : minuteur
  (`threading.Timer`, injectable : `Local(cfg, minuteur=)`) armé après chaque génération, annulé à la suivante ;
  `decharger()` (sous le verrou : `_pipe = None`, `gc.collect`, `torch.cuda.empty_cache`). `Contexte.appliquer_reglages`
  décharge l'ancien moteur (thread) quand un réglage `portraits.*` change.
- `Contexte.liberer_pour_portrait()`, appelé par les deux routes POST portrait APRÈS `prompt_portrait` (le modèle de
  langage écrit d'abord la description) : si `portraits.utilise_la_carte()` et `[portraits.local] liberer_ollama`
  (vrai par défaut) → `Moteurs.decharger_ollama()` : `/api/ps` puis `/api/generate {model, keep_alive: 0}` pour chaque
  modèle chargé, seulement si un moteur de langage est `local` ; erreurs → journal, jamais d'exception. LM Studio
  n'est pas déchargé.
- Inverse : `Contexte.liberer_pour_langage(role)` avant tout appel au modèle de langage local (role « dialogue » :
  /api/npc/talk ; « creation » : `creer_pnj` et les deux routes POST portrait, AVANT `prompt_portrait`) : si ce rôle
  n'est pas Claude et que le moteur de portraits `utilise_la_carte()` → `garer()` : `pipe.to("cpu")` (reste chargé
  en mémoire vive, `_sur_carte` faux), `generer` le remet sur la carte (`to("cuda")`, 1 à 2 s au lieu de ~10 s de
  rechargement). Rien à garer au processeur ni en délestage. Sans cela (vu le 2026-12-01), au 2e portrait d'une
  série, SDXL occupait 9,6 Go : Ollama échouait (`cudaMalloc failed: out of memory`) et la description retombait sur
  la fiche brute (Oscar, squelette de l'exemple, peint en homme ordinaire).
- Repli de `prompt_portrait` : métier, apparence, puis genre en dernier (« man » en tête l'emportait) ; journal en
  avertissement et `avertir(message)` → `avertissement` de la réponse des routes POST portrait (vide sinon), affiché
  par creation.js dans `#portraitStatus` / `#avPortraitStatus`.
- Tests : `test_moteurs_voix.py` (faux torch/diffusers : variante absente, fichier unique, délestage, minuteur),
  `test_portraits.py` (familles, ordre prompt → déchargement → image), `test_moteurs_local.py` (`decharger_ollama`).

## Stockage (banque.py)
- `pnj/<id>.png|jpg|webp` à côté de la fiche (`Banque.portrait`, `enregistrer_portrait`, `supprimer_portrait`) ;
  supprimé avec le PNJ, par `vider` et quand une fiche importée remplace l'ancienne. `enregistrer_portrait` renvoie
  faux si la fiche a disparu (la route répond 404, pas de portrait orphelin).
- Export : images incluses ; import (`lire_zip`, `importer`) : un portrait suit sa fiche (même nom, fiche renommée
  comprise), sans fiche ou illisible → `ignores`. `IMPORT_MAX_OCTETS` = 60 Mo.
- Les fiches lues (`GET /api/bank`, `/api/bank/<id>`) ont `portrait` = version de l'image (`Banque.version_portrait` :
  date en ms, 0 sans portrait) ; jamais écrit dans le JSON (`ecrire` le retire, comme `id`).

## Routes
- `GET /api/bank/<id>/portrait` (lu en mémoire : sous Windows un fichier ouvert ne se remplace pas ; `?v=` → cache
  1 jour), `POST` (corps facultatif = fiche à l'écran ; 400 moteur absent, 503 `PortraitIndisponible` ; renvoie
  `{portrait: version, prompt}`), `DELETE`. `/api/config` : `portraits` = nom du moteur ou null.

## Affichage (pages web)
- `adressePortrait(pnj)` (scene.js) = `/api/bank/<id>/portrait?v=<version>` ou "" ; partie : `img.portrait` en tête
  de `.pnj-card` (grand pour le premier, vignette flottante sinon) ; préparation : `figure#portraitBloc` à droite de
  l'identité (`majPortrait`, `peinture` pendant la génération, seulement pour un PNJ enregistré, visible si
  `/api/config` donne un moteur ou si le PNJ a déjà un portrait) et vignettes dans la banque (`vignette`). Import d'un
  dossier : `fichiersImportables` garde aussi png/jpg/webp.
- Style des portraits dans la préparation : `apparence.md`.
