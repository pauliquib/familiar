# Ovládání a chování postavičky

[← README](../README.md)

## Myš a nabídka

| Kde | Co |
| --- | --- |
| Levý klik na postavičku (perch) | přepne na její terminál a šťouchne do ní (volba `[mys] klik`) |
| Prostřední tlačítko na postavičce | šťouchnutí |
| Klik / tažení / dvojklik (dock) | šťouchnutí / přesun okna / panel nálady |
| Rychlé klikání, hlazení, najetí myší | zamotá se a chvíli se zlobí / srdíčko / zbystří |
| Pravé tlačítko na postavičce | nabídka té postavičky |
| Ikona v liště, pravé tlačítko | stejná nabídka pro všechny postavičky |
| Ikona v liště, levý klik | panel nálady první postavičky |

Když jiné okno zakryje titulek terminálu, postavička na něm ve výchozím nastavení (`navrchu`)
zůstane, ale to okno ji zakryje stejně jako terminál: zakrytá část postavičky se nekreslí a klik
do ní jde do okna nad ní. Okno přichycené k terminálu (třeba dlaždice těsně nad ním, dotýká se ho
jen hranou) postavičku nezakryje ani aktivní; zakryje ji, až když do terminálu zajede nebo se od něj
oddálí. Volba `[okno] zakryti` to mění: `schovat` ji schová (čekající si sedne do rohu),
`rada` ji posadí do řady v rohu obrazovky podle `rada_roh` (výchozí vpravo dole, nad panelem)
a po odkrytí titulku se vrátí. U minimalizovaného terminálu nebo terminálu na jiné ploše či
aktivitě se postavička schová vždy. Když je okno terminálu zakryté úplně (není z něj vidět nic),
postavička se v režimu `navrchu` také schová (čekající si sedne do rohu); v režimu `rada` zůstává
i úplně zakrytá v řadě.

Nabídka: *Panel nálady…*, *Statistiky a úspěchy…*, *Ztlumit emoty*, *Uspat* (z lišty *Uspat všechny*, *Notifikace*, *Zvuky*, *Zvukový přehled*), *Režim
soustředění*, *Titulek* (viz [Titulky oken](titulky.md)), *Přepnout na dock/perch*, *Skin*, *Nastavení…*, *Ukončit familiara*.

- **Uloží se do `config.toml`:** emoty, soustředění, notifikace, zvuky (i profil zvukového přehledu), režim perch/dock a skin. Zapíše se jen
  změněný klíč, komentáře v souboru zůstanou. Když soubor neexistuje, vznikne až při první
  změně.
- **Neuloží se:** *Uspat*. Platí jen do ukončení daemonu. Probuzení jedné postavičky zruší
  *Uspat všechny* (ostatní spí dál).
- Když se config uložit nepodaří (rozbitý TOML), přepínač se vrátí a familiar to oznámí.

## Co postavička ukazuje

**Bublina s činností.** Při změně činnosti se u postavičky na pár sekund ukáže krátký text:
„čte hub.py“, „upravuje config.py“, „spouští pytest“, „hledá TODO“, „deleguje: Explore“,
„čeká na povolení: Bash“, „přemýšlí…“. V režimu perch sedí vedle postavičky na titulku
(u kraje obrazovky se přehodí na její druhou stranu), v docku pod ní (u spodního kraje obrazovky
nad ní; polohu okna docku ale Qt zná jen mimo Wayland). `[bublina] cinnost = "vzdy"` ji nechá viset celou dobu práce, `"nikdy"` ji
vypne. Do bubliny jde jen jméno souboru (bez cesty), vzor hledání a název programu.
V tichém režimu a při soustředění se texty neukazují.

**Měřič kontextu.** Baterka vedle postavičky ukazuje, kolik kontextu session je obsazené
(údaj z transcriptu). Zelená, od `prah − 20 %` žlutá, od `prah` (výchozí 80 %) červená a jednou
krátká bublina „kontext 85 %, brzy compact“. `zobrazit = "nad_prahem"` ukáže měřič jen
u skoro plného kontextu. Najetí myší ukáže přesné číslo.

**Pomocníci.** Za každý běžící subagent stojí vedle postavičky malá postavička téhož skinu
(nahrazuje drony). Přijde při startu subagenta, při konci odejde. Víc než `limit` se ukáže
jako „+N“. Najetí myší ukáže typ subagenta.

**Povolení z bubliny.** Se `[povoleni] zapnuto = true` a hookem `familiar install --povoleni`
se žádost o povolení ukáže v bublině u správné postavičky s tlačítky *Povolit*, *Zamítnout*
(a *Vždy*, když ho Claude Code nabízí). Dialog v terminálu zůstává a platí první odpověď.
Když odpovíš v terminálu, bublina zmizí s další událostí té session. Zapnutí bez hooku
ohlásí `familiar doctor` jako POZOR. Podrobnosti v [povoleni.md](povoleni.md).

**Procházky.** V klidu se postavička občas projde po titulku okna směrem dovnitř (k tlačítkům
okna nejde, do textu titulku nezajde; šířku textu odhaduje KWin skript podle délky titulku,
se zapnutým [titulkem okna](titulky.md) bere jeho skutečnou šířku),
zastaví se, otočí a vrátí. V docku chodí po své buňce. Měřič, pomocníci i bublina jdou s ní.
Když začne práce nebo čekání, zůstane stát, kde je, a domů dojde, až bude zase chvíli klid.
Skin s animací chůze (`walking` v `[activity]`) kráčí a podle směru se zrcadlí (`facing`),
ostatní se posouvají s poskakováním.

**Myš.** Klik šťouchne (poskočí), rychlé klikání ji zamotá a chvíli se zlobí, pomalé hlazení
myší tam a zpátky vykouzlí srdíčko, najetí myší ji zaujme. `[mys] klik` určuje levý klik
v perch: `oboji` (výchozí: přepne na terminál a šťouchne), `terminal` (jen přepne, šťouchá se
prostředním tlačítkem), `stouchnout` (šťouchne, na terminál přepne dvojklik). V soustředění
postavička na myš nereaguje a neprochází se, v tichém režimu reaguje bez emotů.

## Panel nálady, statistiky a ladění

**Panel nálady** ukazuje graf valence a aktivace za poslední hodinu, aktuální štítek
nálady, téma, činnost a posledních 8 událostí. Otázka „Sedí nálada?“ má tlačítko pro
každý štítek: kliknutím buď odhad potvrdíš, nebo vybereš ten správný. Každá odpověď se
uloží jako jeden řádek do `~/.local/state/familiar/opravy.jsonl`.

**Statistiky a úspěchy** (okno z nabídky): záložka *Dnes* (session, prompty, nástroje, chyby,
aktivní čas, nejčastější nástroje, nálada po hodinách), *Týden* (graf po dnech, součty), *Úspěchy*
(úroveň, XP do další, odznaky – zamčené s popisem, jak je získat) a *Doplňky*. Odemčený klobouk
(od úrovně 3 kšiltovka, pak slamák, cylindr, koruna, za úspěchy noční čepička a vavřín) postavička
nosí, když téma rozhovoru nemá vlastní (`[postup] doplnek_klobouk`, `klobouk_vzdy`); skiny bez
klobouků ho nekreslí. Odemčené emoty občas ukáže v klidu (`emoty_v_klidu`, `klid_emote_s`).
Nová úroveň: krátká oslava a bublina „Úroveň 5!“. Okno ukazuje jen čísla a názvy nástrojů;
`familiar statistiky [--json]` vypíše totéž ze souborů i bez daemonu.

**`familiar tune`** z oprav spočítá přesnost, matici záměn a stav brány fáze 1
(aspoň 50 záznamů a přesnost aspoň 70 %). Od 20 záznamů (z toho aspoň 5 oprav) navrhne
posun prahů `[nalada.prahy]`. Sám nic nezapisuje, návrh vypíše jako TOML. Váhy signálů
se z oprav určit nedají, ladí se jen prahy.

## Příkazy

| Příkaz | Co dělá |
| --- | --- |
| `familiar start` | spustí daemon na pozadí |
| `familiar run [--mode auto\|perch\|dock]` | spustí daemon v popředí |
| `familiar stop` | ukončí běžící daemon |
| `familiar doctor` | zkontroluje instalaci, daemon, backend oken (KWin, X11, GNOME), config, skin, log, lištu a dobu emitteru |
| `familiar install [--autostart] [--gnome-rozsireni] [--dry-run]` | hooky, pravidlo KWinu (KDE), rozšíření GNOME Shellu, spouštěč, převod configu (idempotentní) |
| `familiar uninstall [--dry-run]` | vrátí, co udělal `install` |
| `familiar upgrade` | přeinstaluje z repozitáře, odkud byl nainstalován |
| `familiar config --init\|--check\|--show\|--path` | konfigurace |
| `familiar nastaveni` | dialog nastavení |
| `familiar editor [id]` | editor familiárů a jejich animací (záložka nastavení) |
| `familiar titulky [--styl ID]` | editor stylů titulků oken |
| `familiar titulek ["text"] [--styl ID] [--sablona S] [--zpet] [--ukaz] [--pid PID]` | titulek jednoho okna (přepis pro proces claude) |
| `familiar skins` | dostupné skiny |
| `familiar skin-import SOUBOR` | skin z Aseprite, viz [Import z Aseprite](skiny.md#import-z-aseprite) |
| `familiar statistiky [--json]` | dnešek, týden, úroveň a úspěchy z uložených souborů |
| `familiar zvuky [--prehraj DRUH…] [--vse] [--sada S] [--hlas N]` | zvuky upozornění a zvukového přehledu: seznam a zkouška |
| `familiar tune [--soubor F] [--config F]` | přesnost nálady z oprav a návrh prahů |
| `familiar demo ID [--speed N] [--gap S]` | přehraje nahrávku v okně (dock) |
| `familiar replay [-t] [ID…]` | souhrn nahrávek bez okna |
| `familiar --version` | verze |

`familiar-emit claude-code` je příkaz pro hooky, ručně se nespouští.
