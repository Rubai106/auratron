"""Text helpers shared by HUD and tests (no Qt dependency)."""
from __future__ import annotations

import html


def escape_card_body(body: str) -> str:
    """Escape model/tool text for HUD card HTML, preserving <br> breaks."""
    return html.escape(body).replace("&lt;br&gt;", "<br>")


def escape_card_title(title: str) -> str:
    return html.escape(title)
