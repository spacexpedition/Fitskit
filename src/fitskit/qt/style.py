"""Small helper: give a widget one of the theme's roles (muted, ok, warn, danger, title, code, mono, card)."""

from __future__ import annotations


def set_role(widget, role: str | None):
    widget.setProperty("role", role or "")
    st = widget.style()
    st.unpolish(widget)
    st.polish(widget)
    return widget
