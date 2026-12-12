from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import Response
import pandas as pd
from io import BytesIO
from coordinate_transform import GSK_2011, generate_markdown_report, BASE_SYSTEM
import json
import uvicorn  # Добавлен импорт uvicorn
import threading
import time
import requests
import os
import tempfile
from pathlib import Path
import pypandoc

app = FastAPI(
    title="Coordinate Transformation API",
    description="API для преобразования систем координат из Excel-файлов"
)

# Загружаем параметры один раз при старте
PARAMETERS_PATH = Path(__file__).resolve().parent.parent / "data" / "parameters.json"
with open(PARAMETERS_PATH, "r", encoding="utf-8") as f:
    PARAMETERS = json.load(f)

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


SYSTEMS = [BASE_SYSTEM, *PARAMETERS]


# ИЗМЕНЕНО: пользователь выбирает исходную и конечную системы координат
def transform_settings(
    source_system: str = Form("СК-42"),
    target_system: str = Form(BASE_SYSTEM),
):
    for system in (source_system, target_system):
        if system not in SYSTEMS:
            raise HTTPException(400, detail=f"Неизвестная система координат: {system}")
    if source_system == target_system:
        raise HTTPException(400, detail="Исходная и конечная системы координат совпадают")
    return source_system, target_system


async def build_report(file: UploadFile, settings) -> str:
    """Проверка файла, преобразование координат и отчёт в формате Markdown"""
    source_system, target_system = settings

    # Проверка типа файла
    if not file.filename.lower().endswith(('.xlsx', '.xls')):
        raise HTTPException(400, detail="Требуется файл Excel (.xlsx или .xls)")

    # Чтение файла в память
    contents = await file.read()
    try:
        df = pd.read_excel(BytesIO(contents))
    except Exception as e:
        raise HTTPException(400, detail=f"Не удалось прочитать Excel-файл: {e}")

    # Проверка колонок и значений
    if not all(col in df.columns for col in ['Name', 'X', 'Y', 'Z']):
        raise HTTPException(400, detail="Файл должен содержать колонки: Name, X, Y, Z")
    if df.empty:
        raise HTTPException(400, detail="В файле нет ни одной точки")
    for col in ['X', 'Y', 'Z']:
        df[col] = pd.to_numeric(df[col], errors="coerce")
        if df[col].isna().any():
            raise HTTPException(400, detail=f"В колонке {col} есть пустые или нечисловые значения")

    try:
        # Преобразование координат
        df_transformed = GSK_2011(
            sk1=source_system,
            sk2=target_system,
            parameters_path=PARAMETERS_PATH,
            df=df
        )

        # Генерация отчета в памяти
        return generate_markdown_report(
            df_before=df,
            df_after=df_transformed,
            sk1=source_system,
            sk2=target_system,
            parameters=PARAMETERS
        )
    except Exception as e:
        raise HTTPException(500, detail=f"Ошибка обработки: {str(e)}")


# Markdown - для показа на странице
@app.post("/process-excel/")
async def process_excel(file: UploadFile = File(...), settings=Depends(transform_settings)):
    report = await build_report(file, settings)
    return Response(content=report, media_type="text/markdown")


# ДОБАВЛЕНО: тот же отчёт в формате Word (для скачивания)
@app.post("/process-excel-docx/")
async def process_excel_docx(file: UploadFile = File(...), settings=Depends(transform_settings)):
    report = await build_report(file, settings)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "report.docx")
            pypandoc.convert_text(report, "docx", format="markdown", outputfile=path)
            with open(path, "rb") as f:
                content = f.read()
    except Exception as e:
        raise HTTPException(500, detail=f"Ошибка создания Word-файла: {str(e)}")

    return Response(
        content=content,
        media_type=DOCX_TYPE,
        headers={"Content-Disposition": "attachment; filename=coordinate_report.docx"}
    )

@app.get("/")
async def health_check():
    return {"status": "ok", "systems": SYSTEMS}

def keep_alive():
    while True:
        time.sleep(300)
        try:
            requests.get("https://compmathtabn.onrender.com")
        except:
            pass

if __name__ == "__main__":
    t = threading.Thread(target=keep_alive)
    t.daemon = True
    t.start()
    uvicorn.run(app, host="0.0.0.0", port=int(os.environ.get("PORT", 8000)))