# Vývoj

[← README](../README.md)

```sh
python3 -m pytest -q tests                  # testy (z kořene repozitáře)
python3 -m familiar.dock --mode dock        # daemon přímo z repozitáře (nainstalovaný musí být zastavený)
python3 -m familiar.panel                   # ukázka panelu nálady se syntetickými daty
python3 -I tools/ukazky.py                  # animované ukázky do README
python3 -m familiar.skin muj-skin --nahled /tmp/nahled.png     # kontrola a náhled skinu
python3 -m familiar.skin_export ~/.local/share/familiar/skins/muj-skin   # Robo-kun jako balíček skinu
```

`familiar demo ID` přehraje nahrávku session z `~/.local/share/familiar/replays/` (z fáze
0, nahrávání je teď vypnuté). Demo běží vždy v docku a živý daemon neovlivní:
volby z nabídky platí jen za běhu dema a opravy z panelu nálady se neukládají. Rozdělení do
modulů: `emit` (hook), `adapters/claude_code` (událost), `hub` + `fsm` + `mood` + `topic`
(stav postaviček), `dock` (Qt renderer, socket), `okna` (backend oken), `kwin` + `perch.js` (KDE),
`x11` + `rozmisteni` (X11), `gnome` + `extras/gnome-shell/` (rozšíření GNOME Shellu), `skin`,
`config`, `nabidka`, `nastaveni`, `editor` + `skin_edit` (editor familiárů), `panel`, `tune`, `install`, `doctor`.
