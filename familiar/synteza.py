# Syntéza zvuků upozornění a zvukového přehledu kódem (bez Qt, jen stdlib).
#
# Každá sada (config.SADY_ZVUKU) má zvuk pro každý druh: důležitá upozornění
# (config.DRUHY_UPOZORNENI, familiar/upozorneni.py) i průběhové zvuky přehledu
# (config.DRUHY_ZVUKU, familiar/zvuky_prehled.py). Bez náhody: stejný kód = stejné vzorky
# (šum má vlastní generátor s pevným semínkem), takže zvuky jdou zapsat do balíčku
# (tools/zvuky.py → familiar/zvuky/<sada>/<druh>.wav, mono) i vyrobit za běhu jako
# varianty s „hlasem okna“: transpozice o půltóny a stereo posun (varianta(), cache
# v $XDG_CACHE_HOME/familiar/zvuky/<podpis kódu>/). Vlastní dílo projektu, CC0 1.0.
#
# Sady: „pipani“ (8-bit čtverec se střídou 25 %, jako staré konzole), „jemne“ (sinus
# s alikvótou a zvonovým doznivem), „priroda“ (dřevěné ťukání, kapky, zvonkohra, ptačí
# cvrlikání, závan větru). Významy drží napříč sadami stejný rytmus a směr melodie,
# sada mění jen barvu: kdo se naučí jednu, pozná druhy i v jiné.
import hashlib, io, math, os, shutil, struct, threading, wave

RATE = 22050
PEAK = 0.45             # rezerva proti zkreslení a hlasitosti
ATTACK_S = 0.004
SADY = ("jemne", "pipani", "priroda")
DULEZITE = ("dokonceno", "konec", "povoleni", "otazka", "chyba", "compact")
PREHLED = ("pripominka", "prijato", "cteni", "uprava", "shell", "web", "hledani", "testy_ok", "testy_chyba",
           "commit", "push", "subagent", "subagent_konec", "preruseno", "kontext", "prichod", "odchod", "tep")
DRUHY = DULEZITE + PREHLED
UROVNE = 3              # připomínka čekání: úroveň naléhavosti 1–3
# relativní špička (× PEAK): průběh je tišší už v souboru, tep skoro neslyšný
HLASITOST = {"prijato": 0.55, "cteni": 0.6, "uprava": 0.6, "shell": 0.6, "web": 0.6, "hledani": 0.6,
             "subagent": 0.7, "subagent_konec": 0.7, "prichod": 0.75, "odchod": 0.75, "tep": 0.4}
MAX_PAN = 0.85          # hlas okna: nejvíc do strany (druhý kanál ještě slyšet)
MAX_ZPOZDENI_S = 0.0004     # mezikanálové zpoždění při plném posunu (směr slyšet i ve sluchátkách)

# nota → kmitočet (rovnoměrné ladění, A4 = 440 Hz)
_N = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}


def hz(nota):
    """'C6', 'Eb4', 'F#5' → Hz."""
    k, rest = _N[nota[0]], nota[1:]
    if rest[0] in "b#":
        k += -1 if rest[0] == "b" else 1
        rest = rest[1:]
    return 440.0 * 2 ** ((k + 12 * (int(rest) - 4)) / 12)


# --- tvary vln a tóny ------------------------------------------------------------------

def _square(phase, duty=0.25):
    return 1.0 if phase % 1.0 < duty else -1.0


def _bell(phase):
    return 0.8 * math.sin(2 * math.pi * phase) + 0.2 * math.sin(4 * math.pi * phase)


def _sine(phase):
    return math.sin(2 * math.pi * phase)


def _sq(duty):
    return lambda p: _square(p, duty)


def tone(f0, dur, wave_fn, f1=None, decay=None, gain=1.0):
    """Jeden tón: kmitočet f0 (s f1 klouže lineárně k f1), náběh ATTACK_S, rovná hladina
    nebo exponenciální doznívání (decay = časová konstanta, s) a krátký konec. Fáze se
    sčítá, takže klouzání nepraská."""
    n = int(dur * RATE)
    out, phase = [], 0.0
    for i in range(n):
        t = i / RATE
        f = f0 if f1 is None else f0 + (f1 - f0) * i / n
        phase += f / RATE
        env = min(1.0, t / ATTACK_S)
        if decay:
            env *= math.exp(-t / decay)
        env *= min(1.0, (n - i) / (0.006 * RATE))         # 6 ms dolů, ať konec necvakne
        out.append(gain * env * wave_fn(phase))
    return out


def ticho(dur):
    return [0.0] * int(dur * RATE)


def trylek(f0, f1, dur, wave_fn, rychlost=36.0, hladky=False, gain=1.0):
    """Trylek: střídání f0 a f1 (rychlost střídání za s); hladky = plynulé jako ptačí trylek."""
    n = int(dur * RATE)
    out, ph = [], 0.0
    for i in range(n):
        t = i / RATE
        if hladky:
            f = f0 + (f1 - f0) * (0.5 - 0.5 * math.cos(math.pi * rychlost * t))
        else:
            f = f0 if int(t * rychlost) % 2 == 0 else f1
        ph += f / RATE
        env = min(1.0, t / ATTACK_S) * min(1.0, (n - i) / (0.006 * RATE))
        out.append(gain * env * wave_fn(ph))
    return out


def sum_(n, seed=1):
    """Deterministický bílý šum −1..1 (LCG, pevné semínko)."""
    x, out = seed & 0x7FFFFFFF or 1, []
    for _ in range(n):
        x = (1103515245 * x + 12345) & 0x7FFFFFFF
        out.append(x / 0x3FFFFFFF - 1.0)
    return out


def zvonek(f, dur, decay=0.25, gain=1.0):
    """Zvonkohra: neharmonické alikvóty kovové tyčinky, vyšší doznívají rychleji."""
    n = int(dur * RATE)
    parc = ((1.0, 1.0), (2.756, 0.42), (5.404, 0.2), (8.933, 0.08))
    out = []
    for i in range(n):
        t = i / RATE
        s = 0.0
        for r, a in parc:
            if f * r < RATE / 2.2:
                s += a * math.exp(-t * r ** 0.6 / decay) * math.sin(2 * math.pi * f * r * t)
        out.append(gain * min(1.0, t / 0.002) * s)
    return out


def drevo(f, dur=0.1, gain=1.0, seed=7):
    """Dřevěné ťuknutí: rychle doznívající tón, který na začátku krátce klesne, s cvaknutím."""
    n = int(dur * RATE)
    sm = sum_(n, seed)
    out, ph1, ph2 = [], 0.0, 0.0
    for i in range(n):
        t = i / RATE
        fi = f * (1 + 0.35 * math.exp(-t / 0.004))
        ph1 += fi / RATE
        ph2 += fi * 2.62 / RATE
        s = math.exp(-t / 0.022) * math.sin(2 * math.pi * ph1) + 0.35 * math.exp(-t / 0.008) * math.sin(2 * math.pi * ph2)
        s += 0.5 * math.exp(-t / 0.0015) * sm[i]
        out.append(gain * s)
    return out


def kapka(f, dur=0.09, gain=1.0):
    """Kapka: sinus, jehož výška rychle stoupne (bublina), a krátký dozvuk."""
    n = int(dur * RATE)
    out, ph = [], 0.0
    for i in range(n):
        t = i / RATE
        ph += f * (1 + 0.9 * (1 - math.exp(-t / 0.012))) / RATE
        out.append(gain * min(1.0, t / 0.001) * math.exp(-t / 0.03) * math.sin(2 * math.pi * ph))
    return out


def ptak(f0, f1, dur, gain=1.0):
    """Cvrliknutí: rychlé klouzání s lehkým trylkem."""
    n = int(dur * RATE)
    out, ph = [], 0.0
    for i in range(n):
        t = i / RATE
        x = i / n
        f = f0 + (f1 - f0) * x * x * (3 - 2 * x)
        ph += f * (1 + 0.03 * math.sin(2 * math.pi * 38 * t)) / RATE
        out.append(gain * math.sin(math.pi * x) ** 0.7 * math.sin(2 * math.pi * ph))
    return out


def vitr(dur, od, do, gain=1.0, seed=3):
    """Závan: šum přes jednopólový filtr, jehož propust se posouvá z od do do (Hz)."""
    n = int(dur * RATE)
    sm = sum_(n, seed)
    out, y = [], 0.0
    for i in range(n):
        x = i / n
        fc = od + (do - od) * x
        a = 1 - math.exp(-2 * math.pi * fc / RATE)
        y += a * (sm[i] - y)
        out.append(gain * math.sin(math.pi * x) * y)
    return out


def sloz(*casti):
    """Smíchá (čas začátku s, vzorky) do jednoho průběhu (dozvuky se překrývají)."""
    n = max((int(t * RATE) + len(s) for t, s in casti), default=0)
    out = [0.0] * n
    for t, s in casti:
        o = int(t * RATE)
        for i, v in enumerate(s):
            out[o + i] += v
    return out


def hrany(s, nabeh_s=0.003, dobeh_s=0.008):
    """Náběh a doběh, ať začátek ani konec necvakne."""
    n, a, b = len(s), max(1, int(nabeh_s * RATE)), max(1, int(dobeh_s * RATE))
    return [v * min(1.0, i / a, (n - 1 - i) / b) for i, v in enumerate(s)]


def _cat(*casti):
    return [v for c in casti for v in c]


# --- sady ------------------------------------------------------------------------------
# Každá sada je funkce (n, u) → {druh: funkce bez argumentů → vzorky}; n(nota) dá Hz
# i s transpozicí hlasu okna, u je úroveň (připomínka 1–3). Funkce se volají líně:
# varianta jednoho druhu nesyntetizuje celou sadu.

def _pipani(n, u):
    sq, half, tenky = _sq(0.25), _sq(0.5), _sq(0.125)
    k = n("A4") / 440.0         # transpozice pro pevné kmitočty

    def pripominka():           # „ťuk ťuk“ dvojtón, s naléhavostí víckrát a výš
        o = ("A5", "C6", "E6")[u - 1]
        s = _cat(*(tone(n(o), 0.05, sq) + ticho(0.04) + tone(n(o), 0.05, sq) + ticho(0.09) for _ in range(u)))
        return hrany(s[:-int(0.09 * RATE)])
    return {
        # vzestupné arpeggio C dur
        "dokonceno": lambda: sum((tone(n(x), 0.055, sq) for x in ("C6", "E6", "G6")), []) + tone(n("C7"), 0.16, sq),
        # fanfára: krátké G–C, pak výš a dlouhé C – všechno doběhlo
        "konec": lambda: (tone(n("G5"), 0.06, sq) + tone(n("C6"), 0.06, sq) + ticho(0.04)
                          + tone(n("E6"), 0.06, sq) + tone(n("G6"), 0.06, sq) + tone(n("C7"), 0.24, sq, decay=0.14)),
        # dvakrát dvojtón „pozor“
        "povoleni": lambda: (tone(n("A5"), 0.07, sq) + tone(n("E6"), 0.07, sq) + ticho(0.06)
                             + tone(n("A5"), 0.07, sq) + tone(n("E6"), 0.11, sq)),
        # klouzání nahoru a tečka – otazník
        "otazka": lambda: tone(n("E5"), 0.16, sq, f1=n("B5")) + ticho(0.04) + tone(n("E6"), 0.07, sq),
        # sestupná zlá trojice, plný čtverec zní tvrdě
        "chyba": lambda: tone(n("G4"), 0.1, half) + tone(n("Eb4"), 0.1, half) + tone(n("C4"), 0.22, half, decay=0.12),
        # hvizd dolů – zhuštění kontextu
        "compact": lambda: tone(1600 * k, 0.24, tenky, f1=300 * k, gain=0.8),
        "pripominka": pripominka,
        "prijato": lambda: tone(n("E6"), 0.025, tenky, decay=0.02),
        "cteni": lambda: tone(n("G5"), 0.035, tenky, decay=0.03),
        "uprava": lambda: tone(n("C6"), 0.03, tenky) + ticho(0.025) + tone(n("E6"), 0.035, tenky, decay=0.03),
        "shell": lambda: tone(n("C5"), 0.07, sq, f1=n("G4"), decay=0.05),
        "web": lambda: tone(n("G5"), 0.08, tenky, f1=n("D6"), decay=0.07),
        "hledani": lambda: tone(n("A5"), 0.03, tenky) + ticho(0.03) + tone(n("A5"), 0.03, tenky, decay=0.03),
        # testy: rytmus „ta-ta-dá“, výsledek určuje směr posledního tónu
        "testy_ok": lambda: (tone(n("C6"), 0.04, sq) + ticho(0.03) + tone(n("C6"), 0.04, sq) + ticho(0.03)
                             + tone(n("G6"), 0.14, sq, decay=0.08)),
        "testy_chyba": lambda: (tone(n("F#5"), 0.05, half) + ticho(0.03) + tone(n("F#5"), 0.05, half) + ticho(0.03)
                                + tone(n("C5"), 0.18, half, decay=0.1)),
        "commit": lambda: tone(n("C5"), 0.04, half, decay=0.03) + ticho(0.03) + tone(n("C7"), 0.08, sq, decay=0.05),
        "push": lambda: tone(n("C5"), 0.2, sq, f1=n("C7"), gain=0.8) + tone(n("C7"), 0.06, sq, decay=0.04),
        # trylek pomocníka (přiletí a cinkne nahoru / přistane dolů)
        "subagent": lambda: trylek(n("G6"), n("A6"), 0.08, tenky) + tone(n("D7"), 0.05, tenky, decay=0.04),
        "subagent_konec": lambda: trylek(n("G6"), n("A6"), 0.08, tenky) + tone(n("D6"), 0.06, tenky, decay=0.05),
        "preruseno": lambda: tone(n("E6"), 0.09, half, f1=n("A4"), gain=0.8),
        "kontext": lambda: _cat(*(tone(n("A4"), 0.045, half) + ticho(0.05) for _ in range(3))),
        "prichod": lambda: tone(n("G4"), 0.08, sq) + tone(n("E5"), 0.14, sq, decay=0.1),
        "odchod": lambda: tone(n("E5"), 0.08, sq) + tone(n("G4"), 0.14, sq, decay=0.1),
        "tep": lambda: tone(n("A3"), 0.04, half, decay=0.03) + ticho(0.09) + tone(n("A3"), 0.05, half, decay=0.04),
    }


def _jemne(n, u):
    b = _bell

    def pripominka():
        o = ("E5", "G5", "B5")[u - 1]
        return hrany(_cat(*(tone(n(o), 0.08, b, decay=0.04) + tone(n(o), 0.14, b, decay=0.06) for _ in range(u))))
    return {
        "dokonceno": lambda: tone(n("G5"), 0.11, b, decay=0.08) + tone(n("C6"), 0.4, b, decay=0.14),
        "konec": lambda: (tone(n("C5"), 0.1, b, decay=0.07) + tone(n("E5"), 0.1, b, decay=0.07)
                          + tone(n("G5"), 0.1, b, decay=0.07) + tone(n("C6"), 0.3, b, decay=0.14)),
        "povoleni": lambda: tone(n("B5"), 0.16, b, decay=0.07) + tone(n("B5"), 0.36, b, decay=0.12),
        "otazka": lambda: tone(n("E5"), 0.13, b, decay=0.08) + tone(n("A5"), 0.34, b, decay=0.12),
        "chyba": lambda: tone(n("A4"), 0.16, b, decay=0.1) + tone(n("F4"), 0.42, b, decay=0.15),
        "compact": lambda: (sum((tone(n(x), 0.11, b, decay=0.05) for x in ("A5", "E5")), [])
                            + tone(n("C5"), 0.25, b, decay=0.08)),
        "pripominka": pripominka,
        "prijato": lambda: tone(n("E6"), 0.06, _sine, decay=0.015),
        "cteni": lambda: tone(n("G5"), 0.09, b, decay=0.03),
        "uprava": lambda: sloz((0, tone(n("C6"), 0.08, b, decay=0.025)), (0.05, tone(n("E6"), 0.1, b, decay=0.03))),
        "shell": lambda: tone(n("C5"), 0.12, b, f1=n("G4"), decay=0.04),
        "web": lambda: tone(n("G5"), 0.13, b, f1=n("D6"), decay=0.06),
        "hledani": lambda: sloz((0, tone(n("A5"), 0.07, b, decay=0.02)), (0.06, tone(n("A5"), 0.08, b, decay=0.025))),
        "testy_ok": lambda: sloz((0, tone(n("C6"), 0.07, b, decay=0.025)), (0.08, tone(n("C6"), 0.07, b, decay=0.025)),
                                 (0.16, tone(n("G6"), 0.3, b, decay=0.1))),
        "testy_chyba": lambda: sloz((0, tone(n("F#5"), 0.08, b, decay=0.03)), (0.09, tone(n("F#5"), 0.08, b, decay=0.03)),
                                    (0.18, tone(n("C5"), 0.32, b, decay=0.12))),
        "commit": lambda: sloz((0, tone(n("C5"), 0.08, b, decay=0.025)), (0.06, tone(n("C7"), 0.22, _sine, decay=0.07))),
        "push": lambda: sloz((0, tone(n("C5"), 0.22, b, f1=n("C7"), decay=0.15)), (0.2, tone(n("C7"), 0.2, _sine, decay=0.06))),
        "subagent": lambda: trylek(n("G6"), n("A6"), 0.08, _sine, gain=0.7) + tone(n("D7"), 0.12, _sine, decay=0.04),
        "subagent_konec": lambda: trylek(n("G6"), n("A6"), 0.08, _sine, gain=0.7) + tone(n("D6"), 0.14, b, decay=0.05),
        "preruseno": lambda: tone(n("E6"), 0.12, b, f1=n("A4"), decay=0.05),
        "kontext": lambda: _cat(*(tone(n("A4"), 0.1, b, decay=0.035) for _ in range(3))),
        "prichod": lambda: sloz((0, tone(n("G4"), 0.16, b, decay=0.07)), (0.12, tone(n("E5"), 0.3, b, decay=0.1))),
        "odchod": lambda: sloz((0, tone(n("E5"), 0.16, b, decay=0.07)), (0.12, tone(n("G4"), 0.3, b, decay=0.1))),
        "tep": lambda: sloz((0, tone(n("A3"), 0.1, b, decay=0.03)), (0.14, tone(n("A3"), 0.12, b, decay=0.035))),
    }


def _priroda(n, u):
    k = n("A4") / 440.0

    def pripominka():           # klepání na dveře, s naléhavostí víc úderů a výš
        o = ("E5", "G5", "B5")[u - 1]
        return sloz(*((0.13 * i, drevo(n(o), 0.1, seed=11 + i)) for i in range(u + 1)))
    return {
        "dokonceno": lambda: sloz((0, zvonek(n("G5"), 0.3, 0.12)), (0.12, zvonek(n("C6"), 0.45, 0.2))),
        "konec": lambda: sloz(*((0.08 * i, zvonek(n(x), 0.34 if i == 3 else 0.2, 0.12 if i == 3 else 0.07))
                                for i, x in enumerate(("C5", "E5", "G5", "C6")))),
        "povoleni": lambda: sloz((0, drevo(n("A5"))), (0.1, drevo(n("E6"), seed=8)),
                                 (0.28, drevo(n("A5"), seed=9)), (0.38, drevo(n("E6"), 0.16, seed=10))),
        "otazka": lambda: sloz((0, ptak(n("E5"), n("B5"), 0.18)), (0.22, kapka(n("E6"), 0.12))),
        "chyba": lambda: sloz((0, drevo(n("G4"), 0.14, seed=5)), (0.13, drevo(n("Eb4"), 0.14, seed=6)),
                              (0.26, drevo(n("C4"), 0.3, seed=4))),
        "compact": lambda: sloz((0, kapka(n("A5"))), (0.09, kapka(n("E5"))), (0.18, kapka(n("C5"), 0.15)),
                                (0, vitr(0.36, 2500 * k, 300 * k, 0.4))),
        "pripominka": pripominka,
        "prijato": lambda: kapka(n("E6"), 0.06),
        "cteni": lambda: drevo(n("G5"), 0.07, seed=12),
        "uprava": lambda: sloz((0, kapka(n("C6"), 0.06)), (0.06, kapka(n("E6"), 0.08))),
        "shell": lambda: drevo(n("C5"), 0.12, seed=13),
        "web": lambda: ptak(n("G5"), n("D6"), 0.12),
        "hledani": lambda: sloz((0, drevo(n("A5"), 0.06, seed=14)), (0.07, drevo(n("A5"), 0.07, seed=15))),
        "testy_ok": lambda: sloz((0, zvonek(n("C6"), 0.08, 0.03)), (0.08, zvonek(n("C6"), 0.08, 0.03)),
                                 (0.16, zvonek(n("G6"), 0.3, 0.12))),
        "testy_chyba": lambda: sloz((0, drevo(n("F#4"), 0.08, seed=16)), (0.09, drevo(n("F#4"), 0.08, seed=19)),
                                    (0.18, drevo(n("C4"), 0.24, seed=17))),
        "commit": lambda: sloz((0, drevo(n("C5"), 0.08, seed=18)), (0.07, zvonek(n("C7"), 0.25, 0.08))),
        "push": lambda: sloz((0, vitr(0.24, 300 * k, 3000 * k, 0.9)), (0.2, zvonek(n("C7"), 0.25, 0.08))),
        "subagent": lambda: trylek(n("G6"), n("A6"), 0.09, _sine, rychlost=44, hladky=True) + ptak(n("A6"), n("D7"), 0.06),
        "subagent_konec": lambda: trylek(n("G6"), n("A6"), 0.09, _sine, rychlost=44, hladky=True) + ptak(n("G6"), n("D6"), 0.08),
        "preruseno": lambda: vitr(0.12, 3000 * k, 500 * k),
        "kontext": lambda: sloz(*((0.1 * i, drevo(n("A4"), 0.09, seed=20 + i)) for i in range(3))),
        "prichod": lambda: sloz((0, ptak(n("G5"), n("C6"), 0.1)), (0.12, ptak(n("E6"), n("G6"), 0.12))),
        "odchod": lambda: sloz((0, ptak(n("G6"), n("E6"), 0.1)), (0.12, ptak(n("C6"), n("G5"), 0.12))),
        "tep": lambda: sloz((0, drevo(n("A3"), 0.1, seed=30)), (0.15, drevo(n("A3"), 0.12, seed=31))),
    }


_SADY = {"pipani": _pipani, "jemne": _jemne, "priroda": _priroda}
NOVE = set(PREHLED)     # nové druhy a celá sada priroda dostanou hrany(); staré zvuky zůstávají bit po bitu


def vzorky(sada, druh, pulton=0, uroven=1):
    """Mono vzorky (nenormalizované) druhu ze sady, transponované o pulton půltónů."""
    if sada not in _SADY:
        raise KeyError(sada)
    kr = 2 ** (pulton / 12)
    u = max(1, min(UROVNE, int(uroven)))
    s = _SADY[sada](lambda nota: hz(nota) * kr, u)[druh]()
    return hrany(s) if druh in NOVE or sada == "priroda" else s


def sada(jmeno):
    """{druh: vzorky} celé sady bez transpozice (pro tools/zvuky.py)."""
    return {d: vzorky(jmeno, d) for d in DRUHY}


# --- WAV -------------------------------------------------------------------------------

def zisky(pan):
    """(levý, pravý) zisk pro posun pan −1 (vlevo) … 1 (vpravo): vyvážení, střed = obě
    strany plně (hlasitost jako mono), do strany slábne druhý kanál."""
    pan = max(-1.0, min(1.0, pan))
    return min(1.0, 1.0 - pan), min(1.0, 1.0 + pan)


def stereo(samples, pan):
    """Mono → (levý, pravý) bez zisků: vzdálenější kanál o chlup zpožděný (směr je slyšet
    i ve sluchátkách), oba stejně dlouhé."""
    d = int(round(min(1.0, abs(pan)) * MAX_ZPOZDENI_S * RATE))
    pozde = [0.0] * d + samples
    vcas = samples + [0.0] * d
    return (vcas, pozde) if pan <= 0 else (pozde, vcas)


def wav_bytes(samples, gain=1.0, pan=None):
    """Vzorky −1..1 → obsah WAV (16 bit, RATE) s normalizací na PEAK × gain. pan None = mono,
    jinak stereo s posunem pan (−1 vlevo … 1 vpravo)."""
    top = max((abs(s) for s in samples), default=0.0) or 1.0
    k = PEAK * gain / top * 32767
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setsampwidth(2)
        w.setframerate(RATE)
        if pan is None:
            w.setnchannels(1)
            w.writeframes(struct.pack(f"<{len(samples)}h", *(round(s * k) for s in samples)))
        else:
            gl, gr = zisky(pan)
            left, right = stereo(samples, pan)
            inter = [0] * (2 * len(left))
            inter[0::2] = [round(s * k * gl) for s in left]
            inter[1::2] = [round(s * k * gr) for s in right]
            w.setnchannels(2)
            w.writeframes(struct.pack(f"<{len(inter)}h", *inter))
    return buf.getvalue()


def wav_druhu(sada_, druh, pulton=0, uroven=1, pan=None):
    return wav_bytes(vzorky(sada_, druh, pulton, uroven), HLASITOST.get(druh, 1.0), pan)


def delka_s(cesta):
    """Délka WAV v sekundách; 0 = nejde přečíst."""
    try:
        with wave.open(cesta) as w:
            return w.getnframes() / float(w.getframerate() or 1)
    except (OSError, EOFError, wave.Error):
        return 0.0


# --- cache variant ---------------------------------------------------------------------

def podpis():
    """Krátký otisk tohoto souboru: změna syntézy = nové varianty v cache."""
    global _PODPIS
    if _PODPIS is None:
        with open(os.path.abspath(__file__), "rb") as f:
            _PODPIS = hashlib.sha1(f.read()).hexdigest()[:10]
    return _PODPIS


_PODPIS = None


def cache_dir(home=None):
    """$XDG_CACHE_HOME/familiar/zvuky (výchozí ~/.cache/familiar/zvuky)."""
    base = os.environ.get("XDG_CACHE_HOME")
    if not base or not os.path.isabs(base):
        base = os.path.join(home or os.path.expanduser("~"), ".cache")
    return os.path.join(base, "familiar", "zvuky")


def kvantuj_pan(pan, krok=0.25):
    """Posun zaokrouhlený na krok (míň variant v cache), omezený na ±MAX_PAN."""
    pan = max(-MAX_PAN, min(MAX_PAN, float(pan)))
    return round(round(pan / krok) * krok, 2)


def jmeno_varianty(sada_, druh, pulton, pan, uroven):
    return f"{sada_}/{druh}_u{int(uroven)}_t{int(pulton):+d}_p{int(round(pan * 100)):+d}.wav"


def varianta(sada_, druh, pulton=0, pan=0.0, uroven=1, adresar=None):
    """Cesta k variantě v cache; vyrobí ji, když chybí (zápis přes tmp + rename, jednou).
    Při změně kódu (jiný podpis) staré varianty smaže. Chyba disku → OSError."""
    koren = adresar or cache_dir()
    pan = kvantuj_pan(pan)
    dest = os.path.join(koren, podpis(), jmeno_varianty(sada_, druh, pulton, pan, uroven))
    if os.path.isfile(dest):
        return dest
    if not os.path.isdir(os.path.join(koren, podpis())):
        _uklid(koren)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    data = wav_druhu(sada_, druh, pulton, uroven, pan)
    tmp = f"{dest}.{os.getpid()}.{threading.get_ident()}.tmp"     # předpříprava běží ve vlákně
    with open(tmp, "wb") as f:
        f.write(data)
    os.replace(tmp, dest)
    return dest


def _uklid(koren):
    """Smaže varianty starších verzí syntézy (adresáře s jiným podpisem)."""
    try:
        jmena = os.listdir(koren)
    except OSError:
        return
    for j in jmena:
        if j != podpis() and len(j) == 10 and all(c in "0123456789abcdef" for c in j):
            shutil.rmtree(os.path.join(koren, j), ignore_errors=True)
