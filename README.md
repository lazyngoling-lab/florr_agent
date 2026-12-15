# florr.io Agent (do an mon AI va tu dong hoa - IUH)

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
    .venv\Scripts\activate
    pip install -r requirements.txt
