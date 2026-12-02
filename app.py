"""Рабочий кабинет — приложение координатора компании «Северная линия».

  app.py                — точка входа, навигация и шесть разделов
  src/model.py          — модель данных; исходные коды записей сохраняются
  src/storage.py        — данные в сеансе пользователя + резервный zip-архив
  src/ingest.py         — разбор загруженного XLSX с четырьмя листами
  src/theme.py          — простая светлая компоновка
  src/ui_components.py  — карточки, пустые состояния, показатели, таблицы

Разделы: Задачи · Календарь · Материалы · Обзор · Отчёты · Резервная копия.
Данные пользователя хранятся только в его сеансе; при первом открытии кабинет
пуст, автосохранения между посещениями нет.
"""

from __future__ import annotations

import html
import sys
from datetime import date, time, timedelta
from pathlib import Path

import streamlit as st

# Гарантируем доступность пакета src при любом способе запуска
# (локально, из подпапки, на Streamlit Cloud).
_ROOT = Path(__file__).resolve().parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from src.ingest import parse_workbook
from src.model import (
    DEFAULT_CHECK_DATE,
    MAX_FILE_BYTES,
    MAX_TOTAL_BYTES,
    TASK_STATUSES,
)
from src.storage import (
    add_material,
    archive_file_name,
    build_archive,
    build_tasks_csv,
    collect_issues,
    describe_counts,
    ensure_workspace,
    parse_archive,
    reset_workspace,
    set_check_date,
    set_coordinator,
    set_workspace,
)
from src.theme import get_css
from src.ui_components import (
    badge,
    backup_reminder,
    empty_state,
    html_table,
    metric_row,
)

st.set_page_config(
    page_title="Рабочий кабинет — Северная линия",
    layout="wide",
    initial_sidebar_state="expanded",
)
st.markdown(get_css(), unsafe_allow_html=True)

esc = html.escape

NAV_ITEMS = ["Задачи", "Календарь", "Материалы", "Обзор", "Отчёты", "Резервная копия"]
WEEKDAYS = ["понедельник", "вторник", "среда", "четверг", "пятница", "суббота", "воскресенье"]
MIME_BY_KIND = {
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "txt": "text/plain",
}

ws = ensure_workspace()


# ── Вспомогательные функции ──────────────────────────────────────────

def fmt_date(d: date | None) -> str:
    return d.strftime("%d.%m.%Y") if d else "—"


def fmt_time(t: time | None) -> str:
    return t.strftime("%H:%M") if t else "—"


def sync_widget(key: str, options: list) -> None:
    """Убирает значение виджета из сеанса, если его нет среди доступных вариантов."""
    if key in st.session_state and st.session_state[key] not in options:
        del st.session_state[key]


def check_date_value() -> date:
    if ws.check_date:
        try:
            return date.fromisoformat(ws.check_date)
        except ValueError:
            pass
    return DEFAULT_CHECK_DATE


def task_filters(key_prefix: str):
    """Два фильтра выборки задач: проект и сотрудник."""
    proj_options = [""] + sorted(ws.projects)
    emp_options = [""] + sorted(ws.employees)
    sync_widget(f"{key_prefix}_proj", proj_options)
    sync_widget(f"{key_prefix}_emp", emp_options)
    col_p, col_e = st.columns(2)
    with col_p:
        project_code = st.selectbox(
            "Проект",
            proj_options,
            format_func=lambda c: "Все проекты" if not c else f"{ws.projects[c].name} ({c})",
            key=f"{key_prefix}_proj",
        )
    with col_e:
        employee_code = st.selectbox(
            "Сотрудник",
            emp_options,
            format_func=lambda c: "Все сотрудники" if not c else f"{ws.employees[c].full_name} ({c})",
            key=f"{key_prefix}_emp",
        )
    return project_code, employee_code


def load_result_panel() -> None:
    """Показывает итог последней загрузки XLSX (он переживает перезапуск страницы)."""
    result = st.session_state.get("_load_result")
    if not result:
        return
    if result["ok"]:
        st.success(
            f"Набор данных заменён файлом «{result['name']}»: проектов {result['projects']}, "
            f"сотрудников {result['employees']}, задач {result['tasks']}, встреч {result['meetings']}. "
            "Исходные коды записей сохранены."
        )
    else:
        st.error(
            f"Файл «{result['name']}» не принят. Текущие данные остались без изменений. "
            f"Найдено ошибок: {len(result['errors'])}."
        )
        for message in result["errors"][:20]:
            st.markdown(f"❗ {esc(message)}", unsafe_allow_html=True)
    if result["warnings"]:
        with st.expander(f"Замечания без отказа в загрузке: {len(result['warnings'])}", expanded=False):
            for message in result["warnings"][:50]:
                st.markdown(f"⚠️ {esc(message)}", unsafe_allow_html=True)


def apply_xlsx(uploaded) -> None:
    """Проверяет загруженный XLSX; при ошибках не трогает рабочее пространство."""
    new_ws, issues = parse_workbook(uploaded.getvalue())
    errors, warnings = collect_issues(issues)
    if errors:
        st.session_state["_load_result"] = {
            "ok": False,
            "name": uploaded.name,
            "errors": errors,
            "warnings": warnings,
        }
        return
    new_ws.check_date = ws.check_date or DEFAULT_CHECK_DATE.isoformat()
    new_ws.timezone = ws.timezone
    if new_ws.coordinator_code not in new_ws.employees:
        new_ws.coordinator_code = ""
    set_workspace(new_ws)
    st.session_state["_load_result"] = {
        "ok": True,
        "name": uploaded.name,
        "errors": [],
        "warnings": warnings,
        "projects": len(new_ws.projects),
        "employees": len(new_ws.employees),
        "tasks": len(new_ws.tasks),
        "meetings": len(new_ws.meetings),
    }
    st.rerun()


# ── Сайдбар: бренд, навигация, координатор ───────────────────────────

with st.sidebar:
    st.markdown('<div class="koda-brand">Северная линия</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="koda-brand-sub">Операционное сопровождение<br>Рабочий кабинет</div>',
        unsafe_allow_html=True,
    )

    page = st.radio(
        "Разделы",
        NAV_ITEMS,
        index=NAV_ITEMS.index("Задачи"),
        key="nav",
        label_visibility="collapsed",
    )

    st.markdown('<div class="koda-side-divider"></div>', unsafe_allow_html=True)
    coord_options = [""] + sorted(ws.employees)
    sync_widget("coord", coord_options)
    if ws.coordinator_code in coord_options and st.session_state.get("coord") != ws.coordinator_code:
        st.session_state["coord"] = ws.coordinator_code
    coordinator_code = st.selectbox(
        "Координатор",
        coord_options,
        format_func=lambda c: "— не выбран —" if not c else f"{ws.employees[c].full_name} ({c})",
        key="coord",
    )
    set_coordinator(coordinator_code)
    st.markdown(
        '<div class="koda-side-note">Данные хранятся только в этом сеансе. '
        "Автосохранения между посещениями нет.</div>",
        unsafe_allow_html=True,
    )


# ── Шапка страницы ───────────────────────────────────────────────────

coord = ws.coordinator()
if coord:
    user_name, user_role = coord.full_name, coord.role or "Сотрудник"
else:
    user_name, user_role = "Марина Соколова", "Координатор проектов"
initials = "".join(w[0] for w in user_name.split()[:2]).upper()

TITLES = {
    "Задачи": "Загрузка исходного XLSX, фильтры и статус задач",
    "Календарь": "Встречи выбранной недели по дням",
    "Материалы": "DOCX и TXT: загрузка, привязка к проекту, скачивание",
    "Обзор": "Всего, выполнено и просрочено по выбранной выборке",
    "Отчёты": "Скачивание текущей выборки задач в CSV",
    "Резервная копия": "Архив со всеми данными и оригиналами материалов",
}

left, right = st.columns([3, 1])
with left:
    st.markdown('<div class="koda-eyebrow">Рабочий кабинет</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="koda-section-title">{page}</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="koda-section-subtitle">{TITLES[page]}</div>', unsafe_allow_html=True)
with right:
    st.markdown(
        f"""
        <div class="koda-user" style="justify-content:flex-end;">
            <div class="koda-avatar">{esc(initials)}</div>
            <div>
                <div class="koda-user-name">{esc(user_name)}</div>
                <div class="koda-user-role">{esc(user_role)}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

empty = ws.is_empty

# ── Раздел «Задачи» ──────────────────────────────────────────────────

if page == "Задачи":
    st.markdown(
        '<div class="koda-card"><div class="koda-card-header">Исходный XLSX</div>'
        '<div class="koda-card-sub">Файл с листами «Проекты», «Сотрудники», «Задачи», «Встречи». '
        "Проверяются необходимые столбцы, даты, уникальность кодов и ссылки на проекты и сотрудников. "
        "При ошибке текущие данные остаются без изменений; успешная загрузка заменяет набор целиком, "
        "дубликаты не накапливаются. Файл читается в памяти и не сохраняется на диск.</div>",
        unsafe_allow_html=True,
    )
    uploaded = st.file_uploader(
        "Загрузите XLSX с четырьмя листами",
        type=["xlsx"],
        key="xlsx_file",
    )
    if uploaded is not None:
        if st.button("Заменить набор данных этим файлом", key="apply_xlsx", type="primary"):
            apply_xlsx(uploaded)
        else:
            st.caption("Файл выбран. Замена набора выполняется только по кнопке.")
    load_result_panel()
    st.markdown("</div>", unsafe_allow_html=True)

    if empty:
        empty_state(
            icon="📋",
            title="Задач ещё нет",
            hint="Загрузите исходный XLSX кнопкой выше. Автоматически данные не подгружаются.",
        )
    else:
        project_code, employee_code = task_filters("tk")
        status_msg = st.session_state.pop("_task_status_msg", None)
        if status_msg:
            st.success(status_msg)
        tasks = ws.filtered_tasks(project_code, employee_code)
        st.caption(
            f"Показано {len(tasks)} задач из {len(ws.tasks)}"
            + (f", проект {ws.project_name(project_code)}" if project_code else "")
            + (f", сотрудник {ws.employee_name(employee_code)}" if employee_code else "")
        )
        if not tasks:
            empty_state(
                icon="🔍",
                title="Под выбранные фильтры задач нет",
                hint="Выберите другой проект или сотрудника.",
            )
        else:
            st.markdown(
                '<div class="koda-card"><div class="koda-card-header">Список задач</div>',
                unsafe_allow_html=True,
            )
            check_date = check_date_value()
            rows = []
            for t in tasks:
                due = t.due_date
                due_html = (
                    f"<b style='color:#C77700'>{fmt_date(due)}</b>" if t.is_overdue(check_date) else fmt_date(due)
                )
                rows.append(
                    [
                        esc(t.code),
                        f"{esc(t.title)}<span class='sub'>{esc(ws.project_name(t.project_code))}</span>",
                        esc(ws.employee_name(t.assignee_code)),
                        badge(t.status),
                        f"<span class='num'>{fmt_date(t.plan_date)}</span>",
                        f"<span class='num'>{due_html}</span>",
                    ]
                )
            html_table(
                ["Код задачи", "Название задачи и проект", "Ответственный", "Статус", "Дата плана", "Срок"],
                rows,
            )
            st.caption("Красным отмечен срок просроченной задачи (срок раньше контрольной даты раздела «Обзор»).")
            st.markdown("</div>", unsafe_allow_html=True)

            st.markdown(
                '<div class="koda-card"><div class="koda-card-header">Изменить статус выбранной задачи</div>'
                '<div class="koda-card-sub">Статус сохраняется в сеансе и попадает в резервную копию.</div>',
                unsafe_allow_html=True,
            )
            codes = [t.code for t in tasks]
            sync_widget("task_pick", codes)
            task_code = st.selectbox(
                "Задача",
                codes,
                format_func=lambda c: f"{c} — {ws.tasks[c].title}",
                key="task_pick",
            )
            current = ws.tasks[task_code].status
            st.caption(f"Текущий статус: {current}")
            new_status = st.selectbox(
                "Новый статус",
                list(TASK_STATUSES),
                format_func=lambda s: f"{s}" + (" (текущий)" if s == current else ""),
                key="task_status",
            )
            if st.button("Применить статус", key="task_apply", disabled=new_status == current):
                ws.tasks[task_code].status = new_status
                st.session_state["_task_status_msg"] = (
                    f"Задача {task_code}: статус изменён на «{new_status}»."
                )
                st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

# ── Раздел «Календарь» ───────────────────────────────────────────────

elif page == "Календарь":
    if empty:
        empty_state(
            icon="📅",
            title="Календарь пуст",
            hint="Встречи появятся после загрузки исходного XLSX в разделе «Задачи».",
        )
    else:
        day = st.date_input("Неделя (выберите любой её день)", value=check_date_value(), key="cal_week")
        monday = day - timedelta(days=day.weekday())
        sunday = monday + timedelta(days=6)
        week_meetings = [
            m for m in ws.meetings.values() if m.date and monday <= m.date <= sunday
        ]
        st.caption(
            f"Неделя с {fmt_date(monday)} по {fmt_date(sunday)}; встреч: {len(week_meetings)}"
        )
        if not week_meetings:
            empty_state(
                icon="📅",
                title="На этой неделе встреч нет",
                hint="Выберите другую неделю.",
            )
        else:
            for offset in range(7):
                day_i = monday + timedelta(days=offset)
                day_meetings = ws.meetings_for_date(day_i)
                if not day_meetings:
                    continue
                st.markdown(
                    f'<div class="koda-card"><div class="koda-card-header">'
                    f"{WEEKDAYS[day_i.weekday()]}, {fmt_date(day_i)}</div>",
                    unsafe_allow_html=True,
                )
                for m in day_meetings:
                    names = ", ".join(ws.employee_name(c) for c in m.participants()) or "участники не указаны"
                    st.markdown(
                        f"""
                        <div class="koda-meeting-row">
                            <div class="koda-meeting-time">{fmt_time(m.start_time)}<br>{fmt_time(m.end_time)}</div>
                            <div class="koda-meeting-body">
                                <div class="koda-meeting-title">{esc(m.topic)}</div>
                                <div class="koda-meeting-meta">{esc(m.code)} · {esc(ws.project_name(m.project_code))} · {esc(m.place) or 'место не указано'}</div>
                                <div class="koda-meeting-meta">Участники: {esc(names)}</div>
                            </div>
                            <div>{badge(m.status)}</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                st.markdown("</div>", unsafe_allow_html=True)

# ── Раздел «Материалы» ───────────────────────────────────────────────

elif page == "Материалы":
    st.markdown(
        '<div class="koda-card"><div class="koda-card-header">Загрузка материалов (DOCX, TXT)</div>'
        '<div class="koda-card-sub">Оригиналы хранятся в сеансе как есть: приложение их не открывает, '
        f"не разбирает и не исполняет. Не больше {MAX_FILE_BYTES // 1048576} МБ на файл и "
        f"{MAX_TOTAL_BYTES // 1048576} МБ на все материалы. Сейчас занято "
        f"{ws.materials_total_bytes() / 1048576:.2f} МБ. Файл с уже имеющимся именем заменяется, "
        "дубликаты не накапливаются.</div>",
        unsafe_allow_html=True,
    )
    proj_options = [""] + sorted(ws.projects)
    sync_widget("mat_proj", proj_options)
    project_code = st.selectbox(
        "Привязать к проекту",
        proj_options,
        format_func=lambda c: "— без проекта —" if not c else f"{ws.projects[c].name} ({c})",
        key="mat_proj",
    )
    if not ws.projects:
        st.caption("Список проектов появится после загрузки исходного XLSX в разделе «Задачи».")
    files = st.file_uploader(
        "Выберите файлы DOCX или TXT",
        type=["docx", "txt"],
        accept_multiple_files=True,
        key="mat_files",
    )
    if files and st.button("Добавить материалы", key="mat_add", type="primary"):
        added, failed = [], []
        for f in files:
            message = add_material(ws, f.name, f.getvalue(), project_code)
            (failed if message else added).append(message or f.name)
        if added:
            st.success(f"Добавлено материалов: {len(added)}.")
        for message in failed:
            st.error(esc(message), unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

    materials = ws.materials_overview()
    st.markdown(
        '<div class="koda-card"><div class="koda-card-header">Список материалов</div>'
        f'<div class="koda-card-sub">Всего: {len(materials)}. Скачивается оригинал файла.</div>',
        unsafe_allow_html=True,
    )
    if not materials:
        empty_state(
            icon="📁",
            title="Материалов пока нет",
            hint="Загрузите DOCX или TXT кнопкой выше.",
        )
    else:
        html_table(
            ["Файл", "Тип", "Проект", "Размер"],
            [
                [
                    esc(m["file_name"]),
                    esc(m["kind"].upper()),
                    esc(m["project"]),
                    f"<span class='num'>{m['size_bytes'] / 1024:.0f} КБ</span>",
                ]
                for m in materials
            ],
        )
        for m in materials:
            col_a, col_b = st.columns([2, 1])
            with col_b:
                st.download_button(
                    f"Скачать «{m['file_name']}»",
                    data=m["data"],
                    file_name=m["file_name"],
                    mime=MIME_BY_KIND.get(m["kind"], "application/octet-stream"),
                    key=f"dl_{m['file_name']}",
                    use_container_width=True,
                )
    st.markdown("</div>", unsafe_allow_html=True)

# ── Раздел «Обзор» ───────────────────────────────────────────────────

elif page == "Обзор":
    if empty:
        empty_state(
            icon="🗂️",
            title="Рабочее пространство пусто",
            hint="Загрузите исходный XLSX в разделе «Задачи» — показатели появятся по вашим данным.",
        )
    else:
        project_code, employee_code = task_filters("ov")
        col_d, _ = st.columns([1, 2])
        with col_d:
            check_date = st.date_input(
                "Контрольная дата",
                value=check_date_value(),
                key="ov_check",
                help="Просроченной считается незавершённая и неотменённая задача со сроком строго раньше этой даты.",
            )
        set_check_date(check_date.isoformat())
        tasks = ws.filtered_tasks(project_code, employee_code)
        stats = ws.stats(tasks, check_date)
        metric_row(
            [
                {"label": "Всего задач", "value": stats["total"], "note": "в выбранной выборке"},
                {"label": "Выполнено задач", "value": stats["done"], "note": "статус «Выполнена»"},
                {
                    "label": "Просрочено задач",
                    "value": stats["overdue"],
                    "note": f"срок раньше {fmt_date(check_date)}",
                    "warn": stats["overdue"] > 0,
                },
            ]
        )
        st.caption(
            f"Выборка: {len(tasks)} задач из {len(ws.tasks)}"
            + (f", проект {ws.project_name(project_code)}" if project_code else "")
            + (f", сотрудник {ws.employee_name(employee_code)}" if employee_code else "")
            + ". Все значения посчитаны по данным сеанса."
        )

# ── Раздел «Отчёты» ──────────────────────────────────────────────────

elif page == "Отчёты":
    if empty:
        empty_state(
            icon="📊",
            title="Выгружать нечего",
            hint="Сначала загрузите исходный XLSX в разделе «Задачи».",
        )
    else:
        project_code, employee_code = task_filters("rp")
        tasks = ws.filtered_tasks(project_code, employee_code)
        st.markdown(
            '<div class="koda-card"><div class="koda-card-header">Текущая выборка задач</div>'
            f'<div class="koda-card-sub">Задач в выборке: {len(tasks)} из {len(ws.tasks)}. '
            "CSV формируется из данных сеанса: UTF-8 с BOM, разделитель «;».</div>",
            unsafe_allow_html=True,
        )
        st.download_button(
            "Скачать выборку задач (CSV)",
            data=build_tasks_csv(ws, project_code, employee_code),
            file_name=f"zadachi_{date.today():%d-%m-%Y}.csv",
            mime="text/csv",
            key="report_csv",
            disabled=not tasks,
        )
        st.markdown("</div>", unsafe_allow_html=True)

# ── Раздел «Резервная копия» ─────────────────────────────────────────

elif page == "Резервная копия":
    st.markdown(
        '<div class="koda-card"><div class="koda-card-header">Скачать резервную копию</div>'
        '<div class="koda-card-sub">zip-архив содержит все данные сеанса, оригиналы материалов и их связи '
        "независимо от фильтров разделов: workspace.json, каталог materials/, manifest.json, README.txt. "
        "Исходные коды записей (PR, EMP, TSK, MTG) сохраняются.</div>",
        unsafe_allow_html=True,
    )
    st.caption(describe_counts(ws) if not empty else "Текущий сеанс пуст — копия будет содержать только настройки.")
    st.download_button(
        "Скачать резервную копию",
        data=build_archive(),
        file_name=archive_file_name(),
        mime="application/zip",
        key="backup_download",
    )
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown(
        '<div class="koda-card"><div class="koda-card-header">Восстановить из архива</div>'
        '<div class="koda-card-sub">Архив проверяется целиком: структура, коды записей, связи и лимиты '
        "размеров материалов (5 МБ на файл, 20 МБ всего). Записи читаются в памяти, на диск не извлекаются. "
        "Некорректный архив не меняет данные сеанса.</div>",
        unsafe_allow_html=True,
    )
    upl = st.file_uploader("Загрузите архив копии (.zip)", type=["zip"], key="backup_file")
    confirm = st.checkbox("Подтверждаю замену данных текущего сеанса содержимым архива", key="restore_confirm")
    if upl is not None and st.button("Проверить и восстановить", key="restore_btn", disabled=not confirm):
        try:
            restored, _manifest = parse_archive(upl.getvalue())
        except ValueError as exc:
            st.error(f"Архив не принят. Данные сеанса не изменены. Причина: {esc(exc)}", unsafe_allow_html=True)
        else:
            set_workspace(restored)
            st.success(f"Восстановлено из «{upl.name}»: {describe_counts(restored)}.")
    st.markdown("</div>", unsafe_allow_html=True)

    st.markdown(
        '<div class="koda-card"><div class="koda-card-header">Новый сеанс</div>'
        '<div class="koda-card-sub">Полностью очищает данные текущего сеанса. Скачайте копию заранее.</div>',
        unsafe_allow_html=True,
    )
    reset_confirm = st.checkbox("Подтверждаю удаление данных сеанса", key="reset_confirm")
    if st.button("Начать пустой сеанс", key="reset_btn", disabled=not reset_confirm):
        reset_workspace()
        st.rerun()
    st.markdown("</div>", unsafe_allow_html=True)

# ── Постоянное напоминание о резервной копии ─────────────────────────

backup_reminder(build_archive(), archive_file_name(), in_backup_page=(page == "Резервная копия"))
