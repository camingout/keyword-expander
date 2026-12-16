from io import BytesIO

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from keyword_expander.expansion import clean_phrases, expand_keywords
from keyword_expander.mcp_client import KeywordPlannerError

load_dotenv()

st.set_page_config(page_title="Keyword Expander", page_icon="🔎", layout="wide")
st.title("Keyword Expander")
st.caption("Локальне розширення семантичного ядра на реальних даних Google Keyword Planner.")

with st.sidebar:
    st.subheader("Параметри")
    depth = st.slider("Глибина розширення", min_value=1, max_value=5, value=2)
    batch_size = st.selectbox("Фраз у одному запиті", [10, 20, 50], index=0)
    st.caption("Для обережного старту рекомендовано залишити 10 фраз у пакеті.")

st.subheader("Початкові ключові слова")
seed_text = st.text_area(
    "Вставте фрази — кожну з нового рядка",
    height=190,
    placeholder="мотошкола Київ\nнавчання їзди на мотоциклі\nпідготовка до категорії A",
)

if st.button("Розширити семантику", type="primary", disabled=not seed_text.strip()):
    seeds = clean_phrases(seed_text)
    if not seeds:
        st.warning("Додайте хоча б одну початкову фразу.")
    else:
        progress_bar = st.progress(0)
        status = st.empty()

        def update_progress(level: int, calls: int, found: int) -> None:
            progress_bar.progress(min(level / depth, 1.0))
            status.caption(
                f"Ітерація {level}/{depth} · API-запитів: {calls} · Знайдено нових фраз: {found}"
            )

        try:
            with st.spinner("Отримую ідеї з Google Keyword Planner..."):
                rows = expand_keywords(seeds, depth, batch_size, update_progress)

            progress_bar.progress(1.0)
            status.success(f"Готово. Початкових фраз: {len(seeds)}. Нових знайдено: {len(rows)}.")

            if rows:
                df = pd.DataFrame(rows)
                # Google may return volume ranges such as "1,000-10,000".
                # Sort by the first numeric value without losing the original display value.
                sort_values = pd.to_numeric(
                    df["Середній пошук/міс."].astype(str).str.replace(",", "", regex=False).str.extract(r"(\\d+)")[0],
                    errors="coerce",
                )
                df = df.assign(_sort_volume=sort_values).sort_values(
                    by="_sort_volume", ascending=False, na_position="last"
                ).drop(columns=["_sort_volume"])
                st.dataframe(df, use_container_width=True, hide_index=True)

                csv_data = df.to_csv(index=False).encode("utf-8-sig")
                excel_buffer = BytesIO()
                with pd.ExcelWriter(excel_buffer, engine="openpyxl") as writer:
                    df.to_excel(writer, index=False, sheet_name="Keywords")

                left, right = st.columns(2)
                with left:
                    st.download_button(
                        "Завантажити CSV",
                        data=csv_data,
                        file_name="keyword-expander.csv",
                        mime="text/csv",
                    )
                with right:
                    st.download_button(
                        "Завантажити Excel",
                        data=excel_buffer.getvalue(),
                        file_name="keyword-expander.xlsx",
                        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    )
            else:
                st.info("Нових ключових слів не знайдено. Спробуйте інші початкові фрази.")
        except KeywordPlannerError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Непередбачена помилка: {exc}")

st.divider()
st.caption(
    "Потрібні OAuth-дані Google Ads API та доступ Explorer або вище. "
    "Секрети зберігаються локально у .env і не завантажуються в GitHub."
)
