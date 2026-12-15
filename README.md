# florr.io Agent

Agent choi florr.io tren **Sandbox server** , dieu khien
hoan toan bang ban phim, dua tren anh man hinh.



## Cau truc
- `config/`      cau hinh (config.yaml)
- `data/raw/`    cac phien ghi (anh + phim), moi phien mot thu muc
- `knowledge/`   bang tri thuc viet tay (mob, petal)
- `models/`      checkpoint, ONNX, ban luong tu hoa
- `src/`         ma nguon (capture, vision, policy, control, utils)
- `docs/permission/` bang chung xin phep tu M28

## Cai dat
    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt
