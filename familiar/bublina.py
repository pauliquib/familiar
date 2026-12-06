# Bublina u postavičky: krátká zpráva („čte hub.py“) nebo žádost o povolení s tlačítky
# Povolit / Zamítnout (a Vždy, když Claude Code nabízí „vždy povolit“).
#
# Dva vzhledy (set_vzhled, config [vzhled] styl): MODERNI (výchozí) je vyhlazený zaoblený
# popover se systémovým písmem, jemným stínem, zaoblenými tlačítky a krátkým náběhem z průhledna;
# PIXEL je dřívější kreslení po pixelech (rámeček se zkosenými rohy, tvrdý stín), volitelné.
# Ocásek míří k postavičce (dolů, nahoru, vlevo nebo vpravo: perch ji staví vedle postavičky,
# dock pod ni); titulek okna nese stranu, polohu řeší perch.js / dock.py.
# Kam ji posadit a co s rozhodnutím, řeší volající (dock.py, perch.js; rozhodnutí →
# Povoleni.odpovez).
#
# Proti omylu: po novém obsahu (jiný požadavek, jiný text), zobrazení nebo skoku polohy
# jsou tlačítka ZAMEK_S neaktivní (kreslí se šedě, proužek pod nimi se plní); rozhoduje uvolnění
# tlačítka nad tím tlačítkem téhož požadavku, kde začal stisk; dvojklik se nepočítá. Bublina
# ukáže celý příkaz (víc řádků, nejvýš MAX_RADKU_CO) a co znamená „Vždy“; co se nevejde celé nebo
# server označí jen_terminal, nabídne jen Zamítnout. V režimu text je průhledná pro myš.
import time

from PySide6.QtCore import QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QFontMetrics, QPainter, QPainterPath,
                           QPainterPathStroker, QPalette, QPen)
from PySide6.QtWidgets import QWidget

FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool | Qt.WindowDoesNotAcceptFocus
TEXT, POVOLENI = "text", "povoleni"
SLABY = "slaby"         # řádek popisu (slabší barva)
KOD = "kod"             # řádek příkazu (neproporcionální písmo: „--“, l/1/I se nespletou)
DOLU, NAHORU, VLEVO, VPRAVO = "dolu", "nahoru", "vlevo", "vpravo"     # kam míří ocásek
MODERNI, PIXEL = "moderni", "pixel"
VZHLEDY = (MODERNI, PIXEL)
BARVY = {       # vzhled pixel
    "papir": "#f4efe1", "obrys": "#2a2633", "stin": "#00000055", "text": "#2a2633", "slaby": "#6d6577",
    "allow": "#4fa35a", "deny": "#c8503f", "allow_always": "#4a78b8", "svetly": "#ffffff",
}
# vzhled moderni: tmavý a světlý motiv (krytí těla ~97 %; stin = celková neprůhlednost stínu u okraje)
TMAVE = {
    "papir": QColor(31, 33, 38, 247), "obrys": QColor(255, 255, 255, 26), "stin": 0.30,
    "text": "#f2f3f5", "slaby": "#a0a4ad", "kod": QColor(255, 255, 255, 20),
    "allow": "#2f9e5b", "deny": "#c94a43", "allow_always": "#3b74c9", "svetly": "#ffffff",
    "zamek": "#2c3038", "zamek_text": "#6f7480", "pruh": QColor(255, 255, 255, 22), "pruh_plny": "#a0a4ad",
}
SVETLE = {
    "papir": QColor(255, 255, 255, 250), "obrys": QColor(0, 0, 0, 26), "stin": 0.12,
    "text": "#1d1f23", "slaby": "#6b7078", "kod": QColor(0, 0, 0, 13),
    "allow": "#23914f", "deny": "#c2382f", "allow_always": "#2f6bc0", "svetly": "#ffffff",
    "zamek": "#e4e6ea", "zamek_text": "#9ba0a8", "pruh": QColor(0, 0, 0, 20), "pruh_plny": "#6b7078",
}
POPISKY = {"allow": "Povolit", "deny": "Zamítnout", "allow_always": "Vždy"}
SIRKA_TEXT = 46         # nejširší text v režimu text (v „pixelech“ skinu, ×scale; moderni ×SIRKA_KF)
SIRKA_POVOLENI = 64
SIRKA_POVOLENI_MAX = 110    # dlouhý příkaz: bublina se rozšíří až sem
SIRKA_KF = 1.5          # moderni: široké texty (pixel písmo je hustší než systémové)
MAX_RADKU_CO = 10       # víc řádků příkazu = nevejde se celý → jen Zamítnout
MAX_RADKU_VZDY = 4
OCAS = 3                # výška ocásku (pixely)
OCAS_M_MAX = 18         # moderni: nejdelší ocásek (px, s okrajem okna); _ocas_m
OCAS_PUL_MAX = 9        # moderni: nejširší polovina základny ocásku (px); _ocas_pul
ZAMEK_S = 0.8           # tlačítka neaktivní po změně obsahu, zobrazení a skoku polohy
NAB_S = 0.14            # moderni: náběh z průhledna po zobrazení, s
NAB_POSUN = 4           # moderni: o kolik px se bublina při náběhu přisune k postavičce
SKOK = 8                # posun o tolik pixelů skinu (×scale) a víc = skok polohy
V_TERMINALU = "Celé jen v terminálu – odpověz tam."


def _ocas_m(s):
    """Moderni: výška ocásku (px) při měřítku s; okno na jeho straně končí přesně za ním. Při malém
    měřítku je ocásek vůči tělu delší (jinak se nečte, hlavně do strany), velký drží OCAS_M_MAX."""
    return min(4 * s + 4, OCAS_M_MAX)


def _ocas_pul(s):
    """Moderni: polovina šířky základny ocásku (px) při měřítku s; nejvýš OCAS_PUL_MAX."""
    return min(2 * s + 3, OCAS_PUL_MAX)


def _stin_m(s):
    """Moderni: jak daleko (px) sahá měkký stín bubliny za tělo."""
    return min(2 * s + 2, 13)


def _stin_dy(s):
    """Moderni: o kolik px stín bubliny padá dolů (bublina víc „stojí“ nad podkladem). Stropy
    _stin_m a _stin_dy drží m + dy < OCAS_M_MAX: pod ocáskem dolů se stín vejde do okna."""
    return min(max(1, s - 1), 4)


def _ostra(r, dpr):
    """Hrany na celé fyzické pixely: při necelém devicePixelRatio (1,25; 1,5) by se jinak rozmazaly."""
    x0, y0 = round(r.left() * dpr) / dpr, round(r.top() * dpr) / dpr
    x1, y1 = round(r.right() * dpr) / dpr, round(r.bottom() * dpr) / dpr
    return QRectF(x0, y0, x1 - x0, y1 - y0)


class Bublina(QWidget):
    """Bublina nad postavičkou. API:
    text(zprava) – režim text; povoleni(id, shrnuti) – režim povolení (shrnuti jako
    Povoleni.pozadavek: nastroj, co, vzdy, jen_terminal); skryj(); zamkni(); set_scale(s);
    set_vzhled(v) – MODERNI / PIXEL, přepočítá rozvržení za běhu; set_ocas(x, smer) – kam míří
    ocásek: smer DOLU/NAHORU (x = px od levého okraje) nebo VLEVO/VPRAVO (x = px od horního okraje).
    Signál rozhodnuti(id, "allow"|"deny"|"allow_always") po kliku (uvolnění);
    bublina se po kliku sama schová. Barvy (barvy={...}) přebíjejí klíče motivu vzhledu."""

    rozhodnuti = Signal(int, str)

    def __init__(self, scale=3, parent=None, flags=FLAGS, barvy=None, vzhled=MODERNI):
        super().__init__(parent, flags if parent is None else Qt.Widget)
        if vzhled not in VZHLEDY:
            raise ValueError(f"neznámý vzhled bubliny: {vzhled!r}")
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_AlwaysShowToolTips)     # celý příkaz v tooltipu i bez aktivace okna
        self.setWindowTitle("familiar-bublina")
        self.setMouseTracking(True)
        self.vzhled, self.uziv = vzhled, dict(barvy or {})
        self.rezim, self.id, self.zprava, self.shrnuti = None, None, "", {}
        self.ocas_x, self.nad, self.smer = None, None, DOLU
        self.tlacitka, self.radky, self.neuplne, self.telo = [], [], False, QRect()
        self.pruh, self.vnitrek, self.h_radku, self.radius = QRect(), (0, 0), 1, 0
        self.cas = time.monotonic
        self.zamceno_do = self.zamek_od = self.zobrazeno = float("-inf")
        self.stisk = None       # (id, tlačítko)
        self._odemkni = QTimer(self)
        self._odemkni.setSingleShot(True)
        self._odemkni.timeout.connect(self.update)
        self._animace = QTimer(self)        # náběh a proužek zámku; běží jen po dobu animace
        self._animace.setInterval(16)
        self._animace.timeout.connect(self._animuj)
        self.scale = None
        self.set_scale(scale)

    # --- API ---

    def set_scale(self, scale):
        scale = max(1, int(scale + 0.5))
        if scale == self.scale:
            return
        self.scale = scale
        self._fonty()
        self._rozvrh()

    def set_vzhled(self, vzhled):
        if vzhled not in VZHLEDY:
            raise ValueError(f"neznámý vzhled bubliny: {vzhled!r}")
        if vzhled != self.vzhled:
            self.vzhled = vzhled
            self._fonty()
            self._rozvrh()

    def set_ocas(self, x, smer=None):
        self.ocas_x = x
        if smer is not None and smer != self.smer:
            self.smer = smer
            self._rozvrh()
        self.update()

    def text(self, zprava):
        self.rezim, self.id, self.zprava, self.shrnuti = TEXT, None, " ".join(str(zprava).split()), {}
        self.stisk = None
        self._vstup()
        self._rozvrh()

    def povoleni(self, id_, shrnuti):
        shrnuti = dict(shrnuti or {})
        if (self.rezim, self.id, self.shrnuti) != (POVOLENI, id_, shrnuti):
            self.zamkni()
        self.rezim, self.id, self.shrnuti = POVOLENI, id_, shrnuti
        self._vstup()
        self._rozvrh()
        tip = shrnuti.get("co") or ""
        if shrnuti.get("vzdy"):
            tip += f"\n\nVždy: {shrnuti['vzdy']}"
        self.setToolTip(tip)

    def skryj(self, id_=None):
        """Schová bublinu; s id jen tehdy, když ukazuje tento požadavek (signál zruseno)."""
        if id_ is not None and (self.rezim != POVOLENI or self.id != id_):
            return
        self.rezim, self.id, self.stisk = None, None, None
        self.setToolTip("")
        self.hide()

    def zamkni(self):
        """Tlačítka na ZAMEK_S neaktivní; rozpracovaný stisk propadne."""
        now = self.cas()
        self.zamek_od, self.zamceno_do, self.stisk = now, now + ZAMEK_S, None
        self._odemkni.start(int(ZAMEK_S * 1000) + 20)
        if self.vzhled == MODERNI:
            self._animace.start()
        self.update()

    def zamceno(self):
        return self.cas() < self.zamceno_do

    def _vstup(self):
        """Text nepřijímá myš (klik projde do titulku terminálu / docku), povolení ano.
        Okno (perch): příznak QWindow – na Waylandu prázdná vstupní oblast, na X11 tvar vstupu;
        widget v docku: WA_TransparentForMouseEvents."""
        pruhledna = self.rezim != POVOLENI
        self.setAttribute(Qt.WA_TransparentForMouseEvents, pruhledna)
        okno = self.windowHandle() if self.isWindow() else None
        if okno is not None and bool(okno.flags() & Qt.WindowTransparentForInput) != pruhledna:
            okno.setFlag(Qt.WindowTransparentForInput, pruhledna)

    # --- písmo, barvy, rozměry ---

    def _fonty(self):
        """Moderni: systémové vyhlazené písmo 11–15 px podle měřítka; pixel: po pixelech bez vyhlazení."""
        s, pixel = self.scale, self.vzhled == PIXEL
        px = max(9, 4 * s) if pixel else max(11, min(15, 3 * s + 4))
        self.font = QFont()
        self.font.setPixelSize(px)
        if pixel:
            self.font.setStyleStrategy(QFont.NoAntialias)
        self.font_tucne = QFont(self.font)
        if pixel:
            self.font_tucne.setBold(True)
        else:
            self.font_tucne.setWeight(QFont.DemiBold)
        self.font_kod = QFontDatabase.systemFont(QFontDatabase.FixedFont)
        self.font_kod.setPixelSize(px)
        if pixel:
            self.font_kod.setStyleStrategy(QFont.NoAntialias)

    def _tmavy(self):
        """Tmavý motiv = pozadí palety aplikace tmavé (u vzhledu moderni se barvy přepínají podle něj)."""
        return self.palette().color(QPalette.Window).lightness() < 128

    def _barvy(self):
        if self.vzhled == PIXEL:
            return {**BARVY, **self.uziv}
        return {**(TMAVE if self._tmavy() else SVETLE), **self.uziv}

    def _marze(self):
        """Okraje okna (l, t, r, b): u ocásku o (výška ocásku), jinde stín (moderni m = 2s+2, dole
        ještě o jeho posun dolů dy) nebo pixelový stín s (pixel). Ocásek je až na okraji okna, aby
        špička byla u postavičky; stín ocásku je kratší, takže se za špičkou neuřízne (_stin).
        Ocásek dolů má nahoře m + dy: výška okna je pak u DOLU i NAHORU stejná (dock bublinu
        přehazuje nad/pod buňku podle výšky spočítané s předchozím směrem)."""
        s, smer = self.scale, self.smer
        if self.vzhled == PIXEL:
            o = OCAS * s
            return (o if smer == VLEVO else 0, o if smer == NAHORU else 0,
                    s + (o if smer == VPRAVO else 0), s + (o if smer == DOLU else 0))
        o, m, dy = _ocas_m(s), _stin_m(s), _stin_dy(s)
        return (o if smer == VLEVO else m, o if smer == NAHORU else m + dy if smer == DOLU else m,
                o if smer == VPRAVO else m, o if smer == DOLU else m + dy)

    def _okno(self, w, h):
        l, t, r, b = self._marze()
        self.telo = QRect(l, t, w, h)
        self.setFixedSize(l + w + r, t + h + b)
        self.update()

    # --- rozvržení ---

    def _rozvrh(self):
        if self.vzhled == PIXEL:
            self._rozvrh_pixel()
        else:
            self._rozvrh_moderni()
        self.update()

    @staticmethod
    def _sirka_radku(text, styl, fm, fb, fk, kod_pad):
        if styl is True:
            return fb.horizontalAdvance(text)
        if styl == KOD:
            return fk.horizontalAdvance(text) + kod_pad
        return fm.horizontalAdvance(text)

    def _povoleni_radky(self, fm, fb, fk, sirka, sirka_max):
        """Řádky povolení [(text, styl)], volby a šířka. Dlouhý příkaz rozšíří bublinu na sirka_max;
        víc než MAX_RADKU_CO řádků se nevejde celé → jen Zamítnout (self.neuplne)."""
        sh = self.shrnuti
        co = self._zalom_radky(sh.get("co") or "", fk, sirka)
        if len(co) > 3:     # dlouhý příkaz: širší bublina
            sirka = sirka_max
            co = self._zalom_radky(sh.get("co") or "", fk, sirka)
        if len(co) > MAX_RADKU_CO:
            self.neuplne = True
            co = co[:MAX_RADKU_CO]
            co[-1] = fk.elidedText(co[-1] + " …", Qt.ElideRight, sirka)
        jen_zamitnout = self.neuplne or bool(sh.get("jen_terminal"))
        radky = [(fb.elidedText(f"{sh.get('nastroj') or '?'}?", Qt.ElideRight, sirka), True)]
        radky += [(r, KOD) for r in co]
        vzdy = []
        if sh.get("vzdy") and not jen_zamitnout:
            vzdy = self._zalom_vse(f"Vždy = {sh['vzdy']}", fm, sirka)
            if len(vzdy) > MAX_RADKU_VZDY:
                vzdy = []       # popis by nebyl celý vidět: „Vždy“ se nenabídne
        radky += [(r, SLABY) for r in vzdy]
        if jen_zamitnout:
            radky += [(r, SLABY) for r in self._zalom_vse(V_TERMINALU, fm, sirka)]
            volby = ["deny"]
        else:
            volby = ["allow", "deny"] + (["allow_always"] if vzdy else [])
        return radky, volby, sirka

    def _rozvrh_pixel(self):
        s = self.scale
        fm, fb, fk = QFontMetrics(self.font), QFontMetrics(self.font_tucne), QFontMetrics(self.font_kod)
        pad = 3 * s
        self.tlacitka, self.neuplne, volby, bw = [], False, [], []
        if self.rezim == POVOLENI:
            self.radky, volby, _ = self._povoleni_radky(fm, fb, fk, SIRKA_POVOLENI * s, SIRKA_POVOLENI_MAX * s)
            bw = [fb.horizontalAdvance(POPISKY[v]) + 4 * s for v in volby]
            obsah = max([self._sirka_radku(t, b, fm, fb, fk, 0) for t, b in self.radky]
                        + [sum(bw) + 2 * s * (len(bw) - 1)])
        else:
            self.radky = [(r, False) for r in self._zalom(self.zprava, fm, SIRKA_TEXT * s, 2)]
            obsah = max([fm.horizontalAdvance(t) for t, _ in self.radky] or [0])
        w = obsah + 2 * pad + 2 * s
        self.h_radku = max(fm.height(), fk.height())
        h = 2 * pad + len(self.radky) * self.h_radku
        if self.rezim == POVOLENI:
            bh = fb.height() + 2 * s
            x, y = pad + s, h + s
            for v, b in zip(volby, bw):
                self.tlacitka.append((v, QRect(x, y, b, bh)))
                x += b + 2 * s
            h += bh + 2 * s
        self.pruh = QRect()
        self._okno(w, h)

    def _rozvrh_moderni(self):
        s = self.scale
        fm, fb, fk = QFontMetrics(self.font), QFontMetrics(self.font_tucne), QFontMetrics(self.font_kod)
        px, py = 4 * s, 3 * s                   # vnitřní odsazení těla
        self.radius = 2 * s + 3                 # zaoblení rohů těla (~8 px při měřítku 3)
        self.h_radku = max(fm.height(), fk.height()) + 4
        self.tlacitka, self.neuplne, volby = [], False, []
        self.vnitrek, self.pruh = (px, py), QRect()
        rows_h = 0
        if self.rezim == POVOLENI:
            self.radky, volby, sirka = self._povoleni_radky(fm, fb, fk, round(SIRKA_POVOLENI * s * SIRKA_KF),
                                                            round(SIRKA_POVOLENI_MAX * s * SIRKA_KF))
            n, mezera = len(volby), 2 * s + 2
            nejsirsi = max(fb.horizontalAdvance(POPISKY[v]) for v in volby) + 2 * (3 * s + 4)
            obsah = max([self._sirka_radku(t, b, fm, fb, fk, 8) for t, b in self.radky]
                        + [nejsirsi * n + mezera * (n - 1)])
        else:
            self.radky = [(r, False) for r in self._zalom(self.zprava, fm, round(SIRKA_TEXT * s * SIRKA_KF), 2)]
            obsah = max([fm.horizontalAdvance(t) for t, _ in self.radky] or [0])
        rows_h = len(self.radky) * self.h_radku
        w, h = obsah + 2 * px, 2 * py + rows_h
        if self.rezim == POVOLENI:
            # tlačítka: stejně široká, vyplní obsah; pod nimi proužek zámku (výška 2 px)
            y = py + rows_h + 2 * s + 6
            bh = fb.height() + 2 * s + 6
            bw = (obsah - mezera * (n - 1)) // n
            for i, v in enumerate(volby):
                self.tlacitka.append((v, QRect(px + i * (bw + mezera), y, bw, bh)))
            self.pruh = QRect(px, y + bh + 6, obsah, 2)
            h = y + bh + 6 + 2 + py
        self._okno(w, h)

    @staticmethod
    def _zalom_vse(text, fm, sirka):
        """Zalomí po slovech (dlouhé slovo po znacích) do řádků široké nejvýš sirka."""
        radky, akt = [], ""
        for slovo in text.split():
            zkus = f"{akt} {slovo}" if akt else slovo
            if fm.horizontalAdvance(zkus) <= sirka:
                akt = zkus
                continue
            if akt:
                radky.append(akt)
            akt = slovo
            while fm.horizontalAdvance(akt) > sirka:
                n = len(akt)
                while n > 1 and fm.horizontalAdvance(akt[:n]) > sirka:
                    n -= 1
                radky.append(akt[:n])
                akt = akt[n:]
        if akt:
            radky.append(akt)
        return radky

    @classmethod
    def _zalom_radky(cls, text, fm, sirka):
        """Víceřádkový text (příkaz): každý řádek zvlášť zalomený."""
        return [r for radek in text.split("\n") for r in cls._zalom_vse(radek, fm, sirka)]

    @classmethod
    def _zalom(cls, text, fm, sirka, max_radku):
        """Zalomí do max_radku řádků; zbytek „…“."""
        radky = cls._zalom_vse(text, fm, sirka)
        if len(radky) > max_radku:      # zbytek do posledního řádku, elidedText ho zakončí „…“
            radky[max_radku - 1] = fm.elidedText(" ".join(radky[max_radku - 1:]), Qt.ElideRight, sirka)
            radky = radky[:max_radku]
        return radky

    # --- kreslení: pixel ---

    def _box(self, p, r, vypln, obrys):
        """Obdélník s pixelovým obrysem a zkosenými rohy (roh = jeden chybějící pixel)."""
        s = self.scale
        p.fillRect(r.adjusted(s, s, -s, -s), QColor(vypln))
        c = QColor(obrys)
        p.fillRect(r.left() + s, r.top(), r.width() - 2 * s, s, c)
        p.fillRect(r.left() + s, r.bottom() + 1 - s, r.width() - 2 * s, s, c)
        p.fillRect(r.left(), r.top() + s, s, r.height() - 2 * s, c)
        p.fillRect(r.right() + 1 - s, r.top() + s, s, r.height() - 2 * s, c)

    def _ocas_pixel(self, p, b):
        """Ocásek: schůdky od obrysu těla k postavičce. Začíná v řádku (sloupci) obrysu,
        kde udělá otvor, a s každým pixelem se zužuje."""
        s, t = self.scale, self.telo
        svisly = self.smer in (DOLU, NAHORU)
        delka = t.width() if svisly else t.height()
        o = self.ocas_x - (t.left() if svisly else t.top()) if self.ocas_x is not None else delka // 2
        o = max(2 * s, min(delka - 4 * s, o - o % s))
        for k in range(OCAS + 1):
            w = (OCAS - k) * s
            for a, sirka, barva in ((o - s, w + 2 * s, b["obrys"]), (o, w, b["papir"])):
                if sirka <= 0:
                    continue
                if self.smer == DOLU:
                    r = QRect(t.left() + a, t.bottom() + 1 - s + k * s, sirka, s)
                elif self.smer == NAHORU:
                    r = QRect(t.left() + a, t.top() - k * s, sirka, s)
                elif self.smer == VPRAVO:
                    r = QRect(t.right() + 1 - s + k * s, t.top() + a, s, sirka)
                else:
                    r = QRect(t.left() - k * s, t.top() + a, s, sirka)
                p.fillRect(r, QColor(barva))

    def _kresli_pixel(self, p):
        s, b = self.scale, self._barvy()
        p.setRenderHint(QPainter.Antialiasing, False)
        p.setRenderHint(QPainter.TextAntialiasing, False)
        telo = self.telo
        # stín o pixel vpravo dole, pak tělo
        p.fillRect(telo.translated(s, s).adjusted(s, s, -s, -s), QColor(b["stin"]))
        self._box(p, telo, b["papir"], b["obrys"])
        self._ocas_pixel(p, b)
        p.translate(telo.topLeft())     # text a tlačítka v souřadnicích těla
        pad = 3 * s
        fm = QFontMetrics(self.font)
        yy = pad
        for radek, styl in self.radky:
            p.setFont(self.font_tucne if styl is True else self.font_kod if styl == KOD else self.font)
            p.setPen(QColor(b["slaby"] if styl == SLABY else b["text"]))
            p.drawText(pad + s, yy + fm.ascent(), radek)
            yy += self.h_radku
        p.setFont(self.font_tucne)
        zamceno = self.zamceno()
        for v, r in self.tlacitka:
            barva = QColor(b["slaby"] if zamceno else b[v])
            if self.nad == v and not zamceno:
                barva = barva.lighter(125)
            self._box(p, r, barva.name(), b["obrys"])
            p.setPen(QColor(b["svetly"]))
            p.drawText(r, Qt.AlignCenter, POPISKY[v])

    # --- kreslení: moderni ---

    def _prubeh(self):
        """Náběh po zobrazení 0..1 (ease-out); čas z self.cas, ať jde v testech řídit."""
        t = min(1.0, max(0.0, (self.cas() - self.zobrazeno) / NAB_S))
        return 1 - (1 - t) ** 3

    def _animuje(self):
        return self.zamceno() or self.cas() < self.zobrazeno + NAB_S

    def _animuj(self):
        if not self._animuje():
            self._animace.stop()
        self.update()

    def _zamek_podil(self):
        return min(1.0, max(0.0, (self.cas() - self.zamek_od) / ZAMEK_S))

    def _ocas_cesta(self, r, zkrat=0.0):
        """Ocásek: zužující se klín s mírně zaoblenou špičkou, k tělu napojený plynulými výžlabky
        (žádný ostrý kout mezi tělem a ocáskem). Špička 1 px před okrajem okna, tedy u postavičky;
        zkrat = o kolik px kratší (stín ocásku, ať po rozšíření nepřesáhne okno)."""
        s, R = self.scale, self.radius
        dl, hb, f = max(1.0, _ocas_m(s) - 1 - zkrat), float(_ocas_pul(s)), float(s + 1)
        svisly = self.smer in (DOLU, NAHORU)
        a0, delka = (r.left(), r.width()) if svisly else (r.top(), r.height())
        volno = delka / 2 - R                   # půl rovné části hrany (mezi zaoblenými rohy)
        f = max(1.0, min(f, volno - hb))        # nízké tělo: nejdřív užší výžlabky, pak užší základna
        hb = max(2.0, min(hb, volno - f))
        c = (self.ocas_x - a0) if self.ocas_x is not None else delka / 2
        lo, hi = R + hb + f, delka - R - hb - f
        c = max(lo, min(hi, c)) if lo <= hi else delka / 2
        hrana, znak = {DOLU: (r.bottom(), 1), NAHORU: (r.top(), -1),
                       VPRAVO: (r.right(), 1), VLEVO: (r.left(), -1)}[self.smer]

        def bod(u, v):      # u podél hrany těla, v od hrany ven (souřadnice okna)
            w = hrana + znak * v
            return QPointF(a0 + u, w) if svisly else QPointF(w, a0 + u)

        def k_bodu(a, b, d):        # bod na úsečce a → b ve vzdálenosti d od a
            v = b - a
            n = max(1e-6, (v.x() ** 2 + v.y() ** 2) ** 0.5)
            return a + v * (min(d, n / 2) / n)
        bok = (hb * hb + dl * dl) ** 0.5
        rt = 0.18 * bok                                 # zaoblení špičky podle délky boku
        # vrchol o kus dál: zaoblená špička (kvadratická křivka) pak končí přesně ve vzdálenosti dl
        p0, p1, top = bod(c - hb, 0), bod(c + hb, 0), bod(c, dl + rt * dl / bok / 2)
        cesta = QPainterPath()
        cesta.moveTo(bod(c - hb - f, -2))               # uvnitř těla: sjednocení bez švu
        cesta.lineTo(bod(c - hb - f, 0))
        cesta.quadTo(p0, k_bodu(p0, top, f))            # výžlabek u těla
        cesta.lineTo(k_bodu(top, p0, rt))
        cesta.quadTo(top, k_bodu(top, p1, rt))          # zaoblená špička
        cesta.lineTo(k_bodu(p1, top, f))
        cesta.quadTo(p1, bod(c + hb + f, 0))
        cesta.lineTo(bod(c + hb + f, -2))
        cesta.closeSubpath()
        return cesta

    def _stin(self, p, tah, b):
        """Měkký stín těla i s ocáskem: m vrstev tvaru rozšířeného o 1…m px, posunutých dolů
        (_stin_dy); vrstvy se sčítají, u okraje ~ b["stin"]. Ocásek ve stínu je o m (dole i o
        posun) kratší, takže stín za špičkou nepřesáhne okno. Cesty se počítají jen při změně
        tvaru (self._stin_cache)."""
        s, R = self.scale, self.radius
        m, dy = _stin_m(s), _stin_dy(s)
        klic = (tah.getRect(), R, self.smer, self.ocas_x, s)
        if getattr(self, "_stin_cache", (None,))[0] != klic:
            tvar = QPainterPath()
            tvar.addRoundedRect(tah, R, R)
            tvar = tvar.united(self._ocas_cesta(tah, m + (dy if self.smer == DOLU else 0)))
            vrstvy = []
            for k in range(1, m + 1):
                st = QPainterPathStroker()
                st.setWidth(2 * k)
                st.setJoinStyle(Qt.RoundJoin)
                vrstvy.append(st.createStroke(tvar).united(tvar).translated(0, dy))
            self._stin_cache = (klic, vrstvy)
        a = 1 - (1 - b["stin"]) ** (1 / m)
        barva = QColor(0, 0, 0)
        barva.setAlphaF(a)
        p.setPen(Qt.NoPen)
        p.setBrush(barva)
        for cesta in self._stin_cache[1]:
            p.drawPath(cesta)

    def _kresli_moderni(self, p):
        s, t, b = self.scale, self.telo, self._barvy()
        dpr = p.device().devicePixelRatioF()
        e = self._prubeh()
        if e <= 0:
            return
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        # náběh: z průhledna a o pár px od směru ocásku (postavička bublinu „přitáhne“)
        jx, jy = {DOLU: (0, -1), NAHORU: (0, 1), VPRAVO: (-1, 0), VLEVO: (1, 0)}[self.smer]
        p.translate(jx * (1 - e) * NAB_POSUN, jy * (1 - e) * NAB_POSUN)
        p.setOpacity(e)
        r = _ostra(QRectF(t.x(), t.y(), t.width(), t.height()), dpr)
        # tělo + ocásek jako jeden tvar; obrys se táhne přes střed pixelu (ostrý 1 px)
        hw = 0.5 / dpr
        tah = r.adjusted(hw, hw, -hw, -hw)
        self._stin(p, tah, b)
        cesta = QPainterPath()
        cesta.addRoundedRect(tah, self.radius, self.radius)
        cesta = cesta.united(self._ocas_cesta(tah))
        p.setPen(QPen(QColor(b["obrys"]), 1.0 / dpr))
        p.setBrush(QColor(b["papir"]))
        p.drawPath(cesta)
        # obsah v souřadnicích těla
        p.translate(t.topLeft())
        px, py = self.vnitrek
        sirka = t.width() - 2 * px
        n, i = len(self.radky), 0
        p.setPen(Qt.NoPen)
        while i < n:            # souvislé řádky příkazu: jeden jemně podbarvený zaoblený blok
            if self.radky[i][1] != KOD:
                i += 1
                continue
            j = i
            while j < n and self.radky[j][1] == KOD:
                j += 1
            p.setBrush(QColor(b["kod"]))
            p.drawRoundedRect(QRectF(px - 4, py + i * self.h_radku - 2, sirka + 8, (j - i) * self.h_radku + 4),
                              5, 5)
            i = j
        for k, (radek, styl) in enumerate(self.radky):
            p.setFont(self.font_tucne if styl is True else self.font_kod if styl == KOD else self.font)
            p.setPen(QColor(b["slaby"] if styl == SLABY else b["text"]))
            p.drawText(QRectF(px, py + k * self.h_radku, sirka, self.h_radku),
                       Qt.AlignVCenter | Qt.AlignLeft, radek)
        p.setFont(self.font_tucne)
        zamceno = self.zamceno()
        for v, rr in self.tlacitka:
            if zamceno:
                fill, txt = QColor(b["zamek"]), QColor(b["zamek_text"])
            else:
                fill = QColor(b[v])
                if self.stisk and self.stisk[1] == v:
                    fill = fill.darker(115)
                elif self.nad == v:
                    fill = fill.lighter(112)
                txt = QColor(b["svetly"])
            p.setPen(Qt.NoPen)
            p.setBrush(fill)
            p.drawRoundedRect(QRectF(rr.x(), rr.y(), rr.width(), rr.height()), 6, 6)
            p.setPen(txt)
            p.drawText(rr, Qt.AlignCenter, POPISKY[v])
        if zamceno and not self.pruh.isEmpty():     # proužek: jak dlouho ještě nejde zmáčknout
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(b["pruh"]))
            p.drawRoundedRect(QRectF(self.pruh), 1, 1)
            plny = self._zamek_podil() * self.pruh.width()
            if plny > 0:
                p.setBrush(QColor(b["pruh_plny"]))
                p.drawRoundedRect(QRectF(self.pruh.x(), self.pruh.y(), plny, self.pruh.height()), 1, 1)

    def paintEvent(self, _):
        if self.rezim is None:
            return
        p = QPainter(self)
        if self.vzhled == PIXEL:
            self._kresli_pixel(p)
        else:
            self._kresli_moderni(p)
        p.end()

    # --- myš ---

    def _tlacitko(self, pos):
        pos = pos - self.telo.topLeft()
        for v, r in self.tlacitka:
            if r.contains(pos):
                return v
        return None

    def mouseMoveEvent(self, e):
        nad = self._tlacitko(e.position().toPoint())
        if nad != self.nad:
            self.nad = nad
            self.update()

    def leaveEvent(self, _):
        if self.nad is not None:
            self.nad = None
            self.update()

    def mousePressEvent(self, e):
        self.stisk = None
        if e.button() != Qt.LeftButton or self.rezim != POVOLENI or self.zamceno():
            return
        v = self._tlacitko(e.position().toPoint())
        if v is not None:
            self.stisk = (self.id, v)

    def mouseReleaseEvent(self, e):
        """Rozhoduje uvolnění nad tlačítkem, kde začal stisk, u téhož požadavku."""
        stisk, self.stisk = self.stisk, None
        if e.button() != Qt.LeftButton or stisk is None or self.rezim != POVOLENI or self.zamceno():
            return
        if stisk != (self.id, self._tlacitko(e.position().toPoint())):
            return
        self.skryj()
        self.rozhodnuti.emit(*stisk)

    def mouseDoubleClickEvent(self, e):
        """Druhý stisk dvojkliku nic nerozhoduje (výchozí QWidget by ho poslal jako stisk)."""
        self.stisk = None

    def showEvent(self, e):
        self._vstup()
        self.zobrazeno = self.cas()         # moderni: náběh z průhledna
        if self.vzhled == MODERNI:
            self._animace.start()
        if self.rezim == POVOLENI:
            self.zamkni()
        super().showEvent(e)

    def moveEvent(self, e):
        """Skok polohy (v docku posun sousední buňkou) = pod myší může být jiné tlačítko."""
        d = e.pos() - e.oldPos()
        if self.isVisible() and self.rezim == POVOLENI and abs(d.x()) + abs(d.y()) >= SKOK * self.scale:
            self.zamkni()
        super().moveEvent(e)
