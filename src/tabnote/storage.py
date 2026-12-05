"""Atomic persistence and external-change fingerprints."""

from __future__ import annotations

import hashlib
import os
import stat
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .format import serialize
from .model import Document


class ExternalModificationError(RuntimeError):
    pass


@dataclass(frozen=True)
class FileStamp:
    digest: str


def stamp(path: Path) -> FileStamp:
    return FileStamp(hashlib.sha256(path.read_bytes()).hexdigest())


def save(
    document: Document, path: Path, expected: FileStamp | None = None
) -> FileStamp:
    if expected is not None and (not path.exists() or stamp(path) != expected):
        raise ExternalModificationError("file changed outside Tabnote")
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else None
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{path.name}.", dir=path.parent, text=True
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(serialize(document))
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(temp_name, mode)
        os.replace(temp_name, path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise
    return stamp(path)


@dataclass(frozen=True)
class ExportTarget:
    """Destination identity captured before asking to replace an export."""

    path: Path
    identity: tuple[int, int, int, int, int] | None
    digest: FileStamp | None


def inspect_export(path: Path, native_path: Path) -> ExportTarget:
    resolved = path.resolve()
    if resolved == native_path.resolve() or (
        path.exists() and native_path.exists() and path.samefile(native_path)
    ):
        raise ValueError("cannot export over the native document")
    if resolved.exists():
        info = resolved.stat()
        if not stat.S_ISREG(info.st_mode):
            raise ValueError("export destination must be a regular file")
        identity = (
            info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns, info.st_mode
        )
        return ExportTarget(resolved, identity, stamp(resolved))
    return ExportTarget(resolved, None, None)


def write_export(
    html: str, path: Path, native_path: Path, expected: ExportTarget
) -> None:
    """Atomically write an approved destination without touching native state."""
    def check() -> None:
        if inspect_export(path, native_path) != expected:
            raise ExternalModificationError("export destination changed; retry export")

    check()
    descriptor, temp_name = tempfile.mkstemp(
        prefix=f".{expected.path.name}.", dir=expected.path.parent, text=True
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as handle:
            handle.write(html)
            handle.flush()
            os.fsync(handle.fileno())
        if expected.identity is not None:
            os.chmod(temp_name, stat.S_IMODE(expected.identity[-1]))
        check()
        os.replace(temp_name, expected.path)
    except BaseException:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise
