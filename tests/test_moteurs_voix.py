"""Moteurs de synthèse Piper, Pocket TTS et Edge (voix.py) et portraits.Local, sans modèle ni réseau (lot 7.2) :
les paquets piper, pocket_tts, edge_tts, torch et diffusers sont remplacés dans `sys.modules`."""
import io
import json
import sys
import wave
from types import SimpleNamespace

import pytest

from pnj_parlant import portraits, voix
from pnj_parlant.portraits import PortraitIndisponible
from pnj_parlant.voix import VoixIndisponible


def lire_wav(octets):
    with wave.open(io.BytesIO(octets)) as w:
        return w.getnchannels(), w.getsampwidth(), w.getframerate(), w.readframes(w.getnframes())


# --- Piper ---------------------------------------------------------------------------------------
class FauxPiperVoice:
    chargees = []

    def __init__(self, chemin):
        self.chemin = chemin
        self.appels = []

    @classmethod
    def load(cls, chemin):
        v = cls(chemin)
        cls.chargees.append(v)
        return v

    def synthesize_wav(self, texte, wav_file, syn_config=None):
        self.appels.append((texte, syn_config))
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(22050)
        wav_file.writeframes(b"\x01\x00" * 4)


class FausseConfigPiper:
    def __init__(self, speaker_id=None, length_scale=1.0):
        self.speaker_id, self.length_scale = speaker_id, length_scale


@pytest.fixture
def piper(tmp_path, monkeypatch):
    """Piper avec un faux paquet et un dossier de voix : siwis (1 locuteur), upmc (2), sans-json, json abîmé."""
    FauxPiperVoice.chargees = []
    monkeypatch.setitem(sys.modules, "piper", SimpleNamespace(PiperVoice=FauxPiperVoice,
                                                              SynthesisConfig=FausseConfigPiper))
    dossier = tmp_path / "voices"
    dossier.mkdir()
    for nom, infos in [("fr_FR-siwis-medium", {"num_speakers": 1}), ("fr_FR-upmc-medium", {"num_speakers": 2}),
                       ("sans-json", None), ("abime", "pas du json")]:
        (dossier / f"{nom}.onnx").write_bytes(b"onnx")
        if infos is not None:
            (dossier / f"{nom}.onnx.json").write_text(infos if isinstance(infos, str) else json.dumps(infos))
    genres = {"fr_FR-siwis-medium": "feminin", "fr_FR-upmc-medium": {"feminin": [0], "masculin": [1]}}
    return voix.Piper({"genres": genres}, tmp_path)


class TestPiper:
    def test_catalogue_et_genres(self, piper):
        catalogue = piper.catalogue()
        assert [(v["name"], v["speaker"], g) for v, g in catalogue] == [
            ("abime", 0, None), ("fr_FR-siwis-medium", 0, "feminin"), ("fr_FR-upmc-medium", 0, "feminin"),
            ("fr_FR-upmc-medium", 1, "masculin"), ("sans-json", 0, None)]
        assert catalogue[1][0]["label"] == "siwis · locuteur 0"

    def test_synthese_wav(self, piper):
        audio, mime = piper.synthese("Bonjour.", {"name": "fr_FR-siwis-medium", "length_scale": 1.2})
        assert mime == "audio/wav" and lire_wav(audio)[:3] == (1, 2, 22050)
        texte, config = piper._cache["fr_FR-siwis-medium"].appels[0]
        assert texte == "Bonjour." and config.length_scale == 1.2 and config.speaker_id is None

    def test_locuteur_transmis_seulement_pour_une_voix_multi_locuteurs(self, piper):
        piper.synthese("a", {"name": "fr_FR-upmc-medium", "speaker": 1})
        assert piper._cache["fr_FR-upmc-medium"].appels[0][1].speaker_id == 1
        piper.synthese("a", {"name": "fr_FR-siwis-medium", "speaker": 1})
        assert piper._cache["fr_FR-siwis-medium"].appels[0][1].speaker_id is None

    def test_voix_chargee_une_fois(self, piper):
        for _ in range(3):
            piper.synthese("a", {"name": "sans-json"})
        assert len(FauxPiperVoice.chargees) == 1

    @pytest.mark.parametrize("nom", ["inconnue", "../hors-dossier", None, 12, ["x"]])
    def test_voix_inconnue_ou_chemin_arbitraire(self, piper, nom):
        with pytest.raises(VoixIndisponible):
            piper.synthese("a", {"name": nom})
        assert FauxPiperVoice.chargees == []

    def test_sans_le_paquet(self, tmp_path, monkeypatch):
        monkeypatch.setitem(sys.modules, "piper", None)
        moteur = voix.Piper({}, tmp_path)
        assert moteur.catalogue() == []
        with pytest.raises(VoixIndisponible):
            moteur.synthese("a", {"name": "x"})

    def test_prechauffer_ne_fait_rien(self, piper):
        assert piper.prechauffer() is None and FauxPiperVoice.chargees == []


# --- Pocket TTS ----------------------------------------------------------------------------------
class Tableau:
    """Tient lieu du tenseur de Pocket TTS : clamp, produit, short, numpy et tobytes renvoient les octets prévus."""

    def clamp(self, bas, haut):
        return self

    def __mul__(self, n):
        assert n == 32767
        return self

    def short(self):
        return self

    def numpy(self):
        return self

    def tobytes(self):
        return b"\x05\x00\x06\x00"


class FauxModelePocket:
    sample_rate = 24000

    def __init__(self):
        self.etats, self.generations = [], []
        self.voix_cassees = set()

    def get_state_for_audio_prompt(self, nom):
        if nom in self.voix_cassees:
            raise OSError("voix non téléchargée")
        self.etats.append(nom)
        return f"etat-{nom}"

    def generate_audio(self, etat, texte):
        self.generations.append((etat, texte))
        return Tableau()


@pytest.fixture
def pocket(tmp_path, monkeypatch):
    modele = FauxModelePocket()
    charges = []

    def load_model(language):
        charges.append(language)
        return modele
    monkeypatch.setitem(sys.modules, "pocket_tts", SimpleNamespace(TTSModel=SimpleNamespace(load_model=load_model)))
    moteur = voix.Pocket({"genres": {"estelle": "feminin", "marius": "masculin"}}, tmp_path)
    moteur.faux, moteur.charges = modele, charges
    return moteur


class TestPocket:
    def test_catalogue(self, pocket):
        assert [(v["name"], v["label"], g) for v, g in pocket.catalogue()] == [
            ("estelle", "Estelle", "feminin"), ("marius", "Marius", "masculin")]

    def test_genres_par_defaut(self, tmp_path, pocket):
        assert voix.Pocket({}, tmp_path).genres == voix.POCKET_GENRES

    def test_synthese_charge_le_modele_au_premier_appel(self, pocket):
        audio, mime = pocket.synthese("Salut.", {"name": "estelle"})
        assert mime == "audio/wav" and pocket.charges == ["french"]
        assert lire_wav(audio) == (1, 2, 24000, b"\x05\x00\x06\x00")
        assert pocket.faux.generations == [("etat-estelle", "Salut.")]
        pocket.synthese("Encore.", {"name": "estelle"})
        assert pocket.charges == ["french"] and pocket.faux.etats == ["estelle"]  # modèle et voix en cache

    @pytest.mark.parametrize("nom", ["inconnue", None, 3])
    def test_voix_inconnue(self, pocket, nom):
        with pytest.raises(VoixIndisponible):
            pocket.synthese("a", {"name": nom})

    def test_echec_du_modele_devient_voix_indisponible(self, pocket):
        pocket.faux.voix_cassees.add("estelle")
        with pytest.raises(VoixIndisponible, match="OSError"):
            pocket.synthese("a", {"name": "estelle"})

    def test_prechauffer_ecarte_les_voix_indisponibles(self, pocket, caplog):
        pocket.faux.voix_cassees.add("marius")
        pocket.prechauffer()
        assert [v["name"] for v, _ in pocket.catalogue()] == ["estelle"]
        assert "marius" in caplog.text and pocket.faux.etats == ["estelle"]

    def test_sans_le_paquet(self, tmp_path, monkeypatch):
        monkeypatch.setitem(sys.modules, "pocket_tts", None)
        moteur = voix.Pocket({}, tmp_path)
        assert moteur.catalogue() == []
        with pytest.raises(VoixIndisponible):
            moteur.synthese("a", {"name": "estelle"})


# --- Edge ----------------------------------------------------------------------------------------
class FauxEdge:
    """Remplace le module edge_tts : garde chaque Communicate demandé."""
    demandes = []
    morceaux = [{"type": "WordBoundary", "data": b"ignore"}, {"type": "audio", "data": b"mp3-"},
                {"type": "audio", "data": b"fin"}]
    erreur = None

    class Communicate:
        def __init__(self, texte, voix, rate, pitch):
            FauxEdge.demandes.append({"texte": texte, "voix": voix, "rate": rate, "pitch": pitch})

        def stream_sync(self):
            if FauxEdge.erreur:
                raise FauxEdge.erreur
            return iter(FauxEdge.morceaux)


@pytest.fixture
def edge(tmp_path, monkeypatch):
    FauxEdge.demandes, FauxEdge.erreur = [], None
    FauxEdge.morceaux = [{"type": "WordBoundary", "data": b"ignore"}, {"type": "audio", "data": b"mp3-"},
                         {"type": "audio", "data": b"fin"}]
    monkeypatch.setitem(sys.modules, "edge_tts", FauxEdge)
    return voix.Edge({}, tmp_path)


class TestEdge:
    def test_catalogue(self, edge):
        catalogue = dict((v["name"], (v["label"], g)) for v, g in edge.catalogue())
        assert catalogue["fr-FR-DeniseNeural"] == ("Denise (FR)", "feminin")
        assert catalogue["fr-FR-RemyMultilingualNeural"] == ("Remy (FR)", "masculin")
        assert catalogue["fr-BE-GerardNeural"][0] == "Gerard (BE)"

    def test_synthese_garde_seulement_l_audio(self, edge):
        audio, mime = edge.synthese("Bonjour.", {"name": "fr-FR-DeniseNeural"})
        assert (audio, mime) == (b"mp3-fin", "audio/mpeg")
        assert FauxEdge.demandes[0] == {"texte": "Bonjour.", "voix": "fr-FR-DeniseNeural", "rate": "+0%",
                                        "pitch": "+0Hz"}

    @pytest.mark.parametrize(("echelle", "timbre", "rate", "pitch"), [
        (1.25, "grave", "-20%", "-8Hz"),   # débit lent : length_scale 1,25 → 80 % de la vitesse
        (0.8, "aigu", "+25%", "+8Hz"),      # débit rapide
        (1.0, "moyen", "+0%", "+0Hz"),
        (5.0, None, "-50%", "+0Hz"),        # échelle bornée à 2
        ("abc", None, "+0%", "+0Hz"),       # illisible : débit normal
    ])
    def test_debit_et_hauteur_de_la_fiche(self, edge, echelle, timbre, rate, pitch):
        edge.synthese("a", {"name": "fr-FR-DeniseNeural", "length_scale": echelle, "timbre": timbre})
        assert (FauxEdge.demandes[0]["rate"], FauxEdge.demandes[0]["pitch"]) == (rate, pitch)

    @pytest.mark.parametrize("nom", ["fr-FR-Inconnue", None, 4])
    def test_voix_inconnue(self, edge, nom):
        with pytest.raises(VoixIndisponible):
            edge.synthese("a", {"name": nom})
        assert FauxEdge.demandes == []

    def test_reseau_coupe(self, edge):
        FauxEdge.erreur = ConnectionError("hors ligne")
        with pytest.raises(VoixIndisponible, match="ConnectionError"):
            edge.synthese("a", {"name": "fr-FR-DeniseNeural"})

    def test_aucun_son(self, edge):
        FauxEdge.morceaux = [{"type": "WordBoundary", "data": b"x"}]
        with pytest.raises(VoixIndisponible, match="aucun son"):
            edge.synthese("a", {"name": "fr-FR-DeniseNeural"})

    def test_sans_le_paquet(self, tmp_path, monkeypatch):
        monkeypatch.setitem(sys.modules, "edge_tts", None)
        moteur = voix.Edge({}, tmp_path)
        assert moteur.catalogue() == []
        with pytest.raises(VoixIndisponible):
            moteur.synthese("a", {"name": "fr-FR-DeniseNeural"})


# --- portraits.Local -----------------------------------------------------------------------------
class FausseImage:
    def __init__(self, taille=None):
        self.taille = taille

    def save(self, tampon, format):
        tampon.write(b"\x89PNG-" + format.encode() + (f"-{self.taille[0]}".encode() if self.taille else b""))

    def resize(self, taille, filtre):
        assert filtre == portraits.LANCZOS
        return FausseImage(taille)


class FauxPipe:
    def __init__(self):
        self.appels, self.appareil, self.options = [], None, []
        self.vae = SimpleNamespace(enable_tiling=lambda: self.options.append("tuiles"))

    def to(self, appareil):
        self.appareil = appareil
        self.deplacements = getattr(self, "deplacements", []) + [appareil]
        return self

    def enable_attention_slicing(self):
        self.options.append("slicing")

    def enable_model_cpu_offload(self):
        self.options.append("delestage")


    def set_progress_bar_config(self, disable):
        self.options.append(f"barre-{disable}")

    def __call__(self, **kwargs):
        self.appels.append(kwargs)
        return SimpleNamespace(images=[kwargs.get("image") or FausseImage()])  # img2img : rend l'image reçue


@pytest.fixture
def sd(monkeypatch):
    """Faux torch et diffusers ; `sd.pipe` est le pipeline chargé, `sd.cuda` choisit l'appareil automatique."""
    etat = SimpleNamespace(pipe=FauxPipe(), cuda=False, chargements=[], erreur=None, graines=[], sans_fp16=False,
                           vides=[], affinage={"pipe": FauxPipe()})

    def from_pretrained(modele, torch_dtype, variant=None, **options):
        if etat.erreur:
            raise etat.erreur
        if variant and etat.sans_fp16:  # dépôt sans fichiers fp16 (diffusers lève OSError ou ValueError)
            raise ValueError("variant fp16 absente")
        etat.chargements.append((modele, torch_dtype, variant, *options))
        return etat.pipe

    def from_single_file(classe):
        def charger(chemin, torch_dtype, **options):
            etat.chargements.append((classe, chemin, torch_dtype, *options))
            return etat.pipe
        return SimpleNamespace(from_single_file=charger)
    torch = SimpleNamespace(
        float16="f16", float32="f32",
        cuda=SimpleNamespace(is_available=lambda: etat.cuda, empty_cache=lambda: etat.vides.append(1)),
        Generator=lambda device: SimpleNamespace(manual_seed=lambda g: etat.graines.append((device, g)) or "gen"))
    monkeypatch.setitem(sys.modules, "torch", torch)
    monkeypatch.setitem(sys.modules, "diffusers", SimpleNamespace(
        AutoPipelineForText2Image=SimpleNamespace(from_pretrained=from_pretrained),
        AutoPipelineForImage2Image=SimpleNamespace(from_pipe=lambda pipe: etat.affinage.__setitem__("de", pipe)
                                                   or etat.affinage["pipe"]),
        StableDiffusionPipeline=from_single_file("sd"), StableDiffusionXLPipeline=from_single_file("sdxl"),
        AutoencoderKL=SimpleNamespace(from_pretrained=lambda nom, torch_dtype: f"vae:{nom}")))
    monkeypatch.setattr(portraits.importlib.util, "find_spec", lambda nom: object())
    return etat


class TestPortraitLocal:
    def test_generation_sur_le_processeur(self, sd):
        local = portraits.Local({"etapes": 3, "taille": 256})
        assert local.disponible()
        assert local.generer("un nain", 42) == (b"\x89PNG-PNG", "png")
        assert sd.chargements == [("stabilityai/sd-turbo", "f32", "fp16")]
        assert sd.pipe.appareil == "cpu" and sd.pipe.options == ["barre-True"]
        assert sd.pipe.appels == [{"prompt": "un nain", "num_inference_steps": 3, "guidance_scale": 0.0,
                                   "width": 256, "height": 256, "generator": "gen"}]
        assert sd.graines == [("cpu", 42)]

    def test_cuda_automatique_demi_precision_et_decoupage(self, sd):
        sd.cuda = True
        portraits.Local({}).generer("x", 1)
        assert sd.chargements[0][1] == "f16" and sd.pipe.appareil == "cuda" and "slicing" in sd.pipe.options

    def test_appareil_force(self, sd):
        sd.cuda = True
        portraits.Local({"appareil": "cpu"}).generer("x", 1)
        assert sd.pipe.appareil == "cpu"

    def test_modele_charge_une_seule_fois(self, sd):
        local = portraits.Local({})
        local.generer("a", 1)
        local.generer("b", 2)
        assert len(sd.chargements) == 1 and len(sd.pipe.appels) == 2

    def test_modele_introuvable(self, sd):
        sd.erreur = OSError("hors ligne")
        with pytest.raises(PortraitIndisponible, match="introuvable.*télécharge"):
            portraits.Local({}).generer("x", 1)

    def test_paquets_absents(self, sd, monkeypatch):
        monkeypatch.setattr(portraits.importlib.util, "find_spec", lambda nom: None if nom == "diffusers" else object())
        local = portraits.Local({})
        assert not local.disponible()
        with pytest.raises(PortraitIndisponible, match="option portraits"):
            local.generer("x", 1)

    def test_sdxl_guidance_negatif_et_taille(self, sd):
        sd.cuda = True
        local = portraits.Local({"modele": "RunDiffusion/Juggernaut-XL-v9", "sdxl": {"etapes": 30}})
        local.generer("un nain", 7)
        appel = sd.pipe.appels[0]
        assert (appel["num_inference_steps"], appel["guidance_scale"], appel["width"]) == (30, 6.0, 1024)
        assert appel["negative_prompt"] == portraits.NEGATIF
        assert "slicing" not in sd.pipe.options  # SDXL sur une carte de 10 Go : attention entière, plus rapide

    def test_variante_fp16_absente(self, sd):
        sd.sans_fp16 = True  # Juggernaut XL, RealVisXL… ne publient pas de fichiers fp16 séparés
        portraits.Local({"modele": "SG161222/RealVisXL_V5.0"}).generer("x", 1)
        assert sd.chargements == [("SG161222/RealVisXL_V5.0", "f32", None, "vae")]  # décodeur corrigé (VAE_SDXL)

    def test_fichier_unique_et_vae(self, sd):
        portraits.Local({"modele": "/modeles/juggernautXL.safetensors", "vae": "madebyollin/sdxl-vae-fp16-fix"}
                        ).generer("x", 1)
        assert sd.chargements == [("sdxl", "/modeles/juggernautXL.safetensors", "f32", "vae")]
        portraits.Local({"modele": "C:/sd/dreamshaper.safetensors", "famille": "turbo"}).generer("x", 1)
        assert sd.chargements[-1][0] == "sd"

    def test_delestage_petite_carte(self, sd):
        sd.cuda = True
        portraits.Local({"modele": "stabilityai/stable-diffusion-xl-base-1.0", "delester": True}).generer("x", 3)
        assert sd.pipe.appareil is None  # pas de .to("cuda") : accelerate déplace les sous-modèles
        assert {"delestage", "tuiles", "slicing"} <= set(sd.pipe.options)
        assert sd.graines == [("cpu", 3)]  # générateur sur le processeur avec le délestage

    def test_dechargement_apres_inactivite(self, sd):
        minuteurs = []

        class Minuteur:
            def __init__(self, delai, action):
                self.delai, self.action, self.annule = delai, action, False
                minuteurs.append(self)

            def start(self):
                pass

            def cancel(self):
                self.annule = True
        sd.cuda = True
        local = portraits.Local({"liberer_apres": 5}, minuteur=Minuteur)
        local.generer("a", 1)
        assert local.charge() and minuteurs[0].delai == 300
        local.generer("b", 2)  # une nouvelle image repousse l'échéance
        assert minuteurs[0].annule and len(minuteurs) == 2 and len(sd.chargements) == 1
        minuteurs[1].action()  # délai écoulé
        assert not local.charge() and sd.vides == [1]
        local.generer("c", 3)  # rechargé à la demande
        assert len(sd.chargements) == 2
        local.decharger()
        local.decharger()  # déjà déchargé : rien
        assert sd.vides == [1, 1]

    def test_jamais_decharge_si_zero(self, sd):
        local = portraits.Local({"liberer_apres": 0}, minuteur=lambda *a: pytest.fail("minuteur armé"))
        local.generer("a", 1)
        assert local.charge()

    def test_carte_utilisee(self, sd):
        assert not portraits.Local({"appareil": "cpu"}).utilise_la_carte()
        assert portraits.Local({"appareil": "cuda"}).utilise_la_carte()
        local = portraits.Local({})
        assert local.utilise_la_carte()  # « auto » avec torch : supposé, avant le chargement
        local.generer("x", 1)  # sd.cuda faux : chargé sur le processeur
        assert not local.utilise_la_carte()

    def test_qualite_super_deux_passes(self, sd):
        sd.cuda = True
        local = portraits.Local({"modele": "RunDiffusion/Juggernaut-XL-v9"})
        assert local.generer("un nain", 5, "super") == (b"\x89PNG-PNG-1536", "png")
        affinage = sd.affinage["pipe"]
        assert sd.affinage["de"] is sd.pipe  # même pipeline : mêmes poids, pas de mémoire en plus
        appel = affinage.appels[0]
        assert appel["strength"] == portraits.FORCE and appel["image"].taille == (1536, 1536)
        assert "width" not in appel and appel["num_inference_steps"] == 28 and "negative_prompt" in appel
        assert {"tuiles", "barre-True"} <= set(affinage.options) and sd.graines == [("cuda", 5), ("cuda", 5)]
        local.generer("un nain", 5)  # qualité normale : une seule passe
        assert len(affinage.appels) == 1 and len(sd.pipe.appels) == 2

    def test_qualite_super_turbo_et_reglages(self, sd):
        local = portraits.Local({"super_agrandir": 1.5, "super_force": 0.5})
        local.generer("x", 1, "super")
        appel = sd.affinage["pipe"].appels[0]
        assert appel["image"].taille == (768, 768) and appel["strength"] == 0.5
        assert appel["num_inference_steps"] == 4  # 4 × 0,5 = 2 étapes réellement refaites
        bornes = portraits.Local({"super_agrandir": 9, "super_force": "beaucoup"})
        assert (bornes.agrandir, bornes.force) == (portraits.AGRANDIR, portraits.FORCE)
        assert portraits.Local({"super_agrandir": 9}).agrandir == 2.0

    def test_vae_corrige_par_defaut_pour_sdxl(self, sd):
        assert portraits.Local({"modele": "RunDiffusion/Juggernaut-XL-v9"}).vae == portraits.VAE_SDXL
        assert portraits.Local({"modele": "RunDiffusion/Juggernaut-XL-v9", "vae": "aucun"}).vae == ""
        assert portraits.Local({}).vae == ""  # SD-Turbo garde le sien

    def test_gare_en_memoire_vive_puis_remis_sur_la_carte(self, sd):
        sd.cuda = True
        local = portraits.Local({"modele": "RunDiffusion/Juggernaut-XL-v9", "liberer_apres": 0})
        assert local.garer() is False  # rien de chargé
        local.generer("a", 1)
        assert local.garer() is True and sd.pipe.appareil == "cpu" and sd.vides == [1]
        assert local.garer() is False  # déjà garé
        assert local.charge()  # toujours chargé : pas relu sur le disque
        local.generer("b", 2)
        assert sd.pipe.deplacements == ["cuda", "cpu", "cuda"] and len(sd.chargements) == 1

    def test_rien_a_garer_sur_le_processeur_ou_en_delestage(self, sd):
        processeur = portraits.Local({"appareil": "cpu", "liberer_apres": 0})
        processeur.generer("a", 1)
        assert processeur.garer() is False
        sd.cuda = True
        delestage = portraits.Local({"delester": True, "liberer_apres": 0})
        delestage.generer("a", 1)
        assert delestage.garer() is False  # accelerate le garde déjà hors de la carte
