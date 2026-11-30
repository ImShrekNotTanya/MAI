"""Пункт 3. Матрицы парных сравнений (по образцу версии dev).

Слева — разделы (переключатель), справа — матрицы выбранного раздела:
  «Матрица сравнения видов критериев»;
  «Матрицы сравнения критериев по видам» — у каждой подзаголовок «Вид критериев: X»;
  «Матрицы сравнения альтернатив по критериям» — у каждой «Критерий: X».
У каждой матрицы — «Шкала Саати ▶», «Очистить матрицу» и итог согласованности.
Каждое изменение сразу сохраняется (автосохранение), запоминается и матрица,
с которой работали, чтобы потом продолжить с того же места.
"""

import tkinter as tk
from tkinter import messagebox, ttk

from ... import APP_TITLE
from ...core import ahp
from ...core import hierarchy as hy
from ..theme import C, F, px, px_soft, tk_label
from ..widgets import Card, ScrollableFrame, badge, bind_click, confirm, set_bg, slide_toggle, swap_content

VALUES = [""] + [ahp.format_value(v) for v in ahp.SAATY_VALUES]


def spec_group(spec):
    """Раздел: 0 — верхний уровень, 1 — критерии по видам, 2 — альтернативы."""
    if spec["kind"] == "alternatives":
        return 2
    return 0 if spec["id"] == hy.GOAL_ID else 1


def section_title(group, depth):
    if group == 0:
        return "Матрица сравнения видов критериев" if depth >= 3 else "Матрица сравнения критериев"
    if group == 1:
        return "Матрицы сравнения критериев по видам"
    return "Матрица сравнения альтернатив" if depth <= 1 else "Матрицы сравнения альтернатив по критериям"


def spec_caption(spec):
    """Подзаголовок матрицы, как в dev."""
    if spec["id"] == hy.GOAL_ID:
        return ""
    if spec["kind"] == "alternatives":
        return "Критерий: %s" % spec["parent_name"]
    return "Вид критериев: %s" % spec["parent_name"]


def spec_title(spec, depth=3):
    """Короткое название матрицы для сообщений."""
    return spec_caption(spec) or section_title(spec_group(spec), depth)


def status_of(st):
    """(текст, вид плашки) для состояния матрицы."""
    if st["filled"] == 0:
        return "Не заполнена", "muted"
    if not st["complete"]:
        return "Заполнено %d из %d" % (st["filled"], st["total"]), "warning"
    if st["result"]["consistent"]:
        return "Согласована", "success"
    return "Не согласована", "error"


class MatricesView(tk.Frame):
    """Слева — разделы матриц (переключатель), справа — матрицы выбранного раздела."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.h = app.hierarchy
        self.depth = hy.depth(self.h)
        self.specs = sorted(hy.matrix_specs(self.h), key=spec_group)
        self.groups = []
        for spec in self.specs:
            if spec_group(spec) not in self.groups:
                self.groups.append(spec_group(spec))
        self.blocks = {}
        self.nav = {}
        self.group = None

        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)
        side = Card(self, "Разделы", padding=14)
        side.grid(row=0, column=0, sticky="nsew", padx=(0, 14))
        side.configure(width=px_soft(310))
        side.grid_propagate(False)
        side.pack_propagate(False)
        for g in self.groups:
            self._nav_item(side.body, g)
        ttk.Button(side.body, text="Рассчитать приоритеты →", style="Success.TButton",
                   command=self.to_results).pack(side="bottom", fill="x")

        self.content = tk.Frame(self, bg=C["bg"])
        self.content.grid(row=0, column=1, sticky="nsew")

        # продолжаем с того раздела и той матрицы, где остановились
        start = next((s for s in self.specs if s["id"] == app.current_matrix), None)
        if start is None:
            start = next((s for s, st in app.status()["rows"] if not st["complete"]), None)
        self.show_section(spec_group(start) if start else self.groups[0],
                          scroll_to=start["id"] if start else None)

    # --------------------------------------------------------- разделы
    def _nav_item(self, parent, group):
        item = tk.Frame(parent, bg=C["surface"], highlightthickness=1, highlightbackground=C["border"])
        item.pack(fill="x", pady=4)
        bar = tk.Frame(item, width=4, bg=C["faint"])
        bar.pack(side="left", fill="y")
        texts = tk.Frame(item, bg=C["surface"])
        texts.pack(side="left", fill="x", expand=True, padx=12, pady=10)
        tk_label(texts, section_title(group, self.depth), "body_b", anchor="w", justify="left",
                 wraplength=px_soft(240)).pack(fill="x")
        count = tk_label(texts, "", "small", "muted", anchor="w")
        count.pack(fill="x", pady=(2, 0))
        state = tk_label(texts, "", "small", anchor="w")
        state.pack(fill="x")
        bind_click(item, lambda g=group: self.show_section(g))
        self.nav[group] = (item, bar, count, state)

    def refresh_nav(self):
        rows = [(s, st) for s, st in self.app.status()["rows"]]
        for g, (item, bar, count, state) in self.nav.items():
            sts = [st for s, st in rows if spec_group(s) == g]
            n = len(sts)
            ok = sum(1 for st in sts if st["complete"] and st["result"]["consistent"])
            bad = sum(1 for st in sts if st["complete"] and not st["result"]["consistent"])
            empty = sum(1 for st in sts if st["filled"] == 0)
            count.configure(text="%d %s" % (n, plural(n, "матрица", "матрицы", "матриц")))
            if ok == n:
                color, text = C["success"], "Все согласованы"
            elif bad:
                color, text = C["danger"], "Несогласовано: %d" % bad
            elif empty == n:
                color, text = C["faint"], "Не начато"
            else:
                color, text = C["warning"], "Согласовано %d из %d" % (ok, n)
            state.configure(text=text, fg=color)
            bar.configure(bg=color)
            active = g == self.group
            set_bg(item, C["accent_soft"] if active else C["surface"], skip=(bar,))
            item.configure(highlightbackground=C["accent"] if active else C["border"])

    def show_section(self, group, scroll_to=None):
        same = getattr(self, "group", None) == group
        self.group = group
        self.blocks = {}

        def build(parent):
            self.area = ScrollableFrame(parent, bg=C["bg"])
            self.area.pack(fill="both", expand=True)
            page = self.area.inner
            tk_label(page, section_title(group, self.depth), "h2", anchor="w").pack(fill="x", pady=(0, 8))
            for spec in self.specs:
                if spec_group(spec) == group:
                    block = MatrixBlock(page, self, spec)
                    block.pack(fill="x", pady=(0, 12), padx=(0, 4))
                    self.blocks[spec["id"]] = block

        # без «моргания»; прокрутка сохраняется, если раздел тот же
        swap_content(self.content, build, keep_scroll=same and not scroll_to)
        self.refresh_nav()
        if scroll_to in self.blocks:
            self.after(150, lambda: self.winfo_exists() and scroll_to in self.blocks
                       and self.area.scroll_to(self.blocks[scroll_to]))

    def mark_current(self, spec_id):
        if self.app.current_matrix != spec_id:
            self.app.set_current_matrix(spec_id)

    def to_results(self):
        rows = self.app.status()["rows"]
        incomplete = [spec for spec, st in rows if not st["complete"]]
        bad = [spec for spec, st in rows if st["complete"] and not st["result"]["consistent"]]
        if not incomplete and not bad:
            self.app.go_step(4)
            return
        lines = []
        if incomplete:
            lines.append("Не все матрицы сравнений заполнены:\n" +
                         "\n".join("• " + spec_title(sp, self.depth) for sp in incomplete))
        if bad:
            lines.append("Несогласованы матрицы (ОС > %.2f):\n" % ahp.CR_THRESHOLD +
                         "\n".join("• " + spec_title(sp, self.depth) for sp in bad))
        messagebox.showwarning(APP_TITLE, "\n\n".join(lines))
        first = (bad or incomplete)[0]
        self.mark_current(first["id"])
        self.show_section(spec_group(first), scroll_to=first["id"])


def plural(n, one, few, many):
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


class MatrixBlock(tk.Frame):
    """Одна матрица: подзаголовок, кнопки, сетка оценок, согласованность."""

    def __init__(self, parent, view, spec):
        super().__init__(parent, bg=C["surface"], highlightthickness=1, highlightbackground=C["border"])
        self.view = view
        self.app = view.app
        self.spec = spec
        body = tk.Frame(self, bg=C["surface"])
        body.pack(fill="x", padx=16, pady=14)

        head = tk.Frame(body, bg=C["surface"])
        head.pack(fill="x")
        tools = tk.Frame(body, bg=C["surface"])
        ttk.Button(tools, text="Очистить матрицу", style="ToolDanger.TButton",
                   command=self.clear).pack(side="right")
        self.scale_btn = ttk.Button(tools, text="Шкала Саати ▶", style="Tool.TButton", command=self.toggle_scale)
        self.scale_btn.pack(side="right", padx=(0, 6))
        caption = spec_caption(spec)
        title = tk_label(head, caption, "h3", anchor="w") if caption else tk.Frame(head, bg=C["surface"])
        title.pack(side="left")
        self.badge_holder = tk.Frame(head, bg=C["surface"])
        self.badge_holder.pack(side="left", padx=(10, 0))

        def place_tools(event=None):
            """Кнопки в строке заголовка, а если не помещаются (крупный масштаб) — строкой ниже."""
            need = title.winfo_reqwidth() + self.badge_holder.winfo_reqwidth() + tools.winfo_reqwidth() + px(24)
            target = head if body.winfo_width() >= need else body
            current = tools.pack_info()["in"] if tools.winfo_manager() == "pack" else None
            if current is target:
                return
            if target is head:
                tools.pack(in_=head, side="right")
            else:
                tools.pack(in_=body, fill="x", pady=(6, 0), after=head)

        body.bind("<Configure>", place_tools, add="+")
        place_tools()

        # шкала раскрывается плавно: scale_clip — «окно» переменной высоты
        self.body = body
        self.scale_clip = tk.Frame(body, bg=C["surface"], height=1)
        self.scale_box = tk.Frame(self.scale_clip, bg=C["stripe"])
        self.scale_box.pack(fill="x", anchor="n")
        self.scale_text = tk_label(
            self.scale_box, "1 — равная важность;  3 — умеренное превосходство;  5 — существенное "
                            "превосходство;  7 — значительное превосходство;  9 — абсолютное "
                            "превосходство;  2, 4, 6, 8 — промежуточные значения;  1/x — важнее элемент "
                            "столбца.", "small", anchor="w", justify="left", autowrap=True, bg=C["stripe"])
        self.scale_text.pack(fill="x", padx=10, pady=8)

        self.grid_frame = tk.Frame(body, bg=C["surface"])
        self.grid_frame.pack(anchor="w", pady=(10, 0))
        self._build_grid()

        self.result_box = tk.Frame(body, bg=C["surface"])
        self.result_box.pack(fill="x", pady=(10, 0))
        self.refresh(notify=False)

    # ------------------------------------------------------------- сетка
    def _build_grid(self):
        parent = self.grid_frame
        for w in parent.winfo_children():
            w.destroy()
        items = self.spec["items"]
        values = self.app.matrix_values(self.spec["id"])
        self.cells = {}
        self.recips = {}
        tk.Label(parent, text="", bg=C["surface"]).grid(row=0, column=0)
        for j, (_, name) in enumerate(items):
            tk.Label(parent, text=name, font=F["small_b"], fg=C["text"], bg=C["stripe"], wraplength=px(110),
                     justify="center", padx=6, pady=6).grid(row=0, column=j + 1, sticky="nsew", padx=1, pady=1)
        for i, (aid, aname) in enumerate(items):
            tk.Label(parent, text=aname, font=F["small_b"], fg=C["text"], bg=C["stripe"], anchor="e",
                     wraplength=px(180), justify="right", padx=10).grid(row=i + 1, column=0, sticky="nsew",
                                                                      padx=1, pady=1)
            for j, (bid, _) in enumerate(items):
                if i == j:
                    tk.Label(parent, text="1", font=F["body_b"], fg=C["faint"], bg=C["stripe"],
                             width=7, pady=6).grid(row=i + 1, column=j + 1, sticky="nsew", padx=1, pady=1)
                elif i < j:
                    current = hy.get_judgment(values, aid, bid)
                    var = tk.StringVar(value=ahp.format_value(current))
                    box = ttk.Combobox(parent, textvariable=var, values=VALUES, width=6, state="readonly",
                                       justify="center",
                                       style="Filled.TCombobox" if current is not None else "Cell.TCombobox")
                    box.grid(row=i + 1, column=j + 1, padx=3, pady=3)
                    box.bind("<<ComboboxSelected>>",
                             lambda e, a=aid, b=bid, v=var, w=box: self._changed(a, b, v, w))
                    box.bind("<FocusIn>", lambda e: self.view.mark_current(self.spec["id"]), add="+")
                    self.cells[(aid, bid)] = box
                else:
                    current = hy.get_judgment(values, aid, bid)
                    lbl = tk.Label(parent, text=ahp.format_value(current) or "·", font=F["body"],
                                   fg=C["muted"], bg=C["surface"], width=7, pady=6)
                    lbl.grid(row=i + 1, column=j + 1, sticky="nsew", padx=1, pady=1)
                    self.recips[(bid, aid)] = lbl

    def _changed(self, a, b, var, widget):
        value = ahp.parse_value(var.get())
        self.app.set_judgment(self.spec["id"], a, b, value)
        self.view.mark_current(self.spec["id"])
        # стиль меняется сразу, выделение снимается — выбранный балл тёмный без задержки
        widget.configure(style="Filled.TCombobox" if value is not None else "Cell.TCombobox")
        widget.selection_clear()
        widget.icursor("end")
        recip = self.recips.get((a, b))
        if recip is not None:
            recip.configure(text=ahp.format_value(1 / value) if value else "·")
        self.refresh()

    # ----------------------------------------------------------- кнопки
    def toggle_scale(self):
        opened = self.scale_clip.winfo_ismapped() and self.scale_btn.cget("text").endswith("▼")
        if opened:
            self.scale_btn.configure(text="Шкала Саати ▶")
            slide_toggle(self.scale_clip, self.scale_box, False)
            return
        self.scale_btn.configure(text="Шкала Саати ▼")
        # перенос текста по ширине блока заранее, чтобы высота была известна до анимации
        self.scale_text.configure(wraplength=max(self.body.winfo_width() - 26, 200))
        if not self.scale_clip.winfo_ismapped():
            self.scale_clip.configure(height=1)
            self.scale_clip.pack_propagate(False)
            self.scale_clip.pack(fill="x", pady=(10, 0), before=self.grid_frame)
        slide_toggle(self.scale_clip, self.scale_box, True)

    def clear(self):
        if not self.app.matrix_values(self.spec["id"]):
            return
        if not confirm(self, "Очистить матрицу?", "Все введённые значения этой матрицы будут удалены.",
                       ok_text="Очистить"):
            return
        ids = [i for i, _ in self.spec["items"]]
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                self.app.set_judgment(self.spec["id"], ids[i], ids[j], None)
        self._build_grid()
        self.refresh()

    # ------------------------------------------------- согласованность
    def refresh(self, notify=True):
        if notify:
            self.view.refresh_nav()
        st = hy.matrix_status(self.spec, self.app.matrix_values(self.spec["id"]))
        for w in self.badge_holder.winfo_children():
            w.destroy()
        text, kind = status_of(st)
        badge(self.badge_holder, text, kind).pack()
        self.configure(highlightbackground=C["danger"] if kind == "error" else C["border"])

        box = self.result_box
        for w in box.winfo_children():
            w.destroy()
        if not st["complete"]:
            return
        r = st["result"]
        ok = r["consistent"]
        line = tk.Frame(box, bg=C["surface"])
        line.pack(fill="x")
        tk.Label(line, text="ОС = %.3f  %s" % (r["cr"], "✓ согласована" if ok else "✗ не согласована"),
                 font=F["small_b"], fg=C["success"] if ok else C["danger"],
                 bg=C["success_soft"] if ok else C["danger_soft"], padx=8, pady=2).pack(side="left")
        tk_label(line, "λmax = %.3f   ·   ИС = %.3f   ·   СИ = %.2f" % (r["lambda_max"], r["ci"], r["ri"]),
                 "small", "muted", autowrap=True).pack(side="left", fill="x", expand=True, padx=(12, 0))
        weights = tk.Frame(box, bg=C["surface"])
        weights.pack(fill="x", pady=(8, 0))
        # сетка: колонка названий по самому длинному, полоса и процент рядом
        for i, ((_, name), w) in enumerate(zip(self.spec["items"], r["weights"])):
            tk_label(weights, name, "small", anchor="w").grid(row=i, column=0, sticky="w", pady=1)
            meter = tk.Canvas(weights, width=px_soft(240), height=px(10), bg=C["surface"], highlightthickness=0)
            meter.create_rectangle(0, px(2), px_soft(240), px(9), fill="#E6E9F2", outline="")
            meter.create_rectangle(0, px(2), px_soft(240) * w, px(9), fill=C["accent"], outline="")
            meter.grid(row=i, column=1, padx=px(12))
            tk_label(weights, "%.1f %%" % (w * 100), "small_b", anchor="w").grid(row=i, column=2, sticky="w")
        if not ok:
            pair = ahp.worst_judgment(st["matrix"], r["weights"])
            if pair:
                a, b = self.spec["items"][pair[0]][1], self.spec["items"][pair[1]][1]
                tk_label(box, "Пересмотрите оценку «%s» по сравнению с «%s»." % (a, b),
                         "small_b", "danger", anchor="w").pack(fill="x", pady=(6, 0))
