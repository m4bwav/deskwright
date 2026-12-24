#!/usr/bin/env python3
"""deskwright: see and drive a desktop from a shell (Windows, macOS, Linux/X11).

  desk.py shot [--screen N] [--scale 0.5] [--window]   screenshot(s), prints PNG paths
  desk.py click X Y [--right] [--double]                 click at virtual-desktop pixels
  desk.py move X Y                                       move the pointer
  desk.py scroll N [--at X Y]                            scroll N notches (negative = down)
  desk.py type "text"                                    type literal text
  desk.py keys ctrl+l | enter | alt+tab                  press a key combo
  desk.py focus <title-regex> [--max]                    bring a window to the front
  desk.py windows                                        list windows
  desk.py screens                                        list monitors
  desk.py open <url>                                     open a URL in the default browser
  desk.py elements <title-regex> [--json]                list a window's clickable controls (Windows)

  click, scroll, type and keys take --check: say whether the screen changed, and where

harvestwright: alla-windows-use https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/windows_use_autonomous_agent tier A 2026-12-03
harvestwright: timetravelcontainer-repo https://github.com/NVlabs/TimeTravelContainer tier A 2026-12-22
"""
import argparse
import os
import re
import sys
import tempfile
import time
import webbrowser
from pathlib import Path

OUT = Path(tempfile.gettempdir()) / "screens"


def _dpi_aware():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


def _save(img, scale, name):
    from PIL import Image
    if scale != 1.0:
        img = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / name
    img.save(path)
    return path


def _grabber():
    import mss
    return (getattr(mss, "MSS", None) or mss.mss)()


def cmd_screens(a):
    with _grabber() as s:
        for i, m in enumerate(s.monitors[1:]):
            print(f"screen {i}  {m['width']}x{m['height']} at {m['left']},{m['top']}")


def cmd_shot(a):
    from PIL import Image
    stamp = time.strftime("%H%M%S")
    with _grabber() as s:
        if a.window:
            w = _active_window()
            box = {"left": w.left, "top": w.top, "width": w.width, "height": w.height}
            raw = s.grab(box)
            img = Image.frombytes("RGB", raw.size, raw.rgb)
            p = _save(img, a.scale, f"win-{stamp}.png")
            print(f"{p}  window '{w.title}'  {w.width}x{w.height} at {w.left},{w.top}  scale {a.scale}")
            return
        for i, m in enumerate(s.monitors[1:]):
            if a.screen is not None and i != a.screen:
                continue
            raw = s.grab(m)
            img = Image.frombytes("RGB", raw.size, raw.rgb)
            p = _save(img, a.scale, f"s{i}-{stamp}.png")
            print(f"{p}  screen {i}  {m['width']}x{m['height']} at {m['left']},{m['top']}  scale {a.scale}")


# Did the action do anything? (idea from TimeTravelContainer's desktop tool, credited in ai-docs/log)
CELL = 16        # changed pixels closer than about this belong to one region
CARET = (4, 80)  # a region at most this wide and high can be a blinking text caret


def changed_regions(before, after):
    """Boxes (x, y, w, h) of what differs between two same-size images, largest first."""
    from PIL import ImageChops
    r, g, b = ImageChops.difference(before.convert("RGB"), after.convert("RGB")).split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), b).point(lambda v: 255 if v else 0)
    if not mask.getbbox():
        return []
    cells = mask.reduce(CELL)
    cols, rows = cells.size
    raw = cells.tobytes()
    todo = {i for i, v in enumerate(raw) if v}
    out = []
    while todo:
        stack = [todo.pop()]
        group = list(stack)
        while stack:
            cy, cx = divmod(stack.pop(), cols)
            for ny in range(max(0, cy - 1), min(rows, cy + 2)):
                for nx in range(max(0, cx - 1), min(cols, cx + 2)):
                    k = ny * cols + nx
                    if k in todo:
                        todo.remove(k)
                        stack.append(k)
                        group.append(k)
        xs, ys = [k % cols for k in group], [k // cols for k in group]
        left, top = min(xs) * CELL, min(ys) * CELL
        box = mask.crop((left, top, min(mask.width, (max(xs) + 1) * CELL),
                         min(mask.height, (max(ys) + 1) * CELL))).getbbox()
        out.append((left + box[0], top + box[1], box[2] - box[0], box[3] - box[1]))
    return sorted(out, key=lambda b: (-b[2] * b[3], b[1], b[0]))


def describe_change(regions, settle, origin=(0, 0), limit=3):
    """One line for the agent; boxes are in click pixels."""
    if not regions:
        return (f"screen unchanged after {settle:g} s: no visible effect. Do not repeat it; "
                "take a shot and aim elsewhere, or wait if the app is slow")
    boxes = ", ".join(f"{w}x{h} at {x + origin[0]},{y + origin[1]}" for x, y, w, h in regions[:limit])
    more = f" and {len(regions) - limit} more" if len(regions) > limit else ""
    # A blink is one spot. Two spots can be a caret that moved, which is a real effect.
    if len(regions) == 1 and regions[0][2] <= CARET[0] and regions[0][3] <= CARET[1]:
        return f"only a caret-sized spot changed ({boxes}): perhaps just a blinking caret"
    return f"screen changed: {boxes}{more}"


def _frame():
    from PIL import Image
    with _grabber() as s:
        m = s.monitors[0]  # the whole virtual desktop
        raw = s.grab(m)
        return Image.frombytes("RGB", raw.size, raw.rgb), (m["left"], m["top"])


def _checked(a, act):
    """Run act(); with --check, compare the screen before and after it. Returns text to append."""
    if not a.check:
        act()
        return ""
    before, origin = _frame()
    act()
    time.sleep(a.settle)
    try:
        after, _ = _frame()
    except Exception as e:  # the action already happened, so report instead of failing
        return f"; could not look again to check: {e}"
    if before.size != after.size:
        return "; screen changed: the monitor layout is different"
    return "; " + describe_change(changed_regions(before, after), a.settle, origin)


def _mouse():
    from pynput.mouse import Controller, Button
    return Controller(), Button


def cmd_move(a):
    m, _ = _mouse()
    m.position = (a.x, a.y)
    print(f"moved {a.x},{a.y}")


def cmd_click(a):
    m, Button = _mouse()
    m.position = (a.x, a.y)
    # With --check, let the hover highlight finish first, so it does not count as the click's effect.
    time.sleep(0.3 if a.check else 0.1)
    said = _checked(a, lambda: m.click(Button.right if a.right else Button.left, 2 if a.double else 1))
    print(f"clicked {a.x},{a.y}{said}")


def cmd_scroll(a):
    m, _ = _mouse()
    if a.at:
        m.position = tuple(a.at)
        time.sleep(0.3 if a.check else 0.05)
    said = _checked(a, lambda: m.scroll(0, a.n))
    print(f"scrolled {a.n}{said}")


def utf16_units(text):
    """UTF-16 code units for text, CRLF folded to LF; emoji become surrogate pairs."""
    raw = text.replace("\r\n", "\n").encode("utf-16-le")
    return [int.from_bytes(raw[k:k + 2], "little") for k in range(0, len(raw), 2)]


def _type_windows(text):
    # pynput's type() turns shifted characters into '#' on some Windows setups;
    # KEYEVENTF_UNICODE sends each character as itself, independent of layout.
    import ctypes
    from ctypes import wintypes

    class KEYBDINPUT(ctypes.Structure):
        _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                    ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]

    class INPUT(ctypes.Structure):
        class _U(ctypes.Union):
            _fields_ = [("ki", KEYBDINPUT), ("pad", ctypes.c_byte * 32)]
        _anonymous_ = ("u",)
        _fields_ = [("type", wintypes.DWORD), ("u", _U)]

    KEYEVENTF_UNICODE, KEYEVENTF_KEYUP = 0x4, 0x2
    VK_RETURN = 0x0D
    send = ctypes.windll.user32.SendInput
    for unit in utf16_units(text):
        evs = []
        for up in (0, KEYEVENTF_KEYUP):
            i = INPUT(type=1)
            if unit == 0x0A:
                i.ki = KEYBDINPUT(VK_RETURN, 0, up, 0, 0)
            else:
                i.ki = KEYBDINPUT(0, unit, KEYEVENTF_UNICODE | up, 0, 0)
            evs.append(i)
        arr = (INPUT * 2)(*evs)
        send(2, arr, ctypes.sizeof(INPUT))
        time.sleep(0.02)


def _type(text):
    if sys.platform == "win32":
        _type_windows(text)
    else:
        from pynput.keyboard import Controller
        Controller().type(text)


def cmd_type(a):
    print("typed" + _checked(a, lambda: _type(a.text)))


def _key(name):
    from pynput.keyboard import Key, KeyCode
    aliases = {"ctrl": "ctrl", "control": "ctrl", "alt": "alt", "shift": "shift", "win": "cmd",
               "cmd": "cmd", "super": "cmd", "meta": "cmd", "esc": "esc", "return": "enter",
               "del": "delete", "pgup": "page_up", "pgdn": "page_down"}
    n = aliases.get(name.lower(), name.lower())
    if hasattr(Key, n):
        return getattr(Key, n)
    if len(n) == 1:
        return KeyCode.from_char(n)
    raise SystemExit(f"unknown key: {name}")


def _press(combos):
    from pynput.keyboard import Controller
    kb = Controller()
    for combo in combos:
        keys = [_key(k) for k in parse_combo(combo)]
        for k in keys:
            kb.press(k)
        for k in reversed(keys):
            kb.release(k)
        time.sleep(0.05)


def cmd_keys(a):
    said = _checked(a, lambda: _press(a.combos))
    print("pressed " + " ".join(a.combos) + said)


def _windows():
    import pywinctl
    return [w for w in pywinctl.getAllWindows() if w.title and w.width > 0 and w.height > 0]


def _active_window():
    import pywinctl
    w = pywinctl.getActiveWindow()
    if not w:
        raise SystemExit("no active window")
    return w


def cmd_windows(a):
    for w in _windows():
        print(f"{w.left:>6},{w.top:<6} {w.width:>5}x{w.height:<5} {w.title}")


def _app_name(w):
    # pywinctl's getAppName goes through WMI on Windows: ~3 s per window.
    if sys.platform != "win32":
        try:
            return w.getAppName() or ""
        except Exception:
            return ""
    import ctypes
    from ctypes import wintypes
    u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    pid = wintypes.DWORD()
    u32.GetWindowThreadProcessId(wintypes.HWND(w.getHandle()), ctypes.byref(pid))
    h = k32.OpenProcess(0x1000, False, pid.value)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(1024)
        size = wintypes.DWORD(len(buf))
        if not k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return ""
        return os.path.basename(buf.value)
    finally:
        k32.CloseHandle(h)


def _find_window(pattern):
    try:
        rx = re.compile(pattern, re.I)
    except re.error as e:
        raise SystemExit(f"bad window regex {pattern!r}: {e}")
    wins = _windows()
    match = next((w for w in wins if rx.search(w.title)), None) \
        or next((w for w in wins if rx.search(_app_name(w))), None)
    if not match:
        raise SystemExit(f"no window matches '{pattern}'")
    return match


def cmd_focus(a):
    match = _find_window(a.pattern)
    if match.isMinimized:
        match.restore()
    if a.max:
        match.maximize()
    match.activate()
    print(f"focused '{match.title}'")


# UI Automation filter (idea from Windows-Use, credited in CHANGELOG): keep interactive
# control types that are enabled, on screen and have a non-empty box.
INTERACTIVE = {"Button", "CheckBox", "ComboBox", "Edit", "Hyperlink", "ListItem", "MenuItem",
               "RadioButton", "Slider", "Spinner", "SplitButton", "TabItem", "TreeItem", "Document"}

_UIA_PS = r"""
Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes
$w=[Windows.Automation.AutomationElement]::FromHandle([IntPtr]::new([long]$args[0]))
$out=@()
foreach($e in @($w)+@($w.FindAll('Descendants',[Windows.Automation.Condition]::TrueCondition))){
 try{$c=$e.Current;$r=$c.BoundingRectangle
  $out+=[pscustomobject]@{type=($c.ControlType.ProgrammaticName -replace '^ControlType\.','');name=$c.Name;
   enabled=$c.IsEnabled;offscreen=$c.IsOffscreen;x=$r.X;y=$r.Y;w=$r.Width;h=$r.Height}}catch{}}
ConvertTo-Json -Compress -InputObject $out
"""


def filter_elements(nodes, win=None):
    """Keep interactive, enabled, on-screen nodes with a non-empty box; add a centre.

    With win=(left, top, width, height) in physical pixels, nodes[0] is the window as UIA
    reports it and every box is rescaled from UIA coordinates to click coordinates.
    """
    sx = sy = 1.0
    ox = oy = wx = wy = 0.0
    if win and nodes and nodes[0].get("w") and nodes[0].get("h"):
        root = nodes[0]
        sx, sy = win[2] / root["w"], win[3] / root["h"]
        ox, oy, wx, wy = root["x"], root["y"], win[0], win[1]
    out = []
    for n in nodes[1:] if win else nodes:
        w, h = n.get("w") or 0, n.get("h") or 0
        if n.get("type") not in INTERACTIVE or not n.get("enabled") or n.get("offscreen"):
            continue
        if not (0 < w < float("inf") and 0 < h < float("inf")):
            continue
        x, y = wx + (n["x"] - ox) * sx, wy + (n["y"] - oy) * sy
        w, h = w * sx, h * sy
        out.append({"type": n["type"], "name": n.get("name") or "", "x": round(x), "y": round(y),
                    "w": round(w), "h": round(h), "cx": round(x + w / 2), "cy": round(y + h / 2)})
    return out


def cmd_elements(a):
    if sys.platform != "win32":
        print("elements: not supported on this OS (Windows UI Automation only)", file=sys.stderr)
        raise SystemExit(2)
    import json
    import subprocess
    w = _find_window(a.pattern)
    r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                        "& {" + _UIA_PS + "} " + str(int(w.getHandle()))],
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    if r.returncode != 0 or not r.stdout.strip():
        raise SystemExit(f"UI Automation failed: {r.stderr.strip()[:300]}")
    nodes = json.loads(r.stdout)
    nodes = nodes if isinstance(nodes, list) else [nodes]
    els = filter_elements(nodes, (w.left, w.top, w.width, w.height))
    if a.json:
        print(json.dumps(els, ensure_ascii=False))
        return
    for i, e in enumerate(els):
        print(f"{i:>3} {e['type']:<10} \"{e['name']}\"  {e['x']},{e['y']},{e['w']},{e['h']}  centre {e['cx']},{e['cy']}")
    if not els:
        print(f"no controls exposed in '{w.title}' (canvas or custom-drawn app?): use shot")


def cmd_open(a):
    webbrowser.open(a.url)
    print(f"opened {a.url}")


def parse_combo(combo):
    """'ctrl+shift+t' -> ['ctrl', 'shift', 't']; a lone '+' is the plus key."""
    if combo == "+":
        return ["+"]
    parts = combo.split("+")
    if combo.endswith("++"):
        parts = parts[:-2] + ["+"]
    if any(p == "" for p in parts):
        raise SystemExit(f"bad key combo: {combo!r}")
    return parts


def scale_point(x, y, scale, origin=(0, 0)):
    """Map a point in a scaled screenshot back to desktop pixels."""
    if scale <= 0:
        raise ValueError("scale must be positive")
    return int(round(origin[0] + x / scale)), int(round(origin[1] + y / scale))


def build_parser():
    p = argparse.ArgumentParser(prog="desk", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("shot"); s.add_argument("--screen", type=int); s.add_argument("--scale", type=float, default=1.0)
    s.add_argument("--window", action="store_true", help="only the active window"); s.set_defaults(f=cmd_shot)
    s = sub.add_parser("click"); s.add_argument("x", type=int); s.add_argument("y", type=int)
    s.add_argument("--right", action="store_true"); s.add_argument("--double", action="store_true"); s.set_defaults(f=cmd_click)
    s = sub.add_parser("move"); s.add_argument("x", type=int); s.add_argument("y", type=int); s.set_defaults(f=cmd_move)
    s = sub.add_parser("scroll"); s.add_argument("n", type=int); s.add_argument("--at", type=int, nargs=2); s.set_defaults(f=cmd_scroll)
    s = sub.add_parser("type"); s.add_argument("text"); s.set_defaults(f=cmd_type)
    s = sub.add_parser("keys"); s.add_argument("combos", nargs="+"); s.set_defaults(f=cmd_keys)
    s = sub.add_parser("focus"); s.add_argument("pattern"); s.add_argument("--max", action="store_true"); s.set_defaults(f=cmd_focus)
    for name in ("click", "scroll", "type", "keys"):
        sub.choices[name].add_argument("--check", action="store_true", help="say whether the screen changed, and where")
        sub.choices[name].add_argument("--settle", type=float, default=0.6, metavar="S",
                                       help="seconds to wait before the second look (default 0.6)")
    sub.add_parser("windows").set_defaults(f=cmd_windows)
    sub.add_parser("screens").set_defaults(f=cmd_screens)
    s = sub.add_parser("elements"); s.add_argument("pattern"); s.add_argument("--json", action="store_true")
    s.set_defaults(f=cmd_elements)
    s = sub.add_parser("open"); s.add_argument("url"); s.set_defaults(f=cmd_open)
    return p


def main(argv=None):
    _dpi_aware()
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(errors="replace")
        except Exception:
            pass
    a = build_parser().parse_args(argv)
    if a.cmd == "shot" and a.scale <= 0:
        raise SystemExit("--scale must be positive")
    if getattr(a, "check", False) and not 0 <= a.settle <= 60:
        raise SystemExit("--settle must be between 0 and 60 seconds")
    a.f(a)


if __name__ == "__main__":
    main()
