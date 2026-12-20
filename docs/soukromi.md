# Soukromí

[← README](../README.md)

- **Žádná síť.** Emitter pošle daemonu jeden datagram přes lokální Unix socket
  (`$XDG_RUNTIME_DIR/familiar.sock`, bez něj soukromý `/tmp/familiar-<uid>`), na Windows přes
  UDP na 127.0.0.1 s tajným tokenem. Datagram
  obsahuje:
  - typ události, id session, cestu k transcriptu, pracovní adresář a jméno nástroje,
  - text promptu (nejvýš 2000 znaků), prvních 200 znaků příkazu Bash a text chyby
    (nejvýš 500 znaků),
  - pro bublinu s činností jméno souboru bez cesty a prvních 40 znaků vzoru hledání
    (Grep, Glob).

  Vstup a výstup nástrojů se neposílá.
- **Texty se nikam neukládají.** Daemon je vyhodnotí v paměti (nálada, téma, opakování)
  a zahodí. Z transcriptu čte jen nové bajty a hledá v nich značku přerušení. Pamatuje si
  jen pozici v souboru.
- **Na disk se ukládá:**
  - config,
  - log. Při běžném běhu v něm je jen start a konec, verze, režim, skin, provozní
    události (přenačtení configu, změny z nabídky, opravy nálady, uspání) a chyby.
    Bezpečný výtah dat hooku (druh události, jméno nástroje, u promptu, příkazu a chyby
    jen délka, nikdy text) se zapíše jen při chybě zpracování zprávy hooku,
  - denní statistiky, úroveň a úspěchy: jen čísla a názvy nástrojů, nikdy text promptu, příkaz
    ani cesta,
  - opravy z panelu nálady (`opravy.jsonl`, práva 0600: štítky, valence a aktivace,
    číselné signály a čas),
  - zálohy souborů, které měnil instalátor.
