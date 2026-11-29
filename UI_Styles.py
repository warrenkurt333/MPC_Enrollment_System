"""Shared visual design system for MPC Enrollment System (CustomTkinter).

This module intentionally contains presentation helpers only. Existing callbacks,
data access, validation, and role permissions remain in their owning modules.
"""

import customtkinter


COLORS = {
    "purple": "#3B2854",
    "purple_hover": "#2D1E42",
    "purple_soft": "#EEE8F5",
    "purple_mid": "#604879",
    "gold": "#E7BD35",
    "gold_hover": "#D4A91E",
    "gold_soft": "#FBF4D9",
    "background": "#F5F3F8",
    "surface": "#FFFFFF",
    "surface_alt": "#F8F6FA",
    "border": "#E7E1ED",
    "text": "#2D2635",
    "muted": "#777080",
    "success": "#287A52",
    "success_soft": "#E7F4EC",
    "warning": "#9A6A12",
    "warning_soft": "#FFF4D8",
    "danger": "#B64040",
    "danger_hover": "#963333",
    "danger_soft": "#FBEAEA",
    "sidebar": "#30213F",
    "sidebar_hover": "#49365F",
    "white": "#FFFFFF",
}


FONTS = {
    "family": "Segoe UI",
    "title": ("Segoe UI", 25, "bold"),
    "heading": ("Segoe UI", 17, "bold"),
    "subheading": ("Segoe UI", 14, "bold"),
    "body": ("Segoe UI", 13),
    "small": ("Segoe UI", 11),
    "button": ("Segoe UI", 12, "bold"),
}


def apply_app_theme():
    """Apply the common light theme used by all application windows."""
    customtkinter.set_appearance_mode("light")
    customtkinter.set_default_color_theme("blue")


def create_page_header(master, title, subtitle=None, **kwargs):
    """Create a consistent title/subtitle block and return its frame."""
    frame = customtkinter.CTkFrame(master, fg_color="transparent")
    frame.pack(fill="x", **kwargs)
    customtkinter.CTkLabel(
        frame, text=title, font=FONTS["title"],
        text_color=COLORS["purple"], anchor="w"
    ).pack(anchor="w")
    if subtitle:
        customtkinter.CTkLabel(
            frame, text=subtitle, font=FONTS["body"],
            text_color=COLORS["muted"], anchor="w",
            justify="left", wraplength=1100
        ).pack(anchor="w", pady=(4, 0))
    return frame


def create_card(master, **kwargs):
    """Create a standard white content card."""
    options = {
        "fg_color": COLORS["surface"],
        "corner_radius": 14,
        "border_width": 1,
        "border_color": COLORS["border"],
    }
    options.update(kwargs)
    return customtkinter.CTkFrame(master, **options)


def create_primary_button(master, **kwargs):
    """Gold primary action button."""
    options = {
        "height": 40,
        "corner_radius": 9,
        "fg_color": COLORS["gold"],
        "hover_color": COLORS["gold_hover"],
        "text_color": COLORS["text"],
        "font": FONTS["button"],
    }
    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)


def create_secondary_button(master, **kwargs):
    """Purple secondary action button."""
    options = {
        "height": 40,
        "corner_radius": 9,
        "fg_color": COLORS["purple"],
        "hover_color": COLORS["purple_hover"],
        "text_color": COLORS["white"],
        "font": FONTS["button"],
    }
    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)


def create_sidebar_button(master, active=False, **kwargs):
    """Consistent sidebar navigation button."""
    options = {
        "height": 42,
        "corner_radius": 9,
        "fg_color": COLORS["gold"] if active else "transparent",
        "hover_color": COLORS["gold_hover"] if active else COLORS["sidebar_hover"],
        "text_color": COLORS["text"] if active else COLORS["white"],
        "font": FONTS["button"],
        "anchor": "w",
    }
    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)


def create_danger_button(master, **kwargs):
    """Red button for destructive actions."""
    options = {
        "height": 40,
        "corner_radius": 9,
        "fg_color": COLORS["danger"],
        "hover_color": COLORS["danger_hover"],
        "text_color": COLORS["white"],
        "font": FONTS["button"],
    }
    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)


def create_styled_button(master=None, **kwargs):
    """Backward-compatible button factory for existing dashboard modules.

    Existing command, text, state, and layout arguments are retained. Legacy
    color/font arguments are normalized to the common design system.
    """
    old_color = kwargs.pop("fg_color", None)
    kwargs.pop("hover_color", None)
    kwargs.pop("text_color", None)
    kwargs.pop("font", None)
    kwargs.pop("corner_radius", None)
    kwargs.pop("height", None)

    if old_color == "transparent":
        options = {
            "height": 42,
            "corner_radius": 9,
            "fg_color": "transparent",
            "hover_color": COLORS["sidebar_hover"],
            "text_color": COLORS["white"],
            "font": FONTS["button"],
        }
    elif isinstance(old_color, str) and old_color.lower() in (
        "#c0392b", "#e74c3c", "#922b21", "#8b3030"
    ):
        options = {
            "height": 40,
            "corner_radius": 9,
            "fg_color": COLORS["danger"],
            "hover_color": COLORS["danger_hover"],
            "text_color": COLORS["white"],
            "font": FONTS["button"],
        }
    elif isinstance(old_color, str) and old_color.lower() in (
        "#e5bd20", "#e5c12e", "#cda719"
    ):
        options = {
            "height": 40,
            "corner_radius": 9,
            "fg_color": COLORS["gold"],
            "hover_color": COLORS["gold_hover"],
            "text_color": COLORS["text"],
            "font": FONTS["button"],
        }
    else:
        options = {
            "height": 40,
            "corner_radius": 9,
            "fg_color": COLORS["purple"],
            "hover_color": COLORS["purple_hover"],
            "text_color": COLORS["white"],
            "font": FONTS["button"],
        }

    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)
