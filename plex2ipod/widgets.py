"""Hand-drawn Tk widgets: rounded cards, buttons and checkboxes.

Tk has no rounded corners, so these are canvases that paint themselves
from the active theme dict.
"""

import tkinter as tk
import tkinter.font as tkfont


class GlassCard(tk.Canvas):
    """A rounded-rectangle card with subtle border glow."""

    def __init__(self, parent, theme, radius=14, pad=16, fit=False, **kw):
        super().__init__(parent, highlightthickness=0, bd=0, **kw)
        self.radius = radius
        self.pad = pad
        self.theme = theme
        self.inner = tk.Frame(self, bg=theme["bg_card"])
        self._window = self.create_window(
            pad, pad, window=self.inner, anchor="nw"
        )
        self.bind("<Configure>", self._on_resize)
        if fit:
            # Size to the content rather than to a height guessed in
            # advance: fonts differ between platforms, and a fixed height
            # that fits Windows cuts off the bottom row elsewhere.
            self.inner.bind("<Configure>", self.fit_to_content, add="+")
            self.after_idle(self.fit_to_content)

    def fit_to_content(self, _event=None):
        """Make the card exactly tall enough for what is inside it."""
        try:
            want = self.inner.winfo_reqheight() + 2 * self.pad
            if int(self.cget("height")) != want:
                self.configure(height=want)
        except tk.TclError:
            pass

    def _on_resize(self, event):
        w, h = event.width, event.height
        self.delete("bg")
        r = self.radius
        t = self.theme
        # outer glow
        self._rounded_rect(1, 1, w - 1, h - 1, r, t["glass_border"], "bg")
        # inner fill
        self._rounded_rect(2, 2, w - 2, h - 2, r - 1, t["bg_card"], "bg")
        self.tag_lower("bg")
        self.itemconfigure(
            self._window,
            width=w - self.pad * 2,
            height=h - self.pad * 2,
        )

    def _rounded_rect(self, x1, y1, x2, y2, r, fill, tag):
        self.create_arc(x1, y1, x1 + 2 * r, y1 + 2 * r,
                        start=90, extent=90, fill=fill, outline=fill, tags=tag)
        self.create_arc(x2 - 2 * r, y1, x2, y1 + 2 * r,
                        start=0, extent=90, fill=fill, outline=fill, tags=tag)
        self.create_arc(x2 - 2 * r, y2 - 2 * r, x2, y2,
                        start=270, extent=90, fill=fill, outline=fill, tags=tag)
        self.create_arc(x1, y2 - 2 * r, x1 + 2 * r, y2,
                        start=180, extent=90, fill=fill, outline=fill, tags=tag)
        self.create_rectangle(x1 + r, y1, x2 - r, y2,
                              fill=fill, outline=fill, tags=tag)
        self.create_rectangle(x1, y1 + r, x1 + r, y2 - r,
                              fill=fill, outline=fill, tags=tag)
        self.create_rectangle(x2 - r, y1 + r, x2, y2 - r,
                              fill=fill, outline=fill, tags=tag)


# ---------------------------------------------------------------------------
# Custom styled widgets
# ---------------------------------------------------------------------------


class StyledEntry(tk.Entry):
    def __init__(self, parent, theme, **kw):
        super().__init__(
            parent,
            bg=theme["bg_input"],
            fg=theme["fg"],
            insertbackground=theme["accent"],
            relief="flat",
            highlightthickness=1,
            highlightbackground=theme["border"],
            highlightcolor=theme["accent"],
            font=("Segoe UI", 10),
            **kw,
        )


class StyledButton(tk.Canvas):
    """A modern rounded button drawn on canvas."""

    # Horizontal breathing room either side of the label.
    PAD_X = 14
    # Icon-only buttons still need to be clickable.
    MIN_WIDTH = 30

    def __init__(self, parent, text, theme, command=None,
                 bg=None, hover_bg=None, fg=None, width=120, height=28,
                 radius=8, font=("Segoe UI", 10, "bold"), **kw):
        # The canvas is sized to the label rather than to the width the
        # caller asked for. Those widths were measured against Segoe UI on
        # Windows; every other platform substitutes a different family with
        # different metrics, and the text was being clipped by its own
        # canvas. `width` is kept as a floor so icon-only buttons stay
        # square-ish.
        width = max(self._natural_width(text, font), min(width,
                                                         self.MIN_WIDTH))
        super().__init__(parent, width=width, height=height,
                         highlightthickness=0, bd=0,
                         bg=parent.cget("bg") if isinstance(parent, tk.Widget) else theme["bg"],
                         **kw)
        self._width = width
        self._text = text
        self._command = command
        self._bg = bg or theme["accent"]
        self._hover_bg = hover_bg or theme["accent_hover"]
        self._fg = fg or theme["sync_btn_fg"]
        # Disabled colors come from the theme rather than being hardcoded,
        # so a greyed-out button reads correctly in light mode too.
        self._disabled_bg = theme["check_off"]
        self._disabled_fg = theme["fg_dim"]
        self._radius = radius
        self._font = font
        self._disabled = False
        self._draw(self._bg)
        self.bind("<Enter>", lambda e: self._draw(self._hover_bg) if not self._disabled else None)
        self.bind("<Leave>", lambda e: self._draw(self._bg) if not self._disabled else None)
        self.bind("<Button-1>", self._on_click)

    @classmethod
    def _natural_width(cls, text, font):
        """Width needed to show `text` in `font` without clipping."""
        try:
            measured = tkfont.Font(font=font).measure(text)
        except tk.TclError:
            # No Tk yet (or a font Tk cannot resolve) — fall back to a
            # rough per-character estimate rather than failing to build.
            measured = int(len(text) * 7.5)
        return max(measured + 2 * cls.PAD_X, cls.MIN_WIDTH)

    def _draw(self, color):
        self.delete("all")
        w = self.winfo_reqwidth()
        h = self.winfo_reqheight()
        r = self._radius
        # rounded rect
        self.create_arc(0, 0, 2 * r, 2 * r, start=90, extent=90,
                        fill=color, outline=color)
        self.create_arc(w - 2 * r, 0, w, 2 * r, start=0, extent=90,
                        fill=color, outline=color)
        self.create_arc(w - 2 * r, h - 2 * r, w, h, start=270, extent=90,
                        fill=color, outline=color)
        self.create_arc(0, h - 2 * r, 2 * r, h, start=180, extent=90,
                        fill=color, outline=color)
        self.create_rectangle(r, 0, w - r, h, fill=color, outline=color)
        self.create_rectangle(0, r, r, h - r, fill=color, outline=color)
        self.create_rectangle(w - r, r, w, h - r, fill=color, outline=color)
        # text
        fg = self._disabled_fg if self._disabled else self._fg
        self.create_text(w // 2, h // 2, text=self._text,
                         fill=fg, font=self._font)

    def _on_click(self, event):
        if not self._disabled and self._command:
            self._command()

    def set_state(self, enabled):
        self._disabled = not enabled
        self._draw(self._bg if enabled else self._disabled_bg)

    def set_text(self, text):
        """Change the label, resizing the button to fit it."""
        if text == self._text:
            return
        self._text = text
        self._width = max(self._natural_width(text, self._font),
                          self.MIN_WIDTH)
        self.configure(width=self._width)
        self._draw(self._disabled_bg if self._disabled else self._bg)


# Edge of every checkbox, in pixels: the playlist rows and the library
# and Manage trees. Big enough to hit without aiming.
CHECKBOX_SIZE = 24

# The tick and the "partly ticked" dash, as polylines on a 20-unit box.
_CHECK_STROKE = (5, 10, 8.5, 14, 15, 6)
_DASH_STROKE = (5.5, 10, 14.5, 10)


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(round(c) for c in rgb)


def _rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def _segment_distance(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    t = ((px - ax) * dx + (py - ay) * dy) / float(dx * dx + dy * dy)
    t = max(0.0, min(1.0, t))
    return ((px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2) ** 0.5


def _checkbox_image(master, size, fill, bg, stroke=None):
    """A rounded checkbox as a PhotoImage, so a Treeview row can show one.

    Tk images have no alpha blending, so the edges are smoothed here by
    sampling each pixel 4x4 and mixing toward the row background.
    """
    ss = 4
    radius = size / 5.0
    lo, hi = 1.0, size - 1.0
    k = size / 20.0
    width = max(2.0, 2 * k) / 2 + 0.25
    segments = []
    if stroke:
        pts = [v * k for v in stroke]
        segments = [pts[i:i + 4] for i in range(0, len(pts) - 2, 2)]
    fill, bg, white = _rgb(fill), _rgb(bg), (255, 255, 255)
    rows = []
    for y in range(size):
        row = []
        for x in range(size):
            box = mark = 0
            for sy in range(ss):
                for sx in range(ss):
                    px = x + (sx + 0.5) / ss
                    py = y + (sy + 0.5) / ss
                    # distance outside the rounded rectangle
                    cx = min(max(px, lo + radius), hi - radius)
                    cy = min(max(py, lo + radius), hi - radius)
                    if ((px - cx) ** 2 + (py - cy) ** 2 <= radius ** 2
                            and lo <= px <= hi and lo <= py <= hi):
                        box += 1
                        if any(_segment_distance(px, py, *seg) <= width
                               for seg in segments):
                            mark += 1
            n = float(ss * ss)
            color = [b + (f - b) * box / n for b, f in zip(bg, fill)]
            color = [c + (w - c) * mark / n for c, w in zip(color, white)]
            row.append(_hex(color))
        rows.append("{" + " ".join(row) + "}")
    image = tk.PhotoImage(master=master, width=size, height=size)
    image.put(" ".join(rows))
    return image


def checkbox_images(master, theme, size=CHECKBOX_SIZE):
    """{False: empty, True: ticked, "partial": some children ticked}
    checkbox images in the theme's colors, drawn on its card color.

    Keep a reference to the dict: Tk forgets an image whose Python object
    is collected, and the rows using it go blank.
    """
    bg = theme["bg_card"]
    return {
        False: _checkbox_image(master, size, theme["check_off"], bg),
        True: _checkbox_image(master, size, theme["check_on"], bg,
                              _CHECK_STROKE),
        "partial": _checkbox_image(master, size, theme["check_on"], bg,
                                   _DASH_STROKE),
    }


class StyledCheckbutton(tk.Frame):
    """A modern checkbox with colored indicator."""

    def __init__(self, parent, text, variable, theme, **kw):
        super().__init__(parent, bg=theme["bg_card"], **kw)
        self._var = variable
        self._theme = theme
        self._enabled = True

        self._box = tk.Canvas(self, width=CHECKBOX_SIZE,
                              height=CHECKBOX_SIZE, highlightthickness=0,
                              bd=0, bg=theme["bg_card"])
        self._box.pack(side="left", padx=(0, 8))
        self._box.bind("<Button-1>", self._toggle)

        self._label = tk.Label(
            self, text=text, bg=theme["bg_card"], fg=theme["fg"],
            font=("Segoe UI", 10), anchor="w",
        )
        self._label.pack(side="left", fill="x", expand=True)
        self._label.bind("<Button-1>", self._toggle)

        self._var.trace_add("write", lambda *_: self._draw())
        self._draw()

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)

    def _toggle(self, event=None):
        if not self._enabled:
            return
        self._var.set(not self._var.get())

    def set_enabled(self, enabled):
        self._enabled = bool(enabled)
        fg = self._theme["fg"] if self._enabled else self._theme["fg_dim"]
        self._label.configure(fg=fg)
        self._draw()

    def _draw(self):
        self._box.delete("all")
        t = self._theme
        checked = self._var.get()
        if not getattr(self, "_enabled", True):
            fill = t["check_off"]
        else:
            fill = t["check_on"] if checked else t["check_off"]
        # rounded square, inset a pixel so the edge is not clipped
        lo, hi, r = 1, CHECKBOX_SIZE - 1, CHECKBOX_SIZE // 5
        self._box.create_arc(lo, lo, lo + 2 * r, lo + 2 * r, start=90,
                             extent=90, fill=fill, outline=fill)
        self._box.create_arc(hi - 2 * r, lo, hi, lo + 2 * r, start=0,
                             extent=90, fill=fill, outline=fill)
        self._box.create_arc(hi - 2 * r, hi - 2 * r, hi, hi, start=270,
                             extent=90, fill=fill, outline=fill)
        self._box.create_arc(lo, hi - 2 * r, lo + 2 * r, hi, start=180,
                             extent=90, fill=fill, outline=fill)
        self._box.create_rectangle(lo + r, lo, hi - r, hi, fill=fill,
                                   outline=fill)
        self._box.create_rectangle(lo, lo + r, hi, hi - r, fill=fill,
                                   outline=fill)
        if checked:
            k = CHECKBOX_SIZE / 20
            self._box.create_line(*(k * v for v in _CHECK_STROKE),
                                  fill="white", width=max(2, round(2 * k)),
                                  capstyle="round", joinstyle="round")

    def _on_enter(self, event):
        self.configure(bg=self._theme["bg_card_hover"])
        self._box.configure(bg=self._theme["bg_card_hover"])
        self._label.configure(bg=self._theme["bg_card_hover"])

    def _on_leave(self, event):
        self.configure(bg=self._theme["bg_card"])
        self._box.configure(bg=self._theme["bg_card"])
        self._label.configure(bg=self._theme["bg_card"])

    def update_theme(self, theme):
        self._theme = theme
        self.configure(bg=theme["bg_card"])
        self._box.configure(bg=theme["bg_card"])
        self._label.configure(bg=theme["bg_card"], fg=theme["fg"])
        self._draw()


class CapacityBar(tk.Canvas):
    """A stacked bar showing how full the iPod is now and after a sync.

    Segments, left to right: what stays on the device, what the sync will
    remove (on the device now, gone after), what it will add, and free
    space. When the additions do not fit, the part that would not fit is
    drawn in the error color so the overflow is visible at a glance rather
    than only being reported at sync time.
    """

    HEIGHT = 14

    def __init__(self, parent, theme, **kw):
        super().__init__(parent, height=self.HEIGHT, highlightthickness=0,
                         bd=0, bg=theme["bg"], **kw)
        self.theme = theme
        self._total = 0
        self._used = 0
        self._selected = 0
        self._removing = 0
        self.bind("<Configure>", lambda _e: self._draw())

    def set_values(self, total, used, selected, removing=0):
        """Bytes. used is what the device holds now, selected what a sync
        adds, removing what it deletes (part of used). total of 0 means
        'no iPod'."""
        self._total = max(int(total or 0), 0)
        self._used = max(int(used or 0), 0)
        self._selected = max(int(selected or 0), 0)
        self._removing = min(max(int(removing or 0), 0), self._used)
        self._draw()

    @property
    def overflow(self):
        """Bytes by which the device would be over-full after the sync."""
        if not self._total:
            return 0
        return max(self._used - self._removing + self._selected
                   - self._total, 0)

    def update_theme(self, theme):
        self.theme = theme
        self.configure(bg=theme["bg"])
        self._draw()

    def _draw(self):
        self.delete("all")
        t = self.theme
        width = self.winfo_width()
        height = self.HEIGHT
        radius = height // 2
        if width <= 2 * radius:
            return

        self._pill(0, 0, width, height, radius, t["progress_bg"])
        if not self._total:
            return

        # Everything is scaled against the larger of the device size and
        # what is drawn, so an overflowing selection still fits on screen
        # and the overflow reads as a proportion. Removals are drawn as
        # well as additions, since both are on screen at once.
        scale_max = max(self._total, self._used + self._selected)
        stays = self._used - self._removing
        fits = max(min(self._selected, self._total - stays), 0)

        def px(amount):
            return int(width * amount / scale_max)

        x = 0
        for segment_w, color in (
            (px(stays), t["cap_used"]),
            (px(self._removing), t["cap_remove"]),
            (px(fits), t["cap_add"]),
            (px(self._selected - fits), t["error"]),
        ):
            if segment_w <= 0:
                continue
            self._pill(x, 0, min(x + segment_w, width), height, radius, color)
            x += segment_w

    def _pill(self, x1, y1, x2, y2, r, fill):
        if x2 - x1 < 2 * r:
            r = max((x2 - x1) // 2, 1)
        self.create_arc(x1, y1, x1 + 2 * r, y2, start=90, extent=180,
                        fill=fill, outline=fill)
        self.create_arc(x2 - 2 * r, y1, x2, y2, start=270, extent=180,
                        fill=fill, outline=fill)
        self.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline=fill)
