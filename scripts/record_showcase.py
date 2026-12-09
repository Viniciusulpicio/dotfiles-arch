#!/usr/bin/env python3
"""
record_showcase.py
Grava um showcase real em 1920x1080 da sessão GNOME Wayland usando
gpu-screen-recorder e injeção real de atalhos via evdev.UInput.

Cenas:
1. Desktop limpo + Dual Conky + Top Bar + Dash2Dock
2. Super+T -> WezTerm em tiling (Pop Shell) com fastfetch, btop e cava
3. Alt+W -> Wofi Wallpaper Picker + troca de wallpaper com Pywal sync
4. Alt+F -> Wofi App Launcher
5. Super+N -> ZenNote (scripts/hudnote.sh)
6. Alt+L -> Wlogout Power Menu
"""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

from evdev import UInput, ecodes

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = REPO_ROOT / "demo"
RAW_VIDEO = Path("/tmp/showcase_raw.mp4")
ORIG_WALL_BACKUP = Path("/tmp/showcase_orig_wall.png")
ORIG_NOTAS_BACKUP = Path("/tmp/showcase_orig_notas.txt")
PALETTE_PNG = Path("/tmp/showcase_palette.png")

HOME = Path.home()
CURRENT_WALL = HOME / ".cache" / "current_wallpaper_fixed.png"
NOTAS_FILE = HOME / ".notas_rapidas.txt"
WAL_HOOKS = HOME / ".config" / "wal" / "hooks" / "hooks.sh"
HUDNOTE_PID = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "hudnote.pid"

MAX_GIF_BYTES = int(9.5 * 1024 * 1024)


def run_cmd(cmd: list[str], check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, check=check)


def gsettings_get(schema: str, key: str) -> str:
    res = run_cmd(["gsettings", "get", schema, key], check=True)
    return res.stdout.strip()


def gsettings_set(schema: str, key: str, value: str) -> None:
    run_cmd(["gsettings", "set", schema, key, value], check=False)


def pgrep_pids(exact_name: str) -> set[int]:
    res = run_cmd(["pgrep", "-x", exact_name])
    if res.returncode != 0 or not res.stdout.strip():
        return set()
    return {int(line) for line in res.stdout.strip().splitlines() if line.strip().isdigit()}


def wait_for_proc(exact_name: str, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if pgrep_pids(exact_name):
            return True
        time.sleep(0.1)
    return False


def wait_proc_exit(exact_name: str, timeout: float = 10.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not pgrep_pids(exact_name):
            return True
        time.sleep(0.1)
    return False


def wait_for_file(path: Path, timeout: float = 5.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if path.exists():
            return True
        time.sleep(0.1)
    return False


def build_char_map() -> dict[str, int]:
    mapping: dict[str, int] = {" ": ecodes.KEY_SPACE}
    for ch in "abcdefghijklmnopqrstuvwxyz":
        mapping[ch] = getattr(ecodes, f"KEY_{ch.upper()}")
    for d in "0123456789":
        mapping[d] = getattr(ecodes, f"KEY_{d}")
    return mapping


CHAR_TO_KEY = build_char_map()


class VirtualKeyboard:
    """Layout-safe virtual keyboard using evdev.UInput."""

    def __init__(self) -> None:
        self.ui = UInput(
            {ecodes.EV_KEY: list(range(1, 249))},
            name="dotfiles-showcase-kbd",
        )
        time.sleep(0.8)

    def press_chord(self, *keys: int, hold: float = 0.08, after: float = 0.35) -> None:
        for k in keys:
            self.ui.write(ecodes.EV_KEY, k, 1)
        self.ui.syn()
        time.sleep(hold)
        for k in reversed(keys):
            self.ui.write(ecodes.EV_KEY, k, 0)
        self.ui.syn()
        time.sleep(after)

    def tap(self, key: int, hold: float = 0.05, after: float = 0.12) -> None:
        self.press_chord(key, hold=hold, after=after)

    def type_ascii(self, text: str, delay: float = 0.055) -> None:
        for ch in text:
            code = CHAR_TO_KEY.get(ch)
            if code is None:
                raise ValueError(f"Unsupported non-ABNT2-safe character: {ch!r}")
            self.tap(code, hold=0.03, after=delay)

    def close(self) -> None:
        try:
            self.ui.close()
        except Exception:
            pass


def encode_gif(src_mp4: Path, dst_gif: Path, fps: int, width: int) -> None:
    vf_base = f"fps={fps},scale={width}:-1:flags=lanczos"
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src_mp4),
            "-vf",
            f"{vf_base},palettegen=max_colors=256:stats_mode=diff",
            str(PALETTE_PNG),
        ],
        check=True,
    )
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(src_mp4),
            "-i",
            str(PALETTE_PNG),
            "-lavfi",
            f"{vf_base} [x]; [x][1:v] paletteuse=dither=bayer:bayer_scale=4:diff_mode=rectangle",
            str(dst_gif),
        ],
        check=True,
    )


def post_process(raw_mp4: Path) -> None:
    DEMO_DIR.mkdir(parents=True, exist_ok=True)
    mp4_out = DEMO_DIR / "showcase.mp4"
    gif_out = DEMO_DIR / "showcase.gif"

    print("Encoding demo/showcase.mp4...")
    run_cmd(
        [
            "ffmpeg",
            "-y",
            "-i",
            str(raw_mp4),
            "-c:v",
            "libx264",
            "-pix_fmt",
            "yuv420p",
            "-r",
            "30",
            "-crf",
            "22",
            "-preset",
            "slow",
            "-movflags",
            "+faststart",
            "-an",
            str(mp4_out),
        ],
        check=True,
    )

    print("Encoding demo/showcase.gif (1080px, 12fps)...")
    encode_gif(mp4_out, gif_out, fps=12, width=1080)
    if gif_out.stat().st_size > MAX_GIF_BYTES:
        print("GIF exceeded 9.5 MB, re-encoding at 960px / 10fps...")
        encode_gif(mp4_out, gif_out, fps=10, width=960)

    print(
        f"Outputs ready: {mp4_out} ({mp4_out.stat().st_size // 1024} KB), "
        f"{gif_out} ({gif_out.stat().st_size // 1024} KB)"
    )


def main() -> int:
    orig_ws = int(gsettings_get("org.gnome.desktop.wm.preferences", "num-workspaces"))
    orig_bg_dark = gsettings_get("org.gnome.desktop.background", "picture-uri-dark")
    orig_bg_light = gsettings_get("org.gnome.desktop.background", "picture-uri")
    orig_saver = gsettings_get("org.gnome.desktop.screensaver", "picture-uri")
    orig_wezterm_pids = pgrep_pids("wezterm-gui")

    if CURRENT_WALL.exists():
        shutil.copy2(CURRENT_WALL, ORIG_WALL_BACKUP)
    had_notas = NOTAS_FILE.exists()
    if had_notas:
        shutil.copy2(NOTAS_FILE, ORIG_NOTAS_BACKUP)

    RAW_VIDEO.unlink(missing_ok=True)

    kbd: VirtualKeyboard | None = None
    rec_proc: subprocess.Popen[bytes] | None = None
    recording_ok = False

    try:
        kbd = VirtualKeyboard()

        # Prepare empty temporary workspace at the end
        gsettings_set("org.gnome.desktop.wm.preferences", "num-workspaces", str(orig_ws + 1))
        time.sleep(0.4)
        kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_END)
        time.sleep(1.2)

        # Start real Wayland screen recording
        rec_cmd = [
            "gpu-screen-recorder",
            "-w",
            "eDP-1",
            "-f",
            "60",
            "-fm",
            "cfr",
            "-q",
            "very_high",
            "-k",
            "h264",
            "-cursor",
            "no",
            "-o",
            str(RAW_VIDEO),
        ]
        rec_proc = subprocess.Popen(
            rec_cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )
        time.sleep(0.8)
        if rec_proc.poll() is not None:
            err = rec_proc.stderr.read().decode(errors="replace") if rec_proc.stderr else ""
            raise RuntimeError(f"gpu-screen-recorder exited early: {err}")

        # Scene 1: Clean Desktop + Dual Conky
        time.sleep(2.5)

        # Scene 2: Super+T WezTerm + Pop Shell Tiling + btop (left full-height), fastfetch, cava
        kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_T, after=1.6)
        kbd.type_ascii("btop")
        kbd.tap(ecodes.KEY_ENTER, after=2.4)

        kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_T, after=1.5)
        kbd.type_ascii("fastfetch")
        kbd.tap(ecodes.KEY_ENTER, after=2.2)

        kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_T, after=1.4)
        kbd.type_ascii("cava")
        kbd.tap(ecodes.KEY_ENTER, after=2.0)

        # Scene 3: Alt+W Wofi Wallpaper Picker + Live Pywal Sync
        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_W, after=0.2)
        if wait_for_proc("wofi", timeout=10.0):
            time.sleep(1.8)
            kbd.tap(ecodes.KEY_DOWN, after=0.45)
            kbd.tap(ecodes.KEY_RIGHT, after=0.45)
            kbd.tap(ecodes.KEY_RIGHT, after=0.55)
            kbd.tap(ecodes.KEY_ENTER, after=0.2)
            wait_proc_exit("wofi", timeout=10.0)
            time.sleep(3.8)
        else:
            print("Warning: wofi wallpaper picker did not appear within 10s", file=sys.stderr)

        # Scene 4: Alt+F Wofi App Launcher
        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_F, after=0.2)
        if wait_for_proc("wofi", timeout=5.0):
            time.sleep(0.9)
            kbd.type_ascii("wez")
            time.sleep(1.4)
            kbd.tap(ecodes.KEY_ESC, after=0.2)
            wait_proc_exit("wofi", timeout=3.0)
            time.sleep(0.5)
        else:
            print("Warning: wofi launcher did not appear within 5s", file=sys.stderr)

        # Scene 5: Super+N ZenNote (hudnote.sh)
        kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_N, after=0.2)
        if wait_for_file(HUDNOTE_PID, timeout=5.0):
            time.sleep(0.9)
            kbd.type_ascii("arch linux gnome rice")
            time.sleep(1.5)
            kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_N, after=0.7)
        else:
            print("Warning: hudnote did not appear within 5s", file=sys.stderr)

        # Scene 6: Alt+L Wlogout Power Menu
        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_L, after=0.2)
        if wait_for_proc("wlogout", timeout=5.0):
            time.sleep(2.3)
            kbd.tap(ecodes.KEY_ESC, after=0.2)
            wait_proc_exit("wlogout", timeout=3.0)
            time.sleep(0.5)
        else:
            print("Warning: wlogout did not appear within 5s", file=sys.stderr)

        # Stop recording cleanly
        rec_proc.send_signal(signal.SIGINT)
        rec_proc.wait(timeout=10)
        recording_ok = RAW_VIDEO.exists() and RAW_VIDEO.stat().st_size > 0
        if not recording_ok:
            raise RuntimeError("Raw recording file is missing or empty")

    finally:
        if rec_proc is not None and rec_proc.poll() is None:
            rec_proc.send_signal(signal.SIGINT)
            try:
                rec_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                rec_proc.kill()

        # Close any leftover popups/windows spawned during showcase
        run_cmd(["pkill", "-x", "wlogout"])
        run_cmd(["pkill", "-x", "wofi"])
        if HUDNOTE_PID.exists():
            try:
                pid = int(HUDNOTE_PID.read_text().strip())
                os.kill(pid, signal.SIGTERM)
            except Exception:
                pass
            HUDNOTE_PID.unlink(missing_ok=True)

        new_wezterm_pids = pgrep_pids("wezterm-gui") - orig_wezterm_pids
        for pid in new_wezterm_pids:
            try:
                os.kill(pid, signal.SIGTERM)
            except ProcessLookupError:
                pass

        # Restore quick notes file
        if ORIG_NOTAS_BACKUP.exists():
            shutil.copy2(ORIG_NOTAS_BACKUP, NOTAS_FILE)
        elif had_notas:
            NOTAS_FILE.write_text("")
        else:
            NOTAS_FILE.unlink(missing_ok=True)

        # Restore original wallpaper and Pywal theme
        if ORIG_WALL_BACKUP.exists():
            shutil.copy2(ORIG_WALL_BACKUP, CURRENT_WALL)
            wal_bin = shutil.which("wal") or "/usr/local/bin/wal"
            if Path(wal_bin).exists():
                run_cmd([wal_bin, "-i", str(CURRENT_WALL), "-n"])
        gsettings_set("org.gnome.desktop.background", "picture-uri-dark", orig_bg_dark)
        gsettings_set("org.gnome.desktop.background", "picture-uri", orig_bg_light)
        gsettings_set("org.gnome.desktop.screensaver", "picture-uri", orig_saver)
        if WAL_HOOKS.exists():
            run_cmd([str(WAL_HOOKS)])

        # Focus workspace 1 before shrinking workspace count back to orig_ws
        if kbd is not None:
            time.sleep(0.4)
            kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_HOME, after=0.5)
            kbd.close()
        gsettings_set("org.gnome.desktop.wm.preferences", "num-workspaces", str(orig_ws))

    if recording_ok:
        post_process(RAW_VIDEO)

    # Clean up temporary files
    RAW_VIDEO.unlink(missing_ok=True)
    ORIG_WALL_BACKUP.unlink(missing_ok=True)
    ORIG_NOTAS_BACKUP.unlink(missing_ok=True)
    PALETTE_PNG.unlink(missing_ok=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
