import re
import uuid
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class FileStore(Protocol):
    """Adapter boundary. Implement this for S3-compatible storage (put/open/delete by tenant + name)."""

    def put(self, tenant_id: str, data: bytes, suffix: str) -> str: ...
    def path(self, tenant_id: str, stored_name: str) -> Path: ...
    def delete(self, tenant_id: str, stored_name: str) -> None: ...


class LocalFileStore:
    """Files live under STORAGE_DIR/<tenant_id>/, never under a public web root."""

    def __init__(self, root: Path):
        self.root = root

    def put(self, tenant_id: str, data: bytes, suffix: str) -> str:
        name = f"{uuid.uuid4().hex}{suffix}"
        target = self.path(tenant_id, name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        return name

    def path(self, tenant_id: str, stored_name: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{32}\.[a-z0-9]{2,5}", stored_name):
            raise ValueError("invalid stored name")
        return (self.root / tenant_id / stored_name).resolve()

    def delete(self, tenant_id: str, stored_name: str) -> None:
        self.path(tenant_id, stored_name).unlink(missing_ok=True)


def get_store() -> FileStore:
    return LocalFileStore(get_settings().storage_dir.resolve())
