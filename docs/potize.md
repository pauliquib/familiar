# Řešení potíží

[← README](../README.md)

- **Začni s `familiar doctor`.** Každá kontrola vypíše OK nebo CHYBA a důvod.
- **Log** je `~/.local/state/familiar/familiar.log`, rotuje se po 512 kB a drží 3 starší
  soubory.
- **Postavička se neukáže:** zkontroluj, že daemon běží (`familiar doctor`), a spusť novou
  session `claude`, protože hooky platí až v nových session. Ověř hooky v
  `~/.claude/settings.json` (`familiar install` je doplní).
- **Postavička nesedí na okně terminálu:**
  - Záleží na prostředí, viz [Prostředí](instalace.md#prostředí). Doctor ukáže backend oken a jeho
    kontroly: na KDE, jestli je nahraný KWin skript `familiar-perch` (chyby KWin skriptu najdeš
    v `journalctl --user`), na X11 správce oken s EWMH, na GNOME rozšíření (chyby v
    `journalctl --user` u `gnome-shell`).
  - Když perch nejde spustit, familiar přepne do docku.
  - Terminál musí být v `okno.terminaly` (změna platí pro nové postavičky).
  - Umístění na titulku nastavíš klíči `okno.strana` a `okno.odsazeni`. Výchozí odsazení se v KDE
    spočítá z tlačítek lišty (`kwinrc` `ButtonsOnRight`, velikost z `breezerc`), jinde je 120 px.
- **Chybí ikona v liště:** doctor ukáže, jestli je lišta dostupná a ikona registrovaná. Bez
  lišty nabídku otevřeš pravým tlačítkem na postavičce.
- **Emitter** (`familiar-emit`) se spouští při každém hooku. Nikdy nic nevypíše, vždy
  skončí s kódem 0 a nikdy nečeká na daemon (když daemon neběží, událost se zahodí). Režie
  je naměřená kolem 20–22 ms na hook, maximum 25 ms (doctor ji měří, limit je 30 ms).
  Při obrovském vstupu hooku (8 MB) je to ~40 ms a při 32 MB ~62 ms. Většinu tohoto času
  zabere samotný přenos rourou.
- **Přerušení klávesou Esc** nemá hook. Daemon ho pozná z transcriptu session, který čte
  každých 0,75 s, takže postavička na Esc reaguje se zpožděním až 0,75 s.
