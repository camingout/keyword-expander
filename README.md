# Keyword Expander

Локальний Windows-застосунок для ітеративного розширення семантичного ядра за допомогою Google Keyword Planner.

## Що вже реалізовано

- Streamlit-інтерфейс українською мовою.
- Введення початкових ключових фраз списком.
- Розширення в декілька ітерацій (глибина 1–5).
- Пакетна відправка фраз (10 / 20 / 50 за один виклик).
- Видалення дублікатів між ітераціями.
- Отримання середньомісячного пошуку, конкуренції та діапазону ставок CPC.
- Експорт результатів у CSV та XLSX.
- Локальний запуск без VPS та без публікації облікових даних.

## Двигун Google Keyword Planner

Для Google Ads API використовується Windows x64 binary з відкритого проєкту
[google-keyword-planner-mcp](https://github.com/ncosentino/google-keyword-planner-mcp).

Під час запуску `setup.bat` завантажується останній реліз у локальну папку `bin/`.
Бінарний файл не комітиться в цей репозиторій. Python-код запускає його локально через MCP stdio.

Upstream-проєкт має ліцензію MIT. Його ліцензія та авторство залишаються за автором оригінального проєкту.

## Встановлення на Windows 10/11

1. Встановіть Python 3.11 (64-bit): https://www.python.org/downloads/
2. Під час встановлення увімкніть **Add python.exe to PATH**.
3. Завантажте цей репозиторій або виконайте:

   ```powershell
   git clone https://github.com/camingout/keyword-expander.git
   cd keyword-expander
   ```

4. Запустіть `setup.bat`.
5. Заповніть локальний файл `.env` OAuth-даними Google Ads API.
6. Запустіть `run.bat`.

## Налаштування Google Ads API

Потрібні:

- OAuth Client ID;
- OAuth Client Secret;
- OAuth Refresh Token;
- Google Ads Customer ID (акаунт, до якого має доступ авторизований Google-користувач).

`GOOGLE_ADS_LOGIN_CUSTOMER_ID` потрібен лише тоді, коли цільовий акаунт є підлеглим акаунтом у Manager/MCC.

**Developer Token не додається до конфігурації цієї інтеграції:** upstream-проєкт перейшов на актуальну схему API без обов'язкового developer token. Для доступу до production-акаунтів Google Cloud project має отримати потрібний рівень доступу Google Ads API (Explorer або вище). Саме ввімкнення API в Cloud Console цього не замінює.

У файлі `.env.example` вже вказані базові налаштування для України та української мови. Реальні секрети зберігайте тільки в `.env`. Не надсилайте Client Secret або Refresh Token у чат і не додавайте `.env` до Git.

## Як працює розширення

1. Початкові фрази діляться на пакети заданого розміру.
2. Keyword Planner повертає ідеї для кожного пакета.
3. Дублікати прибираються без урахування регістру.
4. Нові фрази стають вхідними для наступної ітерації.
5. Результат збирається в одну таблицю та експортується.

## Структура

- `app.py` — інтерфейс Streamlit.
- `keyword_expander/mcp_client.py` — локальний MCP-клієнт для upstream engine.
- `keyword_expander/expansion.py` — пакетна та рекурсивна логіка розширення.
- `scripts/install_keyword_planner.ps1` — завантаження актуального Windows x64 engine.
- `setup.bat`, `run.bat` — встановлення та запуск.

## Ліцензія

Код цього застосунку — окремий проєкт. Для upstream Keyword Planner MCP діє MIT License; див. оригінальний репозиторій.
