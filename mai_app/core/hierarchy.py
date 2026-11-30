## Модель иерархии, проверка топологии, перечень матриц и синтез приоритетов

"""Иерархия хранится как обычный словарь (удобно для JSON):

    {
      "goal": {"id": "goal", "name": "...", "description": "..."},
      "levels": [
        {"id": "...", "name": "Критерии",
         "elements": [{"id": "...", "name": "...", "description": "...",
                       "parents": ["goal"]}]},
        ...
      ],
      "alternatives": [{"id": "...", "name": "...", "description": "..."}]
    }

Критерии описываются только названием и описанием: временные параметры
не используются. Элементы уровня i подчинены элементам уровня i-1 (для
первого уровня — цели). Альтернативы сравниваются по каждому листовому
критерию (критерию без подкритериев).
"""

import math
import uuid

from . import ahp

GOAL_ID = "goal"


def new_id():
    return uuid.uuid4().hex[:10]


def empty_hierarchy():
    return {"goal": {"id": GOAL_ID, "name": "", "description": ""},
            "levels": [], "alternatives": [], "depth": 3}


def depth(h):
    """Число уровней иерархии (без цели): 1 — только альтернативы,
    2 — критерии и альтернативы, 3 — виды критериев, критерии, альтернативы."""
    return h.get("depth") or len(h["levels"]) + 1


def find_criterion(h, element_id):
    """(индекс уровня, элемент) или (None, None)."""
    for li, level in enumerate(h["levels"]):
        for el in level["elements"]:
            if el["id"] == element_id:
                return li, el
    return None, None


def node_name(h, node_id):
    if node_id == GOAL_ID:
        return h["goal"]["name"] or "Цель"
    _, el = find_criterion(h, node_id)
    if el:
        return el["name"]
    for alt in h["alternatives"]:
        if alt["id"] == node_id:
            return alt["name"]
    return "?"


def level_ids(h, level_index):
    """id элементов уровня; level_index = -1 означает цель."""
    if level_index < 0:
        return [GOAL_ID]
    return [el["id"] for el in h["levels"][level_index]["elements"]]


def children(h, node_id):
    """Элементы следующего уровня, у которых node_id указан родителем."""
    if node_id == GOAL_ID:
        li = -1
    else:
        li, _ = find_criterion(h, node_id)
        if li is None:
            return []
    if li + 1 >= len(h["levels"]):
        return []
    return [el for el in h["levels"][li + 1]["elements"] if node_id in el["parents"]]


def remove_criterion(h, element_id):
    li, el = find_criterion(h, element_id)
    if el is None:
        return
    h["levels"][li]["elements"].remove(el)
    if li + 1 < len(h["levels"]):
        for child in h["levels"][li + 1]["elements"]:
            if element_id in child["parents"]:
                child["parents"].remove(element_id)


def remove_level(h, level_index):
    removed = set(level_ids(h, level_index))
    del h["levels"][level_index]
    h["depth"] = len(h["levels"]) + 1          # синхронизируем с фактической структурой
    if level_index < len(h["levels"]):
        for el in h["levels"][level_index]["elements"]:
            el["parents"] = [p for p in el["parents"] if p not in removed]
            if level_index == 0:
                el["parents"] = [GOAL_ID]


def remove_type(h, type_id):
    """Удалить вид критериев (уровень 0). Если это последний вид в уровне,
    уровень удаляется целиком — критерии становятся прямыми потомками цели."""
    if not h["levels"]:
        return
    ids = [el["id"] for el in h["levels"][0]["elements"]]
    if type_id not in ids:
        return
    if len(ids) == 1:
        remove_level(h, 0)
    else:
        remove_criterion(h, type_id)


class Validation:
    def __init__(self):
        self.errors = []      # причины, по которым структура не принимается
        self.warnings = []    # замечания, не блокирующие переход
        self.bad_ids = set()  # элементы, которые нужно подсветить

    @property
    def ok(self):
        return not self.errors

    def error(self, text, *ids):
        self.errors.append(text)
        self.bad_ids.update(ids)


def validate(h):
    """Проверка топологии: иерархия должна быть деревом с корнем в цели.

    В дереве у каждого критерия ровно один вышестоящий элемент, связи идут
    только между соседними уровнями, нет изолированных элементов и пустых
    уровней. У каждого родительского элемента (цели и критериев) должно
    быть не менее двух дочерних — иначе матрица парных сравнений вырождается
    (порядок 1) и расчёт по МАИ теряет смысл.
    """
    v = Validation()
    if not h["goal"]["name"].strip():
        v.error("Не задана цель анализа (корень иерархии).", GOAL_ID)
    if not h["levels"] and depth(h) >= 2:
        v.error("Не добавлено ни одного критерия.")

    for li, level in enumerate(h["levels"]):
        title = "Уровень %d" % (li + 1)
        if not level["elements"]:
            v.error("%s не содержит ни одного элемента." % title)
            continue
        prev_ids = set(level_ids(h, li - 1)) if li > 0 else {GOAL_ID}
        seen = {}
        for el in level["elements"]:
            name = el["name"].strip()
            if not name:
                v.error("%s: есть критерий без названия." % title, el["id"])
                name = "без названия"
            key = name.lower()
            if key in seen:
                v.error("%s: название «%s» повторяется." % (title, name), el["id"], seen[key])
            seen[key] = el["id"]

            parents = [p for p in el["parents"] if p in prev_ids]
            foreign = [p for p in el["parents"] if p not in prev_ids]
            if foreign:
                v.error("Критерий «%s» связан с элементом не соседнего уровня." % name, el["id"])
            if not parents:
                above = "целью" if li == 0 else "элементами уровня %d" % li
                v.error("Критерий «%s» (%s) не связан с %s — элемент оторван от дерева."
                        % (name, title.lower(), above), el["id"])
            elif len(parents) > 1:
                names = ", ".join("«%s»" % node_name(h, p) for p in parents)
                v.error("Критерий «%s» подчинён сразу нескольким элементам (%s). "
                        "В дереве у каждого элемента ровно один родитель." % (name, names),
                        el["id"])

    alts = h["alternatives"]
    if len(alts) < 2:
        v.error("Нужно задать не менее двух альтернатив (сейчас %d)." % len(alts))
    seen = {}
    for alt in alts:
        name = alt["name"].strip()
        if not name:
            v.error("Есть альтернатива без названия.", alt["id"])
            continue
        if name.lower() in seen:
            v.error("Название альтернативы «%s» повторяется." % name, alt["id"], seen[name.lower()])
        seen[name.lower()] = alt["id"]

    # У каждого родительского элемента (цели и критериев) должно быть
    # не менее двух дочерних: иначе матрица парных сравнений вырождается
    # (порядок 1) и расчёт по МАИ становится невозможным.
    # Альтернативы проверяются отдельно (len(alts) >= 2 выше).
    for node_id in [GOAL_ID] + [el["id"] for lvl in h["levels"] for el in lvl["elements"]]:
        kids = children(h, node_id)
        if len(kids) == 1:
            v.error(
                "У элемента «%s» только один дочерний элемент «%s» — "
                "для парных сравнений требуется не менее двух."
                % (node_name(h, node_id), node_name(h, kids[0]["id"])),
                node_id, kids[0]["id"]   # подсвечиваем и родителя, и потомка
            )
    return v


def leaf_criteria(h):
    return [el for lvl in h["levels"] for el in lvl["elements"] if not children(h, el["id"])]


def matrix_specs(h):
    """Перечень матриц парных сравнений для корректной (древовидной) иерархии.

    Для каждого элемента с подчинёнными — матрица сравнения подчинённых,
    для каждого листового критерия — матрица сравнения альтернатив.
    Матрицы порядка 1 не нужны (вес равен 1).
    """
    specs = []
    nodes = [(GOAL_ID, -1)] + [(el["id"], li) for li, lvl in enumerate(h["levels"])
                               for el in lvl["elements"]]
    for node_id, li in nodes:
        kids = children(h, node_id)
        child_level = ""
        if kids:
            items = [(k["id"], k["name"]) for k in kids]
            kind = "criteria"
            child_level = h["levels"][li + 1]["name"]
        else:
            items = [(a["id"], a["name"]) for a in h["alternatives"]]
            kind = "alternatives"
        if len(items) < 2:
            continue
        specs.append({"id": node_id, "parent_name": node_name(h, node_id),
                      "level": li, "kind": kind, "items": items, "child_level": child_level})
    # сначала сравнения критериев (сверху вниз), затем сравнения альтернатив
    specs.sort(key=lambda s: s["kind"] == "alternatives")
    return specs


# ----------------------------------------------------------------- суждения

def get_judgment(judgments, a, b):
    if a == b:
        return 1.0
    if "%s|%s" % (a, b) in judgments:
        return judgments["%s|%s" % (a, b)]
    if "%s|%s" % (b, a) in judgments:
        return 1.0 / judgments["%s|%s" % (b, a)]
    return None


def set_judgment(judgments, a, b, value):
    judgments.pop("%s|%s" % (b, a), None)
    if value is None:
        judgments.pop("%s|%s" % (a, b), None)
    else:
        judgments["%s|%s" % (a, b)] = value


def matrix_status(spec, judgments):
    """Состояние одной матрицы: заполненность и согласованность."""
    ids = [i for i, _ in spec["items"]]
    n = len(ids)
    total = n * (n - 1) // 2
    filled = 0
    matrix = [[1.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            val = get_judgment(judgments, ids[i], ids[j])
            if val is not None:
                filled += 1
                matrix[i][j] = val
                matrix[j][i] = 1.0 / val
    status = {"filled": filled, "total": total, "complete": filled == total,
              "matrix": matrix, "result": None}
    if status["complete"]:
        status["result"] = ahp.consistency(matrix)
    return status


def overall_status(h, all_judgments):
    """Сводка по всем матрицам пользователя."""
    specs = matrix_specs(h)
    rows = []
    for spec in specs:
        st = matrix_status(spec, all_judgments.get(spec["id"], {}))
        rows.append((spec, st))
    complete = all(st["complete"] for _, st in rows)
    consistent = complete and all(st["result"]["consistent"] for _, st in rows)
    return {"rows": rows, "complete": complete, "consistent": consistent}


def progress(h, all_judgments):
    """Процент заполнения проекта (0–100): корректная иерархия — 20 %,
    остальные 80 % — доля заполненных пар во всех матрицах. Пока иерархия
    не прошла проверку — до 15 % за цель, альтернативы и критерии."""
    if not validate(h).ok:
        parts = [bool(h["goal"]["name"].strip()), len(h["alternatives"]) >= 2,
                 depth(h) == 1 or any(lvl["elements"] for lvl in h["levels"])]
        return 5 * sum(parts)
    rows = overall_status(h, all_judgments)["rows"]
    total = sum(st["total"] for _, st in rows)
    filled = sum(st["filled"] for _, st in rows)
    return int(round(20 + 80 * (filled / total if total else 1)))


def synthesize(h, all_judgments):
    """Иерархический синтез. Вызывается для полностью заполненных матриц.

    Возвращает local (локальные веса элементов относительно родителя),
    global (глобальные веса критериев), alternatives (глобальные приоритеты
    альтернатив) и alt_by_leaf (локальные приоритеты альтернатив по листам).
    """
    local = {}
    alt_by_leaf = {}
    for spec in matrix_specs(h):
        st = matrix_status(spec, all_judgments.get(spec["id"], {}))
        weights = st["result"]["weights"]
        for (item_id, _), w in zip(spec["items"], weights):
            if spec["kind"] == "criteria":
                local[item_id] = w
            else:
                alt_by_leaf.setdefault(spec["id"], {})[item_id] = w
    # Элементы-единственные потомки и листы с одной альтернативой
    for lvl in h["levels"]:
        for el in lvl["elements"]:
            local.setdefault(el["id"], 1.0)

    global_w = {GOAL_ID: 1.0}
    for li, lvl in enumerate(h["levels"]):
        for el in lvl["elements"]:
            parent = el["parents"][0] if el["parents"] else GOAL_ID
            global_w[el["id"]] = global_w.get(parent, 0.0) * local[el["id"]]

    alts = {a["id"]: 0.0 for a in h["alternatives"]}
    if not h["levels"]:  # один уровень: альтернативы сравниваются относительно цели
        by_alt = alt_by_leaf.get(GOAL_ID) or {a: 1.0 / len(alts) for a in alts}
        return {"local": local, "global": global_w, "alternatives": dict(by_alt),
                "alt_by_leaf": alt_by_leaf}
    for leaf in leaf_criteria(h):
        by_alt = alt_by_leaf.get(leaf["id"])
        if by_alt is None:  # одна альтернатива
            by_alt = {a["id"]: 1.0 / len(alts) for a in h["alternatives"]}
        for aid in alts:
            alts[aid] += global_w[leaf["id"]] * by_alt.get(aid, 0.0)
    return {"local": local, "global": global_w, "alternatives": alts,
            "alt_by_leaf": alt_by_leaf}


# ------------------------------------------------------- таблицы результатов

def main_vector(matrix):
    """Главный вектор ΓB матрицы парных сравнений: среднее геометрическое
    элементов каждой строки (до нормирования; ΓB / ΣΓB — вектор приоритетов)."""
    n = len(matrix)
    return [math.prod(row) ** (1.0 / n) for row in matrix]


def main_vector_of_priorities(weights):
    """Главный вектор для синтезированных (глобальных) приоритетов: ΓB
    согласованной матрицы отношений wᵢ / wⱼ, т. е. wᵢ / (Πwⱼ)^(1/n)."""
    positive = [w for w in weights if w > 0]
    if not positive:
        return [0.0 for _ in weights]
    geo = math.exp(sum(math.log(w) for w in positive) / len(positive))
    return [w / geo for w in weights]


def result_tables(h, all_judgments, res=None):
    """Таблицы раздела «Результаты анализа» (общие для интерфейса и экспорта).

    Возвращает список уровней {key, tab, title, rows}; строка — {name, main,
    priority}: главный вектор ΓB и вектор приоритетов (доля, проценты = ×100).
    Если уровень сравнивался одной матрицей относительно цели, ΓB берётся из
    этой матрицы; для синтезированных глобальных приоритетов — из матрицы
    отношений приоритетов.
    """
    res = res or synthesize(h, all_judgments)
    levels = h["levels"]
    d = depth(h)
    goal_spec = next((sp for sp in matrix_specs(h) if sp["id"] == GOAL_ID), None)
    goal_main = {}
    if goal_spec:
        st = matrix_status(goal_spec, all_judgments.get(GOAL_ID, {}))
        goal_main = dict(zip([i for i, _ in goal_spec["items"]], main_vector(st["matrix"])))

    def table(key, tab, title, items, direct):
        priorities = [p for _, _, p in items]
        if direct and all(i in goal_main for i, _, _ in items):
            mains = [goal_main[i] for i, _, _ in items]
        else:
            mains = main_vector_of_priorities(priorities)
        return {"key": key, "tab": tab, "title": title,
                "rows": [{"name": name, "main": m, "priority": p}
                         for (_, name, p), m in zip(items, mains)]}

    tables = []
    if d >= 3 and len(levels) >= 2:
        types = [(t["id"], t["name"], res["global"].get(t["id"], 0.0)) for t in levels[0]["elements"]]
        tables.append(table("types", "Виды критериев", "Приоритеты видов критериев (Первый уровень)",
                            types, True))
        crits = [(c["id"], c["name"], res["global"].get(c["id"], 0.0)) for c in levels[-1]["elements"]]
        tables.append(table("criteria", "Критерии", "Приоритеты критериев (Второй уровень)", crits, False))
    elif levels:
        crits = [(c["id"], c["name"], res["global"].get(c["id"], 0.0)) for c in levels[-1]["elements"]]
        tables.append(table("criteria", "Критерии", "Приоритеты критериев", crits, True))
    alts = [(a["id"], a["name"], res["alternatives"][a["id"]]) for a in h["alternatives"]]
    tables.append(table("alternatives", "Альтернативы", "Итоговые приоритеты альтернатив", alts, not levels))
    return tables


# ------------------------------------------------------------------ раскладка

def layout(h):
    """Раскладка графа по слотам: у каждого листа свой столбец, родитель
    центрируется над потомками, поэтому связи дерева не пересекаются.

    Возвращает {"pos": {id: (строка, x)}, "width": число слотов,
    "primary": {id: родитель}, "extra": [(родитель, id)], "rows": число строк}.
    """
    levels = h["levels"]
    prev = {GOAL_ID}
    primary = {}
    extra = []
    for li, lvl in enumerate(levels):
        for el in lvl["elements"]:
            valid = [p for p in el["parents"] if p in prev]
            primary[el["id"]] = valid[0] if valid else None
            for p in valid[1:]:
                extra.append((p, el["id"]))
        prev = {el["id"] for el in lvl["elements"]}

    kids = {}
    row_of = {GOAL_ID: 0}
    for li, lvl in enumerate(levels):
        for el in lvl["elements"]:
            row_of[el["id"]] = li + 1
            kids.setdefault(primary[el["id"]], []).append(el["id"])

    pos = {}
    cursor = [0.0]

    def place(node):
        ch = kids.get(node, [])
        if not ch:
            x = cursor[0]
            cursor[0] += 1
        else:
            xs = [place(c) for c in ch]
            x = (xs[0] + xs[-1]) / 2
        pos[node] = (row_of[node], x)
        return x

    place(GOAL_ID)
    for orphan in kids.get(None, []):  # элементы без родителя — справа
        place(orphan)

    width = max(cursor[0], 1)
    alts = h["alternatives"]
    alt_row = len(levels) + 1
    if alts:
        span = max(width, len(alts))
        start = (span - len(alts)) / 2 + (width - span) / 2
        for i, alt in enumerate(alts):
            pos[alt["id"]] = (alt_row, start + i)
        width = span
        # если альтернатив больше, чем листов, сдвигаем дерево к центру
        shift = -min(x for _, x in pos.values())
        if shift > 0:
            pos = {k: (r, x + shift) for k, (r, x) in pos.items()}
    return {"pos": pos, "width": width, "primary": primary, "extra": extra,
            "rows": alt_row + 1}
