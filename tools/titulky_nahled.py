# Kontaktní arch stylů titulku (familiar/titulek_kresba.py): každý druh výplně, pozadí
# a animace v několika časech t vedle sebe do jednoho PNG, k vizuální kontrole kreslení.
#
#   python3 tools/titulky_nahled.py [vystup.png] [--dpr 2] [--sirka 420] [--vyska 30]
#                                    [--casy 0,0.35,0.9,1.6,2.7] [--predvolby] [--mereni]
#                                    [--stavy] [--lista "#0d082f"]
#
# --predvolby přidá řádky vestavěných předvoleb z familiar/titulek.py (když existuje),
# --mereni vypíše průměrný čas snímku každého řádku (kresli() do obrázku velikosti lišty).
# --stavy místo časů ukáže všech osm stavů (idle … sleeping) pro každou předvolbu (řádky),
# --lista barvu lišty pod náhledem (#rrggbb, výchozí tmavě modrá).
import argparse, os, sys, time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter

from familiar import titulek_kresba as tk

TEXT = "familiar › docs · Titulky oken"
LISTA = QColor(13, 8, 47)


def _s(**casti):
    """Částečný styl z klíčových argumentů vypln=…, pozadi=… (slovníky)."""
    return {k: v for k, v in casti.items()}


VZORKY = [
    ("barva", _s()),
    ("barva + obrys + stín", _s(obrys={"sirka": 1.0, "barva": "#000000"},
                                zare={"druh": "stin", "barva": "#000000", "polomer": 2.0, "posun": [1, 1]})),
    ("přechod 90°", _s(vypln={"druh": "prechod", "barvy": ["#ffe29f", "#ff719a"]}, pismo={"tucne": True})),
    ("přechod 0° 3 barvy", _s(vypln={"druh": "prechod", "barvy": ["#43e97b", "#38f9d7", "#4facfe"], "smer": 0})),
    ("duha + anim duha", _s(vypln={"druh": "duha"}, pismo={"tucne": True}, obrys={"sirka": 1.0, "barva": "#1a1a1a"},
                            animace={"druh": "duha", "rychlost": 1.0})),
    ("plamen (výchozí paleta)", _s(vypln={"druh": "plamen"}, pismo={"tucne": True},
                                   obrys={"sirka": 1.0, "barva": "#3a0a00"})),
    ("plamen + záře + anim", _s(vypln={"druh": "plamen", "barvy": ["#fff3b0", "#ffb000", "#ff5a00", "#b3001b"]},
                                pismo={"tucne": True}, obrys={"sirka": 1.0, "barva": "#3a0a00"},
                                zare={"druh": "zare", "barva": "#ff6a00", "polomer": 8.0, "sila": 0.7},
                                animace={"druh": "plamen", "rychlost": 0.7})),
    ("kov zlato + trpyt", _s(vypln={"druh": "kov", "barvy": ["#fff6c8", "#e6b422", "#8a6a12", "#f7d774"]},
                             pismo={"tucne": True}, obrys={"sirka": 0.8, "barva": "#3d2b00"},
                             animace={"druh": "trpyt", "rychlost": 1.0})),
    ("kov stříbro", _s(vypln={"druh": "kov", "barvy": ["#d8d8e0"]}, pismo={"tucne": True},
                       obrys={"sirka": 0.8, "barva": "#202028"})),
    ("neon + pilulka + pulz", _s(vypln={"druh": "neon", "barvy": ["#00e5ff"]},
                                 zare={"druh": "zare", "barva": "#00e5ff", "polomer": 10.0, "sila": 0.9},
                                 pozadi={"druh": "pilulka", "barvy": ["#0a0618e6"], "zaobleni": 8.0},
                                 animace={"druh": "pulz", "rychlost": 0.8})),
    ("neon růžový bliká", _s(vypln={"druh": "neon", "barvy": ["#ff2bd6"]}, animace={"druh": "vlna", "rychlost": 1.0})),
    ("vzor pruhy", _s(vypln={"druh": "vzor", "barvy": ["#ffd166", "#ef476f"], "smer": 45}, pismo={"tucne": True},
                      obrys={"sirka": 1.0, "barva": "#1b1b2f"})),
    ("pozadí barva", _s(pozadi={"druh": "barva", "barvy": ["#3d7ea6"], "zaobleni": 6.0})),
    ("pozadí přechod přes celou", _s(pozadi={"druh": "prechod", "barvy": ["#232526", "#414345", "#5f2c82"],
                                             "pres_celou": True})),
    ("pozadí plamen", _s(pozadi={"druh": "plamen"}, pismo={"tucne": True}, obrys={"sirka": 1.2, "barva": "#000000"})),
    ("pozadí žádné", _s(pozadi={"druh": "zadne"})),
    ("anim vlna", _s(animace={"druh": "vlna"}, vypln={"barvy": ["#a5e8a0"]})),
    ("anim pulz", _s(animace={"druh": "pulz", "rychlost": 1.5}, vypln={"barvy": ["#ffd166"]})),
    ("anim psaní", _s(animace={"druh": "psani"}, pismo={"rodina": "monospace"},
                      vypln={"druh": "prechod", "barvy": ["#b6ffb6", "#00ff41", "#008f11"]},
                      zare={"druh": "zare", "barva": "#00ff41", "polomer": 6.0, "sila": 0.6},
                      pozadi={"druh": "barva", "barvy": ["#000a00"], "zaobleni": 0, "pres_celou": True})),
    ("anim glitch", _s(animace={"druh": "glitch", "rychlost": 1.0}, pismo={"tucne": True},
                       zare={"druh": "stin", "barva": "#ff00c8", "polomer": 0.0, "posun": [-1.5, 0], "sila": 0.9})),
    ("anim plamen (bílý text)", _s(animace={"druh": "plamen"}, pismo={"tucne": True},
                                   obrys={"sirka": 1.0, "barva": "#000000"})),
    ("anim posun (dlouhý)", _s(animace={"druh": "posun"}, pozadi={"druh": "barva", "barvy": ["#140400"]})),
    ("pixel + stín", _s(pismo={"pixel": True, "rozestup": 1.0}, vypln={"barvy": ["#fff4d6"]},
                        obrys={"sirka": 1.0, "barva": "#2b1d3a"},
                        zare={"druh": "stin", "barva": "#2b1d3a", "polomer": 0.0, "posun": [1, 1], "sila": 1.0})),
    ("pixel diakritika vlna", _s(pismo={"pixel": True}, vypln={"druh": "prechod", "barvy": ["#ffe29f", "#ff719a"]},
                                 animace={"druh": "vlna"})),
    ("pixel LED vzor posun", _s(pismo={"pixel": True, "verzalky": True, "rozestup": 1.0},
                                vypln={"druh": "vzor", "barvy": ["#ff3b1f", "#ff8a3d"]},
                                zare={"druh": "zare", "barva": "#ff3b1f", "polomer": 4.0, "sila": 0.7},
                                pozadi={"druh": "barva", "barvy": ["#140400"], "zaobleni": 2.0, "okraj": 8.0},
                                animace={"druh": "posun"})),
    ("pixel plamen", _s(pismo={"pixel": True, "tucne": True}, vypln={"druh": "plamen"})),
    ("pixelovat 3 + duha", _s(vypln={"druh": "duha"}, pismo={"tucne": True}, animace={"druh": "duha", "pixelovat": 3})),
    ("kurzíva rozestup verzálky", _s(pismo={"kurziva": True, "rozestup": 2.0, "verzalky": True},
                                     vypln={"druh": "prechod", "barvy": ["#c77dff", "#7cf5ff"], "smer": 0})),
    ("členění hlavní + vedlejší", _s(cleneni={"zapnuto": True}, vypln={"barvy": ["#fcfcfc"]})),
    ("členění hlavní barva akcent", _s(cleneni={"zapnuto": True, "hlavni_barva": "akcent", "hlavni_vaha": 700},
                                       vypln={"barvy": ["#fcfcfc"]})),
    ("váha 300 / 900", _s(pismo={"vaha": 300}, vypln={"barvy": ["#fcfcfc"]})),
    ("indikátor tečka + pulz", _s(indikator={"druh": "tecka", "barva": "#ffd166", "pulz": True})),
    ("indikátor kroužek (anim)", _s(indikator={"druh": "krouzek", "barva": "akcent"})),
    ("indikátor tečky (anim)", _s(indikator={"druh": "tecky"})),
    ("indikátor fajfka / křížek", _s(indikator={"druh": "fajfka", "barva": "#2fd27c"})),
    ("indikátor měsíc / vykřičník", _s(indikator={"druh": "mesic", "strana": "vpravo"})),
    ("anim tok (přechod)", _s(vypln={"druh": "prechod", "barvy": ["#8b5cf6", "#3b82f6", "#22d3ee", "#ec4899"]},
                              animace={"druh": "tok"})),
    ("anim prosvit", _s(animace={"druh": "prosvit"}, pismo={"vaha": 600})),
    ("anim dech", _s(animace={"druh": "dech"})),
    ("pozadí sklo", _s(pozadi={"druh": "sklo", "zaobleni": 9.0})),
    ("akcent výplň", _s(vypln={"barvy": ["akcent"]})),
]
STAVY_NAZVY = ("idle", "listening", "thinking", "working", "waiting", "success", "error", "sleeping")
TEXTY = {"anim posun (dlouhý)": "Velmi dlouhý titulek okna, který se do lišty nevejde a musí se posouvat · familiar",
         "pixel diakritika vlna": "Příliš žluťoučký kůň ÚPĚL ĎÁBELSKÉ ÓDY ů ď ť",
         "pixel + stín": "familiar › docs · Ahoj 0123!?",
         "pixel LED vzor posun": "Velmi dlouhý text na LED panelu, který běží dokola",
         "pixel plamen": "Plamen ŽÁR",
         "pozadí žádné": "pozadí žádné (průhledné, šachovnice = průhlednost)"}


def _sachovnice(p, rect):
    p.save()
    p.setClipRect(rect)
    for y in range(int(rect.top()), int(rect.bottom()), 6):
        for x in range(int(rect.left()), int(rect.right()), 6):
            p.fillRect(x, y, 6, 6, QColor(70, 70, 70) if (x // 6 + y // 6) % 2 else QColor(110, 110, 110))
    p.restore()


def popredi_pro(lista):
    """Barva textu „lista“ k dané barvě lišty (v nástroji není motiv KDE): tmavá na světlé."""
    return QColor(0x31, 0x36, 0x3b) if (0.299 * lista.redF() + 0.587 * lista.greenF() + 0.114 * lista.blueF()) > 0.5 \
        else QColor(0xfc, 0xfc, 0xfc)


def stavy_radky(a):
    """Řádky mřížky stavů: každá předvolba a stav (idle = základ, ostatní = efektivní styl)."""
    from familiar import titulek
    radky = []
    for sid, styl in titulek.PREDVOLBY.items():
        radky.append((sid, [titulek.efektivni(styl, st, titulek.mood.KLID) for st in STAVY_NAZVY]))
    return radky


def mereni(styl, text, sirka, vyska, dpr, n=40, lista=None):
    """Průměrný čas jednoho snímku kresli() v ms (cache zahřátá prvním snímkem)."""
    lista = lista or LISTA
    k = tk.Kresba(styl)
    img = QImage(round(sirka * dpr), round(vyska * dpr), QImage.Format.Format_ARGB32_Premultiplied)
    img.setDevicePixelRatio(dpr)
    p = QPainter(img)
    k.kresli(p, QRectF(0, 0, sirka, vyska), text, 0.0, True, lista)
    t0 = time.perf_counter()
    for i in range(n):
        k.kresli(p, QRectF(0, 0, sirka, vyska), text, i * 0.05, True, lista)
    p.end()
    return (time.perf_counter() - t0) / n * 1000


def stavy_mrizka(a, lista):
    """Arch: řádek = předvolba, sloupec = stav (idle … sleeping), v čase t = 0,9 s."""
    popis_w, mez = 130, 6
    radky = [r for r in stavy_radky(a) if not a.jen or a.jen in r[0]]
    stavy = [s for s in STAVY_NAZVY if not a.stavy_jen or s in a.stavy_jen.split(",")]
    radky = [(sid, [st for s, st in zip(STAVY_NAZVY, ss) if s in stavy]) for sid, ss in radky]
    W = popis_w + len(stavy) * (a.sirka + mez)
    H = 22 + len(radky) * (a.vyska + mez)
    arch = QImage(round(W * a.dpr), round(H * a.dpr), QImage.Format.Format_ARGB32_Premultiplied)
    arch.setDevicePixelRatio(a.dpr)
    arch.fill(QColor(32, 32, 36))
    p = QPainter(arch)
    f = QFont()
    f.setPixelSize(11)
    p.setFont(f)
    p.setPen(QColor(220, 220, 220))
    for j, n in enumerate(stavy):
        p.drawText(QRectF(popis_w + j * (a.sirka + mez), 2, a.sirka, 18), Qt.AlignmentFlag.AlignCenter, n)
    for i, (sid, stavy) in enumerate(radky):
        y = 22 + i * (a.vyska + mez)
        p.setPen(QColor(220, 220, 220))
        p.drawText(QRectF(4, y, popis_w - 8, a.vyska), Qt.AlignmentFlag.AlignVCenter, sid)
        for j, styl in enumerate(stavy):
            r = QRectF(popis_w + j * (a.sirka + mez), y, a.sirka, a.vyska)
            _sachovnice(p, r)
            tk.Kresba(styl).kresli(p, r, TEXT, a.cas, True, lista, popredi_pro(lista))
    p.end()
    arch.save(a.vystup)
    print(a.vystup)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("vystup", nargs="?", default="titulky_nahled.png")
    ap.add_argument("--dpr", type=float, default=2.0)
    ap.add_argument("--sirka", type=int, default=420)
    ap.add_argument("--vyska", type=int, default=30)
    ap.add_argument("--casy", default="0,0.35,0.9,1.6,2.7")
    ap.add_argument("--predvolby", action="store_true")
    ap.add_argument("--mereni", action="store_true")
    ap.add_argument("--jen", default="", help="jen řádky, jejichž název obsahuje tento text")
    ap.add_argument("--stavy", action="store_true", help="mřížka předvoleb × 8 stavů")
    ap.add_argument("--cas", type=float, default=0.9, help="čas t mřížky stavů")
    ap.add_argument("--stavy-jen", default="", help="mřížka stavů: jen tyto stavy (čárkou), např. idle,error")
    ap.add_argument("--lista", default="", help='barva lišty pod náhledem, např. "#eff0f1"')
    a = ap.parse_args(argv)
    app = QGuiApplication.instance() or QGuiApplication([])  # noqa: F841
    lista = QColor(a.lista) if a.lista else LISTA
    if a.stavy:
        return stavy_mrizka(a, lista)
    radky = list(VZORKY)
    if a.predvolby:
        try:
            from familiar import titulek
            radky += [("předvolba " + sid, styl) for sid, styl in titulek.PREDVOLBY.items()]
        except Exception as e:                       # titulek.py ještě není nebo je rozbitý
            print("předvolby nejsou k dispozici:", e, file=sys.stderr)
    if a.jen:
        radky = [r for r in radky if a.jen in r[0]]
    casy = [float(x) for x in a.casy.split(",")]
    popis_w, mez = 190, 6
    W = popis_w + len(casy) * (a.sirka + mez)
    H = 22 + len(radky) * (a.vyska + mez)
    arch = QImage(round(W * a.dpr), round(H * a.dpr), QImage.Format.Format_ARGB32_Premultiplied)
    arch.setDevicePixelRatio(a.dpr)
    arch.fill(QColor(32, 32, 36))
    p = QPainter(arch)
    p.setPen(QColor(220, 220, 220))
    f = QFont()
    f.setPixelSize(11)
    p.setFont(f)
    for j, t in enumerate(casy):
        p.drawText(QRectF(popis_w + j * (a.sirka + mez), 2, a.sirka, 18), Qt.AlignmentFlag.AlignCenter, "t = %.2f s" % t)
    for i, (nazev, styl) in enumerate(radky):
        y = 22 + i * (a.vyska + mez)
        p.setPen(QColor(220, 220, 220))
        p.drawText(QRectF(4, y, popis_w - 8, a.vyska), Qt.AlignmentFlag.AlignVCenter, nazev)
        text = TEXTY.get(nazev, TEXT)
        k = tk.Kresba(styl)
        for j, t in enumerate(casy):
            r = QRectF(popis_w + j * (a.sirka + mez), y, a.sirka, a.vyska)
            _sachovnice(p, r)
            k.kresli(p, r, text, t, True, lista, popredi_pro(lista))
        if a.mereni:
            print("%-30s %6.2f ms" % (nazev, mereni(styl, text, a.sirka, a.vyska, a.dpr, lista=lista)))
    p.end()
    arch.save(a.vystup)
    print(a.vystup)


if __name__ == "__main__":
    main()
