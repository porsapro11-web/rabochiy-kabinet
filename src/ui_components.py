"""Общие UI-компоненты: карточки, пустые состояния, статусные бейджи, метрики, таблицы."""

from __future__ import annotations

import streamlit as st

_STATUS_CSS = {
    "Новая": "koda-badge-new",
    "В работе": "koda-badge-progress",
    "Ожидает": "koda-badge-waiting",
    "Выполнена": "koda-badge-done",
    "Отменена": "koda-badge-cancelled",
    "Планирование": "koda-badge-new",
    "На паузе": "koda-badge-waiting",
    "Завершён": "koda-badge-done",
    "Запланирована": "koda-badge-new",
    "Проведена": "koda-badge-done",
    "Перенесена": "koda-badge-waiting",
    "Отменена ": "koda-badge-cancelled",
}


def badge(status: str) -> str:
    """HTML-бейдж статуса (цвет дополнен текстом, как требует оформление)."""
    css = _STATUS_CSS.get(status, "koda-badge-new")
    return f'<span class="koda-badge {css}">{status}</span>'


def empty_state(
    icon: str = "📋",
    title: str = "Нет данных",
    hint: str = "Загрузите данные или создайте запись.",
    action: str = "",
    key: str = "",
) -> bool:
    """Карточка понятного пустого состояния. True — нажата кнопка действия."""
    st.markdown(
        f"""
        <div class="koda-card">
            <div class="koda-empty">
                <div class="koda-empty-icon">{icon}</div>
                <div class="koda-empty-title">{title}</div>
                <div class="koda-empty-hint">{hint}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if action and key:
        _, col2, _ = st.columns([1, 2, 1])
        with col2:
            return st.button(action, key=key, use_container_width=True)
    return False


def metric_row(items: list[dict]) -> None:
    """Ряд карточек-показателей: label — предмет подсчёта, value, note — период/уточнение."""
    cols = st.columns(len(items))
    for col, it in zip(cols, items):
        with col:
            cls = "koda-metric-value" + (" warn" if it.get("warn") else "")
            st.markdown(
                f"""
                <div class="koda-metric">
                    <div class="koda-metric-label">{it.get("label", "")}</div>
                    <div class="{cls}">{it.get("value", "—")}</div>
                    <div class="koda-metric-note">{it.get("note", "")}</div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def html_table(headers: list[str], rows: list[list[str]]) -> None:
    """Таблица с читаемыми названиями столбцов и переносом длинных названий.

    Ячейки передаются уже готовыми HTML-строками (вызывающий экранирует текст).
    Обёртка даёт горизонтальную прокрутку на узком экране.
    """
    head = "".join(f"<th>{h}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows
    )
    st.markdown(
        f'<div class="koda-table-wrap"><table class="koda-table">'
        f"<thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>",
        unsafe_allow_html=True,
    )


REMINDER_TEXT = (
    "Перед выходом скачайте резервную копию. При следующем посещении загрузите её. "
    "Автосохранения между посещениями нет."
)


def backup_reminder(archive_bytes: bytes, file_name: str, in_backup_page: bool = False) -> None:
    """Постоянное напоминание о резервной копии — видно на каждой странице."""
    st.markdown(
        f"""
        <div class="koda-backup-bar">
            <h4>Работа сохраняется только в скачанном архиве</h4>
            <p>{REMINDER_TEXT}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if in_backup_page:
        return

    def _go_backup() -> None:
        st.session_state["nav"] = "Резервная копия"

    c1, c2, _ = st.columns([1.2, 1.2, 4])
    with c1:
        st.button(
            "Перейти к резервной копии",
            key="bar_go",
            use_container_width=True,
            on_click=_go_backup,
        )
    with c2:
        st.download_button(
            "Скачать копию",
            data=archive_bytes,
            file_name=file_name,
            mime="application/zip",
            key="bar_download",
            use_container_width=True,
        )
