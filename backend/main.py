from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends
from fastapi.responses import Response
import pandas as pd
from io import BytesIO
from coordinate_transform import GSK_2011, generate_markdown_report
import json
import uvicorn  # Добавлен импорт uvicorn
import threading
import time
import requests
import os
import math
import tempfile
from pathlib import Path
from typing import Optional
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


# ДОБАВЛЕНО: настройки преобразования из формы (незаполненные берутся из parameters.json)
def transform_settings(
    source_system: str = Form("СК-42"),
    dx: Optional[float] = Form(None),
    dy: Optional[float] = Form(None),
    dz: Optional[float] = Form(None),
    wx: Optional[float] = Form(None),
    wy: Optional[float] = Form(None),
    wz: Optional[float] = Form(None),
    m: Optional[float] = Form(None),
):
    if source_system not in PARAMETERS:
        raise HTTPException(400, detail=f"Неизвестная система координат: {source_system}")

    params = dict(PARAMETERS[source_system])
    for key, value in zip(["ΔX", "ΔY", "ΔZ", "ωx", "ωy", "ωz", "m"], [dx, dy, dz, wx, wy, wz, m]):
        if value is not None:
            if not math.isfinite(value):
                raise HTTPException(400, detail=f"Параметр {key} должен быть конечным числом")
            params[key] = value
    return source_system, params


async def build_report(file: UploadFile, settings) -> str:
    """Проверка файла, преобразование координат и отчёт в формате Markdown"""
    source_system, params = settings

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
            sk2="ГСК-2011",
            parameters_path=PARAMETERS_PATH,
            df=df,
            custom_params=params
        )

        # Генерация отчета в памяти
        return generate_markdown_report(
            df_before=df,
            df_after=df_transformed,
            sk1=source_system,
            sk2="ГСК-2011",
            parameters={source_system: params}
        )
    except Exception as e:
        raise HTTPException(500, detail=f"Ошибка обработки: {str(e)}")


@app.get("/parameters")
async def get_parameters():
    return PARAMETERS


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
    return {"status": "ok", "systems": list(PARAMETERS.keys())}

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