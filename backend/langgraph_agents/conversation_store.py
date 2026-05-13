"""
backend/langgraph_agents/conversation_store.py

In-memory per-user conversation flow store.
Replaces the _STATES dict that lived inside conversation_manager.py.

Schema per user:
    {
        "flow":        str,   # "leave" | "complaint" | "interview" | "reminder"
        "flow_data":   dict,  # accumulated answers
        "flow_flags":  dict,  # misc flags (e.g. limit_checked, candidates)
    }
"""

from typing import Optional

_STORE: dict[int, dict] = {}   # { user_id: flow_state }


def has_active_flow(user_id: int) -> bool:
    """Return True if the user is mid-way through a multi-turn flow."""
    return user_id in _STORE


def get_flow_state(user_id: int) -> Optional[dict]:
    """Return the current flow state for a user, or None."""
    return _STORE.get(user_id)


def set_flow_state(user_id: int, state: dict) -> None:
    """Create or update the flow state for a user."""
    _STORE[user_id] = state


def clear_flow_state(user_id: int) -> None:
    """Remove the flow state (flow completed or cancelled)."""
    _STORE.pop(user_id, None)


def update_flow_data(user_id: int, key: str, value: str) -> None:
    """Store a single collected field value into flow_data."""
    if user_id not in _STORE:
        return
    _STORE[user_id].setdefault("flow_data", {})[key] = value


def get_flow_data(user_id: int) -> dict:
    """Return the collected data dict for the active flow."""
    state = _STORE.get(user_id, {})
    return state.get("flow_data", {})


def get_flow_name(user_id: int) -> Optional[str]:
    """Return the current flow name, e.g. 'leave', 'complaint'."""
    state = _STORE.get(user_id)
    return state.get("flow") if state else None


def get_flow_flags(user_id: int) -> dict:
    """Return the misc flags dict for the active flow."""
    state = _STORE.get(user_id, {})
    return state.get("flow_flags", {})


def set_flow_flag(user_id: int, key: str, value) -> None:
    """Set a single flag on the active flow."""
    if user_id not in _STORE:
        return
    _STORE[user_id].setdefault("flow_flags", {})[key] = value
