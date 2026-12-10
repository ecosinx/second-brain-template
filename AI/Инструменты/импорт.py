"""Импорт одного Telegram Desktop JSON, EML или MBOX в личную копию базы."""
import argparse
import hashlib
import json
import mailbox
import os
import re
import tempfile
from email import policy
from email.parser import BytesParser
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def as_text(value):
    if isinstance(value, str):
        return value
    return "".join(piece if isinstance(piece, str) else piece.get("text", "") for piece in value)


def telegram(path):
    export = json.loads(path.read_text(encoding="utf-8-sig"))
    chats = [export] if "messages" in export else export.get("chats", {}).get("list", [])
    if not chats or any("id" not in chat or "messages" not in chat for chat in chats):
        raise ValueError("Нужен JSON экспорта чата или архива Telegram Desktop.")
    for chat in chats:
        for msg in chat["messages"]:
            if msg.get("type") != "message":
                continue
            key = f'{chat["id"]}/{msg["id"]}'
            raw = json.dumps({"chat_id":chat["id"], "message":msg}, ensure_ascii=False, sort_keys=True, indent=2).encode()
            body = as_text(msg.get("text", ""))
            files = [str(msg[k]) for k in ("file", "photo") if msg.get(k)]
            if files:
                body += "\n\nВложения в исходном экспорте:\n" + "\n".join(files)
            yield key, raw, "json", f'Сообщение {msg["id"]}', body, msg.get("date", "")


def emails(path, mode):
    def one(raw):
        msg = BytesParser(policy=policy.default).parsebytes(raw)
        key = str(msg.get("Message-ID") or digest(raw))
        body = msg.get_body(preferencelist=("plain",))
        text = body.get_content() if body else "Текстовую часть откройте в исходном письме."
        return key, raw, "eml", str(msg.get("Subject") or "Письмо"), str(text), str(msg.get("Date") or "")
    if mode == "eml":
        yield one(path.read_bytes())
        return
    with path.open("rb") as f:
        if not f.readline().startswith(b"From "):
            raise ValueError("Файл не похож на MBOX: проверьте формат экспорта.")
    box = mailbox.mbox(path, create=False)
    try:
        for key in box.iterkeys():
            yield one(box.get_bytes(key))
    finally:
        box.close()


def save(folder, record):
    key, raw, fmt, title, body, date = record
    uid = digest(key.encode())[:16] + "-" + digest(raw)[:16]
    dest = folder / uid
    clean = re.sub(r'[\r\n\t]+', ' ', title).strip()
    filename = ("Письмо" if fmt == "eml" else "Сообщение") + "-" + uid + ".md"
    source = "Оригинал." + fmt
    fence = "`" * max(3, max((len(s) + 1 for s in re.findall(r"`+", body)), default=0))
    note = f"# {clean}\n\nДата по источнику: {date}\n\n[Исходный материал]({source})\n\n{fence}text\n{body}\n{fence}\n"
    if dest.exists():
        if (dest / source).read_bytes() != raw or not (dest / filename).is_file():
            raise ValueError("Неполная или изменённая запись: " + uid)
        return False
    with tempfile.TemporaryDirectory(dir=folder) as temp:
        stage = Path(temp) / uid
        stage.mkdir()
        (stage / source).write_bytes(raw)
        (stage / filename).write_bytes(note.encode("utf-8"))
        try:
            os.rename(stage, dest)
        except OSError:
            if not dest.is_dir():
                raise
            if (dest / source).read_bytes() != raw or not (dest / filename).is_file():
                raise
            return False
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["telegram","eml","mbox"])
    parser.add_argument("file", type=Path)
    parser.add_argument("--vault", type=Path, required=True)
    args = parser.parse_args()
    if not (args.vault / "human" / "Входящие").is_dir():
        parser.error("В указанном хранилище нужна папка human/Входящие.")
    folder = args.vault / "human" / "Входящие" / "Импорт" / ("Telegram" if args.mode=="telegram" else "Почта")
    folder.mkdir(parents=True, exist_ok=True)
    records = telegram(args.file) if args.mode=="telegram" else emails(args.file,args.mode)
    new = repeats = 0
    for item in records:
        if save(folder, item):
            new += 1
        else:
            repeats += 1
    print(f"Добавлено: {new}. Пропущено точных повторов: {repeats}.")


if __name__ == "__main__":
    main()
