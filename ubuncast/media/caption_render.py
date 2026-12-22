"""Caption compatibility entry points for the shared text-overlay renderer."""

from .text_overlay import overlay_layout, draw_overlay


def caption_layout(text, settings, width, height):
    return overlay_layout(text, settings, width, height, style_key="caption")


def draw_caption(painter, text, settings, width, height):
    draw_overlay(painter, text, settings, width, height, style_key="caption")
