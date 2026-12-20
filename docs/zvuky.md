# Zvuky: upozornění a zvukový přehled

Familiar umí podle zvuku říct, co agent dělá, kdy potřebuje tebe a ve kterém okně, aniž se
díváš na obrazovku. Zvuky jsou krátké (většinou do 0,3 s, upozornění do 0,6 s), syntetizované
kódem (`familiar/synteza.py`, CC0) a drží se pravidla klidu: nic nepípá kulometně, průběh je
potichu a všechno jde vypnout.

Vyzkoušet: `familiar zvuky` (seznam, ♪ = v tvém profilu hraje), `familiar zvuky --prehraj DRUH…`,
`familiar zvuky --vse` (všechny po sobě), v nastavení na záložce Upozornění tlačítko ▶ u každého
druhu. Jinou sadu nebo okno zkusíš takhle:

```sh
familiar zvuky --prehraj testy_ok push --sada priroda
familiar zvuky --prehraj konec --hlas 1 --pan -1     # jako z okna vlevo
```

Sady jsou tři: `jemne` (zvonky, výchozí), `pipani` (8-bit) a `priroda` (dřevěné ťukání, kapky, zvonkohra, ptáci).

## Profily

`[zvuky] profil`, rychle i z nabídky v liště *Zvukový přehled*:

| Profil | Co zní |
| --- | --- |
| `ticho` | nic, ani zvuky upozornění (notifikace na ploše zůstávají) |
| `dulezite` (výchozí) | upozornění a připomínka čekání |
| `prehled` | navíc průběh práce (prompt, nástroje, testy, git, subagenti, přerušení, kontext, session) |
| `vse` | navíc tichý tep během dlouhé práce |

## Co který zvuk znamená

Významy drží napříč sadami stejný **rytmus a směr melodie**; sada mění jen barvu (jemné zvonky,
8-bit čtverec, příroda). Pravidlo palce: **nahoru = začátek / úspěch, dolů = konec / chyba,
opakování = čeká se na tebe, hluboko = pozor**.

### Důležité (profil `dulezite` a výš)

| Druh | Kdy | Jak zní | `priroda` |
| --- | --- | --- | --- |
| `dokonceno` | kolo skončilo, na pozadí ještě něco běží (jen u kola delšího než 30 s) | dva tóny nahoru (pípání: arpeggio) | dva zvonky |
| `konec` | doběhlo úplně všechno, agent čeká na další prompt | vzestupná fanfára, poslední tón dlouhý | kaskáda zvonků |
| `povoleni` | čeká na povolení nástroje (po 10 s) | dvakrát dvojtón „pozor“ | ťuk-ťuk, ťuk-ťuk (dřevo) |
| `otazka` | má na tebe otázku (po 10 s) | klouzání nahoru a tečka (otazník) | cvrliknutí nahoru a kapka |
| `chyba` | kolo skončilo chybou | sestupná trojice, hluboko | tři hluboká ťuknutí dolů |
| `compact` | zhušťuje kontext (ve výchozím nastavení vypnuto) | hvizd / tóny dolů | kapky dolů a závan |
| `pripominka` | pořád čeká na tvou odpověď: 2 min po upozornění, pak každé 2 min, nejvýš 3× | ťuk-ťuk; podruhé dvakrát a výš, potřetí třikrát a ještě výš | klepání na dveře, víc úderů |

### Průběh (profil `prehled` a `vse`)

Hraje potichu (`hlasitost_prubehu`, výchozí 40 % hlavní hlasitosti).

| Druh | Kdy | Jak zní |
| --- | --- | --- |
| `prijato` | prompt přijat, agent začíná přemýšlet | jedno tiché ťuknutí, vysoko |
| `cteni` | čte soubory (Read) | jeden krátký tón |
| `uprava` | upravuje nebo píše soubor (Edit, Write) | dva rychlé tóny nahoru (tercie) |
| `shell` | spouští příkaz (Bash) | hluboký tón sjíždějící dolů („tuk“) |
| `web` | čte web nebo hledá na webu | klouzání nahoru („fíí“) |
| `hledani` | hledá v kódu nebo souborech (Grep, Glob) | dva stejné krátké tóny („pip pip“) |
| `testy_ok` | testy prošly (pytest, cargo test, npm test, go test …) | „ta-ta-dá“: dvakrát stejný tón a skok nahoru (kvinta) |
| `testy_chyba` | testy selhaly | „ta-ta-dum“: dvakrát stejný tón a pád dolů (tritón), hluboko |
| `commit` | git commit proběhl | hluboké ťuk a vysoké cink (razítko) |
| `push` | git push proběhl | dlouhé klouzání nahoru a cink |
| `subagent` | spustil subagenta; čím víc jich běží, tím výš | trylek a cink nahoru |
| `subagent_konec` | subagent doběhl; výš = ještě jich víc běží, nejníž = byl poslední | trylek a tón dolů |
| `preruseno` | přerušil jsi ho (Esc) | rychlé sklouznutí dolů |
| `kontext` | obsazení kontextu překročilo práh (`[kontext] prah`) | tři hluboké pulzy |
| `prichod` | nová session (claude spuštěn, resume) | dva pomalé tóny nahoru (sexta) |
| `odchod` | session skončila | dva pomalé tóny dolů (sexta) |

### Tep (profil `vse`)

| Druh | Kdy | Jak zní |
| --- | --- | --- |
| `tep` | kolo běží déle než `tep_s` (60 s) a z okna nic jiného nezaznělo | velmi tiché „tu-dum“ |

## Které okno

Každá session dostane **vlastní hlas**: jednu z pěti transpozic (0, +3, −2, +5, −4 půltóny).
Volí se podle složky projektu, takže stejný projekt zní pokaždé stejně, a dvě současně otevřená
okna nikdy nemají stejný hlas. K tomu **stereo podle polohy okna terminálu** na obrazovce:
terminál vlevo zní zleva, vpravo zprava (vzdálenější kanál je tišší a o chlup zpožděný, směr je
slyšet i ve sluchátkách).

Polohu okna zná daemon z hlášení KWin skriptu o liště terminálu, které chodí se zapnutým
[titulkem okna](titulky.md) (`[titulek] zapnuto`); na X11 z okna postavičky. Jinak (Wayland bez
titulku, dock) se stereo bere z hlasu: okna se rozloží do stran podle pořadí. Hlas dostávají
i zvuky upozornění. Vypnutí: `[zvuky] hlas_okna = false` (pak všechno hraje beze změny ze sady).

Varianty s hlasem se syntetizují za běhu, jednou, do `$XDG_CACHE_HOME/familiar/zvuky/`
(výchozí `~/.cache/familiar/zvuky/`, desítky kB); po změně syntézy se staré smažou samy.
Vlastní zvuky (`vlastni`) se hrají vždy beze změny.

## Pravidla klidu

- **Série nástrojů:** zvuk nástroje jen na začátku série. Další nejdřív po `klid_nastroju_s`
  (8 s) od posledního zvuku nástroje, a to jen když jde o jiný druh, nebo po pauze v práci.
- **Dávka subagentů** (paralelní spuštění) = jeden zvuk; stejný průběhový druh téže session
  nejvýš jednou za 2 s.
- **Hustota:** nejvýš `hustota` (4) zvuků za 10 s ze všech oken. Průběh se nad limit zahodí,
  důležité projdou vždy. Průběh nikdy nepřeruší hrající zvuk; důležitý přeruší průběh.
- **Aktivní okno:** průběh zní i z okna, ve kterém právě jsi (`i_aktivni = true`); důležité
  podle `[upozorneni] jen_neaktivni` (výchozí jen z neaktivních).
- **Tichý režim, soustředění a noční klid** (`[upozorneni] nocni_klid`) umlčí všechny zvuky.
- **Rozestup a limit upozornění** (`[upozorneni] rozestup_s`, `za_minutu`) platí dál pro důležité.

## Testy a git

Familiar nevidí výstup příkazů, jen začátek příkazu Bash a jestli skončil úspěchem (exit 0)
nebo chybou. Program pozná stejně jako bublina s činností (`python3 -m pytest`, `uv run pytest`,
`cd x && cargo test`, `npm run test` …). Výsledek se ozve, jen když o exit kódu opravdu
rozhodují testy (nebo git): příkaz je v řetězci poslední, nebo za ním jsou jen `&&` s `echo`.
`pytest | tail`, `pytest; echo …` nebo `pytest || true` výsledek neprozradí, takže zazní jen
`shell` na začátku. Příkaz spuštěný na pozadí (`run_in_background`) skončí hned a za výsledek se
nebere. Neúspěšný commit nebo push nezní (chybu ukáže terminál).

## Nastavení `[zvuky]`

| Klíč | Výchozí | Význam |
| --- | --- | --- |
| `profil` | `"dulezite"` | `ticho` / `dulezite` / `prehled` / `vse` |
| `hlasitost_prubehu` | `40` | průběh a tep v % hlavní hlasitosti (`[upozorneni] hlasitost`) |
| `hlas_okna` | `true` | vlastní hlas a stereo pro každé okno |
| `i_aktivni` | `true` | průběh i z aktivního okna |
| `druhy` | všechny | které zvuky přehledu hrát (profil určuje, které připadají v úvahu) |
| `hustota` | `4` | nejvýš zvuků za 10 s ze všech oken (1–20) |
| `klid_nastroju_s` | `8.0` | zvuk nástroje nejvýš jednou za tolik s |
| `pripominka_s` | `120.0` | připomínka čekání po tolika s od upozornění a pak znovu (10–3600) |
| `pripominka_max` | `3` | nejvýš tolik připomínek jednoho čekání (0 = žádné) |
| `tep_s` | `60.0` | tep jednou za tolik s dlouhé práce (profil `vse`) |
| `[zvuky.vlastni]` | `""` | vlastní WAV pro druh přehledu; přebíjí sadu |

Sada (`jemne`, `pipani`, `priroda`), hlavní hlasitost, noční klid a vypínač všech zvuků
(`zvuky = false`) jsou v `[upozorneni]`. Vlastní zvuky upozornění: `[upozorneni.vlastni]`.

## Pro vývojáře

- Logika bez Qt: `familiar/zvuky_prehled.py` (čas zvenku, testy v `tests/test_zvuky_prehled.py`),
  napojení v `familiar/sluzby.py` (události hubu, časovač 1 s, poloha okna), zvuky upozornění
  jdou přes `Upozorneni.prehraj_zvuk`.
- Syntéza: `familiar/synteza.py`. Balíčkové soubory (mono, bez hlasu) zapíše
  `python3 -I tools/zvuky.py`; test hlídá, že odpovídají kódu. Nový druh: definice v každé sadě
  v `synteza.py`, jméno v `config.DRUHY_ZVUKU`, popis v `zvuky_prehled.POPIS`, pravidlo
  v `ZvukovyPrehled.udalost`, řádek sem.
