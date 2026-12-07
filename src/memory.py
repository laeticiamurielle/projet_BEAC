"""Historique de conversation en mémoire, borné et sans persistance.

Conformément à la note de cadrage (minimisation des données), rien n'est écrit sur disque.
Remplacer par Redis si plusieurs instances tournent en parallèle.
"""

import uuid
from collections import OrderedDict, deque

MAX_SESSIONS = 1000


class SessionStore:
    def __init__(self, max_turns: int = 6) -> None:
        self.max_turns = max_turns
        self._sessions: OrderedDict[str, deque[tuple[str, str]]] = OrderedDict()

    def get_or_create(self, session_id: str | None) -> str:
        if session_id and session_id in self._sessions:
            self._sessions.move_to_end(session_id)
            return session_id
        new_id = session_id or uuid.uuid4().hex
        self._sessions[new_id] = deque(maxlen=self.max_turns)
        while len(self._sessions) > MAX_SESSIONS:
            self._sessions.popitem(last=False)
        return new_id

    def history(self, session_id: str) -> list[tuple[str, str]]:
        return list(self._sessions.get(session_id, []))

    def add(self, session_id: str, question: str, answer: str) -> None:
        self._sessions.setdefault(session_id, deque(maxlen=self.max_turns)).append(
            (question, answer)
        )
