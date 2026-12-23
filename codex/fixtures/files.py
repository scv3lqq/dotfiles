"""Filesystem assertions shared by the setup and marketplace tests."""

import stat
from pathlib import Path


def write(path: Path, content: str | bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content.encode() if isinstance(content, str) else content)


def snapshot(root: Path) -> dict[str, tuple[int, int, bytes | str]]:
    """Include modes and timestamps, without following links or opening FIFOs."""
    result = {}
    for path in root.rglob("*"):
        info = path.lstat()
        content: bytes | str = b""
        if stat.S_ISLNK(info.st_mode):
            content = str(path.readlink())
        elif stat.S_ISREG(info.st_mode):
            content = path.read_bytes()
        result[path.relative_to(root).as_posix()] = (info.st_mode, info.st_mtime_ns, content)
    return result
