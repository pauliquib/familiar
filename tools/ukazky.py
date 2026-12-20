#!/usr/bin/env python3
"""Animované ukázky do README (APNG, průhledné pozadí), kreslené stejným kódem jako postavička.

python3 -I tools/ukazky.py     # zapíše docs/obrazky/stav_*.png a docs/obrazky/skin_*.png
"""
import os, struct, sys, zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from familiar import skin  # noqa: E402

CIL = os.path.join(ROOT, "docs", "obrazky")
ZOOM = 3
KLID_S = 1.2        # po jednorázové animaci (poskok, zakopnutí) chvíli klid, pak znovu

# soubor: (skin, stav, nástroj, nálada)
UKAZKY = {
    "stav_premysli": ("robokun", "thinking", None, "klid"),
    "stav_pracuje": ("robokun", "working", "Bash", "klid"),
    "stav_ceka": ("robokun", "waiting", None, "klid"),
    "stav_hotovo": ("robokun", "success", None, "radost"),
    "stav_chyba": ("robokun", "error", None, "frustrace"),
    "stav_spi": ("robokun", "sleeping", None, "klid"),
    "skin_robokun": ("robokun", "working", "Edit", "klid"),
    "skin_rubin": ("rubin", "working", "Edit", "klid"),
    "skin_vanoce": ("vanoce", "working", "Edit", "klid"),
    "skin_kvetina": ("kvetina", "working", "Edit", "klid"),
    "skin_ptacek": ("ptacek", "working", "Edit", "klid"),
    "skin_skejtak2": ("skejtak2", "working", "Bash", "klid"),
}


def snimky(s, stav, nastroj, nalada):
    """[(pixely RGBA, milisekundy)] jedné smyčky."""
    look = (nalada, None, None, 0, 0, 0)
    anim = s.anim_for(stav, nastroj)
    a = s.anims[anim]
    rada = [(anim, i, 1000 / a.fps) for i in range(a.frames)]
    if a.oneshot:
        klid = s.anim_for("idle")
        k = s.anims[klid]
        rada += [(klid, i % k.frames, 1000 / k.fps) for i in range(round(KLID_S * k.fps))]
    out = []
    for jmeno, i, ms in rada:
        px, barvy = s.render(jmeno, i, look)
        rgba = b"".join(bytes(4) if barvy[v] is None else bytes.fromhex(barvy[v][1:]) + b"\xff" for v in px)
        if out and out[-1][0] == rgba:
            out[-1] = (rgba, out[-1][1] + ms)
        else:
            out.append((rgba, ms))
    return out


def zvetsi(rgba, w, h, z):
    """Řádky PNG (bajt filtru 0 + pixely) zvětšené z-krát bez vyhlazení."""
    out = bytearray()
    for y in range(h):
        r = rgba[y * w * 4:(y + 1) * w * 4]
        out += (b"\x00" + b"".join(r[x:x + 4] * z for x in range(0, len(r), 4))) * z
    return bytes(out)


def zapis_apng(path, w, h, snimky_):
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    out = [b"\x89PNG\r\n\x1a\n", chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)),
           chunk(b"acTL", struct.pack(">II", len(snimky_), 0))]
    n = 0
    for i, (raw, ms) in enumerate(snimky_):
        out.append(chunk(b"fcTL", struct.pack(">IIIIIHHBB", n, w, h, 0, 0, round(ms), 1000, 0, 0)))
        n += 1
        data = zlib.compress(raw, 9)
        if i == 0:
            out.append(chunk(b"IDAT", data))
        else:
            out.append(chunk(b"fdAT", struct.pack(">I", n) + data))
            n += 1
    out.append(chunk(b"IEND", b""))
    with open(path, "wb") as f:
        f.write(b"".join(out))


def main():
    for jmeno, (sid, stav, nastroj, nalada) in UKAZKY.items():
        # jen skin z balíčku, ne uživatelova upravená kopie
        s = skin.PackageSkin(os.path.join(skin.PACKAGE_DIR, sid), skin.PACKAGE, skin.builtin())
        w, h = s.size
        sn = [(zvetsi(p, w, h, ZOOM), ms) for p, ms in snimky(s, stav, nastroj, nalada)]
        path = os.path.join(CIL, jmeno + ".png")
        zapis_apng(path, w * ZOOM, h * ZOOM, sn)
        print(f"{jmeno}.png {w * ZOOM}×{h * ZOOM}, {len(sn)} snímků, {os.path.getsize(path)} B")


if __name__ == "__main__":
    main()
