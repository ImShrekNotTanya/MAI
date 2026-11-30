"""Пункт 4. Результаты анализа (по образцу версии dev).

Панель: «График» / «Таблица» / «Диаграмма», переключатель процентов и
абсолютных значений, «Экспорт ▾» (CSV или Excel).
  График    — столбчатые диаграммы на вкладках «Виды критериев», «Критерии», «Альтернативы»;
  Таблица   — таблицы (№, элемент, главный вектор, вектор приоритетов, процент), максимум подсвечен;
  Диаграмма — круговые диаграммы с легендой на тех же вкладках.
Рисуется средствами tkinter, без сторонних библиотек.
"""

import csv
import math
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from ... import APP_TITLE
from ...core import hierarchy as hy
from ...core import xlsx
from ..theme import C, F, px
from ..widgets import Card, PopupMenu, ScrollableFrame, empty_state, swap_content

MODES = (("chart", "График"), ("table", "Таблица"), ("diagram", "Диаграмма"))
# цвет серии для каждого уровня (одна серия — один цвет)
SERIES_COLORS = {"types": "#4F6BED", "criteria": "#2A9488", "alternatives": "#D9733A"}
# категориальная палитра круговых диаграмм — в фиксированном порядке
PIE_COLORS = ["#4F6BED", "#2A9488", "#D9733A", "#8E5CD9", "#C9A227", "#3FA7D6",
              "#D65A87", "#6B8E3A", "#8C6D52", "#7F8794"]


class ResultsView(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.h = app.hierarchy
        ok, reason = app.step_allowed(4)
        if not ok:
            target = 3 if app.validation().ok else 1
            action = (("Перейти к Пункту %d" % target, lambda: app.go_step(target))
                      if app.editing else None)
            empty_state(self, "Результаты пока недоступны", reason, action)
            return
        self.res = hy.synthesize(self.h, app.judg["matrices"])
        self.ranking = sorted(self.h["alternatives"], key=lambda a: -self.res["alternatives"][a["id"]])
        self.series = self._series()
        # режим отображения и проценты запоминаются на время работы программы
        self.mode = getattr(app, "results_mode", "chart")
        self.percent = getattr(app, "results_percent", True)
        self.tab = getattr(app, "results_tab", None)

        self._toolbar()
        self.content = tk.Frame(self, bg=C["bg"])
        self.content.pack(fill="both", expand=True, pady=(14, 0))
        self.render()

    # ------------------------------------------------------------ данные
    def _series(self):
        """Уровни результатов (виды критериев, критерии, альтернативы) из общей
        логики hy.result_tables — те же данные идут в таблицы и в экспорт."""
        self.tables = hy.result_tables(self.h, self.app.judg["matrices"], self.res)
        return [(t["key"], t["tab"], t["title"], [(r["name"], r["priority"]) for r in t["rows"]])
                for t in self.tables]

    def fmt(self, value):
        return "%.2f%%" % (value * 100) if self.percent else "%.4f" % value

    # ------------------------------------------------------------ панель
    def _toolbar(self):
        bar = tk.Frame(self, bg=C["surface"], highlightthickness=1, highlightbackground=C["border"])
        bar.pack(fill="x")
        inner = tk.Frame(bar, bg=C["surface"])
        inner.pack(fill="x", padx=14, pady=10)
        self.mode_buttons = {}
        for key, title in MODES:
            b = ttk.Button(inner, text=title, command=lambda k=key: self.set_mode(k))
            b.pack(side="left", padx=(0, 6))
            self.mode_buttons[key] = b
        self.percent_btn = ttk.Button(inner, command=self.toggle_percent)
        self.percent_btn.pack(side="left", padx=(12, 0))

        export = ttk.Button(inner, text="Экспорт ▾")
        export.configure(command=lambda: PopupMenu.below(
            export, [("CSV (.csv)", lambda: self.export("csv")),
                     ("Excel (.xlsx)", lambda: self.export("xlsx"))], align="right"))
        export.pack(side="right", padx=(0, 6))
        self._sync_toolbar()

    def _sync_toolbar(self):
        for key, b in self.mode_buttons.items():
            b.configure(style="Accent.TButton" if key == self.mode else "TButton")
        self.percent_btn.configure(text="Показать абсолютные значения" if self.percent
                                   else "Показать в процентах")

    def set_mode(self, mode):
        self.mode = self.app.results_mode = mode
        self._sync_toolbar()
        self.render()

    def toggle_percent(self):
        self.percent = self.app.results_percent = not self.percent
        self._sync_toolbar()
        self.render()

    # ---------------------------------------------------------- вывод
    def render(self):
        swap_content(self.content, self._render_into)

    def _render_into(self, parent):
        if self.mode == "table":
            area = ScrollableFrame(parent, bg=C["bg"])
            area.pack(fill="both", expand=True)
            for table in self.tables:
                self._table(area.inner, table).pack(fill="x", pady=(0, 14), padx=(0, 4))
            return
        notebook = ttk.Notebook(parent)
        notebook.pack(fill="both", expand=True)
        selected = 0
        for i, (key, tab, title, data) in enumerate(self.series):
            frame = tk.Frame(notebook, bg=C["surface"])
            notebook.add(frame, text=tab)
            canvas = tk.Canvas(frame, bg=C["surface"], highlightthickness=0)
            canvas.pack(fill="both", expand=True, padx=10, pady=10)
            draw = self._draw_bars if self.mode == "chart" else self._draw_pie
            canvas.bind("<Configure>", lambda e, c=canvas, k=key, t=title, d=data, fn=draw: fn(c, k, t, d))
            if tab == self.tab:
                selected = i
        notebook.select(selected)
        notebook.bind("<<NotebookTabChanged>>", lambda e: self._tab_changed(notebook))

    def _tab_changed(self, notebook):
        # запоминаем и в виде, и в приложении: render() после смены процентов
        # или режима открывает ту же вкладку
        self.tab = self.app.results_tab = notebook.tab(notebook.select(), "text")

    def _table(self, parent, table):
        """Таблица уровня: №, Элемент, Главный вектор, Вектор приоритетов, Процент."""
        card = Card(parent, table["title"])
        rows = table["rows"]
        tree = ttk.Treeview(card.body, columns=[c for c, *_ in TABLE_COLUMNS], show="headings",
                            height=len(rows), selectmode="none")
        for col, text, width, anchor in TABLE_COLUMNS:
            tree.heading(col, text=text, anchor=anchor)
            tree.column(col, width=px(width), anchor=anchor, stretch=(col == "name"))
        tree.tag_configure("max", background=C["success_soft"], foreground=C["success"], font=F["body_b"])
        top = max((r["priority"] for r in rows), default=0)
        for i, row in enumerate(table_cells(rows)):
            tree.insert("", "end", values=row,
                        tags=("max",) if abs(rows[i]["priority"] - top) < 1e-12 else ())
        tree.pack(fill="x")
        return card

    def _draw_bars(self, c, key, title, data):
        """Столбчатая диаграмма: подписи значений над столбцами, сетка по оси Y."""
        c.delete("all")
        w, h = max(c.winfo_width(), 300), max(c.winfo_height(), 260)
        color = SERIES_COLORS[key]
        c.create_text(w / 2, px(22), text=title.upper(), font=F["h3"], fill=C["text"])
        left, right, top, bottom = px(100), px(20), px(60), px(70)
        plot_w, plot_h = w - left - right, h - top - bottom
        vmax = max((v for _, v in data), default=1) or 1
        scale_max = vmax * 1.15
        for k in range(5):  # сетка и подписи оси Y
            val = scale_max * k / 4
            y = top + plot_h - plot_h * k / 4
            c.create_line(left, y, left + plot_w, y, fill=C["border"], dash=(3, 3) if k else ())
            c.create_text(left - px(8), y, text=self.fmt(val), anchor="e", font=F["small"], fill=C["muted"])
        c.create_text(px(16), top + plot_h / 2, text="Приоритет, %" if self.percent else "Значение приоритета",
                      angle=90, font=F["small"], fill=C["muted"])
        n = len(data)
        slot = plot_w / max(n, 1)
        bar_w = min(slot * 0.6, px(90))
        for i, (name, value) in enumerate(data):
            cx = left + slot * (i + 0.5)
            y = top + plot_h - plot_h * value / scale_max
            c.create_rectangle(cx - bar_w / 2, y, cx + bar_w / 2, top + plot_h, fill=color, outline="")
            c.create_text(cx, y - px(10), text=self.fmt(value), font=F["small_b"], fill=C["text"])
            c.create_text(cx, top + plot_h + px(8), text=name, anchor="n", width=max(slot - 6, px(40)),
                          justify="center", font=F["small"], fill=C["text"])

    def _draw_pie(self, c, key, title, data):
        """Круговая диаграмма с легендой «название: значение (процент)»."""
        c.delete("all")
        w, h = max(c.winfo_width(), 300), max(c.winfo_height(), 260)
        c.create_text(w / 2, px(22), text=title.upper(), font=F["h3"], fill=C["text"])
        total = sum(v for _, v in data) or 1
        legend_w = min(px(360), w * 0.42)
        size = min(w - legend_w - px(60), h - px(70))
        cx, cy = px(30) + size / 2, px(50) + (h - px(50)) / 2
        r = size / 2
        start = 90.0
        for i, (name, value) in enumerate(data):
            extent = -360.0 * value / total
            color = PIE_COLORS[i % len(PIE_COLORS)]
            if abs(extent) >= 359.99:
                c.create_oval(cx - r, cy - r, cx + r, cy + r, fill=color, outline=C["surface"], width=2)
            else:
                c.create_arc(cx - r, cy - r, cx + r, cy + r, start=start, extent=extent, fill=color,
                             outline=C["surface"], width=2)
            share = value / total
            if share >= 0.06:  # подпись внутри сектора, если он не слишком мал
                mid = math.radians(start + extent / 2)
                c.create_text(cx + r * 0.62 * math.cos(mid), cy - r * 0.62 * math.sin(mid),
                              text=self.fmt(value), font=F["small_b"], fill="white")
            start += extent
        step = px(26)
        lx, ly = cx + r + px(40), cy - min(len(data) * step, h - px(100)) / 2
        c.create_text(lx, ly - px(24), text="%s (%s)" % (title.split(" (")[0],
                                                     "процент" if self.percent else "значение"),
                      anchor="w", font=F["small_b"], fill=C["muted"])
        for i, (name, value) in enumerate(data):
            y = ly + i * step
            c.create_rectangle(lx, y - px(7), lx + px(14), y + px(7), fill=PIE_COLORS[i % len(PIE_COLORS)],
                               outline="")
            c.create_text(lx + px(22), y, anchor="w", width=legend_w - px(30), font=F["small"], fill=C["text"],
                          text="%s: %s" % (name, self.fmt(value)))

    # ---------------------------------------------------------- экспорт
    def report_rows(self):
        """Отчёт для экспорта: проект, цель и таблицы — как они показаны на экране."""
        rows = [[("Проект", "label"), (self.app.project["name"], "text")],
                [("Цель", "label"), (self.h["goal"]["name"], "text")]]
        for table in self.tables:
            rows.append([])
            rows.append([(table["title"], "title")])
            rows.append([(text, "header") for _, text, _, _ in TABLE_COLUMNS])
            for i, r in enumerate(table["rows"]):
                rows.append([(i + 1, "int"), (r["name"], "text"), (r["main"], "number"),
                             (r["priority"], "number"), (r["priority"], "percent")])
        return rows

    def export(self, fmt):
        name = "%s — результаты.%s" % (self.app.project["name"], fmt)
        types = {"csv": [("CSV", "*.csv")], "xlsx": [("Excel", "*.xlsx")]}[fmt]
        path = filedialog.asksaveasfilename(parent=self, defaultextension="." + fmt, filetypes=types,
                                            initialfile=name)
        if not path:
            return
        try:
            write_report(path, fmt, self.report_rows())
        except OSError as exc:
            messagebox.showerror(APP_TITLE, "Не удалось сохранить файл:\n%s" % exc)
            return
        messagebox.showinfo(APP_TITLE, "Результаты сохранены:\n%s" % path)


# Столбцы таблиц результатов: (ключ, заголовок, ширина, выравнивание)
TABLE_COLUMNS = (("n", "№", 50, "center"), ("name", "Элемент", 300, "w"),
                 ("main", "Главный вектор", 150, "e"), ("priority", "Вектор приоритетов", 170, "e"),
                 ("percent", "Процент", 120, "e"))


def table_cells(rows):
    """Строки таблицы в том виде, как они показаны в интерфейсе и в CSV."""
    return [(i + 1, r["name"], "%.4f" % r["main"], "%.4f" % r["priority"], "%.2f%%" % (r["priority"] * 100))
            for i, r in enumerate(rows)]


def write_report(path, fmt, rows):
    """Записывает отчёт в CSV (значения как на экране) или Excel (числа с
    форматами 0.0000 и 0.00 %, заголовки жирные)."""
    if fmt == "csv":
        text = {"int": lambda v: str(v), "number": lambda v: "%.4f" % v,
                "percent": lambda v: "%.2f%%" % (v * 100)}
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh, delimiter=";")
            for row in rows:
                w.writerow([text.get(kind, str)(value) for value, kind in row])
        return
    styles = {"label": xlsx.HEADER, "title": xlsx.HEADER, "header": xlsx.HEADER,
              "number": xlsx.NUMBER, "percent": xlsx.PERCENT}
    sheet = [[(value, styles.get(kind, xlsx.PLAIN)) for value, kind in row] for row in rows]
    xlsx.write_workbook(path, [("Результаты", sheet, [10, 36, 18, 20, 12])])
