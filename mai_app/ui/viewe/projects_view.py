"""Карточки проектов вместо выбора проекта в списке.

«Расчёт МАИ»          — свои незавершённые проекты, процент заполнения, «+ Начать новый проект»;
«Результаты анализа»  — завершённые проекты (видимость зависит от роли, см. Store.finished_projects_for).
"""

import time
import tkinter as tk
from tkinter import ttk

from ...core import hierarchy as hy
from ..theme import C, F, px, tk_label
from ..widgets import PopupMenu, ScrollableFrame, badge, bind_click, empty_state

COLUMNS = 3


def fmt_date(ts):
    return time.strftime("%d.%m.%Y", time.localtime(ts)) if ts else "—"


class ProjectsView(tk.Frame):
    def __init__(self, parent, app, mode):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.mode = mode
        store = app.store
        self.users = store.users()
        if mode == "calc":
            projects = sorted(store.projects_in_progress(app.user["login"]),
                              key=lambda p: p.get("updated", 0), reverse=True)
        else:
            projects = store.finished_projects_for(app.user)

        if mode == "calc":
            bar = tk.Frame(self, bg=C["bg"])
            bar.pack(fill="x", pady=(0, 14))
            ttk.Button(bar, text="+ Начать новый проект", style="Accent.TButton",
                       command=app.new_project).pack(side="left")

        if not projects:
            if mode == "calc":
                empty_state(self, "Нет проектов в процессе заполнения",
                            "Начните новый проект: опишите иерархию задачи выбора и заполните "
                            "матрицы парных сравнений. Завершённые проекты переходят в раздел "
                            "«Результаты анализа».")
            else:
                empty_state(self, "Нет завершённых проектов",
                            "Проект появится здесь, когда все его матрицы будут заполнены и "
                            "согласованы и будет нажата кнопка «Рассчитать приоритеты →».")
            return

        area = ScrollableFrame(self, bg=C["bg"])
        area.pack(fill="both", expand=True)
        if mode == "calc":
            self._grid(area.inner, projects).pack(fill="x")
            return
        # «Результаты анализа»: сверху свои проекты, ниже — чужие, доступные по роли
        login = app.user["login"]
        mine = [p for p in projects if p.get("owner") == login]
        others = [p for p in projects if p.get("owner") != login]
        self._heading(area.inner, "Мои проекты", len(mine))
        if mine:
            self._grid(area.inner, mine).pack(fill="x")
        else:
            tk_label(area.inner, "У вас пока нет завершённых проектов.", "body", "muted",
                     anchor="w").pack(fill="x", pady=(0, 14))
        if others:
            self._heading(area.inner, "Проекты других экспертов", len(others), top=px(10))
            self._grid(area.inner, others).pack(fill="x")

    @staticmethod
    def _heading(parent, title, count, top=0):
        row = tk.Frame(parent, bg=C["bg"])
        row.pack(fill="x", pady=(top, 10))
        tk_label(row, title, "h2").pack(side="left")
        tk_label(row, "  ·  %d" % count, "h2", "muted").pack(side="left")

    def _grid(self, parent, projects):
        grid = tk.Frame(parent, bg=C["bg"])
        for col in range(COLUMNS):
            grid.columnconfigure(col, weight=1, uniform="cards")
        for i, project in enumerate(projects):
            card = self._card(grid, project)
            card.grid(row=i // COLUMNS, column=i % COLUMNS, sticky="nsew", padx=(0, 14), pady=(0, 14))
        return grid

    def _author(self, project):
        return self.users.get(project.get("owner"), {}).get("name", project.get("owner", "—"))

    def _card(self, parent, project):
        card = tk.Frame(parent, bg=C["surface"], highlightthickness=1, highlightbackground=C["border"])
        body = tk.Frame(card, bg=C["surface"])
        body.pack(fill="both", expand=True, padx=18, pady=16)

        top = tk.Frame(body, bg=C["surface"])
        top.pack(fill="x")
        if self.mode == "calc":
            judg = self.app.store.judgments(project["id"], project["owner"])
            percent = hy.progress(project["hierarchy"], judg["matrices"])
            kind = "success" if percent >= 100 else ("info" if percent >= 20 else "warning")
            mark = badge(top, "%d %%" % percent, kind)
        else:
            percent = None
            mark = badge(top, "Завершён", "success")
        mark.pack(side="right", anchor="n")
        tk_label(top, project["name"], "h3", anchor="w", justify="left",
                 wraplength=px(250)).pack(side="left", fill="x", expand=True)

        goal = project["hierarchy"]["goal"]["name"].strip()
        if goal:
            tk_label(body, "Цель: %s" % goal, "small", "muted", anchor="w", justify="left",
                     wraplength=px(300)).pack(fill="x", pady=(4, 0))
        when = ("Начат: %s" % fmt_date(project.get("created")) if self.mode == "calc"
                else "Завершён: %s" % fmt_date(project.get("completed")))
        tk_label(body, when, "body", anchor="w").pack(fill="x", pady=(10, 0))
        tk_label(body, "Автор: %s" % self._author(project), "body", anchor="w").pack(fill="x")

        if percent is not None:
            bar = tk.Canvas(body, height=6, bg=C["stripe"], highlightthickness=0)
            bar.pack(fill="x", pady=(12, 0))
            bar.bind("<Configure>", lambda e, c=bar, p=percent: self._bar(c, p))

        bind_click(card, lambda pid=project["id"]: self.app.open_from_card(pid))
        card.bind("<Enter>", lambda e: self._hover(card, True))
        card.bind("<Leave>", lambda e: self._hover(card, False))

        # «⋯»: в «Расчёт МАИ» — переименовать / удалить свой проект; в «Результатах
        # анализа» — удалить карточку (только СуперАдмин)
        if self.mode == "calc" or self.app.is_admin:
            more = tk.Label(top, text="⋯", font=F["h3"], bg=C["surface"], fg=C["muted"], cursor="hand2",
                            padx=6)
            more.pack(side="right", padx=(0, 6))
            more.bind("<Button-1>", lambda e, p=project, w=more: self._menu(w, p))
            more.bind("<Enter>", lambda e, w=more: w.configure(fg=C["text"]))
            more.bind("<Leave>", lambda e, w=more: w.configure(fg=C["muted"]))
        return card

    @staticmethod
    def _bar(canvas, percent):
        canvas.delete("all")
        w = canvas.winfo_width()
        color = C["success"] if percent >= 100 else C["accent"]
        canvas.create_rectangle(0, 0, w * percent / 100, 6, fill=color, outline="")

    @staticmethod
    def _hover(card, inside):
        card.configure(highlightbackground=C["accent"] if inside else C["border"])

    def _menu(self, anchor, project):
        delete = ("Удалить…", lambda: self.app.delete_project(project), {"danger": True})
        if self.mode == "calc":
            items = [("Переименовать…", lambda: self.app.rename_project(project)), None, delete]
        else:
            items = [delete]
        PopupMenu.below(anchor, items, align="right")
        return "break"

