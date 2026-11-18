"""Shared CustomTkinter button styles for all MPC dashboards."""

import customtkinter


COLORS = {
    "purple": "#402D5A",
    "purple_hover": "#352447",
    "gold": "#E5BD20",
    "gold_hover": "#CDA719",
    "white": "#FFFFFF",
    "text": "#252525",
    "muted_hover": "#49365F",
    "danger": "#C0392B",
    "danger_hover": "#922B21",
}


def create_primary_button(master, **kwargs):
    """Gold primary action button."""
    options = {
        "height": 40,
        "corner_radius": 10,
        "fg_color": COLORS["gold"],
        "hover_color": COLORS["gold_hover"],
        "text_color": COLORS["text"],
        "font": ("Arial", 13, "bold"),
    }
    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)


def create_secondary_button(master, **kwargs):
    """Purple secondary action button."""
    options = {
        "height": 40,
        "corner_radius": 10,
        "fg_color": COLORS["purple"],
        "hover_color": COLORS["purple_hover"],
        "text_color": COLORS["white"],
        "font": ("Arial", 13, "bold"),
    }
    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)


def create_sidebar_button(master, active=False, **kwargs):
    """Consistent sidebar navigation button."""
    options = {
        "height": 40,
        "corner_radius": 8,
        "fg_color": COLORS["gold"] if active else "transparent",
        "hover_color": COLORS["gold_hover"] if active else COLORS["muted_hover"],
        "text_color": COLORS["text"] if active else COLORS["white"],
        "font": ("Arial", 13, "bold"),
        "anchor": "w",
    }
    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)


def create_danger_button(master, **kwargs):
    """Red button for destructive actions."""
    options = {
        "height": 40,
        "corner_radius": 10,
        "fg_color": COLORS["danger"],
        "hover_color": COLORS["danger_hover"],
        "text_color": COLORS["white"],
        "font": ("Arial", 13, "bold"),
    }
    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)

def create_styled_button(master=None, **kwargs):
    """
    Compatibility wrapper for existing dashboard buttons.
    It keeps each button's command/text/layout while standardizing its
    appearance according to its former visual purpose.
    """
    old_color = kwargs.pop("fg_color", None)
    kwargs.pop("hover_color", None)
    kwargs.pop("text_color", None)
    kwargs.pop("font", None)
    kwargs.pop("corner_radius", None)
    kwargs.pop("height", None)

    if old_color == "transparent":
        options = {
            "height": 40,
            "corner_radius": 8,
            "fg_color": "transparent",
            "hover_color": COLORS["muted_hover"],
            "text_color": COLORS["white"],
            "font": ("Arial", 13, "bold"),
        }
    elif isinstance(old_color, str) and old_color.lower() in (
        "#c0392b", "#e74c3c", "#922b21"
    ):
        options = {
            "height": 40,
            "corner_radius": 10,
            "fg_color": COLORS["danger"],
            "hover_color": COLORS["danger_hover"],
            "text_color": COLORS["white"],
            "font": ("Arial", 13, "bold"),
        }
    elif isinstance(old_color, str) and old_color.lower() in (
        "#e5bd20", "#e5c12e", "#cda719"
    ):
        options = {
            "height": 40,
            "corner_radius": 10,
            "fg_color": COLORS["gold"],
            "hover_color": COLORS["gold_hover"],
            "text_color": COLORS["text"],
            "font": ("Arial", 13, "bold"),
        }
    else:
        options = {
            "height": 40,
            "corner_radius": 10,
            "fg_color": COLORS["purple"],
            "hover_color": COLORS["purple_hover"],
            "text_color": COLORS["white"],
            "font": ("Arial", 13, "bold"),
        }

    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)

