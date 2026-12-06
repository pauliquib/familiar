# Zvukový přehled: aniž se díváš, podle zvuku poznáš, co agent dělá, kdy potřebuje tebe
# a ve kterém okně. Vrstva vedle upozornění (familiar/upozorneni.py), napojuje ji
# familiar/sluzby.py; logika je bez Qt a čas bere zvenku (cas), takže jde testovat.
#
# Profil [zvuky] profil: ticho (nic, ani upozornění) / dulezite (výchozí: zvuky upozornění
# jako dřív + připomínka, když agent pořád čeká na odpověď) / prehled (navíc průběh: prompt
# přijat, nástroje podle druhu, testy prošly/selhaly, git commit/push, subagenti, přerušení,
# kontext nad prahem, příchod a odchod session) / vse (navíc tichý tep během dlouhé práce).
# Význam zvuků pro uživatele: docs/zvuky.md.
#
# Pravidlo klidu: nástroj zazní jen na začátku série (jiný druh nástroje, nebo po pauze
# klid_nastroju_s), dávka subagentů jedním zvukem, stejný průběhový druh téže session nejvýš
# jednou za ROZESTUP_S, nejvýš hustota zvuků za OKNO_HUSTOTY_S ze všech oken. Průběh nikdy
# nepřeruší hrající zvuk; důležitý (upozornění, připomínka) projde vždy a průběh přeruší.
# Tichý režim, soustředění a noční klid umlčí celý přehled (stejně jako zvuky upozornění).
# Průběh se ozve i z aktivního okna (i_aktivni), důležité podle [upozorneni] jen_neaktivni.
#
# Hlas okna (hlas_okna): každá session dostane jeden z HLASY (transpozice o půltóny, první
# volný podle otisku cwd, takže projekt zní pokaždé stejně, a dvě okna nikdy stejně) a stereo
# posun podle polohy terminálu na obrazovce (pozice() od volajícího: 0 vlevo … 1 vpravo),
# bez polohy podle hlasu. Varianty vyrábí familiar/synteza.py líně do cache (jednou, stereo
# WAV); vlastní zvuky (vlastni) se hrají beze změny.
#
# Výsledek testů a gitu z události nástroje Bash: program v příkazu (vrstvy.program) a konec
# nástroje (tool.end = exit 0, tool.error = nenulový). Výsledek platí, jen když po testech
# v řetězci nic dalšího nerozhoduje (žádná roura, ;, ||, jen && s echo); jinak se zvuk
# výsledku nehraje. Příkaz na pozadí (run_in_background) skončí hned: Bash kratší než
# RYCHLE_MS se za výsledek nebere.
import logging, os, re, threading, time, zlib
from collections import deque

from familiar import config, synteza, vrstvy

DRUHY = config.DRUHY_ZVUKU
PROFILY = config.PROFILY_ZVUKU
DULEZITE, PRUBEH, TEP = "dulezite", "prubeh", "tep"
KATEGORIE = {**{d: DULEZITE for d in config.DRUHY_UPOZORNENI}, **{d: PRUBEH for d in DRUHY},
             "pripominka": DULEZITE, "tep": TEP}
UROVEN_PROFILU = {"ticho": 0, "dulezite": 1, "prehled": 2, "vse": 3}
UROVEN_KATEGORIE = {DULEZITE: 1, PRUBEH: 2, TEP: 3}
OKNO_HUSTOTY_S = 10.0
MEZERA_S = 0.25         # průběh nejdřív tolik s po konci hrajícího zvuku (nepřeruší ho)
ROZESTUP_S = 2.0        # stejný průběhový druh téže session nejvýš jednou za tolik s
SUBAGENTI_S = 3.0       # spuštění (i konce) subagentů: jeden zvuk za tolik s, dávka = jeden
RYCHLE_MS = 150         # Bash hotový rychleji = nejspíš spuštěný na pozadí, výsledek neznámý
HLASY = ((0, 0.0), (3, -0.6), (-2, 0.6), (5, -0.3), (-4, 0.3))     # (půltóny, stereo bez polohy okna)
SUBAGENT_KROK, SUBAGENT_MAX = 2, 8      # půltóny navíc za každého dalšího běžícího subagenta
ZVUKY_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "zvuky")

WEB = {"WebFetch", "web_fetch", "WebSearch", "google_web_search", "web_search"}
TESTY = {"pytest", "py.test", "tox", "nox", "unittest", "jest", "vitest", "mocha", "ctest", "phpunit", "rspec",
         "cargo test", "cargo nextest", "npm test", "pnpm test", "yarn test", "bun test", "go test",
         "make test", "make check", "just test", "mvn test", "gradle test", "dotnet test", "deno test", "mix test"}
SPOUSTECE = {"npm run", "pnpm run", "yarn run", "bun run"}
GIT = {"git commit": "commit", "git push": "push"}
NEVADI = {None, "echo", "printf", "true"}       # za testy v řetězci && výsledek nezmění
_SEP = re.compile(r"(&&|\|\||;|\||\n)")
_HEREDOC = re.compile(r"<<-?\s*(['\"]?)(\w+)\1.*?(?:\n\2\b|\Z)", re.S)
MAX_PRIKAZ = 200        # adaptér posílá jen začátek příkazu

lg = logging.getLogger("familiar.zvuky_prehled")


# --- čistá pravidla ----------------------------------------------------------------

def v_okne(okno, ted):
    """Je místní čas ted (epoch) v okně "HH:MM-HH:MM"? Přes půlnoc funguje; prázdné či vadné = ne."""
    m = re.fullmatch(r"\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*", okno or "")
    if not m:
        return False
    od, do = int(m[1]) * 60 + int(m[2]), int(m[3]) * 60 + int(m[4])
    lt = time.localtime(ted)
    x = lt.tm_hour * 60 + lt.tm_min
    if od == do:
        return False
    return od <= x < do if od < do else x >= od or x < do


def nastaveni(cfg):
    """[zvuky] doplněné výchozími hodnotami a to, co přehled bere z [upozorneni] (zvuky, sada,
    hlasitost, jen_neaktivni, cekani_po_s, druhy, nocni_klid); ticho = tichý režim nebo soustředění."""
    cfg = cfg or {}
    z = cfg.get("zvuky") or {}
    u = {**config.UPOZORNENI, **(cfg.get("upozorneni") or {})}
    n = {**config.ZVUKY, **z}
    n["vlastni"] = {**config.ZVUKY["vlastni"], **(z.get("vlastni") or {})}
    n.update(zvuky=bool(u["zvuky"]), sada=u["sada"], hlasitost=u["hlasitost"], jen_neaktivni=u["jen_neaktivni"],
             cekani_po_s=float(u["cekani_po_s"]), druhy_upozorneni=list(u["druhy"]), nocni_klid=u["nocni_klid"],
             ticho=bool(cfg.get("tichy") or cfg.get("soustredeni")))
    return n


def druh_nastroje(tool):
    """Nástroj → druh zvuku (cteni, uprava, shell, web, hledani), nebo None (bez zvuku)."""
    if tool in vrstvy.CTENI:
        return "cteni"
    if tool in vrstvy.UPRAVY or tool in vrstvy.ZAPIS:
        return "uprava"
    if tool in vrstvy.SHELL:
        return "shell"
    if tool in vrstvy.HLEDANI or tool in vrstvy.SOUBORY:
        return "hledani"
    if tool in WEB:
        return "web"
    return None


def _druh_casti(cast):
    prog = vrstvy.program(cast)
    if prog in TESTY or (prog in SPOUSTECE and re.search(r"\brun\s+test", cast)):
        return "testy"
    return GIT.get(prog)


def druh_prikazu(cmd):
    """Příkaz Bash → (druh, spolehlivý) pro testy a git: ("testy", True), ("commit", False) …,
    nebo None. Spolehlivý = exit kód celého příkazu je exit kód té části (je poslední, nebo za
    ní jsou jen && s echo); u víc částí rozhoduje poslední. Těla heredoc (zpráva commitu) se
    vynechají; uříznutý příkaz bez heredoc spolehlivý není."""
    if not isinstance(cmd, str) or not cmd.strip():
        return None
    uriznuty = len(cmd) >= MAX_PRIKAZ
    bez = _HEREDOC.sub(" ", cmd)
    if uriznuty and bez != cmd and _HEREDOC.search(cmd).end() == len(cmd):
        uriznuty = False        # uříznuto uvnitř heredoc: zbytek je jen jeho konec
    casti = _SEP.split(bez)
    prikazy, oddelovace = casti[0::2], casti[1::2]
    prikazy = [c if re.search(r"\w", c) else "" for c in prikazy]
    posledni = None
    for i, c in enumerate(prikazy):
        druh = _druh_casti(c) if c else None
        if druh:
            posledni = (druh, i)
    if posledni is None:
        return None
    druh, i = posledni
    zbytek = [(o, c) for o, c in zip(oddelovace[i:], prikazy[i + 1:]) if c or o not in ("\n", ";")]
    spolehlivy = not uriznuty and all(o == "&&" and vrstvy.program(c) in NEVADI for o, c in zbytek)
    return druh, spolehlivy


# --- přehled -----------------------------------------------------------------------

class _Relace:
    """Stav jedné session (klíč familiara) pro přehled."""

    def __init__(self):
        self.cwd, self.pozice, self.hlas = None, None, None
        self.nastroj_t, self.nastroj_druh = float("-inf"), None     # poslední nástroj hlavního agenta
        self.nastroj_zvuk_t, self.nastroj_zvuk = float("-inf"), None    # poslední zvuk nástroje
        self.prikazy = {}           # tool_use_id → (druh, spolehlivý) běžícího testu / gitu
        self.ceka_od, self.ceka_druh, self.pripominek = None, None, 0
        self.posledni = {}          # druh → čas posledního zvuku
        self.zvuk_t = float("-inf")     # poslední zvuk z této session (kterýkoli)
        self.tep_t = float("-inf")
        self.subagent_t = {"subagent": float("-inf"), "subagent_konec": float("-inf")}
        self.kontext_varovan = None     # None = ještě nevíme (první tik jen zapamatuje)


class ZvukovyPrehled:
    """API pro sluzby.py: udalost(session, ev, kontext), odpovezeno(session), tick(ted, relace),
    dulezity(session, druh, cesta, hlasitost) pro zvuky upozornění a zahraj() pro zkoušku.
    prehravac: objekt s prehraj(cesta, hlasitost) → bool (upozorneni.Prehravac)."""

    def __init__(self, cfg=None, prehravac=None, cas=time.time, cache=None, predpriprava=False):
        self.nast = nastaveni(cfg)
        self.prehravac, self.cas, self.cache = prehravac, cas, cache
        self.predpriprava = predpriprava    # nový hlas: varianty jeho zvuků vyrobit předem ve vlákně
        self.relace = {}
        self.hrano = deque(maxlen=64)       # (čas, session, druh, kategorie) zahraných zvuků
        self.hraje_do = float("-inf")       # kdy dohraje poslední zvuk
        self._delky = {}

    def nastav(self, cfg):
        self.nast = nastaveni(cfg)

    # --- rozhodnutí ---

    def rozhodni(self, druh, session, kontext, ted):
        """Smí zaznít druh ze session? → "ok" nebo důvod, proč ne. Bez vedlejších účinků."""
        n = self.nast
        kat = KATEGORIE.get(druh)
        if kat is None:
            return "neznámý druh"
        if UROVEN_PROFILU.get(n["profil"], 1) < UROVEN_KATEGORIE[kat]:
            return "profil"
        if druh in DRUHY and druh not in n["druhy"]:
            return "druh vypnutý"
        if not n["zvuky"] or n["hlasitost"] <= 0 or (kat != DULEZITE and n["hlasitost_prubehu"] <= 0):
            return "zvuky vypnuté"
        if n["ticho"] or v_okne(n["nocni_klid"], ted):
            return "ticho"
        aktivni = kontext.get("aktivni")
        if callable(aktivni):
            aktivni = aktivni()
        if aktivni and (n["jen_neaktivni"] if kat == DULEZITE else not n["i_aktivni"]):
            return "terminál je aktivní"
        if kat == DULEZITE:
            return "ok"
        if ted < self.hraje_do + MEZERA_S:
            return "hraje jiný zvuk"
        if sum(1 for t, *_ in self.hrano if ted - t < OKNO_HUSTOTY_S) >= n["hustota"]:
            return "hustota"
        rel = self.relace.get(session)
        if rel is not None and ted - rel.posledni.get(druh, float("-inf")) < ROZESTUP_S:
            return "rozestup"
        return "ok"

    def _serie(self, rel, druh, ted):
        """Nástroj: zvuk jen na začátku série (jiný druh než naposledy zazněl, nebo po pauze),
        nejvýš jednou za klid_nastroju_s."""
        klid = self.nast["klid_nastroju_s"]
        nova = druh != rel.nastroj_zvuk or ted - rel.nastroj_t >= klid
        rel.nastroj_t, rel.nastroj_druh = ted, druh
        return nova and ted - rel.nastroj_zvuk_t >= klid

    # --- události ---

    def _rel(self, session, kontext=None):
        rel = self.relace.get(session)
        if rel is None:
            rel = self.relace[session] = _Relace()
        if kontext:
            if kontext.get("cwd"):
                rel.cwd = kontext["cwd"]
            if "pozice" in kontext:
                rel.pozice = kontext["pozice"]
        return rel

    def udalost(self, session, ev, kontext=None):
        """Událost hubu ve společném schématu. kontext: aktivni (bool nebo funkce), cwd, pozice
        (funkce → 0…1 nebo None), subagentu (kolik jich běží po této události). Vrací
        [(druh, důvod)] zvažovaných zvuků ("ok" = zahrán)."""
        kontext = kontext or {}
        ted = self.cas()
        rel = self._rel(session, kontext)
        k, d = ev["kind"], ev.get("data") or {}
        out = []

        def zkus(druh, **kw):
            out.append((druh, self._zkus(session, druh, kontext, ted, **kw)))

        if k in ("subagent.start", "subagent.done"):
            druh = "subagent" if k == "subagent.start" else "subagent_konec"
            pocet = max(0, int(kontext.get("subagentu") or 0))
            if ted - rel.subagent_t[druh] >= SUBAGENTI_S:
                navic = SUBAGENT_KROK * (max(1, pocet) - 1 if druh == "subagent" else pocet)
                zkus(druh, pulton=min(SUBAGENT_MAX, navic))
            rel.subagent_t[druh] = ted
            return out
        if d.get("agent"):
            return out          # nástroje subagentů: jen aktivita, žádné zvuky
        if k == "user.prompt":
            rel.ceka_od = None
            zkus("prijato")
        elif k == "tool.start":
            druh = druh_nastroje(d.get("tool"))
            if druh == "shell":
                cls = druh_prikazu(d.get("cmd"))
                if cls is not None:
                    rel.prikazy[d.get("id")] = cls
            if druh and self._serie(rel, druh, ted):
                zkus(druh)
        elif k in ("tool.end", "tool.error"):
            cls = rel.prikazy.pop(d.get("id"), None)
            ms = d.get("ms")
            if cls and cls[1] and not d.get("killed") and not (isinstance(ms, (int, float)) and ms < RYCHLE_MS):
                if cls[0] == "testy":
                    zkus("testy_ok" if k == "tool.end" else "testy_chyba")
                elif k == "tool.end":
                    zkus(cls[0])
        elif k == "agent.waiting":
            rel.ceka_od, rel.pripominek = ted, 0
            rel.ceka_druh = "otazka" if d.get("why") == "question" else "povoleni"
        elif k == "agent.interrupted":
            rel.ceka_od = None
            rel.prikazy.clear()
            zkus("preruseno")
        elif k in ("agent.done", "agent.failed"):
            rel.ceka_od = None
            rel.prikazy.clear()
        elif k == "session.start" and d.get("how") not in ("compact", "clear"):
            zkus("prichod")
        elif k == "session.end":
            rel.ceka_od = None
            if d.get("reason") != "clear":
                zkus("odchod")
        return out

    def odpovezeno(self, session):
        """Uživatel odpověděl (jako Upozorneni.zrus): konec připomínek té session."""
        rel = self.relace.get(session)
        if rel is not None:
            rel.ceka_od = None

    def tick(self, ted=None, relace=None):
        """Časovač (1 s): připomínky čekání, tep dlouhé práce a kontext nad prahem.
        relace: {session: {aktivni, pracuje (kolo běží a nečeká se), kolo_od, kontext_varovan}};
        session, která v něm chybí, skončila (uvolní hlas). Vrací [(session, druh, důvod)]."""
        ted = self.cas() if ted is None else ted
        out = []
        if relace is None:
            relace = {s: {} for s in self.relace}
        for s in [s for s in self.relace if s not in relace]:
            del self.relace[s]
        n = self.nast
        for session, info in relace.items():
            rel = self._rel(session, info)
            if rel.ceka_od is not None and n["pripominka_max"] > 0 and rel.pripominek < n["pripominka_max"] \
                    and rel.ceka_druh in n["druhy_upozorneni"]:
                dalsi = rel.ceka_od + n["cekani_po_s"] + (rel.pripominek + 1) * n["pripominka_s"]
                if ted >= dalsi:
                    rel.pripominek += 1
                    u = min(synteza.UROVNE, rel.pripominek)
                    out.append((session, "pripominka", self._zkus(session, "pripominka", info, ted, uroven=u)))
            kv = info.get("kontext_varovan")
            if kv is not None:
                if kv and rel.kontext_varovan is False:
                    out.append((session, "kontext", self._zkus(session, "kontext", info, ted)))
                rel.kontext_varovan = bool(kv)
            kolo = info.get("kolo_od")
            tep_s = n["tep_s"]
            if info.get("pracuje") and isinstance(kolo, (int, float)) and ted - kolo >= tep_s \
                    and ted - max(rel.tep_t, rel.zvuk_t) >= tep_s:
                rel.tep_t = ted
                out.append((session, "tep", self._zkus(session, "tep", info, ted)))
        return out

    # --- přehrání ---

    def _zkus(self, session, druh, kontext, ted, uroven=1, pulton=0):
        duvod = self.rozhodni(druh, session, kontext, ted)
        if duvod == "ok" and not self._hraj(session, druh, ted, self.cesta(druh, session, uroven, pulton)):
            duvod = "nepřehráno"
        lg.debug("zvuk %s: %s", druh, duvod)
        return duvod

    def hlasitost(self, druh):
        n = self.nast
        if KATEGORIE.get(druh) == DULEZITE:
            return n["hlasitost"]
        return round(n["hlasitost"] * n["hlasitost_prubehu"] / 100)

    def _hraj(self, session, druh, ted, cesta, hlasitost=None):
        hl = self.hlasitost(druh) if hlasitost is None else hlasitost
        if not cesta or hl <= 0 or self.prehravac is None:
            return False
        try:
            ok = bool(self.prehravac.prehraj(cesta, hl))
        except Exception:
            lg.exception("zvuk %s nejde přehrát", druh)
            return False
        if ok:
            self.hrano.append((ted, session, druh, KATEGORIE.get(druh, PRUBEH)))
            self.hraje_do = ted + self.delka(cesta)
            rel = self.relace.get(session)
            if rel is not None:
                rel.posledni[druh] = rel.zvuk_t = ted
                if druh in ("cteni", "uprava", "shell", "web", "hledani"):
                    rel.nastroj_zvuk_t, rel.nastroj_zvuk = ted, druh
        return ok

    def dulezity(self, session, druh, cesta, hlasitost):
        """Zvuk upozornění (Upozorneni.prehraj_zvuk): o tom, zda zazní, rozhodla už pravidla
        upozornění; tady jen hlas okna (zvuk ze sady → varianta) a záznam do hustoty."""
        n = self.nast
        if cesta and n["hlas_okna"] and n["sada"] in config.SADY_ZVUKU \
                and os.path.dirname(os.path.abspath(cesta)) == os.path.join(ZVUKY_DIR, n["sada"]):
            pulton, pan = self.hlas(session)
            cesta = self._soubor(n["sada"], druh, pulton, pan, 1) or cesta
        return self._hraj(session, druh, self.cas(), cesta, hlasitost)

    def delka(self, cesta):
        if cesta not in self._delky:
            self._delky[cesta] = synteza.delka_s(cesta)
        return self._delky[cesta]

    def hlas(self, session):
        """(půltóny, stereo −1…1) hlasu okna session; bez session nebo s vypnutým hlasem (0, 0)."""
        rel = self.relace.get(session) if session is not None else None
        if rel is None or not self.nast["hlas_okna"]:
            return 0, 0.0
        if rel.hlas is None:
            pouzite = {r.hlas for s, r in self.relace.items() if s != session and r.hlas is not None}
            pref = zlib.crc32(str(rel.cwd or session).encode()) % len(HLASY)
            volne = [i % len(HLASY) for i in range(pref, pref + len(HLASY)) if i % len(HLASY) not in pouzite]
            rel.hlas = volne[0] if volne else pref
            nove = True
        else:
            nove = False
        pulton, pan = HLASY[rel.hlas]
        try:
            poz = rel.pozice() if callable(rel.pozice) else rel.pozice
        except Exception:
            poz = None
        if isinstance(poz, (int, float)):
            pan = (2 * max(0.0, min(1.0, float(poz))) - 1) * synteza.MAX_PAN
        if nove and self.predpriprava:
            self._predpriprav(pulton, pan)
        return pulton, pan

    def _predpriprav(self, pulton, pan):
        """Varianty hlasu pro druhy, které profil hraje, vyrobí vlákno na pozadí: první zvuk
        nového okna pak nečeká na syntézu (desítky ms na druh) v GUI vlákně."""
        n = self.nast
        if not n["zvuky"] or n["sada"] not in config.SADY_ZVUKU or n["profil"] == "ticho":
            return
        uroven = UROVEN_PROFILU.get(n["profil"], 1)
        druhy = [d for d in n["druhy_upozorneni"] if d in config.DRUHY_UPOZORNENI]
        druhy += [d for d in DRUHY if d in n["druhy"] and UROVEN_KATEGORIE[KATEGORIE[d]] <= uroven]
        sada, cache = n["sada"], self.cache

        def prace():
            for d in druhy:
                try:
                    synteza.varianta(sada, d, pulton, pan, 1, cache)
                except Exception:
                    lg.debug("předpříprava zvuku %s selhala", d, exc_info=True)
                    return
        threading.Thread(target=prace, name="familiar-zvuky", daemon=True).start()

    def cesta(self, druh, session=None, uroven=1, pulton=0, sada=None):
        """WAV pro druh přehledu: vlastní soubor, jinak ze sady s hlasem okna session
        (+ pulton navíc, úroveň připomínky); None = bez zvuku."""
        n = self.nast
        vlastni = (n["vlastni"].get(druh) or "").strip()
        if vlastni:
            p = os.path.expanduser(vlastni)
            if os.path.isfile(p):
                return p
            lg.warning("vlastní zvuk pro %s neexistuje, použiji sadu", druh)
        sada = sada or n["sada"]
        if sada not in config.SADY_ZVUKU:
            return None
        hp, pan = self.hlas(session)
        return self._soubor(sada, druh, hp + pulton, pan, uroven)

    def _soubor(self, sada, druh, pulton, pan, uroven):
        """Balíčkový WAV (bez hlasu), jinak varianta z cache; chyba syntézy → balíčkový."""
        zaklad = os.path.join(ZVUKY_DIR, sada, f"{druh}.wav")
        pan = synteza.kvantuj_pan(pan)
        if pulton == 0 and pan == 0 and uroven == 1 and os.path.isfile(zaklad):
            return zaklad
        try:
            return synteza.varianta(sada, druh, pulton, pan, uroven, self.cache)
        except Exception as e:
            lg.warning("variantu zvuku %s/%s nejde vyrobit (%s)", sada, druh, type(e).__name__)
            return zaklad if os.path.isfile(zaklad) else None

    def zahraj(self, druh, session=None, uroven=1, pulton=0, sada=None):
        """Zkouška zvuku (nastavení, CLI): bez pravidel, hlasitostí podle kategorie, s hlasem
        okna session (je-li). Druh upozornění bez vlastního zvuku. True = hraje."""
        if druh in DRUHY:
            cesta = self.cesta(druh, session, uroven, pulton, sada)
        elif druh in config.DRUHY_UPOZORNENI and (sada or self.nast["sada"]) in config.SADY_ZVUKU:
            hp, pan = self.hlas(session)
            cesta = self._soubor(sada or self.nast["sada"], druh, hp + pulton, pan, 1)
        else:
            return False
        return self._hraj(session, druh, self.cas(), cesta)


# --- popis pro uživatele (nastavení, CLI, docs/zvuky.md) --------------------------------

POPIS = {
    "dokonceno": ("kolo skončilo, na pozadí ještě něco běží", "dva tóny nahoru"),
    "konec": ("doběhlo všechno, agent čeká na tebe", "vzestupná fanfára, poslední tón dlouhý"),
    "povoleni": ("čeká na povolení", "dvakrát dvojtón „pozor“"),
    "otazka": ("má otázku", "klouzání nahoru a tečka (otazník)"),
    "chyba": ("kolo skončilo chybou", "sestupná trojice, hluboko"),
    "compact": ("zhušťuje kontext", "hvizd / kapky dolů"),
    "pripominka": ("pořád čeká na tvou odpověď (opakuje se, naléhavěji)", "ťuk-ťuk, víckrát a výš"),
    "prijato": ("prompt přijat, začíná přemýšlet", "jedno tiché ťuknutí, vysoko"),
    "cteni": ("čte soubory", "jeden krátký tón"),
    "uprava": ("upravuje nebo píše soubor", "dva rychlé tóny nahoru (tercie)"),
    "shell": ("spouští příkaz", "hluboký tón sjíždějící dolů"),
    "web": ("čte web nebo hledá na webu", "klouzání nahoru"),
    "hledani": ("hledá v kódu nebo souborech", "dva stejné krátké tóny"),
    "testy_ok": ("testy prošly", "„ta-ta-dá“: dvakrát stejný tón a skok nahoru"),
    "testy_chyba": ("testy selhaly", "„ta-ta-dum“: dvakrát stejný tón a pád dolů, hluboko"),
    "commit": ("git commit", "hluboké ťuk a vysoké cink (razítko)"),
    "push": ("git push", "dlouhé klouzání nahoru a cink"),
    "subagent": ("spustil subagenta (výš = víc jich běží)", "trylek a cink nahoru"),
    "subagent_konec": ("subagent doběhl (výš = víc jich ještě běží)", "trylek a tón dolů"),
    "preruseno": ("přerušeno (Esc)", "rychlé sklouznutí dolů"),
    "kontext": ("kontext je skoro plný (nad prahem)", "tři hluboké pulzy"),
    "prichod": ("nová session (claude spuštěn)", "dva pomalé tóny nahoru (sexta)"),
    "odchod": ("session skončila", "dva pomalé tóny dolů (sexta)"),
    "tep": ("pořád pracuje (dlouhé kolo, nic jiného nezaznělo)", "velmi tiché „tu-dum“"),
}
