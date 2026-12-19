"""Shared visual identity and local assets."""

import base64
from pathlib import Path

import streamlit as st

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

COLORS = {
    "forest": "#183E35",
    "green": "#285640",
    "limestone": "#F8F4E9",
    "sand": "#D9C6A5",
    "terracotta": "#B76F54",
    "olive": "#829477",
    "surface": "#FFFCF5",
    "border": "#DDD8CB",
}


def apply_theme():
    """Load the shared application stylesheet."""
    css = (ASSETS_DIR / "styles.css").read_text(encoding="utf-8")
    skyline = asset_data_uri("skyline.svg", "image/svg+xml")
    st.html(f'<style>{css.replace("__RL_SKYLINE__", skyline)}</style>')


def asset_data_uri(path, media_type):
    """Embed a local asset without exposing filesystem paths to the browser."""
    encoded = base64.b64encode((ASSETS_DIR / path).read_bytes()).decode("ascii")
    return f"data:{media_type};base64,{encoded}"


def logo_data_uri():
    return asset_data_uri("logo.svg", "image/svg+xml")
