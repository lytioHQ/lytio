"""User-scoped local storage for uploaded Excel workbooks.

The default remains the historical relative path. Production deployments can
point UPLOAD_STORAGE_ROOT at a mounted persistent volume.
"""

from __future__ import annotations

import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any


ALLOWED_EXTENSIONS = {".xlsx", ".xls"}
MAX_FILE_SIZE = 20 * 1024 * 1024  # 20 MB
_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class UploadStorageError(RuntimeError):
    """Raised when an upload path or operation is outside the allowed scope."""


def _storage_root() -> Path:
    configured = os.getenv("UPLOAD_STORAGE_ROOT")
    return Path(configured) if configured else Path("storage/uploads")


def _validate_filename(filename: str) -> str:
    if not filename or filename in {".", ".."}:
        raise UploadStorageError("Invalid upload filename.")
    if "/" in filename or "\\" in filename or "%" in filename or ":" in filename:
        raise UploadStorageError("Invalid upload filename.")
    if Path(filename).is_absolute():
        raise UploadStorageError("Invalid upload filename.")
    if any(ord(char) < 32 for char in filename):
        raise UploadStorageError("Invalid upload filename.")
    if not _SAFE_FILENAME_RE.fullmatch(filename):
        raise UploadStorageError("Invalid upload filename.")
    if Path(filename).suffix.lower() not in ALLOWED_EXTENSIONS:
        raise UploadStorageError("Unsupported workbook type.")
    return filename


def _validate_scope(user_id: int, project: Any | None) -> None:
    if not isinstance(user_id, int) or user_id <= 0:
        raise UploadStorageError("Invalid user scope.")
    if project is not None and getattr(project, "owner_id", None) != user_id:
        raise UploadStorageError("Project does not belong to the current user.")


def _validated_path(user_id: int, filename: str, *, project: Any | None = None) -> Path:
    _validate_scope(user_id, project)
    safe_filename = _validate_filename(filename)

    root = _storage_root().resolve(strict=False)
    user_dir = root / str(user_id)
    if user_dir.exists() and user_dir.is_symlink():
        raise UploadStorageError("Upload directory is outside the allowed scope.")

    resolved_user_dir = user_dir.resolve(strict=False)
    if resolved_user_dir != user_dir:
        raise UploadStorageError("Upload directory is outside the allowed scope.")

    target = user_dir / safe_filename
    resolved_target = target.resolve(strict=False)
    if not resolved_target.is_relative_to(root):
        raise UploadStorageError("Upload path is outside the allowed scope.")
    if resolved_target.parent != resolved_user_dir:
        raise UploadStorageError("Upload path is outside the allowed scope.")
    return target


def _prepare_user_dir(user_id: int) -> tuple[Path, Path]:
    root = _storage_root()
    root.mkdir(parents=True, exist_ok=True)
    resolved_root = root.resolve(strict=True)

    user_dir = resolved_root / str(user_id)
    if user_dir.exists() and user_dir.is_symlink():
        raise UploadStorageError("Upload directory is outside the allowed scope.")
    user_dir.mkdir(parents=True, exist_ok=True)
    resolved_user_dir = user_dir.resolve(strict=True)
    if resolved_user_dir != user_dir or not resolved_user_dir.is_relative_to(resolved_root):
        raise UploadStorageError("Upload directory is outside the allowed scope.")
    return resolved_root, resolved_user_dir


def resolve_upload_path(user_id: int, saved_filename: str, *, project: Any | None = None) -> Path:
    """Resolve a workbook inside the authorized user's upload directory."""
    return _validated_path(user_id, saved_filename, project=project)


def save_upload(user_id: int, original_filename: str, content: bytes) -> tuple[Path, str]:
    """Atomically save an upload and return its path and database filename."""
    if not original_filename:
        raise UploadStorageError("Missing upload filename.")
    extension = _validate_filename(original_filename)
    if len(content) > MAX_FILE_SIZE:
        raise UploadStorageError("File exceeds the 20 MB upload limit.")

    _, user_dir = _prepare_user_dir(user_id)
    temp_path: Path | None = None
    try:
        for _ in range(5):
            saved_filename = f"{uuid.uuid4()}{extension}"
            target = _validated_path(user_id, saved_filename)
            if target.exists():
                continue

            temp_path = user_dir / f".{uuid.uuid4().hex}.tmp"
            try:
                descriptor = os.open(temp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(descriptor, "wb") as output:
                    output.write(content)
                    output.flush()
                    os.fsync(output.fileno())
                os.replace(temp_path, target)
                temp_path = None
                return target, saved_filename
            except Exception:
                if temp_path is not None:
                    temp_path.unlink(missing_ok=True)
                raise
    except Exception:
        raise

    raise UploadStorageError("Unable to allocate an upload filename.")


def delete_upload(
    user_id: int,
    saved_filename: str,
    *,
    project: Any | None = None,
) -> bool:
    """Delete one authorized workbook; return False when it is already absent."""
    target = _validated_path(user_id, saved_filename, project=project)
    if not target.exists():
        return False
    if target.is_symlink() or target.is_dir():
        raise UploadStorageError("Refusing to delete a non-file upload path.")
    target.unlink()
    return True
