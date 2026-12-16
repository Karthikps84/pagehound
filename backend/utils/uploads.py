from pathlib import Path

import config


def safe_filename(filename: str) -> str:
    """Strip any directory part so an upload can never escape data_dir."""
    return Path((filename or "").replace("\\", "/")).name


def resolve_data_file(filename: str, data_dir) -> Path | None:
    """Path of an existing file directly inside data_dir, or None. Use this before opening
    a file by a name that may come from a request: it rejects `..`, absolute paths and
    symlinks that point outside data_dir."""
    if not filename or safe_filename(filename) != filename:
        return None
    try:
        root = Path(data_dir).resolve()
        path = (root / filename).resolve()
        if path.parent != root or not path.is_file():
            return None
    except (OSError, ValueError):
        return None
    return path


def save_upload_bytes(filename: str, content: bytes, data_dir: Path) -> bool:
    """Write one uploaded file's bytes to data_dir if its extension is supported.
    Returns True if saved, False if skipped (unsupported extension, bad name or too large)."""
    name = safe_filename(filename)
    if not name or name.startswith("."):
        return False
    if Path(name).suffix.lower() not in config.SUPPORTED_EXTENSIONS:
        return False
    if len(content) > config.MAX_UPLOAD_MB * 1024 * 1024:
        return False
    data_dir.mkdir(parents=True, exist_ok=True)
    (data_dir / name).write_bytes(content)
    return True
