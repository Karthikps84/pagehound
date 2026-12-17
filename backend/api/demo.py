"""Limits and cleanup for a public demo. Everything here is inactive unless DEMO_MODE=true."""
from __future__ import annotations

import shutil
import threading
import time

import config
from utils.logger import get_logger

from api.auth import GUEST_PREFIX, User
from api.systems import systems

logger = get_logger("demo")

_lock = threading.Lock()
# shortcut: the site-wide count is in memory and resets on restart; persist it if the server restarts often
_site = {"day": "", "used": 0}


class LimitReached(Exception):
    pass


def _used(user: User) -> int:
    try:
        return int((user.root / ".questions").read_text())
    except (FileNotFoundError, ValueError):
        return 0


def questions_left(user: User) -> int | None:
    if not config.DEMO_MODE:
        return None
    return max(config.DEMO_MAX_QUESTIONS - _used(user), 0)


def spend_question(user: User) -> None:
    if not config.DEMO_MODE:
        return
    with _lock:
        today = time.strftime("%Y-%m-%d", time.gmtime())
        if _site["day"] != today:
            _site.update(day=today, used=0)
        used = _used(user)
        if used >= config.DEMO_MAX_QUESTIONS:
            raise LimitReached(
                f"You've used all {config.DEMO_MAX_QUESTIONS} questions in this demo. "
                "Come back tomorrow, or run PageHound on your own machine for no limits."
            )
        if _site["used"] >= config.DEMO_MAX_QUESTIONS_TOTAL:
            raise LimitReached("The demo has reached its limit for today. Please try again tomorrow.")
        (user.root / ".questions").write_text(str(used + 1))
        _site["used"] += 1


def check_file_count(user: User, incoming: set[str]) -> None:
    if not config.DEMO_MODE:
        return
    existing = {p.name for p in user.data_dir.glob("*") if p.suffix.lower() in config.SUPPORTED_EXTENSIONS}
    supported = {n for n in incoming if n[n.rfind("."):].lower() in config.SUPPORTED_EXTENSIONS}
    if len(existing | supported) > config.DEMO_MAX_FILES:
        raise LimitReached(f"This demo holds {config.DEMO_MAX_FILES} files at a time. Delete one to add another.")


def delete_expired_spaces(now: float | None = None) -> int:
    """Delete guest spaces older than the TTL. Only ever touches `guest-*` folders, and only in demo mode."""
    if not config.DEMO_MODE or not config.USERS_ROOT.is_dir():
        return 0
    now = time.time() if now is None else now
    deleted = 0
    for root in config.USERS_ROOT.glob(GUEST_PREFIX + "*"):
        if root.is_symlink() or not root.is_dir():
            continue
        try:
            created = float((root / ".created").read_text())
        except (FileNotFoundError, ValueError):
            created = root.stat().st_mtime
        if now - created < config.DEMO_TTL_HOURS * 3600:
            continue
        user = User(id=root.name)
        with systems.lock_for(user):
            systems.evict(user)
            shutil.rmtree(root, ignore_errors=True)
        deleted += 1
    if deleted:
        logger.info("Deleted %d expired guest space(s)", deleted)
    return deleted
