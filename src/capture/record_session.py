#!/usr/bin/env python3
"""
record_session.py (v2) - Ghi mot phien choi florr.io: anh man hinh + phim bam.

Dat file nay tai:  C:\\florr_agent\\src\\capture\\record_session.py

Cach dung (chay tu thu muc goc du an, da kich hoat .venv):
    python src\\capture\\record_session.py --zone Garden --loadout "yucca-basil" --note "farm"
    python src\\capture\\record_session.py --preview-crops     (kiem tra cac vung crop, khong ghi phien)

Quy trinh:
  1. Chay lenh. Script dem nguoc (mac dinh 5 giay). Chuyen sang cua so game.
  2. Bip cao = bat dau ghi. pause_toggle: bip thap = dung, bip trung = tiep tuc.
     kill_switch: dung han va luu (bip hai tieng). Doi cac phim trong config.yaml (muc safety: kill_switch, pause_toggle, mark_key)
     (khuyen dung kill_switch: f10, pause_toggle: f9; F12 mo DevTools cua trinh duyet).

Ket qua trong data/raw/session_YYYYMMDD_HHMMSS/:
  frames/000001.jpg ...      anh da resize (de huan luyen chinh sach)
  actions.csv                moi khung: frame_idx, t_ms, pressed, tapped
                               pressed = cac phim dang giu luc chup khung
                               tapped  = cac phim co su kien NHAN trong khoang tu khung truoc
                                         (bat duoc ca phim bam rat ngan lot giua 2 khung)
                             Nhan hanh dong cua khung = pressed + tapped.
  keys.csv                   su kien tho: t_ms, frame_idx, key, event (down/up)
  marks.csv + marks/*.png    moi lan bam phim danh dau (mac dinh F8): ghi khung va luu
                             1 anh GOC toan man hinh. Dung khi gap AFK check hoac su kien la:
                             bam F8 truoc, roi moi xu ly. Cac khung gan moc nen bi loai khoi du lieu huan luyen.
  crops/<ten>/000001.png     (tuy chon) vung cat tu anh GOC, khong bi thu nho: minimap, thanh petal...
  detail/000123.jpg          (tuy chon) anh GOC toan man hinh, thua (vd moi 1 giay)
  meta.json                  thong tin phien

Phim luon duoc ghi them (ngoai danh sach trong config): m, alt, k, l, o, ;, enter, esc.

Luu y rieng tu: anh co the chua ten nguoi choi khac va chat. Khong dua len git.
Chi ghi tren Sandbox server da duoc M28 cho phep.
"""
import argparse
import csv
import json
import platform
import queue
import shutil
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
import mss
import numpy as np
import yaml
from pynput import keyboard

try:
    import winsound  # chi co tren Windows
except ImportError:
    winsound = None

# Phim theo bang dieu khien cua game: M (minimap), ALT (thong tin them + mau zone),
# K/L + 0-9 (nap loadout), O (luu loadout), ; (debug), ENTER (chat), ESC (cai dat)
EXTRA_KEYS = {"m", "alt", "k", "l", "o", ";", "enter", "esc"}


# ------------------------------------------------------------------ tien ich
def set_dpi_aware():
    """Tranh bi Windows scaling lam sai toa do chup man hinh."""
    if sys.platform != "win32":
        return
    import ctypes
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def find_root(explicit=None):
    """Tim thu muc goc du an (noi co config/config.yaml)."""
    if explicit:
        return Path(explicit).resolve()
    here = Path(__file__).resolve().parent
    for cand in [here, *here.parents, Path.cwd()]:
        if (cand / "config" / "config.yaml").exists():
            return cand
    return Path.cwd()


def key_name(key):
    """Chuan hoa ten phim. Dung ma vk de '1' van la '1' khi dang giu Shift."""
    if isinstance(key, keyboard.KeyCode):
        vk = getattr(key, "vk", None)
        if vk is not None:
            if 0x30 <= vk <= 0x39:        # 0-9 hang tren
                return chr(vk)
            if 0x41 <= vk <= 0x5A:        # a-z
                return chr(vk).lower()
            if sys.platform == "win32" and vk == 0xBA:          # ; (ban phim US)
                return ";"
            if sys.platform != "win32":                          # keysym X11 (thu tren Linux)
                if 0x61 <= vk <= 0x7A:
                    return chr(vk)
                if vk == 0x3B:
                    return ";"
        if key.char:
            return key.char.lower()
        return None
    name = getattr(key, "name", None)
    if name in ("shift", "shift_l", "shift_r"):
        return "shift"
    if name in ("alt", "alt_l", "alt_r", "alt_gr"):
        return "alt"
    return name


def get_monitor(sct, cap):
    region = cap.get("region")
    if region:
        left, top, width, height = region
        return {"left": left, "top": top, "width": width, "height": height}
    return sct.monitors[int(cap["monitor"])]


def make_mss():
    return (getattr(mss, "MSS", None) or mss.mss)()   # tuong thich ban mss moi/cu


def grab_bgr(sct, mon):
    shot = sct.grab(mon)
    return np.ascontiguousarray(np.asarray(shot)[:, :, :3])   # BGRA -> BGR


def parse_crops(cfg, width, height):
    """Doc cac vung crop (toa do tren anh goc), cat cho nam trong man hinh."""
    crops = {}
    for name, box in (cfg.get("crops") or {}).items():
        safe = "".join(c for c in str(name) if c.isalnum() or c == "_")
        left, top, w, h = [int(v) for v in box]
        l2, t2 = max(0, left), max(0, top)
        r2, b2 = min(width, left + w), min(height, top + h)
        if r2 - l2 < 4 or b2 - t2 < 4:
            print(f"CANH BAO: vung crop '{name}' nam ngoai man hinh {width}x{height}, bo qua.")
            continue
        crops[safe] = (l2, t2, r2, b2)
    return crops


def preview_crops(cfg, delay):
    """Chup 1 anh goc va ve cac khung crop len do de ban kiem tra toa do."""
    cap = cfg["capture"]
    print(f"Chuyen sang game (neu muon) va mo minimap/giu Alt neu can. Chup sau {delay} giay...")
    for i in range(delay, 0, -1):
        print(f"  {i}...", flush=True)
        time.sleep(1)
    with make_mss() as sct:
        mon = get_monitor(sct, cap)
        img = grab_bgr(sct, mon)
    h, w = img.shape[:2]
    crops = parse_crops(cfg, w, h)
    if not crops:
        print("Chua co vung crop nao trong config.yaml (muc 'crops').")
    for name, (l, t, r, b) in crops.items():
        cv2.rectangle(img, (l, t), (r, b), (0, 0, 255), 2)
        cv2.putText(img, name, (l, max(14, t - 6)), cv2.FONT_HERSHEY_SIMPLEX, 0.5,
                    (0, 0, 255), 1, cv2.LINE_AA)
    return img


# ------------------------------------------------------------------ ghi phien
class Recorder:
    Q_LIMIT = 200      # so muc toi da cho trong hang doi ghi dia truoc khi bo khung

    def __init__(self, cfg, session_dir, fps, max_seconds, beep_enabled):
        self.cfg = cfg
        cap = cfg["capture"]
        self.cap = cap
        self.session_dir = session_dir
        self.frames_dir = session_dir / "frames"
        self.frames_dir.mkdir(parents=True, exist_ok=True)

        self.fps = fps
        self.size = tuple(cap["resize"])               # (rong, cao)
        self.jpg_params = [int(cv2.IMWRITE_JPEG_QUALITY), int(cap["jpeg_quality"])]
        self.png_params = [int(cv2.IMWRITE_PNG_COMPRESSION), 3]
        self.detail_every = float(cap.get("detail_every_s", 0) or 0)
        self.max_seconds = max_seconds
        self.beep_enabled = beep_enabled

        cfg_keys = {str(k).lower() for k in cfg["keys"]["record"]}
        self.added_keys = sorted(EXTRA_KEYS - cfg_keys)
        self.record_keys = cfg_keys | EXTRA_KEYS
        self.kill_key = str(cfg["safety"]["kill_switch"]).lower()
        self.pause_key = str(cfg["safety"]["pause_toggle"]).lower()
        self.mark_key = str(cfg["safety"].get("mark_key", "f8")).lower()
        self.mark_pending = False
        self.mark_count = 0

        self.stop_event = threading.Event()
        self.paused = False
        self.held = set()                  # moi phim dang giu (de loai auto-repeat)
        self.touched = set()               # phim co su kien NHAN tu khung truoc
        self.lock = threading.Lock()

        self.t0 = None
        self.frame_idx = 0
        self.dropped = 0
        self.late = 0
        self.detail_count = 0
        self._last_detail_ms = -10**9
        self.crops = {}
        self.monitor_size = (0, 0)
        self.end_reason = "unknown"

        self.q = queue.Queue()
        self._keys_f = open(session_dir / "keys.csv", "w", newline="", encoding="utf-8")
        self._keys_w = csv.writer(self._keys_f)
        self._keys_w.writerow(["t_ms", "frame_idx", "key", "event"])
        self._act_f = open(session_dir / "actions.csv", "w", newline="", encoding="utf-8")
        self._act_w = csv.writer(self._act_f)
        self._act_w.writerow(["frame_idx", "t_ms", "pressed", "tapped"])
        self._marks_f = open(session_dir / "marks.csv", "w", newline="", encoding="utf-8")
        self._marks_w = csv.writer(self._marks_f)
        self._marks_w.writerow(["mark_n", "frame_idx", "t_ms"])

    # ---- am thanh bao hieu (khi choi toan man hinh khong nhin duoc console)
    def beep(self, freq, ms=120):
        if self.beep_enabled and winsound:
            threading.Thread(target=winsound.Beep, args=(freq, ms), daemon=True).start()

    # ---- ban phim
    def _snapshot_pressed(self):
        return sorted(k for k in self.held if k in self.record_keys)

    def _recording(self):
        return self.t0 is not None and not self.paused

    def _log_key(self, name, event):
        if not self._recording():
            return
        t_ms = int((time.perf_counter() - self.t0) * 1000)
        self._keys_w.writerow([t_ms, self.frame_idx, name, event])
        self._keys_f.flush()

    def on_press(self, key):
        name = key_name(key)
        if name is None:
            return
        with self.lock:
            if name in self.held:          # auto-repeat cua he dieu hanh
                return
            self.held.add(name)
            if name == self.kill_key:
                self.end_reason = "kill_switch"
                self.stop_event.set()
                return
            if name == self.pause_key:
                self.paused = not self.paused
                print("TAM DUNG" if self.paused else "TIEP TUC", flush=True)
                self.beep(440 if self.paused else 660)
                return
            if name == self.mark_key:
                if self._recording():
                    self.mark_pending = True
                return
            if name in self.record_keys:
                if self._recording():
                    self.touched.add(name)
                self._log_key(name, "down")

    def on_release(self, key):
        name = key_name(key)
        if name is None:
            return
        with self.lock:
            if name in self.held:
                self.held.discard(name)
                if name in self.record_keys:
                    self._log_key(name, "up")

    # ---- ghi file (luong rieng de khong chan vong chup)
    def _writer(self):
        while True:
            item = self.q.get()
            if item is None:
                break
            path, img, params = item
            cv2.imwrite(path, img, params)

    # ---- vong chup chinh
    def run(self):
        writer = threading.Thread(target=self._writer, daemon=True)
        writer.start()

        interval = 1.0 / self.fps
        with make_mss() as sct:
            mon = get_monitor(sct, self.cap)
            self.monitor_size = (mon["width"], mon["height"])
            self.crops = parse_crops(self.cfg, *self.monitor_size)
            for name in self.crops:
                (self.session_dir / "crops" / name).mkdir(parents=True, exist_ok=True)
            if self.detail_every > 0:
                (self.session_dir / "detail").mkdir(parents=True, exist_ok=True)

            self.t0 = time.perf_counter()
            deadline = self.t0 + self.max_seconds
            try:
                self._capture_loop(sct, mon, interval, deadline)
            except KeyboardInterrupt:
                self.end_reason = "ctrl_c"

        self.q.put(None)
        writer.join()
        self._keys_f.close()
        self._act_f.close()
        self._marks_f.close()

    def _capture_loop(self, sct, mon, interval, deadline):
        next_t = self.t0
        last_report = self.t0
        while not self.stop_event.is_set():
            now = time.perf_counter()
            if now >= deadline:
                self.end_reason = "max_duration"
                break

            if self.paused:
                time.sleep(0.05)
                next_t = time.perf_counter()
                continue

            img = grab_bgr(sct, mon)

            if self.q.qsize() >= self.Q_LIMIT:       # o dia ghi khong kip: bo khung
                self.dropped += 1
            else:
                t_ms = int((time.perf_counter() - self.t0) * 1000)
                with self.lock:
                    pressed = "+".join(self._snapshot_pressed())
                    tapped = sorted(self.touched)
                idx = self.frame_idx + 1

                small = cv2.resize(img, self.size, interpolation=cv2.INTER_AREA)
                self.q.put((str(self.frames_dir / f"{idx:06d}.jpg"), small, self.jpg_params))
                for name, (l, t, r, b) in self.crops.items():
                    crop = np.ascontiguousarray(img[t:b, l:r])
                    self.q.put((str(self.session_dir / "crops" / name / f"{idx:06d}.png"),
                                crop, self.png_params))
                if self.detail_every > 0 and t_ms - self._last_detail_ms >= self.detail_every * 1000:
                    self.q.put((str(self.session_dir / "detail" / f"{idx:06d}.jpg"), img, self.jpg_params))
                    self._last_detail_ms = t_ms
                    self.detail_count += 1

                self.frame_idx = idx
                with self.lock:
                    self.touched -= set(tapped)      # giu lai phim vua bam trong luc xu ly
                self._act_w.writerow([idx, t_ms, pressed, "+".join(tapped)])

                if self.mark_pending:                 # nguoi dung bam phim danh dau
                    self.mark_pending = False
                    self.mark_count += 1
                    mdir = self.session_dir / "marks"
                    mdir.mkdir(exist_ok=True)
                    self.q.put((str(mdir / f"{idx:06d}_m{self.mark_count}.png"), img, self.png_params))
                    self._marks_w.writerow([self.mark_count, idx, t_ms])
                    self._marks_f.flush()
                    self.beep(1200, 80)

            if now - last_report >= 10:
                last_report = now
                el = now - self.t0
                print(f"[{int(el)}s] khung={self.frame_idx} "
                      f"fps~{self.frame_idx / max(el, 1e-6):.1f} "
                      f"hang_doi={self.q.qsize()} roi={self.dropped}", flush=True)

            next_t += interval
            wait = next_t - time.perf_counter()
            if wait > 0:
                time.sleep(wait)
            elif wait < -interval:          # tre qua 1 khung: dong bo lai
                self.late += 1
                next_t = time.perf_counter()

    def stats(self):
        dur = time.perf_counter() - self.t0 if self.t0 else 0.0
        return {
            "frames": self.frame_idx,
            "duration_s": round(dur, 1),
            "effective_fps": round(self.frame_idx / dur, 2) if dur else 0,
            "dropped_frames": self.dropped,
            "late_frames": self.late,
            "detail_frames": self.detail_count,
            "marks": self.mark_count,
            "ended_reason": self.end_reason,
        }


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description="Ghi phien choi florr.io (anh + phim)")
    ap.add_argument("--root", help="Thu muc goc du an (mac dinh: tu tim)")
    ap.add_argument("--fps", type=float, help="Ghi de fps trong config")
    ap.add_argument("--delay", type=int, default=5, help="Dem nguoc truoc khi ghi (giay)")
    ap.add_argument("--max-minutes", type=float, default=30, help="Do dai toi da cua phien")
    ap.add_argument("--zone", default="", help="Zone dang choi (Garden, Desert...)")
    ap.add_argument("--loadout", default="", help="Mo ta ngan loadout")
    ap.add_argument("--note", default="", help="Ghi chu tu do")
    ap.add_argument("--no-beep", action="store_true", help="Tat tieng bip")
    ap.add_argument("--preview-crops", action="store_true",
                    help="Chup 1 anh va ve cac vung crop ra crops_preview.png, khong ghi phien")
    args = ap.parse_args()

    set_dpi_aware()
    root = find_root(args.root)
    cfg_path = root / "config" / "config.yaml"
    if not cfg_path.exists():
        print(f"Khong tim thay {cfg_path}. Dung --root de chi thu muc goc.")
        sys.exit(1)
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))

    if args.preview_crops:
        img = preview_crops(cfg, args.delay)
        out = root / "crops_preview.png"
        cv2.imwrite(str(out), img)
        print(f"Da luu {out}. Mo file de kiem tra cac khung do.")
        return

    fps = args.fps or float(cfg["capture"]["fps"])
    raw_dir = root / cfg["paths"]["raw_dir"]
    session_name = datetime.now().strftime("session_%Y%m%d_%H%M%S")
    session_dir = raw_dir / session_name

    free_gb = shutil.disk_usage(root).free / 1e9
    print(f"Thu muc goc: {root}")
    print(f"Dung luong trong: {free_gb:.1f} GB")
    if free_gb < 5:
        print("CANH BAO: con duoi 5 GB trong. Hay don dep truoc khi ghi.")

    rec = Recorder(cfg, session_dir, fps, args.max_minutes * 60, not args.no_beep)
    if rec.added_keys:
        print("Phim duoc ghi them tu dong: " + " ".join(rec.added_keys))
    if cfg.get("crops"):
        print("Vung crop: " + ", ".join(cfg["crops"].keys()))
    if rec.detail_every > 0:
        print(f"Anh goc chi tiet: moi {rec.detail_every:g} giay")

    meta = {
        "session": session_name,
        "started_at": datetime.now().isoformat(timespec="seconds"),
        "game_version": cfg["project"]["game_version"],
        "server": cfg["project"]["server"],
        "zone": args.zone,
        "loadout": args.loadout,
        "note": args.note,
        "fps_target": fps,
        "saved_size": list(rec.size),
        "jpeg_quality": rec.jpg_params[1],
        "detail_every_s": rec.detail_every,
        "crops": cfg.get("crops") or {},
        "record_keys": sorted(rec.record_keys),
        "kill_switch": rec.kill_key,
        "pause_toggle": rec.pause_key,
        "mark_key": rec.mark_key,
        "platform": platform.platform(),
    }
    meta_path = session_dir / "meta.json"

    listener = keyboard.Listener(on_press=rec.on_press, on_release=rec.on_release)
    listener.start()

    print(f"Phien: {session_name}")
    print(f"Dung {rec.kill_key.upper()} de dung han, {rec.pause_key.upper()} de tam dung/tiep tuc, "
          f"{rec.mark_key.upper()} de danh dau su kien (vd AFK check). Bat dau sau {args.delay} giay...")
    try:
        for i in range(args.delay, 0, -1):
            print(f"  {i}...", flush=True)
            time.sleep(1)
        rec.beep(880, 250)
        print("DANG GHI. Chuyen sang cua so game.", flush=True)
        rec.run()
    except KeyboardInterrupt:
        rec.end_reason = "ctrl_c"
        rec.stop_event.set()
        rec.q.put(None)
    finally:
        listener.stop()
        rec.beep(330, 150)
        time.sleep(0.2)
        rec.beep(330, 150)

    meta["monitor_size"] = list(rec.monitor_size)
    meta.update(rec.stats())
    meta_path.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    s = rec.stats()
    print(f"Xong. {s['frames']} khung, {s['duration_s']}s, "
          f"fps thuc te {s['effective_fps']}, roi {s['dropped_frames']}.")
    print(f"Luu tai: {session_dir}")
    time.sleep(0.5)


if __name__ == "__main__":
    main()