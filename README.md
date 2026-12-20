<div align="center">

# Pixel Familiars

**Pixelová postavička, která sedí na okně terminálu a ukazuje, co právě dělá Claude Code.**

| přemýšlí | pracuje | čeká na tebe | hotovo | chyba | spí |
|:---:|:---:|:---:|:---:|:---:|:---:|
| ![Robo-kun přemýšlí](docs/obrazky/stav_premysli.png) | ![Robo-kun píše na klávesnici](docs/obrazky/stav_pracuje.png) | ![Robo-kun mává a svítí nad ním vykřičník](docs/obrazky/stav_ceka.png) | ![Robo-kun radostně poskočí](docs/obrazky/stav_hotovo.png) | ![Robo-kun zakopne](docs/obrazky/stav_chyba.png) | ![Robo-kun spí](docs/obrazky/stav_spi.png) |

[Instalace](#instalace) · [Ovládání](docs/ovladani.md) · [Nastavení](docs/nastaveni.md) · [Řešení potíží](docs/potize.md) · [Soukromí](#soukromí)

</div>

Každá běžící session `claude` má svou postavičku. Nemusíš hlídat terminál: na první pohled vidíš,
které okno pracuje a které čeká na tvou odpověď. Umí to i s Gemini CLI a Codexem.

## Co umí

- **Činnost a nálada.** Bublina řekne „upravuje config.py“ nebo „čeká na povolení: Bash“. Výraz se
  řídí průběhem rozhovoru, klobouk jeho tématem.
- **Kontext a subagenti.** Baterka ukazuje zaplnění kontextu, každý běžící subagent má vedle
  postavičky malého pomocníka.
- **Zvuky.** Podle zvuku poznáš, co se stalo a ve kterém okně. Výchozí profil se ozve, jen když je
  hotovo, něco selhalo nebo se čeká na tebe. [Všechny zvuky](docs/zvuky.md)
- **Titulky oken.** Místo obyčejného nadpisu projekt, větev a téma, ve stylu od střídmého po hořící.
  Ve výchozím stavu vypnuto. [Titulky](docs/titulky.md)
- **Klid, když ho chceš.** Tichý režim, soustředění a noční klid.

![Titulek okna ve stylech glitch, neon, plamen a matrix, vedle jede Skejťák](docs/obrazky/titulky.png)

## Instalace

Potřebuješ Claude Code a [uv](https://docs.astral.sh/uv/); Python a knihovny si instalátor obstará.

**Linux**

```sh
git clone https://github.com/pauliquib/familiar.git && cd familiar
sh install.sh --autostart
familiar start
```

**Windows 10/11** (PowerShell)

```powershell
winget install astral-sh.uv
git clone https://github.com/pauliquib/familiar.git; cd familiar
powershell -ExecutionPolicy Bypass -File install.ps1 -Autostart
```

Potom otevři **novou** session `claude` a postavička přijde. Když ne, důvod řekne `familiar doctor`.

Instalátor přidá hooky do `~/.claude/settings.json`, původní soubor předtím zazálohuje. Hooky i další
změny vrátí `familiar uninstall`. Podrobnosti, aktualizace a instalace bez sítě: [docs/instalace.md](docs/instalace.md).

| Prostředí | Kde postavička sedí |
| --- | --- |
| KDE Plasma 6, X11, Windows | na titulku terminálu |
| GNOME na Waylandu | na titulku s [rozšířením](docs/instalace.md#prostředí), jinak v doku |
| Sway, Hyprland a jiný Wayland | v doku: všechny postavičky v jednom okně |

## Ovládání

| Jak | Co se stane |
| --- | --- |
| levý klik | přepne na terminál postavičky |
| pravý klik | nabídka: nálada, statistiky, titulek, skin, nastavení |
| pohlazení myší | srdíčko |
| `familiar nastaveni` | dialog nastavení |
| `familiar doctor` | kontrola, že všechno běží |

Nastavení leží v `~/.config/familiar/config.toml` a změny platí hned. Další možnosti:
[ovládání a příkazy](docs/ovladani.md), [všechny volby](docs/nastaveni.md).

## Skiny

| Robo-kun | Rubín | Vánoce | Květina | Ptáček | Skejťák |
|:---:|:---:|:---:|:---:|:---:|:---:|
| ![Robo-kun](docs/obrazky/skin_robokun.png) | ![Robo-kun Rubín](docs/obrazky/skin_rubin.png) | ![Vánoční Robo-kun](docs/obrazky/skin_vanoce.png) | ![Květina](docs/obrazky/skin_kvetina.png) | ![Ptáček](docs/obrazky/skin_ptacek.png) | ![Skejťák](docs/obrazky/skin_skejtak2.png) |

Robo-kun má ještě šest dalších barev. Vlastní postavičku nakreslíš ve vestavěném editoru
(`familiar editor`) nebo v Aseprite: [jak na skin](docs/skiny.md).

## Soukromí

Familiar nic neposílá na síť. Texty promptů vyhodnotí v paměti a zahodí, na disk ukládá jen
nastavení, statistiky, log bez textů a zálohy. [Co přesně čte a ukládá](docs/soukromi.md)

## Další dokumentace

[Povolení z bubliny](docs/povoleni.md) · [Gemini CLI a Codex](docs/agenti.md) · [Vývoj](docs/vyvoj.md) ·
[Návrh a model nálady](pixel-familiars-koncept.md)

## Licence

Kód [MIT](LICENSE), grafika [CC BY 4.0](LICENSES/CC-BY-4.0.txt) (uveď „Pixel Familiars (Pavel Švec)“ a odkaz
na tento repozitář), zvuky CC0.
