# Titulek okna terminálu (docs/titulky.md), část bez Qt:
#   text      šablona s poli a volitelnými úseky (formatuj) nad kontextem (Kontext, kontext_z):
#             git ze souborů (git_info), složka, téma z titulku Claude Code (tema_z_titulku), stav
#   styl      model stylu (STYL_VYCHOZI, PREDVOLBY, validuj_styl), reakce na stav a náladu (efektivni),
#             uživatelské styly v ~/.config/familiar/titulky/<id>.toml (styly, nacti_styl, uloz_styl)
#   přepisy   šablona, pevný text nebo styl pro jedno okno (Prepisy, $XDG_RUNTIME_DIR/familiar/titulky.json)
# Kreslí familiar/titulek_kresba.py. kontext_z a formatuj běží každý snímek: bez I/O mimo cache
# (git_info stat na HEAD nejvýš jednou za GIT_S na cwd). Texty z promptů do titulku nikdy nejdou.
import copy, functools, json, logging, os, re, time
from dataclasses import dataclass

from familiar import fsm, hub, mood, paths, topic, vrstvy

lg = logging.getLogger("familiar.titulek")

SABLONA = "{projekt}[ › {podslozka}][ · {tema}]"
REPO_JMENO = ("slozka", "remote")
GIT_S = 2.0         # git_info: stat na .git/HEAD nejvýš jednou za tolik s na cwd
NEREPO_S = 10.0     # mimo repo hledat .git znovu až po tolika s
CESTA_MAX = 40      # {cesta} delší se zkrátí uprostřed
IKONA_MAX = 4       # znaků ikony stavu
ID_RE = re.compile(r"[a-z0-9_-]+")
BARVA_RE = re.compile(r"#[0-9a-fA-F]{6}([0-9a-fA-F]{2})?|lista|akcent")   # lista = text lišty, akcent = zvýraznění KDE

_RIDICI = re.compile("[\x00-\x1f\x7f-\x9f\u200e\u200f\u2028\u2029\u202a-\u202e\u2066-\u2069]")   # i směr textu


def _bez_ridicich(text):
    """Řídicí znaky (text jde i do OSC 2) nahradí mezerou."""
    return _RIDICI.sub(" ", text)


def defaults():
    """Sekce [titulek] configu."""
    return {"zapnuto": False, "styl": "nativni", "sablona": SABLONA, "repo_jmeno": "slozka",
            "prepsat": False, "animace": True, "snimek_ms": 50, "max_sirka": 0.85}


# --- model stylu ----------------------------------------------------------------

DRUHY_VYPLNE = ("barva", "prechod", "duha", "plamen", "kov", "neon", "vzor")
DRUHY_POZADI = ("lista", "zadne", "barva", "prechod", "plamen", "pilulka", "sklo")
DRUHY_ANIMACE = ("zadna", "trpyt", "vlna", "pulz", "psani", "glitch", "plamen", "duha", "posun", "tok",
                 "prosvit", "dech")
DRUHY_INDIKATORU = ("zadny", "tecka", "krouzek", "tecky", "fajfka", "krizek", "mesic", "vykricnik", "sipka")
DRUHY_ZARE = ("zadna", "stin", "zare", "rozestup")
STAVY = (fsm.IDLE, fsm.LISTENING, fsm.THINKING, fsm.WORKING, fsm.WAITING, fsm.SUCCESS, fsm.ERROR,
         fsm.SLEEPING)
NALADY = (mood.KLID, mood.RADOST, mood.ZVEDAVOST, mood.FRUSTRACE, mood.ZMATEK, mood.UNAVA)
TABULKY = ("pismo", "vypln", "obrys", "zare", "pozadi", "animace", "cleneni", "indikator")   # části stylu, které mění reakce

STYL_VYCHOZI = {
    "id": "vlastni", "nazev": "Vlastní",
    "ikona": "",        # znak před textem bez reakce; reakce ho přepíše
    "pismo": {"rodina": "", "pixel": False, "velikost": 0.0, "tucne": False, "kurziva": False,
              "rozestup": 0.0, "verzalky": False, "vaha": 0},
    "vypln": {"druh": "barva", "barvy": ["#fcfcfc"], "smer": 90.0, "pruhlednost": 1.0},
    "obrys": {"sirka": 0.0, "barva": "#000000"},
    "zare": {"druh": "zadna", "barva": "#000000", "polomer": 4.0, "posun": [1.0, 1.0], "sila": 0.8},
    "pozadi": {"druh": "lista", "barvy": ["#0d082f"], "zaobleni": 6.0, "okraj": 10.0, "pres_celou": False},
    "animace": {"druh": "zadna", "rychlost": 1.0, "jen_aktivni": False, "pixelovat": 0},
    "cleneni": {"zapnuto": False, "hlavni_vaha": 600, "hlavni_barva": "", "vedlejsi_pruhlednost": 0.72,
                "oddelovac_pruhlednost": 0.4},
    "indikator": {"druh": "zadny", "barva": "", "pulz": False, "strana": "vlevo"},
    "reakce": {},       # {stav: částečný styl, "nalada": {nálada: částečný styl}}
}
CISLA = {"pismo.velikost": (0, 96), "pismo.rozestup": (-10, 40), "pismo.vaha": (0, 900), "vypln.smer": (0, 360),
         "cleneni.hlavni_vaha": (0, 900), "cleneni.vedlejsi_pruhlednost": (0, 1),
         "cleneni.oddelovac_pruhlednost": (0, 1),
         "vypln.pruhlednost": (0, 1), "obrys.sirka": (0, 10), "zare.polomer": (0, 40), "zare.sila": (0, 1),
         "zare.posun": (-20, 20), "pozadi.zaobleni": (0, 100), "pozadi.okraj": (0, 200),
         "animace.rychlost": (0.1, 5), "animace.pixelovat": (0, 8)}
VYCTY = {"vypln.druh": DRUHY_VYPLNE, "zare.druh": DRUHY_ZARE, "pozadi.druh": DRUHY_POZADI,
         "animace.druh": DRUHY_ANIMACE, "indikator.druh": DRUHY_INDIKATORU, "indikator.strana": ("vlevo", "vpravo")}
BAREV_MAX = 8


def slouc(zaklad, cast):
    """Hluboké sloučení: slovníky se slučují, ostatní (i seznamy) z `cast` přepíše. Vstupy nemění."""
    out = {k: _kopie(v) for k, v in zaklad.items()}
    for k, v in cast.items():
        out[k] = slouc(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else _kopie(v)
    return out


def _kopie(v):
    if isinstance(v, dict):
        return {k: _kopie(x) for k, x in v.items()}
    return list(v) if isinstance(v, list) else v


def _fmt(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return f'"{v}"'
    if isinstance(v, (list, dict)):
        return "výchozí hodnota"
    return str(v)


def _problem(cesta, v, vychozi):
    """Text problému s hodnotou, nebo None; `v` už má typ podle výchozí hodnoty (viz _hodnota)."""
    if cesta in VYCTY:
        if not isinstance(v, str) or v not in VYCTY[cesta]:
            return f"neznámá hodnota {_fmt(v)}, možnosti: {', '.join(VYCTY[cesta])}"
    elif isinstance(vychozi, bool):
        if not isinstance(v, bool):
            return "musí být true nebo false"
    elif isinstance(vychozi, (int, float)):
        lo, hi = CISLA[cesta]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
            return f"musí být číslo {lo}–{hi}"
        if isinstance(vychozi, int) and v != int(v):
            return f"musí být celé číslo {lo}–{hi}"
        if not lo <= v <= hi:
            return f"musí být v rozsahu {lo}–{hi}, je {v}"
    elif cesta.endswith(".barvy"):
        if (not isinstance(v, list) or not 1 <= len(v) <= BAREV_MAX
                or not all(isinstance(b, str) and BARVA_RE.fullmatch(b) for b in v)):
            return f"musí být seznam 1–{BAREV_MAX} barev #rrggbb, #rrggbbaa nebo lista"
    elif cesta == "zare.posun":
        lo, hi = CISLA[cesta]
        if (not isinstance(v, list) or len(v) != 2
                or not all(not isinstance(x, bool) and isinstance(x, (int, float)) and lo <= x <= hi for x in v)):
            return f"musí být [x, y], čísla {lo}–{hi}"
    elif cesta.endswith("barva"):                      # prázdná = výchozí barva (výplň, hlavní úsek)
        if not isinstance(v, str) or not (BARVA_RE.fullmatch(v) or (v == "" and vychozi == "")):
            return "musí být barva #rrggbb, #rrggbbaa, lista nebo akcent"
    elif isinstance(vychozi, str):
        if not isinstance(v, str) or len(v) > 100:
            return "musí být text (nejvýš 100 znaků)"
    return None


def _hodnota(cesta, v, vychozi):
    """Hodnota převedená na typ výchozí (float, int, barvy malými písmeny)."""
    if isinstance(vychozi, float):
        return float(v)
    if isinstance(vychozi, int) and not isinstance(vychozi, bool):
        return int(v)
    if cesta == "zare.posun":
        return [float(x) for x in v]
    if cesta.endswith(".barvy"):
        return [b.lower() for b in v]
    if cesta.endswith("barva"):
        return v.lower()
    return v


def _ikona(v):
    if not isinstance(v, str):
        return None
    v = _bez_ridicich(v).strip()
    return v if len(v) <= IKONA_MAX else None


def _tabulka(jmeno, d, chyby, cesta, cela):
    """Validovaná tabulka stylu: cela = doplněná výchozími hodnotami, jinak jen platné klíče z `d`."""
    vychozi = STYL_VYCHOZI[jmeno]
    out = copy.deepcopy(vychozi) if cela else {}
    for k, v in d.items():
        klic = f"{jmeno}.{k}"
        if k not in vychozi:
            chyby.append(f"{cesta}{klic} – neznámý klíč – ignoruje se")
            continue
        p = _problem(klic, v, vychozi[k])
        if p:
            co = f"použije se {_fmt(vychozi[k])}" if cela else "ignoruje se"
            chyby.append(f"{cesta}{klic} – {p} – {co}")
        else:
            out[k] = _hodnota(klic, v, vychozi[k])
    return out


def _cast(d, chyby, cesta):
    """Částečný styl reakce: jen tabulky TABULKY a ikona."""
    if not isinstance(d, dict):
        chyby.append(f"{cesta.rstrip('.')} – musí být tabulka – ignoruje se")
        return {}
    out = {}
    for k, v in d.items():
        if k == "ikona":
            i = _ikona(v)
            if i is None:
                chyby.append(f"{cesta}ikona – musí být text do {IKONA_MAX} znaků – ignoruje se")
            else:
                out["ikona"] = i
        elif k in TABULKY:
            if isinstance(v, dict):
                if t := _tabulka(k, v, chyby, cesta, False):
                    out[k] = t
            else:
                chyby.append(f"{cesta}{k} – musí být tabulka – ignoruje se")
        else:
            chyby.append(f"{cesta}{k} – v reakci smí být jen {', '.join(TABULKY)} a ikona – ignoruje se")
    return out


def _reakce(d, chyby):
    if not isinstance(d, dict):
        chyby.append("reakce – musí být tabulka – ignoruje se")
        return {}
    out = {}
    for k, v in d.items():
        if k == "nalada":
            if not isinstance(v, dict):
                chyby.append("reakce.nalada – musí být tabulka – ignoruje se")
                continue
            nal = {}
            for n, c in v.items():
                if n not in NALADY:
                    chyby.append(f"reakce.nalada.{n} – neznámá nálada, možnosti: {', '.join(NALADY)} – ignoruje se")
                elif c := _cast(c, chyby, f"reakce.nalada.{n}."):
                    nal[n] = c
            if nal:
                out["nalada"] = nal
        elif k in STAVY:
            if c := _cast(v, chyby, f"reakce.{k}."):
                out[k] = c
        else:
            chyby.append(f"reakce.{k} – neznámý stav, možnosti: {', '.join(STAVY)} a nalada – ignoruje se")
    return out


def validuj_styl(d):
    """→ (úplný styl, chyby). Chybějící klíče doplní z STYL_VYCHOZI, špatné hodnoty nahradí
    výchozími (u reakcí zahodí); nikdy nevyhodí výjimku. Barvy převede na malá písmena."""
    chyby = []
    out = copy.deepcopy(STYL_VYCHOZI)
    if not isinstance(d, dict):
        return out, ["styl musí být tabulka – použije se výchozí"]
    for k, v in d.items():
        if k == "reakce":
            out["reakce"] = _reakce(v, chyby)
        elif k in TABULKY:
            if isinstance(v, dict):
                out[k] = _tabulka(k, v, chyby, "", True)
            else:
                chyby.append(f"{k} – musí být tabulka – použije se výchozí hodnota")
        elif k == "id":
            if isinstance(v, str) and ID_RE.fullmatch(v):
                out["id"] = v
            else:
                chyby.append(f"id – musí být [a-z0-9_-]+, je {_fmt(v)} – použije se \"{out['id']}\"")
        elif k == "nazev":
            if isinstance(v, str) and v.strip() and len(v) <= 60:
                out["nazev"] = _bez_ridicich(v).strip()
            else:
                chyby.append("nazev – musí být neprázdný text do 60 znaků – použije se výchozí")
        elif k == "ikona":
            i = _ikona(v)
            if i is None:
                chyby.append(f"ikona – musí být text do {IKONA_MAX} znaků – použije se \"\"")
            else:
                out["ikona"] = i
        else:
            chyby.append(f"{k} – neznámý klíč – ignoruje se")
    if "nazev" not in d and out["id"] != STYL_VYCHOZI["id"]:
        out["nazev"] = out["id"]
    return out, chyby


def efektivni(styl, stav, nalada):
    """Styl s použitými reakcemi (základ → reakce.nalada.<nálada> → reakce.<stav>), bez klíče reakce."""
    r = styl.get("reakce") or {}
    out = {k: _kopie(v) for k, v in styl.items() if k != "reakce"}
    for cast in ((r.get("nalada") or {}).get(nalada), r.get(stav)):
        if cast:
            out = slouc(out, cast)
    return out


# --- vestavěné předvolby ----------------------------------------------------------
# Každá je částečný styl nad STYL_VYCHOZI. Společné: každý stav má vektorový indikátor (IND_DRUH,
# ASCII ikony z IKONY_ASCII zůstávají jen jako znaková zálohou pro titulek terminálu), čekání je jantarová tečka, která pulzuje, chyba červený
# křížek, přemýšlení tečky s prosvitem, práce otáčející se kroužek, spánek měsíc a text na 55 %.

IKONY = {fsm.THINKING: "…", fsm.WORKING: "⚙", fsm.WAITING: "!", fsm.SUCCESS: "✓", fsm.ERROR: "✗",
         fsm.SLEEPING: "☾"}
IKONY_ASCII = {fsm.THINKING: "...", fsm.WORKING: "*", fsm.WAITING: "!", fsm.SUCCESS: "+", fsm.ERROR: "x",
               fsm.SLEEPING: "z"}     # pro pixelové písmo 5×7
IND_DRUH = {fsm.LISTENING: "tecka", fsm.THINKING: "tecky", fsm.WORKING: "krouzek", fsm.WAITING: "tecka",
            fsm.SUCCESS: "fajfka", fsm.ERROR: "krizek", fsm.SLEEPING: "mesic"}
AKCENT = "akcent"
JANTAR, CERVENA, ZELENA = "#f5a524", "#ff5d5d", "#2fd27c"


def _r(ikony=IKONY, ind=True, **stavy):
    """Reakce: ikona každého stavu z `ikony`, indikátor z IND_DRUH (ind=False = jen ikona),
    tabulky ze `stavy` (nalada= pro nálady)."""
    out = {s: {"ikona": i} for s, i in ikony.items()}
    if ind:
        for s, d in IND_DRUH.items():
            out.setdefault(s, {})["indikator"] = {"druh": d}
    for s, cast in stavy.items():
        out[s] = slouc(out.get(s, {}), cast) if s != "nalada" else cast
    return out


def _anim(druh, rychlost=1.0):
    return {"animace": {"druh": druh, "rychlost": rychlost}}


def _ind(**kw):
    return {"indikator": kw}


# nativní lišta: text z motivu, akcent jen u indikátoru; čekání, chyba a úspěch barví jen tečku
_NATIVNI_REAKCE = _r(
    listening=_ind(barva=AKCENT), thinking={**_ind(barva=AKCENT), **_anim("prosvit", 0.9)},
    working={**_ind(barva=AKCENT), **_anim("dech", 0.8)},
    waiting=_ind(barva=JANTAR, pulz=True), error=_ind(barva=CERVENA), success=_ind(barva=ZELENA),
    sleeping={**_ind(barva="lista"), "vypln": {"pruhlednost": 0.55}})

_PREDVOLBY = {
    # jako lišta moderní aplikace: text a pozadí z motivu KDE, hierarchie názvu a podsložky,
    # vektorový indikátor stavu barvou akcentu; bez záře a obrysu
    "nativni": {
        "nazev": "Nativní", "vypln": {"barvy": ["lista"]}, "cleneni": {"zapnuto": True},
        "indikator": {"druh": "tecka", "barva": "lista"}, "reakce": _NATIVNI_REAKCE},
    # totéž v kapsli z matného skla (průsvitný tón podle jasu lišty)
    "sklo": {
        "nazev": "Sklo", "vypln": {"barvy": ["lista"]}, "cleneni": {"zapnuto": True},
        "pozadi": {"druh": "sklo", "zaobleni": 9.0},
        "indikator": {"druh": "tecka", "barva": "lista"}, "reakce": _NATIVNI_REAKCE},
    # polární záře: přechod fialová → modrá → tyrkysová → růžová, pomalu plyne (při práci rychleji)
    "aurora": {
        "nazev": "Aurora", "pismo": {"vaha": 600}, "cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.7},
        "vypln": {"druh": "prechod", "barvy": ["#8b5cf6", "#3b82f6", "#22d3ee", "#ec4899"], "smer": 0.0},
        "zare": {"druh": "zare", "barva": "#8b5cf6", "polomer": 9.0, "sila": 0.22},
        "indikator": {"druh": "tecka"}, "animace": {"druh": "tok", "rychlost": 0.35},
        "reakce": _r(
            thinking={**_ind(), **_anim("prosvit", 0.8)}, working=_anim("tok", 1.2),
            waiting=_ind(barva=JANTAR, pulz=True),
            error={"vypln": {"barvy": [CERVENA, "#ec4899"]}, **_ind(barva=CERVENA)},
            success={"vypln": {"barvy": [ZELENA, "#22d3ee"]}, **_ind(barva=ZELENA)},
            sleeping={"vypln": {"pruhlednost": 0.55}, **_anim("zadna"), **_ind(barva="lista")})},
    # tiché písmo: verzálky, roztažené, menší a ztlumené; malá šedá tečka
    "minimal": {
        "nazev": "Minimal", "pismo": {"verzalky": True, "rozestup": 1.6, "velikost": 9.5},
        "vypln": {"barvy": ["lista"], "pruhlednost": 0.8},
        "cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.5, "oddelovac_pruhlednost": 0.3},
        "indikator": {"druh": "tecka", "barva": "#8a929a"},
        "reakce": _r(
            thinking={**_ind(barva="#8a929a"), **_anim("prosvit", 0.7)}, working={**_ind(barva="#8a929a"), **_anim("dech", 0.8)},
            waiting=_ind(barva=JANTAR, pulz=True), error=_ind(barva=CERVENA), success=_ind(barva=ZELENA),
            sleeping={"vypln": {"pruhlednost": 0.5}, **_ind(barva="#8a929a")})},
    # terminál: neproporcionální písmo, ❯ jako prompt, hlavní úsek barvou akcentu (jako Starship)
    "terminal": {
        "nazev": "Terminál", "ikona": "❯", "pismo": {"rodina": "monospace"},
        "vypln": {"barvy": ["lista"]}, "indikator": {"druh": "sipka", "barva": AKCENT},   # ❯ jako vektor, šířka stálá
        "cleneni": {"zapnuto": True, "hlavni_barva": AKCENT, "vedlejsi_pruhlednost": 0.6,
                    "oddelovac_pruhlednost": 0.35},
        "reakce": _r(
            listening=_ind(barva=AKCENT), thinking={**_ind(barva=AKCENT), **_anim("prosvit", 0.8)},
            working={**_ind(barva=AKCENT), **_anim("dech", 0.8)},
            waiting=_ind(barva=JANTAR, pulz=True), error=_ind(barva=CERVENA), success=_ind(barva=ZELENA),
            sleeping={**_ind(barva="lista"), "vypln": {"pruhlednost": 0.55}})},
    # zářivka v tmavé pilulce, pomalu dýchá; barva podle nálady, stavy ji přebijí
    "neon": {
        "nazev": "Neon", "vypln": {"druh": "neon", "barvy": ["#00e5ff"]}, "pismo": {"vaha": 600},
        "indikator": {"druh": "tecka"},
        "cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.6},
        "zare": {"druh": "zare", "barva": "#00e5ff", "polomer": 10.0, "sila": 0.9},
        "pozadi": {"druh": "pilulka", "barvy": ["#0a0618e6"], "zaobleni": 8.0},
        "animace": {"druh": "pulz", "rychlost": 0.3},
        "reakce": _r(
            thinking=_anim("trpyt", 0.8),
            working={**_anim("pulz", 1.0), "vypln": {"barvy": ["#39ff14"]}, "zare": {"barva": "#39ff14"}},
            waiting={**_anim("pulz", 1.8), "vypln": {"barvy": ["#ff2bd6"]}, "zare": {"barva": "#ff2bd6", "sila": 1.0},
                     **_ind(pulz=True)},
            error={**_anim("glitch", 2.0), "vypln": {"barvy": ["#ff1744"]}, "zare": {"barva": "#ff1744"}},
            success={**_anim("trpyt", 1.5), "vypln": {"barvy": ["#b2ff59"]}, "zare": {"barva": "#b2ff59"}},
            sleeping={**_anim("zadna"), "vypln": {"pruhlednost": 0.55}, "zare": {"sila": 0.25}},
            nalada={"radost": {"vypln": {"barvy": ["#ffd740"]}, "zare": {"barva": "#ffd740"}},
                    "zvedavost": {"vypln": {"barvy": ["#b388ff"]}, "zare": {"barva": "#b388ff"}},
                    "frustrace": {"vypln": {"barvy": ["#ff5252"]}, "zare": {"barva": "#ff5252"}},
                    "zmatek": {"vypln": {"barvy": ["#ff9100"]}, "zare": {"barva": "#ff9100"}},
                    "unava": {"vypln": {"barvy": ["#80deea"]}, "zare": {"sila": 0.5}}})},
    # rozpad signálu: čisté písmo barvou lišty, jemný stálý rozestup červená/azurová (rozestup), záchvaty
    # glitche jen občas a krátce; při chybě je rozestup výraznější. Stavy mění jen indikátor a animaci
    # (barevné písmo by na světlé liště nebylo čitelné)
    "glitch": {
        "nazev": "Glitch", "pismo": {"vaha": 600}, "vypln": {"barvy": ["lista"]}, "indikator": {"druh": "tecka"},
        "cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.7},
        "zare": {"druh": "rozestup", "barva": "#ff2d55", "polomer": 0.0, "posun": [0.75, 0.0], "sila": 0.5},
        "animace": {"druh": "glitch", "rychlost": 0.35},
        "reakce": _r(
            thinking=_anim("glitch", 0.7), working=_anim("glitch", 1.4),
            waiting=_ind(barva=JANTAR, pulz=True),          # jen tečka pulzuje, text se nehýbe
            error={**_anim("glitch", 3.0), "vypln": {"barvy": ["#e11d48"]}, **_ind(barva=CERVENA),
                   "zare": {"barva": "#00e5ff", "posun": [1.2, 0.0], "sila": 0.7}},
            success={**_anim("trpyt", 2.0), **_ind(barva=ZELENA)},
            sleeping={**_anim("zadna"), "vypln": {"pruhlednost": 0.55}, "zare": {"sila": 0.3}, **_ind(barva="lista")})},
    # plamenné písmo s ohnivou září, plameny šlehají tím rychleji, čím víc agent pracuje
    "plamen": {
        "nazev": "Plamen", "pismo": {"vaha": 700}, "indikator": {"druh": "tecka"},
        "vypln": {"druh": "plamen", "barvy": ["#fff3b0", "#ffb000", "#ff5a00", "#b3001b"]},
        "cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.75},
        "zare": {"druh": "zare", "barva": "#ff6a00", "polomer": 8.0, "sila": 0.7},
        "animace": {"druh": "plamen", "rychlost": 0.7},
        "reakce": _r(
            thinking=_anim("plamen", 0.9), working={**_anim("plamen", 1.8), "zare": {"sila": 0.95}},
            waiting={**_anim("pulz", 1.5), "vypln": {"barvy": ["#ffffff", "#ffe066", "#ffb000", "#ff5a00"]}},
            error={**_anim("glitch", 1.5), "vypln": {"barvy": ["#ffd0cc", "#ff4d5e", "#c4001f"]},
                   "zare": {"barva": "#ff1744"}},
            success={**_anim("trpyt", 2.0), "vypln": {"barvy": ["#fffde0", "#ffe066", "#ffd000"]}},
            sleeping={**_anim("plamen", 0.25), "vypln": {"barvy": ["#ffe0b2", "#ff9e57", "#a64b1f"],
                                                         "pruhlednost": 0.7}, "zare": {"sila": 0.3}},
            nalada={"frustrace": {"vypln": {"barvy": ["#ffab91", "#e53935", "#7a1f1f"]}},
                    "radost": {"vypln": {"barvy": ["#ffffff", "#fff176", "#ffb300", "#ff6d00"]}}})},
    # měkký pastelový přechod, který plyne podél textu; bez obrysu, jen jemná záře
    "duha": {
        "nazev": "Duha", "pismo": {"vaha": 600}, "indikator": {"druh": "tecka"},
        "vypln": {"druh": "prechod", "barvy": ["#ffb3c7", "#ffe3a3", "#fff7b0", "#b7f2d0", "#b5dcff",
                                                "#d2bcff", "#f6b8ea"], "smer": 0.0},
        "cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.75},
        "zare": {"druh": "zare", "barva": "#ffffff", "polomer": 6.0, "sila": 0.22},
        "animace": {"druh": "tok", "rychlost": 0.5},
        "reakce": _r(
            thinking=_anim("tok", 0.8), working=_anim("tok", 1.8), waiting={**_anim("pulz", 1.5), **_ind(pulz=True)},
            error={**_anim("glitch", 1.5), "vypln": {"druh": "barva", "barvy": ["#ff9aa2"]}},
            success=_anim("trpyt", 2.0),
            sleeping={**_anim("zadna"), "vypln": {"druh": "prechod", "barvy": ["#c9cde6", "#d8c9e6"],
                                                  "pruhlednost": 0.6}})},
    # leštěné zlato s odleskem, který občas přejede po textu; bez černého obrysu, jemná zlatá záře
    "zlato": {
        "nazev": "Zlato", "pismo": {"vaha": 700}, "indikator": {"druh": "tecka"},
        "vypln": {"druh": "kov", "barvy": ["#fff6c8", "#e6b422", "#8a6a12", "#f7d774"]},
        "cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.72},
        "zare": {"druh": "zare", "barva": "#ffd54f", "polomer": 3.0, "sila": 0.3},
        "animace": {"druh": "trpyt", "rychlost": 0.4},
        "reakce": _r(
            thinking=_anim("trpyt", 0.8), working=_anim("trpyt", 1.4),
            waiting={**_anim("pulz", 1.5), "vypln": {"barvy": ["#fffbe6", "#ffd54f", "#b8860b", "#ffe082"]}},
            error={**_anim("glitch", 1.5), "vypln": {"barvy": ["#ffd0c0", "#c0392b", "#5e1b10", "#e57373"]}},
            success=_anim("trpyt", 2.5),
            sleeping={**_anim("zadna"), "vypln": {"barvy": ["#e0e0e0", "#9e9e9e", "#555555", "#bdbdbd"],
                                                  "pruhlednost": 0.6}})},
    # vestavěné pixelové písmo 5×7 jako sprity postaviček (stín jen měkký); při práci poskakuje vlna
    "pixel": {
        "nazev": "Pixel", "pismo": {"pixel": True, "rozestup": 1.0},
        "vypln": {"barvy": ["#fff4d6"]}, "indikator": {"druh": "tecka"}, "cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.7},
        "zare": {"druh": "stin", "barva": "#00000080", "polomer": 0.0, "posun": [1.0, 1.0], "sila": 0.8},
        "reakce": _r(
            IKONY_ASCII, thinking=_anim("vlna", 0.6), working=_anim("vlna", 1.5),
            waiting={**_anim("pulz", 1.5), "vypln": {"barvy": ["#ffd166"]}},
            error={**_anim("glitch", 1.5), "vypln": {"barvy": ["#ff6b6b"]}},
            success={**_anim("vlna", 2.5), "vypln": {"barvy": ["#8ce99a"]}},
            sleeping={"vypln": {"barvy": ["#8d86a8"]}})},
    # zelený terminál přes celou lištu, text se vypisuje jako na obrazovce
    "matrix": {
        "nazev": "Matrix", "pismo": {"rodina": "monospace"}, "indikator": {"druh": "tecka"},
        "vypln": {"druh": "prechod", "barvy": ["#b6ffb6", "#00ff41", "#008f11"]},
        "cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.6},
        "zare": {"druh": "zare", "barva": "#00ff41", "polomer": 6.0, "sila": 0.6},
        "pozadi": {"druh": "barva", "barvy": ["#000a00"], "zaobleni": 0.0, "pres_celou": True},
        "animace": {"druh": "psani", "rychlost": 1.0},
        "reakce": _r(
            {**IKONY, fsm.WORKING: "»"}, thinking=_anim("trpyt", 0.8), working=_anim("trpyt", 1.6),
            waiting={**_anim("pulz", 1.5), "vypln": {"barvy": ["#ffffff", "#eaffea", "#7dff7d"]}},
            error={**_anim("glitch", 2.0), "vypln": {"barvy": ["#ffb3b3", "#ff1744", "#8f0011"]},
                   "zare": {"barva": "#ff1744"}},
            success=_anim("trpyt", 2.5),
            sleeping={**_anim("zadna"), "vypln": {"barvy": ["#4c8f4c", "#1f4f1f"]}, "zare": {"sila": 0.2}})},
    # LED panel: svítící body (vzor) pixelovým písmem verzálkami přímo na liště, text běží
    "led": {
        "nazev": "LED", "pismo": {"pixel": True, "verzalky": True, "rozestup": 1.0},
        "vypln": {"druh": "vzor", "barvy": ["#ff3b1f", "#ff8a3d"]},
        "cleneni": {"zapnuto": True, "vedlejsi_pruhlednost": 0.6}, "indikator": {"druh": "tecka"},
        "zare": {"druh": "zare", "barva": "#ff3b1f", "polomer": 4.0, "sila": 0.7},
        "pozadi": {"druh": "lista", "zaobleni": 2.0, "okraj": 8.0},
        "animace": {"druh": "posun", "rychlost": 1.0},
        "reakce": _r(
            IKONY_ASCII, thinking={"vypln": {"barvy": ["#ffb000", "#ffd060"]}, "zare": {"barva": "#ffb000"}},
            working={**_anim("posun", 1.8), "vypln": {"barvy": ["#39ff14", "#a0ff80"]}, "zare": {"barva": "#39ff14"}},
            waiting={**_anim("pulz", 1.5), "vypln": {"barvy": ["#ffd000", "#fff080"]}, "zare": {"barva": "#ffd000"}},
            error={**_anim("glitch", 2.0), "vypln": {"barvy": ["#ff1a1a", "#ff6060"]}, "zare": {"barva": "#ff1a1a"}},
            success={**_anim("trpyt", 2.0), "vypln": {"barvy": ["#39ff14", "#a0ff80"]}},
            sleeping={**_anim("posun", 0.3), "vypln": {"barvy": ["#9a2c16", "#b8431f"]}, "zare": {"sila": 0.2}})},
}


def _predvolby():
    out = {}
    for sid, cast in _PREDVOLBY.items():
        styl, chyby = validuj_styl({"id": sid, **cast})
        assert not chyby, chyby
        out[sid] = styl
    return out


PREDVOLBY = _predvolby()


# --- uživatelské styly --------------------------------------------------------------

def styly_dir():
    """~/.config/familiar/titulky (podle XDG_CONFIG_HOME, jako config.toml)."""
    return os.path.join(paths.config_home(), "familiar", "titulky")


def _id(sid):
    if not isinstance(sid, str) or not ID_RE.fullmatch(sid):
        raise ValueError(f"id stylu musí být [a-z0-9_-]+, je {sid!r}")
    return sid


def _soubor(sid):
    return os.path.join(styly_dir(), _id(sid) + ".toml")


def je_predvolba(sid):
    return sid in PREDVOLBY


def _nacti_soubor(cesta, sid, chyby):
    import tomllib
    try:
        with open(cesta, "rb") as f:
            d = tomllib.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        chyby.append(f"{os.path.basename(cesta)} – nejde načíst ({e})")
        return None
    styl, ch = validuj_styl(d)
    chyby.extend(f"{os.path.basename(cesta)}:{c}" for c in ch)
    if styl["id"] != sid:       # jméno souboru rozhoduje
        if "id" in d:
            chyby.append(f"{os.path.basename(cesta)}:id – \"{styl['id']}\" neodpovídá jménu souboru – použije se \"{sid}\"")
        styl["id"] = sid
        if "nazev" not in d:
            styl["nazev"] = PREDVOLBY[sid]["nazev"] if sid in PREDVOLBY else sid
    return styl


def nacti_styl(sid, chyby=None):
    """Styl podle id: uživatelský soubor (přebije předvolbu), jinak předvolba, jinak None.
    Chyby souboru připíše do `chyby` (seznam), jinak je zaloguje. Vrací vždy novou kopii."""
    ch = [] if chyby is None else chyby
    try:
        styl = _nacti_soubor(_soubor(sid), sid, ch)
    except ValueError as e:
        ch.append(str(e))
        styl = None
    if chyby is None:
        for c in ch:
            lg.warning("styl titulku: %s", c)
    if styl is None and sid in PREDVOLBY:
        styl = copy.deepcopy(PREDVOLBY[sid])
    return styl


def styly(chyby=None):
    """{id: styl}: předvolby v pořadí PREDVOLBY, pak uživatelské podle abecedy; stejné id přebije."""
    out = {sid: copy.deepcopy(s) for sid, s in PREDVOLBY.items()}
    try:
        jmena = sorted(os.listdir(styly_dir()))
    except OSError:
        jmena = []
    for jmeno in jmena:
        sid, ext = os.path.splitext(jmeno)
        if ext == ".toml" and ID_RE.fullmatch(sid):
            if (s := nacti_styl(sid, chyby)) is not None:
                out[sid] = s
    return out


def styly_podpis():
    """Co se změnilo v adresáři stylů (jména, mtime, velikost); daemon podle toho styly přenačte."""
    try:
        with os.scandir(styly_dir()) as it:
            return tuple(sorted((e.name, e.stat().st_mtime_ns, e.stat().st_size)
                                for e in it if e.name.endswith(".toml")))
    except OSError:
        return ()


def _toml(styl):
    import tomlkit

    def inline(d):
        t = tomlkit.inline_table()
        t.update(d)
        return t

    doc = tomlkit.document()
    doc.add(tomlkit.comment(f"Styl titulku okna familiara ({styl['nazev']}); popis klíčů v docs/titulky.md"))
    for k in ("id", "nazev", "ikona"):
        doc.add(k, styl[k])
    for t in TABULKY:
        tab = tomlkit.table()
        for k, v in styl[t].items():
            tab.add(k, v)
        doc.add(t, tab)
    r = styl.get("reakce") or {}
    if r:
        rt = tomlkit.table(is_super_table=True)
        for stav in STAVY:
            if r.get(stav):
                st = tomlkit.table()
                for k, v in r[stav].items():
                    st.add(k, inline(v) if isinstance(v, dict) else v)
                rt.add(stav, st)
        if r.get("nalada"):
            nt = tomlkit.table(is_super_table=True)
            for n in NALADY:
                if r["nalada"].get(n):
                    st = tomlkit.table()
                    for k, v in r["nalada"][n].items():
                        st.add(k, inline(v) if isinstance(v, dict) else v)
                    nt.add(n, st)
            rt.add("nalada", nt)
        doc.add("reakce", rt)
    return tomlkit.dumps(doc)


def uloz_styl(styl):
    """Validuje a atomicky zapíše ~/.config/familiar/titulky/<id>.toml; vrací cestu.
    ValueError u špatného id, OSError propadne."""
    sid = _id(styl.get("id") if isinstance(styl, dict) else None)
    platny, _ = validuj_styl(styl)
    cesta = _soubor(sid)
    os.makedirs(os.path.dirname(cesta), exist_ok=True)
    tmp = f"{cesta}.tmp{os.getpid()}"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(_toml(platny))
        os.replace(tmp, cesta)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise
    return cesta


def smaz_styl(sid):
    """Smaže uživatelský styl; True = smazán. Předvolba sama smazat nejde (False), jen její
    uživatelská verze se stejným id (pak zase platí předvolba). ValueError u špatného id."""
    try:
        os.unlink(_soubor(sid))
    except FileNotFoundError:
        return False
    return True


# --- šablona textu ---------------------------------------------------------------------

POLE = {
    "repo": "jméno git repozitáře (prázdné mimo repo)",
    "projekt": "repozitář, mimo repo jméno pracovní složky",
    "slozka": "jméno pracovní složky",
    "podslozka": "cesta uvnitř repa (prázdné v kořeni a mimo repo)",
    "cesta": "pracovní složka s ~, dlouhá zkrácená uprostřed",
    "vetev": "git větev, u odpojené HEAD krátký hash",
    "tema": "téma, které Claude Code píše do titulku",
    "tema_familiar": "téma familiara (elektronika, kód, …)",
    "stav": "stav agenta (přemýšlí, pracuje, čeká na tebe, …)",
    "cinnost": "činnost z bubliny (spouští pytest, …)",
    "nalada": "nálada familiara",
    "kontext": "obsazení kontextu v % (prázdné, když není známé)",
    "agent": "Claude Code / Gemini / Codex",
    "cas": "čas HH:MM",
    "ikona": "ikona stavu ze stylu (bez pole v šabloně se dá před text)",
}
STAV_TEXT = {fsm.IDLE: "v klidu", fsm.LISTENING: "poslouchá", fsm.THINKING: "přemýšlí", fsm.WORKING: "pracuje",
             fsm.WAITING: "čeká na tebe", fsm.SUCCESS: "hotovo", fsm.ERROR: "chyba", fsm.SLEEPING: "spí",
             fsm.GONE: "odchází"}
CEKANI_TEXT = {"permission": "čeká na povolení", "question": "má otázku"}
NALADA_TEXT = {mood.KLID: "klid", mood.RADOST: "radost", mood.ZVEDAVOST: "zvědavost",
               mood.FRUSTRACE: "frustrace", mood.ZMATEK: "zmatek", mood.UNAVA: "únava"}
TEMA_TEXT = {topic.ELEKTRONIKA: "elektronika", topic.KOD: "kód", topic.WEB: "web", topic.STUDIUM: "studium",
             topic.RESERSE: "rešerše", topic.SYSTEM: "systém"}
AGENT_TEXT = {"claude-code": "Claude Code", "gemini": "Gemini", "codex": "Codex"}


@dataclass
class Kontext:
    """Hodnoty polí šablony (POLE); prázdný text = pole nemá hodnotu."""
    repo: str = ""
    projekt: str = ""
    slozka: str = ""
    podslozka: str = ""
    cesta: str = ""
    vetev: str = ""
    tema: str = ""
    tema_familiar: str = ""
    stav: str = ""
    cinnost: str = ""
    nalada: str = ""
    kontext: str = ""
    agent: str = ""
    cas: str = ""
    ikona: str = ""


_MEZERY = re.compile(r"  +")
_POLE_RE = re.compile(r"\{([a-z_]+)\}")


@functools.lru_cache(maxsize=64)
def _rozloz(sablona):
    """Šablona → (uzly, použitá pole). Uzel: ("t", text) | ("p", pole) | ("u", uzly) pro úsek […].
    Nespárovaná [ a ] a { bez platného pole jsou doslovné znaky."""
    zasobnik = [[]]         # rozpracované úseky; [0] = kořen
    pole = set()
    text, i, n = [], 0, len(sablona)

    def vyprazdni():
        if text:
            zasobnik[-1].append(("t", "".join(text)))
            text.clear()

    while i < n:
        c = sablona[i]
        if c == "\\" and i + 1 < n and sablona[i + 1] in "[]{}\\":
            text.append(sablona[i + 1])
            i += 2
            continue
        if c == "{" and (m := _POLE_RE.match(sablona, i)):
            vyprazdni()
            zasobnik[-1].append(("p", m.group(1)))
            pole.add(m.group(1))
            i = m.end()
            continue
        if c == "[":
            vyprazdni()
            zasobnik.append([])
        elif c == "]" and len(zasobnik) > 1:
            vyprazdni()
            uzly = zasobnik.pop()
            zasobnik[-1].append(("u", tuple(uzly)))
        else:
            text.append(c)
        i += 1
    vyprazdni()
    while len(zasobnik) > 1:      # neuzavřený úsek: „[“ doslovně a obsah normálně
        uzly = zasobnik.pop()
        zasobnik[-1].extend([("t", "[")] + uzly)
    return tuple(zasobnik[0]), frozenset(pole)


def _vypis(uzly, kontext):
    """→ (text, všechna známá pole mají hodnotu)."""
    out, uplne = [], True
    for druh, x in uzly:
        if druh == "t":
            out.append(x)
        elif druh == "p":
            if x in POLE:
                v = getattr(kontext, x)
                if v:
                    out.append(v)
                else:
                    uplne = False
            else:
                out.append("{" + x + "}")    # neznámé pole zůstane doslovně (překlep je vidět)
        else:
            t, ok = _vypis(x, kontext)
            if ok:
                out.append(t)
    return "".join(out), uplne


def formatuj(sablona, kontext):
    """Text titulku ze šablony. Úsek […] se vypíše, jen když všechna pole v něm mají hodnotu
    (vnořený úsek bez hodnoty vypadne sám); \\[ \\] \\{ \\} jsou doslovné znaky; neznámé pole
    (překlep) zůstane doslovně. Víc mezer za sebou (po vypadlém úseku) se sloučí, okraje se ořežou.
    Bez pole {ikona} v šabloně jde ikona stavu (je-li) před text."""
    uzly, pole = _rozloz(sablona)
    text, _ = _vypis(uzly, kontext)
    text = _MEZERY.sub(" ", _bez_ridicich(text)).strip()
    if kontext.ikona and "ikona" not in pole:
        text = f"{kontext.ikona} {text}" if text else kontext.ikona
    return text


def nezname_pole(sablona):
    """Pole šablony, která formatuj nezná (pro varování configu a editoru)."""
    return sorted(_rozloz(sablona)[1] - set(POLE))


def text_okna(sablona, kontext, prepis=None):
    """Text titulku s přepisem okna (Prepisy.pro): pevný text (doslovně, s ikonou), nebo jiná šablona."""
    prepis = prepis or {}
    if prepis.get("text"):
        text = _bez_ridicich(prepis["text"]).strip()
        return f"{kontext.ikona} {text}" if kontext.ikona and text else text
    return formatuj(prepis.get("sablona") or sablona, kontext)


# --- git ze souborů -------------------------------------------------------------------

_PRAZDNY_GIT = {"koren": "", "repo": "", "remote": "", "vetev": ""}
_git_cache = {}     # cwd → {"t", "sig", "info", "gitdir", "common"}
GIT_CACHE_MAX = 256


def vycisti_cache():
    _git_cache.clear()


def _cti(cesta, limit=65536):
    with open(cesta, encoding="utf-8", errors="replace") as f:
        return f.read(limit)


def _najdi_git(cwd):
    """(kořen, gitdir) nejbližšího repa nad cwd, nebo None. .git je adresář, nebo soubor
    „gitdir: …“ (worktree, submodul)."""
    d = os.path.abspath(cwd)
    while True:
        p = os.path.join(d, ".git")
        if os.path.isdir(p):
            return d, p
        if os.path.isfile(p):
            try:
                obsah = _cti(p, 4096).strip()
            except OSError:
                obsah = ""
            if obsah.startswith("gitdir:"):
                g = os.path.normpath(os.path.join(d, obsah[7:].strip()))
                if os.path.isdir(g):
                    return d, g
        rodic = os.path.dirname(d)
        if rodic == d:
            return None
        d = rodic


def _vetev(head):
    head = head.strip()
    if head.startswith("ref:"):
        ref = head[4:].strip()
        for pred in ("refs/heads/", "refs/"):
            if ref.startswith(pred):
                return ref[len(pred):]
        return ref
    return head[:7] if re.fullmatch(r"[0-9a-f]{7,64}", head) else ""


_SEKCE_RE = re.compile(r'\s*\[\s*([A-Za-z0-9.-]+)(?:\s+"((?:[^"\\]|\\.)*)")?\s*\]')


def _origin_url(text):
    """url ze sekce [remote "origin"] gitového configu, nebo ""."""
    v_origin = False
    for radek in text.splitlines():
        if m := _SEKCE_RE.match(radek):
            v_origin = m.group(1).lower() == "remote" and m.group(2) == "origin"
            radek = radek[m.end():]
        if v_origin and (m := re.match(r'\s*url\s*=\s*(.*)', radek, re.I)):
            v = m.group(1).strip()
            if v.startswith('"'):
                return v[1:].split('"', 1)[0]
            return re.split(r"\s[#;]", v, maxsplit=1)[0].strip()
    return ""


def jmeno_z_url(url):
    """Jméno repa z URL remote: https://…/user/repo.git, git@host:user/repo.git, /cesta/repo → repo."""
    u = url.strip().rstrip("/")
    if u.endswith(".git"):
        u = u[:-4].rstrip("/")
    return re.split(r"[/:\\]", u)[-1] if u else ""


def _sig(gitdir, common):
    def mtime(p):
        try:
            return os.stat(p).st_mtime_ns
        except FileNotFoundError:
            return None
    return os.stat(os.path.join(gitdir, "HEAD")).st_mtime_ns, mtime(os.path.join(common, "config"))


def _nacti_git(cwd):
    nalez = _najdi_git(cwd)
    if nalez is None:
        return dict(_PRAZDNY_GIT), None, None, None
    koren, gitdir = nalez
    common = gitdir
    try:
        common = os.path.normpath(os.path.join(gitdir, _cti(os.path.join(gitdir, "commondir"), 4096).strip()))
    except OSError:
        pass
    sig = _sig(gitdir, common)
    try:
        url = _origin_url(_cti(os.path.join(common, "config")))
    except OSError:
        url = ""
    info = {"koren": koren, "repo": os.path.basename(koren) or koren,
            "remote": jmeno_z_url(url), "vetev": _vetev(_cti(os.path.join(gitdir, "HEAD"), 4096))}
    return info, gitdir, common, sig


def git_info(cwd, now=None):
    """{"koren", "repo" (jméno kořenové složky), "remote" (jméno z URL origin), "vetev"} pro cwd;
    mimo repo prázdné texty. Čte jen soubory (git nespouští), nikdy nevyhodí výjimku. Cache podle
    cwd: v repu nejvýš jednou za GIT_S stat na HEAD a config (změna = načíst znovu), mimo repo
    hledá .git znovu po NEREPO_S."""
    if not cwd:
        return dict(_PRAZDNY_GIT)
    now = time.monotonic() if now is None else now
    c = _git_cache.get(cwd)
    if c is not None:
        if now - c["t"] < (GIT_S if c["gitdir"] else NEREPO_S):
            return dict(c["info"])
        if c["gitdir"]:
            try:
                if _sig(c["gitdir"], c["common"]) == c["sig"]:
                    c["t"] = now
                    return dict(c["info"])
            except OSError:
                pass
    try:
        info, gitdir, common, sig = _nacti_git(cwd)
    except (OSError, ValueError):
        info, gitdir, common, sig = dict(_PRAZDNY_GIT), None, None, None
    if len(_git_cache) >= GIT_CACHE_MAX and cwd not in _git_cache:
        _git_cache.clear()
    _git_cache[cwd] = {"t": now, "sig": sig, "info": info, "gitdir": gitdir, "common": common}
    return dict(info)


# --- téma z titulku Claude Code ---------------------------------------------------------

NAZVY_TERMINALU = {     # jméno procesu (hub.TERMINALS) → co terminál připisuje za titulek
    "kitty": "kitty", "konsole": "Konsole", "alacritty": "Alacritty", "foot": "foot", "wezterm-gui": "WezTerm",
    "ghostty": "Ghostty", "xterm": "XTerm", "gnome-terminal-": "Terminal", "yakuake": "Yakuake",
    "terminator": "Terminator", "tilix": "Tilix", "kgx": "Console", "ptyxis": "Ptyxis",
    "windowsterminal": "Windows Terminal"}
_HOLA_JMENA = {n.lower() for n in NAZVY_TERMINALU.values()} | {k.rstrip("-").lower() for k in NAZVY_TERMINALU}
IKONY_CC = "✳✢✶✻✽✺✹✸✷✵✴✦✧★☆⏺●○◉◌◇◆·•∙⋅*◐◑◒◓◴◵◶◷"   # ikony stavu a spinner Claude Code (a Gemini)
VYCHOZI_TITULKY = {"claude code", "claude", "gemini", "gemini cli", "codex"}


def _je_ikona(c):
    return c in IKONY_CC or "⠀" <= c <= "⣿"      # braille spinner ⠁…⣿


@functools.lru_cache(maxsize=32)
def _pripona_re(terminal):
    jmena = {n.lower() for n in NAZVY_TERMINALU.values()} | {t.rstrip("-") for t in hub.TERMINALS}
    if terminal:
        jmena |= {terminal.lower(), NAZVY_TERMINALU.get(terminal, terminal).lower()}
    alt = "|".join(sorted((re.escape(j) for j in jmena if j), key=len, reverse=True))
    return re.compile(rf"\s+[—–\-|]\s+(?:{alt})\s*$", re.I)


# KWin u oken se stejným titulkem připíše „ <2>“ a u vzdálených klientů „ <@stroj>“, za obojím
# U+200E (LRM): titulek "✳ Téma — Konsole <2>\u200e"
_KWIN_PRIPONA = re.compile(r"\s*<(?:\d+|@[^<>]*)>[\u200e\u200f]?\s*$")


def bez_pripony(caption, terminal=None):
    """Titulek bez přípony terminálu („ — Konsole“, „ - kitty“) a bez přípony KWinu („ <2>“, „ <@stroj>“)."""
    text = str(caption or "")
    while (m := _KWIN_PRIPONA.search(text)) and m.start() > 0:
        text = text[:m.start()]
    text = _bez_ridicich(text).strip()
    rx = _pripona_re(terminal or "")
    while (m := rx.search(text)) and m.start() > 0:
        text = text[:m.start()].rstrip()
    return text


def tema_z_titulku(caption, terminal=None):
    """Téma, které Claude Code píše do titulku („✳ Simulace antén a DPS“ → „Simulace antén a DPS“):
    bez úvodní ikony stavu nebo znaku spinneru, bez přípony terminálu; výchozí „Claude Code“ → ""."""
    text = bez_pripony(caption, terminal)
    i = 0
    while i < len(text) and _je_ikona(text[i]):
        i += 1
    if i and (i == len(text) or text[i].isspace()):     # ikona jen jako samostatné slovo („*args“ ne)
        text = text[i:].strip()
    low = text.lower()
    if low in VYCHOZI_TITULKY or low in _HOLA_JMENA:      # holé jméno terminálu („kitty“) není téma
        return ""
    return text


def je_nas(caption, posledni_nas_text, terminal=None):
    """Je titulek terminálu text, který tam familiar sám zapsal (prepsat = true)?"""
    return bool(posledni_nas_text) and bez_pripony(caption, terminal) == _bez_ridicich(posledni_nas_text).strip()


# --- kontext z familiara ---------------------------------------------------------------

def stav_a_nalada(fam):
    """(stav, nálada) familiara pro reakce stylu: zobrazený stav (uspaný = sleeping) a zobrazená nálada."""
    stav = fam.title_state
    nalada = getattr(fam, "mood_shown", None) or fam.mood.label
    return stav, nalada


def _sekce(cfg):
    try:
        t = cfg["titulek"]
    except (KeyError, TypeError):
        return defaults()
    return t if isinstance(t, dict) else defaults()


def _zkrat_cestu(cwd):
    home = paths.home().rstrip("/")
    if home and (cwd == home or cwd.startswith(home + "/")):
        cwd = "~" + cwd[len(home):]
    return vrstvy.zkrat(cwd, CESTA_MAX)


def kontext_z(fam, now, cfg, titulek_okna="", ikona=""):
    """Kontext šablony z hub.Familiar, času `now` (time.time()), celého configu a textu titulku
    terminálu. `ikona` = efektivni(styl, *stav_a_nalada(fam))["ikona"] (styl zná volající)."""
    t = _sekce(cfg)
    cwd = (fam.cwd or "").rstrip("/") or (fam.cwd or "")
    slozka = os.path.basename(cwd) or cwd
    g = git_info(cwd) if cwd else _PRAZDNY_GIT
    repo = (g["remote"] if t.get("repo_jmeno") == "remote" else "") or g["repo"]
    podslozka = ""
    if g["koren"] and cwd.startswith(g["koren"].rstrip("/") + "/"):
        podslozka = cwd[len(g["koren"].rstrip("/")) + 1:]
    stav, nalada = stav_a_nalada(fam)
    stav_text = STAV_TEXT.get(stav, stav)
    if stav == fsm.WAITING:
        stav_text = CEKANI_TEXT.get(getattr(fam.fsm, "waiting", None), stav_text)
    tema_f = fam.topic.topic
    pct = vrstvy.kontext_procento(fam.kontext)
    return Kontext(
        repo=repo, projekt=repo or slozka, slozka=slozka, podslozka=podslozka,
        cesta=_zkrat_cestu(cwd) if cwd else "", vetev=g["vetev"],
        tema=tema_z_titulku(titulek_okna), tema_familiar=TEMA_TEXT.get(tema_f, tema_f or ""),
        stav=stav_text, cinnost=_bez_ridicich(fam.cinnost[0]) if fam.cinnost else "",
        nalada=NALADA_TEXT.get(nalada, nalada or ""),
        kontext=f"{pct} %" if pct is not None else "",
        agent=AGENT_TEXT.get(getattr(fam, "source", None), AGENT_TEXT["claude-code"]),
        cas=time.strftime("%H:%M", time.localtime(now)), ikona=ikona or "")


# --- přepisy pro jednotlivá okna ----------------------------------------------------------

POLE_PREPISU = ("text", "sablona", "styl")


def prepisy_path():
    """$XDG_RUNTIME_DIR/familiar/titulky.json."""
    return os.path.join(paths.runtime_dir(), "familiar", "titulky.json")


def _platny_prepis(v):
    if not isinstance(v, dict):
        return {}
    out = {k: v[k] for k in POLE_PREPISU if isinstance(v.get(k), str) and v[k]}
    if "styl" in out and not ID_RE.fullmatch(out["styl"]):
        del out["styl"]
    return out


class Prepisy:
    """Přepisy titulku pro okna: {"<pid claude>": {"text", "sablona", "styl"}}. Rozbitý soubor
    = žádné přepisy; zápis atomicky (tmp + os.replace). Daemon volá obnov() a čte pro(pid)."""

    def __init__(self, cesta=None):
        self.cesta = cesta or prepisy_path()
        self.data, self.podpis = {}, None

    def _podpis(self):
        try:
            st = os.stat(self.cesta)
        except OSError:
            return None
        return st.st_mtime_ns, st.st_size, st.st_ino

    def nacti(self):
        """Načte soubor (chybějící nebo rozbitý = {}); vrací data."""
        self.podpis = self._podpis()
        try:
            with open(self.cesta, "rb") as f:
                d = json.loads(f.read())
        except (OSError, ValueError):
            d = {}
        d = d if isinstance(d, dict) else {}
        self.data = {k: p for k, v in d.items() if isinstance(k, str) and k.isascii() and k.isdigit() and (p := _platny_prepis(v))}
        return self.data

    def obnov(self):
        """Načte znovu, když se soubor změnil (mtime, velikost, inode); True = změna."""
        if self._podpis() == self.podpis:
            return False
        stare = self.data
        return self.nacti() != stare

    def uloz(self):
        """Atomický zápis; False, když nejde (zaloguje se)."""
        try:
            if os.path.dirname(os.path.dirname(self.cesta)) == paths.runtime_dir():
                paths.secure_runtime_dir()      # náhradní /tmp/familiar-<uid> jen soukromý
            d = os.path.dirname(self.cesta)
            os.makedirs(d, mode=0o700, exist_ok=True)
            tmp = f"{self.cesta}.tmp{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, ensure_ascii=False, sort_keys=True)
            os.replace(tmp, self.cesta)
        except OSError as e:
            lg.warning("přepisy titulků nejde zapsat (%s)", e)
            return False
        self.podpis = self._podpis()
        return True

    def nastav(self, pid, **pole):
        """Nastaví pole přepisu (text, sablona, styl); None nebo "" pole smaže. Uloží."""
        nezname = set(pole) - set(POLE_PREPISU)
        if nezname:
            raise ValueError(f"neznámé pole přepisu: {', '.join(sorted(nezname))}")
        if pole.get("styl"):
            _id(pole["styl"])
        p = dict(self.data.get(str(pid), {}))
        for k, v in pole.items():
            if v:
                p[k] = str(v)
            else:
                p.pop(k, None)
        if p:
            self.data[str(pid)] = p
        else:
            self.data.pop(str(pid), None)
        return self.uloz()

    def zrus(self, pid):
        """Zpět na výchozí titulek; uloží jen při změně."""
        if self.data.pop(str(pid), None) is not None:
            return self.uloz()
        return True

    def pro(self, pid):
        """Přepis okna (kopie), nebo {}."""
        return dict(self.data.get(str(pid), {}))

    def uklid(self, zive_pidy):
        """Smaže přepisy procesů, které už neběží; vrací smazané pidy (str)."""
        zive = {str(p) for p in zive_pidy}
        mrtve = [k for k in self.data if k not in zive]
        for k in mrtve:
            del self.data[k]
        if mrtve:
            self.uloz()
        return mrtve
