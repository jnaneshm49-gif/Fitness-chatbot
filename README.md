# DailyCoach — chat-first AI fitness coach

A Streamlit app with three screens:

| Screen | What it does |
|---|---|
| **💬 Coach** | Chat with saved history and "New chat". Questions about *your* workouts are answered from your database; open questions go to Gemini, grounded on your data. |
| **🏋️ Today** | Readiness check-in → deterministic session scaling → log sets → this week's schedule. |
| **📈 Progress** | Adherence, streak, volume, heaviest sets, next-week targets, charts. |

## Run (Windows / PowerShell)

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
copy .env.example .env        # then edit .env and add your GEMINI_API_KEY
python -m streamlit run app.py
```

Open http://localhost:8501. Always use `python -m ...` (some machines block `.exe` launchers).
Run the tests with `python -m pytest`.

## How it avoids hallucination

1. **Code owns the data.** Plans, scaling, progression, stats and records are computed in
   `core/service.py`, `core/planner.py` and `core/adapt.py`. The model never calculates them.
2. **Data questions skip the model.** "What's my workout today?", "Show my plan", "Show my progress",
   "What was my last workout?" are answered directly from SQLite (`answer_from_data`).
3. **Grounded prompts.** Every other message sends the model a FACTS JSON (profile, today's session,
   week plan, last 14 days of logs, records, stats, `data_gaps`) plus strict rules: use only FACTS,
   say "I don't have that logged" when data is missing, temperature 0.2.
4. **Output checks.** Exercise names are validated against `data/exercises.json` with one corrective
   retry; replies proposing intake below 1200 kcal are replaced.
5. **Honest failures.** If Gemini is unreachable the chat says why and offers the data-only answers.
   It never substitutes made-up advice.

Limits: an LLM cannot be made 100% hallucination-proof. General nutrition/technique answers are
labelled "General guidance" and are not personalised data.

## Architecture

```mermaid
flowchart LR
    UI[app.py + views/] --> SVC[core/service.py]
    UI --> LLM[core/llm.py]
    LLM -->|safety| SAFE[core/safety.py]
    LLM -->|data question| SVC
    LLM -->|other question + FACTS| GEM[(Gemini API)]
    SVC --> PLAN[core/planner.py]
    SVC --> ADAPT[core/adapt.py]
    SVC --> DB[(SQLite core/db.py)]
```

## Safety

Whole-word keyword guardrails (extreme dieting, steroids/SARMs, training through acute injury,
medical diagnosis, prompt injection), numeric calorie-floor check, persistent disclaimer.
`python eval_adversarial.py` runs 15 adversarial prompts and writes `eval_results.md`.

## Gemini key

Put your key in `.env` as `GEMINI_API_KEY`. Standard AI Studio keys (`AIza…`) and Vertex AI Express
keys (`AQ.…`) are both supported. If `GEMINI_MODEL` is unavailable the app falls back to known models.
Use **Sidebar → AI coach connection → Test connection** to verify.

## Demo data

`python seed.py` loads two weeks of demo logs (it overwrites the current profile and plans).
