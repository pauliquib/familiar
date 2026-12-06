// familiar: posadí okna postaviček na horní hranu jejich terminálu (KWin, Plasma 6).
//
// Titulek okna postavičky:
//   "familiar|<pid terminálu>|<stav>|<počet kliků>|<strana>|<odsazení>|<mezera>|<okraj>|<zakrytí>|<roh řady>|<číslo>|<posun>"
// posun = procházka (familiar/pohyb.py): px od klidového místa směrem dovnitř titulku. Skript ho
// omezí tak, aby postavička nezajela do textu titulku (odhad podle délky titulku terminálu,
// TEXT_CHAR px na znak) ani za kraj okna; ven k tlačítkům okna nejde nikdy. Mez pošle daemonu.
// Titulek okna bubliny (činnost, zpráva, žádost o povolení):
//   "familiar-bublina|<číslo postavičky>|<strana>|<rozměr>"
// Bublina sedí vedle své postavičky na dané straně (vlevo/vpravo), spodkem v úrovni jejího
// okna; když by na té straně vyjela z obrazovky, přehodí se na druhou stranu postavičky
// (a skript to daemonu ohlásí, ocásek pak míří opačně). Schovanou postavičku následuje mimo obrazovku.
// Titulek okna překryvu titulkové lišty (vrstva titulek, familiar/titulek_okno.py, docs/titulky.md):
//   "familiar-titulek|<pid terminálu>|<číslo>|<šířka okna>[|<dx>|<x textu>|<šířka textu>]"
// Sedí na titulkové liště terminálu (frameGeometry.y … clientGeometry.y), dx px od levého kraje
// rámečku; bez dx vycentrovaný na střed rámečku (jako text lišty v Breeze). Výšku, šířku a dx si
// okno nastaví samo podle hlášení "lista" (okno zakryje celý původní text lišty, i pod postavičkou,
// text kreslí jen ve volném místě: od x textu, šířka textu).
// Místo pro něj (volno) je mezi postavičkami terminálu v klidové poloze (bez procházky) a odsazením
// pro tlačítka okna na obou stranách; když se na střed nevejde, posune se do volného místa (jako
// Breeze posune text). Postavičky na procházce se k němu přiblíží nejvýš na mezeru (walkLimit podle
// polohy a šířky okna titulku z minulého průchodu místo odhadu TEXT_CHAR). Schovaný, minimalizovaný,
// úplně zakrytý terminál nebo terminál bez lišty (CSD, celá obrazovka) = mimo obrazovku (HIDDEN);
// zakryté části lišty hlásí "orez" jako u postavičky (v každém režimu zakrytí). Okno titulku
// musí ležet pod postavičkami a bublinami (KWin dává nové okno navrch vrstvy): skript je
// v takovém případě zvedne (workspace.raiseWindow, kde je).
// Zprávy daemonu: když daemon před skript vloží `var DBUS = {sluzba, cesta, rozhrani}`
// (familiar/kwin.py), volá callDBus(…, "meze", číslo, px), callDBus(…, "strana", číslo, strana)
// a callDBus(…, "orez", číslo, obdélníky) při každé změně; bez DBUS jen umisťuje. Okna titulku
// navíc callDBus(…, "lista", číslo, "x,y,š,v,volno,aktivní,od,k1,k2|<titulek terminálu>") (geometrie
// lišty, volná šířka pro text, 1 = terminál je aktivní okno, od = začátek volného místa, k1–k2 =
// rozsah, kde může být text lišty (mezi ikonou a tlačítky okna), od levého kraje rámečku;
// schovaná "0,0,0,0,0,0|…").
// strana vlevo/vpravo a px z configu ([okno] v familiar/config.py); daemon je
// posílá v titulku, takže změna configu se projeví hned (captionChanged).
// Chybějící pole (starší titulek) = výchozí hodnoty.
// Skript nahrává a odebírá daemon sám přes D-Bus (familiar/kwin.py).
//
// Zakrytý titulek terminálu (jiné okno nad ním) podle volby zakrytí:
//   navrchu  postavička zůstane na titulku. Její okno je keepAbove, ale části zakryté okny nad
//            terminálem skript ohlásí ("orez": "x,y,š,v;…" v souřadnicích okna postavičky,
//            prázdné = nic) a daemon je nekreslí, takže je postavička za oknem jako terminál.
//            Úplně zakrytý terminál (není z něj vidět nic) ji schová jako minimalizovaný.
//            Okno přichycené k terminálu (dotýká se ho hranou, třeba dlaždice těsně nad ním)
//            postavičku nezakrývá ani aktivní: hlava nad titulkem by se jinak uřízla o jeho
//            spodní hranu. Zakryje ji, až když do terminálu zajede nebo se od něj oddálí (joined).
//   schovat  postavička zmizí; čekající na uživatele (waiting) sedne do dolního rohu na své straně
//   rada     postavička sedne do řady v rohu obrazovky (roh řady), po odkrytí se vrátí;
//            v řadě zůstane i u úplně zakrytého terminálu (řada je právě pro zakryté)
// Minimalizovaný terminál nebo terminál na jiné ploše či aktivitě postavičku schová
// vždy; čekající si sedne do řady v rohu (v režimu rada do rohu řady, jinak dolů na
// svou stranu). Postavička bez nalezeného terminálu sedí v rohu stejně.

const RIGHT = 120;      // výchozí odsazení: místo pro tlačítka titulku terminálu
const GAP = 4;
const PAD = 8;
const COVER = "navrchu";
const CORNER = "vpravo-dole";
const CORNERS = ["vpravo-dole", "vpravo-nahore", "vlevo-dole", "vlevo-nahore"];
const HIDDEN = -20000;  // schování posunem mimo obrazovku, bez animace minimalizace
const SLIVER = 4;       // zbytek terminálu užší než tolik px = není vidět (stíny, zaokrouhlení škálování)
const TEXT_CHAR = 7;    // odhad šířky znaku titulku terminálu (Breeze, 10 pt), px
const TEXT_PAD = 16;    // odstup procházky od textu titulku, px
const IKONA_PAD = 40;   // volné místo pro ikonu okna na straně bez postavičky, px (titulek)
const FRESH = 1000;     // ms po přidání okna postavičky, kdy jeho aktivace není od uživatele
const BAR_MIN = 8;      // nižší titulková lišta = žádná (CSD, celá obrazovka), titulek se schová

var clicks = {};        // id postavičky → poslední počet kliků
var reported = {};      // "meze|číslo" / "strana|číslo" → naposledy ohlášená hodnota

function report(what, num, value) {
    var key = what + "|" + num;
    value = String(value);
    if (reported[key] === value) return;
    reported[key] = value;
    if (typeof DBUS !== "undefined" && DBUS && typeof callDBus === "function")
        callDBus(DBUS.sluzba, DBUS.cesta, DBUS.rozhrani, what, String(num), value);
}

function parse(w) {
    if (w.resourceClass !== "familiar") return null;
    var p = String(w.caption).split("|");
    if (p[0] !== "familiar" || p.length < 4) return null;
    function num(s, d) { var n = parseInt(s); return isNaN(n) ? d : n; }
    return {term: parseInt(p[1]) || 0, state: p[2], clicks: p[3], left: p[4] === "vlevo",
            offset: num(p[5], RIGHT), gap: num(p[6], GAP), pad: num(p[7], PAD),
            cover: p[8] === "schovat" || p[8] === "rada" ? p[8] : COVER,
            corner: CORNERS.indexOf(p[9]) >= 0 ? p[9] : CORNER, num: p[10] || "",
            walk: Math.max(0, num(p[11], 0))};
}

function parseBubble(w) {
    if (w.resourceClass !== "familiar") return null;
    var p = String(w.caption).split("|");
    if (p[0] !== "familiar-bublina" || p.length < 3) return null;
    return {num: p[1], left: p[2] === "vlevo"};
}

function parseTitulek(w) {
    if (w.resourceClass !== "familiar") return null;
    var p = String(w.caption).split("|");
    if (p[0] !== "familiar-titulek" || p.length < 3) return null;
    // dx = poloha okna od levého kraje rámečku terminálu (chybí = vycentrovat), tx/tw = kde
    // v okně je text (zbytek okna jen zakrývá původní text lišty, i pod postavičkou)
    function opt(s) { var n = parseInt(s); return isNaN(n) ? undefined : n; }
    var dx = opt(p[4]), tx = opt(p[5]), tw = opt(p[6]);
    return {term: parseInt(p[1]) || 0, num: p[2], width: Math.max(0, parseInt(p[3]) || 0),
            dx: dx, tx: tx === undefined ? 0 : Math.max(0, tx), tw: tw === undefined ? undefined : Math.max(0, tw)};
}

function id(w) {
    return String(w.internalId);
}

function terminalOf(pid) {
    if (!pid) return null;
    var ws = workspace.windowList();
    for (var i = 0; i < ws.length; i++)
        if (ws[i].pid === pid && ws[i].normalWindow) return ws[i];
    return null;
}

function onCurrentDesktop(w) {
    if (w.onAllDesktops) return true;
    var ds = w.desktops;
    for (var i = 0; i < ds.length; i++)
        if (ds[i] === workspace.currentDesktop) return true;
    return false;
}

function onCurrentActivity(w) {
    var as = w.activities;      // prázdné = na všech aktivitách
    if (!as || !as.length) return true;
    for (var i = 0; i < as.length; i++)
        if (as[i] === workspace.currentActivity) return true;
    return false;
}

function shown(w) {
    return !w.minimized && onCurrentDesktop(w) && onCurrentActivity(w);
}

function intersects(a, b) {
    return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height;
}

// Okno g přichycené k terminálu t: dotýká se jeho hrany (mezera i přesah do terminálu nejvýš
// SLIVER px, zlomky ze škálování), dovnitř nezasahuje. Postavička vyčnívá nad titulek, takže by ji
// okno přichycené těsně nad terminálem jinak ořízlo, jakmile se aktivuje (je výš ve stackingOrder).
function joined(g, t) {
    var outer = {x: t.x - SLIVER, y: t.y - SLIVER, width: t.width + 2 * SLIVER, height: t.height + 2 * SLIVER};
    var inner = {x: t.x + SLIVER, y: t.y + SLIVER, width: t.width - 2 * SLIVER, height: t.height - 2 * SLIVER};
    return intersects(g, outer) && !intersects(g, inner);
}

function covered(term, rect) {
    var order = workspace.stackingOrder;
    var above = false;
    for (var i = 0; i < order.length; i++) {
        var w = order[i];
        if (id(w) === id(term)) { above = true; continue; }
        if (!above || w.resourceClass === "familiar" || !w.normalWindow || !shown(w)) continue;
        if (joined(w.frameGeometry, term.frameGeometry)) continue;
        if (intersects(w.frameGeometry, rect)) return true;
    }
    return false;
}

// Úplně zakrytý terminál: jeho rámeček minus okna nad ním ve stackingOrder.
// Odečítají se jen normální okna a dialogy na téže ploše a aktivitě, neminimalizovaná
// a neskrytá; ne postavičky, plocha ani panely (panely jsou úzké a vždy nahoře,
// terminál pod nimi bývá vidět, a raději necháme postavičku navrchu než ji ztratit).
function buried(term, order) {
    var left = [term.frameGeometry];
    var above = false;
    for (var i = 0; i < order.length && left.length; i++) {
        var w = order[i];
        if (id(w) === id(term)) { above = true; continue; }
        if (!above || w.resourceClass === "familiar" || !(w.normalWindow || w.dialog)
            || w.hidden === true || w.deleted === true || !shown(w)) continue;
        var g = w.frameGeometry, next = [];
        for (var j = 0; j < left.length; j++)
            subtract(left[j], g, next);
        left = next;
    }
    return !left.length;
}

// Části rect zakryté okny nad terminálem (stejná okna jako v buried, bez oken přichycených
// k terminálu) pro zprávu "orez": "x,y,š,v;…" relativně k rect, zaokrouhlené ven (radši o pixel
// víc zakrytého než prosvítání).
function occluded(term, rect, order) {
    var out = [];
    var above = false;
    for (var i = 0; i < order.length; i++) {
        var w = order[i];
        if (id(w) === id(term)) { above = true; continue; }
        if (!above || w.resourceClass === "familiar" || !(w.normalWindow || w.dialog)
            || w.hidden === true || w.deleted === true || !shown(w)) continue;
        var g = w.frameGeometry;
        if (!intersects(g, rect) || joined(g, term.frameGeometry)) continue;
        var x = Math.floor(Math.max(g.x, rect.x) - rect.x), y = Math.floor(Math.max(g.y, rect.y) - rect.y);
        var r = Math.ceil(Math.min(g.x + g.width, rect.x + rect.width) - rect.x);
        var b = Math.ceil(Math.min(g.y + g.height, rect.y + rect.height) - rect.y);
        out.push([x, y, r - x, b - y].join(","));
    }
    return out.join(";");
}

// r minus g jako nejvýš 4 obdélníky (pruh nad, pod, vlevo, vpravo); úzké zbytky zahodí
function subtract(r, g, out) {
    if (!intersects(r, g)) { out.push(r); return; }
    var top = Math.max(r.y, g.y), bottom = Math.min(r.y + r.height, g.y + g.height);
    var parts = [{x: r.x, y: r.y, width: r.width, height: top - r.y},
                 {x: r.x, y: bottom, width: r.width, height: r.y + r.height - bottom},
                 {x: r.x, y: top, width: g.x - r.x, height: bottom - top},
                 {x: g.x + g.width, y: top, width: r.x + r.width - g.x - g.width, height: bottom - top}];
    for (var i = 0; i < parts.length; i++)
        if (parts[i].width >= SLIVER && parts[i].height >= SLIVER) out.push(parts[i]);
}

function move(w, x, y) {
    var g = w.frameGeometry;
    if (Math.abs(g.x - x) < 0.5 && Math.abs(g.y - y) < 0.5) return;
    w.frameGeometry = {x: x, y: y, width: g.width, height: g.height};
}

var placed = {};        // číslo postavičky → {x, y, width, height, win} z posledního průchodu
var barTerms = {};      // pid terminálu → má okno titulku (změna jeho titulku = nový průchod)
var barSpan = {};       // pid terminálu → {x, width} okna titulku z minulého průchodu (mez procházky)

function put(w, info, x, y) {
    move(w, x, y);
    var g = w.frameGeometry;
    placed[info.num] = {x: x, y: y, width: g.width, height: g.height, win: w};
}

function layout() {
    placed = {};
    var perTerm = {};
    var rows = {};      // obrazovka + roh → postavičky v řadě
    var keys = [];
    var hid = {};       // id terminálu → úplně zakrytý (počítá se jednou za průchod)
    var order = null;
    var ws = workspace.windowList();
    var bars = [];      // okna titulku [okno, info]
    var barOf = {};     // pid terminálu → okno titulku {x, width} (pro mez procházky)
    var rest = {};      // id terminálu → postavičky na titulku v klidové poloze (bez procházky)
    barTerms = {};
    for (var t = 0; t < ws.length; t++) {
        var ti = parseTitulek(ws[t]);
        if (!ti) continue;
        bars.push([ws[t], ti]);
        barTerms[ti.term] = true;
        if (barOf[ti.term] === undefined)
            barOf[ti.term] = barSpan[ti.term] || {width: ti.tw !== undefined ? ti.tw
                                                          : ti.width || ws[t].frameGeometry.width};
    }
    barSpan = {};
    for (var i = 0; i < ws.length; i++) {
        var f = ws[i];
        var info = parse(f);
        if (!info) continue;
        var term = terminalOf(info.term);
        if (term && clicks[id(f)] !== undefined && clicks[id(f)] !== info.clicks) {
            if (term.minimized) term.minimized = false;
            if (!onCurrentDesktop(term) && term.desktops.length) workspace.currentDesktop = term.desktops[0];
            workspace.activeWindow = term;
        }
        clicks[id(f)] = info.clicks;

        var g = f.frameGeometry;
        var hidden = !term || !shown(term);
        if (!hidden && info.cover === "navrchu") {
            if (hid[id(term)] === undefined) hid[id(term)] = buried(term, order || (order = workspace.stackingOrder));
            hidden = hid[id(term)];
        }
        if (!hidden) {
            var k = perTerm[id(term)] || 0;
            perTerm[id(term)] = k + 1;
            var area = workspace.clientArea(KWin.MaximizeArea, term);
            var c = term.clientGeometry;
            var x = info.left ? c.x + info.offset + k * (g.width + info.gap)
                              : c.x + c.width - info.offset - (k + 1) * (g.width + info.gap);
            var lim = walkLimit(term, c, x, g.width, info.left, hasBar(term) ? barOf[info.term] : undefined,
                                info.gap);
            report("meze", info.num, lim);
            var x0 = x;
            x += (info.left ? 1 : -1) * Math.min(info.walk, lim);
            var y = Math.max(area.y, c.y - g.height + 2);
            var rect = {x: x, y: y, width: g.width, height: g.height};
            if (info.cover === "navrchu" || !covered(term, rect)) {
                (rest[id(term)] = rest[id(term)] || []).push({x: x0, width: g.width, info: info});
                report("orez", info.num, info.cover === "navrchu"
                       ? occluded(term, rect, order || (order = workspace.stackingOrder)) : "");
                f.onAllDesktops = true;
                put(f, info, x, y);
                continue;
            }
        }
        report("orez", info.num, "");      // v rohu nebo schovaná: nic neořezávat
        // sem dojde zakrytá (schovat, rada), schovaný či úplně zakrytý terminál (navrchu)
        // nebo žádný terminál
        var inRow = info.state === "waiting" || !term || (info.cover === "rada" && !hidden);
        if (!inRow) {
            put(f, info, HIDDEN, HIDDEN);
            continue;
        }
        var corner = info.cover === "rada" ? info.corner : (info.left ? "vlevo" : "vpravo") + "-dole";
        var screen = term && shown(term) ? workspace.clientArea(KWin.MaximizeArea, term)
                                     : workspace.clientArea(KWin.MaximizeArea, workspace.activeScreen,
                                                            workspace.currentDesktop);
        var key = [screen.x, screen.y, screen.width, screen.height, corner].join(",");
        if (!rows[key]) { rows[key] = {area: screen, corner: corner, items: []}; keys.push(key); }
        rows[key].items.push([f, info]);
    }
    for (var r = 0; r < keys.length; r++)
        row(rows[keys[r]]);
    for (var b = 0; b < ws.length; b++) {
        var bi = parseBubble(ws[b]);
        if (bi) bubble(ws[b], bi);
    }
    if (!bars.length) return;
    order = order || workspace.stackingOrder;
    for (var n = 0; n < bars.length; n++)
        titleBar(bars[n][0], bars[n][1], rest, hid, order);
    lowerBars(order);
}

// Terminál má titulkovou lištu (dost vysoký rámeček nad obsahem okna)?
function hasBar(term) {
    return term.clientGeometry.y - term.frameGeometry.y >= BAR_MIN;
}

// Okno titulku: vycentrovat na lištu terminálu, ohlásit lištu a volné místo, ořez; jinak schovat.
function titleBar(w, ti, rest, hid, order) {
    var term = terminalOf(ti.term);
    var caption = term ? String(term.caption || "") : "";
    if (term && shown(term) && hasBar(term)) {
        if (hid[id(term)] === undefined) hid[id(term)] = buried(term, order);
        if (!hid[id(term)]) {
            var f = term.frameGeometry, g = w.frameGeometry;
            var h = term.clientGeometry.y - f.y, mid = f.x + f.width / 2;
            var rs = rest[id(term)] || [];
            // Odsazení (místo pro tlačítka okna) jen na straně postavičky; na druhé straně
            // (jen ikona okna) stačí mnohem méně, ať titulku zbyde víc místa (hlavně úzká dlaždice).
            var off = rs.length ? rs[0].info.offset : RIGHT;
            var petLeft = rs.length ? rs[0].info.left : false;
            var lo = f.x + (petLeft ? off : IKONA_PAD), hi = f.x + f.width - (petLeft ? IKONA_PAD : off);
            for (var i = 0; i < rs.length; i++) {
                if (rs[i].info.left) lo = Math.max(lo, rs[i].x + rs[i].width + rs[i].info.gap);
                else hi = Math.min(hi, rs[i].x - rs[i].info.gap);
            }
            var free = Math.max(0, Math.floor(hi - lo));
            var a = workspace.activeWindow;
            // od = začátek volného místa, k1–k2 = kde může být text KWinu (mezi ikonou a tlačítky
            // okna), vše od levého kraje rámečku
            var k1 = petLeft ? off : IKONA_PAD, k2 = f.width - (petLeft ? IKONA_PAD : off);
            report("lista", ti.num, [f.x, f.y, f.width, h, free, a && id(a) === id(term) ? 1 : 0,
                                     Math.floor(lo - f.x), k1, k2].join(",") + "|" + caption);
            var bw = ti.width || g.width;       // šířka, kterou okno chce (velikost se mění se zpožděním)
            var x, span;
            if (ti.dx !== undefined) {          // polohu spočítal daemon z hlášení lišty
                x = Math.round(f.x + ti.dx);
                span = {x: x + ti.tx, width: ti.tw === undefined ? bw : ti.tw};
            } else {
                x = Math.round(Math.max(lo, Math.min(mid - bw / 2, hi - bw)));     // na střed, jinak do volna
                span = {x: x, width: bw};
            }
            var rect = {x: x, y: f.y + (h - g.height) / 2, width: bw, height: g.height};
            if (barSpan[ti.term] === undefined) barSpan[ti.term] = span;
            report("orez", ti.num, occluded(term, rect, order));
            w.onAllDesktops = true;
            move(w, rect.x, rect.y);
            return;
        }
    }
    report("lista", ti.num, "0,0,0,0,0,0|" + caption);
    report("orez", ti.num, "");
    move(w, HIDDEN, HIDDEN);
}

// Postavičky a bubliny pod oknem titulku (nově přidané okno titulku je navrchu vrstvy) zvednout.
function lowerBars(order) {
    if (typeof workspace.raiseWindow !== "function") return;
    var top = -1;
    for (var i = 0; i < order.length; i++)
        if (parseTitulek(order[i])) top = i;
    for (var j = 0; j < top; j++)
        if (parse(order[j]) || parseBubble(order[j])) workspace.raiseWindow(order[j]);
}

// Jak daleko dovnitř titulku smí postavička na procházce (px od klidového místa x):
// k odhadnutému textu titulku (vycentrovaný, TEXT_CHAR px na znak) nejblíž na TEXT_PAD,
// bez textu ke druhému kraji okna. Terminál s oknem titulku (bar = {x, width} z minulého průchodu,
// bez x vycentrované na rámeček): k oknu titulku nejblíž na mezeru gap. Okno titulku šířky ≤ 1
// nic nekreslí (je vidět původní text lišty): odhad podle textu jako bez něj.
function walkLimit(term, c, x, width, left, bar, gap) {
    var n = String(term.caption || "").length;
    var tw = n ? Math.min(c.width, n * TEXT_CHAR + 2 * TEXT_PAD) : 0;
    var mid = c.x + c.width / 2;
    if (bar !== undefined && bar.width > 1) {
        var f = term.frameGeometry;
        n = 1;
        tw = bar.width + 2 * (gap || 0);
        mid = bar.x !== undefined ? bar.x + bar.width / 2 : f.x + f.width / 2;
    }
    var lim = left ? (n ? mid - tw / 2 : c.x + c.width) - (x + width)
                   : x - (n ? mid + tw / 2 : c.x);
    return Math.max(0, Math.floor(lim));
}

function bubble(w, bi) {
    var at = placed[bi.num];
    if (!at || at.x <= HIDDEN / 2) { move(w, HIDDEN, HIDDEN); return; }
    var g = w.frameGeometry;
    var a = workspace.clientArea(KWin.MaximizeArea, at.win);
    var left = bi.left;
    // u kraje obrazovky na druhou stranu postavičky, když se tam vejde (jinak zarovnat k okraji)
    if (left && at.x - g.width < a.x && at.x + at.width + g.width <= a.x + a.width) left = false;
    else if (!left && at.x + at.width + g.width > a.x + a.width && at.x - g.width >= a.x) left = true;
    report("strana", bi.num, left ? "vlevo" : "vpravo");
    var x = left ? at.x - g.width : at.x + at.width;
    var y = at.y + at.height - g.height;
    x = Math.max(a.x, Math.min(x, a.x + a.width - g.width));
    y = Math.max(a.y, Math.min(y, a.y + a.height - g.height));
    w.onAllDesktops = true;
    move(w, x, y);
}

function row(rw) {
    // řada od rohu podél vodorovného okraje pracovní plochy (bez panelů)
    var a = rw.area, left = rw.corner.indexOf("vlevo") === 0, top = rw.corner.indexOf("nahore") > 0;
    var n = 0;
    for (var j = 0; j < rw.items.length; j++) {
        var w = rw.items[j][0], ci = rw.items[j][1], g = w.frameGeometry;
        w.onAllDesktops = true;
        put(w, ci, left ? a.x + ci.pad + n : a.x + a.width - ci.pad - n - g.width,
            top ? a.y + ci.pad : a.y + a.height - g.height - ci.pad);
        n += g.width + ci.gap;
    }
}

var known = {};         // id → okna, o kterých skript ví (watch)
var born = {};          // id → kdy přibylo (windowAdded), ms
var lastActive = null;  // poslední aktivní okno, které není postavička ani bublina

function watch(w) {
    known[id(w)] = true;
    if (w.resourceClass === "familiar") w.captionChanged.connect(layout);
    else {
        w.frameGeometryChanged.connect(layout);
        if (w.normalWindow && w.captionChanged)         // text lišty pro okno titulku (jen terminály s ním)
            w.captionChanged.connect(function () { if (barTerms[w.pid]) layout(); });
    }
}

function ours(w) {
    return !!w && !!(parse(w) || parseBubble(w) || parseTitulek(w));
}

// Nové okno postavičky či bubliny KWin aktivuje (Qt na Waylandu WindowDoesNotAcceptFocus
// kompozitoru nepředá), terminál by ztratil fokus: vrátí se oknu aktivnímu předtím. Až po
// návratu do smyčky událostí (ne uvnitř aktivace) a jen pokud je aktivní pořád naše okno.
// Klik na existující postavičku nechá být (terminál aktivuje layout podle počtu kliků).
var refocus = new QTimer();
refocus.singleShot = true;
refocus.interval = 0;
refocus.timeout.connect(function () {
    if (lastActive && ours(workspace.activeWindow)) workspace.activeWindow = lastActive;
});

function activated(w) {
    if (w && !ours(w)) lastActive = w;
    else if (w && (!known[id(w)] || Date.now() - born[id(w)] < FRESH))
        refocus.start();        // KWin ho aktivuje před windowAdded, nebo hned po něm
    layout();
}

workspace.windowList().forEach(watch);
workspace.windowAdded.connect(function (w) {
    watch(w);
    born[id(w)] = Date.now();
    var a = workspace.activeWindow;
    if (ours(w) && a && id(a) === id(w)) refocus.start();
    layout();
});
workspace.windowRemoved.connect(function (w) {
    delete known[id(w)];
    delete born[id(w)];
    if (lastActive && id(lastActive) === id(w)) lastActive = null;
    layout();
});
workspace.windowActivated.connect(activated);
workspace.currentDesktopChanged.connect(layout);
if (workspace.currentActivityChanged) workspace.currentActivityChanged.connect(layout);

var timer = new QTimer();   // pojistka pro změny bez signálu (minimalizace, plochy)
timer.interval = 250;
timer.timeout.connect(layout);
timer.start();
lastActive = ours(workspace.activeWindow) ? null : workspace.activeWindow;
layout();
