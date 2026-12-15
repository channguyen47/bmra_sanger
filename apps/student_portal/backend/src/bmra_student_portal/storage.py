"""Filesystem storage adapter. Only generated keys are ever resolved."""
import hashlib
import os
import re
import uuid
import zipfile
from io import BytesIO
from pathlib import Path

from .config import asset_root

MAX_BYTES = 10 * 1024 * 1024
TYPES = {
    "application/pdf": (".pdf", b"%PDF-"),
    "image/png": (".png", b"\x89PNG\r\n\x1a\n"),
    "image/jpeg": (".jpg", b"\xff\xd8\xff"),
    "image/webp": (".webp", b"RIFF"),
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": (".docx", b"PK"),
}


def validated(data: bytes, media_type: str) -> str:
    if not data or len(data) > MAX_BYTES or media_type not in TYPES:
        raise ValueError("Unsupported or oversized file")
    ext, magic = TYPES[media_type]
    if not data.startswith(magic):
        raise ValueError("File content does not match its type")
    if media_type == "image/webp" and data[8:12] != b"WEBP":
        raise ValueError("Invalid WebP file")
    if ext == ".docx":
        try:
            with zipfile.ZipFile(BytesIO(data)) as archive:
                names = set(archive.namelist())
                if not {"[Content_Types].xml", "word/document.xml"} <= names or len(names) > 1000:
                    raise ValueError("Invalid DOCX file")
                if any(name.startswith("word/vba") for name in names):
                    raise ValueError("Macro files are not allowed")
        except zipfile.BadZipFile as error:
            raise ValueError("Invalid DOCX file") from error
    return ext


class FileStorage:
    def __init__(self, root: Path | None = None):
        self.root = root or asset_root()

    def put(self, data: bytes, media_type: str) -> tuple[str, str]:
        ext = validated(data, media_type)
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        key = uuid.uuid4().hex + ext
        fd = os.open(self.root / key, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, "wb") as target:
                target.write(data)
        except BaseException:
            (self.root / key).unlink(missing_ok=True)
            raise
        return key, hashlib.sha256(data).hexdigest()

    def path(self, key: str) -> Path:
        if not re.fullmatch(r"[a-f0-9]{32}\.(pdf|png|jpg|webp|docx)", key):
            raise ValueError("Invalid storage key")
        path = self.root / key
        if path.is_symlink():
            raise ValueError("Unsafe storage path")
        return path

    def delete(self, key: str) -> None:
        self.path(key).unlink(missing_ok=True)
