"""Local rule-based search intent and negative keyword suggestions."""

from __future__ import annotations

import re


INTENT_RULES = {
    "Навігаційний": [
        r"\b(офіційний сайт|сайт|особистий кабінет|увійти|вхід|логін|контакти)\b",
        r"\b(official website|website|login|sign in|account|contacts)\b",
        r"\b(strona internetowa|oficjalna strona|logowanie)\b",
    ],
    "Транзакційний": [
        r"\b(купити|куплю|замовити|замовлення|ціна|ціни|вартість|записатися|записатись|бронювання|забронювати|орендувати|доставка|оплатити|купить|заказать|стоимость|цена|записаться|бронирование)\b",
        r"\b(buy|purchase|order|price|pricing|book|booking|rent|hire|download|install|cena|kup|zamowic|rezerwacja)\b",
    ],
    "Комерційний": [
        r"\b(кращий|найкращий|топ|рейтинг|порівняння|порівняти|відгуки|огляд|вибрати|вибір|альтернатива|переваги|недоліки|рейтинг|сравнение|отзывы|лучший|топ)\b",
        r"\b(best|top|review|reviews|comparison|compare|versus|vs\.?|rating|alternative|pros and cons|recenzje|porownanie|najlepszy)\b",
    ],
    "Інформаційний": [
        r"\b(як|що таке|чому|коли|де|для чого|інструкція|інструкції|пояснення|приклад|схема|керівництво|навчитися|навчання|уроки|своїми руками|как|что такое|почему|инструкция|обучение)\b",
        r"\b(how to|what is|why|when|where|guide|tutorial|instructions|meaning|definition|learn|lesson|manual|poradnik|jak|co to jest)\b",
    ],
}

NEGATIVE_RULES = [
    (r"\b(вакансія|вакансии|робота|працевлаштування|зарплата|резюме|кар'єра|карьера)\b", "Робота та працевлаштування"),
    (r"\b(реферат|курсова|курсовая|дипломна|дипломная|презентація|презентация|шпаргалка)\b", "Навчальні роботи та матеріали"),
    (r"\b(безкоштовно|бесплатно|free|бесплатный|безкоштовний)\b", "Безкоштовні пропозиції"),
    (r"\b(б\/у|бу|уживаний|уживані|подержанный|подержанные|used)\b", "Вживані товари"),
]


def classify_intent(phrase: str) -> str:
    """Classify a query conservatively; ambiguous phrases remain unclassified."""
    text = str(phrase or "").casefold()
    for intent in ("Навігаційний", "Транзакційний", "Комерційний", "Інформаційний"):
        if any(re.search(pattern, text, flags=re.IGNORECASE) for pattern in INTENT_RULES[intent]):
            return intent
    return "Не визначено"


def negative_reason(phrase: str) -> str | None:
    """Return why a phrase may be irrelevant; suggestions always require user review."""
    text = str(phrase or "").casefold()
    for pattern, reason in NEGATIVE_RULES:
        if re.search(pattern, text, flags=re.IGNORECASE):
            return reason
    return None
