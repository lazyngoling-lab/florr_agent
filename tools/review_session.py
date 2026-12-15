#!/usr/bin/env python3
"""
review_session.py (v2) - Xem lai va kiem tra mot phien ghi (anh + phim bam).

Dat file nay tai:  C:\\florr_agent\\tools\\review_session.py

Cach dung (tu thu muc goc du an, da kich hoat .venv):
    python tools\\review_session.py                      xem phien moi nhat
    python tools\\review_session.py session_20261214_070322
    python tools\\review_session.py latest --summary     chi in thong ke, khong mo cua so
    python tools\\review_session.py latest --scale 1.2   phong to/thu nho cua so

Phim dieu khien trong cua so xem:
    SPACE  phat / tam dung        ,  .   lui / tien 1 khung
    j  l   lui / tien 1 giay      [  ]   cham hon / nhanh hon
    g      ve dau phien           q hoac ESC  thoat

O ban phim phia duoi: XANH = phim dang duoc giu, VANG = phim vua duoc bam trong khoang
giua 2 khung (bam rat ngan). Phien cu (khong co cot tapped) van xem duoc.
"""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

# (phim, nhan, x, y, rong) - don vi o phim
LAYOUT = (
    [(str(d), str(d), i, 0, 1) for i, d in enumerate([1, 2, 3, 4, 5, 6, 7, 8, 9, 0])]
    + [("q", "Q", 0.5, 1, 1), ("w", "W", 1.5, 1, 1), ("e", "E", 2.5, 1, 1), ("r", "R", 3.5, 1, 1)]
    + [("k", "K", 5.2, 1, 1), ("l", "L", 6.2, 1, 1), ("o", "O", 7.2, 1, 1), (";", ";", 8.2, 1, 1)]
    + [("a", "A", 0.75, 2, 1), ("s", "S", 1.75, 2, 1), ("d", "D", 2.75, 2, 1), ("m", "M", 5.2, 2, 1)]
    + [("shift", "SHIFT", 0, 3, 2.5), ("space", "SPACE", 3, 3, 5)]
    + [("z", "Z", 9, 3, 1), ("x", "X", 10, 3, 1), ("c", "C", 11, 3, 1)]
    + [("alt", "ALT", 0, 4, 1.5), ("enter", "ENTER", 3, 4, 2), ("esc", "ESC", 5.5, 4, 1.5)]
    + [("up", "^", 12.5, 1, 1), ("left", "<", 11.5, 2, 1),
       ("down", "v", 12.5, 2, 1), ("right", ">", 13.5, 2, 1)]
)
UNIT = 26          # kich thuoc 1 o phim (pixel)
PANEL_H = 190      # chieu cao bang phim phia duoi

# Nhom hanh dong theo bang dieu khien cua florr.io (wiki)
GROUPS = [
    ("di chuyen (w, a, s, d)", {"w", "a", "s", "d"}),
    ("tan cong / phong thu (space, shift)", {"space", "shift"}),
    ("doi petal trong o (0-9)", {str(d) for d in range(10)}),
    ("toc do xoay petal (q, e)", {"q", "e"}),
    ("doi loadout chinh/phu (r)", {"r"}),
    ("nap/luu loadout (k, l, o)", {"k", "l", "o"}),
    ("quan sat: minimap (m), thong tin them / mau zone (alt)", {"m", "alt"}),
    ("mo bang UI: inventory (z), talents (x), crafting (c)", {"z", "x", "c"}),
    ("chat / cai dat (enter, esc)", {"enter", "esc"}),
]


# ------------------------------------------------------------------ nap du lieu
def find_root(explicit=None):
    if explicit:
        return Path(explicit).resolve()
    here = Path(__file__).resolve().parent
    for cand in [here, *here.parents, Path.cwd()]:
        if (cand / "config" / "config.yaml").exists():
            return cand
    return Path.cwd()


def resolve_session(root, name):
    raw = root / "data" / "raw"
    if name in (None, "latest"):
        sessions = sorted(p for p in raw.glob("session_*") if p.is_dir())
        if not sessions:
            sys.exit(f"Khong co phien nao trong {raw}")
        return sessions[-1]
    p = Path(name)
    if p.is_dir():
        return p
    p = raw / name
    if p.is_dir():
        return p
    sys.exit(f"Khong tim thay phien: {name}")


def split_keys(text):
    return frozenset(k for k in (text or "").split("+") if k)


def load_actions(session_dir):
    """Tra ve (danh sach (frame_idx, t_ms, pressed, tapped), co_cot_tapped)."""
    rows = []
    has_tapped = False
    with open(session_dir / "actions.csv", newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        has_tapped = "tapped" in (reader.fieldnames or [])
        for r in reader:
            rows.append((int(r["frame_idx"]), int(r["t_ms"]),
                         split_keys(r["pressed"]), split_keys(r.get("tapped"))))
    return rows, has_tapped


def load_marks(session_dir):
    """Danh sach frame_idx cua cac moc danh dau (F8)."""
    p = session_dir / "marks.csv"
    if not p.exists():
        return []
    with open(p, newline="", encoding="utf-8") as f:
        return [int(r["frame_idx"]) for r in csv.DictReader(f)]


def load_meta(session_dir):
    p = session_dir / "meta.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


# ------------------------------------------------------------------ thong ke
def print_summary(session_dir, rows, meta, has_tapped, marks=()):
    frames_dir = session_dir / "frames"
    n = len(rows)
    print(f"Phien: {session_dir.name}")
    for k in ("zone", "loadout", "note", "game_version", "effective_fps",
              "dropped_frames", "detail_frames", "ended_reason"):
        if k in meta:
            print(f"  {k}: {meta[k]}")
    if n == 0:
        print("Khong co khung nao.")
        return

    dur = (rows[-1][1] - rows[0][1]) / 1000
    active = [p | tp for _, _, p, tp in rows]          # nhan hanh dong = pressed + tapped
    idle = sum(1 for a in active if not a)
    print(f"\nKhung: {n}  | thoi luong: {dur:.1f}s  | khung khong bam phim: {idle} ({100 * idle / n:.0f}%)")

    per_key = Counter()
    combos = Counter()
    for a in active:
        for k in a:
            per_key[k] += 1
        if a:
            combos["+".join(sorted(a))] += 1
    print("\nSo khung theo tung phim:")
    for k, v in per_key.most_common():
        print(f"  {k:>6}: {v:5d} ({100 * v / n:4.1f}%)")
    print("\nTo hop pho bien:")
    for k, v in combos.most_common(8):
        print(f"  {k:>12}: {v}")

    if has_tapped:
        tap_only = Counter()
        for _, _, p, tp in rows:
            for k in tp - p:
                tap_only[k] += 1
        if tap_only:
            print("\nPhim bam ngan, chi bat duoc nho cot 'tapped' (khong co trong 'pressed'):")
            print("  " + "  ".join(f"{k}:{v}" for k, v in tap_only.most_common()))
    else:
        print("\n(Phien cu: khong co cot 'tapped', phim bam ngan hon 1 khung co the bi sot. "
              "Xem keys.csv de doi chieu.)")

    best = cur = 0
    for a in active:
        cur = cur + 1 if not a else 0
        best = max(best, cur)
    print(f"\nDoan khong bam phim dai nhat: {best} khung (~{best / max(meta.get('fps_target', 10), 1):.1f}s)")

    print("\nDo phu theo nhom hanh dong:")
    for label, keys in GROUPS:
        seen = sorted(keys & set(per_key))
        mark = "co" if seen else "THIEU"
        print(f"  [{mark:>5}] {label}" + (f"  -> {' '.join(seen)}" if seen else ""))

    ui = sum(1 for a in active if a & {"z", "x", "c", "enter", "esc"})
    if ui:
        print(f"\nLuu y: {ui} khung co phim mo bang UI/chat (z, x, c, enter, esc). Khi bang dang mo, "
              "phim khac co the khong con tac dong len hoa; nen gan nhan de loai khoi du lieu chien dau.")

    if marks:
        print(f"\nMoc danh dau (F8): {len(marks)} tai khung {list(marks)[:10]}"
              "  -> nen loai khoang +-30 khung quanh moc khoi du lieu huan luyen chien dau.")

    missing = [f for f, _, _, _ in rows if not (frames_dir / f"{f:06d}.jpg").exists()]
    if missing:
        print(f"\nCANH BAO: thieu {len(missing)} file anh (vi du khung {missing[:5]})")
    else:
        print("\nTat ca file anh deu co mat.")
    crops_dir = session_dir / "crops"
    if crops_dir.exists():
        for sub in sorted(p for p in crops_dir.iterdir() if p.is_dir()):
            print(f"crops/{sub.name}: {len(list(sub.glob('*.png')))} anh")
    detail_dir = session_dir / "detail"
    if detail_dir.exists():
        print(f"detail/: {len(list(detail_dir.glob('*.jpg')))} anh goc")


# ------------------------------------------------------------------ ve hinh
def render(session_dir, fidx, last_idx, t_ms, pressed, tapped, scale, playing, speed, marked=False):
    import cv2
    import numpy as np

    path = session_dir / "frames" / f"{fidx:06d}.jpg"
    img = cv2.imread(str(path))
    if img is None:
        img = np.zeros((360, 640, 3), np.uint8)
        cv2.putText(img, "frame missing", (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 255), 2)
    h, w = img.shape[:2]
    img = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_LINEAR)
    w = img.shape[1]

    panel = np.full((PANEL_H, w, 3), 24, np.uint8)
    state = "PLAY" if playing else "PAUSE"
    cv2.putText(panel, f"frame {fidx}/{last_idx}   t={t_ms / 1000:.1f}s   x{speed:g}   {state}",
                (10, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (230, 230, 230), 1, cv2.LINE_AA)
    ox, oy = 10, 34
    for key, label, x, y, kw in LAYOUT:
        x0 = int(ox + x * UNIT)
        y0 = int(oy + y * UNIT)
        x1 = int(x0 + kw * UNIT - 3)
        y1 = int(y0 + UNIT - 3)
        held = key in pressed
        tap = key in tapped and not held
        if held:
            cv2.rectangle(panel, (x0, y0), (x1, y1), (60, 200, 60), -1)      # xanh
        elif tap:
            cv2.rectangle(panel, (x0, y0), (x1, y1), (0, 190, 255), -1)      # vang
        cv2.rectangle(panel, (x0, y0), (x1, y1), (110, 110, 110), 1)
        color = (0, 0, 0) if (held or tap) else (150, 150, 150)
        scale_t = 0.42 if len(label) > 1 else 0.5
        (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale_t, 1)
        cv2.putText(panel, label, (x0 + (x1 - x0 - tw) // 2, y0 + (y1 - y0 + th) // 2),
                    cv2.FONT_HERSHEY_SIMPLEX, scale_t, color, 1, cv2.LINE_AA)
    if marked:
        cv2.putText(panel, "MARK (F8)", (w - 110, 44), cv2.FONT_HERSHEY_SIMPLEX, 0.6,
                    (60, 60, 255), 2, cv2.LINE_AA)
    cv2.putText(panel, "GREEN held   YELLOW tapped between frames", (w - 330, 22),
                cv2.FONT_HERSHEY_SIMPLEX, 0.42, (140, 140, 140), 1, cv2.LINE_AA)
    cv2.putText(panel, "SPACE play/pause   , . step   j l +-1s   [ ] speed   g start   q quit",
                (10, PANEL_H - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.42, (140, 140, 140), 1, cv2.LINE_AA)
    return np.vstack([img, panel])


def view(session_dir, rows, scale, marks=()):
    import cv2

    n = len(rows)
    idx, playing, speed = 0, False, 1.0
    win = "florr review"
    cv2.namedWindow(win, cv2.WINDOW_AUTOSIZE)
    while True:
        fidx, t_ms, pressed, tapped = rows[idx]
        near = any(abs(fidx - m) <= 15 for m in marks)
        cv2.imshow(win, render(session_dir, fidx, rows[-1][0], t_ms, pressed, tapped,
                               scale, playing, speed, near))

        if playing and idx < n - 1:
            delay = max(1, int((rows[idx + 1][1] - t_ms) / speed))
        else:
            delay = 50
        k = cv2.waitKey(delay) & 0xFF

        if k in (ord("q"), 27):
            break
        elif k == ord(" "):
            playing = not playing
        elif k == ord(","):
            idx, playing = max(0, idx - 1), False
        elif k == ord("."):
            idx, playing = min(n - 1, idx + 1), False
        elif k == ord("j"):
            idx = max(0, idx - 10)
        elif k == ord("l"):
            idx = min(n - 1, idx + 10)
        elif k == ord("g"):
            idx = 0
        elif k == ord("["):
            speed = max(0.25, speed / 2)
        elif k == ord("]"):
            speed = min(4.0, speed * 2)
        elif playing:
            if idx < n - 1:
                idx += 1
            else:
                playing = False
        if cv2.getWindowProperty(win, cv2.WND_PROP_VISIBLE) < 1:
            break
    cv2.destroyAllWindows()


# ------------------------------------------------------------------ main
def main():
    ap = argparse.ArgumentParser(description="Xem lai phien ghi florr.io")
    ap.add_argument("session", nargs="?", default="latest", help="Ten phien, duong dan, hoac 'latest'")
    ap.add_argument("--root", help="Thu muc goc du an (mac dinh: tu tim)")
    ap.add_argument("--summary", action="store_true", help="Chi in thong ke")
    ap.add_argument("--scale", type=float, default=1.4, help="He so phong to anh (mac dinh 1.4)")
    ap.add_argument("--snapshot", type=int, metavar="FRAME", help="Luu 1 khung ra file PNG thay vi mo cua so")
    ap.add_argument("--out", default="snapshot.png", help="Ten file cho --snapshot")
    args = ap.parse_args()

    root = find_root(args.root)
    session_dir = resolve_session(root, args.session)
    rows, has_tapped = load_actions(session_dir)
    meta = load_meta(session_dir)
    marks = load_marks(session_dir)

    if args.summary:
        print_summary(session_dir, rows, meta, has_tapped, marks)
        return
    if not rows:
        sys.exit("Phien nay khong co khung nao.")

    if args.snapshot is not None:
        import cv2
        match = [r for r in rows if r[0] == args.snapshot]
        if not match:
            sys.exit(f"Khong co khung {args.snapshot}")
        f, t, p, tp = match[0]
        near = any(abs(f - m) <= 15 for m in marks)
        cv2.imwrite(args.out, render(session_dir, f, rows[-1][0], t, p, tp, args.scale, False, 1.0, near))
        print(f"Da luu {args.out}")
        return

    print_summary(session_dir, rows, meta, has_tapped, marks)
    print("\nMo cua so xem lai... (nhan q de thoat)")
    view(session_dir, rows, args.scale, marks)


if __name__ == "__main__":
    main()