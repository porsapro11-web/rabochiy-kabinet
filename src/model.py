"""Единая модель данных «Рабочий кабинет».

Ключи коллекций — исходные коды записей (PR-XX, EMP-XX, TSK-XXX, MTG-XXX),
они сохраняются без изменений при загрузке XLSX и резервном копировании.
Данные живут только в сеансе пользователя (st.session_state),
внешняя база данных и общая папка загруженных файлов не используются.
Оригиналы материалов (DOCX/TXT) хранятся в памяти сеанса как есть,
их содержимое приложением не исполняется и не разбирается.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from datetime import date, datetime, time
from typing import Dict, List, Optional, Tuple


# ── Ограничения материалов ───────────────────────────────────────────

MAX_FILE_BYTES = 5 * 1024 * 1024       # не больше 5 МБ на файл
MAX_TOTAL_BYTES = 20 * 1024 * 1024     # не больше 20 МБ на все материалы
MATERIAL_KINDS = ("docx", "txt")

# Исходная контрольная дата показателей (дата последней сверки в материалах).
DEFAULT_CHECK_DATE = date(2026, 11, 9)


# ── Перечисления ─────────────────────────────────────────────────────

@dataclass(frozen=True)
class _Enum:
    """Минимальный перечень допустимых значений (сериализуется как строки)."""

    values: Tuple[str, ...]

    def __iter__(self):
        return iter(self.values)

    def __contains__(self, item) -> bool:
        return item in self.values


TASK_STATUSES = _Enum(("Новая", "В работе", "Ожидает", "Выполнена", "Отменена"))
TASK_PRIORITIES = _Enum(("Низкий", "Средний", "Высокий"))
PROJECT_STATUSES = _Enum(("Планирование", "В работе", "На паузе", "Завершён"))
MEETING_STATUSES = _Enum(("Запланирована", "Проведена", "Отменена", "Перенесена"))

_DONE = "Выполнена"
_CANCELLED = "Отменена"


def split_codes(raw: str) -> List[str]:
    """Разбивает строку кодов участников вида «EMP-01;EMP-02» на список."""
    if not raw:
        return []
    return [c.strip().upper() for c in re.split(r"[;,\s]+", raw) if c.strip()]


# ── Сущности ─────────────────────────────────────────────────────────

@dataclass
class Project:
    code: str
    name: str
    owner_code: str = ""
    start: Optional[date] = None
    finish: Optional[date] = None
    status: str = "В работе"
    goal: str = ""

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("start", "finish"):
            if isinstance(d.get(k), date):
                d[k] = d[k].isoformat()
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Project":
        d = dict(d)
        for k in ("start", "finish"):
            v = d.get(k)
            d[k] = date.fromisoformat(v) if isinstance(v, str) and v else None
        return cls(**d)


@dataclass
class Employee:
    code: str
    full_name: str
    role: str = ""
    department: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Employee":
        return cls(**d)


@dataclass
class Task:
    code: str
    project_code: str
    title: str
    assignee_code: str = ""
    status: str = "Новая"
    priority: str = "Средний"
    plan_date: Optional[date] = None
    start_time: Optional[time] = None
    planned_hours: Optional[float] = None
    due_date: Optional[date] = None
    done_date: Optional[date] = None
    comment: str = ""

    def is_overdue(self, as_of: date) -> bool:
        """Просрочена: незавершённая и неотменённая задача со сроком строго раньше as_of."""
        if self.status in (_DONE, _CANCELLED):
            return False
        return bool(self.due_date and self.due_date < as_of)

    def to_dict(self) -> dict:
        d = asdict(self)
        for k in ("plan_date", "due_date", "done_date"):
            if isinstance(d.get(k), date):
                d[k] = d[k].isoformat()
        if isinstance(d.get("start_time"), time):
            d["start_time"] = d["start_time"].strftime("%H:%M")
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Task":
        d = dict(d)
        for k in ("plan_date", "due_date", "done_date"):
            v = d.get(k)
            d[k] = date.fromisoformat(v) if isinstance(v, str) and v else None
        v = d.get("start_time")
        d["start_time"] = (
            datetime.strptime(v, "%H:%M").time() if isinstance(v, str) and v else None
        )
        return cls(**d)


@dataclass
class Meeting:
    code: str
    project_code: str
    topic: str
    date: Optional[date] = None
    start_time: Optional[time] = None
    end_time: Optional[time] = None
    participant_codes: str = ""
    place: str = ""
    status: str = "Запланирована"
    agenda: str = ""

    def participants(self) -> List[str]:
        return split_codes(self.participant_codes)

    def to_dict(self) -> dict:
        d = asdict(self)
        if isinstance(d.get("date"), date):
            d["date"] = d["date"].isoformat()
        for k in ("start_time", "end_time"):
            if isinstance(d.get(k), time):
                d[k] = d[k].strftime("%H:%M")
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "Meeting":
        d = dict(d)
        v = d.get("date")
        d["date"] = date.fromisoformat(v) if isinstance(v, str) and v else None
        for k in ("start_time", "end_time"):
            v = d.get(k)
            d[k] = (
                datetime.strptime(v, "%H:%M").time() if isinstance(v, str) and v else None
            )
        return cls(**d)


@dataclass
class DocumentRecord:
    """Материал, загруженный пользователем: описание + оригинал в памяти сеанса.

    Оригиналы (DOCX/TXT) не разбираются и не исполняются: приложение умеет
    только показывать список и отдавать файл на скачивание.
    """

    file_name: str
    kind: str = "txt"  # docx | txt
    project_code: str = ""
    size_bytes: int = 0
    uploaded_at: str = ""
    data: bytes = b""

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("data", None)  # оригинал кладётся в архив отдельным файлом
        return d

    @classmethod
    def from_dict(cls, d: dict) -> "DocumentRecord":
        d = {k: v for k, v in dict(d).items() if k != "data"}
        return cls(**d)


@dataclass
class LoadIssue:
    """Замечание загрузки: severity="error" отменяет замену данных, "warning" — только сообщение."""

    code: str
    message: str
    severity: str = "warning"  # warning | error


# ── Рабочее пространство ─────────────────────────────────────────────

@dataclass
class Workspace:
    """Все сущности рабочего кабинета. Ключи словарей — коды записей."""

    projects: Dict[str, Project] = field(default_factory=dict)
    employees: Dict[str, Employee] = field(default_factory=dict)
    tasks: Dict[str, Task] = field(default_factory=dict)
    meetings: Dict[str, Meeting] = field(default_factory=dict)
    documents: Dict[str, DocumentRecord] = field(default_factory=dict)

    # Настройки сеанса
    timezone: str = "Europe/Minsk"
    coordinator_code: str = ""
    check_date: str = ""  # ISO

    # ── Сериализация ────────────────────────────────────────────────

    def to_json(self) -> str:
        data = {
            "version": 2,
            "timezone": self.timezone,
            "coordinator_code": self.coordinator_code,
            "check_date": self.check_date,
            "projects": {k: v.to_dict() for k, v in self.projects.items()},
            "employees": {k: v.to_dict() for k, v in self.employees.items()},
            "tasks": {k: v.to_dict() for k, v in self.tasks.items()},
            "meetings": {k: v.to_dict() for k, v in self.meetings.items()},
            "documents": {k: v.to_dict() for k, v in self.documents.items()},
        }
        return json.dumps(data, ensure_ascii=False, indent=2)

    @classmethod
    def from_json(cls, text: str) -> "Workspace":
        data = json.loads(text)
        if not isinstance(data, dict) or "tasks" not in data:
            raise ValueError("в архиве нет ожидаемой структуры рабочего пространства")
        ws = cls(
            timezone=data.get("timezone", "Europe/Minsk"),
            coordinator_code=data.get("coordinator_code", ""),
            check_date=data.get("check_date", ""),
        )
        for k, v in data.get("projects", {}).items():
            ws.projects[k] = Project.from_dict(v)
        for k, v in data.get("employees", {}).items():
            ws.employees[k] = Employee.from_dict(v)
        for k, v in data.get("tasks", {}).items():
            ws.tasks[k] = Task.from_dict(v)
        for k, v in data.get("meetings", {}).items():
            ws.meetings[k] = Meeting.from_dict(v)
        for k, v in data.get("documents", {}).items():
            ws.documents[k] = DocumentRecord.from_dict(v)
        return ws

    # ── Выборки ─────────────────────────────────────────────────────

    @property
    def is_empty(self) -> bool:
        return not (self.projects or self.employees or self.tasks or self.meetings)

    def coordinator(self) -> Optional[Employee]:
        return self.employees.get(self.coordinator_code)

    def project_name(self, code: str) -> str:
        proj = self.projects.get(code)
        return proj.name if proj else (code or "—")

    def employee_name(self, code: str) -> str:
        emp = self.employees.get(code)
        return emp.full_name if emp else (code or "—")

    def filtered_tasks(
        self,
        project_code: str = "",
        assignee_code: str = "",
    ) -> List[Task]:
        """Задачи по фильтрам проекта и сотрудника, по коду."""
        result = [
            t
            for t in self.tasks.values()
            if (not project_code or t.project_code == project_code)
            and (not assignee_code or t.assignee_code == assignee_code)
        ]
        return sorted(result, key=lambda t: t.code)

    def meetings_for_date(self, d: date) -> List[Meeting]:
        return sorted(
            (m for m in self.meetings.values() if m.date == d),
            key=lambda m: (m.start_time or time(0, 0)),
        )

    # ── Материалы ───────────────────────────────────────────────────

    def materials_total_bytes(self) -> int:
        return sum(len(d.data) for d in self.documents.values())

    def materials_overview(self) -> List[dict]:
        return [
            {
                "file_name": d.file_name,
                "kind": d.kind,
                "project": self.project_name(d.project_code) if d.project_code else "—",
                "size_bytes": len(d.data) or d.size_bytes,
                "data": d.data,
            }
            for d in sorted(self.documents.values(), key=lambda d: d.file_name)
        ]

    # ── Показатели ──────────────────────────────────────────────────

    def stats(self, tasks: List[Task], as_of: date) -> dict:
        """Три показателя по переданной выборке задач на контрольную дату."""
        return {
            "total": len(tasks),
            "done": sum(1 for t in tasks if t.status == _DONE),
            "overdue": sum(1 for t in tasks if t.is_overdue(as_of)),
        }
