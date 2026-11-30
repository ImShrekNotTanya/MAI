## Математика метода анализа иерархий

from fractions import Fraction

# Значения шкалы Саати в порядке убывания: 9, 8, …, 2, 1, 1/2, …, 1/9
SAATY_VALUES = [float(v) for v in range(9, 0, -1)] + [1.0 / v for v in range(2, 10)]

SAATY_MEANING = {
    1: "равная важность",
    2: "промежуточное значение между 1 и 3",
    3: "умеренное превосходство",
    4: "промежуточное значение между 3 и 5",
    5: "существенное превосходство",
    6: "промежуточное значение между 5 и 7",
    7: "значительное превосходство",
    8: "промежуточное значение между 7 и 9",
    9: "абсолютное превосходство",
}

# Случайный индекс согласованности (Саати) для матриц порядка n
RANDOM_INDEX = {
    1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41,
    9: 1.45, 10: 1.49, 11: 1.51, 12: 1.48, 13: 1.56, 14: 1.57, 15: 1.59,
}

CR_THRESHOLD = 0.10 #


def format_value(value):
    ## 3.0 -> '3', 0.2 -> '1/5'
    if value is None:
        return ""
    if value >= 1:
        return str(int(round(value)))
    return "1/%d" % int(round(1 / value))


def parse_value(text):
    ## Разбирает '3', '1/5', '0.2', возвращает float > 0 или None
    text = (text or "").strip().replace(",", ".")
    if not text:
        return None
    try:
        value = float(Fraction(text))
    except (ValueError, ZeroDivisionError):
        return None
    return value if value > 0 else None


def describe_judgment(a_name, b_name, value):
    ## Словесная расшифровка суждения «a по сравнению с b»
    if value is None:
        return "Оценка «%s» по сравнению с «%s» ещё не задана" % (a_name, b_name)
    if abs(value - 1) < 1e-9:
        return "«%s» и «%s» имеют равную важность" % (a_name, b_name)
    if value > 1:
        grade = int(round(value))
        return "«%s» → «%s»: %s — %s «%s»" % (
            a_name, b_name, grade, SAATY_MEANING.get(grade, ""), a_name)
    grade = int(round(1 / value))
    return "«%s» → «%s»: 1/%s — %s «%s»" % (
        a_name, b_name, grade, SAATY_MEANING.get(grade, ""), b_name)


def priority_vector(matrix, iterations=1000, tol=1e-12):
    ## Главный собственный вектор положительной обратносимметричной матрицы
    ## (степенной метод, начальное приближение — среднее геометрическое строк)
    n = len(matrix)
    if n == 0:
        return []
    if n == 1:
        return [1.0]
    w = []
    for row in matrix:
        prod = 1.0
        for v in row:
            prod *= v
        w.append(prod ** (1.0 / n))
    s = sum(w)
    w = [x / s for x in w]
    for _ in range(iterations):
        nw = [sum(matrix[i][j] * w[j] for j in range(n)) for i in range(n)]
        s = sum(nw)
        nw = [x / s for x in nw]
        if max(abs(a - b) for a, b in zip(nw, w)) < tol:
            w = nw
            break
        w = nw
    return w


def consistency(matrix):
    ## Возвращает словарь: weights, lambda_max, ci, ri, cr, consistent
    n = len(matrix)
    w = priority_vector(matrix)
    if n <= 2:
        return {"n": n, "weights": w, "lambda_max": float(n), "ci": 0.0,
                "ri": 0.0, "cr": 0.0, "consistent": True}
    aw = [sum(matrix[i][j] * w[j] for j in range(n)) for i in range(n)]
    lambda_max = sum(aw[i] / w[i] for i in range(n)) / n
    ci = (lambda_max - n) / (n - 1)
    ri = RANDOM_INDEX.get(n, 1.59)
    cr = ci / ri if ri else 0.0
    return {"n": n, "weights": w, "lambda_max": lambda_max, "ci": ci, "ri": ri,
            "cr": cr, "consistent": cr <= CR_THRESHOLD + 1e-12}


def worst_judgment(matrix, weights):
    ## Пара (i, j), i < j, суждение по которой сильнее всего расходится
    ## с полученными весами — кандидат на пересмотр при несогласованности
    n = len(matrix)
    best, pair = 0.0, None
    for i in range(n):
        for j in range(i + 1, n):
            ratio = matrix[i][j] * weights[j] / weights[i]
            dev = max(ratio, 1 / ratio)
            if dev > best:
                best, pair = dev, (i, j)
    return pair
