# DE + AI/ML Study Companion

A separate Windows desktop app for the tailored 60-week study plan. It does not
replace or modify the existing `study_tracker` app.

The app and its Windows executable use a custom icon combining a data-store
symbol with a connected AI/ML graph.

## What it does

- **Dashboard:** shows this week's actual logged hours against the 10-hour goal,
  completed roadmap weeks, current focus, days to the January 2028 target, and a
  seven-day activity chart.
- **Roadmap:** search/filter all 60 weeks, read the planned sessions and
  deliverable, and set a week to Not started, In progress, or Done.
- **Study Log:** add sessions with date, area, subject, hours, and outcome; see
  the current-week total and session history.
- **DSA Guide:** browse the interview-focused pattern sequence and first-round
  fundamentals. It starts with Big-O intuition and Python collections; the
  emphasis is on common patterns and clear reasoning, not advanced
  competitive programming.
- **AI/ML Guide:** follow a beginner path from data/statistics prerequisites to
  one applied ML project, practical MLOps, and a small RAG capstone. No prior
  AI/ML knowledge or research-level math is assumed.
- **Resume-tailored pacing:** build on your data-engineering experience while
  treating DSA and AI/ML as new skills. The plan stays at 8 main-track hours
  plus 2 beginner DSA hours per week.
- **Workbook persistence:** progress is saved to `Roadmap`; actual time is saved
  to `Study Log`. Keep the workbook beside the app and close it in Excel before
  saving from the app.

## Run from Python

From the repository root:

```powershell
.\.venv\Scripts\python.exe .\de_ai_ml_study_app\study_app.py
```

Requires `openpyxl`. The app opens the study plan in its own folder by default.

## Build a standalone Windows app

From the repository root:

```powershell
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm --distpath .\de_ai_ml_study_app\dist --workpath .\de_ai_ml_study_app\build .\de_ai_ml_study_app\study_companion.spec
Copy-Item .\de_ai_ml_study_app\DE_AI_ML_Study_Plan_Dec2026_to_Jan2028.xlsx .\de_ai_ml_study_app\dist\
```

Run `de_ai_ml_study_app\dist\DEAIStudyCompanion.exe`. The ready-to-run
`de_ai_ml_study_app\dist\DEAIStudyCompanion_Windows.zip` bundle contains the
executable and workbook together; extract both files to the same folder and
double-click the executable.

## Tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s .\de_ai_ml_study_app -p "test_*.py"
```
