# Windows: procesy (Toolhelp snapshot místo /proc), okna (user32 + DWM místo X11/EWMH),
# jediná instance daemonu (pojmenovaný mutex místo flock) a spojení emitter → daemon
# (UDP na 127.0.0.1 s tajným tokenem místo Unix socketu). Jen ctypes, bez Qt.
#
# Model okna = slovník s klíči oken KWinu jako u x11.Spojeni (familiar/rozmisteni.py).
# Win32 vrací fyzické pixely (proces Qt je per-monitor DPI aware); převod na logické
# souřadnice Qt dodá volající (okna.Win) jako funkci prevod(rect) → rect.
import ctypes, os, time

from ctypes import wintypes as wt

WIN = os.name == "nt"

# procesy terminálů na Windows (jméno .exe malými písmeny, bez přípony)
TERMINALY = {"wezterm-gui", "windowsterminal", "alacritty", "kitty", "tabby", "hyper", "mintty",
             "conemu64", "conemu", "fluentterminal.app", "warp"}
# procesy, které Claude Code (nebo spouštěč hooku) dá mezi sebe a emitter
SKOREPINY = {"bash", "sh", "dash", "zsh", "fish", "cmd", "powershell", "pwsh", "familiar-emit",
             "python", "python3", "pythonw", "uv", "uvx", "conhost", "env"}
AGENTI = {"claude", "node", "gemini", "codex"}
MUTEX = "Local\\familiar-daemon"
SNAPSHOT_S = 0.2    # seznam procesů (a oken konzolí) se znovu čte nejvýš takhle často
# Windows Terminal: jeden proces vlastní všechna okna a skořápku spuštěnou mimo něj jen převezme
# (výchozí terminál), takže nebývá mezi předky. Okno se pozná přes neviditelné PseudoConsoleWindow
# každé záložky: patří procesu, který konzoli založil, a jeho vlastník (GW_OWNER) je okno terminálu.
WT_OKNO, WT_LISTA, WT_PROCES = "CASCADIA_HOSTING_WINDOW_CLASS", "DRAG_BAR_WINDOW_CLASS", "windowsterminal"
WT_TLACITKA = 138       # minimalizovat, maximalizovat, zavřít: 3 × 46 px vpravo na liště (bez měřítka)
PSEUDO_OKNO, KONZOLE_OKNO = "PseudoConsoleWindow", "ConsoleWindowClass"

if WIN:
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    u32 = ctypes.WinDLL("user32", use_last_error=True)
    try:
        dwm = ctypes.WinDLL("dwmapi")
    except OSError:
        dwm = None

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [("dwSize", wt.DWORD), ("cntUsage", wt.DWORD), ("th32ProcessID", wt.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wt.DWORD),
                    ("cntThreads", wt.DWORD), ("th32ParentProcessID", wt.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wt.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    class MONITORINFOEXW(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT), ("rcWork", wt.RECT),
                    ("dwFlags", wt.DWORD), ("szDevice", ctypes.c_wchar * 32)]

    k32.CreateToolhelp32Snapshot.restype = wt.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [wt.DWORD, wt.DWORD]
    k32.Process32FirstW.argtypes = k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    k32.CloseHandle.argtypes = [wt.HANDLE]
    k32.OpenProcess.restype = wt.HANDLE
    k32.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
    k32.GetExitCodeProcess.argtypes = [wt.HANDLE, ctypes.POINTER(wt.DWORD)]
    k32.CreateMutexW.restype = wt.HANDLE
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]
    k32.OpenMutexW.restype = wt.HANDLE
    k32.OpenMutexW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
    k32.GetCurrentThreadId.restype = wt.DWORD

    WNDENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    MONITORENUMPROC = ctypes.WINFUNCTYPE(wt.BOOL, wt.HMONITOR, wt.HDC, ctypes.POINTER(wt.RECT), wt.LPARAM)
    u32.EnumWindows.argtypes = [WNDENUMPROC, wt.LPARAM]
    u32.EnumDisplayMonitors.argtypes = [wt.HDC, ctypes.c_void_p, MONITORENUMPROC, wt.LPARAM]
    u32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFOEXW)]
    u32.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
    u32.FindWindowExW.restype = wt.HWND
    for _f in ("IsWindow", "IsWindowVisible", "IsIconic", "IsZoomed", "SetForegroundWindow", "BringWindowToTop"):
        getattr(u32, _f).argtypes = [wt.HWND]
    u32.GetWindowLongW.argtypes = [wt.HWND, ctypes.c_int]
    u32.GetWindowLongW.restype = ctypes.c_long
    u32.GetWindow.argtypes = [wt.HWND, wt.UINT]
    u32.GetWindow.restype = wt.HWND
    u32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
    u32.GetWindowThreadProcessId.restype = wt.DWORD
    u32.GetWindowTextLengthW.argtypes = [wt.HWND]
    u32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
    u32.GetWindowRect.argtypes = u32.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
    u32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
    u32.GetForegroundWindow.restype = wt.HWND
    u32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
    u32.AttachThreadInput.argtypes = [wt.DWORD, wt.DWORD, wt.BOOL]
    u32.keybd_event.argtypes = [wt.BYTE, wt.BYTE, wt.DWORD, ctypes.c_size_t]
    if dwm is not None:
        dwm.DwmGetWindowAttribute.argtypes = [wt.HWND, wt.DWORD, ctypes.c_void_p, wt.DWORD]


# --- procesy -------------------------------------------------------------------------------

_cache = {"cas": float("-inf"), "procesy": {}}


def _jmeno(exe):
    exe = exe.lower()
    return exe[:-4] if exe.endswith(".exe") else exe


def procesy(cerstve=False):
    """{pid: (jméno bez .exe malými písmeny, pid rodiče)} všech procesů (krátce z cache)."""
    now = time.monotonic()
    if not cerstve and now - _cache["cas"] < SNAPSHOT_S:
        return _cache["procesy"]
    out = {}
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)     # TH32CS_SNAPPROCESS
    if snap in (None, wt.HANDLE(-1).value):
        return _cache["procesy"]
    try:
        e = PROCESSENTRY32W()
        e.dwSize = ctypes.sizeof(e)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            out[e.th32ProcessID] = (_jmeno(e.szExeFile), e.th32ParentProcessID)
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    _cache.update(cas=now, procesy=out)
    return out


def stat(pid):
    """(jméno, pid rodiče), nebo None (proces neběží)."""
    return procesy().get(pid) or procesy(cerstve=True).get(pid)


def pids():
    return list(procesy(cerstve=True))


def bezi(pid):
    """Žije proces pid? (OpenProcess + kód ukončení; cizí chráněné procesy podle snapshotu.)"""
    if not pid:
        return False
    h = k32.OpenProcess(0x1000, False, int(pid))     # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return int(pid) in procesy(cerstve=True)
    try:
        code = wt.DWORD()
        return bool(k32.GetExitCodeProcess(h, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
    finally:
        k32.CloseHandle(h)


def predci(pid, hloubka=12):
    """[(pid, jméno)] od pid nahoru (bez System Idle/System)."""
    out, tab, videno = [], procesy(cerstve=True), set()
    while pid and pid > 4 and hloubka and pid not in videno:
        videno.add(pid)
        st = tab.get(pid)
        if st is None:
            break
        out.append((pid, st[0]))
        pid, hloubka = st[1], hloubka - 1
    return out


def agent_pid(pid):
    """Proces agenta nad emitterem: přeskočí skořápky a spouštěče (bash z Git Bash, cmd,
    familiar-emit.exe, python), které Claude Code dá mezi sebe a hook."""
    for p, jmeno in predci(pid):
        if jmeno not in SKOREPINY:
            return p
    return pid


_konzole_cache = {"cas": float("-inf"), "okna": {}}


def _okna_trid(*tridy):
    """[(hwnd, třída)] oken nejvyšší úrovně s některou z tříd."""
    out, buf = [], ctypes.create_unicode_buffer(256)

    def cb(h, lp):
        if h and u32.GetClassNameW(h, buf, 256) and buf.value in tridy:
            out.append((h, buf.value))
        return True
    u32.EnumWindows(WNDENUMPROC(cb), 0)
    return out


def _trida_okna(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    u32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def konzole(cerstve=False):
    """{pid procesu, který založil konzoli: hwnd okna, ve kterém je vidět}: záložky Windows
    Terminalu (PseudoConsoleWindow → vlastník) a samostatná okna konzole (krátce z cache)."""
    now = time.monotonic()
    if not cerstve and now - _konzole_cache["cas"] < SNAPSHOT_S:
        return _konzole_cache["okna"]
    out = {}
    for h, trida in _okna_trid(PSEUDO_OKNO, KONZOLE_OKNO):
        if trida == PSEUDO_OKNO:
            cil = u32.GetWindow(h, 4)       # GW_OWNER
            if not cil or _trida_okna(cil) != WT_OKNO:
                continue
        elif u32.IsWindowVisible(h):
            cil = h
        else:
            continue
        p = wt.DWORD()
        u32.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value:
            out[p.value] = cil
    _konzole_cache.update(cas=now, okna=out)
    return out


def id_okna(hwnd):
    """Identita terminálu určeného oknem, ne procesem: záporné hwnd (s pid se nesplete)."""
    return -int(hwnd)


def okno_terminalu(pid, terminaly):
    """id_okna okna, ve kterém je vidět konzole založená procesem pid (záložka Windows Terminalu,
    samostatné okno konzole), nebo None. Předky prochází hub.find_terminal."""
    hwnd = konzole().get(pid)
    if hwnd and (WT_PROCES in terminaly or _trida_okna(hwnd) != WT_OKNO):
        return id_okna(hwnd)
    return None


def tty_of(pid, terminaly):
    """Náhrada tty: proces, který založil konzoli, nebo proces přímo pod terminálem (skořápka
    v panelu/záložce), nebo 0. Dva procesy claude ve stejné záložce mají stejnou; v jiné jinou."""
    pred, okna = None, konzole()
    for p, jmeno in predci(pid):
        if p in okna:
            return p
        if jmeno in terminaly:
            return pred or 0
        pred = p
    return 0


# --- jediná instance daemonu ---------------------------------------------------------------

_mutex = None


def zamkni():
    """Pojmenovaný mutex daemonu; False = jiný daemon už běží. Mutex zaniká se smrtí procesu."""
    global _mutex
    h = k32.CreateMutexW(None, False, MUTEX)
    if not h:
        return False
    if ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
        k32.CloseHandle(h)
        return False
    _mutex = h
    return True


def zamceno():
    """Běží daemon (drží mutex)?"""
    h = k32.OpenMutexW(0x00100000, False, MUTEX)     # SYNCHRONIZE
    if not h:
        return False
    k32.CloseHandle(h)
    return True


# --- spojení emitter → daemon --------------------------------------------------------------

def novy_token():
    import secrets
    return secrets.token_hex(16)


def zapis_port(cesta, port, token):
    tmp = f"{cesta}.tmp{os.getpid()}"
    with open(tmp, "w", encoding="ascii") as f:
        f.write(f"{port} {token}\n")
    os.replace(tmp, cesta)


def cti_port(cesta):
    """(port, token) z souboru daemonu, nebo None."""
    try:
        with open(cesta, encoding="ascii") as f:
            port, token = f.read().split()[:2]
        return int(port), token
    except (OSError, ValueError):
        return None


# --- okna ----------------------------------------------------------------------------------

GWL_STYLE, GWL_EXSTYLE, GW_OWNER = -16, -20, 4
WS_EX_TOOLWINDOW, WS_EX_TOPMOST, WS_EX_NOACTIVATE = 0x80, 0x8, 0x08000000
WS_CAPTION, WS_POPUP = 0x00C00000, 0x80000000
DWMWA_EXTENDED_FRAME_BOUNDS, DWMWA_CLOAKED = 9, 14
SHELL = {"Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd"}


def _rect(r):
    return [r.left, r.top, r.right - r.left, r.bottom - r.top]


def monitory():
    """[(zařízení "\\\\.\\DISPLAY1", [x, y, š, v] fyzicky)] všech obrazovek."""
    out = []

    def cb(hmon, hdc, rc, lp):
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(mi)
        if u32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            out.append((mi.szDevice, _rect(mi.rcMonitor)))
        return True
    u32.EnumDisplayMonitors(None, None, MONITORENUMPROC(cb), 0)
    return out


class Spojeni:
    """Stav oken plochy Windows se stejným rozhraním jako x11.Spojeni (pro okna.X11Umistovac)."""
    ok = True

    def __init__(self, prevod=None):
        self.prevod = prevod or (lambda g: {"x": g[0], "y": g[1], "width": g[2], "height": g[3]})
        self._tridy = {}

    def zavri(self):
        pass

    # --- jednotlivé okno ---

    def pid(self, hwnd):
        p = wt.DWORD()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(p))
        return p.value

    def ident(self, hwnd):
        """Čím se okno páruje s Familiar.term: okna Windows Terminalu a konzole svým id_okna
        (všechna okna terminálu má jeden proces), ostatní pid procesu."""
        return id_okna(hwnd) if self.trida(hwnd) in (WT_OKNO, KONZOLE_OKNO) else self.pid(hwnd)

    def lista_wt(self, hwnd):
        """Volná část lišty Windows Terminalu vpravo od záložek [x, y, š, v] fyzicky, nebo None
        (celá obrazovka, záložky vypnuté v liště)."""
        d = u32.FindWindowExW(hwnd, None, WT_LISTA, None)
        r = wt.RECT()
        if not d or not u32.IsWindowVisible(d) or not u32.GetWindowRect(d, ctypes.byref(r)):
            return None
        r = _rect(r)
        return r if r[2] > 0 and r[3] > 0 else None

    def text(self, hwnd):
        n = u32.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(n + 1)
        u32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value

    def trida(self, hwnd):
        t = self._tridy.get(hwnd)
        if t is None:
            buf = ctypes.create_unicode_buffer(256)
            u32.GetClassNameW(hwnd, buf, 256)
            t = self._tridy[hwnd] = buf.value
        return t

    def _cloaked(self, hwnd):
        if dwm is None:
            return False
        v = wt.DWORD()
        return dwm.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, ctypes.byref(v), 4) == 0 and v.value != 0

    def ramec(self, hwnd):
        """Viditelný rámeček okna (bez neviditelných okrajů pro změnu velikosti), fyzicky."""
        r = wt.RECT()
        if dwm is not None and dwm.DwmGetWindowAttribute(hwnd, DWMWA_EXTENDED_FRAME_BOUNDS,
                                                         ctypes.byref(r), ctypes.sizeof(r)) == 0:
            return _rect(r)
        if u32.GetWindowRect(hwnd, ctypes.byref(r)):
            return _rect(r)
        return None

    def klient(self, hwnd):
        r, p = wt.RECT(), wt.POINT(0, 0)
        if not u32.GetClientRect(hwnd, ctypes.byref(r)) or not u32.ClientToScreen(hwnd, ctypes.byref(p)):
            return None
        return [p.x, p.y, r.right - r.left, r.bottom - r.top]

    def model(self, hwnd, s_titulkem=False):
        """Okno jako slovník pro rozmisteni.py, nebo None (neviditelné, bez rozměru)."""
        if not u32.IsWindowVisible(hwnd):
            return None
        f = self.ramec(hwnd)
        if f is None or f[2] <= 0 or f[3] <= 0:
            return None
        c = self.klient(hwnd) or f
        ex = u32.GetWindowLongW(hwnd, GWL_EXSTYLE) & 0xFFFFFFFF
        owner = u32.GetWindow(hwnd, GW_OWNER)
        tool = bool(ex & WS_EX_TOOLWINDOW) or self.trida(hwnd) in SHELL
        normal = not tool and not owner
        # klientská oblast okna s vlastní lištou (Windows Terminal) začíná nahoře rámečku
        c = [max(c[0], f[0]), max(c[1], f[1]), min(c[2], f[2]), min(c[3], f[3])]
        lista = self.lista_wt(hwnd) if self.trida(hwnd) == WT_OKNO else None
        if lista is not None:       # lištu se záložkami kreslí terminál sám v klientské oblasti
            dole = c[1] + c[3]
            c[1] = min(dole, max(c[1], lista[1] + lista[3]))
            c[3] = dole - c[1]
        m = {"internalId": str(hwnd), "resourceClass": self.trida(hwnd), "pid": self.ident(hwnd),
                "caption": self.text(hwnd) if s_titulkem else "",
                "normalWindow": normal, "dialog": bool(owner) and not tool,
                "minimized": bool(u32.IsIconic(hwnd)) or self._cloaked(hwnd),
                "onAllDesktops": True, "desktops": [], "activities": [],
                "clientGeometry": self.prevod(c), "frameGeometry": self.prevod(f)}
        if lista is not None:
            v = self.prevod(lista)
            m["volno"] = (v["x"], max(v["x"], v["x"] + v["width"] - WT_TLACITKA))
        return m

    # --- seznam a stav ---

    def klienti(self):
        """Okna nejvyšší úrovně zdola nahoru (EnumWindows je dává shora dolů)."""
        out = []

        def cb(h, lp):
            if h:
                out.append(h)
            return True
        u32.EnumWindows(WNDENUMPROC(cb), 0)
        out.reverse()
        return out

    def okna(self, bez_pid=None, titulky_pro=()):
        """(modely oken zdola nahoru, plocha 0); bez_pid = vynechat okna tohoto procesu."""
        ids = self.klienti()
        zive = set(ids)
        self._tridy = {h: t for h, t in self._tridy.items() if h in zive}
        out = []
        for hwnd in ids:
            if bez_pid is not None and self.pid(hwnd) == bez_pid:
                continue
            m = self.model(hwnd, self.ident(hwnd) in titulky_pro)
            if m is not None:
                out.append(m)
        return out, 0

    def okno_pid(self, pid):
        """Nejvyšší normální viditelné okno procesu pid (nebo okno s id_okna pid), nebo None."""
        if pid and pid < 0:
            return -pid if u32.IsWindow(-pid) else None
        for hwnd in reversed(self.klienti()):
            if self.pid(hwnd) == pid:
                m = self.model(hwnd)
                if m is not None and m["normalWindow"]:
                    return hwnd
        return None

    def aktivni(self):
        return u32.GetForegroundWindow() or None

    def aktivni_pid(self):
        h = self.aktivni()
        return self.ident(h) if h else 0

    def wm(self):
        return "Windows (DWM)"

    def podporuje(self, name):
        return True

    def vlastnost(self, win, name):
        return None

    # --- požadavky ---

    def aktivuj(self, hwnd, plocha=None):
        """Přepne na okno: obnoví z minimalizace a dá ho do popředí. Windows popředí z procesu
        na pozadí brání; připojení vstupu k vláknu aktivního okna (a záložně stisk Alt) to obejde."""
        if not hwnd:
            return False
        hwnd = int(hwnd)
        if u32.IsIconic(hwnd):
            u32.ShowWindow(hwnd, 9)     # SW_RESTORE
        if u32.SetForegroundWindow(hwnd):
            return True
        fg = u32.GetForegroundWindow()
        ja, on = k32.GetCurrentThreadId(), u32.GetWindowThreadProcessId(fg, None) if fg else 0
        if on and on != ja:
            u32.AttachThreadInput(ja, on, True)
            try:
                u32.BringWindowToTop(hwnd)
                ok = u32.SetForegroundWindow(hwnd)
            finally:
                u32.AttachThreadInput(ja, on, False)
            if ok:
                return True
        u32.keybd_event(0x12, 0, 0, 0)          # Alt dolů a nahoru: povolí SetForegroundWindow
        u32.keybd_event(0x12, 0, 2, 0)
        return bool(u32.SetForegroundWindow(hwnd))

    def vsude(self, win):
        pass        # virtuální plochy: okna jiných ploch DWM skrývá (cloaked), postavičky Qt.Tool jdou všude
