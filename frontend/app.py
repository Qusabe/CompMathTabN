# Streamlit фронтенд для загрузки Excel-файлов

import os

import requests
import streamlit as st

# URL бэкенд-сервера (для локального запуска: BACKEND_URL=http://localhost:8000)
BACKEND_URL = os.environ.get("BACKEND_URL", "https://compmathtabn.onrender.com")

DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# Имя поля API -> (ключ в parameters.json, подпись)
FIELDS = {
    "dx": ("ΔX", "ΔX, м"),
    "dy": ("ΔY", "ΔY, м"),
    "dz": ("ΔZ", "ΔZ, м"),
    "wx": ("ωx", "ωx, угл. с"),
    "wy": ("ωy", "ωy, угл. с"),
    "wz": ("ωz", "ωz, угл. с"),
    "m": ("m", "m, ×10⁻⁶"),
}


@st.cache_data(ttl=300, show_spinner="Загрузка параметров с сервера...")
def load_parameters(url):
    response = requests.get(f"{url}/parameters", timeout=60)
    response.raise_for_status()
    return response.json()


def request_report(endpoint, uploaded_file, data):
    """Отправка файла и настроек на бэкенд"""
    response = requests.post(
        f"{BACKEND_URL}/{endpoint}/",
        files={"file": (uploaded_file.name, uploaded_file.getvalue())},
        data=data,
        timeout=60,
    )
    if response.status_code != 200:
        try:
            detail = response.json().get("detail", response.text)
        except ValueError:
            detail = response.text
        raise RuntimeError(detail)
    return response.content


# Настройка интерфейса Streamlit
st.title("Преобразование координатных данных")
st.write("""
Выберите параметры преобразования и загрузите Excel-файл с колонками `Name`, `X`, `Y`, `Z`.
Отчёт появится на странице, а скачать его можно в формате Word или Markdown.
""")

try:
    PARAMETERS = load_parameters(BACKEND_URL)
except requests.exceptions.RequestException as e:
    st.error(f"Не удалось получить параметры с сервера {BACKEND_URL}: {e}")
    st.stop()

# ДОБАВЛЕНО: настройки преобразования
st.subheader("Параметры преобразования")
col_from, col_to = st.columns(2)
source_system = col_from.selectbox("Исходная система координат", list(PARAMETERS))
col_to.text_input("Конечная система координат", "ГСК-2011", disabled=True)

# Смена номера версии пересоздаёт поля, то есть возвращает стандартные значения
version = st.session_state.setdefault("version", 0)
columns = st.columns(3)
values = {}
for i, (field, (key, label)) in enumerate(FIELDS.items()):
    values[field] = columns[i % 3].number_input(
        label,
        value=float(PARAMETERS[source_system][key]),
        step=0.001,
        format="%.6f",
        key=f"{field}_{source_system}_{version}",
    )


def reset_parameters():
    st.session_state["version"] += 1


st.button("Сбросить к стандартным значениям", on_click=reset_parameters)

# Загрузка файла
uploaded_file = st.file_uploader(
    "Выберите Excel-файл",
    type=["xlsx", "xls"],
    help="Файл должен содержать колонки: Name, X, Y, Z"
)

if uploaded_file is not None:
    data = {"source_system": source_system, **values}
    # По этому ключу видно, что файл или настройки изменились
    signature = (uploaded_file.file_id, tuple(data.items()))

    if st.button("Преобразовать координаты", type="primary"):
        st.session_state.pop("result", None)
        with st.spinner("Обработка файла..."):
            try:
                st.session_state["result"] = (
                    signature,
                    request_report("process-excel", uploaded_file, data).decode("utf-8"),
                    request_report("process-excel-docx", uploaded_file, data),
                )
            except requests.exceptions.Timeout:
                st.error("Превышено время ожидания ответа от сервера")
            except requests.exceptions.RequestException as e:
                st.error(f"Ошибка подключения: {str(e)}")
            except RuntimeError as e:
                st.error(f"Ошибка сервера: {e}")

    # Результат хранится в session_state и не пропадает после скачивания
    result = st.session_state.get("result")
    if result and result[0] == signature:
        _, markdown_report, docx_report = result
        st.success("Преобразование выполнено успешно!")
        col_word, col_md = st.columns(2)
        col_word.download_button(
            label="Скачать отчет Word (.docx)",
            data=docx_report,
            file_name="coordinate_report.docx",
            mime=DOCX_TYPE
        )
        col_md.download_button(
            label="Скачать отчет Markdown (.md)",
            data=markdown_report,
            file_name="coordinate_report.md",
            mime="text/markdown"
        )
        st.markdown("---")
        st.markdown(markdown_report)
