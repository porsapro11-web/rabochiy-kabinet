"""CSS-оформление по референсу «Рабочий кабинет» (design_reference/03_Оформление).

Палитра:
- Фон страницы: #F5F6FA, поверхности: #FFFFFF
- Текст: #263043 (основной), #758093 (второстепенный)
- Акцент: #72539C, выделение: #EDE8FA, предупреждения: #FFF5E8
"""


def get_css() -> str:
    return """
<style>
:root {
    --bg-page: #F5F6FA;
    --surface: #FFFFFF;
    --text-primary: #263043;
    --text-secondary: #758093;
    --accent: #72539C;
    --accent-light: #EDE8FA;
    --warning-bg: #FFF5E8;
    --warning-text: #8A6D3B;
    --radius: 8px;
}

html, body, [class*="st-"] {
    font-family: Arial, Helvetica, sans-serif;
}

.stApp { background-color: var(--bg-page); }

/* ── Сайдбар ─────────────────────────────────────────────── */
[data-testid="stSidebar"] {
    background-color: var(--surface);
    border-right: 1px solid #E8EAF0;
}
.koda-brand {
    font-size: 20px;
    font-weight: 700;
    color: var(--accent);
    margin: 4px 0 2px 0;
}
.koda-brand-sub {
    font-size: 12px;
    color: var(--text-secondary);
    line-height: 1.5;
    margin-bottom: 8px;
}
.koda-side-note {
    font-size: 12px;
    color: var(--text-secondary);
    line-height: 1.5;
    margin-top: 4px;
}
.koda-side-note b { color: var(--text-primary); }
.koda-side-divider {
    border-top: 1px solid #E8EAF0;
    margin: 14px 0;
}

/* ── Навигация (пилюли) ──────────────────────────────────── */
[data-testid="stSidebar"] .stRadio > div {
    flex-direction: column;
    gap: 4px;
}
[data-testid="stSidebar"] .stRadio label {
    width: 100%;
    padding: 10px 12px;
    border-radius: var(--radius);
    font-size: 14px;
    color: var(--text-primary);
    cursor: pointer;
}
[data-testid="stSidebar"] .stRadio label:hover {
    background-color: var(--accent-light);
}
[data-testid="stSidebar"] .stRadio label:has(input:checked) {
    background-color: var(--accent-light);
    color: var(--accent);
    font-weight: 600;
}

/* ── Заголовки страниц ───────────────────────────────────── */
.koda-eyebrow {
    font-size: 12px;
    letter-spacing: 0.08em;
    text-transform: uppercase;
    color: var(--text-secondary);
    font-weight: 700;
}
.koda-section-title {
    font-size: 28px;
    font-weight: 700;
    color: var(--text-primary);
    margin: 2px 0;
}
.koda-section-subtitle {
    font-size: 14px;
    color: var(--text-secondary);
    margin-bottom: 16px;
}
.koda-topbar {
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    gap: 16px;
    flex-wrap: wrap;
}
.koda-user {
    display: flex;
    align-items: center;
    gap: 10px;
}
.koda-avatar {
    width: 40px;
    height: 40px;
    border-radius: 50%;
    background: var(--accent-light);
    color: var(--accent);
    font-weight: 700;
    font-size: 14px;
    display: flex;
    align-items: center;
    justify-content: center;
}
.koda-user-name { font-size: 14px; font-weight: 600; color: var(--text-primary); }
.koda-user-role { font-size: 12px; color: var(--text-secondary); }

/* ── Карточки ────────────────────────────────────────────── */
.koda-card {
    background: var(--surface);
    border-radius: var(--radius);
    padding: 16px 20px;
    box-shadow: 0 1px 3px rgba(38, 48, 67, 0.08);
    margin-bottom: 16px;
}
.koda-card-header {
    font-size: 16px;
    font-weight: 700;
    color: var(--text-primary);
    margin-bottom: 4px;
}
.koda-card-sub {
    font-size: 12px;
    color: var(--text-secondary);
    margin-bottom: 12px;
}

/* ── Пустое состояние ────────────────────────────────────── */
.koda-empty { text-align: center; padding: 32px 16px; }
.koda-empty-icon { font-size: 40px; margin-bottom: 8px; }
.koda-empty-title { font-size: 17px; font-weight: 600; color: var(--text-primary); margin-bottom: 6px; }
.koda-empty-hint {
    font-size: 13px;
    color: var(--text-secondary);
    max-width: 460px;
    margin: 0 auto;
    line-height: 1.5;
}

/* ── Предупреждения ──────────────────────────────────────── */
.koda-warning {
    background: var(--warning-bg);
    color: var(--warning-text);
    border-radius: var(--radius);
    padding: 12px 16px;
    font-size: 13px;
    line-height: 1.5;
    margin-bottom: 12px;
}
.koda-warning b { color: #6B5327; }

/* ── Бейджи статусов ─────────────────────────────────────── */
.koda-badge {
    display: inline-block;
    padding: 3px 10px;
    border-radius: 12px;
    font-size: 12px;
    font-weight: 500;
    text-align: center;
    white-space: nowrap;
}
.koda-badge-new { background: var(--accent-light); color: var(--accent); }
.koda-badge-progress { background: #E8F0FE; color: #1A5FB4; }
.koda-badge-waiting { background: var(--warning-bg); color: var(--warning-text); }
.koda-badge-done { background: #E6F4EA; color: #1E7A3C; }
.koda-badge-cancelled { background: #F1F3F4; color: var(--text-secondary); }

/* ── Метрики ─────────────────────────────────────────────── */
.koda-metric {
    background: var(--surface);
    border-radius: var(--radius);
    padding: 18px 12px;
    text-align: center;
    box-shadow: 0 1px 3px rgba(38, 48, 67, 0.08);
    height: 100%;
}
.koda-metric-label { font-size: 13px; color: var(--text-secondary); margin-bottom: 8px; }
.koda-metric-value { font-size: 30px; font-weight: 700; color: var(--accent); margin-bottom: 6px; }
.koda-metric-value.warn { color: #C77700; }
.koda-metric-note { font-size: 12px; color: var(--text-secondary); line-height: 1.4; }

/* ── Горизонтальные полосы «Задачи по проектам» ──────────── */
.koda-bar-row {
    display: flex;
    align-items: center;
    gap: 12px;
    margin-bottom: 10px;
    font-size: 14px;
}
.koda-bar-label { flex: 0 0 220px; color: var(--text-primary); }
.koda-bar-track {
    flex: 1;
    height: 8px;
    border-radius: 4px;
    background: var(--accent-light);
    overflow: hidden;
}
.koda-bar-fill { height: 100%; background: var(--accent); border-radius: 4px; }
.koda-bar-value { flex: 0 0 40px; text-align: right; font-weight: 700; color: var(--text-primary); }

/* ── Списки встреч ───────────────────────────────────────── */
.koda-meeting-row {
    display: flex;
    gap: 14px;
    padding: 10px 0;
    border-bottom: 1px solid #F0F1F5;
}
.koda-meeting-time {
    flex: 0 0 60px;
    color: var(--accent);
    font-weight: 700;
    font-size: 13px;
    text-align: center;
}
.koda-meeting-body { flex: 1; }
.koda-meeting-title { font-size: 14px; font-weight: 700; color: var(--text-primary); }
.koda-meeting-meta { font-size: 12px; color: var(--text-secondary); line-height: 1.5; }

/* ── Нижняя полоса резервного копирования ────────────────── */
.koda-backup-bar {
    background: var(--accent-light);
    border-radius: var(--radius);
    padding: 14px 20px;
    margin-top: 20px;
}
.koda-backup-bar h4 { margin: 0 0 4px 0; font-size: 14px; color: var(--text-primary); }
.koda-backup-bar p { margin: 0; font-size: 12px; color: var(--text-secondary); line-height: 1.5; }

/* ── Кнопки и поля ───────────────────────────────────────── */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {
    border-radius: 6px;
    font-size: 14px;
    font-weight: 600;
    border: 1px solid var(--accent);
    color: var(--accent);
    background: var(--surface);
}
.stButton > button:hover, .stDownloadButton > button:hover {
    background: var(--accent-light);
}
.stDownloadButton > button[kind="primary"], .stButton > button[kind="primary"] {
    background: var(--accent);
    color: #FFFFFF;
}
div[data-baseweb="select"] > div, .stDateInput input, .stTextInput input {
    background: var(--surface) !important;
    border-radius: 6px !important;
    font-size: 14px !important;
}
[data-testid="stWidgetLabel"] p {
    font-size: 12px;
    color: var(--text-secondary);
}

/* ── Таблицы ─────────────────────────────────────────────── */
[data-testid="stDataFrame"] { background: var(--surface); border-radius: var(--radius); }
.koda-table { width: 100%; border-collapse: collapse; font-size: 14px; }
.koda-table th {
    text-align: left;
    font-size: 12px;
    color: var(--text-secondary);
    font-weight: 600;
    padding: 8px 10px;
    border-bottom: 1px solid #E8EAF0;
    white-space: nowrap;
}
.koda-table td {
    padding: 9px 10px;
    border-bottom: 1px solid #F0F1F5;
    color: var(--text-primary);
    vertical-align: top;
}
.koda-table td.num { text-align: center; }
.koda-table .sub { display: block; font-size: 12px; color: var(--text-secondary); }
.koda-table-wrap { overflow-x: auto; }

/* ── Адаптивность: узкий экран ─────────────────────────── */
@media (max-width: 768px) {
    .koda-bar-label { flex-basis: 130px; }
    .koda-section-title { font-size: 22px; }
    .koda-topbar { flex-direction: column; }
}

@media (max-width: 640px) {
    .block-container { padding: 1.2rem 0.9rem 2rem 0.9rem; }
    .koda-section-title { font-size: 20px; }
    .koda-card { padding: 14px; }
    .koda-metric { padding: 14px 8px; }
    .koda-metric-value { font-size: 24px; }
    .koda-table { font-size: 13px; min-width: 560px; }
    .koda-table-wrap { overflow-x: auto; -webkit-overflow-scrolling: touch; }
    .koda-meeting-row { flex-wrap: wrap; }
    .koda-meeting-time { flex-basis: 56px; }
    .koda-user { justify-content: flex-start; }
}
</style>
"""
