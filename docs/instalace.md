# Instalace, aktualizace a podporovaná prostředí

[← README](../README.md)

## Požadavky

- Windows 10/11 (viz [Windows](#windows-1011)), nebo Linux s grafickým prostředím. Režim *perch* (postavička sedí na titulku okna terminálu,
  ve kterém běží `claude`) funguje na **KDE Plasma 6**, v **X11 session** se správcem oken
  s EWMH a na **GNOME Waylandu s rozšířením** familiara, viz [Prostředí](#prostředí). Jinde,
  nebo když perch nejde spustit, běží režim *dock*: všechny postavičky v jednom okně.
- Python 3.11 nebo novější, PySide6 (stačí PySide6-Essentials ≥ 6.5) a tomlkit. Instalátor
  si je stáhne sám, bez sítě viz [Instalace bez sítě](#instalace-bez-sítě).
- `uv` (na Windows nutné, na Linuxu doporučené) nebo `pipx`.
- Claude Code (postavičky běží z jeho hooků).

## Linux

```sh
git clone https://github.com/pauliquib/familiar.git
cd familiar
sh install.sh                # nebo: sh install.sh --autostart
```

`install.sh` udělá tohle:

1. Nainstaluje balíček jako nástroj: `uv tool install`, jinak `pipx install`, jinak venv
   bez sítě. Instaluje se kopie, nainstalovaný familiar na repozitáři nezávisí.
2. Spustí `familiar install`, který přidá:
   - odkazy `~/.local/bin/familiar` a `~/.local/bin/familiar-emit`,
   - hooky (13 událostí, příkaz `familiar-emit claude-code`) do `~/.claude/settings.json`.
     Ostatní klíče zůstanou, jak byly, původní soubor se nejdřív zazálohuje do
     `~/.local/share/familiar/backup/<čas>/`,
   - na KDE pravidlo KWinu „vždy navrchu“ do `~/.config/kwinrulesrc`,
   - s volbou `--gnome-rozsireni` rozšíření GNOME Shellu (viz [Prostředí](#prostředí)),
   - spouštěč `~/.local/share/applications/familiar.desktop` (položka „Familiar“
     v nabídce aplikací),
   - s volbou `--autostart` i `~/.config/autostart/familiar.desktop`.

`familiar install` můžeš spouštět opakovaně, co je hotové, přeskočí. Před změnou ukáže,
co by udělal, volba `--dry-run`.

## Windows 10/11

```powershell
winget install astral-sh.uv            # Python 3.12 si uv stáhne sám
git clone https://github.com/pauliquib/familiar.git; cd familiar
powershell -ExecutionPolicy Bypass -File install.ps1 -Autostart
```

`install.ps1` nainstaluje balíček přes `uv tool install` (do `~\.local\bin` dá `familiar.exe`,
`familiarw.exe` bez konzole a `familiar-emit.exe`), spustí `familiar install` (hooky do
`~\.claude\settings.json`, zástupce *Familiar* v nabídce Start, s `-Autostart` i ve složce
Po spuštění) a daemon na pozadí (`familiar start`). Na Windows:

- **Perch** funguje s backendem `win` (user32/DWM): ve Windows Terminalu postavička sedí na liště
  se záložkami vpravo vedle tlačítek okna (`okno.odsazeni`), u ostatních terminálů na nativním titulku
  (WezTerm s `window_decorations = "TITLE | RESIZE"`, Alacritty, mintty …). Rozmístění je tentýž kód jako na X11
  (`rozmisteni.py`), souřadnice se převádějí podle měřítka každé obrazovky.
- **Okno session** se najde přes její konzoli, takže Windows Terminal nemusí být předkem procesu
  `claude`; stejně funguje samostatné okno konzole. Po přetažení záložky do jiného okna se postavička
  po chvíli přesune.
- **Procesy** z Toolhelp snapshotu místo `/proc`; u ostatních emulátorů terminál = předek procesu
  `claude` se jménem z `okno.terminaly` (`wezterm-gui`, `windowsterminal`, `alacritty` …), „tty“ = skořápka přímo
  pod terminálem (záložka). Hook spouští Claude Code přes Git Bash/cmd, emitter je přeskočí.
- **Emitter → daemon** jde UDP na 127.0.0.1 s náhodným portem a tajným tokenem ze souboru
  `%LOCALAPPDATA%\familiar\run\familiar.port`; jediný daemon hlídá pojmenovaný mutex.
- **Notifikace** jsou zprávy ikony v oznamovací oblasti (oznámení Windows, klik přepne do
  terminálu), **zvuky** přes QSoundEffect (PySide6-Addons, jen na Windows).
- `familiar start` spustí daemon na pozadí, `familiar stop` ho ukončí (datagram STOP).
- Konfigurace, log a statistiky leží jako na Linuxu pod `%USERPROFILE%` (`~\.config\familiar`,
  `~\.local\state\familiar`, `~\.local\share\familiar`).
- Na Windows nefunguje: povolení z bubliny (`[povoleni]`) a přepis titulku přes OSC
  (`[titulek] prepsat`). Po restartu daemonu se název projektu ukáže až s první událostí session.
  U okna přisazeného k hornímu okraji obrazovky nebo k hornímu panelu se schová emote nad hlavou.

## Instalace bez sítě

`install.sh` nejdřív zkusí spojení s pypi.org (nejvýš 3 s). Bez sítě pak:

1. `uv tool install --offline`: PySide6-Essentials, shiboken6 a tomlkit vezme z cache uv
   (`~/.cache/uv`), pokud tam jsou z dřívější instalace (familiara nebo jiného nástroje).
2. Když v cache nejsou (nebo uv chybí), založí venv se systémovými balíčky
   v `~/.local/share/familiar/venv-<čas>` a familiar do něj nainstaluje přes
   `pip --no-index`. PySide6 ≥ 6.5 a tomlkit musí jít importovat v `python3`, např.
   z `~/.local/lib/python3.*/site-packages` nebo ze systémových balíčků. Když nejdou,
   instalátor skončí s chybou a hooky ani odkazy nezmění.

Familiar sám se sestaví bez sítě (vlastní backend v `_build/`, bez setuptools).

## Spuštění

Spuštění: z nabídky aplikací („Familiar“), nebo z terminálu:

```sh
familiar start                             # na pozadí; `familiar run` běží v popředí
familiar doctor                            # všechno by mělo být OK
```

Hooky se načtou v nových session Claude Code. Session, které už běží, je potřeba
spustit znovu.

## Aktualizace

```sh
cd familiar && git pull && sh install.sh
# nebo odkudkoli (repozitář musí být na původním místě):
familiar upgrade
```

Pak restartuj daemon, protože jinak běží dál stará verze:

```sh
familiar stop && familiar start
```

Konfiguraci převede `familiar install`, který spouští `install.sh` i `familiar upgrade`.
Podle klíče `verze` ji převede na nové schéma a původní soubor uloží do zálohy. Běžící
daemon si starší soubor převede jen v paměti.

## Prostředí

Polohu cizích oken, aktivní okno a přepnutí do terminálu zařizuje *backend oken*. Vybírá se sám
podle `XDG_CURRENT_DESKTOP` a `XDG_SESSION_TYPE`, přepsat ho jde klíčem `[okno] backend`
(`auto` / `kwin` / `x11` / `gnome` / `win` / `zadny`, změna platí po restartu daemonu). Který běží
a co mu chybí, ukáže `familiar doctor`.

| Prostředí | Backend | Perch (na titulku) | Vždy navrchu | Aktivní okno, přepnutí do terminálu |
| --- | --- | --- | --- | --- |
| KDE Plasma 6, Wayland | `kwin` | ano (KWin skript) | pravidlo KWinu | ano |
| KDE Plasma 6, X11 | `kwin` | ano (KWin skript, neověřeno) | pravidlo KWinu | ano |
| GNOME, Wayland | `gnome` | s rozšířením (jinak dock) | s rozšířením | s rozšířením (jinak neznámé) |
| GNOME na X11, jiné X11 (Xfce, Openbox, i3 …) | `x11` | ano, je-li správce oken s EWMH | `_NET_WM_STATE_ABOVE` | ano (`_NET_ACTIVE_WINDOW`) |
| Windows 10/11 | `win` | ano | ano | ano |
| jiný Wayland (Sway, Hyprland …) | `zadny` | ne, dock | ne | neznámé |

- **X11:** familiar čte stav oken sám přes libX11 (`_NET_CLIENT_LIST_STACKING`, `_NET_WM_PID`,
  `_NET_FRAME_EXTENTS`, `_NET_WM_DESKTOP`, `_NET_WM_STATE`), žádné nástroje nepotřebuje (xprop
  se hodí jen k ověření: `xprop -root _NET_SUPPORTED`). Polohy počítá Python přepis perch.js
  (`familiar/rozmisteni.py`), takže strana, odsazení, zakrytí, řada v rohu, procházky i bublina
  se chovají stejně jako na KDE.
- **GNOME Wayland:** cizí okna tam aplikace nevidí. `familiar install --gnome-rozsireni`
  nainstaluje malé rozšíření GNOME Shellu (45+) do
  `~/.local/share/gnome-shell/extensions/familiar@pixel-familiars/`, které nad okny Mutteru
  spouští tentýž perch.js a hlásí aktivní okno. Zapne ho `gnome-extensions enable
  familiar@pixel-familiars` (instalátor to zkusí sám); nově nainstalované rozšíření GNOME
  na Waylandu uvidí až po odhlášení a přihlášení. Postavičky se ukazují i v přehledu činností.
- **Bez backendu** (`zadny`) běží dock a upozornění neví, jestli je terminál aktivní (ukážou
  se i nad aktivním terminálem, brzdí je jen prodlevy a limity).

## Odinstalace

```sh
familiar stop
familiar uninstall           # hooky, pravidlo KWinu, rozšíření GNOME, spouštěč, autostart (se zálohou)
uv tool uninstall familiar   # nebo: pipx uninstall familiar (příkaz vypíše uninstall)
```

`familiar uninstall` neodebírá balíček ani odkazy `~/.local/bin/familiar`
a `~/.local/bin/familiar-emit`. Ty odebere až `uv tool uninstall familiar`
(resp. `pipx uninstall familiar`). U instalace přes venv vypíše `familiar uninstall` příkaz
`rm`, který smaže odkazy i venv. Pokud máš vlastní `UV_TOOL_BIN_DIR`, `XDG_BIN_HOME` nebo
jiné rozložení a odkazy po odinstalaci zůstanou, smaž je ručně.

Tyhle soubory zůstanou na disku. Smaž je, pokud je nechceš:

```sh
rm -r ~/.config/familiar         # config.toml
rm -r ~/.local/state/familiar    # familiar.log, opravy.jsonl
rm -r ~/.local/share/familiar    # zálohy (backup/), vlastní skiny (skins/)
```
