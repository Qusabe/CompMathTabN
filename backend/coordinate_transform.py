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

def GSK_2011(sk1, sk2, parameters_path, df=None, excel_path=None, custom_params=None):
    """
    Преобразует координаты между системами координат (работает только в памяти)
    """
    # Загрузка параметров
    with open(parameters_path, 'r', encoding='utf-8') as f:
        parameters = json.load(f)

    # ИЗМЕНЕНО: пользовательские параметры заменяют значения из файла
    if custom_params is not None:
        parameters[sk1] = custom_params

    if sk1 not in parameters:
        raise ValueError(f"Система {sk1} не найдена в параметрах")

    # Специальный случай каскадного преобразования
    if sk1 == "СК-95" and sk2 == "СК-42":
        df_temp = GSK_2011("СК-95", "ПЗ-90.11", parameters_path, df=df)
        return GSK_2011("ПЗ-90.11", "СК-42", parameters_path, df=df_temp)

    ΔX, ΔY, ΔZ, ωx, ωy, ωz, m = symbols('ΔX ΔY ΔZ ωx ωy ωz m')
    X, Y, Z = symbols('X Y Z')

    formula = (1 + m) * Matrix([
        [1, ωz, -ωy],
        [-ωz, 1, ωx],
        [ωy, -ωx, 1]
    ]) @ Matrix([[X], [Y], [Z]]) + Matrix([[ΔX], [ΔY], [ΔZ]])

    param = to_formula_units(parameters[sk1])
    elements_const = {
        ΔX: param["ΔX"],
        ΔY: param["ΔY"],
        ΔZ: param["ΔZ"],
        ωx: param["ωx"],
        ωy: param["ωy"],
        ωz: param["ωz"],
        m: param["m"]
    }

    # Загрузка данных
    if df is None:
        if excel_path:
            df = pd.read_excel(excel_path, engine='openpyxl')
        else:
            raise ValueError("Нужно передать либо df, либо путь к Excel-файлу")

    # Преобразование координат
    transformed = []
    # ИСПРАВЛЕНО: to_dict сохраняет тип Name
    for row in df.to_dict("records"):
        elements = {**elements_const, X: row["X"], Y: row["Y"], Z: row["Z"]}
        results_vector = formula.subs(elements).applyfunc(N)
        transformed.append([
            row["Name"],
            float(results_vector[0]),
            float(results_vector[1]),
            float(results_vector[2])
        ])

    return pd.DataFrame(transformed, columns=["Name", "X", "Y", "Z"])

def generate_markdown_report(df_before, df_after, sk1, sk2, parameters):
    """Генерация Markdown-отчета в памяти (без сохранения в файл)"""
    ΔX, ΔY, ΔZ, ωx, ωy, ωz, m = symbols('ΔX ΔY ΔZ ωx ωy ωz m')
    X, Y, Z = symbols('X Y Z')
    
    general_formula = (1 + m) * Matrix([
        [1, ωz, -ωy],
        [-ωz, 1, ωx],
        [ωy, -ωx, 1]
    ]) @ Matrix([[X], [Y], [Z]]) + Matrix([[ΔX], [ΔY], [ΔZ]])

    p = parameters.get(sk1)
    if p is None:
        raise ValueError(f"Система {sk1} не найдена в параметрах")
    
    table_params = p
    p = to_formula_units(p)
    subs_common = {
        ΔX: p["ΔX"], ΔY: p["ΔY"], ΔZ: p["ΔZ"],
        ωx: p["ωx"], ωy: p["ωy"], ωz: p["ωz"],
        m: p["m"]
    }

    # Собираем отчет в строку
    report = []
    report.append("# Отчёт по преобразованию координат\n\n")
    report.append(f"**Исходная система**: {sk1}  \n")
    report.append(f"**Конечная система**: {sk2}  \n\n")

    # ДОБАВЛЕНО: в отчёте видно, с какими параметрами выполнен расчёт
    report.append("## Использованные параметры\n\n")
    report.append("| Параметр | Значение | Единица |\n|---|---|---|\n")
    units = {"ΔX": "м", "ΔY": "м", "ΔZ": "м", "ωx": "угл. с", "ωy": "угл. с", "ωz": "угл. с", "m": "×10⁻⁶"}
    for name, unit in units.items():
        report.append(f"| {name} | {table_params[name]:.10g} | {unit} |\n")
    report.append("\n")

    report.append("## 1. Общая формула\n\n")
    report.append(f"$$\n{latex(general_formula)}\n$$\n\n")

    report.append("## 2. Формула с подстановкой параметров\n\n")
    formula_p = general_formula.subs(subs_common)
    report.append(f"$$\n{latex(formula_p)}\n$$\n\n")

    first = df_before.iloc[0]
    report.append("## 3. Пример для первой точки\n\n")
    report.append(f"- Исходные: $X={first['X']},\\;Y={first['Y']},\\;Z={first['Z']}$  \n")
    subs1 = {**subs_common, X: first["X"], Y: first["Y"], Z: first["Z"]}
    f3 = general_formula.subs(subs1)
    f3n = f3.applyfunc(N)
    # ИСПРАВЛЕНО: блок формулы вынесен из списка, иначе ломается отображение на странице
    report.append(f"- Подстановка в формулу:\n\n$$\n{latex(f3)}\n$$\n\n")
    report.append(f"- Численный результат: $X'={f3n[0]},\\;Y'={f3n[1]},\\;Z'={f3n[2]}$\n\n")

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