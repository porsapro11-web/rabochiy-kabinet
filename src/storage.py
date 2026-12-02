"""Сеансовое хранение рабочего пространства и резервный архив.

Данные хранятся только в st.session_state текущего пользователя.
Резервная копия — zip-архив (workspace.json + materials/<файлы> + manifest.json
+ README.txt): все данные, оригиналы материалов и их связи, независимо от
фильтров. Пользователь скачивает архив сам и загружает обратно при следующем
посещении. Общая папка для загруженных файлов и внешняя база данных не
используются: записи архива читаются в памяти, на диск не извлекаются.
"""

from __future__ import annotations

import io
import json
import posixpath
import zipfile
from datetime import datetime
from typing import Dict, List, Optional, Tuple

import streamlit as st

from .model import (
    MAX_FILE_BYTES,
    MAX_TOTAL_BYTES,
    MATERIAL_KINDS,
    DocumentRecord,
    LoadIssue,
    Workspace,
)

_WORKSPACE_KEY = "office_cabinet_workspace"
_MATERIALS_DIR = "materials"


# ── Рабочее пространство сеанса ──────────────────────────────────────

def ensure_workspace() -> Workspace:
    """Возвращает Workspace из сеанса; при первом обращении создаёт пустой."""
    ws = st.session_state.get(_WORKSPACE_KEY)
    if not isinstance(ws, Workspace):
        ws = Workspace()
        st.session_state[_WORKSPACE_KEY] = ws
    return ws


def set_workspace(ws: Workspace) -> None:
    st.session_state[_WORKSPACE_KEY] = ws


def reset_workspace() -> None:
    """Полный сброс: рабочее пространство, материалы и следы загрузок."""
    for key in list(st.session_state.keys()):
        if key == _WORKSPACE_KEY or key.startswith(("_load", "_report", "_task")):
            del st.session_state[key]


# ── Настройки сеанса ─────────────────────────────────────────────────

def set_timezone(tz: str) -> None:
    ensure_workspace().timezone = tz


def set_coordinator(code: str) -> None:
    ensure_workspace().coordinator_code = code


def set_check_date(d: str) -> None:
    ensure_workspace().check_date = d


# ── Отчёт по задачам (CSV) ───────────────────────────────────────────

def build_tasks_csv(ws: Workspace, project_code: str = "", employee_code: str = "") -> bytes:
    """Текущая выборка задач в CSV: UTF-8 с BOM, разделитель «;»."""
    import csv

    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";")
    writer.writerow(
        [
            "Код задачи",
            "Код проекта",
            "Название задачи",
            "Код ответственного",
            "Статус",
            "Приоритет",
            "Дата плана",
            "Начало работы",
            "План, ч",
            "Срок",
            "Дата завершения",
            "Комментарий",
        ]
    )
    for t in ws.filtered_tasks(project_code, employee_code):
        writer.writerow(
            [
                t.code,
                t.project_code,
                t.title,
                t.assignee_code,
                t.status,
                t.priority,
                t.plan_date.isoformat() if t.plan_date else "",
                t.start_time.strftime("%H:%M") if t.start_time else "",
                t.planned_hours if t.planned_hours is not None else "",
                t.due_date.isoformat() if t.due_date else "",
                t.done_date.isoformat() if t.done_date else "",
                t.comment,
            ]
        )
    return buf.getvalue().encode("utf-8-sig")


# ── Материалы пользователя (DOCX/TXT) ────────────────────────────────

def safe_file_name(name: str) -> str:
    """Только имя файла, без пути: загрузка не должна указывать на каталог."""
    name = name.replace("\\", "/")
    return posixpath.basename(name.strip())


def add_material(ws: Workspace, file_name: str, data: bytes, project_code: str) -> Optional[str]:
    """Добавляет (или заменяет по имени) материал. Возвращает текст ошибки."""
    name = safe_file_name(file_name)
    if not name:
        return "не удалось определить имя файла"
    kind = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if kind not in MATERIAL_KINDS:
        return f"файл «{name}»: допустимы только DOCX и TXT"
    if len(data) > MAX_FILE_BYTES:
        return f"файл «{name}»: {len(data) / 1048576:.1f} МБ — больше 5 МБ на файл"
    other = len(data) if name in ws.documents else 0
    if ws.materials_total_bytes() - other + len(data) > MAX_TOTAL_BYTES:
        return f"файл «{name}»: суммарный объём материалов превысил бы 20 МБ"
    if project_code and project_code not in ws.projects:
        return f"файл «{name}»: проект {project_code} не найден"
    ws.documents[name] = DocumentRecord(
        file_name=name,
        kind=kind,
        project_code=project_code,
        size_bytes=len(data),
        uploaded_at=datetime.now().isoformat(timespec="seconds"),
        data=data,
    )
    return None


# ── Резервный архив ──────────────────────────────────────────────────

def archive_file_name() -> str:
    return f"rabochiy_kabinet_{datetime.now():%Y-%m-%d_%H-%M}.zip"


def build_archive(workspace: Optional[Workspace] = None) -> bytes:
    """Собирает zip-архив состояния целиком: данные, оригиналы материалов и их
    связи — независимо от фильтров раздела.

    По умолчанию архивируется рабочее пространство текущего сеанса.
    """
    ws = workspace if workspace is not None else ensure_workspace()
    materials_bytes = ws.materials_total_bytes()
    manifest = {
        "app": "Рабочий кабинет — Северная линия",
        "version": 2,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "timezone": ws.timezone,
        "coordinator_code": ws.coordinator_code,
        "check_date": ws.check_date,
        "projects": len(ws.projects),
        "employees": len(ws.employees),
        "tasks": len(ws.tasks),
        "meetings": len(ws.meetings),
        "materials": len(ws.documents),
        "materials_bytes": materials_bytes,
    }
    readme = "\n".join(
        [
            "Рабочий кабинет — резервная копия",
            f"Создана: {manifest['generated_at']}",
            "",
            "Состав архива:",
            "  workspace.json     — полное состояние (коды записей сохранены);",
            f"  {_MATERIALS_DIR}/           — оригиналы материалов (DOCX/TXT);",
            "  manifest.json      — краткая сводка на момент создания;",
            "  README.txt         — эта памятка.",
            "",
            "Как продолжить работу:",
            "  откройте приложение, раздел «Резервная копия»,",
            "  загрузите этот архив — данные восстановятся в сеансе.",
            "  Автосохранения между посещениями нет.",
        ]
    )
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("workspace.json", ws.to_json())
        for doc in sorted(ws.documents.values(), key=lambda d: d.file_name):
            zf.writestr(f"{_MATERIALS_DIR}/{doc.file_name}", doc.data)
        zf.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        zf.writestr("README.txt", readme)
    return buf.getvalue()


def _fail(message: str) -> None:
    raise ValueError(message)


def parse_archive(data: bytes) -> Tuple[Workspace, dict]:
    """Проверяет архив и возвращает (workspace, manifest).

    Проверки: структура архива, корректность workspace.json, коды записей
    (не пустые и совпадают с ключами), связи (задачи → проекты и сотрудники,
    встречи → проекты и участники, материалы → проекты), лимиты размеров
    материалов. При любой проблеме — ValueError, данные сеанса не меняются.
    Всё содержимое читается в памяти, на диск ничего не извлекается.
    """
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            names = set(zf.namelist())
            if "workspace.json" not in names:
                _fail("в архиве нет файла workspace.json")
            try:
                ws = Workspace.from_json(zf.read("workspace.json").decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError, TypeError, KeyError) as exc:
                _fail(f"workspace.json повреждён: {exc}")
            manifest: dict = {}
            if "manifest.json" in names:
                try:
                    manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    manifest = {}
            originals: Dict[str, bytes] = {}
            for name in zf.namelist():
                if name.startswith(f"{_MATERIALS_DIR}/") and not name.endswith("/"):
                    original = name[len(_MATERIALS_DIR) + 1 :]
                    if not original or "/" in original or "\\" in original or original in ("..", "."):
                        _fail(f"некорректное имя файла в архиве: {name}")
                    originals[original] = zf.read(name)
    except zipfile.BadZipFile as exc:
        _fail(f"файл не является zip-архивом: {exc}")

    # Коды записей: ключ словаря обязан совпадать с кодом, код не пустой.
    for kind, items, attr in (
        ("проекта", ws.projects, "code"),
        ("сотрудника", ws.employees, "code"),
        ("задачи", ws.tasks, "code"),
        ("встречи", ws.meetings, "code"),
    ):
        for key, item in items.items():
            if not key or getattr(item, attr) != key:
                _fail(f"код {kind} «{getattr(item, attr) or '—'}» не совпадает с ключом записи «{key or '—'}»")

    # Связи.
    for t in ws.tasks.values():
        if t.project_code not in ws.projects:
            _fail(f"задача {t.code} ссылается на проект {t.project_code or '—'}, которого нет в архиве")
        if t.assignee_code not in ws.employees:
            _fail(f"задача {t.code} ссылается на сотрудника {t.assignee_code or '—'}, которого нет в архиве")
    for m in ws.meetings.values():
        if m.project_code not in ws.projects:
            _fail(f"встреча {m.code} ссылается на проект {m.project_code or '—'}, которого нет в архиве")
        unknown = [c for c in m.participants() if c not in ws.employees]
        if unknown:
            _fail(f"встреча {m.code} ссылается на неизвестных сотрудников: {', '.join(unknown)}")
    if ws.coordinator_code and ws.coordinator_code not in ws.employees:
        _fail(f"координатор {ws.coordinator_code} отсутствует среди сотрудников архива")

    # Материалы: связь с проектом, наличие оригинала, лимиты размеров.
    total = 0
    for key, doc in ws.documents.items():
        name = safe_file_name(doc.file_name)
        if not name or name != key:
            _fail(f"имя материала «{doc.file_name or '—'}» некорректно или не совпадает с ключом")
        if doc.kind not in MATERIAL_KINDS:
            _fail(f"материал {name}: недопустимый тип «{doc.kind}»")
        if doc.project_code and doc.project_code not in ws.projects:
            _fail(f"материал {name} ссылается на проект {doc.project_code}, которого нет в архиве")
        original = originals.get(name)
        if original is None:
            _fail(f"материал {name}: в архиве нет оригинала файла")
        if doc.size_bytes != len(original):
            _fail(f"материал {name}: размер в описании ({doc.size_bytes}) не совпадает с оригиналом ({len(original)})")
        if len(original) > MAX_FILE_BYTES:
            _fail(f"материал {name}: больше 5 МБ на файл")
        total += len(original)
        doc.data = original
    if total > MAX_TOTAL_BYTES:
        _fail(f"суммарный объём материалов {total / 1048576:.1f} МБ — больше 20 МБ")
    extra = sorted(set(originals) - set(ws.documents))
    if extra:
        _fail(f"в архиве есть оригиналы без описания: {', '.join(extra[:5])}")
    return ws, manifest


def describe_counts(ws: Workspace) -> str:
    return (
        f"проектов {len(ws.projects)}, сотрудников {len(ws.employees)}, задач {len(ws.tasks)}, "
        f"встреч {len(ws.meetings)}, материалов {len(ws.documents)} "
        f"({ws.materials_total_bytes() / 1048576:.1f} МБ)"
    )


def collect_issues(issues: List[LoadIssue]) -> Tuple[List[str], List[str]]:
    """(ошибки, предупреждения) из списка замечаний — для показа пользователю."""
    errors = [i.message for i in issues if i.severity == "error"]
    warnings = [i.message for i in issues if i.severity != "error"]
    return errors, warnings
