"""Ad integration module for PDF Manager.

Supports Google AdSense with a dev-mode placeholder fallback.
Ads are only shown to unauthenticated (free-tier) users.

Environment variables:
  ADSENSE_PUBLISHER_ID  — e.g. "ca-pub-1234567890123456"

When ADSENSE_PUBLISHER_ID is not set, a styled placeholder is shown instead
so you can visualise ad placement during development.
"""

from __future__ import annotations

import os

import streamlit as st
import streamlit.components.v1 as components


def _is_free_user() -> bool:
    """Return True if the current user is NOT authenticated (free tier)."""
    return not st.session_state.get("authenticated", False)


# ---------------------------------------------------------------------------
# Ad unit renderer
# ---------------------------------------------------------------------------

def render_ad(
    slot: str = "",
    width: int = 728,
    height: int = 90,
    label: str = "Advertisement",
    format: str = "auto",
    key: str | None = None,
) -> None:
    """Render an ad unit — real AdSense or a dev placeholder.

    Parameters
    ----------
    slot : str
        The AdSense ad-slot ID (e.g. "1234567890"). Ignored in dev mode.
    width / height : int
        Dimensions for fixed-size ads. Ignored when *format* is "auto".
    label : str
        Small caption shown above the ad.
    format : str
        "auto" for responsive ads, "fixed" for explicit width/height.
    key : str | None
        Optional unique Streamlit key (needed if you render multiple ads
        on the same page).
    """
    # Only show ads to free-tier users
    if not _is_free_user():
        return

    publisher_id = os.getenv("ADSENSE_PUBLISHER_ID", "")

    if publisher_id and slot:
        _render_adsense(publisher_id, slot, width, height, label, format, key)
    else:
        _render_placeholder(width, height, label, key)


# ---------------------------------------------------------------------------
# Real AdSense
# ---------------------------------------------------------------------------

def _render_adsense(
    publisher_id: str,
    slot: str,
    width: int,
    height: int,
    label: str,
    format: str,
    key: str | None,
) -> None:
    if format == "auto":
        style = "display:block"
        data_full_width = 'data-full-width-responsive="true"'
        container_height = 120
    else:
        style = f"display:inline-block;width:{width}px;height:{height}px"
        data_full_width = ""
        container_height = height + 40

    html = f"""
    <div style="text-align:center; margin:0.75rem 0;">
      <div style="font-size:10px; color:#888; margin-bottom:4px;">{label}</div>
      <ins class="adsbygoogle"
           style="{style}"
           data-ad-client="{publisher_id}"
           data-ad-slot="{slot}"
           data-ad-format="{format}"
           {data_full_width}></ins>
      <script async
        src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client={publisher_id}"
        crossorigin="anonymous"></script>
      <script>(adsbygoogle = window.adsbygoogle || []).push({{}});</script>
    </div>
    """
    components.html(html, height=container_height, key=key)


# ---------------------------------------------------------------------------
# Dev placeholder
# ---------------------------------------------------------------------------

def _render_placeholder(
    width: int,
    height: int,
    label: str,
    key: str | None,
) -> None:
    html = f"""
    <div style="
        text-align:center;
        margin:0.75rem auto;
        max-width:{width}px;
        height:{height}px;
        border:2px dashed rgba(255,255,255,0.15);
        border-radius:8px;
        display:flex;
        flex-direction:column;
        align-items:center;
        justify-content:center;
        background:rgba(255,255,255,0.03);
        color:rgba(255,255,255,0.35);
        font-family:'Source Sans Pro',sans-serif;
    ">
        <div style="font-size:13px; font-weight:600; letter-spacing:0.5px;">
            AD PLACEHOLDER
        </div>
        <div style="font-size:11px; margin-top:4px;">
            {label} &middot; {width}&times;{height}
        </div>
    </div>
    """
    components.html(html, height=height + 24, key=key)


# ---------------------------------------------------------------------------
# Pre-configured ad slots for common placements
# ---------------------------------------------------------------------------

def render_home_banner(key: str = "ad_home_banner") -> None:
    """Large banner ad for the Home page (below the brand header)."""
    render_ad(
        slot=os.getenv("AD_SLOT_HOME_BANNER", ""),
        width=728,
        height=90,
        label="Advertisement",
        format="auto",
        key=key,
    )


def render_tool_top(tool_key: str = "") -> None:
    """Small banner shown at the top of free tool pages."""
    render_ad(
        slot=os.getenv("AD_SLOT_TOOL_TOP", ""),
        width=728,
        height=90,
        label="Advertisement",
        format="auto",
        key=f"ad_tool_top_{tool_key}",
    )


def render_sidebar_ad(key: str = "ad_sidebar") -> None:
    """Square/vertical ad in the sidebar."""
    render_ad(
        slot=os.getenv("AD_SLOT_SIDEBAR", ""),
        width=300,
        height=250,
        label="Sponsored",
        format="fixed",
        key=key,
    )


def render_result_interstitial(tool_key: str = "") -> None:
    """Horizontal ad shown between results / before download buttons."""
    render_ad(
        slot=os.getenv("AD_SLOT_RESULT", ""),
        width=728,
        height=90,
        label="Advertisement",
        format="auto",
        key=f"ad_result_{tool_key}",
    )
