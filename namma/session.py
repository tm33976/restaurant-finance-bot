from dataclasses import dataclass


@dataclass
class Session:
    slots: dict | None = None


_SESSIONS: dict[str, Session] = {}


def get_session(session_id: str) -> Session:
    if session_id not in _SESSIONS:
        _SESSIONS[session_id] = Session()
    return _SESSIONS[session_id]
