import pandas as pd
from sympy import symbols, Matrix, N, latex
import json  # Добавлен импорт json
import math

# ИЗМЕНЕНО: параметры хранятся в единицах таблицы задания (ω - угл. секунды, m - ×10⁻⁶)
ARCSEC_TO_RAD = math.pi / (180 * 3600)


def to_formula_units(p):
    """Перевод параметров из единиц таблицы в единицы формулы (радианы, безразмерный m)"""
    return {
        "ΔX": p["ΔX"], "ΔY": p["ΔY"], "ΔZ": p["ΔZ"],
        "ωx": p["ωx"] * ARCSEC_TO_RAD,
        "ωy": p["ωy"] * ARCSEC_TO_RAD,
        "ωz": p["ωz"] * ARCSEC_TO_RAD,
        "m": p["m"] * 1e-6,
    }

# Параметры в parameters.json заданы для перехода из системы X в ГСК-2011
BASE_SYSTEM = "ГСК-2011"

ΔX, ΔY, ΔZ, ωx, ωy, ωz, m = symbols('ΔX ΔY ΔZ ωx ωy ωz m')
X, Y, Z = symbols('X Y Z')

ROTATION = Matrix([
    [1, ωz, -ωy],
    [-ωz, 1, ωx],
    [ωy, -ωx, 1]
])
POINT = Matrix([X, Y, Z])
SHIFT = Matrix([ΔX, ΔY, ΔZ])

# Прямая (X -> ГСК-2011) и обратная (ГСК-2011 -> X) формулы из задания
FORWARD = (1 + m) * ROTATION @ POINT + SHIFT
INVERSE = (1 - m) * ROTATION.T @ POINT - SHIFT


def transformation_steps(sk1, sk2, parameters):
    """ДОБАВЛЕНО: любое преобразование идёт через ГСК-2011 (один или два шага)"""
    for system in (sk1, sk2):
        if system != BASE_SYSTEM and system not in parameters:
            raise ValueError(f"Система {system} не найдена в параметрах")
    if sk1 == sk2:
        raise ValueError("Исходная и конечная системы координат совпадают")

    steps = []
    if sk1 != BASE_SYSTEM:
        steps.append((sk1, BASE_SYSTEM, FORWARD, parameters[sk1]))
    if sk2 != BASE_SYSTEM:
        steps.append((BASE_SYSTEM, sk2, INVERSE, parameters[sk2]))
    return steps


def substitute_parameters(formula, table_params):
    p = to_formula_units(table_params)
    return formula.subs({
        ΔX: p["ΔX"], ΔY: p["ΔY"], ΔZ: p["ΔZ"],
        ωx: p["ωx"], ωy: p["ωy"], ωz: p["ωz"],
        m: p["m"]
    })


def GSK_2011(sk1, sk2, parameters_path, df=None, excel_path=None):
    """
    Преобразует координаты между системами координат (работает только в памяти)
    """
    # Загрузка параметров
    with open(parameters_path, 'r', encoding='utf-8') as f:
        parameters = json.load(f)

    # Загрузка данных
    if df is None:
        if excel_path:
            df = pd.read_excel(excel_path, engine='openpyxl')
        else:
            raise ValueError("Нужно передать либо df, либо путь к Excel-файлу")

    # Преобразование координат
    for _, _, formula, table_params in transformation_steps(sk1, sk2, parameters):
        formula_p = substitute_parameters(formula, table_params)
        transformed = []
        # ИСПРАВЛЕНО: to_dict сохраняет тип Name
        for row in df.to_dict("records"):
            result = formula_p.subs({X: row["X"], Y: row["Y"], Z: row["Z"]}).applyfunc(N)
            transformed.append([row["Name"], float(result[0]), float(result[1]), float(result[2])])
        df = pd.DataFrame(transformed, columns=["Name", "X", "Y", "Z"])

    return df


def generate_markdown_report(df_before, df_after, sk1, sk2, parameters):
    """Генерация Markdown-отчета в памяти (без сохранения в файл)"""
    steps = transformation_steps(sk1, sk2, parameters)

    # Собираем отчет в строку
    report = []
    report.append("# Отчёт по преобразованию координат\n\n")
    report.append(f"**Исходная система**: {sk1}  \n")
    report.append(f"**Конечная система**: {sk2}  \n\n")
    if len(steps) == 2:
        report.append(f"Преобразование выполнено в два шага: {sk1} → {BASE_SYSTEM} → {sk2}.\n\n")

    report.append("## Использованные параметры\n\n")
    units = {"ΔX": "м", "ΔY": "м", "ΔZ": "м", "ωx": "угл. с", "ωy": "угл. с", "ωz": "угл. с", "m": "×10⁻⁶"}
    for source, target, _, table_params in steps:
        report.append(f"**{source} → {target}**\n\n")
        report.append("| Параметр | Значение | Единица |\n|---|---|---|\n")
        for name, unit in units.items():
            report.append(f"| {name} | {table_params[name]:.10g} | {unit} |\n")
        report.append("\n")

    report.append("## 1. Общая формула\n\n")
    for source, target, formula, _ in steps:
        report.append(f"**{source} → {target}**\n\n$$\n{latex(formula)}\n$$\n\n")

    report.append("## 2. Формула с подстановкой параметров\n\n")
    for source, target, formula, table_params in steps:
        formula_p = substitute_parameters(formula, table_params)
        report.append(f"**{source} → {target}**\n\n$$\n{latex(formula_p)}\n$$\n\n")

    first = df_before.iloc[0]
    report.append("## 3. Пример для первой точки\n\n")
    report.append(f"Исходные: $X={first['X']},\\;Y={first['Y']},\\;Z={first['Z']}$\n\n")
    point = {X: first["X"], Y: first["Y"], Z: first["Z"]}
    for source, target, formula, table_params in steps:
        result = substitute_parameters(formula, table_params).subs(point).applyfunc(N)
        report.append(f"**{source} → {target}**\n\n$$\n{latex(result)}\n$$\n\n")
        point = {X: result[0], Y: result[1], Z: result[2]}
    report.append(f"Численный результат: $X'={point[X]},\\;Y'={point[Y]},\\;Z'={point[Z]}$\n\n")

    report.append("## 4. Таблица до и после и статистика\n\n")
    report.append("| Name | X | Y | Z | X' | Y' | Z' |\n")
    report.append("|---|---|---|---|---|---|---|\n")
    
    for b, a in zip(df_before.to_dict("records"), df_after.to_dict("records")):
        report.append(f"|{b['Name']}|{b['X']:.6f}|{b['Y']:.6f}|{b['Z']:.6f}|"
                     f"{a['X']:.6f}|{a['Y']:.6f}|{a['Z']:.6f}|\n")

    report.append("\n**Статистика (X', Y', Z'):**\n\n")
    stats = df_after[["X", "Y", "Z"]].agg(["mean", "std"])
    
    for idx in stats.index:
        s = stats.loc[idx]
        report.append(f"- {idx}: X'={s['X']:.3f}, Y'={s['Y']:.3f}, Z'={s['Z']:.3f}\n")

    return "".join(report)