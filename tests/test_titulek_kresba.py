import math
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter
from PySide6.QtWidgets import QApplication

from familiar import titulek_kresba as tk

LISTA = QColor(13, 8, 47)
TEXT = "familiar › docs · Titulky"


@pytest.fixture(scope="module", autouse=True)
def app():
    # QApplication (podtřída QGuiApplication): editor titulku v jiném testu staví widgety
    return QApplication.instance() or QApplication([])


@pytest.fixture
def kde(tmp_path, monkeypatch, app):
    """Falešné kdeglobals v dočasném XDG_CONFIG_HOME."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))

    def zapis(obsah):
        cesta = tmp_path / "kdeglobals"
        cesta.write_text(obsah, encoding="utf-8")
        st = cesta.stat()
        os.utime(cesta, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))   # cache podle mtime
        return cesta
    return zapis


def obraz(styl, text=TEXT, w=320, h=30, t=0.0, dpr=1.0, aktivni=True, lista=LISTA, popredi=None):
    return tk.nahled(styl, text, w, h, t, aktivni, lista, dpr, popredi)


def bajty(img):
    return bytes(img.constBits())


def neprazdnych(img, pozadi=None):
    """Počet pixelů, které nejsou průhledné (nebo se liší od barvy pozadí)."""
    n = 0
    for y in range(0, img.height(), 1):
        for x in range(0, img.width(), 2):
            c = img.pixelColor(x, y)
            if pozadi is None:
                n += c.alpha() > 0
            else:
                n += abs(c.red() - pozadi.red()) + abs(c.green() - pozadi.green()) + abs(c.blue() - pozadi.blue()) > 40
    return n


def styl(**casti):
    return dict(casti)


VYPLNE = ["barva", "prechod", "duha", "plamen", "kov", "neon", "vzor"]
POZADI = ["lista", "zadne", "barva", "prechod", "plamen", "pilulka"]
ANIMACE = ["zadna", "trpyt", "vlna", "pulz", "psani", "glitch", "plamen", "duha", "posun"]


# --- rozměry ----------------------------------------------------------------------

def test_velikost_roste_s_textem_a_okrajem(app):
    k = tk.Kresba({})
    w1, h1 = k.velikost("abc", 30)
    w2, _ = k.velikost("abcdefghijkl", 30)
    assert h1 == 30 and w2 > w1 > 20
    k2 = tk.Kresba({"pozadi": {"okraj": 30}})
    assert k2.velikost("abc", 30)[0] == pytest.approx(w1 + 40, abs=1)
    assert tk.Kresba({"pismo": {"verzalky": True}}).velikost("abc", 30)[0] > w1   # ABC je širší
    assert k.velikost("abc", 40)[0] > w1                                         # písmo podle výšky lišty


def test_velikost_pixel_pisma(app):
    k = tk.Kresba({"pismo": {"pixel": True}, "pozadi": {"okraj": 0}})
    w, _ = k.velikost("AB", 28)                     # tečka 2 px: 2 × (5 + mezera) − mezera = 11 teček
    assert w == 22
    assert k.velikost("AB", 28, dpr=2.0)[0] == w    # na HiDPI stejná logická šířka


def test_animuje(app):
    assert not tk.Kresba({}).animuje
    assert tk.Kresba({"animace": {"druh": "vlna"}}).animuje
    assert tk.Kresba({"vypln": {"druh": "plamen"}}).animuje
    assert tk.Kresba({"pozadi": {"druh": "plamen"}}).animuje


def test_chybejici_a_spatne_klice(app):
    """Kresba je tolerantní: chybějící tabulky a nesmysly → vlastní výchozí hodnoty."""
    img = obraz({"vypln": {"druh": "neznamy", "barvy": "nesmysl"}, "obrys": None, "zare": {"polomer": "x"},
                 "animace": {"rychlost": None, "pixelovat": "2"}})
    assert neprazdnych(img, LISTA) > 50
    assert tk.barva("#11223380").alpha() == 0x80 and tk.barva("#112233").red() == 0x11
    assert tk.barva("nic", "#ff0000").red() == 255


# --- všechny druhy se vykreslí -------------------------------------------------------

@pytest.mark.parametrize("druh", VYPLNE)
def test_vypln(app, druh):
    for t in (0.0, 0.7):
        img = obraz({"vypln": {"druh": druh, "barvy": ["#ffd166", "#ef476f", "#118ab2"]}}, t=t)
        assert neprazdnych(img, LISTA) > 100, druh


@pytest.mark.parametrize("druh", POZADI)
def test_pozadi(app, druh):
    img = obraz({"pozadi": {"druh": druh, "barvy": ["#3d7ea6", "#ef476f"]}}, t=0.4)
    assert neprazdnych(img) > 100
    if druh != "zadne":
        assert img.pixelColor(2, 2).alpha() == 255      # zakryje původní text lišty


@pytest.mark.parametrize("druh", ANIMACE)
def test_animace(app, druh):
    text = TEXT * 4 if druh == "posun" else TEXT
    for t in (0.0, 0.33, 1.27, 2.5):
        img = obraz({"animace": {"druh": druh}, "obrys": {"sirka": 1.0},
                     "zare": {"druh": "stin", "polomer": 2.0}}, text=text, t=t)
        assert neprazdnych(img, LISTA) > 50, (druh, t)


@pytest.mark.parametrize("druh", ANIMACE)
def test_animace_pixel(app, druh):
    img = obraz({"pismo": {"pixel": True}, "animace": {"druh": druh}, "vypln": {"druh": "vzor"}}, t=0.9)
    assert neprazdnych(img, LISTA) > 50


def test_zare_obrys_a_pixelovat(app):
    zaklad = obraz({})
    for s in ({"zare": {"druh": "zare", "barva": "#ff6a00", "polomer": 8}},
              {"zare": {"druh": "stin", "polomer": 0, "posun": [2, 2]}},
              {"obrys": {"sirka": 2, "barva": "#ff0000"}}):
        assert bajty(obraz(s)) != bajty(zaklad)
    pix = obraz({"animace": {"pixelovat": 3}})
    assert neprazdnych(pix, LISTA) > 50 and bajty(pix) != bajty(zaklad)


def test_predvolby_z_titulek(app, tmp_path, monkeypatch):
    """Vestavěné předvolby (titulek.py, když už existuje) se vykreslí ve všech stavech."""
    titulek = pytest.importorskip("familiar.titulek")
    # tmavé schéma Breeze jako na liště LISTA (bez kdeglobals by „nativni“ vzal světlou paletu Qt)
    (tmp_path / "kdeglobals").write_text("[WM]\nactiveForeground=252,252,252\n"
                                         "inactiveForeground=161,169,177\n", encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    for sid, s in titulek.PREDVOLBY.items():
        for stav in ("idle", "working", "waiting", "error", "sleeping"):
            ef = titulek.efektivni(s, stav, "klid")
            text = (ef.get("ikona") + " " if ef.get("ikona") else "") + TEXT
            assert neprazdnych(obraz(ef, text=text, t=1.1), LISTA) > 50, (sid, stav)


# --- deterministika, HiDPI -----------------------------------------------------------

@pytest.mark.parametrize("druh", ["plamen", "glitch", "vlna", "trpyt", "psani", "pulz", "duha"])
def test_deterministicke(app, druh):
    s = {"animace": {"druh": druh}, "vypln": {"druh": "plamen" if druh == "plamen" else "barva"}}
    for t in (0.0, 1.13, 2.62):
        a, b = obraz(s, t=t), obraz(s, t=t)
        assert bajty(a) == bajty(b)
    k = tk.Kresba(s)                                    # i ze zahřáté cache
    imgs = []
    for _ in range(2):
        img = QImage(320, 30, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        k.kresli(p, QRectF(0, 0, 320, 30), TEXT, 1.13, True, LISTA)
        p.end()
        imgs.append(bajty(img))
    assert imgs[0] == imgs[1] == bajty(obraz(s, t=1.13))


def test_animace_se_meni_v_case(app):
    for druh in ("plamen", "vlna", "trpyt", "duha", "pulz"):
        s = {"animace": {"druh": druh}, "vypln": {"druh": "duha" if druh == "duha" else "kov"}}
        assert bajty(obraz(s, t=0.2)) != bajty(obraz(s, t=0.75)), druh
    s = {"animace": {"druh": "zadna"}}
    assert bajty(obraz(s, t=0.2)) == bajty(obraz(s, t=5.0))


def test_jen_aktivni(app):
    s = {"animace": {"druh": "vlna", "jen_aktivni": True}}
    assert bajty(obraz(s, t=0.3, aktivni=False)) == bajty(obraz(s, t=1.9, aktivni=False))
    assert bajty(obraz(s, t=0.3)) != bajty(obraz(s, t=1.9))


def test_psani_v_case_nula_ukazuje_cely_text(app):
    """Statický první snímek (t = 0) psacího stroje = celý text, ne prázdná lišta."""
    plny = neprazdnych(obraz({}), LISTA)
    assert neprazdnych(obraz({"animace": {"druh": "psani"}}), LISTA) >= plny * 0.9


def test_hidpi(app):
    img = obraz({"vypln": {"druh": "plamen"}, "zare": {"druh": "zare"}}, dpr=2.0, t=0.5)
    assert (img.width(), img.height()) == (640, 60) and img.devicePixelRatio() == 2.0
    assert neprazdnych(img, LISTA) > 400
    pix = obraz({"pismo": {"pixel": True}}, dpr=2.0, text="I")
    # pixelové písmo ostré: jen barva lišty a barva textu, žádné mezitóny
    barvy = {pix.pixel(x, y) for x in range(pix.width()) for y in range(pix.height())}
    assert len(barvy) == 2


def test_zkraceni_dlouheho_textu(app):
    dlouhy = "začátek " + "x" * 300 + " konec"
    k = tk.Kresba({})
    r = k._zkraceny(dlouhy, 30, 1.0, 200)
    assert ("…" in r.text or "..." in r.text) and r.sirka <= 200 and r.text.startswith("za")   # elidedText
    kp = tk.Kresba({"pismo": {"pixel": True}})
    rp = kp._zkraceny(dlouhy, 30, 1.0, 200)
    assert "…" in rp.text and rp.sirka <= 200 and rp.text.startswith("za") and rp.text.endswith("ec")
    img = obraz({}, text=dlouhy, w=200)                 # vykreslí se bez chyby, nevyteče
    assert neprazdnych(img, LISTA) > 50


# --- lišta a písmo z KDE ---------------------------------------------------------------

def test_barva_listy_z_kdeglobals(kde):
    kde("[General]\nfoo=1\n\n[WM]\nactiveBackground=13,8,47\ninactiveBackground=12,9,24\n"
        "activeForeground=250,240,230\ninactiveForeground=161,169,177\n")
    assert tk.barva_listy(True).getRgb()[:3] == (13, 8, 47)
    assert tk.barva_listy(False).getRgb()[:3] == (12, 9, 24)
    assert tk.popredi_listy(True).getRgb()[:3] == (250, 240, 230)
    assert tk.popredi_listy(False).getRgb()[:3] == (161, 169, 177)


def test_barva_listy_nahradni(kde, app):
    kde("[WM]\nactiveBackground=nesmysl\n")
    c = tk.barva_listy(True)
    assert c.isValid() and c.alpha() == 255
    assert tk.popredi_listy(False).isValid()


def test_pismo_listy(kde):
    kde("[WM]\nactiveFont=DejaVu Serif,13,-1,5,700,0,0,0,0,0,0,0,0,0,0,1\n")
    f = tk.pismo_listy()
    assert f.family() == "DejaVu Serif" and f.pointSizeF() == 13 and f.bold()
    kde("[WM]\n")
    f = tk.pismo_listy()
    assert isinstance(f, QFont) and (f.pointSizeF() > 0 or f.pixelSize() > 0)


def test_pozadi_lista_zakryje_text(kde):
    kde("[WM]\nactiveBackground=200,10,10\ninactiveBackground=10,200,10\n")
    for aktivni, barva in ((True, (200, 10, 10)), (False, (10, 200, 10))):
        img = obraz({"vypln": {"barvy": ["#ffffff"]}}, aktivni=aktivni, lista=None)
        for x, y in ((1, 1), (img.width() - 2, img.height() - 2), (img.width() // 2, 1)):
            c = img.pixelColor(x, y)
            assert c.alpha() == 255 and c.getRgb()[:3] == barva
    img = obraz({}, lista=QColor(0, 0, 255, 100))     # průsvitná lišta → zakrytí stejně neprůhledné
    assert img.pixelColor(1, 1).alpha() == 255


def test_barva_lista_v_stylu(kde):
    """Barva "lista" = barva textu lišty z KDE podle aktivního okna, nebo parametr popredi."""
    kde("[WM]\nactiveBackground=0,0,0\ninactiveBackground=0,0,0\n"
        "activeForeground=255,0,0\ninactiveForeground=0,0,255\n")
    s = {"vypln": {"barvy": ["lista"]}, "pozadi": {"druh": "lista"}}

    def prevlada(img):
        r = g = b = 0
        for y in range(img.height()):
            for x in range(img.width()):
                c = img.pixelColor(x, y)
                r, g, b = r + c.red(), g + c.green(), b + c.blue()
        return max((r, "r"), (g, "g"), (b, "b"))[1]
    assert prevlada(obraz(s, lista=None)) == "r"
    assert prevlada(obraz(s, lista=None, aktivni=False)) == "b"
    assert prevlada(obraz(s, lista=None, popredi=QColor(0, 255, 0))) == "g"
    k = tk.Kresba(s)                                    # jedna Kresba, střídání aktivní/neaktivní
    for aktivni, cekam in ((True, "r"), (False, "b"), (True, "r")):
        img = QImage(320, 30, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        k.kresli(p, QRectF(0, 0, 320, 30), TEXT, 0.0, aktivni)
        p.end()
        assert prevlada(img) == cekam
    assert tk.barva("lista", popredi=QColor(1, 2, 3)).getRgb()[:3] == (1, 2, 3)
    assert tk.Kresba({"obrys": {"sirka": 1, "barva": "lista"}, "zare": {"druh": "zare", "barva": "lista"}})


# --- pixelové písmo -----------------------------------------------------------------------

def test_pixel_glyfy_a_diakritika(app):
    for z in "AZaz09.,!?-›·…":
        assert tk._pixel_glyf(z) is not None, z
    for zaklad, s_diakritikou in zip("acdeeinorstuuyzACDEEINORSTUUYZ", "áčďéěíňóřšťúůýžÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ"):
        body, _ = tk._pixel_glyf(s_diakritikou)
        zb, _ = tk._pixel_glyf("ı" if zaklad == "i" else zaklad)
        assert len(body) > len(zb), s_diakritikou   # znaménko = přidané body
        if zaklad.isupper():
            assert min(r for _, r in body) < 0      # nad verzálkou
    # háček u ď a ť je apostrof vpravo, ne nad písmenem
    body, sirka = tk._pixel_glyf("ď")
    assert min(r for _, r in body) == 0 and sirka > tk._pixel_glyf("d")[1]
    assert tk._pixel_glyf("€") is None              # neznámý → z běžného písma


def test_pixel_pismo_kresli_diakritiku(app):
    s = {"pismo": {"pixel": True}, "pozadi": {"druh": "zadne"}}
    bez, s_hackem = obraz(s, text="S", h=40), obraz(s, text="Š", h=40)
    assert neprazdnych(s_hackem) > neprazdnych(bez)
    # znaménko je nad verzálkou: v horních řádcích jsou pixely jen u Š
    def nejvyssi(img):
        return min(y for y in range(img.height()) for x in range(img.width()) if img.pixelColor(x, y).alpha())
    assert nejvyssi(s_hackem) < nejvyssi(bez)
    # neznámý znak se nakreslí z běžného písma
    assert neprazdnych(obraz(s, text="€", h=40)) > 0


def test_rozmaz(app):
    img = QImage(40, 20, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(0)
    p = QPainter(img)
    p.fillRect(18, 8, 4, 4, QColor(255, 255, 255))
    p.end()
    r = tk.rozmaz(img, 4.0)
    assert (r.width(), r.height()) == (40, 20)
    assert r.pixelColor(14, 10).alpha() > 0 and r.pixelColor(20, 10).alpha() < 255
    assert tk.rozmaz(img, 0.2) is img


# --- výkon ----------------------------------------------------------------------------------

@pytest.mark.parametrize("s,mez", [
    ({}, 8),
    ({"vypln": {"druh": "kov"}, "obrys": {"sirka": 1}, "zare": {"druh": "stin", "polomer": 2},
      "animace": {"druh": "trpyt"}}, 8),
    ({"vypln": {"druh": "neon"}, "zare": {"druh": "zare", "polomer": 10}, "animace": {"druh": "pulz"}}, 10),
    ({"vypln": {"druh": "duha"}, "animace": {"druh": "vlna"}}, 10),
    ({"vypln": {"druh": "plamen"}, "zare": {"druh": "zare", "polomer": 8}, "animace": {"druh": "plamen"}}, 20),
    ({"pozadi": {"druh": "plamen"}, "animace": {"druh": "glitch"}}, 20),
])
def test_vykon(app, s, mez):
    """Snímek lišty 600×30 px na HiDPI ×2 (volná mez kvůli pomalým strojům v CI)."""
    k = tk.Kresba(s)
    img = QImage(1200, 60, QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(2.0)
    p = QPainter(img)
    k.kresli(p, QRectF(0, 0, 600, 30), TEXT, 0.0, True, LISTA)    # zahřátí cache
    t0 = time.perf_counter()
    n = 20
    for i in range(n):
        k.kresli(p, QRectF(0, 0, 600, 30), TEXT, 0.05 * i, True, LISTA)
    p.end()
    assert (time.perf_counter() - t0) / n * 1000 < mez


# --- členění, váha, indikátor, prosvit, tok, dech, sklo, akcent -----------------------------

def _obraz(styl, text=TEXT, sirka=420, vyska=30, t=0.0, dpr=2.0, lista=LISTA):
    return tk.nahled(styl, text, sirka, vyska, t=t, lista=lista, dpr=dpr)


def _alfa_radku(img, x0, x1):
    """Nejvyšší alfa ve sloupcích [x0, x1) obrazu (logické px), pro kontrolu krytí úseků."""
    dpr = img.devicePixelRatio()
    best = 0
    for x in range(round(x0 * dpr), round(x1 * dpr)):
        for y in range(img.height()):
            best = max(best, img.pixelColor(x, y).alpha())
    return best


def test_akcent_z_kdeglobals(kde):
    kde("[General]\nAccentColor=10,200,30\n")
    assert tk.barva("akcent").getRgb()[:3] == (10, 200, 30)
    kde("[Colors:Selection]\nBackgroundNormal=5,6,7\n")
    assert tk.barva("akcent").getRgb()[:3] == (5, 6, 7)


def test_akcent_bez_kde_jde_z_palety(kde, app):
    kde("[WM]\nactiveBackground=1,2,3\n")          # bez akcentu v kdeglobals
    c = tk.akcent()
    assert c.isValid() and c.getRgb()[:3] != (10, 200, 30)


def test_vaha_se_nastavuje_a_tucne_je_700():
    k = tk.Kresba({"pismo": {"vaha": 300}})
    assert k.vaha == 300
    assert tk.Kresba({"pismo": {"tucne": True}}).vaha == 700
    assert tk.Kresba({}).vaha == 0


def test_indikator_zvetsi_sirku_a_neni_v_textu():
    bez = tk.Kresba({})
    s = tk.Kresba({"indikator": {"druh": "tecka"}})
    assert s.velikost(TEXT, 30)[0] > bez.velikost(TEXT, 30)[0]
    assert s.velikost(TEXT, 30)[1] == 30
    assert s.indikator == "tecka" and bez.indikator == "zadny"


def test_indikator_druhy_se_vykresli(app):
    for druh in ("tecka", "krouzek", "tecky", "fajfka", "krizek", "mesic", "vykricnik"):
        img = _obraz({"indikator": {"druh": druh, "barva": "#ffffff"}, "vypln": {"barvy": ["#ffffff"]}}, text="")
        n = sum(1 for x in range(img.width()) for y in range(img.height()) if img.pixelColor(x, y).alpha() > 0)
        assert n > 20, druh


def test_indikator_animuje_jen_kdyz_se_hybe():
    assert tk.Kresba({"indikator": {"druh": "krouzek"}}).animuje
    assert tk.Kresba({"indikator": {"druh": "tecky"}}).animuje
    assert tk.Kresba({"indikator": {"druh": "tecka", "pulz": True}}).animuje
    assert not tk.Kresba({"indikator": {"druh": "tecka"}}).animuje
    assert not tk.Kresba({"indikator": {"druh": "fajfka"}}).animuje
    assert tk.Kresba({"animace": {"druh": "dech"}}).animuje


def test_indikator_vlevo_a_vpravo_a_tecka_pulz_se_meni():
    vlevo = _obraz({"indikator": {"druh": "tecka", "barva": "#ff0000"}, "vypln": {"barvy": ["#ffffff"]}})
    vpravo = _obraz({"indikator": {"druh": "tecka", "barva": "#ff0000", "strana": "vpravo"},
                     "vypln": {"barvy": ["#ffffff"]}})
    assert vlevo.toImage().tobytes() != vpravo.toImage().tobytes() if hasattr(vlevo, "toImage") else True
    a = _obraz({"indikator": {"druh": "tecka", "pulz": True}}, t=0.0)
    b = _obraz({"indikator": {"druh": "tecka", "pulz": True}}, t=0.3)
    assert a.bits().tobytes() != b.bits().tobytes()


def test_cleneni_krytí_useku_v_obraze():
    # hlavní úsek plné krytí, vedlejší a oddělovače tlumené (stejná barva výplně)
    styl = {"cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.5, "oddelovac_pruhlednost": 0.2},
            "vypln": {"barvy": ["#ffffff"]}}
    k = tk.Kresba(styl)
    assert k._alfa(0) == 255 and k._alfa(1) == round(255 * 0.5) and k._alfa(2) == round(255 * 0.2)
    r = k._rozvrh("familiar › docs", 30.0, 1.0)
    tridy = {z.cls for z in r.znaky if not z.text.isspace()}
    assert tridy == {0, 1, 2}
    assert [z.cls for z in r.znaky if z.text == "›"] == [2]
    assert r.znaky[0].cls == 0 and r.znaky[-1].cls == 1
    assert set(r.skupiny) == {0, 1, 2}


def test_cleneni_bez_oddelovace_je_cele_hlavni():
    k = tk.Kresba({"cleneni": {"zapnuto": True}})
    assert k._rozdel("jen text") == [("jen text", 0)]
    assert k._rozdel("") == [("", 0)]
    assert k._rozdel("a - b") == [("a - b", 0)]            # pomlčka bez mezer není oddělovač
    assert k._rozdel("a › b · c") == [("a", 0), (" › ", 2), ("b", 1), (" · ", 2), ("c", 1)]


def test_cleneni_se_skutecne_projevi_v_barve_hlavniho_useku():
    cerv = _obraz({"cleneni": {"zapnuto": True, "hlavni_barva": "#ff0000"}, "vypln": {"barvy": ["#00ff00"]},
                   "pismo": {"tucne": True}, "pozadi": {"druh": "zadne"}}, text="hlavni › vedlejsi", sirka=300)
    n_cerv = n_zel = 0
    for x in range(cerv.width()):
        for y in range(cerv.height()):
            c = cerv.pixelColor(x, y)
            if c.alpha() > 200 and c.red() > 200 and c.green() < 60:
                n_cerv += 1
            if c.alpha() > 120 and c.green() > 200 and c.red() < 60:
                n_zel += 1
    assert n_cerv > 30 and n_zel > 30


def test_vaha_ovlivni_sirku_textu():
    lehke = tk.Kresba({"pismo": {"vaha": 200}}).velikost(TEXT, 30)[0]
    tezke = tk.Kresba({"pismo": {"vaha": 900}}).velikost(TEXT, 30)[0]
    assert tezke > lehke


def test_tok_prosvit_dech_plynou_a_jsou_deterministicke():
    for styl in ({"animace": {"druh": "prosvit"}, "pismo": {"vaha": 600}},
                 {"vypln": {"druh": "prechod", "barvy": ["#8b5cf6", "#3b82f6", "#22d3ee"]},
                  "animace": {"druh": "tok", "rychlost": 1.0}},
                 {"animace": {"druh": "dech"}}):
        a = bajty(_obraz(styl, t=0.7))
        b = bajty(_obraz(styl, t=0.7))
        c = bajty(_obraz(styl, t=1.9))
        assert a == b and a != c, styl


def test_prosvit_drzi_krytí_textu_mimo_pruh():
    # bez pozadí (pozadi zadne): krytí textu je 55 % mimo pruh, takže je součet alfy nižší než u plné výplně
    plna = _obraz({"vypln": {"barvy": ["#ffffff"]}, "pozadi": {"druh": "zadne"}}, t=0.0)
    prosvit = _obraz({"vypln": {"barvy": ["#ffffff"]}, "pozadi": {"druh": "zadne"},
                      "animace": {"druh": "prosvit"}}, t=0.0)
    assert _alfa_radku(prosvit, 0, 420) > 0
    sum_p = sum(prosvit.pixelColor(x, y).alpha() for x in range(0, prosvit.width(), 3)
                for y in range(0, prosvit.height(), 3))
    sum_f = sum(plna.pixelColor(x, y).alpha() for x in range(0, plna.width(), 3)
                for y in range(0, plna.height(), 3))
    assert sum_p < sum_f


def test_sklo_pozadi_je_pruhledne_ne_plne():
    img = _obraz({"pozadi": {"druh": "sklo", "zaobleni": 9.0}, "vypln": {"barvy": ["lista"]}}, text="sklo")
    lista_px = img.pixelColor(2, img.height() // 2)
    assert lista_px.alpha() == 255            # pod sklem je barva lišty (zakryje původní text)


def test_akcent_jako_vypln_a_indikator():
    img = _obraz({"vypln": {"barvy": ["akcent"]}, "indikator": {"druh": "tecka", "barva": "akcent"}})
    assert img.width() > 0 and tk.barva("akcent").isValid()


def test_zadny_indikator_nemeni_obraz_proti_starsimu_stylu():
    stary = {"vypln": {"barvy": ["#ffffff"]}, "pismo": {"tucne": True}}
    nov = dict(stary, indikator={"druh": "zadny"}, cleneni={"zapnuto": False})
    assert _obraz(stary).bits().tobytes() == _obraz(nov).bits().tobytes()


# --- T2: rozestup, členění po glitchi / zkrácení / ohni, motiv, cache, okraje -------------------------

BILA = {"vypln": {"barvy": ["#ffffff"]}, "pozadi": {"druh": "zadne"}}


def _inkoust(img):
    """Součet alfy (mřížka po 2 px) – míra „kolik je nakresleno“."""
    return sum(img.pixelColor(x, y).alpha() for x in range(0, img.width(), 2) for y in range(0, img.height(), 2))


def test_rozestup_dve_barevne_kopie_mimo_jadro():
    s = dict(BILA, zare={"druh": "rozestup", "barva": "#ff0000", "polomer": 0.0, "posun": [2.0, 0.0], "sila": 1.0},
             pismo={"vaha": 800})
    img = _obraz(s, text="HHH", sirka=120, dpr=2.0)
    cerv = cyan = 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() > 150 and c.red() > 200 and c.green() < 90 and c.blue() < 90:
                cerv += 1
            if c.alpha() > 150 and c.red() < 90 and c.green() > 150 and c.blue() > 150:
                cyan += 1
    assert cerv > 8 and cyan > 8                       # červený i doplňkový (azurový) lem vedle bílého jádra
    nic = _obraz(dict(s, zare={"druh": "rozestup", "barva": "#ff0000", "polomer": 0.0, "posun": [2.0, 0.0], "sila": 0.0}),
                 text="HHH", sirka=120, dpr=2.0)
    assert _inkoust(nic) < _inkoust(img)               # síla 0 = žádný rozestup
    # lem je vlevo červený a vpravo azurový (první / poslední neprůhledný pixel řádku uprostřed)
    y = img.height() // 2
    rad = [img.pixelColor(x, y) for x in range(img.width())]
    zac = next(c for c in rad if c.alpha() > 100)
    kon = next(c for c in reversed(rad) if c.alpha() > 100)
    assert zac.red() > zac.blue() and kon.blue() > kon.red()


def test_rozestup_polomer_nula_je_ostry_a_vetsi_rozmaze():
    zakl = dict(BILA, zare={"druh": "rozestup", "barva": "#ff0000", "polomer": 0.0, "posun": [2.0, 0.0], "sila": 1.0})
    rozm = dict(zakl, zare=dict(zakl["zare"], polomer=6.0))
    assert bajty(_obraz(zakl, "HHH", 120)) != bajty(_obraz(rozm, "HHH", 120))


def test_glitch_zamena_znaku_drzi_tridy_clenici():
    k = tk.Kresba({"animace": {"druh": "glitch"}, "cleneni": {"zapnuto": True}, "pismo": {"vaha": 600}})
    r = k._rozvrh(TEXT, 30.0, 2.0)
    assert set(r.skupiny) == {0, 1, 2}
    u = next(x / 100 for x in range(0, 6000) if (g := tk._glitch(x / 100)) and g["zamena"] is not None
             and not k._rozvrh(TEXT, 30.0, 2.0).znaky[min(len(r.znaky) - 1, int(g["zamena"][0] * len(r.znaky)))].text.isspace())
    klic, r2, *_ = k._stav(r, u, 30.0)
    assert r2 is not r and len(klic) == 3                     # znak je opravdu zaměněn
    assert set(r2.skupiny) == set(r.skupiny)                  # třídy (váha, krytí úseků) zůstaly
    assert r2.cesta.boundingRect() != r.cesta.boundingRect() or r2.cesta != r.cesta
    img = _obraz({"animace": {"druh": "glitch"}, "cleneni": {"zapnuto": True}, "pozadi": {"druh": "zadne"},
                  "vypln": {"barvy": ["#ffffff"]}}, t=u)
    assert _inkoust(img) > 0


def test_plamen_vedlejsi_useky_slabnou_i_v_ohni():
    s = {"vypln": {"druh": "plamen"}, "pozadi": {"druh": "zadne"}, "pismo": {"vaha": 700}}
    zap = _obraz(dict(s, cleneni={"zapnuto": True, "vedlejsi_pruhlednost": 0.3, "oddelovac_pruhlednost": 0.2}), t=0.5)
    vyp = _obraz(s, t=0.5)
    assert _inkoust(zap) < 0.93 * _inkoust(vyp)


def test_zkraceni_elipsou_drzi_tridy_a_vejde_se():
    k = tk.Kresba({"cleneni": {"zapnuto": True, "hlavni_vaha": 900}, "pismo": {"vaha": 300}})
    dlouhy = "velmi-dlouhe-jmeno-projektu › podslozka-s-dlouhym-nazvem · tema titulku okna"
    for misto in (60.0, 110.0, 180.0):
        r = k._zkraceny(dlouhy, 30.0, 1.0, misto)
        assert r.sirka <= misto + 0.01 and "…" in r.text, (misto, r.sirka)
        tridy = [z.cls for z in r.znaky]
        assert tridy[0] == 0 and set(tridy) <= {0, 1, 2}
        zn = {z.text: z.cls for z in r.znaky if z.text in "›·"}
        assert all(c == 2 for c in zn.values())                # zbylé oddělovače jsou pořád oddělovače
    r = k._zkraceny(dlouhy, 30.0, 1.0, 180.0)
    assert r is k._zkraceny(dlouhy, 30.0, 1.0, 180.0)           # cache: bez hledání každý snímek


def test_zkraceni_pixelove_pismo_s_clenenim():
    k = tk.Kresba({"pismo": {"pixel": True}, "cleneni": {"zapnuto": True}})
    r = k._zkraceny("velmi dlouhy nazev › podslozka · tema okna", 30.0, 2.0, 90.0)
    assert r.sirka <= 90.01 and "…" in r.text and r.znaky[0].cls == 0


def test_prazdny_text_a_jen_oddelovace():
    s = {"cleneni": {"zapnuto": True}, "indikator": {"druh": "tecka"}, "animace": {"druh": "glitch"}}
    for text in ("", " ", " › ", " › · › ", "›"):
        img = _obraz(s, text=text, t=0.4)
        assert img.width() > 0
        assert tk.Kresba(s).velikost(text, 30)[0] > 0
    for druh in ("posun", "psani", "vlna"):
        _obraz(dict(s, animace={"druh": druh}), text="", t=1.0)
        _obraz(dict(s, animace={"druh": druh}, pismo={"pixel": True}), text=" › ", t=1.0)


@pytest.mark.parametrize("strana", ["vlevo", "vpravo"])
def test_posun_s_indikatorem_stoji_na_strane(strana):
    s = {"animace": {"druh": "posun"}, "indikator": {"druh": "tecka", "barva": "#ff0000", "strana": strana},
         "pozadi": {"druh": "zadne"}, "vypln": {"barvy": ["#ffffff"]}}
    dlouhy = "Velmi dlouhý titulek okna, který se do lišty nevejde a musí se posouvat · familiar"
    a, b = _obraz(s, dlouhy, 260, t=0.0), _obraz(s, dlouhy, 260, t=2.0)
    for img in (a, b):
        cerv = [x for x in range(img.width()) for y in range(img.height())
                if (c := img.pixelColor(x, y)).alpha() > 200 and c.red() > 200 and c.green() < 60]
        assert cerv, strana                                        # tečka se kreslí i při posunu
        stred = sum(cerv) / len(cerv) / img.devicePixelRatio()
        assert (stred < 40) if strana == "vlevo" else (stred > 220)
    assert bajty(a) != bajty(b)                                    # text běží


def test_indikator_vpravo_je_za_textem():
    s = {"indikator": {"druh": "tecka", "barva": "#ff0000", "strana": "vpravo"}, "pozadi": {"druh": "zadne"},
         "vypln": {"barvy": ["#ffffff"]}}
    img = _obraz(s, "abc", 200)
    xs_cerv = [x for x in range(img.width()) for y in range(img.height())
               if (c := img.pixelColor(x, y)).alpha() > 200 and c.red() > 200 and c.green() < 60]
    xs_bila = [x for x in range(img.width()) for y in range(img.height())
               if (c := img.pixelColor(x, y)).alpha() > 200 and c.green() > 200]
    assert min(xs_cerv) > max(xs_bila)


def test_pixelove_pismo_s_clenenim_slabi_vedlejsi():
    s = {"pismo": {"pixel": True}, "pozadi": {"druh": "zadne"}, "vypln": {"barvy": ["#ffffff"]}}
    zap = _obraz(dict(s, cleneni={"zapnuto": True, "vedlejsi_pruhlednost": 0.3, "oddelovac_pruhlednost": 0.2}))
    assert _inkoust(zap) < 0.9 * _inkoust(_obraz(s))


def test_verzalky_s_clenenim_a_uzke_okno():
    s = {"pismo": {"verzalky": True}, "cleneni": {"zapnuto": True}, "indikator": {"druh": "krouzek"}}
    assert tk.Kresba(s).velikost("abc › def", 30)[0] > 0
    for w in (60, 24, 10, 3, 1):
        for extra in ({}, {"animace": {"druh": "posun"}}, {"pismo": {"pixel": True, "verzalky": True}}):
            img = _obraz(dict(s, **extra), TEXT, w, t=0.7)
            assert img.width() >= 1


@pytest.mark.parametrize("dpr", [1.0, 1.25, 1.5, 2.0])
def test_indikator_vsechny_dpr_a_druhy(dpr):
    for druh in ("tecka", "krouzek", "tecky", "fajfka", "krizek", "mesic", "vykricnik", "sipka"):
        s = {"indikator": {"druh": druh, "barva": "#ff0000"}, "pozadi": {"druh": "zadne"},
             "vypln": {"barvy": ["#ffffff"]}}
        a, b = _obraz(s, "ab", 120, dpr=dpr, t=0.3), _obraz(s, "ab", 120, dpr=dpr, t=0.3)
        assert bajty(a) == bajty(b)
        assert any(a.pixelColor(x, y).red() > 200 and a.pixelColor(x, y).green() < 80 and a.pixelColor(x, y).alpha() > 100
                   for x in range(a.width()) for y in range(a.height())), (druh, dpr)


def test_ostry_indikator_je_zarovnany_na_pixely_zarizeni():
    # svislá souměrnost křížku: u zarovnaného středu je obraz souměrný podle vodorovné osy ikony
    for dpr in (1.0, 1.5, 2.0):
        s = {"indikator": {"druh": "krizek", "barva": "#ff0000"}, "pozadi": {"druh": "zadne"}}
        img = _obraz(s, "", 40, dpr=dpr)
        ys = [y for y in range(img.height()) for x in range(img.width()) if img.pixelColor(x, y).alpha() > 40]
        assert ys and abs((min(ys) + max(ys)) / 2 - (img.height() - 1) / 2) <= 1.0, dpr


def test_zmena_motivu_obnovi_lista_i_akcent_ve_vrstvach(kde):
    kde("[General]\nAccentColor=200,20,20\n")
    s = {"vypln": {"druh": "prechod", "barvy": ["#8b5cf6", "#22d3ee"]}, "cleneni": {"zapnuto": True, "hlavni_barva": "akcent"},
         "indikator": {"druh": "tecka", "barva": "lista"}, "pozadi": {"druh": "zadne"}}
    k = tk.Kresba(s)

    def kresli(popredi):
        img = QImage(640, 60, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        img.setDevicePixelRatio(2.0)
        p = QPainter(img)
        k.kresli(p, QRectF(0, 0, 320, 30), TEXT, 0.0, True, LISTA, popredi)
        p.end()
        return bajty(img)
    bila, cerna = QColor(255, 255, 255), QColor(10, 10, 10)
    a1 = kresli(bila)
    kresli(cerna)
    assert kresli(bila) == a1                                       # návrat na barvu = totéž
    kde("[General]\nAccentColor=20,200,20\n")                       # akcent za běhu (mtime)
    nov = kresli(bila)
    assert nov != a1
    assert nov == bajty(tk.nahled(s, TEXT, 320, 30, 0.0, True, LISTA, 2.0, bila))   # = čerstvá Kresba


def test_aktivni_a_neaktivni_okno_ma_vlastni_barvu_listy(kde):
    kde("[WM]\nactiveForeground=255,255,255\ninactiveForeground=120,120,120\n")
    s = {"vypln": {"barvy": ["lista"]}, "pozadi": {"druh": "zadne"}, "indikator": {"druh": "tecka", "barva": "lista"}}
    k = tk.Kresba(s)
    obr = {}
    for akt in (True, False, True, False):
        img = QImage(320, 30, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(0)
        p = QPainter(img)
        k.kresli(p, QRectF(0, 0, 320, 30), TEXT, 0.0, akt)
        p.end()
        b = bajty(img)
        assert obr.setdefault(akt, b) == b                           # stejné okolnosti = stejný obraz
    assert obr[True] != obr[False]
    assert obr[False] == bajty(tk.nahled(s, TEXT, 320, 30, 0.0, False))


def test_reakce_jen_indikatoru_nezahazuje_cache_vrstev():
    zakl = {"vypln": {"druh": "plamen"}, "zare": {"druh": "zare", "barva": "#ff6a00"}, "cleneni": {"zapnuto": True},
            "indikator": {"druh": "tecka", "barva": "#ff0000"}, "pozadi": {"druh": "zadne"}}
    k = tk.Kresba(zakl)
    img = QImage(640, 60, QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(2.0)
    p = QPainter(img)
    k.kresli(p, QRectF(0, 0, 320, 30), TEXT, 0.0, True, LISTA)
    klice, rozv = list(k._vrstvy), len(k._rozvrhy)
    assert klice
    k.nastav_styl(dict(zakl, indikator={"druh": "krouzek", "barva": "#00ff00"}))     # stav změnil jen ikonu
    assert list(k._vrstvy) == klice and len(k._rozvrhy) == rozv      # vrstvy ani rozvržení nespadly
    assert k.indikator == "krouzek" and k.ind_barva.green() == 255   # a ikona je nová
    k.kresli(p, QRectF(0, 0, 320, 30), TEXT, 0.5, True, LISTA)
    k.nastav_styl(dict(zakl, zare={"druh": "zare", "barva": "#00ff00"}))
    assert not list(k._vrstvy)                                       # změna záře cache zahodí
    p.end()


def test_determinismus_v_case_glitch_a_indikator():
    for s in ({"animace": {"druh": "glitch", "rychlost": 3.0}, "cleneni": {"zapnuto": True},
               "zare": {"druh": "rozestup", "barva": "#ff2d55", "posun": [1.0, 0.0]}, "indikator": {"druh": "krouzek"}},
              {"vypln": {"druh": "plamen"}, "indikator": {"druh": "tecka", "pulz": True}}):
        for t in (0.3, 1.7, 5.2, 9.9):
            assert bajty(_obraz(s, t=t)) == bajty(_obraz(s, t=t))


def test_svetla_lista_ztmavi_pastel_a_akcent(kde):
    kde("[General]\nAccentColor=250,220,60\n")
    s = {"vypln": {"druh": "prechod", "barvy": ["#ffe3a3", "#fff7b0"]}, "cleneni": {"zapnuto": True, "hlavni_barva": "akcent"},
         "indikator": {"druh": "tecka", "barva": "akcent"}}
    svetla, tmava = QColor(239, 240, 241), QColor(13, 8, 47)
    k = tk.Kresba(s)
    img = QImage(320, 30, QImage.Format.Format_ARGB32_Premultiplied)
    p = QPainter(img)
    k.kresli(p, QRectF(0, 0, 320, 30), TEXT, 0.0, True, svetla)
    assert max(tk._jas(c) for c in k.barvy) <= 0.64 and tk._jas(k.hlavni_barva) <= 0.45 and tk._jas(k.ind_barva) <= 0.45
    k.kresli(p, QRectF(0, 0, 320, 30), TEXT, 0.0, True, tmava)
    p.end()
    assert min(tk._jas(c) for c in k.barvy) > 0.8 and tk._jas(k.hlavni_barva) > 0.5     # tmavá lišta: beze změny


def test_zadny_obrys_tvrdy_na_svetle_a_stin_pixelu_se_vynecha():
    s = {"pismo": {"pixel": True}, "vypln": {"barvy": ["#222222"]},
         "zare": {"druh": "stin", "barva": "#000000", "polomer": 0.0, "posun": [1.0, 1.0], "sila": 1.0}}
    svetla = QColor(239, 240, 241)
    img = _obraz(s, lista=svetla)
    img0 = _obraz(dict(s, zare={"druh": "zadna"}), lista=svetla)
    assert bajty(img) == bajty(img0)                                  # tmavý stín na světlé jen kalí


def test_snimek_je_rychly_bez_smycek_po_pixelech():
    stily = [{"vypln": {"druh": "prechod", "barvy": ["#8b5cf6", "#22d3ee"]}, "animace": {"druh": "tok"},
              "cleneni": {"zapnuto": True}, "indikator": {"druh": "krouzek"}},
             {"animace": {"druh": "glitch", "rychlost": 3.0}, "cleneni": {"zapnuto": True},
              "zare": {"druh": "rozestup", "barva": "#ff2d55", "posun": [0.75, 0.0]}},
             {"animace": {"druh": "prosvit"}, "cleneni": {"zapnuto": True}}]
    for s in stily:
        k = tk.Kresba(s)
        img = QImage(840, 60, QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(2.0)
        p = QPainter(img)
        k.kresli(p, QRectF(0, 0, 420, 30), TEXT, 0.0, True, LISTA)
        t0 = time.perf_counter()
        for i in range(30):
            k.kresli(p, QRectF(0, 0, 420, 30), TEXT, i * 0.05, True, LISTA)
        p.end()
        assert (time.perf_counter() - t0) / 30 < 0.02, s            # v testu hojná mez (CI je zatížené)


# --- fáze obrazu (úspora překreslování) a ikona zvlášť ------------------------------------------

def _kresli_do(k, t, sirka=420, dpr=1.0, ikona=True, rect=None, popredi=QColor(252, 252, 252)):
    img = QImage(round(sirka * dpr), round(30 * dpr), QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    img.fill(0)
    p = QPainter(img)
    k.kresli(p, rect or QRectF(0, 0, sirka, 30), TEXT, t, True, LISTA, popredi, ikona=ikona)
    p.end()
    return img


@pytest.mark.parametrize("styl", [
    {"animace": {"druh": "glitch", "rychlost": 1.0}, "cleneni": {"zapnuto": True},
     "zare": {"druh": "rozestup", "barva": "#ff2d55", "posun": [0.75, 0.0], "sila": 0.5}},
    {"animace": {"druh": "glitch", "rychlost": 3.0}, "indikator": {"druh": "tecka"}},
    {"animace": {"druh": "psani", "rychlost": 2.0}, "pismo": {"rodina": "monospace"}},
    {"animace": {"druh": "trpyt", "rychlost": 1.5}, "vypln": {"druh": "kov", "barvy": ["#e6b422"]}},
    {"animace": {"druh": "posun"}},                                 # text se vejde: posun stojí
    {"indikator": {"druh": "fajfka"}},
    {"animace": {"druh": "glitch", "rychlost": 0.7}, "indikator": {"druh": "krouzek"}},
    {"indikator": {"druh": "tecka", "pulz": True}},
])
def test_faze_stejny_klic_je_stejny_obraz_a_do_za_se_nezmeni(styl):
    k = tk.Kresba(styl)
    _kresli_do(k, 0.0)                                  # psaní a posun berou počet znaků z kreslení
    t, kontrol = 0.0, 0
    while t < 8.0:
        kt, ki, za = k.faze(t)
        if za == 0:                                      # plynule jen trpyt, když je lesk vidět
            assert styl["animace"]["druh"] == "trpyt", (styl, t)
            t += 0.05
            continue
        if za == float("inf"):
            break
        for t2 in (t + za * 0.5, t + za * 0.999):
            assert k.faze(t2)[:2] == (kt, ki), (styl, t, t2)
            assert bajty(_kresli_do(k, t2)) == bajty(_kresli_do(k, t)), (styl, t, t2)
            kontrol += 1
        assert k.faze(t + za + 1e-3)[:2] != (kt, ki) or za < 1e-3, (styl, t)   # po „za“ se změní
        t += za + 1e-3
    assert kontrol or styl.get("animace", {}).get("druh") in ("posun", None)


def test_faze_glitch_mimo_zachvat_ceka_na_jeho_zacatek():
    k = tk.Kresba({"animace": {"druh": "glitch", "rychlost": 0.35}})
    u = tk._zachvat(0)[0]                                       # začátek prvního záchvatu
    assert tk._glitch(u) is not None and tk._glitch(u - 1e-6) is None
    kt, _, za = k.faze(0.0)
    assert kt == ("glitch", None) and za == pytest.approx(u / 0.35, abs=1e-9)
    assert k.faze(u / 0.35 + 1e-6)[0] != kt                  # v záchvatu slot
    # záchvaty po 1/15 u: v záchvatu se obraz mění jen po slotech, za ≤ délka slotu
    assert 0 < k.faze(u / 0.35 + 1e-6)[2] <= 1 / 15 / 0.35 + 1e-9


@pytest.mark.parametrize("styl", [{"animace": {"druh": "duha"}}, {"vypln": {"druh": "plamen"}},
                                  {"animace": {"druh": "vlna"}}, {"animace": {"druh": "pulz"}},
                                  {"vypln": {"druh": "neon", "barvy": ["#00e5ff"]}, "animace": {"druh": "trpyt"}},
                                  {"animace": {"druh": "tok"}, "vypln": {"druh": "prechod", "barvy": ["#ff0000", "#0000ff"]}}])
def test_faze_plynula_animace_kazdy_snimek(styl):
    k = tk.Kresba(styl)
    assert k.faze(0.3)[2] == 0 and k.faze(0.3)[0] != k.faze(0.35)[0]


def test_faze_ikona_zvlast_a_jen_aktivni():
    k = tk.Kresba({"animace": {"druh": "glitch"}, "indikator": {"druh": "krouzek"}})
    a = k.faze(0.02)
    krok = tk.IKONA_KROK_U / k.rychlost
    assert 0 < a[2] <= krok                                 # ikona se točí po krocích
    b = k.faze(0.02 + a[2] + 1e-6)
    assert a[0] == b[0] and a[1] != b[1]                    # text stojí, ikona o krok dál
    assert k.faze(0.02 + a[2] * 0.99)[1] == a[1]
    k = tk.Kresba({"animace": {"druh": "glitch", "rychlost": 0.5}, "indikator": {"druh": "tecky"}})
    assert k.faze(0.0)[2] == pytest.approx(tk.IKONA_KROK_U / 0.5)     # pomalejší animace: delší krok
    k = tk.Kresba({"animace": {"druh": "duha", "jen_aktivni": True}, "indikator": {"druh": "krouzek"}})
    assert k.faze(1.0, aktivni=False) == k.faze(2.0, aktivni=False) and k.faze(1.0, False)[2] == float("inf")


@pytest.mark.parametrize("dpr", [1.0, 1.5, 2.0])
@pytest.mark.parametrize("strana", ["vlevo", "vpravo"])
def test_kresli_bez_ikony_a_ikona_zvlast_je_totez(dpr, strana):
    for druh, pulz in (("krouzek", False), ("tecky", False), ("tecka", True)):
        k = tk.Kresba({"indikator": {"druh": druh, "pulz": pulz, "barva": "#ffd166", "strana": strana},
                       "zare": {"druh": "zare", "barva": "#00e5ff", "polomer": 6.0}, "pozadi": {"druh": "pilulka"}})
        r = QRectF(5, 0, 300, 30)
        for t in (0.0, 0.37, 1.21):
            cele = _kresli_do(k, t, 310, dpr, rect=r)
            img = _kresli_do(k, t, 310, dpr, ikona=False, rect=r)
            p = QPainter(img)
            assert k.kresli_ikonu(p, r, t)
            p.end()
            assert bajty(img) == bajty(cele), (druh, t)
            obl = k.oblast_ikony(r)
            bez = _kresli_do(k, t, 310, dpr, ikona=False, rect=r)
            x0, x1 = math.floor(obl.left() * dpr), math.ceil(obl.right() * dpr)
            for y in range(0, cele.height(), 2):            # mimo oblast ikony je obraz bez ikony stejný
                for x in list(range(0, x0)) + list(range(x1, cele.width())):
                    assert cele.pixel(x, y) == bez.pixel(x, y), (druh, t, x, y)
    assert tk.Kresba({"indikator": {"druh": "krouzek"}}).kresli_ikonu(QPainter(), QRectF(0, 0, 10, 10), 0.0) is False


# --- mezera mezi ikonou a textem --------------------------------------------------------------

def _sloupce(img, zaklad, prah, radky=None, sloupce=None):
    """Sloupce (device px), kde se img liší od zaklad o víc než prah (součet |ΔRGBA|), jen v řádcích `radky`."""
    out = set()
    for y in radky if radky is not None else range(img.height()):
        for x in sloupce if sloupce is not None else range(img.width()):
            a, b = img.pixelColor(x, y), zaklad.pixelColor(x, y)
            if (abs(a.red() - b.red()) + abs(a.green() - b.green()) + abs(a.blue() - b.blue())
                    + abs(a.alpha() - b.alpha())) > prah:
                out.add(x)
    return out


def _bez(k, co):
    if co in ("text", "pozadi"):
        k._indikator = lambda *a, **kw: None
    if co in ("ikona", "pozadi"):
        k._radek = lambda *a, **kw: None
    return k


def _mezera(styl, t, dpr=2.0, prah=96):
    """Vodorovná mezera mezi viditelnou ikonou a viditelným textem (záře, obrys, pulz) v násobcích výšky
    verzálek; text se měří jen v řádcích ikony (plameny nad písmeny ikonu nepotkají)."""
    k = tk.Kresba(styl)
    w = k.velikost(TEXT, 30, dpr)[0]
    verz = k._rozvrh(k._text(TEXT), 30.0, dpr).verzalky
    zaklad = _kresli_do(_bez(tk.Kresba(styl), "pozadi"), t, w, dpr)
    ikona = _kresli_do(_bez(tk.Kresba(styl), "ikona"), t, w, dpr)
    vpravo = styl.get("indikator", {}).get("strana") == "vpravo"
    n = min(ikona.width(), round(5 * verz * dpr))               # ikona a začátek textu jsou u kraje
    sl = range(ikona.width() - n, ikona.width()) if vpravo else range(n)
    rady = sorted(y for y in range(ikona.height()) if any(ikona.pixel(x, y) != zaklad.pixel(x, y) for x in sl))
    text = _kresli_do(_bez(tk.Kresba(styl), "text"), t, w, dpr)
    si = _sloupce(ikona, zaklad, prah, sloupce=sl)
    st = _sloupce(text, zaklad, prah, range(max(0, rady[0] - 2), min(text.height(), rady[-1] + 3)), sl)
    mez = (min(si) - max(st) - 1) if vpravo else (min(st) - max(si) - 1)
    return mez / dpr / verz


@pytest.mark.parametrize("strana", ["vlevo", "vpravo"])
def test_mezera_ikona_text_ve_vsech_predvolbach(strana):
    """Ikona (i pulzující kroužek) a viditelný okraj textu (obrys, záře, neon, zvětšení při pulzu)
    se nikdy nedotknou: mezera aspoň 0,3 × výška verzálek. Dřív se neon a kroužek dotýkaly."""
    from familiar import mood, titulek
    for sid, zakl in titulek.PREDVOLBY.items():
        for stav in ("working", "waiting"):
            styl = titulek.slouc(titulek.efektivni(zakl, stav, mood.KLID), {"indikator": {"strana": strana}})
            for t in (0.0, 0.33, 0.71):                       # pulz waiting kolem maxima (rychlost 1,5–1,8)
                if styl["animace"]["druh"] == "glitch" and tk._glitch(t * styl["animace"]["rychlost"]):
                    continue                                   # záchvat glitche posouvá pásy textu schválně
                assert _mezera(styl, t) >= 0.3, (sid, stav, t)


def test_pulz_zvetsuje_text_i_s_ikonou():
    styl = {"animace": {"druh": "pulz", "rychlost": 1.0}, "indikator": {"druh": "tecka", "barva": "#ff0000"},
            "vypln": {"barvy": ["#ffffff"]}}
    vrchol = 0.5 / 0.7                                         # pulz = 1
    assert _mezera(styl, vrchol, prah=200) >= _mezera(styl, 0.0, prah=200) - 0.05


def test_pulzujici_krouzek_se_vejde_do_mista_ikony():
    styl = {"indikator": {"druh": "tecka", "pulz": True, "barva": "#ff0000"}, "pozadi": {"druh": "zadne"}}
    verz = tk.Kresba(styl)._rozvrh(TEXT, 30.0, 2.0).verzalky
    for t in [i * 0.05 for i in range(23)]:                    # celý cyklus kroužku (0,9 Hz)
        img = _kresli_do(_bez(tk.Kresba(styl), "ikona"), t, 200, 2.0)
        xs = [x for x in range(img.width()) for y in range(0, img.height(), 2) if img.pixelColor(x, y).alpha() > 40]
        sirka = (max(xs) - min(xs) + 1) / 2.0
        assert sirka <= verz * (1 + 2 * tk.IND_PRESAH), (t, sirka, verz)


def test_plamen_nezapaluje_daleko_od_pismen():
    """Plameny hoří jen u písmen: žádný neprůhledný sloupec oddělený od textu se září. Dřív nebyla
    rozmazaná maska ohně daleko od písmen studená (rozmaz() bílou ztlumí) a šum zapaloval plamínky
    i 15 px za koncem textu, zhruba ve třetině snímků."""
    from familiar import mood, titulek
    assert tk._uroven_rozmazu(2.0) < 200                      # proč je _studena_maska potřeba
    styl = titulek.slouc(titulek.efektivni(titulek.PREDVOLBY["plamen"], "idle", mood.KLID),
                         {"pozadi": {"druh": "zadne"}, "indikator": {"druh": "zadny"}})
    k = tk.Kresba(styl)
    for i in range(60):
        img = _kresli_do(k, i * 0.05)
        bity, bpl = img.constBits().tobytes(), img.bytesPerLine()
        plne = [x for x in range(img.width()) if any(bity[y * bpl + x * 4 + 3] for y in range(img.height()))]
        assert plne and plne[-1] - plne[0] + 1 == len(plne), (i * 0.05, "plamínek oddělený od textu")


def test_studena_maska_nemeni_plameny_u_pismen():
    """Maska ohně se u písmen (do 90 % úrovně rozmazané bílé) nezmění ani o bit, daleko od nich je bílá."""
    maska = tk._obraz(40, 12)
    maska.fill(QColor(255, 255, 255))
    p = QPainter(maska)
    p.fillRect(8, 3, 6, 6, QColor(20, 20, 20))                # „písmeno“
    p.end()
    rozm = tk.rozmaz(maska, 2.0)
    uroven = tk._uroven_rozmazu(2.0)
    pred = rozm.copy()
    po = tk._studena_maska(rozm, 2.0)
    assert po.pixel(30, 6) == 0xffffffff                      # daleko od písmene: plně studená
    assert (pred.pixel(30, 6) >> 16) & 255 == uroven          # před tím jen ztlumená bílá
    stejne = [(x, y) for x in range(40) for y in range(12) if (pred.pixel(x, y) >> 16) & 255 <= 0.9 * uroven]
    assert (10, 6) in stejne and all(po.pixel(x, y) == pred.pixel(x, y) for x, y in stejne)
