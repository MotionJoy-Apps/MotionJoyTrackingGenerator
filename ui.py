"""Tkinter UI for the MotionJoy Tracking Generator (flat dark design)."""

from __future__ import annotations

import os
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import ttk
from typing import Callable

from motion import BounceSource, ManualSource, OrbitSource
from motion_presets import MOTION_KINDS, MotionPresetSource
from network import AUTO_LABEL, list_interfaces
from sender import SenderThread, start_sender
from state import (
    DEFAULT_PORTS, MODE_BOUNCE, MODE_MANUAL, MODE_MOTION, MODE_ORBIT, PROTO_FREED, PROTO_OPENTRACKIO, AppState,
)

# ---- design system ---------------------------------------------------------
BG = "#0b0b12"            # window background
SURFACE = "#15151f"       # cards
SURFACE_HOVER = "#1a1a27"
FIELD = "#0f0f18"         # entries / comboboxes
FIELD_DISABLED = "#0c0c13"
BORDER = "#26263a"
BORDER_HI = "#3d3d5c"     # hover / selected border
PINK = "#FF6091"          # the one accent
PINK_HOVER = "#ff7aa3"
PINK_PRESS = "#d94f78"
BLUE = "#4d65ff"          # links / secondary highlight only
TEXT = "#f2f2f7"
TEXT_SECONDARY = "#a0a0b8"
TEXT_MUTED = "#6b6b85"
ERROR_RED = "#ff6b6b"
DISABLED_FILL = "#1d1d2b"
SELECTION = "#33334d"

UI_FONT = "Segoe UI"
MONO_FONT = "Cascadia Mono"   # falls back to Consolas in App.__init__
CONTENT_WIDTH = 720
# 4px spacing grid
S1, S2, S3, S4, S6 = 4, 8, 12, 16, 24
GAP = S4
RADIUS = 6
LOGO_WIDTH = 220

# Keep PhotoImage references alive (Tk drops images that get garbage collected).
_IMAGES: dict[str, tk.PhotoImage] = {}


def asset_path(*parts: str) -> str:
    """Resolve a bundled asset for normal runs and PyInstaller (onedir/onefile)."""
    base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, *parts)


def load_image(name: str, key: str, target_width: int | None = None) -> tk.PhotoImage | None:
    """Load assets/<name>, optionally scaled down to ~target_width. None if unavailable."""
    try:
        img = tk.PhotoImage(file=asset_path("assets", name))
        if target_width and img.width() > target_width:
            factor = max(1, round(img.width() / target_width))
            img = img.subsample(factor, factor)
        _IMAGES[key] = img
        return img
    except Exception:
        return None


def _font(size: int = 10, weight: str = "normal", mono: bool = False) -> tuple:
    return (MONO_FONT if mono else UI_FONT, size, weight)


APP_TITLE = "MotionJoy Tracking Generator"
PROTOCOL_LABELS = {PROTO_OPENTRACKIO: "OpenTrackIO", PROTO_FREED: "FreeD"}
PROTOCOL_BLURBS = {
    PROTO_OPENTRACKIO: "6DOF pose, FIZ and lens distortion\nas JSON over UDP",
    PROTO_FREED: "FreeD D1 packets: pose, zoom and focus\n(29-byte binary UDP)",
}

# (attribute name, display label, default value, has slider)
POSITION_FIELDS = [
    ("trans_x", "Pos X (m)", 0.0, False),
    ("trans_y", "Pos Y (m)", 0.0, False),
    ("trans_z", "Pos Z (m)", 2.0, False),
]
ROTATION_FIELDS = [
    ("pan", "Pan (deg)", 0.0, False),
    ("tilt", "Tilt (deg)", 0.0, False),
    ("roll", "Roll (deg)", 0.0, False),
]
FIZ_FIELDS = [
    ("zoom", "Zoom", 0.0, True),
    ("focus_distance", "Focus", 2.0, True),
    ("iris_fstop", "Iris (fStop)", 2.8, False),
]
DISTORTION_FIELDS = [
    ("k1", "k1", 0.0, False),
    ("k2", "k2", 0.0, False),
    ("k3", "k3", 0.0, False),
    ("p1", "p1", 0.0, False),
    ("p2", "p2", 0.0, False),
]
BOUNCEABLE_GROUPS = [
    ("Position", POSITION_FIELDS),
    ("Rotation", ROTATION_FIELDS),
    ("FIZ", FIZ_FIELDS),
    ("Distortion", DISTORTION_FIELDS),
]

OPTICS_FIELDS = [
    ("focal_length_x", "Focal Length X (mm)", 24.0),
    ("focal_length_y", "Focal Length Y (mm)", 24.0),
    ("pinhole_focal_length", "Pinhole Focal Length (mm)", 24.0),
    ("projection_offset_x", "Projection Offset X (mm)", 0.0),
    ("projection_offset_y", "Projection Offset Y (mm)", 0.0),
    ("entrance_pupil_offset", "Entrance Pupil Offset (m)", 0.0),
]


# ---- widgets ---------------------------------------------------------------

def centered_column(parent: tk.Misc, width: int = CONTENT_WIDTH) -> tk.Frame:
    """Return a frame of ``width`` px centred horizontally inside ``parent``."""
    parent.grid_columnconfigure(0, weight=1, uniform="side")
    parent.grid_columnconfigure(1, minsize=width)
    parent.grid_columnconfigure(2, weight=1, uniform="side")
    col = tk.Frame(parent, bg=parent.cget("bg"))
    col.grid(row=0, column=1, sticky="nsew")
    return col


def make_entry(parent: tk.Misc, var: tk.StringVar, width: int) -> tk.Entry:
    """Flat dark entry with a 1px border that turns pink on focus."""
    return tk.Entry(
        parent, textvariable=var, width=width, font=_font(10, mono=True),
        bg=FIELD, fg=TEXT, insertbackground=TEXT, relief="flat", bd=S2 // 2 + 1,
        disabledbackground=FIELD_DISABLED, disabledforeground=TEXT_MUTED,
        selectbackground=SELECTION, selectforeground=TEXT,
        highlightthickness=1, highlightbackground=BORDER, highlightcolor=PINK,
    )


def make_combobox(parent: tk.Misc, var: tk.StringVar, values, width: int) -> ttk.Combobox:
    return ttk.Combobox(parent, textvariable=var, values=values, width=width,
                        state="readonly", style="Flat.TCombobox", font=_font(10, mono=True))


class Card(tk.Frame):
    """Flat surface with a 1px border and a small muted uppercase header."""

    def __init__(self, parent: tk.Misc, title: str) -> None:
        super().__init__(parent, bg=SURFACE, highlightthickness=1,
                         highlightbackground=BORDER, highlightcolor=BORDER)
        tk.Label(self, text=title.upper(), bg=SURFACE, fg=TEXT_MUTED,
                 font=_font(9, "bold"), anchor="w").pack(fill="x", padx=S4, pady=(S4, 0))
        self.body = tk.Frame(self, bg=SURFACE)
        self.body.pack(fill="both", expand=True, padx=S4, pady=(S3, S4))


class RoundedButton(tk.Canvas):
    """Canvas pill button with hover / press / disabled states."""

    def __init__(self, parent: tk.Misc, text: str, command: Callable[[], None], *,
                 variant: str = "primary", width: int | None = None, height: int = 36,
                 radius: int = RADIUS) -> None:
        font = tkfont.Font(family=UI_FONT, size=10, weight="bold")
        self._bw = width or font.measure(text) + 40
        self._bh = height
        self._r = radius
        self._variant = variant
        self._text = text
        self._command = command
        self._state = "normal"
        self._hover = False
        self._pressed = False
        super().__init__(parent, width=self._bw, height=self._bh, bg=parent.cget("bg"),
                         highlightthickness=0, bd=0, cursor="hand2")
        self.bind("<Enter>", lambda e: self._set_flags(hover=True))
        self.bind("<Leave>", lambda e: self._set_flags(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda e: self._set_flags(pressed=True))
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw()

    def _set_flags(self, hover: bool | None = None, pressed: bool | None = None) -> None:
        if hover is not None:
            self._hover = hover
        if pressed is not None:
            self._pressed = pressed
        self._draw()

    def _on_release(self, event: tk.Event) -> None:
        was_pressed = self._pressed
        self._set_flags(pressed=False)
        inside = 0 <= event.x <= self._bw and 0 <= event.y <= self._bh
        if was_pressed and inside and self._state == "normal" and self._command:
            self._command()

    def _colors(self) -> tuple[str, str, str]:
        """(fill, outline, text colour)"""
        if self._state == "disabled":
            return DISABLED_FILL, DISABLED_FILL, TEXT_MUTED
        if self._variant == "ghost":
            fill = SURFACE_HOVER if self._hover else SURFACE
            return fill, (BORDER_HI if self._hover else BORDER), (TEXT if self._hover else TEXT_SECONDARY)
        fill = PINK_PRESS if self._pressed else PINK_HOVER if self._hover else PINK
        return fill, fill, "#ffffff"

    def _draw(self) -> None:
        self.delete("all")
        fill, outline, fg = self._colors()
        r, x1, y1, x2, y2 = self._r, 1, 1, self._bw - 1, self._bh - 1
        pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
               x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
        self.create_polygon(pts, smooth=True, fill=fill, outline=outline)
        self.create_text(self._bw / 2, self._bh / 2, text=self._text, fill=fg, font=_font(10, "bold"))
        tk.Canvas.configure(self, cursor="hand2" if self._state == "normal" else "arrow")

    def configure(self, cnf=None, **kw):  # type: ignore[override]
        if cnf:
            kw = {**cnf, **kw}
        redraw = False
        if "text" in kw:
            self._text = kw.pop("text")
            redraw = True
        if "state" in kw:
            self._state = "disabled" if kw.pop("state") == "disabled" else "normal"
            redraw = True
        if "command" in kw:
            self._command = kw.pop("command")
        result = tk.Canvas.configure(self, **kw) if kw else None
        if redraw:
            self._draw()
        return result

    config = configure

    def cget(self, key):  # type: ignore[override]
        if key == "state":
            return self._state
        if key == "text":
            return self._text
        return tk.Canvas.cget(self, key)


class FlatSlider(tk.Canvas):
    """Thin flat trough with a small pink round thumb; drag with the mouse."""

    def __init__(self, parent: tk.Misc, command: Callable[[str], None], *,
                 from_: float = 0.0, to: float = 100.0, width: int = 140, height: int = 28) -> None:
        super().__init__(parent, width=width, height=height, bg=parent.cget("bg"),
                         highlightthickness=0, bd=0, cursor="hand2")
        self._command = command
        self._from, self._to = from_, to
        self._bw, self._bh = width, height
        self._pad = 10
        self._value = from_
        self.bind("<ButtonPress-1>", self._on_drag)
        self.bind("<B1-Motion>", self._on_drag)
        self._draw()

    def get(self) -> float:
        return self._value

    def set(self, value: float) -> None:
        self._value = min(self._to, max(self._from, value))
        self._draw()

    def _on_drag(self, event: tk.Event) -> None:
        span = self._bw - 2 * self._pad
        frac = min(1.0, max(0.0, (event.x - self._pad) / span))
        self.set(self._from + frac * (self._to - self._from))
        self._command(str(self._value))

    def _draw(self) -> None:
        self.delete("all")
        cy = self._bh / 2
        span = self._bw - 2 * self._pad
        frac = (self._value - self._from) / ((self._to - self._from) or 1.0)
        x = self._pad + frac * span
        self.create_line(self._pad, cy, self._bw - self._pad, cy, fill=BORDER, width=3, capstyle="round")
        self.create_oval(x - 8, cy - 8, x + 8, cy + 8, fill=PINK, outline=PINK)


class ProtocolCard(tk.Canvas):
    """Selectable protocol card for the landing page; click toggles ``variable``."""

    WIDTH, HEIGHT = 296, 120

    def __init__(self, parent: tk.Misc, title: str, blurb: str, variable: tk.BooleanVar,
                 command: Callable[[], None]) -> None:
        super().__init__(parent, width=self.WIDTH, height=self.HEIGHT, bg=parent.cget("bg"),
                         highlightthickness=0, bd=0, cursor="hand2")
        self._title, self._blurb = title, blurb
        self._var = variable
        self._command = command
        self._hover = False
        self.bind("<Enter>", lambda e: self._set_hover(True))
        self.bind("<Leave>", lambda e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._on_click)
        self._draw()

    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        self._draw()

    def _on_click(self, _event: tk.Event) -> None:
        self._var.set(not self._var.get())
        self._draw()
        self._command()

    def _draw(self) -> None:
        self.delete("all")
        selected = bool(self._var.get())
        border = BORDER_HI if (selected or self._hover) else BORDER
        fill = SURFACE_HOVER if self._hover else SURFACE
        self.create_rectangle(0.5, 0.5, self.WIDTH - 1.5, self.HEIGHT - 1.5, fill=fill, outline=border)
        self.create_text(S4 + 4, S4 + 4, text=self._title, anchor="nw", fill=TEXT, font=_font(13, "bold"))
        self.create_text(S4 + 4, 56, text=self._blurb, anchor="nw", fill=TEXT_SECONDARY,
                         font=_font(10), justify="left")
        cx, cy = self.WIDTH - 28, 32
        if selected:
            self.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, outline=PINK, width=1.5)
            self.create_oval(cx - 4, cy - 4, cx + 4, cy + 4, fill=PINK, outline=PINK)
        else:
            self.create_oval(cx - 8, cy - 8, cx + 8, cy + 8, outline=BORDER_HI, width=1.5)


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        global MONO_FONT
        if MONO_FONT not in set(tkfont.families(self)):
            MONO_FONT = "Consolas"
        self.configure(bg=BG)
        self._apply_brand_style()
        self.title(APP_TITLE)
        try:
            icon = load_image("icon.png", "icon")
            if icon is not None:
                self.iconphoto(True, icon)
        except Exception:
            pass
        self.state_ = AppState()
        self.sender: SenderThread | None = None
        self.sources: dict[str, object] = {}
        self._in_main = False

        self._value_vars: dict[str, tk.StringVar] = {}
        self._range_vars: dict[str, tuple[tk.StringVar, tk.StringVar, tk.StringVar]] = {}
        self._value_entries: dict[str, tk.Widget] = {}
        self._range_entries: dict[str, tuple[tk.Widget, tk.Widget, tk.Widget]] = {}
        self._scroll_canvas: tk.Canvas | None = None

        self._proto_vars = {p: tk.BooleanVar(value=(p == PROTO_OPENTRACKIO)) for p in PROTOCOL_LABELS}
        self._container = tk.Frame(self, bg=BG)
        self._container.pack(fill="both", expand=True)

        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self._show_landing()
        self.after(33, self._refresh_ui)

    def _apply_brand_style(self) -> None:
        # ttk is only used for the comboboxes (Tk has no native flat dropdown).
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure(
            "Flat.TCombobox", fieldbackground=FIELD, background=FIELD, foreground=TEXT,
            bordercolor=BORDER, lightcolor=BORDER, darkcolor=BORDER, arrowcolor=TEXT_SECONDARY,
            arrowsize=14, padding=5, selectbackground=FIELD, selectforeground=TEXT, insertcolor=TEXT,
        )
        style.map(
            "Flat.TCombobox",
            fieldbackground=[("disabled", FIELD_DISABLED), ("readonly", FIELD)],
            background=[("disabled", FIELD_DISABLED), ("active", FIELD)],
            foreground=[("disabled", TEXT_MUTED)],
            bordercolor=[("focus", PINK), ("hover", BORDER_HI)],
            lightcolor=[("focus", PINK)], darkcolor=[("focus", PINK)],
            arrowcolor=[("disabled", TEXT_MUTED)],
            selectbackground=[("readonly", FIELD)], selectforeground=[("readonly", TEXT)],
        )
        # Combobox drop-down list (plain tk Listbox)
        self.option_add("*TCombobox*Listbox.background", FIELD)
        self.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.option_add("*TCombobox*Listbox.selectBackground", SELECTION)
        self.option_add("*TCombobox*Listbox.selectForeground", TEXT)
        self.option_add("*TCombobox*Listbox.font", f"{{{MONO_FONT}}} 10")
        self.option_add("*TCombobox*Listbox.borderWidth", 0)

    # ---- landing page -------------------------------------------------

    def _clear_container(self) -> None:
        self.unbind_all("<MouseWheel>")
        self._scroll_canvas = None
        for child in self._container.winfo_children():
            child.destroy()
        self._value_vars.clear()
        self._range_vars.clear()
        self._value_entries.clear()
        self._range_entries.clear()

    def _show_landing(self) -> None:
        self._stop_sender()
        self._clear_container()
        self._in_main = False
        self.minsize(560, 420)
        self.geometry("")
        frame = tk.Frame(self._container, bg=BG)
        frame.pack(expand=True, padx=S6 + S4, pady=S6 + S4)
        logo = load_image("logo.png", "logo", LOGO_WIDTH)
        if logo is not None:
            tk.Label(frame, image=logo, bg=BG, bd=0).pack(pady=(0, S4))
        else:
            tk.Label(frame, text=APP_TITLE, bg=BG, fg=TEXT, font=_font(20, "bold")).pack(pady=(0, S4))
        tk.Label(frame, text="Choose what to generate (select one or both)", bg=BG,
                 fg=TEXT_SECONDARY, font=_font(10)).pack(pady=(0, S6))

        cards = tk.Frame(frame, bg=BG)
        cards.pack()
        for col, proto in enumerate(PROTOCOL_LABELS):
            ProtocolCard(
                cards, PROTOCOL_LABELS[proto], PROTOCOL_BLURBS[proto], self._proto_vars[proto],
                self._update_continue_state,
            ).grid(row=0, column=col, padx=S2)

        self.continue_button = RoundedButton(frame, "Continue", self._on_continue, width=160, height=40)
        self.continue_button.pack(pady=(S6, 0))
        self._update_continue_state()

    def _update_continue_state(self) -> None:
        any_selected = any(v.get() for v in self._proto_vars.values())
        self.continue_button.configure(state="normal" if any_selected else "disabled")

    def _on_continue(self) -> None:
        enabled = {p for p, v in self._proto_vars.items() if v.get()}
        if not enabled:
            return
        self.state_.enabled = enabled
        self._show_main()

    def _show_main(self) -> None:
        self._clear_container()
        self._in_main = True
        self.state_.mode = MODE_MANUAL
        self.minsize(780, 520)
        self.geometry("820x860")
        self._build_scaffold()
        self._build_connection_row()
        self._build_mode_row()
        self._update_motion_kind_menu_state()
        for label, fields in BOUNCEABLE_GROUPS:
            self._build_field_group(label, fields, bounceable=True)
        if PROTO_OPENTRACKIO in self.state_.enabled:
            self._build_field_group("Optics", [(n, l, d, False) for n, l, d in OPTICS_FIELDS], bounceable=False)
        self._build_status_row()
        self._seed_defaults()

    # ---- construction -------------------------------------------------

    def _build_scaffold(self) -> None:
        """Fixed header (top) + fixed status strip (bottom) around a scrolling body."""
        header_holder = tk.Frame(self._container, bg=BG)
        header_holder.pack(fill="x", pady=(S4, S3))
        self._header = centered_column(header_holder)
        self._status_holder = tk.Frame(self._container, bg=BG)
        self._status_holder.pack(side="bottom", fill="x")

        canvas = tk.Canvas(self._container, bg=BG, highlightthickness=0, bd=0)
        canvas.pack(fill="both", expand=True)
        inner = tk.Frame(canvas, bg=BG)
        window = canvas.create_window(0, 0, window=inner, anchor="nw")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
        self._scroll_canvas = canvas
        self.bind_all("<MouseWheel>", self._on_mousewheel)
        self._body = centered_column(inner)

    def _on_mousewheel(self, event: tk.Event) -> None:
        canvas = self._scroll_canvas
        if canvas is None or not canvas.winfo_exists() or canvas.yview() == (0.0, 1.0):
            return
        canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    @staticmethod
    def _labeled(parent: tk.Misc, text: str, make: Callable[[tk.Misc], tk.Widget]) -> tk.Widget:
        """Muted caption above a control; packed left-to-right inside ``parent``."""
        cell = tk.Frame(parent, bg=SURFACE)
        cell.pack(side="left", padx=(0, S4), anchor="n")
        tk.Label(cell, text=text, bg=SURFACE, fg=TEXT_SECONDARY, font=_font(10),
                 anchor="w").pack(fill="x", pady=(0, S1))
        widget = make(cell)
        widget.pack(anchor="w")
        return widget

    def _build_connection_row(self) -> None:
        enabled = self.state_.enabled
        header = self._header
        header.grid_columnconfigure(1, weight=1)

        RoundedButton(header, "← Back", self._show_landing, variant="ghost", width=84).grid(row=0, column=0)
        tk.Label(header, text=APP_TITLE, bg=BG, fg=TEXT, font=_font(12, "bold")).grid(
            row=0, column=1, padx=S4, sticky="w")
        self.error_label = tk.Label(header, text="", bg=BG, fg=ERROR_RED, font=_font(10), anchor="e",
                                    justify="right", wraplength=280)
        self.error_label.grid(row=0, column=2, padx=(0, S3))
        self.start_button = RoundedButton(header, "Start", self._on_toggle_start, width=96)
        self.start_button.grid(row=0, column=3)

        target = Card(self._body, "Target")
        target.pack(fill="x", pady=(0, GAP))
        row = tk.Frame(target.body, bg=SURFACE)
        row.pack(fill="x")

        self.ip_var = tk.StringVar(value=self.state_.ip)
        self._labeled(row, "Target IP", lambda p: make_entry(p, self.ip_var, 16))

        self.port_vars: dict[str, tk.StringVar] = {}
        for proto in PROTOCOL_LABELS:
            if proto not in enabled:
                continue
            var = tk.StringVar(value=str(self.state_.ports[proto]))
            self.port_vars[proto] = var
            self._labeled(row, f"{PROTOCOL_LABELS[proto]} Port", lambda p, v=var: make_entry(p, v, 8))

        if PROTO_FREED in enabled:
            self.cam_id_var = tk.StringVar(value=str(self.state_.freed_camera_id))
            self._labeled(row, "FreeD Cam ID", lambda p: make_entry(p, self.cam_id_var, 5))

        output = Card(self._body, "Output")
        output.pack(fill="x", pady=(0, GAP))
        row = tk.Frame(output.body, bg=SURFACE)
        row.pack(fill="x")

        self.rate_var = tk.StringVar(value=str(self.state_.rate))
        self.rate_var.trace_add("write", lambda *_: self._on_rate_change())
        self._labeled(row, "Rate (fps)", lambda p: make_entry(p, self.rate_var, 8))

        self._interface_ips: dict[str, str] = {AUTO_LABEL: ""}
        for label, ip in list_interfaces():
            self._interface_ips[label] = ip
        self.interface_var = tk.StringVar(value=AUTO_LABEL)
        self._labeled(row, "Interface", lambda p: make_combobox(p, self.interface_var, list(self._interface_ips), 30))

    def _build_mode_row(self) -> None:
        card = Card(self._body, "Motion")
        card.pack(fill="x", pady=(0, GAP))
        self._mode_card = card
        self.mode_var = tk.StringVar(value=MODE_MANUAL)
        seg = tk.Frame(card.body, bg=FIELD, highlightthickness=1, highlightbackground=BORDER)
        seg.pack(anchor="w")
        for text, value in [("Manual", MODE_MANUAL), ("Orbit", MODE_ORBIT), ("Bounce", MODE_BOUNCE), ("Motion", MODE_MOTION)]:
            tk.Radiobutton(
                seg, text=text, value=value, variable=self.mode_var, command=self._on_mode_change,
                indicatoron=False, bd=0, relief="flat", overrelief="flat", offrelief="flat",
                bg=FIELD, fg=TEXT, selectcolor=SELECTION, activebackground=BORDER, activeforeground=TEXT,
                highlightthickness=0, font=_font(10), padx=S4 + S2, pady=S2, cursor="hand2",
            ).pack(side="left")
        self._build_motion_row()

    def _build_motion_row(self) -> None:
        frame = tk.Frame(self._mode_card.body, bg=SURFACE)
        frame.pack(fill="x", pady=(S4, 0))
        self.motion_kind_var = tk.StringVar(value=self.state_.motion_kind)
        self.motion_kind_menu = self._labeled(
            frame, "Move", lambda p: make_combobox(p, self.motion_kind_var, list(MOTION_KINDS), 16))
        self.motion_kind_menu.bind("<<ComboboxSelected>>",
                                   lambda *_: self.state_.set_motion(kind=self.motion_kind_var.get()))
        self.dolly_distance_var = tk.StringVar(value=f"{self.state_.dolly_distance:.1f}")
        entry = self._labeled(frame, "Dolly distance (m)", lambda p: make_entry(p, self.dolly_distance_var, 8))

        def _commit(_e=None):
            try:
                self.state_.set_motion(dolly_distance=float(self.dolly_distance_var.get()))
            except ValueError:
                pass
        entry.bind("<Return>", _commit)
        entry.bind("<FocusOut>", _commit)

    def _build_field_group(self, title: str, fields, *, bounceable: bool) -> None:
        card = Card(self._body, title)
        card.pack(fill="x", pady=(0, GAP))
        outer = card.body
        outer.grid_columnconfigure(0, weight=1, minsize=170)
        for c in range(1, 5):
            outer.grid_columnconfigure(c, minsize=96, uniform="val")

        header = ["Value"]
        if bounceable:
            header += ["From", "To", "Step"]
        for c, text in enumerate(header, start=1):
            tk.Label(outer, text=text.upper(), bg=SURFACE, fg=TEXT_MUTED, font=_font(9, "bold"),
                     anchor="w").grid(row=0, column=c, padx=S1, pady=(0, S1), sticky="w")

        for r, entry in enumerate(fields, start=1):
            name, label, default = entry[0], entry[1], entry[2]
            has_slider = entry[3] if len(entry) > 3 else False

            tk.Label(outer, text=label, bg=SURFACE, fg=TEXT_SECONDARY, font=_font(10),
                     anchor="w").grid(row=r, column=0, sticky="w", pady=S1)

            value_var = tk.StringVar(value=str(default))
            self._value_vars[name] = value_var
            value_entry = make_entry(outer, value_var, 9)
            value_entry.grid(row=r, column=1, padx=S1, pady=S1, sticky="ew")
            value_entry.bind("<FocusOut>", lambda e, n=name: self._on_value_commit(n))
            value_entry.bind("<Return>", lambda e, n=name: self._on_value_commit(n))
            self._value_entries[name] = value_entry

            if has_slider:
                slider = FlatSlider(outer, lambda v, n=name: self._on_slider_move(n, v))
                slider.grid(row=r, column=5, padx=(S3, 0))

            if bounceable:
                from_var = tk.StringVar(value="0.0")
                to_var = tk.StringVar(value="1.0")
                step_var = tk.StringVar(value="0.01")
                self._range_vars[name] = (from_var, to_var, step_var)
                entries = []
                for c, var in enumerate((from_var, to_var, step_var), start=2):
                    e = make_entry(outer, var, 9)
                    e.grid(row=r, column=c, padx=S1, pady=S1, sticky="ew")
                    e.bind("<FocusOut>", lambda ev, n=name: self._on_range_commit(n))
                    e.bind("<Return>", lambda ev, n=name: self._on_range_commit(n))
                    entries.append(e)
                self._range_entries[name] = tuple(entries)

    def _build_status_row(self) -> None:
        self.status_var = tk.StringVar(value="Stopped.")
        self.sample_var = tk.StringVar(value="")
        tk.Frame(self._status_holder, bg=BORDER, height=1).pack(fill="x")
        bar = tk.Frame(self._status_holder, bg=BG)
        bar.pack(fill="x", padx=S6, pady=S2)
        line = tk.Frame(bar, bg=BG)
        line.pack(fill="x")
        self._status_dot = tk.Label(line, text="●", bg=BG, fg=TEXT_MUTED, font=_font(9))
        self._status_dot.pack(side="left")
        self._status_label = tk.Label(line, textvariable=self.status_var, bg=BG, fg=TEXT_MUTED,
                                      font=_font(9, mono=True), anchor="w")
        self._status_label.pack(side="left", padx=(6, 0))
        tk.Label(bar, textvariable=self.sample_var, bg=BG, fg=TEXT_SECONDARY, font=_font(9, mono=True),
                 anchor="w").pack(fill="x", padx=(18, 0))

    def _set_status_style(self, running: bool, error: bool = False) -> None:
        """Pink dot/text while transmitting, red on error, muted when stopped."""
        if not hasattr(self, "_status_dot"):
            return
        self._status_dot.configure(fg=PINK if running else TEXT_MUTED)
        self._status_label.configure(fg=ERROR_RED if error else PINK if running else TEXT_MUTED)

    def _transmit_text(self) -> str:
        return f"Transmitting · {self._ports_text()} @ {self.state_.rate:g}fps"

    def _seed_defaults(self) -> None:
        for _, fields in BOUNCEABLE_GROUPS:
            for name, _label, default, *_ in fields:
                self.state_.set_manual_field(name, default)
                lo = min(default, default - 1.0) if default else -1.0
                hi = max(default, default + 1.0) if default else 1.0
                self.state_.set_range(name, from_value=lo, to_value=hi, step=abs(hi - lo) / 50.0 or 0.01)
                from_var, to_var, step_var = self._range_vars[name]
                r = self.state_.get_range(name)
                from_var.set(str(r.from_value))
                to_var.set(str(r.to_value))
                step_var.set(str(r.step))
        for name, _label, default in OPTICS_FIELDS:
            self.state_.set_manual_field(name, default)

    # ---- field callbacks (main thread only) ----------------------------

    def _on_value_commit(self, name: str) -> None:
        raw = self._value_vars[name].get()
        try:
            value = float(raw)
        except ValueError:
            return
        self.state_.set_manual_field(name, value)

    def _on_slider_move(self, name: str, raw_value: str) -> None:
        if self.mode_var.get() != MODE_MANUAL:
            return
        try:
            value = float(raw_value)
        except ValueError:
            return
        self.state_.set_manual_field(name, value)
        self._value_vars[name].set(f"{value:.3f}")

    def _on_range_commit(self, name: str) -> None:
        from_var, to_var, step_var = self._range_vars[name]
        try:
            from_value = float(from_var.get())
            to_value = float(to_var.get())
            step = float(step_var.get())
        except ValueError:
            return
        self.state_.set_range(name, from_value=from_value, to_value=to_value, step=step)

    def _on_mode_change(self) -> None:
        mode = self.mode_var.get()
        self.state_.mode = mode
        manual_only = mode == MODE_MANUAL
        for name, entry in self._value_entries.items():
            if name in self._range_vars:  # bounceable field
                entry.configure(state="normal" if manual_only else "disabled")
        for name, entries in self._range_entries.items():
            enabled = mode == MODE_BOUNCE
            for e in entries:
                e.configure(state="normal" if enabled else "disabled")
        self._update_motion_kind_menu_state()
        self._on_mode_change_bounce_reset()

    def _update_motion_kind_menu_state(self) -> None:
        enabled = self.mode_var.get() == MODE_MOTION
        self.motion_kind_menu.configure(state="readonly" if enabled else "disabled")

    def _on_mode_change_bounce_reset(self) -> None:
        # Re-instantiate the bounce source on mode entry so its internal
        # direction/value state restarts cleanly from the current ranges.
        if self.sender is not None:
            self.sources[MODE_BOUNCE] = BounceSource(self.state_)
            rate = self._safe_rate()
            self.sources[MODE_ORBIT] = self.sources.get(MODE_ORBIT) or OrbitSource(self.state_, interval=1.0 / rate if rate else 1.0 / 60.0)

    # ---- start/stop -----------------------------------------------------

    def _safe_rate(self) -> float:
        """Main-thread-only helper: reads the Tk rate field directly."""
        try:
            return max(0.1, float(self.rate_var.get()))
        except ValueError:
            return 60.0

    def _on_rate_change(self) -> None:
        """Main-thread trace callback: mirrors the Tk rate field into the
        thread-safe AppState so the sender thread never touches Tk vars."""
        try:
            rate = max(0.1, float(self.rate_var.get()))
        except ValueError:
            return
        self.state_.rate = rate

    def _validate_connection(self) -> tuple[str, dict[str, int], int, float] | None:
        ip = self.ip_var.get().strip()
        if not ip:
            self.error_label.configure(text="IP required")
            return None
        ports: dict[str, int] = {}
        for proto, var in self.port_vars.items():
            try:
                port = int(var.get())
                if not (1 <= port <= 65535):
                    raise ValueError
            except ValueError:
                self.error_label.configure(text=f"Invalid {PROTOCOL_LABELS[proto]} port")
                return None
            ports[proto] = port
        cam_id = 1
        if PROTO_FREED in ports:
            try:
                cam_id = int(self.cam_id_var.get())
                if not (0 <= cam_id <= 255):
                    raise ValueError
            except ValueError:
                self.error_label.configure(text="Invalid FreeD camera ID")
                return None
        rate = self._safe_rate()
        self.error_label.configure(text="")
        return ip, ports, cam_id, rate

    def _on_toggle_start(self) -> None:
        if self.sender is not None:
            self._stop_sender()
        else:
            self._start_sender()

    def _start_sender(self) -> None:
        validated = self._validate_connection()
        if validated is None:
            return
        ip, ports, cam_id, rate = validated
        self.state_.ip, self.state_.rate = ip, rate
        self.state_.ports.update(ports)
        self.state_.freed_camera_id = cam_id
        self.state_.local_ip = self._interface_ips.get(self.interface_var.get(), "")
        self.state_.set_last_error("")

        interval = 1.0 / rate if rate > 0 else 1.0 / 60.0
        self.sources = {
            MODE_MANUAL: ManualSource(self.state_),
            MODE_ORBIT: OrbitSource(self.state_, interval=interval),
            MODE_BOUNCE: BounceSource(self.state_),
            MODE_MOTION: MotionPresetSource(self.state_, interval=interval, kind=self.state_.motion_kind),
        }

        self.sender = start_sender(
            state=self.state_,
            ip=ip,
            targets=ports,
            freed_camera_id=cam_id,
            local_ip=self.state_.local_ip,
            rate_fn=lambda: self.state_.rate,
            source_fn=lambda: self.sources[self.state_.mode],
        )
        self.start_button.configure(text="Stop")
        self.status_var.set(self._transmit_text())
        self._set_status_style(running=True)

    def _ports_text(self) -> str:
        return ", ".join(f"{PROTOCOL_LABELS[p]} :{self.state_.ports[p]}" for p in PROTOCOL_LABELS if p in self.state_.enabled)

    def _stop_sender(self) -> None:
        if self.sender is not None:
            self.sender.stop()
            self.sender = None
        if getattr(self, "_in_main", False):
            self.start_button.configure(text="Start")
            self.status_var.set("Stopped.")
            self.sample_var.set("")
            self._set_status_style(running=False)

    def _on_close(self) -> None:
        self._stop_sender()
        self.destroy()

    # ---- refresh loop (main thread only) --------------------------------

    def _refresh_ui(self) -> None:
        if not getattr(self, "_in_main", False):
            self.after(33, self._refresh_ui)
            return
        sample, seq, tc = self.state_.get_last_sample()
        if sample is not None and self.mode_var.get() != MODE_MANUAL:
            for name in self._value_vars:
                if name in self._range_vars:  # bounceable field only
                    value = getattr(sample, name, None)
                    if value is not None:
                        self._value_vars[name].set(f"{value:.4f}")

        error = self.state_.get_last_error() if self.sender is not None else ""
        self.error_label.configure(text=error)

        if self.sender is not None:
            headline = self._transmit_text()
            self.status_var.set(f"{headline} · {error}" if error else headline)
            self._set_status_style(running=True, error=bool(error))
            if sample is not None and not error:
                self.sample_var.set(
                    f"seq={seq} tc={tc}  X={sample.trans_x:.3f} Y={sample.trans_y:.3f} Z={sample.trans_z:.3f} "
                    f"Pan={sample.pan:.2f} Tilt={sample.tilt:.2f} Roll={sample.roll:.2f}"
                )
        self.after(33, self._refresh_ui)
