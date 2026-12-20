# familiar: příkazová řádka (run, demo, replay, doctor, install, uninstall, config, nastaveni, editor, titulky,
# titulek, skins, skin-import, tune, statistiky, zvuky, upgrade, stop).
# Qt se importuje až v podpříkazech, které ho potřebují.
import argparse, os, shutil, signal, subprocess, sys, time

from familiar import __version__, paths


def add_daemon_args(ap, demo):
    """Volby daemonu; sdílí je `familiar run/demo` i `python -m familiar.dock`.
    demo: None = bez dema, "flag" = volba --demo ID, "positional" = povinné ID."""
    ap.add_argument("--mode", choices=("auto", "perch", "dock"), default=None,
                    help="perch = na okně terminálu (KDE), dock = jedno okno; bez volby podle configu (rezim)")
    if demo is None:
        return
    if demo == "flag":
        ap.add_argument("--demo", metavar="SESSION", help="přehrát nahrávku (začátek id)")
    else:
        ap.add_argument("demo", metavar="ID", help="začátek id nahrávky")
    ap.add_argument("--speed", type=float, default=1.0, help="zrychlení dema")
    ap.add_argument("--gap", type=float, default=4.0, help="nejdelší pauza v demu, s")


def cmd_run(args):
    from familiar import dock
    os.chdir(paths.home())      # nedržet pracovní adresář (třeba výměnný disk s repem)
    args.demo = None
    dock.run(args)


def cmd_demo(args):
    from familiar import dock
    dock.run(args)


def cmd_replay(args):
    from familiar import replay
    replay.report(args)


def cmd_doctor(args):
    from familiar import doctor
    return doctor.main()


def cmd_install(args):
    from familiar import install
    install.install(dry=args.dry_run, autostart=args.autostart, source=args.source, via=args.via,
                    povoleni=args.povoleni, agents=args.agents, gnome_rozsireni=args.gnome_rozsireni)


def cmd_uninstall(args):
    from familiar import install
    install.uninstall(dry=args.dry_run, agents=args.agents)


def cmd_config(args):
    from familiar import config
    return config.cli(args)


def cmd_nastaveni(args):
    """Dialog nastavení samostatně (běžící daemon změnu přenačte sám)."""
    from familiar import nastaveni
    print("uloženo" if nastaveni.otevri() else "zrušeno")


def cmd_editor(args):
    """Dialog nastavení otevřený na záložce Editor familiárů (s volbou id rovnou ten skin)."""
    from familiar import nastaveni
    print("uloženo" if nastaveni.otevri(zalozka=nastaveni.EDITOR, skin_id=args.id) else "zavřeno")


def cmd_titulky(args):
    """Editor stylů titulků oken (samostatné okno; běžící daemon změny přenačte sám)."""
    from familiar import titulek_editor
    return titulek_editor.main(args)


def najdi_claude():
    """pid procesu claude, kterému patří titulek z `familiar titulek`: předek tohoto procesu
    (comm == "claude", tak to funguje i z `! familiar titulek …` uvnitř Claude Code), jinak
    nejnovější claude na stejném tty, jinak None."""
    from familiar import hub
    pid, hloubka = os.getpid(), 0
    while pid and pid > 1 and hloubka < 40:
        st = hub._stat(pid)
        if st is None:
            break
        if st[0] == "claude":
            return pid
        pid, hloubka = st[1], hloubka + 1
    tty = hub.tty_of(os.getpid())
    if not tty:
        return None
    for n in sorted(hub.pids(), reverse=True):
        st = hub._stat(n)
        if st is not None and st[0] == "claude" and hub.tty_of(n) == tty:
            return n
    return None


def cmd_titulek(args):
    """Titulek jednoho okna (přepis pro proces claude, titulek.Prepisy): pevný text, šablona nebo
    styl; běžící daemon změnu převezme do půl sekundy."""
    from familiar import config, titulek
    if args.pid is not None:
        from familiar import hub
        if args.pid <= 0 or hub._stat(args.pid) is None:
            sys.exit(f"CHYBA: proces {args.pid} neběží")
        pid = args.pid
    else:
        pid = najdi_claude()
        if pid is None:
            sys.exit("CHYBA: proces claude nenalezen (ani nad tímto procesem, ani na stejném terminálu).\n"
                     "Spusť příkaz v terminálu s Claude Code (třeba `! familiar titulek \"Text\"` přímo v něm),\n"
                     "nebo zadej --pid PID procesu claude.")
    zmeny = {}
    if args.text is not None:
        zmeny["text"] = args.text.strip() or None
    if args.sablona is not None:
        zmeny["sablona"] = args.sablona.strip() or None
        for pole in titulek.nezname_pole(args.sablona):
            print(f"pozor: neznámé pole {{{pole}}} zůstane v titulku doslovně "
                  f"(pole: {' '.join('{' + p + '}' for p in titulek.POLE)})")
    if args.styl is not None and args.styl:
        chyby = []
        if not titulek.ID_RE.fullmatch(args.styl) or titulek.nacti_styl(args.styl, chyby) is None:
            sys.exit(f"CHYBA: styl {args.styl!r} neexistuje, k dispozici: {', '.join(titulek.styly([]))}")
    if args.styl is not None:
        zmeny["styl"] = args.styl or None
    if args.zpet and zmeny:
        sys.exit("CHYBA: --zpet ruší celý přepis, nejde kombinovat s textem, --sablona ani --styl")
    p = titulek.Prepisy()
    p.nacti()
    if args.zpet:
        if not p.zrus(pid):
            sys.exit(f"CHYBA: přepisy nejde zapsat do {p.cesta}")
        print(f"titulek procesu claude {pid}: zpět na výchozí")
    elif zmeny:
        if not p.nastav(pid, **zmeny):
            sys.exit(f"CHYBA: přepisy nejde zapsat do {p.cesta}")
        print(f"titulek procesu claude {pid}: " + ", ".join(
            f"{k} {'zrušen' if v is None else repr(v)}" for k, v in zmeny.items()))
    if args.ukaz or not (zmeny or args.zpet):
        _ukaz_titulek(pid, p.pro(pid), config.load())
    return 0


def _ukaz_titulek(pid, prepis, cfg):
    """--ukaz: přepis okna a nastavení, které z něj a z configu platí."""
    from familiar import titulek
    t = cfg["titulek"]
    print(f"proces claude {pid}")
    if prepis:
        for k in titulek.POLE_PREPISU:
            if k in prepis:
                print(f"  přepis {k}: {prepis[k]}")
    else:
        print("  přepis: žádný")
    sid = prepis.get("styl") or t["styl"]
    styl = titulek.nacti_styl(sid, []) if titulek.ID_RE.fullmatch(sid) else None
    print(f"  platí styl: {sid}" + (f" ({styl['nazev']})" if styl else " – neexistuje, kreslí se nativni"))
    if prepis.get("text"):
        print(f"  platí text: {prepis['text']} (pevný, šablona se nepoužije)")
    else:
        print(f"  platí šablona: {prepis.get('sablona') or t['sablona']}")
    print(f"  [titulek] zapnuto {'ano' if t['zapnuto'] else 'ne'}, prepsat {'ano' if t['prepsat'] else 'ne'}, "
          f"animace {'ano' if t['animace'] else 'ne'} ({_cesta_configu()})")
    if not t["zapnuto"]:
        print("  pozor: překryv titulku je vypnutý ([titulek] zapnuto = false, nabídka postavičky → Titulek)")


def _cesta_configu():
    from familiar import config
    return config._short(paths.config_file())


def cmd_tune(args):
    from familiar import tune
    return tune.main(args.args)


def cmd_skins(args):
    """Dostupné skiny; * = zvolený v configu. Každý se zkusí načíst, vadný ukáže chybu."""
    from familiar import config, skin
    chosen, bad = config.load()["skin"], 0
    for sid, name, source in skin.available():
        s = skin.load(sid)
        print(f"{'*' if sid == chosen else ' '} {sid:16} {name:30} {source}")
        if s.error:
            bad += 1
            print(f"    CHYBA: {s.error}")
    print(f"\nzměna: skin = \"<id>\" v {paths.config_file()} (projeví se za běhu)")
    return 1 if bad else 0


def cmd_skin_import(args):
    """Skin z exportu Aseprite (PNG + JSON) nebo souboru .aseprite do uživatelských skinů."""
    from familiar import skin, skin_import
    try:
        dest, report, warn = skin_import.importuj(args.soubor, args.id, args.mapa, args.prepsat)
    except skin.SkinError as e:
        print(f"CHYBA: {e}", file=sys.stderr)
        return 1
    for w in warn:
        print(f"pozor: {w}")
    for state, (tag, derived) in report.items():
        print(f"  {state:10} {tag}{'  (odvozeno z idle)' if derived else ''}")
    sid = os.path.basename(dest)
    print(f"skin {sid!r} vytvořen v {dest}")
    if args.nahled:
        skin.save_preview(skin.load(sid), args.nahled)
        print(f"náhled: {args.nahled}")
    print(f'použití: skin = "{sid}" v {paths.config_file()}')
    return 0


def cmd_statistiky(args):
    """Dnešek a týden z uložených souborů (bez daemonu; daemon ukládá jednou za [statistiky] ukladat_s).
    Jen čte: nic nezapíše ani vadný soubor neodloží."""
    import json
    from familiar import config, progress, stats
    data = stats.prehled(stats.Statistiky(zalohovat=False), progress.Postup(zalohovat=False), config.load().data)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=1))
        return 0
    from familiar.stats import DNY, cas

    def radek(d):
        return (f"session {d['session']} · prompty {d['prompty']} · nástroje {d['volani']} · chyby {d['chyby']} · "
                f"aktivní {cas(d['aktivni_s'])}")
    d, t, p = data["dnes"], data["tyden"], data["postup"]
    print(f"Dnes {data['datum']}: {radek(d)}")
    top = sorted(d["nastroje"].items(), key=lambda x: (-x[1], x[0]))[:5]
    if top:
        print("  nejčastější nástroje: " + ", ".join(f"{k} {v}" for k, v in top))
    print(f"\nTýden {t['od']} – {t['do']}: {radek(t['soucet'])}")
    for jm, den in zip(DNY, t["dny"]):
        print(f"  {jm} {den['datum'][5:]}  prompty {den['prompty']:4}  nástroje {den['volani']:5}  "
              f"aktivní {cas(den['aktivni_s']):>12}")
    odem = sum(u["odemceno"] for u in p["uspechy"])
    print(f"\nÚroveň {p['uroven']} ({p['xp']} XP, do další {p['do_dalsi']}) · úspěchy {odem}/{len(p['uspechy'])} · "
          f"doplňky {sum(x['odemceno'] for x in p['doplnky'])}/{len(p['doplnky'])}")
    print(f"(z {config._short(stats.soubor())}; běžící daemon ukládá nejvýš jednou za minutu)")
    return 0


def _prehraj_cli(cesta, hlasitost):
    """Přehraje WAV a počká na konec: pw-play/paplay, jinak QSoundEffect. False = nejde."""
    from familiar import upozorneni
    for prog in ("pw-play", "paplay"):
        if shutil.which(prog):
            return subprocess.call(upozorneni.prikaz_prehrani(prog, cesta, hlasitost)) == 0
    if upozorneni._qt_zvuk() is None:
        if os.name == "nt":
            import winsound
            winsound.PlaySound(cesta, winsound.SND_FILENAME | winsound.SND_NODEFAULT)
            return True
        return False
    from PySide6.QtCore import QCoreApplication, QUrl
    app = QCoreApplication.instance() or QCoreApplication([])
    eff = upozorneni._qt_zvuk()()
    eff.setSource(QUrl.fromLocalFile(cesta))
    eff.setVolume(max(0, min(100, hlasitost)) / 100)
    eff.play()
    konec = time.monotonic() + 3.0
    while time.monotonic() < konec and (eff.isPlaying() or eff.status() == eff.Status.Loading):
        app.processEvents()
        time.sleep(0.01)
    return True


class _CliPrehravac:
    def prehraj(self, cesta, hlasitost):
        print(f"  ▶ {cesta} ({hlasitost} %)", flush=True)
        return _prehraj_cli(cesta, hlasitost)


def cmd_zvuky(args):
    """Seznam zvuků (co znamenají, jak zní, zda je profil hraje) a jejich zkouška (docs/zvuky.md)."""
    from familiar import config, zvuky_prehled as zp
    cfg = config.load().data
    n = zp.nastaveni(cfg)
    sada = args.sada or n["sada"]
    vsechny = list(config.DRUHY_UPOZORNENI) + list(config.DRUHY_ZVUKU)
    if args.prehraj or args.vse:
        druhy = vsechny if args.vse else args.prehraj
        nezname = [d for d in druhy if d not in vsechny]
        if nezname:
            sys.exit(f"CHYBA: neznámý druh {', '.join(nezname)}; seznam: familiar zvuky --seznam")
        prehled = zp.ZvukovyPrehled(cfg, _CliPrehravac())
        if args.hlas is not None:     # vyzkoušet hlas okna: falešná session s daným hlasem
            prehled.nast["hlas_okna"] = True
            rel = prehled._rel("zkouska")
            rel.hlas = args.hlas % len(zp.HLASY)
            if args.pan is not None:
                rel.pozice = (max(-1.0, min(1.0, args.pan)) + 1) / 2
        for druh in druhy:
            co, jak = zp.POPIS.get(druh, (druh, ""))
            print(f"{druh}: {co} – {jak}")
            if not prehled.zahraj(druh, "zkouska" if args.hlas is not None else None, uroven=args.uroven, sada=sada):
                print("  (nepřehráno: chybí zvuk nebo přehrávač, viz familiar doctor)")
            if args.vse:
                time.sleep(0.6)
        return 0
    uroven = zp.UROVEN_PROFILU.get(n["profil"], 1)
    print(f"Profil {n['profil']}, sada {sada}, hlasitost {n['hlasitost']} % (průběh {n['hlasitost_prubehu']} %)"
          + ("" if n["zvuky"] else " – zvuky upozornění jsou vypnuté") + "\n")
    nazvy = {zp.DULEZITE: "důležité", zp.PRUBEH: "průběh", zp.TEP: "tep"}
    for druh in vsechny:
        kat = zp.KATEGORIE[druh]
        zapnuty = druh in (n["druhy_upozorneni"] if druh in config.DRUHY_UPOZORNENI else n["druhy"])
        hraje = n["zvuky"] and zapnuty and zp.UROVEN_KATEGORIE[kat] <= uroven
        co, jak = zp.POPIS.get(druh, (druh, ""))
        print(f"{'♪' if hraje else ' '} {druh:15} {nazvy[kat]:9} {co} – {jak}")
    print("\n♪ = v tomto profilu hraje. Přehrát: familiar zvuky --prehraj DRUH [--sada S] [--hlas N],"
          " všechno: --vse. Význam zvuků: docs/zvuky.md")
    return 0


def cmd_upgrade(args):
    """Přeinstaluje z uloženého zdroje přes install.sh (ten spustí i `familiar install`)."""
    from familiar import install
    rec = install.read_record()
    src = rec.get("source")
    if not src:
        sys.exit("CHYBA: neznám zdroj instalace, spusť install.sh z repozitáře")
    script = os.path.join(src, "install.ps1" if os.name == "nt" else "install.sh")
    if not os.path.exists(script):
        sys.exit(f"CHYBA: {script} neexistuje (je připojený disk s repozitářem?)")
    if os.name == "nt":
        cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", script] \
            + (["-Autostart"] if rec.get("autostart") else [])
    else:
        cmd = ["sh", script] + (["--autostart"] if rec.get("autostart") else [])
    print(" ".join(cmd), flush=True)
    code = subprocess.call(cmd)
    if code == 0 and paths.daemon_pid() is not None:
        print("daemon běží se starou verzí: familiar stop && familiar run")
    return code


def _stop_win(pid):
    """Windows: datagram STOP s tokenem (daemon skončí čistě), po 5 s TerminateProcess."""
    import socket
    from familiar import win
    from familiar.dock import STOP
    pt = win.cti_port(paths.sock())
    if pt is not None:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.sendto(pt[1].encode() + b"\n" + STOP, ("127.0.0.1", pt[0]))
    for _ in range(50):
        time.sleep(0.1)
        if paths.daemon_pid() is None:
            print(f"familiar (pid {pid}) ukončen")
            return 0
    os.kill(pid, signal.SIGTERM)    # na Windows TerminateProcess
    time.sleep(0.5)
    if paths.daemon_pid() is None:
        print(f"familiar (pid {pid}) ukončen násilím (nereagoval do 5 s)")
        return 0
    sys.exit(f"CHYBA: familiar (pid {pid}) neskončil")


def cmd_run_pozadi(args):
    """Windows: spustí daemon na pozadí bez konzole (familiarw.exe run, odpojený proces)."""
    from familiar import install
    if paths.daemon_pid() is not None:
        print("familiar už běží")
        return 0
    exe = install.win_exe() if os.name == "nt" else None
    cmd = [exe, "run"] if exe else [sys.executable, "-m", "familiar", "run"]
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0    # DETACHED_PROCESS | NEW_PROCESS_GROUP
    subprocess.Popen(cmd, cwd=paths.home(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True,
                     start_new_session=os.name != "nt")
    for _ in range(100):
        time.sleep(0.1)
        if paths.daemon_pid() is not None:
            print("familiar běží na pozadí")
            return 0
    sys.exit(f"CHYBA: daemon se nespustil do 10 s, podívej se do logu ({paths.data_dir()})")


def cmd_stop(args):
    pid = paths.daemon_pid()
    if pid is None:
        print("familiar neběží")
        return 0
    if pid == 0:
        sys.exit("CHYBA: daemon běží, ale nezapsal pid (starší verze), ukonči ho ručně")
    if os.name == "nt":
        return _stop_win(pid)
    os.kill(pid, signal.SIGTERM)
    for _ in range(50):     # nejvýš 5 s
        time.sleep(0.1)
        if paths.daemon_pid() is None:
            print(f"familiar (pid {pid}) ukončen")
            return 0
    sys.exit(f"CHYBA: familiar (pid {pid}) neskončil do 5 s")


def parser():
    from familiar import replay
    ap = argparse.ArgumentParser(prog="familiar", description="familiar: pixelová postavička u Claude Code")
    ap.add_argument("--version", action="version", version=f"familiar {__version__}")
    sub = ap.add_subparsers(dest="cmd", metavar="PŘÍKAZ")

    p = sub.add_parser("run", help="spustit daemon (živě z hooků)")
    add_daemon_args(p, None)
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("demo", help="přehrát nahrávku v okně")
    add_daemon_args(p, "positional")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("replay", help="souhrn nahrávek bez okna")
    replay.add_args(p)
    p.set_defaults(func=cmd_replay)

    p = sub.add_parser("doctor", help="zkontrolovat instalaci")
    p.set_defaults(func=cmd_doctor)

    p = sub.add_parser("install", help="hooky, pravidlo KWinu (KDE), spouštěč (idempotentní)")
    p.add_argument("--autostart", action="store_true", help="spouštět po přihlášení")
    p.add_argument("--dry-run", action="store_true", help="jen vypsat, co by se udělalo")
    g = p.add_mutually_exclusive_group()
    g.add_argument("--povoleni", action="store_true", default=None,
                   help="zapnout povolení (Povolit/Zamítnout) z bubliny u postavičky")
    g.add_argument("--bez-povoleni", dest="povoleni", action="store_false", default=None, help="vypnout povolení z bubliny")
    p.add_argument("--source", help=argparse.SUPPRESS)     # předává install.sh: cesta k repu
    p.add_argument("--via", choices=("uv", "pipx", "venv"), help=argparse.SUPPRESS)
    p.add_argument("--agents", metavar="SEZNAM", help="hooky dalších agentů: auto (výchozí, jen "
                   "používaní: ~/.gemini, ~/.codex), none, all, nebo gemini,codex")
    p.add_argument("--gnome-rozsireni", action="store_true",
                   help="nainstalovat rozšíření GNOME Shellu (postavičky na okně terminálu na GNOME Waylandu)")
    p.set_defaults(func=cmd_install)

    p = sub.add_parser("uninstall", help="vrátit, co udělal install")
    p.add_argument("--dry-run", action="store_true", help="jen vypsat, co by se udělalo")
    p.add_argument("--agents", metavar="SEZNAM", help="odebrat jen hooky těchto agentů (gemini,codex "
                   "nebo all), zbytek instalace nechat; auto je pak nebude znovu přidávat")
    p.set_defaults(func=cmd_uninstall)

    from familiar import config
    p = sub.add_parser("config", help="konfigurace (~/.config/familiar/config.toml)")
    config.add_args(p)
    p.set_defaults(func=cmd_config)

    p = sub.add_parser("nastaveni", help="otevřít dialog nastavení")
    p.set_defaults(func=cmd_nastaveni)

    p = sub.add_parser("editor", help="editor familiárů a jejich animací (záložka v nastavení)")
    p.add_argument("id", nargs="?", help="skin, který se otevře (výchozí zvolený v configu)")
    p.set_defaults(func=cmd_editor)

    p = sub.add_parser("titulky", help="editor stylů titulků oken (písmo, výplň, animace, šablona textu)")
    p.add_argument("--styl", metavar="ID", help="styl, který se otevře (výchozí zvolený v configu)")
    p.set_defaults(func=cmd_titulky)

    p = sub.add_parser("titulek", help="titulek tohoto okna: vlastní text, šablona nebo styl (přepis pro proces claude)")
    p.add_argument("text", nargs="?", help="pevný text titulku (\"\" = zpět na šablonu)")
    p.add_argument("--sablona", metavar="S", help="šablona jen pro toto okno (\"\" = výchozí z configu)")
    p.add_argument("--styl", metavar="ID", help="styl jen pro toto okno (\"\" = výchozí z configu)")
    p.add_argument("--zpet", action="store_true", help="zrušit přepis okna (zpět na výchozí titulek)")
    p.add_argument("--ukaz", action="store_true", help="vypsat přepis okna a nastavení, které platí")
    p.add_argument("--pid", type=int, help="pid procesu claude (výchozí: claude nad tímto procesem nebo na stejném tty)")
    p.set_defaults(func=cmd_titulek)

    p = sub.add_parser("tune", help="přesnost nálady podle oprav z panelu a návrh prahů", add_help=False)
    p.add_argument("args", nargs=argparse.REMAINDER, help="volby `familiar tune --help`")
    p.set_defaults(func=cmd_tune)

    p = sub.add_parser("skins", help="dostupné skiny (vlastní v ~/.local/share/familiar/skins/)")
    p.set_defaults(func=cmd_skins)

    p = sub.add_parser("skin-import", help="vytvořit skin z Aseprite (.aseprite nebo PNG + JSON)")
    p.add_argument("soubor", help="soubor .aseprite/.ase nebo export Export Sprite Sheet (.json/.png)")
    p.add_argument("--id", help="id skinu (výchozí podle jména souboru)")
    p.add_argument("--mapa", metavar="TOML", help="mapování tagů na stavy, viz docs/skiny.md")
    p.add_argument("--nahled", metavar="PNG", help="uložit náhled všech stavů a nálad")
    p.add_argument("--prepsat", action="store_true", help="přepsat existující skin se stejným id")
    p.set_defaults(func=cmd_skin_import)

    p = sub.add_parser("statistiky", help="dnešní a týdenní statistiky, úroveň a úspěchy (z uložených souborů)")
    p.add_argument("--json", action="store_true", help="vypsat jako JSON")
    p.set_defaults(func=cmd_statistiky)

    p = sub.add_parser("zvuky", help="zvuky upozornění a zvukového přehledu: seznam a zkouška (docs/zvuky.md)")
    p.add_argument("--seznam", action="store_true", help="vypsat druhy zvuků, co znamenají a zda hrají (výchozí)")
    p.add_argument("--prehraj", metavar="DRUH", nargs="+", help="přehrát zvuk druhu (víc druhů po sobě)")
    p.add_argument("--vse", action="store_true", help="přehrát všechny druhy po sobě")
    p.add_argument("--sada", choices=("jemne", "pipani", "priroda"), help="sada zvuků (výchozí podle configu)")
    p.add_argument("--hlas", type=int, metavar="N", help="hlas okna 0–4 (transpozice a stereo jako u N-tého okna)")
    p.add_argument("--pan", type=float, metavar="X", help="s --hlas: stereo −1 (vlevo) … 1 (vpravo) místo polohy z hlasu")
    p.add_argument("--uroven", type=int, default=1, choices=(1, 2, 3), help="naléhavost připomínky (1–3)")
    p.set_defaults(func=cmd_zvuky)

    p = sub.add_parser("upgrade", help="přeinstalovat z repozitáře, odkud byl nainstalován")
    p.set_defaults(func=cmd_upgrade)

    p = sub.add_parser("stop", help="ukončit běžící daemon")
    p.set_defaults(func=cmd_stop)
    p = sub.add_parser("start", help="spustit daemon na pozadí (bez konzole)")
    p.set_defaults(func=cmd_run_pozadi)
    return ap


def main_gui(argv=None):
    """familiarw.exe (Windows, bez konzole): bez stdout/stderr by print spadl, výstup jde do nikam."""
    if sys.stdout is None or sys.stderr is None:
        sys.stdout = sys.stderr = open(os.devnull, "w", encoding="utf-8")
    return main(argv)


def main(argv=None):
    if os.name == "nt":     # přesměrovaný výstup má kódování cp1250, znaky jako „→“ by shodily výpis
        for s in (sys.stdout, sys.stderr):
            if hasattr(s, "reconfigure"):
                s.reconfigure(errors="replace")
    ap = parser()
    args, rest = ap.parse_known_args(argv)
    if getattr(args, "func", None) is cmd_tune:
        args.args = rest + args.args        # volby tune (--soubor …) předá celé tune.main
    elif rest:
        ap.error("neznámé argumenty: " + " ".join(rest))
    if not getattr(args, "func", None):
        ap.print_help()
        return 2
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
