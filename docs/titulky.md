# Titulky oken (vrstva „titulek“)

Familiar umí přepsat nadpis okna terminálu, ve kterém běží `claude`: lépe ho formulovat
(název repa, složka, větev, téma) a nakreslit ho vlastním stylem (plamenné písmo, přechody,
neon, pixelové písmo, animace podle toho, co agent právě dělá).

Skutečný titulek okna kreslí správce oken jako obyčejný text, styl do něj dostat nejde.
Proto má titulek dvě nezávislé části:

1. **Text**: co v nadpisu stojí. Skládá se ze šablony a kontextu (repo, složka, větev,
   téma, které Claude Code píše do titulku, stav agenta).
2. **Překryv**: průhledné okno familiara (`familiar-titulek|…`), které perch.js posadí na
   titulkovou lištu terminálu nad původní text. Myš jím prochází (klik, tažení i dvojklik
   jdou do lišty). Kreslí stylizovaný text a pozadí, které původní text zakryje.

Volitelně (`[titulek] prepsat = true`) familiar zapíše text i do skutečného titulku
(OSC 2 do tty procesu claude), takže ho uvidí i lišta úloh a přepínač oken (viz
[Zápis do skutečného titulku](#zápis-do-skutečného-titulku-prepsat)). Bez zapnutého překryvu
se nezapisuje nic.

## Rychlý začátek

Funguje jen v režimu perch, ve výchozím stavu je vypnutý. Ve Windows Terminalu se kreslí do volného
místa lišty mezi záložkami a postavičkou; text záložky nemění, a když je záložek moc, zkrátí se nebo zmizí.

![Titulek okna ve stylech glitch, neon, plamen a matrix, vedle Skejťák](obrazky/titulky.png)

- **Zapnutí:** nabídka postavičky *Titulek → Překryv titulku*, dialog nastavení (záložka Zobrazit,
  rámeček *Titulek okna*), nebo `[titulek] zapnuto = true`. Platí hned.
- **Styly:** `familiar titulky` (nebo *Titulek → Editor titulků…*) otevře editor stylů s živým
  náhledem lišty: písmo, výplň, obrys, záře, pozadí, animace, reakce na stav a náladu a šablona
  textu. Vlastní styly leží v `~/.config/familiar/titulky/`.
- **Jedno okno:** *Titulek → Styl pro toto okno*, *Vlastní text…*, *Vlastní šablona…*,
  *Zpět na výchozí*, nebo z terminálu (i jako `! familiar titulek …` přímo v Claude Code):

  ```sh
  familiar titulek "Anténa F3.8"        # pevný text tohoto okna
  familiar titulek --styl plamen        # styl jen pro toto okno
  familiar titulek --sablona "{repo} · {vetev}"
  familiar titulek --ukaz               # co platí; --zpet = zpět na výchozí, --pid PID jiný proces
  ```
- **Skutečný titulek** (`[titulek] prepsat = true`): text jde i do titulku okna (OSC 2 do terminálu),
  takže ho uvidí lišta úloh a přepínač oken. Claude Code titulek sám přepisuje; familiar si jeho
  téma pamatuje a svůj text vrátí nejvýš jednou za sekundu. Přetahování vypne
  `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1` v `env` v `~/.claude/settings.json` (familiar ho sám
  nezapisuje); `{tema}` pak zůstane prázdné, téma od familiara dává `{tema_familiar}`.

Vestavěné styly: nativní jako lišta KDE, sklo, aurora, minimal, terminal, neon, glitch, plamen, duha,
zlato, pixelové písmo, matrix a LED panel.

## Moduly

| Modul | Qt | Co dělá |
| --- | --- | --- |
| `familiar/titulek.py` | ne | kontext (git, složka, téma z titulku CC), šablony, model stylu (výchozí, předvolby, validace, načtení/uložení), reakce na stav, přepisy pro jednotlivá okna |
| `familiar/titulek_kresba.py` | ano (QtGui) | kreslení stylu do QPainteru v čase `t`: výplně, obrys, záře, pozadí, animace; žádná okna |
| `familiar/titulek_editor.py` | ano | samostatný editor stylů s živým náhledem (`familiar titulky`) |
| `familiar/titulek_okno.py` | ano | okno překryvu `Okno` a jeho správa v perch `Titulky` (text každý snímek, velikost, zápis do skutečného titulku), volá ho `dock.Perches` |
| `familiar/perch.js` (+ rozmisteni.py, okna.py, extras/gnome-shell, `dock.PerchZpravy.lista`) | – | umístění okna na lištu terminálu, hlášení lišty, jejího textu a volného místa |

## Model stylu

Styl je slovník (TOML tabulka). Klíče česky bez diakritiky. Chybějící klíč = výchozí
hodnota z `titulek.STYL_VYCHOZI`. Barvy jsou řetězce `#rrggbb` nebo `#rrggbbaa`, nebo
`"lista"` = barva textu titulkové lišty z motivu KDE (`kdeglobals [WM] activeForeground` /
`inactiveForeground`), takže styl sedí i ke světlému motivu.

```toml
id = "plamen"                 # [a-z0-9_-]+, jméno souboru uživatelského stylu (soubor rozhoduje)
nazev = "Plamen"              # zobrazované jméno
ikona = ""                    # znak před textem bez reakce (nejvýš 4 znaky); reakce ho přepíšou

[pismo]
rodina = ""                   # "" = písmo titulku z KDE (kdeglobals [WM] activeFont), jinak jméno rodiny
pixel = false                 # vestavěné pixelové písmo 5×7 (ladí se sprity), rodina se pak ignoruje
velikost = 0.0                # pt; 0 = podle výšky lišty
tucne = false
kurziva = false
rozestup = 0.0                # px mezi písmeny navíc (i záporné)
vaha = 0                      # 0–900; 0 = podle tucne (700), jinak váha písma lišty
verzalky = false

[vypln]
druh = "barva"                # barva | prechod | duha | plamen | kov | neon | vzor
barvy = ["#fcfcfc"]           # 1–8 barev (přechod, duha, kov, vzor jimi barví)
smer = 90.0                   # úhel přechodu, stupně 0–360 (90 = shora dolů)
pruhlednost = 1.0             # 0–1

[obrys]
sirka = 0.0                   # px, 0 = bez obrysu
barva = "#000000"

[zare]                        # záře / stín pod textem
druh = "zadna"                # zadna | stin | zare | rozestup
barva = "#000000"
polomer = 4.0                 # px rozmazání (rozestup: 0 = ostré kopie)
posun = [1.0, 1.0]            # px (stín; rozestup: vektor ±posun)
sila = 0.8                    # 0–1

[pozadi]
druh = "lista"                # lista (barva titulku z KDE, aktivní/neaktivní) | zadne | barva | prechod | plamen | pilulka | sklo
barvy = ["#0d082f"]           # pro barva / prechod / pilulka
zaobleni = 6.0                # px rohů (pilulka, barva)
okraj = 10.0                  # px vodorovně kolem textu
pres_celou = false            # true = pozadí přes celou šířku lišty (mimo postavičky a tlačítka), jinak jen kolem textu

[animace]
druh = "zadna"                # zadna | trpyt | vlna | pulz | psani | glitch | plamen | duha | posun | tok | prosvit | dech
rychlost = 1.0                # násobek (0,1–5)
jen_aktivni = false           # animovat jen nad aktivním oknem
pixelovat = 0                 # 0 = ne, jinak kreslit v N× menším rozlišení a zvětšit bez vyhlazení

[cleneni]                     # typografická hierarchie: první úsek hlavní, další vedlejší, oddělovače tlumené
zapnuto = false               # oddělovače: „›“ „·“ „—“ „–“ „|“ „•“ „»“ „→“ „/“ (jen s mezerou z obou stran)
hlavni_vaha = 600             # 0–900, 0 = beze změny
hlavni_barva = ""             # "" = výplň stylu, jinak barva jen pro hlavní úsek (akcent, lista, #rrggbb)
vedlejsi_pruhlednost = 0.72   # 0–1 krytí vedlejších úseků
oddelovac_pruhlednost = 0.4   # 0–1 krytí oddělovačů

[indikator]                   # vektorová ikona stavu vedle textu (kreslí se cestami, ostře)
druh = "zadny"                # zadny | tecka | krouzek | tecky | fajfka | krizek | mesic | vykricnik | sipka
barva = ""                    # "" = první barva výplně; #rrggbb, lista, akcent
pulz = false                  # u tečky: rozbíhající se a mizející kroužek („živý“ stav)
strana = "vlevo"              # vlevo | vpravo
# bez indikátoru (druh zadny) se do titulku posílá znaková ikona (klíč ikona), s indikátorem ji nahrazuje

# reakce na stav agenta: přepíšou části stylu, dokud stav trvá
# stavy: idle listening thinking working waiting success error sleeping (familiar/fsm.py)
# nálady: klid radost zvedavost frustrace zmatek unava (familiar/mood.py)
[reakce.waiting]
animace = { druh = "pulz", rychlost = 1.5 }
vypln = { barvy = ["#ffd166"] }
ikona = "!"                   # znak před textem; "" = žádný
[reakce.error]
animace = { druh = "glitch" }
[reakce.nalada.frustrace]
vypln = { barvy = ["#c8503f", "#7a1f1f"] }
```

Reakce se skládají v pořadí: základní styl → `reakce.nalada.<nálada>` → `reakce.<stav>`.
Každá reakce je částečný styl (jen tabulky `pismo`, `vypln`, `obrys`, `zare`, `pozadi`,
`animace`) plus `ikona`. Slučuje se do hloubky (`titulek.slouc`), seznamy (barvy) se nahrazují.
Stav je zobrazený stav postavičky (`Familiar.title_state`, uspaná = `sleeping`), nálada
zobrazená nálada (`Familiar.mood_shown`); obojí vrací `titulek.stav_a_nalada(fam)`.

Validace (`validuj_styl`) je tolerantní: špatná hodnota dostane výchozí (v reakci se zahodí)
a vrátí se text chyby, neznámé klíče, stavy a nálady se zahodí s chybou. Barvy jen `#rrggbb`
nebo `#rrggbbaa` (převedou se na malá písmena), 1–8 barev v seznamu. Rozsahy čísel:

| Klíč | Rozsah | Klíč | Rozsah |
| --- | --- | --- | --- |
| `pismo.velikost` | 0–96 | `pismo.rozestup` | −10–40 |
| `vypln.smer` | 0–360 | `vypln.pruhlednost` | 0–1 |
| `obrys.sirka` | 0–10 | `zare.polomer` | 0–40 |
| `zare.posun` | −20–20 (oba) | `zare.sila` | 0–1 |
| `pozadi.zaobleni` | 0–100 | `pozadi.okraj` | 0–200 |
| `animace.rychlost` | 0,1–5 | `animace.pixelovat` | 0–8 (celé) |
| `pismo.vaha` | 0–900 (celé) | `cleneni.hlavni_vaha` | 0–900 (celé) |
| `cleneni.vedlejsi_pruhlednost` | 0–1 | `cleneni.oddelovac_pruhlednost` | 0–1 |

Barvy přijímají i `"akcent"` (zvýrazňovací barva z motivu KDE: `kdeglobals [General] AccentColor`,
jinak `[Colors:Selection] BackgroundNormal`, jinak paleta, jinak `#3daee9`). Prázdná `""` je povolená
jen u `cleneni.hlavni_barva` a `indikator.barva`.

Vestavěné předvolby (`titulek.PREDVOLBY`, id; všechny reagují na stavy: čekání pulzuje a má
„!“, chyba glitch a červená, přemýšlení jemný třpyt a „…“, práce živější animace, spánek
utlumený, úspěch krátký efekt):

| id | Vzhled |
| --- | --- |
| `nativni` | text a pozadí z motivu lišty, hierarchie názvu a podsložky, indikátor barvou akcentu; bez záře a obrysu (výchozí) |
| `sklo` | totéž v kapsli z matného skla (průsvitný tón podle jasu lišty, slabý světlý přechod nahoře) |
| `aurora` | přechod fialová → modrá → tyrkysová → růžová, pomalu plyne (při práci rychleji), váha 600, jemná záře |
| `minimal` | verzálky s roztažením, menší a tlumené, šedá tečka |
| `terminal` | neproporcionální písmo, `❯` (vektorová šipka `sipka`) jako prompt, hlavní úsek barvou akcentu (jako Starship), text z lišty |
| `neon` | zářivka v tmavé pilulce, pomalu dýchá; barva podle nálady, stavy ji přebijí |
| `glitch` | čisté písmo váhy 600 barvou lišty, stálý rozestup červená vlevo / azurová vpravo (`zare.druh = "rozestup"`, 0,75 px, krytí 0,5); záchvaty glitche jen občas a krátce, při chybě rozestup 1,2 px a krytí 0,7 |
| `plamen` | plamenné písmo s ohnivou září, plameny šlehají tím rychleji, čím víc agent pracuje (bez obrysu) |
| `duha` | měkký pastelový přechod, který plyne podél textu; bez obrysu |
| `zlato` | leštěné zlato (kov) s odleskem, který občas přejede po textu; bez černého obrysu |
| `pixel` | vestavěné pixelové písmo jako sprity postaviček; při práci poskakuje vlna (ASCII ikony) |
| `matrix` | zelený terminál přes celou lištu, text se vypisuje |
| `led` | LED panel: svítící body pixelovým písmem verzálkami přímo na liště (bez vlastního pozadí), text běží (ASCII ikony) |

Šířka obsahu se mezi stavy nemění: každá předvolba má v každém stavu vektorový indikátor (u `pixel` a `led`
zůstávají ASCII ikony jen jako záloha pro skutečný titulek), text proto neskáče do strany.

Světlá lišta: `Kresba` pozná, že pod textem je světlo (jas barvy lišty, u pozadí `barva` / `pilulka` /
`prechod` jejich barvy), a čitelnost si pomůže sama: světlé barvy výplně druhů `barva`, `prechod`, `kov`,
`vzor` a `plamen` ztmaví na jas ≤ 0,6 (odstín zůstane), barvy `akcent` u indikátoru a hlavního úseku
dostanou kontrast k liště (na světlé se ztmaví, na tmavé zesvětlí), tmavý stín (`stin`) se vynechá a světlá
výplň s jinou září dostane jemné tmavé „halo“ místo tvrdého obrysu. Na tmavé liště se nemění nic. `glitch`
a `terminal` berou barvu textu z lišty (`lista`), takže jsou čitelné na světlé i tmavé; `neon` a `matrix`
mají vlastní tmavé pozadí.

Uživatelské styly leží v `~/.config/familiar/titulky/<id>.toml` (`$XDG_CONFIG_HOME`) a se
stejným id přebijí předvolbu. `smaz_styl(id)` maže jen uživatelský soubor (předvolba pak
platí zase). `uloz_styl` zapisuje celý validovaný styl (tomlkit, atomicky).

## Šablona textu

Šablona je řetězec s poli ve složených závorkách a volitelnými úseky v hranatých
závorkách: úsek `[…]` se vypíše, jen když všechna pole v něm mají hodnotu. `\[`, `\]`,
`\{`, `\}` a `\\` jsou doslovné znaky (jiné `\` zůstane, jak je).

| Pole | Hodnota |
| --- | --- |
| `{repo}` | jméno git repozitáře (podle `[titulek] repo_jmeno`: `slozka` = jméno kořenové složky, `remote` = z URL `origin`, jinak složka); prázdné mimo repo |
| `{projekt}` | `{repo}`, mimo repo jméno pracovní složky |
| `{slozka}` | jméno pracovní složky (cwd) |
| `{podslozka}` | cesta cwd uvnitř repa (`docs/obrazky`), prázdné v kořeni repa nebo mimo repo |
| `{cesta}` | cwd se `~` místo domovské složky, dlouhá zkrácená uprostřed |
| `{vetev}` | git větev (z `.git/HEAD`), u odpojené HEAD krátký hash |
| `{tema}` | téma, které Claude Code píše do titulku, bez jeho ikony stavu („Simulace antén a DPS“) |
| `{tema_familiar}` | téma z `familiar/topic.py` česky („elektronika“, „kód“, …) |
| `{stav}` | stav agenta česky („přemýšlí“, „pracuje“, „čeká na tebe“, …) |
| `{cinnost}` | text bubliny s činností („spouští pytest“) |
| `{nalada}` | nálada česky |
| `{kontext}` | obsazení kontextu v % („42 %“), prázdné, když ho familiar nezná |
| `{agent}` | `Claude Code` / `Gemini` / `Codex` |
| `{cas}` | čas HH:MM |
| `{ikona}` | ikona stavu (z reakcí stylu) |

Výchozí šablona: `{projekt}[ › {podslozka}][ · {tema}]`.
Texty z promptů do titulku nikdy nejdou (stejné pravidlo jako u bubliny).

Podrobnosti `formatuj`: úseky jdou vnořit (vnitřní bez hodnoty vypadne sám, vnější zůstane);
nespárovaná `[` / `]` a `{` bez platného pole jsou doslovné znaky; **neznámé pole zůstane
doslovně** (`{preklep}`, překlep je vidět; config ho hlásí jako varování, úsek kvůli němu
nevypadne). Víc mezer za sebou se sloučí a okraje ořežou, řídicí znaky se nahradí mezerou
(text jde i do OSC 2). Když šablona nemá pole `{ikona}` a styl má pro stav ikonu, dá se
ikona s mezerou před text (jako ✳ u Claude Code). `{stav}` u čekání rozliší „čeká na
povolení“ / „má otázku“; `{kontext}` je „42 %“ s nezlomitelnou mezerou.

Git se čte přímo ze souborů (`.git` adresář i soubor `gitdir:` u worktree, `HEAD`,
`config`), bez spouštění `git`. Výsledek je v cache podle cwd a mtime `.git/HEAD`.

## Přepisy pro jednotlivá okna

Za běhu jde jednomu oknu změnit šablonu, pevný text nebo styl:

- z nabídky postavičky: *Titulek → Vlastní text… / Vlastní šablona… / Styl pro toto okno ▸ /
  Zpět na výchozí*,
- z terminálu: `familiar titulek "Anténa F3.8" [--styl plamen] [--sablona …] [--zpet] [--ukaz]`
  (najde proces claude nad sebou nebo na stejném tty, jinak `--pid`),
- z editoru, sekce *Běžící okna*.

Přepisy leží v `$XDG_RUNTIME_DIR/familiar/titulky.json` (`{"<pid claude>": {"text": …,
"sablona": …, "styl": …}}`); daemon soubor sleduje podle mtime (`Prepisy.obnov()`). Po konci
procesu claude přepis zmizí (daemon smaže mrtvé pidy, `uklid`). Zápis atomicky (tmp + `os.replace`),
adresář s právy 0700; rozbitý soubor nebo neplatná položka = bez přepisu. Bez `XDG_RUNTIME_DIR`
leží v `/tmp/familiar-<uid>/familiar/` (jako socket daemonu).

Git: kořen se hledá od cwd nahoru (první `.git`; vadný soubor `.git` se přeskočí), u worktree
se `config` čte ze společného adresáře (`commondir`). Cache: v repu nejvýš jednou za 2 s stat
`HEAD` a `config` (změna mtime = načíst znovu), mimo repo se `.git` hledá znovu po 10 s.

## Config `[titulek]`

```toml
[titulek]
zapnuto = false               # překryv titulku
styl = "nativni"              # id stylu
sablona = "{projekt}[ › {podslozka}][ · {tema}]"
repo_jmeno = "slozka"         # slozka | remote
prepsat = false               # zapisovat text i do skutečného titulku (OSC 2 do tty)
animace = true                # false = vždy statický první snímek (soustředění vypíná také)
snimek_ms = 50                # perioda animace
max_sirka = 0.85              # nejvýš tolik šířky lišty (0,2–1), delší text se zkrátí / posouvá
```

Chybějící sekce = výchozí hodnoty (bez migrace, `verze` zůstává 1). `styl` není výčet
(styly jsou i uživatelské): špatné id nebo neexistující styl je chyba a použije se `nativni`;
neznámé pole v `sablona` je jen varování. V dialogu nastavení je sekce na záložce Zobrazit
(rámeček „Titulek okna“).

## Editor stylů (`familiar titulky`)

`familiar titulky [--styl ID]` otevře samostatné okno editoru (`familiar/titulek_editor.py`).

- **Vlevo** seznam stylů s malým náhledem: předvolby a tvoje styly (`~/.config/familiar/titulky/`);
  ✓ = zvolený v configu. Nový, Duplikovat (i s neuloženými změnami), Přejmenovat (přepíše i
  `[titulek] styl` a přepisy oken s tímto stylem), Smazat (u tvé verze předvolby se vrátí
  vestavěná), Import a Export souboru TOML. Předvolba se sama nemění: Uložit styl se zeptá na
  nové id (stejné id = tvoje verze předvolby, s potvrzením).
- **Nahoře** živý náhled titulkové lišty terminálu (ikona, tlačítka okna, překryv uprostřed
  jako v daemonu: šířka obsahu, nejvýš `max_sirka` z configu). Volby: stav agenta, nálada,
  aktivní / neaktivní okno, lišta z motivu KDE nebo zkusmo tmavá / světlá (barva `"lista"` pak
  bere barvu té lišty), šířka a výška lišty, zvětšení (přizpůsobit ostře, nebo N× bez vyhlazení),
  kontext šablony (ukázka, nebo pracovní složka běžícího okna: repo, složka, podsložka, větev
  z gitu; téma CC zůstává ručně), pauza, krok, rychlost, původní text lišty pod překryvem
  (ukáže, co by pozadí nezakrylo), hranice překryvu.
- **Záložky**: *Styl* (Písmo s váhou 0–900 (0 = podle tučné, nabídka 300–800 a vlastní číslo),
  Členění (zapnuto, váha, barva a krytí hlavního / vedlejších úseků a oddělovačů), Indikátor
  (druh ikony stavu, barva, pulz, strana), Výplň, Obrys, Záře a stín, Pozadí, Animace, Ikona;
  prvky, které v daném nastavení nic nedělají, jsou šedé: `tucne` při váze > 0, členění při
  vypnutém členění, barva a strana indikátoru při `zadny`, pulz jen u tečky), *Reakce na stav*
  (tabulka stavů a nálad; u každého klíče zaškrtávátko „přepsat“, výběr řádku přepne náhled na
  ten stav / náladu; typicky jiný druh a barva indikátoru pro stav), *Text titulku*
  (šablona s nabídkou polí, živý výsledek, varování na neznámá pole, `repo_jmeno`, zapnutí;
  ukládá se do configu tlačítkem Uložit do configu), *Běžící okna* (procesy `claude` z `/proc`
  a jejich přepisy: pevný text, vlastní šablona, styl, Zpět na výchozí; zapisuje
  `titulek.Prepisy`).
- **Dole** Zahodit změny, Uložit styl (Ctrl+S), Použít (uloží neuložený styl, nastaví
  `[titulek] styl` a `zapnuto = true`), Zavřít. Neuložené změny stylu i textu = `*` v titulku
  okna, zavření a přepnutí stylu se zeptá (Uložit / Zahodit / Zrušit).

Barvy: klik = QColorDialog (i alfa), šipka = nabídka *Barva textu lišty* (`"lista"`),
*Zvýrazňovací barva motivu* (`"akcent"`), u klíčů, kde model dovoluje prázdnou hodnotu
(`cleneni.hlavni_barva`, `indikator.barva`), i *Výchozí (prázdná)*; *Zadat kód…* přijme
`#rrggbb[aa]`, `lista`, `akcent` (a u prázdné povolené barvy prázdné pole). Vzorek s písmenem L
nebo A značí klíčové slovo, vzorek přeškrtnutý červeně prázdnou hodnotu. Výčty (animace, pozadí,
záře, druh indikátoru) se berou z `titulek.VYCTY`, popisky jsou v editoru. Nastavení indikátoru
s druhem jiným než `zadny` odebere v náhledu znak ikony z textu (jako daemon), vykreslí se
vektorový indikátor. Malé náhledy v seznamu ukazují členění i indikátor.

Config se zapisuje jako z dialogu nastavení: jen změněné klíče (`nastaveni.upravit_text`,
komentáře zůstanou) a jen když `config.load` nenajde novou chybu.

Pro integraci (bez nové QApplication, nic neblokuje):

- `titulek_editor.otevri(parent=None, styl=None) -> EditorTitulku`: nemodální okno (nejvýš
  jedno, další volání ho vytáhne a přepne na `styl`), `WA_DeleteOnClose`
- signály `EditorTitulku.styl_ulozen(id)` (uložen, smazán, přejmenován) a `config_ulozen(cesta)`
- `titulek_editor.main(args)`: samostatná aplikace (`args` = Namespace s `styl`, nebo argv)
- `zive_session(proc=None) -> [{"pid", "cwd", "jmeno"}]`, `kontext_slozky(cwd, repo_jmeno)`

## Překryv v daemonu (režim perch)

Překryv kreslí jen režim perch (KDE: KWin skript perch.js, GNOME: rozšíření s tímtéž perch.js,
jiné X11: `rozmisteni.py` v daemonu). V docku a bez backendu oken se nekreslí (`familiar doctor`
to u řádku „titulky oken“ ukáže). Zapíná ho `[titulek] zapnuto` za běhu (nabídka postavičky
*Titulek → Překryv titulku*, dialog nastavení, editor *Použít*).

Tok dat:

1. `dock.Perches` drží `titulek_okno.Titulky` a každý tik jim předá postavičky (`sync`). Pro
   každý terminál (`Familiar.term`) je jedno okno `titulek_okno.Okno`. Sedí-li na jednom terminálu
   víc postaviček (víc procesů jednoho emulátoru, třeba záložky Konsole), patří titulek té, která
   naposledy dostala událost (poslední záznam v `Familiar.udalosti`). Postavička po konci
   (`GONE`) se nepočítá; terminál bez živé postavičky okno zavře.
2. perch.js okno najde podle titulku `familiar-titulek|<pid terminálu>|<číslo>|<šířka okna>[|<dx>|<x textu>|<šířka textu>]`
   (číslo je ze stejné řady jako okna postaviček, zprávy `orez` se nepletou) a ohlásí daemonu
   lištu terminálu: `callDBus(…, "lista", číslo, "x,y,š,v,volno,aktivní,od,k1,k2|<titulek terminálu>")`
   – geometrie lišty (rámeček nad obsahem okna: `frameGeometry.y … clientGeometry.y`, x a šířka
   podle `frameGeometry`), volná šířka pro okno (mezi postavičkami terminálu v klidové poloze
   a okraji lišty: na straně postavičky `[okno] odsazeni` pro tlačítka okna, na druhé straně jen
   malá rezerva pro ikonu okna, ne stejné odsazení jako u tlačítek — review: zbytečně ubíralo
   místo titulku), 1 = terminál je aktivní okno, `od` = začátek volného místa a `k1`–`k2` = kde
   může KWin kreslit text lišty (mezi ikonou a tlačítky: na straně postavičky `[okno] odsazeni`),
   obojí od levého kraje rámečku (starší daemon bez `od` = šest čísel, jako dřív),
   a celý titulek terminálu. Jen při změně. Schovaný (minimalizovaný, jiná plocha či aktivita),
   úplně zakrytý terminál nebo terminál bez lišty (CSD, celá obrazovka; lišta nižší než 8 px)
   = okno mimo obrazovku a `"0,0,0,0,0,0|<titulek>"`. Zakryté části okna hlásí `orez` (v každém
   režimu `[okno] zakryti`, okno titulku se ořezává vždy). Terminálům s oknem titulku perch.js
   připojí i `captionChanged` (nový text hned, ne až po 250ms pojistce).
3. `Titulky.snimek` (jeden společný časovač: do nejbližší změny fáze obrazu některého okna, nejméně
   `[titulek] snimek_ms` a nejvýš 200 ms; plynulá animace nebo přechod = `snimek_ms`, nic se nehýbe
   = 200 ms) pro každé okno. Plný průchod okna (text, styl, rozměr, zápis do titulku) běží nejvýš
   jednou za 0,18 s (`LOGIKA_S`) a hned při změně vybrané postavičky, jejího stavu či nálady, hlášení
   lišty, configu, přepisů nebo stylů; mezi nimi se oknu jen posune čas animace (`Okno.cas`). Plný průchod: styl (přepis okna, jinak `[titulek] styl`, neexistující = `nativni`)
   → `efektivni(styl, *stav_a_nalada(fam))` → `kontext_z(fam, now, cfg, titulek, ikona)` →
   `text_okna(sablona, kontext, přepis)`. Titulek, který je jen jménem terminálu („kitty“),
   není téma.
4. Velikost a poloha okna: výška = výška lišty. Text (`Kresba.velikost`, u pozadí přes celou
   celá lišta) nejvýš `max_sirka` lišty a nejvýš volné místo z hlášení, vycentrovaný na střed
   rámečku (jako Breeze text lišty), když se tam nevejde, posunutý do volného místa; pod 24 px
   okno nekreslí nic. Okno je navíc tak široké, aby zakrylo i odhad původního textu lišty
   (`QFontMetricsF(pismo_listy())` + 12 px na každé straně, vycentrovaný v `k1`–`k2`), i pod
   postavičkou (ta je nad oknem titulku): původní název nikde nevykoukne a styl nepotřebuje
   vlastní pozadí. Okno pak jde do titulku jako `dx` (od levého kraje rámečku), text v něm od
   `x textu` šířky `šířka textu`; perch.js okno posadí na `dx` a procházku postaviček omezí podle
   textu, ne celého okna. Bez `od` v hlášení (starší perch.js) je okno jen přes text, aspoň přes
   původní text lišty, a perch.js ho vycentruje.
5. `Okno.nastav` překreslí jen při změně textu, stylu (klíč efektivního stylu), rozměru, aktivity
   nebo ořezu; animující styl (`Kresba.animuje`), jen když animace smí (`[titulek]
   animace` a ne soustředění; `animace.jen_aktivni` jen nad aktivním terminálem), a to jen při změně
   fáze obrazu (`Kresba.faze`: stejný klíč = stejný obraz; čas se okno pamatuje i tak, takže expose
   nakreslí aktuální obraz). Plynulé animace (vlna, duha, pulz, plamen, tok přechodu, prosvit, dech,
   neon s animací, posun textu, který se nevejde) mění fázi každý snímek; glitch jen na začátku a konci
   záchvatu a po slotech (1/15 u) uvnitř, psaní po znacích a při bliknutí kurzoru, trpyt mimo přejezd
   lesku (asi 7 % cyklu) stojí, posun textu, který se vejde, stojí. Časovač se nastaví na příští změnu
   (+1 ms, `Qt.PreciseTimer`), takže záchvat glitche se nevynechá a začne nejvýš o snímek později.
   Hýbe-li se jen ikona stavu (kroužek, tečky, tečka s pulzem) a text stojí, okno si drží podklad
   (lišta a text bez ikony) a překreslí jen oblast ikony (`Kresba.oblast_ikony`, `kresli_ikonu`);
   podklad se kreslí znovu při změně fáze textu a při překreslení celého okna. Taková ikona jde po
   krocích: cyklus (1/0,9 u) má `IKONA_KROKU = 16` fází, takže při rychlosti 1,4 (glitch, working)
   se mění po 50 ms jako snímek titulku a pomalejší animace (tečky při přemýšlení, pulz při čekání)
   se kreslí úměrně méně často. Bez animace se
   kreslí první snímek (`t = 0`). Pod textem okno vyplní barvou lišty (`barva_listy`: `[Colors:Header]`, kterou KWin v Plasmě 6 lištu kreslí, jinak `[WM]`), aby původní
   text KWinu nevykukoval – i u pozadí `zadne`; jen `zadne` s `prepsat = true` ne (původní text
   je pak náš).
6. Přepisy (`Prepisy.obnov`) a adresář stylů (`styly_podpis`, styly se pak načtou znovu) se
   kontrolují nejvýš dvakrát za sekundu, přepisy mrtvých procesů se mažou po 5 s (`uklid`).
7. Přechody (`Okno.nastav`, smí jen když `[titulek] animace` a ne soustředění, jinak skok): změna textu
   nebo efektivního stylu přejde za 0,24 s (ease-out) ze starého obrazu do nového. Starý obraz je to, co
   bylo naposledy vidět (odchycené před změnou, v pixelech zařízení), vycentrované na střed textové oblasti.
   Při změně textu starý obraz odjede nahoru a nový přijede zdola (o 18 % výšky lišty), při změně jen
   stylu se prolnou. Změna rozměru nebo aktivity přechod nespustí; nová změna během přechodu naváže z právě
   viditelného obrazu. Náběh: první zobrazení okna a návrat ze schovaného stavu = prolnutí z průhledna
   (`setOpacity` při kreslení, ne `setWindowOpacity`). Během přechodu jede společný časovač rychle
   (`snimek_ms`) a okno se kreslí každý snímek; po doběhnutí klid a žádné překreslování. Čas bere
   `titulek_okno.hodiny()` (jediný zdroj, testy ho nahradí).
8. Indikátor: má-li efektivní styl `[indikator] druh` jiný než `zadny`, okno se kreslí bez znakové ikony
   stavu (`kontext` s `ikona=""`, ikonu kreslí Kresba jako vektor). Pevný text z přepisu okna jde doslova
   (včetně případné ikony, kterou tam uživatel napsal). Text pro skutečný titulek (OSC 2, `prepsat`),
   `Titulky.text()` a `je_nas` zůstávají s ikonou jako dřív. Bez klíče `indikator` se nic nemění.

Okno je bezrámečkové a průhledné jako okno postavičky (`resourceClass` / app id `familiar`,
`Qt.Tool`, vždy navrchu, `WindowDoesNotAcceptFocus`, `WA_ShowWithoutActivating`) a navíc
`Qt.WindowTransparentForInput`: klik, tažení i dvojklik jdou do lišty terminálu (Wayland: prázdná
vstupní oblast, pro jistotu i maska mimo okno jako u postavičky; X11: prázdný vstupní tvar).
Pravidlo KWinu z `familiar install` (`wmclass=familiar`: vždy navrchu, bez lišty úloh, přepínače
a pageru) platí i pro ně. perch.js ho zná v `ours()`, takže mu nové okno nevezme fokus (vrátí ho
terminálu jako u postavičky). Okno titulku musí ležet pod postavičkami a bublinami (bublina
přesahuje přes lištu): KWin dává nové okno navrch vrstvy, takže když je okno titulku ve
`stackingOrder` nad postavičkou či bublinou, perch.js je zvedne (`workspace.raiseWindow`,
v rozšíření GNOME `Meta.Window.raise`). Postavičky na procházce se k oknu titulku přiblíží nejvýš
na `[okno] mezera` (mez podle polohy a šířky okna titulku z minulého průchodu místo odhadu podle
délky titulku; okno titulku šířky ≤ 1 nic nekreslí, pak platí odhad podle délky titulku).

X11 (`okna.X11Umistovac`): titulek terminálu čte `x11.Spojeni.text`, lištu dává `model()`
z `_NET_FRAME_EXTENTS`, aktivní okno `_NET_ACTIVE_WINDOW`; zprávy jdou do `PerchZpravy` přímo.
Vlastní okna familiara v pořadí vrstvení X serveru nejsou, proto když se okno titulku znovu ukáže
(je pak navrchu), postavičky a bubliny se zvednou (`raise_`). GNOME rozšíření běží nad perch.js
s převlekem oken (`extras/gnome-shell/okna.js`): `clientGeometry`, `caption`, `callDBus` i
`raiseWindow` tam jsou; terminály s CSD (headerbar GTK) lištu od Mutteru nemají, titulek se u nich
schová.

## Zápis do skutečného titulku (`prepsat`)

S `[titulek] prepsat = true` (a zapnutým překryvem) familiar zapíše text i do skutečného
titulku: OSC 2 (`ESC ] 2 ; text BEL`) do tty procesu claude. Tty najde přes
`os.readlink(/proc/<pid>/fd/0|1|2)` (jen `/dev/pts/N`, které patří uživateli), otevře ho
`O_WRONLY | O_NOCTTY | O_NONBLOCK`; chyba se zaloguje jednou na proces. Text je bez řídicích
znaků (ESC, BEL ani C1 nesmí sekvenci ukončit), nejvýš 240 znaků. Částečný zápis do plného tty
se dopíše (nejvýš 50 ms); když nejde, zapíše se aspoň ukončovací BEL, aby neukončená sekvence
nepohltila výstup Claude Code.

- Píše se jen při změně textu (nejdřív 0,25 s po posledním zápisu) a až když perch.js ohlásí
  titulek terminálu (jinak by se přepsalo téma od Claude Code dřív, než ho familiar zná).
- Claude Code titulek sám přepisuje (téma, spinner). Hlášený titulek, který není náš
  (`Titulky.je_nas`), si familiar zapamatuje jako téma (`{tema}`) a znovu zapíše svůj text,
  nejvýš jednou za sekundu (proti přetahování). Náš vlastní titulek se za téma nebere: „náš“ je
  každý text, který familiar do terminálu zapsal (porovnává se s textem tak, jak šel do OSC 2,
  i oříznutým), i bez přípony KWinu u stejných titulků (` <2>`), a také náš text bez tématu.
  Zapsané texty (posledních 8 na proces) se ukládají do `$XDG_RUNTIME_DIR/familiar/titulky_zapsane.json`,
  takže ani po nečistém konci daemonu (SIGKILL) nový daemon svůj starý text za téma nevezme.
- Terminál, který zapsaný titulek neukáže (tmux, screen, vypnutý dynamický titulek): titulek,
  který zůstal stejný i 0,5 s po zápisu (a terminál zatím žádný náš text neukázal), není téma;
  zápis stejného textu se opakuje s rostoucím odstupem (1, 2, 4… s) a po 6 neukázaných pokusech
  přestane (zaloguje se jednou), dokud se text nezmění.
- Víc postaviček na jednom terminálu (záložky Konsole): titulek okna je titulek aktivní záložky,
  familiar neví které. Za téma se proto nebere (každá postavička si drží téma z doby, kdy na
  terminálu byla sama) a s Claude Code se nepřetahuje; svůj text familiar zapíše do tty každé
  postavičky zvlášť (při změně) a při vrácení vrátí titulek do každého z nich.
- Vypnutí `prepsat`, vypnutí překryvu, zavření okna titulku i konec daemonu vrátí terminálu
  poslední titulek od Claude Code (bez přípony terminálu), nebo prázdný.
- Přetahování s Claude Code (titulek v liště úloh chvíli bliká mezi jeho a naším textem) vypne
  proměnná `CLAUDE_CODE_DISABLE_TERMINAL_TITLE=1` (v `env` v `~/.claude/settings.json`;
  familiar ji sám nezapisuje, `familiar doctor` na ni upozorní). Claude Code pak titulek nepíše
  vůbec, `{tema}` zůstane prázdné; téma od familiara dává `{tema_familiar}`.

## Nabídka a příkazy

- Nabídka postavičky *Titulek*: *Překryv titulku* (přepínač `[titulek] zapnuto`), *Styl pro toto
  okno ▸* (Výchozí + všechny styly, přepis `styl`), *Vlastní text…* (předvyplněný tím, co v titulku
  je; prázdné = zpět na šablonu), *Vlastní šablona…* (prázdná nebo stejná jako v nastavení = žádná;
  ruší pevný text), *Zpět na výchozí*, *Editor titulků…* (šedé, když editor chybí). Nabídka v liště:
  přepínač a editor. Přepis platí pro proces postavičky (`Familiar.pid`).
- Dialog nastavení: rámeček *Titulek okna* na záložce Zobrazit s tlačítkem *Editor titulků…*.
- `familiar titulek "Text"` / `--sablona S` / `--styl ID` / `--zpet` / `--ukaz` / `--pid PID`:
  bez `--pid` najde proces claude mezi předky (`comm == "claude"`; funguje i jako `! familiar
  titulek …` uvnitř Claude Code), jinak nejnovější claude na stejném tty, jinak chyba s nápovědou.
  `""` pole zruší, `--styl` ověří, že styl existuje, `--sablona` varuje na neznámá pole. Bez voleb
  (nebo `--ukaz`) vypíše přepis a co z něj a z configu platí. Zapisuje `titulek.Prepisy`, běžící
  daemon změnu převezme do půl sekundy.
- `familiar doctor`: řádek „titulky oken“ (zapnuto, styl, prepsat, jestli backend umí perch
  a jestli daemon neběží v docku).

## Rozhraní (pro moduly, které na sebe navazují)

`familiar/titulek.py` (bez Qt):

- `STYL_VYCHOZI: dict`, `PREDVOLBY: dict[id, dict]` (úplné validované styly), `STAVY`, `NALADY`,
  `TABULKY`, `DRUHY_VYPLNE`, `DRUHY_POZADI`, `DRUHY_ANIMACE`, `DRUHY_ZARE`, `POLE` (pole šablony →
  popis), `STAV_TEXT`, `NALADA_TEXT`, `TEMA_TEXT`, `SABLONA`, `REPO_JMENO`, `ID_RE`
- `defaults() -> dict`: sekce `[titulek]` configu
- `slouc(zaklad, cast) -> dict`: hluboké sloučení (nové slovníky, vstupy nemění)
- `validuj_styl(d) -> (styl, chyby)`: doplní výchozí, opraví/zahodí špatné hodnoty, nevyhazuje
- `styly(chyby=None) -> dict[id, styl]`: předvolby + uživatelské (`styly_dir()`);
  `nacti_styl(id, chyby=None) -> styl | None` (bez seznamu `chyby` je zaloguje),
  `uloz_styl(styl) -> cesta`, `smaz_styl(id) -> bool`, `styly_dir()`, `je_predvolba(id)`,
  `styly_podpis()` (jména a mtime souborů, daemon podle něj přenačte); špatné id = `ValueError`
- `efektivni(styl, stav, nalada) -> styl`: styl s použitými reakcemi (bez klíče `reakce`, kopie)
- `stav_a_nalada(fam) -> (stav, nalada)` pro `efektivni`
- `Kontext`: dataclass s poli šablony (přesně `POLE`);
  `kontext_z(fam, now, cfg, titulek_okna="", ikona="") -> Kontext` (z `hub.Familiar`, `now` =
  `time.time()`, celý config, text titulku terminálu; `ikona` = `efektivni(...)["ikona"]`, styl
  zná volající, aby se efektivní styl nepočítal dvakrát)
- `tema_z_titulku(caption, terminal=None) -> str`: odstraní ikonu stavu CC (`✳ ✢ ✶ ✻ ✽ · ⠂…`,
  jen jako samostatné slovo), příponu ` — Konsole` / ` - kitty` / ` | WezTerm` (známé terminály
  z `hub.TERMINALS` a `terminal`) a výchozí „Claude Code“ (i „claude“); `bez_pripony(caption, terminal)` (odřízne i příponu KWinu ` <2>`/` <@stroj>` s U+200E);
  `je_nas(caption, posledni_nas_text, terminal=None) -> bool` (titulek je text, který familiar
  sám zapsal při `prepsat = true`; integrace pak drží poslední téma od CC)
- `git_info(cwd, now=None) -> {"koren", "repo", "remote", "vetev"}` (cache; mimo repo prázdné texty),
  `vycisti_cache()`, `jmeno_z_url(url)`
- `formatuj(sablona, kontext) -> str`, `nezname_pole(sablona) -> [pole]`,
  `text_okna(sablona, kontext, prepis=None) -> str` (s přepisem okna: pevný `text` doslovně
  s ikonou, nebo jeho `sablona`)
- `Prepisy(cesta=None)`: `data`, `nacti()`, `obnov() -> bool` (načte při změně souboru),
  `uloz() -> bool`, `nastav(pid, **pole)` (text / sablona / styl; `None` nebo `""` pole smaže,
  jiné pole = `ValueError`), `zrus(pid)`, `pro(pid) -> dict`, `uklid(zive_pidy) -> [pid]`;
  soubor `prepisy_path()`

`familiar/titulek_kresba.py` (QtGui, bez QtWidgets):

- `class Kresba`: drží cache (rozvržení textu, rastrované vrstvy, masky ohně) pro jeden styl;
  `Kresba(styl)`, `nastav_styl(styl)`,
  `velikost(text, vyska_listy, dpr=1.0) -> (sirka, vyska)` (potřebná šířka obsahu: text + 2 × `okraj`
  + místo na obrys/záři; u `posun` celá délka textu, zkrátí volající přes `max_sirka`),
  `kresli(painter, rect: QRectF, text: str, t: float, aktivni: bool = True, lista: QColor | None = None,
  popredi: QColor | None = None)` (`lista` = barva lišty pod textem, None = `barva_listy(aktivni)`;
  `popredi` = čím nahradit barvu `"lista"` ve stylu, None = `popredi_listy(aktivni)`);
  `animuje -> bool` (styl se v čase mění; jinak stačí kreslit při změně);
  `faze(t, aktivni=True) -> (klíč textu, klíč ikony, za kolik s se nejdřív změní)` (stejné klíče =
  stejný obraz; 0 s = plynulá animace, `math.inf` = nikdy; psaní a posun berou počet znaků a přetečení
  z posledního kreslení); `kresli(..., ikona=False)` kreslí vše kromě ikony stavu,
  `kresli_ikonu(painter, rect, t, aktivni=True) -> bool` dokreslí jen ikonu tam, kde ji posledně
  umístilo `kresli` do stejného `rect` (False = nejde: pixelovat, pulz celku), `oblast_ikony(rect) ->
  QRectF | None` (kam se ikona vejde v každém čase)
- `barva_listy(aktivni) -> QColor`: z kdeglobals `[WM] activeBackground/inactiveBackground`, jinak paleta
- `popredi_listy(aktivni) -> QColor`: z kdeglobals `[WM] activeForeground/inactiveForeground`, jinak
  paleta (WindowText)
- `pismo_listy() -> QFont`: z kdeglobals `[WM] activeFont`, jinak systémové
- `nahled(styl, text, sirka, vyska, t=0, aktivni=True, lista=None, dpr=1.0, popredi=None) -> QImage`:
  pro editor a testy (průhledný ARGB32 premultiplied, s `dpr` > 1 větší a s devicePixelRatio)
- `barva(s, vychozi, aktivni=True, popredi=None) -> QColor`: převod barvy stylu (`#rrggbbaa` = alfa na konci,
  `lista` a `akcent`)
- `akcent() -> QColor`: zvýrazňovací barva motivu KDE (viz model stylu)
- `Kresba.indikator`: druh vektorové ikony stavu (`zadny` = žádná); `Kresba.animuje` je True i když se hýbe ikona

Kreslení podle druhů (pro autory předvoleb): pozadí kromě `zadne` nejdřív celou plochu `rect`
neprůhledně vyplní barvou lišty (zakryje původní text), `barva`/`prechod`/`pilulka`/`plamen` pak
kreslí box kolem textu (s `pres_celou` přes celý `rect`). `vzor` = pruhy z barev pod úhlem `smer`,
u pixelového písma LED body na mřížce teček. `plamen` (výplň i pozadí) s aspoň dvěma barvami
z nich složí paletu ohně (seřadí se podle jasu), jinak klasický oheň. Animace `duha` u jiné výplně
než duha/plamen otáčí odstín barev, `plamen` u jiné výplně přidá plameny za text. Text delší než
`rect` se zkrátí elipsou uprostřed, s animací `posun` běží dokola se ztrácejícími se kraji.
`psani` v t = 0 ukazuje celý text (statický první snímek). Vše je deterministické v `t`.

Záře `rozestup` (chromatický rozestup): dvě obarvené kopie masky textu pod výplní, první barvou
`zare.barva` posunutá o −`posun`, druhá doplňkovou barvou (odstín +180°) o +`posun`, obě se silou `zare.sila`
a rozmazáním `zare.polomer` (0 = ostré; podpixelový posun, např. 0,75 px, dá jemný lem). Maska nese členění,
takže vedlejší úseky mají i slabší lem. U pixelového písma se posun zaokrouhlí na tečky.

Členění a váha: úseky s vlastní třídou (hlavní, vedlejší, oddělovač) jdou do masky s jiným krytím,
takže výplň, obrys, záře i stín je převezmou samy. Třídy přežijí záměnu znaku při glitchi (rozvržení se
staví znovu po třídách), zkrácení elipsou uprostřed (třídy se berou z původního textu po znacích, šířka
se měří ze skutečného rozvržení s váhami, výsledek je v cache) i plameny (plamenná vrstva vedlejších úseků
slábne jako text). Změna jen indikátoru (reakce stavu) cache vrstev a rozvržení nezahazuje. Hlavní úsek s vlastní barvou se kreslí zvlášť
(druhá vrstva výplně). Vlastní váha úseku = jiný `QFont`; u pixelového písma jen krytí. Indikátor
je cesta (`QPainterPath`) o průměru výšky verzálek, stojí vedle textu (vlevo / vpravo) a při animaci
`tecky` / `krouzek` nebo `pulz` se mění; text se mu neposouvá. Mezera mezi ikonou a textem je
max(3 px, 0,45 × verzálky) + 0,1 × verzálky (přesah ikony: pulzující kroužek doroste do 2,3× poloměru
tečky, tečky) + přesah textu (obrys, čtvrtina poloměru záře `zare`, u výplně `neon` 0,6 × trubice,
u výplně `plamen` 0,15 × verzálky). Nezávisí na animaci, barvách, síle ani posunu záře, takže šířka
obsahu a poloha textu jsou ve všech stavech stejné. Animace `pulz` zvětšuje text i s ikonou kolem
středu celku (mezera se nezmenší; dřív rostl jen text a v maximu se ikony dotkl). `tok` plyne přechodem podél textu
(cyklicky, bez švu), `prosvit` drží text na 55 % a přes něj přejíždí pruh plného krytí, `dech`
mění krytí celku mezi 0,62 a 1 (bez změny velikosti). `sklo` je kapsle s tónem podle jasu lišty.

`familiar/titulek_okno.py` (Qt):

- `Okno(term, cislo=None)`: titulek `familiar-titulek|<pid terminálu>|<číslo>|<šířka okna>`;
  `nastav(text, styl, klic_stylu, aktivni, sirka, vyska, t, animuje, zakryt=True, poloha=None, prechod=False) -> bool`
  (překreslí jen při změně, u animace jen při změně fáze; `prechod` = přechody smí), `cas(t) -> bool`
  (jen nový čas animace, beze změny textu a stylu), `za` (za kolik s se obraz nejdřív změní),
  `nastav_styl(styl, klic, prechod=False)`,
  `prechazi() -> bool` (přechod právě běží), `nastav_orez([(x, y, š, v)])`, `kresba`
- `Titulky(hub, zpravy=None, cfg=None, umistovac=None, prepisy=None, zapis=None)`:
  `configure(cfg)`, `sync(familiary, now=None)`, `snimek(now=None)`, `okna` (pid terminálu → Okno),
  `okna_list()`, `text(fam)` (text titulku teď), `styl_id(fam)`, `styly()`, `prepisy`,
  `zapsane`, `je_nas(caption, terminal="", prazdne="")`, `orezy()` (ořez oken hned, volá
  `Perches.tick`), `vrat_titulky()`, `close()`
- `zapis_titulek(pid, text, cesta=None) -> bool` (OSC 2 do tty procesu; False i při nedopsaném
  zápisu), `tty_procesu(pid)`, `osc_titulek(text) -> bytes`, `osc_text(text) -> str` (text tak,
  jak jde do OSC 2), `Zapsane(cesta)` (naše zapsané texty: `data`, `klice`, `pridej(pid, text)`),
  `zapsane_path(prepisy_cesta=None)`

`dock.PerchZpravy.lista(cislo, hodnota)`: `"x,y,š,v,volno,aktivní|<titulek terminálu>"` →
`listy[cislo] = {"x", "y", "sirka", "vyska", "volno", "aktivni", "skryto", "titulek"}`
(šířka 0 = schovaná; vadná zpráva hlášení smaže).
