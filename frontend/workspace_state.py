"""Keep map controls independent of Streamlit's temporary widget lifetime."""
from hashlib import sha256
import json

import streamlit as st


def remember(widget, key, label, *args, initial=None, **kwargs):
    """Persist the selection outside the widget so hidden controls survive reruns."""
    saved = st.session_state.setdefault("rl_preferences", {})
    value = saved.get(key, initial)
    if widget.__name__ == "selectbox":
        choices = list(args[0])
        kwargs["index"] = choices.index(value) if value in choices else 0
    elif widget.__name__ == "multiselect":
        kwargs["default"] = [key for key in value if key in args[0]]
    else:
        kwargs["value"] = value
    result = widget(label, *args, key=key, **kwargs)
    saved[key] = result
    return result


def viewport_id(base_url, mode, areas, references, selection):
    """Only new geographic targets change the viewport, not overlay visibility."""
    scope = sorted((area["area_type"], area["area_code"]) for area in areas)
    payload = [base_url, mode, scope, references, selection]
    return sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()[:24]
