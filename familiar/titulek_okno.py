# Okno překryvu titulkové lišty terminálu (vrstva titulek, docs/titulky.md) a jeho správa v režimu perch.
#
#   Okno     průhledné bezrámečkové okno familiara s titulkem "familiar-titulek|<pid terminálu>|<číslo>|<šířka>";
#            myš jím prochází (Qt.WindowTransparentForInput), polohu mu dá perch.js / rozmisteni.py
#            (vycentrované na liště terminálu), velikost si nastaví samo podle hlášení "lista"
#   Titulky  okna pro terminály postaviček (Perches), text a styl každý snímek, zápis do skutečného
#            titulku (prepsat), přepisy oken (titulek.Prepisy) a uživatelské styly za běhu
#
# Tok dat: perch.js ohlásí lištu terminálu (PerchZpravy.lista: geometrie, volná šířka mezi
# postavičkami, aktivita, text titulku terminálu) → Titulky.snimek: téma z titulku (u prepsat
# bez vlastního zapsaného textu), styl (přepis okna nebo [titulek] styl) s reakcemi na stav
# a náladu, kontext a šablona → text → velikost okna (obsah, nejvýš volno a max_sirka lišty)
# → Okno.nastav překreslí jen při změně (u animace, když smí, jen při změně fáze obrazu: Kresba.faze;
# hýbe-li se jen ikona stavu, jen její oblast nad uloženým podkladem).
# Na jednom terminálu může sedět víc postaviček (víc procesů jednoho emulátoru, třeba záložky
# Konsole): titulek patří té, která naposledy dostala událost (poslední v Familiar.udalosti).
# Titulek okna je pak titulek aktivní záložky, o které familiar neví, která to je: za téma se
# nebere (téma zůstane z doby, kdy na terminálu seděla jediná postavička) a s Claude Code se
# nepřetahuje. Stav zápisu (prepsat) je zvlášť pro každý proces (každá záložka má svoje tty).
# Naše texty (všechny zapsané, i předchozím daemonem: titulky_zapsane.json vedle přepisů)
# se za téma nikdy neberou. Terminál, který zapsaný titulek neukáže (tmux, screen, vypnutý
# dynamický titulek), dostane zápis jen párkrát s rostoucím odstupem.
# Jeden společný časovač: do nejbližší změny fáze obrazu některého okna, nejméně [titulek] snimek_ms
# a nejvýš KLID_MS; mezi plnými průchody (nejvýš po LOGIKA_S, hned při změně stavu a lišty) jen čas animace.
import dataclasses, json, logging, math, os, re, select, time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QFontMetricsF, QGuiApplication, QImage, QPainter, QRegion
from PySide6.QtWidgets import QWidget

from familiar import fsm, paths, titulek
from familiar.titulek_kresba import Kresba, barva_listy, pismo_listy

FLAGS = Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool     # jako dock.FLAGS
VYSKA = 28          # výška okna, než perch.js ohlásí lištu (Breeze)
SIRKA_MIN = 24      # menší místo na liště = titulek se nekreslí (původní text zůstane vidět)
KLID_MS = 200       # nejdelší perioda časovače: nic neanimuje nebo je v klidové fázi (změny textu a stavu)
LOGIKA_S = 0.18     # plný průchod okna (text, styl, rozměr, zápis) nejvýš po tolika s bez změny stavu a lišty
PRECHOD_S = 0.24    # přechod obsahu při změně textu nebo stylu a prolnutí při prvním zobrazení
POSUN = 0.18        # část výšky lišty: při změně textu starý obraz odjede nahoru, nový přijede zdola
KONTROLA_S = 0.5    # přepisy oken a adresář stylů nejvýš tak často (jako dock.WATCH_MS)
UKLID_S = 5.0       # úklid přepisů mrtvých procesů (jako hub.REAP_S)
PRETAHOVANI_S = 1.0     # prepsat: po přepisu od Claude Code znovu zapsat nejdřív po tolika s
ZMENA_S = 0.25      # prepsat: vlastní změnu textu zapsat nejdřív po tolika s od posledního zápisu
PUVODNI_OKRAJ = 12  # px kolem odhadnuté šířky původního textu lišty (zakrýt ho celý)
OSC_MAX = 240       # nejvýš znaků textu v OSC 2
OVERENI_S = 0.5     # prepsat: titulek stejný jako při zápisu i po tolika s = terminál zápis neukázal
POKUSY_MAX = 6      # prepsat: tolikrát neukázaný zápis stejného textu (odstup 1, 2, 4… s), pak přestat
ZAPIS_S = 0.05      # zápis OSC 2 do plného tty: dopsat nejvýš tolik s (pak aspoň ukončit sekvenci)
ZAPSANE_TEXTU = 8   # naše texty na proces (titulky_zapsane.json)
ZAPSANE_PIDU = 64   # nejvýš procesů v titulky_zapsane.json (nejstarší vypadnou)
NEMENNE_MAX = 32    # titulky terminálu, které se po zápisu nezměnily (nejsou téma)
lg = logging.getLogger("familiar.titulek_okno")


def hodiny():
    """Čas pro animace a přechody. Jediný zdroj, testy ho nahradí (časovač se nemusí čekat)."""
    return time.monotonic()


def _ease(x):
    """Ease-out (kubická): rychlý začátek, jemné dojetí."""
    return 1.0 - (1.0 - x) ** 3

_PTS = re.compile(r"/dev/pts/\d+")
_RIDICI = re.compile("[\x00-\x1f\x7f-\x9f]")
_nahlaseno = set()      # (pid, druh) chyb zápisu do tty, které už jsou v logu


def _jednou(pid, druh, zprava, *args):
    if (pid, druh) not in _nahlaseno:
        _nahlaseno.add((pid, druh))
        lg.info(zprava, *args)


def tty_procesu(pid):
    """/dev/pts/N, na který píše proces pid (stdin, stdout nebo stderr), nebo None."""
    for fd in (0, 1, 2):
        try:
            cil = os.readlink(f"/proc/{pid}/fd/{fd}")
        except OSError:
            continue
        if _PTS.fullmatch(cil):
            return cil
    return None


def osc_text(text):
    """Text tak, jak jde do OSC 2: bez řídicích znaků (ESC, BEL ani C1 nesmí sekvenci ukončit),
    nejvýš OSC_MAX znaků. Totéž pak terminál ukáže v titulku."""
    return _RIDICI.sub(" ", str(text or ""))[:OSC_MAX]


def osc_titulek(text):
    """OSC 2 (titulek okna) s textem osc_text."""
    return b"\x1b]2;" + osc_text(text).encode("utf-8", "replace") + b"\x07"


def _dopis(fd, data, limit=ZAPIS_S):
    """Zapíše data do neblokujícího fd celá (částečný zápis do plného tty dopíše, select na zápis),
    nejvýš `limit` s. → kolik bajtů se zapsalo. Počet kol je omezený i bez hodin (testy je zastaví)."""
    hotovo, konec = 0, time.monotonic() + limit
    for _ in range(200):
        try:
            hotovo += os.write(fd, data[hotovo:])
        except (BlockingIOError, InterruptedError):
            pass
        if hotovo >= len(data):
            break
        zbyva = konec - time.monotonic()
        if zbyva <= 0:
            break
        try:
            select.select([], [fd], [], min(zbyva, 0.01))
        except (OSError, ValueError):
            break
    return hotovo


def _zapis_osc(fd, data):
    """OSC 2 celé; když nejde dopsat, aspoň ukončovací BEL (neukončená sekvence by pohltila
    výstup Claude Code jako text titulku). → celé zapsané?"""
    n = _dopis(fd, data)
    if n >= len(data):
        return True
    if n > 0:
        _dopis(fd, b"\x07", ZAPIS_S / 2)
    return False


def zapis_titulek(pid, text, cesta=None):
    """Zapíše text do skutečného titulku terminálu procesu pid (OSC 2 do jeho tty). Jen do tty
    uživatele, bez blokování a bez převzetí terminálu; chyba se zaloguje jednou a vrátí False."""
    cesta = cesta or tty_procesu(pid)
    if cesta is None:
        _jednou(pid, "tty", "titulek: tty procesu %s nenalezeno, do titulku nezapisuji", pid)
        return False
    try:
        if os.stat(cesta).st_uid != os.getuid():
            _jednou(pid, "uid", "titulek: %s nepatří uživateli, do titulku nezapisuji", cesta)
            return False
        fd = os.open(cesta, os.O_WRONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            cele = _zapis_osc(fd, osc_titulek(text))
        finally:
            os.close(fd)
    except OSError as e:
        _jednou(pid, "zapis", "titulek: zápis do %s selhal (%s)", cesta, type(e).__name__)
        return False
    if not cele:
        _jednou(pid, "plne", "titulek: tty %s je plné, titulek se nezapsal celý", cesta)
    return cele


def _wayland():
    return QGuiApplication.platformName().startswith("wayland")


def _dalsi_cislo():
    """Číslo okna ze stejné řady jako okna postaviček: zprávy z perch.js (orez) se nepletou."""
    from familiar import dock
    dock.Perch.pocet += 1
    return dock.Perch.pocet


class Okno(QWidget):
    """Překryv titulkové lišty jednoho terminálu. Kreslí titulek_kresba.Kresba; pod textem celé okno
    (aspoň tak široké jako původní text lišty) vyplní barvou lišty z motivu, aby původní text
    KWinu nevykukoval – i u stylu s pozadím „zadne“ (zakryt=False jen u „zadne“ s prepsat, kdy je
    původní text náš vlastní)."""

    def __init__(self, term, cislo=None):
        super().__init__(None, FLAGS | Qt.WindowDoesNotAcceptFocus | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)    # X11; na Waylandu fokus vrací perch.js
        self.term = term
        self.cislo = cislo if cislo is not None else _dalsi_cislo()
        self.kresba = Kresba()
        self.klic_stylu, self._zmena_stylu = None, False
        self.text, self.aktivni, self.t = "", True, 0.0
        self.zakryt = True          # pod textem vyplnit okno barvou lišty
        self.dx, self.tx, self.tw = None, 0, None   # poloha od kraje lišty (None = střed), kde je text
        self.orez = QRegion()
        self.prekresleni = 0        # počet paintEvent (testy)
        self._smi = False           # přechody smí (animace a ne soustředění) podle posledního volání
        self._prechod = None        # začátek přechodu (hodiny()), None = klid
        self._stary, self._stary_cx = None, 0.0     # starý obraz (QImage) a střed jeho textu
        self._posun = False         # přechod se změnou textu (jinak jen prolnutí)
        self._zachyceno = False     # starý obraz je odchycen pro změnu v tomto volání
        self._faze = None           # (klíč textu, klíč ikony) naposledy kresleného obrazu (Kresba.faze)
        self._animuje = False       # animuje podle posledního volání nastav
        self.za = math.inf          # za kolik s se obraz nejdřív změní (0 = každý snímek), pro časovač
        self._podkladem = False     # hýbe se jen ikona: kreslí se podklad (vše kromě ikony) + ikona
        self._podklad = None        # (QImage, QRect ikony) podkladu, dokud se nezmění fáze textu
        self.podpis = None          # Titulky: (kdy, podpis) posledního plného průchodu
        self.setFixedSize(1, VYSKA)
        self._title()
        self._vstup()

    def _title(self):
        poloha = "" if self.dx is None else f"|{self.dx}|{self.tx}|{self.tw}"
        self.setWindowTitle(f"familiar-titulek|{self.term or 0}|{self.cislo}|{self.width()}{poloha}")

    def _vstup(self):
        """Myš projde celým oknem: WindowTransparentForInput (Wayland: prázdná vstupní oblast, X11:
        prázdný vstupní tvar). Na Waylandu pro jistotu i maska mimo okno jako Perch._input; na X11
        by maska ořízla i obraz."""
        if _wayland():
            if self.windowHandle() is None:
                self.create()
            self.windowHandle().setMask(QRegion(-1, -1, 1, 1))

    def nastav_styl(self, styl, klic_stylu, prechod=False):
        """Efektivní styl (klíč = jeho identita, styl se porovnává jen podle něj). → změna? Starý obraz
        se odchytí dřív, než se styl změní (kresba drží jen jeden styl)."""
        if klic_stylu == self.klic_stylu:
            return self._zmena_stylu
        self._zachyt(prechod)
        self.klic_stylu, self._zmena_stylu = klic_stylu, True
        self.kresba.nastav_styl(styl)
        return True

    def nastav(self, text, styl, klic_stylu, aktivni, sirka, vyska, t, animuje, zakryt=True, poloha=None,
               prechod=False):
        """Nový stav okna; překreslí jen při změně (animující styl, jen když se změní fáze obrazu:
        Kresba.faze; hýbe-li se jen ikona stavu, jen její oblast). poloha = (dx, tx, tw):
        okno dx px od levého kraje lišty, text od tx šířky tw (zbytek okna jen zakrývá původní text
        lišty); None = text přes celé okno, perch.js ho vycentruje. prechod = přechody smí: změna textu
        nebo stylu pak přejde ze starého obrazu do nového, jinak skokem. → překresleno?"""
        sirka, vyska = max(1, int(sirka)), max(1, int(round(vyska)))
        dx, tx, tw = (None, 0, None) if poloha is None else (int(poloha[0]), int(poloha[1]), int(poloha[2]))
        self._smi = prechod
        zmena = zmena_stylu = self.nastav_styl(styl, klic_stylu, prechod)
        zmena_textu = text != self.text
        if zmena_textu:
            self._zachyt(prechod)       # starý text ještě v okně, starý střed (před změnou rozměru)
        if (sirka, vyska, dx, tx, tw) != (self.width(), self.height(), self.dx, self.tx, self.tw):
            if (sirka, vyska) != (self.width(), self.height()):
                self.setFixedSize(sirka, vyska)
            self.dx, self.tx, self.tw = dx, tx, tw
            self._title()       # perch.js okno posadí podle šířky a polohy v titulku
            zmena = True
        if zmena_textu or aktivni != self.aktivni or zakryt != self.zakryt:
            self.text, self.aktivni, self.zakryt = text, aktivni, zakryt
            self.kresba.zakryva = zakryt
            zmena = True
        if not prechod:
            self._prechod, self._stary = None, None     # přechody se nesmí: rozběhlý se zruší (skok)
        elif (zmena_stylu or zmena_textu) and self._zachyceno:
            self._posun, self._prechod = zmena_textu, hodiny()
        if self._prechod is not None:
            zmena = True                                # přechod se kreslí každý snímek
            if hodiny() - self._prechod >= PRECHOD_S:
                self._prechod, self._stary = None, None     # doběhl: klid, starý obraz se uvolní
        # fáze obrazu v čase t: stejná = stejný obraz (t se pamatuje i tak, expose nakreslí aktuální)
        kt, ki, za = self.kresba.faze(t, aktivni) if animuje and text else (("klid",), ("klid",), math.inf)
        jen_ikona = False
        if (kt, ki) != self._faze:
            if not zmena and self._faze is not None and kt == self._faze[0]:
                jen_ikona = True
            else:
                zmena = True
        self._faze, self._animuje = (kt, ki), animuje
        self.za = 0.0 if self._prechod is not None else za
        self._podkladem = bool(animuje and text and ki[0] == "ikona" and kt[0] != "t" and self.kresba.pixelovat <= 1)
        self.t, self._zmena_stylu, self._zachyceno = t, False, False
        if zmena:
            self._podklad = None        # platí jen pro tento text, styl, rozměr a fázi textu (ne až podle
            self.update()               # velikosti překreslované oblasti: ta u úzkého okna nic neřekne)
        elif jen_ikona:
            obl = self._oblast_ikony()
            if obl is None:
                self.update()
            else:
                self.update(obl)
            zmena = True
        return zmena

    def cas(self, t):
        """Snímek beze změny textu, stylu, rozměru i lišty (Titulky mezi plnými průchody): jen nový čas
        animace a běžící přechod. → animuje nebo přechází (časovač má jet podle self.za)"""
        poloha = None if self.dx is None else (self.dx, self.tx, self.tw)
        self.nastav(self.text, None, self.klic_stylu, self.aktivni, self.width(), self.height(), t,
                    self._animuje, self.zakryt, poloha, self._smi)
        return self._animuje or self.prechazi()

    def _oblast_textu(self):
        return QRectF(self.rect()) if self.tw is None else QRectF(self.tx, 0, self.tw, self.height())

    def _oblast_ikony(self):
        """Oblast okna s ikonou stavu (z posledního kreslení), nebo None (není samostatně)."""
        obl = self.kresba.oblast_ikony(self._oblast_textu())
        return None if obl is None else obl.toAlignedRect().intersected(self.rect())

    def prechazi(self):
        """Přechod právě běží: časovač má jet rychle a okno se kreslí každý snímek."""
        return self._prechod is not None

    def _zachyt(self, prechod):
        """Odchytí obraz, který je teď vidět (před změnou stylu nebo textu). Uprostřed přechodu je to
        rozpracovaný obraz, takže nová změna naváže bez skoku. Jen když přechod poběží (okno vidět,
        animace smí)."""
        if self._zachyceno or not prechod or not self.isVisible():
            return
        self._zachyceno = True
        obraz = self._skladej(hodiny()) if self._prechod is not None else None
        self._stary = obraz if obraz is not None else self._render()
        self._stary_cx = self._stred()

    def _stred(self):
        """Střed textové oblasti v souřadnicích okna (podle něj se starý obraz vycentruje na nový)."""
        return self.width() / 2 if self.tw is None else self.tx + self.tw / 2

    def _obraz(self):
        """Průhledný obraz ve velikosti okna v pixelech zařízení (devicePixelRatio v obrazu, kreslí se v logických)."""
        dpr = self.devicePixelRatioF()
        img = QImage(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)),
                     QImage.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.transparent)
        return img

    def _render(self, dy=0.0, pruhlednost=1.0):
        """Obsah okna (bez základu lišty a bez ořezu) do průhledného obrazu, svisle posunutého o dy,
        s pruhlednost (přechod)."""
        img = self._obraz()
        p = QPainter(img)
        p.setOpacity(pruhlednost)
        if self.text and self.width() >= SIRKA_MIN:
            self._kresli_obsah(p, dy)
        p.end()
        return img

    def _skladej(self, now):
        """Obraz okna během přechodu, nebo None (klid, kreslí se přímo). Starý obraz mizí (u změny textu
        odjíždí nahoru), nový sílí (u změny textu přijíždí zdola). Obě vrstvy se sečtou v premultiplikovaném
        RGBA, takže každá část mizí a sílí lineárně a neprůhledný základ lišty pod nimi zakryje původní text."""
        if self._prechod is None or now - self._prechod >= PRECHOD_S:
            return None
        e = _ease(max(0.0, (now - self._prechod) / PRECHOD_S))
        h = self.height()
        img = self._obraz()
        if self._stary is not None:
            d = self._stary.devicePixelRatio()
            p = QPainter(img)
            p.setOpacity(1.0 - e)
            dy = -POSUN * h * e if self._posun else 0.0
            p.drawImage(QRectF(self._stred() - self._stary_cx, dy, self._stary.width() / d,
                               self._stary.height() / d), self._stary)
            p.end()
        # průhlednost nové vrstvy až při kreslení (Plus s setOpacity by počítal špatně), pak sečíst
        novy = self._render(POSUN * h * (1.0 - e) if self._posun else 0.0, e)
        p = QPainter(img)
        p.setCompositionMode(QPainter.CompositionMode_Plus)
        p.drawImage(QRectF(0, 0, self.width(), self.height()), novy)
        p.end()
        return img

    def showEvent(self, e):
        super().showEvent(e)
        if self._smi and self.text:         # první zobrazení (i návrat ze schovaného): prolnutí z průhledna
            self._prechod, self._stary, self._posun = hodiny(), None, False
            self.update()

    def nastav_orez(self, rects):
        """Části okna zakryté okny nad terminálem [(x, y, š, v)] od perch.js: nekreslí se."""
        orez = QRegion()
        for r in rects:
            orez = orez.united(QRegion(*r))
        if orez != self.orez:
            self.orez = orez
            self.update()

    def paintEvent(self, e):
        self.prekresleni += 1
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Source)     # snímek přepíše celé okno
        ukaz = bool(self.text) and self.width() >= SIRKA_MIN
        obraz = self._skladej(hodiny())
        if obraz is None and ukaz and self._podkladem:
            self._kresli_podkladem(p, e.rect())
        else:
            self._podklad = None
            p.fillRect(self.rect(), Qt.transparent)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)
            lista = barva_listy(self.aktivni) if ukaz else None
            if obraz is None:
                if ukaz:
                    if self.zakryt:
                        p.fillRect(self.rect(), lista)
                    self._kresli_obsah(p, lista=lista)
            else:           # přechod: základ lišty přes celé okno, pod ním obě vrstvy
                if ukaz and self.zakryt:
                    p.fillRect(self.rect(), lista)
                p.drawImage(QRectF(self.rect()), obraz)
        if not self.orez.isEmpty():
            p.setCompositionMode(QPainter.CompositionMode_Source)
            p.setClipRegion(self.orez)
            p.fillRect(self.rect(), Qt.transparent)
        p.end()

    def _kresli_podkladem(self, p, oblast):
        """Hýbe se jen ikona stavu: podklad (lišta a text bez ikony) se kreslí jen při změně fáze textu
        nebo překreslení celého okna (expose, změna), jinak se z něj obnoví jen oblast ikony a ikona
        se dokreslí. p je v režimu Source."""
        r = self._oblast_textu()
        pk = self._podklad
        if pk is None or pk[1] is None or not pk[1].contains(oblast) or pk[0].size() != self._obraz_velikost():
            img = self._obraz()
            q = QPainter(img)
            lista = barva_listy(self.aktivni)
            if self.zakryt:
                q.fillRect(self.rect(), lista)
            self.kresba.kresli(q, r, self.text, self.t, self.aktivni, lista, ikona=False)
            q.end()
            pk = self._podklad = (img, self._oblast_ikony())
        p.drawImage(QRectF(self.rect()), pk[0])
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        self.kresba.kresli_ikonu(p, r, self.t, self.aktivni)    # False: ikona je už v podkladu (pulz celku)

    def _obraz_velikost(self):
        dpr = self.devicePixelRatioF()
        return QSize(max(1, round(self.width() * dpr)), max(1, round(self.height() * dpr)))

    def _kresli_obsah(self, p, dy=0.0, lista=None):
        """Titulek (Kresba) do p v textové oblasti, svisle posunutý o dy (přechod). Základ lišty kreslí paintEvent."""
        self.kresba.kresli(p, self._oblast_textu().translated(0, dy), self.text, self.t, self.aktivni,
                           lista if lista is not None else barva_listy(self.aktivni))


class _Proces:
    """Co si Titulky pamatují o jednom procesu na terminálu (záložce) mezi snímky."""

    def __init__(self):
        self.tema = ""          # poslední titulek terminálu, který nezapsal familiar (téma od Claude Code)
        self.zapsano = ""       # poslední text zapsaný do jeho tty (prepsat), jako osc_text
        self.cas = float("-inf")    # kdy (time.monotonic)
        self.neukazano = 0      # zápisy stejného textu, které terminál (zatím) neukázal


class _Stav:
    """Co si Titulky pamatují o terminálu mezi snímky."""

    def __init__(self):
        self.procesy = {}       # pid → _Proces (víc záložek jednoho emulátoru)
        self.postavicek = 1     # živých postaviček na terminálu (víc = titulek nepatří jednoznačně té vybrané)
        self.text = ""          # poslední text titulku
        self.ukazal = False     # terminál někdy ukázal některý náš text (zápis OSC 2 se projevuje)
        self.pri_zapisu = None  # titulek terminálu při posledním zápisu (do OVERENI_S po něm), jinak None
        self.cas_zapisu = float("-inf")
        self.nemenne = []       # titulky, které se po našem zápisu nezměnily: nejsou téma (tmux, screen)

    def proces(self, pid):
        return self.procesy.setdefault(pid, _Proces())


def _posledni(fam):
    return fam.udalosti[-1][0] if fam.udalosti else fam.fsm.since


def _zije(pid):
    """Proces běží (i Gemini a Codex, proto ne hub.pid_alive podle jména claude)."""
    try:
        if os.name == "nt":
            from familiar import win
            return win.bezi(int(pid))
        return os.path.isdir(f"/proc/{int(pid)}")
    except (TypeError, ValueError):
        return False


def _klic(text):
    """Text titulku pro porovnání s titulkem od KWinu (jako titulek.je_nas)."""
    return titulek.bez_pripony(text)


def zapsane_path(prepisy_cesta=None):
    """Naše zapsané texty podle procesu (vedle přepisů titulků): $XDG_RUNTIME_DIR/familiar/titulky_zapsane.json."""
    return os.path.join(os.path.dirname(prepisy_cesta or titulek.prepisy_path()), "titulky_zapsane.json")


class Zapsane:
    """Texty, které familiar zapsal do skutečných titulků: {"<pid>": [text, …]} (nejnovější
    poslední). Přežijí i nečistý konec daemonu (SIGKILL), aby nový daemon svůj starý text
    v titulku nevzal za téma. Rozbitý soubor = nic; zápis atomicky (tmp + os.replace)."""

    def __init__(self, cesta):
        self.cesta = cesta
        self.data = {}
        self.klice = set()
        self.nacti()

    def nacti(self):
        try:
            with open(self.cesta, "rb") as f:
                d = json.loads(f.read())
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        self.data = {k: [t for t in v if isinstance(t, str) and t][-ZAPSANE_TEXTU:]
                     for k, v in d.items() if isinstance(k, str) and k.isascii() and k.isdigit()
                     and isinstance(v, list)}
        self.data = dict(list((k, v) for k, v in self.data.items() if v)[-ZAPSANE_PIDU:])
        self._klice()

    def _klice(self):
        self.klice = {_klic(t) for v in self.data.values() for t in v} - {""}

    def pridej(self, pid, text):
        """Zapamatuje (a uloží) text zapsaný do tty procesu pid."""
        k = str(pid)
        v = [t for t in self.data.pop(k, []) if t != text] + [text]
        self.data[k] = v[-ZAPSANE_TEXTU:]       # proces na konec (nejnovější)
        while len(self.data) > ZAPSANE_PIDU:
            del self.data[next(iter(self.data))]
        self._klice()
        self.uloz()

    def uloz(self):
        try:
            if os.path.dirname(os.path.dirname(self.cesta)) == paths.runtime_dir():
                paths.secure_runtime_dir()      # náhradní /tmp/familiar-<uid> jen soukromý
            os.makedirs(os.path.dirname(self.cesta), mode=0o700, exist_ok=True)
            tmp = f"{self.cesta}.tmp{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False)
            os.replace(tmp, self.cesta)
        except OSError as e:
            _jednou(0, "zapsane", "titulek: zapsané titulky nejde uložit (%s)", e)
            return False
        return True


def _jmeno_procesu(pid):
    if os.name == "nt":
        from familiar import win
        if pid and pid < 0:         # terminál určený oknem (win.id_okna)
            return win.WT_PROCES
        return (win.stat(pid) or ("",))[0]
    try:
        with open(f"/proc/{pid}/comm") as f:
            return f.read().strip()
    except OSError:
        return ""


class Titulky:
    """Okna titulku pro terminály postaviček v režimu perch ([titulek] v configu, za běhu).
    Perches volá sync(familiary) každý tik, okna kreslí vlastní časovač (snimek)."""

    def __init__(self, hub, zpravy=None, cfg=None, umistovac=None, prepisy=None, zapis=None):
        from familiar import config
        self.hub, self.zpravy, self.umistovac = hub, zpravy, umistovac
        self.prepisy = prepisy or titulek.Prepisy()
        self.zapis = zapis or zapis_titulek        # testy: náhrada zápisu OSC 2
        self.okna, self.stavy, self.vybrane = {}, {}, {}     # pid terminálu → Okno, _Stav, familiar
        self.zapsane = Zapsane(zapsane_path(self.prepisy.cesta))    # naše texty v titulcích (i z minulého běhu)
        self._styly, self._podpis = None, None
        self._verze_stylu = 0       # +1 při každém přenačtení stylů (klíč efektivního stylu)
        self._kontrola = self._uklid = float("-inf")
        self._eff = {}              # (id stylu, stav, nálada) → (efektivní styl, klíč)
        self._puvodni = {}          # titulek terminálu → odhad šířky jeho textu na liště
        self._terminaly = {}        # pid terminálu → jméno procesu (přípona titulku)
        self.t0 = hodiny()
        self.cfg = None
        self.timer = QTimer()
        self.timer.setTimerType(Qt.PreciseTimer)   # interval míří na začátek fáze (záchvat glitche): nezačít dřív
        self.timer.timeout.connect(self.snimek)
        self.configure(cfg or config.defaults())

    @property
    def zapnuto(self):
        return bool(self.cfg["titulek"]["zapnuto"])

    def configure(self, cfg):
        stary = self.cfg["titulek"] if self.cfg else None
        self.cfg = cfg
        t = cfg["titulek"]
        if stary is not None and stary["prepsat"] and not (t["prepsat"] and t["zapnuto"]):
            self.vrat_titulky()
        if not t["zapnuto"]:
            self._zavri_okna()
            self.timer.stop()
            return
        self._eff.clear()
        for w in self.okna.values():
            w.klic_stylu = None         # styl (i barvy lišty) znovu
            w.podpis = None             # příští snímek plný průchod
        if not self.timer.isActive():
            self.timer.start(KLID_MS)

    def okna_list(self):
        return list(self.okna.values())

    # --- okna podle postaviček ---

    def sync(self, fams, now=None):
        """Okna pro terminály živých postaviček (GONE se nepočítá); na terminálu s víc postavičkami
        vybere tu s poslední událostí. Nové okno ukáže hned (X11: až umísťovač na jeho místě)."""
        if not self.zapnuto:
            return
        vybrane, pidy = {}, {}
        for fam in fams:
            if not fam.term or fam.fsm.state == fsm.GONE:
                continue
            pidy.setdefault(fam.term, set()).add(fam.pid)
            jiny = vybrane.get(fam.term)
            if jiny is None or (_posledni(fam), fam.key) > (_posledni(jiny), jiny.key):
                vybrane[fam.term] = fam
        self.vybrane = vybrane
        for term in set(self.okna) - set(vybrane):
            self._zavri(term)
        for term in vybrane:
            st = self.stavy.setdefault(term, _Stav())
            st.postavicek = len(pidy[term])
            for pid in set(st.procesy) - pidy[term]:     # postavička odešla (zavřená záložka)
                del st.procesy[pid]
            if term not in self.okna:
                w = self.okna[term] = Okno(term)
                self._okno(w, vybrane[term], time.time())
                if self.umistovac is None:
                    w.show()

    def _zavri(self, term):
        w = self.okna.pop(term, None)
        st = self.stavy.pop(term, None)
        if st is not None:
            self._vrat(st, term)
        if w is not None:
            w.close()
            w.deleteLater()

    def _zavri_okna(self):
        for term in list(self.okna):
            self._zavri(term)

    def close(self):
        self.timer.stop()
        self._zavri_okna()

    # --- snímek ---

    def snimek(self, now=None):
        now = time.time() if now is None else now
        mono = hodiny()
        if mono - self._kontrola >= KONTROLA_S:
            self._kontrola = mono
            self._zkontroluj_soubory()
        if mono - self._uklid >= UKLID_S and self.prepisy.data:
            self._uklid = mono
            mrtve = self.prepisy.uklid([p for p in self.prepisy.data if _zije(p)])
            if mrtve:
                lg.info("přepisy titulků mrtvých procesů smazány: %s", ", ".join(mrtve))
        za = math.inf           # za kolik s se nejdřív změní obraz některého okna
        for term, w in list(self.okna.items()):
            fam = self.vybrane.get(term)
            if fam is not None:
                try:
                    if self._okno_snimek(w, fam, now, mono):
                        za = min(za, w.za)
                except Exception:
                    lg.exception("titulek okna terminálu %s selhal", term)
        ms = self._interval(za)
        if self.timer.isActive() and self.timer.interval() != ms:
            self.timer.setInterval(ms)

    def _interval(self, za):
        """Perioda časovače: do nejbližší změny obrazu (za s; 0 = plynulá animace nebo přechod), nejméně
        snimek_ms (nejvyšší snímková frekvence) a nejvýš KLID_MS (změny textu, stavu a lišty)."""
        snimek = self.cfg["titulek"]["snimek_ms"]
        klid = max(KLID_MS, snimek)
        if za == math.inf:
            return klid
        return max(snimek, min(klid, math.ceil(za * 1000) + 1))     # +1 ms: probudit se až po změně

    def _okno_snimek(self, w, fam, now, mono):
        """Snímek okna: plný průchod (_okno), nebo jen nový čas animace (Okno.cas), když od plného
        průchodu neuběhlo LOGIKA_S a nezměnila se vybraná postavička, její stav a nálada, lišta, styl
        ani config. Plný průchod (text, styl, rozměr, zápis do titulku) tak běží nejvýš jednou za
        KLID_MS i při animaci, změna stavu a lišty se projeví hned. → animuje nebo přechází"""
        lista = self._lista(w)
        podpis = (fam, titulek.stav_a_nalada(fam), lista)
        pred = getattr(w, "podpis", None)
        if (pred is None or w.klic_stylu is None or mono - pred[0] >= LOGIKA_S or pred[1][0] is not fam
                or pred[1][1:] != podpis[1:]):
            w.podpis = (mono, podpis)
            return self._okno(w, fam, now)
        self._orez(w)
        if lista is not None and lista["skryto"]:
            return False
        smi = self.cfg["titulek"]["animace"] and not self.cfg["soustredeni"]
        return w.cas((hodiny() - self.t0) if smi else 0.0)

    def _zkontroluj_soubory(self):
        """Přepisy oken (familiar titulek, nabídka, editor) a adresář uživatelských stylů. Změna = příští
        snímek všech oken plný průchod."""
        zmena = False
        try:
            zmena = bool(self.prepisy.obnov())
        except Exception:
            lg.exception("přepisy titulků nejdou načíst")
        podpis = titulek.styly_podpis()
        if podpis != self._podpis:
            self._podpis, self._styly = podpis, None
            self._verze_stylu += 1
            self._eff.clear()
            zmena = True
        if zmena:
            for w in self.okna.values():
                w.podpis = None

    def styly(self):
        if self._styly is None:
            chyby = []
            self._styly = titulek.styly(chyby)
            for c in chyby:
                lg.warning("styl titulku: %s", c)
        return self._styly

    def styl_id(self, fam):
        """Id stylu, kterým se kreslí okno familiara (přepis okna, jinak [titulek] styl, jinak nativni)."""
        sid = self.prepisy.pro(fam.pid).get("styl") or self.cfg["titulek"]["styl"]
        return sid if sid in self.styly() else "nativni"

    def _efektivni(self, sid, fam):
        stav, nalada = titulek.stav_a_nalada(fam)
        klic = (sid, stav, nalada)
        if klic not in self._eff:
            if len(self._eff) > 200:
                self._eff.clear()
            self._eff[klic] = (titulek.efektivni(self.styly()[sid], stav, nalada), (klic, self._verze_stylu))
        return self._eff[klic]

    def _lista(self, w):
        return self.zpravy.listy.get(str(w.cislo)) if self.zpravy is not None else None

    def _terminal(self, term):
        if term not in self._terminaly:
            self._terminaly[term] = _jmeno_procesu(term)
        return self._terminaly[term]

    def text(self, fam, now=None, caption=None):
        """Text titulku familiara teď (nabídka: předvyplnění vlastního textu)."""
        now = time.time() if now is None else now
        st = self.stavy.get(fam.term) or _Stav()
        if caption is None:
            w = self.okna.get(fam.term)
            lista = self._lista(w) if w is not None else None
            caption = lista["titulek"] if lista else ""
        styl, _ = self._efektivni(self.styl_id(fam), fam)
        return self._text(fam, st, caption, styl, now)[0]

    def je_nas(self, caption, terminal="", prazdne=""):
        """Titulek terminálu je text, který tam zapsal familiar (kterýkoli zapsaný, i předchozím
        daemonem), nebo náš text bez tématu (`prazdne`: po pádu daemonu, který texty neuložil)."""
        k = titulek.bez_pripony(caption, terminal)
        return bool(k) and (k in self.zapsane.klice or k == _klic(prazdne))

    def _text(self, fam, st, caption, styl, now):
        """→ (text pro titulek terminálu, text pro kreslení okna). Když styl ukazuje indikator, kreslí se
        bez znakové ikony stavu (ikonu kreslí Kresba jako vektor); pevný text z přepisu jde doslova."""
        terminal = self._terminal(fam.term)
        pr = st.proces(fam.pid)
        prepis = self.prepisy.pro(fam.pid)
        sablona = self.cfg["titulek"]["sablona"]
        ktx = titulek.kontext_z(fam, now, self.cfg, "", styl.get("ikona", ""))
        kx = dataclasses.replace(ktx, ikona="") if styl.get("indikator", {}).get("druh", "zadny") != "zadny" else ktx
        prazdne = titulek.text_okna(sablona, ktx, prepis)      # náš text bez tématu
        if caption:
            if self.je_nas(caption, terminal, prazdne):
                st.ukazal = True
                caption = pr.tema           # náš zapsaný text: téma zůstává od Claude Code
            elif st.postavicek > 1 or caption in st.nemenne:
                caption = pr.tema           # titulek jiné záložky / terminál zápisy neukazuje: není téma
            else:
                pr.tema = caption
        if caption.strip().lower() in (terminal.lower(), titulek.NAZVY_TERMINALU.get(terminal, terminal).lower()):
            caption = ""        # výchozí titulek terminálu („kitty“) není téma
        tema = titulek.tema_z_titulku(caption)
        if not tema:
            return prazdne, titulek.text_okna(sablona, kx, prepis)
        return (titulek.text_okna(sablona, dataclasses.replace(ktx, tema=tema), prepis),
                titulek.text_okna(sablona, dataclasses.replace(kx, tema=tema), prepis))

    def _over_zapis(self, st, caption):
        """Titulek, který zůstal stejný jako při našem zápisu i OVERENI_S po něm, na terminálu,
        který náš text nikdy neukázal (tmux, screen, vypnutý dynamický titulek): není téma."""
        if st.pri_zapisu is None or not caption:
            return
        if caption != st.pri_zapisu or st.ukazal:
            st.pri_zapisu = None
        elif hodiny() - st.cas_zapisu >= OVERENI_S:
            st.pri_zapisu = None
            if caption not in st.nemenne:
                st.nemenne = (st.nemenne + [caption])[-NEMENNE_MAX:]
            for pr in st.procesy.values():
                if pr.tema == caption:
                    pr.tema = ""

    def _okno(self, w, fam, now):
        """Jeden snímek okna; → animuje (časovač má jet rychle)."""
        t_cfg = self.cfg["titulek"]
        st = self.stavy.setdefault(w.term, _Stav())
        lista = self._lista(w)
        caption = lista["titulek"] if lista else ""
        styl, klic = self._efektivni(self.styl_id(fam), fam)
        smi = t_cfg["animace"] and not self.cfg["soustredeni"]
        if t_cfg["prepsat"]:
            self._over_zapis(st, caption)
        text, kresli = self._text(fam, st, caption, styl, now)
        st.text = text
        if t_cfg["prepsat"] and (lista is not None or self.zpravy is None):
            self._prepis(st, fam, text, caption)    # až s titulkem od perch.js: jinak by se téma CC ztratilo
        self._orez(w)
        if lista is not None and lista["skryto"]:
            return False        # mimo obrazovku: nic nekreslit
        vyska = lista["vyska"] if lista else (w.height() or VYSKA)
        aktivni = lista["aktivni"] if lista else True
        w.nastav_styl(styl, klic, smi)  # velikost obsahu už podle nového stylu; starý obraz se odchytí před ním
        zakryt = not (w.kresba.pozadi == "zadne" and t_cfg["prepsat"])
        if lista and lista.get("kryt") == (0, 0):       # lišta se záložkami (Windows Terminal): není co zakrývat
            zakryt = False
        sirka, poloha = self._rozvrh(w.kresba, kresli, caption, vyska, lista, zakryt)
        animuje = bool(smi and kresli and w.kresba.animuje and (aktivni or not w.kresba.jen_aktivni))
        t = (hodiny() - self.t0) if smi else 0.0
        w.nastav(kresli, styl, klic, aktivni, sirka, vyska, t, animuje, zakryt, poloha, prechod=smi)
        return animuje or w.prechazi()

    def _orez(self, w):
        if self.zpravy is not None:
            w.nastav_orez(self.zpravy.orezy.get(str(w.cislo), ()))

    def orezy(self):
        """Ořez všech oken podle zpráv z perch.js hned (Perches.tick), ne až v příštím snímku:
        okno tažené přes lištu nesmí být ani chvíli pod překryvem."""
        for w in self.okna.values():
            self._orez(w)

    def _sirka(self, kresba, text, caption, vyska, lista):
        """Šířka okna: obsah (nebo celá lišta u pozadí přes celou) nejvýš max_sirka lišty, ale vždy
        aspoň přes původní text lišty (jinak by po stranách vykukoval); nejvýš volné místo mezi
        postavičkami a tlačítky."""
        if not text:
            return 1
        obsah = kresba.velikost(text, vyska)[0]
        if lista is not None and kresba.pres_celou:
            obsah = lista["sirka"]
        if lista is not None:
            obsah = min(obsah, int(self.cfg["titulek"]["max_sirka"] * lista["sirka"]))
        sirka = max(obsah, self._sirka_puvodniho(caption))
        if lista is not None:
            sirka = min(sirka, lista["volno"])
        return sirka if sirka >= SIRKA_MIN else 1

    def _rozvrh(self, kresba, text, caption, vyska, lista, zakryt=True):
        """Šířka okna a (dx, tx, tw), nebo None (vycentruje perch.js, šířka z _sirka). Text je ve
        volném místě (na střed lišty, jinak posunutý do volna jako u Breeze), obsah nejvýš
        max_sirka lišty a volno. Okno navíc zakryje odhad, kde KWin kreslí původní text lišty
        (vycentrovaný v k1–k2, i pod postavičkou: ta je nad oknem titulku), ať nikde nevykukuje
        a styl nepotřebuje vlastní pozadí."""
        if lista is None or lista.get("od") is None or not text:
            return self._sirka(kresba, text, caption, vyska, lista), None
        sirka_listy = lista["sirka"]
        obsah = sirka_listy if kresba.pres_celou else kresba.velikost(text, vyska)[0]
        tw = min(obsah, int(self.cfg["titulek"]["max_sirka"] * sirka_listy), lista["volno"])
        if tw < SIRKA_MIN:
            return 1, None
        lo, stred = lista["od"], sirka_listy / 2
        tx = int(round(max(lo, min(stred - tw / 2, lo + lista["volno"] - tw))))
        a, b = tx, tx + tw
        if zakryt and lista.get("kryt"):
            k1, k2 = lista["kryt"]
            pw = min(self._sirka_puvodniho(caption), max(0, k2 - k1))
            if pw > 0:
                cx = max(k1, min(stred - pw / 2, k2 - pw))
                a, b = min(a, int(math.floor(cx))), max(b, int(math.ceil(cx + pw)))
        return b - a, (a, tx - a, tw)

    def _sirka_puvodniho(self, caption):
        if not caption:
            return 0
        if caption not in self._puvodni:
            if len(self._puvodni) > 200:
                self._puvodni.clear()
            self._puvodni[caption] = int(QFontMetricsF(pismo_listy()).horizontalAdvance(caption)) + 2 * PUVODNI_OKRAJ
        return self._puvodni[caption]

    # --- zápis do skutečného titulku (prepsat) ---

    def _prepis(self, st, fam, text, caption):
        """Zapíše text do titulku terminálu (tty procesu fam), když se změnil (nejdřív ZMENA_S po
        posledním zápisu), nebo když ho Claude Code přepsal: proti přetahování s odstupem
        PRETAHOVANI_S, který roste, dokud terminál zápis neukáže; po POKUSY_MAX neukázaných
        zápisech stejného textu přestane (do změny textu). S víc postavičkami na terminálu se
        nepřetahuje (titulek může být z jiné záložky)."""
        text = osc_text(text)
        if not text:
            return
        terminal = self._terminal(fam.term)
        pr = st.proces(fam.pid)
        if caption and pr.zapsano and titulek.bez_pripony(caption, terminal) == _klic(pr.zapsano):
            pr.neukazano = 0        # terminál náš text ukazuje
        mono = hodiny()
        if text == pr.zapsano:
            if not caption or self.je_nas(caption, terminal) or st.postavicek > 1:
                return
            if pr.neukazano >= POKUSY_MAX:
                _jednou(fam.pid, "neukazuje", "titulek: terminál procesu %s zapsaný titulek neukazuje "
                        "(tmux, screen?), zápis neopakuji do změny textu", fam.pid)
                return
            if mono - pr.cas < PRETAHOVANI_S * 2 ** max(0, pr.neukazano - 1):
                return
        else:
            if mono - pr.cas < ZMENA_S:
                return
            pr.neukazano = 0
        pr.cas = st.cas_zapisu = mono
        st.pri_zapisu = (caption or None) if st.postavicek == 1 else None     # víc záložek: titulek může být cizí
        if self.zapis(fam.pid, text):
            pr.neukazano += 1
            if text != pr.zapsano:
                pr.zapsano = text
                self.zapsane.pridej(fam.pid, text)

    def _vrat(self, st, term):
        """Titulek zpět každému procesu, do jehož tty se psalo: jeho poslední téma od Claude Code
        (bez přípony terminálu), nebo prázdný."""
        terminal = self._terminal(term)
        for pid, pr in st.procesy.items():
            if pr.zapsano and _zije(pid):
                text = titulek.bez_pripony(pr.tema, terminal)
                if text.lower() in (terminal.lower(), titulek.NAZVY_TERMINALU.get(terminal, terminal).lower()):
                    text = ""       # výchozí titulek terminálu: prázdný ho vrátí
                self.zapis(pid, text)
            pr.zapsano, pr.cas, pr.neukazano = "", float("-inf"), 0
        st.pri_zapisu = None

    def vrat_titulky(self):
        """Vypnutí prepsat nebo konec daemonu: všem terminálům vrátit jejich titulek."""
        for term, st in self.stavy.items():
            self._vrat(st, term)
