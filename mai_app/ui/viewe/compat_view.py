"""Раздел «Совместимость экспертных оценок» (роли СуперАдмин и СуперЭксперт)."""

import time
import tkinter as tk
from tkinter import ttk

from ...core import compat
from ...core import hierarchy as hy
from ...core.storage import ROLE_ADMIN, ROLE_SUPER, ROLE_TITLES
from ..theme import C, F, tk_label
from ..theme import px
from ..widgets import Banner, Card, RichSelect, ScrollableFrame, badge, empty_state, swap_content
from .matrices_view import plural


class CompatView(tk.Frame):
    """Сравниваются завершённые проекты разных экспертов с одинаковым названием."""

    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        if app.user["role"] not in (ROLE_ADMIN, ROLE_SUPER):  # защита на случай прямого вызова
            empty_state(self, "Раздел недоступен", "Совместимость экспертных оценок доступна "
                                                   "СуперАдмину и СуперЭксперту.")
            return
        app.flush()
        self.tasks = {t["name"].lower(): t for t in app.store.compat_tasks()}
        if not self.tasks:
            empty_state(self, "Нет завершённых проектов",
                        "Совместимость считается по завершённым проектам разных экспертов с "
                        "одинаковым названием.")
            return
        # по умолчанию проект не выбран: виден только селектор
        current = getattr(app, "compat_task", None)
        if current not in self.tasks:
            current = None

        bar = tk.Frame(self, bg=C["bg"])
        bar.pack(fill="x", pady=(0, 12))
        tk_label(bar, "Проект (задача)", "small_b", "muted", anchor="w").pack(fill="x", pady=(0, 4))
        self.select = RichSelect(bar, self._items(), current, self.show_task, width=560,
                                 placeholder="Выберите проект…")
        self.select.pack(anchor="w")

        area = ScrollableFrame(self, bg=C["bg"])
        area.pack(fill="both", expand=True)
        self.root = area.inner
        if current:
            self.show_task(current)
        else:
            tk_label(self.root, "Выберите проект, чтобы увидеть экспертов и проверить совместимость их "
                                "оценок.", "body", "muted", anchor="w").pack(fill="x", pady=(4, 0))

    def _items(self):
        """Пункты селектора: название, число экспертов, отметка о проверке."""
        users = self.app.store.users()
        items = []
        for key, t in self.tasks.items():
            n = len(t["projects"])
            check = self.app.store.compat_check_for(t)
            if n < 2:
                mark = ("Мало экспертов", "muted")
            elif check:
                mark = ("Проверен ✓", "success")
            else:
                mark = ("Не проверен", "warning")
            sub = "%d %s" % (n, plural(n, "эксперт", "эксперта", "экспертов"))
            if check:
                sub += " · проверка: %s, %s" % (
                    time.strftime("%d.%m.%Y %H:%M", time.localtime(check["at"])),
                    users.get(check["by"], {}).get("name", check["by"]))
            items.append({"key": key, "title": t["name"], "subtitle": sub, "badge": mark})
        return items

    def show_task(self, key):
        self.app.compat_task = key
        swap_content(self.root, lambda page: self._build_task(page, key), keep_scroll=False)

    def _build_task(self, page, key):
        self.page = page
        self.task_info = self.tasks[key]
        self.task = self.task_info["name"]
        self.experts = self._collect(self.task_info["projects"])
        self.check = self.app.store.compat_check_for(self.task_info)
        if self.check:  # показываем сохранённую проверку с тем же выбором экспертов
            for ex in self.experts:
                ex["var"].set(ex["vector"] is not None and ex["pid"] in self.check.get("chosen", []))
        self._experts_card()
        self.result = tk.Frame(page, bg=C["bg"])
        self.result.pack(fill="x", pady=(14, 4))
        if len(self.experts) < 2:
            Banner(self.result, "info", "Недостаточно экспертов",
                   ["По задаче «%s» завершён только один проект. Для проверки совместимости нужны "
                    "проекты как минимум двух экспертов." % self.task]).pack(fill="x")
        elif self.check:
            self.calculate(save=False)
        else:
            Banner(self.result, "info", "Совместимость ещё не проверялась",
                   ["Отметьте экспертов и нажмите «Рассчитать совместимость»."]).pack(fill="x")

    def _collect(self, projects):
        users = self.app.store.users()
        projects = sorted(projects, key=lambda p: p["completed"])
        self.names = [a["name"] for a in projects[0]["hierarchy"]["alternatives"]]
        reference = sorted(n.lower() for n in self.names)
        owners = [p["owner"] for p in projects]
        experts = []
        for p in projects:
            h = p["hierarchy"]
            data = self.app.store.judgments(p["id"], p["owner"])
            status = hy.overall_status(h, data.get("matrices", {}))
            filled = sum(st["filled"] for _, st in status["rows"])
            total = sum(st["total"] for _, st in status["rows"])
            info = users.get(p["owner"], {})
            name = info.get("name", p["owner"])
            if owners.count(p["owner"]) > 1:
                name += " (%s)" % time.strftime("%d.%m.%Y", time.localtime(p["completed"]))
            same = sorted(a["name"].lower() for a in h["alternatives"]) == reference
            vector = None
            if same and hy.validate(h).ok and status["consistent"]:
                res = hy.synthesize(h, data["matrices"])
                by_name = {a["name"].lower(): res["alternatives"][a["id"]] for a in h["alternatives"]}
                vector = [by_name[n.lower()] for n in self.names]
            experts.append({"pid": p["id"], "login": p["owner"], "name": name,
                            "role": ROLE_TITLES.get(info.get("role"), "—"), "status": status,
                            "same": same, "filled": filled, "total": total, "vector": vector,
                            "var": tk.BooleanVar(value=vector is not None)})
        return experts

    def _experts_card(self):
        card = Card(self.page, "Эксперты задачи «%s»" % self.task,
                    "В расчёт включаются завершённые проекты с этим названием и тем же набором "
                    "альтернатив. Отметьте, чьи оценки сравнивать.")
        card.pack(fill="x")
        button = ttk.Button(card.actions, text="Рассчитать совместимость", style="Accent.TButton",
                            command=self.calculate)
        button.pack(side="right")
        if len(self.experts) < 2:
            button.state(["disabled"])
        if not self.experts:
            tk_label(card.body, "Пока никто из экспертов не начал заполнять матрицы этого проекта.",
                     "body", "muted", anchor="w").pack(fill="x")
            return
        table = tk.Frame(card.body, bg=C["surface"])
        table.pack(fill="x")
        for col, (title, weight) in enumerate((("", 0), ("Эксперт", 3), ("Роль", 2), ("Заполнение", 2),
                                               ("Состояние", 2))):
            table.columnconfigure(col, weight=weight)
            tk.Label(table, text=title, font=F["small_b"], fg=C["muted"], bg=C["stripe"], anchor="w",
                     padx=10, pady=6).grid(row=0, column=col, sticky="nsew")
        for r, ex in enumerate(self.experts, start=1):
            cb = ttk.Checkbutton(table, variable=ex["var"])
            cb.grid(row=r, column=0, padx=10, pady=4)
            if ex["vector"] is None:
                cb.state(["disabled"])
            tk_label(table, ex["name"], "body_b", anchor="w").grid(row=r, column=1, sticky="w", padx=10)
            tk_label(table, ex["role"], "body", "muted", anchor="w").grid(row=r, column=2, sticky="w", padx=10)
            tk_label(table, "%d из %d суждений" % (ex["filled"], ex["total"]), "body", anchor="w").grid(
                row=r, column=3, sticky="w", padx=10)
            if ex["vector"] is not None:
                b = badge(table, "Готов к сравнению", "success")
            elif not ex["same"]:
                b = badge(table, "Другой набор альтернатив", "warning")
            elif ex["status"]["complete"]:
                b = badge(table, "Есть несогласованные матрицы", "error")
            else:
                b = badge(table, "Заполнение не завершено", "warning")
            b.grid(row=r, column=4, sticky="w", padx=10)

    # ------------------------------------------------------------ расчёт
    def calculate(self, save=True):
        for w in self.result.winfo_children():
            w.destroy()
        chosen = [e for e in self.experts if e["vector"] is not None and e["var"].get()]
        if len(chosen) < 2:
            Banner(self.result, "info", "Недостаточно данных для проверки совместимости",
                   ["Нужны итоговые оценки как минимум двух экспертов с полностью заполненными и "
                    "согласованными матрицами (выбрано: %d)." % len(chosen)]).pack(fill="x")
            return
        names = self.names
        vectors = [e["vector"] for e in chosen]
        kend = compat.kendall(vectors)
        comp = compat.compatibility(vectors)
        if save:
            self.check = {"projects": sorted(p["id"] for p in self.task_info["projects"]),
                          "chosen": [e["pid"] for e in chosen], "by": self.app.user["login"],
                          "at": time.time(), "W": kend["W"], "kendall_ok": kend["consistent"],
                          "compat_ok": comp["all_compatible"]}
            self.app.store.save_compat_check(self.task, self.check)
            self.select.set_items(self._items())
        who = self.app.store.users().get(self.check["by"], {}).get("name", self.check["by"])
        tk_label(self.result, "✓ Проверено: %s, %s" % (
            who, time.strftime("%d.%m.%Y %H:%M", time.localtime(self.check["at"]))),
            "small_b", "success", anchor="w").pack(fill="x", pady=(0, 8))

        tabs = ttk.Notebook(self.result)
        tabs.pack(fill="x")
        tabs.add(self._kendall_tab(tabs, chosen, names, kend), text="Коэффициент конкордации Кендалла")
        tabs.add(self._compat_tab(tabs, chosen, names, comp), text="Индекс совместимости")
        tabs.add(self._integral_tab(tabs, names), text="Гистограмма интегральных оценок")

    def _integral_tab(self, notebook, names):
        """Итоговые приоритеты альтернатив у всех участников проекта (Эксперты,
        СуперЭксперты, СуперАдмин), сгруппированно по альтернативам, в процентах."""
        frame, body = self._tab(notebook)
        people = [e for e in self.experts if e["vector"] is not None]
        tk_label(body, "Интегральные (итоговые) приоритеты альтернатив по каждому участнику проекта "
                       "«%s», %%" % self.task, "small_b", "muted", anchor="w", justify="left",
                 autowrap=True).pack(fill="x", pady=(0, 6))
        if not people:
            tk_label(body, "Нет участников с завершёнными и согласованными матрицами.", "body", "muted",
                     anchor="w").pack(fill="x")
            return frame
        series = [("%s (%s)" % (e["name"], e["role"]), SERIES_PALETTE[i % len(SERIES_PALETTE)],
                   [v * 100 for v in e["vector"]]) for i, e in enumerate(people)]
        grouped_bars(body, names, series).pack(fill="both", expand=True)
        return frame

    def _tab(self, notebook):
        frame = tk.Frame(notebook, bg=C["surface"])
        inner = tk.Frame(frame, bg=C["surface"])
        inner.pack(fill="both", expand=True, padx=18, pady=16)
        return frame, inner

    def _kendall_tab(self, notebook, chosen, names, k):
        frame, body = self._tab(notebook)
        if k["consistent"] is None:
            Banner(body, "warning", "Значимость W не проверяется",
                   ["Для критерия Фишера нужно ν1 = n − 1 − 2/m > 0 (n — число альтернатив, "
                    "m — число экспертов). Увеличьте число экспертов или альтернатив."]).pack(fill="x")
        elif k["consistent"]:
            Banner(body, "success", "Мнения экспертов в достаточной степени согласованы",
                   ["W = %.3f ≥ W крит = %.3f — экспертные оценки могут быть положены в основу "
                    "дальнейших расчётов." % (k["W"], k["W_crit"])]).pack(fill="x")
        else:
            Banner(body, "error", "Согласованность мнений экспертов недостаточна",
                   ["W = %.3f < W крит = %.3f — рекомендуется повторная экспертиза или обсуждение "
                    "расхождений." % (k["W"], k["W_crit"])]).pack(fill="x")

        stats = tk.Frame(body, bg=C["surface"])
        stats.pack(fill="x", pady=(14, 10))
        values = [("m (экспертов)", "%d" % k["m"]), ("n (альтернатив)", "%d" % k["n"]),
                  ("S", "%.2f" % k["S"]), ("W", "%.3f" % k["W"]),
                  ("ν1", "%.2f" % k["nu1"]), ("ν2", "%.2f" % k["nu2"])]
        if k["W_crit"] is not None:
            values += [("F крит (α = 0,05)", "%.3f" % k["F_crit"]), ("W крит", "%.3f" % k["W_crit"])]
        for title, value in values:
            cell = tk.Frame(stats, bg=C["surface"])
            cell.pack(side="left", padx=(0, 26))
            tk_label(cell, title, "small", "muted", anchor="w").pack(fill="x")
            tk_label(cell, value, "h2", anchor="w").pack(fill="x")

        tk_label(body, "Гистограмма сумм рангов по альтернативам (пунктир — средняя сумма "
                       "m(n + 1)/2; чем ближе столбцы к ней, тем сильнее расходятся мнения)",
                 "small_b", "muted", anchor="w", justify="left", autowrap=True).pack(fill="x", pady=(4, 6))
        histogram(body, names, k["sums"], ref=k["mean"], ref_label="средняя %s" % fmt_num(k["mean"]),
                  colors=[C["accent"]] * len(names), fmt=fmt_num).pack(fill="x", pady=(0, 14))

        tk_label(body, "Таблица 3. Определение коэффициента конкордации (ранг 1 — наиболее "
                       "предпочтительная альтернатива)", "small_b", "muted", anchor="w").pack(fill="x", pady=(4, 6))
        cols = ["alt"] + ["e%d" % i for i in range(len(chosen))] + ["sum", "dev", "sq"]
        tree = ttk.Treeview(body, columns=cols, show="headings", height=len(names) + 1)
        tree.heading("alt", text="Варианты", anchor="w")
        tree.column("alt", width=200, anchor="w")
        for i, e in enumerate(chosen):
            tree.heading("e%d" % i, text=e["name"])
            tree.column("e%d" % i, width=110, anchor="center")
        for col, title in (("sum", "Сумма рангов"), ("dev", "Отклонение от средней"), ("sq", "Квадрат отклонения")):
            tree.heading(col, text=title)
            tree.column(col, width=150, anchor="center")
        tree.tag_configure("total", font=F["body_b"], background=C["stripe"])
        fmt = lambda x: ("%d" % x) if abs(x - round(x)) < 1e-9 else ("%.1f" % x)
        for i, name in enumerate(names):
            tree.insert("", "end", values=[name] + [fmt(k["ranks"][j][i]) for j in range(len(chosen))] +
                        [fmt(k["sums"][i]), fmt(k["deviations"][i]), fmt(k["squares"][i])])
        tree.insert("", "end", values=["(сумма)"] + ["—"] * len(chosen) +
                    [fmt(sum(k["sums"])), "—", fmt(k["S"])], tags=("total",))
        tree.pack(fill="x")
        tk_label(body, "Средняя сумма рангов m(n + 1)/2 = %s.  W = 12S / (m²(n³ − n)).  "
                       "Значение W изменяется от 0 (согласованность отсутствует) до 1 (ранжировки совпадают)."
                 % fmt(k["mean"]), "small", "muted", anchor="w", justify="left",
                 autowrap=True).pack(fill="x", pady=(8, 0))
        return frame

    def _compat_tab(self, notebook, chosen, names, c):
        frame, body = self._tab(notebook)
        bad = [e["name"] for e, ok in zip(chosen, c["compatible"]) if not ok]
        if c["all_compatible"]:
            Banner(body, "success", "Расхождения во мнениях экспертов незначительны",
                   ["ИСовм < %.1f для всех экспертов. В качестве результата экспертизы принимается "
                    "обобщённый вектор приоритетов." % compat.COMPAT_THRESHOLD]).pack(fill="x")
        else:
            Banner(body, "error", "Оценки части экспертов несовместимы с групповой",
                   ["ИСовм ≥ %.1f: %s. Требуются дополнительные меры — повторная оценка или "
                    "исключение несовместимых оценок." % (compat.COMPAT_THRESHOLD, ", ".join(bad))]).pack(fill="x")

        tk_label(body, "ИСовм = eᵀ(A ∘ Bᵀ)e / n², где A = {ρi/ρj} — по обобщённому вектору "
                       "(среднее геометрическое), B = {ρik/ρjk} — по вектору k-го эксперта.",
                 "small", "muted", anchor="w", justify="left", autowrap=True).pack(fill="x", pady=(12, 8))

        tk_label(body, "Гистограмма индекса совместимости по экспертам (пунктир — порог %.1f)"
                 % compat.COMPAT_THRESHOLD, "small_b", "muted", anchor="w").pack(fill="x", pady=(4, 6))
        histogram(body, [e["name"] for e in chosen], c["indices"], ref=compat.COMPAT_THRESHOLD,
                  ref_label="порог %.1f" % compat.COMPAT_THRESHOLD,
                  colors=[C["success"] if ok else C["danger"] for ok in c["compatible"]],
                  fmt=lambda v: "%.3f" % v, floor=1.0).pack(fill="x", pady=(0, 14))

        cols = ["alt"] + ["e%d" % i for i in range(len(chosen))] + ["group"]
        tree = ttk.Treeview(body, columns=cols, show="headings", height=len(names) + 1)
        tree.heading("alt", text="Альтернатива", anchor="w")
        tree.column("alt", width=200, anchor="w")
        for i, e in enumerate(chosen):
            tree.heading("e%d" % i, text=e["name"])
            tree.column("e%d" % i, width=120, anchor="center")
        tree.heading("group", text="Обобщённый вектор")
        tree.column("group", width=160, anchor="center")
        tree.tag_configure("total", font=F["body_b"], background=C["stripe"])
        tree.tag_configure("bad", font=F["body_b"], foreground=C["danger"], background=C["danger_soft"])
        for i, name in enumerate(names):
            tree.insert("", "end", values=[name] + ["%.3f" % e["vector"][i] for e in chosen] +
                        ["%.3f" % c["group"][i]])
        tree.insert("", "end", values=["ИСовм"] + ["%.3f %s" % (x, "✓" if ok else "✗")
                                                   for x, ok in zip(c["indices"], c["compatible"])] + ["—"],
                    tags=("total" if c["all_compatible"] else "bad",))
        tree.pack(fill="x")
        return frame


def fmt_num(x):
    return ("%d" % x) if abs(x - round(x)) < 1e-9 else ("%.1f" % x)


def histogram(parent, labels, values, ref, ref_label, colors, fmt, floor=0.0):
    """Гистограмма на Canvas: столбцы со значениями, сетка по оси Y и пунктирная
    опорная линия (средняя сумма рангов или порог ИСовм). floor — нижняя
    граница оси (для ИСовм значения начинаются от 1)."""
    canvas = tk.Canvas(parent, height=px(250), bg=C["surface"], highlightthickness=0)

    def draw(_=None):
        c = canvas
        c.delete("all")
        w, h = max(c.winfo_width(), 300), max(c.winfo_height(), 200)
        left, right, top, bottom = px(56), px(16), px(22), px(44)
        plot_w, plot_h = w - left - right, h - top - bottom
        vmax = max(list(values) + [ref]) * 1.12
        vmin = min(floor, min(values))
        span = (vmax - vmin) or 1

        def y_of(v):
            return top + plot_h - plot_h * (v - vmin) / span

        for k in range(5):
            v = vmin + span * k / 4
            y = y_of(v)
            c.create_line(left, y, left + plot_w, y, fill=C["border"], dash=(3, 3) if k else ())
            c.create_text(left - px(8), y, text=fmt(v), anchor="e", font=F["small"], fill=C["muted"])
        slot = plot_w / max(len(values), 1)
        bar_w = min(slot * 0.55, px(80))
        for i, (name, v) in enumerate(zip(labels, values)):
            cx = left + slot * (i + 0.5)
            y = y_of(v)
            c.create_rectangle(cx - bar_w / 2, y, cx + bar_w / 2, y_of(vmin), fill=colors[i], outline="")
            c.create_text(cx, y - px(9), text=fmt(v), font=F["small_b"], fill=C["text"])
            c.create_text(cx, top + plot_h + px(8), text=name, anchor="n", width=max(slot - 6, px(40)),
                          justify="center", font=F["small"], fill=C["text"])
        ry = y_of(ref)
        c.create_line(left, ry, left + plot_w, ry, fill=C["warning"], width=2, dash=(6, 4))
        c.create_text(left + plot_w, ry - px(8), text=ref_label, anchor="e", font=F["small_b"],
                      fill=C["warning"])

    canvas.bind("<Configure>", draw)
    return canvas


# категориальная палитра участников (в фиксированном порядке)
SERIES_PALETTE = ["#4F6BED", "#2A9488", "#D9733A", "#8E5CD9", "#C9A227", "#3FA7D6",
                  "#D65A87", "#6B8E3A", "#8C6D52", "#7F8794"]


def grouped_bars(parent, groups, series):
    """Сгруппированная столбчатая диаграмма (grouped bar chart) на Canvas.

    groups — подписи групп по оси X (альтернативы); series — [(участник, цвет,
    значения в процентах по группам)]. Ось Y — от 0 до 100 %, над каждым
    столбцом — его значение, снизу — легенда участников."""
    holder = tk.Frame(parent, bg=C["surface"])
    canvas = tk.Canvas(holder, height=px(380), bg=C["surface"], highlightthickness=0)
    canvas.pack(fill="x")
    legend = tk.Frame(holder, bg=C["surface"])
    legend.pack(fill="x", pady=(px(6), 0))
    for name, color, _ in series:
        item = tk.Frame(legend, bg=C["surface"])
        item.pack(side="left", padx=(0, px(18)), pady=2)
        tk.Frame(item, bg=color, width=px(12), height=px(12)).pack(side="left", padx=(0, px(6)))
        tk_label(item, name, "small").pack(side="left")

    def draw(_=None):
        c = canvas
        c.delete("all")
        w, h = max(c.winfo_width(), 300), max(c.winfo_height(), 240)
        left, right, top, bottom = px(78), px(16), px(26), px(46)
        plot_w, plot_h = w - left - right, h - top - bottom

        def y_of(v):
            return top + plot_h - plot_h * v / 100.0

        for k in range(6):  # ось Y: 0, 20, … 100 %
            v = k * 20
            y = y_of(v)
            c.create_line(left, y, left + plot_w, y, fill=C["border"], dash=(3, 3) if k else ())
            c.create_text(left - px(8), y, text="%d%%" % v, anchor="e", font=F["small"], fill=C["muted"])
        c.create_text(px(14), top + plot_h / 2, text="Приоритет, %", angle=90, font=F["small"],
                      fill=C["muted"])
        slot = plot_w / max(len(groups), 1)
        inner = slot * 0.8
        bar = min(inner / max(len(series), 1), px(46))
        start = (slot - bar * len(series)) / 2
        for gi, group in enumerate(groups):
            x0 = left + slot * gi + start
            for si, (_, color, values) in enumerate(series):
                v = values[gi]
                bx = x0 + si * bar
                c.create_rectangle(bx + 1, y_of(v), bx + bar - 1, y_of(0), fill=color, outline="")
                c.create_text(bx + bar / 2, y_of(v) - px(8), text="%.1f%%" % v, font=F["small_b"],
                              fill=C["text"])
            c.create_text(left + slot * (gi + 0.5), top + plot_h + px(8), text=group, anchor="n",
                          width=max(slot - 8, px(40)), justify="center", font=F["small"], fill=C["text"])

    canvas.bind("<Configure>", draw)
    return holder
