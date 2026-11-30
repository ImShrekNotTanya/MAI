"""Пункт 2. Визуализация иерархии и автоматическая проверка топологии."""

import tkinter as tk
from tkinter import messagebox, ttk

from ... import APP_TITLE
from ...core import hierarchy as hy
from .. import theme
from ..theme import C, F, tk_label
from ..widgets import Banner, Card

# Размеры раскладки при масштабе 100 % (SLOT_W, MIN_SLOT_W, NODE_H, ROW_H, LABEL_W, PAD);
# в draw() они пересчитываются через theme.px под текущий масштаб
BASE_DIMS = (190, 130, 54, 104, 170, 24)


class GraphView(tk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent, bg=C["bg"])
        self.app = app
        self.h = app.hierarchy
        self.v = app.validation()

        self.banner_holder = tk.Frame(self, bg=C["bg"])
        self.banner_holder.pack(fill="x", pady=(0, 12))

        card = Card(self, "Граф иерархии")
        card.pack(fill="both", expand=True)
        self._legend(card.actions)
        holder = tk.Frame(card.body, bg=C["surface"])
        holder.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(holder, bg=C["surface"], highlightthickness=0)
        xs = ttk.Scrollbar(holder, orient="horizontal", command=self.canvas.xview)
        ys = ttk.Scrollbar(holder, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda e: self.draw())
        self.canvas.bind("<ButtonPress-1>", lambda e: self.canvas.scan_mark(e.x, e.y))
        self.canvas.bind("<B1-Motion>", lambda e: self.canvas.scan_dragto(e.x, e.y, gain=1))

        self.check()

    def _legend(self, parent):
        for color, fill, text in ((C["accent"], C["accent"], "Цель"),
                                  (C["accent"], C["surface"], "Критерий"),
                                  (C["alt"], C["alt_soft"], "Альтернатива"),
                                  (C["danger"], C["danger_soft"], "Ошибка структуры")):
            sw = tk.Canvas(parent, width=16, height=12, bg=C["surface"], highlightthickness=0)
            sw.create_rectangle(1, 1, 15, 11, fill=fill, outline=color, width=2)
            sw.pack(side="left", padx=(12, 4))
            tk_label(parent, text, "small", "muted").pack(side="left")

    # ---------------------------------------------------------------- check
    def check(self):
        """Автоматическая проверка: дерево — можно к матрицам, иначе — назад."""
        for w in self.banner_holder.winfo_children():
            w.destroy()
        if self.v.ok:
            self.app.topology_failed = False
            lines = ["Каждый критерий подчинён ровно одному элементу верхнего уровня, "
                     "изолированных элементов нет. Можно переходить к матрицам парных сравнений."]
            Banner(self.banner_holder, "success", "Проверка топологии пройдена: иерархия является деревом",
                   lines + self.v.warnings[:2],
                   [("← К редактированию", lambda: self.app.go_step(1), "TButton"),
                    ("Перейти к матрицам →", lambda: self.app.go_step(3), "Success.TButton")]).pack(fill="x")
            return
        self.app.topology_failed = True
        Banner(self.banner_holder, "error", "Структура не является деревом — переход к матрицам невозможен",
               self.v.errors[:5],
               [("Вернуться к редактированию", lambda: self.app.go_step(1), "Accent.TButton")]).pack(fill="x")
        self.after(150, self._report_failure)

    def _report_failure(self):
        if not self.winfo_exists():
            return
        reasons = "\n".join("• " + e for e in self.v.errors[:8])
        if len(self.v.errors) > 8:
            reasons += "\n• … и ещё %d" % (len(self.v.errors) - 8)
        messagebox.showerror(APP_TITLE, "Проверка топологии не пройдена.\n\nПричины:\n%s\n\n"
                                        "Нажмите «ОК», чтобы вернуться к редактированию иерархии "
                                        "и составить новую структуру." % reasons)
        if self.winfo_exists() and self.app.step == 2:
            self.app.go_step(1)

    # ----------------------------------------------------------------- draw
    def draw(self):
        SLOT_W, MIN_SLOT_W, NODE_H, ROW_H, LABEL_W, PAD = (theme.px(v) for v in BASE_DIMS)
        self.node_h = NODE_H
        c = self.canvas
        c.delete("all")
        lay = hy.layout(self.h)
        pos, width = lay["pos"], lay["width"]
        rows = lay["rows"]
        view_w = max(c.winfo_width(), 400)
        # ширина слота подстраивается под окно, чтобы граф по возможности помещался целиком
        slot_w = max(MIN_SLOT_W, min(SLOT_W, (view_w - LABEL_W - 2 * PAD) / max(width, 1)))
        self.node_w = slot_w - theme.px(20)
        graph_w = width * slot_w
        total_w = max(LABEL_W + graph_w + 2 * PAD, view_w)
        offset = LABEL_W + PAD + max(0, (total_w - LABEL_W - 2 * PAD - graph_w) / 2)
        total_h = rows * ROW_H + 2 * PAD
        bad = self.v.bad_ids

        def center(node_id):
            row, x = pos[node_id]
            return offset + x * slot_w + slot_w / 2, PAD + row * ROW_H + ROW_H / 2

        # полосы уровней
        titles = ["ЦЕЛЬ"] + ["УРОВЕНЬ %d\n%s" % (i + 1, lvl["name"]) for i, lvl in enumerate(self.h["levels"])]
        titles.append("АЛЬТЕРНАТИВЫ")
        for r, title in enumerate(titles):
            y0 = PAD + r * ROW_H
            c.create_rectangle(0, y0, total_w, y0 + ROW_H, fill=C["stripe"] if r % 2 == 0 else C["surface"],
                               outline="")
            c.create_text(PAD, y0 + ROW_H / 2, text=title, anchor="w", width=LABEL_W - 20,
                          fill=C["muted"] if r < len(titles) - 1 else C["alt"], font=F["caps"])
        c.create_line(LABEL_W, PAD, LABEL_W, PAD + rows * ROW_H, fill=C["border"])

        # связи дерева: «гребёнка» от родителя к его потомкам
        kids = {}
        for child, parent in lay["primary"].items():
            if parent is not None:
                kids.setdefault(parent, []).append(child)
        for parent, chs in kids.items():
            px, py = center(parent)
            ys = py + NODE_H / 2
            mid = ys + (ROW_H - NODE_H) / 2
            xs = [center(ch)[0] for ch in chs]
            color = C["faint"]
            c.create_line(px, ys, px, mid, fill=color, width=2)
            c.create_line(min(xs + [px]), mid, max(xs + [px]), mid, fill=color, width=2)
            for ch, cx in zip(chs, xs):
                cy = center(ch)[1] - NODE_H / 2
                c.create_line(cx, mid, cx, cy, fill=C["danger"] if ch in bad else color, width=2,
                              arrow="last", arrowshape=(7, 8, 3))
        # лишние связи (несколько родителей) — красным пунктиром
        for parent, child in lay["extra"]:
            (px, py), (cx, cy) = center(parent), center(child)
            c.create_line(px, py + NODE_H / 2, cx, cy - NODE_H / 2, fill=C["danger"], width=2,
                          dash=(6, 4), arrow="last", arrowshape=(7, 8, 3))

        # шина «листовые критерии → альтернативы»
        alts = self.h["alternatives"]
        leaves = [el["id"] for el in hy.leaf_criteria(self.h) if lay["primary"].get(el["id"])]
        if not self.h["levels"]:  # один уровень: альтернативы подчинены цели
            leaves = [hy.GOAL_ID]
        if alts and leaves:
            bus_y = PAD + (rows - 1) * ROW_H + (ROW_H - NODE_H) / 2 - 12
            lx = [center(l)[0] for l in leaves]
            ax = [center(a["id"])[0] for a in alts]
            for leaf, x in zip(leaves, lx):
                c.create_line(x, center(leaf)[1] + NODE_H / 2, x, bus_y, fill=C["alt"], width=1.5, dash=(3, 3))
            c.create_line(min(lx + ax), bus_y, max(lx + ax), bus_y, fill=C["alt"], width=2)
            for x, a in zip(ax, alts):
                c.create_line(x, bus_y, x, center(a["id"])[1] - NODE_H / 2, fill=C["alt"], width=2,
                              arrow="last", arrowshape=(7, 8, 3))

        # узлы
        self._node(*center(hy.GOAL_ID), self.h["goal"]["name"] or "Цель не задана",
                   "goal", hy.GOAL_ID in bad)
        for lvl in self.h["levels"]:
            for el in lvl["elements"]:
                self._node(*center(el["id"]), el["name"] or "(без названия)", "crit", el["id"] in bad)
        for a in alts:
            self._node(*center(a["id"]), a["name"] or "(без названия)", "alt", a["id"] in bad)

        if not self.h["levels"] and not alts:
            c.create_text(total_w / 2, total_h / 2, text="Иерархия пока пуста — добавьте элементы в Пункте 1",
                          fill=C["muted"], font=F["body"])
        c.configure(scrollregion=(0, 0, total_w, total_h))

    def _node(self, x, y, text, kind, bad):
        c = self.canvas
        fill, outline, fg = {
            "goal": (C["accent"], C["accent"], "white"),
            "crit": (C["surface"], C["accent"], C["text"]),
            "alt": (C["alt_soft"], C["alt"], C["text"]),
        }[kind]
        if bad:
            fill, outline, fg = C["danger_soft"], C["danger"], C["danger"]
        half = self.node_w / 2
        x0, y0, x1, y1 = x - half, y - self.node_h / 2, x + half, y + self.node_h / 2
        _round_rect(c, x0 + 2, y0 + 3, x1 + 2, y1 + 3, 10, fill="#E4E8F1", outline="")  # тень
        _round_rect(c, x0, y0, x1, y1, 10, fill=fill, outline=outline, width=2)
        limit = int((self.node_w - 14) / theme.px(7)) * 2  # не больше двух строк в узле
        if len(text) > limit:
            text = text[:limit - 1].rstrip() + "…"
        c.create_text(x, y, text=text, width=self.node_w - 14, fill=fg, justify="center",
                      font=F["small_b"])


def _round_rect(canvas, x0, y0, x1, y1, r, **kw):
    points = [x0 + r, y0, x1 - r, y0, x1, y0, x1, y0 + r, x1, y1 - r, x1, y1,
              x1 - r, y1, x0 + r, y1, x0, y1, x0, y1 - r, x0, y0 + r, x0, y0]
    return canvas.create_polygon(points, smooth=True, **kw)
