from __future__ import annotations

from io import BytesIO
from datetime import datetime
from pathlib import Path
import os
import re

import altair as alt
import pandas as pd
import streamlit as st
from dotenv import load_dotenv

from keyword_expander.expansion import clean_phrases, expand_keywords
from keyword_expander.mcp_client import KeywordPlannerError
from keyword_expander.storage import delete_runs, get_run, init_storage, list_runs, save_run
from keyword_expander.search_intent import classify_intent, negative_reason
from keyword_expander.clustering import cluster_keywords

load_dotenv()

st.set_page_config(
    page_title="Keyword Expander",
    page_icon="🔎",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ------------------------------ Styling ------------------------------------
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
      :root { --ke-bg:#0b1020; --ke-panel:#111a2e; --ke-line:#25324a; --ke-muted:#93a4bd; --ke-text:#edf3ff; --ke-accent:#8b9cff; }
      .stApp { background: radial-gradient(ellipse at 15% 0%, #172448 0%, #0b1020 48%); color:var(--ke-text); }
      html, body, [class*="css"] { font-family:'DM Sans',sans-serif; }
      [data-testid="stHeader"] { background:transparent; }
      [data-testid="stSidebar"] { background:#0d1527; border-right:1px solid var(--ke-line); }
      [data-testid="stSidebar"] * { color:var(--ke-text); }
      .block-container { padding-top:2rem; padding-bottom:3rem; max-width:1500px; }
      h1,h2,h3 { font-family:'Manrope',sans-serif !important; letter-spacing:-.035em; }
      h1 { font-size:2.25rem !important; font-weight:800 !important; }
      .ke-eyebrow { color:#9eafff; text-transform:uppercase; font-size:.72rem; font-weight:700; letter-spacing:.16em; margin-bottom:.55rem; }
      .ke-subtitle { color:#a9b7cc; font-size:1rem; margin-top:-.65rem; }
      .ke-card { background:linear-gradient(145deg,rgba(24,37,62,.96),rgba(15,24,42,.96)); border:1px solid var(--ke-line); border-radius:18px; padding:20px 22px; }
      .ke-stat-label { color:#9aabc3; font-size:.78rem; font-weight:600; margin-bottom:7px; }
      .ke-stat-value { color:#f3f6ff; font-family:'Manrope',sans-serif; font-size:1.75rem; font-weight:800; line-height:1.1; }
      .ke-stat-note { color:#8194b1; font-size:.75rem; margin-top:7px; }
      .ke-pill { display:inline-block; border:1px solid #34466a; border-radius:999px; padding:5px 10px; color:#b9c6ff; background:#172341; font-size:.72rem; font-weight:700; }
      .ke-section { font-family:'Manrope',sans-serif; font-size:1.1rem; font-weight:800; color:#f0f4ff; margin: .2rem 0 .8rem; }
      div[data-testid="stTextArea"] textarea, div[data-testid="stTextInput"] input { background:#0d172a; border:1px solid #2b3b59; border-radius:12px; color:#edf3ff; }
      div[data-testid="stSelectbox"] > div > div { background:#101b30; border-color:#2b3b59; }
      .stButton > button, .stDownloadButton > button { border-radius:11px; font-weight:700; min-height:2.7rem; }
      .stButton > button[kind="primary"] { background:linear-gradient(100deg,#6679f5,#8b72e8); border:0; color:white; }
      .stButton > button[kind="secondary"], .stDownloadButton > button { background:#17243d; border:1px solid #344765; color:#e7edff; }
      [data-testid="stMetric"] { background:#111c31; border:1px solid #263652; padding:14px 16px; border-radius:14px; }
      [data-testid="stDataFrame"] { border:1px solid #283954; border-radius:12px; overflow:hidden; }
      .st-key-archive_entry_restored [data-testid="stExpander"] { border:1px solid #8b9cff !important; background:rgba(102,121,245,.13); border-radius:12px; }
      .st-key-archive_entry_restored [data-testid="stExpander"] summary { color:#cbd3ff; }
      hr { border-color:#263650; }
      .ke-help { color:#8fa2bd; font-size:.82rem; line-height:1.55; }
      @media (max-width: 700px) { h1 {font-size:1.8rem !important;} .block-container {padding:1rem;} }
    </style>
    """,
    unsafe_allow_html=True,
)

# ------------------------------ Helpers ------------------------------------
def load_seed_file(uploaded_file) -> str:
    raw = uploaded_file.getvalue()
    name = uploaded_file.name.lower()
    if name.endswith(".csv"):
        try:
            frame = pd.read_csv(BytesIO(raw), header=None)
            return "\n".join(frame.iloc[:, 0].dropna().astype(str).tolist())
        except Exception:
            return raw.decode("utf-8-sig", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


def volume_sort_key(series: pd.Series) -> pd.Series:
    return pd.to_numeric(
        series.astype(str).str.replace(",", "", regex=False).str.extract(r"(\d+)")[0],
        errors="coerce",
    )



def matches_negative_keyword(phrase: str, terms: list[str]) -> bool:
    """Match negative words/phrases as whole tokens, case-insensitively."""
    normalized_phrase = " ".join(str(phrase).casefold().split())
    for term in terms:
        normalized_term = " ".join(str(term).casefold().split())
        if not normalized_term:
            continue
        pattern = r"(?<!\w)" + re.escape(normalized_term).replace(r"\ ", r"\s+") + r"(?!\w)"
        if re.search(pattern, normalized_phrase, flags=re.UNICODE):
            return True
    return False


def make_excel(frame: pd.DataFrame) -> bytes:
    buffer = BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        frame.to_excel(writer, index=False, sheet_name="Keywords")
    return buffer.getvalue()


# ------------------------------ Archive storage ----------------------------
init_storage()


def restore_archive_run(run_id: int) -> None:
    """Restore a saved study and its controls before Streamlit reruns the page."""
    saved = get_run(run_id)
    if not saved:
        st.session_state["archive_notice"] = "Запис архіву не знайдено. Оновіть список."
        return
    settings = saved.get("settings", {})
    st.session_state["seed_text_input"] = "\n".join(saved.get("seeds", []))
    st.session_state["depth"] = int(settings.get("depth", 2))
    st.session_state["batch_size"] = int(settings.get("batch_size", 10))
    if settings.get("language_label"):
        st.session_state["language_label"] = settings["language_label"]
    if settings.get("country_label"):
        st.session_state["country_label"] = settings["country_label"]
    st.session_state.keyword_results = saved.get("results", [])
    st.session_state.keyword_seeds = saved.get("seeds", [])
    st.session_state.keyword_run_info = {
        **settings,
        "seed_count": len(saved.get("seeds", [])),
        "api_calls": saved.get("api_calls", 0),
        "archive_id": saved["id"],
    }
    st.session_state["cluster_result"] = None
    st.session_state["last_restored_archive_id"] = run_id
    st.session_state["archive_notice"] = (
        f"Відновлено «{saved['title']}». Нових звернень до Google Ads API не було."
    )


def request_archive_delete(run_ids: list[int]) -> None:
    st.session_state["pending_archive_delete_ids"] = sorted({int(run_id) for run_id in run_ids})


def confirm_archive_delete() -> None:
    run_ids = st.session_state.get("pending_archive_delete_ids", [])
    if not run_ids:
        return
    deleted_count = delete_runs(run_ids)
    for run_id in run_ids:
        st.session_state.pop(f"archive_select_{run_id}", None)
    if st.session_state.get("last_restored_archive_id") in run_ids:
        st.session_state.pop("last_restored_archive_id", None)
    st.session_state["pending_archive_delete_ids"] = []
    st.session_state["archive_notice"] = (
        f"Видалено записів з архіву: {deleted_count}. Поточні результати в робочій області не змінено."
    )


def cancel_archive_delete() -> None:
    st.session_state["pending_archive_delete_ids"] = []


# ------------------------------ Sidebar ------------------------------------
with st.sidebar:
    st.markdown('<div class="ke-eyebrow">WORKSPACE</div>', unsafe_allow_html=True)
    st.markdown("## 🔎 Keyword Expander")
    st.caption("Інструмент для дослідження семантики")
    st.divider()
    st.markdown("### Параметри розширення")
    st.session_state.setdefault("depth", 2)
    st.session_state.setdefault("batch_size", 10)
    depth = st.slider("Глибина ітерацій", min_value=1, max_value=5,
                      help="Кожна наступна ітерація використовує нові знайдені фрази.", key="depth")
    batch_size = st.select_slider("Фраз в одному API-запиті", options=[10, 20, 50], key="batch_size")
    st.markdown(
        '<div class="ke-help">Почніть із пакета 10 фраз. Збільшуйте його, коли перевірите роботу API.</div>',
        unsafe_allow_html=True,
    )

    st.divider()
    st.markdown("### Географія та мова")
    language_options = {
        "Українська": "uk",
        "Російська": "ru",
        "Англійська": "en",
        "Польська": "pl",
        "Німецька": "de",
        "Французька": "fr",
        "Іспанська": "es",
        "Італійська": "it",
        "Чеська": "cs",
        "Турецька": "tr",
        "Усі мови": "all",
    }
    country_options = {
        "Україна": "UA",
        "Польща": "PL",
        "США": "US",
        "Велика Британія": "GB",
        "Канада": "CA",
        "Німеччина": "DE",
        "Франція": "FR",
        "Іспанія": "ES",
        "Італія": "IT",
        "Чехія": "CZ",
        "Словаччина": "SK",
        "Румунія": "RO",
        "Молдова": "MD",
        "Австрія": "AT",
        "Швейцарія": "CH",
        "Нідерланди": "NL",
        "Бельгія": "BE",
        "Швеція": "SE",
        "Норвегія": "NO",
        "Данія": "DK",
        "Фінляндія": "FI",
        "Туреччина": "TR",
        "Австралія": "AU",
        "Японія": "JP",
        "Увесь світ": "",
    }
    default_language = os.getenv("GOOGLE_ADS_DEFAULT_LANGUAGE", "uk").lower()
    default_geo = os.getenv("GOOGLE_ADS_DEFAULT_GEO_TARGETS", "UA").upper()
    language_labels = list(language_options.keys())
    country_labels = list(country_options.keys())
    language_default = next((i for i, label in enumerate(language_labels)
                             if language_options[label] == default_language), 0)
    country_default = next((i for i, label in enumerate(country_labels)
                            if country_options[label] == default_geo), 0)
    st.session_state.setdefault("language_label", language_labels[language_default])
    st.session_state.setdefault("country_label", country_labels[country_default])
    selected_language_label = st.selectbox(
        "Мова пошукових запитів", language_labels, key="language_label"
    )
    selected_country_label = st.selectbox(
        "Країна / геотаргетинг", country_labels, key="country_label"
    )
    selected_language = language_options[selected_language_label]
    selected_geo_targets = (
        [country_options[selected_country_label]]
        if country_options[selected_country_label]
        else []
    )
    st.caption("Мова та країна впливають на ідеї й статистику Google Keyword Planner.")

    st.divider()
    st.markdown("### Підключення")
    st.markdown(
        '<span class="ke-pill">LOCAL MODE</span> &nbsp; <span class="ke-pill">GOOGLE KEYWORD PLANNER</span>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<p class="ke-help">Облікові дані читаються з локального файлу <code>.env</code>. '
        'Вони не передаються до цього інтерфейсу та не зберігаються в GitHub.</p>',
        unsafe_allow_html=True,
    )

# ------------------------------ Header -------------------------------------
st.markdown('<div class="ke-eyebrow">SEO RESEARCH WORKSPACE</div>', unsafe_allow_html=True)
st.title("Розширення семантичного ядра")
st.markdown(
    '<p class="ke-subtitle">Знайдіть нові пошукові запити, оцініть попит і підготуйте дані для SEO та Google Ads.</p>',
    unsafe_allow_html=True,
)
st.markdown(
    '<span class="ke-pill">ІТЕРАЦІЙНИЙ ПОШУК</span> &nbsp;'
    '<span class="ke-pill">АВТОМАТИЧНЕ ОЧИЩЕННЯ ДУБЛІВ</span> &nbsp;'
    '<span class="ke-pill">ЕКСПОРТ XLSX / CSV</span>',
    unsafe_allow_html=True,
)
st.write("")

if "keyword_results" not in st.session_state:
    st.session_state.keyword_results = []
if "keyword_seeds" not in st.session_state:
    st.session_state.keyword_seeds = []
if "keyword_run_info" not in st.session_state:
    st.session_state.keyword_run_info = {}

# ------------------------------ Input panel --------------------------------
left, right = st.columns([1.65, 1], gap="large")
with left:
    st.markdown('<div class="ke-section">01 · Початкові ключові слова</div>', unsafe_allow_html=True)
    st.session_state.setdefault("seed_text_input", "")
    seed_text = st.text_area(
        "Додайте базові запити",
        height=210,
        placeholder="мотошкола Київ\nнавчання їзди на мотоциклі\nпідготовка до категорії A",
        label_visibility="collapsed",
        help="Вставте список рядками, через кому або крапку з комою.",
        key="seed_text_input",
    )
    uploaded = st.file_uploader(
        "Або імпортуйте список із TXT / CSV",
        type=["txt", "csv"],
        help="Для CSV програма читає перший стовпець.",
    )
    if uploaded is not None:
        imported = load_seed_file(uploaded)
        if imported.strip():
            seed_text = imported
            st.caption(f"Імпортовано файл: {uploaded.name}")

    st.write("")
    start_clicked = st.button("🚀  Запустити розширення", type="primary", use_container_width=True)
    clear_clicked = st.button("Очистити результати", use_container_width=True)

with right:
    st.markdown('<div class="ke-section">02 · Архів досліджень</div>', unsafe_allow_html=True)
    archive_search = st.text_input(
        "Пошук в архіві", placeholder="Назва або початкова фраза...", key="archive_search"
    )
    archive_runs = list_runs(limit=100, search=archive_search)
    st.caption(f"Збережено досліджень: {len(archive_runs)}")
    with st.container(height=330, border=True):
        if not archive_runs:
            st.markdown(
                '<div class="ke-help">Архів поки порожній. '
                'Після першого успішного дослідження воно автоматично з’явиться тут.</div>',
                unsafe_allow_html=True,
            )
        else:
            for archive_item in archive_runs:
                created = archive_item.get("created_at", "")
                try:
                    created_dt = datetime.fromisoformat(created).astimezone()
                    created_time = created_dt.strftime("%H:%M")
                    created_label = created_dt.strftime("%d.%m.%Y · %H:%M")
                except (TypeError, ValueError):
                    created_time = "--:--"
                    created_label = created
                seeds = archive_item.get("seeds", [])
                primary_seed = seeds[0] if seeds else archive_item.get("title", "Дослідження")
                row_label = f"{created_time}  ·  {primary_seed}"
                is_last_restored = archive_item["id"] == st.session_state.get("last_restored_archive_id")
                entry_key = "archive_entry_restored" if is_last_restored else f"archive_entry_{archive_item['id']}"
                with st.container(key=entry_key):
                    with st.expander(("✓  " if is_last_restored else "") + row_label, expanded=False):
                        st.caption(created_label)
                        if len(seeds) > 1:
                            st.write("Початкові фрази: " + ", ".join(seeds))
                        st.caption(
                            f"{archive_item.get('keyword_count', 0)} фраз · "
                            f"{archive_item.get('api_calls', 0)} пакетних викликів"
                        )
                        cfg = archive_item.get("settings", {})
                        st.caption(
                            f"{cfg.get('country_label', '—')} · {cfg.get('language_label', '—')} · "
                            f"Глибина: {cfg.get('depth', '—')} · Пакет: {cfg.get('batch_size', '—')}"
                        )
                        b_select, b_restore, b_delete = st.columns([0.8, 1, 1])
                        with b_select:
                            st.checkbox(
                                "Обрати", key=f"archive_select_{archive_item['id']}"
                            )
                        with b_restore:
                            st.button(
                                "↩ Відновити", key=f"archive_restore_{archive_item['id']}",
                                use_container_width=True, on_click=restore_archive_run,
                                args=(archive_item["id"],),
                            )
                        with b_delete:
                            st.button(
                                "Видалити", key=f"archive_delete_{archive_item['id']}",
                                use_container_width=True, on_click=request_archive_delete,
                                args=([archive_item["id"]],),
                            )

    selected_archive_ids = [
        item["id"] for item in archive_runs
        if st.session_state.get(f"archive_select_{item['id']}", False)
    ]
    if selected_archive_ids:
        st.button(
            f"🗑 Видалити вибрані ({len(selected_archive_ids)})",
            key="archive_delete_selected",
            use_container_width=True,
            on_click=request_archive_delete,
            args=(selected_archive_ids,),
        )

    pending_archive_ids = st.session_state.get("pending_archive_delete_ids", [])
    if pending_archive_ids:
        st.warning(
            f"Підтвердіть видалення {len(pending_archive_ids)} запис(ів). "
            "Цю дію неможливо скасувати."
        )
        confirm_col, cancel_col = st.columns(2)
        with confirm_col:
            st.button(
                "Так, видалити", key="archive_confirm_delete",
                type="primary", use_container_width=True,
                on_click=confirm_archive_delete,
            )
        with cancel_col:
            st.button(
                "Скасувати", key="archive_cancel_delete",
                use_container_width=True, on_click=cancel_archive_delete,
            )

if st.session_state.get("archive_notice"):
    st.toast(st.session_state.pop("archive_notice"), icon="✅")

if clear_clicked:
    st.session_state.keyword_results = []
    st.session_state.keyword_seeds = []
    st.session_state.keyword_run_info = {}
    st.session_state["cluster_result"] = None
    st.rerun()

# ------------------------------ Run ----------------------------------------
if start_clicked:
    seeds = clean_phrases(seed_text)
    if not seeds:
        st.warning("Спочатку введіть або імпортуйте хоча б одну фразу.")
    else:
        progress_bar = st.progress(0)
        status = st.empty()
        progress_state = {"calls": 0}

        def update_progress(level: int, calls: int, found: int) -> None:
            progress_state["calls"] = calls
            progress_bar.progress(min(level / depth, 1.0))
            status.markdown(
                f"**Обробка: ітерація {level} із {depth}**  ·  Пакетних викликів: {calls}  ·  Нових фраз: {found}"
            )

        try:
            with st.spinner("Звертаюся до Google Keyword Planner..."):
                rows = expand_keywords(
                    seeds, depth, batch_size, update_progress,
                    language=selected_language,
                    geo_target_constants=selected_geo_targets,
                )
            st.session_state.keyword_results = rows
            st.session_state["cluster_result"] = None
            st.session_state.keyword_seeds = seeds
            run_settings = {
                "depth": depth,
                "batch_size": batch_size,
                "seed_count": len(seeds),
                "language": selected_language,
                "language_label": selected_language_label,
                "geo_target_constants": selected_geo_targets,
                "country_label": selected_country_label,
            }
            st.session_state.keyword_run_info = {
                **run_settings,
                "api_calls": progress_state["calls"],
            }
            try:
                archive_id = save_run(
                    seeds=seeds, settings=run_settings, results=rows,
                    api_calls=progress_state["calls"],
                )
                st.session_state.keyword_run_info["archive_id"] = archive_id
                st.session_state["archive_notice"] = (
                    f"Дослідження збережено в архіві. Знайдено {len(rows)} нових фраз."
                )
                st.rerun()
            except Exception as storage_error:
                status.warning(
                    f"Дослідження завершено, але не вдалося зберегти його в архів: {storage_error}"
                )
            progress_bar.progress(1.0)
        except KeywordPlannerError as exc:
            st.error(str(exc))
        except Exception as exc:
            st.error(f"Неочікувана помилка: {exc}")

# ------------------------------ Results ------------------------------------
rows = st.session_state.keyword_results
if rows:
    st.divider()
    st.markdown('<div class="ke-section">03 · Результати дослідження</div>', unsafe_allow_html=True)

    # Keep the hidden monthly history attached to each keyword while filtering.
    raw_df = pd.DataFrame(rows)
    if "Ключове слово" in raw_df:
        raw_df["Намір"] = raw_df["Ключове слово"].apply(classify_intent)
    total_all = len(raw_df)
    filter1, filter2, filter3, filter4 = st.columns([1.5, 1, 0.8, 1.1])
    with filter1:
        search_term = st.text_input("Пошук у результатах", placeholder="Введіть частину ключової фрази...")
    with filter2:
        competition_options = ["Усі"] + sorted(
            [str(v) for v in raw_df["Конкуренція"].dropna().unique()]
        ) if "Конкуренція" in raw_df else ["Усі"]
        selected_competition = st.selectbox("Конкуренція", competition_options)
    with filter3:
        level_options = ["Усі"] + sorted(
            [str(v) for v in raw_df["Рівень"].dropna().unique()],
            key=lambda value: int(value) if value.isdigit() else value,
        ) if "Рівень" in raw_df else ["Усі"]
        selected_level = st.selectbox("Рівень", level_options)
    with filter4:
        intent_options = ["Усі", "Інформаційний", "Навігаційний", "Комерційний", "Транзакційний", "Не визначено"]
        selected_intent = st.selectbox("Пошуковий намір", intent_options)

    filtered_raw = raw_df.copy()
    if search_term.strip() and "Ключове слово" in filtered_raw:
        filtered_raw = filtered_raw[
            filtered_raw["Ключове слово"].astype(str).str.contains(
                search_term.strip(), case=False, na=False, regex=False
            )
        ]
    if selected_competition != "Усі" and "Конкуренція" in filtered_raw:
        filtered_raw = filtered_raw[
            filtered_raw["Конкуренція"].astype(str) == selected_competition
        ]
    if selected_level != "Усі" and "Рівень" in filtered_raw:
        filtered_raw = filtered_raw[filtered_raw["Рівень"].astype(str) == selected_level]
    # ------------------------ Negative keywords ---------------------------
    st.markdown('<div class="ke-section" style="margin-top:1.7rem">04 · Мінус-слова</div>', unsafe_allow_html=True)
    negative_rows = []
    for _, candidate_row in filtered_raw.iterrows():
        phrase = str(candidate_row.get("Ключове слово", "")).strip()
        reason = negative_reason(phrase)
        if reason:
            negative_rows.append({"Ключова фраза": phrase, "Можлива причина": reason})
    negative_candidates = pd.DataFrame(negative_rows).drop_duplicates(subset=["Ключова фраза"]) if negative_rows else pd.DataFrame(columns=["Ключова фраза", "Можлива причина"])

    if negative_candidates.empty:
        st.info("За поточними фільтрами явних кандидатів у мінус-слова не знайдено. Можна додати власні нижче.")
        candidate_phrases = []
    else:
        st.caption("Автоматично знайдені потенційно нерелевантні фрази. Перевірте їх перед додаванням.")
        st.dataframe(negative_candidates, use_container_width=True, hide_index=True, height=min(220, 38 + 35 * len(negative_candidates)))
        candidate_phrases = negative_candidates["Ключова фраза"].tolist()

    selected_negative = st.multiselect(
        "Оберіть фрази, які потрібно додати до мінус-слів",
        options=candidate_phrases,
        placeholder="Оберіть одну або кілька фраз...",
        key="selected_negative_keywords",
    )
    custom_negative_text = st.text_area(
        "Власні мінус-слова або фрази",
        placeholder="Наприклад: вакансії\nремонт мотоциклів",
        height=90,
        key="custom_negative_keywords",
        help="Вводьте по одному слову або фразі в рядку.",
    )
    negative_export = list(dict.fromkeys(
        [*selected_negative, *clean_phrases(custom_negative_text)]
    ))
    apply_negative = st.checkbox(
        "Виключати фрази з мінус-словами з таблиці та кластеризації",
        value=True,
        key="apply_negative_keywords",
        help="Збіг шукається без урахування регістру за цілим словом або словосполученням.",
    )
    if negative_export:
        st.caption(f"Підготовлено мінус-слів: {len(negative_export)}")
        negative_txt = "\n".join(negative_export)
        negative_csv = pd.DataFrame({"Мінус-слово": negative_export}).to_csv(index=False).encode("utf-8-sig")
        n1, n2, _ = st.columns([1, 1, 2])
        with n1:
            st.download_button(
                "⬇ Завантажити TXT", data=negative_txt.encode("utf-8"),
                file_name="negative-keywords.txt", mime="text/plain",
                use_container_width=True,
            )
        with n2:
            st.download_button(
                "⬇ Завантажити CSV", data=negative_csv,
                file_name="negative-keywords.csv", mime="text/csv",
                use_container_width=True,
            )
    st.caption("Мінус-слово виключає фрази, де воно зустрічається як окреме слово або словосполучення. Архівне дослідження залишається незмінним. Підказки формуються за правилами — перевіряйте їхню релевантність.")

    negative_signature = (tuple(sorted(set(negative_export))), bool(apply_negative))
    if st.session_state.get("_negative_signature") != negative_signature:
        st.session_state["cluster_result"] = None
        st.session_state["_negative_signature"] = negative_signature

    # Count matches for every negative term against the complete research array.
    # A phrase can match more than one term, so per-term counts may overlap.
    negative_term_masks = {}
    negative_union_mask = pd.Series(False, index=raw_df.index, dtype=bool)
    if negative_export and "Ключове слово" in raw_df:
        all_phrases = raw_df["Ключове слово"].fillna("").astype(str)
        for term in negative_export:
            term_mask = all_phrases.apply(
                lambda phrase, current_term=term: matches_negative_keyword(
                    phrase, [current_term]
                )
            )
            negative_term_masks[term] = term_mask
            negative_union_mask |= term_mask

    if negative_export:
        negative_stats = pd.DataFrame([
            {
                "Мінус-слово / фраза": term,
                "Збігів у масиві": int(term_mask.sum()),
            }
            for term, term_mask in negative_term_masks.items()
        ])
        if not negative_stats.empty:
            st.markdown("**Ефективність мінус-слів**")
            st.dataframe(
                negative_stats,
                use_container_width=True,
                hide_index=True,
                height=min(260, 38 + 35 * len(negative_stats)),
            )
        unique_removed_count = int(negative_union_mask.sum())
        st.caption(
            f"Усього унікальних фраз, що збігаються з мінус-словами: "
            f"{unique_removed_count} із {len(raw_df)}."
        )
        st.caption(
            "Лічильник кожного мінус-слова показує кількість фраз у всьому масиві "
            "дослідження. Якщо одна фраза відповідає кільком мінус-словам, "
            "вона враховується в лічильнику кожного з них, але лише один раз "
            "у загальній кількості."
        )

    removed_indices = raw_df.index[negative_union_mask]
    if apply_negative and negative_export:
        filtered_raw = filtered_raw.loc[
            ~filtered_raw.index.isin(removed_indices)
        ].copy()

    cluster_df = raw_df.copy()
    if apply_negative and negative_export:
        cluster_df = cluster_df.loc[
            ~cluster_df.index.isin(removed_indices)
        ].copy()

    intent_summary = filtered_raw["Намір"].value_counts() if "Намір" in filtered_raw else pd.Series(dtype=int)
    if selected_intent != "Усі" and "Намір" in filtered_raw:
        filtered_raw = filtered_raw[filtered_raw["Намір"] == selected_intent]

    df = filtered_raw.drop(columns=["_monthly_search_volumes"], errors="ignore")
    total = len(df)
    volume = volume_sort_key(df["Середній пошук/міс."]).fillna(0).sum() if "Середній пошук/міс." in df else 0
    avg_volume = int(volume / total) if total else 0
    competition_count = df["Конкуренція"].notna().sum() if "Конкуренція" in df else 0

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Фраз у вибірці", f"{total:,}".replace(",", " "))
    c2.metric("Початкових фраз", len(st.session_state.keyword_seeds))
    c3.metric("Середній обсяг пошуку*", f"{avg_volume:,}".replace(",", " "))
    c4.metric("Є дані конкуренції", f"{competition_count}/{total}")
    st.caption(f"Відфільтровано {total} із {total_all} знайдених фраз. *Середнє значення частотності серед фраз у поточній вибірці.")

    # -------------------------- Seasonality -------------------------------
    st.markdown('<div class="ke-section" style="margin-top:1.5rem">05 · Сезонність попиту</div>', unsafe_allow_html=True)
    month_names = ["Січ", "Лют", "Бер", "Кві", "Тра", "Чер",
                   "Лип", "Сер", "Вер", "Жов", "Лис", "Гру"]
    month_lookup = {
        "JANUARY": 1, "FEBRUARY": 2, "MARCH": 3, "APRIL": 4,
        "MAY": 5, "JUNE": 6, "JULY": 7, "AUGUST": 8,
        "SEPTEMBER": 9, "OCTOBER": 10, "NOVEMBER": 11, "DECEMBER": 12,
    }
    year_month_totals = {}
    months_seen = set()
    for _, result_row in filtered_raw.iterrows():
        volumes = result_row.get("_monthly_search_volumes") or []
        if isinstance(volumes, dict):
            volumes = volumes.get("monthlySearchVolumes", volumes.get("monthly_search_volumes", []))
        for point in volumes if isinstance(volumes, list) else []:
            if not isinstance(point, dict):
                continue
            year = point.get("year")
            month_value = point.get("month")
            month = month_lookup.get(str(month_value).upper(), month_value)
            searches = point.get("monthlySearches", point.get("monthly_searches"))
            try:
                year, month, searches = int(year), int(month), int(searches or 0)
            except (TypeError, ValueError):
                continue
            if 1 <= month <= 12:
                months_seen.add(month)
                year_month_totals[(year, month)] = year_month_totals.get((year, month), 0) + searches

    if year_month_totals:
        month_averages = {}
        for month in range(1, 13):
            values = [value for (year, m), value in year_month_totals.items() if m == month]
            if values:
                month_averages[month] = sum(values) / len(values)

        # Always render the calendar in Jan-Dec order. Missing months stay visible as gaps/zeros,
        # but are excluded from peak/low calculations and clearly reported as unavailable.
        seasonality_df = pd.DataFrame([
            {"Місяць": month_names[month - 1],
             "Середній пошук": round(month_averages[month]) if month in month_averages else 0}
            for month in range(1, 13)
        ])
        peak_month = max(month_averages, key=month_averages.get)
        low_month = min(month_averages, key=month_averages.get)
        peak_value = month_averages[peak_month]
        low_value = month_averages[low_month]
        s1, s2, s3 = st.columns(3)
        s1.metric("Пік попиту", month_names[peak_month - 1], f"{round(peak_value):,} пошуків/міс.".replace(",", " "))
        s2.metric("Найнижчий попит", month_names[low_month - 1], f"{round(low_value):,} пошуків/міс.".replace(",", " "))
        s3.metric("Місяців із даними", f"{len(month_averages)}/12")
        seasonality_chart = (
            alt.Chart(seasonality_df)
            .mark_bar()
            .encode(
                x=alt.X("Місяць:N", sort=month_names, title="Місяць"),
                y=alt.Y("Середній пошук:Q", title="Середній пошук/міс."),
                tooltip=["Місяць:N", alt.Tooltip("Середній пошук:Q", format=",")],
            )
            .properties(height=320)
        )
        st.altair_chart(seasonality_chart, use_container_width=True)
        missing_months = [month_names[m - 1] for m in range(1, 13) if m not in months_seen]
        if missing_months:
            st.caption("Немає помісячних даних для: " + ", ".join(missing_months) + ". Нулі на графіку означають відсутність даних, а не підтверджену відсутність пошуків.")
        st.caption("Показано середній сумарний обсяг місячних пошуків за календарним місяцем лише для поточної відфільтрованої вибірки. Це оцінки Keyword Planner, а не кількість унікальних користувачів.")
    else:
        st.info("Для поточної вибірки Google Ads API не повернув помісячну історію. Спробуйте змінити фільтри або перевірте include_monthly_volumes.")

    # -------------------------- Search intent ----------------------------
    st.markdown('<div class="ke-section" style="margin-top:1.7rem">06 · Пошукові наміри</div>', unsafe_allow_html=True)
    intent_names = ["Інформаційний", "Навігаційний", "Комерційний", "Транзакційний", "Не визначено"]
    intent_columns = st.columns(5)
    for intent_column, intent_name in zip(intent_columns, intent_names):
        intent_column.metric(intent_name, int(intent_summary.get(intent_name, 0)))
    intent_chart_df = pd.DataFrame({
        "Намір": intent_names,
        "Кількість фраз": [int(intent_summary.get(name, 0)) for name in intent_names],
    })
    intent_chart = (
        alt.Chart(intent_chart_df)
        .mark_bar(cornerRadiusEnd=5)
        .encode(
            y=alt.Y("Намір:N", sort=intent_names, title=None),
            x=alt.X("Кількість фраз:Q", title="Кількість ключових фраз"),
            tooltip=["Намір:N", alt.Tooltip("Кількість фраз:Q", format=",")],
        )
        .properties(height=175)
    )
    st.altair_chart(intent_chart, use_container_width=True)
    st.caption("Класифікація визначається локальними мовними правилами. «Не визначено» означає, що в запиті не знайдено однозначних маркерів наміру.")

    if "Середній пошук/міс." in df:
        df = df.assign(_sort=volume_sort_key(df["Середній пошук/міс."]))
        df = df.sort_values("_sort", ascending=False, na_position="last").drop(columns="_sort")

    st.caption(f"Показано {len(df)} із {total_all} фраз")
    st.dataframe(df, use_container_width=True, hide_index=True, height=470)

    csv_data = df.to_csv(index=False).encode("utf-8-sig")
    xlsx_data = make_excel(df)
    d1, d2, _ = st.columns([1, 1, 2])
    with d1:
        st.download_button(
            "⬇ Завантажити CSV", data=csv_data, file_name="keyword-expander.csv",
            mime="text/csv", use_container_width=True,
        )
    with d2:
        st.download_button(
            "⬇ Завантажити Excel", data=xlsx_data, file_name="keyword-expander.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

    # ----------------------------- Clustering ------------------------------
    st.markdown('<div class="ke-section" style="margin-top:1.7rem">07 · Кластеризація ключових слів</div>', unsafe_allow_html=True)
    st.caption("Кластеризація працює з усіма фразами дослідження після застосування мінус-слів, незалежно від фільтрів таблиці. Дані архіву не змінюються, Google Ads API не викликається.")
    if len(cluster_df) < 3:
        st.info("Після застосування мінус-слів для кластеризації потрібно щонайменше 3 різні ключові фрази.")
    else:
        max_clusters = min(15, len(cluster_df) - 1)
        default_clusters = min(8, max_clusters)
        cluster_count = st.slider(
            "Кількість груп",
            min_value=2,
            max_value=max_clusters,
            value=default_clusters,
            key="cluster_count",
        )
        if st.button("🧩 Кластеризувати", type="primary", use_container_width=True):
            try:
                st.session_state["cluster_result"] = cluster_keywords(
                    cluster_df, n_clusters=cluster_count
                )
                st.session_state["cluster_source_count"] = len(cluster_df)
                st.session_state["cluster_count_used"] = cluster_count
            except Exception as exc:
                st.session_state["cluster_result"] = None
                st.error(f"Не вдалося виконати кластеризацію: {exc}")

        cluster_result = st.session_state.get("cluster_result")
        if cluster_result is not None and not cluster_result.empty:
            cluster_total = cluster_result["Група"].nunique()
            st.caption(
                f"Сформовано {cluster_total} груп із "
                f"{len(cluster_result)} фраз. Назва кожної групи — "
                "її найчастотніша фраза; порядок фраз — за спаданням частотності."
            )

            # Aggregate monthly search volume for each cluster.
            cluster_summary = (
                cluster_result.groupby("Група", sort=False)
                .agg(
                    **{
                        "Кількість фраз": ("Ключова фраза", "count"),
                        "Сумарна частотність/міс.": ("Частотність", "sum"),
                    }
                )
                .reset_index()
                .sort_values("Сумарна частотність/міс.", ascending=False, kind="stable")
                .reset_index(drop=True)
            )
            cluster_summary["Сумарна частотність/міс."] = (
                cluster_summary["Сумарна частотність/міс."].map(
                    lambda value: f"{int(value):,}".replace(",", " ")
                )
            )
            st.markdown("**Сумарна частотність за групами**")
            st.dataframe(
                cluster_summary,
                use_container_width=True,
                hide_index=True,
            )
            st.caption(
                "Сума частотностей усіх фраз у групі. Це арифметична сума оцінок "
                "Keyword Planner; близькі за змістом запити можуть мати спільний попит, "
                "тому показник не є кількістю унікальних пошуків або користувачів."
            )

            st.markdown("**Фрази всередині груп**")
            st.dataframe(
                cluster_result,
                use_container_width=True,
                hide_index=True,
                height=min(650, 42 + 35 * len(cluster_result)),
            )
            cluster_csv = cluster_result.to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                "⬇ Завантажити кластери CSV",
                data=cluster_csv,
                file_name="keyword-clusters.csv",
                mime="text/csv",
                use_container_width=True,
            )


else:
    st.markdown(
        """
        <div class="ke-card" style="text-align:center;padding:34px 20px;margin-top:10px">
          <div style="font-size:2rem;margin-bottom:8px">⌕</div>
          <div style="font-family:Manrope;font-size:1.12rem;font-weight:800;color:#edf3ff">Тут з’являться результати</div>
          <div class="ke-help" style="max-width:540px;margin:8px auto 0">
            Додайте початкові запити, оберіть глибину розширення та натисніть «Запустити розширення».
            Знайдені фрази можна буде відфільтрувати й експортувати.
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

st.markdown(
    '<div style="text-align:center;color:#71839f;font-size:.74rem;margin-top:38px">'
    'KEYWORD EXPANDER · Локальний SEO-інструмент · Ваші API-ключі залишаються на цьому комп’ютері'
    '</div>',
    unsafe_allow_html=True,
)
