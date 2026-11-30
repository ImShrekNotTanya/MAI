"""Экран входа и регистрации (многопользовательский режим)."""

import tkinter as tk
from tkinter import ttk

from ...core.storage import ROLE_ADMIN, ROLE_EXPERT
from ..theme import C, tk_label
from ..widgets import logo


class LoginView(tk.Frame):
    def __init__(self, parent, store, on_login):
        super().__init__(parent, bg=C["bg"])
        self.store = store
        self.on_login = on_login
        self.mode = "login" if store.has_users() else "first"

        left = tk.Frame(self, bg=C["sidebar"], width=440)
        left.pack(side="left", fill="y")
        left.pack_propagate(False)
        promo = tk.Frame(left, bg=C["sidebar"])
        promo.place(relx=0.5, rely=0.45, anchor="center")
        logo(promo, 64, bg=C["sidebar"]).pack(anchor="w")
        tk_label(promo, "Расчётный сервис МАИ", "h1", "white", anchor="w").pack(fill="x", pady=(18, 4))
        tk_label(promo, "Десктопное многопользовательское приложение,\nреализующее метод анализа иерархий\nдля поддержки принятия решений",
                 "body", C["sidebar_text"], anchor="w", justify="left").pack(fill="x")
        for line in ("Расчет МАИ для иерархий до 3 уровней", "Контроль согласованности суждений эксперта", "Совместимость оценок экспертов"):
            row = tk.Frame(promo, bg=C["sidebar"])
            row.pack(fill="x", pady=(14 if line.startswith("Построение") else 6, 0))
            tk_label(row, "✓", "body_b", C["success"]).pack(side="left")
            tk_label(row, line, "body", C["sidebar_text"]).pack(side="left", padx=8)

        right = tk.Frame(self, bg=C["bg"])
        right.pack(side="left", fill="both", expand=True)
        self.card = tk.Frame(right, bg=C["surface"], highlightthickness=1,
                             highlightbackground=C["border"])
        self.card.place(relx=0.5, rely=0.5, anchor="center", width=430)
        self.build()

    def build(self):
        for w in self.card.winfo_children():
            w.destroy()
        box = tk.Frame(self.card, bg=C["surface"])
        box.pack(fill="both", padx=36, pady=32)
        titles = {
            "login": ("Вход в систему", "Введите логин и пароль"),
            "register": ("Регистрация", "Новая учётная запись получит роль «Эксперт»"),
            "first": ("Первичная настройка", "Создайте учётную запись СуперАдмина — он "
                                             "назначает роли остальным пользователям"),
        }
        title, sub = titles[self.mode]
        tk_label(box, title, "h1", anchor="w").pack(fill="x")
        tk_label(box, sub, "body", "muted", anchor="w", justify="left", wraplength=350).pack(fill="x", pady=(4, 18))

        self.vars = {}
        fields = [("login", "Логин"), ("password", "Пароль")]
        if self.mode != "login":
            fields = [("name", "ФИО")] + fields + [("password2", "Повторите пароль")]
        first_entry = None
        for key, label in fields:
            tk_label(box, label, "small_b", "muted", anchor="w").pack(fill="x", pady=(8, 4))
            var = tk.StringVar()
            entry = ttk.Entry(box, textvariable=var, show="•" if key.startswith("password") else "")
            entry.pack(fill="x", ipady=2)
            entry.bind("<Return>", lambda e: self.submit())
            self.vars[key] = var
            first_entry = first_entry or entry

        self.error = tk_label(box, "", "small", "danger", anchor="w", justify="left", wraplength=350)
        self.error.pack(fill="x", pady=(10, 0))
        button_text = {"login": "Войти", "register": "Зарегистрироваться",
                       "first": "Создать и войти"}[self.mode]
        ttk.Button(box, text=button_text, style="Accent.TButton", command=self.submit).pack(fill="x", pady=(8, 0))

        if self.mode in ("login", "register"):
            switch = tk.Frame(box, bg=C["surface"])
            switch.pack(pady=(16, 0))
            question, link = (("Нет учётной записи?", "Зарегистрироваться") if self.mode == "login"
                              else ("Уже есть учётная запись?", "Войти"))
            tk_label(switch, question, "small", "muted").pack(side="left")
            lnk = tk_label(switch, link, "small_b", "accent", cursor="hand2")
            lnk.pack(side="left", padx=4)
            lnk.bind("<Button-1>", lambda e: self.switch())
        first_entry.focus_set()

    def switch(self):
        self.mode = "register" if self.mode == "login" else "login"
        self.build()

    def submit(self):
        get = lambda k: self.vars[k].get() if k in self.vars else ""
        try:
            if self.mode == "login":
                user = self.store.authenticate(get("login"), get("password"))
                if not user:
                    raise ValueError("Неверный логин или пароль.")
            else:
                if get("password") != get("password2"):
                    raise ValueError("Пароли не совпадают.")
                role = ROLE_ADMIN if self.mode == "first" else ROLE_EXPERT
                user = self.store.create_user(get("login"), get("name"), get("password"), role)
        except ValueError as exc:
            self.error.configure(text=str(exc))
            return
        self.on_login(user)
