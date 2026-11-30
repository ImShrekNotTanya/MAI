"""Хранение данных в JSON-файлах

data/
  users.json                      учётные записи и роли
  projects/<id>.json              проекты (иерархии); у каждого проекта один автор
  judgments/<id>/<login>.json     матрицы парных сравнений автора проекта
  state/<login>.json              где пользователь остановился (автовозврат)

Каталог задаётся переменной окружения MAI_DATA_DIR, по умолчанию — папка
data рядом с программой (или рядом с .exe при сборке PyInstaller).
"""

import copy
import hashlib
import json
import os
import secrets
import sys
import tempfile
import time
from pathlib import Path

from .hierarchy import empty_hierarchy, new_id, validate

ROLE_ADMIN = "admin"
ROLE_SUPER = "super"
ROLE_EXPERT = "expert"
ROLE_TITLES = {ROLE_ADMIN: "СуперАдмин", ROLE_SUPER: "СуперЭксперт", ROLE_EXPERT: "Эксперт"}

# Разделы приложения и роли, которым они доступны
SECTION_CALC = "calc"
SECTION_RESULTS = "results"
SECTION_COMPAT = "compat"
SECTION_ACCESS = {
    ROLE_ADMIN: (SECTION_CALC, SECTION_RESULTS, SECTION_COMPAT),
    ROLE_SUPER: (SECTION_CALC, SECTION_RESULTS, SECTION_COMPAT),
    ROLE_EXPERT: (SECTION_CALC, SECTION_RESULTS),
}


def default_data_dir():
    if os.environ.get("MAI_DATA_DIR"):
        return Path(os.environ["MAI_DATA_DIR"])
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent / "data"
    return Path(__file__).resolve().parents[2] / "data"


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return default


def write_json(path, obj):
    """Атомарная запись: при сбое старый файл остаётся целым."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def hash_password(password, salt=None):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), 120_000)
    return salt, digest.hex()


def _safe(login):
    return "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in login)


class Store:
    def __init__(self, root=None):
        self.root = Path(root) if root else default_data_dir()
        self.root.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------------- users
    @property
    def _users_path(self):
        return self.root / "users.json"

    def users(self):
        return read_json(self._users_path, {})

    def has_users(self):
        return bool(self.users())

    def create_user(self, login, name, password, role):
        login = login.strip()
        users = self.users()
        if not login:
            raise ValueError("Укажите логин.")
        if login.lower() in (u.lower() for u in users):
            raise ValueError("Пользователь с таким логином уже существует.")
        if len(password) < 4:
            raise ValueError("Пароль должен содержать не менее 4 символов.")
        salt, digest = hash_password(password)
        users[login] = {"name": name.strip() or login, "role": role, "salt": salt,
                        "hash": digest, "created": time.time()}
        write_json(self._users_path, users)
        return self.user(login)

    def user(self, login):
        data = self.users().get(login)
        if not data:
            return None
        return {"login": login, "name": data["name"], "role": data["role"]}

    def set_role(self, login, role):
        users = self.users()
        if login not in users or role not in ROLE_TITLES:
            raise ValueError("Неизвестный пользователь или роль.")
        users[login]["role"] = role
        if not any(u["role"] == ROLE_ADMIN for u in users.values()):
            raise ValueError("Должен остаться хотя бы один СуперАдмин.")
        write_json(self._users_path, users)

    def authenticate(self, login, password):
        users = self.users()
        match = next((u for u in users if u.lower() == login.strip().lower()), None)
        if not match:
            return None
        data = users[match]
        _, digest = hash_password(password, data["salt"])
        if not secrets.compare_digest(digest, data["hash"]):
            return None
        self._ensure_admin()
        return self.user(match)

    def _ensure_admin(self):
        """Данные из прежних версий: СуперАдмина нет — им становится первый СуперЭксперт
        (раньше первая учётная запись создавалась с этой ролью)."""
        users = self.users()
        supers = [lg for lg, u in users.items() if u["role"] == ROLE_SUPER]
        if supers and not any(u["role"] == ROLE_ADMIN for u in users.values()):
            first = min(supers, key=lambda lg: users[lg].get("created", 0))
            users[first]["role"] = ROLE_ADMIN
            write_json(self._users_path, users)

    # ------------------------------------------------------------- projects
    def _project_path(self, pid):
        return self.root / "projects" / ("%s.json" % pid)

    def projects(self):
        folder = self.root / "projects"
        items = []
        if folder.exists():
            for path in folder.glob("*.json"):
                data = read_json(path, None)
                if data:
                    items.append(data)
        items.sort(key=lambda p: p.get("created", 0))
        return items

    def project(self, pid):
        return read_json(self._project_path(pid), None) if pid else None

    def create_project(self, name, owner, hierarchy=None):
        """hierarchy — иерархия шаблона (копируется); матрицы нового проекта пустые."""
        project = {"id": new_id(), "name": name.strip() or "Новый проект", "owner": owner,
                   "created": time.time(), "updated": time.time(), "completed": None,
                   "hierarchy": copy.deepcopy(hierarchy) if hierarchy else empty_hierarchy()}
        self.save_project(project)
        return project

    def projects_in_progress(self, login):
        """Незавершённые проекты пользователя (раздел «Расчёт МАИ»)."""
        return [p for p in self.projects() if p.get("owner") == login and not p.get("completed")]

    def finished_projects_for(self, user):
        """Завершённые проекты, которые видит пользователь в «Результатах анализа»:
        Эксперт — свои, СуперЭксперт — свои и экспертов, СуперАдмин — все."""
        users = self.users()
        role = user["role"]
        items = []
        for p in self.projects():
            if not p.get("completed"):
                continue
            owner = p.get("owner")
            if (role == ROLE_ADMIN or owner == user["login"] or
                    (role == ROLE_SUPER and users.get(owner, {}).get("role") == ROLE_EXPERT)):
                items.append(p)
        items.sort(key=lambda p: p["completed"], reverse=True)
        return items

    def finished_projects(self):
        return [p for p in self.projects() if p.get("completed")]

    def templates(self):
        """Шаблоны для нового проекта: завершённые проекты с корректной иерархией
        (Пункты 1–2). Одинаковые по названию и структуре объединяются."""
        found = {}
        for p in sorted(self.finished_projects(), key=lambda p: p["completed"], reverse=True):
            h = p["hierarchy"]
            if not validate(h).ok:
                continue
            key = (p["name"].strip().lower(), _signature(h))
            if key in found:
                found[key]["uses"] += 1
            else:
                found[key] = {"name": p["name"].strip(), "hierarchy": h, "uses": 1,
                              "owner": p["owner"], "completed": p["completed"]}
        return list(found.values())

    def complete_project(self, project):
        project["completed"] = time.time()
        self.save_project(project)

    def save_project(self, project):
        project["updated"] = time.time()
        write_json(self._project_path(project["id"]), project)

    def delete_project(self, pid):
        path = self._project_path(pid)
        if path.exists():
            path.unlink()
        folder = self.root / "judgments" / pid
        if folder.exists():
            for f in folder.glob("*.json"):
                f.unlink()
            folder.rmdir()

    # ---------------------------------------------------------- compatibility
    def compat_tasks(self):
        """Задачи для совместимости: завершённые проекты, сгруппированные по
        названию без учёта регистра."""
        groups = {}
        for p in sorted(self.finished_projects(), key=lambda p: p["completed"]):
            name = p["name"].strip()
            groups.setdefault(name.lower(), {"name": name, "projects": []})["projects"].append(p)
        return sorted(groups.values(), key=lambda g: g["name"].lower())

    def compat_checks(self):
        return read_json(self.root / "compat.json", {})

    def save_compat_check(self, name, data):
        checks = self.compat_checks()
        checks[name.strip().lower()] = data
        write_json(self.root / "compat.json", checks)

    def compat_check_for(self, task):
        """Сохранённая проверка, если она сделана по текущему набору проектов задачи."""
        check = self.compat_checks().get(task["name"].lower())
        if check and check.get("projects") == sorted(p["id"] for p in task["projects"]):
            return check
        return None

    # ------------------------------------------------------------ judgments
    def _judgments_path(self, pid, login):
        return self.root / "judgments" / pid / ("%s.json" % _safe(login))

    def judgments(self, pid, login):
        data = read_json(self._judgments_path(pid, login), {})
        data.setdefault("login", login)
        data.setdefault("matrices", {})
        return data

    def save_judgments(self, pid, login, data):
        data["login"] = login
        data["updated"] = time.time()
        write_json(self._judgments_path(pid, login), data)

    def all_judgments(self, pid):
        folder = self.root / "judgments" / pid
        result = {}
        if folder.exists():
            for path in folder.glob("*.json"):
                data = read_json(path, None)
                if data and data.get("login"):
                    result[data["login"]] = data
        return result

    # ---------------------------------------------------------------- state
    def state(self, login):
        return read_json(self.root / "state" / ("%s.json" % _safe(login)), {})

    def save_state(self, login, state):
        write_json(self.root / "state" / ("%s.json" % _safe(login)), state)


def _signature(h):
    """Структура иерархии по названиям (идентификаторы не учитываются)."""
    names = {"goal": h["goal"]["name"].strip().lower()}
    for lvl in h["levels"]:
        for el in lvl["elements"]:
            names[el["id"]] = el["name"].strip().lower()
    levels = tuple(tuple(sorted((names[el["id"]], tuple(sorted(names.get(x, x) for x in el["parents"])))
                                for el in lvl["elements"])) for lvl in h["levels"])
    alts = tuple(sorted(a["name"].strip().lower() for a in h["alternatives"]))
    return (names["goal"], levels, alts)
