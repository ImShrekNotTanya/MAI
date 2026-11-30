"""Пункт 1. Определение элементов иерархии (по образцу версии dev).

Цель → (виды критериев) → (критерии) → альтернативы. Число уровней
выбирается переключателем: 1 — только альтернативы, 2 — критерии и
альтернативы, 3 — виды критериев, критерии и альтернативы. Вид критериев
объединяет выбранные критерии. Временные параметры у критериев не задаются.

Хранится в той же модели (h["levels"], у элементов — parents), поэтому граф,
матрицы и расчёт работают без изменений; проверка «дерево или нет»
выполняется в Пункте 2.
"""

import tkinter as tk
from tkinter import messagebox, simpledialog, ttk

from ... import APP_TITLE
from ...core import hierarchy as hy
from ..theme import C, F, px, tk_label
from ..widgets import Card, ScrollableFrame, swap_content

LEVEL_TITLES = {1: "1 уровень", 2: "2 уровня", 3: "3 уровня"}
LEVEL_NAMES = {1: ["Критерии"], 2: ["Виды критериев", "Критерии"]}


class HierarchyView(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.h = app.hierarchy
        self.editable = app.can_edit
        self.h.setdefault("depth", min(len(self.h["levels"]) + 1, 3) if self.h["levels"] else 3)
        self.editing_type = None      # id вида, который сейчас редактируется
        self.type_checks = {}         # id критерия -> BooleanVar
        self._ensure_levels()
        self.build()

    def _ensure_levels(self):
        """Число уровней в модели соответствует выбранному; уровни называются
        как в dev и в Пункте 1: 2 → [Критерии], 3 → [Виды критериев, Критерии]."""
        if not self.editable:
            return
        need = self.depth - 1
        changed = False
        while len(self.h["levels"]) < need:
            self.h["levels"].insert(0, {"id": hy.new_id(), "name": "", "elements": []})
            changed = True
        for lvl, name in zip(self.h["levels"], LEVEL_NAMES.get(need, [])):
            if lvl["name"] != name:
                lvl["name"] = name
                changed = True
        if changed:
            self.app.hierarchy_changed()

    # ------------------------------------------------------------ модель
    @property
    def depth(self):
        return hy.depth(self.h)

    def criteria(self):
        if self.depth < 2 or not self.h["levels"]:
            return []
        return self.h["levels"][-1]["elements"]

    def types(self):
        if self.depth < 3 or len(self.h["levels"]) < 2:
            return []
        return self.h["levels"][0]["elements"]

    def type_members(self, type_id):
        return [c for c in self.criteria() if type_id in c["parents"]]

    def changed(self):
        self.app.hierarchy_changed()

    # ---------------------------------------------------------- разметка
    def build(self):
        """Перестройка без «моргания»: новое содержимое строится поверх старого
        (swap_content), прокрутка списков и курсор в поле ввода сохраняются."""
        focus = self.focus_get()
        key = getattr(focus, "focus_key", None)
        swap_content(self, self._build_into)
        if key:
            self.after_idle(lambda: self._refocus(key))

    def _build_into(self, parent):
        top = tk.Frame(parent, bg=C["bg"])
        top.pack(fill="x")
        # карточка уровней — по своему содержимому (не обрезается при крупном
        # масштабе), цель занимает остальную ширину
        top.columnconfigure(0, weight=1)
        top.columnconfigure(1, weight=0)

        goal = Card(top, "Цель анализа")
        goal.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        self.goal_var = tk.StringVar(value=self.h["goal"]["name"])
        entry = ttk.Entry(goal.body, textvariable=self.goal_var, font=F["body"])
        entry.focus_key = "goal"
        entry.pack(fill="x")
        self._lock(entry)
        self.goal_var.trace_add("write", self._goal_changed)

        levels = Card(top, "Количество уровней иерархии")
        levels.grid(row=0, column=1, sticky="nsew")
        row = tk.Frame(levels.body, bg=C["surface"])
        row.pack(fill="x")
        for num in (1, 2, 3):
            b = ttk.Button(row, text=LEVEL_TITLES[num], command=lambda x=num: self.set_depth(x),
                           style="Accent.TButton" if num == self.depth else "TButton")
            b.pack(side="left", fill="x", expand=True, padx=(0 if num == 1 else 6, 0))
            self._lock(b)

        # нижняя панель с «Просмотреть иерархию →» упаковывается раньше карточек
        # и прижата к низу: карточки сжимаются (их списки прокручиваются), а
        # кнопка всегда целиком видна при 1, 2 и 3 уровнях и любом масштабе
        bottom = tk.Frame(parent, bg=C["bg"])
        bottom.pack(side="bottom", fill="x", pady=(14, 0))
        ttk.Button(bottom, text="Просмотреть иерархию →", style="Accent.TButton",
                   command=self.next_step).pack(side="right")

        cols = tk.Frame(parent, bg=C["bg"])
        cols.pack(fill="both", expand=True, pady=(14, 0))
        blocks = [self._alternatives_card]
        if self.depth >= 2:
            blocks.append(self._criteria_card)
        if self.depth >= 3:
            blocks.append(self._types_card)
        cols.rowconfigure(0, weight=1)
        for i, make in enumerate(blocks):
            cols.columnconfigure(i, weight=1, uniform="cols")
            card = make(cols)
            card.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 14, 0))



    def _lock(self, widget):
        if not self.editable:
            widget.state(["disabled"])

    def _add_row(self, parent, command):
        """Поле ввода + кнопка «Добавить» (Enter тоже добавляет)."""
        row = tk.Frame(parent, bg=C["surface"])
        row.pack(fill="x")
        var = tk.StringVar()
        entry = ttk.Entry(row, textvariable=var, font=F["body"], width=8)
        entry.focus_key = command.__name__  # после перестройки курсор вернётся сюда
        btn = ttk.Button(row, text="Добавить", style="Accent.TButton", command=lambda: command(var, entry))
        # кнопка упаковывается первой: при крупном масштабе сжимается поле, а не она
        btn.pack(side="right", padx=(8, 0))
        entry.pack(side="left", fill="x", expand=True)
        entry.bind("<Return>", lambda e: command(var, entry))
        self._lock(entry)
        self._lock(btn)
        error = tk_label(parent, "", "small", "danger", anchor="w")
        error.pack(fill="x", pady=(4, 0))
        entry.error_label = error
        return entry

    def _list(self, parent, items, text_of, on_rename, on_delete, extra=None, scroll=True):
        """Список строк «№. название  [Изменить] [✕ Удалить]»."""
        if scroll:
            area = ScrollableFrame(parent, bg=C["surface"])
            area.pack(fill="both", expand=True, pady=(6, 0))
            container = area.inner
        else:
            container = tk.Frame(parent, bg=C["surface"])
            container.pack(fill="x", pady=(6, 0))

        if not items:
            tk_label(container, "Пока ничего не добавлено", "small", "faint", anchor="w").pack(fill="x", pady=6)
            return

        for i, item in enumerate(items):
            row = tk.Frame(container, bg=C["stripe"] if i % 2 == 0 else C["surface"])
            row.pack(fill="x")

            # Кнопки упаковываются первыми. Отступ справа 20px защищает от перекрытия скроллбаром.
            btn = ttk.Button(row, text="✕", width=3, style="ToolDanger.TButton",
                             command=lambda it=item: on_delete(it))
            btn.pack(side="right", padx=(2, 20), pady=3)
            self._lock(btn)

            title = extra or "Изменить"
            edit = ttk.Button(row, text=title, style="Tool.TButton", command=lambda it=item: on_rename(it))
            edit.pack(side="right", pady=3)
            self._lock(edit)

            # Сворачивание кнопки в иконку при нехватке места
            row.bind("<Configure>", lambda e, b=edit, t=title: b.configure(
                **({"text": t, "width": 0} if e.width >= px(340) else {"text": "✎", "width": 3})), add="+")

            label = tk_label(row, "%d.  %s" % (i + 1, text_of(item)), "body", anchor="w", justify="left",
                             autowrap=True)
            label.pack(side="left", fill="x", expand=True, padx=(8, 4), pady=6)

            if self.editable:
                label.bind("<Double-Button-1>", lambda e, it=item: on_rename(it))

            # Динамическая настройка: перенос текста и сворачивание кнопки "Изменить" в "✎"
            def _on_configure(e, b=edit, t=title, l=label, d_btn=btn):
                # 1. Переключение кнопки
                if e.width >= px(340):
                    b.configure(text=t, width=0)
                else:
                    b.configure(text="✎", width=3)

                # 2. Перенос длинного текста, чтобы он не выталкивал кнопки
                try:
                    avail = e.width - b.winfo_width() - d_btn.winfo_width() - 30
                    if avail > 20:
                        l.configure(wraplength=avail)
                except Exception:
                    pass

            row.bind("<Configure>", _on_configure, add="+")

            if self.editable:
                label.bind("<Double-Button-1>", lambda e, it=item: on_rename(it))
    # --------------------------------------------------------- альтернативы
    def _alternatives_card(self, parent):
        card = Card(parent, "Альтернативы")
        self._add_row(card.body, self.add_alternative)
        self._list(card.body, self.h["alternatives"], lambda a: a["name"],
                   self.rename_alternative, self.delete_alternative)
        return card

    def _name_ok(self, name, existing, entry=None, current=None):
        error = getattr(entry, "error_label", None)
        msg = ""
        if not name:
            msg = "Введите название."
        elif any(x["name"].strip().lower() == name.lower() for x in existing if x is not current):
            msg = "Такое название уже есть."
        if error is not None:
            error.configure(text=msg)
        elif msg:
            messagebox.showwarning(APP_TITLE, msg)
        return not msg

    def add_alternative(self, var, entry):
        name = var.get().strip()
        if not self._name_ok(name, self.h["alternatives"], entry):
            return
        self.h["alternatives"].append({"id": hy.new_id(), "name": name, "description": ""})
        self._after_add()

    def rename_alternative(self, alt):
        self._rename(alt, self.h["alternatives"], "альтернативы")

    def delete_alternative(self, alt):
        self.h["alternatives"].remove(alt)
        self.changed()
        self.build()

    # ------------------------------------------------------------ критерии
    def _criteria_card(self, parent):
        card = Card(parent, "Критерии")
        self._add_row(card.body, self.add_criterion)
        self._list(card.body, self.criteria(), lambda c: c["name"], self.rename_criterion, self.delete_criterion)
        return card

    def add_criterion(self, var, entry):
        name = var.get().strip()
        if not self._name_ok(name, self.criteria(), entry):
            return
        parents = [hy.GOAL_ID] if self.depth == 2 else []
        self.h["levels"][-1]["elements"].append({"id": hy.new_id(), "name": name, "description": "",
                                                 "parents": parents})
        self._after_add()

    def rename_criterion(self, crit):
        self._rename(crit, self.criteria(), "критерия")

    def delete_criterion(self, crit):
        if self.depth == 3 and crit["parents"]:
            if not messagebox.askyesno(APP_TITLE, "Критерий «%s» входит в виды критериев. Удалить его?"
                                       % crit["name"]):
                return
        self.h["levels"][-1]["elements"].remove(crit)
        if self.depth == 3:  # виды, оставшиеся без критериев, удаляются (как в dev)
            for t in list(self.types()):
                if not self.type_members(t["id"]):
                    self.h["levels"][0]["elements"].remove(t)
        self.changed()
        self.build()

    # ------------------------------------------------------ виды критериев
    def _types_card(self, parent):
        card = Card(parent, "Виды критериев")

        # Оборачиваем ВСЁ тело карточки в прокручиваемую область
        scroll_area = ScrollableFrame(card.body, bg=C["surface"])
        scroll_area.pack(fill="both", expand=True)
        body = scroll_area.inner

        editing = next((t for t in self.types() if t["id"] == self.editing_type), None)

        tk_label(body, "Вид критериев", "small_b", anchor="w").pack(fill="x")
        self.type_name = tk.StringVar(value=editing["name"] if editing else "")
        name_entry = ttk.Entry(body, textvariable=self.type_name, font=F["body"])
        name_entry.focus_key = "type_name"
        name_entry.pack(fill="x", pady=(4, 8))
        self._lock(name_entry)

        tk_label(body, "Критерии вида", "small_b", anchor="w").pack(fill="x")
        self.search = tk.StringVar()
        search = ttk.Entry(body, textvariable=self.search, font=F["body"])
        search.pack(fill="x", pady=(4, 4))
        self._lock(search)

        box = tk.Frame(body, bg=C["surface"], highlightthickness=1, highlightbackground=C["border"], height=130)
        box.pack(fill="x")
        box.pack_propagate(False)
        self.checks_area = ScrollableFrame(box, bg=C["surface"])
        self.checks_area.pack(fill="both", expand=True)
        members = {c["id"] for c in self.type_members(editing["id"])} if editing else set()
        self.type_checks = {c["id"]: tk.BooleanVar(value=c["id"] in members) for c in self.criteria()}
        self.search.trace_add("write", lambda *_: self._fill_checks())
        self._fill_checks()

        buttons = tk.Frame(body, bg=C["surface"])
        buttons.pack(fill="x", pady=(8, 0))
        save = ttk.Button(buttons, text="Сохранить вид" if editing else "Добавить вид критериев",
                          style="Accent.TButton", command=self.save_type)
        save.pack(side="left")
        self._lock(save)
        if editing:
            ttk.Button(buttons, text="Отмена", command=self.cancel_type_edit).pack(side="left", padx=(8, 0))

        tk.Frame(body, bg=C["border"], height=1).pack(fill="x", pady=(12, 4))

        # Вызываем _list с параметром scroll=False, так как скролл теперь общий
        self._list(body, self.types(),
                   lambda t: "%s: %s" % (t["name"], ", ".join(c["name"] for c in self.type_members(t["id"])) or "—"),
                   self.edit_type, self.delete_type, scroll=False)
        return card

    def _fill_checks(self):
        for w in self.checks_area.inner.winfo_children():
            w.destroy()
        query = self.search.get().strip().lower()
        shown = [c for c in self.criteria() if query in c["name"].lower()]
        if not self.criteria():
            tk_label(self.checks_area.inner, "Сначала добавьте критерии", "small", "faint",
                     anchor="w").pack(fill="x", padx=8, pady=6)
        for c in shown:
            cb = ttk.Checkbutton(self.checks_area.inner, text=c["name"], variable=self.type_checks[c["id"]])
            cb.pack(fill="x", anchor="w", padx=8, pady=2)
            self._lock(cb)

    def save_type(self):
        name = self.type_name.get().strip()
        chosen = [cid for cid, var in self.type_checks.items() if var.get()]
        current = next((t for t in self.types() if t["id"] == self.editing_type), None)
        if not name:
            messagebox.showwarning(APP_TITLE, "Введите название вида критериев")
            return
        if any(t["name"].strip().lower() == name.lower() for t in self.types() if t is not current):
            messagebox.showwarning(APP_TITLE, "Вид критериев «%s» уже есть" % name)
            return
        if not chosen:
            messagebox.showwarning(APP_TITLE, "Выберите хотя бы один критерий")
            return
        if current is None:
            current = {"id": hy.new_id(), "name": name, "description": "", "parents": [hy.GOAL_ID]}
            self.h["levels"][0]["elements"].append(current)
        current["name"] = name
        order = [t["id"] for t in self.types()]
        for c in self.criteria():
            ids = set(c["parents"]) - {current["id"]}
            if c["id"] in chosen:
                ids.add(current["id"])
            c["parents"] = [t for t in order if t in ids]
        self.editing_type = None
        self.changed()
        self.build()

    def edit_type(self, t):
        self.editing_type = t["id"]
        self.build()

    def cancel_type_edit(self):
        self.editing_type = None
        self.build()

    def delete_type(self, t):
        hy.remove_criterion(self.h, t["id"])  # убирает вид и ссылки на него у критериев
        if self.editing_type == t["id"]:
            self.editing_type = None
        self.changed()
        self.build()

    # ------------------------------------------------------------- общее
    def _rename(self, item, existing, what):
        name = simpledialog.askstring(APP_TITLE, "Новое название %s:" % what, initialvalue=item["name"],
                                      parent=self)
        if name is None:
            return
        name = name.strip()
        if self._name_ok(name, existing, current=item):
            item["name"] = name
            self.changed()
            self.build()

    def _after_add(self):
        self.changed()
        self.build()  # курсор возвращается в то же поле, чтобы добавлять подряд

    def _refocus(self, key):
        for e in self._all(self):
            if getattr(e, "focus_key", None) == key and e.winfo_exists():
                e.focus_set()
                e.icursor("end")
                return

    def _all(self, w):
        for c in w.winfo_children():
            yield c
            yield from self._all(c)

    def _goal_changed(self, *_):
        self.h["goal"]["name"] = self.goal_var.get()
        self.changed()

    def set_depth(self, new):
        old = self.depth
        if new == old:
            return
        crits, types = self.criteria(), self.types()
        lose = []
        if new < 3 and types:
            lose.append("виды критериев")
        if new < 2 and crits:
            lose.append("критерии")
        if lose and not messagebox.askyesno(APP_TITLE, "При переходе на «%s» будут удалены %s. Продолжить?"
                                            % (LEVEL_TITLES[new], " и ".join(lose))):
            return
        if new == 1:
            self.h["levels"] = []
        elif new == 2:
            for c in crits:
                c["parents"] = [hy.GOAL_ID]
            self.h["levels"] = [{"id": hy.new_id(), "name": LEVEL_NAMES[1][0], "elements": list(crits)}]
        else:
            for c in crits:
                c["parents"] = []
            self.h["levels"] = [{"id": hy.new_id(), "name": LEVEL_NAMES[2][0], "elements": []},
                                {"id": hy.new_id(), "name": LEVEL_NAMES[2][1], "elements": list(crits)}]
        self.h["depth"] = new
        self.editing_type = None
        self.changed()
        self.build()

    def next_step(self):
        problems = []
        if not self.h["goal"]["name"].strip():
            problems.append("Введите цель анализа")
        if len(self.h["alternatives"]) < 2:
            problems.append("Добавьте не менее двух альтернатив")
        if self.depth >= 2 and not self.criteria():
            problems.append("Добавьте хотя бы один критерий")
        if self.depth >= 3 and not self.types():
            problems.append("Добавьте хотя бы один вид критериев")
        if problems:
            messagebox.showwarning(APP_TITLE, "\n".join(problems))
            return
        self.app.go_step(2)
