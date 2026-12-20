# Nastavení

[← README](../README.md)

Soubor `~/.config/familiar/config.toml`. Když neexistuje, platí výchozí hodnoty. Běžící
daemon změny použije do 1 s bez restartu. Výjimkou je `okno.terminaly`: změna platí jen
pro nové postavičky.

```sh
familiar config --init       # komentovaný soubor s výchozími hodnotami (--force přepíše, se zálohou)
familiar config --check      # kontrola; exit 1 při chybě
familiar config --show       # efektivní hodnoty
familiar config --path       # cesta k souboru
familiar nastaveni           # dialog nastavení (to samé jako Nastavení… v nabídce)
familiar editor [id]         # dialog nastavení na záložce Editor familiárů
```

Dialog má nahoře přepínač *Jednoduché* / *Pokročilé*. Jednoduchý režim (výchozí) ukazuje
jen běžné volby: kde postavička sedí, skin, tichý režim a soustředění, velikost, stranu,
chování při zakrytí titulku a zapnutí vrstev. Pokročilý ukazuje všechno. Zvolený režim se
pamatuje v klíči `nastaveni`.

Když má klíč chybnou hodnotu, použije se pro něj výchozí. Rozbitý TOML znamená, že
platí výchozí hodnoty pro celý soubor. Neznámé klíče vyvolají jen varování.

| Sekce | Obsah |
| --- | --- |
| (nahoře) | `verze` (neměnit), `rezim` (auto/perch/dock), `skin`, `tichy`, `soustredeni`, `nastaveni` (jednoduche/pokrocile: režim dialogu nastavení) |
| `[okno]` | měřítko pixelů v docku a na okně, strana a odsazení na titulku, mezery, perioda snímků, názvy procesů terminálů, `backend` oken (viz [Prostředí](instalace.md#prostředí)) |
| `[zobrazit]` | zapnutí vrstev: nálada, klobouky, emoty, drony subagentů; `drony_max` (nejvýš dronů, další jako „+N“) |
| `[vzhled]` | moderní vzhled postavičky: `styl` (moderni/pixel: bublina, měřič kontextu a štítek „+N“), `skalovani` (ostre/pixel), `stin`, `prechody` (příchod a odchod); viz odstavec pod tabulkou |
| `[klid]` | jak dlouho visí emote, rozestup emotů, délka fronty |
| `[postavicka]` | ustálení stavu, odchod po konci session, usnutí |
| `[nalada]` | časové konstanty a základ nálady, hystereze, detekce opakování a únavy; podsekce `impulsy`, `prahy`, `unava`, `slova` (regexy) |
| `[temata]` | vyprchání bodů, práh zobrazení; podsekce `klobouky`, `slova`, `nastroje`, `[[temata.prikazy]]` |
| `[upozorneni]` | notifikace a zvuky (sada, hlasitost), druhy (`konec` = doběhlo všechno včetně subagentů a úloh na pozadí a agent čeká na tebe; notifikace zůstane, dokud neodpovíš), jen při neaktivním terminálu, prodleva čekání, délka kola, noční klid, limity, `nalehave_kriticke` (obchází Nerušit, výchozí ne), `vlastni` zvuky |
| `[zvuky]` | [zvukový přehled](zvuky.md): `profil` (ticho/dulezite/prehled/vse), `hlasitost_prubehu` (% hlavní), `hlas_okna`, `i_aktivni`, `druhy`, `hustota` (zvuků za 10 s), `klid_nastroju_s`, připomínky čekání `pripominka_s` a `pripominka_max`, `tep_s`, `vlastni` zvuky |
| `[statistiky]` | denní statistiky: zapnutí, retence ve dnech, interval ukládání |
| `[postup]` | úrovně a úspěchy: zapnutí, oznamování nových úspěchů, interval ukládání; odemčené doplňky `doplnek_klobouk` ("" žádný, "auto", id), `klobouk_vzdy`, `emoty_v_klidu`, `klid_emote_s` |
| `[agenti]` | postavičky pro Gemini CLI a Codex (vypnutý agent = jeho události se ignorují) |
| `[bublina]` | bublina s činností: `cinnost` (zmena/vzdy/nikdy), `doba_s` |
| `[kontext]` | měřič kontextu: `zobrazit` (vzdy/nad_prahem/nikdy), `prah` (%), `varovat` |
| `[pomocnici]` | pomocníci za subagenty: `zapnuto`, `limit` |
| `[povoleni]` | povolení z bubliny: `zapnuto` (výchozí false), `timeout_s`, `timeout_agent_s` |
| `[prochazky]` | procházky: `zapnuto`, `interval_s` (průměrná pauza), `rychlost` (px/s), `dosah` (px) |
| `[mys]` | reakce na myš: `zapnuto`, `klik` (oboji/terminal/stouchnout), `hlazeni`, `najeti` |
| `[titulek]` | titulky oken: `zapnuto` (výchozí false), `styl`, `sablona`, `repo_jmeno`, `prepsat`, `animace`, `snimek_ms`, `max_sirka` (viz [Titulky oken](titulky.md)) |

Vzhled postavičky (`[vzhled]`) je výchozí moderní: zaoblená bublina a měřič, pilulka „+N“, vyhlazené hrany při necelém měřítku (`skalovani = "ostre"`: sprite se nejdřív zvětší celočíselně a pak plynule zmenší, takže pixely jsou stejně velké), měkký stín pod postavičkou a krátké prolnutí při příchodu a odchodu. Původní pixelový vzhled vrátí `styl = "pixel"`, `skalovani = "pixel"`, `stin = false` a `prechody = false`. Stín nevyjde z okna postavičky (okno se kvůli němu nezvětšuje), takže u postav, které stojí až u dolního okraje, je vidět hlavně po stranách a mezi nohama.

- **Tichý režim** (`tichy = true`): nad hlavou se neukazují emoty a za běžícími subagenty
  nelétají drony.
- **Soustředění** (`soustredeni = true`): tichý režim, a navíc postavička stojí na prvním
  snímku klidové animace. Pohne se, jen když čeká na tebe (povolení nebo otázka). Barvy
  nálady a klobouk zůstanou.

Chování jednotlivých vrstev (bublina, měřič kontextu, pomocníci, procházky, myš) popisuje
[ovládání](ovladani.md#co-postavička-ukazuje), povolení z bubliny [povoleni.md](povoleni.md).
