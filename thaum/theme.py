"""Оформление в духе Thaumcraft: исследовательский стол из дерева, пергамент, латунь. Светлая и тёмная темы."""
import tkinter.font as tkfont
from tkinter import ttk

import numpy as np
from PIL import Image

THEMES = {
    "Светлая": dict(
        wood=(196, 150, 92), wood_dark=(128, 88, 48), plank=(1.0, 0.07),
        panel="#e7d2a2", panel2="#f3e4be", text="#2e1b08", muted="#5a4222",
        brass="#a8812a", brass_light="#e2c46e", btn="#cfa95e", btn_hover="#d8b56d", btn_press="#b58f45", btn_text="#2e1b08",
        accent="#8a6a1f", accent_hover="#7a5c1a", accent_text="#fff6dc", menu_hover="#e3cb93", menu_hover_text="#2e1b08",
        field="#f8eed2", sel="#ffd966", board_bg="#d9bb86", tile="#f6ecd0", tile_edge="#c8ae78",
    ),
    "Тёмная": dict(
        wood=(70, 47, 30), wood_dark=(34, 22, 13), plank=(1.0, 0.09),
        panel="#3a2a1b", panel2="#4a3524", text="#f0e1b9", muted="#c0a878",
        brass="#c9a24a", brass_light="#ecd27e", btn="#6d4c2b", btn_hover="#7a5734", btn_press="#573b20", btn_text="#f6e8c0",
        accent="#b8913f", accent_hover="#c49d4b", accent_text="#1e1206", menu_hover="#5c4329", menu_hover_text="#fff2cc",
        field="#2b1e13", sel="#c9a24a", board_bg="#2f2216", tile="#4a3623", tile_edge="#7a5c36",
    ),
}
DEFAULT_THEME = "Тёмная"


def wood_tile(base, dark, w=256, h=192, seed=7):
    """Бесшовная текстура досок (горизонтальные доски с волокнами и швами)."""
    rng = np.random.default_rng(seed)
    ph = 48
    out = np.zeros((h, w, 3), np.float32)
    base = np.array(base, np.float32)
    dark = np.array(dark, np.float32)
    for p in range(h // ph):
        shade = rng.uniform(0.90, 1.08)
        n = rng.normal(size=(ph, w)).astype(np.float32)
        acc = np.zeros_like(n)
        for s in range(-22, 23):                      # размываем вдоль волокон (с переносом - бесшовно)
            acc += np.roll(n, s, axis=1)
        acc = (acc - acc.mean()) / (acc.std() + 1e-6)
        yy = np.arange(ph)[:, None]
        rings = np.sin(yy * rng.uniform(0.35, 0.6) + acc * 1.6 + rng.uniform(0, 6))
        grain = 0.55 * acc + 0.45 * rings
        col = base[None, None, :] * shade * (1.0 + 0.085 * grain[..., None])
        # тёмный шов между досками и лёгкая фаска
        col[0:2] = dark * 0.85
        col[2:4] *= 0.92
        col[ph - 2:] *= 0.9
        # торцевой стык
        x = int(rng.integers(20, w - 20))
        col[2:ph - 2, x:x + 1] = dark
        out[p * ph:(p + 1) * ph] = col
    return Image.fromarray(np.clip(out, 0, 255).astype("uint8"))


def pick_font():
    fams = set(tkfont.families())
    for f in ("Palatino Linotype", "Book Antiqua", "Cambria", "Georgia"):
        if f in fams:
            return f
    return "Segoe UI"


def setup_style(root, pal):
    """Настраивает ttk-стили под палитру темы."""
    fam = pick_font()
    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont"):
        try:
            tkfont.nametofont(name).configure(family=fam, size=10)
        except Exception:
            pass
    st = ttk.Style(root)
    st.theme_use("clam")
    st.configure(".", background=pal["panel"], foreground=pal["text"], fieldbackground=pal["field"],
                 bordercolor=pal["brass"], lightcolor=pal["brass_light"], darkcolor=pal["brass"], troughcolor=pal["field"],
                 focuscolor=pal["brass_light"], selectbackground=pal["sel"], selectforeground="#201004")
    st.configure("TFrame", background=pal["panel"])
    st.configure("TLabel", background=pal["panel"], foreground=pal["text"])
    st.configure("Muted.TLabel", background=pal["panel"], foreground=pal["muted"])
    st.configure("TButton", background=pal["btn"], foreground=pal["btn_text"], bordercolor=pal["brass"],
                 lightcolor=pal["brass_light"], darkcolor=pal["brass"], borderwidth=2, focusthickness=0,
                 padding=(10, 4), relief="raised")
    # при наведении кнопка лишь чуть светлеет, цвет текста не меняется - читается всегда
    st.map("TButton", background=[("pressed", pal["btn_press"]), ("active", pal["btn_hover"]), ("disabled", pal["panel"])],
           foreground=[("disabled", pal["muted"]), ("active", pal["btn_text"])], lightcolor=[("pressed", pal["brass"]), ("active", pal["brass_light"])])
    st.configure("Accent.TButton", background=pal["accent"], foreground=pal["accent_text"], font=(fam, 10, "bold"), padding=(14, 4))
    st.map("Accent.TButton", background=[("pressed", pal["accent"]), ("active", pal["accent_hover"]), ("disabled", pal["panel"])],
           foreground=[("disabled", pal["muted"]), ("active", pal["accent_text"])])
    st.configure("TMenubutton", background=pal["btn"], foreground=pal["btn_text"], bordercolor=pal["brass"], arrowcolor=pal["btn_text"],
                 lightcolor=pal["brass_light"], darkcolor=pal["brass"], borderwidth=2, padding=(10, 4), relief="raised", arrowsize=0, width=-1)
    # без отдельной стрелки справа: «▾» уже в подписи, кнопка не шире текста
    st.layout("TMenubutton", [("Menubutton.border", {"sticky": "nswe", "children": [("Menubutton.focus", {"sticky": "nswe", "children": [
        ("Menubutton.padding", {"sticky": "nswe", "children": [("Menubutton.label", {"sticky": ""})]})]})]})])
    st.map("TMenubutton", background=[("pressed", pal["btn_press"]), ("active", pal["btn_hover"])],
           foreground=[("active", pal["btn_text"])])
    for w in ("TCheckbutton", "TRadiobutton"):
        st.configure(w, background=pal["panel"], foreground=pal["text"], indicatorbackground=pal["field"],
                     indicatorforeground=pal["text"], focuscolor=pal["panel"])
        st.map(w, background=[("active", pal["panel"])], foreground=[("active", pal["text"])],
               indicatorbackground=[("active", pal["field"]), ("selected", pal["field"])])
    st.configure("TLabelframe", background=pal["panel"], bordercolor=pal["brass"], lightcolor=pal["brass"],
                 darkcolor=pal["brass"], borderwidth=2, relief="groove")
    st.configure("TLabelframe.Label", background=pal["panel"], foreground=pal["brass_light"] if pal["text"] != "#2e1b08" else "#5a3d0c",
                 font=(fam, 10, "bold"))
    st.configure("TCombobox", fieldbackground=pal["field"], background=pal["btn"], foreground=pal["text"],
                 arrowcolor=pal["btn_text"], bordercolor=pal["brass"], lightcolor=pal["brass_light"], darkcolor=pal["brass"],
                 selectbackground=pal["field"], selectforeground=pal["text"], padding=3)
    st.map("TCombobox", fieldbackground=[("readonly", pal["field"])], foreground=[("readonly", pal["text"])],
           background=[("active", pal["btn_hover"]), ("readonly", pal["btn"])])
    st.configure("TScrollbar", background=pal["btn"], troughcolor=pal["wood_dark_hex"], bordercolor=pal["brass"],
                 arrowcolor=pal["btn_text"], lightcolor=pal["brass_light"], darkcolor=pal["brass"], gripcount=0)
    st.map("TScrollbar", background=[("active", pal["btn_hover"])])
    st.configure("TNotebook", background=pal["panel"], bordercolor=pal["brass"], lightcolor=pal["brass"], darkcolor=pal["brass"])
    st.configure("TNotebook.Tab", background=pal["btn_press"], foreground=pal["btn_text"], bordercolor=pal["brass"],
                 lightcolor=pal["brass"], padding=(16, 6), font=(fam, 11, "bold"))
    st.map("TNotebook.Tab", background=[("selected", pal["btn_hover"]), ("active", pal["btn"])],
           padding=[("selected", (16, 8)), ("!selected", (16, 5))], expand=[("selected", (2, 2, 2, 0)), ("!selected", (0, 0, 0, 0))])
    st.configure("TPanedwindow", background=pal["panel"])
    st.configure("Sash", sashthickness=7, gripcount=0, background=pal["brass"], bordercolor=pal["brass"],
                 lightcolor=pal["brass_light"], darkcolor=pal["brass"])
    root.option_add("*TCombobox*Listbox.background", pal["field"])
    root.option_add("*TCombobox*Listbox.foreground", pal["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", pal["menu_hover"])
    root.option_add("*TCombobox*Listbox.selectForeground", pal["menu_hover_text"])
    root.option_add("*Menu.background", pal["panel2"])
    root.option_add("*Menu.foreground", pal["text"])
    root.option_add("*Menu.activeBackground", pal["menu_hover"])
    root.option_add("*Menu.activeForeground", pal["menu_hover_text"])
    return fam


def palette(name):
    p = dict(THEMES.get(name) or THEMES[DEFAULT_THEME])
    p["wood_dark_hex"] = "#%02x%02x%02x" % tuple(p["wood_dark"])
    return p
