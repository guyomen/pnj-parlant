"""Portraits des PNJ : description pour le générateur, moteurs, stockage dans la banque, routes."""
import io
import json
import urllib.error
import urllib.request
import zipfile

import pytest
from faux import PNG

from pnj_parlant import portraits
from pnj_parlant.banque import Banque
from pnj_parlant.moteurs import MoteurIndisponible
from pnj_parlant.portraits import (
    STYLE,
    STYLES,
    EnLigne,
    PortraitIndisponible,
    prompt_portrait,
    style_valide,
    type_image,
)

BROM = {"nom": "Brom", "metier": "forgeron", "genre": "masculin", "apparence": "Un colosse au tablier brûlé.",
        "salutation": "Salut."}


class Langage:
    """Moteur de langage minimal : renvoie `reponse` (texte) ou lève l'exception donnée."""

    def __init__(self, reponse):
        self.reponse, self.demandes = reponse, []

    def fiche(self, system, demande, schema):
        self.demandes.append(demande)
        if isinstance(self.reponse, Exception):
            raise self.reponse
        return self.reponse


# --- Description du portrait -----------------------------------------------------------------
def test_prompt_traduit_par_le_modele_de_langage():
    langage = Langage('{"prompt": "a burly  blacksmith with a burnt apron"}')
    assert prompt_portrait(langage, BROM, "oil painting") == "oil painting, a burly blacksmith with a burnt apron"
    assert "Apparence : Un colosse au tablier brûlé." in langage.demandes[0] and "Brom" not in langage.demandes[0]


@pytest.mark.parametrize("reponse", [MoteurIndisponible("Ollama arrêté"), "pas du JSON", '{"autre": 1}', "[1]"])
def test_prompt_sans_modele_de_langage_tire_de_la_fiche(reponse):
    avertissements = []
    # genre en dernier : en tête, « man » l'emportait sur « squelette » (Oscar, de l'exemple Pré-Novice)
    assert prompt_portrait(Langage(reponse), BROM, "", avertissements.append) == \
        "forgeron, Un colosse au tablier brûlé., man"
    assert len(avertissements) == 1 and "fiche telle quelle" in avertissements[0]
    assert prompt_portrait(Langage(reponse), {"genre": "?"}) == f"{STYLE}, person"  # sans avertir : rien ne casse


def test_styles_de_dessin():
    assert list(STYLES) == ["peinture", "manga", "jdr80", "photo", "crayon"]
    assert all(nom and resume and "head and shoulders" in prompt for nom, resume, prompt in STYLES.values())
    assert [style_valide(s) for s in ("manga", " Photo ", "aquarelle", None)] == ["manga", "photo", "", ""]
    assert portraits.styles()[1] == {"id": "manga", "nom": "Manga", "resume": STYLES["manga"][1],
                                     "prompt": STYLES["manga"][2], "origine": "predefini"}
    assert style_valide("aquarelle", {"aquarelle": {}}) == "aquarelle"  # style créé pour l'univers


def test_type_image():
    assert type_image(PNG) == "png"
    assert type_image(b"\xff\xd8\xff\xe0...") == "jpg"
    assert type_image(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "webp"
    assert type_image(b"<html>") is None


# --- Moteurs -----------------------------------------------------------------------------------
def test_charger():
    assert portraits.Local({}).qualites == ("normale", "super")  # seul le moteur local fait la qualité « super »
    assert portraits.Aucun().qualites == EnLigne({}).qualites == ("normale",)
    assert isinstance(portraits.charger({}), portraits.Aucun)
    assert isinstance(portraits.charger({"moteur": "en_ligne"}), EnLigne)
    assert isinstance(portraits.charger({"moteur": "local"}), portraits.Local)
    assert isinstance(portraits.charger({"moteur": "dessin"}), portraits.Aucun)
    with pytest.raises(PortraitIndisponible):
        portraits.Aucun().generer("x", 1)


def test_local_sans_paquets(monkeypatch):
    local = portraits.Local({})
    monkeypatch.setattr(local, "disponible", lambda: False)
    with pytest.raises(PortraitIndisponible, match="option portraits"):
        local.generer("x", 1)


class Reponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def test_en_ligne(monkeypatch):
    moteur = EnLigne({"taille": 256})
    adresse = moteur.adresse("a dwarf, oil painting", 7)
    assert adresse.startswith("https://image.pollinations.ai/prompt/a%20dwarf%2C%20oil%20painting?")
    assert "width=256" in adresse and "seed=7" in adresse and "nologo=true" in adresse
    demandes = []
    monkeypatch.setattr(urllib.request, "urlopen", lambda r, timeout: demandes.append(r) or Reponse(PNG))
    assert moteur.generer("a dwarf", 7) == (PNG, "png")
    assert demandes[0].get_header("User-agent") == "pnj-parlant"

    monkeypatch.setattr(urllib.request, "urlopen", lambda r, timeout: Reponse(b"<html>quota</html>"))
    with pytest.raises(PortraitIndisponible, match="autre chose"):
        moteur.generer("a dwarf", 7)

    def coupe(r, timeout):
        raise OSError("réseau")
    monkeypatch.setattr(urllib.request, "urlopen", coupe)
    with pytest.raises(PortraitIndisponible, match="réseau"):
        moteur.generer("a dwarf", 7)


def erreur_http(code, retry_after=None):
    import email.message
    entetes = email.message.Message()
    if retry_after is not None:
        entetes["Retry-After"] = str(retry_after)
    return urllib.error.HTTPError("https://image.pollinations.ai/", code, "limite", entetes, io.BytesIO(b"{}"))


def test_en_ligne_limite_gratuite(monkeypatch):
    attentes = []
    moteur = EnLigne({}, dormir=attentes.append)
    reponses = [erreur_http(402, 18), Reponse(PNG)]

    def urlopen(r, timeout):
        rep = reponses.pop(0)
        if isinstance(rep, Exception):
            raise rep
        return rep
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert moteur.generer("a dwarf", 1) == (PNG, "png") and attentes == [18.0]  # attendu puis réessayé

    reponses[:] = [erreur_http(429, 300)]  # attente trop longue : message clair, sans attendre
    with pytest.raises(PortraitIndisponible, match="réessayez dans 300 s"):
        moteur.generer("a dwarf", 1)
    reponses[:] = [erreur_http(402, 10), erreur_http(402, 40)]  # encore limité après l'attente
    with pytest.raises(PortraitIndisponible, match="réessayez dans 40 s"):
        moteur.generer("a dwarf", 1)
    reponses[:] = [erreur_http(500)]
    with pytest.raises(PortraitIndisponible, match="erreur 500"):
        moteur.generer("a dwarf", 1)
    assert attentes == [18.0, 10.0]


# --- Banque : stockage, export, import -------------------------------------------------------
@pytest.fixture
def banque(tmp_path):
    return Banque(tmp_path / "pnj")


def test_portrait_suit_la_fiche(banque):
    npc_id = banque.ajouter(BROM)
    assert banque.portrait(npc_id) is None and banque.lire(npc_id)["portrait"] == 0
    banque.enregistrer_portrait(npc_id, b"\xff\xd8\xff jpeg", "jpg")
    banque.enregistrer_portrait(npc_id, PNG, "png")  # remplace le précédent, quel que soit son format
    assert [p.name for p in banque.dossier.iterdir() if p.suffix != ".json"] == [f"{npc_id}.png"]
    version = banque.version_portrait(npc_id)
    assert version > 0 and banque.lire(npc_id)["portrait"] == banque.liste()[0]["portrait"] == version
    banque.ecrire(npc_id, banque.lire(npc_id))  # « portrait » n'est pas écrit dans la fiche
    assert "portrait" not in json.loads(banque.chemin(npc_id).read_text(encoding="utf-8"))
    with pytest.raises(ValueError):
        banque.enregistrer_portrait("../x", PNG, "png")
    assert banque.supprimer(npc_id) and banque.portrait(npc_id) is None  # supprimé avec le PNJ
    assert banque.portrait("../x") is None


def test_export_et_import_avec_portraits(banque, tmp_path):
    npc_id = banque.ajouter(BROM)
    banque.enregistrer_portrait(npc_id, PNG, "png")
    archive = zipfile.ZipFile(io.BytesIO(banque.exporter_zip()))
    assert f"{npc_id}.png" in archive.namelist()

    autre = Banque(tmp_path / "autre")
    fichiers = {n: archive.read(n) for n in archive.namelist()}
    fichiers.update({"inconnu-0001.png": PNG, "faux-0002.jpg": b"<html>",
                     "Brom (copie).json": json.dumps(BROM).encode(),
                     "Brom (copie).jpeg": b"\xff\xd8\xff jpeg"})
    r = autre.importer(fichiers)
    assert sorted(r["ignores"]) == ["faux-0002.jpg", "inconnu-0001.png"]  # sans fiche, ou pas une image
    assert autre.portrait(npc_id).read_bytes() == PNG
    copie = next(n for n in autre.liste() if n["id"] != npc_id)
    assert copie["portrait"] and autre.portrait(copie["id"]).suffix == ".jpg"  # suit la fiche renommée
    assert autre.vider() == 2
    assert [p for p in autre.dossier.iterdir() if p.suffix != ".json"] == []  # portraits supprimés avec les PNJ


def test_import_remplace_l_ancien_portrait(banque):
    npc_id = banque.ajouter(BROM)
    banque.enregistrer_portrait(npc_id, PNG, "png")
    banque.importer({f"{npc_id}.json": json.dumps(BROM).encode()}, remplacer=False)
    assert banque.portrait(npc_id) is None


# --- Routes ------------------------------------------------------------------------------------
def test_routes_du_portrait(client, portraits, ctx):
    npc_id = client.post("/api/bank", json=BROM).get_json()["id"]
    assert client.get("/api/config").get_json()["portraits"] == "faux"
    assert client.get(f"/api/bank/{npc_id}/portrait").status_code == 404

    r = client.post(f"/api/bank/{npc_id}/portrait", json={**BROM, "apparence": "Un nain chauve."})
    assert r.status_code == 200 and "Un nain chauve." in r.get_json()["prompt"]  # fiche en cours d'édition
    assert portraits.prompts[0] == r.get_json()["prompt"] and portraits.prompts[0].startswith(STYLE)
    version = r.get_json()["portrait"]
    assert version == client.get("/api/bank").get_json()[0]["portrait"]
    assert version == client.get(f"/api/bank/{npc_id}").get_json()["portrait"]
    image = client.get(f"/api/bank/{npc_id}/portrait?v={version}")
    assert image.status_code == 200 and image.data == PNG and image.mimetype == "image/png"
    assert image.cache_control.max_age == 86400  # adresse versionnée : gardée en cache
    assert client.get(f"/api/bank/{npc_id}/portrait").cache_control.max_age == 0

    assert client.delete(f"/api/bank/{npc_id}/portrait").status_code == 200
    assert client.delete(f"/api/bank/{npc_id}/portrait").status_code == 404
    assert client.post("/api/bank/inconnu-0000/portrait").status_code == 404


def test_portrait_au_style_du_scenario(client, portraits, cfg):
    npc_id = client.post("/api/bank", json=BROM).get_json()["id"]
    assert [s["id"] for s in client.get("/api/styles").get_json()["portraits"]] == list(STYLES)
    client.put("/api/scenario", json={"monde": "Valmer.", "style_portrait": "crayon"})
    client.post(f"/api/bank/{npc_id}/portrait")
    assert portraits.prompts[-1].startswith(STYLES["crayon"][2])
    client.put("/api/scenario", json={"monde": "Valmer.", "style_portrait": "inconnu"})  # → style par défaut
    client.post(f"/api/bank/{npc_id}/portrait")
    assert portraits.prompts[-1].startswith(STYLE)


def test_style_par_defaut_de_config(tmp_path, moteurs, tts, portraits):
    from faux import FausseReconnaissance

    from pnj_parlant.config import Config
    from pnj_parlant.serveur import create_app
    app = create_app(Config({"portraits": {"style": "watercolor"}, "banque": {"dossier": "pnj"}}, tmp_path),
                     moteurs=moteurs, tts=tts, reconnaissance=FausseReconnaissance(), portraits=portraits)
    client = app.test_client()
    npc_id = client.post("/api/bank", json=BROM).get_json()["id"]
    client.post(f"/api/bank/{npc_id}/portrait")
    assert portraits.prompts[-1].startswith("watercolor, ")


def test_portrait_erreurs(client, portraits):
    npc_id = client.post("/api/bank", json=BROM).get_json()["id"]
    portraits.erreur = PortraitIndisponible("Réseau coupé.")
    r = client.post(f"/api/bank/{npc_id}/portrait")
    assert r.status_code == 503 and r.get_json()["error"] == "Réseau coupé."
    portraits.actif = False
    assert client.post(f"/api/bank/{npc_id}/portrait").status_code == 400
    assert client.get("/api/config").get_json()["portraits"] is None


def test_portrait_d_un_pnj_supprime_pendant_la_generation(client, portraits, ctx):
    npc_id = client.post("/api/bank", json=BROM).get_json()["id"]
    generer = portraits.generer

    def generer_puis_supprimer(prompt, graine, qualite="normale"):
        resultat = generer(prompt, graine, qualite)
        client.delete(f"/api/bank/{npc_id}")  # le MJ supprime le PNJ pendant les 60 s de génération
        return resultat
    portraits.generer = generer_puis_supprimer
    assert client.post(f"/api/bank/{npc_id}/portrait").status_code == 404
    assert ctx.banque.portrait(npc_id) is None


# --- Familles de modèles et libération de la mémoire vidéo ---------------------------------------
def test_famille_du_modele():
    assert portraits.famille_du_modele("stabilityai/sd-turbo") == "turbo"
    assert portraits.famille_du_modele("stabilityai/sdxl-turbo") == "turbo"
    assert portraits.famille_du_modele("ByteDance/SDXL-Lightning") == "turbo"
    assert portraits.famille_du_modele("RunDiffusion/Juggernaut-XL-v9") == "sdxl"
    assert portraits.famille_du_modele("stabilityai/sd-turbo", "sdxl") == "sdxl"  # famille imposée
    assert portraits.famille_du_modele("x", "inconnue") == "sdxl"


def test_reglages_generation():
    assert portraits.reglages_generation({}) == {"famille": "turbo", "etapes": 2, "guidance": 0.0, "taille": 512,
                                                 "negatif": ""}
    # ancien config.toml : etapes et taille de [portraits.local] valent pour Turbo seulement
    assert portraits.reglages_generation({"etapes": 4, "taille": 640})["etapes"] == 4
    sdxl = portraits.reglages_generation({"modele": "stabilityai/stable-diffusion-xl-base-1.0", "etapes": 2})
    assert (sdxl["famille"], sdxl["etapes"], sdxl["guidance"], sdxl["taille"]) == ("sdxl", 28, 6.0, 1024)
    assert sdxl["negatif"] == portraits.NEGATIF
    propre = portraits.reglages_generation({"famille": "sdxl", "sdxl": {"etapes": 35, "guidance": 5.5,
                                                                         "taille": 1000, "negatif": "ugly"}})
    assert (propre["etapes"], propre["guidance"], propre["taille"], propre["negatif"]) == (35, 5.5, 960, "ugly")
    borne = portraits.reglages_generation({"famille": "sdxl", "sdxl": {"etapes": 0, "guidance": 99, "taille": 9000}})
    assert (borne["etapes"], borne["guidance"], borne["taille"]) == (1, 30.0, 2048)
    illisible = portraits.reglages_generation({"famille": "sdxl", "sdxl": {"etapes": "beaucoup"}})
    assert illisible["etapes"] == 28


class PortraitsSurLaCarte:
    """Faux moteur local : calcule sur la carte graphique et note l'ordre des appels dans `journal`."""
    nom = "local"

    def __init__(self, journal):
        self.journal = journal

    def disponible(self):
        return True

    def utilise_la_carte(self):
        return True

    def generer(self, prompt, graine, qualite="normale"):
        self.journal.append("image")
        return PNG, "png"


@pytest.mark.parametrize("liberer", [True, False])
def test_ollama_decharge_avant_le_portrait(tmp_path, moteurs, tts, liberer):
    from faux import FausseReconnaissance

    from pnj_parlant.config import Config
    from pnj_parlant.serveur import create_app
    journal = []
    fiche = moteurs.fiche
    moteurs.fiche = lambda *a: journal.append("prompt") or fiche(*a)
    moteurs.decharger_ollama = lambda: journal.append("ollama déchargé") or ["faux"]
    cfg = Config({"portraits": {"local": {"liberer_ollama": liberer}}, "banque": {"dossier": "pnj"}}, tmp_path)
    client = create_app(cfg, moteurs=moteurs, tts=tts, reconnaissance=FausseReconnaissance(),
                        portraits=PortraitsSurLaCarte(journal)).test_client()
    npc_id = client.post("/api/bank", json=BROM).get_json()["id"]
    assert client.post(f"/api/bank/{npc_id}/portrait").status_code == 200
    av_id = client.post("/api/aventuriers", json={"nom": "Lia", "apparence": "Elfe rousse."}).get_json()["id"]
    assert client.post(f"/api/aventuriers/{av_id}/portrait").status_code == 200
    attendu = ["prompt", "ollama déchargé", "image"] if liberer else ["prompt", "image"]
    assert journal == attendu * 2  # le prompt est écrit par le modèle de langage avant qu'on le décharge


def test_portraits_en_ligne_sans_dechargement(ctx, moteurs):
    moteurs.decharger_ollama = lambda: pytest.fail("Ollama déchargé pour rien")
    assert ctx.liberer_pour_portrait() == []  # FauxPortraits n'a pas utilise_la_carte


def test_qualite_super(client, portraits):
    assert client.get("/api/config").get_json()["portraits_super"] is True
    npc_id = client.post("/api/bank", json=BROM).get_json()["id"]
    assert client.post(f"/api/bank/{npc_id}/portrait?qualite=super").status_code == 200
    av_id = client.post("/api/aventuriers", json={"nom": "Lia", "apparence": "Elfe rousse."}).get_json()["id"]
    assert client.post(f"/api/aventuriers/{av_id}/portrait?qualite=super").status_code == 200
    assert client.post(f"/api/bank/{npc_id}/portrait").status_code == 200
    assert portraits.qualites_demandees == ["super", "super", "normale"]
    r = client.post(f"/api/bank/{npc_id}/portrait?qualite=ultra")
    assert r.status_code == 400 and "ultra" in r.get_json()["error"]
    assert len(portraits.prompts) == 3  # refusé avant d'écrire le prompt ou de générer


def test_qualite_super_absente_du_moteur_en_ligne(client, portraits):
    portraits.qualites = ("normale",)  # Pollinations : une seule qualité
    assert client.get("/api/config").get_json()["portraits_super"] is False
    npc_id = client.post("/api/bank", json=BROM).get_json()["id"]
    assert client.post(f"/api/bank/{npc_id}/portrait?qualite=super").status_code == 400




class PortraitsCharges(PortraitsSurLaCarte):
    """Modèle d'images chargé sur la carte (portraits faits juste avant la partie)."""

    def __init__(self, journal, carte=True):
        super().__init__(journal)
        self.charge_ = True
        self.carte = carte

    def charge(self):
        return self.charge_

    def utilise_la_carte(self):
        return self.carte

    def garer(self):
        if not self.charge_ or not self.carte:
            return False
        self.journal.append("images garées")
        self.charge_ = False
        return True


@pytest.mark.parametrize("dialogue, carte, attendu", [("local", True, True), ("lmstudio", True, True),
                                                      ("claude", True, False), ("local", False, False)])
def test_modele_d_images_rendu_avant_une_replique(ctx, client, moteurs, dialogue, carte, attendu):
    journal = []
    ctx.portraits = PortraitsCharges(journal, carte)
    moteurs.choix["dialogue"] = dialogue
    r = client.post("/api/npc/talk", json={"npc": BROM, "history": [{"speaker": None, "content": "Salut"}]})
    assert r.status_code == 200
    assert journal == (["images garées"] if attendu else [])
    assert ctx.liberer_pour_langage() is False  # déjà garé (ou rien à garer)


def test_carte_au_modele_de_langage_avant_la_description_du_portrait(ctx, client, moteurs):
    """Portraits à la suite : le modèle d'images, resté sur la carte, est garé avant que le modèle de langage écrive
    la description (sinon Ollama manque de mémoire vidéo), puis Ollama est déchargé avant l'image."""
    journal = []
    ctx.portraits = PortraitsCharges(journal)
    fiche = moteurs.fiche

    def ecrire(system, demande, schema):
        journal.append("prompt")
        portrait = "prompt" in schema["properties"]
        return json.dumps({"prompt": "a burly blacksmith"}) if portrait else fiche(system, demande, schema)
    moteurs.fiche = ecrire
    moteurs.decharger_ollama = lambda: journal.append("ollama déchargé") or ["faux"]
    npc_id = client.post("/api/bank", json=BROM).get_json()["id"]
    r = client.post(f"/api/bank/{npc_id}/portrait")
    assert r.status_code == 200 and r.get_json()["avertissement"] == ""
    assert journal == ["images garées", "prompt", "ollama déchargé", "image"]
    ctx.portraits.charge_ = True  # remis sur la carte par la génération
    journal.clear()
    assert client.post("/api/npc/generate", json={"role": "forgeron"}).status_code == 200
    assert journal == ["images garées", "prompt"]  # création d'une fiche : même chose


def test_avertissement_quand_la_description_retombe_sur_la_fiche(client, moteurs):
    moteurs.fiche_json = MoteurIndisponible("cudaMalloc failed: out of memory")
    npc_id = client.post("/api/bank", json=BROM).get_json()["id"]
    r = client.post(f"/api/bank/{npc_id}/portrait")
    assert r.status_code == 200 and "out of memory" in r.get_json()["avertissement"]
    av_id = client.post("/api/aventuriers", json={"nom": "Lia", "apparence": "Elfe rousse."}).get_json()["id"]
    assert "fiche telle quelle" in client.post(f"/api/aventuriers/{av_id}/portrait").get_json()["avertissement"]
