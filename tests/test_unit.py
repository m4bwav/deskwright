"""Unit tests: no desktop needed. Run anywhere, including CI."""
# elements tests: harvestwright: alla-windows-use https://github.com/Shubhamsaboo/awesome-llm-apps/tree/main/advanced_ai_agents/single_agent_apps/windows_use_autonomous_agent tier A 2026-12-03
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import desk  # noqa: E402


# --- utf16_units: the Windows typing path depends on this being exact ---

@pytest.mark.parametrize("text,units", [
    ("", []),
    ("A", [0x41]),
    ("Hello", [0x48, 0x65, 0x6C, 0x6C, 0x6F]),
    ("!@#", [0x21, 0x40, 0x23]),               # shifted chars stay themselves (the 0.2.0 '#' bug)
    ("é", [0xE9]),
    ("ñ", [0xF1]),
    ("€", [0x20AC]),
    ("中", [0x4E2D]),
    ("🎉", [0xD83C, 0xDF89]),                  # surrogate pair
    ("a\nb", [0x61, 0x0A, 0x62]),
    ("a\r\nb", [0x61, 0x0A, 0x62]),            # CRLF folded
])
def test_utf16_units(text, units):
    assert desk.utf16_units(text) == units


def test_utf16_units_roundtrip_all_printable_ascii():
    s = "".join(chr(c) for c in range(32, 127))
    assert desk.utf16_units(s) == list(range(32, 127))


def test_utf16_units_roundtrip_mixed():
    s = "Hello: !@#$%^&*() {}|\"<>? é ñ 🎉 中文"
    units = desk.utf16_units(s)
    raw = b"".join(u.to_bytes(2, "little") for u in units)
    assert raw.decode("utf-16-le") == s


# --- parse_combo ---

@pytest.mark.parametrize("combo,parts", [
    ("enter", ["enter"]),
    ("ctrl+l", ["ctrl", "l"]),
    ("ctrl+shift+t", ["ctrl", "shift", "t"]),
    ("+", ["+"]),
    ("ctrl++", ["ctrl", "+"]),
    ("alt+f4", ["alt", "f4"]),
])
def test_parse_combo(combo, parts):
    assert desk.parse_combo(combo) == parts


@pytest.mark.parametrize("bad", ["ctrl+", "+a+", "a++b", ""])
def test_parse_combo_rejects_empty_parts(bad):
    with pytest.raises(SystemExit):
        desk.parse_combo(bad)


# --- _key name resolution ---

@pytest.mark.parametrize("name", ["ctrl", "control", "alt", "shift", "win", "cmd", "esc", "enter",
                                  "return", "tab", "f5", "delete", "del", "home", "pgup", "pgdn",
                                  "up", "down", "left", "right", "space", "backspace"])
def test_key_names_resolve(name):
    from pynput.keyboard import Key
    assert isinstance(desk._key(name), Key)


@pytest.mark.parametrize("ch", list("az09+-/=[];,.`"))
def test_single_chars_resolve(ch):
    from pynput.keyboard import KeyCode
    k = desk._key(ch)
    assert isinstance(k, KeyCode) and k.char == ch


def test_key_names_case_insensitive():
    assert desk._key("CTRL") == desk._key("ctrl")


def test_unknown_key_exits():
    with pytest.raises(SystemExit):
        desk._key("notakey")


# --- scale_point ---

@pytest.mark.parametrize("x,y,scale,origin,expected", [
    (100, 50, 1.0, (0, 0), (100, 50)),
    (100, 50, 0.5, (0, 0), (200, 100)),
    (100, 50, 0.25, (1680, 0), (2080, 200)),
    (10, 10, 0.5, (-8, -8), (12, 12)),
    (333, 333, 0.6, (0, 0), (555, 555)),
])
def test_scale_point(x, y, scale, origin, expected):
    assert desk.scale_point(x, y, scale, origin) == expected


@pytest.mark.parametrize("scale", [0, -1])
def test_scale_point_rejects_bad_scale(scale):
    with pytest.raises(ValueError):
        desk.scale_point(1, 1, scale)


# --- argument parsing ---

def parse(*argv):
    return desk.build_parser().parse_args(list(argv))


def test_parse_shot_defaults():
    a = parse("shot")
    assert a.screen is None and a.scale == 1.0 and a.window is False and a.f is desk.cmd_shot


def test_parse_shot_options():
    a = parse("shot", "--screen", "1", "--scale", "0.5", "--window")
    assert (a.screen, a.scale, a.window) == (1, 0.5, True)


def test_parse_click_flags():
    a = parse("click", "10", "20", "--right", "--double")
    assert (a.x, a.y, a.right, a.double) == (10, 20, True, True)


def test_parse_click_negative_coords():
    a = parse("click", "--", "-5", "-10")
    assert (a.x, a.y) == (-5, -10)


def test_parse_scroll_at():
    a = parse("scroll", "-3", "--at", "5", "6")
    assert a.n == -3 and a.at == [5, 6]


def test_parse_keys_many():
    assert parse("keys", "ctrl+a", "delete").combos == ["ctrl+a", "delete"]


def test_parse_type_keeps_text_verbatim():
    assert parse("type", "  spaced  ").text == "  spaced  "


@pytest.mark.parametrize("argv", [[], ["click", "1"], ["click", "a", "b"], ["nope"], ["scroll"]])
def test_parse_errors(argv):
    with pytest.raises(SystemExit):
        parse(*argv)


def test_main_rejects_zero_scale():
    with pytest.raises(SystemExit):
        desk.main(["shot", "--scale", "0"])


# --- the CLI as a process ---

def run(*args):
    return subprocess.run([sys.executable, str(ROOT / "desk.py"), *args],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")


def test_cli_help():
    r = run("--help")
    assert r.returncode == 0 and "shot" in r.stdout and "click" in r.stdout


def test_cli_unknown_command_fails():
    assert run("frobnicate").returncode != 0


def test_cli_prints_unencodable_text_without_crashing(monkeypatch, capsys):
    # 0.2.0 crashed printing an emoji window title on a cp1252 console.
    import io
    buf = io.TextIOWrapper(io.BytesIO(), encoding="cp1252")
    monkeypatch.setattr(sys, "stdout", buf)
    monkeypatch.setattr(desk, "cmd_windows", lambda a: print("title 🎉 here"))
    p = desk.build_parser()
    monkeypatch.setattr(desk, "build_parser", lambda: p)
    for sp in p._subparsers._group_actions[0].choices.values():
        if sp.prog.endswith("windows"):
            sp.set_defaults(f=desk.cmd_windows)
    desk.main(["windows"])
    buf.flush()
    assert b"title ? here" in buf.buffer.getvalue()


def test_open_uses_webbrowser(monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(desk.webbrowser, "open", seen.append)
    desk.main(["open", "https://example.com"])
    assert seen == ["https://example.com"]
    assert "opened https://example.com" in capsys.readouterr().out


# --- elements: the UI Automation filter (harvestwright: alla-windows-use, see CHANGELOG) ---

def _node(type_, name="", x=0, y=0, w=10, h=10, enabled=True, offscreen=False):
    return {"type": type_, "name": name, "x": x, "y": y, "w": w, "h": h, "enabled": enabled, "offscreen": offscreen}


def test_filter_elements_keeps_only_clickable():
    nodes = [_node("Button", "OK", 10, 20, 100, 30), _node("Pane", "frame"), _node("Text", "label"),
             _node("Button", "Off", enabled=False), _node("Edit", "Hidden", offscreen=True),
             _node("Button", "Empty", w=0), _node("CheckBox", "Inf", w=float("inf")), _node("Edit", None, 0, 0, 40, 20)]
    got = desk.filter_elements(nodes)
    assert [(e["type"], e["name"]) for e in got] == [("Button", "OK"), ("Edit", "")]
    assert (got[0]["cx"], got[0]["cy"]) == (60, 35)


def test_filter_elements_rescales_to_physical_pixels():
    # UIA reported the window at 100,100 size 400x300 (logical); it is really 150,150 size 600x450.
    nodes = [_node("Window", "w", 100, 100, 400, 300), _node("Button", "Go", 120, 140, 40, 20)]
    (e,) = desk.filter_elements(nodes, (150, 150, 600, 450))
    assert (e["x"], e["y"], e["w"], e["h"], e["cx"], e["cy"]) == (180, 210, 60, 30, 210, 225)


def test_elements_not_supported_off_windows(monkeypatch):
    monkeypatch.setattr(desk.sys, "platform", "linux")
    with pytest.raises(SystemExit) as e:
        desk.main(["elements", "x"])
    assert e.value.code == 2


# --- --check: did the screen change? ---
# harvestwright: timetravelcontainer-repo https://github.com/NVlabs/TimeTravelContainer tier A 2026-12-22

def _screen(*boxes, size=(400, 300)):
    from PIL import Image, ImageDraw
    img = Image.new("RGB", size, (250, 250, 250))
    for (x, y, w, h), colour in boxes:
        ImageDraw.Draw(img).rectangle((x, y, x + w - 1, y + h - 1), fill=colour)
    return img


def test_changed_regions_same_screen():
    assert desk.changed_regions(_screen(), _screen()) == []


@pytest.mark.parametrize("x,y", [(0, 0), (15, 15), (16, 16), (399, 299), (399, 0), (200, 299)])
def test_changed_regions_finds_one_pixel_by_one_step(x, y):
    assert desk.changed_regions(_screen(), _screen(((x, y, 1, 1), (250, 250, 249)))) == [(x, y, 1, 1)]


def test_changed_regions_separates_a_clock_from_a_menu():
    after = _screen(((350, 5, 30, 10), "black"), ((40, 100, 120, 90), "gray"))
    assert desk.changed_regions(_screen(), after) == [(40, 100, 120, 90), (350, 5, 30, 10)]


def test_describe_change_says_what_to_do():
    assert "screen unchanged after 0.6 s" in desk.describe_change([], 0.6)
    assert "caret-sized" in desk.describe_change([(10, 10, 2, 18)], 0.6)
    assert desk.describe_change([(10, 10, 13, 13)], 0.6) == "screen changed: 13x13 at 10,10"


@pytest.mark.parametrize("spots", [
    [(330, 122, 1, 17), (520, 122, 1, 17)],              # the caret moved: a click in text that worked
    [(20 * i, 50, 4, 4) for i in range(40)],
])
def test_describe_change_two_or_more_spots_are_not_a_blink(spots):
    line = desk.describe_change(spots, 0.6)
    assert line.startswith("screen changed: ") and "caret" not in line


def test_describe_change_uses_click_pixels_and_limits_the_list():
    line = desk.describe_change([(10, 20, 50, 50)] * 5, 0.6, origin=(-1920, 0))
    assert line.count("50x50 at -1910,20") == 3 and line.endswith("and 2 more")


class _FakeDesktop:
    """Stands in for the screen: act() swaps the picture."""
    def __init__(self, monkeypatch, after):
        self.now, self.after, self.acted = _screen(), after, 0
        monkeypatch.setattr(desk, "_frame", lambda: (self.now, (0, 0)))
        monkeypatch.setattr(desk.time, "sleep", lambda s: None)

    def act(self, *_):
        self.acted += 1
        self.now = self.after


@pytest.mark.parametrize("after,said", [(_screen(), "screen unchanged"),
                                        (_screen(((5, 5, 40, 40), "red")), "screen changed: 40x40 at 5,5"),
                                        (_screen(size=(300, 300)), "monitor layout")])
def test_type_check_reports(monkeypatch, capsys, after, said):
    d = _FakeDesktop(monkeypatch, after)
    monkeypatch.setattr(desk, "_type", d.act)
    desk.main(["type", "x", "--check"])
    out = capsys.readouterr().out
    assert d.acted == 1 and out.startswith("typed; ") and said in out


def test_check_after_the_action_never_raises(monkeypatch, capsys):
    frames = iter([(_screen(), (0, 0))])

    def frame():
        try:
            return next(frames)
        except StopIteration:
            raise OSError("no display") from None
    monkeypatch.setattr(desk, "_frame", frame)
    monkeypatch.setattr(desk, "_type", lambda t: None)
    desk.main(["type", "x", "--check", "--settle", "0"])
    assert "could not look again to check: no display" in capsys.readouterr().out


def test_without_check_no_screen_is_read(monkeypatch, capsys):
    monkeypatch.setattr(desk, "_frame", lambda: pytest.fail("looked at the screen"))
    monkeypatch.setattr(desk, "_type", lambda t: None)
    desk.main(["type", "x"])
    assert capsys.readouterr().out == "typed\n"


@pytest.mark.parametrize("s", ["-1", "nan", "inf", "61"])
def test_check_rejects_bad_settle(monkeypatch, s):
    monkeypatch.setattr(desk, "_type", lambda t: pytest.fail("acted"))
    with pytest.raises(SystemExit):
        desk.main(["type", "x", "--check", "--settle", s])
