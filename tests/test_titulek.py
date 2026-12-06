# Titulky oken bez Qt (familiar/titulek.py, docs/titulky.md): šablony, git ze souborů, téma
# z titulku Claude Code, model stylu, reakce, uživatelské styly, přepisy a sekce [titulek].
import json, os, tomllib

import pytest

from familiar import config, fsm, hub, mood, paths, titulek as t


@pytest.fixture
def home(tmp_path, monkeypatch):
    for var in ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_RUNTIME_DIR"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    os.makedirs(tmp_path / "run", mode=0o700)
    t.vycisti_cache()
    return tmp_path


def K(**pole):
    return t.Kontext(**pole)


# --- šablona ---

def test_vychozi_sablona():
    k = K(projekt="familiar", podslozka="docs/obrazky", tema="Simulace antén a DPS")
    assert t.formatuj(t.SABLONA, k) == "familiar › docs/obrazky · Simulace antén a DPS"
    assert t.formatuj(t.SABLONA, K(projekt="familiar")) == "familiar"
    assert t.formatuj(t.SABLONA, K(projekt="familiar", tema="X")) == "familiar · X"
    assert t.formatuj(t.SABLONA, K()) == ""


def test_volitelny_usek_potrebuje_vsechna_pole():
    s = "{projekt}[ ({vetev} {kontext})]"
    assert t.formatuj(s, K(projekt="p", vetev="main")) == "p"
    assert t.formatuj(s, K(projekt="p", vetev="main", kontext="42 %")) == "p (main 42 %)"
    assert t.formatuj("[bez polí]", K()) == "bez polí"      # úsek bez polí se vypíše vždy


def test_vnorene_useky():
    s = "{projekt}[ · {tema}[ ({vetev})]]"
    assert t.formatuj(s, K(projekt="p", tema="T", vetev="dev")) == "p · T (dev)"
    assert t.formatuj(s, K(projekt="p", tema="T")) == "p · T"       # vnitřní vypadne sám
    assert t.formatuj(s, K(projekt="p", vetev="dev")) == "p"        # vnější bez tématu celý


def test_escapovani_a_nesparovane_zavorky():
    k = K(projekt="p", vetev="main")
    assert t.formatuj(r"\[{projekt}\] \{vetev\}", k) == "[p] {vetev}"
    assert t.formatuj(r"a \\ b", k) == "a \\ b"
    assert t.formatuj(r"c:\cesta", k) == r"c:\cesta"         # jiný backslash zůstane
    assert t.formatuj("{projekt} ] x", k) == "p ] x"          # osamělá ]
    assert t.formatuj("{projekt} [ {vetev}", k) == "p [ main"  # neuzavřený úsek doslovně
    assert t.formatuj("{projekt} [ {tema}", k) == "p ["
    assert t.formatuj("{ projekt } {} {PROJEKT}", k) == "{ projekt } {} {PROJEKT}"


def test_nezname_pole_zustane_doslovne():
    k = K(projekt="p")
    assert t.formatuj("{projekt} {preklep}", k) == "p {preklep}"
    assert t.formatuj("{projekt}[ {preklep}]", k) == "p {preklep}"     # úsek nezruší
    assert t.nezname_pole("{projekt} {preklep} {a_b}") == ["a_b", "preklep"]
    assert t.nezname_pole(t.SABLONA) == []


def test_ikona_pred_textem_nebo_v_poli():
    k = K(projekt="p", ikona="!")
    assert t.formatuj("{projekt}", k) == "! p"
    assert t.formatuj("{projekt} {ikona}", k) == "p !"
    assert t.formatuj("[{ikona} ]{projekt}", K(projekt="p")) == "p"
    assert t.formatuj("{tema}", K(ikona="…")) == "…"


def test_ridici_znaky_a_mezery():
    k = K(projekt="p\x1b]0;zlé\x07", tema="a\nb")
    out = t.formatuj("{projekt}  [{vetev}] {tema}", k)
    assert "\x1b" not in out and "\x07" not in out and "\n" not in out
    assert out == "p ]0;zlé a b"
    assert t.formatuj("  {projekt}  ", K(projekt="x")) == "x"


def test_text_okna_s_prepisem():
    k = K(projekt="p", tema="T", ikona="!")
    assert t.text_okna(t.SABLONA, k) == "! p · T"
    assert t.text_okna(t.SABLONA, k, {"text": "Anténa {F3.8} [x]"}) == "! Anténa {F3.8} [x]"
    assert t.text_okna(t.SABLONA, K(projekt="p"), {"text": "Anténa"}) == "Anténa"
    assert t.text_okna(t.SABLONA, k, {"sablona": "{tema}"}) == "! T"


def test_pole_maji_popis_a_kontext_je_ma_vsechna():
    assert set(t.POLE) == set(t.Kontext.__dataclass_fields__)
    assert all(isinstance(v, str) and v for v in t.POLE.values())


# --- git ze souborů ---

def repo(koren, head="ref: refs/heads/main\n", url=None):
    g = koren / ".git"
    g.mkdir(parents=True)
    (g / "HEAD").write_text(head)
    cfg = "[core]\n\tbare = false\n"
    if url:
        cfg += f'[remote "origin"]\n\turl = {url}\n\tfetch = +refs/heads/*:refs/remotes/origin/*\n'
    (g / "config").write_text(cfg)
    return g


def test_git_vetev_remote_a_podslozka(tmp_path):
    repo(tmp_path / "anteny", url="git@github.com:psvec/radar-f3.git")
    (tmp_path / "anteny" / "docs" / "obr").mkdir(parents=True)
    g = t.git_info(str(tmp_path / "anteny" / "docs" / "obr"), now=0)
    assert g == {"koren": str(tmp_path / "anteny"), "repo": "anteny", "remote": "radar-f3", "vetev": "main"}


def test_git_mimo_repo_a_neexistujici(tmp_path):
    (tmp_path / "x").mkdir()
    prazdne = {"koren": "", "repo": "", "remote": "", "vetev": ""}
    assert t.git_info(str(tmp_path / "x"), now=0) == prazdne
    assert t.git_info("", now=0) == prazdne
    assert t.git_info(str(tmp_path / "neni" / "tu"), now=0) == prazdne


def test_git_odpojena_head_a_vetev_s_lomitkem(tmp_path):
    repo(tmp_path / "a", head="3f2a9c81d0e4b5a6c7d8e9f00112233445566778\n")
    assert t.git_info(str(tmp_path / "a"), now=0)["vetev"] == "3f2a9c8"
    repo(tmp_path / "b", head="ref: refs/heads/feature/titulky\n")
    assert t.git_info(str(tmp_path / "b"), now=0)["vetev"] == "feature/titulky"
    repo(tmp_path / "c", head="nesmysl\n")
    assert t.git_info(str(tmp_path / "c"), now=0)["vetev"] == ""


def test_git_worktree(tmp_path):
    hlavni = repo(tmp_path / "familiar", url="https://github.com/psvec/familiar.git")
    wt = hlavni / "worktrees" / "titulky"
    wt.mkdir(parents=True)
    (wt / "HEAD").write_text("ref: refs/heads/titulky\n")
    (wt / "commondir").write_text("../..\n")
    (tmp_path / "familiar-titulky").mkdir()
    (tmp_path / "familiar-titulky" / ".git").write_text(f"gitdir: {wt}\n")
    g = t.git_info(str(tmp_path / "familiar-titulky"), now=0)
    assert g == {"koren": str(tmp_path / "familiar-titulky"), "repo": "familiar-titulky",
                 "remote": "familiar", "vetev": "titulky"}


def test_git_submodul_s_relativnim_gitdir(tmp_path):
    nad = repo(tmp_path / "nad", url="git@host:nad.git")
    m = nad / "modules" / "knihovna"
    m.mkdir(parents=True)
    (m / "HEAD").write_text("ref: refs/heads/stable\n")
    (m / "config").write_text('[remote "origin"]\n  url = "https://example.org/x/knihovna-c"\n')
    (tmp_path / "nad" / "knihovna" / "src").mkdir(parents=True)
    (tmp_path / "nad" / "knihovna" / ".git").write_text("gitdir: ../.git/modules/knihovna\n")
    g = t.git_info(str(tmp_path / "nad" / "knihovna" / "src"), now=0)
    assert g["koren"] == str(tmp_path / "nad" / "knihovna")
    assert g["remote"] == "knihovna-c" and g["vetev"] == "stable"


def test_git_rozbity_soubor_git_hleda_vys(tmp_path):
    repo(tmp_path / "r")
    (tmp_path / "r" / "pod").mkdir()
    (tmp_path / "r" / "pod" / ".git").write_text("nesmysl")
    assert t.git_info(str(tmp_path / "r" / "pod"), now=0)["koren"] == str(tmp_path / "r")


def test_git_cache_podle_mtime_head(tmp_path):
    g = repo(tmp_path / "r")
    cwd = str(tmp_path / "r")
    assert t.git_info(cwd, now=100)["vetev"] == "main"
    (g / "HEAD").write_text("ref: refs/heads/dev\n")
    os.utime(g / "HEAD", ns=(1, 1))
    assert t.git_info(cwd, now=101)["vetev"] == "main"          # do GIT_S z cache bez statu
    assert t.git_info(cwd, now=100 + t.GIT_S + 0.1)["vetev"] == "dev"


def test_git_cache_bez_statu(tmp_path, monkeypatch):
    repo(tmp_path / "r")
    cwd = str(tmp_path / "r")
    t.git_info(cwd, now=0)
    volani = []
    puvodni = os.stat
    monkeypatch.setattr(os, "stat", lambda *a, **k: volani.append(a) or puvodni(*a, **k))
    for i in range(20):
        t.git_info(cwd, now=i * 0.05)
    assert volani == []


def test_git_cache_mimo_repo_se_po_case_hleda_znovu(tmp_path):
    (tmp_path / "r").mkdir()
    cwd = str(tmp_path / "r")
    assert t.git_info(cwd, now=0)["koren"] == ""
    repo(tmp_path / "r")
    assert t.git_info(cwd, now=1)["koren"] == ""
    assert t.git_info(cwd, now=t.NEREPO_S + 1)["koren"] == cwd


def test_git_smazane_repo_nevyhodi(tmp_path):
    import shutil
    repo(tmp_path / "r")
    cwd = str(tmp_path / "r")
    t.git_info(cwd, now=0)
    shutil.rmtree(tmp_path / "r" / ".git")
    assert t.git_info(cwd, now=10)["koren"] == ""


@pytest.mark.parametrize("url, jmeno", [
    ("git@github.com:psvec/familiar.git", "familiar"), ("https://github.com/psvec/familiar", "familiar"),
    ("https://github.com/psvec/familiar.git/", "familiar"), ("ssh://git@host:22/a/b/repo.git", "repo"),
    ("git@host:repo.git", "repo"), ("/srv/git/projekt.git", "projekt"), ("", "")])
def test_jmeno_z_url(url, jmeno):
    assert t.jmeno_z_url(url) == jmeno


def test_origin_url_jen_ze_sekce_origin():
    text = ('[remote "upstream"]\n url = git@x:jiny.git\n[Remote "origin"] \n'
            '\tURL = git@x:muj.git ; komentář\n[branch "main"]\n url = nic\n')
    assert t._origin_url(text) == "git@x:muj.git"
    assert t._origin_url('[remote "upstream"]\n url = a\n') == ""


# --- téma z titulku Claude Code ---

@pytest.mark.parametrize("caption, tema", [
    ("✳ Simulace antén a DPS", "Simulace antén a DPS"),
    ("⠂ Refaktor hubu — Konsole", "Refaktor hubu"),
    ("⣾ Refaktor hubu", "Refaktor hubu"),
    ("✢ Oprava testů - kitty", "Oprava testů"),
    ("✶  Ladění – Alacritty", "Ladění"),
    ("· Téma | WezTerm", "Téma"),
    ("Claude Code", ""), ("✳ Claude Code", ""), ("✳ Claude Code — Konsole", ""), ("claude", ""),
    ("", ""), (None, ""), ("✳", ""),
    ("*args a **kwargs", "*args a **kwargs"),          # hvězdička bez mezery není ikona
    ("Téma — s pomlčkou — Konsole", "Téma — s pomlčkou"),
    ("Konsole", ""),
])
def test_tema_z_titulku(caption, tema):
    assert t.tema_z_titulku(caption) == tema


def test_tema_s_vlastnim_terminalem():
    assert t.tema_z_titulku("✳ Téma ~ MujTerm", "mujterm") == "Téma ~ MujTerm"   # ~ není oddělovač
    assert t.tema_z_titulku("✳ Téma - MujTerm", "mujterm") == "Téma"
    assert t.tema_z_titulku("✳ Téma — Console", "kgx") == "Téma"
    for proces in hub.TERMINALS:
        assert proces in t.NAZVY_TERMINALU


def test_je_nas():
    assert t.je_nas("familiar › docs · Téma — Konsole", "familiar › docs · Téma")
    assert t.je_nas("! familiar", "! familiar ")
    assert not t.je_nas("✳ Téma", "familiar")
    assert not t.je_nas("cokoli", "")


def test_pripona_kwinu_u_stejnych_titulku():
    """Review: KWin u oken se stejným titulkem připíše „ <2>“ a U+200E (LRM), u vzdálených
    klientů „ <@stroj>“; téma i náš text se musí poznat i tak."""
    lrm = "\u200e"
    assert t.tema_z_titulku("✳ Claude Code — Konsole <2>" + lrm) == ""
    assert t.tema_z_titulku("✳ Téma — Konsole <2>" + lrm, "konsole") == "Téma"
    assert t.tema_z_titulku("✳ Téma — Konsole <@stroj>" + lrm + " <3>" + lrm) == "Téma"
    assert t.tema_z_titulku("✳ Téma <12>") == "Téma"
    assert t.bez_pripony("<2>") == "<2>" and t.bez_pripony("a <b> — kitty") == "a <b>"
    assert t.je_nas("projekt · Téma — Konsole <2>" + lrm, "projekt · Téma", "konsole")
    assert t.tema_z_titulku("Téma\u200f") == "Téma"     # LRM/RLM jsou řídicí znaky


# --- model stylu, validace, reakce ---

def test_predvolby_jsou_platne_a_odlisne():
    assert list(t.PREDVOLBY) == ["nativni", "sklo", "aurora", "minimal", "terminal", "neon", "glitch", "plamen",
                                    "duha", "zlato", "pixel", "matrix", "led"]
    for sid, s in t.PREDVOLBY.items():
        styl, chyby = t.validuj_styl(s)
        assert chyby == [] and styl == s and s["id"] == sid and s["nazev"]
        r = s["reakce"]
        assert r[fsm.WAITING]["ikona"] == "!" and r[fsm.THINKING]["ikona"] in ("…", "...")
        for stav in (fsm.WAITING, fsm.ERROR, fsm.SUCCESS, fsm.SLEEPING):
            assert stav in r, (sid, stav)
    vzhled = {json.dumps({k: v for k, v in s.items() if k not in ("id", "nazev", "reakce")}, sort_keys=True)
              for s in t.PREDVOLBY.values()}
    assert len(vzhled) == len(t.PREDVOLBY)


def test_nativni_je_lista_bez_animace():
    n = t.PREDVOLBY["nativni"]
    assert n["pozadi"]["druh"] == "lista" and n["pismo"]["rodina"] == "" and not n["pismo"]["pixel"]
    for stav in t.STAVY:
        e = t.efektivni(n, stav, mood.KLID)
        # klidný text: jen přemýšlení a práce smí animovat (prosvit, dech), ostatní stavy stojí
        assert e["animace"]["druh"] in (("prosvit", "dech") if stav in (fsm.THINKING, fsm.WORKING) else ("zadna",))
        assert e["pozadi"]["druh"] == "lista"
    assert t.efektivni(n, fsm.IDLE, mood.KLID)["ikona"] == ""
    assert t.efektivni(n, fsm.WORKING, mood.KLID)["ikona"] == "⚙"


def test_reakce_predvoleb_na_stavy():
    for sid, s in t.PREDVOLBY.items():
        if sid == "nativni":
            continue
        cekani = t.efektivni(s, fsm.WAITING, mood.KLID)
        assert cekani["animace"]["druh"] == "pulz" or cekani["indikator"]["pulz"], sid   # tečka pulzuje
        chyba = t.efektivni(s, fsm.ERROR, mood.KLID)
        assert chyba["indikator"]["druh"] == "krizek", sid                                 # chyba = křížek
        if sid in ("pixel", "led"):                 # pixelové písmo: vektorový indikátor, ASCII ikona jen záloha
            assert chyba["ikona"] == "x", sid
        z = t.efektivni(s, fsm.SLEEPING, mood.KLID)
        klid = t.efektivni(s, fsm.IDLE, mood.KLID)
        assert (z["animace"]["rychlost"] < klid["animace"]["rychlost"] or z["animace"]["druh"] == "zadna"
                or z["vypln"]["pruhlednost"] < 1 or z["vypln"]["barvy"] != klid["vypln"]["barvy"]), sid


def test_vychozi_hodnoty_a_typy():
    s, chyby = t.validuj_styl({})
    assert chyby == [] and s == t.STYL_VYCHOZI and s is not t.STYL_VYCHOZI
    s, chyby = t.validuj_styl({"id": "muj", "vypln": {"smer": 45, "barvy": ["#AABBCC", "#11223344"]},
                               "animace": {"pixelovat": 2.0}})
    assert chyby == [] and s["vypln"]["smer"] == 45.0 and isinstance(s["vypln"]["smer"], float)
    assert s["vypln"]["barvy"] == ["#aabbcc", "#11223344"] and s["animace"]["pixelovat"] == 2
    assert isinstance(s["animace"]["pixelovat"], int) and s["nazev"] == "muj"


@pytest.mark.parametrize("cast, klic", [
    ({"vypln": {"druh": "laser"}}, "vypln.druh"),
    ({"vypln": {"barvy": []}}, "vypln.barvy"),
    ({"vypln": {"barvy": ["#fff"]}}, "vypln.barvy"),
    ({"vypln": {"barvy": ["#000000"] * 9}}, "vypln.barvy"),
    ({"vypln": {"pruhlednost": 1.5}}, "vypln.pruhlednost"),
    ({"obrys": {"barva": "red"}}, "obrys.barva"),
    ({"obrys": {"sirka": True}}, "obrys.sirka"),
    ({"zare": {"posun": [1, 2, 3]}}, "zare.posun"),
    ({"zare": {"druh": "zare", "sila": "silna"}}, "zare.sila"),
    ({"animace": {"rychlost": 0}}, "animace.rychlost"),
    ({"animace": {"pixelovat": 1.5}}, "animace.pixelovat"),
    ({"animace": {"druh": "tanec"}}, "animace.druh"),
    ({"pozadi": {"pres_celou": "ano"}}, "pozadi.pres_celou"),
    ({"pismo": {"rodina": 3}}, "pismo.rodina"),
    ({"pismo": {"velikost": float("nan")}}, "pismo.velikost"),
])
def test_spatna_hodnota_dostane_vychozi(cast, klic):
    s, chyby = t.validuj_styl({"id": "x", **cast})
    tab, k = klic.split(".")
    assert s[tab][k] == t.STYL_VYCHOZI[tab][k]
    assert len(chyby) == 1 and chyby[0].startswith(klic + " – ") and "použije se" in chyby[0]


def test_spatne_klice_a_tabulky():
    s, chyby = t.validuj_styl({"id": "Velke!", "nazev": "", "ikona": "příliš dlouhá", "barva": "x",
                               "pismo": "tucne", "vypln": {"druh": "duha", "neznamy": 1}})
    assert s["id"] == "vlastni" and s["nazev"] == "Vlastní" and s["ikona"] == ""
    assert s["pismo"] == t.STYL_VYCHOZI["pismo"] and s["vypln"]["druh"] == "duha"
    assert len(chyby) == 6
    assert t.validuj_styl("nesmysl") == (t.STYL_VYCHOZI, ["styl musí být tabulka – použije se výchozí"])


def test_validace_nemeni_vstup():
    d = {"id": "a", "vypln": {"barvy": ["#AABBCC"]}, "reakce": {"waiting": {"vypln": {"barvy": ["#FFFFFF"]}}}}
    puvodni = json.loads(json.dumps(d))
    s, _ = t.validuj_styl(d)
    s["vypln"]["barvy"].append("#000000")
    assert d == puvodni


def test_reakce_validace():
    s, chyby = t.validuj_styl({"id": "r", "reakce": {
        "waiting": {"animace": {"druh": "pulz", "rychlost": 9}, "ikona": "!", "id": "x"},
        "bezi": {"ikona": "?"},
        "error": "glitch",
        "thinking": {"vypln": {"barvy": ["spatne"]}},
        "nalada": {"frustrace": {"vypln": {"barvy": ["#C8503F", "#7a1f1f"]}}, "vztek": {"ikona": "!"}},
    }})
    assert s["reakce"] == {"waiting": {"animace": {"druh": "pulz"}, "ikona": "!"},
                           "nalada": {"frustrace": {"vypln": {"barvy": ["#c8503f", "#7a1f1f"]}}}}
    assert len(chyby) == 6
    assert any(c.startswith("reakce.waiting.animace.rychlost") for c in chyby)
    assert any(c.startswith("reakce.bezi – neznámý stav") for c in chyby)
    assert any(c.startswith("reakce.nalada.vztek – neznámá nálada") for c in chyby)
    assert any(c.startswith("reakce.waiting.id – v reakci smí být jen") for c in chyby)
    assert all("ignoruje se" in c for c in chyby)


def test_efektivni_poradi_nalada_pak_stav():
    s, _ = t.validuj_styl({"id": "e", "ikona": "·", "vypln": {"barvy": ["#111111"], "pruhlednost": 0.9},
                           "reakce": {"waiting": {"vypln": {"barvy": ["#ffd166"]}, "ikona": "!"},
                                      "nalada": {"frustrace": {"vypln": {"barvy": ["#c8503f"]},
                                                               "animace": {"druh": "glitch"}}}}})
    e = t.efektivni(s, fsm.IDLE, mood.KLID)
    assert "reakce" not in e and e["ikona"] == "·" and e["vypln"]["barvy"] == ["#111111"]
    e = t.efektivni(s, fsm.IDLE, mood.FRUSTRACE)
    assert e["vypln"]["barvy"] == ["#c8503f"] and e["animace"]["druh"] == "glitch"
    assert e["vypln"]["pruhlednost"] == 0.9 and e["animace"]["rychlost"] == 1.0
    e = t.efektivni(s, fsm.WAITING, mood.FRUSTRACE)
    assert e["vypln"]["barvy"] == ["#ffd166"] and e["animace"]["druh"] == "glitch" and e["ikona"] == "!"
    e["vypln"]["barvy"].append("#000000")
    assert s["reakce"]["waiting"]["vypln"]["barvy"] == ["#ffd166"]      # efektivní je kopie


def test_slouc_nemeni_vstupy():
    a = {"x": {"y": [1], "z": 2}, "w": 1}
    b = {"x": {"y": [3]}, "n": {"m": 1}}
    c = t.slouc(a, b)
    assert c == {"x": {"y": [3], "z": 2}, "w": 1, "n": {"m": 1}}
    c["x"]["z"] = 9
    c["n"]["m"] = 9
    assert a == {"x": {"y": [1], "z": 2}, "w": 1} and b == {"x": {"y": [3]}, "n": {"m": 1}}


def test_stavy_a_nalady_odpovidaji_modulum():
    assert set(t.STAVY) == {fsm.IDLE, fsm.LISTENING, fsm.THINKING, fsm.WORKING, fsm.WAITING, fsm.SUCCESS,
                            fsm.ERROR, fsm.SLEEPING}
    assert set(t.NALADY) == {mood.KLID, mood.RADOST, mood.ZVEDAVOST, mood.FRUSTRACE, mood.ZMATEK, mood.UNAVA}
    assert all(s in t.STAV_TEXT for s in t.STAVY) and all(n in t.NALADA_TEXT for n in t.NALADY)


# --- uživatelské styly ---

def test_styly_dir_podle_xdg(home, monkeypatch):
    assert t.styly_dir() == str(home / ".config" / "familiar" / "titulky")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "cfg"))
    assert t.styly_dir() == str(home / "cfg" / "familiar" / "titulky")
    assert os.path.dirname(t.styly_dir()) == os.path.dirname(paths.config_file())


def test_uloz_a_nacti_styl(home, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "cfg"))
    s = t.slouc(t.PREDVOLBY["plamen"], {"id": "muj-plamen", "nazev": "Můj plamen"})
    cesta = t.uloz_styl(s)
    assert cesta == str(home / "cfg" / "familiar" / "titulky" / "muj-plamen.toml")
    with open(cesta, "rb") as f:
        assert tomllib.load(f)["reakce"]["waiting"]["ikona"] == "!"
    assert t.nacti_styl("muj-plamen") == s
    assert "muj-plamen" in t.styly() and list(t.styly())[:len(t.PREDVOLBY)] == list(t.PREDVOLBY)


def test_uloz_vsechny_predvolby_tam_a_zpet(home):
    for sid, s in t.PREDVOLBY.items():
        t.uloz_styl(s)
        chyby = []
        assert t.nacti_styl(sid, chyby) == s and chyby == []


def test_uzivatelsky_styl_prebije_predvolbu_a_smazani(home):
    assert t.smaz_styl("neon") is False                # předvolbu samu smazat nejde
    t.uloz_styl(t.slouc(t.PREDVOLBY["neon"], {"vypln": {"barvy": ["#ff0000"]}}))
    assert t.styly()["neon"]["vypln"]["barvy"] == ["#ff0000"]
    assert t.nacti_styl("neon")["vypln"]["barvy"] == ["#ff0000"]
    assert t.smaz_styl("neon") is True                 # jen uživatelská verze
    assert t.nacti_styl("neon") == t.PREDVOLBY["neon"]
    assert t.nacti_styl("neexistuje") is None
    with pytest.raises(ValueError):
        t.smaz_styl("../config")
    with pytest.raises(ValueError):
        t.uloz_styl({"id": "Špatné id"})
    assert t.nacti_styl("..") is None
    with pytest.raises(ValueError):
        t._soubor("..")


def test_rucne_psany_soubor(home):
    os.makedirs(t.styly_dir())
    with open(os.path.join(t.styly_dir(), "rucni.toml"), "w", encoding="utf-8") as f:
        f.write('nazev = "Ruční"\n[vypln]\ndruh = "prechod"\nbarvy = ["#ff0000", "#0000ff"]\n'
                '[reakce.waiting]\nanimace = { druh = "pulz", rychlost = 1.5 }\nikona = "!"\n'
                '[reakce.nalada.frustrace]\nvypln = { barvy = ["#c8503f"] }\n')
    with open(os.path.join(t.styly_dir(), "rozbity.toml"), "w") as f:
        f.write("[vypln\n")
    with open(os.path.join(t.styly_dir(), "jiny-id.toml"), "w") as f:
        f.write('id = "jine"\n')
    with open(os.path.join(t.styly_dir(), "Neplatne Jmeno.toml"), "w") as f:
        f.write("")
    chyby = []
    vse = t.styly(chyby)
    r = vse["rucni"]
    assert r["id"] == "rucni" and r["nazev"] == "Ruční" and r["vypln"]["druh"] == "prechod"
    assert r["reakce"]["waiting"]["animace"] == {"druh": "pulz", "rychlost": 1.5}
    assert "rozbity" not in vse and vse["jiny-id"]["id"] == "jiny-id" and "Neplatne Jmeno" not in vse
    assert len(chyby) == 2 and any("rozbity.toml" in c for c in chyby) and any("jiny-id.toml:id" in c for c in chyby)
    assert t.styly_podpis() and t.styly_podpis()[0][0] == "Neplatne Jmeno.toml"


def test_nacti_styl_rozbity_soubor_predvolby_pouzije_predvolbu(home):
    os.makedirs(t.styly_dir())
    with open(os.path.join(t.styly_dir(), "zlato.toml"), "w") as f:
        f.write("nesmysl = = 1\n")
    chyby = []
    assert t.nacti_styl("zlato", chyby) == t.PREDVOLBY["zlato"] and len(chyby) == 1


# --- kontext z familiara ---

def fam_(cwd, now=1000.0, **attr):
    f = hub.Familiar("k", 0, now, bind=False)
    f.cwd = cwd
    for k, v in attr.items():
        setattr(f, k, v)
    return f


def test_kontext_z_familiara(home, monkeypatch):
    repo(home / "projekty" / "anteny", head="ref: refs/heads/f3\n", url="git@github.com:psvec/radar-f3.git")
    cwd = home / "projekty" / "anteny" / "sim" / "hfss"
    cwd.mkdir(parents=True)
    f = fam_(str(cwd), cinnost=("spouští pytest", 0), kontext={"used": 42, "window": 100},
             shown=fsm.WAITING, mood_shown=mood.ZVEDAVOST, source="claude-code")
    f.fsm.waiting = "permission"
    f.topic.topic = "elektronika"
    cfg = config.defaults()
    k = t.kontext_z(f, 0.0, cfg, "✳ Simulace antén a DPS — Konsole", ikona="!")
    assert k.repo == "anteny" and k.projekt == "anteny" and k.slozka == "hfss" and k.podslozka == "sim/hfss"
    assert k.cesta == "~/projekty/anteny/sim/hfss" and k.vetev == "f3" and k.tema == "Simulace antén a DPS"
    assert k.tema_familiar == "elektronika" and k.stav == "čeká na povolení" and k.cinnost == "spouští pytest"
    assert k.nalada == "zvědavost" and k.kontext == "42\u00a0%" and k.agent == "Claude Code" and k.ikona == "!"
    assert len(k.cas) == 5 and k.cas[2] == ":"
    assert t.formatuj(t.SABLONA, k) == "! anteny › sim/hfss · Simulace antén a DPS"
    cfg["titulek"]["repo_jmeno"] = "remote"
    assert t.kontext_z(f, 0.0, cfg, "").repo == "radar-f3"


def test_kontext_mimo_repo_a_bez_udaju(home):
    d = home / "pokus"
    d.mkdir()
    f = fam_(str(d))
    k = t.kontext_z(f, 0.0, config.defaults(), "Claude Code")
    assert k.repo == "" and k.projekt == "pokus" and k.podslozka == "" and k.vetev == "" and k.tema == ""
    assert k.kontext == "" and k.cinnost == "" and k.tema_familiar == "" and k.stav == "v klidu"
    assert k.nalada == "klid" and k.ikona == ""
    assert t.formatuj(t.SABLONA, k) == "pokus"
    f2 = fam_(None, source="gemini")
    k2 = t.kontext_z(f2, 0.0, {}, "")
    assert k2.slozka == "" and k2.cesta == "" and k2.agent == "Gemini"


def test_kontext_koren_repa_a_dlouha_cesta(home):
    dlouha = home / "a-velmi-dlouhy-adresar" / "dalsi-dlouha-slozka" / "konec"
    repo(dlouha)
    f = fam_(str(dlouha) + "/")
    k = t.kontext_z(f, 0.0, config.defaults(), "")
    assert k.podslozka == "" and k.slozka == "konec" and k.repo == "konec"
    assert len(k.cesta) == t.CESTA_MAX and "…" in k.cesta and k.cesta.startswith("~/") and k.cesta.endswith("konec")


def test_kontext_uspany_a_temata(home):
    f = fam_(str(home), spi=True, mood_shown=mood.UNAVA)
    f.topic.topic = "kod"
    k = t.kontext_z(f, 0.0, config.defaults(), "")
    assert k.stav == "spí" and k.tema_familiar == "kód" and k.nalada == "únava" and k.cesta == "~"
    assert t.stav_a_nalada(f) == (fsm.SLEEPING, mood.UNAVA)
    f.topic.topic = "vlastni-tema"
    assert t.kontext_z(f, 0.0, config.defaults(), "").tema_familiar == "vlastni-tema"


def test_kontext_z_hubu_po_udalostech(home):
    h = hub.Hub(reap=False, bind=False, transcripts=False)
    d = home / "web"
    repo(d)
    m = lambda ts, hook, **raw: {"v": 1, "source": "claude-code", "pid": 7, "ts": ts,
                                 "raw": {"hook_event_name": hook, "session_id": "s", "cwd": str(d), **raw}}
    h.receive(m(1.0, "SessionStart"))
    h.receive(m(2.0, "UserPromptSubmit", prompt="tajný prompt, který do titulku nesmí"))
    h.receive(m(3.0, "PreToolUse", tool_name="Bash", tool_input={"command": "python3 -m pytest -q"}))
    fam = next(iter(h.fams.values()))
    fam.update(5.0)
    stav, nalada = t.stav_a_nalada(fam)
    k = t.kontext_z(fam, 5.0, h.cfg, "✳ Web", ikona=t.efektivni(t.PREDVOLBY["nativni"], stav, nalada)["ikona"])
    text = t.formatuj("{ikona} {projekt} {stav} {cinnost} {tema}", k)
    assert text == "⚙ web pracuje spouští pytest Web", text


# --- přepisy ---

def test_prepisy(home):
    assert t.prepisy_path() == str(home / "run" / "familiar" / "titulky.json")
    p = t.Prepisy()
    assert p.nacti() == {} and p.pro(123) == {}
    assert p.nastav(123, text="Anténa F3.8", styl="plamen")
    assert p.nastav(456, sablona="{repo}")
    assert json.load(open(t.prepisy_path())) == {"123": {"text": "Anténa F3.8", "styl": "plamen"},
                                                  "456": {"sablona": "{repo}"}}
    assert oct(os.stat(os.path.dirname(t.prepisy_path())).st_mode & 0o777) == "0o700"
    q = t.Prepisy()
    q.nacti()
    assert q.pro("123") == {"text": "Anténa F3.8", "styl": "plamen"}
    q.pro(123)["text"] = "změna"
    assert q.pro(123)["text"] == "Anténa F3.8"
    p.nastav(123, text=None)
    assert p.pro(123) == {"styl": "plamen"}
    p.nastav(123, styl="")
    assert p.pro(123) == {} and "123" not in p.data
    assert p.zrus(456) and p.data == {} and p.zrus(999)
    with pytest.raises(ValueError):
        p.nastav(1, barva="#fff")
    with pytest.raises(ValueError):
        p.nastav(1, styl="../x")
    assert not [n for n in os.listdir(os.path.dirname(t.prepisy_path())) if ".tmp" in n]


def test_prepisy_obnov_a_uklid(home):
    p, q = t.Prepisy(), t.Prepisy()
    q.nacti()
    p.nastav(1, text="a")
    p.nastav(2, text="b")
    assert q.obnov() and q.pro(1) == {"text": "a"}
    assert not q.obnov()
    assert q.uklid([2, 3]) == ["1"] and q.data == {"2": {"text": "b"}}
    assert p.obnov() and p.data == {"2": {"text": "b"}}
    assert q.uklid({"2"}) == []


def test_prepisy_rozbity_soubor(home):
    os.makedirs(os.path.dirname(t.prepisy_path()))
    for obsah in ("{nesmysl", "[1, 2]", '"text"', ""):
        with open(t.prepisy_path(), "w") as f:
            f.write(obsah)
        assert t.Prepisy().nacti() == {}
    with open(t.prepisy_path(), "w") as f:
        json.dump({"12": {"text": "ok", "barva": "x", "styl": "Zlé id"}, "abc": {"text": "x"},
                   "13": "text", "14": {"text": 5}, "15": {"sablona": ""}, "²": {"text": "x"},
                   "١٢": {"text": "x"}}, f)      # review: „²“ prošlo isdigit() a int() pak spadl
    assert t.Prepisy().nacti() == {"12": {"text": "ok"}}


# --- sekce [titulek] v configu ---

def test_config_vychozi_a_init(home):
    d = config.defaults()["titulek"]
    assert d == t.defaults() and d["styl"] == "nativni" and d["sablona"] == t.SABLONA
    text = config.render(config.defaults())
    assert "[titulek]" in text and "repo_jmeno" in text
    path = paths.config_file()
    os.makedirs(os.path.dirname(path))
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    cfg = config.load()
    assert not cfg.errors and not cfg.warnings and cfg.data == config.defaults()


def test_config_bez_sekce_je_vychozi(home):
    path = paths.config_file()
    os.makedirs(os.path.dirname(path))
    with open(path, "w") as f:
        f.write("verze = 1\n[okno]\nstrana = \"vlevo\"\n")
    cfg = config.load()
    assert not cfg.errors and cfg["titulek"] == t.defaults()


def test_config_validace_titulku(home):
    path = paths.config_file()
    os.makedirs(os.path.dirname(path))
    with open(path, "w") as f:
        f.write('[titulek]\nzapnuto = true\nstyl = "neexistuje"\nrepo_jmeno = "url"\nsnimek_ms = 5\n'
                'max_sirka = 1.5\nsablona = "{projekt} {preklep}"\nprepsat = "ano"\n')
    cfg = config.load()
    d = cfg["titulek"]
    assert d["zapnuto"] is True and d["sablona"] == "{projekt} {preklep}"
    assert d["styl"] == "nativni" and d["repo_jmeno"] == "slozka" and d["snimek_ms"] == 50
    assert d["max_sirka"] == 0.85 and d["prepsat"] is False
    assert len(cfg.errors) == 5 and all(":titulek." in e for e in cfg.errors)
    assert any("{preklep}" in w for w in cfg.warnings)


def test_config_uzivatelsky_styl(home):
    t.uloz_styl(t.slouc(t.PREDVOLBY["neon"], {"id": "muj"}))
    path = paths.config_file()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write('[titulek]\nstyl = "muj"\n')
    cfg = config.load()
    assert not cfg.errors and cfg["titulek"]["styl"] == "muj"
    with open(path, "w") as f:
        f.write('[titulek]\nstyl = "../muj"\n')
    assert config.load().errors and config.load()["titulek"]["styl"] == "nativni"


def test_config_komentare_pro_vsechny_klice():
    for k in t.defaults():
        assert f"titulek.{k}" in config.COMMENTS
    assert "titulek" in config.COMMENTS and config.ENUMS["titulek.repo_jmeno"] == t.REPO_JMENO
    assert "titulek.styl" not in config.ENUMS
    assert config._range("titulek.snimek_ms") == (16, 1000) and config._range("titulek.max_sirka") == (0.2, 1)


def test_tema_z_titulku_kitty_pulkruhy_a_hole_jmeno():
    assert t.tema_z_titulku("◑ Styl nadpisu okna") == "Styl nadpisu okna"
    assert t.tema_z_titulku("◐ Styl nadpisu okna", "kitty") == "Styl nadpisu okna"
    assert t.tema_z_titulku("kitty", "kitty") == ""
    assert t.tema_z_titulku("Konsole") == ""


# --- členění, váha, indikátor, akcent (model) ----------------------------------------------

def test_nove_klice_maji_vychozi_a_rozsahy():
    st, ch = t.validuj_styl({})
    assert ch == [] and st["pismo"]["vaha"] == 0
    assert st["cleneni"] == {"zapnuto": False, "hlavni_vaha": 600, "hlavni_barva": "",
                             "vedlejsi_pruhlednost": 0.72, "oddelovac_pruhlednost": 0.4}
    assert st["indikator"] == {"druh": "zadny", "barva": "", "pulz": False, "strana": "vlevo"}
    for druh in ("tok", "prosvit", "dech"):
        assert t.validuj_styl({"animace": {"druh": druh}})[1] == []
    assert t.validuj_styl({"pozadi": {"druh": "sklo"}})[1] == []


def test_nove_hranice_se_hlidaji():
    st, ch = t.validuj_styl({"pismo": {"vaha": 901}, "cleneni": {"hlavni_vaha": -1, "vedlejsi_pruhlednost": 1.5,
                                                             "oddelovac_pruhlednost": 2},
                             "indikator": {"druh": "hvezda", "strana": "nahore", "pulz": 1}})
    assert st["pismo"]["vaha"] == 0 and st["cleneni"]["hlavni_vaha"] == 600
    assert st["cleneni"]["vedlejsi_pruhlednost"] == 0.72 and st["cleneni"]["oddelovac_pruhlednost"] == 0.4
    assert st["indikator"]["druh"] == "zadny" and st["indikator"]["strana"] == "vlevo"
    assert st["indikator"]["pulz"] is False
    assert len(ch) == 7
    st2, ch2 = t.validuj_styl({"pismo": {"vaha": 900}, "cleneni": {"hlavni_vaha": 0, "zapnuto": True},
                               "indikator": {"druh": "vykricnik", "strana": "vpravo", "pulz": True}})
    assert ch2 == [] and st2["pismo"]["vaha"] == 900 and st2["cleneni"]["hlavni_vaha"] == 0
    assert st2["indikator"]["strana"] == "vpravo" and st2["indikator"]["pulz"] is True


def test_barvy_prazdna_a_akcent():
    # "" je povolené jen u barev, kde znamená výchozí (hlavní úsek, indikátor)
    assert t.validuj_styl({"cleneni": {"hlavni_barva": ""}})[1] == []
    assert t.validuj_styl({"indikator": {"barva": "akcent"}})[1] == []
    assert t.validuj_styl({"indikator": {"barva": "#FF0000"}})[0]["indikator"]["barva"] == "#ff0000"
    st, ch = t.validuj_styl({"obrys": {"barva": ""}, "cleneni": {"hlavni_barva": "modra"}})
    assert st["obrys"]["barva"] == "#000000" and st["cleneni"]["hlavni_barva"] == "" and len(ch) == 2
    assert t.validuj_styl({"vypln": {"barvy": ["akcent", "lista"]}})[1] == []


def test_stary_uzivatelsky_styl_projde_beze_zmeny(home):
    stary = {"id": "stary", "nazev": "Starý", "vypln": {"druh": "plamen"}, "pismo": {"tucne": True},
             "reakce": {"waiting": {"ikona": "!", "vypln": {"barvy": ["#ffd166"]}}}}
    st, ch = t.validuj_styl(stary)
    assert ch == []
    assert st["pismo"]["vaha"] == 0 and st["indikator"]["druh"] == "zadny"
    assert st["cleneni"]["zapnuto"] is False
    cesta = t.uloz_styl(st)
    assert t.nacti_styl("stary") == st and os.path.exists(cesta)


def test_toml_nove_tabulky_se_zapisou_a_vrati(home):
    s = t.PREDVOLBY["terminal"]
    cesta = t.uloz_styl(s)
    with open(cesta, "rb") as f:
        d = tomllib.load(f)
    assert d["cleneni"]["hlavni_barva"] == "akcent" and d["pismo"]["rodina"] == "monospace"
    assert d["reakce"]["working"]["indikator"]["druh"] == "krouzek"
    assert t.nacti_styl("terminal") == s


def test_reakce_indikatoru_a_stavy_ma_vsechny_predvolby():
    for sid, s in t.PREDVOLBY.items():
        for stav in t.STAVY:
            e = t.efektivni(s, stav, mood.KLID)
            assert "indikator" in e and "cleneni" in e, (sid, stav)
            assert e["indikator"]["druh"] != "zadny", (sid, stav)     # šířka obsahu se mezi stavy nemění
    assert t.efektivni(t.PREDVOLBY["nativni"], fsm.THINKING, mood.KLID)["indikator"]["druh"] == "tecky"
    assert t.efektivni(t.PREDVOLBY["nativni"], fsm.THINKING, mood.KLID)["animace"]["druh"] == "prosvit"
    assert t.efektivni(t.PREDVOLBY["nativni"], fsm.WAITING, mood.KLID)["indikator"]["barva"] == "#f5a524"
    assert t.efektivni(t.PREDVOLBY["nativni"], fsm.SUCCESS, mood.KLID)["indikator"]["barva"] == "#2fd27c"
    assert t.efektivni(t.PREDVOLBY["nativni"], fsm.ERROR, mood.KLID)["indikator"]["barva"] == "#ff5d5d"
    assert t.efektivni(t.PREDVOLBY["nativni"], fsm.SLEEPING, mood.KLID)["indikator"]["druh"] == "mesic"


def test_predvolby_nativni_a_sklo_maji_clenici_hierarchii_a_akcent():
    for sid in ("nativni", "sklo", "terminal"):
        assert t.PREDVOLBY[sid]["cleneni"]["zapnuto"] is True
    assert t.PREDVOLBY["nativni"]["vypln"]["barvy"] == ["lista"]
    assert t.PREDVOLBY["nativni"]["obrys"]["sirka"] == 0.0 and t.PREDVOLBY["nativni"]["zare"]["druh"] == "zadna"
    assert t.PREDVOLBY["sklo"]["pozadi"]["druh"] == "sklo"
    assert t.PREDVOLBY["terminal"]["cleneni"]["hlavni_barva"] == "akcent"
    assert t.PREDVOLBY["terminal"]["ikona"] == "❯"
    assert t.PREDVOLBY["aurora"]["pismo"]["vaha"] == 600 and t.PREDVOLBY["aurora"]["animace"]["druh"] == "tok"
    assert t.PREDVOLBY["minimal"]["pismo"]["verzalky"] is True and t.PREDVOLBY["minimal"]["pismo"]["rozestup"] == 1.6
    for sid in ("neon", "glitch", "plamen", "duha", "zlato", "pixel"):
        assert t.PREDVOLBY[sid]["obrys"]["sirka"] == 0.0 or sid in ("glitch",) or sid == "pixel", sid
    assert t.PREDVOLBY["duha"]["animace"]["druh"] == "tok"


# --- T2: rozestup, glitch, stálá šířka stavů ----------------------------------------------------

def test_zare_rozestup_je_v_modelu_a_validuje_se():
    assert "rozestup" in t.DRUHY_ZARE and "sipka" in t.DRUHY_INDIKATORU
    s, chyby = t.validuj_styl({"zare": {"druh": "rozestup", "barva": "#ff2d55", "polomer": 0, "posun": [0.75, 0],
                                        "sila": 0.5}, "indikator": {"druh": "sipka"}})
    assert chyby == [] and s["zare"]["druh"] == "rozestup" and s["zare"]["posun"] == [0.75, 0.0]
    s, chyby = t.validuj_styl({"zare": {"druh": "dvojity"}})
    assert chyby and s["zare"]["druh"] == "zadna"


def test_predvolba_glitch_je_ciste_pismo_s_jemnym_rozestupem():
    g = t.PREDVOLBY["glitch"]
    assert g["pismo"]["vaha"] == 600 and g["vypln"]["barvy"] == ["lista"]          # barva textu z lišty
    assert g["zare"]["druh"] == "rozestup" and g["zare"]["polomer"] == 0.0 and g["zare"]["posun"][0] <= 1.0
    assert g["animace"]["druh"] == "glitch" and g["animace"]["rychlost"] <= 0.5     # záchvaty jen občas
    e = t.efektivni(g, fsm.ERROR, mood.KLID)
    assert e["zare"]["posun"][0] > g["zare"]["posun"][0] and e["zare"]["sila"] > g["zare"]["sila"]   # chyba výraznější
    assert t.PREDVOLBY["terminal"]["vypln"]["barvy"] == ["lista"]


def test_sirka_obsahu_se_mezi_stavy_nemeni():
    from familiar import titulek_kresba as tk
    pytest.importorskip("PySide6.QtGui")
    from PySide6.QtWidgets import QApplication      # ne QGuiApplication: widgety dalších testů by pak padaly
    QApplication.instance() or QApplication([])
    for sid, s in t.PREDVOLBY.items():
        sirky = set()
        for stav in t.STAVY:
            e = t.efektivni(s, stav, mood.KLID)
            assert e["indikator"]["druh"] != "zadny", (sid, stav)       # bez ikony v textu text neskáče
            sirky.add(tk.Kresba(e).velikost("familiar › docs · Titulky oken", 30, 2.0)[0])
        assert len(sirky) <= 2 and max(sirky) - min(sirky) <= 3, (sid, sirky)    # zbytek: vedlejší váhy a záře
