"""Small public request helpers."""


def natural_turn(turn_id: str, text: str, session: str = "session-a") -> dict:
    return {"turn_revision": "natural-conversation/1", "turn_id": turn_id, "tenant_id": "tenant-a", "reality_id": "reality-a", "session_id": session, "text": text}
