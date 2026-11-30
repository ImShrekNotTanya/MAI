"""Окно «Новый проект»: с нуля или по шаблону.

Шаблон — завершённый проект с готовыми Пунктами 1–2 (Store.templates). Список
шаблонов фильтруется по мере ввода названия; новый проект получает копию
иерархии шаблона с пустыми матрицами.
"""

import time
import tkinter as tk
from tkinter import ttk

from ...core import hierarchy as hy
from ..theme import C, F, px, tk_label
from ..widgets import ScrollableFrame, bind_click, set_bg

MODES = (("blank", "С нуля"), ("template", "По шаблону"))


class NewProjectDialog(tk.Toplevel):
    """После закрытия result — (название, иерархия шаблона или None) либо None (отмена)."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.result = None
        self.mode = "blank"
        self.selected = None
        self.templates = app.store.templates()
        self.users = app.store.users()
        self.title("Новый проект")
        self.configure(bg=C["surface"])
        self.transient(app)
        self.resizable(False, False)

        box = tk.Frame(self, bg=C["surface"])
        box.pack(fill="both", expand=True, padx=24, pady=20)
        tk_label(box, "Новый проект", "h2", anchor="w").pack(fill="x")
        tk.Frame(box, bg=C["surface"], width=px(540), height=0).pack()  # ширина окна в обоих режимах

        switch = tk.Frame(box, bg=C["surface"])
        switch.pack(fill="x", pady=(12, 14))
        self.mode_buttons = {}
        for key, title in MODES:
            b = ttk.Button(switch, text=title, command=lambda k=key: self.set_mode(k))
            b.pack(side="left", fill="x", expand=True)
            self.mode_buttons[key] = b

        tk_label(box, "Название проекта (задачи выбора)", "small_b", "muted", anchor="w").pack(fill="x")
        self.name_var = tk.StringVar()
        self.entry = ttk.Entry(box, textvariable=self.name_var, font=F["body"])
        self.entry.pack(fill="x", pady=(4, 0), ipady=3)
        self.name_var.trace_add("write", lambda *_: self.refresh())

        self.hint = tk_label(box, "", "small", "muted", anchor="w", justify="left", wraplength=px(520))
        self.hint.pack(fill="x", pady=(8, 0))
        self.list_holder = tk.Frame(box, bg=C["surface"], height=px(330), width=px(540))
        self.list_holder.pack_propagate(False)

        buttons = tk.Frame(box, bg=C["surface"])
        buttons.pack(side="bottom", fill="x", pady=(16, 0))
        self.create_btn = ttk.Button(buttons, text="Создать", style="Accent.TButton", command=self.create)
        self.create_btn.pack(side="right")
        ttk.Button(buttons, text="Отмена", command=self.destroy).pack(side="right", padx=(0, 8))

        self.bind("<Return>", lambda e: self.create())
        self.bind("<Escape>", lambda e: self.destroy())
        self.set_mode("blank")
        self._center()
        self.entry.focus_set()
        self.wait_visibility()
        self.grab_set()
        self.wait_window()

    def _center(self):
        self.update_idletasks()
        app = self.app
        x = app.winfo_rootx() + (app.winfo_width() - self.winfo_reqwidth()) // 2
        y = app.winfo_rooty() + (app.winfo_height() - self.winfo_reqheight()) // 3
        self.geometry("+%d+%d" % (max(x, 0), max(y, 0)))

    # ------------------------------------------------------------ режим
    def set_mode(self, mode):
        self.mode = mode
        for key, b in self.mode_buttons.items():
            b.configure(style="Accent.TButton" if key == mode else "TButton")
        self.list_holder.pack_forget()  # список появится, когда начнут вводить название
        if mode != "template":
            self.selected = None
        self.refresh()
        self.entry.focus_set()

    def matches(self):
        query = self.name_var.get().strip().lower()
        if not query:  # шаблоны находятся только поиском — без запроса список пуст
            return []
        found = [t for t in self.templates if query in t["name"].lower()]
        found.sort(key=lambda t: (not t["name"].lower().startswith(query), t["name"].lower(),
                                  -t["completed"]))
        return found

    def refresh(self):
        name = self.name_var.get().strip()
        if self.mode == "blank":
            self.hint.configure(text="Иерархия и матрицы заполняются с нуля, начиная с Пункта 1.")
            self._set_create(bool(name))
            return
        # выбор сбрасывается, если название больше не совпадает с шаблоном
        if self.selected and self.selected["name"].lower() != name.lower():
            self.selected = None
        self._render_list()
        if not self.templates:
            hint = "Шаблонов пока нет: они появляются из завершённых проектов. Выберите «С нуля»."
        elif self.selected:
            hint = ("Пункты 1–2 возьмутся из шаблона, матрицы парных сравнений будут пустыми — "
                    "их нужно заполнить.")
        else:
            hint = ("Выберите шаблон в результатах поиска." if name else
                    "Введите название проекта — подходящие шаблоны появятся ниже.")
        self.hint.configure(text=hint)
        self._set_create(self.selected is not None)

    def _set_create(self, enabled):
        self.create_btn.state(["!disabled"] if enabled else ["disabled"])

    # ------------------------------------------------------------ список
    def _render_list(self):
        for w in self.list_holder.winfo_children():
            w.destroy()
        found = self.matches()
        if not self.name_var.get().strip():
            self.list_holder.pack_forget()
            return
        if not self.list_holder.winfo_ismapped():
            self.list_holder.pack(fill="x", pady=(10, 0), after=self.hint)
            self._center()
        if not found:
            tk_label(self.list_holder, "Шаблонов с таким названием нет — переключитесь на «С нуля».",
                     "body", "muted", anchor="w").pack(fill="x", pady=12)
            return
        area = ScrollableFrame(self.list_holder, bg=C["surface"])
        area.pack(fill="both", expand=True)
        for t in found:
            self._row(area.inner, t).pack(fill="x", pady=(0, 6), padx=(0, 4))

    def _row(self, parent, t):
        h = t["hierarchy"]
        chosen = t is self.selected
        bg = C["accent_soft"] if chosen else C["surface"]
        row = tk.Frame(parent, bg=bg, highlightthickness=1,
                       highlightbackground=C["accent"] if chosen else C["border"])
        inner = tk.Frame(row, bg=bg)
        inner.pack(fill="x", padx=12, pady=8)
        top = tk.Frame(inner, bg=bg)
        top.pack(fill="x")
        tk_label(top, t["name"], "body_b", anchor="w").pack(side="left")
        if chosen:
            tk_label(top, "✓ выбран", "small_b", "accent").pack(side="right")
        tk_label(inner, "Цель: %s" % h["goal"]["name"], "small", anchor="w").pack(fill="x")
        tk_label(inner, "Уровней: %d · критериев: %d · альтернатив: %d"
                 % (hy.depth(h), len(hy.leaf_criteria(h)), len(h["alternatives"])),
                 "small", "muted", anchor="w").pack(fill="x")
        author = self.users.get(t["owner"], {}).get("name", t["owner"])
        tk_label(inner, "Использован: %d · %s, %s" % (t["uses"], author,
                                                    time.strftime("%d.%m.%Y", time.localtime(t["completed"]))),
                 "small", "muted", anchor="w").pack(fill="x")
        bind_click(row, lambda: self.choose(t))
        if not chosen:
            row.bind("<Enter>", lambda e: set_bg(row, C["stripe"]))
            row.bind("<Leave>", lambda e: set_bg(row, C["surface"]))
        return row

    def choose(self, template):
        self.selected = template
        if self.name_var.get().strip().lower() != template["name"].lower():
            self.name_var.set(template["name"])  # вызовет refresh
        else:
            self.refresh()
        self.entry.icursor("end")

    # ------------------------------------------------------------ итог
    def create(self):
        name = self.name_var.get().strip()
        if self.mode == "template":
            if not self.selected:
                return
            self.result = (self.selected["name"], self.selected["hierarchy"])
        else:
            if not name:
                return
            self.result = (name, None)
        self.destroy()
