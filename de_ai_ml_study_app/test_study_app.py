from __future__ import annotations

import tempfile
import tkinter as tk
import unittest
from datetime import date, timedelta
from pathlib import Path

from openpyxl import Workbook, load_workbook

from study_app import (
    ROADMAP_HEADERS,
    STUDY_LOG_HEADERS,
    WORKBOOK_NAME,
    StudyCompanion,
    Week,
    _resource_path,
    add_session,
    load_roadmap,
    load_sessions,
    set_week_status,
    weekly_hours,
)


class StudyCompanionWorkbookTests(unittest.TestCase):
    def create_workbook(self, path: Path) -> None:
        workbook = Workbook()
        overview = workbook.active
        overview.title = "Overview"
        overview["B5"] = date(2026, 12, 7)
        overview["B9"] = date(2028, 1, 31)
        roadmap = workbook.create_sheet("Roadmap")
        for column, value in enumerate(ROADMAP_HEADERS, start=1):
            roadmap.cell(4, column, value)
        roadmap["A5"] = 1
        roadmap["B5"] = "1. Foundations"
        roadmap["D5"] = "Python foundations"
        roadmap["E5"] = "Generators and tests"
        roadmap["H5"] = "Timed practice"
        roadmap["I5"] = "Build a small tool"
        roadmap["J5"] = "Review and document"
        roadmap["K5"] = "Not started"
        workbook.save(path)
        workbook.close()

    def test_load_roadmap_calculates_dates_and_reads_focus(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.xlsx"
            self.create_workbook(path)

            start, target, weeks = load_roadmap(path)

        self.assertEqual(start, date(2026, 12, 7))
        self.assertEqual(target, date(2028, 1, 31))
        self.assertEqual(weeks[0].start, start)
        self.assertEqual(weeks[0].theme, "Python foundations")
        self.assertIn("Saturday\nBuild a small tool", weeks[0].focus)

    def test_week_status_is_saved_to_the_plan(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.xlsx"
            self.create_workbook(path)
            week = load_roadmap(path)[2][0]

            set_week_status(path, week, "Done")

            workbook = load_workbook(path, data_only=False)
            self.assertEqual(workbook["Roadmap"]["K5"].value, "Done")
            workbook.close()

    def test_session_logging_persists_and_loads_study_log(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.xlsx"
            self.create_workbook(path)

            session = add_session(
                path,
                date.today(),
                "DSA",
                "Hash-map practice",
                "0.75",
                "Explained collisions and complexity.",
            )

            self.assertEqual(load_sessions(path), [session])
            workbook = load_workbook(path, data_only=False)
            self.assertEqual(
                tuple(workbook["Study Log"].cell(1, column).value for column in range(1, 6)),
                STUDY_LOG_HEADERS,
            )
            workbook.close()

    def test_session_logging_rejects_bad_hours_and_future_dates(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "plan.xlsx"
            self.create_workbook(path)

            for hours in ("0", "-1", "17", "nan", "not a number"):
                with self.subTest(hours=hours):
                    with self.assertRaises(ValueError):
                        add_session(path, date.today(), "DSA", "Practice", hours, "")
            with self.assertRaisesRegex(ValueError, "future"):
                add_session(
                    path,
                    date.today() + timedelta(days=1),
                    "DSA",
                    "Practice",
                    1,
                    "",
                )

    def test_weekly_hours_only_count_current_week_sessions(self) -> None:
        from study_app import StudySession

        sessions = [
            StudySession(2, date(2026, 12, 7), "DSA", "Arrays", 1.5, ""),
            StudySession(3, date(2026, 12, 10), "SQL", "Windows", 2, ""),
            StudySession(4, date(2026, 12, 6), "Python", "Review", 3, ""),
        ]

        self.assertEqual(weekly_hours(sessions, date(2026, 12, 10)), 3.5)

    def test_tailored_plan_has_complete_beginner_dsa_schedule(self) -> None:
        path = Path(__file__).parent / WORKBOOK_NAME
        workbook = load_workbook(path, data_only=False, read_only=True)
        try:
            dsa_plan = workbook["DSA Plan"]
            weeks = [dsa_plan.cell(row, 1).value for row in range(5, 65)]
            self.assertEqual(weeks, list(range(1, 61)))
            self.assertTrue(
                all(
                    isinstance(dsa_plan.cell(row, 6).value, (int, float))
                    for row in range(5, 65)
                )
            )

            topics = workbook["DSA Topics"]
            intervals = [
                (
                    int(topics.cell(row, 3).value),
                    int(topics.cell(row, 3).value)
                    + int(topics.cell(row, 4).value)
                    - 1,
                )
                for row in range(5, 17)
            ]
            self.assertEqual(intervals[0][0], 1)
            self.assertGreaterEqual(intervals[0][1] - intervals[0][0] + 1, 4)
            self.assertTrue(
                all(
                    intervals[index][1] + 1 == intervals[index + 1][0]
                    for index in range(len(intervals) - 1)
                )
            )
        finally:
            workbook.close()


class StudyCompanionLayoutTests(unittest.TestCase):
    def test_roadmap_expands_after_switching_from_dashboard(self) -> None:
        try:
            root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f"Tk display is unavailable: {error}")
        try:
            root.iconbitmap(default=str(_resource_path("study_companion.ico")))
            root.geometry("1440x900")
            app = StudyCompanion(root, Path(__file__).parent / WORKBOOK_NAME)
            root.update()

            app.show_page("Roadmap")
            root.update()
            root.after(150, root.quit)
            root.mainloop()
            root.update()
            pane = app.week_tree.master.master
            detail_panel = root.nametowidget(pane.panes()[1])

            self.assertGreater(pane.winfo_width(), root.winfo_width() * 0.75)
            self.assertGreater(detail_panel.winfo_width(), pane.winfo_width() * 0.4)
            self.assertGreater(app.week_tree.winfo_width(), 350)

            app.show_page("AI/ML Guide")
            root.update()
            self.assertIn("AI/ML Guide", app.nav_buttons)
            app.show_page("DSA Guide")
            root.update()
        finally:
            root.destroy()


if __name__ == "__main__":
    unittest.main()
