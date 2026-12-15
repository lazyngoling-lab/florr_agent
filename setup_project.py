#!/usr/bin/env python3
"""
setup_project.py - Tao cau truc thu muc cho du an florr.io agent.

Cach dung (Windows, trong CMD hoac PowerShell):
    python setup_project.py --root D:\\florr_agent
    python setup_project.py                      (se hoi duong dan)
    python setup_project.py --root D:\\florr_agent --force   (ghi de file mau)

Script an toan khi chay lai: thu muc da co thi giu nguyen,
file da co thi KHONG bi ghi de (tru khi dung --force).
Luu y: nen dat --root o tren SSD, tranh duong dan co dau tieng Viet hoac khoang trang.
"""
import argparse
import sys
from pathlib import Path

# ---------------------------------------------------------------- thu muc
FOLDERS = [
    "config",
    # du lieu
    "data/raw",              # cac phien ghi: anh + phim (KHONG dua len git)
    "data/processed",        # du lieu da resize / chia train-val
    "data/labels",           # nhan mob, HUD (tu dong + sua tay)
    "data/external",         # tai lieu tham khao (wiki, ghi chu)
    # tri thuc viet tay
    "knowledge",
    # mo hinh
    "models/checkpoints",
    "models/onnx",
    "models/quantized",
    # ma nguon
    "src/capture",           # chup man hinh + ghi phim
    "src/vision",            # doc HUD, nhan dien mob
    "src/policy",            # bot luat cung, behavior cloning, RL
    "src/control",           # gui phim, state machine, kill-switch
    "src/utils",
    "tools",                 # script phu: xem lai phien ghi, gan nhan
    "notebooks",             # Colab / Kaggle
    "tests",
    # bao cao va bang chung
    "logs",
    "reports/figures",
    "reports/drafts",
    "docs/permission",       # email xin phep + phan hoi cua M28
]

# ---------------------------------------------------------------- file mau
README = """# florr.io Agent (do an mon AI va tu dong hoa - IUH)

Agent choi florr.io tren **Sandbox server** (da duoc M28 cap phep), dieu khien
hoan toan bang ban phim, dua tren anh man hinh.

## Nguyen tac
- Chi chay tren Sandbox server, bang tai khoan tach biet. Khong dung server chinh.
- Chi dung anh man hinh va phim bam. Khong bat goi tin mang, khong doc/dich nguoc
  ma client, khong khai thac loi game.
- Luon co kill-switch (phim dung khan cap) khi agent dang dieu khien.
- Lam mo ten nguoi choi va noi dung chat truoc khi dua anh vao bao cao.

## Cau truc
- `config/`      cau hinh (config.yaml)
- `data/raw/`    cac phien ghi (anh + phim), moi phien mot thu muc
- `knowledge/`   bang tri thuc viet tay (mob, petal)
- `models/`      checkpoint, ONNX, ban luong tu hoa
- `src/`         ma nguon (capture, vision, policy, control, utils)
- `docs/permission/` bang chung xin phep tu M28

## Cai dat
    python -m venv .venv
    .venv\\Scripts\\activate
    pip install -r requirements.txt
"""

GITIGNORE = """# du lieu lon va rieng tu
data/raw/
data/processed/
models/checkpoints/
models/onnx/
models/quantized/
logs/

# python
.venv/
__pycache__/
*.pyc
.ipynb_checkpoints/

# he thong
Thumbs.db
.DS_Store
"""

REQUIREMENTS = """# Thu thap du lieu
mss>=9.0
numpy>=1.24
opencv-python>=4.8
pynput>=1.7
pyyaml>=6.0
pillow>=10.0

# Giai doan sau (bo comment khi can)
# onnxruntime>=1.17
# torch
# ultralytics
"""

CONFIG = """# Cau hinh thu thap du lieu - chinh lai cho dung may cua ban
project:
  game_version: "unknown"     # ghi lai moi lan thu du lieu
  server: "sandbox"

capture:
  monitor: 1                  # man hinh chinh
  region: null                # null = toan man hinh; hoac [left, top, width, height]
  fps: 10                     # so khung ghi moi giay
  resize: [640, 360]          # kich thuoc anh luu (rong, cao)
  jpeg_quality: 85

keys:
  # cac phim se duoc ghi lai (di chuyen, tan cong/phong thu, doi petal, ky nang)
  record:
    - w
    - a
    - s
    - d
    - up
    - down
    - left
    - right
    - space
    - shift
    - "1"
    - "2"
    - "3"
    - "4"
    - "5"
    - "6"
    - "7"
    - "8"
    - "9"
    - "0"
    - z
    - x
    - c
    - r
    - q
    - e

safety:
  kill_switch: f12            # nhan de dung ghi / dung agent ngay lap tuc
  pause_toggle: f9            # tam dung / tiep tuc

paths:
  raw_dir: data/raw
  processed_dir: data/processed
"""

MOBS = """{
  "_ghi_chu": "Bang tri thuc viet tay. Dien dan theo kinh nghiem va wiki (ghi nguon).",
  "cactus": {"muc_nguy_hiem": 1, "kieu_tan_cong": "gai, gay sat thuong khi cham", "khoang_cach_an_toan": "tranh cham truc tiep"},
  "beetle": {"muc_nguy_hiem": 2, "kieu_tan_cong": "", "khoang_cach_an_toan": ""},
  "scorpion": {"muc_nguy_hiem": 3, "kieu_tan_cong": "", "khoang_cach_an_toan": ""},
  "soldier_fire_ant": {"muc_nguy_hiem": 2, "kieu_tan_cong": "", "khoang_cach_an_toan": ""}
}
"""

PETALS = """{
  "_ghi_chu": "Bang tri thuc viet tay ve petal: cong dung va tinh huong dung.",
  "yucca": {"cong_dung": "", "tinh_huong_dung": ""},
  "basil": {"cong_dung": "", "tinh_huong_dung": ""},
  "leaf": {"cong_dung": "", "tinh_huong_dung": ""}
}
"""

PERMISSION_README = """# Bang chung xin phep

Luu tai day (anh chup / PDF / van ban) cac trao doi voi M28 (Zert):
- Email xin phep ban dau
- Phan hoi cho phep truy cap Sandbox server
- Cau tra loi ve thoi han truy cap va viec tu dong hoa bang ban phim

Nhung tai lieu nay la phu luc cho bao cao mon hoc.
"""

RAW_README = """# data/raw - cac phien ghi

Moi phien ghi la mot thu muc: `session_YYYYMMDD_HHMMSS/`

    session_.../
        frames/000001.jpg ...   anh da resize
        keys.csv                t_ms, frame_idx, key, event (down/up)
        meta.json               game_version, zone, loadout, do phan giai, ghi chu

Thu muc nay KHONG duoc dua len git (da co trong .gitignore). Anh co the chua
ten nguoi choi khac va noi dung chat: lam mo truoc khi dung trong bao cao.
"""

FILES = {
    "README.md": README,
    ".gitignore": GITIGNORE,
    "requirements.txt": REQUIREMENTS,
    "config/config.yaml": CONFIG,
    "knowledge/mobs.json": MOBS,
    "knowledge/petals.json": PETALS,
    "docs/permission/README.md": PERMISSION_README,
    "data/raw/README.md": RAW_README,
}


def main():
    parser = argparse.ArgumentParser(description="Tao cau truc thu muc du an florr.io agent")
    parser.add_argument("--root", help="Thu muc goc cua du an, vi du D:\\florr_agent")
    parser.add_argument("--force", action="store_true", help="Ghi de cac file mau da ton tai")
    args = parser.parse_args()

    root_str = args.root or input("Nhap duong dan thu muc goc (vi du D:\\florr_agent): ").strip().strip('"')
    if not root_str:
        print("Chua nhap duong dan. Thoat.")
        sys.exit(1)

    root = Path(root_str).expanduser().resolve()
    root.mkdir(parents=True, exist_ok=True)
    print(f"Thu muc goc: {root}")

    created_dirs = 0
    for folder in FOLDERS:
        path = root / folder
        if not path.exists():
            created_dirs += 1
        path.mkdir(parents=True, exist_ok=True)
        # giu thu muc rong trong git
        keep = path / ".gitkeep"
        if not any(path.iterdir()):
            keep.touch()

    written, skipped = 0, 0
    for rel, content in FILES.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists() and not args.force:
            skipped += 1
            continue
        target.write_text(content, encoding="utf-8", newline="\n")
        written += 1

    print(f"Da tao {created_dirs} thu muc moi, ghi {written} file, bo qua {skipped} file da co.")
    print("Buoc tiep theo: cai moi truong (python -m venv .venv, pip install -r requirements.txt).")


if __name__ == "__main__":
    main()