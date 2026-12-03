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


def maximize_window(window):
    """Open dashboards at a comfortable, centered size instead of full screen.

    The configured cap avoids stretching across large monitors, while the
    screen-relative size helps the dashboard fit common laptop displays.
    """
    try:
        screen_width = window.winfo_screenwidth()
        screen_height = window.winfo_screenheight()
        width = min(1366, max(1000, int(screen_width * 0.92)))
        height = min(820, max(640, int(screen_height * 0.90)))
        width = min(width, max(800, screen_width - 40))
        height = min(height, max(560, screen_height - 60))
        x = max(0, (screen_width - width) // 2)
        y = max(0, (screen_height - height) // 2)
        window.geometry(f"{width}x{height}+{x}+{y}")
    except (customtkinter.TclError, AttributeError):
        # Keep the original configured geometry if screen sizing is unavailable.
        pass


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



def _resolve_button_variant(text, legacy_color=None, explicit_variant=None):
    """Select a semantic style from an explicit variant or the action label."""
    if explicit_variant in {"primary", "secondary", "neutral", "danger", "ghost"}:
        return explicit_variant

    label = str(text or "").strip().lower()
    normalized = " ".join(label.replace("/", " ").replace("_", " ").split())

    if any(word in normalized for word in (
        "delete", "reject", "drop", "remove", "revoke", "suspend",
        "deactivate", "discard", "withdraw"
    )):
        return "danger"
    if normalized == "logout":
        return "ghost"
    if "save draft" in normalized or normalized in {
        "cancel", "close", "back", "refresh", "load students",
        "previous", "next", "view", "preview", "print", "export",
        "search", "show password", "hide password"
    }:
        return "neutral"
    if any(word in normalized for word in (
        "save", "submit", "create", "add student", "approve", "verify",
        "release", "assign", "confirm", "enroll", "continue", "apply", "update"
    )):
        return "primary"

    color = str(legacy_color or "").strip().lower()
    if color in {"#e7bd35", "#e5bd20", "#d4ac18", "#cda719", "#e5c12e"}:
        return "primary"
    if color in {"#c0392b", "#e74c3c", "#922b21", "#8b3030", "#a33a3a", "#812d2d"}:
        return "danger"
    if color in {"#777777", "#777080", "#666666", "#5f5f5f", "#626262"}:
        return "neutral"
    return "secondary"


def create_styled_button(master=None, **kwargs):
    """Create a consistently styled action button using semantic priority."""
    legacy_color = kwargs.pop("fg_color", None)
    legacy_hover = kwargs.pop("hover_color", None)
    legacy_text_color = kwargs.pop("text_color", None)
    kwargs.pop("font", None)
    legacy_corner_radius = kwargs.pop("corner_radius", None)
    legacy_height = kwargs.pop("height", None)
    variant = kwargs.pop("variant", None)
    style = _resolve_button_variant(kwargs.get("text"), legacy_color, variant)

    styles = {
        "primary": {
            "fg_color": COLORS["gold"],
            "hover_color": COLORS["gold_hover"],
            "text_color": COLORS["text"],
            "border_width": 0,
        },
        "secondary": {
            "fg_color": COLORS["purple"],
            "hover_color": COLORS["purple_hover"],
            "text_color": COLORS["white"],
            "border_width": 0,
        },
        "neutral": {
            "fg_color": COLORS["surface_alt"],
            "hover_color": COLORS["purple_soft"],
            "text_color": COLORS["purple"],
            "border_width": 1,
            "border_color": COLORS["border"],
        },
        "danger": {
            "fg_color": COLORS["danger"],
            "hover_color": COLORS["danger_hover"],
            "text_color": COLORS["white"],
            "border_width": 0,
        },
        "ghost": {
            "fg_color": "transparent",
            "hover_color": COLORS["purple_soft"],
            "text_color": COLORS["purple"],
            "border_width": 0,
        },
    }

    options = {
        "height": legacy_height or 40,
        "corner_radius": legacy_corner_radius or 9,
        "font": FONTS["button"],
    }
    options.update(styles[style])

    if legacy_color == "transparent":
        options["fg_color"] = "transparent"
        options["hover_color"] = legacy_hover or COLORS["purple_soft"]
        if str(legacy_text_color or "").lower() in {"#ffffff", "white"}:
            options["text_color"] = COLORS["white"]
            options["hover_color"] = COLORS["sidebar_hover"]
        else:
            options["text_color"] = COLORS["purple"]

    options.update(kwargs)
    return customtkinter.CTkButton(master=master, **options)


def create_sidebar_button(
    master=None, *, active=False, nav_registry=None, command=None, **kwargs
):
    """Create a sidebar navigation button that highlights the selected item."""
    for legacy_key in (
        "fg_color", "hover_color", "text_color", "font", "height",
        "corner_radius"
    ):
        kwargs.pop(legacy_key, None)

    anchor = kwargs.pop("anchor", "w")

    button = customtkinter.CTkButton(
        master=master,
        height=42,
        corner_radius=9,
        fg_color=COLORS["gold"] if active else "transparent",
        hover_color=COLORS["gold_hover"] if active else COLORS["sidebar_hover"],
        text_color=COLORS["text"] if active else COLORS["white"],
        font=FONTS["button"],
        anchor=anchor,
        **kwargs,
    )

    registry = nav_registry if nav_registry is not None else []
    registry.append(button)

    def handle_navigation():
        if callable(command):
            command()
        for nav_button in registry:
            try:
                nav_button.configure(
                    fg_color="transparent",
                    hover_color=COLORS["sidebar_hover"],
                    text_color=COLORS["white"],
                )
            except Exception:
                continue
        button.configure(
            fg_color=COLORS["gold"],
            hover_color=COLORS["gold_hover"],
            text_color=COLORS["text"],
        )

    button.configure(command=handle_navigation)
    return button
