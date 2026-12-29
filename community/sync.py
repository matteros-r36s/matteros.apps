"""Chép danh sách và ảnh của trang caratula_generator về repo này, thu nhỏ sẵn cho R36S.

Mỗi ảnh chỉ tải một lần (theo mã) và chỉ giữ một bản (theo sha256 của ảnh gốc). Nguồn gỡ ảnh nào
thì ở đây gỡ theo. Kết quả (ghi vào thư mục đưa ở dòng lệnh, nhánh `community`): index.json, thumbs/<mã>.jpg, covers/<mã>.jpg, seen.json.
"""

import hashlib
import io
import json
import re
import sys
import urllib.request
from pathlib import Path

SOURCE = "https://covers-gallery.erik444.xyz"
CAP = 200
THUMB = (150, 225)
COVER = (360, 360)
MAX_BYTES = 3 << 20
ID = re.compile(r"[a-z0-9]{1,32}")


def tidy(text, most):
    words = "".join(c if c.isprintable() else " " for c in str(text or "")).split()
    return " ".join(words)[:most]


def get(url, most):
    request = urllib.request.Request(url, headers={"User-Agent": "MatterOS-sync"})
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read(most + 1)
    if len(data) > most:
        raise ValueError(f"quá lớn: {url}")
    return data


def fetch(picture_id):
    try:
        return get(f"{SOURCE}/img/{picture_id}", MAX_BYTES)
    except (OSError, ValueError) as error:
        print(f"bỏ qua {picture_id}: {error}")
        return None


def render(data):
    """(ảnh ô, ảnh bìa) dạng JPEG; chỗ trong suốt thành đen như máy vẫn làm."""
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = 4096 * 4096
    with Image.open(io.BytesIO(data)) as source:
        picture = source.convert("RGBA")
    flat = Image.alpha_composite(Image.new("RGBA", picture.size, (0, 0, 0, 255)), picture).convert("RGB")
    out = []
    for size, quality in ((THUMB, 75), (COVER, 88)):
        small = flat.copy()
        small.thumbnail(size, Image.LANCZOS)
        saved = io.BytesIO()
        small.save(saved, "JPEG", quality=quality, optimize=True)
        out.append(saved.getvalue())
    return tuple(out)


def sync(root, items, fetch=fetch, render=render, cap=CAP):
    if not items:
        sys.exit("danh sách rỗng: không đổi gì")
    seen_file = root / "seen.json"
    # mã -> {sha, title, author}: kể cả bản trùng, để không tải lại
    seen = json.loads(seen_file.read_text()) if seen_file.exists() else {}
    listed = []
    for item in items:
        picture_id = item.get("id")
        if not isinstance(picture_id, str) or not ID.fullmatch(picture_id):
            continue
        title = tidy(item.get("title"), 80)
        if not title:
            continue
        known = seen.get(picture_id)
        if known is None:
            data = fetch(picture_id)
            if data is None:
                continue
            known = {"sha": hashlib.sha256(data).hexdigest(), "made": None}
            try:
                known["made"] = render(data)
            except Exception as error:  # ảnh hỏng thì lần sau thử lại
                print(f"bỏ qua {picture_id}: {error}")
                continue
        known["title"], known["author"] = title, tidy(item.get("author"), 24)
        seen[picture_id] = known
        listed.append(picture_id)
    # nguồn chỉ trả tối đa `cap` mục: danh sách đầy thì mục vắng mặt có thể chỉ là bị đẩy ra
    order = listed + ([i for i in seen if i not in listed] if len(items) >= cap else [])
    seen = {i: seen[i] for i in order}

    kept, shas, pictures = [], set(), {}
    for picture_id, known in seen.items():
        made = known.pop("made", None)
        if made:
            pictures.setdefault(known["sha"], made)
        if known["sha"] not in shas:
            shas.add(known["sha"])
            kept.append(picture_id)
    for picture_id in kept:
        known = seen[picture_id]
        for at, folder in enumerate(("thumbs", "covers")):
            path = root / folder / f"{picture_id}.jpg"
            if path.exists():
                continue
            path.parent.mkdir(parents=True, exist_ok=True)
            made = pictures.get(known["sha"])
            if made is None:
                # bản trùng lên thay bản đã gỡ: chưa có ảnh trong tay, tải lại đúng một lần
                data = fetch(picture_id)
                if data is None:
                    continue
                made = pictures[known["sha"]] = render(data)
            path.write_bytes(made[at])
    for folder in ("thumbs", "covers"):
        for path in (root / folder).glob("*.jpg"):
            if path.stem not in kept:
                path.unlink()
    index = [{"id": i, "title": seen[i]["title"], "author": seen[i]["author"]} for i in kept
             if (root / "covers" / f"{i}.jpg").exists()]
    (root / "index.json").write_text(json.dumps({"items": index}, ensure_ascii=False, separators=(",", ":")) + "\n")
    seen_file.write_text(json.dumps(seen, ensure_ascii=False, sort_keys=False, indent=1) + "\n")
    print(f"{len(index)} ảnh, {len(seen) - len(kept)} bản trùng")


def main():
    listing = json.loads(get(f"{SOURCE}/api/list?limit={CAP}", 512 << 10))
    sync(Path(sys.argv[1]), listing.get("items") or [])


if __name__ == "__main__":
    main()
