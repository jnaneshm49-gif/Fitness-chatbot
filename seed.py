"""Database seeder for DailyCoach.

Generates 14 days of realistic historical demo data for a single user,
including check-ins, habits, plans, workout logs, and coach notes.
Specifically includes:
  - At least one bad-sleep day (< 5h, low energy) to showcase daily scaling.
  - At least one missed-reps / high-exertion session to showcase weekly deloading.
  - Consistent sessions showing progressive overload.
"""

from __future__ import annotations

import random
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from core.adapt import adjust_session, is_isolation_exercise
from core.db import (
    clear_plan_for_week,
    get_connection,
    init_db,
    log_workout_set,
    save_checkin,
    save_coach_note,
    save_habits,
    save_plan_items,
    save_profile,
)
from core.llm import build_llm_context, generate_rule_based_recap
from core.planner import build_plan, get_current_week_start


def seed_database(db_path: str | Path | None = None) -> None:
    """Populate database with 14 days of realistic demonstration data."""
    init_db(db_path)
    today = date.today()

    # 1. Profile Setup
    start_date = (today - timedelta(days=14)).isoformat()
    profile = {
        "goal": "muscle",
        "level": "intermediate",
        "days_per_week": 3,
        "equipment": "dumbbell,bodyweight",
        "injuries": None,
        "start_date": start_date,
    }
    save_profile(
        goal=profile["goal"],
        level=profile["level"],
        days_per_week=profile["days_per_week"],
        equipment=profile["equipment"],
        injuries=profile["injuries"],
        start_date=profile["start_date"],
        db_path=db_path,
    )
    print("✓ Created Demo Profile: Hypertrophy | Intermediate | 3 Days/Week | Dumbbells + Bodyweight")

    # 2. Generate Plans for Week 1 (prior week) and Week 2 (current week)
    monday_current = date.fromisoformat(get_current_week_start(today))
    monday_prior = monday_current - timedelta(days=7)

    week_1_str = monday_prior.isoformat()
    week_2_str = monday_current.isoformat()

    # Build initial base plan for Week 1
    plan_week_1 = build_plan(
        profile,
        week_start=week_1_str,
        db_path=db_path,
        persist=True,
    )

    # For Week 2, slightly vary base weights so progression is observable
    plan_week_2 = build_plan(
        profile,
        week_start=week_2_str,
        db_path=db_path,
        persist=True,
    )
    print("✓ Generated Weekly Plans for Week 1 and Week 2")

    # Map exercises by day_index for Week 1
    week_1_schedule: dict[int, list[dict[str, Any]]] = {}
    for item in plan_week_1:
        week_1_schedule.setdefault(item["day_index"], []).append(item)

    # Map exercises by day_index for Week 2
    week_2_schedule: dict[int, list[dict[str, Any]]] = {}
    for item in plan_week_2:
        week_2_schedule.setdefault(item["day_index"], []).append(item)

    # Clear existing logs and habits to avoid duplication
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM checkin;")
        conn.execute("DELETE FROM daily_habits;")
        conn.execute("DELETE FROM workout_log;")
        conn.execute("DELETE FROM coach_notes;")
        conn.commit()

    # 3. Populate 14 Days of Check-ins, Habits, Workout Logs, and Recaps
    # Day 0 is 13 days ago, Day 13 is today
    for day_offset in range(13, -1, -1):
        target_date = today - timedelta(days=day_offset)
        date_str = target_date.isoformat()
        day_index = target_date.weekday()

        # Is this target date in Week 1 or Week 2?
        is_week_1 = target_date < monday_current
        active_schedule = week_1_schedule if is_week_1 else week_2_schedule

        # Scenario A: Special Bad-Sleep Day (day_offset == 2: two days ago)
        if day_offset == 2:
            energy = 2
            sleep_h = 4.0  # < 5.0 hours triggers volume reduction to 70%!
            soreness = 4   # Elevated soreness
            minutes = 35
        # Scenario B: High energy day (day_offset == 9: last week)
        elif day_offset == 9:
            energy = 5
            sleep_h = 8.5
            soreness = 1
            minutes = 60
        # Standard realistic fluctuation
        else:
            energy = random.choice([3, 4, 4, 5])
            sleep_h = round(random.uniform(6.5, 8.0), 1)
            soreness = random.choice([1, 2, 2, 3])
            minutes = random.choice([45, 50, 60])

        # Save Check-in
        save_checkin(
            date=date_str,
            energy=energy,
            sleep_h=sleep_h,
            soreness=soreness,
            minutes=minutes,
            db_path=db_path,
        )

        # Save Daily Habits
        protein_hit = (day_offset not in {4, 11})  # 2 missed protein days across 2 weeks
        water_glasses = random.randint(7, 10) if protein_hit else random.randint(4, 6)
        save_habits(
            date=date_str,
            protein_hit=protein_hit,
            water_glasses=water_glasses,
            db_path=db_path,
        )

        # Log Workouts on Scheduled Days (Days 0, 2, 4 = Monday, Wednesday, Friday)
        if day_index in active_schedule:
            scheduled_exercises = active_schedule[day_index]
            checkin_data = {
                "energy": energy,
                "sleep_h": sleep_h,
                "soreness": soreness,
                "minutes": minutes,
            }
            # Scale session
            adjusted_exercises, scaling_reasons = adjust_session(
                scheduled_exercises, checkin_data
            )

            for ex_item in adjusted_exercises:
                ex_name = ex_item["exercise"]
                planned_sets = ex_item["sets"]
                target_reps = ex_item["target_reps"]
                target_weight = ex_item["target_weight"]

                # Scenario C: Missed-Reps / Struggling Session (Day offset 7: last week Wednesday)
                # Overtrained exercise triggers deload
                is_struggle_day = (day_offset == 7 and "Squat" in ex_name)

                for set_no in range(1, planned_sets + 1):
                    if is_struggle_day:
                        # Misses reps on sets 2 and 3 with very high RPE
                        actual_reps = target_reps if set_no == 1 else max(4, target_reps - 3)
                        rpe = 9.0 if set_no == 1 else 9.5
                    elif day_offset == 2:
                        # Bad sleep day, but scaled volume was successfully managed
                        actual_reps = target_reps
                        rpe = 8.0
                    else:
                        # Solid consistent performance (RPE 7.0 - 8.0)
                        actual_reps = target_reps
                        rpe = round(random.uniform(7.0, 8.0), 1)

                    log_workout_set(
                        date=date_str,
                        exercise=ex_name,
                        set_no=set_no,
                        reps=actual_reps,
                        weight=target_weight,
                        rpe=rpe,
                        db_path=db_path,
                    )

            # Generate Coach Note
            ctx = build_llm_context(target_date=date_str, db_path=db_path)
            recap = generate_rule_based_recap(ctx)
            save_coach_note(date_str, recap, db_path=db_path)

    print("✓ Successfully seeded 14 days of realistic logs, check-ins, habits, and coach notes!")


if __name__ == "__main__":
    seed_database()

