# Editor stylů titulků oken (docs/titulky.md, sekce „Editor stylů“): samostatné okno
# `familiar titulky [--styl ID]`, z běžícího daemonu otevri(parent, styl) (bez nové QApplication).
#
#   vlevo    seznam stylů: předvolby (titulek.PREDVOLBY; úprava se uloží pod novým id, nebo jako
#            tvoje verze předvolby) a uživatelské (~/.config/familiar/titulky/<id>.toml):
#            Nový, Duplikovat, Přejmenovat, Smazat, Import a Export souboru TOML
#   nahoře   živý animovaný náhled titulkové lišty terminálu (titulek_kresba.Kresba, QTimer):
#            stav agenta, nálada, ukázkový kontext nebo kontext běžícího okna, pauza, krok, rychlost
#   záložky  Styl (písmo, výplň, obrys, záře, pozadí, animace, ikona), Reakce (přepisy částí stylu
#            pro stavy a nálady), Text (šablona v configu [titulek]), Běžící okna (titulek.Prepisy)
#
# Styl se ukládá tlačítkem Uložit styl (titulek.uloz_styl). Config se mění jako z dialogu
# nastavení: jen změněné klíče (nastaveni.upravit_text, tomlkit zachová komentáře), před
# zápisem kontrola config.load (nová chyba = neuloží se). Běžící daemon config, adresář
# stylů i soubor přepisů sleduje sám. Živé session claude se hledají v /proc (comm == "claude"
# jako hub.pid_alive, pracovní složka z /proc/<pid>/cwd), daemon k tomu není potřeba.
#
#   python3 -m familiar.titulek_editor [--styl ID]
import argparse, copy, math, os, sys, time

from PySide6.QtCore import QEvent, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QIcon, QImage, QIntValidator, QKeySequence, QPainter, QPen,
                           QPixmap, QShortcut)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QCheckBox, QColorDialog, QComboBox,
                               QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFontComboBox, QFormLayout,
                               QFrame, QGridLayout, QGroupBox, QHBoxLayout, QHeaderView, QInputDialog, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMenu, QMessageBox, QPushButton, QRadioButton,
                               QScrollArea, QSizePolicy, QSpinBox, QSplitter, QStyle, QStyleOptionGroupBox,
                               QStylePainter, QTableWidget, QTableWidgetItem,
                               QTabWidget, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from familiar import config, nastaveni, paths, titulek, titulek_kresba, topic
from familiar.titulek_kresba import Kresba, barva_listy, pismo_listy

PROC = "/proc"          # testy podstrčí vlastní adresář s falešnými procesy
SNIMEK_MS = 40          # perioda animace náhledu
LISTA = (720, 30)       # výchozí šířka a výška lišty v náhledu
ZOOM_MAX = 3.0
IKONA_SEZNAMU = (112, 24)          # „přizpůsobit“ zvětší lištu nejvýš tolikrát
TLACITKA_PX = 84        # vpravo na liště tlačítka okna, vlevo ikona (náhled: překryv je mezi nimi)
IKONA_PX = 34
UKAZKA = {"repo": "familiar", "slozka": "docs", "podslozka": "docs", "vetev": "main", "tema": "Titulky oken"}
UKAZKA_POLE = (("repo", "Repo"), ("slozka", "Složka"), ("podslozka", "Podsložka"), ("vetev", "Větev"),
               ("tema", "Téma CC"))
RYCHLOSTI = (0.25, 0.5, 1.0, 2.0, 4.0)
VAHY_PRESETY = ((300, "Lehká"), (400, "Normální"), (500, "Střední"), (600, "Polotučná"), (700, "Tučná"),
                (800, "Extra tučná"))      # nabídka váhy písma; jiné číslo se napíše do pole
MOTIVY = {      # lišta náhledu: (pozadí aktivní, neaktivní, text aktivní, neaktivní); kde = z motivu KDE
    "kde": None,
    "tmavy": ("#2a2e32", "#202326", "#fcfcfc", "#8b9196"),
    "svetly": ("#dee0e2", "#eff0f1", "#232629", "#7f8c8d"),
}
MOTIV_TEXT = {"kde": "motiv KDE", "tmavy": "tmavá", "svetly": "světlá"}
IKONY_RYCHLE = ("…", "⚙", "!", "✓", "✗", "☾", "✳", "★", "»", "●")

SKUPINY = {"pismo": "Písmo", "vypln": "Výplň", "obrys": "Obrys", "zare": "Záře a stín", "pozadi": "Pozadí",
           "animace": "Animace", "ikona": "Ikona", "cleneni": "Členění", "indikator": "Indikátor"}
POPISKY = {
    "pismo.vaha": "Váha", "cleneni.zapnuto": "Členění", "cleneni.hlavni_vaha": "Váha hlavního úseku",
    "cleneni.hlavni_barva": "Barva hlavního úseku", "cleneni.vedlejsi_pruhlednost": "Krytí vedlejšího úseku",
    "cleneni.oddelovac_pruhlednost": "Krytí oddělovačů", "indikator.druh": "Ikona stavu",
    "indikator.barva": "Barva ikony", "indikator.pulz": "Pulz ikony", "indikator.strana": "Strana ikony",
    "pismo.rodina": "Rodina", "pismo.pixel": "Pixelové 5×7", "pismo.velikost": "Velikost",
    "pismo.tucne": "Tučné", "pismo.kurziva": "Kurzíva", "pismo.rozestup": "Rozestup", "pismo.verzalky": "Verzálky",
    "vypln.druh": "Druh", "vypln.barvy": "Barvy", "vypln.smer": "Směr", "vypln.pruhlednost": "Krytí",
    "obrys.sirka": "Šířka", "obrys.barva": "Barva",
    "zare.druh": "Druh", "zare.barva": "Barva", "zare.polomer": "Rozmazání", "zare.posun": "Posun stínu",
    "zare.sila": "Síla",
    "pozadi.druh": "Druh", "pozadi.barvy": "Barvy", "pozadi.zaobleni": "Zaoblení", "pozadi.okraj": "Okraj",
    "pozadi.pres_celou": "Přes celou lištu",
    "animace.druh": "Druh", "animace.rychlost": "Rychlost", "animace.jen_aktivni": "Jen aktivní okno",
    "animace.pixelovat": "Pixelovat",
    "ikona": "Znak",
}
NAPOVEDY = {
    "pismo.rodina": "písmo lišty = písmo titulku z KDE (kdeglobals [WM] activeFont)",
    "pismo.pixel": "vestavěné pixelové písmo 5×7 (ladí se sprity); rodina se pak nepoužije",
    "pismo.velikost": "0 = podle výšky lišty",
    "pismo.rozestup": "px mezi písmeny navíc (i záporné)",
    "pismo.vaha": "0 = podle tučné (700); 300 lehká až 800 extra tučná, jiné číslo napiš do pole",
    "pismo.tucne": "použije se jen při váze 0",
    "cleneni.zapnuto": "první úsek názvu je hlavní, další vedlejší; oddělovače „›“ „·“ „|“ „→“ a podobně tlumené",
    "cleneni.hlavni_vaha": "váha hlavního úseku, 0 = beze změny",
    "cleneni.hlavni_barva": "prázdná = výplň stylu; lista, akcent nebo barva jen pro hlavní úsek",
    "cleneni.vedlejsi_pruhlednost": "krytí vedlejších úseků, 1 = plné",
    "cleneni.oddelovac_pruhlednost": "krytí oddělovačů mezi úseky, 1 = plné",
    "indikator.druh": "vektorová ikona stavu vedle textu; žádný = místo ní znak z klíče ikona",
    "indikator.barva": "prázdná = barva textu; lista, akcent nebo barva",
    "indikator.pulz": "u tečky: rozbíhající se a mizející kroužek (živý stav)",
    "indikator.strana": "vlevo = před textem, vpravo = za textem",
    "vypln.barvy": "klik = výběr barvy (i průhlednost), šipka = barva lišty, posun, odebrání",
    "vypln.smer": "úhel přechodu, 90° = shora dolů",
    "vypln.pruhlednost": "1 = plná barva, 0 = neviditelný text",
    "obrys.sirka": "0 = bez obrysu",
    "zare.posun": "posun stínu x, y (jen u stínu)",
    "pozadi.druh": "lista = barva titulku (zakryje původní text), pilulka = zaoblený rámeček kolem textu",
    "pozadi.okraj": "volné místo vlevo a vpravo od textu",
    "pozadi.pres_celou": "pozadí přes celou šířku lišty, jinak jen kolem textu",
    "animace.rychlost": "násobek rychlosti animace",
    "animace.jen_aktivni": "nad neaktivním oknem stojí (první snímek)",
    "animace.pixelovat": "0 = ne, jinak kreslit N× menší a zvětšit bez vyhlazení",
    "ikona": "znak před textem, když reakce na stav nemá vlastní (nejvýš 4 znaky)",
}
JEDNOTKY = {"pismo.velikost": " pt", "pismo.rozestup": " px", "vypln.smer": "°", "obrys.sirka": " px",
            "zare.polomer": " px", "pozadi.zaobleni": " px", "pozadi.okraj": " px", "animace.rychlost": "×",
            "animace.pixelovat": "×"}
VYCTY_TEXT = {
    "vypln.druh": {"barva": "barva", "prechod": "přechod", "duha": "duha", "plamen": "plamen", "kov": "kov",
                   "neon": "neon", "vzor": "vzor (LED body)"},
    "zare.druh": {"zadna": "žádná", "stin": "stín", "zare": "záře", "rozestup": "barevný rozestup"},
    "pozadi.druh": {"lista": "barva lišty", "zadne": "žádné", "barva": "barva", "prechod": "přechod",
                    "plamen": "plamen", "pilulka": "pilulka", "sklo": "matné sklo"},
    "animace.druh": {"zadna": "žádná", "trpyt": "třpyt", "vlna": "vlna", "pulz": "pulz", "psani": "psaní",
                     "glitch": "glitch", "plamen": "plamen", "duha": "duha", "posun": "posun (běžící text)",
                     "tok": "tok (barva plyne)", "prosvit": "prosvit (pruh světla)", "dech": "dech"},
    "indikator.druh": {"zadny": "žádný", "tecka": "tečka", "krouzek": "kroužek", "tecky": "tečky",
                       "fajfka": "fajfka", "krizek": "křížek", "mesic": "měsíc", "vykricnik": "vykřičník",
                       "sipka": "šipka (prompt)"},
    "indikator.strana": {"vlevo": "vlevo", "vpravo": "vpravo"},
}
ZAVISLOSTI = {      # cesta → kdy má prvek smysl (podle hodnot ostatních prvků panelu)
    "pismo.rodina": lambda h: not h("pismo.pixel"),
    "pismo.tucne": lambda h: h("pismo.vaha") == 0,          # váha > 0 tučné přebije
    "obrys.barva": lambda h: h("obrys.sirka") > 0,
    "zare.barva": lambda h: h("zare.druh") != "zadna",
    "zare.polomer": lambda h: h("zare.druh") != "zadna",
    "zare.sila": lambda h: h("zare.druh") != "zadna",
    "zare.posun": lambda h: h("zare.druh") in ("stin", "rozestup"),     # rozestup: posun = šířka barevného rozestupu
    "pozadi.barvy": lambda h: h("pozadi.druh") not in ("lista", "zadne"),
    "pozadi.zaobleni": lambda h: h("pozadi.druh") in ("barva", "prechod", "pilulka"),
    "cleneni.hlavni_vaha": lambda h: h("cleneni.zapnuto"),
    "cleneni.hlavni_barva": lambda h: h("cleneni.zapnuto"),
    "cleneni.vedlejsi_pruhlednost": lambda h: h("cleneni.zapnuto"),
    "cleneni.oddelovac_pruhlednost": lambda h: h("cleneni.zapnuto"),
    "indikator.barva": lambda h: h("indikator.druh") != "zadny",
    "indikator.strana": lambda h: h("indikator.druh") != "zadny",
    "indikator.pulz": lambda h: h("indikator.druh") == "tecka",
}
ROZVRH_STYLU = {     # počet sloupců (podle šířky) → skupiny po sloupcích
    1: [["pismo", "cleneni", "indikator", "vypln", "obrys", "zare", "pozadi", "animace", "ikona"]],
    2: [["pismo", "cleneni", "ikona"], ["vypln", "indikator", "obrys", "zare", "pozadi", "animace"]],
    3: [["pismo", "ikona"], ["vypln", "obrys", "cleneni"], ["indikator", "zare", "pozadi", "animace"]],
}
ROZVRH_REAKCE = {    # nejširší skupiny (písmo, členění, ikona) pohromadě, ať se víc sloupců vejde i do užšího okna
    1: [["vypln", "indikator", "animace", "ikona", "cleneni", "zare", "obrys", "pozadi", "pismo"]],
    2: [["vypln", "indikator", "ikona", "cleneni", "pismo"], ["animace", "zare", "obrys", "pozadi"]],
    3: [["vypln", "indikator", "ikona"], ["animace", "zare", "obrys"], ["cleneni", "pozadi", "pismo"]],
}
SLOUPEC_ROZESTUP = 24   # mezera mezi sloupci skupin panelu stylu (k nejširší skupině)
TABULKA_REAKCI = (200, 320)     # nejmenší a největší šířka tabulky reakcí (užší, když panelu přidá sloupec)
CHYBI = object()


def _html(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _short(path):
    home = paths.home().rstrip("/")
    return "~" + path[len(home):] if path and home and path.startswith(home + os.sep) else path


def _get(d, cesta, vychozi=CHYBI):
    for k in cesta.split("."):
        if not isinstance(d, dict) or k not in d:
            return vychozi
        d = d[k]
    return d


def _put(d, cesta, v):
    *rodice, klic = cesta.split(".")
    for k in rodice:
        d = d.setdefault(k, {})
    d[klic] = v


def _cesty(tabulka):
    return ["ikona"] if tabulka == "ikona" else [f"{tabulka}.{k}" for k in titulek.STYL_VYCHOZI[tabulka]]


def _hex(c):
    s = f"#{c.red():02x}{c.green():02x}{c.blue():02x}"
    return s + (f"{c.alpha():02x}" if c.alpha() < 255 else "")


def _bez_listy(d, barva_textu):
    """Kopie stylu s barvou "lista" nahrazenou danou barvou (náhled světlé / tmavé lišty)."""
    if isinstance(d, dict):
        return {k: _bez_listy(v, barva_textu) for k, v in d.items()}
    if isinstance(d, list):
        return [_bez_listy(v, barva_textu) for v in d]
    return barva_textu if d == "lista" else d


def vyber_barvu(parent, puvodni):
    """QColorDialog s průhledností; → "#rrggbb[aa]" nebo None (testy ho nahrazují)."""
    c = QColorDialog.getColor(titulek_kresba.barva(puvodni), parent, "Barva",
                              QColorDialog.ColorDialogOption.ShowAlphaChannel)
    return _hex(c) if c.isValid() else None


BARVA_ZNACKA = {"lista": "L", "akcent": "A"}      # klíčová slova barvy → písmeno na vzorku
BARVA_TIP = {"": "výchozí (prázdná)", "lista": "barva textu lišty (z motivu)",
             "akcent": "zvýrazňovací barva motivu (akcent)"}


def _vzorek(s, w=26, h=18):
    """Ikona barvy: šachovnice pod průhlednou barvou; klíčová slova písmenem (L = lista, A = akcent);
    prázdná "" = šachovnice přeškrtnutá (výchozí podle jiného klíče)."""
    pm = QPixmap(w, h)
    pm.fill(QColor("#ffffff"))
    p = QPainter(pm)
    for y in range(0, h, 6):
        for x in range(0, w, 6):
            if (x // 6 + y // 6) % 2:
                p.fillRect(x, y, 6, 6, QColor("#c8c8c8"))
    if s == "":
        p.setPen(QPen(QColor("#c0392b"), 2))
        p.drawLine(3, h - 3, w - 3, 3)
    else:
        c = titulek_kresba.barva(s)
        p.fillRect(0, 0, w, h, c)
        if s in BARVA_ZNACKA:
            p.setPen(QColor("#000000") if c.lightness() > 128 else QColor("#ffffff"))
            f = QFont()
            f.setPixelSize(h - 6)
            f.setBold(True)
            p.setFont(f)
            p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, BARVA_ZNACKA[s])
    p.setPen(QColor(0, 0, 0, 120))
    p.drawRect(0, 0, w - 1, h - 1)
    p.end()
    return QIcon(pm)


# --- živé session claude ------------------------------------------------------------

def zive_session(proc=None):
    """[{"pid", "cwd", "jmeno"}] procesů s comm == "claude" (jako hub.pid_alive), podle pid.
    Pracovní složka z /proc/<pid>/cwd; cizí procesy (bez práv) jsou bez složky."""
    proc = proc or PROC
    out = []
    try:
        jmena = os.listdir(proc)
    except OSError:
        return out
    for jm in jmena:
        if not jm.isdigit():
            continue
        try:
            with open(os.path.join(proc, jm, "comm")) as f:
                if f.read().strip() != "claude":
                    continue
        except OSError:
            continue
        try:
            cwd = os.readlink(os.path.join(proc, jm, "cwd"))
        except OSError:
            cwd = ""
        if cwd.endswith(" (deleted)"):
            cwd = cwd[:-len(" (deleted)")]
        out.append({"pid": int(jm), "cwd": cwd, "jmeno": os.path.basename(cwd.rstrip("/")) or cwd or f"pid {jm}"})
    return sorted(out, key=lambda s: s["pid"])


def kontext_slozky(cwd, repo_jmeno="slozka"):
    """Pole ukázkového kontextu (repo, slozka, podslozka, vetev) z pracovní složky (titulek.git_info)."""
    cwd = (cwd or "").rstrip("/") or cwd or ""
    g = titulek.git_info(cwd) if cwd else {"koren": "", "repo": "", "remote": "", "vetev": ""}
    repo = (g["remote"] if repo_jmeno == "remote" else "") or g["repo"]
    podslozka = ""
    if g["koren"] and cwd.startswith(g["koren"].rstrip("/") + "/"):
        podslozka = cwd[len(g["koren"].rstrip("/")) + 1:]
    return {"repo": repo, "slozka": os.path.basename(cwd) or cwd, "podslozka": podslozka, "vetev": g["vetev"]}


def ukazkovy_kontext(pole, stav, nalada, ikona="", cwd=None, now=None):
    """titulek.Kontext z polí náhledu (repo, slozka, podslozka, vetev, tema) a stavu agenta."""
    repo, slozka = pole.get("repo", ""), pole.get("slozka", "")
    podslozka = pole.get("podslozka", "")
    if cwd:
        cesta = titulek._zkrat_cestu(cwd.rstrip("/") or cwd)
    else:
        cesta = "~/projekty/" + "/".join(x for x in (repo or slozka, podslozka) if x)
    stav_text = titulek.CEKANI_TEXT["permission"] if stav == "waiting" else titulek.STAV_TEXT.get(stav, stav)
    return titulek.Kontext(
        repo=repo, projekt=repo or slozka, slozka=slozka, podslozka=podslozka, cesta=cesta,
        vetev=pole.get("vetev", ""), tema=pole.get("tema", ""), tema_familiar=titulek.TEMA_TEXT.get(topic.KOD, "kód"),
        stav=stav_text, cinnost="spouští pytest" if stav == "working" else "",
        nalada=titulek.NALADA_TEXT.get(nalada, nalada), kontext="42\u00a0%", agent="Claude Code",
        cas=time.strftime("%H:%M", time.localtime(now)), ikona=ikona or "")


# --- prvky stylu -------------------------------------------------------------------------

class Pole(QWidget):
    """Jeden klíč stylu: nastav(hodnota), hodnota(), signál zmeneno (jen od uživatele)."""
    zmeneno = Signal()

    def __init__(self):
        super().__init__()
        self._plnim = False
        self.lay = QHBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(4)

    def _zmena(self, *_):
        if not self._plnim:
            self.zmeneno.emit()

    def nastav(self, v):
        self._plnim = True
        try:
            self._nastav(v)
        finally:
            self._plnim = False
        self._dano, self._ukazano = v, self.hodnota()

    def vysledek(self):
        """Hodnota pro styl: nezměněný prvek vrátí přesně to, co dostal (spinbox zaokrouhluje)."""
        h = self.hodnota()
        return self._dano if h == getattr(self, "_ukazano", CHYBI) else h

    def _nastav(self, v):
        raise NotImplementedError

    def hodnota(self):
        raise NotImplementedError


class PoleBool(Pole):
    def __init__(self):
        super().__init__()
        self.w = QCheckBox()
        self.w.toggled.connect(self._zmena)
        self.lay.addWidget(self.w)
        self.lay.addStretch(1)

    def _nastav(self, v):
        self.w.setChecked(bool(v))

    def hodnota(self):
        return self.w.isChecked()


class PoleCislo(Pole):
    def __init__(self, cesta):
        super().__init__()
        lo, hi = titulek.CISLA[cesta]
        self.cele = isinstance(_get(titulek.STYL_VYCHOZI, cesta), int)
        if self.cele:
            self.w = QSpinBox()
            self.w.setRange(int(lo), int(hi))
        else:
            self.w = QDoubleSpinBox()
            self.w.setRange(lo, hi)
            male = hi - lo <= 5
            self.w.setDecimals(2 if male else 1)
            self.w.setSingleStep(0.05 if hi - lo <= 1 else 0.1 if male else 1.0 if hi - lo > 50 else 0.5)
        self.w.setSuffix(JEDNOTKY.get(cesta, ""))
        self.w.setKeyboardTracking(False)
        self.w.valueChanged.connect(self._zmena)
        self.w.setMinimumWidth(84)
        self.lay.addWidget(self.w)
        self.lay.addStretch(1)

    def _nastav(self, v):
        self.w.setValue(int(v) if self.cele else float(v))

    def hodnota(self):
        return int(self.w.value()) if self.cele else round(float(self.w.value()), 4)


class PoleVaha(Pole):
    """Váha 0–900 (celé): nabídka stupňů s názvy, jiné číslo se napíše přímo do pole. nula = popisek 0."""

    def __init__(self, nula):
        super().__init__()
        self._posl = 0              # poslední platná hodnota (rozepsané číslo v poli)
        self.w = QComboBox()
        self.w.setEditable(True)
        self.w.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        self.w.setValidator(QIntValidator(0, 900, self.w))
        self.w.setMinimumWidth(150)
        self.w.addItem(nula, 0)
        for v, t in VAHY_PRESETY:
            self.w.addItem(f"{t} ({v})", v)
        self.w.setToolTip(NAPOVEDY.get("pismo.vaha", ""))
        self.w.activated.connect(self._zmena)               # volba z nabídky
        self.w.lineEdit().textEdited.connect(self._zmena)   # ručně napsané číslo, živě
        self.lay.addWidget(self.w, 1)

    def _nastav(self, v):
        self._posl = int(v)
        i = self.w.findData(self._posl)
        if i >= 0:
            self.w.setCurrentIndex(i)
        else:
            self.w.setEditText(str(self._posl))

    def hodnota(self):
        i = self.w.currentIndex()
        txt = self.w.currentText().strip()
        if i >= 0 and self.w.itemText(i) == txt:        # vybraná položka nabídky
            self._posl = self.w.itemData(i)
        else:                                           # ručně napsané; rozepsané („“) drží poslední hodnotu
            try:
                self._posl = min(900, int(txt))
            except ValueError:
                pass
        return self._posl


class PoleVycet(Pole):
    def __init__(self, cesta):
        super().__init__()
        self.w = QComboBox()
        texty = VYCTY_TEXT.get(cesta, {})
        for h in titulek.VYCTY[cesta]:
            self.w.addItem(texty.get(h, h), h)
        self.w.currentIndexChanged.connect(self._zmena)
        self.lay.addWidget(self.w, 1)

    def _nastav(self, v):
        i = self.w.findData(v)
        self.w.setCurrentIndex(max(0, i))

    def hodnota(self):
        return self.w.currentData()


class PoleBarva(Pole):
    """Jedna barva: klik = QColorDialog (i alfa), šipka = nabídka (barva lišty, akcent, zadat kód).
    prazdna = klíč smí být "" (např. indikator.barva: prázdná = barva textu); jinak nabídka nic takového nemá."""
    odebrat = Signal()
    posunout = Signal(int)

    def __init__(self, seznam=False, prazdna=False):
        super().__init__()
        self._v = "#000000"
        self.prazdna = prazdna
        self.b = QToolButton()
        self.b.setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        self.b.setIconSize(QSize(26, 18))
        self.b.clicked.connect(self.vybrat)
        m = QMenu(self.b)
        m.addAction("Vybrat barvu…", self.vybrat)
        m.addAction("Barva textu lišty (z motivu)", lambda: self._dej("lista"))
        m.addAction("Zvýrazňovací barva motivu (akcent)", lambda: self._dej("akcent"))
        if prazdna:
            m.addAction("Výchozí (prázdná)", lambda: self._dej(""))
        m.addAction("Zadat kód…", self.zadat)
        if seznam:
            m.addSeparator()
            m.addAction("Posunout vlevo", lambda: self.posunout.emit(-1))
            m.addAction("Posunout vpravo", lambda: self.posunout.emit(1))
            m.addAction("Odebrat", self.odebrat.emit)
        self.b.setMenu(m)
        self.lay.addWidget(self.b)
        if not seznam:
            self.lay.addStretch(1)

    def _nastav(self, v):
        self._v = v
        self.b.setIcon(_vzorek(v))
        self.b.setToolTip(BARVA_TIP.get(v, v))

    def _dej(self, v):
        # None = zrušený dialog; "" se bere jen u prázdné povolené barvy
        if v is not None and v != self._v and (v or self.prazdna):
            self._nastav(v)
            self._zmena()

    def vybrat(self):
        self._dej(vyber_barvu(self, self._v if self._v else "#000000"))

    def zadat(self):
        s, ok = QInputDialog.getText(self, "Barva", "#rrggbb, #rrggbbaa (alfa na konci), lista nebo akcent:",
                                     text=self._v)
        s = s.strip().lower()
        if ok and (titulek.BARVA_RE.fullmatch(s) or (s == "" and self.prazdna)):
            self._dej(s)

    def hodnota(self):
        return self._v


class PoleBarvy(Pole):
    """Seznam 1–8 barev: vzorky (PoleBarva) + přidat / odebrat."""

    def __init__(self):
        super().__init__()
        self._v = ["#ffffff"]
        self.vzorky = QHBoxLayout()
        self.vzorky.setSpacing(2)
        self.lay.addLayout(self.vzorky)
        self.b_plus = QToolButton()
        self.b_plus.setText("+")
        self.b_plus.setToolTip("přidat barvu (kopie poslední)")
        self.b_plus.clicked.connect(self.pridat)
        self.b_minus = QToolButton()
        self.b_minus.setText("−")
        self.b_minus.setToolTip("odebrat poslední barvu")
        self.b_minus.clicked.connect(lambda: self.odebrat(len(self._v) - 1))
        self.lay.addWidget(self.b_plus)
        self.lay.addWidget(self.b_minus)
        self.lay.addStretch(1)

    def _nastav(self, v):
        self._v = list(v)
        while self.vzorky.count():
            w = self.vzorky.takeAt(0).widget()
            if w:
                w.deleteLater()
        for i, b in enumerate(self._v):
            p = PoleBarva(seznam=True)
            p.nastav(b)
            p.zmeneno.connect(lambda i=i, p=p: self._uprav(i, p.hodnota()))
            p.odebrat.connect(lambda i=i: self.odebrat(i))
            p.posunout.connect(lambda d, i=i: self.posun(i, d))
            self.vzorky.addWidget(p)
        self.b_plus.setEnabled(len(self._v) < titulek.BAREV_MAX)
        self.b_minus.setEnabled(len(self._v) > 1)

    def _zmen(self, v):
        self.nastav(v)
        self._zmena()

    def _uprav(self, i, b):
        v = list(self._v)
        v[i] = b
        self._v = v         # vzorek se překreslil sám
        self._zmena()

    def pridat(self):
        if len(self._v) < titulek.BAREV_MAX:
            self._zmen(self._v + [self._v[-1]])

    def odebrat(self, i):
        if len(self._v) > 1 and 0 <= i < len(self._v):
            self._zmen(self._v[:i] + self._v[i + 1:])

    def posun(self, i, d):
        j = i + d
        if 0 <= j < len(self._v):
            v = list(self._v)
            v[i], v[j] = v[j], v[i]
            self._zmen(v)

    def hodnota(self):
        return list(self._v)


class PolePosun(Pole):
    def __init__(self):
        super().__init__()
        lo, hi = titulek.CISLA["zare.posun"]
        self.w = []
        for osa in ("x", "y"):
            s = QDoubleSpinBox()
            s.setRange(lo, hi)
            s.setDecimals(1)
            s.setSingleStep(0.5)
            s.setPrefix(f"{osa} ")
            s.setKeyboardTracking(False)
            s.valueChanged.connect(self._zmena)
            self.w.append(s)
            self.lay.addWidget(s)
        self.lay.addStretch(1)

    def _nastav(self, v):
        for s, x in zip(self.w, v):
            s.setValue(float(x))

    def hodnota(self):
        return [round(float(s.value()), 4) for s in self.w]


class PoleRodina(Pole):
    """Rodina písma: „písmo lišty“ (prázdná = z KDE), jinak QFontComboBox (i ručně psané jméno)."""

    def __init__(self):
        super().__init__()
        self._v = ""
        self.lista = QCheckBox("písmo lišty")
        self.lista.setToolTip(NAPOVEDY["pismo.rodina"])
        self.lista.toggled.connect(self._prepnuto)
        self.w = QFontComboBox()
        self.w.setMinimumWidth(120)
        self.w.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.w.activated.connect(lambda _: self._dej(self.w.currentFont().family()))
        self.w.lineEdit().editingFinished.connect(lambda: self._dej(self.w.currentText().strip()))
        self.lay.addWidget(self.lista)
        self.lay.addWidget(self.w, 1)

    def _ukaz(self):
        self.w.blockSignals(True)
        self.w.setCurrentFont(QFont(self._v) if self._v else pismo_listy())
        self.w.setEditText(self._v or pismo_listy().family())
        self.w.blockSignals(False)
        self.w.setEnabled(bool(self._v))

    def _nastav(self, v):
        self._v = v or ""
        self.lista.setChecked(not self._v)
        self._ukaz()

    def _prepnuto(self, on):
        if self._plnim:
            return
        self._dej("" if on else (self.w.currentFont().family() or pismo_listy().family()))

    def _dej(self, v):
        if self._plnim or v == self._v:
            return
        self._v = v
        self._plnim = True
        try:
            self.lista.setChecked(not v)
            self._ukaz()
        finally:
            self._plnim = False
        self._zmena()

    def hodnota(self):
        return self._v


class PoleIkona(Pole):
    def __init__(self):
        super().__init__()
        self.w = QLineEdit()
        self.w.setMaxLength(titulek.IKONA_MAX)
        self.w.setPlaceholderText("bez ikony")
        self.w.setMaximumWidth(80)
        self.w.textEdited.connect(self._zmena)
        self.lay.addWidget(self.w)
        for z in IKONY_RYCHLE[:6]:
            b = QToolButton()
            b.setText(z)
            b.setToolTip(f"ikona {z}")
            b.clicked.connect(lambda _=False, z=z: self._dej(z))
            self.lay.addWidget(b)
        b = QToolButton()
        b.setText("×")
        b.setToolTip("bez ikony")
        b.clicked.connect(lambda: self._dej(""))
        self.lay.addWidget(b)
        self.lay.addStretch(1)

    def _dej(self, z):
        if z != self.w.text():
            self.w.setText(z)
            self._zmena()

    def _nastav(self, v):
        self.w.setText(v or "")

    def hodnota(self):
        return self.w.text().strip()


def _pole(cesta):
    if cesta == "ikona":
        return PoleIkona()
    if cesta == "pismo.rodina":
        return PoleRodina()
    if cesta == "zare.posun":
        return PolePosun()
    if cesta in ("pismo.vaha", "cleneni.hlavni_vaha"):
        return PoleVaha("podle tučné" if cesta == "pismo.vaha" else "beze změny")
    if cesta in titulek.VYCTY:
        return PoleVycet(cesta)
    if cesta.endswith(".barvy"):
        return PoleBarvy()
    if cesta.endswith("barva"):                 # indikator.barva, cleneni.hlavni_barva, obrys.barva…
        # prázdná "" je povolená, jen když ji model povoluje (výchozí hodnota v STYL_VYCHOZI je "")
        return PoleBarva(prazdna=_get(titulek.STYL_VYCHOZI, cesta) == "")
    v = _get(titulek.STYL_VYCHOZI, cesta)
    if isinstance(v, bool):
        return PoleBool()
    return PoleCislo(cesta)


class SkupinaPanelu(QGroupBox):
    """Skupina prvků panelu stylu (prvky v self.form). Sbalitelná (panel reakce): klik na nadpis ji sbalí
    a rozbalí, sbalená ukáže jen nadpis; v nadpisu i počet hodnot, které reakce ze skupiny přepisuje."""

    def __init__(self, tab, sbalitelna=False):
        super().__init__(SKUPINY[tab])
        self.tab, self.sbalitelna = tab, sbalitelna
        self.otevrena, self.prepsanych = True, 0
        self.obsah = QWidget()
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.obsah)
        self.form = QFormLayout(self.obsah)
        self.form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        self.form.setContentsMargins(8, 6, 8, 6)
        self.form.setVerticalSpacing(4)
        if sbalitelna:
            self.setToolTip("klik na nadpis = sbalit / rozbalit; číslo = kolik hodnot skupiny reakce přepisuje")
            self._nadpis()

    def sirka(self):
        """Nejmenší šířka rozbalené skupiny (i sbalené), ať rozbalení nevytvoří vodorovný posuvník."""
        m = self.contentsMargins()
        return max(self.minimumSizeHint().width(), self.obsah.minimumSizeHint().width() + m.left() + m.right())

    def _volby(self, jen_nadpis=False):
        opt = QStyleOptionGroupBox()
        self.initStyleOption(opt)
        if jen_nadpis:
            opt.subControls = QStyle.SubControl.SC_GroupBoxLabel
        return opt

    def otevrit(self, on):
        self.otevrena = bool(on)
        self.obsah.setVisible(self.otevrena)
        if self.otevrena:
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)     # QWIDGETSIZE_MAX
        else:                                   # sbalená: jen řádek nadpisu, bez prázdného rámečku
            r = self.style().subControlRect(QStyle.ComplexControl.CC_GroupBox, self._volby(),
                                            QStyle.SubControl.SC_GroupBoxLabel, self)
            self.setFixedHeight(r.bottom() + 3)
        self._nadpis()

    def paintEvent(self, ev):
        if self.otevrena:
            return super().paintEvent(ev)
        QStylePainter(self).drawComplexControl(QStyle.ComplexControl.CC_GroupBox, self._volby(True))

    def nastav_prepsanych(self, n):
        self.prepsanych = n
        self._nadpis()

    def _nadpis(self):
        if self.sbalitelna:
            self.setTitle(("▾ " if self.otevrena else "▸ ") + SKUPINY[self.tab]
                          + (f" ({self.prepsanych})" if self.prepsanych else ""))

    def mousePressEvent(self, ev):
        if (self.sbalitelna and ev.button() == Qt.MouseButton.LeftButton
                and (not self.otevrena or ev.position().y() < self.obsah.geometry().top())):
            self.otevrit(not self.otevrena)
            ev.accept()
            return
        super().mousePressEvent(ev)


class PanelStylu(QWidget):
    """Ovládací prvky stylu po skupinách. Celý styl (castecny=False), nebo částečný styl reakce:
    u každého klíče zaškrtávátko „přepsat“, nezaškrtnuté prvky ukazují hodnotu základního stylu.
    U částečného jsou skupiny sbalitelné: rozbalené jsou ty, které reakce přepisuje (nebo všechny)."""
    zmeneno = Signal()

    def __init__(self, castecny=False, rozvrh=ROZVRH_STYLU):
        super().__init__()
        self.castecny = castecny
        self.rozvrh = rozvrh
        self.pole, self.zapnute, self.skupiny, self.popisky = {}, {}, {}, {}
        self._plnim = False
        self.vse = False            # částečný: rozbalit všechny skupiny, i nepřepsané
        self.sloupcu = 0
        self.radek = QHBoxLayout(self)
        self.radek.setContentsMargins(0, 0, 0, 0)
        for sloupec in rozvrh[max(rozvrh)]:
            for tab in sloupec:
                box = SkupinaPanelu(tab, sbalitelna=castecny)
                form = box.form
                for c in _cesty(tab):
                    w = _pole(c)
                    w.setToolTip(NAPOVEDY.get(c, ""))
                    w.zmeneno.connect(self._zmena)
                    self.pole[c] = w
                    if castecny:
                        cb = QCheckBox(POPISKY[c])
                        cb.setToolTip("zaškrtnuté = reakce tuto hodnotu přepíše")
                        cb.toggled.connect(lambda on, c=c: self._prepnuto(c, on))
                        self.zapnute[c] = cb
                        form.addRow(cb, w)
                        w.setEnabled(False)
                    else:
                        lbl = QLabel(POPISKY[c] + ":")
                        lbl.setToolTip(NAPOVEDY.get(c, ""))
                        self.popisky[c] = lbl
                        form.addRow(lbl, w)
                self.skupiny[tab] = box
        self.preskladej(2)

    def sirka_pro(self, sloupcu):
        """Potřebná šířka pro daný počet sloupců: součet nejširších skupin jednotlivých sloupců + mezery
        (u sbalitelných skupin šířka rozbalené, ať rozbalení nic neořízne)."""
        cols = [max(self.skupiny[t].sirka() for t in sloupec) for sloupec in self.rozvrh[sloupcu]]
        return sum(cols) + SLOUPEC_ROZESTUP * (sloupcu - 1)

    def sloupcu_pro(self, sirka):
        """Nejvíc sloupců, které se vejdou do šířky: podle nejširších skupin každého sloupce (minimum z rozložení),
        aby se žádný sloupec neoříznul a nevznikl vodorovný posuvník."""
        return next((n for n in sorted(self.rozvrh, reverse=True) if self.sirka_pro(n) <= sirka), 1)

    def preskladej(self, sloupcu):
        """Skupiny do daného počtu sloupců (podle šířky okna)."""
        sloupcu = max(1, min(sloupcu, max(self.rozvrh)))
        if sloupcu == self.sloupcu:
            return
        self.sloupcu = sloupcu
        while self.radek.count():
            v = self.radek.takeAt(0).layout()
            while v is not None and v.count():
                v.takeAt(0)
            if v is not None:
                v.deleteLater()
        for sloupec in self.rozvrh[sloupcu]:
            v = QVBoxLayout()
            for tab in sloupec:
                v.addWidget(self.skupiny[tab])
            v.addStretch(1)
            self.radek.addLayout(v, 1)

    def nastav(self, d, zaklad=None, ponechat=False):
        """Celý styl d; u částečného d = reakce, zaklad = základní styl (hodnoty nezapnutých klíčů).
        U částečného se rozbalí skupiny, které reakce přepisuje; ponechat = rozbalené zůstanou rozbalené
        (znovu načtená táž reakce)."""
        self._plnim = True
        try:
            for c, w in self.pole.items():
                if self.castecny:
                    v = _get(d, c)
                    on = v is not CHYBI
                    self.zapnute[c].setChecked(on)
                    w.nastav(v if on else _get(zaklad, c))
                else:
                    w.nastav(_get(d, c))
        finally:
            self._plnim = False
        self._zavislosti()
        if self.castecny:
            self._obnov_skupiny()
            for box in self.skupiny.values():
                box.otevrit(self.vse or box.prepsanych or (ponechat and box.otevrena))

    def rozbalit_vse(self, on):
        """Částečný: rozbalit všechny skupiny (on), jinak jen ty, které reakce přepisuje."""
        self.vse = bool(on)
        for box in self.skupiny.values():
            box.otevrit(self.vse or box.prepsanych)

    def _obnov_skupiny(self):
        for tab, box in self.skupiny.items():
            box.nastav_prepsanych(sum(self.zapnute[c].isChecked() for c in _cesty(tab)))

    def hodnota(self):
        """Celý styl: {"ikona", tabulky…}; částečný: jen zapnuté klíče (vnořeně)."""
        out = {}
        for c, w in self.pole.items():
            if not self.castecny or self.zapnute[c].isChecked():
                _put(out, c, w.vysledek())
        return out

    def _prepnuto(self, c, on):
        if not self._plnim:
            self._zavislosti()
            self._obnov_skupiny()
            self.zmeneno.emit()

    def _zmena(self):
        if not self._plnim:
            self._zavislosti()
            self.zmeneno.emit()

    def _zavislosti(self):
        h = lambda c: self.pole[c].hodnota()
        for c, w in self.pole.items():
            on = not self.castecny or self.zapnute[c].isChecked()
            w.setEnabled(on and (c not in ZAVISLOSTI or ZAVISLOSTI[c](h)))

    def oznac(self, cesty):
        """Červený rámeček u prvků s chybou validace."""
        for c, w in self.pole.items():
            w.setStyleSheet("Pole { border: 2px solid #c0392b; }" if c in cesty else "")
            w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, c in cesty)


class ZkracenyText(QLabel):
    """Jednořádkový text zkrácený „…“ podle šířky (celý v tooltipu)."""

    def __init__(self):
        super().__init__()
        self._cely = ""
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setTextFormat(Qt.TextFormat.PlainText)

    def nastav(self, text):
        self._cely = text
        self.setToolTip(text)
        self._obnov()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._obnov()

    def _obnov(self):
        self.setText(self.fontMetrics().elidedText(self._cely, Qt.TextElideMode.ElideRight, max(20, self.width())))


# --- náhled lišty ------------------------------------------------------------------------

class NahledListy(QWidget):
    """Simulovaná titulková lišta terminálu s překryvem titulku (Kresba) uprostřed."""

    def __init__(self):
        super().__init__()
        self.kresba = Kresba()
        self.sirka, self.vyska = LISTA
        self.zoom = 0
        self.aktivni = True
        self.motiv = "kde"
        self.puvodni = True             # původní text lišty pod překryvem
        self.hranice = False            # čárkovaný obdélník překryvu
        self.max_sirka = 0.85
        self.text = ""
        self.text_listy = ""
        self.t = 0.0
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(60)
        self.setToolTip("náhled titulkové lišty terminálu s překryvem titulku")

    def nastav_styl(self, eff):
        self.kresba.nastav_styl(eff)

    def barvy(self):
        """(pozadí lišty, text lišty) podle motivu a aktivního okna."""
        m = MOTIVY.get(self.motiv)
        if m is None:
            popredi = getattr(titulek_kresba, "popredi_listy", None)
            fg = popredi(self.aktivni) if popredi else self.palette().windowText().color()
            return barva_listy(self.aktivni), QColor(fg)
        i = 0 if self.aktivni else 1
        return QColor(m[i]), QColor(m[2 + i])

    def meritko(self, sirka=None):
        """Zvětšení lišty v náhledu: zoom 0 = přizpůsobit šířce (ostře, nejvýš ZOOM_MAX), jinak N×
        bez vyhlazení; širší lišta se vždy zmenší, aby se vešla."""
        volno = ((self.width() if sirka is None else sirka) - 16) / max(1, self.sirka)
        k = min(ZOOM_MAX, volno) if self.zoom == 0 else min(float(self.zoom), volno)
        return max(0.1, k)

    def sizeHint(self):
        return QSize(self.sirka, self.vyska * 2 + 30)

    def obnov_vysku(self, sirka=None):
        self.setFixedHeight(max(50, round((self.vyska + 6) * self.meritko(sirka)) + 22))
        self.update()

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        if ev.size().width() != ev.oldSize().width():
            self.obnov_vysku(ev.size().width())

    def rect_prekryvu(self):
        """Kde na liště (souřadnice lišty) leží okno překryvu (jako dock.py: šířka obsahu, nejvýš
        max_sirka lišty, uprostřed lišty, mimo ikonu a tlačítka; přes celou = celé volné místo)."""
        volno = QRectF(IKONA_PX, 0, max(10.0, self.sirka - IKONA_PX - TLACITKA_PX), self.vyska)
        if self.kresba.pres_celou:
            return volno
        w = self.kresba.velikost(self.text, self.vyska)[0]
        w = min(float(w), self.max_sirka * self.sirka, volno.width())
        x = self.sirka / 2 - w / 2
        x = max(volno.left(), min(x, volno.right() - w))
        return QRectF(x, 0, w, self.vyska)

    def snimek(self, dpr=1.0):
        """QImage lišty (logické px, s dpr > 1 víc pixelů zařízení) v aktuálním čase."""
        w, h = self.sirka, self.vyska
        img = QImage(math.ceil(w * dpr), math.ceil((h + 6) * dpr), QImage.Format.Format_ARGB32_Premultiplied)
        img.setDevicePixelRatio(dpr)
        img.fill(Qt.GlobalColor.transparent)
        bg, fg = self.barvy()
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(0, 0, w, h, bg)
        p.fillRect(0, h, w, 6, QColor("#0c0c10"))        # kousek terminálu pod lištou
        # ikona aplikace a tlačítka okna (jako Breeze)
        s = max(8.0, h * 0.5)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(fg.red(), fg.green(), fg.blue(), 150))
        p.drawRoundedRect(QRectF(10, (h - s) / 2, s, s), 2, 2)
        p.setBrush(QColor("#0c0c10"))
        p.drawRect(QRectF(12, (h - s) / 2 + 3, s - 4, s - 5))
        r = max(4.0, h * 0.2)
        for k in range(3):
            cx = w - 16 - k * (2 * r + 9)
            p.setBrush(QColor("#da4453") if k == 0 and self.aktivni else QColor(fg.red(), fg.green(), fg.blue(), 90))
            p.drawEllipse(QRectF(cx - r, h / 2 - r, 2 * r, 2 * r))
        if self.puvodni and self.text_listy:
            f = QFont(pismo_listy())
            f.setPixelSize(max(6, round(h * 0.42)))
            p.setFont(f)
            p.setPen(fg)
            fm = QFontMetricsF(f)
            text = fm.elidedText(self.text_listy, Qt.TextElideMode.ElideRight, w - IKONA_PX - TLACITKA_PX)
            p.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, text)
        rect = self.rect_prekryvu()
        self.kresba.kresli(p, rect, self.text, self.t, self.aktivni, bg)
        if self.hranice:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor("#ff2bd6"), 1, Qt.PenStyle.DashLine))
            p.drawRect(rect.adjusted(0, 0, -1, -1))
        p.end()
        return img

    def paintEvent(self, _):
        p = QPainter(self)
        p.fillRect(self.rect(), self.palette().window())
        k = self.meritko()
        ostre = self.zoom == 0 or k < 1     # vykreslit rovnou ve větším rozlišení, jinak zvětšit pixely
        img = self.snimek(k * self.devicePixelRatioF() if ostre else 1.0)
        tw, th = self.sirka * k, (self.vyska + 6) * k
        cil = QRectF((self.width() - tw) / 2, 8, tw, th)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        p.fillRect(cil.adjusted(-1, -1, 1, 1), QColor(0, 0, 0, 90))
        p.drawImage(cil, img)
        if k < 1 or self.zoom and k < self.zoom:
            p.setPen(self.palette().placeholderText().color())
            p.drawText(QRectF(cil.right() - 160, cil.bottom() + 3, 160, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignTop, f"zmenšeno na {k:.0%}")


# --- dialogy -------------------------------------------------------------------------------

class DialogJmena(QDialog):
    """Id (jméno souboru, [a-z0-9_-]+) a název stylu."""

    def __init__(self, parent, title, sid="", nazev="", popis=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        form = QFormLayout(self)
        if popis:
            lbl = QLabel(popis)
            lbl.setWordWrap(True)
            form.addRow(lbl)
        self.id = QLineEdit(sid)
        self.id.setPlaceholderText("malá písmena, číslice, - a _")
        self.nazev = QLineEdit(nazev)
        self.nazev.setMaxLength(60)
        self.chyba = QLabel()
        self.chyba.setStyleSheet("color: #c0392b")
        form.addRow("Id (soubor):", self.id)
        form.addRow("Název:", self.nazev)
        form.addRow(self.chyba)
        self.bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.bb.accepted.connect(self.accept)
        self.bb.rejected.connect(self.reject)
        form.addRow(self.bb)
        self.id.textChanged.connect(self._kontrola)
        self._kontrola()
        self.resize(380, self.sizeHint().height())

    def _kontrola(self):
        sid = self.id.text().strip()
        ok = bool(titulek.ID_RE.fullmatch(sid))
        self.chyba.setText("" if ok or not sid else "Id smí mít jen malá písmena bez diakritiky, číslice, - a _.")
        self.bb.button(QDialogButtonBox.StandardButton.Ok).setEnabled(ok)

    def hodnoty(self):
        return self.id.text().strip(), self.nazev.text().strip()


# --- editor ------------------------------------------------------------------------------------

class EditorTitulku(QWidget):
    """Editor stylů titulků oken. Signály: styl_ulozen(id) po zápisu / smazání stylu,
    config_ulozen(cesta) po zápisu configu (daemon ho přenačte i sám)."""
    styl_ulozen = Signal(str)
    config_ulozen = Signal(str)

    def __init__(self, parent=None, styl=None, config_path=None):
        super().__init__(parent)
        self.setWindowFlag(Qt.WindowType.Window, True)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.cesta_configu = config_path or paths.config_file()
        self.styly = {}
        self._ikony = {}
        self.sid = None
        self.styl = None            # upravovaný styl (úplný, i s reakcemi)
        self.puvodni = None         # styl, jak je na disku / v předvolbě (neuložené změny = rozdíl)
        self.chyby = []
        self._plnim = False
        self.reakce = None          # vybraná reakce: ("stav", id) / ("nalada", id)
        self.okna = []              # živé session claude
        self.prepisy = titulek.Prepisy()
        self.prepisy.nacti()
        self.t, self._posledni = 0.0, time.monotonic()
        self.pauza = False
        self.rychlost = 1.0
        self._nacti_config()

        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        split = QSplitter(Qt.Orientation.Horizontal)
        split.addWidget(self._seznam())
        prava = QWidget()
        pl = QVBoxLayout(prava)
        pl.setContentsMargins(0, 0, 0, 0)
        self.nahled = NahledListy()
        self.nahled.max_sirka = self.cfg_titulek.get("max_sirka", 0.85)
        pl.addWidget(self.nahled)
        pl.addWidget(self._ovladani())
        self.tabs = QTabWidget()
        self.tabs.addTab(self._zalozka_styl(), "Styl")
        self.tabs.addTab(self._zalozka_reakce(), "Reakce na stav")
        self.tabs.addTab(self._zalozka_text(), "Text titulku")
        self.tabs.addTab(self._zalozka_okna(), "Běžící okna")
        self.tabs.currentChanged.connect(self._zalozka)
        self.tabs.installEventFilter(self)
        pl.addWidget(self.tabs, 1)
        split.addWidget(prava)
        split.setStretchFactor(1, 1)
        split.setSizes([250, 900])
        lay.addWidget(split, 1)
        lay.addLayout(self._spodek())

        self.timer = QTimer(self)
        self.timer.setInterval(SNIMEK_MS)
        self.timer.timeout.connect(self._tik)
        sc = QShortcut(QKeySequence(QKeySequence.StandardKey.Save), self)
        sc.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        sc.activated.connect(self.ulozit_styl)
        self.setMinimumSize(1000, 700)
        self.resize(1180, 800)

        self._obnov_seznam()
        prvni = styl if styl is not None else self.cfg_titulek.get("styl", "nativni")
        if prvni not in self.styly:
            if styl is not None:
                self._chyba_po_startu = f"Styl {styl!r} neexistuje, otevřen styl z configu."
            prvni = self.cfg_titulek.get("styl") if self.cfg_titulek.get("styl") in self.styly else "nativni"
        self.vyber(prvni, ptat=False)
        self._obnov_okna()
        if getattr(self, "_chyba_po_startu", None):
            self.hlaska(self._chyba_po_startu, chyba=True)

    def eventFilter(self, obj, ev):
        if obj is self.tabs and ev.type() == QEvent.Type.Resize:
            w = self.tabs.width() - 40          # okraje a posuvník
            self.panel.preskladej(self.panel.sloupcu_pro(w))
            # reakce: co nejvíc sloupců panelu (tabulka i nejužší), zbylá šířka do tabulky (nejvýš plná)
            w -= 10
            n = self.panel_r.sloupcu_pro(w - TABULKA_REAKCI[0])
            self.tab_r.setFixedWidth(max(TABULKA_REAKCI[0], min(TABULKA_REAKCI[1], w - self.panel_r.sirka_pro(n))))
            self.panel_r.preskladej(n)
        return super().eventFilter(obj, ev)

    # --- config ---

    def _nacti_config(self):
        cfg = config.load(self.cesta_configu)
        self.cfg = cfg.data
        t = cfg.data.get("titulek") if isinstance(cfg.data.get("titulek"), dict) else {}
        self.cfg_titulek = {**titulek.defaults(), **t}

    def zmeny_configu(self):
        """{cesta: hodnota} polí záložky Text, která se liší od configu."""
        out = {}
        for k, v in (("titulek.sablona", self.e_sablona.text()), ("titulek.repo_jmeno", self.c_repo.currentData()),
                     ("titulek.zapnuto", self.c_zapnuto.isChecked())):
            if self.cfg_titulek.get(k.split(".", 1)[1]) != v:
                out[k] = v
        return out

    def uloz_config(self, zmeny):
        """Zapíše změny do configu (jen jiné než platné hodnoty) jako dialog nastavení; True = v pořádku."""
        zmeny = {k: v for k, v in zmeny.items() if _get(self.cfg, k) != v}
        if not zmeny:
            return True
        path = self.cesta_configu
        try:
            text = nastaveni.upravit_text(nastaveni._read(path), zmeny)
        except Exception as e:      # rozbitý TOML (chyby tomlkit dědí z ValueError)
            self.hlaska(f"{_short(path)} nejde upravit ({e}). Oprav ho v editoru.", chyba=True)
            return False
        jmeno = config._short(path) + ":"
        pred = {e[len(jmeno):] if e.startswith(jmeno) else e for e in config.load(path).errors}
        nove = [nastaveni._short_err(e) for e in nastaveni._check(text) if e not in pred]
        if nove:
            self.hlaska("Config neuložen: " + "; ".join(nove), chyba=True)
            return False
        try:
            nastaveni._write(path, text)
        except OSError as e:
            self.hlaska(f"Config nejde zapsat ({e}).", chyba=True)
            return False
        self._nacti_config()
        self.config_ulozen.emit(path)
        self._obnov_text()
        self._obnov_titulek()
        return True

    # --- levý sloupec: seznam stylů ---

    def _tlacitko(self, text, fn, tip=""):
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setAutoDefault(False)
        b.clicked.connect(lambda _=False: fn())
        return b

    def _seznam(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(QLabel("<b>Styly titulku</b>"))
        self.seznam = QListWidget()
        self.seznam.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.seznam.setIconSize(QSize(*IKONA_SEZNAMU))
        self.seznam.setSpacing(1)
        self.seznam.currentItemChanged.connect(self._vybran_v_seznamu)
        v.addWidget(self.seznam, 1)
        g = QGridLayout()
        g.setSpacing(4)
        self.b_novy = self._tlacitko("Nový…", self.novy, "nový styl z výchozích hodnot")
        self.b_dup = self._tlacitko("Duplikovat…", self.duplikovat,
                                    "kopie aktuálního stylu (i s neuloženými změnami) pod novým id")
        self.b_prejm = self._tlacitko("Přejmenovat…", self.prejmenovat, "změní id a název tvého stylu")
        self.b_smazat = self._tlacitko("Smazat", self.smazat, "smaže tvůj styl (u upravené předvolby vrátí původní)")
        self.b_import = self._tlacitko("Import…", self.importovat, "styl ze souboru TOML")
        self.b_export = self._tlacitko("Export…", self.exportovat, "uloží aktuální styl do souboru TOML")
        for i, b in enumerate((self.b_novy, self.b_dup, self.b_prejm, self.b_smazat, self.b_import, self.b_export)):
            g.addWidget(b, i // 2, i % 2)
        v.addLayout(g)
        self.l_slozka = QLabel(f"<small>Tvoje styly: {_html(_short(titulek.styly_dir()))}</small>")
        self.l_slozka.setWordWrap(True)
        v.addWidget(self.l_slozka)
        w.setMinimumWidth(230)
        return w

    def _obnov_seznam(self, vybrat=None):
        self.chyby = []
        self.styly = titulek.styly(self.chyby)
        self.seznam.blockSignals(True)
        self.seznam.clear()
        predvolby = [sid for sid in self.styly if titulek.je_predvolba(sid)]
        vlastni = [sid for sid in self.styly if not titulek.je_predvolba(sid)]
        for nadpis, sidy in (("Předvolby", predvolby), ("Tvoje styly", vlastni)):
            it = QListWidgetItem(nadpis if sidy or nadpis == "Předvolby" else f"{nadpis} (zatím žádné)")
            it.setFlags(Qt.ItemFlag.NoItemFlags)
            f = it.font()
            f.setBold(True)
            it.setFont(f)
            self.seznam.addItem(it)
            for sid in sidy:
                self._polozka(sid)
        self.seznam.blockSignals(False)
        self._oznac_v_seznamu(vybrat or self.sid)

    def _polozka(self, sid):
        s = self.styly[sid]
        znacka = " · tvoje verze" if titulek.je_predvolba(sid) and self._je_uzivatelsky(sid) else ""
        it = QListWidgetItem(self._ikona_stylu(s), f"{s['nazev']}\n{sid}{znacka}")
        it.setData(Qt.ItemDataRole.UserRole, sid)
        it.setToolTip(f"id {sid}" + (" · vestavěná předvolba" if titulek.je_predvolba(sid) else ""))
        if sid == self.cfg_titulek.get("styl"):
            f = it.font()
            f.setBold(True)
            it.setFont(f)
            nazev, _, zbytek = it.text().partition("\n")
            it.setText(f"{nazev} ✓\n{zbytek}")
            it.setToolTip(it.toolTip() + " · zvolený v configu ([titulek] styl)")
        self.seznam.addItem(it)

    def _ikona_stylu(self, s):
        """Malý náhled stylu (jeho název jeho písmem) pro seznam; cache podle obsahu stylu."""
        klic = repr(s)
        if klic not in self._ikony:
            eff = titulek.efektivni(s, "idle", "klid")
            w, h = IKONA_SEZNAMU
            img = titulek_kresba.nahled(eff, s["nazev"], w, h, 0.8, True, barva_listy(True))
            pm = QPixmap(w, h)
            pm.fill(barva_listy(True))
            p = QPainter(pm)
            p.drawImage(0, 0, img)
            p.end()
            self._ikony[klic] = QIcon(pm)
        return self._ikony[klic]

    def _oznac_v_seznamu(self, sid):
        self.seznam.blockSignals(True)
        for i in range(self.seznam.count()):
            if self.seznam.item(i).data(Qt.ItemDataRole.UserRole) == sid:
                self.seznam.setCurrentRow(i)
                break
        self.seznam.blockSignals(False)

    @staticmethod
    def _je_uzivatelsky(sid):
        return os.path.isfile(os.path.join(titulek.styly_dir(), sid + ".toml"))

    def je_predvolba(self):
        """Upravuje se předvolba bez vlastní verze (uložení se zeptá na id)?"""
        return bool(self.sid) and titulek.je_predvolba(self.sid) and not self._je_uzivatelsky(self.sid)

    def _vybran_v_seznamu(self, it, _=None):
        if it is None:
            return
        sid = it.data(Qt.ItemDataRole.UserRole)
        if sid != self.sid and not self.vyber(sid):
            QTimer.singleShot(0, lambda: self._oznac_v_seznamu(self.sid))

    def vyber(self, sid, ptat=True):
        """Načte styl do editoru; při neuložených změnách se nejdřív zeptá. True = přepnuto."""
        if ptat and not self.muze_prepnout():
            return False
        if sid not in self.styly:
            return False
        self.sid = sid
        self.styl = copy.deepcopy(self.styly[sid])
        self.puvodni = copy.deepcopy(self.styl)
        self._oznac_v_seznamu(sid)
        self._naplnit()
        chyby = [c for c in self.chyby if c.startswith(sid + ".toml")]
        if chyby:
            self.hlaska("Soubor stylu má chyby (opraví se uložením): " + "; ".join(chyby), chyba=True)
        elif self.je_predvolba():
            self.hlaska(f"{self.styl['nazev']} je vestavěná předvolba: úpravy se uloží jako nový styl "
                        "(Uložit styl se zeptá na id).")
        else:
            self.hlaska("")
        return True

    # --- náhled a jeho ovládání ---

    def _ovladani(self):
        box = QFrame()
        g = QGridLayout(box)
        g.setContentsMargins(0, 0, 0, 0)
        g.setHorizontalSpacing(6)
        g.setVerticalSpacing(4)

        r1 = QHBoxLayout()
        self.c_stav = QComboBox()
        for s in titulek.STAVY:
            self.c_stav.addItem(f"{titulek.STAV_TEXT.get(s, s)} ({s})", s)
        self.c_stav.currentIndexChanged.connect(self._zmena_nahledu)
        self.c_nalada = QComboBox()
        for n in titulek.NALADY:
            self.c_nalada.addItem(titulek.NALADA_TEXT.get(n, n), n)
        self.c_nalada.currentIndexChanged.connect(self._zmena_nahledu)
        self.ch_aktivni = QCheckBox("aktivní okno")
        self.ch_aktivni.setChecked(True)
        self.ch_aktivni.toggled.connect(self._zmena_listy)
        self.c_motiv = QComboBox()
        for k, t in MOTIV_TEXT.items():
            self.c_motiv.addItem(t, k)
        self.c_motiv.setToolTip("barva lišty: z motivu KDE (kdeglobals), nebo zkusmo tmavá / světlá")
        self.c_motiv.currentIndexChanged.connect(self._zmena_listy)
        self.s_sirka = QSpinBox()
        self.s_sirka.setRange(200, 3000)
        self.s_sirka.setSuffix(" px")
        self.s_sirka.setValue(LISTA[0])
        self.s_sirka.setToolTip("šířka lišty (okna terminálu)")
        self.s_vyska = QSpinBox()
        self.s_vyska.setRange(16, 80)
        self.s_vyska.setSuffix(" px")
        self.s_vyska.setValue(LISTA[1])
        self.s_vyska.setToolTip("výška titulkové lišty")
        self.c_zoom = QComboBox()
        self.c_zoom.addItem("přizpůsobit", 0)
        for z in (1, 2, 3, 4):
            self.c_zoom.addItem(f"{z}× pixely" if z > 1 else "1× skutečná", z)
        self.c_zoom.setToolTip("zvětšení náhledu: přizpůsobit šířce (ostře), nebo N× bez vyhlazení (pixely "
                               "jsou vidět, jako na liště)")
        for w in (self.s_sirka, self.s_vyska):
            w.valueChanged.connect(self._zmena_listy)
        self.c_zoom.currentIndexChanged.connect(self._zmena_listy)
        for t, w in (("Stav:", self.c_stav), ("Nálada:", self.c_nalada), (None, self.ch_aktivni),
                     ("Lišta:", self.c_motiv), (None, self.s_sirka), ("×", self.s_vyska), (None, self.c_zoom)):
            if t:
                r1.addWidget(QLabel(t))
            r1.addWidget(w)
        r1.addStretch(1)
        g.addLayout(r1, 0, 0)

        r2 = QHBoxLayout()
        self.c_kontext = QComboBox()
        self.c_kontext.setToolTip("hodnoty polí šablony: ukázka, nebo pracovní složka běžícího okna claude")
        self.c_kontext.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.c_kontext.setMinimumContentsLength(12)
        self.c_kontext.activated.connect(self._vybran_kontext)
        r2.addWidget(QLabel("Kontext:"))
        r2.addWidget(self.c_kontext)
        self.e_kontext = {}
        for k, t in UKAZKA_POLE:
            lbl = QLabel(t + ":")
            lbl.setToolTip(f"{{{k}}}")
            r2.addWidget(lbl)
            e = QLineEdit(UKAZKA[k])
            e.setPlaceholderText(t.lower())
            e.setToolTip(f"{{{k}}}: {titulek.POLE.get(k, '')}")
            e.setMinimumWidth(60)
            e.textEdited.connect(self._zmena_nahledu)
            self.e_kontext[k] = e
            r2.addWidget(e, 1)
        g.addLayout(r2, 1, 0)

        r3 = QHBoxLayout()
        self.b_pauza = QToolButton()
        self.b_pauza.setText("⏸ Pauza")
        self.b_pauza.setToolTip("zastavit / pustit animaci")
        self.b_pauza.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.b_pauza.clicked.connect(self.prepni_pauzu)
        self.b_krok = QToolButton()
        self.b_krok.setText("⏭ Krok")
        self.b_krok.setToolTip("o jeden snímek dál (při pauze)")
        self.b_krok.clicked.connect(self.krok)
        self.c_rychlost = QComboBox()
        for r in RYCHLOSTI:
            self.c_rychlost.addItem(f"{r:g}×", r)
        self.c_rychlost.setCurrentIndex(RYCHLOSTI.index(1.0))
        self.c_rychlost.setToolTip("rychlost přehrávání náhledu (styl se nemění)")
        self.c_rychlost.currentIndexChanged.connect(lambda _: setattr(self, "rychlost", self.c_rychlost.currentData()))
        self.ch_puvodni = QCheckBox("původní text lišty")
        self.ch_puvodni.setChecked(True)
        self.ch_puvodni.setToolTip("ukázat pod překryvem text, který kreslí správce oken (co pozadí nezakryje, "
                                   "bude vidět)")
        self.ch_puvodni.toggled.connect(self._zmena_listy)
        self.ch_hranice = QCheckBox("hranice překryvu")
        self.ch_hranice.toggled.connect(self._zmena_listy)
        self.l_cas = QLabel()
        self.l_cas.setMinimumWidth(60)
        for w in (self.b_pauza, self.b_krok, QLabel("Rychlost:"), self.c_rychlost, self.l_cas, self.ch_puvodni,
                  self.ch_hranice):
            r3.addWidget(w)
        self.l_text = ZkracenyText()
        self.l_text.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        r3.addSpacing(12)
        r3.addWidget(self.l_text, 1)
        g.addLayout(r3, 2, 0)
        return box

    def kontext_pole(self):
        return {k: e.text() for k, e in self.e_kontext.items()}

    def okno_kontextu(self):
        """Vybraná session pro kontext náhledu, nebo None (ukázka)."""
        pid = self.c_kontext.currentData()
        return next((o for o in self.okna if o["pid"] == pid), None)

    def _vybran_kontext(self, _=None):
        o = self.okno_kontextu()
        if o is None:
            hodnoty = dict(UKAZKA)
        else:
            hodnoty = {**kontext_slozky(o["cwd"], self.c_repo.currentData()), "tema": self.e_kontext["tema"].text()}
        for k, e in self.e_kontext.items():
            e.setText(hodnoty.get(k, ""))
        self._zmena_nahledu()

    def kontext_z_okna(self, pid):
        """Kontext náhledu podle běžícího okna (pid claude)."""
        i = self.c_kontext.findData(pid)
        if i >= 0:
            self.c_kontext.setCurrentIndex(i)
            self._vybran_kontext()

    def platny_styl(self):
        styl, _ = titulek.validuj_styl(self.styl)
        return styl

    def efektivni(self):
        return titulek.efektivni(self.platny_styl(), self.c_stav.currentData(), self.c_nalada.currentData())

    def text_nahledu(self, eff=None):
        eff = eff or self.efektivni()
        o = self.okno_kontextu()
        # jako daemon (titulek_okno): s vektorovým indikátorem stavu nahradí ikonu znaku v textu
        ikona = "" if eff.get("indikator", {}).get("druh", "zadny") != "zadny" else eff.get("ikona", "")
        k = ukazkovy_kontext(self.kontext_pole(), self.c_stav.currentData(), self.c_nalada.currentData(),
                             ikona, o["cwd"] if o else None)
        prepis = self.prepisy.pro(o["pid"]) if o else {}
        prepis = {x: prepis[x] for x in ("text", "sablona") if x in prepis}
        return titulek.text_okna(self.e_sablona.text(), k, prepis), k

    def _zmena_listy(self, *_):
        n = self.nahled
        n.aktivni = self.ch_aktivni.isChecked()
        n.motiv = self.c_motiv.currentData()
        n.sirka, n.vyska = self.s_sirka.value(), self.s_vyska.value()
        n.zoom = self.c_zoom.currentData()
        n.puvodni, n.hranice = self.ch_puvodni.isChecked(), self.ch_hranice.isChecked()
        n.obnov_vysku()
        self._zmena_nahledu()

    def _zmena_nahledu(self, *_):
        """Styl, stav, nálada nebo kontext se změnily: nový efektivní styl a text náhledu."""
        if self.styl is None or self._plnim:
            return
        eff = self.efektivni()
        n = self.nahled
        if n.motiv != "kde":
            eff = _bez_listy(eff, MOTIVY[n.motiv][2 if n.aktivni else 3])
        n.nastav_styl(eff)
        n.text, kontext = self.text_nahledu(eff)
        n.text_listy = (f"✳ {kontext.tema}" if kontext.tema else "Claude Code") + " — Konsole"
        self.l_text.nastav(f"text: {n.text}")
        self._obnov_vysledek()
        n.update()

    def _tik(self):
        ted = time.monotonic()
        dt = min(0.25, ted - self._posledni)
        self._posledni = ted
        if not self.pauza:
            self.t += dt * self.rychlost
            self._ukaz_cas()

    def _ukaz_cas(self):
        self.nahled.t = self.t
        self.l_cas.setText(f"t = {self.t:5.1f} s")
        if self.nahled.kresba.animuje or "{cas}" in self.e_sablona.text():
            self.nahled.update()

    def prepni_pauzu(self):
        self.pauza = not self.pauza
        self.b_pauza.setText("▶ Přehrát" if self.pauza else "⏸ Pauza")
        self._posledni = time.monotonic()

    def krok(self):
        if not self.pauza:
            self.prepni_pauzu()
        self.t += SNIMEK_MS / 1000 * self.rychlost
        self._ukaz_cas()
        self.nahled.update()

    def showEvent(self, ev):
        super().showEvent(ev)
        self._posledni = time.monotonic()
        self.timer.start()

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self.timer.stop()

    # --- záložka Styl ---

    def _posouvatelna(self, w):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.Shape.NoFrame)
        area.setWidget(w)
        return area

    def _zalozka_styl(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 6, 6, 6)
        h = QHBoxLayout()
        h.addWidget(QLabel("Název:"))
        self.e_nazev = QLineEdit()
        self.e_nazev.setMaxLength(60)
        self.e_nazev.textEdited.connect(self._zmena_nazvu)
        h.addWidget(self.e_nazev, 1)
        self.l_id = QLabel()
        self.l_id.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        h.addWidget(self.l_id, 2)
        self.b_dup_upravit = self._tlacitko("Duplikovat a upravit…", self.duplikovat,
                                            "předvolba se sama nemění: uloží se jako tvůj nový styl")
        h.addWidget(self.b_dup_upravit)
        v.addLayout(h)
        self.panel = PanelStylu(False, ROZVRH_STYLU)
        self.panel.zmeneno.connect(self._zmena_zakladu)
        v.addWidget(self.panel, 1)
        return self._posouvatelna(w)

    def _zmena_nazvu(self, text):
        if text.strip():
            self.styl["nazev"] = text.strip()
            self._po_zmene()

    def _zmena_zakladu(self):
        h = self.panel.hodnota()
        for k, v in h.items():
            self.styl[k] = v
        self._po_zmene()

    def _po_zmene(self):
        """Po každé úpravě stylu: validace, náhled, titulek okna, souhrn reakcí."""
        _, chyby = titulek.validuj_styl(self.styl)
        self._ukaz_chyby(chyby)
        self._zmena_nahledu()
        self._obnov_titulek()
        self._obnov_tabulku_reakci()

    def _ukaz_chyby(self, chyby):
        cesty = {c.split(" – ", 1)[0] for c in chyby}
        self.panel.oznac(cesty)
        if self.reakce:
            pred = "reakce." + ("nalada." if self.reakce[0] == "nalada" else "") + self.reakce[1] + "."
            self.panel_r.oznac({c[len(pred):] for c in cesty if c.startswith(pred)})
        if chyby:
            self.hlaska("Chyba stylu: " + "; ".join(chyby), chyba=True)
        elif self._chyba:
            self.hlaska("")

    # --- záložka Reakce ---

    def _zalozka_reakce(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(6, 6, 6, 6)
        levy = QVBoxLayout()
        self.tab_r = QTableWidget(len(titulek.STAVY) + len(titulek.NALADY), 2)
        self.tab_r.setHorizontalHeaderLabels(["Reakce", "Přepisuje"])
        self.tab_r.verticalHeader().setVisible(False)
        self.tab_r.verticalHeader().setDefaultSectionSize(self.fontMetrics().height() + 8)
        self.tab_r.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.tab_r.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tab_r.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tab_r.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.tab_r.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.klice_r = [("stav", s) for s in titulek.STAVY] + [("nalada", n) for n in titulek.NALADY]
        for i, (druh, k) in enumerate(self.klice_r):
            text = (f"stav: {titulek.STAV_TEXT.get(k, k)}" if druh == "stav"
                    else f"nálada: {titulek.NALADA_TEXT.get(k, k)}")
            it = QTableWidgetItem(text)
            it.setToolTip(f"reakce.{k}" if druh == "stav" else f"reakce.nalada.{k}")
            self.tab_r.setItem(i, 0, it)
            self.tab_r.setItem(i, 1, QTableWidgetItem(""))
        self.tab_r.currentCellChanged.connect(lambda r, *_: self.vyber_reakci(r))
        # plná šířka: sloupec „Přepisuje“ se vejde i s ikonami stavu; užší, když panelu přidá sloupec (eventFilter)
        self.tab_r.setFixedWidth(TABULKA_REAKCI[1])
        levy.addWidget(self.tab_r, 1)
        lbl = QLabel("<small>Pořadí: základní styl → nálada → stav. Výběr řádku přepne i náhled.</small>")
        lbl.setWordWrap(True)
        levy.addWidget(lbl)
        self.b_r_zrusit = self._tlacitko("Zrušit reakci", self.zrusit_reakci, "vybraná reakce nic nepřepisuje")
        levy.addWidget(self.b_r_zrusit)
        self.b_r_vse = QPushButton("Rozbalit všechny skupiny")
        self.b_r_vse.setCheckable(True)
        self.b_r_vse.setToolTip("jinak jsou rozbalené jen skupiny, které vybraná reakce přepisuje "
                                "(jednotlivě: klik na nadpis skupiny)")
        self.b_r_vse.toggled.connect(lambda on: self.panel_r.rozbalit_vse(on))
        levy.addWidget(self.b_r_vse)
        h.addLayout(levy)
        pravy = QWidget()
        pv = QVBoxLayout(pravy)
        pv.setContentsMargins(0, 0, 0, 0)
        self.l_reakce = QLabel()
        self.l_reakce.setWordWrap(True)
        pv.addWidget(self.l_reakce)
        self.panel_r = PanelStylu(True, ROZVRH_REAKCE)
        self.panel_r.zmeneno.connect(self._zmena_reakce)
        pv.addWidget(self.panel_r, 1)
        self.oblast_r = self._posouvatelna(pravy)
        h.addWidget(self.oblast_r, 1)
        return w

    def _cast_reakce(self, druh, k):
        r = self.styl.get("reakce") or {}
        return (r.get("nalada") or {}).get(k, {}) if druh == "nalada" else r.get(k, {})

    def vyber_reakci(self, radek):
        if not 0 <= radek < len(self.klice_r):
            return
        tataz = self.reakce == self.klice_r[radek]
        druh, k = self.reakce = self.klice_r[radek]
        self.l_reakce.setText(f"<b>{_html(self.tab_r.item(radek, 0).text())}</b> – zaškrtni, co má reakce "
                              f"přepsat; ostatní zůstane ze základního stylu. Skupinu rozbalí klik na nadpis.")
        self.panel_r.nastav(self._cast_reakce(druh, k), self.platny_styl(), ponechat=tataz)
        self._plnim = True
        combo = self.c_stav if druh == "stav" else self.c_nalada
        combo.setCurrentIndex(combo.findData(k))
        if druh == "nalada" and self.c_stav.currentData() in (self.styl.get("reakce") or {}):
            self.c_stav.setCurrentIndex(self.c_stav.findData("idle"))   # ať stav náladu nepřebije
        self._plnim = False
        self._zmena_nahledu()

    def _nastav_reakci(self, cast):
        druh, k = self.reakce
        r = self.styl.setdefault("reakce", {})
        if druh == "nalada":
            nal = r.setdefault("nalada", {})
            if cast:
                nal[k] = cast
            else:
                nal.pop(k, None)
                if not nal:
                    r.pop("nalada", None)
        elif cast:
            r[k] = cast
        else:
            r.pop(k, None)

    def _zmena_reakce(self):
        if self.reakce:
            self._nastav_reakci(self.panel_r.hodnota())
            self._po_zmene()

    def zrusit_reakci(self):
        if self.reakce:
            self._nastav_reakci({})
            self.panel_r.nastav({}, self.platny_styl(), ponechat=True)     # rozbalené skupiny zůstanou
            self._po_zmene()

    def _obnov_tabulku_reakci(self):
        for i, (druh, k) in enumerate(self.klice_r):
            c = self._cast_reakce(druh, k)
            casti = [SKUPINY[t].lower() for t in titulek.TABULKY if t in c]
            if "ikona" in c:
                casti.append(f"ikona {c['ikona']!s}" if c["ikona"] else "bez ikony")
            it = self.tab_r.item(i, 1)
            it.setText(", ".join(casti) or "–")
            it.setToolTip(", ".join(casti))
            f = self.tab_r.item(i, 0).font()
            f.setBold(bool(c))
            self.tab_r.item(i, 0).setFont(f)

    # --- záložka Text ---

    def _menu_poli(self, cil):
        m = QMenu(self)
        for pole, popis in titulek.POLE.items():
            a = m.addAction(f"{{{pole}}}  –  {popis}")
            a.triggered.connect(lambda _=False, p=pole: self._vloz_pole(cil, p))
        m.addSeparator()
        a = m.addAction("[ … ]  –  volitelný úsek (jen když pole v něm mají hodnotu)")
        a.triggered.connect(lambda: self._vloz_text(cil, "[ · ]", 3))
        return m

    def _vloz_pole(self, cil, pole):
        self._vloz_text(cil, f"{{{pole}}}")

    def _vloz_text(self, cil, text, zpet=0):
        cil.insert(text)
        if zpet:
            cil.setCursorPosition(cil.cursorPosition() - zpet + 2)
        cil.setFocus()
        cil.textEdited.emit(cil.text())

    def _tlacitko_poli(self, cil):
        b = QToolButton()
        b.setText("Vložit pole ▸")
        b.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        b.setMenu(self._menu_poli(cil))
        return b

    def _zalozka_text(self):
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(6, 6, 6, 6)
        form = QFormLayout()
        self.c_zapnuto = QCheckBox("kreslit stylizovaný titulek přes lištu terminálu")
        self.c_zapnuto.toggled.connect(self._zmena_textu)
        form.addRow("Zapnuto:", self.c_zapnuto)
        h = QHBoxLayout()
        self.e_sablona = QLineEdit()
        self.e_sablona.setPlaceholderText(titulek.SABLONA)
        self.e_sablona.textEdited.connect(self._zmena_textu)
        h.addWidget(self.e_sablona, 1)
        h.addWidget(self._tlacitko_poli(self.e_sablona))
        b = self._tlacitko("Výchozí", lambda: (self.e_sablona.setText(titulek.SABLONA), self._zmena_textu()),
                           titulek.SABLONA)
        h.addWidget(b)
        form.addRow("Šablona:", h)
        self.l_vysledek = QLabel()
        self.l_vysledek.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.l_vysledek.setWordWrap(True)
        form.addRow("Výsledek:", self.l_vysledek)
        self.l_varovani = QLabel()
        self.l_varovani.setWordWrap(True)
        form.addRow("", self.l_varovani)
        self.c_repo = QComboBox()
        self.c_repo.addItem("jméno kořenové složky repa", "slozka")
        self.c_repo.addItem("jméno z URL origin (jinak složka)", "remote")
        self.c_repo.currentIndexChanged.connect(self._zmena_textu)
        self.c_repo.currentIndexChanged.connect(lambda _: self.okno_kontextu() and self._vybran_kontext())
        form.addRow("{repo}:", self.c_repo)
        self.l_styl_cfg = QLabel()
        form.addRow("Styl v configu:", self.l_styl_cfg)
        v.addLayout(form)
        napoveda = QLabel(
            "<small>Pole ve složených závorkách nahradí hodnota (seznam v „Vložit pole“). Úsek v hranatých "
            "závorkách se vypíše, jen když všechna pole v něm mají hodnotu: <code>{projekt}[ › {podslozka}]</code>. "
            "Doslovné závorky: <code>\\[ \\] \\{ \\}</code>. Bez pole <code>{ikona}</code> se ikona stavu dá "
            "před text. Ukládá se do configu (sekce [titulek]), běžící familiar ho načte sám.</small>")
        napoveda.setWordWrap(True)
        v.addWidget(napoveda)
        h = QHBoxLayout()
        h.addStretch(1)
        self.b_text_zahodit = self._tlacitko("Vrátit", self._obnov_text, "hodnoty z configu")
        self.b_text_ulozit = self._tlacitko("Uložit do configu", self.ulozit_text,
                                            f"zapíše šablonu, {{repo}} a zapnutí do {_short(self.cesta_configu)}")
        h.addWidget(self.b_text_zahodit)
        h.addWidget(self.b_text_ulozit)
        v.addLayout(h)
        v.addStretch(1)
        self._obnov_text()
        return self._posouvatelna(w)

    def _obnov_text(self):
        """Pole záložky Text podle configu."""
        t = self.cfg_titulek
        self._plnim = True
        self.c_zapnuto.setChecked(bool(t.get("zapnuto")))
        self.e_sablona.setText(t.get("sablona", titulek.SABLONA))
        self.c_repo.setCurrentIndex(max(0, self.c_repo.findData(t.get("repo_jmeno", "slozka"))))
        self._plnim = False
        sid = t.get("styl", "nativni")
        nazev = self.styly.get(sid, {}).get("nazev", sid) if self.styly else sid
        self.l_styl_cfg.setText(f"{_html(nazev)} ({_html(sid)}){'' if t.get('zapnuto') else ' – vypnuto'}"
                                " · změní tlačítko Použít dole")
        self._zmena_textu()

    def _zmena_textu(self, *_):
        if self._plnim:
            return
        self._zmena_nahledu()
        self._obnov_titulek()
        zmeny = bool(self.zmeny_configu())
        self.b_text_ulozit.setEnabled(zmeny)
        self.b_text_zahodit.setEnabled(zmeny)

    def _obnov_vysledek(self):
        if not hasattr(self, "l_vysledek"):
            return
        self.l_vysledek.setText(f"<b>{_html(self.nahled.text) or '<i>(prázdný)</i>'}</b>")
        nezname = titulek.nezname_pole(self.e_sablona.text())
        self.l_varovani.setText(
            "<span style='color:#9a6700'>Neznámé pole (zůstane v textu doslovně): "
            + ", ".join(f"{{{_html(p)}}}" for p in nezname) + "</span>" if nezname else "")

    def ulozit_text(self):
        return self.uloz_config(self.zmeny_configu()) and (self.hlaska(
            f"Text titulku uložen do {_short(self.cesta_configu)}; běžící familiar ho načte sám.") or True)

    # --- záložka Běžící okna ---

    def _zalozka_okna(self):
        w = QWidget()
        h = QHBoxLayout(w)
        h.setContentsMargins(6, 6, 6, 6)
        levy = QVBoxLayout()
        self.strom = QTreeWidget()
        self.strom.setHeaderLabels(["pid", "Složka", "Repo · větev", "Přepis"])
        self.strom.setRootIsDecorated(False)
        self.strom.currentItemChanged.connect(lambda *_: self._vybrano_okno())
        levy.addWidget(self.strom, 1)
        hb = QHBoxLayout()
        hb.addWidget(self._tlacitko("Obnovit seznam", self._obnov_okna, "znovu najít běžící claude"))
        hb.addStretch(1)
        levy.addLayout(hb)
        h.addLayout(levy, 3)

        self.box_okno = QGroupBox("Titulek vybraného okna")
        form = QFormLayout(self.box_okno)
        self.r_vychozi = QRadioButton("výchozí (šablona z configu)")
        self.r_text = QRadioButton("pevný text")
        self.r_sablona = QRadioButton("vlastní šablona")
        self.g_okno = QButtonGroup(self)
        for i, r in enumerate((self.r_vychozi, self.r_text, self.r_sablona)):
            self.g_okno.addButton(r, i)
        self.r_vychozi.setChecked(True)
        form.addRow(self.r_vychozi)
        self.e_o_text = QLineEdit()
        self.e_o_text.setPlaceholderText("např. Anténa F3.8")
        self.e_o_text.textEdited.connect(lambda _: self.r_text.setChecked(True))
        form.addRow(self.r_text, self.e_o_text)
        hs = QHBoxLayout()
        self.e_o_sablona = QLineEdit()
        self.e_o_sablona.textEdited.connect(lambda _: self.r_sablona.setChecked(True))
        hs.addWidget(self.e_o_sablona, 1)
        hs.addWidget(self._tlacitko_poli(self.e_o_sablona))
        form.addRow(self.r_sablona, hs)
        self.c_o_styl = QComboBox()
        form.addRow("Styl:", self.c_o_styl)
        hb = QHBoxLayout()
        self.b_o_pouzit = self._tlacitko("Použít na okno", self.pouzit_na_okno,
                                         "zapíše přepis titulku tohoto okna (běžící familiar ho převezme)")
        self.b_o_zpet = self._tlacitko("Zpět na výchozí", self.okno_zpet, "zruší přepis titulku tohoto okna")
        self.b_o_nahled = self._tlacitko("Kontext do náhledu", lambda: self.okno() and
                                         self.kontext_z_okna(self.okno()["pid"]),
                                         "náhled nahoře ukáže repo, složku a větev tohoto okna")
        for b in (self.b_o_pouzit, self.b_o_zpet, self.b_o_nahled):
            hb.addWidget(b)
        form.addRow(hb)
        self.l_okno = QLabel()
        self.l_okno.setWordWrap(True)
        form.addRow(self.l_okno)
        h.addWidget(self.box_okno, 4)
        return w

    def _obnov_okna(self):
        """Znovu najde běžící claude a načte přepisy (soubor mohl změnit `familiar titulek`)."""
        self.okna = zive_session()
        self.prepisy.nacti()
        vybrany = self.okno()["pid"] if self.okno() else None
        self.strom.blockSignals(True)
        self.strom.clear()
        for o in self.okna:
            g = kontext_slozky(o["cwd"], self.c_repo.currentData())
            p = self.prepisy.pro(o["pid"])
            popis = ", ".join(f"{k}: {p[k]}" for k in titulek.POLE_PREPISU if k in p) or "–"
            it = QTreeWidgetItem([str(o["pid"]), o["jmeno"], " · ".join(x for x in (g["repo"], g["vetev"]) if x)
                                  or "–", popis])
            it.setToolTip(1, o["cwd"])
            it.setData(0, Qt.ItemDataRole.UserRole, o["pid"])
            self.strom.addTopLevelItem(it)
            if o["pid"] == vybrany:
                self.strom.setCurrentItem(it)
        for i in range(4):
            self.strom.resizeColumnToContents(i)
        self.strom.blockSignals(False)
        if self.strom.currentItem() is None and self.strom.topLevelItemCount():
            self.strom.setCurrentItem(self.strom.topLevelItem(0))
        # kontext náhledu: ukázka + okna
        pid = self.c_kontext.currentData()
        self.c_kontext.blockSignals(True)
        self.c_kontext.clear()
        self.c_kontext.addItem("ukázka", None)
        for o in self.okna:
            self.c_kontext.addItem(f"okno {o['jmeno']} ({o['pid']})", o["pid"])
        self.c_kontext.setCurrentIndex(max(0, self.c_kontext.findData(pid)))
        self.c_kontext.blockSignals(False)
        self._obnov_styly_okna()
        self._vybrano_okno()
        self._zmena_nahledu()

    def _obnov_styly_okna(self):
        cur = self.c_o_styl.currentData()
        self.c_o_styl.clear()
        self.c_o_styl.addItem("styl z configu", "")
        for sid, s in self.styly.items():
            self.c_o_styl.addItem(f"{s['nazev']} ({sid})", sid)
        self.c_o_styl.setCurrentIndex(max(0, self.c_o_styl.findData(cur)))

    def okno(self):
        it = self.strom.currentItem() if hasattr(self, "strom") else None
        if it is None:
            return None
        pid = it.data(0, Qt.ItemDataRole.UserRole)
        return next((o for o in self.okna if o["pid"] == pid), None)

    def _vybrano_okno(self):
        o = self.okno()
        self.box_okno.setEnabled(o is not None)
        if o is None:
            self.l_okno.setText("Žádné běžící okno claude." if not self.okna else "Vyber okno vlevo.")
            return
        p = self.prepisy.pro(o["pid"])
        self.e_o_text.setText(p.get("text", ""))
        self.e_o_sablona.setText(p.get("sablona", "") or self.e_sablona.text())
        (self.r_text if p.get("text") else self.r_sablona if p.get("sablona") else self.r_vychozi).setChecked(True)
        self.c_o_styl.setCurrentIndex(max(0, self.c_o_styl.findData(p.get("styl", ""))))
        self.l_okno.setText(f"<small>{_html(_short(o['cwd']) or '(složka neznámá)')} · přepisy v "
                            f"{_html(_short(self.prepisy.cesta))}</small>")

    def pouzit_na_okno(self):
        o = self.okno()
        if o is None:
            return False
        volba = self.g_okno.checkedId()
        text = self.e_o_text.text().strip() if volba == 1 else None
        sablona = self.e_o_sablona.text().strip() if volba == 2 else None
        if volba == 1 and not text:
            self.hlaska("Pevný text je prázdný.", chyba=True)
            return False
        ok = self.prepisy.nastav(o["pid"], text=text, sablona=sablona, styl=self.c_o_styl.currentData() or None)
        self._po_prepisu(o, ok)
        return ok

    def okno_zpet(self):
        o = self.okno()
        if o is None:
            return False
        ok = self.prepisy.zrus(o["pid"])
        self._po_prepisu(o, ok)
        return ok

    def _po_prepisu(self, o, ok):
        if ok:
            p = self.prepisy.pro(o["pid"])
            self.hlaska(f"Okno {o['jmeno']} ({o['pid']}): " + ("přepis uložen" if p else "zpět na výchozí titulek")
                        + "; běžící familiar ho převezme sám.")
        else:
            self.hlaska(f"Přepis nejde zapsat do {_short(self.prepisy.cesta)}.", chyba=True)
        self._obnov_okna()

    def _zalozka(self, i):
        if self.tabs.widget(i) is not None and self.tabs.tabText(i) == "Běžící okna":
            self._obnov_okna()

    # --- spodní lišta ---

    def _spodek(self):
        h = QHBoxLayout()
        self.stav = QLabel()
        self.stav.setWordWrap(True)
        self.stav.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.stav.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self._chyba = False
        h.addWidget(self.stav, 1)
        self.b_zahodit = self._tlacitko("Zahodit změny", self.zahodit, "vrátí styl, jak je uložený")
        self.b_ulozit = self._tlacitko("Uložit styl", self.ulozit_styl,
                                       f"Ctrl+S; zapíše do {_short(titulek.styly_dir())}/<id>.toml, běžící "
                                       "familiar ho načte sám")
        self.b_pouzit = self._tlacitko("Použít", self.pouzit,
                                       "nastaví tento styl v configu ([titulek] styl) a titulky zapne")
        self.b_zavrit = self._tlacitko("Zavřít", self.close)
        for b in (self.b_zahodit, self.b_ulozit, self.b_pouzit, self.b_zavrit):
            h.addWidget(b)
        return h

    def hlaska(self, text, chyba=False):
        self._chyba = bool(chyba and text)
        color = "#c0392b" if chyba else "#2d7d46"
        self.stav.setText(f"<span style='color:{color}'>{_html(text)}</span>" if text else "")

    # --- plnění a stav ---

    def _naplnit(self):
        """Prvky podle self.styl (po výběru stylu, uložení, zahození)."""
        self.e_nazev.setText(self.styl["nazev"])
        if self.je_predvolba():
            self.l_id.setText(f"<small>id <b>{self.sid}</b> · vestavěná předvolba</small>")
        elif titulek.je_predvolba(self.sid):
            self.l_id.setText(f"<small>id <b>{self.sid}</b> · tvoje verze předvolby "
                              f"({_html(_short(titulek.styly_dir()))}/{self.sid}.toml)</small>")
        else:
            self.l_id.setText(f"<small>id <b>{self.sid}</b> · "
                              f"{_html(_short(titulek.styly_dir()))}/{self.sid}.toml</small>")
        self.b_dup_upravit.setVisible(self.je_predvolba())
        self.panel.nastav(self.styl)
        uziv = self._je_uzivatelsky(self.sid)
        self.b_smazat.setEnabled(uziv)
        self.b_prejm.setEnabled(uziv and not titulek.je_predvolba(self.sid))
        self._obnov_tabulku_reakci()
        radek = self.tab_r.currentRow()
        if radek >= 0:
            self.vyber_reakci(radek)
        else:
            self.panel_r.nastav({}, self.platny_styl())
        _, chyby = titulek.validuj_styl(self.styl)
        self._ukaz_chyby(chyby)
        self._zmena_nahledu()
        self._obnov_titulek()

    def zmeny_stylu(self):
        return self.styl is not None and self.styl != self.puvodni

    def ma_zmeny(self):
        return self.zmeny_stylu() or bool(self.zmeny_configu())

    def _obnov_titulek(self):
        if self.styl is None:
            return
        self.setWindowTitle(f"Titulky oken – {self.styl.get('nazev', self.sid)}{' *' if self.ma_zmeny() else ''}")
        if hasattr(self, "b_zahodit"):
            self.b_zahodit.setEnabled(self.zmeny_stylu())
            self.b_ulozit.setEnabled(self.zmeny_stylu())

    # --- dialogy (testy je nahrazují) ---

    def _potvrdit(self, title, text):
        return QMessageBox.question(self, title, text) == QMessageBox.StandardButton.Yes

    def _zeptej_ulozit(self, text):
        B = QMessageBox.StandardButton
        return QMessageBox.question(self, "Neuložené změny", text, B.Save | B.Discard | B.Cancel, B.Save)

    def _zeptej_jmeno(self, title, sid="", nazev="", popis=""):
        """→ (id, název) nebo None."""
        dlg = DialogJmena(self, title, sid, nazev, popis)
        try:
            return dlg.hodnoty() if dlg.exec() == QDialog.DialogCode.Accepted else None
        finally:
            dlg.deleteLater()

    def _soubor_otevrit(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import stylu titulku", paths.home(),
                                              "Styl titulku (*.toml);;Všechny soubory (*)")
        return path

    def _soubor_ulozit(self, jmeno):
        path, _ = QFileDialog.getSaveFileName(self, "Export stylu titulku", os.path.join(paths.home(), jmeno),
                                              "Styl titulku (*.toml)")
        return path

    def _nove_id(self, title, sid, nazev, popis=""):
        """Zeptá se na id a název; existující id jen s potvrzením. → (id, název) nebo None."""
        while True:
            r = self._zeptej_jmeno(title, sid, nazev, popis)
            if not r:
                return None
            sid, nazev = r
            if not titulek.ID_RE.fullmatch(sid):
                QMessageBox.warning(self, title, f"Id {sid!r} nejde použít.")
                continue
            if self._je_uzivatelsky(sid):
                if not self._potvrdit(title, f"Styl {sid} už existuje. Přepsat?"):
                    continue
            elif titulek.je_predvolba(sid) and not self._potvrdit(
                    title, f"{sid} je vestavěná předvolba. Uložit jako tvoji verzi předvolby (přebije ji)?"):
                continue
            return sid, nazev or sid

    # --- akce se styly ---

    def muze_prepnout(self):
        """Před přepnutím stylu: neuložené změny stylu uložit / zahodit / zůstat."""
        if not self.zmeny_stylu():
            return True
        r = self._zeptej_ulozit(f"Styl {self.styl['nazev']} má neuložené změny. Uložit je?")
        if r == QMessageBox.StandardButton.Save:
            return self.ulozit_styl()
        if r == QMessageBox.StandardButton.Discard:
            self.styl = copy.deepcopy(self.puvodni)
            return True
        return False

    def muze_zavrit(self):
        """True, když se editor smí zavřít (neuložený styl i text titulku se uloží nebo zahodí)."""
        if not self.ma_zmeny():
            return True
        co = [x for x, z in ((f"styl {self.styl['nazev']}", self.zmeny_stylu()),
                             ("text titulku (config)", bool(self.zmeny_configu()))) if z]
        r = self._zeptej_ulozit(f"Neuložené změny: {', '.join(co)}. Uložit je?")
        if r == QMessageBox.StandardButton.Save:
            return (not self.zmeny_stylu() or self.ulozit_styl()) and (
                not self.zmeny_configu() or self.ulozit_text())
        if r == QMessageBox.StandardButton.Discard:
            self.styl = copy.deepcopy(self.puvodni)
            self._obnov_text()
            return True
        return False

    def _zapis(self, styl):
        try:
            cesta = titulek.uloz_styl(styl)
        except (OSError, ValueError) as e:
            self.hlaska(f"Styl neuložen: {e}", chyba=True)
            QMessageBox.warning(self, "Styl nejde uložit", str(e))
            return None
        return cesta

    def ulozit_styl(self, sid=None):
        """Uloží upravovaný styl (předvolbu pod novým id). True = uloženo."""
        if self.styl is None:
            return False
        if sid is None and self.je_predvolba():
            r = self._nove_id("Uložit styl", f"{self.sid}-2", f"{self.styl['nazev']} (upravený)",
                              "Předvolba se sama nemění. Pod jakým id uložit tvůj styl?")
            if not r:
                return False
            sid, self.styl["nazev"] = r
        sid = sid or self.sid
        styl = {**copy.deepcopy(self.styl), "id": sid}
        cesta = self._zapis(styl)
        if not cesta:
            return False
        self.puvodni = copy.deepcopy(self.styl)      # ať se vyber() už neptá
        self._obnov_seznam(sid)
        self.vyber(sid, ptat=False)
        self._obnov_text()
        self._obnov_styly_okna()
        self.hlaska(f"Uloženo do {_short(cesta)}. Běžící familiar ho načte sám.")
        self.styl_ulozen.emit(sid)
        return True

    def zahodit(self):
        if self.zmeny_stylu() and self._potvrdit("Zahodit změny", "Zahodit neuložené změny stylu?"):
            self.styl = copy.deepcopy(self.puvodni)
            self._naplnit()
            self.hlaska("Změny zahozeny.")

    def novy(self):
        if not self.muze_prepnout():
            return False
        r = self._nove_id("Nový styl", "muj-styl", "Můj styl")
        if not r:
            return False
        sid, nazev = r
        return self._zaloz({**copy.deepcopy(titulek.STYL_VYCHOZI), "id": sid, "nazev": nazev})

    def duplikovat(self):
        """Kopie aktuálního stylu i s neuloženými změnami (původní styl zůstane, jak byl uložený)."""
        if self.styl is None:
            return False
        r = self._nove_id("Duplikovat styl", f"{self.sid}-2", f"{self.styl['nazev']} (kopie)")
        if not r:
            return False
        sid, nazev = r
        return self._zaloz({**copy.deepcopy(self.styl), "id": sid, "nazev": nazev})

    def _zaloz(self, styl):
        cesta = self._zapis(styl)
        if not cesta:
            return False
        if self.styl is not None:
            self.styl = copy.deepcopy(self.puvodni)       # změny odešly s kopií
        self._obnov_seznam(styl["id"])
        self.vyber(styl["id"], ptat=False)
        self._obnov_styly_okna()
        self.hlaska(f"Styl {styl['nazev']} uložen do {_short(cesta)}.")
        self.styl_ulozen.emit(styl["id"])
        return True

    def prejmenovat(self):
        """Nové id (soubor) a název uživatelského stylu; config a přepisy oken s ním se přepíšou také."""
        if not self._je_uzivatelsky(self.sid) or titulek.je_predvolba(self.sid):
            return False
        stare = self.sid
        while True:
            r = self._zeptej_jmeno("Přejmenovat styl", stare, self.styl["nazev"])
            if not r:
                return False
            sid, nazev = r
            if sid != stare and (self._je_uzivatelsky(sid) or titulek.je_predvolba(sid)):
                QMessageBox.warning(self, "Přejmenovat styl", f"Styl {sid} už existuje.")
                continue
            break
        styl = {**copy.deepcopy(self.puvodni), "id": sid, "nazev": nazev or sid}
        zmeny = copy.deepcopy(self.styl) if self.zmeny_stylu() else None
        if not self._zapis(styl):
            return False
        if sid != stare:
            titulek.smaz_styl(stare)
            if self.cfg_titulek.get("styl") == stare:
                self.uloz_config({"titulek.styl": sid})
            self.prepisy.nacti()
            for pid, p in list(self.prepisy.data.items()):
                if p.get("styl") == stare:
                    self.prepisy.nastav(pid, styl=sid)
        self._obnov_seznam(sid)
        self.vyber(sid, ptat=False)
        if zmeny is not None:       # neuložené změny zůstanou neuložené
            self.styl = {**zmeny, "nazev": nazev or sid}
            self._naplnit()
        self._obnov_styly_okna()
        self.hlaska(f"Styl přejmenován na {nazev or sid} ({sid}).")
        self.styl_ulozen.emit(sid)
        return True

    def smazat(self):
        sid = self.sid
        if not self._je_uzivatelsky(sid):
            return False
        if titulek.je_predvolba(sid):
            text = f"Smazat tvou verzi předvolby {sid}? Vrátí se vestavěná."
        else:
            text = f"Smazat styl {self.styl['nazev']} ({sid})?"
            if self.cfg_titulek.get("styl") == sid:
                text += "\nJe zvolený v configu: familiar pak použije styl nativni."
        if not self._potvrdit("Smazat styl", text):
            return False
        try:
            titulek.smaz_styl(sid)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Smazat styl", str(e))
            return False
        self.puvodni = copy.deepcopy(self.styl)
        self._obnov_seznam()
        self.vyber(sid if sid in self.styly else "nativni", ptat=False)
        self._obnov_styly_okna()
        self._obnov_text()
        self.hlaska(f"Styl {sid} smazán.")
        self.styl_ulozen.emit(sid)
        return True

    def importovat(self, cesta=None):
        """Styl ze souboru TOML (validuje se; id se navrhne ze souboru)."""
        import tomllib
        if not self.muze_prepnout():
            return False
        cesta = cesta or self._soubor_otevrit()
        if not cesta:
            return False
        try:
            with open(cesta, "rb") as f:
                d = tomllib.load(f)
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "Import stylu", f"{os.path.basename(cesta)} nejde načíst: {e}")
            return False
        styl, chyby = titulek.validuj_styl(d)
        navrh = d.get("id") if isinstance(d.get("id"), str) and titulek.ID_RE.fullmatch(d["id"]) else None
        if not navrh:
            navrh = "".join(c if c in "abcdefghijklmnopqrstuvwxyz0123456789_-" else "-"
                            for c in os.path.splitext(os.path.basename(cesta))[0].lower()).strip("-") or "import"
        popis = ("Opraveno při načtení: " + "; ".join(chyby)) if chyby else ""
        r = self._nove_id("Import stylu", navrh, styl["nazev"] if "nazev" in d else navrh, popis)
        if not r:
            return False
        sid, nazev = r
        return self._zaloz({**styl, "id": sid, "nazev": nazev})

    def exportovat(self, cesta=None):
        """Aktuální styl (i neuložené změny) do souboru TOML."""
        if self.styl is None:
            return False
        cesta = cesta or self._soubor_ulozit(f"{self.sid}.toml")
        if not cesta:
            return False
        try:
            from familiar import install
            install._atomic_write(cesta, titulek._toml(self.platny_styl()))
        except OSError as e:
            QMessageBox.warning(self, "Export stylu", str(e))
            return False
        self.hlaska(f"Exportováno do {_short(cesta)}.")
        return True

    def pouzit(self):
        """Nastaví styl v configu a zapne titulky (neuložený styl nejdřív uloží); True = hotovo."""
        if self.zmeny_stylu() and not self.ulozit_styl():
            return False
        zmeny = {**self.zmeny_configu(), "titulek.styl": self.sid, "titulek.zapnuto": True}
        if not self.uloz_config(zmeny):
            return False
        self._obnov_seznam(self.sid)
        self.hlaska(f"Titulky používají styl {self.styl['nazev']} ({self.sid}); běžící familiar ho načte sám.")
        return True

    def closeEvent(self, ev):
        if self.muze_zavrit():
            self.timer.stop()
            ev.accept()
        else:
            ev.ignore()


# --- spuštění ---------------------------------------------------------------------------

_okno = None        # otevřené okno editoru (otevri ho jen vytáhne)


def otevri(parent=None, styl=None):
    """Otevře (nebo vytáhne) nemodální okno editoru a vrátí ho; nic neblokuje. Potřebuje běžící
    QApplication (daemon), styl = id stylu, který se vybere."""
    global _okno
    w = _okno
    if w is None:
        w = _okno = EditorTitulku(parent, styl)
        w.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, True)
        w.destroyed.connect(lambda _=None: _zapomen(w))
    elif styl and styl != w.sid:
        w.vyber(styl)
    w.show()
    w.raise_()
    w.activateWindow()
    return w


def _zapomen(w):
    global _okno
    if _okno is w:
        _okno = None


def main(args=None):
    """`familiar titulky [--styl ID]`: editor jako samostatná aplikace (args = Namespace nebo argv)."""
    if args is None or isinstance(args, (list, tuple)):
        ap = argparse.ArgumentParser(prog="familiar titulky", description="editor stylů titulků oken")
        ap.add_argument("--styl", metavar="ID", help="styl, který se otevře (výchozí zvolený v configu)")
        args = ap.parse_args(sys.argv[1:] if args is None else list(args))
    app = QApplication.instance() or QApplication(sys.argv[:1])
    otevri(styl=getattr(args, "styl", None))
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
