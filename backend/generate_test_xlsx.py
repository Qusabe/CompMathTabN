import random
import string
from pathlib import Path
from openpyxl import Workbook


#Генерируем синтетические данные
def generate_xlsx(file_path, num_rows):
    # Генерация случайного имени
    #def random_name(length=5):
    #    letters = string.ascii_letters + string.digits
    #    return ''.join(random.choice(letters) for i in range(length))


    # Генерация случайного числа от 100000 до 999999
    def random_number():
        return random.randint(100000000, 999999000)/1000

    # Создание и запись в XLSX-файл
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(['Name', 'X', 'Y', 'Z'])  # Заголовки столбцов

    for i in range(1, num_rows + 1):
        sheet.append([f"Point {i}", random_number(), random_number(), random_number()])

    # Отображаем 3 знака после запятой
    for row in sheet.iter_rows(min_row=2, min_col=2, max_col=4):
        for cell in row:
            cell.number_format = '0.000'

    # Устанавливаем ширину столбцов
    for column in 'ABCD':
        sheet.column_dimensions[column].width = 14

    workbook.save(file_path)

data_dir = Path(__file__).resolve().parent.parent / 'data'
data_dir.mkdir(exist_ok=True)  # создаём папку, если её ещё нет

# Пример использования функции
generate_xlsx(data_dir / 'test_coordinates.xlsx', 10)