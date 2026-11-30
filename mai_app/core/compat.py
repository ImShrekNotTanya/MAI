"""Проверка совместимости экспертных оценок.

1. Коэффициент конкордации Кендалла W с проверкой значимости по критерию
   Фишера: ν1 = n − 1 − 2/m, ν2 = (m − 1)·ν1, оценки согласованы при W ≥ W̄.
2. Индекс совместимости ИСовм = eᵀ(A ∘ Bᵀ)e / n² для каждого эксперта, где
   A = {ρi/ρj} строится по среднему геометрическому векторов экспертов,
   B = {ρik/ρjk} — по вектору k-го эксперта. Допустимо ИСовм < 1,1.
"""

import math

COMPAT_THRESHOLD = 1.1


def ranks(vector):
    """Ранги альтернатив по убыванию приоритета (1 — лучшая), связанные
    значения получают средний ранг."""
    order = sorted(range(len(vector)), key=lambda i: -vector[i])
    result = [0.0] * len(vector)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and abs(vector[order[j + 1]] - vector[order[i]]) < 1e-9:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            result[order[k]] = avg
        i = j + 1
    return result


# --- распределение Фишера (без scipy) ---------------------------------------

def _betacf(a, b, x):
    max_iter, eps, fpmin = 300, 3e-14, 1e-300
    qab, qap, qam = a + b, a + 1, a - 1
    c, d = 1.0, 1 - qab * x / qap
    d = 1 / (d if abs(d) > fpmin else fpmin)
    h = d
    for m in range(1, max_iter + 1):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > fpmin else fpmin)
        c = 1 + aa / c
        c = c if abs(c) > fpmin else fpmin
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1 + aa * d
        d = 1 / (d if abs(d) > fpmin else fpmin)
        c = 1 + aa / c
        c = c if abs(c) > fpmin else fpmin
        de = d * c
        h *= de
        if abs(de - 1) < eps:
            break
    return h


def betainc(a, b, x):
    """Регуляризованная неполная бета-функция I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    bt = math.exp(lbt)
    if x < (a + 1) / (a + b + 2):
        return bt * _betacf(a, b, x) / a
    return 1 - bt * _betacf(b, a, 1 - x) / b


def f_cdf(f, d1, d2):
    if f <= 0:
        return 0.0
    return betainc(d1 / 2, d2 / 2, d1 * f / (d1 * f + d2))


def f_ppf(q, d1, d2):
    """Квантиль распределения Фишера (бисекция)."""
    lo, hi = 0.0, 1.0
    while f_cdf(hi, d1, d2) < q:
        hi *= 2
        if hi > 1e8:
            break
    for _ in range(200):
        mid = (lo + hi) / 2
        if f_cdf(mid, d1, d2) < q:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# --- методы -------------------------------------------------------------------

def kendall(vectors, alpha=0.05):
    """vectors — список векторов приоритетов (по одному на эксперта)."""
    m = len(vectors)
    n = len(vectors[0])
    rank_rows = [ranks(v) for v in vectors]          # [эксперт][альтернатива]
    sums = [sum(rank_rows[j][i] for j in range(m)) for i in range(n)]
    mean = m * (n + 1) / 2
    deviations = [s - mean for s in sums]
    squares = [d * d for d in deviations]
    s_value = sum(squares)
    denom = m * m * (n ** 3 - n)
    w = 12 * s_value / denom if denom else 0.0
    nu1 = n - 1 - 2 / m
    nu2 = (m - 1) * nu1
    result = {"m": m, "n": n, "ranks": rank_rows, "sums": sums, "mean": mean,
              "deviations": deviations, "squares": squares, "S": s_value,
              "W": w, "nu1": nu1, "nu2": nu2, "alpha": alpha,
              "F_crit": None, "W_crit": None, "consistent": None}
    if nu1 > 0 and nu2 > 0:
        f_crit = f_ppf(1 - alpha, nu1, nu2)
        result["F_crit"] = f_crit
        result["W_crit"] = f_crit / (f_crit + m - 1)
        result["consistent"] = w >= result["W_crit"]
    return result


def compatibility(vectors):
    """Индекс совместимости каждого эксперта с групповой оценкой."""
    m = len(vectors)
    n = len(vectors[0])
    group = []
    for i in range(n):
        prod = 1.0
        for v in vectors:
            prod *= v[i]
        group.append(prod ** (1 / m))
    total = sum(group)
    group = [g / total for g in group]
    indices = []
    for v in vectors:
        acc = 0.0
        for i in range(n):
            for j in range(n):
                a_ij = group[i] / group[j]
                b_ji = v[j] / v[i]          # элемент транспонированной матрицы B
                acc += a_ij * b_ji
        indices.append(acc / (n * n))
    return {"group": group, "indices": indices,
            "compatible": [x < COMPAT_THRESHOLD for x in indices],
            "all_compatible": all(x < COMPAT_THRESHOLD for x in indices)}
