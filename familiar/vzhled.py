# Moderní vzhled postavičky (volby [vzhled] v configu): ostré škálování snímku na necelé měřítko,
# jemný stín pod siluetou, přechody příchodu a odchodu, měřič kontextu a štítek „+N“ jako pilulky.
# Obrazy se počítají jednou a drží v cache SPRITY (klíč: snímek, měřítko, dpr, zrcadlení); na
# snímek se jen kreslí. Modul nezná okna ani hub: dock.py a Perch ho volají. Bez Qt widgetů,
# takže jde testovat i offscreen. Hodnoty „pixel“ a false dávají dnešní kreslení.
import math
from collections import OrderedDict

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QImage, QLinearGradient, QPainter, QPainterPath, QPen

from familiar.fsm import GONE
from familiar.titulek_kresba import rozmaz

PIXEL = {"styl": "pixel", "skalovani": "pixel", "stin": False, "prechody": False}   # dnešní kreslení
PRISEL_S = 0.22         # příchod: prolnutí z průhledna (ease-out) a vynoření zdola
PRISEL_PX = 4           # o kolik px zdola (× jednotka); pod oknem se nevykreslí, tedy jen „vyjede“
ODCHOD_S = 0.6          # odchod: prolnutí do průhledna v závěru [postavicka] odchod_s (nejvýš tolik)
STIN_KRYTI = 0.33       # krytí stínu (silueta je tmavá, rozmazaná a posunutá dolů)
STIN_ROZMAZ = 1.2       # poloměr rozmazání stínu v px obrazovky na jednotku měřítka × dpr
STIN_POSUN = 0.7        # posun stínu dolů, stejná jednotka
STIN_VYTRACENI = 2.5    # stín se k hranám okna vytrácí na délce tolika poloměrů rozmazání
STIN_KONTAKT = 0.6      # střed kontaktní elipsy tolik délek vytracení nad spodní hranou
# počet obrazů v cache (snímek v cílové velikosti i jeho stín). Víc postaviček v různých stavech
# a náladách se do 96 nevešlo a stíny se počítaly pořád znovu; 320 obrazů velkého skinu
# (48×56 při měřítku 1,5) je asi 7,5 MB.
SPRITY_MAX = 320
_TMAVA = QColor(12, 8, 24)


def celociselne(r):
    """Poměr měřítka × dpr je celé číslo: nejbližší soused je přesný, nic se nevyhlazuje."""
    return abs(r - round(r)) < 1e-9


def ostre_obraz(img, scale, dpr=1.0, ostre=True):
    """Snímek v pixelech zařízení. Při necelém poměru r nejdřív celočíselně nejbližším sousedem
    na strop r (každý pixel spritu je celý blok), pak plynule na cílovou velikost: všechny pixely
    spritu jsou stejně velké a vyhlazené jsou jen hrany. Ostre=False (skalovani „pixel“) roztáhne
    přímo nejbližším sousedem, jako dřív. Vrací ARGB32 premultiplied, stejné rozměry jako cíl."""
    r = scale * dpr
    W, H = img.width(), img.height()
    tw, th = max(1, round(W * r)), max(1, round(H * r))
    src = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    if not ostre or celociselne(r):
        return src.scaled(tw, th, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
    k = math.ceil(r)
    big = src.scaled(W * k, H * k, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation)
    return big.scaled(tw, th, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)


def _vytrat(img, delka):
    """Alfa obrazu plynule (smoothstep) k nule u všech čtyř hran na délce delka px. Stín je stejně
    velký jako snímek a postava stojí na spodní hraně okna: bez vytracení by stín končil tvrdým
    řezem (dole vodorovným, u postav po kraj plátna i svislým)."""
    w, h = img.width(), img.height()
    p = QPainter(img)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    for n, g in ((h, QLinearGradient(0, 0, 0, h)), (w, QLinearGradient(0, 0, w, 0))):
        d = min(0.5, delka / n)
        for i in range(5):
            t = i / 4
            c = QColor(0, 0, 0, round(255 * t * t * (3 - 2 * t)))
            g.setColorAt(d * t, c)
            g.setColorAt(1 - d * t, c)
        p.fillRect(img.rect(), QBrush(g))
    p.end()


def stin_obraz(img, polomer, posun):
    """Stín snímku, stejná velikost: rozmazaná tmavá silueta podle alfy, posunutá dolů o posun px,
    a kontaktní elipsa pod chodidly. Okno nesmí růst a postava stojí na jeho spodní hraně, takže
    by se posunutý stín dole uřízl: celý stín se ke hranám plynule vytrácí (_vytrat, STIN_VYTRACENI)
    a elipsa leží celá nad tím vytracením, za chodidly a v mezerách mezi nimi (postava „stojí“
    na liště, stín se k její hraně ztrácí). Počítá se jen na cache miss; krytí se dává až při
    kreslení (STIN_KRYTI)."""
    w, h = img.width(), img.height()
    vytraceni = max(2.0, polomer * STIN_VYTRACENI)
    sil = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    sil.fill(Qt.GlobalColor.transparent)
    p = QPainter(sil)
    p.fillRect(sil.rect(), _TMAVA)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_DestinationIn)
    p.drawImage(0, 0, img)
    p.end()
    sil = rozmaz(sil, polomer).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    out = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.drawImage(0, posun, sil)
    spodek = [x for y in range(max(0, h - 3), h) for x in range(w) if img.pixelColor(x, y).alpha() > 127]
    if spodek:
        x0, x1 = min(spodek), max(spodek) + 1
        ew, ry = (x1 - x0) / 2 + max(1.0, posun), max(1.0, posun * 1.5)
        kon = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        kon.fill(Qt.GlobalColor.transparent)
        q = QPainter(kon)
        q.setRenderHint(QPainter.RenderHint.Antialiasing)
        q.setPen(Qt.PenStyle.NoPen)
        q.setBrush(_TMAVA)
        q.drawEllipse(QPointF((x0 + x1) / 2, h - max(ry, vytraceni * STIN_KONTAKT)), ew, ry)
        q.end()
        p.drawImage(0, 0, rozmaz(kon, max(0.6, polomer * 0.5)).convertToFormat(QImage.Format.Format_ARGB32_Premultiplied))
    p.end()
    _vytrat(out, vytraceni)
    return out


class Sprity:
    """LRU cache obrazů snímků v cílové velikosti a jejich stínů. Přenačtený skin (jiná instance)
    cache vyprázdní; jinak drží nejvýš SPRITY_MAX obrazů, nejdéle nepoužitý jde pryč."""

    def __init__(self, n=SPRITY_MAX):
        self.n, self.skin, self.data = n, None, OrderedDict()

    def get(self, skin, klic, make):
        if skin is not self.skin:
            self.skin = skin
            self.data.clear()
        if klic in self.data:
            self.data.move_to_end(klic)
            return self.data[klic]
        obraz = self.data[klic] = make()
        if len(self.data) > self.n:
            self.data.popitem(last=False)
        return obraz


SPRITY = Sprity()


def ease_out(t):
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def prechod(now, prisel, odchod, s):
    """(krytí 0–1, posun px dolů) postavičky v čase now. Příchod od času prisel (prolnutí a vynoření
    zdola; None = nic), odchod = (začátek, doba) prolnutí do průhledna (None = nic). Krytí jde po
    1/20, ať se okno překresluje jen při změně a po doběhnutí už vůbec."""
    k, dy = 1.0, 0
    if prisel is not None and now < prisel + PRISEL_S:
        e = ease_out((now - prisel) / PRISEL_S)
        k, dy = e, round((1 - e) * PRISEL_PX * s)
    if odchod is not None and now > odchod[0]:
        k = min(k, 1 - ease_out((now - odchod[0]) / odchod[1]))
    return round(k * 20) / 20, dy


def odchod_od(fam, odchod_s):
    """(začátek, doba) prolnutí odcházející postavičky do průhledna: v závěru odchod_s, po který
    hub drží session ve stavu GONE. None, když neodchází nebo je odchod_s nulový."""
    if fam.fsm.state != GONE or odchod_s <= 0:
        return None
    doba = min(ODCHOD_S, odchod_s / 2)
    return fam.fsm.since + odchod_s - doba, doba


def kresli_baterku(p, r, pct, barva):
    """Měřič kontextu jako vyhlazená zaoblená kapsle ve stejném obdélníku jako pixelová baterka:
    tlumená stopa, plynulá náplň zdola v barvě úrovně, jemný okraj."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    rf = QRectF(r).adjusted(0.5, 0.5, -0.5, -0.5)
    rad = rf.width() / 2
    draha = QPainterPath()
    draha.addRoundedRect(rf, rad, rad)
    p.fillPath(draha, QColor(16, 14, 28, 150))
    if pct > 0:
        h = max(1.0, rf.height() * pct / 100)
        c = QColor(barva)
        g = QLinearGradient(0, rf.bottom() - h, 0, rf.bottom())
        g.setColorAt(0, c.lighter(118))
        g.setColorAt(1, c.darker(106))
        p.setClipPath(draha)
        p.fillRect(QRectF(rf.left(), rf.bottom() - h, rf.width(), h), QBrush(g))
        p.setClipping(False)
    p.setPen(QPen(QColor(255, 255, 255, 90), 1.0))     # jemný světlý okraj
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(draha)
    p.restore()


def kresli_stitek(p, r, text, s, pozadi):
    """„+N“ jako zaoblená pilulka u spodního okraje sloupce r, vyhlazené písmo."""
    p.save()
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    f = p.font()
    f.setPixelSize(max(8, 5 * s))
    f.setBold(True)
    p.setFont(f)
    h = 7 * s
    w = max(r.width(), p.fontMetrics().horizontalAdvance(text) + 4 * s)
    box = QRectF(r.center().x() - w / 2, r.bottom() + 1 - h, w, h)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(pozadi))
    p.drawRoundedRect(box, h / 2, h / 2)
    p.setPen(QColor("#f4efe1"))
    p.drawText(box, Qt.AlignmentFlag.AlignCenter, text)
    p.restore()
