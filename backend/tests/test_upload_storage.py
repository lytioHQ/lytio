"""Upload storage path safety and persistence tests."""

import os
import shutil
import sys
from io import BytesIO
import uuid
from pathlib import Path
from types import SimpleNamespace
from contextlib import contextmanager

BACKEND_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_ROOT))

from openpyxl import Workbook

from app.core import upload_storage
from app.services.workbook_service import extract_canonical_dataset

_TEST_TMP_ROOT = Path(__file__).resolve().parent / ".upload_storage_test_tmp"


@contextmanager
def _temporary_root():
    _TEST_TMP_ROOT.mkdir(exist_ok=True)
    path = _TEST_TMP_ROOT / uuid.uuid4().hex
    path.mkdir()
    try:
        yield path
    finally:
        shutil.rmtree(path)


def _use_temp_root(monkeypatch_root: str):
    original = os.environ.get("UPLOAD_STORAGE_ROOT")
    os.environ["UPLOAD_STORAGE_ROOT"] = monkeypatch_root
    return original


def _restore_root(original: str | None):
    if original is None:
        os.environ.pop("UPLOAD_STORAGE_ROOT", None)
    else:
        os.environ["UPLOAD_STORAGE_ROOT"] = original


def test_default_root_preserves_current_layout():
    original = _use_temp_root(str(BACKEND_ROOT / "storage" / "uploads"))
    try:
        path = upload_storage.resolve_upload_path(42, "test-file.xlsx")
        assert path.parent.parent == (BACKEND_ROOT / "storage" / "uploads").resolve()
        assert path.parent.name == "42"
        assert path.name == "test-file.xlsx"
    finally:
        _restore_root(original)


def test_custom_root_writes_and_deletes_inside_configured_volume():
    with _temporary_root() as temp_dir:
        tmp_path = Path(temp_dir)
        original = _use_temp_root(str(tmp_path))
        try:
            path, saved_filename = upload_storage.save_upload(42, "income.xlsx", b"workbook")
            assert saved_filename.endswith(".xlsx")
            assert path.parent == (tmp_path / "42").resolve()
            assert path.read_bytes() == b"workbook"

            resolved = upload_storage.resolve_upload_path(42, saved_filename)
            assert resolved == path

            upload_storage.delete_upload(42, saved_filename)
            assert not path.exists()
        finally:
            _restore_root(original)


def test_invalid_filenames_and_cross_user_scope_are_rejected():
    with _temporary_root() as temp_dir:
        tmp_path = Path(temp_dir)
        original = _use_temp_root(str(tmp_path))
        try:
            invalid_names = [
            "",
            ".",
            "..",
            "foo/bar.xlsx",
            "foo\\bar.xlsx",
            "../foo.xlsx",
            "..\\foo.xlsx",
            str(tmp_path / "foo.xlsx"),
            "foo%2Fbar.xlsx",
            "foo:bar.xlsx",
            "foo.xlsx ",
        ]
            for filename in invalid_names:
                try:
                    upload_storage.resolve_upload_path(42, filename)
                except upload_storage.UploadStorageError:
                    continue
                raise AssertionError(f"accepted unsafe filename: {filename!r}")

            try:
                upload_storage.resolve_upload_path(42, "../43/other.xlsx", project=SimpleNamespace(id=1, owner_id=42))
            except upload_storage.UploadStorageError:
                pass
            else:
                raise AssertionError("accepted cross-user project scope")
        finally:
            _restore_root(original)


def test_project_owner_must_match_user():
    with _temporary_root() as temp_dir:
        original = _use_temp_root(str(temp_dir))
        try:
            try:
                upload_storage.resolve_upload_path(42, "file.xlsx", project=SimpleNamespace(id=1, owner_id=43))
            except upload_storage.UploadStorageError:
                pass
            else:
                raise AssertionError("accepted project owned by another user")
        finally:
            _restore_root(original)


def test_symlink_escape_is_rejected():
    with _temporary_root() as temp_dir:
        tmp_path = Path(temp_dir)
        outside = tmp_path / "outside"
        outside.mkdir()
        root = tmp_path / "root"
        user_dir = root / "42"
        user_dir.mkdir(parents=True)

        try:
            os.symlink(outside, user_dir, target_is_directory=True)
        except (OSError, NotImplementedError):
            return

        original = _use_temp_root(str(root))
        try:
            try:
                upload_storage.resolve_upload_path(42, "escape.xlsx")
            except upload_storage.UploadStorageError:
                pass
            else:
                raise AssertionError("accepted user directory symlink outside storage root")
        finally:
            _restore_root(original)


def test_failed_save_does_not_leave_target_or_temp_files():
    with _temporary_root() as temp_dir:
        tmp_path = Path(temp_dir)
        original = _use_temp_root(str(tmp_path))
        try:
            try:
                upload_storage.save_upload(42, "large.xlsx", b"x" * (upload_storage.MAX_FILE_SIZE + 1))
            except upload_storage.UploadStorageError:
                pass
            else:
                raise AssertionError("accepted oversized upload")

            assert not list((tmp_path / "42").glob("*"))
        finally:
            _restore_root(original)


def test_business_modules_do_not_bypass_central_upload_storage():
    business_files = [
        BACKEND_ROOT / "app" / "api" / "upload.py",
        BACKEND_ROOT / "app" / "api" / "workbook.py",
        BACKEND_ROOT / "app" / "services" / "workbook_service.py",
        BACKEND_ROOT / "app" / "services" / "project_service.py",
    ]
    for path in business_files:
        source = path.read_text(encoding="utf-8")
        assert 'Path("storage/uploads")' not in source, f"{path.name} bypasses central upload storage"


def test_saved_workbook_is_readable_by_analysis_path():
    workbook = Workbook()
    worksheet = workbook.active
    worksheet.append(["date", "sales"])
    worksheet.append(["2026-01-01", "100"])
    buffer = BytesIO()
    workbook.save(buffer)

    with _temporary_root() as temp_dir:
        original = _use_temp_root(str(temp_dir))
        try:
            _, saved_filename = upload_storage.save_upload(42, "sales.xlsx", buffer.getvalue())
            dataset = extract_canonical_dataset(42, saved_filename)
            assert dataset["headers"] == ["date", "sales"]
            assert dataset["rows"] == [["2026-01-01", "100"]]
        finally:
            _restore_root(original)


def test_missing_upload_delete_is_non_destructive_no_op():
    with _temporary_root() as temp_dir:
        original = _use_temp_root(str(temp_dir))
        try:
            assert upload_storage.delete_upload(42, "missing.xlsx") is False
        finally:
            _restore_root(original)
