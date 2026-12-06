# Generátor zvuků upozornění a zvukového přehledu: krátké pixelové zvuky syntetizované kódem.
#
#   python3 -I tools/zvuky.py [cílový adresář]      (výchozí familiar/zvuky)
#
# Syntéza sama je ve familiar/synteza.py (daemon z ní za běhu vyrábí varianty s hlasem
# okna: transpozice a stereo posun). Sem patří jen zápis balíčkových souborů: každá sada
# (pipani, jemne, priroda) má zvuk pro každý druh, WAV 16 bit mono 22 050 Hz, důležitá
# upozornění nejvýš 0,6 s, průběhové zvuky kratší. Bez náhody: stejný kód = stejné soubory.
# Vlastní dílo projektu, CC0 1.0.
import argparse, os, sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO)
from familiar import synteza  # noqa: E402  (spouští se i jako samostatný skript s -I)

RATE, PEAK = synteza.RATE, synteza.PEAK
DRUHY = synteza.DRUHY
SADY = {s: (lambda s=s: synteza.sada(s)) for s in synteza.SADY}

CREDITS = """Zvuky upozornění a zvukového přehledu – Pixel Familiars

Vlastní dílo projektu Pixel Familiars, syntetizované kódem (familiar/synteza.py, tools/zvuky.py).
Licence: Creative Commons Zero v1.0 Universal (CC0 1.0), public domain
         https://creativecommons.org/publicdomain/zero/1.0/

Sady: pipani (8-bit čtverec), jemne (zvonky), priroda (dřevo, kapky, zvonkohra, ptáci, vítr).
Varianty s hlasem okna (transpozice, stereo) vyrábí daemon za běhu do ~/.cache/familiar/zvuky/.
Znovu vygeneruje: python3 -I tools/zvuky.py
"""


def export(dest):
    for sada in synteza.SADY:
        os.makedirs(os.path.join(dest, sada), exist_ok=True)
        for druh in DRUHY:
            with open(os.path.join(dest, sada, f"{druh}.wav"), "wb") as f:
                f.write(synteza.wav_druhu(sada, druh))
    with open(os.path.join(dest, "CREDITS.txt"), "w", encoding="utf-8") as f:
        f.write(CREDITS)


def main(argv=None):
    ap = argparse.ArgumentParser(description="zvuky upozornění syntetizované kódem")
    ap.add_argument("dest", nargs="?", default=os.path.join(REPO, "familiar", "zvuky"))
    args = ap.parse_args(argv)
    export(args.dest)
    print(f"zvuky zapsány do {args.dest}", file=sys.stderr)


if __name__ == "__main__":
    main()
