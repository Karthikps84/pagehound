import uuid
from collections import OrderedDict

from agents.memory import MemoryAgent


class SessionStore:
    """In-process (owner, session_id) -> MemoryAgent map. A session id from
    one visitor is never usable by another."""

    def __init__(self, max_sessions: int = 5000):
        self._max_sessions = max_sessions
        self._sessions: OrderedDict[tuple[str, str], MemoryAgent] = OrderedDict()

    def create(self, owner: str) -> str:
        session_id = str(uuid.uuid4())
        self.get(session_id, owner)
        return session_id

    def get(self, session_id: str, owner: str) -> MemoryAgent:
        key = (owner, session_id)
        memory = self._sessions.pop(key, None) or MemoryAgent()
        self._sessions[key] = memory  # most recently used last
        while len(self._sessions) > self._max_sessions:
            self._sessions.popitem(last=False)
        return memory

    def forget(self, owner: str) -> None:
        """Drop a visitor's chat history, so a deleted or replaced document is not quoted from it."""
        for (session_owner, _), memory in list(self._sessions.items()):
            if session_owner == owner:
                memory.clear()

    def clear(self, session_id: str, owner: str) -> bool:
        key = (owner, session_id)
        if key in self._sessions:
            self._sessions[key].clear()
            return True
        return False


sessions = SessionStore()
