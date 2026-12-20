# Kreslení stylizovaného titulku okna (vrstva „titulek“, docs/titulky.md): výplně, obrys,
# záře, pozadí a animace podle stylu do QPainteru v čase t. Jen QtGui, žádná okna.
#
#   k = Kresba(styl)                         styl = efektivní slovník (titulek.efektivni)
#   k.velikost(text, vyska_listy)            → (šířka, výška) obsahu
#   k.kresli(painter, rect, text, t, aktivni, lista)
#   nahled(styl, text, sirka, vyska, t)      → QImage pro editor a testy
#
# Vše je deterministické v t (stejné t → stejný obraz): náhoda jen z hashe čísel.
# Text se skládá z QPainterPath (cache podle textu, písma a výšky), takže všechny výplně,
# obrys i záře fungují stejně pro běžné i pro vestavěné pixelové písmo 5×7 (cesta ze
# čtverečků zarovnaných na pixely zařízení). Rozmazání (záře, stín, neon) je zmenšení
# s průměrováním + součet posunutých kopií + zvětšení, vše v Qt (žádné smyčky po pixelech).
#
# Oheň: šedotónová „inverzní teplota“ I = maska + šum se poskládá kompozicí Plus, převede
# na Grayscale8, přečte jako Indexed8 a obarví paletou (černá → červená → oranžová → žlutá
# → bílá, nízká teplota průhledná). Maska u písmen je text rozmáznutý nahoru (plamínky nad
# horní hranou), u pozadí svislý přechod (oheň zespodu lišty). Šum (fbm, dlaždice 64×64)
# se spočítá jednou a v čase se posouvá vzhůru ve dvou vrstvách s různou rychlostí.
import math, os, re, unicodedata
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QBrush, QColor, QFont, QFontDatabase, QFontMetricsF, QGradient, QGuiApplication,
                           QImage, QLinearGradient, QPainter, QPainterPath, QPalette, QPen, QTransform)

_ARGB = QImage.Format.Format_ARGB32_Premultiplied
_CM = QPainter.CompositionMode
_AA = QPainter.RenderHint.Antialiasing
_HLADKE = QPainter.RenderHint.SmoothPixmapTransform

# vlastní malé výchozí hodnoty (styl přichází validovaný z titulek.py, tohle je jen pojistka)
_VYCHOZI = {
    "pismo": {"rodina": "", "pixel": False, "velikost": 0.0, "tucne": False, "kurziva": False,
              "rozestup": 0.0, "verzalky": False},
    "vypln": {"druh": "barva", "barvy": ["#fcfcfc"], "smer": 90.0, "pruhlednost": 1.0},
    "obrys": {"sirka": 0.0, "barva": "#000000"},
    "zare": {"druh": "zadna", "barva": "#000000", "polomer": 4.0, "posun": [1.0, 1.0], "sila": 0.8},
    "pozadi": {"druh": "lista", "barvy": ["#0d082f"], "zaobleni": 6.0, "okraj": 10.0, "pres_celou": False},
    "animace": {"druh": "zadna", "rychlost": 1.0, "jen_aktivni": False, "pixelovat": 0},
    "cleneni": {"zapnuto": False, "hlavni_vaha": 600, "hlavni_barva": "", "vedlejsi_pruhlednost": 0.72,
                "oddelovac_pruhlednost": 0.4},
    "indikator": {"druh": "zadny", "barva": "", "pulz": False, "strana": "vlevo"},
}
VYSKA_PISMA = 0.48          # velikost 0 → pixelová výška písma = tolik výšky lišty
ODSTUP_RADKU = 14           # pixelové písmo: velikost tečky = výška lišty / tohle (zaokrouhleno)
IND_PRESAH = 0.1            # mezera ikona–text navíc (× výška verzálek): přesah ikony (pulzující kroužek, tečky)
PULZ_KROUZKU = 1.3          # pulzující kroužek tečky doroste do (1 + tohle) × poloměr tečky
# Hýbající se ikona stavu (kroužek, tečky, tečka s pulzem) jde po krocích: cyklus (1/0,9 u) má
# IKONA_KROKU fází, ikona se kreslí jen při změně fáze. Při rychlosti 1,4 (glitch, working) je krok
# 50 ms jako dřív snímek titulku; pomalejší animace se tak nepřekreslují zbytečně často (CPU).
IKONA_KROKU = 16
IKONA_KROK_U = 1.0 / (0.9 * IKONA_KROKU)
GLITCH_ZNAKY = "#%&@$*!?/\\<>01"
_ODDELOVAC = re.compile(r"(\s[›·—–|•»→/]\s)")   # oddělovače členění (jen s mezerou z obou stran)
_AKC = {"cesta": None, "mtime": None, "hodnoty": {}}


# --- pomocné ----------------------------------------------------------------------

def _h(*cisla):
    """Deterministické „náhodné“ číslo 0–1 z celých čísel (hash, žádné random)."""
    x = 0x811C9DC5
    for v in cisla:
        x = ((x ^ (int(v) & 0xFFFFFFFF)) * 0x01000193) & 0xFFFFFFFF
        x ^= x >> 13
        x = (x * 0x5BD1E995) & 0xFFFFFFFF
        x ^= x >> 15
    return x / 4294967296.0


def _krok_ikony(u):
    """Číslo kroku hýbající se ikony stavu v čase animace u (IKONA_KROK_U na krok)."""
    return math.floor(u / IKONA_KROK_U)


def akcent():
    """Zvýrazňovací barva z motivu KDE: kdeglobals [General] AccentColor („r,g,b“), jinak
    [Colors:Selection] BackgroundNormal, jinak paleta (Highlight), jinak Breeze #3daee9."""
    cesta = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "kdeglobals")
    try:
        mtime = os.stat(cesta).st_mtime_ns
    except OSError:
        mtime = None
    if _AKC["cesta"] != cesta or _AKC["mtime"] != mtime:
        hodnoty, sekce = {}, None
        if mtime is not None:
            try:
                with open(cesta, encoding="utf-8", errors="replace") as f:
                    for radek in f:
                        radek = radek.strip()
                        if radek.startswith("[") and radek.endswith("]"):
                            sekce = radek[1:-1]
                        elif sekce in ("General", "Colors:Selection") and "=" in radek \
                                and not radek.startswith(("#", ";")):
                            k, v = radek.split("=", 1)
                            hodnoty.setdefault((sekce, k.split("[", 1)[0].strip()), v.strip())
            except OSError:
                hodnoty = {}
        _AKC.update(cesta=cesta, mtime=mtime, hodnoty=hodnoty)
    for klic in (("General", "AccentColor"), ("Colors:Selection", "BackgroundNormal")):
        v = _AKC["hodnoty"].get(klic)
        if v:
            try:
                c = [int(x) for x in v.split(",")]
                if len(c) >= 3:
                    return QColor(*[max(0, min(255, x)) for x in c[:4]])
            except ValueError:
                pass
    if QGuiApplication.instance() is not None:
        return QColor(QGuiApplication.palette().color(QPalette.ColorRole.Highlight))
    return QColor(0x3d, 0xae, 0xe9)


def barva(s, vychozi="#000000", aktivni=True, popredi=None):
    """'#rrggbb' / '#rrggbbaa' (alfa na konci, ne Qt #aarrggbb) → QColor;
    "lista" = barva textu titulkové lišty: `popredi`, jinak z motivu KDE (popredi_listy(aktivni));
    "akcent" = zvýrazňovací barva motivu (akcent())."""
    if isinstance(s, QColor):
        return QColor(s)
    if isinstance(s, str) and s.strip().lower() == "akcent":
        return akcent()
    if isinstance(s, str) and s.strip().lower() == "lista":
        return QColor(popredi) if popredi is not None else popredi_listy(aktivni)
    try:
        s = str(s).strip().lstrip("#")
        if len(s) in (6, 8):
            r, g, b = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
            a = int(s[6:8], 16) if len(s) == 8 else 255
            return QColor(r, g, b, a)
    except ValueError:
        pass
    return QColor(vychozi) if vychozi else QColor(0, 0, 0)


def _sekce(styl, jmeno):
    out = dict(_VYCHOZI[jmeno])
    cast = styl.get(jmeno) if isinstance(styl, dict) else None
    if isinstance(cast, dict):
        out.update(cast)
    return out


def _cislo(v, vychozi, lo=None, hi=None):
    try:
        v = float(v)
        if math.isnan(v):
            raise ValueError
    except (TypeError, ValueError):
        v = float(vychozi)
    if lo is not None:
        v = max(lo, v)
    if hi is not None:
        v = min(hi, v)
    return v


def _barvy(seznam, vychozi, aktivni=True, popredi=None):
    if isinstance(seznam, str):
        seznam = [seznam]
    out = [barva(b, None, aktivni, popredi) for b in (seznam or []) if isinstance(b, (str, QColor))][:8]
    return out or [barva(b, aktivni=aktivni, popredi=popredi) for b in vychozi]


def _mix(a, b, k):
    """Lineární míchání QColor a → b (k 0–1)."""
    return QColor(round(a.red() + (b.red() - a.red()) * k), round(a.green() + (b.green() - a.green()) * k),
                  round(a.blue() + (b.blue() - a.blue()) * k), round(a.alpha() + (b.alpha() - a.alpha()) * k))


def _jas(c):
    return 0.299 * c.redF() + 0.587 * c.greenF() + 0.114 * c.blueF()


def _otoc_odstin(c, stupne):
    """Barva s odstínem posunutým o `stupne`; šedé barvy dostanou sytost, ať je posun vidět."""
    h, s, v, a = c.hsvHueF(), c.hsvSaturationF(), c.valueF(), c.alphaF()
    if h < 0 or s < 0.15:
        h, s, v = 0.0, 0.7, max(v, 0.85)
    return QColor.fromHsvF((h + stupne / 360.0) % 1.0, s, v, a)


def _na_svetle(c):
    """Světlá barva výplně ztmavená, aby byla čitelná na světlé liště (odstín zůstává, sytost o málo víc)."""
    j = _jas(c)
    if j <= 0.6 or c.hsvSaturationF() < 0.02 and j <= 0.62:
        return c
    return QColor.fromHsvF(max(0.0, c.hsvHueF()), min(1.0, c.hsvSaturationF() * 1.25 + 0.05),
                           c.valueF() * 0.6 / j, c.alphaF())


def _citelny(c, svetla):
    """Barva (akcent) s aspoň základním kontrastem k liště: na světlé se ztmaví, na tmavé zesvětlí."""
    j = _jas(c)
    if svetla and j > 0.42:
        return _mix(c, QColor(0, 0, 0, c.alpha()), 1.0 - 0.42 / j)
    if not svetla and j < 0.32:
        return _mix(c, QColor(255, 255, 255, c.alpha()), 0.3)
    return c


def _dpr(p):
    """Pixely zařízení na logický pixel: devicePixelRatio × měřítko transformace painteru."""
    dev = p.device()
    d = dev.devicePixelRatioF() if dev is not None else 1.0
    tr = p.worldTransform()
    return max(0.05, d * (math.hypot(tr.m11(), tr.m12()) or 1.0))


def _obraz(w, h):
    img = QImage(max(1, int(w)), max(1, int(h)), _ARGB)
    img.fill(0)
    return img


class _LRU(OrderedDict):
    def __init__(self, n):
        super().__init__()
        self.n = n

    def vem(self, klic):
        if klic in self:
            self.move_to_end(klic)
            return self[klic]
        return None

    def dej(self, klic, hodnota):
        self[klic] = hodnota
        self.move_to_end(klic)
        while len(self) > self.n:
            self.popitem(last=False)
        return hodnota


def rozmaz(img, polomer):
    """Rychlé rozmazání QImage s alfou (polomer v pixelech obrázku), přibližně gaussovské:
    zmenšení s průměrováním, dvakrát oddělitelný filtr 1-2-1 (součet posunutých kopií, Plus)
    a zvětšení s bilineární interpolací. Vrací nový obrázek stejné velikosti.
    Pozor, nezachová plné krytí: Plus s setOpacity v Qt nepřičítá zdroj × krytí, ale míchá původní cíl
    se součtem, takže plně krytá plocha vyjde asi na 59–65 % (_uroven_rozmazu). Síly záře, stín
    postavičky (vzhled.stin_obraz) a oheň jsou laděné na tohle chování; kdo to opraví, musí je přeladit."""
    if polomer < 0.6:
        return img
    w, h = img.width(), img.height()
    f = max(1.0, polomer / 2.0)
    sw, sh = max(1, round(w / f)), max(1, round(h / f))
    male = img.scaled(sw, sh, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation) \
        if f > 1 else img.copy()
    male = male.convertToFormat(_ARGB)
    kroky = 2 if polomer >= 1.5 else 1
    for _ in range(kroky):
        for dx, dy in ((1, 0), (0, 1)):
            cil = _obraz(sw, sh)
            q = QPainter(cil)
            q.setCompositionMode(_CM.CompositionMode_Plus)
            for k, vaha in ((-1, 0.25), (0, 0.5), (1, 0.25)):
                q.setOpacity(vaha)
                q.drawImage(QPointF(k * dx, k * dy), male)
            q.end()
            male = cil
    if (sw, sh) == (w, h):
        return male
    return male.scaled(w, h, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


# --- lišta KDE ----------------------------------------------------------------------

_kde = {"cesta": None, "mtime": None, "wm": {}}


_SEKCE_KDE = {"WM": "", "Colors:Header": "header.", "Colors:Header][Inactive": "header_inactive."}


def _kdeglobals_wm():
    """Sekce [WM] z kdeglobals (XDG_CONFIG_HOME), cache podle mtime; klíče z [Colors:Header]
    a [Colors:Header][Inactive] s předponou „header.“ / „header_inactive.“."""
    cesta = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "kdeglobals")
    try:
        mtime = os.stat(cesta).st_mtime_ns
    except OSError:
        _kde.update(cesta=cesta, mtime=None, wm={})
        return {}
    if _kde["cesta"] == cesta and _kde["mtime"] == mtime:
        return _kde["wm"]
    wm, sekce = {}, None
    try:
        with open(cesta, encoding="utf-8", errors="replace") as f:
            for radek in f:
                radek = radek.strip()
                if radek.startswith("[") and radek.endswith("]"):
                    sekce = radek[1:-1]
                elif sekce in _SEKCE_KDE and "=" in radek and not radek.startswith(("#", ";")):
                    k, v = radek.split("=", 1)
                    wm[_SEKCE_KDE[sekce] + k.split("[", 1)[0].strip()] = v.strip()
    except OSError:
        wm = {}
    _kde.update(cesta=cesta, mtime=mtime, wm=wm)
    return wm


def _barva_wm(klic, role, nahradni, header=None):
    """Barva „r,g,b[,a]“ z kdeglobals: nejdřív `header` (klíč z [Colors:Header], tou KWin
    v Plasmě 6 kreslí lištu, když ji schéma barev má), pak [WM] `klic`, jinak role palety
    aplikace, jinak `nahradni`."""
    kde = _kdeglobals_wm()
    for v in (kde.get(header) if header else None, kde.get(klic)):
        if not v:
            continue
        try:
            c = [int(x) for x in v.split(",")]
            if len(c) >= 3:
                return QColor(*[max(0, min(255, x)) for x in c[:4]])
        except ValueError:
            pass
    if QGuiApplication.instance() is not None:
        g = QPalette.ColorGroup.Inactive if klic.startswith("inactive") else QPalette.ColorGroup.Active
        return QColor(QGuiApplication.palette().color(g, role))
    return QColor(*nahradni)


def barva_listy(aktivni=True):
    """Barva titulkové lišty KDE ([Colors:Header] / [Colors:Header][Inactive] BackgroundNormal,
    jinak [WM] activeBackground / inactiveBackground „r,g,b“), jinak barva okna z palety
    aplikace, jinak tmavě šedá Breeze."""
    if aktivni:
        return _barva_wm("activeBackground", QPalette.ColorRole.Window, (49, 54, 59),
                         "header.BackgroundNormal")
    return _barva_wm("inactiveBackground", QPalette.ColorRole.Window, (42, 46, 50),
                     "header_inactive.BackgroundNormal")


def popredi_listy(aktivni=True):
    """Barva textu titulkové lišty KDE ([Colors:Header] ForegroundNormal, jinak [WM]
    activeForeground / inactiveForeground), jinak WindowText z palety aplikace, jinak světlá
    šedá Breeze (barva "lista" ve stylu)."""
    if aktivni:
        return _barva_wm("activeForeground", QPalette.ColorRole.WindowText, (252, 252, 252),
                         "header.ForegroundNormal")
    return _barva_wm("inactiveForeground", QPalette.ColorRole.WindowText, (161, 169, 177),
                     "header_inactive.ForegroundNormal")


def pismo_listy():
    """Písmo titulku KDE ([WM] activeFont ve formátu QFont.toString), jinak systémové
    písmo titulků, jinak výchozí 10 pt."""
    f = QFont()
    v = _kdeglobals_wm().get("activeFont")
    if v and f.fromString(v):
        return f
    if QGuiApplication.instance() is not None:
        f = QFontDatabase.systemFont(QFontDatabase.SystemFont.TitleFont)
    if f.pointSizeF() <= 0 and f.pixelSize() <= 0:
        f.setPointSizeF(10.0)
    return f


# --- pixelové písmo 5×7 ---------------------------------------------------------------
# Řádky 0–6 jsou výška verzálek (účaří pod řádkem 6), 7–8 dotažnice, nad písmenem řádky
# −2 a −1 pro diakritiku verzálek. Malá písmena mají střední výšku v řádcích 2–6, jejich
# diakritika jde do řádků 0–1. Šířka znaku = délka řádku.

_PIX = {
    "A": ".###./#...#/#...#/#####/#...#/#...#/#...#",
    "B": "####./#...#/#...#/####./#...#/#...#/####.",
    "C": ".###./#...#/#..../#..../#..../#...#/.###.",
    "D": "####./#...#/#...#/#...#/#...#/#...#/####.",
    "E": "#####/#..../#..../####./#..../#..../#####",
    "F": "#####/#..../#..../####./#..../#..../#....",
    "G": ".###./#...#/#..../#.###/#...#/#...#/.####",
    "H": "#...#/#...#/#...#/#####/#...#/#...#/#...#",
    "I": "###/.#./.#./.#./.#./.#./###",
    "J": "..###/...#./...#./...#./#..#./#..#./.##..",
    "K": "#...#/#..#./#.#../##.../#.#../#..#./#...#",
    "L": "#..../#..../#..../#..../#..../#..../#####",
    "M": "#...#/##.##/#.#.#/#.#.#/#...#/#...#/#...#",
    "N": "#...#/#...#/##..#/#.#.#/#..##/#...#/#...#",
    "O": ".###./#...#/#...#/#...#/#...#/#...#/.###.",
    "P": "####./#...#/#...#/####./#..../#..../#....",
    "Q": ".###./#...#/#...#/#...#/#.#.#/#..#./.##.#",
    "R": "####./#...#/#...#/####./#.#../#..#./#...#",
    "S": ".####/#..../#..../.###./....#/....#/####.",
    "T": "#####/..#../..#../..#../..#../..#../..#..",
    "U": "#...#/#...#/#...#/#...#/#...#/#...#/.###.",
    "V": "#...#/#...#/#...#/#...#/#...#/.#.#./..#..",
    "W": "#...#/#...#/#...#/#.#.#/#.#.#/#.#.#/.#.#.",
    "X": "#...#/#...#/.#.#./..#../.#.#./#...#/#...#",
    "Y": "#...#/#...#/.#.#./..#../..#../..#../..#..",
    "Z": "#####/....#/...#./..#../.#.../#..../#####",
    "a": "...../...../.###./....#/.####/#...#/.####",
    "b": "#..../#..../####./#...#/#...#/#...#/####.",
    "c": "..../..../.###/#.../#.../#.../.###",
    "d": "....#/....#/.####/#...#/#...#/#...#/.####",
    "e": "...../...../.###./#...#/#####/#..../.###.",
    "f": "..##/.#../####/.#../.#../.#../.#..",
    "g": "...../...../.####/#...#/#...#/#...#/.####/....#/.###.",
    "h": "#..../#..../####./#...#/#...#/#...#/#...#",
    "i": ".#./.../##./.#./.#./.#./###",
    "ı": ".../.../##./.#./.#./.#./###",
    "j": "..#/.../.##/..#/..#/..#/..#/#.#/.#.",
    "ȷ": ".../.../.##/..#/..#/..#/..#/#.#/.#.",
    "k": "#.../#.../#..#/#.#./##../#.#./#..#",
    "l": "##./.#./.#./.#./.#./.#./###",
    "m": "...../...../##.#./#.#.#/#.#.#/#.#.#/#.#.#",
    "n": "...../...../####./#...#/#...#/#...#/#...#",
    "o": "...../...../.###./#...#/#...#/#...#/.###.",
    "p": "...../...../####./#...#/#...#/#...#/####./#..../#....",
    "q": "...../...../.####/#...#/#...#/#...#/.####/....#/....#",
    "r": "..../..../#.##/##../#.../#.../#...",
    "s": "..../..../.###/#.../.##./...#/###.",
    "t": ".#../.#../####/.#../.#../.#../..##",
    "u": "...../...../#...#/#...#/#...#/#...#/.####",
    "v": "...../...../#...#/#...#/#...#/.#.#./..#..",
    "w": "...../...../#...#/#...#/#.#.#/#.#.#/.#.#.",
    "x": "...../...../#...#/.#.#./..#../.#.#./#...#",
    "y": "...../...../#...#/#...#/#...#/#...#/.####/....#/.###.",
    "z": "...../...../#####/...#./..#../.#.../#####",
    "0": ".###./#...#/#..##/#.#.#/##..#/#...#/.###.",
    "1": ".#./##./.#./.#./.#./.#./###",
    "2": ".###./#...#/....#/...#./..#../.#.../#####",
    "3": "#####/...#./..#../...#./....#/#...#/.###.",
    "4": "...#./..##./.#.#./#..#./#####/...#./...#.",
    "5": "#####/#..../####./....#/....#/#...#/.###.",
    "6": "..##./.#.../#..../####./#...#/#...#/.###.",
    "7": "#####/....#/...#./..#../.#.../.#.../.#...",
    "8": ".###./#...#/#...#/.###./#...#/#...#/.###.",
    "9": ".###./#...#/#...#/.####/....#/...#./.##..",
    " ": ".../.../.../.../.../.../...",
    ".": "./././././.#",
    ",": "../../../../../.#/.#/#.",
    ":": "./././#/././#",
    ";": "../../../.#/../../.#/.#/#.",
    "!": "#/#/#/#/#/./#",
    "?": ".###./#...#/....#/...#./..#../...../..#..",
    "'": "#/#",
    '"': "#.#/#.#",
    "`": "#./.#",
    "-": "..../..../..../####",
    "–": "...../...../...../#####",
    "—": "......./......./......./#######",
    "_": "...../...../...../...../...../...../...../#####",
    "+": "...../...../..#../..#../#####/..#../..#..",
    "=": "..../..../####/..../####",
    "*": "...../#.#.#/.###./#####/.###./#.#.#",
    "/": "....#/...#./...#./..#../.#.../.#.../#....",
    "\\": "#..../.#.../.#.../..#../...#./...#./....#",
    "|": "#/#/#/#/#/#/#/#",
    "(": "..#/.#./#../#../#../.#./..#",
    ")": "#../.#./..#/..#/..#/.#./#..",
    "[": "###/#../#../#../#../#../###",
    "]": "###/..#/..#/..#/..#/..#/###",
    "{": "..##/.#../.#../#.../.#../.#../..##",
    "}": "##../..#./..#./...#/..#./..#./##..",
    "<": "...#/..#./.#../#.../.#../..#./...#",
    ">": "#.../.#../..#./...#/..#./.#../#...",
    "‹": ".../.../..#/.#./#../.#./..#",
    "›": ".../.../#../.#./..#/.#./#..",
    "«": "...../...../..#.#/.#.#./#.#../.#.#./..#.#",
    "»": "...../...../#.#../.#.#./..#.#/.#.#./#.#..",
    "·": "./././#",
    "•": "../../##/##",
    "…": "...../...../...../...../...../...../#.#.#",
    "#": ".#.#./#####/.#.#./.#.#./.#.#./#####/.#.#.",
    "%": "##..#/##.#./...#./..#../.#.../.#.##/#..##",
    "&": ".##../#..#./#.#../.#.../#.#.#/#..#./.##.#",
    "@": ".###./#...#/#.###/#.#.#/#.###/#..../.###.",
    "$": "..#../.####/#.#../.###./..#.#/####./..#..",
    "~": "...../...../...../.##.#/#.##.",
    "^": ".#./#.#",
    "°": ".#./#.#/.#.",
    "→": "...../..#../...#./#####/...#./..#..",
    "←": "...../..#../.#.../#####/.#.../..#..",
    "✓": "...../....#/...#./#..#./.##../..#..",
    "✗": "...../#...#/.#.#./..#../.#.#./#...#",
    "×": "...../...../#...#/.#.#./..#../.#.#./#...#",
}
# znaménka (NFD): body (dx od středu, dy od horního řádku znaménka)
_ZNAMENKA = {
    "\u0301": ((1, 0), (0, 1)),                     # čárka
    "\u0300": ((-1, 0), (0, 1)),                    # obrácená čárka
    "\u030c": ((-1, 0), (1, 0), (0, 1)),            # háček
    "\u0302": ((0, 0), (-1, 1), (1, 1)),            # vokáň
    "\u0308": ((-1, 1), (1, 1)),                    # přehláska
    "\u030a": ((0, -1), (-1, 0), (1, 0), (0, 1)),   # kroužek (o řádek výš)
    "\u0303": ((-1, 1), (0, 0), (1, 1), (2, 0)),    # vlnovka
}
_pix_cache = {}


def _pixel_glyf(znak, tucne=False, kurziva=False):
    """Body znaku pixelového písma → (frozenset((sloupec, řádek)), šířka), nebo None (neznámý)."""
    klic = (znak, tucne, kurziva)
    if klic in _pix_cache:
        return _pix_cache[klic]
    out = None
    zaklad, znamenka = znak, ""
    if znak not in _PIX:
        d = unicodedata.normalize("NFD", znak)
        zaklad, znamenka = d[0], d[1:]
        if znamenka and zaklad in "ij":
            zaklad = {"i": "ı", "j": "ȷ"}[zaklad]
    if zaklad in _PIX and all(z in _ZNAMENKA for z in znamenka):
        radky = _PIX[zaklad].split("/")
        sirka = max(len(r) for r in radky)
        body = {(c, r) for r, radek in enumerate(radky) for c, ch in enumerate(radek) if ch == "#"}
        nahore = any(r < 2 for _, r in body)            # verzálka, číslice nebo písmeno s horní dotažnicí
        for z in znamenka:
            if z == "\u030c" and zaklad in "dt":         # ď ť: háček jako apostrof vpravo
                x = sirka + 1 if zaklad == "d" else sirka - 1
                body |= {(x, 0), (x, 1)}
                sirka = max(sirka, x + 1)
                continue
            vrch = -2 if nahore else 0
            stred = sirka // 2
            body |= {(stred + dx, vrch + dy) for dx, dy in _ZNAMENKA[z]}
        if body:
            minx = min(c for c, _ in body)
            if minx < 0:
                body = {(c - minx, r) for c, r in body}
                sirka -= minx
            sirka = max(sirka, max(c for c, _ in body) + 1)
        if tucne:
            body |= {(c + 1, r) for c, r in body}
            sirka += 1
        if kurziva:
            body = {(c + (6 - r) // 3 + 1, r) for c, r in body}
            sirka += 2
        out = (frozenset(body), sirka)
    _pix_cache[klic] = out
    return out


def _cesta_bodu(body, bod):
    """QPainterPath ze čtverečků (body v jednotkách teček, účaří na řádku 7) sloučená do obrysu."""
    cesta = QPainterPath()
    cesta.setFillRule(Qt.FillRule.WindingFill)
    radky = {}
    for c, r in body:
        radky.setdefault(r, []).append(c)
    for r, sloupce in radky.items():
        sloupce.sort()
        zac = pred = sloupce[0]
        for c in sloupce[1:] + [None]:
            if c is not None and c == pred + 1:
                pred = c
                continue
            cesta.addRect(QRectF(zac * bod, (r - 7) * bod, (pred - zac + 1) * bod, bod))
            if c is not None:
                zac = pred = c
    return cesta.simplified()


def _grafemy(text):
    """Text → znaky pro kreslení po jednom: kombinační znaménka, ZWJ, variační selektory
    a modifikátory odstínu zůstanou u předchozího znaku."""
    out = []
    for ch in text:
        o = ord(ch)
        if out and (unicodedata.combining(ch) or ch in "\u200d\ufe0f\ufe0e" or out[-1].endswith("\u200d")
                    or 0x1F3FB <= o <= 0x1F3FF):
            out[-1] += ch
        else:
            out.append(ch)
    return out


# --- šum a oheň ---------------------------------------------------------------------

_SUM_N = 64
_sum = [None]


def _sum_textura():
    """Dlaždicová fbm textura 64×64 (value noise, 4 oktávy) jako neprůhledný šedý QImage
    s hodnotou 255·(1 − šum)^1,4: přičítá se k inverzní teplotě ohně. Počítá se jednou."""
    if _sum[0] is not None:
        return _sum[0]
    n = _SUM_N
    hodnoty = [0.0] * (n * n)
    amp_celk = 0.0
    for okt in range(4):
        g = 4 << okt                  # mřížka g×g, perioda n → dlaždice navazuje
        amp = 0.5 ** okt
        amp_celk += amp
        mriz = [[_h(okt, x, y, 77) for x in range(g)] for y in range(g)]
        krok = g / n
        for y in range(n):
            fy = y * krok
            iy = int(fy)
            ty = fy - iy
            ty = ty * ty * (3 - 2 * ty)
            r0, r1 = mriz[iy % g], mriz[(iy + 1) % g]
            zakl = y * n
            for x in range(n):
                fx = x * krok
                ix = int(fx)
                tx = fx - ix
                tx = tx * tx * (3 - 2 * tx)
                a = r0[ix % g] + (r0[(ix + 1) % g] - r0[ix % g]) * tx
                b = r1[ix % g] + (r1[(ix + 1) % g] - r1[ix % g]) * tx
                hodnoty[zakl + x] += (a + (b - a) * ty) * amp
    lo, hi = min(hodnoty), max(hodnoty)
    rozsah = (hi - lo) or 1.0
    data = bytes(min(255, round(255 * (1.0 - (v - lo) / rozsah) ** 1.4)) for v in hodnoty)
    img = QImage(data, n, n, n, QImage.Format.Format_Grayscale8).convertToFormat(QImage.Format.Format_RGB32)
    _sum[0] = img.convertToFormat(_ARGB)
    return _sum[0]


# body palet (teplota 0–1, (r, g, b, alfa)): plameny kolem písmen (nízká teplota průhledná)
# a vnitřek písmen (žhavější a neprůhledný, ať je text čitelný)
_OHEN_PLAMENY = ((0.0, (0, 0, 0, 0)), (0.16, (60, 0, 0, 0)), (0.26, (130, 10, 0, 150)), (0.36, (200, 36, 0, 235)),
                 (0.48, (240, 92, 6, 255)), (0.62, (255, 156, 22, 255)), (0.78, (255, 212, 80, 255)),
                 (1.0, (255, 250, 220, 255)))
_OHEN_PISMENA = ((0.0, (190, 30, 0, 255)), (0.35, (250, 110, 8, 255)), (0.55, (255, 170, 30, 255)),
                 (0.75, (255, 222, 96, 255)), (1.0, (255, 252, 228, 255)))
_palety = {}


def _paleta_ohne(barvy=None, pismena=False):
    """Tabulka barev Indexed8 pro inverzní teplotu I (index 0 = nejžhavější). Z barev stylu
    (aspoň dvě, seřadí se podle jasu), jinak klasický oheň. pismena=True: paleta vnitřku
    písmen (neprůhledná, posunutá k žhavým barvám), jinak plamenů (nízká teplota průhledná)."""
    klic = (tuple(c.rgba() for c in barvy) if barvy and len(barvy) >= 2 else None, pismena)
    if klic in _palety:
        return _palety[klic]
    if klic[0]:
        serazene = [(c.red(), c.green(), c.blue(), 255) for c in sorted(barvy, key=_jas)]
        if pismena:
            body = [(i / (len(serazene) - 1), c) for i, c in enumerate(serazene)]
        else:
            tmava = QColor(*serazene[0]).darker(220)
            tm = (tmava.red(), tmava.green(), tmava.blue())
            body = [(0.0, (0, 0, 0, 0)), (0.16, tm + (0,)), (0.28, tm + (190,))]
            body += [(0.38 + 0.62 * i / (len(serazene) - 1), c) for i, c in enumerate(serazene)]
    else:
        body = _OHEN_PISMENA if pismena else _OHEN_PLAMENY
    tab = []
    for i in range(256):
        tep = 1.0 - i / 255.0
        for (k0, c0), (k1, c1) in zip(body, body[1:]):
            if tep <= k1:
                f = (tep - k0) / ((k1 - k0) or 1)
                r, g, b, a = (round(x + (y - x) * f) for x, y in zip(c0, c1))
                break
        else:
            r, g, b, a = body[-1][1]
        tab.append((a << 24) | (r << 16) | (g << 8) | b)
    _palety[klic] = tab
    return tab


def _ohen(maska, cas, q, vyska):
    """Snímek ohně: inverzní maska + dvě vrstvy posouvaného šumu → Indexed8 bez palety
    (index = inverzní teplota), obarví se _obarvi(). q = pixely ohně na logický pixel,
    vyska = výška lišty (měřítko plamenů), cas = t·rychlost."""
    img = maska.copy()
    sum_ = _sum_textura()
    m = max(0.25, vyska * q / 30.0)
    p = QPainter(img)
    p.setCompositionMode(_CM.CompositionMode_Plus)
    for sx, sy, rych, bok, sila in ((0.6, 1.3, 26.0, 3.0, 0.40), (0.35, 0.8, 43.0, -6.0, 0.32)):
        sx, sy = sx * m, sy * m
        dy = -(cas * rych * q) % (_SUM_N * sy)
        dx = (cas * bok * q) % (_SUM_N * sx)
        br = QBrush(sum_)
        br.setTransform(QTransform().translate(dx, dy).scale(sx, sy))
        p.setOpacity(sila)
        p.fillRect(img.rect(), br)
    p.end()
    seda = img.convertToFormat(QImage.Format.Format_Grayscale8)
    seda.reinterpretAsFormat(QImage.Format.Format_Indexed8)
    return seda


def _obarvi(index, paleta):
    """Indexed8 obraz ohně obarvený paletou → ARGB32 premultiplied."""
    index.setColorTable(paleta)
    return index.convertToFormat(_ARGB)


_urovne, _studene = {}, {}


def _uroven_rozmazu(polomer):
    """Jas 0–255, na který rozmaz() ztlumí plně bílou plochu (viz poznámka u rozmaz)."""
    k = round(polomer, 3)
    if k not in _urovne:
        n = 16 + 4 * math.ceil(polomer)                   # kraje obrázku ztrácejí víc, měří se střed
        img = _obraz(n, n)
        img.fill(QColor(255, 255, 255))
        _urovne[k] = (rozmaz(img, polomer).pixel(n // 2, n // 2) >> 16) & 255
    return _urovne[k]


def _studena_maska(maska, polomer):
    """Maska ohně (bílá = studená) po rozmaz(maska, polomer): daleko od písmen zase plně bílá.
    Rozmazání bílou ztlumí (_uroven_rozmazu) a šum by pak zapaloval plamínky kdekoli ve vrstvě,
    i 15 px za koncem textu. Kde je maska do 90 % té úrovně (plameny u písmen), zůstává beze změny,
    nad ní se strmě překryje bílou. Mění masku na místě a vrací ji."""
    uroven = _uroven_rozmazu(polomer)
    if uroven >= 250:
        return maska
    tab = _studene.get(uroven)
    if tab is None:                                       # jas masky → krytí bílé, kterou se překryje
        t0 = 0.9 * uroven
        tab = [(max(0, min(255, round(255 * (i - t0) / (uroven - t0)))) << 24) | 0xffffff for i in range(256)]
        _studene[uroven] = tab
    plocha = _obraz(maska.width(), maska.height())        # premultiplikované RGB masky na černou = její jas
    plocha.fill(QColor(0, 0, 0))
    p = QPainter(plocha)
    p.setCompositionMode(_CM.CompositionMode_Plus)
    p.drawImage(0, 0, maska)
    p.end()
    seda = plocha.convertToFormat(QImage.Format.Format_Grayscale8)
    seda.reinterpretAsFormat(QImage.Format.Format_Indexed8)
    seda.setColorTable(tab)
    p = QPainter(maska)
    p.drawImage(0, 0, seda.convertToFormat(_ARGB))
    p.end()
    return maska


# --- rozvržení textu -------------------------------------------------------------------

class _Znak:
    __slots__ = ("x", "sirka", "cesta", "obraz", "text", "cls")

    def __init__(self, x, sirka, cesta, obraz, text, cls=0):
        self.x, self.sirka, self.cesta, self.obraz, self.text, self.cls = x, sirka, cesta, obraz, text, cls


class _Rozvrh:
    """Text rozložený na cesty: účaří y = 0, začátek x = 0."""
    __slots__ = ("text", "znaky", "cesta", "sirka", "verzalky", "spod", "pismo", "bod", "id", "skupiny")

    def __init__(self, text, znaky, cesta, sirka, verzalky, spod, pismo, bod, ident, skupiny=None):
        self.text, self.znaky, self.cesta, self.sirka = text, znaky, cesta, sirka
        self.verzalky, self.spod, self.pismo, self.bod, self.id = verzalky, spod, pismo, bod, ident
        self.skupiny = skupiny      # {třída členění: cesta} (jen při členění), jinak None


# --- kreslení ---------------------------------------------------------------------------

class Kresba:
    """Kreslí titulek jedním stylem; drží cache (rozvržení textu, rozmazané vrstvy, masky
    ohně). Styl je efektivní slovník podle docs/titulky.md (reakce už použité)."""

    def __init__(self, styl=None):
        self.zakryva = True     # podklad pod textem plnou barvou lišty (False: lišta prosvítá)
        self._rozvrhy = _LRU(12)
        self._vrstvy = _LRU(40)
        self._citac = 0
        self._styl_klic = self._vrstvy_klic = self._vyreseno = None
        self._posl = (True, None)
        self._zkracene = _LRU(16)
        self._svetla = False                              # lišta pod textem je světlá (viz _halo)
        # z posledního kreslení (faze, kresli_ikonu): běží posun textu, počet znaků (psaní), poloha ikony
        self._posl_posun = self._posl_znaku = self._ikona = None
        self.nastav_styl(styl or {})

    # styl ----------------------------------------------------------------------
    def nastav_styl(self, styl):
        styl = styl if isinstance(styl, dict) else {}
        klic = repr(sorted((k, repr(v)) for k, v in styl.items()))
        if klic == self._styl_klic:
            return
        # indikátor se kreslí přímo (ne do vrstev): jeho změna (reakce stavu) cache textu nezahazuje
        klic_vrstev = repr(sorted((k, repr(v)) for k, v in styl.items() if k != "indikator"))
        if klic_vrstev != self._vrstvy_klic:
            self._rozvrhy.clear()
            self._vrstvy.clear()
            self._zkracene.clear()
        self._styl_klic, self._vrstvy_klic = klic, klic_vrstev
        p, v, o = _sekce(styl, "pismo"), _sekce(styl, "vypln"), _sekce(styl, "obrys")
        z, b, a = _sekce(styl, "zare"), _sekce(styl, "pozadi"), _sekce(styl, "animace")
        self.rodina = str(p.get("rodina") or "")
        self.pixel = bool(p.get("pixel"))
        self.velikost_pt = _cislo(p.get("velikost"), 0, 0, 200)
        self.tucne, self.kurziva = bool(p.get("tucne")), bool(p.get("kurziva"))
        self.vaha = int(_cislo(p.get("vaha"), 0, 0, 900)) or (700 if self.tucne else 0)   # 0 = podle tucne
        self.rozestup = _cislo(p.get("rozestup"), 0, -20, 80)
        self.verzalky = bool(p.get("verzalky"))
        self.vypln = str(v.get("druh") or "barva")
        c, ind = _sekce(styl, "cleneni"), _sekce(styl, "indikator")
        self.cleneni = bool(c.get("zapnuto"))
        self.hlavni_vaha = int(_cislo(c.get("hlavni_vaha"), 600, 0, 900))
        self.vedl_pruhl = _cislo(c.get("vedlejsi_pruhlednost"), 0.72, 0, 1)
        self.odd_pruhl = _cislo(c.get("oddelovac_pruhlednost"), 0.4, 0, 1)
        self.indikator = str(ind.get("druh") or "zadny")          # veřejný: druh vektorové ikony stavu
        self.ind_pulz = bool(ind.get("pulz"))
        self.ind_vpravo = ind.get("strana") == "vpravo"
        self._surove = (v.get("barvy"), o.get("barva"), z.get("barva"), b.get("barvy"), ind.get("barva"),
                        c.get("hlavni_barva"))
        txt = repr(self._surove)                          # které barvy závisí na motivu (lista, akcent)
        self._z_listy, self._z_akcentu = "lista" in txt, "akcent" in txt
        self.smer = _cislo(v.get("smer"), 90) % 360
        self.pruhlednost = _cislo(v.get("pruhlednost"), 1, 0, 1)
        self.obrys = _cislo(o.get("sirka"), 0, 0, 20)
        self.zare = str(z.get("druh") or "zadna")
        self.zare_polomer = _cislo(z.get("polomer"), 4, 0, 60)
        pos = z.get("posun") if isinstance(z.get("posun"), (list, tuple)) and len(z.get("posun")) == 2 else (1, 1)
        self.zare_posun = (_cislo(pos[0], 1, -40, 40), _cislo(pos[1], 1, -40, 40))
        self.zare_sila = _cislo(z.get("sila"), 0.8, 0, 1)
        self.pozadi = str(b.get("druh") or "lista")
        self.zaobleni = _cislo(b.get("zaobleni"), 6, 0, 200)
        self.okraj = _cislo(b.get("okraj"), 10, 0, 400)
        self.pres_celou = bool(b.get("pres_celou"))
        self.animace = str(a.get("druh") or "zadna")
        self.rychlost = _cislo(a.get("rychlost"), 1, 0.05, 10)
        self.jen_aktivni = bool(a.get("jen_aktivni"))
        self.pixelovat = int(_cislo(a.get("pixelovat"), 0, 0, 16))
        self._vyres_barvy(*self._posl, vynut=True)        # naposledy použité okolnosti (motiv, aktivita)

    def _vyres_barvy(self, aktivni, popredi=None, vynut=False):
        """Barvy stylu jako QColor; "lista" = `popredi`, jinak barva textu lišty aktivního /
        neaktivního okna z motivu KDE."""
        if self._z_listy:
            popredi = QColor(popredi) if popredi is not None else popredi_listy(aktivni)
        klic = (popredi.rgba() if self._z_listy else None, akcent().rgba() if self._z_akcentu else None,
                self._svetla)
        self._posl = (aktivni, popredi)
        if klic == self._vyreseno and not vynut:
            return
        if self._vyreseno is not None and klic != self._vyreseno:
            self._vrstvy.clear()                          # vrstvy mají barvy zapečené (lista i akcent)
        self._vyreseno = klic
        vb, ob, zb, bb, ib, hb = self._surove
        self.barvy = _barvy(vb, _VYCHOZI["vypln"]["barvy"], aktivni, popredi)
        if self._svetla and self.vypln in ("barva", "prechod", "kov", "vzor", "plamen"):
            self.barvy = [_na_svetle(c) for c in self.barvy]
        self.obrys_barva = barva(ob if isinstance(ob, str) else "#000000", "#000000", aktivni, popredi)
        self.zare_barva = barva(zb if isinstance(zb, str) else "#000000", "#000000", aktivni, popredi)
        self.pozadi_barvy = _barvy(bb, _VYCHOZI["pozadi"]["barvy"], aktivni, popredi)
        # indikátor a hlavní úsek: prázdná barva = první barva výplně (hlavní úsek bez vlastní barvy = None)
        self.ind_barva = (barva(ib, "#000000", aktivni, popredi) if isinstance(ib, str) and ib
                          else QColor(self.barvy[0]))
        self.hlavni_barva = (barva(hb, "#000000", aktivni, popredi) if isinstance(hb, str) and hb else None)
        if isinstance(ib, str) and ib.lower() == "akcent":
            self.ind_barva = _citelny(self.ind_barva, self._svetla)
        if isinstance(hb, str) and hb.lower() == "akcent":
            self.hlavni_barva = _citelny(self.hlavni_barva, self._svetla)

    @property
    def animuje(self):
        """Mění se obraz v čase? (jinak stačí kreslit při změně textu, stylu nebo lišty)"""
        return (self.animace != "zadna" or self.vypln == "plamen" or self.pozadi == "plamen"
                or self.indikator in ("krouzek", "tecky") or (self.indikator == "tecka" and self.ind_pulz))

    def _text_spojity(self):
        """Mění se text (výplň, záře, poloha, krytí) v čase plynule, tedy každý snímek?"""
        anim = self.animace
        return (self.vypln == "plamen" or self.pozadi == "plamen" or (self.vypln == "neon" and anim != "zadna")
                or anim in ("vlna", "duha", "pulz", "plamen", "prosvit", "dech")
                or (anim == "tok" and self.vypln in ("barva", "prechod"))
                or (anim == "posun" and self._posl_posun is not False))      # posun jen u textu, který se nevejde

    @property
    def ikona_spojita(self):
        """Hýbe se ikona stavu plynule (kroužek, tečky, tečka s pulzem)?"""
        return self.indikator in ("krouzek", "tecky") or (self.indikator == "tecka" and self.ind_pulz)

    def faze(self, t, aktivni=True):
        """Fáze obrazu v čase t → (klíč textu, klíč ikony, za kolik s se klíč nejdřív změní). Stejné klíče
        = při stejném textu, stylu, rozměru a liště stejný obraz (znovu kreslit netřeba). Plynulá animace
        má klíčem čas a 0 s do změny; diskrétní kroky a klidové úseky (glitch mezi záchvaty a po
        slotech, psaní po znacích a blikání kurzoru, trpyt mimo přejezd lesku, posun textu, který se
        vejde, statická ikona, hýbající se ikona po krocích IKONA_KROK_U) klíč, který se mění jen
        skokem, a čas do příští změny (math.inf = nikdy).
        Psaní a posun berou počet znaků a přetečení z posledního kreslení (neznámé = plynule)."""
        if self.jen_aktivni and not aktivni:
            return (0,), (0,), math.inf                   # kreslí se t = 0
        u, anim = t * self.rychlost, self.animace
        if self._text_spojity():
            kt, zt = ("t", t), 0.0
        elif anim == "glitch":
            k, du = _glitch_faze(u)
            kt, zt = ("glitch", k), du / self.rychlost
        elif anim == "psani" and self._posl_znaku:
            vidi, kurzor, du = _psani(u, self._posl_znaku)
            kt, zt = ("psani", vidi, kurzor), du / self.rychlost
        elif anim == "psani" and self._posl_znaku is None:
            kt, zt = ("t", t), 0.0
        elif anim == "trpyt":
            pr = (u * 0.38) % 1.0
            if round(230 * math.sin(math.pi * pr) ** 2) > 2:          # lesk je vidět (_skladej)
                kt, zt = ("t", t), 0.0
            else:
                p0 = _TRPYT_KLID
                kt, zt = ("trpyt",), ((p0 - pr) if pr < p0 else (1.0 - pr + p0)) / 0.38 / self.rychlost
        else:
            kt, zt = (0,), math.inf
        if self.ikona_spojita:
            n = _krok_ikony(u)
            ki, zi = ("ikona", n), max(1e-4, ((n + 1) * IKONA_KROK_U - u) / self.rychlost)
        else:
            ki, zi = (0,), math.inf
        return kt, ki, max(0.0, min(zt, zi))

    # písmo a rozvržení -----------------------------------------------------------
    def _pismo(self, vyska):
        f = QFont(self.rodina) if self.rodina else QFont(pismo_listy())
        if self.velikost_pt > 0:
            f.setPointSizeF(self.velikost_pt)
        else:
            f.setPixelSize(max(6, round(vyska * VYSKA_PISMA)))
        if self.vaha:
            f.setWeight(QFont.Weight(self.vaha))
        if self.kurziva:
            f.setItalic(True)
        if self.rozestup:
            f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, self.rozestup)
        return f

    def _pismo_hlavni(self, f):
        """Písmo hlavního úseku členění (vlastní váha, jinak stejné)."""
        if not self.cleneni or not self.hlavni_vaha or self.hlavni_vaha == self.vaha:
            return f
        g = QFont(f)
        g.setWeight(QFont.Weight(self.hlavni_vaha))
        return g

    def _alfa(self, cls):
        """Krytí třídy členění v masce (0 hlavní = plné, 1 vedlejší, 2 oddělovač)."""
        if not self.cleneni or cls == 0:
            return 255
        return round(255 * (self.vedl_pruhl if cls == 1 else self.odd_pruhl))

    def _rozdel(self, text):
        """[(úsek, třída)]: první úsek je hlavní (0), další vedlejší (1), oddělovače (2).
        Bez členění celý text hlavní."""
        if not self.cleneni:
            return [(text, 0)]
        out, prvni = [], True
        for i, kus in enumerate(_ODDELOVAC.split(text)):
            if i % 2:
                out.append((kus, 2))
            elif kus:
                out.append((kus, 0 if prvni else 1))
                prvni = False
        return out or [(text, 0)]

    def _bod(self, vyska, dpr):
        """Velikost tečky pixelového písma v logických px, zarovnaná na pixely zařízení."""
        if self.velikost_pt > 0:
            logicky = max(1, round(self.velikost_pt * 96 / 72 / 7))
        else:
            logicky = max(1, round(vyska / ODSTUP_RADKU))
        return max(1, round(logicky * dpr)) / dpr

    def _rozvrh(self, text, vyska, dpr, useky=None):
        """Rozvržení textu; `useky` = [(úsek, třída)] (zkrácený text si třídy nese z původního)."""
        bod = self._bod(vyska, dpr) if self.pixel else 0.0
        klic = (text, round(vyska, 2), bod, tuple(useky) if useky else None)
        r = self._rozvrhy.vem(klic)
        if r is None:
            self._citac += 1
            useky = useky or self._rozdel(text)
            r = self._rozvrh_pixel(text, vyska, bod, useky) if self.pixel else self._rozvrh_pismo(text, vyska, useky)
            r.id = self._citac
            self._rozvrhy.dej(klic, r)
        return r

    def _rozvrh_pismo(self, text, vyska, useky):
        f = self._pismo(vyska)
        fonty = {0: self._pismo_hlavni(f), 1: f, 2: f}
        znaky, skup, x0 = [], {}, 0.0
        for kus, cls in useky:
            fnt = fonty[cls]
            fm = QFontMetricsF(fnt)
            pred = ""
            for g in _grafemy(kus):
                x = x0 + (fm.horizontalAdvance(pred) if pred else 0.0)
                c = QPainterPath()
                c.addText(0, 0, fnt, g)
                obraz = c.isEmpty() and not g.isspace()
                znaky.append(_Znak(x, fm.horizontalAdvance(g), c, obraz, g, cls))
                if not c.isEmpty():
                    skup.setdefault(cls, QPainterPath()).addPath(c.translated(x, 0))
                pred += g
            x0 += fm.horizontalAdvance(kus)
        cesta = QPainterPath()
        for s in skup.values():
            cesta.addPath(s)
        fmf = QFontMetricsF(f)
        vyska_verz = fmf.capHeight() or fmf.ascent() * 0.7
        return _Rozvrh(text, znaky, cesta, x0, vyska_verz, fmf.descent(), f, 0.0, 0,
                       skup if self.cleneni else None)

    def _rozvrh_pixel(self, text, vyska, bod, useky):
        znaky, x, skup = [], 0.0, {}
        mezera = max(-1, round(self.rozestup / bod)) if self.rozestup else 0
        nahradni = None
        for kus, cls in useky:
            for g in _grafemy(kus):
                gl = _pixel_glyf(g, self.tucne, self.kurziva)
                if gl is not None:
                    c = _cesta_bodu(gl[0], bod)
                    sirka = (gl[1] + 1 + mezera) * bod
                    obraz = False
                else:                                     # neznámý znak: z běžného písma
                    if nahradni is None:
                        nahradni = QFont(pismo_listy())
                        nahradni.setPixelSize(max(6, round(10 * bod)))
                    c = QPainterPath()
                    c.addText(0, 0, nahradni, g)
                    sirka = QFontMetricsF(nahradni).horizontalAdvance(g) + (1 + mezera) * bod
                    obraz = c.isEmpty() and not g.isspace()
                znaky.append(_Znak(x, sirka, c, obraz, g, cls))
                if not c.isEmpty():
                    skup.setdefault(cls, QPainterPath()).addPath(c.translated(x, 0))
                x += sirka
        cesta = QPainterPath()
        for s in skup.values():
            cesta.addPath(s)
        sirka = max(0.0, x - (1 + mezera) * bod) if znaky else 0.0
        return _Rozvrh(text, znaky, cesta, sirka, 7 * bod, 2 * bod, nahradni, bod, 0,
                       skup if self.cleneni else None)

    def _zkraceny(self, text, vyska, dpr, misto):
        """Rozvržení textu zkráceného elipsou uprostřed, aby se vešel do `misto` (měří se skutečné
        rozvržení, tedy i s váhami členění). Třídy úseků se berou z původního textu po znacích, takže
        hlavní / vedlejší úsek a oddělovače po zkrácení sedí; výsledek je v cache (bez hledání každý snímek)."""
        klic = (text, round(vyska, 2), round(dpr, 3), round(misto, 1))
        r = self._zkracene.vem(klic)
        if r is not None:
            return r
        g, tridy = [], []
        for kus, cls in self._rozdel(text):
            for z in _grafemy(kus):
                g.append(z)
                tridy.append(cls)

        def sestav(k):
            hl, ocas = (k + 1) // 2, k // 2
            idx = list(range(hl)) + [None] + list(range(len(g) - ocas, len(g)))
            useky = []
            for i in idx:
                z, c = ("…", tridy[hl - 1] if hl else (tridy[len(g) - ocas] if ocas else 0)) if i is None \
                    else (g[i], tridy[i])
                if useky and useky[-1][1] == c:
                    useky[-1] = (useky[-1][0] + z, c)
                else:
                    useky.append((z, c))
            return "".join(u for u, _ in useky), useky
        lo, hi = 0, len(g)
        txt, useky = sestav(0)
        nejlepsi = self._rozvrh(txt, vyska, dpr, useky)
        while lo <= hi:                                   # nejvíc ponechaných znaků, které se vejdou
            k = (lo + hi) // 2
            txt, useky = sestav(k)
            r = self._rozvrh(txt, vyska, dpr, useky)
            if r.sirka <= misto:
                nejlepsi, lo = r, k + 1
            else:
                hi = k - 1
        return self._zkracene.dej(klic, nejlepsi)

    def _text(self, text):
        return text.upper() if self.verzalky else text

    def _okraje(self):
        """Prostor kolem textu na obrys a záři (px)."""
        navic = self.obrys
        if self.zare != "zadna":
            navic = max(navic, self.zare_polomer * 0.5 + max(abs(self.zare_posun[0]), 0))
        return navic

    def velikost(self, text, vyska_listy, dpr=1.0):
        """Potřebná šířka obsahu (text + okraj z pozadí + místo na obrys a záři) a výška lišty."""
        r = self._rozvrh(self._text(text), float(vyska_listy), dpr)
        return (math.ceil(r.sirka + self._ind_w(r.verzalky) + 2 * self.okraj + 2 * self._okraje()),
                int(round(vyska_listy)))

    def _ind_w(self, verz):
        """Místo vektorové ikony stavu (px): průměr = výška verzálek, mezera k textu; bez ikony 0.
        Mezera počítá s přesahem ikony (pulzující kroužek, tečky) a s tím, o kolik text viditelně
        rozšíří obrys, záře a neonová trubice (_presah_textu), takže se ikona textu nedotkne v žádném
        stavu ani čase. Nezávisí na animaci, barvách, síle záře ani posunu (ty mění reakce stavu):
        šířka obsahu a poloha textu jsou ve všech stavech stejné."""
        if self.indikator == "zadny":
            return 0.0
        return verz + max(3.0, verz * 0.45) + verz * IND_PRESAH + self._presah_textu(verz)

    def _presah_textu(self, verz):
        """Kolik px text viditelně přesahuje své písmo směrem k ikoně: obrys, čtvrtina poloměru záře,
        u neonu jeho trubice (silná aditivní záře kolem písmen) a u plamenné výplně jazyky plamenů."""
        e = self.obrys
        if self.zare == "zare":
            e += 0.25 * self.zare_polomer
        if self.vypln == "neon":
            e += 0.6 * max(3.0, verz * 0.7)
        elif self.vypln == "plamen":
            e += 0.15 * verz
        return e

    # hlavní kreslení ---------------------------------------------------------------
    def kresli(self, painter, rect, text, t, aktivni=True, lista=None, popredi=None, ikona=True):
        """Nakreslí titulek do `rect` (logické souřadnice painteru) v čase t (s). lista = barva
        lišty pod textem (None = barva_listy(aktivni)), popredi = čím nahradit barvu "lista"
        ve stylu (None = popredi_listy(aktivni)). ikona=False: všechno kromě ikony stavu (podklad,
        ikonu pak dokreslí kresli_ikonu)."""
        rect = QRectF(rect)
        self._ikona = None
        if rect.width() < 1 or rect.height() < 1:
            return
        if self.jen_aktivni and not aktivni:
            t = 0.0
        self._vyres_barvy(bool(aktivni), popredi)
        if lista is None and self.pozadi != "zadne":
            lista = barva_listy(aktivni)
        pod = (self.pozadi_barvy[0] if self.pozadi in ("barva", "pilulka", "prechod")
               else (QColor(0, 10, 0) if self.pozadi == "plamen" else (lista or barva_listy(aktivni))))
        svetla = _jas(pod) > 0.6 and pod.alpha() > 100         # pod textem je světlo (barva lišty nebo pozadí)
        if svetla != self._svetla:
            self._svetla = svetla
            self._vrstvy.clear()                               # stín „halo“ a ztmavené barvy jsou ve vrstvách
            self._vyres_barvy(bool(aktivni), popredi)
        painter.save()
        try:
            n = self.pixelovat
            if n > 1:
                sw, sh = max(1, math.ceil(rect.width() / n)), max(1, math.ceil(rect.height() / n))
                img = _obraz(sw, sh)
                q = QPainter(img)
                q.scale(sw / rect.width(), sh / rect.height())
                q.translate(-rect.x(), -rect.y())
                self._kresli(q, rect, text, t, lista, sw / rect.width())
                q.end()
                painter.setRenderHint(_HLADKE, False)
                painter.drawImage(rect, img)
                self._ikona = None                        # ikona je v pixelovaném obraze, samostatně ne
            else:
                self._kresli(painter, rect, text, t, lista, _dpr(painter), ikona)
        finally:
            painter.restore()

    def kresli_ikonu(self, painter, rect, t, aktivni=True):
        """Jen ikona stavu v čase t, tam, kde ji posledně umístilo kresli() do stejného `rect` (podklad
        bez ikony je už nakreslený; barvy z posledního kresli). → nakresleno? (False = nejde, kresli celé)"""
        ik = self._ikona
        rect = QRectF(rect)
        if ik is None or ik[0] != (rect.x(), rect.y(), rect.width(), rect.height()):
            return False
        if self.jen_aktivni and not aktivni:
            t = 0.0
        painter.save()
        try:
            painter.setClipRect(rect, Qt.ClipOperation.IntersectClip)
            self._indikator(painter, ik[1], rect, ik[2], t, _dpr(painter))
        finally:
            painter.restore()
        return True

    def oblast_ikony(self, rect):
        """Obdélník (logické souřadnice), do kterého se ikona stavu z posledního kresli() do `rect` vejde
        v každém čase (i s pulzujícím kroužkem a vyhlazením), oříznutý na rect; None = ikona není
        samostatně (pixelovat, pulz celku, jiný rect)."""
        ik = self._ikona
        rect = QRectF(rect)
        if ik is None or ik[0] != (rect.x(), rect.y(), rect.width(), rect.height()):
            return None
        s = ik[2]
        r = s * (0.5 + IND_PRESAH) + 2.0
        cx, cy = ik[1] + s / 2, rect.center().y()
        return QRectF(cx - r, cy - r, 2 * r, 2 * r).intersected(rect)

    def _kresli(self, p, rect, text, t, lista, dpr, ikona=True):
        h = rect.height()
        r = self._rozvrh(self._text(text), h, dpr)
        iw = self._ind_w(r.verzalky)                     # místo ikony stavu (0 = bez ikony)
        okraj = min(self.okraj, max(0.0, rect.width() / 2 - 4))
        misto = rect.width() - 2 * okraj - iw
        posun = self.animace == "posun" and r.sirka > misto
        if not posun and r.sirka > misto:
            r = self._zkraceny(self._text(text), h, dpr, misto)
        self._posl_posun, self._posl_znaku = posun, len(r.znaky)
        sirka = misto if posun else r.sirka
        blok = sirka + iw
        if self.pres_celou:
            box = QRectF(rect)
        else:
            bw = min(rect.width(), blok + 2 * okraj)
            box = QRectF(rect.center().x() - bw / 2, rect.y(), bw, h)
        self._pozadi(p, rect, box, r, t, lista, dpr)
        p.setClipRect(rect, Qt.ClipOperation.IntersectClip)
        zakladna = round((rect.center().y() + r.verzalky / 2) * dpr) / dpr
        vlevo = not self.ind_vpravo
        if posun:
            # běžící text: do vrstvy velikosti okénka, kraje se ztratí do průhledna
            ox = round((box.x() + okraj + (iw if vlevo else 0)) * dpr) / dpr
            oblast = QRectF(ox, rect.y(), math.floor(misto * dpr) / dpr, h)
            vrstva = _obraz(math.ceil(oblast.width() * dpr), math.ceil(h * dpr))
            q = QPainter(vrstva)
            q.scale(dpr, dpr)
            q.translate(-oblast.x(), -oblast.y())
            mezera = max(3 * h, 40.0)
            perioda = r.sirka + mezera
            pos = (t * self.rychlost * 38.0) % perioda
            pos = math.floor(pos / r.bod) * r.bod if self.pixel else round(pos * dpr) / dpr
            for k in (0, 1):
                x = round((oblast.x() - pos + k * perioda) * dpr) / dpr
                if x < oblast.right() and x + r.sirka > oblast.x():
                    self._radek(q, r, x, zakladna, rect, t, dpr)
            q.setCompositionMode(_CM.CompositionMode_DestinationOut)
            fw = min(14.0, oblast.width() * 0.08)
            for x0, x1 in ((oblast.left(), oblast.left() + fw), (oblast.right(), oblast.right() - fw)):
                g = QLinearGradient(x0, 0, x1, 0)
                g.setColorAt(0.0, QColor(0, 0, 0, 255))
                g.setColorAt(1.0, QColor(0, 0, 0, 0))
                q.fillRect(QRectF(min(x0, x1), oblast.y(), fw, h), g)
            q.end()
            p.drawImage(oblast, vrstva)
            if iw:
                xi = box.x() + okraj if vlevo else box.right() - okraj - r.verzalky
                self._ikona = ((rect.x(), rect.y(), rect.width(), rect.height()), xi, r.verzalky)
                if ikona:
                    self._indikator(p, xi, rect, r.verzalky, t, dpr)
        else:
            bx = rect.center().x() - blok / 2
            x = round((bx + (iw if vlevo else 0)) * dpr) / dpr
            k = self._meritko_pulzu(t, r)
            if k != 1.0:
                # pulz zvětšuje text i s ikonou kolem středu celku: mezera mezi nimi se nezmenší
                p.save()
                stred = QPointF(bx + blok / 2, zakladna - r.verzalky / 2)
                p.translate(stred)
                p.scale(k, k)
                p.translate(-stred)
            self._radek(p, r, x, zakladna, rect, t, dpr, meritko=False)
            if iw:
                xi = bx if vlevo else bx + sirka + iw - r.verzalky
                if k == 1.0:
                    self._ikona = ((rect.x(), rect.y(), rect.width(), rect.height()), xi, r.verzalky)
                if ikona or k != 1.0:
                    self._indikator(p, xi, rect, r.verzalky, t, dpr)
            if k != 1.0:
                p.restore()

    def _pulz(self, t):
        """Fáze animace pulz 0–1 v čase t (None = jiná animace)."""
        if self.animace != "pulz":
            return None
        return 0.5 - 0.5 * math.cos(2 * math.pi * t * self.rychlost * 0.7)

    def _meritko_pulzu(self, t, r):
        """Zvětšení textu při pulzu (pixelové písmo se nezvětšuje, jen svítí)."""
        pulz = self._pulz(t)
        return 1.0 if pulz is None or r.bod else 1.0 + 0.035 * pulz

    def _indikator(self, p, x, rect, verz, t, dpr):
        """Vektorová ikona stavu (docs/titulky.md): kulaté tahy cestami, průměr = výška verzálek,
        zarovnaná na pixely zařízení; x = levý okraj ikony."""
        s = verz
        cx = round((x + s / 2) * dpr) / dpr
        cy = round(rect.center().y() * dpr) / dpr
        col = QColor(self.ind_barva)
        u = _krok_ikony(t * self.rychlost) * IKONA_KROK_U      # fáze ikony po krocích (Kresba.faze)
        druh = self.indikator

        def tah(w):
            return max(1.0 / dpr, round(w * dpr) / dpr)

        def kolo(a):
            c = QColor(col)
            c.setAlpha(round(col.alpha() * a))
            return c
        p.save()
        p.setRenderHint(_AA, True)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(col)
        if druh == "tecka":
            rr = 0.22 * s
            if self.ind_pulz:                             # rozbíhající se a mizející kroužek
                k = u * 0.9 % 1.0
                rk = rr * (1.0 + PULZ_KROUZKU * (1.0 - (1.0 - k) ** 2))     # vejde se do místa ikony
                p.setPen(QPen(kolo(0.6 * (1.0 - k) ** 1.5), tah(s * 0.08)))
                p.setBrush(Qt.BrushStyle.NoBrush)
                p.drawEllipse(QPointF(cx, cy), rk, rk)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(col)
            p.drawEllipse(QPointF(cx, cy), rr, rr)
        elif druh == "krouzek":                           # 270° oblouk, který se otáčí
            rr = 0.44 * s
            kruh = QRectF(cx - rr, cy - rr, 2 * rr, 2 * rr)
            a0 = (u * 330.0) % 360.0
            cesta = QPainterPath()
            cesta.arcMoveTo(kruh, a0)
            cesta.arcTo(kruh, a0, 270.0)
            p.setPen(QPen(col, tah(max(1.2, s * 0.14)), Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(cesta)
        elif druh == "tecky":                             # tři tečky s vlnou (psaní)
            dr = max(0.9, s * 0.13)
            for i in range(3):
                zdvih = 0.5 - 0.5 * math.cos(2 * math.pi * u * 0.9 - i * 0.9)
                p.setBrush(kolo(0.45 + 0.55 * zdvih))
                p.drawEllipse(QPointF(cx + (i - 1) * s * 0.42, cy - zdvih * s * 0.2), dr, dr)
        elif druh in ("fajfka", "krizek", "sipka"):
            w = tah(max(1.3, s * 0.17))
            p.setPen(QPen(col, w, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            cesta = QPainterPath()
            if druh == "fajfka":
                cesta.moveTo(cx - 0.34 * s, cy + 0.02 * s)
                cesta.lineTo(cx - 0.06 * s, cy + 0.3 * s)
                cesta.lineTo(cx + 0.36 * s, cy - 0.28 * s)
            elif druh == "sipka":                         # ❯ prompt
                cesta.moveTo(cx - 0.18 * s, cy - 0.34 * s)
                cesta.lineTo(cx + 0.2 * s, cy)
                cesta.lineTo(cx - 0.18 * s, cy + 0.34 * s)
            else:
                k = 0.3 * s
                cesta.moveTo(cx - k, cy - k)
                cesta.lineTo(cx + k, cy + k)
                cesta.moveTo(cx + k, cy - k)
                cesta.lineTo(cx - k, cy + k)
            p.drawPath(cesta)
        elif druh == "mesic":
            vnejsi, vnitrni = QPainterPath(), QPainterPath()
            vnejsi.addEllipse(QPointF(cx, cy), 0.5 * s, 0.5 * s)
            vnitrni.addEllipse(QPointF(cx + 0.2 * s, cy - 0.14 * s), 0.42 * s, 0.42 * s)
            p.drawPath(vnejsi.subtracted(vnitrni))
        elif druh == "vykricnik":
            w = tah(max(1.3, s * 0.24))
            p.drawRoundedRect(QRectF(cx - w / 2, cy - 0.5 * s, w, 0.66 * s), w / 2, w / 2)
            p.drawEllipse(QPointF(cx, cy + 0.42 * s), w * 0.62, w * 0.62)
        p.restore()

    # pozadí -------------------------------------------------------------------------
    def _pozadi(self, p, rect, box, r, t, lista, dpr):
        druh = self.pozadi
        if druh == "zadne":
            return
        zakryv = QColor(lista) if lista is not None else barva_listy(True)
        zakryv.setAlpha(255)
        if self.zakryva:
            p.fillRect(rect, zakryv)                     # zakryje původní text titulku
        if druh == "lista":
            return
        p.setRenderHint(_AA, True)
        barvy = self.pozadi_barvy
        h = rect.height()
        if druh in ("barva", "prechod"):
            m = 0.0 if self.pres_celou else max(1.0, round(h * 0.1))
            tvar = box.adjusted(0, m, 0, -m)
            if druh == "barva":
                stetec = QBrush(barvy[0])
            else:
                g = QLinearGradient(tvar.left(), 0, tvar.right(), 0)
                for i, c in enumerate(barvy if len(barvy) > 1 else [barvy[0], barvy[0].lighter(160)]):
                    g.setColorAt(i / max(1, len(barvy) - 1) if len(barvy) > 1 else i, c)
                stetec = QBrush(g)
            rz = min(self.zaobleni, tvar.height() / 2, tvar.width() / 2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(stetec)
            p.drawRoundedRect(tvar, rz, rz)
        elif druh == "pilulka":
            vys = min(h - 2.0, max(r.verzalky * 2.2, h * 0.62))
            tvar = QRectF(box.x() + 1, rect.center().y() - vys / 2, box.width() - 2, vys)
            rz = min(self.zaobleni if self.zaobleni > 0 else vys / 2, vys / 2, tvar.width() / 2)
            c = barvy[0]
            hrana = barvy[1] if len(barvy) > 1 else (c.lighter(220) if _jas(c) < 0.5 else c.darker(150))
            hrana = QColor(hrana)
            if len(barvy) == 1:
                hrana.setAlpha(min(255, c.alpha()) // 3 + 20)
            p.setPen(QPen(hrana, 1.0))
            p.setBrush(c)
            p.drawRoundedRect(tvar.adjusted(0.5, 0.5, -0.5, -0.5), rz, rz)
        elif druh == "sklo":
            # matné sklo: tón podle jasu lišty, nahoře slabý světlý přechod, okraj s nízkým krytím
            vys = min(h - 2.0, max(r.verzalky * 2.2, h * 0.7))
            tvar = QRectF(box.x() + 0.5, rect.center().y() - vys / 2, box.width() - 1, vys)
            rz = min(self.zaobleni if self.zaobleni > 0 else vys / 2, vys / 2, tvar.width() / 2)
            tmavo = _jas(zakryv) < 0.5
            ton = QColor(255, 255, 255, 30) if tmavo else QColor(0, 0, 0, 22)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(ton)
            p.drawRoundedRect(tvar, rz, rz)
            g = QLinearGradient(0, tvar.top(), 0, tvar.bottom())
            g.setColorAt(0.0, QColor(255, 255, 255, 40 if tmavo else 70))
            g.setColorAt(0.6, QColor(255, 255, 255, 0))
            p.setBrush(QBrush(g))
            p.drawRoundedRect(tvar, rz, rz)
            p.setPen(QPen(QColor(255, 255, 255, 36 if tmavo else 60), 1.0))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(tvar.adjusted(0.5, 0.5, -0.5, -0.5), rz, rz)
        elif druh == "plamen":
            self._ohen_pozadi(p, box, t, dpr)

    def _ohen_pozadi(self, p, box, t, dpr):
        q = min(1.0, dpr)
        w, h = max(1, math.ceil(box.width() * q)), max(1, math.ceil(box.height() * q))
        klic = ("ohen_poz", w, h)
        maska = self._vrstvy.vem(klic)
        if maska is None:
            maska = _obraz(w, h)
            m = QPainter(maska)
            g = QLinearGradient(0, h, 0, 0)
            g.setColorAt(0.0, QColor(0, 0, 0))
            g.setColorAt(0.25, QColor(70, 70, 70))
            g.setColorAt(0.8, QColor(255, 255, 255))
            m.fillRect(maska.rect(), g)
            m.end()
            self._vrstvy.dej(klic, maska)
        barvy = self.pozadi_barvy if len(self.pozadi_barvy) >= 2 else None
        img = _obarvi(_ohen(maska, self._cas_ohne(t) * 0.8, q, box.height()), _paleta_ohne(barvy))
        p.setRenderHint(_HLADKE, True)
        p.drawImage(QRectF(box.x(), box.y(), w / q, h / q), img)

    def _cas_ohne(self, t):
        return t * (2.4 * self.rychlost if self.animace == "plamen" else 1.0)

    # řádek textu -----------------------------------------------------------------------
    # Každý stav textu (rozvržení + záměny znaků glitche) se rastruje jednou do vrstev
    # v pixelech zařízení: maska, obrys, záře, statická výplň a z nich složený snímek F.
    # Za snímek se pak jen skládají obrázky: dynamická výplň (duha, oheň, neon) = maska
    # SourceIn štětec, lesk a pulz = překryv maskou, vlna = svislé řezy F po znacích,
    # psaní = levá část F + kurzor, posun = F na jiném místě, glitch = barevné kopie a řezy F.

    def _stav(self, r, t, h):
        """Stav textu v čase t → (klíč, cesta, posuny znaků, viditelných znaků, kurzor, glitch)."""
        anim, u = self.animace, t * self.rychlost
        posuny, vidi, kurzor, glitch = None, None, False, None
        n = len(r.znaky)
        klic = (r.id,)
        if anim == "vlna" and n:
            amp = r.verzalky * 0.24
            posuny = []
            for i in range(n):
                dy = -amp * math.sin(2 * math.pi * u * 0.9 - i * 0.55)
                posuny.append(round(dy / r.bod) * r.bod if r.bod else dy)
        elif anim == "psani" and n:
            vidi, kurzor, _ = _psani(u, n)
        elif anim == "glitch":
            glitch = _glitch(u)
            if glitch and n and glitch["zamena"] is not None:
                i = min(n - 1, int(glitch["zamena"][0] * n))
                if not r.znaky[i].text.isspace() and not r.znaky[i].obraz:
                    znak = GLITCH_ZNAKY[int(glitch["zamena"][1] * len(GLITCH_ZNAKY))]
                    klic = (r.id, i, znak)
                    r = self._rozvrh_zamena(r, i, znak)
        return klic, r, posuny, vidi, kurzor, glitch

    def _rozvrh_zamena(self, r, i, znak):
        """Kopie rozvržení se znakem i nahrazeným `znak`em (glitch). Třídy členění zůstávají (váha i krytí
        úseků se na pár snímků neztratí): cesta i skupiny se staví znovu po třídách."""
        cesta, skup = QPainterPath(), {}
        cesta.setFillRule(Qt.FillRule.WindingFill)
        for j, z in enumerate(r.znaky):
            c = self._nahradni_cesta(znak, r) if j == i else z.cesta
            if not c.isEmpty():
                cesta.addPath(c.translated(z.x, 0))
                skup.setdefault(z.cls, QPainterPath()).addPath(c.translated(z.x, 0))
        return _Rozvrh(r.text, r.znaky, cesta, r.sirka, r.verzalky, r.spod, r.pismo, r.bod, r.id,
                       skup if r.skupiny else None)

    def _nahradni_cesta(self, znak, r):
        if r.bod:
            gl = _pixel_glyf(znak, self.tucne, self.kurziva)
            return _cesta_bodu(gl[0], r.bod) if gl else QPainterPath()
        c = QPainterPath()
        c.addText(0, 0, r.pismo, znak)
        return c

    def _presah(self, r, h):
        """Kolik px kolem textu potřebují vrstvy (záře, obrys, plameny, svit pulzu)."""
        m = max(4.0, self.obrys * 2 + 2)
        if self.zare != "zadna":
            m = max(m, self.zare_polomer * 2 + max(abs(self.zare_posun[0]), abs(self.zare_posun[1])) + 2)
        if self.vypln == "neon":
            m = max(m, 2 * max(3.0, r.verzalky * 0.6) + 2)
        if self.vypln == "plamen" or self.animace == "plamen":
            m = max(m, h * 0.3)
        if self.animace == "pulz":
            m = max(m, 2 * max(2.0, r.verzalky * 0.35) + 2)
        return m

    def _radek(self, p, r, x, zakladna, rect, t, dpr, meritko=True):
        """Celý text s efekty; (x, zakladna) = začátek účaří v logických souřadnicích. meritko=False:
        zvětšení při pulzu dělá volající (celek s ikonou)."""
        h = rect.height()
        klic, r, posuny, vidi, kurzor, glitch = self._stav(r, t, h)
        cesta = r.cesta
        m = math.ceil(self._presah(r, h) * dpr) / dpr
        obl = QRectF(-m, rect.top() - zakladna, r.sirka + 2 * m, h)    # vrstvy v lokálních souřadnicích
        u = t * self.rychlost
        pulz = self._pulz(t)
        f = self._snimek_textu(r, klic, cesta, obl, t, dpr, pulz)
        cil = QRectF(x + obl.x(), zakladna + obl.y(), f.width() / dpr, f.height() / dpr)
        p.save()
        p.setRenderHint(_HLADKE, True)
        if self.animace == "dech":
            p.setOpacity(0.62 + 0.38 * (0.5 - 0.5 * math.cos(2 * math.pi * u * 0.35)))
        if pulz is not None and not r.bod and meritko:
            k = 1.0 + 0.035 * pulz
            stred = QPointF(x + r.sirka / 2, zakladna - r.verzalky / 2)
            p.translate(stred)
            p.scale(k, k)
            p.translate(-stred)
        if glitch is not None:
            self._kresli_glitch(p, f, cil, glitch, dpr)
        elif posuny is not None:
            hrany = [0] + [round((z.x - obl.x()) * dpr) for z in r.znaky[1:]] + [f.width()]
            for i, dy in enumerate(posuny):
                a, b = hrany[i], max(hrany[i], hrany[i + 1])
                if b > a:
                    p.drawImage(QRectF(cil.x() + a / dpr, cil.y() + dy, (b - a) / dpr, cil.height()), f,
                                QRectF(a, 0, b - a, f.height()))
        elif vidi is not None:
            if vidi > 0:
                b = f.width() if vidi >= len(r.znaky) else round((r.znaky[vidi].x - obl.x()) * dpr)
                p.drawImage(QRectF(cil.x(), cil.y(), b / dpr, cil.height()), f, QRectF(0, 0, b, f.height()))
            if kurzor:
                kx = r.znaky[vidi].x if vidi < len(r.znaky) else r.sirka + (r.bod or 1.5)
                kx = round(kx * dpr) / dpr
                sirka = 3 * r.bod if r.bod else max(2.0, round(r.verzalky * 0.55 * dpr) / dpr)   # blokový kurzor
                kc = QPainterPath()
                kc.addRect(QRectF(0, -r.verzalky, sirka, r.verzalky))
                ko = QRectF(-m, obl.y(), sirka + 2 * m, h)
                kf = self._snimek_textu(None, ("kurzor", round(sirka, 3), round(r.verzalky, 3)), kc, ko, t, dpr, pulz)
                p.drawImage(QRectF(x + kx + ko.x(), zakladna + ko.y(), kf.width() / dpr, kf.height() / dpr), kf)
        else:
            p.drawImage(cil, f)
        p.setOpacity(1.0)
        p.restore()

    def _kresli_glitch(self, p, f, cil, gl, dpr):
        """Glitch: barevně posunuté kopie snímku a vodorovně posunuté pásy."""
        dx = gl["rgb"] * cil.height()
        base = p.opacity()
        for barva_, posun in ((QColor(255, 0, 64), -dx), (QColor(0, 230, 255), dx)):
            kopie = f.copy()
            k = QPainter(kopie)
            k.setCompositionMode(_CM.CompositionMode_SourceIn)
            k.fillRect(kopie.rect(), barva_)
            k.end()
            p.setOpacity(p.opacity() * 0.7)
            p.drawImage(cil.translated(posun, 0), kopie)
            p.setOpacity(base)
        p.setOpacity(base)
        vys = f.height()
        radky = [0] * vys                                  # posun každého řádku pixelů
        for y0, v, off in gl["pasy"]:
            for y in range(int(y0 * vys), min(vys, int((y0 + v) * vys) + 1)):
                radky[y] = round(off * cil.height() * dpr)
        y = 0
        while y < vys:
            k = y
            while k < vys and radky[k] == radky[y]:
                k += 1
            p.drawImage(QRectF(cil.x() + radky[y] / dpr, cil.y() + y / dpr, cil.width(), (k - y) / dpr), f,
                        QRectF(0, y, f.width(), k - y))
            y = k

    # vrstvy ---------------------------------------------------------------------------
    def _platno(self, obl, dpr, img=None):
        """(obraz, painter) pro oblast obl v lokálních souřadnicích textu, pixely zařízení."""
        if img is None:
            img = _obraz(math.ceil(obl.width() * dpr - 1e-6), math.ceil(obl.height() * dpr - 1e-6))
        q = QPainter(img)
        q.scale(dpr, dpr)
        q.translate(-obl.x(), -obl.y())
        return img, q

    def _vrstva(self, druh, zaklad, tvorba):
        k = (druh,) + zaklad
        img = self._vrstvy.vem(k)
        if img is None:
            img = self._vrstvy.dej(k, tvorba())
        return img

    def _snimek_textu(self, r, klic, cesta, obl, t, dpr, pulz):
        """Složený obraz textu (záře, plameny, obrys, výplň, lesk, emoji) pro oblast obl."""
        anim = self.animace
        zaklad = (klic, round(dpr, 4), round(obl.x(), 3), round(obl.y(), 3), round(obl.width(), 3),
                  round(obl.height(), 3))
        neon_blik = self.vypln == "neon" and anim != "zadna"
        dyn_vypln = (self.vypln in ("plamen",) or neon_blik or anim == "duha"
                     or (anim == "tok" and self.vypln in ("barva", "prechod")))
        dynamicky = dyn_vypln or anim in ("trpyt", "pulz", "plamen", "prosvit")
        if not dynamicky:
            return self._vrstva("F", zaklad, lambda: self._skladej(r, cesta, obl, zaklad, t, dpr, None))
        return self._skladej(r, cesta, obl, zaklad, t, dpr, pulz)

    def _maska(self, cesta, obl, zaklad, dpr, r=None, tridy=None):
        """Maska textu (alfa = krytí). Při členění se každá třída kreslí s vlastním krytím;
        tridy = jen některé třídy (hlavní úsek zvlášť), r = rozvržení, jehož cesta je `cesta`."""
        def tvorba():
            img, q = self._platno(obl, dpr)
            q.setRenderHint(_AA, not self.pixel)
            if r is not None and r.skupiny:
                for cls, c in r.skupiny.items():
                    if tridy is None or cls in tridy:
                        q.fillPath(c, QColor(255, 255, 255, self._alfa(cls)))
            elif tridy is None or 0 in tridy:
                q.fillPath(cesta, QColor(255, 255, 255))
            q.end()
            return img
        return self._vrstva("maska" if tridy is None else f"maska{tuple(tridy)}", zaklad, tvorba)

    def _barevna(self, maska, barva_, polomer, dpr):
        """Maska obarvená barvou a rozmazaná (polomer v logických px)."""
        img = maska.copy()
        q = QPainter(img)
        q.setCompositionMode(_CM.CompositionMode_SourceIn)
        q.fillRect(img.rect(), barva_)
        q.end()
        return rozmaz(img, polomer * dpr) if polomer >= 0.6 else img

    def _zare_tuba(self, cesta, obl, barva_, polomer, tah, dpr):
        """Záře neonu: písmena ztlustlá tahem `tah` (víc „světla“ než tenká písmena), rozmazaná."""
        img, q = self._platno(obl, dpr)
        q.setRenderHint(_AA, True)
        q.fillPath(cesta, barva_)
        pero = QPen(barva_, max(0.5, tah))
        pero.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
        q.strokePath(cesta, pero)
        q.end()
        return rozmaz(img, polomer * dpr)

    def _vyplnena(self, maska, obl, dpr, stetec, odlesk=None):
        """Maska vyplněná štětcem (v lokálních souřadnicích) + volitelné odlesky (SourceAtop)."""
        img, q = self._platno(obl, dpr, maska.copy())
        q.setCompositionMode(_CM.CompositionMode_SourceIn)
        q.fillRect(obl, stetec)
        q.setCompositionMode(_CM.CompositionMode_SourceAtop)
        for st in odlesk or ():
            q.fillRect(obl, st)
        q.end()
        return img

    def _halo(self, barvy):
        """Má se pod text dát jemný tmavý stín? Ano na světlé liště při světlé výplni bez vlastního obrysu."""
        if not self._svetla or self.obrys > 0 or self.vypln in ("neon", "vzor"):
            return False
        return sum(_jas(c) for c in barvy) / len(barvy) > 0.72

    def _skladej(self, r, cesta, obl, zaklad, t, dpr, pulz):
        anim, u = self.animace, t * self.rychlost
        pixel = self.pixel
        verz = r.verzalky if r is not None else -cesta.boundingRect().top()
        sirka = r.sirka if r is not None else cesta.boundingRect().width()
        spod = r.spod if r is not None else 0.0
        bod = r.bod if r is not None else (self._bod(obl.height(), dpr) if pixel else 0.0)
        bb = QRectF(0, -verz, max(1.0, sirka), verz + spod * 0.6)
        rr = r if (r is not None and cesta is r.cesta) else None      # cesta bez glitche = rozvržení
        maska = self._maska(cesta, obl, zaklad, dpr, rr)
        # hlavní úsek s vlastní barvou: výplň bez něj, jeho výplň zvlášť (maska_h)
        maska_h = self._maska(cesta, obl, zaklad, dpr, rr, (0,)) if (self.hlavni_barva is not None and rr is not None
                                                                     and rr.skupiny) else None
        vyp_m = self._maska(cesta, obl, zaklad, dpr, rr, (1, 2)) if maska_h is not None else maska
        barvy = self.barvy
        if anim == "duha" and self.vypln not in ("duha", "plamen"):
            barvy = [_otoc_odstin(c, u * 60.0) for c in barvy]
        blik = _neon_blik(u) if self.vypln == "neon" and anim != "zadna" else 1.0
        f = _obraz(maska.width(), maska.height())
        q = QPainter(f)
        q.setRenderHint(_HLADKE, True)

        if self._halo(barvy):
            # světlá lišta a světlá (pastelová, zlatá, ohnivá) výplň: jemný tmavý stín pod písmeny místo
            # tvrdého obrysu, ať je text čitelný
            vr = self._vrstva("halo", zaklad, lambda: self._barevna(maska, QColor(30, 22, 40), 1.3, dpr))
            q.setOpacity(0.6)
            q.drawImage(QPointF(0, round(0.6 * dpr)), vr)
            q.setOpacity(1.0)

        # záře / stín / rozestup
        if self.zare == "rozestup" and self.zare_sila > 0:
            # chromatický rozestup: dvě obarvené kopie masky (barva zare −posun, doplňková +posun) pod
            # výplní; podpixelový posun vyhladí SmoothPixmapTransform, takže 0,75 px je jemný lem
            px, py = self.zare_posun
            if pixel and bod:
                px, py = (math.copysign(max(1, round(abs(v) / bod)) * bod, v) if v else 0.0 for v in (px, py))
            dop = _otoc_odstin(self.zare_barva, 180.0)
            sila = self.zare_sila * (0.65 + 0.35 * pulz if pulz is not None else 1.0)
            q.setOpacity(min(1.0, sila))
            for i, (c, znam) in enumerate(((self.zare_barva, -1), (dop, 1))):
                vr = self._vrstva(("rozestup", i, c.rgba()), zaklad,
                                  lambda c=c: self._barevna(maska, c, self.zare_polomer, dpr))
                q.drawImage(QPointF(znam * px * dpr, znam * py * dpr), vr)
        elif (self.zare in ("stin", "zare") and self.zare_sila > 0
              and not (self._svetla and self.zare == "stin" and _jas(self.zare_barva) < 0.3)):   # tmavý stín na světlé jen kalí
            dx, dy = self.zare_posun if self.zare == "stin" else (0.0, 0.0)
            if pixel and self.zare == "stin" and bod:
                dx, dy = (math.copysign(max(1, round(abs(v) / bod)) * bod, v) if v else 0.0 for v in (dx, dy))
            sila = self.zare_sila * blik * (0.65 + 0.35 * pulz if pulz is not None else 1.0)
            vr = self._vrstva("zare", zaklad, lambda: self._barevna(maska, self.zare_barva, self.zare_polomer, dpr))
            q.setOpacity(min(1.0, sila))
            q.drawImage(QPointF(round(dx * dpr), round(dy * dpr)), vr)
        elif pulz is not None and pulz > 0.01:            # pulz bez záře: dýchající svit barvou výplně
            c = barvy[0]
            vr = self._vrstva(("svit", c.rgba()), zaklad,
                              lambda: self._barevna(maska, c, max(2.0, verz * 0.35), dpr))
            q.setOpacity(0.7 * pulz)
            q.drawImage(0, 0, vr)
        if self.vypln == "neon":
            c = barvy[0]
            q.setCompositionMode(_CM.CompositionMode_Plus)          # zářivka: záře se sčítá
            for i, (pol, sila) in enumerate(((max(3.0, verz * 0.7), 1.0), (max(1.2, verz * 0.2), 0.9))):
                vr = self._vrstva(("neon", i, c.rgba()), zaklad,
                                  lambda pol=pol, i=i: self._zare_tuba(cesta, obl, c, pol, verz * (0.2, 0.08)[i], dpr))
                q.setOpacity(sila * blik)
                q.drawImage(0, 0, vr)
            q.setCompositionMode(_CM.CompositionMode_SourceOver)
        q.setOpacity(1.0)

        # plameny nad písmeny (výplň plamen nebo animace plamen)
        ohen = None
        if (self.vypln == "plamen" or anim == "plamen") and r is not None:
            ohen = self._ohen_textu(q, r, cesta, obl, zaklad, t, dpr)

        # obrys (vnější polovina tahu pod výplní)
        if self.obrys > 0:
            def tvorba():
                img, k = self._platno(obl, dpr)
                k.setRenderHint(_AA, not pixel)
                w = self.obrys * 2
                if pixel and bod:
                    w = max(1, round(self.obrys / bod)) * bod * 2
                join = Qt.PenJoinStyle.MiterJoin if pixel else Qt.PenJoinStyle.RoundJoin
                if rr is not None and rr.skupiny and self.cleneni:      # obrys tlumí stejně jako výplň
                    for cls, c in rr.skupiny.items():
                        col = QColor(self.obrys_barva)
                        col.setAlpha(round(col.alpha() * self._alfa(cls) / 255))
                        pero = QPen(col, w)
                        pero.setJoinStyle(join)
                        k.strokePath(c, pero)
                else:
                    pero = QPen(self.obrys_barva, w)
                    pero.setJoinStyle(join)
                    k.strokePath(cesta, pero)
                k.end()
                return img
            q.setOpacity(self.pruhlednost)
            q.drawImage(0, 0, self._vrstva("obrys", zaklad, tvorba))

        # výplň
        druh = self.vypln
        if druh == "plamen" and ohen is not None:
            vypln = vyp_m.copy()
            k = QPainter(vypln)
            k.setRenderHint(_HLADKE, True)
            k.setCompositionMode(_CM.CompositionMode_SourceIn)
            k.drawImage(QRectF(0, 0, vypln.width(), vypln.height()), ohen)
            k.end()
        elif druh == "neon":
            hladina = 0.3 if blik < 0.5 else (0.7 if blik < 0.9 else 1.0)   # jen 3 jasy jádra (cache)
            jadro = _mix(barvy[0], QColor(255, 255, 255, barvy[0].alpha()), 0.55 + 0.25 * hladina)
            if hladina < 0.6:
                jadro = _mix(jadro, barvy[0].darker(170), 0.6)
            vypln = self._vrstva(("jadro", jadro.rgba()), zaklad,
                                 lambda: self._vyplnena(vyp_m, obl, dpr, QBrush(jadro)))
        elif druh == "duha" and anim == "duha":
            vypln = self._vyplnena(vyp_m, obl, dpr, QBrush(_duha(bb, u, verz)))
        elif anim == "tok" and druh in ("barva", "prechod"):      # přechod plyne podél textu, bezešvě
            vypln = self._vyplnena(vyp_m, obl, dpr, QBrush(_tok(bb, barvy, u)))
        elif anim == "duha" and druh != "plamen":
            vypln = self._vyplnena(vyp_m, obl, dpr, *self._stetce(druh, barvy, bb, verz, bod, dpr, u))
        else:
            vypln = self._vrstva("vypln", zaklad,
                                 lambda: self._vyplnena(vyp_m, obl, dpr, *self._stetce(druh, barvy, bb, verz, bod,
                                                                                       dpr, 0.0)))
        if anim == "prosvit":                                    # text na 55 %, přes něj pruh plného krytí
            q.setOpacity(self.pruhlednost * 0.55)
            q.drawImage(0, 0, vypln)
            q.setOpacity(self.pruhlednost)
            q.drawImage(0, 0, self._prosvit(vypln, obl, bb, verz, u, dpr))
        else:
            q.setOpacity(self.pruhlednost)
            q.drawImage(0, 0, vypln)
        if maska_h is not None:                                  # hlavní úsek v její barvě
            hl = self._vrstva("vypln_h", zaklad, lambda: self._vyplnena(maska_h, obl, dpr,
                                                                         QBrush(self.hlavni_barva)))
            q.drawImage(0, 0, hl)

        # lesk: trpyt přejíždí plynule měkkým pruhem, pulz zesvětluje
        if anim == "trpyt":
            pr = (u * 0.38) % 1.0
            alfa = round(230 * math.sin(math.pi * pr) ** 2)
            if alfa > 2:
                q.drawImage(0, 0, self._vyplnena(vyp_m, obl, dpr, _pruh_lesku(bb, verz, pr, alfa, 1.9)))
        if pulz is not None and pulz > 0.02:
            q.setOpacity(self.pruhlednost * 0.31 * pulz)
            q.drawImage(0, 0, vyp_m)
        q.setOpacity(1.0)
        q.end()

        # znaky, které písmo kreslí jako obrázek (barevné emoji): vlastními barvami
        if r is not None and any(z.obraz for z in r.znaky):
            def tvorba():
                img, k = self._platno(obl, dpr)
                k.setFont(r.pismo if r.pismo is not None else pismo_listy())
                k.setPen(barvy[0])
                for z in r.znaky:
                    if z.obraz:
                        k.drawText(QPointF(z.x, 0), z.text)
                k.end()
                return img
            k = QPainter(f)
            k.setOpacity(self.pruhlednost)
            k.drawImage(0, 0, self._vrstva("emoji", zaklad, tvorba))
            k.end()
        return f

    def _prosvit(self, vypln, obl, bb, verz, u, dpr):
        """Vrstva výplně, kde jen široký měkký pruh (plynule zleva doprava) má plné krytí."""
        wb = max(8.0, verz * 2.4)
        pr = (u * 0.22) % 1.0
        xc = bb.left() - wb + pr * (bb.width() + 2 * wb)
        g = QLinearGradient(xc - wb, 0, xc + wb, 0)
        for i in range(9):
            s = i / 8
            a = 1 - abs(2 * s - 1)
            g.setColorAt(s, QColor(0, 0, 0, round(255 * a * a * (3 - 2 * a))))     # smoothstep
        img, k = self._platno(obl, dpr, vypln.copy())
        k.setCompositionMode(_CM.CompositionMode_DestinationIn)
        k.fillRect(obl, QBrush(g))
        k.end()
        return img

    def _stetce(self, druh, barvy, bb, verz, bod, dpr, u):
        """(štětec výplně, [odlesky]) pro statické druhy výplně."""
        if druh == "prechod":
            return QBrush(_prechod(bb, self.smer, barvy)), []
        if druh == "duha":
            return QBrush(_duha(bb, 0.0, verz)), []
        if druh == "kov":
            g = QLinearGradient(0, bb.top(), 0, bb.top() + bb.height() * 0.45)
            g.setColorAt(0.0, QColor(255, 255, 255, 140))
            g.setColorAt(1.0, QColor(255, 255, 255, 0))
            odlesky = [QBrush(g)]
            if self.animace != "trpyt":
                odlesky.append(_pruh_lesku(bb, verz, 0.3, 90))   # kov bez trpytu: odlesk stojí
            return QBrush(_kov(bb, barvy)), odlesky
        if druh == "vzor":
            return self._vzor(barvy, bod, verz, dpr), []
        return QBrush(barvy[0]), []

    def _ohen_textu(self, q, r, cesta, obl, zaklad, t, dpr):
        """Plameny z písmen: maska = text rozmáznutý nahoru (cache), + šum v čase. Nakreslí
        měkkou vrstvu do q a vrátí obraz ohně vnitřku písmen (stejná oblast) nebo None."""
        kq = min(1.0, dpr)
        w, h = max(1, math.ceil(obl.width() * kq)), max(1, math.ceil(obl.height() * kq))

        def tvorba():
            maska = _obraz(w, h)
            maska.fill(QColor(255, 255, 255))
            m = QPainter(maska)
            m.setRenderHint(_AA, True)
            m.scale(w / obl.width(), h / obl.height())
            m.translate(-obl.x(), -obl.y())
            m.setCompositionMode(_CM.CompositionMode_Darken)
            vyska_pl = max(4.0, r.verzalky * 0.6 + (-r.verzalky - obl.top()) * 1.1)
            kroku = max(3, min(24, round(vyska_pl * kq)))
            for i in range(kroku, 0, -1):
                f = i / kroku
                sv = round(255 * (0.06 + 0.94 * f ** 1.25))
                m.fillPath(cesta.translated(0, -f * vyska_pl), QColor(sv, sv, sv))
            g = QLinearGradient(0, 0, 0, -r.verzalky)
            g.setColorAt(0.0, QColor(0, 0, 0))
            g.setColorAt(1.0, QColor(60, 60, 60))
            m.fillPath(cesta, QBrush(g))
            m.end()
            maska = _studena_maska(rozmaz(maska, 2.0 * kq), 2.0 * kq)
            m = QPainter(maska)                           # rozmazání ztrácí na krajích: kraje zase „studené“
            bila = QColor(255, 255, 255)
            m.fillRect(0, 0, w, 2, bila)
            m.fillRect(0, h - 2, w, 2, bila)
            m.fillRect(0, 0, 2, h, bila)
            m.fillRect(w - 2, 0, 2, h, bila)
            m.end()
            return maska
        maska = self._vrstva(("ohen", kq), zaklad, tvorba)
        barvy = self.barvy if self.vypln == "plamen" and len(self.barvy) >= 2 else None
        index = _ohen(maska, self._cas_ohne(t), kq, obl.height())
        q.setOpacity(self.pruhlednost)
        plamen = _obarvi(index, _paleta_ohne(barvy))
        if r.skupiny and self.cleneni:                    # plameny vedlejších úseků a oddělovačů slábnou jako text
            tl = QPainter(plamen)
            tl.setCompositionMode(_CM.CompositionMode_DestinationIn)
            k = w / obl.width()
            for z in r.znaky:
                a = self._alfa(z.cls)
                if a < 255:
                    tl.fillRect(QRectF((z.x - obl.x()) * k, 0, z.sirka * k + 1, h), QColor(0, 0, 0, a))
            tl.end()
        q.drawImage(QRectF(0, 0, q.device().width(), q.device().height()), plamen)
        q.setOpacity(1.0)
        if self.vypln != "plamen":
            return None
        return _obarvi(index, _paleta_ohne(barvy, pismena=True))

    def _vzor(self, barvy, bod, verz, dpr):
        """Štětec vzoru: pruhy z barev pod úhlem smer; u pixelového písma LED body na mřížce teček."""
        if bod:
            n = max(1, round(bod * dpr))
            img = _obraz(n, n)
            q = QPainter(img)
            c0 = barvy[0]
            c1 = barvy[1] if len(barvy) > 1 else c0.lighter(150)
            mezera = 1 if n >= 3 else 0
            q.fillRect(0, 0, n - mezera, n - mezera, c0)
            if n >= 4:
                q.fillRect(1, 1, max(1, n // 2 - 1), max(1, n // 2 - 1), c1)
            q.end()
            st = QBrush(img)
            st.setTransform(QTransform().scale(1 / dpr, 1 / dpr))
            return st
        sirka = max(2.0, verz * 0.22)
        barvy_ = barvy if len(barvy) > 1 else [barvy[0], barvy[0].darker(160)]
        n = max(1, round(sirka * dpr))
        img = _obraz(n * len(barvy_), 1)
        q = QPainter(img)
        for i, c in enumerate(barvy_):
            q.fillRect(i * n, 0, n, 1, c)
        q.end()
        st = QBrush(img)
        st.setTransform(QTransform().rotate(self.smer + 45).scale(1 / dpr, 1 / dpr))
        return st


# --- funkce animací a výplní -------------------------------------------------------------

def _zachvat(okno):
    """Záchvat glitche v okně `okno` (po 1,7 u) → (začátek, konec) v u; leží celý uvnitř okna."""
    zac = okno * 1.7 + 0.15 + _h(okno, 1) * 1.2
    return zac, zac + 0.10 + 0.20 * _h(okno, 2)


def _glitch(u):
    """Stav glitche v čase u (t·rychlost): krátké záchvaty v náhodných chvílích každých ~1,7 s."""
    zac, kon = _zachvat(math.floor(u / 1.7))
    if not (zac <= u < kon):
        return None
    slot = math.floor(u * 15)
    pasy = []
    for i in range(1 + int(_h(slot, 4) * 3)):
        y0 = _h(slot, 10 + i) * 0.85
        v = 0.08 + 0.22 * _h(slot, 20 + i)
        off = (_h(slot, 30 + i) * 2 - 1) * 0.35
        pasy.append((y0, v, off))
    zamena = (_h(slot, 6), _h(slot, 7)) if _h(slot, 5) < 0.55 else None
    rgb = (0.03 + 0.06 * _h(slot, 3)) * (1 if _h(slot, 8) < 0.5 else -1)
    return {"aktivni": True, "pasy": pasy, "zamena": zamena, "rgb": rgb}


def _glitch_faze(u):
    """Fáze glitche v čase u → (klíč, za kolik u se změní): mimo záchvat None a čas do začátku
    dalšího, v záchvatu slot (obraz se mění po 1/15 u) a čas do konce slotu nebo záchvatu."""
    okno = math.floor(u / 1.7)
    zac, kon = _zachvat(okno)
    if u < zac:
        return None, zac - u
    if u < kon:
        slot = math.floor(u * 15)
        return slot, min((slot + 1) / 15, kon) - u
    return None, _zachvat(okno + 1)[0] - u


def _psani(u, n):
    """Animace psaní n znaků v čase u → (viditelných znaků, kurzor, za kolik u se to nejdřív změní):
    vypisování po 14 znacích za u, držení 6 u s blikajícím kurzorem, mazání, chvíle prázdna."""
    pis, drz, maz, prazdno = n / 14.0, 6.0, n / 45.0, 0.6
    faze = (u + pis) % (pis + drz + maz + prazdno)    # t = 0 → celý text (statický první snímek)
    if faze < pis:
        vidi, kurzor = int(faze * 14.0), True
        za = min((vidi + 1) / 14.0, pis) - faze
    elif faze < pis + drz:
        f = faze - pis
        vidi, kurzor = n, f % 1.06 < 0.53
        za = min((math.floor(f / 0.53) + 1) * 0.53, drz) - f
    elif faze < pis + drz + maz:
        f = faze - pis - drz
        vidi, kurzor = n - int(f * 45.0), True
        za = min((int(f * 45.0) + 1) / 45.0, maz) - f
    else:
        f = faze - pis - drz - maz
        vidi, kurzor = 0, f % 0.6 < 0.3
        za = min((math.floor(f / 0.3) + 1) * 0.3, prazdno) - f
    return max(0, min(n, vidi)), kurzor, max(za, 1e-4)


_TRPYT_KLID = math.asin(math.sqrt(2.5 / 230)) / math.pi    # trpyt: poloha pruhu, pod kterou je lesk neviditelný


def _pruh_lesku(bb, verz, f, alfa, sirka=1.1):
    """Šikmý lesklý pruh přes text v poloze f (0 = vlevo před textem, 1 = vpravo za ním)."""
    wb = max(6.0, verz * sirka)
    xc = -wb + f * (bb.width() + 2 * wb)
    g = QLinearGradient(xc - wb / 2, bb.bottom(), xc + wb / 2, bb.top() - wb * 0.25)
    g.setColorAt(0.0, QColor(255, 255, 255, 0))
    g.setColorAt(0.5, QColor(255, 255, 255, alfa))
    g.setColorAt(1.0, QColor(255, 255, 255, 0))
    return QBrush(g)


def _neon_blik(u):
    """Jas neonu 0–1: většinou plný s jemným bzučením, občas krátce zabliká."""
    slot = math.floor(u * 9)
    x = _h(slot, 99)
    if x < 0.05:
        return 0.3
    if x < 0.09:
        return 0.7
    return 0.96 + 0.04 * math.sin(u * 37.0)


def _prechod(bb, smer, barvy):
    """Lineární přechod přes obdélník textu pod úhlem smer (90 = shora dolů)."""
    a = math.radians(smer)
    d = QPointF(math.cos(a), math.sin(a))
    pul = abs(bb.width() / 2 * d.x()) + abs(bb.height() / 2 * d.y())
    c = bb.center()
    g = QLinearGradient(c - d * pul, c + d * pul)
    if len(barvy) == 1:
        barvy = [barvy[0].lighter(130), barvy[0].darker(130)]
    for i, b in enumerate(barvy):
        g.setColorAt(i / (len(barvy) - 1), b)
    return g


def _tok(bb, barvy, u):
    """Opakující se přechod z barev (cyklicky, bez švu) plynoucí vodorovně podél textu."""
    cyk = list(barvy) if len(barvy) > 1 else [barvy[0], barvy[0].darker(140)]
    cyk = cyk + [cyk[0]]
    perioda = max(bb.width(), 8.0)
    faze = (u * 0.12) % 1.0 * perioda
    g = QLinearGradient(bb.left() - faze, 0, bb.left() - faze + perioda, 0)
    g.setSpread(QGradient.Spread.RepeatSpread)
    n = len(cyk) - 1
    for i, c in enumerate(cyk):
        g.setColorAt(i / n, c)
    return g


def _duha(bb, u, vyska_verzalek):
    """Duhový přechod vodorovně přes text (opakuje se), s posunem v čase."""
    perioda = min(max(bb.width(), vyska_verzalek * 8), vyska_verzalek * 30)
    faze = (u * 0.35 * perioda) % perioda
    g = QLinearGradient(bb.left() - faze, 0, bb.left() - faze + perioda, 0)
    g.setSpread(QGradient.Spread.RepeatSpread)
    for i in range(13):
        g.setColorAt(i / 12, QColor.fromHsvF((i / 12) % 1.0, 0.78, 1.0))
    return g


def _kov(bb, barvy):
    """Kov: vodorovné pruhy přechodu shora dolů z barev (jedna barva → odvozené světlé/tmavé)
    s ostrým „horizontem“ uprostřed jako u leštěného kovu."""
    g = QLinearGradient(0, bb.top(), 0, bb.bottom())
    if len(barvy) == 1:
        c = barvy[0]
        barvy = [c.lighter(170), c.lighter(115), c.darker(160), c.lighter(130)]
    n = len(barvy)
    if n == 2:
        barvy = [barvy[0], barvy[1], barvy[1].darker(140), barvy[0]]
        n = 4
    pul = n // 2
    for i, c in enumerate(barvy):
        if i < pul:
            k = 0.5 * i / max(1, pul - 1) * 0.94 if pul > 1 else 0.0
        else:
            k = 0.53 + 0.47 * (i - pul) / max(1, n - pul - 1) if n - pul > 1 else 1.0
        g.setColorAt(min(1.0, k), c)
    return g


def nahled(styl, text, sirka, vyska, t=0.0, aktivni=True, lista=None, dpr=1.0, popredi=None):
    """Titulek vykreslený do průhledného QImage (ARGB32 premultiplied) velikosti sirka×vyska
    (logické px; s dpr > 1 má obrázek víc pixelů a nastavený devicePixelRatio)."""
    img = _obraz(math.ceil(sirka * dpr), math.ceil(vyska * dpr))
    img.setDevicePixelRatio(dpr)
    p = QPainter(img)
    Kresba(styl).kresli(p, QRectF(0, 0, sirka, vyska), text, t, aktivni, lista, popredi)
    p.end()
    return img
