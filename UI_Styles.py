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
