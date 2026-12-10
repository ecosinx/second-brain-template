# Получить письма из своей папки по IMAP

Сценарий подходит для учётной записи, где провайдер разрешает IMAP через TLS и вход с паролем приложения. Если провайдер требует OAuth, используйте его поддерживаемый клиент или [экспорт архива](Почта.md). Создайте на сервере тестовую папку с коротким именем Brain и скопируйте туда два вымышленных письма. Название хоста и способ входа возьмите из справки своего провайдера.

Сохраните следующий файл в личном рабочем каталоге как fetch_mail.py и выполните python fetch_mail.py. Он читает папку без изменения статуса писем. Снимки сохраняются в подкаталоге mail-export вне базы; запустите программу там, где разрешено хранение почты.

~~~python
import getpass
import hashlib
import imaplib
import os
import ssl
import tempfile
from pathlib import Path

host = input("IMAP host: ").strip()
user = input("Account: ").strip()
folder = "Brain"
scope = hashlib.sha256(f"{host}/{user}/{folder}".encode()).hexdigest()[:16]
with imaplib.IMAP4_SSL(host, 993, ssl_context=ssl.create_default_context()) as server:
    server.login(user, getpass.getpass("App password: "))
    status, _ = server.select(folder, readonly=True)
    if status != "OK":
        raise RuntimeError("Проверьте имя и права папки")
    epoch = int(server.response("UIDVALIDITY")[1][0])
    directory = Path("mail-export") / scope / str(epoch)
    directory.mkdir(parents=True, exist_ok=True)
    status, rows = server.uid("search", None, "ALL")
    if status != "OK":
        raise RuntimeError("Не удалось прочитать список UID")
    for uid in rows[0].split():
        dest = directory / (str(int(uid)) + ".eml")
        if dest.exists():
            continue
        status, parts = server.uid("fetch", uid, "(BODY.PEEK[])")
        if status != "OK":
            raise RuntimeError("Не удалось скачать письмо")
        raw = next(item[1] for item in parts if isinstance(item, tuple))
        with tempfile.NamedTemporaryFile(dir=directory, delete=False) as tmp:
            tmp.write(raw)
        os.replace(tmp.name, dest)
~~~

Затем подайте один EML в [локальный импортёр](Импорт-экспортов.md). Откройте заметку, перейдите к оригиналу и проверьте отправителя и тему. Для нескольких файлов в PowerShell из корня базы: `Get-ChildItem 'D:/mail-export' -Recurse -Filter *.eml | ForEach-Object { py -3 'AI/Инструменты/импорт.py' eml $_.FullName --vault . }`. При повторном запуске точные повторы пропускаются.

**Почему так устроен учёт.** IMAP UID устойчив внутри одной папки и одного значения UIDVALIDITY. После пересоздания папки номера могут использоваться снова. Поэтому каталог включает идентификатор учётной записи и эпоху папки. Для большой почты удобно запускать это задание периодически только для входной папки. Пример запрашивает пароль при каждом ручном запуске; для фонового задания используйте поддерживаемое ОС хранилище секретов.

[Справочник Python imaplib](https://docs.python.org/3/library/imaplib.html) · [Модель непрерывного сбора](Непрерывный-сбор.md).
