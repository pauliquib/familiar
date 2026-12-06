# Okno titulku přes lištu terminálu (familiar/titulek_okno.py): okno, správa v perch (Titulky),
# zápis do skutečného titulku (OSC 2 do tty) a napojení na Perches, PerchZpravy a nabídku.
import json, math, os, subprocess, sys, time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from familiar import config, dock, titulek, titulek_okno
from familiar.hub import Hub


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def prostredi(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))      # bez stylů a kdeglobals uživatele
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path / "run"))
    os.makedirs(tmp_path / "run", mode=0o700)
    titulek_okno._nahlaseno.clear()


def cfg_(**t):
    c = config.defaults()
    c["titulek"].update(zapnuto=True, **t)
    return c


def familiar_(hub, pid=4242, term=777, cwd="/tmp/projekt", ts=None):
    hub.receive({"v": 1, "source": "claude-code", "pid": pid, "ts": ts or time.time(),
                 "raw": {"hook_event_name": "SessionStart", "cwd": cwd, "session_id": f"s{pid}"}})
    fam = hub.fams[pid]
    fam.term = term
    return fam


class Zapis:
    """Náhrada zápisu OSC 2: zaznamená (pid, text)."""

    def __init__(self):
        self.volani = []

    def __call__(self, pid, text):
        self.volani.append((pid, text))
        return True


def titulky(hub, cfg=None, tmp_path=None, **kw):
    z = dock.PerchZpravy()
    p = titulek.Prepisy(os.path.join(os.environ["XDG_RUNTIME_DIR"], "titulky.json"))
    t = titulek_okno.Titulky(hub, z, cfg or cfg_(), prepisy=p, zapis=kw.pop("zapis", None) or Zapis(), **kw)
    return t, z


# --- okno ---

def test_okno_titulek_priznaky_a_vstup(app):
    w = titulek_okno.Okno(777, 41)
    assert w.windowTitle() == "familiar-titulek|777|41|1"
    f = w.windowFlags()
    for flag in (Qt.FramelessWindowHint, Qt.WindowStaysOnTopHint, Qt.Tool, Qt.WindowDoesNotAcceptFocus,
                 Qt.WindowTransparentForInput):
        assert f & flag, flag
    assert w.testAttribute(Qt.WA_TranslucentBackground) and w.testAttribute(Qt.WA_ShowWithoutActivating)
    # velikost jde do titulku (perch.js podle ní okno vycentruje)
    styl = titulek.efektivni(titulek.PREDVOLBY["nativni"], "idle", "klid")
    assert w.nastav("projekt · téma", styl, "k1", True, 240, 28, 0.0, False)
    assert (w.width(), w.height()) == (240, 28) and w.windowTitle() == "familiar-titulek|777|41|240"
    w.close()


def test_okno_prekresli_jen_pri_zmene(app):
    w = titulek_okno.Okno(777, 42)
    w.show()
    styl = titulek.efektivni(titulek.PREDVOLBY["nativni"], "idle", "klid")
    args = ["projekt", styl, "k1", True, 200, 28, 0.0, False]
    assert w.nastav(*args)
    app.processEvents()
    n = w.prekresleni
    assert n >= 1
    for t in (0.0, 0.5, 1.0):       # styl neanimuje: čas nic nemění
        args[6] = t
        assert not w.nastav(*args)
    app.processEvents()
    assert w.prekresleni == n
    assert w.nastav("projekt 2", *args[1:])     # text
    assert w.nastav("projekt 2", styl, "k1", False, 200, 28, 1.0, False)       # aktivita
    assert w.nastav("projekt 2", styl, "k2", False, 200, 28, 1.0, False)       # styl
    assert w.nastav("projekt 2", styl, "k2", False, 210, 28, 1.0, False)       # rozměr
    assert w.nastav("projekt 2", styl, "k2", False, 210, 28, 1.5, True)        # animace zapnutá: snímek s časem
    assert not w.nastav("projekt 2", styl, "k2", False, 210, 28, 1.5, True)
    w.close()


def test_okno_kresli_listu_a_orez(app):
    w = titulek_okno.Okno(777, 43)
    styl = titulek.efektivni(titulek.PREDVOLBY["nativni"], "idle", "klid")
    w.nastav("projekt · téma", styl, "k", True, 240, 28, 0.0, False)
    img = w.grab().toImage()
    assert img.pixelColor(2, 2).alpha() == 255          # lišta zakrytá barvou lišty (původní text)
    w.nastav_orez([(0, 0, 40, 28)])
    img = w.grab().toImage()
    assert img.pixelColor(2, 2).alpha() == 0 and img.pixelColor(100, 14).alpha() == 255
    # bez textu nic nekreslí; pozadí „zadne“ lištu vyplní taky (původní text nesmí vykukovat),
    # jen s prepsat (původní text je náš) ne
    w.nastav_orez([])
    w.nastav("", styl, "k", True, 240, 28, 0.0, False)
    assert w.grab().toImage().pixelColor(2, 2).alpha() == 0
    zadne = titulek.slouc(styl, {"pozadi": {"druh": "zadne"}})
    w.nastav("projekt", zadne, "z", True, 240, 28, 0.0, False)
    assert w.grab().toImage().pixelColor(2, 2).alpha() == 255
    assert w.nastav("projekt", zadne, "z", True, 240, 28, 0.0, False, zakryt=False)
    assert w.grab().toImage().pixelColor(2, 2).alpha() == 0
    w.close()


# --- PerchZpravy.lista ---

def test_perch_zpravy_lista():
    z = dock.PerchZpravy()
    z.lista("9", "100,170.5,800,28.000000000000014,416,1|✳ Téma | x — Konsole")
    assert z.listy["9"] == {"x": 100.0, "y": 170.5, "sirka": 800, "vyska": 28, "volno": 416, "aktivni": True,
                            "skryto": False, "od": None, "kryt": None, "titulek": "✳ Téma | x — Konsole"}
    z.lista("9", "100,170,800,28,416,1,40,40,680|t")
    assert (z.listy["9"]["od"], z.listy["9"]["kryt"]) == (40, (40, 680))
    z.lista("9", "100,170,800,28,416,1,40|t")         # neúplné rozšíření = vadná zpráva
    assert "9" not in z.listy
    z.lista("9", "0,0,0,0,0,0|kitty")
    assert z.listy["9"]["skryto"] and z.listy["9"]["titulek"] == "kitty"
    z.lista("9", "nesmysl")
    assert "9" not in z.listy


# --- Titulky: okna, text, velikost ---

def test_titulky_okno_na_terminal_s_posledni_postavickou(app):
    hub = Hub(reap=False, bind=False, transcripts=False)
    a = familiar_(hub, 1, 777, "/tmp/alfa", ts=100.0)
    b = familiar_(hub, 2, 777, "/tmp/beta", ts=200.0)
    c = familiar_(hub, 3, 888, "/tmp/gama", ts=150.0)
    familiar_(hub, 4, None, "/tmp/bez")     # bez terminálu: bez okna
    t, _ = titulky(hub)
    t.sync([a, b, c, hub.fams[4]])
    assert set(t.okna) == {777, 888}
    assert t.vybrane[777] is b and t.okna[777].text == "beta"
    a.udalosti.append((300.0, "user.prompt"))       # a dostala událost později
    t.sync([a, b, c])
    t.snimek()
    assert t.vybrane[777] is a and t.okna[777].text == "alfa"
    # postavička odešla: okno zmizí
    t.sync([a, b])
    assert set(t.okna) == {777}
    t.close()
    assert not t.okna


def test_titulky_lista_vyska_sirka_tema(app):
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    t, z = titulky(hub)
    t.sync([fam])
    w = t.okna[777]
    assert w.height() == titulek_okno.VYSKA
    z.lista(str(w.cislo), "100,170,800,30,416,1|✳ Simulace antén — Konsole")
    t.snimek()
    assert w.text == "projekt · Simulace antén" and w.height() == 30
    obsah = w.kresba.velikost(w.text, 30)[0]
    assert w.width() >= obsah and w.width() <= 416
    assert w.windowTitle() == f"familiar-titulek|777|{w.cislo}|{w.width()}"
    # málo místa mezi postavičkami: nejvýš volno, pod SIRKA_MIN nic
    z.lista(str(w.cislo), "100,170,800,30,120,1|✳ Simulace antén — Konsole")
    t.snimek()
    assert w.width() == 120
    z.lista(str(w.cislo), "100,170,800,30,10,1|✳ Simulace antén — Konsole")
    t.snimek()
    assert w.width() == 1
    # max_sirka lišty omezí obsah, ne zakrytí původního textu lišty
    t.configure(cfg_(max_sirka=0.2))
    z.lista(str(w.cislo), "100,170,800,30,700,0|✳ Simulace antén")
    t.snimek()
    assert w.width() == 160 and not w.aktivni
    z.lista(str(w.cislo), "100,170,800,30,700,0|" + "Velmi dlouhý původní titulek terminálu " * 2)
    t.snimek()
    assert w.width() > 300
    # schovaná lišta: nic se nepřepočítá ani nekreslí
    z.lista(str(w.cislo), "0,0,0,0,0,0|✳ Jiné téma")
    assert not t._okno(w, fam, time.time())
    t.close()


def test_titulky_zakryje_puvodni_text_i_pod_postavickou(app):
    """S polohou od perch.js (od, k1–k2): text ve volném místě, okno navíc přes celý odhad
    původního textu lišty (vycentrovaný v k1–k2), i za hranici volna, kde sedí postavička."""
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    t, z = titulky(hub)
    t.sync([fam])
    w = t.okna[777]
    caption = "✳ " + "Dlouhý původní titulek terminálu " * 3
    # lišta 800, volno 40…500 (postavička vpravo), text lišty smí být v 40…680
    z.lista(str(w.cislo), "100,170,800,30,460,1,40,40,680|" + caption)
    t.snimek()
    dx, tx, tw = w.dx, w.tx, w.tw
    assert 0 < tw <= 460 and 40 <= dx + tx and dx + tx + tw <= 500
    puvodni = t._sirka_puvodniho(caption)
    assert puvodni > 460
    cx = max(40, 400 - min(puvodni, 640) / 2)
    assert dx == min(dx + tx, int(cx)) and dx + w.width() > 500 and dx + w.width() <= 680
    assert w.windowTitle() == f"familiar-titulek|777|{w.cislo}|{w.width()}|{dx}|{tx}|{tw}"
    # starý perch.js (bez od): okno přes celou šířku jako dřív, bez polohy
    z.lista(str(w.cislo), "100,170,800,30,416,1|" + caption)
    t.snimek()
    assert w.dx is None and w.width() <= 416 and w.windowTitle() == f"familiar-titulek|777|{w.cislo}|{w.width()}"
    t.close()


def test_titulky_zakryti_od_perch_js(app):
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    t, z = titulky(hub)
    t.sync([fam])
    w = t.okna[777]
    z.orez(str(w.cislo), "0,0,40,10")
    t.snimek()
    assert w.orez.boundingRect().getRect() == (0, 0, 40, 10)
    t.close()


def test_titulky_zapnuti_vypnuti_za_behu(app):
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    t, _ = titulky(hub, config.defaults())          # vypnuto
    t.sync([fam])
    assert not t.okna and not t.timer.isActive()
    t.configure(cfg_())
    t.sync([fam])
    assert set(t.okna) == {777} and t.timer.isActive()
    t.configure(config.defaults())
    assert not t.okna and not t.timer.isActive()
    t.close()


def test_titulky_animace_jen_kdyz_smi(app):
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    t, z = titulky(hub, cfg_(styl="plamen", snimek_ms=40))
    t.sync([fam])
    w = t.okna[777]
    z.lista(str(w.cislo), "100,170,800,30,416,1|x")
    assert t._okno(w, fam, time.time())
    t.snimek()
    assert t.timer.interval() == 40
    c = cfg_(styl="plamen", snimek_ms=40)
    c["soustredeni"] = True         # soustředění: statický první snímek
    t.configure(c)
    assert not t._okno(w, fam, time.time()) and w.t == 0.0
    t.configure(cfg_(styl="plamen", animace=False))
    assert not t._okno(w, fam, time.time())
    t.snimek()
    assert t.timer.interval() == titulek_okno.KLID_MS
    t.configure(cfg_(styl="nativni"))      # změna stylu přejde prolnutím (přechod běží, ne animace stylu)
    assert t._okno(w, fam, time.time()) and w.prechazi()
    time.sleep(titulek_okno.PRECHOD_S + 0.05)
    assert not t._okno(w, fam, time.time()) and not w.prechazi()     # doběhl; nativni neanimuje
    t.close()


def test_titulky_prepisy_a_styly_za_behu(app, tmp_path):
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub, pid=os.getpid())       # živý proces (úklid přepisů mrtvých)
    t, z = titulky(hub)
    t.sync([fam])
    w = t.okna[777]
    # jiný proces (familiar titulek) zapíše přepis: daemon ho převezme při kontrole souborů
    cizi = titulek.Prepisy(t.prepisy.cesta)
    cizi.nastav(os.getpid(), text="Anténa F3.8", styl="neon")
    t._kontrola = float("-inf")
    t.snimek()
    assert w.text == "Anténa F3.8" and t.styl_id(fam) == "neon"
    # uživatelský styl se stejným id přebije předvolbu, nový se objeví bez restartu
    vlastni = titulek.slouc(titulek.PREDVOLBY["nativni"], {"id": "muj", "nazev": "Můj"})
    titulek.uloz_styl(vlastni)
    cizi.nastav(os.getpid(), styl="muj")
    t._kontrola = float("-inf")
    t.snimek()
    assert t.styl_id(fam) == "muj" and "muj" in t.styly()
    # neexistující styl = nativni
    cizi.nastav(os.getpid(), styl="neni")
    t._kontrola = float("-inf")
    t.snimek()
    assert t.styl_id(fam) == "nativni"
    # úklid: přepis mrtvého procesu zmizí
    cizi.nacti()
    cizi.nastav(99999999, text="mrtvý")
    t._kontrola = t._uklid = float("-inf")
    t.snimek()
    assert "99999999" not in t.prepisy.data and str(os.getpid()) in t.prepisy.data
    t.close()


# --- prepsat: OSC 2 do tty ---

def test_osc_bez_ridicich_znaku():
    assert titulek_okno.osc_titulek("a\x1b]0;x\x07b\x9cc\nd") == b"\x1b]2;a ]0;x b c d\x07"
    assert len(titulek_okno.osc_titulek("x" * 1000)) == len(b"\x1b]2;\x07") + titulek_okno.OSC_MAX


def test_zapis_do_tty_procesu():
    master, slave = os.openpty()
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"], stdin=slave,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(100):
            if titulek_okno.tty_procesu(p.pid) == os.ttyname(slave):
                break
            time.sleep(0.02)
        assert titulek_okno.tty_procesu(p.pid) == os.ttyname(slave)
        assert titulek_okno.zapis_titulek(p.pid, "Anténa ⚙")
        assert os.read(master, 1000) == "\x1b]2;Anténa ⚙\x07".encode()
    finally:
        p.kill()
        p.wait()
        os.close(master)
        os.close(slave)
    # proces bez tty / neexistující: tiše False (zaloguje se jednou)
    assert not titulek_okno.zapis_titulek(99999999, "x")
    assert not titulek_okno.zapis_titulek(os.getpid(), "x", cesta="/neexistuje/pts/1")


def test_prepsat_zapise_a_drzi_proti_claude_code(app, monkeypatch):
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub, pid=os.getpid())
    zapis = Zapis()
    hodiny = [1000.0]
    monkeypatch.setattr(titulek_okno.time, "monotonic", lambda: hodiny[0])
    t, z = titulky(hub, cfg_(prepsat=True), zapis=zapis)
    t._terminaly[777] = "konsole"
    t.sync([fam])
    w = t.okna[777]
    z.lista(str(w.cislo), "100,170,800,30,416,1|✳ Simulace antén — Konsole")
    t.snimek()
    assert zapis.volani == [(os.getpid(), "projekt · Simulace antén")]
    # perch.js hlásí náš text: téma zůstává od Claude Code, nic dalšího se nepíše
    z.lista(str(w.cislo), "100,170,800,30,416,1|projekt · Simulace antén — Konsole")
    hodiny[0] += 5
    t.snimek()
    assert len(zapis.volani) == 1 and w.text == "projekt · Simulace antén"
    # Claude Code titulek přepsal (nové téma): zapsat znovu, ale nejdřív po PRETAHOVANI_S
    z.lista(str(w.cislo), "100,170,800,30,416,1|✳ Nové téma — Konsole")
    hodiny[0] += 0.1
    t.snimek()      # text se změnil (nové téma) → ZMENA_S od posledního zápisu už uběhla
    assert zapis.volani[-1] == (os.getpid(), "projekt · Nové téma")
    z.lista(str(w.cislo), "100,170,800,30,416,1|⠂ Nové téma — Konsole")        # spinner CC
    hodiny[0] += 0.3
    t.snimek()
    assert len(zapis.volani) == 2       # stejný text, přetahování: až po 1 s
    hodiny[0] += 1.0
    t.snimek()
    assert zapis.volani[-1] == (os.getpid(), "projekt · Nové téma") and len(zapis.volani) == 3
    # vypnutí prepsat: zpět poslední téma od Claude Code (bez přípony terminálu)
    t.configure(cfg_(prepsat=False))
    assert zapis.volani[-1] == (os.getpid(), "⠂ Nové téma")
    n = len(zapis.volani)
    t.snimek()
    t.close()
    assert len(zapis.volani) == n


def test_prepsat_vrati_titulek_pri_konci(app):
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub, pid=os.getpid())
    zapis = Zapis()
    t, z = titulky(hub, cfg_(prepsat=True), zapis=zapis)
    t._terminaly[777] = "kitty"
    t.sync([fam])
    t.snimek()      # bez hlášení lišty se nepíše (téma od Claude Code by se přepsalo dřív, než ho známe)
    assert zapis.volani == []
    z.lista(str(t.okna[777].cislo), "100,170,800,30,416,1|kitty")
    t.snimek()      # výchozí titulek terminálu = bez tématu
    assert zapis.volani == [(os.getpid(), "projekt")]
    t.vrat_titulky()
    assert zapis.volani[-1] == (os.getpid(), "")         # výchozí titulek terminálu
    t.vrat_titulky()        # podruhé nic
    assert len(zapis.volani) == 2
    t.close()


# --- Perches a Views ---

def test_perches_drzi_okna_titulku(app):
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    z = dock.PerchZpravy()
    p = dock.Perches(hub, cfg=cfg_(), zpravy=z)
    p.titulky.prepisy = titulek.Prepisy(os.path.join(os.environ["XDG_RUNTIME_DIR"], "t.json"))
    p.tick()
    assert set(p.titulky.okna) == {777}
    w = p.titulky.okna[777]
    # číslo okna titulku je z řady oken postaviček (zprávy orez se nepletou)
    assert w.cislo != p.windows[fam.key].cislo
    p.configure(config.defaults())      # vypnutí za běhu
    assert not p.titulky.okna
    p.configure(cfg_())
    p.tick()
    assert set(p.titulky.okna) == {777}
    p.close()
    assert not p.titulky.okna


def test_umistovac_dostane_okna_titulku(app):
    hub = Hub(reap=False, bind=False, transcripts=False)
    familiar_(hub)

    class Umistovac:
        def umisti(self, perches, now=None, titulky=()):
            self.vola = (list(perches), list(titulky))
    u = Umistovac()
    p = dock.Perches(hub, cfg=cfg_(), umistovac=u)
    p.tick()
    assert len(u.vola[0]) == 1 and u.vola[1] == p.titulky.okna_list() and len(u.vola[1]) == 1
    assert not p.titulky.okna[777].isVisible()      # ukáže ho až umísťovač na jeho místě
    p.close()


# --- review: prepsat s víc záložkami, příponou KWinu, terminálem bez titulků, po pádu daemonu ---

def _lista(z, w, caption, aktivni=1):
    z.lista(str(w.cislo), f"100,170,800,30,416,{aktivni}|{caption}")


def test_prepsat_vic_zalozek_na_jednom_terminalu(app, monkeypatch):
    """Dvě postavičky v záložkách jednoho Konsole (stejný pid terminálu), titulek okna je titulek
    aktivní záložky A. Dřív: stav jeden na terminál → cizí titulek (text záložky A) se bral jako
    téma vybrané postavičky a titulek se nafukoval („alfa · alfa · alfa…“)."""
    hub = Hub(reap=False, bind=False, transcripts=False)
    pa, pb = os.getpid(), os.getppid()          # živé procesy (vrácení titulků)
    a = familiar_(hub, pa, 777, "/tmp/alfa", ts=time.time() - 10)
    b = familiar_(hub, pb, 777, "/tmp/beta", ts=time.time() - 5)
    tty = {pa: "✳ Téma A", pb: "✳ Téma B"}

    def zapis(pid, text):
        tty[pid] = text
        zapis.volani.append((pid, text))
        return True
    zapis.volani = []
    hodiny = [1000.0]
    monkeypatch.setattr(titulek_okno.time, "monotonic", lambda: hodiny[0])
    t, z = titulky(hub, cfg_(prepsat=True), zapis=zapis)
    t._terminaly[777] = "konsole"
    t.sync([a, b])
    w = t.okna[777]
    for i in range(12):
        f = a if i % 2 else b           # události se střídají
        f.udalosti.append((time.time() + i, "x"))
        t.sync([a, b])
        _lista(z, w, f"{tty[pa]} — Konsole")      # aktivní je pořád záložka A
        hodiny[0] += 1.1
        t.snimek()
        assert w.text in ("alfa", "beta"), w.text
    # každá záložka dostala svůj text jen jednou, nic se nenafouklo ani nepřetahovalo
    assert sorted(zapis.volani) == sorted([(pa, "alfa"), (pb, "beta")])
    # Claude Code v záložce A přepíše titulek: s víc postavičkami to není téma vybrané a nepřetahuje se
    tty[pa] = "✳ Nové téma A"
    _lista(z, w, f"{tty[pa]} — Konsole")
    for _ in range(3):
        hodiny[0] += 1.1
        t.snimek()
    assert w.text in ("alfa", "beta") and len(zapis.volani) == 2
    # konec: titulek zpět do každého tty, do kterého se psalo
    t.vrat_titulky()
    assert sorted(zapis.volani[2:]) == sorted([(pa, ""), (pb, "")])
    t.close()


def test_prepsat_jedina_postavicka_po_odchodu_druhe(app, monkeypatch):
    """Na terminálu zbyla jediná postavička: titulek je zase jednoznačně její (téma od CC)."""
    hub = Hub(reap=False, bind=False, transcripts=False)
    a = familiar_(hub, 11, 777, "/tmp/alfa", ts=100.0)
    b = familiar_(hub, 12, 777, "/tmp/beta", ts=200.0)
    zapis = Zapis()
    hodiny = [1000.0]
    monkeypatch.setattr(titulek_okno.time, "monotonic", lambda: hodiny[0])
    t, z = titulky(hub, cfg_(prepsat=True), zapis=zapis)
    t.sync([a, b])
    w = t.okna[777]
    _lista(z, w, "✳ Téma A")
    t.snimek()
    assert w.text == "beta"     # titulek může být z jiné záložky
    t.sync([a])
    hodiny[0] += 1
    t.snimek()
    assert w.text == "alfa · Téma A" and set(t.stavy[777].procesy) == {11}
    t.close()


def test_prepsat_pripona_kwinu_u_stejnych_titulku(app, monkeypatch):
    """KWin u oken se stejným titulkem připíše „ <2>“ + LRM: i tak je to náš text, ne téma."""
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    zapis = Zapis()
    hodiny = [1000.0]
    monkeypatch.setattr(titulek_okno.time, "monotonic", lambda: hodiny[0])
    t, z = titulky(hub, cfg_(prepsat=True), zapis=zapis)
    t._terminaly[777] = "konsole"
    t.sync([fam])
    w = t.okna[777]
    _lista(z, w, "✳ Téma — Konsole")
    t.snimek()
    assert zapis.volani == [(4242, "projekt · Téma")]
    _lista(z, w, "projekt · Téma — Konsole <2>‎")
    for _ in range(4):
        hodiny[0] += 2
        t.snimek()
    assert len(zapis.volani) == 1 and w.text == "projekt · Téma"
    t.close()


def test_prepsat_terminal_zapis_neukazuje(app, monkeypatch):
    """tmux/screen/vypnutý dynamický titulek: titulek okna se po zápisu nemění. Dřív zápis OSC 2
    každou sekundu donekonečna a „tmux“ jako téma. Teď: titulek, který se po zápisu nezměnil, není
    téma; opakování s rostoucím odstupem, po POKUSY_MAX konec (zaloguje se jednou), změna textu
    zápis obnoví."""
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    zapis = Zapis()
    hodiny = [1000.0]
    monkeypatch.setattr(titulek_okno.time, "monotonic", lambda: hodiny[0])
    t, z = titulky(hub, cfg_(prepsat=True), zapis=zapis)
    t.sync([fam])
    w = t.okna[777]
    _lista(z, w, "tmux")
    logy = []       # caplog nestačí: log.setup v jiných testech vypne propagaci loggeru familiar
    monkeypatch.setattr(titulek_okno.lg, "info", lambda zprava, *a: logy.append(zprava % a))
    for _ in range(120):
        hodiny[0] += 1.01
        t.snimek()
    texty = [x for _, x in zapis.volani]
    assert w.text == "projekt" and texty[-1] == "projekt"
    assert texty.count("projekt") == titulek_okno.POKUSY_MAX and len(texty) <= titulek_okno.POKUSY_MAX + 1
    assert len([z for z in logy if "neukazuje" in z]) == 1
    # změna textu: zapíše se znovu (a zase jen párkrát)
    fam.cwd = "/tmp/jiny"
    n = len(zapis.volani)
    for _ in range(120):
        hodiny[0] += 1.01
        t.snimek()
    assert zapis.volani[n] == (4242, "jiny") and len(zapis.volani) - n == titulek_okno.POKUSY_MAX
    t.close()


def test_prepsat_dlouhy_text_orezany_v_osc(app, monkeypatch):
    """Text delší než OSC_MAX: terminál ukáže oříznutý, ten se musí poznat jako náš (dřív se
    porovnával neoříznutý a zapisovalo se každou sekundu)."""
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    zapis = Zapis()
    hodiny = [1000.0]
    monkeypatch.setattr(titulek_okno.time, "monotonic", lambda: hodiny[0])
    t, z = titulky(hub, cfg_(prepsat=True), zapis=zapis)
    t._terminaly[777] = "konsole"
    t.prepisy.nastav(4242, text="Dlouhé " * 60)
    t._uklid = float("inf")         # pid 4242 neběží: přepis nesmí zmizet úklidem
    t.sync([fam])
    w = t.okna[777]
    _lista(z, w, "✳ Téma — Konsole")
    t.snimek()
    assert len(zapis.volani) == 1 and len(zapis.volani[0][1]) == titulek_okno.OSC_MAX
    _lista(z, w, zapis.volani[0][1] + " — Konsole")
    for _ in range(5):
        hodiny[0] += 1.5
        t.snimek()
    assert len(zapis.volani) == 1
    t.close()


def test_prepsat_po_nacistem_konci_daemonu(app, monkeypatch):
    """SIGKILL daemonu: v titulku zůstane náš text. Nový daemon ho nesmí vzít za téma (dřív
    „familiar · familiar“): zapsané texty se ukládají vedle přepisů a bez nich pomůže, že titulek
    je náš text bez tématu."""
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub, cwd="/tmp/familiar")
    hodiny = [1000.0]
    monkeypatch.setattr(titulek_okno.time, "monotonic", lambda: hodiny[0])
    # bez uložených textů (předchozí daemon je neuložil): titulek „familiar“ = náš text bez tématu
    zapis = Zapis()
    t, z = titulky(hub, cfg_(prepsat=True), zapis=zapis)
    t.sync([fam])
    w = t.okna[777]
    tty = ["familiar"]
    for _ in range(4):
        _lista(z, w, f"{tty[0]} — Konsole")
        hodiny[0] += 1.1
        t.snimek()
        if zapis.volani:
            tty[0] = zapis.volani[-1][1]
    assert w.text == "familiar" and {x for _, x in zapis.volani} <= {"familiar"}
    # s tématem: první daemon zapíše „familiar · Téma“ a spadne (bez vrat_titulky)
    _lista(z, w, "✳ Téma — Konsole")
    hodiny[0] += 1.1
    t.snimek()
    assert zapis.volani[-1] == (4242, "familiar · Téma")
    cesta = titulek_okno.zapsane_path(t.prepisy.cesta)
    assert os.path.isfile(cesta)
    t.timer.stop()
    # nový daemon: v titulku je pořád náš text → není téma
    zapis2 = Zapis()
    t2, z2 = titulky(hub, cfg_(prepsat=True), zapis=zapis2)
    t2.sync([fam])
    w2 = t2.okna[777]
    _lista(z2, w2, "familiar · Téma — Konsole")
    for _ in range(3):
        hodiny[0] += 1.1
        t2.snimek()
    assert "Téma · " not in w2.text and w2.text.count("familiar") == 1
    assert all(x.count("familiar") == 1 for _, x in zapis2.volani)
    t2.close()
    # rozbitý soubor zapsaných textů = žádné, nic nespadne
    with open(cesta, "w") as f:
        f.write("{nesmysl")
    assert titulek_okno.Zapsane(cesta).klice == set()
    with open(cesta, "w") as f:
        json.dump({"²": ["x"], "12": ["a", 5, ""], "13": "b", "14": ["c"]}, f)
    assert titulek_okno.Zapsane(cesta).data == {"12": ["a"], "14": ["c"]}


def test_zapsane_drzi_jen_posledni(tmp_path):
    z = titulek_okno.Zapsane(str(tmp_path / "z.json"))
    for i in range(titulek_okno.ZAPSANE_TEXTU + 3):
        z.pridej(1, f"t{i}")
    for p in range(titulek_okno.ZAPSANE_PIDU + 5):
        z.pridej(100 + p, "x")
    znovu = titulek_okno.Zapsane(str(tmp_path / "z.json"))
    assert len(znovu.data) == titulek_okno.ZAPSANE_PIDU and "1" not in znovu.data
    assert znovu.klice == {"x"}


# --- review: částečný zápis do plného tty ---

def _precti(fd):
    import select
    out = b""
    while select.select([fd], [], [], 0.05)[0]:
        out += os.read(fd, 4096)
    return out


def test_zapis_do_plneho_tty_dopise_nebo_ukonci_osc(monkeypatch):
    """os.write s O_NONBLOCK může zapsat jen část: neukončená OSC 2 by pohltila výstup Claude
    Code. Zápis se dopíše (select na zápis), a když nejde, aspoň se ukončí BEL."""
    master, slave = os.openpty()
    cesta = os.ttyname(slave)
    cil = os.stat(cesta)
    pravy = os.write
    rezim = ["po_kouskach"]
    vola = []

    def write(fd, data):
        try:
            nas = os.path.samestat(os.fstat(fd), cil)
        except OSError:
            nas = False
        if not nas:
            return pravy(fd, data)
        vola.append(bytes(data))
        if rezim[0] == "po_kouskach":
            if len(vola) % 2 == 0:
                raise BlockingIOError
            return pravy(fd, bytes(data[:3]))
        if rezim[0] == "zasekne":
            if len(vola) == 1:
                return pravy(fd, bytes(data[:4]))
            if bytes(data) == b"\x07":
                return pravy(fd, data)
            raise BlockingIOError
        raise BlockingIOError       # "nic": tty plné od začátku
    monkeypatch.setattr(titulek_okno.os, "write", write)
    try:
        assert titulek_okno.zapis_titulek(os.getpid(), "Anténa", cesta=cesta)
        assert _precti(master) == "\x1b]2;Anténa\x07".encode()
        rezim[0], vola[:] = "zasekne", []
        assert not titulek_okno.zapis_titulek(os.getpid(), "Anténa", cesta=cesta)
        assert _precti(master) == b"\x1b]2;\x07"       # sekvence ukončená, výstup CC se nepohltí
        rezim[0], vola[:] = "nic", []
        assert not titulek_okno.zapis_titulek(os.getpid(), "Anténa", cesta=cesta)
        assert _precti(master) == b""
    finally:
        monkeypatch.undo()
        os.close(master)
        os.close(slave)


# --- review: vadný klíč přepisu, verze stylů, ořez hned ---

def test_vadny_pid_v_prepisech_neshodi_snimek(app):
    """„²“ prošlo str.isdigit() a int() pak v úklidu přepisů spadl celý snímek."""
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub, pid=os.getpid())
    t, _ = titulky(hub)
    with open(t.prepisy.cesta, "w") as f:
        json.dump({"²": {"text": "x"}, str(os.getpid()): {"text": "Můj"}}, f)
    t.sync([fam])
    t.snimek()
    assert "²" not in t.prepisy.data and t.okna[777].text == "Můj"
    assert not titulek_okno._zije("²") and not titulek_okno._zije(None)
    t.close()


def test_zmena_stylu_za_behu_vzdy_prekresli(app, monkeypatch):
    """Klíč efektivního stylu obsahoval id(slovníku stylů): po přenačtení mohl nový slovník dostat
    stejné id a změna stylu se neprojevila. Teď čítač verzí."""
    import copy
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    s = copy.deepcopy(titulek.PREDVOLBY["neon"])
    s.update(id="muj", nazev="Můj")
    s["vypln"]["barvy"] = ["#ff0000"]
    cesta = titulek.uloz_styl(s)
    t, z = titulky(hub, cfg_(styl="muj"))
    t.sync([fam])
    w = t.okna[777]
    _lista(z, w, "x")
    hodiny = [1000.0]
    monkeypatch.setattr(titulek_okno.time, "monotonic", lambda: hodiny[0])
    t.snimek()
    assert w.kresba.barvy[0].name() == "#ff0000"
    klice = {w.klic_stylu}
    for i in range(5):
        s["vypln"]["barvy"] = [f"#00ff0{i}"]
        titulek.uloz_styl(s)
        os.utime(cesta, ns=(10**18 + i, 10**18 + i))       # jiný mtime i při rychlém zápisu
        hodiny[0] += 1.0
        t.snimek()
        assert w.kresba.barvy[0].name() == f"#00ff0{i}"
        klice.add(w.klic_stylu)
    assert len(klice) == 6
    t.close()


def test_orez_okna_titulku_hned_v_ticku(app):
    """Ořez od perch.js se uplatní hned v Perches.tick, ne až ve snímku Titulky (do 200 ms)."""
    hub = Hub(reap=False, bind=False, transcripts=False)
    familiar_(hub)
    z = dock.PerchZpravy()
    p = dock.Perches(hub, cfg=cfg_(), zpravy=z)
    p.titulky.prepisy = titulek.Prepisy(os.path.join(os.environ["XDG_RUNTIME_DIR"], "t.json"))
    p.titulky.timer.stop()          # snímek titulků neběží
    p.tick()
    w = p.titulky.okna[777]
    assert w.orez.isEmpty()
    z.orez(str(w.cislo), "0,0,40,10")
    p.tick()
    assert w.orez.boundingRect().getRect() == (0, 0, 40, 10)
    p.close()


# --- přechody (prolnutí, posun textu, náběh z průhledna) ---

def _hodiny_na(monkeypatch, t=1000.0):
    """Hodiny okna a titulků pod kontrolou testu (hod[0] = teď)."""
    hod = [t]
    monkeypatch.setattr(titulek_okno, "hodiny", lambda: hod[0])
    return hod


def _alfa(img):
    """Největší alfa vzorkovaných pixelů obrazu (0 = úplně průhledný)."""
    return max(img.pixelColor(x, y).alpha() for x in range(0, img.width(), 3) for y in range(0, img.height(), 2))


def _styl_nativni():
    return titulek.efektivni(titulek.PREDVOLBY["nativni"], "idle", "klid")


def test_prechod_nabeh_z_pruhledna(app, monkeypatch):
    hod = _hodiny_na(monkeypatch)
    styl = _styl_nativni()
    w = titulek_okno.Okno(777, 50)
    w.nastav("projekt", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    assert not w.prechazi()                     # skrytě: žádný přechod, to až při zobrazení
    w.show()
    assert w.prechazi()
    assert _alfa(w._skladej(hod[0])) == 0       # začátek: průhledno
    hod[0] += titulek_okno.PRECHOD_S / 2
    assert 0 < _alfa(w._skladej(hod[0])) < 255  # uprostřed: napůl
    hod[0] += titulek_okno.PRECHOD_S
    assert w._skladej(hod[0]) is None           # doběhl: kreslí se přímo
    assert w.nastav("projekt", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    assert not w.prechazi() and w._stary is None
    w.close()


def test_prechod_pri_zmene_textu_posouva(app, monkeypatch):
    hod = _hodiny_na(monkeypatch)
    styl = _styl_nativni()
    w = titulek_okno.Okno(777, 51)
    w.nastav("projekt", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    w.show()
    hod[0] += titulek_okno.PRECHOD_S + 0.01
    w.nastav("projekt", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    assert not w.prechazi()
    assert w.nastav("projekt 2", styl, "k1", True, 210, 28, 0.0, False, True, None, prechod=True)
    assert w.prechazi() and w._posun and w._stary is not None
    assert (w._stary.width(), w._stary.devicePixelRatio()) == (200 * w.devicePixelRatioF(), w.devicePixelRatioF())
    assert w._skladej(hod[0]) is not None
    hod[0] += titulek_okno.PRECHOD_S + 0.01
    assert w._skladej(hod[0]) is None
    w.close()


def test_prechod_pri_zmene_stylu_bez_posunu(app, monkeypatch):
    hod = _hodiny_na(monkeypatch)
    w = titulek_okno.Okno(777, 52)
    w.nastav("projekt", _styl_nativni(), "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    w.show()
    hod[0] += titulek_okno.PRECHOD_S + 0.01
    w.nastav("projekt", _styl_nativni(), "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    styl2 = titulek.efektivni(titulek.PREDVOLBY["neon"], "idle", "klid")
    assert w.nastav("projekt", styl2, "k2", True, 200, 28, 0.0, False, True, None, prechod=True)
    assert w.prechazi() and not w._posun
    w.close()


def test_prechod_nespusti_zmena_rozmeru_ani_aktivity(app, monkeypatch):
    hod = _hodiny_na(monkeypatch)
    styl = _styl_nativni()
    w = titulek_okno.Okno(777, 53)
    w.nastav("projekt", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    w.show()
    hod[0] += titulek_okno.PRECHOD_S + 0.01
    w.nastav("projekt", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    assert w.nastav("projekt", styl, "k1", True, 230, 28, 0.0, False, True, None, prechod=True)    # rozměr
    assert not w.prechazi()
    assert w.nastav("projekt", styl, "k1", False, 230, 28, 0.0, False, True, None, prechod=True)   # aktivita
    assert not w.prechazi()
    w.close()


def test_prechod_jen_kdyz_smi(app, monkeypatch):
    hod = _hodiny_na(monkeypatch)
    styl = _styl_nativni()
    w = titulek_okno.Okno(777, 54)
    w.nastav("projekt", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=False)
    w.show()
    assert not w.prechazi()                     # animace nebo soustředění: první snímek hned
    assert w.nastav("projekt 2", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=False)
    assert not w.prechazi() and w._stary is None
    w.close()


def test_prechod_navaze_z_viditelneho_obrazu(app, monkeypatch):
    hod = _hodiny_na(monkeypatch)
    styl = _styl_nativni()
    w = titulek_okno.Okno(777, 55)
    w.nastav("projekt", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    w.show()
    hod[0] += titulek_okno.PRECHOD_S + 0.01
    w.nastav("projekt", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    w.nastav("projekt 2", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    hod[0] += titulek_okno.PRECHOD_S / 2
    viditelny = w._skladej(hod[0])
    w.nastav("projekt 3", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    assert w._prechod == hod[0]                 # nový přechod začíná teď
    assert _alfa(w._stary) == _alfa(viditelny)  # starý obraz je to, co bylo vidět (ne čistý starý text)
    w.close()


def test_prechod_dobehne_a_prestane_prekreslovat(app, monkeypatch):
    hod = _hodiny_na(monkeypatch)
    styl = _styl_nativni()
    w = titulek_okno.Okno(777, 56)
    w.nastav("projekt", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    w.show()
    w.nastav("projekt 2", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    assert w.prechazi()
    hod[0] += titulek_okno.PRECHOD_S + 0.01
    assert w.nastav("projekt 2", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)   # poslední snímek
    assert not w.prechazi() and w._stary is None
    app.processEvents()
    n = w.prekresleni
    assert not w.nastav("projekt 2", styl, "k1", True, 200, 28, 0.0, False, True, None, prechod=True)
    app.processEvents()
    assert w.prekresleni == n
    w.close()


def test_titulky_prechod_rychly_casovac_a_klid(app, monkeypatch):
    hod = _hodiny_na(monkeypatch)
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    t, z = titulky(hub, cfg_(styl="nativni", snimek_ms=40, animace=True))
    t.sync([fam])
    w = t.okna[777]
    z.lista(str(w.cislo), "100,170,800,30,416,1|projekt A")
    t.snimek()
    assert w.prechazi() and t.timer.interval() == 40        # přechod běží: rychle a každý snímek
    n = w.prekresleni
    hod[0] += 0.1
    t.snimek()
    assert t.timer.interval() == 40 and w.prechazi()
    hod[0] += titulek_okno.PRECHOD_S
    t.snimek()
    app.processEvents()
    assert not w.prechazi() and t.timer.interval() == titulek_okno.KLID_MS
    assert w.prekresleni > n
    n = w.prekresleni
    hod[0] += 1.0
    t.snimek()
    app.processEvents()
    assert w.prekresleni == n                                # klid: bez zbytečného překreslování
    t.close()


def test_titulky_soustredeni_a_animace_vypnuta_bez_prechodu(app, monkeypatch):
    hod = _hodiny_na(monkeypatch)
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    for soustredeni, animace in ((True, True), (False, False)):
        c = cfg_(styl="nativni", snimek_ms=40, animace=animace)
        c["soustredeni"] = soustredeni
        t, z = titulky(hub, c)
        t.sync([fam])
        w = t.okna[777]
        z.lista(str(w.cislo), "100,170,800,30,416,1|projekt A")
        t.snimek()
        z.lista(str(w.cislo), "100,170,800,30,416,1|projekt B")
        t.snimek()
        assert not w.prechazi(), (soustredeni, animace)
        t.close()


def test_titulky_text_bez_ikony_pri_indikatoru(app):
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    t, _ = titulky(hub, cfg_(sablona="{ikona} {tema}"))
    styl = dict(_styl_nativni(), ikona="✳", indikator={"druh": "zadny"})
    st = titulek_okno._Stav()
    text, kresli = t._text(fam, st, "Úkol", styl, time.time())
    assert "✳" in text and "Úkol" in text and "✳" in kresli     # bez indikátoru se ikona kreslí jako znak
    styl["indikator"] = {"druh": "tecka"}
    text, kresli = t._text(fam, st, "Úkol", styl, time.time())
    assert "✳" in text and "Úkol" in text                     # titulek terminálu zůstává s ikonou
    assert "✳" not in kresli and "Úkol" in kresli
    t.close()


def test_titulky_zapis_s_ikonou_pri_indikatoru(app, monkeypatch):
    hub = Hub(reap=False, bind=False, transcripts=False)
    fam = familiar_(hub)
    t, z = titulky(hub, cfg_(sablona="{ikona} {tema}", prepsat=True))
    styl = dict(_styl_nativni(), ikona="✳", indikator={"druh": "tecka"})
    t._efektivni = lambda sid, fam: (styl, ("k", 0))
    t.sync([fam])
    w = t.okna[777]
    z.lista(str(w.cislo), "100,170,800,30,416,1|Úkol")
    t.zapis.volani.clear()
    t.snimek()
    assert any("✳" in text and "Úkol" in text for _, text in t.zapis.volani)    # OSC 2 nese ikonu
    assert "✳" in t.text(fam)                               # text() (nabídka, titulek) s ikonou
    t.close()


# --- fáze obrazu: nepřekreslovat stejný snímek, časovač podle příští změny ---------------------

def _styl_glitch(stav="idle", rychlost=None):
    s = titulek.efektivni(titulek.PREDVOLBY["glitch"], stav, "klid")
    return titulek.slouc(s, {"animace": {"rychlost": rychlost}}) if rychlost else s


def test_okno_stejna_faze_neprekresluje(app, monkeypatch):
    _hodiny_na(monkeypatch)
    from familiar import titulek_kresba as tk
    styl = _styl_glitch()                                   # idle: tečka bez pulzu, glitch 0,35
    w = titulek_okno.Okno(777, 60)
    w.show()
    w.nastav("projekt", styl, "g", True, 240, 28, 0.0, True)
    app.processEvents()
    n = w.prekresleni
    zac = next(x / 1000 for x in range(1, 10000) if tk._glitch(x / 1000 * 0.35))   # první záchvat (t)
    for t in (0.01, zac / 3, zac / 2, zac - 0.002):          # mezi záchvaty stejný obraz
        assert not w.nastav("projekt", styl, "g", True, 240, 28, t, True)
        assert w.t == t and 0 < w.za <= zac
    app.processEvents()
    assert w.prekresleni == n
    assert w.nastav("projekt", styl, "g", True, 240, 28, zac + 0.001, True)      # záchvat se kreslí
    app.processEvents()
    assert w.prekresleni == n + 1
    w.close()


class _Okno(titulek_okno.Okno):
    """Okno, které si pamatuje oblasti překreslení (paintEvent)."""

    def __init__(self, *a):
        super().__init__(*a)
        self.oblasti = []

    def paintEvent(self, e):
        self.oblasti.append(e.rect())
        super().paintEvent(e)


def test_okno_hybe_se_jen_ikona_prekresli_jen_ji(app, monkeypatch):
    _hodiny_na(monkeypatch)
    styl = _styl_glitch("waiting")                          # text stojí, tečka pulzuje
    w = _Okno(777, 61)
    w.show()
    w.nastav("projekt · téma", styl, "g", True, 240, 28, 0.0, True)
    app.processEvents()
    assert w.oblasti and w.oblasti[-1] == w.rect()
    w.oblasti.clear()
    from familiar import titulek_kresba as tk
    krok = tk.IKONA_KROK_U / 0.35                            # ikona jde po krocích (rychlost 0,35)
    assert not w.nastav("projekt · téma", styl, "g", True, 240, 28, krok * 0.5, True)    # v kroku nic
    for n in (1, 2, 3):
        assert w.nastav("projekt · téma", styl, "g", True, 240, 28, krok * (n + 0.01), True)
        app.processEvents()
    assert len(w.oblasti) == 3 and all(o.width() < 40 and w.rect().contains(o) for o in w.oblasti)
    assert 0 < w.za <= krok                                  # časovač: do příštího kroku ikony
    # obraz po částečném překreslení = obraz nakreslený celý
    from PySide6.QtGui import QImage, QPainter
    dpr = w.devicePixelRatioF()
    img = QImage(round(240 * dpr), round(28 * dpr), QImage.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    img.fill(0)
    p = QPainter(img)
    p.setCompositionMode(QPainter.CompositionMode_Source)
    w._kresli_podkladem(p, w.rect())                         # celé okno v čase 0,09 (podklad znovu)
    p.end()
    w.nastav("projekt · téma", styl, "g", True, 240, 28, 0.41, True)
    obl = w._oblast_ikony()
    cast = img.copy()
    p = QPainter(cast)
    p.setClipRect(obl)
    p.setCompositionMode(QPainter.CompositionMode_Source)
    w._kresli_podkladem(p, obl)                              # jen ikona v čase 0,41 nad starým podkladem
    p.end()
    w._podklad = None
    cele = QImage(img.size(), img.format())
    cele.setDevicePixelRatio(dpr)
    cele.fill(0)
    p = QPainter(cele)
    p.setCompositionMode(QPainter.CompositionMode_Source)
    w._kresli_podkladem(p, w.rect())
    p.end()
    assert cast.constBits().tobytes() == cele.constBits().tobytes()
    # expose (celé okno) nakreslí aktuální obraz celý
    w.oblasti.clear()
    w.update()
    app.processEvents()
    assert w.oblasti == [w.rect()]
    w.close()


def test_okno_zmena_zahodi_podklad(app, monkeypatch):
    """Změna textu zahodí uložený podklad hned, ne až podle velikosti překreslované oblasti."""
    _hodiny_na(monkeypatch)
    styl = _styl_glitch("waiting")
    w = _Okno(778, 62)
    w.show()
    w.nastav("projekt · téma", styl, "g", True, 240, 28, 0.0, True)
    app.processEvents()
    w.nastav("projekt · téma", styl, "g", True, 240, 28, 0.03, True)
    app.processEvents()
    assert w._podklad is not None
    assert w.nastav("projekt · jiné", styl, "g", True, 240, 28, 0.06, True)
    assert w._podklad is None
    app.processEvents()
    assert w.oblasti[-1] == w.rect() and w._podklad is not None      # celé okno s novým podkladem
    w.close()


def _titulky_virtualne(monkeypatch, styl, stavy, snimek_ms=50):
    """Titulky s virtuálními hodinami: krokuje se podle intervalu časovače. → (t, okna, hod, krok)"""
    hod = _hodiny_na(monkeypatch)
    hub = Hub(reap=False, bind=False, transcripts=False)
    stav = {}
    monkeypatch.setattr(titulek, "stav_a_nalada", lambda fam: (stav.get(fam.pid, "idle"), "klid"))
    fams = []
    for i, s in enumerate(stavy):
        fams.append(familiar_(hub, 4000 + i, 700 + i, f"/tmp/p{i}"))
        stav[4000 + i] = s
    t, z = titulky(hub, cfg_(styl=styl, snimek_ms=snimek_ms))
    t.timer.timeout.disconnect()
    t.sync(fams)
    for i, f in enumerate(fams):
        z.lista(str(t.okna[f.term].cislo), f"100,170,800,30,520,1|Úloha {i}")
    okna = [t.okna[f.term] for f in fams]

    def krok():
        t.snimek()
        QApplication.processEvents()
        ms = t.timer.interval()
        hod[0] += ms / 1000
        return ms
    for _ in range(12):                                       # náběh (prolnutí z průhledna)
        krok()
    return t, okna, hod, krok


def test_titulky_klidova_faze_dlouhy_interval_a_zachvat_se_nevynecha(app, monkeypatch):
    """Glitch mezi záchvaty netiká po 50 ms, ale záchvat nevynechá ani nezpozdí o víc než snímek."""
    from familiar import titulek_kresba as tk
    t, okna, hod, krok = _titulky_virtualne(monkeypatch, "glitch", ["idle", "error"])
    w_idle, w_err = okna
    kresleno = {id(w): [] for w in okna}
    for w in okna:
        w.prekresleni = 0
    intervaly = []
    zac0 = hod[0]
    while hod[0] < zac0 + 30.0:
        pred = {id(w): w.prekresleni for w in okna}
        cas = hod[0] - t.t0
        intervaly.append(krok())
        for w in okna:
            if w.prekresleni > pred[id(w)]:
                kresleno[id(w)].append(cas)
    assert max(intervaly) == titulek_okno.KLID_MS and min(intervaly) == 50
    assert sum(1 for i in intervaly if i > 50) > len(intervaly) / 3      # většinu času klid
    for w, r in ((w_idle, 0.35), (w_err, 3.0)):
        t0, t1 = zac0 - t.t0 + 0.3, zac0 - t.t0 + 29.0
        okno = math.floor(t0 * r / 1.7)
        zachvatu = 0
        while True:
            a, b = tk._zachvat(okno)
            okno += 1
            if a / r < t0:
                continue
            if a / r > t1:
                break
            zachvatu += 1
            prvni = [c for c in kresleno[id(w)] if a / r <= c < b / r + 0.051]
            assert prvni, (r, a / r)                             # záchvat se nakreslil
            assert prvni[0] - a / r <= 0.051, (r, a / r, prvni[0])   # nejvýš o snímek později
        assert zachvatu >= 3
    assert len(kresleno[id(w_idle)]) < 0.2 * len(intervaly)     # idle: kreslí se jen záchvaty
    t.close()


def test_titulky_plynula_animace_kazdy_snimek(app, monkeypatch):
    t, okna, hod, krok = _titulky_virtualne(monkeypatch, "duha", ["idle"])
    w = okna[0]
    n = w.prekresleni
    for _ in range(10):
        assert krok() == 50
    assert w.prekresleni == n + 10
    t.close()


def test_titulky_mezi_plnymi_pruchody_jen_cas_a_stav_hned(app, monkeypatch):
    """Plný průchod (text, styl, rozměr) nejvýš po LOGIKA_S, změna stavu se ale projeví hned."""
    t, okna, hod, krok = _titulky_virtualne(monkeypatch, "glitch", ["working"])
    w = okna[0]
    volani = []
    puvodni = t._okno
    monkeypatch.setattr(t, "_okno", lambda *a: volani.append(hod[0]) or puvodni(*a))
    for _ in range(20):
        krok()
    rozestupy = [b - a for a, b in zip(volani, volani[1:])]
    assert len(volani) <= 6 and all(r >= titulek_okno.LOGIKA_S for r in rozestupy)
    assert w.kresba.indikator == "krouzek"
    fam = t.vybrane[w.term]
    monkeypatch.setattr(titulek, "stav_a_nalada", lambda f: ("waiting", "klid"))
    n = len(volani)
    krok()
    assert len(volani) == n + 1 and w.kresba.indikator == "tecka" and w.kresba.ind_pulz
    fam.cwd = "/tmp/jine"                                        # text: nejpozději po LOGIKA_S
    for _ in range(int(titulek_okno.LOGIKA_S / 0.05) + 2):
        krok()
    assert w.text.startswith("jine")
    t.close()
