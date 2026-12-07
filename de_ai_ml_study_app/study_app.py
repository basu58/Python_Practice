from __future__ import annotations

import math
import os
import sys
import tempfile
import tkinter as tk
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from openpyxl import load_workbook
from openpyxl.styles import Font, PatternFill


WORKBOOK_NAME = "DE_AI_ML_Study_Plan_Dec2026_to_Jan2028.xlsx"
ROADMAP_HEADERS = ("Wk", "Phase", "Week starting", "Theme")
STUDY_LOG_HEADERS = ("Date", "Area", "Study item", "Actual hours", "Notes")
STUDY_GOAL_HOURS = 10
STATUSES = ("Not started", "In progress", "Done")

COLORS = {
    "navy": "#14243A",
    "navy_light": "#203752",
    "page": "#F3F6FB",
    "white": "#FFFFFF",
    "ink": "#1E2D40",
    "muted": "#708096",
    "line": "#DDE5EF",
    "teal": "#16A897",
    "teal_light": "#E2F5F2",
    "blue": "#4C7CF3",
    "blue_light": "#E9EFFF",
    "amber": "#E9A43A",
    "amber_light": "#FFF4E0",
    "purple": "#7C62D9",
    "purple_light": "#F0ECFF",
    "red": "#D45454",
    "green": "#237A5B",
}


@dataclass(frozen=True)
class Week:
    number: int
    row: int
    phase: str
    start: date
    theme: str
    focus: str
    deliverable: str
    resources: str
    status: str


@dataclass(frozen=True)
class StudySession:
    row: int
    day: date
    area: str
    title: str
    hours: float
    notes: str


@dataclass(frozen=True)
class DsaTopic:
    name: str
    priority: str
    start_week: int
    duration: int
    reason: str


def _as_date(value: object, field_name: str) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError as error:
            raise ValueError(f"{field_name} must use YYYY-MM-DD.") from error
    raise ValueError(f"{field_name} is missing or invalid.")


def _save_atomically(workbook, path: Path) -> None:
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            prefix=f".{path.stem}_",
            suffix=path.suffix,
            dir=path.parent,
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        workbook.save(temporary_path)
        os.replace(temporary_path, path)
    finally:
        workbook.close()
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def load_roadmap(path: Path) -> tuple[date, date, list[Week]]:
    if not path.is_file():
        raise FileNotFoundError(f"Study plan not found: {path}")
    workbook = load_workbook(path, data_only=False, read_only=True)
    try:
        if "Overview" not in workbook.sheetnames or "Roadmap" not in workbook.sheetnames:
            raise ValueError("This workbook needs Overview and Roadmap sheets.")
        start = _as_date(workbook["Overview"]["B5"].value, "Plan start date")
        target = _as_date(workbook["Overview"]["B9"].value, "Target date")
        worksheet = workbook["Roadmap"]
        headers = tuple(
            worksheet.cell(row=4, column=column).value
            for column in range(1, len(ROADMAP_HEADERS) + 1)
        )
        if headers != ROADMAP_HEADERS:
            raise ValueError("The Roadmap sheet has unexpected column headers.")

        weeks: list[Week] = []
        for row in range(5, worksheet.max_row + 1):
            number = worksheet.cell(row, 1).value
            theme = worksheet.cell(row, 4).value
            if not isinstance(number, (int, float)) or not theme:
                continue
            week_number = int(number)
            focus = "\n\n".join(
                f"{label}\n{value}"
                for label, value in (
                    ("Mon-Wed", worksheet.cell(row, 5).value),
                    ("Thu-Fri", worksheet.cell(row, 8).value),
                    ("Saturday", worksheet.cell(row, 9).value),
                    ("Sunday", worksheet.cell(row, 10).value),
                )
                if value
            )
            weeks.append(
                Week(
                    number=week_number,
                    row=row,
                    phase=str(worksheet.cell(row, 2).value or ""),
                    start=start + timedelta(days=(week_number - 1) * 7),
                    theme=str(theme),
                    focus=focus,
                    deliverable=str(worksheet.cell(row, 12).value or ""),
                    resources=str(worksheet.cell(row, 13).value or ""),
                    status=str(worksheet.cell(row, 11).value or "Not started"),
                )
            )
        if not weeks:
            raise ValueError("The Roadmap sheet contains no weekly study items.")
        return start, target, weeks
    finally:
        workbook.close()


def load_sessions(path: Path) -> list[StudySession]:
    if not path.is_file():
        raise FileNotFoundError(f"Study plan not found: {path}")
    workbook = load_workbook(path, data_only=True, read_only=True)
    if "Study Log" not in workbook.sheetnames:
        workbook.close()
        return []
    worksheet = workbook["Study Log"]
    headers = tuple(
        worksheet.cell(1, column).value
        for column in range(1, len(STUDY_LOG_HEADERS) + 1)
    )
    if headers != STUDY_LOG_HEADERS:
        workbook.close()
        raise ValueError("The Study Log sheet has unexpected column headers.")
    sessions: list[StudySession] = []
    try:
        for row in range(2, worksheet.max_row + 1):
            values = tuple(
                worksheet.cell(row, column).value
                for column in range(1, len(STUDY_LOG_HEADERS) + 1)
            )
            if not any(value is not None for value in values):
                continue
            day = _as_date(values[0], f"Study Log row {row} date")
            try:
                hours = float(values[3])
            except (TypeError, ValueError) as error:
                raise ValueError(f"Study Log row {row} has invalid hours.") from error
            if not math.isfinite(hours) or not 0 < hours <= 16:
                raise ValueError(f"Study Log row {row} hours must be between 0 and 16.")
            sessions.append(
                StudySession(
                    row=row,
                    day=day,
                    area=str(values[1] or ""),
                    title=str(values[2] or ""),
                    hours=hours,
                    notes=str(values[4] or ""),
                )
            )
    finally:
        workbook.close()
    return sorted(sessions, key=lambda session: (session.day, session.row), reverse=True)


def weekly_hours(sessions: list[StudySession], today: date | None = None) -> float:
    current_day = today or date.today()
    monday = current_day - timedelta(days=current_day.weekday())
    return round(
        sum(
            session.hours
            for session in sessions
            if monday <= session.day <= current_day
        ),
        2,
    )


def set_week_status(path: Path, week: Week, status: str) -> None:
    if status not in STATUSES:
        raise ValueError(f"Status must be one of: {', '.join(STATUSES)}.")
    workbook = load_workbook(path, data_only=False)
    if "Roadmap" not in workbook.sheetnames:
        workbook.close()
        raise ValueError("The Roadmap sheet is missing.")
    worksheet = workbook["Roadmap"]
    headers = tuple(
        worksheet.cell(4, column).value
        for column in range(1, len(ROADMAP_HEADERS) + 1)
    )
    if headers != ROADMAP_HEADERS:
        workbook.close()
        raise ValueError("The Roadmap sheet has unexpected column headers.")
    if worksheet.cell(week.row, 1).value != week.number:
        workbook.close()
        raise ValueError("This roadmap week changed; reload the workbook.")
    worksheet.cell(week.row, 11).value = status
    _save_atomically(workbook, path)


def add_session(
    path: Path,
    day_value: str | date,
    area: str,
    title: str,
    hours_value: float | str,
    notes: str,
) -> StudySession:
    day = _as_date(day_value, "Session date")
    if day > date.today():
        raise ValueError("A completed study session cannot be dated in the future.")
    normalized_area = area.strip()
    normalized_title = title.strip()
    if not normalized_area:
        raise ValueError("Choose or enter a study area.")
    if not normalized_title:
        raise ValueError("Enter what you studied.")
    try:
        hours = float(hours_value)
    except (TypeError, ValueError) as error:
        raise ValueError("Hours must be a number, such as 0.5 or 1.25.") from error
    if not math.isfinite(hours) or not 0 < hours <= 16:
        raise ValueError("Hours must be greater than 0 and no more than 16.")

    workbook = load_workbook(path, data_only=False)
    if "Study Log" in workbook.sheetnames:
        worksheet = workbook["Study Log"]
        headers = tuple(
            worksheet.cell(1, column).value
            for column in range(1, len(STUDY_LOG_HEADERS) + 1)
        )
        if headers != STUDY_LOG_HEADERS:
            workbook.close()
            raise ValueError("The Study Log sheet has unexpected column headers.")
    else:
        worksheet = workbook.create_sheet("Study Log")
        for column, header in enumerate(STUDY_LOG_HEADERS, start=1):
            cell = worksheet.cell(1, column, header)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
        worksheet.freeze_panes = "A2"
        worksheet.auto_filter.ref = "A1:E1"

    row = max(worksheet.max_row + 1, 2)
    worksheet.cell(row, 1, day).number_format = "yyyy-mm-dd"
    worksheet.cell(row, 2, normalized_area)
    worksheet.cell(row, 3, normalized_title)
    worksheet.cell(row, 4, hours).number_format = "0.0"
    worksheet.cell(row, 5, notes.strip())
    _save_atomically(workbook, path)
    return StudySession(row, day, normalized_area, normalized_title, hours, notes.strip())


def load_dsa_topics(path: Path) -> list[DsaTopic]:
    workbook = load_workbook(path, data_only=False, read_only=True)
    try:
        if "DSA Topics" not in workbook.sheetnames:
            return []
        worksheet = workbook["DSA Topics"]
        topics: list[DsaTopic] = []
        for row in range(5, 17):
            name = worksheet.cell(row, 1).value
            start = worksheet.cell(row, 3).value
            duration = worksheet.cell(row, 4).value
            if name and isinstance(start, (int, float)) and isinstance(duration, (int, float)):
                topics.append(
                    DsaTopic(
                        name=str(name),
                        priority=str(worksheet.cell(row, 2).value or ""),
                        start_week=int(start),
                        duration=int(duration),
                        reason=str(worksheet.cell(row, 6).value or ""),
                    )
                )
        return topics
    finally:
        workbook.close()


def load_dsa_basics(path: Path) -> list[tuple[str, str]]:
    workbook = load_workbook(path, data_only=True, read_only=True)
    try:
        if "DSA Basics" not in workbook.sheetnames:
            return []
        worksheet = workbook["DSA Basics"]
        return [
            (str(worksheet.cell(row, 2).value or ""), str(worksheet.cell(row, 3).value or ""))
            for row in range(5, worksheet.max_row + 1)
            if worksheet.cell(row, 3).value
        ]
    finally:
        workbook.close()


class StudyCompanion:
    def __init__(self, root: tk.Tk, workbook_path: Path) -> None:
        self.root = root
        self.workbook_path = workbook_path
        self.plan_start, self.target_date, self.weeks = load_roadmap(workbook_path)
        self.sessions = load_sessions(workbook_path)
        self.dsa_topics = load_dsa_topics(workbook_path)
        self.dsa_basics = load_dsa_basics(workbook_path)
        self.week_by_number = {week.number: week for week in self.weeks}
        self.selected_week: Week | None = None
        self.page = "Dashboard"
        self.status_text = tk.StringVar(value="Ready. Study in small, repeatable blocks.")

        root.title("DE + AI/ML Study Companion")
        root.geometry("1320x860")
        root.minsize(1080, 700)
        root.configure(bg=COLORS["page"])
        self._configure_styles()
        self._build_shell()
        self.show_page("Dashboard")

    def _configure_styles(self) -> None:
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(
            "Treeview",
            background=COLORS["white"],
            fieldbackground=COLORS["white"],
            foreground=COLORS["ink"],
            rowheight=32,
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        style.configure(
            "Treeview.Heading",
            background="#E7EDF5",
            foreground=COLORS["ink"],
            relief="flat",
            font=("Segoe UI", 9, "bold"),
        )
        style.map(
            "Treeview",
            background=[("selected", COLORS["blue_light"])],
            foreground=[("selected", COLORS["ink"])],
        )
        style.configure(
            "Study.Horizontal.TProgressbar",
            troughcolor="#E3EAF2",
            background=COLORS["teal"],
            bordercolor="#E3EAF2",
            lightcolor=COLORS["teal"],
            darkcolor=COLORS["teal"],
        )

    def _build_shell(self) -> None:
        self.sidebar = tk.Frame(self.root, bg=COLORS["navy"], width=230)
        self.sidebar.pack(side="left", fill="y")
        self.sidebar.pack_propagate(False)

        brand = tk.Frame(self.sidebar, bg=COLORS["navy"], padx=20, pady=24)
        brand.pack(fill="x")
        tk.Label(
            brand,
            text="DE  /  AI + ML",
            bg=COLORS["navy"],
            fg="#FFFFFF",
            font=("Segoe UI", 15, "bold"),
        ).pack(anchor="w")
        tk.Label(
            brand,
            text="STUDY COMPANION",
            bg=COLORS["navy"],
            fg="#91A4BA",
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w", pady=(5, 0))

        tk.Frame(self.sidebar, bg="#34465C", height=1).pack(fill="x", padx=18, pady=(4, 16))
        self.nav_buttons: dict[str, tk.Button] = {}
        for name, subtitle in (
            ("Dashboard", "Overview & weekly pulse"),
            ("Roadmap", "60-week learning plan"),
            ("Study Log", "Actual time & history"),
            ("DSA Guide", "Interview essentials"),
            ("AI/ML Guide", "Beginner learning path"),
        ):
            button = tk.Button(
                self.sidebar,
                text=f"{name}\n{subtitle}",
                command=lambda page=name: self.show_page(page),
                anchor="w",
                justify="left",
                padx=18,
                pady=11,
                relief="flat",
                borderwidth=0,
                cursor="hand2",
                font=("Segoe UI", 10, "bold"),
                bg=COLORS["navy"],
                fg="#E5EDF6",
                activebackground=COLORS["navy_light"],
                activeforeground="#FFFFFF",
            )
            button.pack(fill="x", padx=10, pady=3)
            self.nav_buttons[name] = button

        weekly = tk.Frame(self.sidebar, bg=COLORS["navy_light"], padx=15, pady=14)
        weekly.pack(side="bottom", fill="x", padx=14, pady=16)
        tk.Label(
            weekly,
            text="WEEKLY TARGET",
            bg=COLORS["navy_light"],
            fg="#92A8C0",
            font=("Segoe UI", 8, "bold"),
        ).pack(anchor="w")
        tk.Label(
            weekly,
            text="10 hours",
            bg=COLORS["navy_light"],
            fg="#FFFFFF",
            font=("Segoe UI", 18, "bold"),
        ).pack(anchor="w", pady=(4, 0))
        tk.Label(
            weekly,
            text="8h roadmap  +  2h DSA\nFriday is your recovery day.",
            bg=COLORS["navy_light"],
            fg="#C0CDDC",
            justify="left",
            font=("Segoe UI", 9),
        ).pack(anchor="w", pady=(5, 0))

        self.main_area = tk.Frame(self.root, bg=COLORS["page"])
        self.main_area.pack(side="left", fill="both", expand=True)
        self.header = tk.Frame(self.main_area, bg=COLORS["page"], padx=28, pady=18)
        self.header.pack(fill="x")
        self.header.columnconfigure(0, weight=1)
        title_block = tk.Frame(self.header, bg=COLORS["page"])
        title_block.grid(row=0, column=0, sticky="w")
        self.page_title = tk.Label(
            title_block,
            text="",
            bg=COLORS["page"],
            fg=COLORS["ink"],
            font=("Segoe UI", 21, "bold"),
        )
        self.page_title.pack(anchor="w")
        self.page_subtitle = tk.Label(
            title_block,
            text="",
            bg=COLORS["page"],
            fg=COLORS["muted"],
            font=("Segoe UI", 10),
        )
        self.page_subtitle.pack(anchor="w", pady=(3, 0))
        self.log_button = self._button(
            self.header,
            "＋  Log a session",
            self.open_log_dialog,
            bg=COLORS["teal"],
            fg="#FFFFFF",
            padx=15,
            pady=10,
        )
        self.log_button.grid(row=0, column=1, sticky="e")
        self.body = tk.Frame(self.main_area, bg=COLORS["page"], padx=28)
        self.body.pack(fill="both", expand=True)
        footer = tk.Frame(self.main_area, bg=COLORS["page"], padx=28, pady=10)
        footer.pack(fill="x")
        tk.Frame(footer, bg=COLORS["line"], height=1).pack(fill="x", pady=(0, 8))
        tk.Label(
            footer,
            textvariable=self.status_text,
            bg=COLORS["page"],
            fg=COLORS["muted"],
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(side="left", fill="x", expand=True)
        self.workbook_button = self._button(
            footer,
            "Choose workbook",
            self.choose_workbook,
            bg=COLORS["page"],
            fg=COLORS["blue"],
            padx=8,
            pady=2,
        )
        self.workbook_button.pack(side="right")

    @staticmethod
    def _button(parent, text, command, **options) -> tk.Button:
        return tk.Button(
            parent,
            text=text,
            command=command,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9, "bold"),
            **options,
        )

    @staticmethod
    def _card(parent, title: str, accent: str = COLORS["teal"]) -> tk.Frame:
        card = tk.Frame(
            parent,
            bg=COLORS["white"],
            highlightbackground=COLORS["line"],
            highlightthickness=1,
        )
        top = tk.Frame(card, bg=COLORS["white"], padx=16, pady=13)
        top.pack(fill="x")
        tk.Frame(top, bg=accent, width=4, height=17).pack(side="left", padx=(0, 9))
        tk.Label(
            top,
            text=title,
            bg=COLORS["white"],
            fg=COLORS["ink"],
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left")
        return card

    @staticmethod
    def _section_label(parent, text: str, **kwargs) -> tk.Label:
        return tk.Label(
            parent,
            text=text,
            bg=kwargs.pop("bg", COLORS["white"]),
            fg=kwargs.pop("fg", COLORS["ink"]),
            font=kwargs.pop("font", ("Segoe UI", 10, "bold")),
            **kwargs,
        )

    def show_page(self, name: str) -> None:
        self.page = name
        self._reset_body_grid()
        for page, button in self.nav_buttons.items():
            active = page == name
            button.configure(
                bg=COLORS["navy_light"] if active else COLORS["navy"],
                fg="#FFFFFF" if active else "#E5EDF6",
            )
        for child in self.body.winfo_children():
            child.destroy()

        subtitles = {
            "Dashboard": "A calm, practical plan around your full-time workday.",
            "Roadmap": "Browse the weekly plan, inspect deliverables, and update progress.",
            "Study Log": "Record what you actually studied; use the weekly view to stay realistic.",
            "DSA Guide": "Start from zero and build the interview patterns product companies ask for.",
            "AI/ML Guide": "A beginner path to practical AI/ML for an experienced data engineer.",
        }
        self.page_title.configure(text=name)
        self.page_subtitle.configure(text=subtitles[name])
        self.log_button.grid()
        if name == "Dashboard":
            self._show_dashboard()
        elif name == "Roadmap":
            self._show_roadmap()
        elif name == "Study Log":
            self._show_study_log()
        elif name == "DSA Guide":
            self.log_button.grid_remove()
            self._show_dsa_guide()
        else:
            self.log_button.grid_remove()
            self._show_ai_ml_guide()

    def _reset_body_grid(self) -> None:
        for column in range(4):
            self.body.columnconfigure(column, weight=0, uniform="")
        for row in range(5):
            self.body.rowconfigure(row, weight=0)

    def _current_week(self) -> Week:
        elapsed = (date.today() - self.plan_start).days
        number = min(max(elapsed // 7 + 1, 1), len(self.weeks))
        return self.week_by_number[number]

    def _show_dashboard(self) -> None:
        self.body.columnconfigure((0, 1, 2, 3), weight=1, uniform="stats")
        self.body.rowconfigure(2, weight=1)
        self.body.rowconfigure(3, weight=1)
        current_week = self._current_week()
        complete = sum(week.status == "Done" for week in self.weeks)
        logged = weekly_hours(self.sessions)
        days_left = max((self.target_date - date.today()).days, 0)

        hero = tk.Frame(self.body, bg=COLORS["navy"], padx=22, pady=19)
        hero.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 15))
        hero.columnconfigure(0, weight=1)
        tk.Label(
            hero,
            text=f"Welcome back, Basudev.  You're on week {current_week.number}.",
            bg=COLORS["navy"],
            fg="#FFFFFF",
            font=("Segoe UI", 16, "bold"),
        ).grid(row=0, column=0, sticky="w")
        tk.Label(
            hero,
            text=f"Target: {self.target_date.strftime('%d %b %Y')}    ·    "
            "Build on your DE experience; start DSA and AI/ML from the basics.",
            bg=COLORS["navy"],
            fg="#B9C9DA",
            font=("Segoe UI", 10),
        ).grid(row=1, column=0, sticky="w", pady=(5, 0))
        tk.Label(
            hero,
            text=f"{days_left} days left",
            bg="#28415A",
            fg="#CFF2EA",
            padx=12,
            pady=7,
            font=("Segoe UI", 9, "bold"),
        ).grid(row=0, column=1, rowspan=2, sticky="e", padx=(15, 0))

        stats = [
            ("This week", f"{logged:g} / {STUDY_GOAL_HOURS}h", "Actual study time", COLORS["teal"]),
            ("Roadmap", f"{complete} / {len(self.weeks)}", "Weeks completed", COLORS["blue"]),
            ("Current focus", f"Week {current_week.number}", current_week.phase, COLORS["purple"]),
            ("Plan window", "60 weeks", "Dec 2026 — Jan 2028", COLORS["amber"]),
        ]
        for column, (title, value, caption, color) in enumerate(stats):
            card = tk.Frame(
                self.body,
                bg=COLORS["white"],
                padx=15,
                pady=13,
                highlightbackground=COLORS["line"],
                highlightthickness=1,
            )
            card.grid(row=1, column=column, sticky="nsew", padx=(0 if column == 0 else 8, 0), pady=(0, 14))
            tk.Label(card, text=title.upper(), bg=COLORS["white"], fg=COLORS["muted"], font=("Segoe UI", 8, "bold")).pack(anchor="w")
            tk.Label(card, text=value, bg=COLORS["white"], fg=color, font=("Segoe UI", 17, "bold")).pack(anchor="w", pady=(7, 1))
            tk.Label(card, text=caption, bg=COLORS["white"], fg=COLORS["muted"], font=("Segoe UI", 8)).pack(anchor="w")

        focus_card = self._card(self.body, "This week's focus", COLORS["teal"])
        focus_card.grid(row=2, column=0, columnspan=2, sticky="nsew", padx=(0, 8), pady=(0, 12))
        focus_content = tk.Frame(focus_card, bg=COLORS["white"], padx=17, pady=4)
        focus_content.pack(fill="both", expand=True)
        tk.Label(focus_content, text=current_week.theme, bg=COLORS["white"], fg=COLORS["ink"], font=("Segoe UI", 13, "bold"), wraplength=500, justify="left").pack(anchor="w", pady=(0, 7))
        tk.Label(focus_content,         text=f"{current_week.phase}  ·  starts {current_week.start.strftime('%d %b %Y')}", bg=COLORS["white"], fg=COLORS["muted"], font=("Segoe UI", 9)).pack(anchor="w")
        tk.Label(focus_content, text=current_week.deliverable or "Keep the weekly goal small and finishable.", bg=COLORS["white"], fg=COLORS["ink"], font=("Segoe UI", 9), wraplength=500, justify="left").pack(anchor="w", pady=(12, 12))
        self._button(focus_content, "Open this week in the roadmap  →", lambda: self.open_week(current_week.number), bg=COLORS["teal_light"], fg=COLORS["green"], padx=12, pady=8).pack(anchor="w")

        rhythm_card = self._card(self.body, "Your weekly rhythm", COLORS["blue"])
        rhythm_card.grid(row=2, column=2, columnspan=2, sticky="nsew", padx=(8, 0), pady=(0, 12))
        rhythm = tk.Frame(rhythm_card, bg=COLORS["white"], padx=17, pady=4)
        rhythm.pack(fill="both", expand=True)
        for day_name, plan in (
            ("Mon / Wed", "1h main-track topic or lab"),
            ("Tue / Thu", "1h DSA practice each"),
            ("Friday", "Rest and recovery"),
            ("Weekend", "3h project + 3h review/build"),
        ):
            line = tk.Frame(rhythm, bg=COLORS["white"])
            line.pack(fill="x", pady=4)
            tk.Label(line, text=day_name, width=13, anchor="w", bg=COLORS["white"], fg=COLORS["blue"], font=("Segoe UI", 9, "bold")).pack(side="left")
            tk.Label(line, text=plan, anchor="w", bg=COLORS["white"], fg=COLORS["ink"], font=("Segoe UI", 9)).pack(side="left")

        chart_card = self._card(self.body, "Study activity · last 7 days", COLORS["purple"])
        chart_card.grid(row=3, column=0, columnspan=2, sticky="nsew", padx=(0, 8), pady=(0, 10))
        chart = tk.Canvas(chart_card, height=150, bg=COLORS["white"], highlightthickness=0)
        chart.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        self._draw_week_chart(chart)

        progress_card = self._card(self.body, "Progress & how to use this app", COLORS["amber"])
        progress_card.grid(row=3, column=2, columnspan=2, sticky="nsew", padx=(8, 0), pady=(0, 10))
        progress = tk.Frame(progress_card, bg=COLORS["white"], padx=17, pady=4)
        progress.pack(fill="both", expand=True)
        progress_value = complete / len(self.weeks) if self.weeks else 0
        tk.Label(progress, text=f"{complete} of {len(self.weeks)} weeks complete  ·  {progress_value:.0%}", bg=COLORS["white"], fg=COLORS["ink"], font=("Segoe UI", 10, "bold")).pack(anchor="w")
        bar = ttk.Progressbar(progress, maximum=100, value=progress_value * 100, style="Study.Horizontal.TProgressbar")
        bar.pack(fill="x", pady=(8, 11))
        for step in (
            "1. Open Roadmap; mark a week In progress, then Done.",
            "2. Log actual time after each session; the target includes DSA.",
            "3. Review the week on Sunday. Keep Friday free; don't create study debt.",
        ):
            tk.Label(progress, text=step, bg=COLORS["white"], fg=COLORS["muted"], font=("Segoe UI", 8), anchor="w").pack(fill="x", pady=2)

    def _draw_week_chart(self, canvas: tk.Canvas) -> None:
        canvas.delete("all")
        canvas.update_idletasks()
        width = max(canvas.winfo_width(), 420)
        height = max(canvas.winfo_height(), 140)
        days = [date.today() - timedelta(days=offset) for offset in range(6, -1, -1)]
        totals = {
            day: sum(session.hours for session in self.sessions if session.day == day)
            for day in days
        }
        max_hours = max(max(totals.values(), default=0), 1.0)
        baseline = height - 27
        canvas.create_line(20, baseline, width - 18, baseline, fill=COLORS["line"])
        slot = (width - 44) / 7
        bar_width = min(slot * 0.46, 34)
        for index, day in enumerate(days):
            center = 22 + slot * (index + 0.5)
            value = totals[day]
            bar_height = (baseline - 35) * (value / max_hours) if value else 3
            color = COLORS["teal"] if day == date.today() else COLORS["blue"]
            canvas.create_rectangle(center - bar_width / 2, baseline - bar_height, center + bar_width / 2, baseline, fill=color, outline="")
            if value:
                canvas.create_text(center, baseline - bar_height - 10, text=f"{value:g}h", fill=COLORS["ink"], font=("Segoe UI", 8, "bold"))
            canvas.create_text(center, baseline + 13, text=day.strftime("%a"), fill=COLORS["muted"], font=("Segoe UI", 8))

    def _show_roadmap(self) -> None:
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(1, weight=1)
        tools = tk.Frame(self.body, bg=COLORS["page"])
        tools.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        tools.columnconfigure(1, weight=1)
        self.phase_filter = tk.StringVar(value="All phases")
        phases = ["All phases", *dict.fromkeys(week.phase for week in self.weeks)]
        combo = ttk.Combobox(tools, textvariable=self.phase_filter, values=phases, state="readonly", width=33)
        combo.grid(row=0, column=0, sticky="w", padx=(0, 10))
        combo.bind("<<ComboboxSelected>>", lambda _event: self._populate_roadmap())
        self.roadmap_search = tk.StringVar()
        search = ttk.Entry(tools, textvariable=self.roadmap_search)
        search.grid(row=0, column=1, sticky="ew")
        self.roadmap_search.trace_add("write", lambda *_args: self._populate_roadmap())

        pane = ttk.Panedwindow(self.body, orient="horizontal")
        pane.grid(row=1, column=0, sticky="nsew")
        list_panel = tk.Frame(pane, bg=COLORS["white"], highlightbackground=COLORS["line"], highlightthickness=1)
        detail_panel = tk.Frame(pane, bg=COLORS["white"], padx=16, pady=13, highlightbackground=COLORS["line"], highlightthickness=1)
        pane.add(list_panel, weight=2)
        pane.add(detail_panel, weight=3)
        pane.after(100, lambda: pane.sashpos(0, int(pane.winfo_width() * 0.56)))
        list_panel.rowconfigure(0, weight=1)
        list_panel.columnconfigure(0, weight=1)
        self.week_tree = ttk.Treeview(list_panel, columns=("week", "date", "phase", "theme", "status"), show="headings", selectmode="browse")
        for column, title, width in (
            ("week", "Wk", 52),
            ("date", "Week starting", 110),
            ("phase", "Phase", 225),
            ("theme", "Theme", 400),
            ("status", "Status", 105),
        ):
            self.week_tree.heading(column, text=title)
            self.week_tree.column(column, width=width, minwidth=55, stretch=column == "theme")
        self.week_tree.tag_configure("done", foreground=COLORS["green"])
        self.week_tree.grid(row=0, column=0, sticky="nsew", padx=(10, 0), pady=(10, 0))
        scroll = ttk.Scrollbar(list_panel, orient="vertical", command=self.week_tree.yview)
        scroll.grid(row=0, column=1, sticky="ns", pady=10, padx=(0, 8))
        horizontal_scroll = ttk.Scrollbar(list_panel, orient="horizontal", command=self.week_tree.xview)
        horizontal_scroll.grid(row=1, column=0, sticky="ew", padx=(10, 0), pady=(0, 10))
        self.week_tree.configure(yscrollcommand=scroll.set, xscrollcommand=horizontal_scroll.set)
        self.week_tree.bind("<<TreeviewSelect>>", self._show_week_detail)

        detail_panel.columnconfigure(0, weight=1)
        detail_panel.rowconfigure(1, weight=1)
        self.week_detail_title = tk.Label(detail_panel, text="Select a week", bg=COLORS["white"], fg=COLORS["ink"], font=("Segoe UI", 13, "bold"), anchor="w")
        self.week_detail_title.grid(row=0, column=0, sticky="ew")
        self.week_detail_text = tk.Text(detail_panel, height=7, wrap="word", relief="flat", bg=COLORS["white"], fg=COLORS["ink"], font=("Segoe UI", 9), padx=2, pady=8)
        self.week_detail_text.grid(row=1, column=0, sticky="nsew", pady=(3, 8))
        detail_scroll = ttk.Scrollbar(detail_panel, orient="vertical", command=self.week_detail_text.yview)
        detail_scroll.grid(row=1, column=1, sticky="ns", pady=(3, 8))
        self.week_detail_text.configure(state="disabled", yscrollcommand=detail_scroll.set)
        actions = tk.Frame(detail_panel, bg=COLORS["white"])
        actions.grid(row=2, column=0, columnspan=2, sticky="ew")
        self.status_choice = tk.StringVar(value="In progress")
        ttk.Combobox(actions, textvariable=self.status_choice, values=STATUSES, state="readonly", width=18).pack(side="left")
        self._button(actions, "Save week status", self.save_week_status, bg=COLORS["blue_light"], fg=COLORS["blue"], padx=12, pady=8).pack(side="left", padx=(9, 0))
        self._populate_roadmap()

    def _populate_roadmap(self) -> None:
        if not hasattr(self, "week_tree"):
            return
        for item in self.week_tree.get_children():
            self.week_tree.delete(item)
        search = self.roadmap_search.get().strip().casefold()
        phase = self.phase_filter.get()
        for week in self.weeks:
            if phase != "All phases" and week.phase != phase:
                continue
            if search and search not in f"{week.number} {week.phase} {week.theme}".casefold():
                continue
            self.week_tree.insert(
                "",
                "end",
                iid=str(week.number),
                values=(week.number, week.start.isoformat(), week.phase, week.theme, week.status),
                tags=("done",) if week.status == "Done" else (),
            )
        if self.selected_week and self.week_tree.exists(str(self.selected_week.number)):
            self.week_tree.selection_set(str(self.selected_week.number))
        elif self.week_tree.get_children():
            first = self.week_tree.get_children()[0]
            self.week_tree.selection_set(first)
            self.week_tree.focus(first)
            self._show_week_detail()

    def _show_week_detail(self, _event=None) -> None:
        selection = self.week_tree.selection()
        if not selection:
            return
        week = self.week_by_number[int(selection[0])]
        self.selected_week = week
        self.week_detail_title.configure(text=f"Week {week.number}  ·  {week.theme}")
        details = f"{week.phase}  ·  Starts {week.start.strftime('%d %b %Y')}\n\n{week.focus}"
        if week.deliverable:
            details += f"\n\nDELIVERABLE\n{week.deliverable}"
        if week.resources:
            details += f"\n\nRESOURCES\n{week.resources}"
        self.week_detail_text.configure(state="normal")
        self.week_detail_text.delete("1.0", "end")
        self.week_detail_text.insert("1.0", details)
        self.week_detail_text.configure(state="disabled")
        self.status_choice.set(week.status)

    def save_week_status(self) -> None:
        if self.selected_week is None:
            messagebox.showinfo("Select a week", "Choose a roadmap week first.", parent=self.root)
            return
        status = self.status_choice.get()
        try:
            set_week_status(self.workbook_path, self.selected_week, status)
            self.reload_data()
        except (OSError, KeyError, ValueError) as error:
            self._show_save_error("update the roadmap", error)
            return
        self.selected_week = self.week_by_number[self.selected_week.number]
        self.status_text.set(f"Week {self.selected_week.number} saved as {status}.")
        self._populate_roadmap()

    def _show_study_log(self) -> None:
        self.body.columnconfigure(0, weight=1)
        self.body.rowconfigure(1, weight=1)
        hours = weekly_hours(self.sessions)
        card = tk.Frame(self.body, bg=COLORS["white"], padx=17, pady=13, highlightbackground=COLORS["line"], highlightthickness=1)
        card.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        card.columnconfigure(0, weight=1)
        tk.Label(card, text=f"This week: {hours:g} / {STUDY_GOAL_HOURS} hours", bg=COLORS["white"], fg=COLORS["ink"], font=("Segoe UI", 13, "bold")).grid(row=0, column=0, sticky="w")
        progress = ttk.Progressbar(card, maximum=STUDY_GOAL_HOURS, value=min(hours, STUDY_GOAL_HOURS), style="Study.Horizontal.TProgressbar")
        progress.grid(row=1, column=0, sticky="ew", pady=(9, 0))
        self._button(card, "＋  Add session", self.open_log_dialog, bg=COLORS["teal_light"], fg=COLORS["green"], padx=12, pady=8).grid(row=0, column=1, rowspan=2, padx=(16, 0))

        frame = tk.Frame(self.body, bg=COLORS["white"], highlightbackground=COLORS["line"], highlightthickness=1)
        frame.grid(row=1, column=0, sticky="nsew")
        frame.rowconfigure(0, weight=1)
        frame.columnconfigure(0, weight=1)
        tree = ttk.Treeview(frame, columns=("date", "area", "item", "hours", "notes"), show="headings")
        for column, title, width in (
            ("date", "Date", 110),
            ("area", "Area", 135),
            ("item", "Study item", 250),
            ("hours", "Hours", 75),
            ("notes", "Notes / outcome", 330),
        ):
            tree.heading(column, text=title)
            tree.column(column, width=width, minwidth=55, stretch=column in ("item", "notes"))
        for session in self.sessions:
            tree.insert("", "end", values=(session.day.isoformat(), session.area, session.title, f"{session.hours:g}", session.notes))
        tree.grid(row=0, column=0, sticky="nsew", padx=(10, 0), pady=10)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        scroll.grid(row=0, column=1, sticky="ns", pady=10, padx=(0, 8))
        tree.configure(yscrollcommand=scroll.set)
        if not self.sessions:
            tk.Label(frame, text="No sessions logged yet. Start with one focused hour and record the outcome.", bg=COLORS["white"], fg=COLORS["muted"], font=("Segoe UI", 10)).place(relx=0.5, rely=0.5, anchor="center")

    def _show_dsa_guide(self) -> None:
        self.body.columnconfigure((0, 1), weight=1, uniform="dsa")
        self.body.rowconfigure(1, weight=1)
        intro = tk.Frame(self.body, bg=COLORS["purple_light"], padx=16, pady=12)
        intro.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        tk.Label(intro, text="Starting from zero is expected. Use 2h/week to learn Big-O intuition and Python collections; begin with 2 easy/guided problems and add a third only when comfortable.", bg=COLORS["purple_light"], fg="#5743A5", font=("Segoe UI", 10, "bold"), wraplength=950, justify="left").pack(anchor="w")

        topics_card = tk.Frame(self.body, bg=COLORS["white"], highlightbackground=COLORS["line"], highlightthickness=1)
        topics_card.grid(row=1, column=0, sticky="nsew", padx=(0, 7))
        basics_card = tk.Frame(self.body, bg=COLORS["white"], highlightbackground=COLORS["line"], highlightthickness=1)
        basics_card.grid(row=1, column=1, sticky="nsew", padx=(7, 0))
        for card in (topics_card, basics_card):
            card.columnconfigure(0, weight=1)
            card.rowconfigure(1, weight=1)
        tk.Label(topics_card, text="Pattern roadmap", bg=COLORS["white"], fg=COLORS["ink"], font=("Segoe UI", 12, "bold"), anchor="w", padx=15, pady=13).grid(row=0, column=0, sticky="ew")
        topic_tree = ttk.Treeview(topics_card, columns=("priority", "weeks"), show="tree headings")
        topic_tree.heading("#0", text="Pattern")
        topic_tree.heading("priority", text="Priority")
        topic_tree.heading("weeks", text="Weeks")
        topic_tree.column("#0", width=245, minwidth=140)
        topic_tree.column("priority", width=145, minwidth=90)
        topic_tree.column("weeks", width=70, minwidth=60, anchor="center")
        topic_tree.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        self.dsa_detail = tk.Label(topics_card, text="Select a pattern to see why it matters.", bg=COLORS["white"], fg=COLORS["muted"], justify="left", anchor="nw", wraplength=470, padx=15, pady=10)
        self.dsa_detail.grid(row=2, column=0, sticky="ew")
        for index, topic in enumerate(self.dsa_topics):
            item = topic_tree.insert("", "end", iid=str(index), text=topic.name, values=(topic.priority, f"{topic.start_week}-{topic.start_week + topic.duration - 1}"))
        topic_tree.bind("<<TreeviewSelect>>", lambda _event: self._show_dsa_detail(topic_tree))
        self.dsa_topic_tree = topic_tree

        tk.Label(basics_card, text="Interview fundamentals · learn in roadmap order", bg=COLORS["white"], fg=COLORS["ink"], font=("Segoe UI", 12, "bold"), anchor="w", padx=15, pady=13).grid(row=0, column=0, sticky="ew")
        basics_tree = ttk.Treeview(basics_card, columns=("area", "question"), show="headings")
        basics_tree.heading("area", text="Area")
        basics_tree.heading("question", text="Practice question")
        basics_tree.column("area", width=85, minwidth=70)
        basics_tree.column("question", width=410, minwidth=200, stretch=True)
        basics_tree.grid(row=1, column=0, sticky="nsew", padx=10, pady=(0, 10))
        for index, (area, question) in enumerate(self.dsa_basics):
            basics_tree.insert("", "end", iid=str(index), values=(area, question))
        basics_scroll = ttk.Scrollbar(basics_card, orient="vertical", command=basics_tree.yview)
        basics_scroll.place(relx=0.99, rely=0.13, relheight=0.72, anchor="ne")
        basics_tree.configure(yscrollcommand=basics_scroll.set)
        self._section_label(basics_card, "Defer unless a target role specifically asks: hard/advanced DP, segment trees, Fenwick trees, advanced graph algorithms, and deep trie/string algorithms.", bg=COLORS["amber_light"], fg="#80551D", wraplength=450, justify="left", padx=12, pady=10).grid(row=2, column=0, sticky="ew", padx=10, pady=(0, 10))

    def _show_ai_ml_guide(self) -> None:
        self.body.columnconfigure((0, 1), weight=1, uniform="ai_ml")
        self.body.rowconfigure((1, 2), weight=1)
        intro = tk.Frame(self.body, bg=COLORS["teal_light"], padx=16, pady=12)
        intro.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        tk.Label(
            intro,
            text="No AI/ML background is assumed. The goal is practical AI-ready data engineering—not becoming a research scientist.",
            bg=COLORS["teal_light"],
            fg=COLORS["green"],
            font=("Segoe UI", 10, "bold"),
            wraplength=1000,
            justify="left",
        ).pack(anchor="w")

        steps = (
            (
                7,
                "01  ·  Prerequisites",
                "NumPy/Pandas, exploratory data analysis, descriptive statistics, basic probability, and vector intuition. No calculus or prior ML required.",
                "Finish with a small, explained data-analysis notebook.",
            ),
            (
                25,
                "02  ·  Machine-learning basics",
                "Learn features and labels, simple baselines, train/test splits, leakage, common metrics, and beginner scikit-learn models. Increase difficulty only after each idea is clear.",
                "Finish a small regression or classification project with an evaluation report.",
            ),
            (
                33,
                "03  ·  Deep learning & MLOps",
                "Build one small PyTorch model, understand inference, then practice experiment tracking, packaging, serving, and monitoring. Pretrained models are enough.",
                "Show a reproducible model-to-batch-inference workflow.",
            ),
            (
                41,
                "04  ·  GenAI for data engineers",
                "Learn embeddings and retrieval, then build a modest RAG pipeline with document ingestion, chunking, retrieval checks, access controls, and cost awareness.",
                "Publish a tested RAG demo; do not train a foundation model.",
            ),
        )
        for index, (week, title, description, outcome) in enumerate(steps):
            row, column = divmod(index, 2)
            card = self._card(self.body, title, (COLORS["teal"], COLORS["blue"], COLORS["purple"], COLORS["amber"])[index])
            card.grid(row=row + 1, column=column, sticky="nsew", padx=(0 if column == 0 else 7, 7 if column == 0 else 0), pady=(0, 12))
            content = tk.Frame(card, bg=COLORS["white"], padx=16, pady=4)
            content.pack(fill="both", expand=True)
            tk.Label(
                content,
                text=f"Roadmap week {week}  ·  follows your 8h main-track budget",
                bg=COLORS["white"],
                fg=COLORS["muted"],
                font=("Segoe UI", 9, "bold"),
            ).pack(anchor="w", pady=(0, 8))
            tk.Label(
                content,
                text=description,
                bg=COLORS["white"],
                fg=COLORS["ink"],
                font=("Segoe UI", 9),
                justify="left",
                anchor="nw",
                wraplength=540,
            ).pack(anchor="w", fill="x")
            tk.Label(
                content,
                text=outcome,
                bg=COLORS["white"],
                fg=COLORS["green"],
                font=("Segoe UI", 9, "bold"),
                justify="left",
                wraplength=540,
            ).pack(anchor="w", pady=(8, 6))
            self._button(
                content,
                f"Open week {week} in Roadmap  →",
                lambda week=week: self.open_week(week),
                bg=COLORS["blue_light"],
                fg=COLORS["blue"],
                padx=10,
                pady=6,
                state="normal" if week in self.week_by_number else "disabled",
            ).pack(anchor="w")

    def _show_dsa_detail(self, tree: ttk.Treeview) -> None:
        selection = tree.selection()
        if not selection:
            return
        topic = self.dsa_topics[int(selection[0])]
        self.dsa_detail.configure(
            text=f"{topic.name}\n\n{topic.priority}  ·  Weeks {topic.start_week}-{topic.start_week + topic.duration - 1}\n\n{topic.reason}"
        )

    def open_week(self, number: int) -> None:
        self.show_page("Roadmap")
        self.selected_week = self.week_by_number[number]
        self._populate_roadmap()
        self._show_week_detail()

    def open_log_dialog(self) -> None:
        dialog = tk.Toplevel(self.root)
        dialog.title("Log a study session")
        dialog.transient(self.root)
        dialog.grab_set()
        dialog.configure(bg=COLORS["page"])
        dialog.resizable(False, False)
        panel = tk.Frame(dialog, bg=COLORS["white"], padx=20, pady=18)
        panel.pack(fill="both", expand=True, padx=14, pady=14)
        panel.columnconfigure(1, weight=1)
        tk.Label(panel, text="Record a focused study block", bg=COLORS["white"], fg=COLORS["ink"], font=("Segoe UI", 14, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 12))

        date_value = tk.StringVar(value=date.today().isoformat())
        area_value = tk.StringVar(value="Data Engineering")
        title_value = tk.StringVar()
        hours_value = tk.StringVar()
        labels = ("Date (YYYY-MM-DD)", "Area", "What did you study?", "Actual hours")
        for row, label in enumerate(labels, start=1):
            tk.Label(panel, text=label, bg=COLORS["white"], fg=COLORS["muted"], font=("Segoe UI", 9, "bold")).grid(row=row, column=0, sticky="w", padx=(0, 14), pady=6)
        ttk.Entry(panel, textvariable=date_value, width=38).grid(row=1, column=1, sticky="ew", pady=6)
        ttk.Combobox(
            panel,
            textvariable=area_value,
            values=("Data Engineering", "AI/ML", "GenAI / RAG", "DSA", "Project", "Interview Prep", "Review"),
            width=35,
        ).grid(row=2, column=1, sticky="ew", pady=6)
        title_entry = ttk.Entry(panel, textvariable=title_value, width=38)
        title_entry.grid(row=3, column=1, sticky="ew", pady=6)
        ttk.Entry(panel, textvariable=hours_value, width=38).grid(row=4, column=1, sticky="ew", pady=6)
        tk.Label(panel, text="Outcome / notes", bg=COLORS["white"], fg=COLORS["muted"], font=("Segoe UI", 9, "bold")).grid(row=5, column=0, sticky="nw", padx=(0, 14), pady=6)
        notes = tk.Text(panel, width=38, height=4, wrap="word", relief="solid", borderwidth=1, font=("Segoe UI", 9))
        notes.grid(row=5, column=1, sticky="ew", pady=6)
        actions = tk.Frame(panel, bg=COLORS["white"])
        actions.grid(row=6, column=0, columnspan=2, sticky="e", pady=(12, 0))

        def save() -> None:
            try:
                session = add_session(
                    self.workbook_path,
                    date_value.get(),
                    area_value.get(),
                    title_value.get(),
                    hours_value.get(),
                    notes.get("1.0", "end-1c"),
                )
                self.reload_data()
            except (OSError, KeyError, ValueError) as error:
                self._show_save_error("save the study session", error, parent=dialog)
                return
            self.status_text.set(f"Logged {session.hours:g}h for {session.area}.")
            dialog.destroy()
            self.show_page(self.page)

        self._button(actions, "Cancel", dialog.destroy, bg=COLORS["page"], fg=COLORS["muted"], padx=12, pady=8).pack(side="right", padx=(8, 0))
        self._button(actions, "Save session", save, bg=COLORS["teal"], fg="#FFFFFF", padx=14, pady=8).pack(side="right")
        title_entry.focus_set()
        dialog.bind("<Escape>", lambda _event: dialog.destroy())

    def reload_data(self) -> None:
        self.plan_start, self.target_date, self.weeks = load_roadmap(self.workbook_path)
        self.sessions = load_sessions(self.workbook_path)
        self.dsa_topics = load_dsa_topics(self.workbook_path)
        self.dsa_basics = load_dsa_basics(self.workbook_path)
        self.week_by_number = {week.number: week for week in self.weeks}

    def choose_workbook(self) -> None:
        selected = filedialog.askopenfilename(
            parent=self.root,
            title="Choose a study plan workbook",
            initialdir=str(self.workbook_path.parent),
            filetypes=(("Excel workbooks", "*.xlsx"),),
        )
        if not selected:
            return
        path = Path(selected)
        try:
            load_roadmap(path)
            load_sessions(path)
        except (OSError, ValueError) as error:
            messagebox.showerror("Could not open workbook", str(error), parent=self.root)
            return
        self.workbook_path = path
        self.reload_data()
        self.status_text.set("Study plan loaded.")
        self.show_page(self.page)

    def _show_save_error(self, action: str, error: Exception, parent=None) -> None:
        message = str(error)
        if isinstance(error, PermissionError):
            message = (
                f"Windows could not {action} because the workbook is locked or read-only.\n\n"
                "Close it in Excel, wait for OneDrive to finish syncing, then try again.\n\n"
                f"{error}"
            )
        messagebox.showerror("Could not save", message, parent=parent or self.root)


def _resource_path(filename: str) -> Path:
    bundle_root = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    return bundle_root / filename


def main() -> None:
    root = tk.Tk()
    root.iconbitmap(default=str(_resource_path("study_companion.ico")))
    if getattr(sys, "frozen", False):
        workbook_path = Path(sys.executable).parent / WORKBOOK_NAME
    else:
        workbook_path = Path(__file__).parent / WORKBOOK_NAME
    if not workbook_path.is_file():
        selected = filedialog.askopenfilename(
            parent=root,
            title="Choose your study plan workbook",
            filetypes=(("Excel workbooks", "*.xlsx"),),
        )
        if not selected:
            root.destroy()
            return
        workbook_path = Path(selected)
    try:
        load_roadmap(workbook_path)
        load_sessions(workbook_path)
    except (OSError, ValueError) as error:
        messagebox.showerror("Study Companion", str(error), parent=root)
        root.destroy()
        return
    StudyCompanion(root, workbook_path)
    root.mainloop()


if __name__ == "__main__":
    main()
