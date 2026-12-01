"""
Portraits des PNJ (facultatif) : une image générée pendant la préparation, gardée à côté de la fiche
(pnj/<id>.png, .jpg ou .webp) et exportée avec l'univers. Rien n'est généré pendant la partie : elle reste
jouable sans réseau.

    [portraits] moteur = "aucun"     (défaut) pas de portraits
                         "local"     Stable Diffusion sur ce PC (option portraits : diffusers) :
                                     SD-Turbo (~2,5 Go, rapide) ou un modèle SDXL (~7 Go, bien plus
                                     beau), téléchargé à la première génération
                         "en_ligne"  Pollinations (gratuit, sans clé) : réseau nécessaire, la description
                                     du PNJ est envoyée à ce service

Le générateur d'images comprend mieux l'anglais : le modèle de création (Claude ou Ollama) traduit l'apparence
de la fiche en une courte description ; s'il ne répond pas, la description est tirée telle quelle de la fiche.
Le style de dessin est choisi par le scénario parmi STYLES (champ « style_portrait »), sinon [portraits] style.
"""
import gc
import importlib.util
import io
import json
import logging
import math
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from .fiches import parse_json
from .moteurs import MoteurIndisponible

log = logging.getLogger(__name__)

STYLE = ("head and shoulders portrait, medieval fantasy character, detailed painting, "
         "soft dramatic lighting, plain dark background")
# Styles de dessin proposés au scénario : identifiant → nom, résumé (pour la page), suite du prompt (anglais)
STYLES = {
    "peinture": ("Peinture fantasy", "Tableau détaillé, lumière dramatique", STYLE),
    "manga": ("Manga", "Animé japonais, traits nets, couleurs vives",
              "head and shoulders portrait, anime style, Japanese manga illustration, clean line art, cel shading, "
              "vibrant colors, fantasy character, simple background"),
    "jdr80": ("JDR années 80", "Encre noir et blanc des premiers livres de jeu de rôle",
              "black and white ink illustration from an old 1980s fantasy role-playing rulebook, comic book inking, "
              "bold outlines, crosshatch shading, retro pulp fantasy line art, head and shoulders portrait"),
    "photo": ("Photo", "Réaliste, comme un portrait photographié",
              "head and shoulders portrait photograph, photorealistic, medieval fantasy costume, natural light, "
              "85mm lens, shallow depth of field, detailed skin texture"),
    "crayon": ("Fait main", "Dessin au crayon sur papier",
               "monochrome graphite pencil drawing, grayscale only, no color, hand-drawn sketch on paper, "
               "cross-hatching, visible pencil strokes, head and shoulders portrait"),
}


def style_valide(style, perso=()):
    """Identifiant d'un style prédéfini (STYLES) ou de l'univers (`perso`), sinon "" (style par défaut :
    [portraits] style de config.toml)."""
    style = str(style or "").strip().lower()
    return style if style in STYLES or style in perso else ""


def styles(perso=None):
    """[{id, nom, resume, prompt, origine}] des styles proposés : les prédéfinis (origine « predefini », ou
    « modifie » si l'univers les a changés), puis ceux créés pour l'univers (« perso »).
    `perso` : {id: {nom, resume, prompt}} de pnj/_styles.json."""
    perso = perso or {}
    liste = []
    for i, (nom, resume, prompt) in STYLES.items():
        p = perso.get(i)
        liste.append({"id": i, "nom": p["nom"] if p else nom, "resume": p["resume"] if p else resume,
                      "prompt": p["prompt"] if p else prompt, "origine": "modifie" if p else "predefini"})
    liste += [{"id": i, **p, "origine": "perso"} for i, p in perso.items() if i not in STYLES]
    return liste


def prompt_du_style(choix, perso, defaut=STYLE):
    """Suite du prompt pour le style `choix` (style de l'univers, sinon prédéfini), ou `defaut`."""
    if choix in (perso or {}):
        return perso[choix]["prompt"]
    return STYLES[choix][2] if choix in STYLES else defaut


SCHEMA = {"type": "object", "properties": {"prompt": {"type": "string"}}, "required": ["prompt"],
          "additionalProperties": False}
CONSIGNES = ("Tu écris la description d'un portrait pour un générateur d'images. Réponds en JSON {\"prompt\": ...} : "
             "une seule phrase en anglais, 40 mots au plus, qui décrit ce qu'on voit du personnage : son âge en "
             "chiffres (ex. « in her fifties »), sa corpulence, son visage, ses cheveux, son expression, des vêtements "
             "d'époque couvrants et les accessoires de son métier. Pas de nom propre, pas de décor, pas de texte.")
GENRES = {"feminin": "woman", "masculin": "man", "neutre": "person"}
TYPES = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
TAILLE_MAX = 8_000_000  # octets d'une image reçue


class PortraitIndisponible(Exception):
    """Message destiné à l'utilisateur : moteur désactivé, paquet ou modèle absent, réseau coupé…"""


def description(npc):
    """Ce que le modèle de langage sait du personnage pour décrire son portrait."""
    champs = [("Métier", "metier"), ("Genre", "genre"), ("Apparence", "apparence"), ("Personnalité", "personnalite"),
              ("Humeur", "humeur")]
    return "\n".join(f"{titre} : {npc[cle]}" for titre, cle in champs if str(npc.get(cle) or "").strip())


def prompt_portrait(moteurs, npc, style=STYLE, avertir=None):
    """Style puis description anglaise du portrait (le générateur donne plus de poids au début : le style passe
    devant). Repli sans modèle de langage : métier, apparence (en français, peu comprise du générateur), genre en
    dernier (en tête, « man » l'emportait sur « squelette »). `avertir(message)` : appelé quand le repli sert."""
    sujet, cause = "", "réponse vide"
    try:
        sujet = str(parse_json(moteurs.fiche(CONSIGNES, description(npc), SCHEMA)).get("prompt") or "")
    except (MoteurIndisponible, ValueError, AttributeError, TypeError) as e:
        cause = str(e)
    if not sujet.strip():
        log.warning("Description du portrait tirée directement de la fiche (%s)", cause)
        if avertir:
            avertir("Le modèle de langage n'a pas décrit ce portrait : il part de la fiche telle quelle, en français, "
                    f"moins bien comprise du générateur ; refaites-le ({cause[:150]}).")
        parties = [npc.get("metier"), npc.get("apparence"), GENRES.get(npc.get("genre"), "person")]
        sujet = ", ".join(str(p).strip() for p in parties if str(p or "").strip())
    sujet = " ".join(sujet.split())[:500]
    return f"{style}, {sujet}" if style else sujet


def type_image(octets):
    """Extension d'après les premiers octets (png, jpg, webp), ou None si ce n'est pas une image reconnue."""
    if octets.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if octets.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if octets[:4] == b"RIFF" and octets[8:12] == b"WEBP":
        return "webp"
    return None


class Aucun:
    nom = "aucun"
    qualites = ("normale",)

    def disponible(self):
        return False

    def generer(self, prompt, graine, qualite="normale"):
        raise PortraitIndisponible("Portraits désactivés : choisissez un moteur dans la page Options.")


class EnLigne:
    """Pollinations : une simple adresse web renvoie l'image (gratuit, sans clé). L'accès gratuit est limité
    (une image toutes les 45 s par adresse IP en novembre 2026 : réponse 402 ou 429 avec Retry-After) : on attend
    puis on réessaie une fois si l'attente demandée ne dépasse pas `attente_max` secondes."""
    nom = "en_ligne"
    qualites = ("normale",)
    URL = "https://image.pollinations.ai/prompt/"

    def __init__(self, cfg, dormir=time.sleep):
        self.url = cfg.get("url", self.URL)
        self.taille = int(cfg.get("taille", 512))
        self.delai = float(cfg.get("delai", 120))
        self.attente_max = float(cfg.get("attente_max", 60))
        self.dormir = dormir  # remplacé dans les tests

    def disponible(self):
        return True

    def adresse(self, prompt, graine):
        parametres = {"width": self.taille, "height": self.taille, "seed": graine, "nologo": "true"}
        return f"{self.url}{urllib.parse.quote(prompt, safe='')}?{urllib.parse.urlencode(parametres)}"

    def _telecharger(self, adresse):
        requete = urllib.request.Request(adresse, headers={"User-Agent": "pnj-parlant"})
        with urllib.request.urlopen(requete, timeout=self.delai) as r:
            return r.read(TAILLE_MAX + 1)

    def generer(self, prompt, graine, qualite="normale"):  # une seule qualité
        adresse = self.adresse(prompt, graine)
        try:
            try:
                octets = self._telecharger(adresse)
            except urllib.error.HTTPError as e:
                attente = attente_demandee(e)
                if attente is None or attente > self.attente_max:
                    raise
                log.info("Pollinations : limite gratuite, nouvel essai dans %s s", attente)
                self.dormir(attente)
                octets = self._telecharger(adresse)
        except urllib.error.HTTPError as e:
            attente = attente_demandee(e)
            if attente is not None:
                raise PortraitIndisponible("Le service gratuit de portraits limite le rythme (une image toutes les "
                                           f"45 s environ) : réessayez dans {round(attente)} s.") from e
            raise PortraitIndisponible(
                f"Le service de portraits en ligne a refusé la demande (erreur {e.code}).") from e
        except OSError as e:
            raise PortraitIndisponible("Le service de portraits en ligne ne répond pas (réseau coupé ?).") from e
        ext = type_image(octets)
        if not ext or len(octets) > TAILLE_MAX:
            raise PortraitIndisponible("Le service de portraits en ligne a renvoyé autre chose qu'une image.")
        return octets, ext


def attente_demandee(erreur):
    """Secondes à attendre si la réponse HTTP est une limite de rythme (402, 429, 503 avec Retry-After), sinon None."""
    if erreur.code not in (402, 429, 503):
        return None
    try:
        return max(1.0, float(erreur.headers.get("Retry-After", "")))
    except (TypeError, ValueError, AttributeError):
        return 45.0 if erreur.code in (402, 429) else None


# Familles de modèles du moteur local : réglages de génération par défaut. Turbo (SD-Turbo, SDXL-Turbo) : distillé,
# 1 à 4 étapes sans guidance (le negative prompt n'a alors aucun effet). SDXL (base, Juggernaut XL, RealVisXL…) :
# 25 à 30 étapes, guidance 5 à 7, 1024 px, avec negative prompt.
MODELE = "stabilityai/sd-turbo"
# Sans termes d'anatomie (« deformed, bad anatomy, mutated hands »…) : ils écartent tout ce qui n'est pas un humain
# ordinaire. Avec eux, Juggernaut XL peignait Oscar (squelette de l'exemple Pré-Novice) en homme, sur chaque graine.
NEGATIF = "blurry, lowres, watermark, signature, text, logo, frame, cropped, out of frame, modern clothing"
FAMILLES = {
    "turbo": {"etapes": 2, "guidance": 0.0, "taille": 512, "negatif": ""},
    "sdxl": {"etapes": 28, "guidance": 6.0, "taille": 1024, "negatif": NEGATIF},
}
LIBERER_APRES = 10  # minutes sans portrait avant de rendre la mémoire du pipeline
# Décodeur d'images de SDXL corrigé pour le calcul en 16 bits (même espace latent que tous les SDXL, 335 Mo) :
# celui d'origine donne une image noire en 16 bits, diffusers le passe donc en 32 bits, ce qui ne tient plus
# dans 10 Go au décodage d'une image de 1024 px (mesuré sur une RTX 3080 avec Juggernaut XL).
VAE_SDXL = "madebyollin/sdxl-vae-fp16-fix"
# Qualité « super » : l'image est agrandie (AGRANDIR), puis retravaillée par le même modèle (img2img, FORCE = part
# de l'image refaite) : plus de détails sur le visage et les vêtements, 2 à 3 fois plus long.
QUALITES = ("normale", "super")
AGRANDIR = 1.5
FORCE = 0.35
LANCZOS = 1  # PIL.Image.Resampling.LANCZOS (sans importer PIL ici)


def famille_du_modele(modele, famille="auto"):
    """« turbo » ou « sdxl » : `famille` si elle est connue, sinon d'après le nom du modèle (« turbo » ou
    « lightning » dans le nom → turbo, sinon sdxl)."""
    if famille in FAMILLES:
        return famille
    nom = str(modele or "").lower()
    return "turbo" if "turbo" in nom or "lightning" in nom else "sdxl"


def reglages_generation(cfg):
    """{famille, etapes, guidance, taille, negatif} d'après [portraits.local] : valeurs de la famille, remplacées
    par la table [portraits.local.<famille>]. Pour Turbo, etapes et taille de [portraits.local] comptent aussi
    (anciens config.toml)."""
    famille = famille_du_modele(cfg.get("modele", MODELE), cfg.get("famille", "auto"))
    valeurs = dict(FAMILLES[famille])
    if famille == "turbo":
        valeurs.update({k: cfg[k] for k in ("etapes", "taille") if k in cfg})
    propres = cfg.get(famille)
    if isinstance(propres, dict):
        valeurs.update({k: propres[k] for k in FAMILLES[famille] if k in propres})
    try:
        etapes = min(100, max(1, int(valeurs["etapes"])))
        guidance = min(30.0, max(0.0, float(valeurs["guidance"])))
        taille = min(2048, max(256, int(valeurs["taille"]) // 64 * 64))  # multiple de 64 (latents)
    except (TypeError, ValueError):
        log.warning("[portraits.local] réglage illisible : valeurs de la famille %s", famille)
        etapes, guidance, taille = (FAMILLES[famille][k] for k in ("etapes", "guidance", "taille"))
    return {"famille": famille, "etapes": etapes, "guidance": guidance, "taille": taille,
            "negatif": str(valeurs["negatif"] or "")}


def decodage_par_tuiles(pipe):
    """Décode (et encode) l'image par tuiles : moins de mémoire vidéo pour une grande image. Passe par le VAE :
    `pipe.enable_vae_tiling()` n'existe plus sur tous les pipelines (absent de l'img2img de diffusers 0.43)."""
    vae = getattr(pipe, "vae", None)
    if hasattr(vae, "enable_tiling"):
        vae.enable_tiling()


class Local:
    """Stable Diffusion sur ce PC (diffusers) : SD-Turbo (512 px, 1 à 4 étapes) ou un modèle SDXL (1024 px, ~28
    étapes), sur une carte détectée par PyTorch (CUDA ou ROCm via son API CUDA), sinon sur le processeur. Chargé à la
    première génération, rendu après `liberer_apres` minutes sans portrait. Le modèle de langage local est déchargé
    avant chaque image (Contexte.liberer_pour_portrait) : dialogue et portraits ne servent pas en même temps."""
    nom = "local"
    qualites = QUALITES

    def __init__(self, cfg, minuteur=threading.Timer):
        self.modele = str(cfg.get("modele", MODELE))
        self.reglages = reglages_generation(cfg)
        self.appareil = cfg.get("appareil", "auto")
        vae = str(cfg.get("vae", VAE_SDXL if self.reglages["famille"] == "sdxl" else "") or "")
        self.vae = "" if vae == "aucun" else vae  # "aucun" : décodeur livré avec le modèle
        self.delester = bool(cfg.get("delester", False))  # parties du modèle en mémoire vive, sur la carte au besoin
        try:
            self.liberer_apres = max(0.0, float(cfg.get("liberer_apres", LIBERER_APRES)))
        except (TypeError, ValueError):
            self.liberer_apres = float(LIBERER_APRES)
        try:
            self.agrandir = min(2.0, max(1.0, float(cfg.get("super_agrandir", AGRANDIR))))
            self.force = min(0.8, max(0.1, float(cfg.get("super_force", FORCE))))
        except (TypeError, ValueError):
            self.agrandir, self.force = AGRANDIR, FORCE
        self._minuteur_classe = minuteur
        self._minuteur = None
        self._pipe = None
        self._appareil = None
        self._sur_carte = False  # pipeline sur la carte graphique (sinon garé en mémoire vive, voir garer)
        self._verrou = threading.Lock()  # une génération à la fois

    def disponible(self):
        return all(importlib.util.find_spec(m) for m in ("torch", "diffusers", "transformers"))

    def utilise_la_carte(self):
        """Vrai si l'image sera calculée sur la carte graphique (il faut alors lui faire de la place)."""
        if self.appareil == "cpu":
            return False
        if self._appareil is not None:
            return self._appareil == "cuda"
        return self.appareil == "cuda" or importlib.util.find_spec("torch") is not None  # "auto" : supposé

    def _fichier_unique(self):
        return self.modele.lower().endswith((".safetensors", ".ckpt"))

    def _charger(self):
        import diffusers  # pylint: disable=import-outside-toplevel
        import torch  # pylint: disable=import-outside-toplevel
        appareil = self.appareil
        if appareil == "auto":
            appareil = "cuda" if torch.cuda.is_available() else "cpu"
        # poids en 16 bits (téléchargement deux fois plus petit), calcul en 32 bits sur le processeur
        dtype = torch.float16 if appareil == "cuda" else torch.float32
        log.info("Chargement de %s sur %s (famille %s)", self.modele, appareil, self.reglages["famille"])
        options = {"torch_dtype": dtype}
        if self.vae:  # VAE_SDXL par défaut pour SDXL : décodage en 16 bits, sans repasser en 32 bits
            options["vae"] = diffusers.AutoencoderKL.from_pretrained(self.vae, torch_dtype=dtype)
        if self._fichier_unique():  # fichier .safetensors téléchargé (Civitai…)
            sdxl = self.reglages["famille"] == "sdxl" or "xl" in self.modele.lower()
            classe = diffusers.StableDiffusionXLPipeline if sdxl else diffusers.StableDiffusionPipeline
            pipe = classe.from_single_file(self.modele, **options)
        else:
            try:  # variante fp16 si le dépôt la publie (beaucoup de modèles SDXL dérivés ne l'ont pas)
                pipe = diffusers.AutoPipelineForText2Image.from_pretrained(self.modele, variant="fp16", **options)
            except (OSError, ValueError):
                pipe = diffusers.AutoPipelineForText2Image.from_pretrained(self.modele, **options)
        if appareil == "cuda" and self.delester:
            pipe.enable_model_cpu_offload()  # petites cartes : un sous-modèle à la fois sur la carte
            decodage_par_tuiles(pipe)
        else:
            pipe = pipe.to(appareil)
        if appareil == "cuda" and (self.delester or self.reglages["famille"] == "turbo"):
            pipe.enable_attention_slicing()  # tient dans 4 Go de mémoire vidéo
        pipe.set_progress_bar_config(disable=True)
        self._pipe, self._appareil = pipe, appareil
        self._sur_carte = appareil == "cuda" and not self.delester
        return pipe

    def _hasard(self, graine):
        import torch  # pylint: disable=import-outside-toplevel
        # avec le délestage, le générateur reste sur le processeur (le pipeline y déplace les tenseurs)
        return torch.Generator(device="cpu" if self.delester else self._appareil).manual_seed(graine)

    def arguments(self, prompt, graine):
        """Paramètres de l'appel au pipeline (negative prompt seulement s'il sert : guidance > 1)."""
        r = self.reglages
        args = {"prompt": prompt, "num_inference_steps": r["etapes"], "guidance_scale": r["guidance"],
                "width": r["taille"], "height": r["taille"], "generator": self._hasard(graine)}
        if r["negatif"] and r["guidance"] > 1:  # sans guidance (Turbo), le negative prompt est ignoré
            args["negative_prompt"] = r["negatif"]
        return args

    def arguments_super(self, prompt, graine, image):
        """Seconde passe de la qualité « super » : image agrandie, retravaillée à `force`. Taille multiple de 64.
        Turbo : assez d'étapes pour qu'il en reste au moins deux une fois réduites par la force."""
        r = self.reglages
        taille = min(2048, int(r["taille"] * self.agrandir) // 64 * 64)
        args = self.arguments(prompt, graine)
        del args["width"], args["height"]
        args["image"] = image.resize((taille, taille), LANCZOS)
        args["strength"] = self.force
        if r["famille"] == "turbo":
            args["num_inference_steps"] = max(r["etapes"], math.ceil(2 / self.force))
        return args

    def _affiner(self, pipe, image, prompt, graine):
        import diffusers  # pylint: disable=import-outside-toplevel
        affinage = diffusers.AutoPipelineForImage2Image.from_pipe(pipe)  # mêmes poids : pas de mémoire en plus
        affinage.set_progress_bar_config(disable=True)
        if self._appareil == "cuda":
            decodage_par_tuiles(affinage)  # image plus grande : décodage par tuiles
        return affinage(**self.arguments_super(prompt, graine, image)).images[0]

    def generer(self, prompt, graine, qualite="normale"):
        if not self.disponible():
            raise PortraitIndisponible("Portraits locaux : installez l'option portraits (uv sync --extra tout "
                                       "--extra portraits).")
        with self._verrou:
            self._annuler_minuteur()
            try:
                try:
                    pipe = self._pipe or self._charger()
                    if self._appareil == "cuda" and not self.delester and not self._sur_carte:
                        pipe.to("cuda")  # garé en mémoire vive pendant que le modèle de langage écrivait
                        self._sur_carte = True
                except OSError as e:
                    raise PortraitIndisponible(f"Modèle « {self.modele} » introuvable : la première génération le "
                                               "télécharge (réseau nécessaire, de 2,5 à 7 Go).") from e
                try:
                    image = pipe(**self.arguments(prompt, graine)).images[0]
                    if qualite == "super":
                        image = self._affiner(pipe, image, prompt, graine)
                except RuntimeError as e:  # mémoire vidéo insuffisante, en général avec un modèle de langage
                    log.warning("Portrait local : %s", e)
                    self._vider_cache()
                    raise PortraitIndisponible("Portrait impossible : mémoire de la carte graphique insuffisante ? "
                                               "Libérez-la (modèle de dialogue déchargé), activez « delester » ou "
                                               "choisissez « cpu » pour [portraits.local] appareil.") from e
            finally:
                self._armer_minuteur()
        tampon = io.BytesIO()
        image.save(tampon, format="PNG")
        return tampon.getvalue(), "png"

    # --- Mémoire : pipeline rendu après un temps sans portrait -------------------------------------
    def charge(self):
        return self._pipe is not None

    def garer(self):
        """Sort le pipeline de la carte graphique vers la mémoire vive, sans le décharger : le modèle de langage
        retrouve la carte (description d'un portrait, réplique), et le prochain portrait le remet sur la carte en une
        à deux secondes au lieu de le relire sur le disque. Vrai s'il a été déplacé. Attend une génération en cours."""
        with self._verrou:
            if self._pipe is None or not self._sur_carte:
                return False
            self._pipe.to("cpu")
            self._sur_carte = False
            log.info("Portraits : %s garé en mémoire vive", self.modele)
            self._vider_cache()
            return True

    def _armer_minuteur(self):
        if self._pipe is None or not self.liberer_apres:
            return
        self._minuteur = self._minuteur_classe(self.liberer_apres * 60, self.decharger)
        self._minuteur.daemon = True
        self._minuteur.start()

    def _annuler_minuteur(self):
        if self._minuteur is not None:
            self._minuteur.cancel()
            self._minuteur = None

    def decharger(self):
        """Rend la mémoire du pipeline (carte graphique ou mémoire vive) ; rechargé à la génération suivante.
        Attend la fin d'une génération en cours."""
        with self._verrou:
            self._annuler_minuteur()
            if self._pipe is None:
                return
            self._pipe, self._sur_carte = None, False
            log.info("Portraits : %s déchargé", self.modele)
            self._vider_cache()

    def _vider_cache(self):
        """Rend à la carte la mémoire que PyTorch garde en réserve (après un déchargement ou un échec)."""
        gc.collect()
        if self._appareil == "cuda":
            import torch  # pylint: disable=import-outside-toplevel
            torch.cuda.empty_cache()


def charger(cfg):
    """Moteur de portraits d'après la section [portraits] de config.toml."""
    moteur = cfg.get("moteur", "aucun")
    if moteur == "local":
        local = Local(cfg.get("local", {}))
        if not local.disponible():
            log.warning("[portraits] moteur = \"local\" : paquets absents (uv sync --extra tout --extra portraits).")
        return local
    if moteur == "en_ligne":
        return EnLigne(cfg.get("en_ligne", {}))
    if moteur != "aucun":
        log.warning("[portraits] moteur inconnu : %s (aucun, local ou en_ligne)", json.dumps(moteur))
    return Aucun()
