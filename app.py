"""AutoThaum — шаблоны исследований Thaumcraft 4 по скриншотам.

Перетащите скриншот(ы) стола исследований в окно (или Ctrl+V / «Открыть»).
Программа распознаёт поле и запасы аспектов и рисует готовые схемы цепочек.
"""
import json
import os
import sys
import threading
import time
import traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from PIL import Image, ImageTk, ImageGrab

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from thaum import aspects as A, layout as L, recognize as R, solve as S, render as RN, theme as TH, guide as G  # noqa: E402

try:
    from tkinterdnd2 import TkinterDnD, DND_FILES
    BaseTk = TkinterDnD.Tk
    HAVE_DND = True
except Exception:
    BaseTk = tk.Tk
    HAVE_DND = False

def history_dir():
    """Папка истории рядом с программой (если нельзя писать - в профиле пользователя)."""
    base = os.path.dirname(sys.executable) if getattr(sys, "frozen", False) else os.path.dirname(os.path.abspath(__file__))
    for root in (base, os.path.join(os.environ.get("APPDATA", base), "AutoThaum")):
        d = os.path.join(root, "history")
        try:
            os.makedirs(d, exist_ok=True)
            test = os.path.join(d, ".w")
            open(test, "w").close()
            os.remove(test)
            return d
        except Exception:
            continue
    return None


def settings_path():
    d = history_dir()
    return os.path.join(os.path.dirname(d), "settings.json") if d else None


APP_VERSION = "1.4.2"


class _Choice:
    """Вместо выпадающего списка: current() / current(i) / get(), как у ttk.Combobox."""
    def __init__(self, values):
        self.values, self.i = list(values), 0

    def current(self, i=None):
        if i is None:
            return self.i
        self.i = i

    def get(self):
        return self.values[self.i]
RELEASES_API = "https://api.github.com/repos/ismn3505/AutoThaum/releases/latest"


def _ver(s):
    return tuple(int(x) for x in "".join(c for c in s if c.isdigit() or c == ".").split(".") if x)


def load_settings():
    p = settings_path()
    try:
        return json.load(open(p, encoding="utf-8")) if p and os.path.exists(p) else {}
    except Exception:
        return {}


def save_settings(s):
    p = settings_path()
    if p:
        try:
            json.dump(s, open(p, "w", encoding="utf-8"), ensure_ascii=False)
        except Exception:
            pass


MODES = ["Обычные правила", "Одинаковые рядом соединяются"]


def copy_image_to_clipboard(img):
    """Кладёт картинку в буфер обмена Windows (CF_DIB)."""
    import io
    import ctypes
    out = io.BytesIO()
    img.convert("RGB").save(out, "BMP")
    data = out.getvalue()[14:]
    k32, u32 = ctypes.windll.kernel32, ctypes.windll.user32
    k32.GlobalAlloc.restype = ctypes.c_void_p
    k32.GlobalLock.restype = ctypes.c_void_p
    k32.GlobalLock.argtypes = [ctypes.c_void_p]
    k32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    u32.SetClipboardData.argtypes = [ctypes.c_uint, ctypes.c_void_p]
    u32.OpenClipboard(None)
    u32.EmptyClipboard()
    h = k32.GlobalAlloc(0x0002, len(data))
    p = k32.GlobalLock(h)
    ctypes.memmove(p, data, len(data))
    k32.GlobalUnlock(h)
    u32.SetClipboardData(8, h)
    u32.CloseClipboard()


class App(BaseTk):
    def __init__(self):
        super().__init__()
        self.title("AutoThaum — шаблоны исследований Thaumcraft 4")
        self.geometry("1420x860")
        self.minsize(1000, 600)
        self.tpl = None
        self.digits = None
        self.sprites = None
        self.shots = []            # [(имя, Analysis)]
        self.cells = {}            # (q,r) -> {'exists':bool, 'aspect':str|None}
        self.radius = 0
        self._recognized = None    # снимок распознанного поля для «Сбросить»
        self.inv = {}              # аспект -> int | None
        self.solutions = []
        self.result_imgs = []
        self._preview = None
        self._busy = False
        self._searching = False
        self._last = None
        try:
            self._icon = tk.PhotoImage(file=next((q for q in (os.path.join(os.path.dirname(sys.executable if getattr(sys, "frozen", False) else __file__), "icon.png"), os.path.join(R.data_dir(), "app.png")) if os.path.exists(q))))
            self.iconphoto(True, self._icon)
        except Exception:
            pass
        self.settings = load_settings()
        self.inv = {a: (None if v is None else int(v)) for a, v in self.settings.get("stock", {}).items() if a in A.ALL}
        self._edited = set(self.settings.get("stock_edited", []))
        # неоткрытые аспекты: в схемы не ставятся; новые аспекты аддонов по умолчанию считаются неоткрытыми
        self.locked = set(self.settings.get("locked", sorted(A.DEFAULT_LOCKED))) & set(A.ALL)
        self.only_stock = bool(self.settings.get("only_stock", False))
        self._undo, self._snap, self._in_stroke, self._stroke_pushed = [], (0, {}), False, False
        self.theme_name = self.settings.get("theme", TH.DEFAULT_THEME)
        if self.theme_name not in TH.THEMES:
            self.theme_name = TH.DEFAULT_THEME
        self.pc = TH.palette(self.theme_name)
        self.font_family = TH.setup_style(self, self.pc)
        self.configure(bg=self.pc["panel"])
        self._make_tile()
        self._build_ui()
        self._apply_canvas_colors()
        if self.settings.get("check_updates", True) and "--no-update" not in sys.argv:
            threading.Thread(target=self._check_update, daemon=True).start()
        self.bind("<Control-KeyPress>", self._ctrl_key)
        self.bind("<Alt-KeyPress>", self._alt_key)
        self._chosen = None              # (номер варианта, {аспект: сколько списано}) - выбранная схема
        if HAVE_DND:
            self.drop_target_register(DND_FILES)
            self.dnd_bind("<<Drop>>", self._on_drop)
        threading.Thread(target=self._load_resources, daemon=True).start()
        if "--load" in sys.argv:          # для проверки: загрузить файлы и сразу решить
            files = sys.argv[sys.argv.index("--load") + 1:]
            self.after(2500, lambda: self.add_files(files))
            self.after(9000, self.find)

    # ------------------------------------------------------------------ UI
    def _build_ui(self):
        self.header = tk.Canvas(self, height=52, highlightthickness=0, bd=0)
        self.header.pack(fill="x")
        mk = lambda text, cmd, **kw: ttk.Button(self.header, text=text, command=cmd, **kw)
        self.go = mk("Найти шаблоны", self.find, style="Accent.TButton")
        self.go.configure(state="disabled")
        self.mode = _Choice(MODES)                       # правила: выбираются в меню
        self.theme_box = tk.StringVar(value=self.theme_name)
        self._mode_var = tk.IntVar(value=0)
        menu_btn = ttk.Menubutton(self.header, text="Меню ▾", style="TMenubutton")
        self.main_menu = m = tk.Menu(menu_btn, tearoff=0)
        m.add_command(label="Открыть скриншоты…", accelerator="Ctrl+O", command=self.open_files)
        m.add_command(label="Вставить скриншот", accelerator="Ctrl+V", command=self.paste)
        m.add_command(label="Очистить всё", accelerator="Ctrl+L", command=self.clear)
        m.add_separator()
        m.add_command(label="История", accelerator="Ctrl+H", command=self.open_history)
        m.add_command(label="Как получить аспекты", accelerator="F2", command=self.open_guide)
        m.add_command(label="Справка", accelerator="F1", command=self.open_help)
        m.add_separator()
        rules = tk.Menu(m, tearoff=0)
        for i, name in enumerate(MODES):
            rules.add_radiobutton(label=name, variable=self._mode_var, value=i, command=lambda i=i: self._set_mode(i))
        m.add_cascade(label="Правила соединения (Ctrl+P)", menu=rules)
        themes = tk.Menu(m, tearoff=0)
        for name in TH.THEMES:
            themes.add_radiobutton(label=name, variable=self.theme_box, value=name, command=lambda n=name: self.set_theme(n))
        m.add_cascade(label="Тема (Ctrl+T)", menu=themes)
        self._menus = [m, rules, themes]
        menu_btn["menu"] = m
        # элементы шапки: только самое нужное, остальное в «Меню»
        self._hdr = [("w", mk("Открыть скриншот…", self.open_files)), ("w", mk("Вставить", self.paste)),
                     ("w", self.go), ("w", menu_btn)]
        self._hdr_ids = []
        for kind, obj in self._hdr:
            if kind == "w":
                self._hdr_ids.append(self.header.create_window(0, 0, anchor="nw", window=obj, tags="hdr"))
            else:
                self._hdr_ids.append(self.header.create_text(0, 0, anchor="nw", text=obj, tags="hdr",
                                                             font=(self.font_family, 10, "bold")))
        self.header.bind("<Configure>", self._layout_header)
        self.status = tk.StringVar(value="Загрузка ресурсов…")
        ttk.Label(self, textvariable=self.status, style="Muted.TLabel", padding=(10, 3)).pack(fill="x")

        pw = ttk.PanedWindow(self, orient="horizontal")
        pw.pack(fill="both", expand=True, padx=6, pady=6)
        left = ttk.LabelFrame(pw, text="Редактор поля: выберите аспект в палитре и кликайте/ведите по клеткам")
        pw.add(left, weight=5)
        bar = ttk.Frame(left)
        bar.pack(fill="x", padx=4, pady=(4, 0))
        ttk.Label(bar, text="Радиус:").pack(side="left")
        ttk.Button(bar, text="−", width=3, command=lambda: self._change_radius(-1)).pack(side="left", padx=(2, 0))
        self.rad_var = tk.StringVar(value="–")
        ttk.Label(bar, textvariable=self.rad_var, width=3, anchor="center").pack(side="left")
        ttk.Button(bar, text="+", width=3, command=lambda: self._change_radius(1)).pack(side="left", padx=(0, 10))
        ttk.Button(bar, text="↶ Отменить", command=self.undo).pack(side="left", padx=2)
        fb = ttk.Menubutton(bar, text="Поле ▾")
        fm = tk.Menu(fb, tearoff=0)
        fm.add_command(label="Стандартное поле", accelerator="Ctrl+N", command=self._standard)
        fm.add_command(label="Убрать все аспекты", accelerator="Ctrl+E", command=self._clear_aspects)
        fm.add_command(label="Вернуть распознанное", accelerator="Ctrl+R", command=self._reset_recognized)
        fm.add_command(label="Отменить", accelerator="Ctrl+Z", command=self.undo)
        fm.add_separator()
        fm.add_command(label="Радиус больше", accelerator="Ctrl++", command=lambda: self._change_radius(1))
        fm.add_command(label="Радиус меньше", accelerator="Ctrl+−", command=lambda: self._change_radius(-1))
        fb["menu"] = fm
        fb.pack(side="left", padx=2)
        sb = ttk.Menubutton(bar, text="Запасы и аспекты ▾")
        sm = tk.Menu(sb, tearoff=0)
        sm.add_command(label="Количество выбранного аспекта…", accelerator="Ctrl+K", command=self.edit_count)
        sm.add_command(label="Сбросить все количества", accelerator="Ctrl+Shift+K", command=self.reset_counts)
        sm.add_separator()
        self.only_var = tk.BooleanVar(value=self.only_stock)
        sm.add_checkbutton(label="Не ставить аспекты, которых 0", accelerator="Ctrl+B", variable=self.only_var, command=self._only_changed)
        sm.add_separator()
        self.group_vars = {}
        for g, names in A.ADDON_GROUPS.items():
            v = tk.BooleanVar(value=not (set(names) & self.locked))
            self.group_vars[g] = v
            sm.add_checkbutton(label=f"Аспекты {g}: {', '.join(names)}", variable=v, command=lambda g=g: self._group_changed(g))
        sm.add_separator()
        sm.add_command(label="Правый клик по аспекту в палитре - отметить неоткрытым", state="disabled")
        sb["menu"] = sm
        sb.pack(side="left", padx=2)
        self._menus += [fm, sm]
        self._color_menus()
        self.board = tk.Canvas(left, width=420, height=300, highlightthickness=0)
        self.board.pack(fill="both", expand=True, padx=4, pady=(4, 0))
        self.hint_var = tk.StringVar(value="Перетащите сюда скриншот стола исследований (можно несколько: страницы списка аспектов)")
        ttk.Label(left, textvariable=self.hint_var, style="Muted.TLabel").pack(fill="x", padx=6)
        self.pal = tk.Canvas(left, height=100, highlightthickness=0)
        self.pal.pack(fill="x", padx=4, pady=4)
        self.tool = "hand"          # hand | erase | hole | <имя аспекта>
        self._drag = None           # {'aspect':..., 'src': клетка|None}
        self._ghost = None
        self._ghost_img = None
        self.board.bind("<ButtonPress-1>", self._board_press)
        self.board.bind("<B1-Motion>", self._board_motion)
        self.board.bind("<ButtonRelease-1>", self._board_release)
        self.board.bind("<Button-3>", self._board_erase)
        self.pal.bind("<ButtonPress-1>", self._pal_press)
        self.pal.bind("<B1-Motion>", self._pal_motion)
        self.pal.bind("<ButtonRelease-1>", self._pal_release)
        self.pal.bind("<Motion>", self._pal_hover)
        self.pal.bind("<Double-Button-1>", self._pal_count)
        self.pal.bind("<Button-3>", self._pal_lock)
        self.pal.bind("<Configure>", self._pal_resized)
        self.bind("<Escape>", lambda e: self._select_tool("hand"))
        self.bind("<F1>", lambda e: self.open_help())
        self.bind("<F2>", lambda e: self.open_guide())
        self.bind("<Return>", lambda e: self._hotkey(self.find))
        self.bind("<KP_Enter>", lambda e: self._hotkey(self.find))
        self.bind("<F5>", lambda e: self._hotkey(self.find))
        self.board.bind("<Configure>", lambda e: self._show_board())

        res = ttk.LabelFrame(pw, text="Готовые шаблоны (двойной клик — во весь размер)")
        pw.add(res, weight=3)
        self.canvas = tk.Canvas(res, height=240, highlightthickness=0)
        vs_ = ttk.Scrollbar(res, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=vs_.set)
        vs_.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 * (e.delta // 120), "units"))
        self.inner = ttk.Frame(self.canvas)
        self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self._res_job = None
        self._res_h = 0
        self.canvas.bind("<Configure>", self._results_resized)
        self.canvas.bind("<Configure>", lambda e: (self._paint_bg(self.canvas), self._results_resized(e)))


    # ---------------------------------------------------------------- тема
    def _make_tile(self):
        seed = 7 if self.theme_name == "Тёмная" else 11
        self._tile_pil = TH.wood_tile(self.pc["wood"], self.pc["wood_dark"], seed=seed)
        self._tile = ImageTk.PhotoImage(self._tile_pil)

    def _paint_bg(self, cv):
        """Текстура досок на фоне холста."""
        cv.delete("bgtile")
        tw, th = self._tile_pil.size
        W, H = max(cv.winfo_width(), 1), max(cv.winfo_height(), 1)
        for x in range(0, W, tw):
            for y in range(0, H, th):
                cv.create_image(x, y, image=self._tile, anchor="nw", tags="bgtile")
        cv.tag_lower("bgtile")

    def _apply_canvas_colors(self):
        for cv in (self.header, self.board, self.pal, self.canvas):
            cv.configure(bg=self.pc["wood_dark_hex"])

    def _layout_header(self, ev=None):
        W = max(self.header.winfo_width(), 300)
        x, y, rowh = 10, 8, 0
        for (kind, obj), iid in zip(self._hdr, self._hdr_ids):
            if kind == "w":
                w, h = obj.winfo_reqwidth(), obj.winfo_reqheight()
            else:
                bb = self.header.bbox(iid)
                w, h = (bb[2] - bb[0], bb[3] - bb[1]) if bb else (60, 18)
            if x + w > W - 8 and x > 10:           # не влезает - переносим на новую строку
                x, y = 10, y + rowh + 6
                rowh = 0
            off = 0 if kind == "w" else (34 - h) // 2
            self.header.coords(iid, x, y + off)
            x += w + 8
            rowh = max(rowh, 34 if kind == "t" else h)
        need = y + max(rowh, 30) + 8
        if abs(int(self.header.cget("height")) - need) > 1:
            self.header.configure(height=need)
        self._paint_bg(self.header)
        self.header.tag_raise("hdr")

    def set_theme(self, name):
        if name not in TH.THEMES or name == self.theme_name:
            return
        self.theme_name = name
        self.pc = TH.palette(name)
        TH.setup_style(self, self.pc)
        self.theme_box.set(name)
        self._color_menus()
        self.configure(bg=self.pc["panel"])
        self._make_tile()
        self._apply_canvas_colors()
        if self.sprites is not None:
            self.sprites.dark = (name == "Тёмная")
        self._pal_imgs = {}
        self.settings["theme"] = name
        if getattr(self, "_guide_win", None) and self._guide_win.winfo_exists():
            self._guide_win.destroy()                # перерисовать в новых цветах
            self.after(50, self.open_guide)
        save_settings(self.settings)
        self._layout_header()
        self._show_board()
        if hasattr(self, "pal_items"):
            self._draw_palette()
        self._paint_bg(self.canvas)
        self.canvas.tag_lower("bgtile")
        if getattr(self, "_last", None) and self.result_imgs:
            sols, ex, note = self._last
            self.result_imgs = [RN.render(s, ex, self.sprites, sc=1.8, title=f"Вариант {i + 1} · {s.cost} клеток", subtitle=note) for i, s in enumerate(sols)]
        self._res_h = 0
        self._layout_results()

    # ------------------------------------------------------------- ресурсы
    def _load_resources(self):
        try:
            self.tpl = R.Templates()
            self.digits = R.Digits()
            self.sprites = RN.Sprites(self.tpl)
            self.after(0, self._build_palette)
            self.after(0, lambda: self.status.set("Готово. Перетащите скриншот в окно."
                                                  + ("" if HAVE_DND else " (перетаскивание недоступно — используйте «Открыть»)")))
        except Exception:
            traceback.print_exc()
            self.after(0, lambda: self.status.set("Ошибка загрузки иконок: папка data повреждена?"))

    # --------------------------------------------------------------- ввод
    def _on_drop(self, event):
        self.add_files([p for p in self.tk.splitlist(event.data)])

    def open_files(self):
        fs = filedialog.askopenfilenames(title="Скриншоты", filetypes=[("Изображения", "*.png *.jpg *.jpeg *.bmp"), ("Все", "*.*")])
        if fs:
            self.add_files(list(fs))

    def paste(self):
        try:
            im = ImageGrab.grabclipboard()
        except Exception:
            im = None
        if isinstance(im, Image.Image):
            self._analyze_async([("из буфера", im)])
        elif isinstance(im, list):
            self.add_files(im)
        else:
            self.status.set("В буфере обмена нет изображения.")

    def add_files(self, paths):
        items = []
        for p in paths:
            try:
                items.append((os.path.basename(p), Image.open(p).convert("RGB")))
            except Exception:
                self.status.set(f"Не удалось открыть: {p}")
        if items:
            self._analyze_async(items)

    def _hotkey(self, fn):
        if str(self.go.cget("state")) != "disabled" or fn is not self.find:
            fn()
        return "break"

    def _toggle_mode(self):
        self._set_mode(1 - self.mode.current())

    def _set_mode(self, i):
        self.mode.current(i)
        self._mode_var.set(i)
        self.status.set("Правила: " + self.mode.get())

    def _color_menus(self):
        """Выпадающие меню в цветах темы; пункт под мышью - тёмный текст на латуни, читается в обеих темах."""
        for m in getattr(self, "_menus", []):
            m.configure(bg=self.pc["panel2"], fg=self.pc["text"], activebackground=self.pc["menu_hover"],
                        activeforeground=self.pc["menu_hover_text"], selectcolor=self.pc["text"],
                        disabledforeground=self.pc["muted"], bd=1, relief="solid", font=(self.font_family, 10))

    def _toggle_theme(self):
        names = list(TH.THEMES)
        nxt = names[(names.index(self.theme_name) + 1) % len(names)]
        self.theme_box.set(nxt)
        self.set_theme(nxt)

    def _alt_key(self, ev):
        if 49 <= ev.keycode <= 52:                     # Alt+1..4: «Мой выбор»
            self.choose_variant(ev.keycode - 49)
            return "break"
        return None

    def choose_variant(self, n):
        """«Мой выбор»: списать из запасов аспекты, которые надо поставить в этой схеме. Повторно - вернуть."""
        if not self._last or n >= len(self._last[0]):
            return
        prev = self._chosen
        if prev:                                       # сначала вернуть то, что списали за прошлый выбор
            for a, k in prev[1].items():
                if self.inv.get(a) is not None:
                    self.inv[a] += k
            self._chosen = None
        if prev and prev[0] == n:
            self._save_stock()
            self._draw_palette()
            self._update_choice_buttons()
            self.status.set(f"Выбор варианта {n + 1} отменён, аспекты возвращены в запасы.")
            return
        need = {}
        for a, _mode in self._last[0][n].placed.values():
            need[a] = need.get(a, 0) + 1
        spent, unknown, short = {}, [], []
        for a, k in sorted(need.items()):
            have = self.inv.get(a)
            if have is None:
                unknown.append(a)
                continue
            if have < k:
                short.append(f"{a} (нужно {k}, есть {have})")
            spent[a] = min(have, k)
            self.inv[a] = have - spent[a]
        self._chosen = (n, spent)
        self._save_stock()
        self._draw_palette()
        self._update_choice_buttons()
        msg = f"Вариант {n + 1} выбран. Списано: " + (", ".join(f"{a} −{k}" for a, k in spent.items()) or "ничего") + "."
        if unknown:
            msg += " Количество неизвестно, не списано: " + ", ".join(unknown) + "."
        if short:
            msg += " Не хватает: " + ", ".join(short) + "."
        self.status.set(msg + " Нажмите ещё раз, чтобы отменить.")

    def _update_choice_buttons(self):
        for i, b in enumerate(getattr(self, "_choice_btns", [])):
            try:
                b.configure(text="✓ Выбрано, отменить" if self._chosen and self._chosen[0] == i else "Мой выбор")
            except tk.TclError:
                pass

    def _result_action(self, n, save):
        if n < len(self.result_imgs):
            (self.save(self.result_imgs[n], n) if save else self.copy(self.result_imgs[n]))

    # физические клавиши Windows (keycode): работают в любой раскладке, в том числе в русской
    KEYS = {79: "open", 86: "paste", 76: "clear", 80: "mode", 72: "history", 84: "theme", 78: "standard",
            69: "empty", 82: "reset", 75: "count", 189: "less", 109: "less", 187: "more", 107: "more",
            90: "undo", 66: "only"}

    def _ctrl_key(self, ev):
        """Ctrl+клавиша для всех кнопок окна."""
        shift = bool(ev.state & 0x1)
        if 49 <= ev.keycode <= 52:                     # Ctrl+1..4 копировать вариант, Ctrl+Shift+1..4 сохранить
            self._result_action(ev.keycode - 49, shift)
            return "break"
        act = self.KEYS.get(ev.keycode)
        if not act:
            return None
        {"open": self.open_files, "paste": self.paste, "clear": self.clear, "mode": self._toggle_mode,
         "history": self.open_history, "theme": self._toggle_theme, "standard": self._standard,
         "empty": self._clear_aspects, "reset": self._reset_recognized,
         "count": self.reset_counts if shift else self.edit_count,
         "less": lambda: self._change_radius(-1), "more": lambda: self._change_radius(1),
         "undo": self.undo, "only": lambda: (self.only_var.set(not self.only_var.get()), self._only_changed())}[act]()
        return "break"

    def clear(self):
        self.result_imgs, self._last, self._chosen = [], None, None
        self.shots, self.cells, self.solutions = [], {}, []           # запасы остаются: это ваш инвентарь
        self.radius = 0
        self._recognized = None
        self._after_field_change()
        self._fill_inv()
        for w in self.inner.winfo_children():
            w.destroy()
        self.go.configure(state="disabled")
        self.status.set("Очищено.")

    # ------------------------------------------------------------ анализ
    def _analyze_async(self, items):
        if self.tpl is None:
            self.status.set("Ресурсы ещё загружаются…")
            return
        if self._busy:
            return
        self._busy = True
        self.status.set("Распознаю скриншот…")

        def work():
            out, err = [], None
            for name, im in items:
                try:
                    out.append((name, R.analyze(im, self.tpl, self.digits)))
                except Exception as e:
                    err = f"{name}: {e}"
                    traceback.print_exc()
            self.after(0, lambda: self._analyzed(out, err))

        threading.Thread(target=work, daemon=True).start()

    def _analyzed(self, out, err):
        self._busy = False
        if err:
            self.status.set("Ошибка распознавания — " + err)
        for name, an in out:
            self.shots.append((name, an))
            if any(v["icon"] for v in an.cells.values()):
                self.cells = {k: {"exists": v["exists"], "aspect": v["aspect"] if v["icon"] else None}
                              for k, v in an.cells.items() if v["exists"] or max(abs(k[0]), abs(k[1]), abs(k[0] + k[1])) <= an.radius}
                self.radius = an.radius
                self._recognized = ({k: dict(v) for k, v in self.cells.items()}, self.radius)
        # запас: свежие скриншоты важнее
        merged = R.merge_inventory([a for _, a in reversed(self.shots)])
        old = dict(self.inv)
        for k, v in merged.items():
            if v is None and old.get(k) is not None:
                continue                      # число не прочиталось: оставляем известное
            self.inv[k] = v
            self._edited.discard(k)          # свежий скриншот важнее ручной правки
        self._save_stock()
        seen = set(merged) | {v["aspect"] for v in self.cells.values() if v["aspect"]}
        opened = sorted(self.locked & seen)
        if opened:                           # аспект есть на скриншоте - значит, он у вас открыт
            self.locked -= set(opened)
            self._save_flags()
        self._after_field_change()
        self._fill_inv()
        if self.cells:
            n = sum(1 for v in self.cells.values() if v["aspect"])
            self.status.set(f"Скриншотов: {len(self.shots)}. На поле стоят аспектов: {n}. "
                            f"Дыр: {sum(1 for v in self.cells.values() if not v['exists'])}. Проверьте поле и нажмите «Найти шаблоны»."
                            + (" Теперь считаются открытыми: " + ", ".join(opened) + "." if opened else ""))
        else:
            self.status.set("Поле исследования не найдено на скриншоте.")

    def _user_edited(self, k):
        return k in self._edited

    def _save_stock(self):
        self.settings["stock"] = dict(self.inv)
        self.settings["stock_edited"] = sorted(self._edited)
        save_settings(self.settings)

    def _pal_count(self, ev):
        """Двойной клик по аспекту в палитре: ввести, сколько его в запасе."""
        key = self._pal_at(ev)
        if key not in A.ALL:
            return
        self.edit_count(key)

    def edit_count(self, key=None):
        key = key or (self.tool if self.tool in A.ALL else None)
        if not key:
            self.status.set("Выберите аспект в палитре, затем задайте его количество.")
            return
        cur = self.inv.get(key)
        s = simpledialog.askstring("Количество аспекта", f"Сколько у вас {key}?\n"
                                   "Чем больше, тем охотнее программа ставит его в схемы (длина схем от этого не меняется).\n"
                                   "Пусто - количество неизвестно.", initialvalue="" if cur is None else str(cur), parent=self)
        if s is None:
            return
        s = s.strip()
        if s and not s.isdigit():
            messagebox.showwarning("AutoThaum", "Нужно целое число, например 150.")
            return
        if s:
            self.inv[key] = int(s)
        else:
            self.inv.pop(key, None)
        self._edited.add(key)
        self._save_stock()
        self._draw_palette()
        self.status.set(f"{key}: {s or 'количество неизвестно'}. " + self._stock_note())

    def reset_counts(self):
        if not self.inv:
            self.status.set("Количества аспектов и так не заданы.")
            return
        if not messagebox.askyesno("AutoThaum", "Забыть количество всех аспектов? Схемы будут подбираться без учёта запасов."):
            return
        self.inv, self._edited = {}, set()
        self._save_stock()
        self._draw_palette()
        self.status.set("Количества аспектов сброшены.")

    def _check_update(self):
        """При запуске: есть ли на GitHub версия новее. В запрос уходит только адрес страницы релизов."""
        try:
            import urllib.request
            req = urllib.request.Request(RELEASES_API, headers={"User-Agent": "AutoThaum", "Accept": "application/vnd.github+json"})
            with urllib.request.urlopen(req, timeout=8) as r:
                data = json.loads(r.read().decode("utf-8"))
            tag, url = data.get("tag_name", ""), data.get("html_url", "")
            if url.startswith("https://github.com/ismn3505/AutoThaum/") and _ver(tag) > _ver(APP_VERSION) \
                    and self.settings.get("skip_version") != tag:
                self.after(1500, lambda: self._offer_update(tag, url))
        except Exception:
            pass                                   # нет интернета - просто работаем дальше

    def _offer_update(self, tag, url):
        if messagebox.askyesno("AutoThaum", f"Вышла новая версия AutoThaum {tag.lstrip('v')} (у вас {APP_VERSION}).\n"
                               "Открыть страницу загрузки в браузере?\n\n«Нет» - больше не напоминать об этой версии."):
            import webbrowser
            webbrowser.open(url)
        else:
            self.settings["skip_version"] = tag
            save_settings(self.settings)

    def _save_flags(self):
        self._sync_groups()
        self.settings["locked"] = sorted(self.locked)
        self.settings["only_stock"] = self.only_stock
        save_settings(self.settings)

    def _pal_lock(self, ev):
        """Правый клик по аспекту в палитре: отметить неоткрытым (в схемы не ставится) или снова открытым."""
        key = self._pal_at(ev)
        if key not in A.ALL:
            return
        if key in self.locked:
            self.locked.discard(key)
            self.status.set(f"{key} снова открыт: программа может ставить его в схемы.")
        else:
            self.locked.add(key)
            self.status.set(f"{key} отмечен неоткрытым: программа не будет ставить его в схемы. Правый клик ещё раз - вернуть.")
        self._save_flags()
        self._draw_palette()

    def _group_changed(self, g):
        """Переключатель группы аспектов аддона: включить все её аспекты или выключить (считать неоткрытыми)."""
        names = A.ADDON_GROUPS[g]
        if self.group_vars[g].get():
            self.locked -= set(names)
            self.status.set(f"Аспекты {g} включены: {', '.join(names)}. Программа может ставить их в схемы.")
        else:
            self.locked |= set(names)
            self.status.set(f"Аспекты {g} выключены: в схемы не ставятся. Включите, если они есть в вашей сборке.")
        self._save_flags()
        self._draw_palette()

    def _sync_groups(self):
        for g, names in A.ADDON_GROUPS.items():
            if g in getattr(self, "group_vars", {}):
                self.group_vars[g].set(not (set(names) & self.locked))

    def _only_changed(self):
        self.only_stock = bool(self.only_var.get())
        self._save_flags()
        self.status.set("Аспекты, которых у вас 0, в схемы не ставятся. Схемы могут стать длиннее." if self.only_stock
                        else "Аспекты, которых у вас 0, снова можно ставить (они идут последними).")

    def _avoid(self):
        """Аспекты, которые нельзя ставить в схемы: неоткрытые и, если включено, те, которых 0."""
        av = set(self.locked)
        if self.only_stock:
            av |= {a for a, v in self.inv.items() if v == 0}
        return av

    def _stock_note(self):
        n = sum(1 for v in self.inv.values() if v is not None)
        return (f"Запасы учтены ({n} аспектов): из самых коротких схем первыми идут те, где больше аспектов, которых у вас много."
                if n else "Запасы не заданы: двойной клик по аспекту в палитре - ввести количество.")

    # ----------------------------------------------------------- превью
    def _board_cells(self):
        ex = {c for c, v in self.cells.items() if v["exists"]}
        if not self.cells:
            return set(), set()
        ghost = set(L.hex_cells(self.radius)) - ex
        return ex, ghost

    # ---- размер и состав поля
    def _rebuild_cells(self, radius, keep=True):
        new = {}
        for c in L.hex_cells(radius):
            old = self.cells.get(c) if keep else None
            new[c] = dict(old) if old else {"exists": True, "aspect": None}
        self.cells = new
        self.radius = radius

    def _after_field_change(self, record=True):
        snap = (self.radius, {k: (v["exists"], v["aspect"]) for k, v in self.cells.items()})
        if record and snap != self._snap and not (self._in_stroke and self._stroke_pushed):
            self._undo.append(self._snap)          # мазок мышью по полю отменяется целиком
            del self._undo[:-100]
            self._stroke_pushed = self._in_stroke
        self._snap = snap
        self.rad_var.set(str(self.radius) if self.cells else "–")
        n = sum(1 for v in self.cells.values() if v["exists"] and v["aspect"])
        self.go.configure(state="normal" if n >= 2 and not self._searching else "disabled")
        self._show_board()

    def undo(self):
        """Ctrl+Z: вернуть поле, каким оно было до последнего изменения."""
        if not self._undo:
            self.status.set("Отменять нечего.")
            return
        self.radius, cells = self._undo.pop()
        self.cells = {k: {"exists": e, "aspect": a} for k, (e, a) in cells.items()}
        self._after_field_change(record=False)
        self.status.set("Последнее изменение поля отменено." + (f" Можно отменить ещё {len(self._undo)}." if self._undo else ""))

    def _change_radius(self, d):
        r = (self.radius if self.cells else 3) + d
        if not 1 <= r <= 6:
            return
        self._rebuild_cells(r, keep=bool(self.cells))
        self._after_field_change()

    def _standard(self):
        """Стандартное поле: полный шестиугольник без аспектов (радиус сохраняется, по умолчанию 3)."""
        self._rebuild_cells(self.radius or 3, keep=False)
        self._after_field_change()
        self.status.set("Стандартное поле. Выберите аспект в палитре и расставьте его на клетки, лишние гексы уберите инструментом «Дыра».")

    def _clear_aspects(self):
        for v in self.cells.values():
            v["aspect"] = None
        self._after_field_change()

    def _reset_recognized(self):
        if self._recognized:
            cells, rad = self._recognized
            self.cells = {k: dict(v) for k, v in cells.items()}
            self.radius = rad
            self._after_field_change()
        else:
            self.status.set("Распознанного поля пока нет.")

    TILE = 40
    COLS = 18

    def _pal_resized(self, ev):
        """Палитра перестраивается по ширине окна: больше колонок - меньше строк, всё помещается."""
        if not hasattr(self, "pal_items"):
            return
        cols = max(6, (ev.width - 6) // (self.TILE + 2))
        if cols != self.COLS:
            self.COLS = cols
            rows = -(-len(self.pal_items) // cols)
            self.pal.configure(height=rows * (self.TILE + 2) + 6)
            self._draw_palette()

    def _build_palette(self):
        self.pal_items = [("hand", "Рука: перетаскивать аспекты на поле"), ("erase", "Ластик: убрать аспект с клетки"),
                          ("hole", "Дыра: убрать/вернуть клетку")] + [(a, a) for a in A.ALL]
        self._pal_imgs = {}
        self.pal.event_generate("<Configure>")
        self._draw_palette()

    def _draw_palette(self):
        if hasattr(self, "sprites"):
            self.sprites.dark = (self.theme_name == "Тёмная")
        self.pal.delete("all")
        self._paint_bg(self.pal)
        T = self.TILE
        for k, (key, label) in enumerate(self.pal_items):
            x, y = (k % self.COLS) * (T + 2) + 3, (k // self.COLS) * (T + 2) + 3
            sel = key == self.tool
            self.pal.create_rectangle(x - 2, y - 2, x + T, y + T, fill=self.pc["sel"] if sel else self.pc["tile"],
                                      outline=self.pc["brass_light"] if sel else self.pc["tile_edge"], width=2 if sel else 1)
            if key in ("hand", "erase", "hole"):
                self.pal.create_text(x + T / 2 - 1, y + T / 2 - 1, text={"hand": "✋", "erase": "✕", "hole": "⬡"}[key],
                                     font=("Segoe UI Symbol", 13), fill="#201004" if (sel or self.theme_name == "Светлая") else self.pc["text"])
            else:
                if key not in self._pal_imgs:
                    self._pal_imgs[key] = ImageTk.PhotoImage(self.sprites.get(key, T - 4))
                self.pal.create_image(x + T / 2 - 1, y + T / 2 - 1, image=self._pal_imgs[key])
                if key in self.locked:            # неоткрытый: затемнён и перечёркнут
                    self.pal.create_rectangle(x - 1, y - 1, x + T - 1, y + T - 1, fill="#000000", stipple="gray50", outline="")
                    self.pal.create_line(x + 3, y + 3, x + T - 5, y + T - 5, fill="#d04020", width=2)
                if key in self.inv:
                    n = self.inv[key]
                    txt = "?" if n is None else (str(n) if n < 1000 else f"{n // 1000}k")
                    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
                        self.pal.create_text(x + T - 3 + dx, y + T - 2 + dy, text=txt, anchor="se", font=("Segoe UI", 8, "bold"), fill="#000000")
                    self.pal.create_text(x + T - 3, y + T - 2, text=txt, anchor="se", font=("Segoe UI", 8, "bold"),
                                         fill="#ffffff" if n else "#ff9a6a")

    def _pal_at(self, ev):
        T = self.TILE + 2
        col, row = (ev.x - 1) // T, (ev.y - 1) // T
        k = row * self.COLS + col
        if 0 <= col < self.COLS and 0 <= k < len(self.pal_items):
            return self.pal_items[k][0]
        return None

    def _pal_hover(self, ev):
        key = self._pal_at(ev)
        if key:
            tip = dict(self.pal_items)[key]
            if key in A.ALL:
                n = self.inv.get(key, "нет данных") if key in self.inv else "нет данных"
                tip += f"  ·  в запасе: {'не прочитано' if n is None else n}  ·  двойной клик - изменить"
                tip += "  ·  НЕ ОТКРЫТ (правый клик - открыть)" if key in self.locked else "  ·  правый клик - не открыт"
            self.hint_var.set(tip)

    def _select_tool(self, key):
        self.tool = key
        if hasattr(self, "pal_items"):
            self._draw_palette()

    def _pal_press(self, ev):
        key = self._pal_at(ev)
        if not key:
            return
        self._select_tool(key)
        self._drag = {"aspect": key, "src": None} if key in A.ALL else None

    def _pal_motion(self, ev):
        if self._drag:
            self._move_ghost(ev.x_root, ev.y_root, self._drag["aspect"])

    def _pal_release(self, ev):
        if self._drag:
            c = self._cell_at_root(ev.x_root, ev.y_root)
            if c is not None:
                self._set_cell(c, True, self._drag["aspect"])
        self._end_drag()

    # ---- поле
    def _show_board(self):
        ex, ghost = self._board_cells()
        self.board.delete("all")
        self._paint_bg(self.board)
        self._board_off = (0, 0)
        if not ex or self.sprites is None:
            self.board.create_text(self.board.winfo_width() / 2, self.board.winfo_height() / 2,
                                   text="Перетащите сюда скриншот стола исследований\n(можно несколько: страницы списка аспектов)",
                                   justify="center", fill=self.pc["brass_light"] if self.theme_name == "Тёмная" else "#2a1706",
                                   font=(self.font_family, 13, "bold"))
            self._preview = None
            self._board_pos = {}
            return
        fixed = {c: v["aspect"] for c, v in self.cells.items() if v["exists"] and v["aspect"]}
        sol = S.Solution({}, fixed, [], {}, [], 0)
        img = RN.render(sol, ex, self.sprites, sc=2.6, ghost=ghost)
        cw, ch = max(self.board.winfo_width(), 50), max(self.board.winfo_height(), 50)
        k = min(1.0, (ch - 6) / img.height, (cw - 6) / img.width)     # поле подгоняется под размер холста
        pos = dict(img.cellpos)
        if k < 1.0:
            img = img.resize((max(int(img.width * k), 1), max(int(img.height * k), 1)), Image.LANCZOS)
            pos = {c: (x * k, y * k) for c, (x, y) in pos.items()}
        self._board_pos = pos
        ps = list(pos.values())            # вся площадь клетки: от центра до вершины
        step = min((((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5 for i, a in enumerate(ps) for b in ps[:i]), default=L.HEX_R * 4 * k)
        self._hit_r = step * 0.578
        self._board_size = img.size
        self._preview = ImageTk.PhotoImage(img)
        ox, oy = max((cw - img.width) // 2, 0), max((ch - img.height) // 2, 0)
        self._board_off = (ox, oy)
        self.board.create_image(ox, oy, image=self._preview, anchor="nw")

    def _cell_at(self, x, y):
        """Клетка под точкой холста (x,y) или None."""
        ox, oy = self._board_off
        best, bd = None, getattr(self, "_hit_r", L.HEX_R * 1.3) ** 2
        for c, (cx, cy) in getattr(self, "_board_pos", {}).items():
            d = (cx + ox - x) ** 2 + (cy + oy - y) ** 2
            if d < bd:
                best, bd = c, d
        return best

    def _cell_at_root(self, rx, ry):
        return self._cell_at(rx - self.board.winfo_rootx(), ry - self.board.winfo_rooty())

    def _paint(self, c):
        if c is None or c not in self.cells:
            return
        if self.tool == "erase":
            self.cells[c]["aspect"] = None
        elif self.tool == "hole":
            self.cells[c] = {"exists": not self.cells[c]["exists"], "aspect": None}
        elif self.tool in A.ALL:
            self.cells[c] = {"exists": True, "aspect": self.tool}
        else:
            return
        self._after_field_change()

    def _board_press(self, ev):
        self._in_stroke, self._stroke_pushed = True, False
        c = self._cell_at(ev.x, ev.y)
        self._last_painted = c
        if c is None:
            return
        if self.tool == "hand":
            a = self.cells.get(c, {}).get("aspect")
            if a:
                self._drag = {"aspect": a, "src": c}
                self._move_ghost(ev.x_root, ev.y_root, a)
        elif self.tool == "hole":
            self._paint(c)
        else:
            self._paint(c)

    def _board_motion(self, ev):
        if self._drag and self._drag["src"] is not None:
            self._move_ghost(ev.x_root, ev.y_root, self._drag["aspect"])
            return
        if self.tool in A.ALL or self.tool == "erase":
            c = self._cell_at(ev.x, ev.y)
            if c is not None and c != self._last_painted:
                self._last_painted = c
                self._paint(c)

    def _board_release(self, ev):
        self._in_stroke = False
        d = self._drag
        if d and d["src"] is not None:
            dst = self._cell_at_root(ev.x_root, ev.y_root)
            src = d["src"]
            if dst is None:                      # вынесли за поле — убрать
                self.cells[src]["aspect"] = None
            elif dst != src and self.cells[dst]["exists"]:
                other = self.cells[dst]["aspect"]
                self.cells[dst]["aspect"] = d["aspect"]
                self.cells[src]["aspect"] = other   # меняем местами (если там пусто — просто переносим)
            self._after_field_change()
        self._end_drag()

    def _board_erase(self, ev):
        c = self._cell_at(ev.x, ev.y)
        if c is not None and c in self.cells:
            self.cells[c]["aspect"] = None
            self._after_field_change()

    def _move_ghost(self, rx, ry, aspect):
        x, y = rx - self.board.winfo_rootx(), ry - self.board.winfo_rooty()
        if self._ghost_img is None or self._ghost_img[0] != aspect:
            self._ghost_img = (aspect, ImageTk.PhotoImage(self.sprites.get(aspect, 34)))
        if self._ghost is None:
            self._ghost = self.board.create_image(x, y, image=self._ghost_img[1])
        else:
            self.board.itemconfigure(self._ghost, image=self._ghost_img[1])
            self.board.coords(self._ghost, x, y)

    def _end_drag(self):
        self._drag = None
        if self._ghost is not None:
            self.board.delete(self._ghost)
            self._ghost = None

    def _set_cell(self, c, exists, aspect):
        self.cells[c] = {"exists": exists, "aspect": aspect}
        self._after_field_change()

    # ------------------------------------------------------------- запас
    def _fill_inv(self):
        """Количества показываются числами на плитках палитры: перерисовать её."""
        if hasattr(self, "pal_items"):
            self._draw_palette()

    # ------------------------------------------------------------ решение
    def _field(self):
        """Снимок поля: (клетки, аспекты, одинаковые соединяются)."""
        ex, _ = self._board_cells()
        return (frozenset(ex), {c: v["aspect"] for c, v in self.cells.items() if v["exists"] and v["aspect"]},
                self.mode.current() == 1)

    def find(self):
        if self._searching:
            return
        field = ex, fixed, sl = self._field()
        stock = dict(self.inv)
        avoid = self._avoid()
        A.LOCKED.clear()
        A.LOCKED.update(avoid)                 # решатель не ставит эти аспекты (на поле они остаются)
        self._avoided = avoid
        if len(fixed) < 2:
            messagebox.showinfo("AutoThaum", "На поле меньше двух аспектов — соединять нечего.")
            return
        self._searching = True
        self.go.configure(state="disabled")
        self.status.set("Ищу кратчайшие цепочки…")

        def work():
            sols, proven, why, err = [], False, "", None
            try:
                possible, why = S.diagnose(ex, fixed, same_links=sl)
                if possible:
                    sols, proven = S.solve_shortest(ex, fixed, same_links=sl, stock=stock)
                    if not sols and not proven:      # точный поиск не успел - подбираем и оставляем самые короткие
                        found, _m = S.solve_auto(ex, fixed, {a: 999 for a in A.ALL}, same_links=sl, tries=600)
                        sols = [s for s in found if s.cost == found[0].cost]
            except Exception as e:
                traceback.print_exc()
                err = str(e)
            self.after(0, lambda: self._solved(field, sols, proven, why, err))

        threading.Thread(target=work, daemon=True).start()

    def _solved(self, field, sols, proven, why, err):
        self._searching = False
        ex, fixed, sl = field
        self.go.configure(state="normal" if len(self._field()[1]) >= 2 else "disabled")
        if self._field() != field:
            if self.cells:
                self.status.set("Поле изменилось во время поиска. Нажмите «Найти шаблоны» ещё раз.")
            return
        for w in self.inner.winfo_children():
            w.destroy()
        self.result_imgs, self._last, self._chosen = [], None, None
        if err:
            self.status.set("Ошибка: " + err)
            return
        if not sols:
            av = sorted(getattr(self, "_avoided", ()))
            self.status.set(why + (f" Не использовались: {', '.join(av[:12])}{'…' if len(av) > 12 else ''} (неоткрытые"
                                   + (" или их 0" if self.only_stock else "") + "). Возможно, без них схемы нет." if av else ""))
            return
        note = "одинаковые аспекты рядом соединяются" if sl else None
        self.status.set(f"Кратчайших схем: {len(sols)}, добавить аспектов: {sols[0].cost}."
                        + (" Короче не бывает." if proven else " Возможно, есть и короче: поле слишком сложное для полной проверки.")
                        + (" Первыми идут схемы, где больше аспектов из ваших запасов." if any(v for v in self.inv.values()) else ""))
        self._last = (sols, ex, note)
        for i, s in enumerate(sols):
            self.result_imgs.append(RN.render(s, ex, self.sprites, sc=1.8, title=f"Вариант {i + 1} · {s.cost} клеток", subtitle=note))
        self._res_h = 0
        self._layout_results()
        self._save_history(sols, "same" if sl else "strict")

    def _results_resized(self, ev):
        if self._res_job:
            self.after_cancel(self._res_job)
        self._res_job = self.after(120, self._layout_results)

    def _layout_results(self):
        self._res_job = None
        if not self.result_imgs:
            return
        cw = self.canvas.winfo_width()
        if cw < 80 or (abs(cw - self._res_h) < 6 and self.inner.winfo_children()):
            return
        self._res_h = cw
        for w in self.inner.winfo_children():
            w.destroy()
        self._thumbs = []
        self._choice_btns = []
        avail = max(cw - 24, 120)         # ширина панели справа; шаблоны идут столбиком с прокруткой
        for i, img in enumerate(self.result_imgs):
            k = min(1.0, avail / img.width)
            th = img.resize((max(int(img.width * k), 1), max(int(img.height * k), 1)), Image.LANCZOS)
            ph = ImageTk.PhotoImage(th)
            self._thumbs.append(ph)
            fr = ttk.Frame(self.inner, padding=4)
            fr.pack(side="top", anchor="n", pady=2)
            lab = tk.Label(fr, image=ph, bd=0, cursor="hand2")
            lab.pack()
            lab.bind("<Double-1>", lambda e, im=img, n=i: self._open_full(im, n))
            lab.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(-1 * (e.delta // 120), "units"))
            bar = ttk.Frame(fr)
            bar.pack(pady=2)
            ttk.Button(bar, text="Сохранить", command=lambda im=img, n=i: self.save(im, n)).pack(side="left", padx=2)
            ttk.Button(bar, text="Копировать", command=lambda im=img: self.copy(im)).pack(side="left", padx=2)
            if self._last and i < len(self._last[0]):       # только для схем текущего поиска, не для истории
                b = ttk.Button(bar, command=lambda n=i: self.choose_variant(n))
                b.pack(side="left", padx=2)
                self._choice_btns.append(b)
        self._update_choice_buttons()
        self.canvas.yview_moveto(0)

    def _open_full(self, img, n):
        win = tk.Toplevel(self)
        win.title(f"Вариант {n + 1}")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        win.geometry(f"{min(img.width + 24, sw - 80)}x{min(img.height + 24, sh - 120)}")
        cv = tk.Canvas(win, bg="#e9dfc4", highlightthickness=0)
        vs = ttk.Scrollbar(win, orient="vertical", command=cv.yview)
        hs = ttk.Scrollbar(win, orient="horizontal", command=cv.xview)
        cv.configure(yscrollcommand=vs.set, xscrollcommand=hs.set, scrollregion=(0, 0, img.width, img.height))
        vs.pack(side="right", fill="y")
        hs.pack(side="bottom", fill="x")
        cv.pack(fill="both", expand=True)
        ph = ImageTk.PhotoImage(img)
        cv.image = ph
        cv.create_image(0, 0, image=ph, anchor="nw")
        win.title(f"Вариант {n + 1} - Esc закрыть, Ctrl+S сохранить, Ctrl+C копировать")
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Control-KeyPress>", lambda e: (self.save(img, n) if e.keycode == 83 else self.copy(img) if e.keycode == 67 else None))
        win.focus_set()

    # ------------------------------------------------------------- справка
    HELP = [
        ("Что делает программа", """Вы даёте скриншот стола исследований Thaumcraft 4, а программа находит готовые схемы: какие аспекты поставить в пустые клетки, чтобы соединить все аспекты, уже стоящие на поле. Результат - маленькие картинки с гексами, иконками и линиями соединений."""),
        ("Быстрый старт", """1. Перетащите скриншот в окно, либо нажмите «Открыть скриншот…», либо «Вставить» (Ctrl+V (вставить из буфера).
2. Программа распознает поле и покажет его слева в редакторе. Проверьте, что аспекты на нём стоят верно.
Если какой-то аспект определился неверно, поставьте правильный из палитры.
3. Нажмите «Найти шаблоны». Справа появятся до четырёх самых коротких схем: в них меньше всего аспектов.
4. «Сохранить» записывает PNG, «Копировать» кладёт картинку в буфер обмена. Двойной клик по шаблону открывает его во весь размер.
5. «Мой выбор» - вы решили ставить эту схему: программа вычтет из запасов аспекты, которые в ней надо поставить (по одному за клетку). Повторное нажатие возвращает их, выбор другого варианта отменяет прошлый."""),
        ("Правила соединения", """Соседние клетки соединяются, если один аспект входит в состав другого (например, Lux = Aer + Ignis, поэтому Lux соединяется и с Aer, и с Ignis). Одинаковые аспекты рядом НЕ соединяются.
«Меню» → «Правила соединения» (Ctrl+P): «Обычные правила» - так работает игра; «Одинаковые рядом соединяются» - только если у вас сервер с изменёнными правилами."""),
        ("Редактор поля", """• Палитра внизу: ✋ рука, ✕ ластик, ⬡ дыра и иконки аспектов.
• Аспект из палитры можно перетащить на клетку или выбрать и кликать/вести по клеткам.
• Аспекты на поле можно переставлять перетаскиванием; клетка с аспектом, перетащенная на другую, меняется с ней местами.
• Перетащите аспект за пределы поля или нажмите правой кнопкой - он удалится.
• Если на пергаменте вместо клетки пустое место, программа сама отмечает его дырой (бледная клетка).
• ⬡ «Дыра» убирает клетку совсем (цепочка через неё не пройдёт); клик по дыре возвращает клетку.
• Радиус − / + меняет размер поля. «↶ Отменить» (Ctrl+Z) отменяет последнюю правку. В меню «Поле»: «Стандартное поле», «Убрать все аспекты», «Вернуть распознанное».
• Esc - снова выбрать «руку».
Подсказка к инструменту показывается над палитрой при наведении."""),
        ("Если решения нет", """Внизу окна (в строке состояния) программа пишет причину: какая пара аспектов не соединяется, какой аспект замурован дырами, или что все цепочки вместе не помещаются (тогда увеличьте радиус или уберите дыры)."""),
        ("Количество аспектов", """Программа читает количество со списка аспектов на скриншоте и пишет его в углу плитки в палитре ("?" - число не прочиталось). Двойной клик по плитке - ввести количество вручную; пусто - неизвестно.
Количество не делает схемы длиннее: программа всегда ищет самые короткие. Но если коротких схем несколько, первыми идут те, где больше аспектов, которых у вас много. Например, при 150 Praecantatio он охотнее станет посредником.
Количества запоминаются между запусками. Свежий скриншот списка обновляет их. Ctrl+K или «Запасы и аспекты» → «Количество выбранного аспекта…» задаёт число для аспекта, выбранного в палитре. «Сбросить количества» забывает все числа.
Кнопка «Мой выбор» под шаблоном вычитает из запасов аспекты, которые надо поставить по этой схеме. Нажмите её ещё раз, если передумали: аспекты вернутся.
Пункт «Не ставить аспекты, которых 0» в меню «Запасы и аспекты» (Ctrl+B) запрещает ставить в схемы аспекты, которых у вас нет совсем. Схемы при этом могут стать длиннее."""),
        ("Неоткрытые аспекты и аддоны", """Правый клик по аспекту в палитре отмечает его неоткрытым: он затемняется и перечёркивается, и программа не ставит его в схемы (на поле он остаётся). Правый клик ещё раз возвращает его.
В меню «Запасы и аспекты» галочки включают аспекты GregTech (Electrum, Magneto, Nebrisum, Radio, Strontio) и новые аспекты Forbidden Magic (Luxuria, Desidia, Superbia). Forbidden Magic включён по умолчанию, GregTech выключен: включите его, если он есть в вашей сборке.
Если аспект попался на скриншоте, программа сама считает его открытым."""),
        ("Обновления", """При запуске программа смотрит на GitHub, вышла ли новая версия, и предлагает открыть страницу загрузки. «Нет» - больше не напоминать об этой версии. Без интернета программа просто работает дальше."""),
        ("Горячие клавиши", """Сочетания работают в любой раскладке и подписаны в меню.
• Ctrl+O - открыть скриншоты, Ctrl+V - вставить скриншот, Ctrl+L - очистить всё.
• Enter или F5 - найти шаблоны, Ctrl+P - переключить правила, Ctrl+T - тема.
• Ctrl+H - история, F2 - как получить аспекты, F1 - справка.
• Ctrl+минус / Ctrl+плюс - радиус поля, Ctrl+N - стандартное поле, Ctrl+E - очистить поле, Ctrl+R - сбросить к распознанному.
• Ctrl+K - количество выбранного в палитре аспекта, Ctrl+Shift+K - сбросить все количества.
• Ctrl+1…4 - копировать вариант 1…4, Ctrl+Shift+1…4 - сохранить его, Alt+1…4 - «Мой выбор» (списать аспекты из запасов).
• Ctrl+Z - отменить последнее изменение поля, Ctrl+B - не ставить аспекты, которых 0.
• Правый клик по аспекту в палитре - неоткрытый / открытый.
• Esc - снова «рука»; в отдельных окнах Esc закрывает окно.
• Окно варианта: Ctrl+S сохранить, Ctrl+C копировать. История: Enter показать, Ctrl+F загрузить поле, Ctrl+O папка, Del удалить. Гайд: Ctrl+Tab - другая вкладка."""),
        ("Как получить аспекты", """«Меню» → «Как получить аспекты» (F2) открывает пошаговый гайд для Minecraft с Thaumcraft 4. В нём две вкладки: «Таумометр» - что и в каком порядке сканировать, и «Соединение» - как получить каждый аспект на столе исследований."""),
        ("История", """Каждый найденный набор сохраняется. «Меню» → «История» (Ctrl+H): просмотр записей, «Показать в окне» - вернуть схемы справа, «Загрузить поле» - вернуть поле в редактор, «Папка» - открыть файлы, «Удалить». Файлы лежат в папке history рядом с программой (или в %APPDATA%\\AutoThaum)."""),
        ("Темы и иконки", """«Меню» → «Тема» (Ctrl+T) переключает тёмную и светлую темы; выбор запоминается. Тёмные и серые иконки аспектов подсвечены сиянием, чтобы их было видно на любом фоне.
Для своей иконки окна положите icon.png рядом с программой. Если на сервере у аспекта другой состав, создайте aspects_custom.json рядом с программой: {"Invidia": ["Sensus", "Fames"]}."""),
        ("Советы", """• Если скриншотов несколько (разные страницы списка аспектов), загрузите их все сразу.
• Подписи аспектов на картинках - полные названия; число в легенде показывает, сколько раз аспект используется.
• Окно можно менять в размере; границу между редактором и шаблонами можно двигать."""),
    ]

    def open_help(self):
        if getattr(self, "_help_win", None) and self._help_win.winfo_exists():
            self._help_win.lift()
            return
        win = self._help_win = tk.Toplevel(self)
        win.title("Справка - AutoThaum")
        win.geometry("760x640")
        win.minsize(480, 360)
        win.configure(bg=self.pc["panel"])
        txt = tk.Text(win, wrap="word", bg=self.pc["field"], fg=self.pc["text"], relief="flat", padx=16, pady=12,
                      font=(self.font_family, 11), spacing1=2, spacing3=4, insertbackground=self.pc["text"],
                      highlightthickness=2, highlightbackground=self.pc["brass"], cursor="arrow")
        sb = ttk.Scrollbar(win, orient="vertical", command=txt.yview)
        txt.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        txt.pack(fill="both", expand=True, padx=6, pady=6)
        txt.tag_configure("h", font=(self.font_family, 13, "bold"), foreground=self.pc["brass_light"] if self.theme_name == "Тёмная" else "#5a3d0c",
                          spacing1=12, spacing3=4)
        txt.insert("end", "AutoThaum - инструкция\n", "h")
        for head, body in self.HELP:
            txt.insert("end", head + "\n", "h")
            txt.insert("end", body + "\n")
        txt.configure(state="disabled")
        win.bind("<Escape>", lambda e: win.destroy())

    # ------------------------------------------------------------- гайд по аспектам
    def open_guide(self):
        if getattr(self, "_guide_win", None) and self._guide_win.winfo_exists():
            self._guide_win.lift()
            return
        if not hasattr(self, "sprites"):
            return                                    # иконки ещё загружаются
        win = self._guide_win = tk.Toplevel(self)
        win.title("Как получить все аспекты - Thaumcraft 4")
        win.geometry("820x720")
        win.minsize(520, 380)
        win.configure(bg=self.pc["panel"])
        win.bind("<Escape>", lambda e: win.destroy())
        self.sprites.dark = self.theme_name == "Тёмная"
        big = {a: ImageTk.PhotoImage(self.sprites.get(a, 40)) for a in A.ALL}
        small = {a: ImageTk.PhotoImage(self.sprites.get(a, 24)) for a in A.ALL}
        win.images = (big, small)
        nb = ttk.Notebook(win)
        nb.pack(fill="both", expand=True, padx=6, pady=6)
        nb.enable_traversal()                        # Ctrl+Tab - следующая вкладка
        win.bind("<Escape>", lambda e: win.destroy())
        accent = self.pc["brass_light"] if self.theme_name == "Тёмная" else "#5a3d0c"

        def page(title):
            fr = ttk.Frame(nb)
            nb.add(fr, text=title)
            tx = tk.Text(fr, wrap="word", bg=self.pc["field"], fg=self.pc["text"], relief="flat", padx=16, pady=10,
                         font=(self.font_family, 11), spacing1=2, spacing3=2, highlightthickness=0, cursor="arrow")
            sb = ttk.Scrollbar(fr, orient="vertical", command=tx.yview)
            tx.configure(yscrollcommand=sb.set)
            sb.pack(side="right", fill="y")
            tx.pack(fill="both", expand=True)
            tx.tag_configure("h", font=(self.font_family, 14, "bold"), foreground=accent, spacing1=14, spacing3=6)
            tx.tag_configure("name", font=(self.font_family, 12, "bold"), foreground=accent, spacing1=12)
            tx.tag_configure("sub", lmargin1=34, lmargin2=34)
            tx.tag_configure("b", font=(self.font_family, 11, "bold"))
            tx.tag_configure("note", foreground=self.pc["muted"], lmargin1=34, lmargin2=34)
            return tx

        def pic(tx, imgs, a, *tags):
            tx.image_create("end", image=imgs[a], padx=3, align="center")
            for tg in tags:
                tx.tag_add(tg, "end-2c")

        def pair(tx, a):
            c1, c2 = G.recipe(a)
            pic(tx, small, c1, "sub")
            tx.insert("end", f" {c1}  +  ", "sub")
            pic(tx, small, c2, "sub")
            tx.insert("end", f" {c2}", "sub")

        def head(tx, n, names):
            tx.insert("end", f"{n}. ", "name")
            for a in names:
                pic(tx, big, a, "name")
                tx.insert("end", f" {a} ({G.MEANING[a]})   ", "name")
            tx.insert("end", "\n")

        # --- вкладка 1: таумометр
        tx = page("Способ 1: таумометр")
        tx.insert("end", "Подготовка\n", "h")
        for i, s in enumerate(G.PREPARE, 1):
            tx.insert("end", f"{i}. {s}\n")
        tx.insert("end", "Как сканировать\n", "h")
        tx.insert("end", "Возьмите таумометр в руку, наведите на блок, моба или брошенный на землю предмет и держите правую кнопку мыши, "
                         "пока сканирование не закончится.\n"
                         "Новый аспект откроется, только если вы уже знаете обе его составные части. Поэтому идите по порядку. "
                         "Если таумометр пишет, что знаний не хватает, получите недостающий аспект соединением (вторая вкладка).\n"
                         "Блоки (угольный, железный, золотой) дают больше очков, чем одиночные предметы.\n")
        tx.insert("end", "По шагам\n", "h")
        for n, (item, new, _, note) in enumerate(G.SCAN, 1):
            head(tx, n, new)
            if item:
                tx.insert("end", "Сканировать: ", "sub")
                tx.insert("end", item + "\n", ("sub", "b"))
            for a in new:
                tx.insert("end", ("Или соединить" if item else "Соединить") + (f" {a}" if len(new) > 1 else "") + ": ", "sub")
                pair(tx, a)
                tx.insert("end", "\n")
            if note:
                tx.insert("end", note + "\n", "note")
        tx.configure(state="disabled")

        # --- вкладка 2: соединение
        tx2 = page("Способ 2: соединение")
        tx2.insert("end", "Как соединять\n", "h")
        tx2.insert("end", "1. Откройте стол исследований.\n2. Выберите два аспекта из списка, они встанут в два места внизу.\n"
                          "3. Соедините их. Если пара верная, получится новый аспект.\n"
                          "Одно соединение тратит по одному очку каждого из двух аспектов и даёт одно очко нового. "
                          "Очки первичных аспектов пополняются сканированием: земля и камень дают Terra, вода - Aqua, "
                          "лава - Ignis, булыжник - Perditio.\n"
                          "Порядок ниже такой, что обе части каждого аспекта уже получены раньше.\n")
        order = G.combine_order()
        tx2.insert("end", "По шагам\n", "h")
        own = [a for a in order if a not in G.ADDON]
        for n, a in enumerate(own, 1):
            head(tx2, n, [a])
            pair(tx2, a)
            tx2.insert("end", "\n")
        tx2.insert("end", "Аспекты из аддонов\n", "h")
        tx2.insert("end", "В самом Thaumcraft этих аспектов нет, они есть на вашем сервере.\n")
        for n, a in enumerate([a for a in order if a in G.ADDON], len(own) + 1):
            head(tx2, n, [a])
            pair(tx2, a)
            tx2.insert("end", "\n")
            tx2.insert("end", f"Аддон {G.ADDON_FROM[a]}." + (" Состав взят с вики, на вашем сервере не проверен." if a not in ("Infernus", "Tempus") else "") + "\n", "note")
        tx2.configure(state="disabled")
        self._guide_nb, self._guide_tx = nb, (tx, tx2)

    # ------------------------------------------------------------ история
    def _save_history(self, sols, used):
        d = history_dir()
        if not d:
            return
        try:
            name = time.strftime("%Y-%m-%d_%H%M%S")
            folder = os.path.join(d, name)
            os.makedirs(folder, exist_ok=True)
            for i, img in enumerate(self.result_imgs):
                img.save(os.path.join(folder, f"variant{i + 1}.png"))
            meta = {
                "time": time.strftime("%Y-%m-%d %H:%M:%S"),
                "radius": self.radius,
                "mode": used,
                "costs": [s.cost for s in sols],
                "cells": {f"{q},{r}": [v["exists"], v["aspect"]] for (q, r), v in self.cells.items()},
            }
            with open(os.path.join(folder, "meta.json"), "w", encoding="utf-8") as f:
                json.dump(meta, f, ensure_ascii=False)
        except Exception:
            traceback.print_exc()

    def _history_entries(self):
        d = history_dir()
        out = []
        if d and os.path.isdir(d):
            for n in sorted(os.listdir(d), reverse=True):
                mp = os.path.join(d, n, "meta.json")
                if os.path.exists(mp):
                    try:
                        meta = json.load(open(mp, encoding="utf-8"))
                        out.append((n, os.path.join(d, n), meta))
                    except Exception:
                        pass
        return out

    def open_history(self):
        entries = self._history_entries()
        win = tk.Toplevel(self)
        win.title("История шаблонов")
        win.geometry("760x520")
        win.minsize(560, 360)
        left = ttk.Frame(win, padding=6)
        left.pack(side="left", fill="y")
        lb = tk.Listbox(left, width=44, height=20, exportselection=False, bg=self.pc["field"], fg=self.pc["text"],
                        selectbackground=self.pc["menu_hover"], selectforeground=self.pc["menu_hover_text"],
                        highlightthickness=1, highlightcolor=self.pc["brass"], highlightbackground=self.pc["brass"], bd=0)
        sb = ttk.Scrollbar(left, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sb.set)
        lb.pack(side="left", fill="y")
        sb.pack(side="left", fill="y")
        right = ttk.Frame(win, padding=6)
        right.pack(side="left", fill="both", expand=True)
        prev = tk.Label(right, bg="#e9dfc4", text="Выберите запись слева" if entries else "История пока пуста")
        prev.pack(fill="both", expand=True)
        btns = ttk.Frame(right)
        btns.pack(fill="x", pady=4)
        state = {"sel": None, "ph": None}

        def label_of(meta):
            fx = sum(1 for k, (ex, asp) in meta["cells"].items() if ex and asp)
            asp = ", ".join(sorted({asp for ex, asp in meta["cells"].values() if ex and asp}))
            return f"{meta['time'][5:16]} · R{meta['radius']} · {fx} асп. · {len(meta['costs'])} вар. · {asp}"

        for n, path, meta in entries:
            lb.insert("end", label_of(meta))

        def show(_=None):
            s = lb.curselection()
            if not s:
                return
            n, path, meta = entries[s[0]]
            state["sel"] = (n, path, meta)
            f = os.path.join(path, "variant1.png")
            if os.path.exists(f):
                im = Image.open(f)
                k = min(1.0, (prev.winfo_height() - 4) / im.height, (prev.winfo_width() - 4) / im.width)
                im = im.resize((max(int(im.width * k), 1), max(int(im.height * k), 1)), Image.LANCZOS)
                state["ph"] = ImageTk.PhotoImage(im)
                prev.configure(image=state["ph"], text="")

        def load_results():
            if not state["sel"]:
                return
            n, path, meta = state["sel"]
            imgs = []
            for i in range(len(meta["costs"])):
                f = os.path.join(path, f"variant{i + 1}.png")
                if os.path.exists(f):
                    imgs.append(Image.open(f).convert("RGB"))
            self.result_imgs, self._last = imgs, None      # при смене темы картинки истории остаются
            self._res_h = 0
            self._layout_results()
            self.status.set(f"Показана запись из истории: {meta['time']}.")

        def load_field():
            if not state["sel"]:
                return
            meta = state["sel"][2]
            cells = {}
            for k, (ex, asp) in meta["cells"].items():
                q, r = map(int, k.split(","))
                cells[(q, r)] = {"exists": ex, "aspect": asp}
            self.cells, self.radius = cells, meta["radius"]
            self._after_field_change()
            self.status.set("Поле из истории загружено в редактор.")

        def delete():
            if not state["sel"]:
                return
            import shutil
            n, path, meta = state["sel"]
            if messagebox.askyesno("История", f"Удалить запись {meta['time']}?", parent=win):
                shutil.rmtree(path, ignore_errors=True)
                i = lb.curselection()[0]
                lb.delete(i)
                entries.pop(i)
                state["sel"] = None
                prev.configure(image="", text="Запись удалена")

        def open_folder():
            d = history_dir()
            if d:
                os.startfile(state["sel"][1] if state["sel"] else d)

        ttk.Button(btns, text="Показать в окне (Enter)", command=load_results).pack(side="left", padx=2)
        ttk.Button(btns, text="Загрузить поле (Ctrl+F)", command=load_field).pack(side="left", padx=2)
        ttk.Button(btns, text="Папка (Ctrl+O)", command=open_folder).pack(side="left", padx=2)
        ttk.Button(btns, text="Удалить (Del)", command=delete).pack(side="left", padx=2)
        win.bind("<Return>", lambda e: (load_results(), "break")[1])
        win.bind("<KP_Enter>", lambda e: (load_results(), "break")[1])
        win.bind("<Delete>", lambda e: delete())
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<Control-KeyPress>", lambda e: (load_field() if e.keycode == 70 else open_folder() if e.keycode == 79 else None, "break")[1])
        lb.bind("<<ListboxSelect>>", show)
        lb.bind("<Double-1>", lambda e: load_results())
        if entries:
            lb.selection_set(0)
            win.after(150, show)

    def save(self, img, k):
        p = filedialog.asksaveasfilename(defaultextension=".png", initialfile=f"thaum_variant_{k + 1}.png",
                                         filetypes=[("PNG", "*.png")])
        if p:
            img.save(p)
            self.status.set("Сохранено: " + p)

    def copy(self, img):
        try:
            copy_image_to_clipboard(img)
            self.status.set("Картинка скопирована в буфер обмена.")
        except Exception as e:
            self.status.set("Не удалось скопировать: " + str(e))


def selftest(paths, outdir):
    """Консольная проверка без окна: python app.py --auto img1 img2 ... --out папка"""
    tpl, dg = R.Templates(), R.Digits()
    sp = RN.Sprites(tpl)
    ans = [R.analyze(Image.open(p), tpl, dg) for p in paths]
    inv = {k: (R.UNKNOWN_COUNT if v is None else v) for k, v in R.merge_inventory(list(reversed(ans))).items()}
    board = next(a for a in reversed(ans) if any(v["icon"] for v in a.cells.values()))
    cells = {k for k, v in board.cells.items() if v["exists"]}
    fixed = {k: v["aspect"] for k, v in board.cells.items() if v["icon"]}
    sols, mode = S.solve_auto(cells, fixed, inv, same_links=False)
    os.makedirs(outdir, exist_ok=True)
    for i, s in enumerate(sols):
        RN.render(s, cells, sp, sc=1.8, title=f"Вариант {i + 1} · {s.cost} клеток",
                  subtitle="одинаковые аспекты рядом соединяются" if mode == "same" else None).save(os.path.join(outdir, f"variant{i + 1}.png"))
    print(mode, len(sols), "решений ->", outdir)


if __name__ == "__main__":
    if "--auto" in sys.argv:
        a = sys.argv[sys.argv.index("--auto") + 1:]
        out = "out"
        if "--out" in a:
            out = a[a.index("--out") + 1]
            a = a[:a.index("--out")]
        selftest(a, out)
    else:
        App().mainloop()
