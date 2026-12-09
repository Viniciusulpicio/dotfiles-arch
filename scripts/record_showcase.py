#!/usr/bin/env python3
"""
record_showcase.py
Grava um showcase real em 1920x1080 da sessão GNOME Wayland usando
gpu-screen-recorder e injeção real de atalhos via evdev.UInput.

Cenas:
1. Desktop limpo + Dual Conky + Top Bar + Dash2Dock
2. Alt+Q -> GNOME Console (kgx) + Zsh/p10k + fastfetch + btop + cava (Pop Shell tiling)
3. Super+E -> Nautilus File Manager
4. System Tray Control Panel (127.0.0.1:4999) + REA Studio (127.0.0.1:4321) em tiling
5. GNOME Activities Overview (Super) + Quick Settings (Super+S)
6. Alt+W -> Wofi Wallpaper Picker -> seleciona wallpaper das nuvens + Pywal ao vivo
7. Search Light (Super+Space) + Wofi App Launcher (Alt+F)
8. ZenNote (Super+N) + Wlogout Power Menu (Alt+L)
9. Desktop final limpo com novo wallpaper + Dual Conky
"""

from __future__ import annotations

import glob
import os
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

from evdev import UInput, ecodes

REPO_ROOT = Path(__file__).resolve().parent.parent
DEMO_DIR = REPO_ROOT / "demo"
RAW_VIDEO = Path("/tmp/showcase_raw.mp4")
ORIG_WALL_BACKUP = Path("/tmp/showcase_orig_wall.png")
ORIG_WAL_DIR_BACKUP = Path("/tmp/showcase_orig_wal")
ORIG_CONFIGS_BACKUP = Path("/tmp/showcase_orig_configs")
ORIG_NOTAS_BACKUP = Path("/tmp/showcase_orig_notas.txt")
CHROME_PROFILE_DIR = Path("/tmp/showcase_chrome")
PALETTE_PNG = Path("/tmp/showcase_palette.png")

HOME = Path.home()
WALLPAPER_DIR = HOME / "Pictures" / "Wallpaper"
TARGET_WALLPAPER = "pinterest_621356079891537094.png"
CURRENT_WALL = HOME / ".cache" / "current_wallpaper_fixed.png"
WAL_CACHE_DIR = HOME / ".cache" / "wal"
NOTAS_FILE = HOME / ".notas_rapidas.txt"
HUDNOTE_PID = Path(os.environ.get("XDG_RUNTIME_DIR", "/tmp")) / "hudnote.pid"

BACKUP_CONFIG_FILES = [
    HOME / ".config" / "cava" / "config",
    HOME / ".config" / "wlogout" / "style.css",
    HOME / ".config" / "wlogout" / "images" / "wallpaper_blurred.png",
    HOME / ".config" / "BetterDiscord" / "data" / "stable" / "custom.css",
]

MAX_GIF_BYTES = int(9.5 * 1024 * 1024)
OSC_RESET_SEQ = b"\033]104\007\033]110\007\033]111\007\033]112\007"


def run_cmd(cmd: list[str], check: bool = False) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, text=True, capture_output=True, check=check)


def gsettings_get(schema: str, key: str) -> str:
    return run_cmd(["gsettings", "get", schema, key], check=True).stdout.strip()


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


def is_port_open(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.settimeout(0.3)
        return sock.connect_ex(("127.0.0.1", port)) == 0


def wait_port(port: int, timeout: float = 8.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if is_port_open(port):
            return True
        time.sleep(0.15)
    return False


def find_wallpaper_grid_pos(filename: str) -> tuple[int, int]:
    cmd = (
        f'find "{WALLPAPER_DIR}" -maxdepth 1 -type f '
        r'\( -iname "*.jpg" -o -iname "*.jpeg" -o -iname "*.png" -o -iname "*.webp" \) '
        "| sort -V"
    )
    res = subprocess.run(["bash", "-lc", cmd], text=True, capture_output=True, check=True)
    names = [Path(line.strip()).name for line in res.stdout.splitlines() if line.strip()]
    if filename not in names:
        raise FileNotFoundError(f"Wallpaper {filename!r} not found in {WALLPAPER_DIR}")
    idx = names.index(filename)
    return idx // 3, idx % 3


def launch_chrome_app(url: str) -> subprocess.Popen[bytes]:
    chrome_bin = shutil.which("google-chrome-stable") or shutil.which("google-chrome") or "chromium"
    return subprocess.Popen(
        [
            chrome_bin,
            f"--app={url}",
            f"--user-data-dir={CHROME_PROFILE_DIR}",
            "--no-first-run",
            "--no-default-browser-check",
            "--noerrdialogs",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def terminate_procs(procs: list[subprocess.Popen[bytes]]) -> None:
    for p in procs:
        if p.poll() is None:
            p.terminate()
    for p in procs:
        if p.poll() is None:
            try:
                p.wait(timeout=3)
            except subprocess.TimeoutExpired:
                p.kill()


def list_owned_pts() -> list[Path]:
    uid = os.getuid()
    owned: list[Path] = []
    for raw in sorted(glob.glob("/dev/pts/[0-9]*")):
        p = Path(raw)
        try:
            if p.stat().st_uid == uid:
                owned.append(p)
        except OSError:
            pass
    return owned


def reset_pts_colors(pts_paths: list[Path]) -> None:
    for p in pts_paths:
        try:
            with open(p, "wb", buffering=0) as fh:
                fh.write(OSC_RESET_SEQ)
        except OSError:
            pass


def clear_stale_fixed_wal_schemes() -> None:
    schemes_dir = WAL_CACHE_DIR / "schemes"
    if not schemes_dir.exists():
        return
    for p in schemes_dir.glob("*current_wallpaper_fixed*"):
        p.unlink(missing_ok=True)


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

    def type_ascii(self, text: str, delay: float = 0.09) -> None:
        for ch in text:
            code = CHAR_TO_KEY.get(ch)
            if code is None:
                raise ValueError(f"Unsupported non-ABNT2-safe character: {ch!r}")
            self.tap(code, hold=0.035, after=delay)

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
            "-c:a",
            "aac",
            "-b:a",
            "128k",
            str(mp4_out),
        ],
        check=True,
    )

    for fps, width in [(10, 960), (8, 854), (7, 768), (6, 720)]:
        print(f"Encoding demo/showcase.gif ({width}px, {fps}fps)...")
        encode_gif(mp4_out, gif_out, fps=fps, width=width)
        if gif_out.stat().st_size <= MAX_GIF_BYTES:
            break
        print(f"GIF {gif_out.stat().st_size // 1024} KB > 9.5 MB limit, stepping down...")

    print(
        f"Outputs ready: {mp4_out} ({mp4_out.stat().st_size // 1024} KB), "
        f"{gif_out} ({gif_out.stat().st_size // 1024} KB)"
    )


def backup_state() -> dict[str, object]:
    orig_pts = list_owned_pts()
    if CURRENT_WALL.exists():
        shutil.copy2(CURRENT_WALL, ORIG_WALL_BACKUP)
    if ORIG_WAL_DIR_BACKUP.exists():
        shutil.rmtree(ORIG_WAL_DIR_BACKUP)
    if WAL_CACHE_DIR.exists():
        shutil.copytree(WAL_CACHE_DIR, ORIG_WAL_DIR_BACKUP, dirs_exist_ok=True)

    if ORIG_CONFIGS_BACKUP.exists():
        shutil.rmtree(ORIG_CONFIGS_BACKUP)
    ORIG_CONFIGS_BACKUP.mkdir(parents=True, exist_ok=True)
    backed_configs: list[tuple[Path, Path]] = []
    for idx, src in enumerate(BACKUP_CONFIG_FILES):
        if src.exists():
            dst = ORIG_CONFIGS_BACKUP / f"{idx}_{src.name}"
            shutil.copy2(src, dst)
            backed_configs.append((dst, src))

    had_notas = NOTAS_FILE.exists()
    if had_notas:
        shutil.copy2(NOTAS_FILE, ORIG_NOTAS_BACKUP)

    return {
        "orig_ws": int(gsettings_get("org.gnome.desktop.wm.preferences", "num-workspaces")),
        "orig_bg_dark": gsettings_get("org.gnome.desktop.background", "picture-uri-dark"),
        "orig_bg_light": gsettings_get("org.gnome.desktop.background", "picture-uri"),
        "orig_saver": gsettings_get("org.gnome.desktop.screensaver", "picture-uri"),
        "orig_pts": orig_pts,
        "backed_configs": backed_configs,
        "had_notas": had_notas,
    }


def main() -> int:
    wall_row, wall_col = find_wallpaper_grid_pos(TARGET_WALLPAPER)
    print(f"Target wallpaper {TARGET_WALLPAPER}: grid row={wall_row}, col={wall_col}")

    state = backup_state()
    RAW_VIDEO.unlink(missing_ok=True)
    shutil.rmtree(CHROME_PROFILE_DIR, ignore_errors=True)
    CHROME_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    kbd: VirtualKeyboard | None = None
    rec_proc: subprocess.Popen[bytes] | None = None
    server_procs: list[subprocess.Popen[bytes]] = []
    chrome_procs: list[subprocess.Popen[bytes]] = []
    recording_ok = False
    nautilus_closed = False
    chrome_closed = False
    demo_panes_closed = False

    try:
        # Start temporary local web panels if not already running
        if not is_port_open(4999):
            p_tray = subprocess.Popen(
                ["python3", str(HOME / "system-tray" / "server.py"), "4999"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            server_procs.append(p_tray)
            if not wait_port(4999, timeout=8.0):
                raise RuntimeError("system-tray server failed to listen on 4999")

        if not is_port_open(4321):
            p_rea = subprocess.Popen(
                ["node", str(HOME / "rea-studio" / "server.js")],
                cwd=str(HOME / "rea-studio"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            server_procs.append(p_rea)
            if not wait_port(4321, timeout=8.0):
                raise RuntimeError("rea-studio server failed to listen on 4321")

        kbd = VirtualKeyboard()

        # Prepare empty temporary workspace at the end
        gsettings_set("org.gnome.desktop.wm.preferences", "num-workspaces", str(int(state["orig_ws"]) + 1))
        time.sleep(0.4)
        kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_END)
        time.sleep(1.3)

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
            "-ac",
            "aac",
            "-a",
            "default_output",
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

        # Scene 1: Clean Desktop + Dual Conky (3.0s)
        time.sleep(3.0)

        # Scene 2: Alt+Q GNOME Console (kgx) + Zsh/p10k + auto fastfetch + btop + cava (Pop Shell tiling)
        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_Q, after=2.2)
        kbd.type_ascii("btop", delay=0.09)
        kbd.tap(ecodes.KEY_ENTER, after=2.6)

        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_Q, after=2.6)

        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_Q, after=1.8)
        kbd.type_ascii("cava", delay=0.09)
        kbd.tap(ecodes.KEY_ENTER, after=2.2)

        # Scene 3: Super+E Nautilus File Manager
        kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_E, after=2.8)
        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_F4, after=0.6)
        nautilus_closed = True

        # Scene 4: System Tray Control Panel (4999) + REA Studio (4321) tiled
        chrome_procs.append(launch_chrome_app("http://127.0.0.1:4999"))
        time.sleep(3.8)
        chrome_procs.append(launch_chrome_app("http://127.0.0.1:4321"))
        time.sleep(3.8)
        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_F4, after=0.45)
        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_F4, after=0.45)
        terminate_procs(chrome_procs)
        chrome_closed = True

        # Scene 5: GNOME Activities Overview (Super) + Quick Settings (Super+S)
        kbd.tap(ecodes.KEY_LEFTMETA, after=2.4)
        kbd.tap(ecodes.KEY_ESC, after=0.6)
        kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_S, after=2.4)
        kbd.tap(ecodes.KEY_ESC, after=0.6)

        # Scene 6: Alt+W Wofi Wallpaper Picker -> smooth scroll to clouds wallpaper + Live Pywal Sync
        clear_stale_fixed_wal_schemes()
        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_W, after=0.2)
        if wait_for_proc("wofi", timeout=10.0):
            time.sleep(1.6)
            for _ in range(wall_row):
                kbd.tap(ecodes.KEY_DOWN, after=0.30)
            for _ in range(wall_col):
                kbd.tap(ecodes.KEY_RIGHT, after=0.40)
            time.sleep(1.4)
            kbd.tap(ecodes.KEY_ENTER, after=0.2)
            wait_proc_exit("wofi", timeout=10.0)
            time.sleep(4.2)
        else:
            print("Warning: wofi wallpaper picker did not appear within 10s", file=sys.stderr)

        # Scene 7: Search Light (Super+Space) + Wofi App Launcher (Alt+F)
        kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_SPACE, after=1.0)
        kbd.type_ascii("term", delay=0.11)
        time.sleep(1.6)
        kbd.tap(ecodes.KEY_ESC, after=0.5)

        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_F, after=0.2)
        if wait_for_proc("wofi", timeout=5.0):
            time.sleep(1.3)
            kbd.type_ascii("wez", delay=0.12)
            time.sleep(1.6)
            kbd.tap(ecodes.KEY_ESC, after=0.2)
            wait_proc_exit("wofi", timeout=3.0)
            time.sleep(0.5)
        else:
            print("Warning: wofi launcher did not appear within 5s", file=sys.stderr)

        # Scene 8: ZenNote (Super+N) + Wlogout Power Menu (Alt+L)
        kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_N, after=0.2)
        if wait_for_file(HUDNOTE_PID, timeout=5.0):
            time.sleep(1.0)
            kbd.type_ascii("arch linux gnome rice", delay=0.075)
            time.sleep(2.0)
            kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_N, after=0.6)
        else:
            print("Warning: hudnote did not appear within 5s", file=sys.stderr)

        kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_L, after=0.2)
        if wait_for_proc("wlogout", timeout=5.0):
            time.sleep(3.2)
            kbd.tap(ecodes.KEY_ESC, after=0.2)
            wait_proc_exit("wlogout", timeout=3.0)
            time.sleep(0.6)
        else:
            print("Warning: wlogout did not appear within 5s", file=sys.stderr)

        # Scene 9: Close demo kgx panes cleanly on workspace 4 & show clean clouds wallpaper desktop
        run_cmd(["pkill", "-x", "btop"])
        run_cmd(["pkill", "-x", "cava"])
        time.sleep(0.3)
        for _ in range(3):
            kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_F4, after=0.35)
        demo_panes_closed = True
        time.sleep(3.0)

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

        # Close any leftover popups/windows spawned on workspace 4 (NEVER kill kgx by PID!)
        run_cmd(["pkill", "-x", "wlogout"])
        run_cmd(["pkill", "-x", "wofi"])
        if HUDNOTE_PID.exists():
            try:
                pid = int(HUDNOTE_PID.read_text().strip())
                os.kill(pid, signal.SIGTERM)
            except Exception:
                pass
            HUDNOTE_PID.unlink(missing_ok=True)

        run_cmd(["pkill", "-x", "btop"])
        run_cmd(["pkill", "-x", "cava"])
        if kbd is not None and (not demo_panes_closed or not nautilus_closed or not chrome_closed):
            time.sleep(0.3)
            for _ in range(6):
                kbd.press_chord(ecodes.KEY_LEFTALT, ecodes.KEY_F4, after=0.35)

        terminate_procs(chrome_procs)
        terminate_procs(server_procs)
        shutil.rmtree(CHROME_PROFILE_DIR, ignore_errors=True)

        # Restore quick notes file
        if ORIG_NOTAS_BACKUP.exists():
            shutil.copy2(ORIG_NOTAS_BACKUP, NOTAS_FILE)
        elif state["had_notas"]:
            NOTAS_FILE.write_text("")
        else:
            NOTAS_FILE.unlink(missing_ok=True)

        # Restore original wallpaper, wal cache, and theme configs without tinting open terminals
        if ORIG_WALL_BACKUP.exists():
            shutil.copy2(ORIG_WALL_BACKUP, CURRENT_WALL)
        if ORIG_WAL_DIR_BACKUP.exists():
            shutil.copytree(ORIG_WAL_DIR_BACKUP, WAL_CACHE_DIR, dirs_exist_ok=True)
        for src_bak, dst_cfg in state["backed_configs"]:  # type: ignore[attr-defined]
            if src_bak.exists():
                dst_cfg.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_bak, dst_cfg)
        gsettings_set("org.gnome.desktop.background", "picture-uri-dark", str(state["orig_bg_dark"]))
        gsettings_set("org.gnome.desktop.background", "picture-uri", str(state["orig_bg_light"]))
        gsettings_set("org.gnome.desktop.screensaver", "picture-uri", str(state["orig_saver"]))
        if shutil.which("pywalfox"):
            run_cmd(["pywalfox", "update"])

        # Reset OSC colors on every pre-existing terminal owned by user
        reset_pts_colors(state["orig_pts"])  # type: ignore[arg-type]

        # Focus workspace 1 before shrinking workspace count back to orig_ws
        if kbd is not None:
            time.sleep(0.4)
            kbd.press_chord(ecodes.KEY_LEFTMETA, ecodes.KEY_HOME, after=0.5)
            kbd.close()
        gsettings_set("org.gnome.desktop.wm.preferences", "num-workspaces", str(state["orig_ws"]))

    if recording_ok:
        post_process(RAW_VIDEO)

    # Clean up temporary files
    RAW_VIDEO.unlink(missing_ok=True)
    ORIG_WALL_BACKUP.unlink(missing_ok=True)
    ORIG_NOTAS_BACKUP.unlink(missing_ok=True)
    PALETTE_PNG.unlink(missing_ok=True)
    shutil.rmtree(ORIG_WAL_DIR_BACKUP, ignore_errors=True)
    shutil.rmtree(ORIG_CONFIGS_BACKUP, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
