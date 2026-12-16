import streamlit as st
from dotenv import load_dotenv

load_dotenv()

st.set_page_config(page_title="Keyword Expander", page_icon="🔎", layout="wide")
st.title("Keyword Expander")
st.caption("Локальний інструмент для розширення семантичного ядра через Google Ads API.")

st.subheader("Початкові ключові слова")
seed_text = st.text_area(
    "Введіть фрази — кожну з нового рядка",
    height=180,
    placeholder="мотошкола Київ\nнавчання їзди на мотоциклі\nпідготовка до категорії A",
)

left, right = st.columns(2)
with left:
    depth = st.number_input("Глибина розширення", min_value=1, max_value=5, value=1)
with right:
    batch_size = st.selectbox("Розмір пакета запитів", [10, 20, 50], index=0)

if st.button("Підготувати розширення", type="primary"):
    seeds = [line.strip() for line in seed_text.splitlines() if line.strip()]
    if not seeds:
        st.warning("Додайте хоча б одну початкову фразу.")
    else:
        st.info(f"Отримано початкових фраз: {len(seeds)}. Глибина: {depth}. Пакет: {batch_size}.")
        st.warning("Інтеграцію з Google Ads API ще не підключено. Наступним кроком налаштуємо авторизацію та отримання ідей Keyword Planner.")

st.divider()
st.caption("MVP працює локально на вашому комп’ютері. Облікові дані зберігаються у файлі .env.")
