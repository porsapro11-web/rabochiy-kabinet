"""Разбор исходного XLSX с четырьмя листами («Проекты», «Сотрудники», «Задачи», «Встречи»).

Вызывается только по кнопке пользователя в разделе «Задачи». Файл читается
из памяти загрузки, на диск не сохраняется и не изменяется.

Результат — НОВОЕ рабочее пространство (повторная загрузка заменяет набор,
а не добавляет дубликаты). Перед заменой выполняется проверка:
необходимые столбцы, распознавание дат, уникальность кодов, ссылки задач
и встреч на проекты и сотрудников. Любая ошибка (severity="error") означает
«текущие данные остаются без изменений». Исходные коды записей сохраняются.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .model import (
    MEETING_STATUSES,
    PROJECT_STATUSES,
    TASK_PRIORITIES,
    TASK_STATUSES,
    Employee,
    LoadIssue,
    Meeting,
    Project,
    Task,
    Workspace,
    split_codes,
)

_EXCEL_EPOCH = date(1899, 12, 30)

# Листы, которые обязаны присутствовать в файле.
REQUIRED_SHEETS = ("Проекты", "Сотрудники", "Задачи", "Встречи")

# Обязательные и дополнительные столбцы каждого листа (имена нормализованы).
_PROJECT_REQUIRED = {"code": "кодпроекта", "name": "названиепроекта"}
_PROJECT_EXTRA = {
    "owner_code": "кодвладельца",
    "start": "начало",
    "finish": "завершение",
    "status": "статус",
    "goal": "цельпроекта",
}
_EMPLOYEE_REQUIRED = {"code": "кодсотрудника", "full_name": "фио"}
_EMPLOYEE_EXTRA = {"role": "должность", "department": "подразделение"}
_TASK_REQUIRED = {
    "code": "кодзадачи",
    "project_code": "кодпроекта",
    "title": "названиезадачи",
    "assignee_code": "кодответственного",
    "status": "статус",
    "priority": "приоритет",
    "plan_date": "датаплана",
    "due_date": "срок",
}
_TASK_EXTRA = {
    "start_time": "началоработы",
    "planned_hours": "план,ч",
    "done_date": "датазавершения",
    "comment": "комментарий",
}
_MEETING_REQUIRED = {
    "code": "кодвстречи",
    "project_code": "кодпроекта",
    "topic": "темавстречи",
    "date": "дата",
    "start_time": "начало",
    "end_time": "окончание",
    "participant_codes": "кодыучастников",
}
_MEETING_EXTRA = {"place": "место", "status": "статус", "agenda": "повестка"}


# ── Разбор значений ──────────────────────────────────────────────────

def _norm(header: Any) -> str:
    """Нормализует заголовок колонки: без BOM, регистра и пробелов."""
    return str(header).replace("\ufeff", "").strip().lower().replace(" ", "")


def _val(row, col: Optional[str]) -> Any:
    """Значение ячейки строки; None для пустых ячеек (включая NaN и NaT)."""
    if col is None:
        return None
    v = row.get(col)
    if v is None:
        return None
    try:
        if pd.isna(v):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(v, str) and not v.strip():
        return None
    return v


def _as_str(v: Any) -> str:
    return "" if v is None else str(v).strip()


def _as_code(v: Any) -> str:
    return _as_str(v).upper()


def _as_date(v: Any) -> Tuple[Optional[date], Optional[str]]:
    """(дата, ошибка). Ошибка — только когда значение есть, но дата не распознана."""
    if v is None:
        return None, None
    if isinstance(v, datetime):
        return v.date(), None
    if isinstance(v, date):
        return v, None
    if isinstance(v, (int, float)) and not pd.isna(v):
        num = float(v)
        if 30000 <= num <= 80000:  # серийная дата Excel
            return _EXCEL_EPOCH + timedelta(days=int(num)), None
        return None, f"число {v} не похоже на дату"
    s = _as_str(v)
    for fmt in ("%Y-%m-%d", "%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(s, fmt).date(), None
        except ValueError:
            continue
    return None, f"значение «{s}» не является датой"


def _as_time(v: Any) -> Optional[Any]:
    from datetime import time as _time

    if v is None:
        return None
    if isinstance(v, _time):
        return v
    if isinstance(v, datetime):
        return v.time()
    if isinstance(v, (int, float)) and not pd.isna(v):
        frac = float(v)
        if 0 <= frac < 1:
            minutes = round(frac * 24 * 60)
            return _time(minutes // 60 % 24, minutes % 60)
        return None
    m = re.match(r"^(\d{1,2})[:.](\d{2})", _as_str(v))
    if m:
        hh, mm = int(m.group(1)), int(m.group(2))
        if 0 <= hh < 24 and 0 <= mm < 60:
            return _time(hh, mm)
    return None


def _as_hours(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)) and not pd.isna(v):
        value = float(v)
    else:
        try:
            value = float(_as_str(v).replace(",", "."))
        except ValueError:
            return None
    return value if value >= 0 else None


def _columns(
    df: pd.DataFrame, required: Dict[str, str], extra: Dict[str, str], sheet: str, issues: List[LoadIssue]
) -> Dict[str, Optional[str]]:
    """Сопоставляет поля с реальными заголовками; отсутствующие обязательные — ошибка."""
    norm_map: Dict[str, str] = {}
    for c in df.columns:
        norm_map.setdefault(_norm(c), c)
    resolved: Dict[str, Optional[str]] = {}
    missing: List[str] = []
    for field, wanted in {**required, **extra}.items():
        col = norm_map.get(wanted)
        resolved[field] = col
        if col is None:
            if field in required:
                missing.append(wanted)
            else:
                issues.append(
                    LoadIssue(code=sheet, message=f"лист «{sheet}»: необязательный столбец «{wanted}» не найден")
                )
    if missing:
        issues.append(
            LoadIssue(
                code=sheet,
                message=f"лист «{sheet}»: нет необходимых столбцов: {', '.join(missing)}",
                severity="error",
            )
        )
    return resolved


def _enum(v: Any, allowed, default: str, field: str, code: str, sheet: str, issues: List[LoadIssue]) -> str:
    s = _as_str(v)
    if not s:
        return default
    if s in allowed:
        return s
    issues.append(
        LoadIssue(
            code=code,
            message=f"лист «{sheet}», {code}: значение «{s}» в поле «{field}» не из справочника — принято «{default}»",
        )
    )
    return default


# ── Листы ────────────────────────────────────────────────────────────

def _load_projects(df: pd.DataFrame, ws: Workspace, sheet: str, issues: List[LoadIssue]) -> None:
    cols = _columns(df, _PROJECT_REQUIRED, _PROJECT_EXTRA, sheet, issues)
    if not cols.get("code") or not cols.get("name"):
        return
    for _, row in df.iterrows():
        code = _as_code(_val(row, cols["code"]))
        if not code:
            issues.append(LoadIssue(code=sheet, message=f"лист «{sheet}»: строка проекта без кода", severity="error"))
            continue
        if code in ws.projects:
            issues.append(LoadIssue(code=code, message=f"лист «{sheet}»: код проекта {code} повторяется", severity="error"))
            continue
        start, err_start = _as_date(_val(row, cols["start"]))
        finish, err_finish = _as_date(_val(row, cols["finish"]))
        for field, err in (("Начало", err_start), ("Завершение", err_finish)):
            if err:
                issues.append(LoadIssue(code=code, message=f"лист «{sheet}», {code}: поле «{field}» — {err}", severity="error"))
        ws.projects[code] = Project(
            code=code,
            name=_as_str(_val(row, cols["name"])) or code,
            owner_code=_as_code(_val(row, cols["owner_code"])),
            start=start,
            finish=finish,
            status=_enum(_val(row, cols["status"]), PROJECT_STATUSES, "В работе", "Статус", code, sheet, issues),
            goal=_as_str(_val(row, cols["goal"])),
        )


def _load_employees(df: pd.DataFrame, ws: Workspace, sheet: str, issues: List[LoadIssue]) -> None:
    cols = _columns(df, _EMPLOYEE_REQUIRED, _EMPLOYEE_EXTRA, sheet, issues)
    if not cols.get("code") or not cols.get("full_name"):
        return
    for _, row in df.iterrows():
        code = _as_code(_val(row, cols["code"]))
        if not code:
            issues.append(LoadIssue(code=sheet, message=f"лист «{sheet}»: строка сотрудника без кода", severity="error"))
            continue
        if code in ws.employees:
            issues.append(LoadIssue(code=code, message=f"лист «{sheet}»: код сотрудника {code} повторяется", severity="error"))
            continue
        ws.employees[code] = Employee(
            code=code,
            full_name=_as_str(_val(row, cols["full_name"])) or code,
            role=_as_str(_val(row, cols["role"])),
            department=_as_str(_val(row, cols["department"])),
        )


def _load_tasks(df: pd.DataFrame, ws: Workspace, sheet: str, issues: List[LoadIssue]) -> None:
    cols = _columns(df, _TASK_REQUIRED, _TASK_EXTRA, sheet, issues)
    if not all(cols.get(k) for k in _TASK_REQUIRED):
        return
    for _, row in df.iterrows():
        code = _as_code(_val(row, cols["code"]))
        if not code:
            issues.append(LoadIssue(code=sheet, message=f"лист «{sheet}»: строка задачи без кода", severity="error"))
            continue
        if code in ws.tasks:
            issues.append(LoadIssue(code=code, message=f"лист «{sheet}»: код задачи {code} повторяется", severity="error"))
            continue
        plan_date, err_plan = _as_date(_val(row, cols["plan_date"]))
        due_date, err_due = _as_date(_val(row, cols["due_date"]))
        done_date, err_done = _as_date(_val(row, cols["done_date"]))
        for field, err in (("Дата плана", err_plan), ("Срок", err_due), ("Дата завершения", err_done)):
            if err:
                issues.append(LoadIssue(code=code, message=f"лист «{sheet}», {code}: поле «{field}» — {err}", severity="error"))
        hours = _as_hours(_val(row, cols["planned_hours"]))
        if hours is None and _val(row, cols["planned_hours"]) is not None:
            issues.append(
                LoadIssue(code=code, message=f"лист «{sheet}», {code}: значение «План, ч» не распознано — не сохранено")
            )
        ws.tasks[code] = Task(
            code=code,
            project_code=_as_code(_val(row, cols["project_code"])),
            title=_as_str(_val(row, cols["title"])) or "(без названия)",
            assignee_code=_as_code(_val(row, cols["assignee_code"])),
            status=_enum(_val(row, cols["status"]), TASK_STATUSES, "Новая", "Статус", code, sheet, issues),
            priority=_enum(_val(row, cols["priority"]), TASK_PRIORITIES, "Средний", "Приоритет", code, sheet, issues),
            plan_date=plan_date,
            start_time=_as_time(_val(row, cols["start_time"])),
            planned_hours=hours,
            due_date=due_date,
            done_date=done_date,
            comment=_as_str(_val(row, cols["comment"])),
        )


def _load_meetings(df: pd.DataFrame, ws: Workspace, sheet: str, issues: List[LoadIssue]) -> None:
    cols = _columns(df, _MEETING_REQUIRED, _MEETING_EXTRA, sheet, issues)
    if not all(cols.get(k) for k in _MEETING_REQUIRED):
        return
    for _, row in df.iterrows():
        code = _as_code(_val(row, cols["code"]))
        if not code:
            issues.append(LoadIssue(code=sheet, message=f"лист «{sheet}»: строка встречи без кода", severity="error"))
            continue
        if code in ws.meetings:
            issues.append(LoadIssue(code=code, message=f"лист «{sheet}»: код встречи {code} повторяется", severity="error"))
            continue
        m_date, err_date = _as_date(_val(row, cols["date"]))
        if err_date:
            issues.append(LoadIssue(code=code, message=f"лист «{sheet}», {code}: поле «Дата» — {err_date}", severity="error"))
        if m_date is None:
            issues.append(LoadIssue(code=code, message=f"лист «{sheet}», {code}: у встречи нет даты — в календаре она не покажется"))
        start = _as_time(_val(row, cols["start_time"]))
        end = _as_time(_val(row, cols["end_time"]))
        if start is None or end is None:
            issues.append(LoadIssue(code=code, message=f"лист «{sheet}», {code}: не распознано время встречи"))
        meeting = Meeting(
            code=code,
            project_code=_as_code(_val(row, cols["project_code"])),
            topic=_as_str(_val(row, cols["topic"])) or "(без темы)",
            date=m_date,
            start_time=start,
            end_time=end,
            participant_codes=_as_str(_val(row, cols["participant_codes"])),
            place=_as_str(_val(row, cols["place"])),
            status=_enum(_val(row, cols["status"]), MEETING_STATUSES, "Запланирована", "Статус", code, sheet, issues),
            agenda=_as_str(_val(row, cols["agenda"])),
        )
        if start and end and end <= start:
            issues.append(LoadIssue(code=code, message=f"лист «{sheet}», {code}: окончание раньше начала"))
        ws.meetings[code] = meeting


# ── Ссылки и координатор ─────────────────────────────────────────────

def _check_references(ws: Workspace, issues: List[LoadIssue]) -> None:
    """Ссылки должны вести на существующие коды: задачи → проект и сотрудник,
    встречи → проект и участники, владелец проекта → сотрудник."""
    for t in ws.tasks.values():
        if t.project_code not in ws.projects:
            issues.append(
                LoadIssue(code=t.code, message=f"задача {t.code}: проект {t.project_code or '—'} отсутствует на листе «Проекты»", severity="error")
            )
        if t.assignee_code not in ws.employees:
            issues.append(
                LoadIssue(code=t.code, message=f"задача {t.code}: ответственный {t.assignee_code or '—'} отсутствует на листе «Сотрудники»", severity="error")
            )
    for m in ws.meetings.values():
        if m.project_code not in ws.projects:
            issues.append(
                LoadIssue(code=m.code, message=f"встреча {m.code}: проект {m.project_code or '—'} отсутствует на листе «Проекты»", severity="error")
            )
        unknown = [c for c in m.participants() if c not in ws.employees]
        if unknown:
            issues.append(
                LoadIssue(code=m.code, message=f"встреча {m.code}: участники {', '.join(unknown)} отсутствуют на листе «Сотрудники»", severity="error")
            )
    for p in ws.projects.values():
        if p.owner_code and p.owner_code not in ws.employees:
            issues.append(
                LoadIssue(code=p.code, message=f"проект {p.code}: владелец {p.owner_code} отсутствует на листе «Сотрудники»", severity="error")
            )


def detect_coordinator(ws: Workspace) -> None:
    """Координатором ставится сотрудник с должностью «Координатор …»."""
    for code in sorted(ws.employees):
        if "координатор" in ws.employees[code].role.lower():
            ws.coordinator_code = code
            return
    ws.coordinator_code = ""


# ── Точка входа ──────────────────────────────────────────────────────

def parse_workbook(data: bytes) -> Tuple[Workspace, List[LoadIssue]]:
    """Строит НОВОЕ рабочее пространство из загруженного XLSX.

    Возвращает (workspace, замечания). Если среди замечаний есть severity="error",
    результат применять нельзя: текущие данные остаются без изменений.
    """
    issues: List[LoadIssue] = []
    try:
        sheets = pd.read_excel(pd.io.common.BytesIO(data), sheet_name=None, header=0)
    except Exception as exc:  # noqa: BLE001 — показываем пользователю любую ошибку чтения
        return Workspace(), [LoadIssue(code="xlsx", message=f"файл не читается как XLSX: {exc}", severity="error")]

    ws = Workspace()
    loaders = {
        "Проекты": _load_projects,
        "Сотрудники": _load_employees,
        "Задачи": _load_tasks,
        "Встречи": _load_meetings,
    }
    found = {_norm(name): name for name in sheets}
    for sheet in REQUIRED_SHEETS:
        name = found.get(_norm(sheet))
        if name is None:
            issues.append(LoadIssue(code=sheet, message=f"в файле нет листа «{sheet}»", severity="error"))
            continue
        df = sheets[name]
        if df is None or df.empty:
            severity = "error" if sheet in ("Проекты", "Сотрудники") else "warning"
            issues.append(LoadIssue(code=sheet, message=f"лист «{sheet}» пуст", severity=severity))
            continue
        loaders[sheet](df, ws, sheet, issues)

    _check_references(ws, issues)
    detect_coordinator(ws)
    return ws, issues
