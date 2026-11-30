from .graph_view import GraphView
from .hierarchy_view import HierarchyView
from .matrices_view import MatricesView
from .results_view import ResultsView

# Согласованность проверяется прямо в матрицах (Пункт 3), поэтому
# результаты анализа — Пункт 4.
STEP_VIEWS = {
    1: HierarchyView,
    2: GraphView,
    3: MatricesView,
    4: ResultsView,
}
