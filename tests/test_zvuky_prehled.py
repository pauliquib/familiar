# Zvukový přehled (familiar/zvuky_prehled.py) a syntéza zvuků (familiar/synteza.py): profily,
# série nástrojů, hustota, priorita, připomínky čekání, testy a git, hlas okna, cache variant,
# napojení na upozornění, služby, nastavení, nabídku, CLI a doctor. Nic nehraje nahlas:
# přehrávač je všude falešný.
import os, struct, time, wave

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from familiar import config, synteza, zvuky_prehled as zp

T0 = 1_800_000_000.0


class Hodiny:
    def __init__(self, t=T0):
        self.t = t

    def __call__(self):
        return self.t


class Prehravac:
    def __init__(self):
        self.hrane = []

    def prehraj(self, cesta, hlasitost):
        self.hrane.append((cesta, hlasitost))
        return True


def cfg(profil="prehled", **zvuky):
    c = config.defaults()
    c["zvuky"].update(profil=profil, **zvuky)
    return c


def ev(kind, **data):
    return {"kind": kind, "data": data, "ts": 0}


@pytest.fixture
def mk(tmp_path):
    def make(c=None, **kw):
        h, p = Hodiny(), Prehravac()
        z = zp.ZvukovyPrehled(c or cfg(**kw), p, cas=h, cache=str(tmp_path / "cache"))
        return z, h, p
    return make


def druhy(p):
    return [os.path.basename(c).split("_u")[0].removesuffix(".wav") for c, _ in p.hrane]


# --- čistá pravidla ---------------------------------------------------------------

def test_druhy_shodne_s_configem_a_synteza():
    assert set(zp.DRUHY) == set(synteza.PREHLED) and set(config.DRUHY_UPOZORNENI) == set(synteza.DULEZITE)
    assert set(config.SADY_ZVUKU) == set(synteza.SADY)
    assert set(zp.POPIS) == set(zp.KATEGORIE) == set(synteza.DRUHY)
    assert config.defaults()["zvuky"]["profil"] == "dulezite"      # výchozí = jen důležité jako dřív


def test_druh_nastroje():
    assert [zp.druh_nastroje(t) for t in ("Read", "Edit", "Write", "Bash", "Grep", "Glob", "WebFetch", "TodoWrite")] \
        == ["cteni", "uprava", "uprava", "shell", "hledani", "hledani", "web", None]


@pytest.mark.parametrize("cmd, vysledek", [
    ("python3 -m pytest -q", ("testy", True)),
    ("cd /repo && python3 -m pytest -q tests/test_x.py", ("testy", True)),
    ("pytest -q && echo hotovo", ("testy", True)),
    ("python3 -m pytest -q 2>&1 | tail -5", ("testy", False)),       # exit kód je z tail
    ("pytest; echo $?", ("testy", False)),
    ("pytest || true", ("testy", False)),
    ("cargo test", ("testy", True)),
    ("npm run test -- --watch=false", ("testy", True)),
    ("uv run pytest", ("testy", True)),
    ("git add -A && git commit -m 'x'", ("commit", True)),
    ("git commit -m \"$(cat <<'EOF'\nOprava\n\nCo-Authored-By: X\nEOF\n)\"", ("commit", True)),
    ("git commit -m x && git push", ("push", True)),
    ("pytest && git commit -m x", ("commit", True)),
    ("ls -la", None), ("", None), (None, None),
])
def test_druh_prikazu(cmd, vysledek):
    assert zp.druh_prikazu(cmd) == vysledek


def test_uriznuty_prikaz_neni_spolehlivy():
    assert zp.druh_prikazu("pytest -q " + "x" * 200)[:200] == ("testy", False)
    dlouhy = "git commit -m \"$(cat <<'EOF'\n" + "zpráva " * 40     # uříznuto uvnitř heredoc
    assert zp.druh_prikazu(dlouhy[:200]) == ("commit", True)


def test_nastaveni_bere_z_upozorneni():
    c = cfg(hustota=2)
    c["upozorneni"].update(sada="priroda", hlasitost=50, zvuky=False)
    c["soustredeni"] = True
    n = zp.nastaveni(c)
    assert (n["sada"], n["hlasitost"], n["zvuky"], n["hustota"], n["ticho"]) == ("priroda", 50, False, 2, True)
    assert zp.nastaveni(None)["profil"] == "dulezite" and zp.nastaveni({})["vlastni"]["tep"] == ""


# --- profily a pravidla ----------------------------------------------------------------

@pytest.mark.parametrize("profil, prijato, pripominka, tep", [
    ("ticho", "profil", "profil", "profil"),
    ("dulezite", "profil", "ok", "profil"),
    ("prehled", "ok", "ok", "profil"),
    ("vse", "ok", "ok", "ok"),
])
def test_profily(mk, profil, prijato, pripominka, tep):
    z, h, _ = mk(profil=profil)
    assert z.rozhodni("prijato", 1, {}, h()) == prijato
    assert z.rozhodni("pripominka", 1, {}, h()) == pripominka
    assert z.rozhodni("tep", 1, {}, h()) == tep


def test_vypnuty_druh_ticho_a_aktivni(mk):
    z, h, _ = mk(druhy=["cteni"])
    assert z.rozhodni("prijato", 1, {}, h()) == "druh vypnutý"
    assert z.rozhodni("cteni", 1, {}, h()) == "ok"
    c = cfg()
    c["tichy"] = True
    assert mk(c)[0].rozhodni("cteni", 1, {}, h()) == "ticho"
    c = cfg()
    lt = time.localtime(T0)
    c["upozorneni"]["nocni_klid"] = f"{lt.tm_hour:02d}:00-{(lt.tm_hour + 1) % 24:02d}:00"
    assert mk(c)[0].rozhodni("pripominka", 1, {}, h()) == "ticho"
    c = cfg()
    c["upozorneni"]["zvuky"] = False
    assert mk(c)[0].rozhodni("cteni", 1, {}, h()) == "zvuky vypnuté"
    assert mk(hlasitost_prubehu=0)[0].rozhodni("cteni", 1, {}, h()) == "zvuky vypnuté"
    # aktivní okno: průběh podle i_aktivni, důležité podle [upozorneni] jen_neaktivni
    z = mk()[0]
    assert z.rozhodni("cteni", 1, {"aktivni": lambda: True}, h()) == "ok"
    assert z.rozhodni("pripominka", 1, {"aktivni": True}, h()) == "terminál je aktivní"
    z2 = mk(i_aktivni=False)[0]
    assert z2.rozhodni("cteni", 1, {"aktivni": True}, h()) == "terminál je aktivní"
    assert z2.rozhodni("cteni", 1, {"aktivni": False}, h()) == "ok"


def test_serie_nastroju(mk):
    z, h, p = mk()
    for t, tool in [(0, "Read"), (1, "Read"), (3, "Edit"), (5, "Edit"), (9, "Edit"), (10, "Edit"),
                    (12, "Read"), (30, "Read"), (31, "Read")]:
        h.t = T0 + t
        z.udalost(1, ev("tool.start", tool=tool, id=f"t{t}"))
    # Read na začátku; Edit uprostřed klidu ne, po 8 s od posledního zvuku ano; Read v 12 s je
    # ještě v klidu po Edit; po pauze 18 s znovu Read
    assert druhy(p) == ["cteni", "uprava", "cteni"]


def test_nastroje_subagentu_mlci(mk):
    z, h, p = mk()
    assert z.udalost(1, ev("tool.start", tool="Read", agent="a1")) == []
    assert p.hrane == []


def test_hustota_a_priorita(mk):
    z, h, p = mk(hustota=3, klid_nastroju_s=0)
    for i in range(6):
        h.t = T0 + i
        z.udalost(i, ev("tool.start", tool="Read", id="x"))
    assert len(p.hrane) == 3
    assert z.udalost(9, ev("user.prompt")) == [("prijato", "hustota")]
    # důležitý zvuk projde i přes plnou hustotu
    assert z.dulezity(9, "chyba", os.path.join(zp.ZVUKY_DIR, "jemne", "chyba.wav"), 60)
    # a dokud hraje, průběh ho nepřeruší (ani po vyprchání hustoty)
    assert z.udalost(10, ev("user.prompt")) == [("prijato", "hraje jiný zvuk")]
    z.hrano.clear()
    h.t += 0.3
    assert z.udalost(10, ev("user.prompt")) == [("prijato", "hraje jiný zvuk")]
    h.t += 1.0
    assert z.udalost(10, ev("user.prompt")) == [("prijato", "ok")]


def test_hlasitost_prubehu(mk):
    c = cfg(hlasitost_prubehu=50)
    c["upozorneni"]["hlasitost"] = 80
    z, h, p = mk(c)
    z.udalost(1, ev("user.prompt"))
    z.dulezity(1, "konec", os.path.join(zp.ZVUKY_DIR, "jemne", "konec.wav"), 80)
    assert [hl for _, hl in p.hrane] == [40, 80]


def test_pripominky_cekani(mk):
    z, h, p = mk(profil="dulezite")          # připomínka je důležitá: hraje i ve výchozím profilu
    z.udalost(1, ev("agent.waiting", why="permission"))
    n = z.nast
    prvni = n["cekani_po_s"] + n["pripominka_s"]
    for dt in (0, prvni - 1):
        assert z.tick(T0 + dt, {1: {}}) == []
    vysl = []
    for k in range(1, 6):
        vysl += z.tick(T0 + n["cekani_po_s"] + k * n["pripominka_s"], {1: {}})
    assert vysl == [(1, "pripominka", "ok")] * 3      # nejvýš pripominka_max
    # úroveň 1 je balíčkový zvuk (nebo varianta _u1), další jsou naléhavější varianty
    urovne = [c.split("_u")[1][0] if "_u" in c else "1" for c, _ in p.hrane]
    assert urovne == ["1", "2", "3"] and all("pripominka" in c for c, _ in p.hrane)


def test_pripominka_konci_odpovedi_a_respektuje_vypnute_cekani(mk):
    z, h, p = mk(profil="dulezite")
    z.udalost(1, ev("agent.waiting", why="question"))
    z.odpovezeno(1)
    assert z.tick(T0 + 10_000, {1: {}}) == []
    c = cfg(profil="dulezite")
    c["upozorneni"]["druhy"] = ["konec"]        # otázky se nehlásí → ani připomínka
    z, h, p = mk(c)
    z.udalost(1, ev("agent.waiting", why="question"))
    assert z.tick(T0 + 10_000, {1: {}}) == []
    z, h, p = mk(profil="dulezite", pripominka_max=0)
    z.udalost(1, ev("agent.waiting", why="permission"))
    assert z.tick(T0 + 10_000, {1: {}}) == []


def test_testy_a_git(mk):
    z, h, p = mk(klid_nastroju_s=0)
    z.udalost(1, ev("tool.start", tool="Bash", id="a", cmd="python3 -m pytest -q"))
    h.t += 3
    assert z.udalost(1, ev("tool.end", tool="Bash", id="a", ms=2500)) == [("testy_ok", "ok")]
    h.t += 3
    z.udalost(1, ev("tool.start", tool="Bash", id="b", cmd="cargo test"))
    h.t += 3
    assert z.udalost(1, ev("tool.error", tool="Bash", id="b", code=101)) == [("testy_chyba", "ok")]
    h.t += 3
    z.udalost(1, ev("tool.start", tool="Bash", id="c", cmd="pytest | tail"))          # výsledek neznámý
    assert z.udalost(1, ev("tool.end", tool="Bash", id="c", ms=900)) == []
    z.udalost(1, ev("tool.start", tool="Bash", id="d", cmd="pytest -q"))           # na pozadí: hned hotovo
    assert z.udalost(1, ev("tool.end", tool="Bash", id="d", ms=40)) == []
    h.t += 3
    z.udalost(1, ev("tool.start", tool="Bash", id="e", cmd="git commit -m x"))
    h.t += 1
    assert z.udalost(1, ev("tool.end", tool="Bash", id="e", ms=300)) == [("commit", "ok")]
    z.udalost(1, ev("tool.start", tool="Bash", id="f", cmd="git push"))
    assert z.udalost(1, ev("tool.error", tool="Bash", id="f", code=1)) == []     # neúspěšný push mlčí
    z.udalost(1, ev("tool.start", tool="Bash", id="g", cmd="pytest"))
    assert z.udalost(1, ev("tool.end", tool="Bash", id="g", killed=True)) == []


def test_subagenti_vyska_a_davka(mk):
    z, h, p = mk(hlas_okna=False)
    assert z.udalost(1, ev("subagent.start", agent="a", type="x"), {"subagentu": 1}) == [("subagent", "ok")]
    h.t += 1
    assert z.udalost(1, ev("subagent.start", agent="b", type="x"), {"subagentu": 2}) == []     # dávka
    h.t += 5
    assert z.udalost(1, ev("subagent.start", agent="c", type="x"), {"subagentu": 3}) == [("subagent", "ok")]
    h.t += 5
    assert z.udalost(1, ev("subagent.done", agent="c", type="x"), {"subagentu": 0}) == [("subagent_konec", "ok")]
    cesty = [c for c, _ in p.hrane]
    assert "_t+4_" in cesty[1]                   # tři běží → o 4 půltóny výš (hlas okna 0 má 0)


def test_preruseni_session_a_kontext(mk):
    z, h, p = mk()
    assert z.udalost(1, ev("session.start", how="startup")) == [("prichod", "ok")]
    assert z.udalost(1, ev("session.start", how="compact")) == []
    h.t += 5
    assert z.udalost(1, ev("agent.interrupted")) == [("preruseno", "ok")]
    h.t += 5
    assert z.udalost(1, ev("session.end", reason="clear")) == []
    assert z.udalost(1, ev("session.end", reason="exit")) == [("odchod", "ok")]
    # kontext: první tik jen zapamatuje, zvuk až při přechodu přes práh
    h.t += 5
    assert z.tick(h.t, {1: {"kontext_varovan": True}}) == []
    assert z.tick(h.t + 1, {1: {"kontext_varovan": False}}) == []
    assert z.tick(h.t + 5, {1: {"kontext_varovan": True}}) == [(1, "kontext", "ok")]


def test_tep_jen_v_profilu_vse_a_po_tichu(mk):
    info = {1: {"pracuje": True, "kolo_od": T0}}
    z, h, p = mk(profil="prehled")
    assert z.tick(T0 + 200, info) == [(1, "tep", "profil")]
    z, h, p = mk(profil="vse", tep_s=60)
    assert z.tick(T0 + 30, info) == []          # kolo zatím krátké
    assert z.tick(T0 + 61, info) == [(1, "tep", "ok")]
    assert z.tick(T0 + 100, info) == []
    h.t = T0 + 110
    z.udalost(1, ev("tool.start", tool="Read"))     # něco zaznělo → další tep až po tep_s ticha
    assert z.tick(T0 + 130, info) == []
    assert z.tick(T0 + 171, info) == [(1, "tep", "ok")]
    assert z.tick(T0 + 400, {1: {"pracuje": False, "kolo_od": T0}}) == []


def test_tick_uvolni_skoncene_session(mk):
    z, h, p = mk()
    z.udalost(1, ev("user.prompt"), {"cwd": "/a"})
    z.udalost(2, ev("user.prompt"), {"cwd": "/b"})
    z.hlas(1), z.hlas(2)
    z.tick(h.t, {2: {}})
    assert list(z.relace) == [2]


# --- hlas okna ----------------------------------------------------------------------

def test_hlas_okna_ruzny_a_stabilni(mk):
    z, h, p = mk()
    for s in range(5):
        z.udalost(s, ev("tool.start", tool="Agent"), {"cwd": "/stejny/projekt"})
    hlasy = [z.hlas(s) for s in range(5)]
    assert len(set(hlasy)) == 5                  # pět oken, pět hlasů, i se stejným cwd
    z2 = mk()[0]
    z2.udalost(9, ev("tool.start", tool="Agent"), {"cwd": "/stejny/projekt"})
    assert z2.hlas(9) == hlasy[0]                # projekt zní pokaždé stejně
    # poloha okna: vlevo → záporný posun, vpravo kladný
    z.relace[0].pozice = lambda: 0.0
    z.relace[1].pozice = 1.0
    assert z.hlas(0)[1] == -synteza.MAX_PAN and z.hlas(1)[1] == synteza.MAX_PAN
    z.relace[2].pozice = lambda: 1 / 0         # chyba polohy = hlas bez polohy
    assert z.hlas(2) == zp.HLASY[z.relace[2].hlas]
    z3 = mk(hlas_okna=False)[0]
    z3.udalost(1, ev("user.prompt"), {"cwd": "/x"})
    assert z3.hlas(1) == (0, 0.0)


def test_cesty_a_vlastni(mk, tmp_path):
    z, h, p = mk(hlas_okna=False)
    assert z.cesta("cteni") == os.path.join(zp.ZVUKY_DIR, "jemne", "cteni.wav")
    vlastni = tmp_path / "muj.wav"
    vlastni.write_bytes(synteza.wav_bytes([0.0, 0.5, 0.0]))
    z.nast["vlastni"]["cteni"] = str(vlastni)
    assert z.cesta("cteni", 1) == str(vlastni)
    z.nast["vlastni"]["cteni"] = str(tmp_path / "neni.wav")
    assert z.cesta("cteni") == os.path.join(zp.ZVUKY_DIR, "jemne", "cteni.wav")
    z.nast["sada"] = "neznama"
    assert z.cesta("cteni") is None
    # varianta s hlasem do cache, stereo
    z, h, p = mk()
    z.udalost(1, ev("user.prompt"), {"cwd": "/x", "pozice": 0.0})
    c = z.cesta("cteni", 1)
    assert c.startswith(str(tmp_path / "cache")) and os.path.isfile(c)
    with wave.open(c) as w:
        assert w.getnchannels() == 2
    # důležitý zvuk ze sady dostane hlas, vlastní zůstane
    z.dulezity(1, "konec", os.path.join(zp.ZVUKY_DIR, "jemne", "konec.wav"), 60)
    z.dulezity(1, "konec", str(vlastni), 60)
    assert p.hrane[-2][0].startswith(str(tmp_path / "cache")) and p.hrane[-1][0] == str(vlastni)


def test_varianta_selze_hraje_zaklad(mk, monkeypatch):
    z, h, p = mk()
    z.udalost(1, ev("user.prompt"), {"cwd": "/x", "pozice": 1.0})

    def chyba(*a, **k):
        raise OSError("plný disk")
    monkeypatch.setattr(synteza, "varianta", chyba)
    assert z.cesta("cteni", 1) == os.path.join(zp.ZVUKY_DIR, "jemne", "cteni.wav")


def test_zahraj_pro_zkousku(mk):
    z, h, p = mk(profil="ticho")         # zkouška nehledí na pravidla
    assert z.zahraj("tep") and z.zahraj("konec", sada="priroda") and not z.zahraj("nesmysl")
    assert p.hrane[1][0] == os.path.join(zp.ZVUKY_DIR, "priroda", "konec.wav")
    assert p.hrane[0][1] == round(60 * 40 / 100) and p.hrane[1][1] == 60


# --- syntéza ------------------------------------------------------------------------

def _wav(path):
    with wave.open(str(path)) as w:
        n, ch = w.getnframes(), w.getnchannels()
        return ch, struct.unpack(f"<{n * ch}h", w.readframes(n))


def _pruchody(s):
    return sum(1 for a, b in zip(s, s[1:]) if a <= 0 < b)


def test_synteza_deterministicka_a_bez_klipovani():
    for sada in synteza.SADY:
        for druh in synteza.DRUHY:
            a = synteza.wav_druhu(sada, druh)
            assert a == synteza.wav_druhu(sada, druh), (sada, druh)
            s = synteza.vzorky(sada, druh)
            assert max(abs(x) for x in s) > 0 and len(s) / synteza.RATE <= 0.8
    for sada in synteza.SADY:   # naléhavější připomínka je delší (víc úderů)
        delky = [len(synteza.vzorky(sada, "pripominka", uroven=u)) for u in (1, 2, 3)]
        assert delky == sorted(set(delky)), sada


def test_transpozice_meni_vysku():
    s0 = synteza.vzorky("jemne", "dokonceno")
    s12 = synteza.vzorky("jemne", "dokonceno", pulton=12)
    assert len(s0) == len(s12)
    assert 1.8 < _pruchody(s12) / _pruchody(s0) < 2.2


def test_stereo_posun(tmp_path):
    for pan, vetsi in ((-0.75, 0), (0.75, 1)):
        p = tmp_path / f"{pan}.wav"
        p.write_bytes(synteza.wav_druhu("pipani", "cteni", pan=pan))
        ch, d = _wav(p)
        L, R = d[0::2], d[1::2]
        assert ch == 2
        silny, slaby = (L, R) if vetsi == 0 else (R, L)
        assert max(map(abs, silny)) > 3 * max(map(abs, slaby)) > 0
    ch, d = _wav_bytes(synteza.wav_druhu("jemne", "cteni", pan=0.0))
    assert d[0::2] == d[1::2]           # střed: oba kanály stejně


def _wav_bytes(data):
    import io
    with wave.open(io.BytesIO(data)) as w:
        n, ch = w.getnframes(), w.getnchannels()
        return ch, struct.unpack(f"<{n * ch}h", w.readframes(n))


def test_cache_jednou_a_uklid(tmp_path):
    koren = tmp_path / "zvuky"
    stary = koren / "0123456789" / "jemne"
    stary.mkdir(parents=True)
    (stary / "x.wav").write_bytes(b"x")
    (koren / "muj-adresar").mkdir()
    c = synteza.varianta("jemne", "konec", 3, -0.6, adresar=str(koren))
    assert os.path.isfile(c) and not (koren / "0123456789").exists() and (koren / "muj-adresar").exists()
    assert "_t+3_p-50" in c                      # posun zaokrouhlený na čtvrtiny
    m = os.stat(c).st_mtime_ns
    assert synteza.varianta("jemne", "konec", 3, -0.55, adresar=str(koren)) == c
    assert os.stat(c).st_mtime_ns == m
    assert synteza.kvantuj_pan(5) == 0.75 <= synteza.MAX_PAN and synteza.kvantuj_pan(-0.1) == 0


def test_cache_dir_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path))
    assert synteza.cache_dir() == str(tmp_path / "familiar" / "zvuky")
    monkeypatch.setenv("XDG_CACHE_HOME", "relativni")
    assert synteza.cache_dir(home="/h") == "/h/.cache/familiar/zvuky"


# --- config -------------------------------------------------------------------------

def test_config_zvuky_validace(tmp_path):
    p = tmp_path / "c.toml"
    p.write_text('[zvuky]\nprofil = "vse"\ndruhy = ["tep", "cteni"]\nhustota = 6\n[zvuky.vlastni]\ntep = "~/t.wav"\n'
                 '[upozorneni]\nsada = "priroda"\n', encoding="utf-8")
    c = config.load(str(p))
    assert not c.errors and c["zvuky"]["profil"] == "vse" and c["zvuky"]["druhy"] == ["tep", "cteni"]
    assert c["zvuky"]["vlastni"]["tep"] == "~/t.wav" and c["upozorneni"]["sada"] == "priroda"
    p.write_text('[zvuky]\nprofil = "hlasite"\ndruhy = ["bum"]\nhustota = 0\npripominka_s = 1\n', encoding="utf-8")
    c = config.load(str(p))
    assert len(c.errors) == 4 and c["zvuky"] == config.ZVUKY
    assert "[zvuky]" in config.render(config.defaults())


def test_profil_ticho_vypne_zvuky_upozorneni():
    from familiar import upozorneni as up
    assert up.nastaveni(cfg(profil="ticho"))["zvuky"] is False
    assert up.nastaveni(cfg(profil="dulezite"))["zvuky"] is True


def test_upozorneni_hraje_pres_prehled(qapp):
    from familiar import upozorneni as up

    class Dbus:
        na_akci = na_zavreni = None

        def zobraz(self, args):
            return 5

        def zavri(self, nid):
            pass
    c = config.defaults()
    c["upozorneni"]["cekani_po_s"] = 0
    p = Prehravac()
    u = up.Upozorneni(c, dbus=Dbus(), prehravac=p, cas=lambda: T0)
    volano = []
    u.prehraj_zvuk = lambda *a: volano.append(a) or True
    u.udalost(1, up.KONEC, {"trvani_s": 5})
    assert volano == [(1, "konec", os.path.join(up.ZVUKY_DIR, "jemne", "konec.wav"), 60)] and p.hrane == []
    u.prehraj_zvuk = lambda *a: 1 / 0            # chyba přehledu: zahraje přehrávač sám
    u.udalost(2, up.KONEC, {"trvani_s": 5})
    assert len(p.hrane) == 1


@pytest.fixture(scope="module")
def qapp():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


@pytest.fixture
def home(tmp_path, monkeypatch, qapp):
    from familiar import kwin
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / "cache"))
    monkeypatch.setattr(kwin, "load", lambda: True)
    monkeypatch.setattr(kwin, "unload", lambda: None)
    return tmp_path


# --- služby: celý řetěz od hooku -------------------------------------------------------

def _sluzby(c):
    from familiar import sluzby, upozorneni as up
    from familiar.hub import Hub

    class Dbus:
        na_akci = na_zavreni = None

        def zobraz(self, args):
            return 5

        def zavri(self, nid):
            pass

    class Okno:
        pid = None

        def zastav(self):
            pass
    hub = Hub(reap=False, bind=False, cfg=c, transcripts=False)
    p = Prehravac()
    u = up.Upozorneni(c, dbus=Dbus(), prehravac=p)
    s = sluzby.Sluzby(hub, c, upozorneni=u, okno=Okno(), ikona=False)
    return hub, s, p


def msg(ts, hook, pid=7, **raw):
    return {"v": 1, "source": "claude-code", "pid": pid, "ts": ts,
            "raw": {"hook_event_name": hook, "session_id": f"s{pid}", "cwd": f"/home/x/projekt{pid}", **raw}}


def test_sluzby_prehled_od_hooku(home):
    c = cfg()
    c["upozorneni"]["cekani_po_s"] = 0.0
    hub, s, p = _sluzby(c)
    try:
        hub.receive(msg(0, "SessionStart", source="startup"))
        s.zvuky_prehled.hraje_do = float("-inf")         # testy nečekají, až zvuk dohraje
        hub.receive(msg(1, "UserPromptSubmit", prompt="tajné"))
        s.zvuky_prehled.hraje_do = float("-inf")
        hub.receive(msg(2, "PreToolUse", tool_name="Bash", tool_use_id="b1", command="python3 -m pytest -q"))
        s.zvuky_prehled.hraje_do = float("-inf")
        hub.receive(msg(5, "PostToolUse", tool_name="Bash", tool_use_id="b1", command="python3 -m pytest -q",
                        duration_ms=2900))
        s.zvuky_prehled.hraje_do = float("-inf")
        hub.receive(msg(9, "Stop", background_tasks=[]))
        jmena = [os.path.basename(c).split("_u")[0].removesuffix(".wav") for c, _ in p.hrane]
        assert jmena == ["prichod", "prijato", "shell", "testy_ok", "konec"], jmena
        assert all(c.startswith(str(home / "cache")) for c, _ in p.hrane)      # všechno s hlasem okna
        assert s.zvuky_prehled.relace[7].cwd == "/home/x/projekt7"
        # připomínka čekání z časovače služeb
        hub.receive(msg(20, "PermissionRequest", tool_name="Bash"))
        n = s.zvuky_prehled.nast
        p.hrane.clear()
        t = time.time() + n["cekani_po_s"] + n["pripominka_s"] + 1
        s.tick(t)
        assert [os.path.basename(c)[:10] for c, _ in p.hrane] == ["pripominka"]
        hub.receive(msg(21, "PostToolUse", tool_name="Bash"))         # odpověď ruší další připomínky
        s.tick(t + 10_000)
        assert len(p.hrane) == 1
    finally:
        s.ukonci()


def test_sluzby_pozice_z_listy_terminalu(home):
    from types import SimpleNamespace as NS
    from PySide6.QtGui import QGuiApplication
    hub, s, p = _sluzby(cfg())
    try:
        geo = QGuiApplication.primaryScreen().virtualGeometry()
        okno = NS(cislo=3)
        s.views = NS(view=NS(titulky=NS(okna={55: okno})),
                     zpravy=NS(listy={"3": {"x": geo.x(), "sirka": geo.width() // 2, "skryto": False}}))
        fam = NS(term=55, key=7)
        assert s.pozice(fam) == pytest.approx(0.25, abs=0.01)
        assert s.pozice(NS(term=None, key=7)) is None
        s.views = None
        assert s.pozice(fam) is None
    finally:
        s.ukonci()


# --- nastavení, nabídka, CLI, doctor ---------------------------------------------------

def test_nastaveni_zvuky(home):
    from familiar import nastaveni
    d = nastaveni.Nastaveni()
    for path in ("zvuky.profil", "zvuky.hlasitost_prubehu", "zvuky.hlas_okna"):
        assert d.fields[path].polozka.rezim == nastaveni.JEDNODUCHE, path
    f = d.fields["zvuky.druhy"]
    assert f.get() == list(config.DRUHY_ZVUKU) and set(f.widget.tlacitka) == set(config.DRUHY_ZVUKU)
    f.put(["tep", "cteni"])
    assert f.get() == ["cteni", "tep"]          # pořadí podle výčtu
    assert d.fields["upozorneni.druhy"].get() == config.UPOZORNENI["druhy"]
    p = d._prehravac = Prehravac()
    d.fields["upozorneni.sada"].put("pipani")
    assert d.prehraj("commit") and d.prehraj("konec")
    assert p.hrane[0] == (os.path.join(zp.ZVUKY_DIR, "pipani", "commit.wav"), round(60 * 0.4))
    assert p.hrane[1] == (os.path.join(zp.ZVUKY_DIR, "pipani", "konec.wav"), 60)
    d.fields["zvuky.profil"].put("vse")
    assert d.ulozit()
    assert config.load()["zvuky"]["profil"] == "vse" and config.load()["zvuky"]["druhy"] == ["cteni", "tep"]


def test_nabidka_profil_zvuku(home):
    from PySide6.QtWidgets import QApplication, QMenu
    from familiar import dock, nabidka
    from familiar.hub import Hub
    hub = Hub(reap=False, bind=False, transcripts=False)
    views = dock.Views(hub, None, config.load(), "dock")
    ui = nabidka.Ovladani(hub, views, lambda: views.apply(config.load()), tray=False)
    try:
        m = QMenu()
        ui.naplnit(m, None)
        a = next(a for a in m.actions() if a.text() == "Zvukový přehled")
        sub = a.menu()
        akce = {a.text(): a for a in sub.actions()}
        assert akce["Jen důležité"].isChecked() and not akce["Přehled práce"].isChecked()
        akce["Přehled práce"].trigger()
        QApplication.processEvents()
        assert config.load()["zvuky"]["profil"] == "prehled" and hub.cfg["zvuky"]["profil"] == "prehled"
    finally:
        views.view.close()


def test_cli_zvuky(home, capsys, monkeypatch):
    from familiar import cli
    hrano = []
    monkeypatch.setattr(cli, "_prehraj_cli", lambda c, h: hrano.append((c, h)) or True)
    assert cli.main(["zvuky"]) == 0
    out = capsys.readouterr().out
    assert "Profil dulezite" in out and "♪ konec" in out and "  tep " in out and "♪ pripominka" in out
    assert cli.main(["zvuky", "--prehraj", "testy_ok", "konec", "--sada", "priroda"]) == 0
    assert [os.path.basename(c) for c, _ in hrano] == ["testy_ok.wav", "konec.wav"]
    assert cli.main(["zvuky", "--prehraj", "tep", "--hlas", "1", "--pan", "-1"]) == 0
    assert hrano[-1][0].startswith(str(home / "cache")) and "_p-75" in hrano[-1][0]
    assert cli.main(["zvuky", "--prehraj", "pripominka", "--uroven", "3"]) == 0
    assert "_u3_" in hrano[-1][0]
    with pytest.raises(SystemExit):
        cli.main(["zvuky", "--prehraj", "nesmysl"])


def test_doctor_zvukovy_prehled(home, monkeypatch):
    from familiar import doctor
    c = config.defaults()
    ok, nazev, detail = doctor.zvukovy_prehled(c)
    assert ok is True and "profil dulezite" in detail and "hlas okna" in detail
    c["zvuky"]["profil"] = "ticho"
    assert "žádné zvuky" in doctor.zvukovy_prehled(c)[2]
    c["zvuky"]["profil"] = "prehled"
    monkeypatch.setattr(os, "access", lambda *a: False)
    assert doctor.zvukovy_prehled(c)[0] is None


def test_predpriprava_hlasu(tmp_path):
    import threading
    z = zp.ZvukovyPrehled(cfg(profil="dulezite"), Prehravac(), cache=str(tmp_path), predpriprava=True)
    z.udalost(1, ev("user.prompt"), {"cwd": "/projekt", "pozice": 0.0})
    pulton, pan = z.hlas(1)
    for t in threading.enumerate():
        if t.name == "familiar-zvuky":
            t.join(10)
    vyrobene = {os.path.basename(p).split("_u")[0] for p in (tmp_path / synteza.podpis() / "jemne").iterdir()}
    assert vyrobene == set(config.UPOZORNENI["druhy"]) | {"pripominka"}     # profil dulezite: nic z průběhu
    z.hlas(1)                       # hlas už je: podruhé nic
    assert not any(t.name == "familiar-zvuky" for t in threading.enumerate())
