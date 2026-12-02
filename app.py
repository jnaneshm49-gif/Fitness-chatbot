"""DailyCoach: main Streamlit entry point.

Chat-first layout:
    * Sidebar: navigation, "New chat", saved chat history, profile settings.
    * Main area: Coach (chat), Today (session + logging), Progress.
"""

from __future__ import annotations

import streamlit as st

from core.db import delete_chat_session, init_db, list_chat_sessions
from core.llm import diagnose_llm
from core.safety import DISCLAIMER_TEXT
from core.service import ensure_profile, ensure_week_plan, update_profile_and_rebuild
from ui.components import render_medical_disclaimer_footer
from ui.theme import inject_custom_css
from views.chat import render_chat
from views.progress import render_progress
from views.today import render_today

st.set_page_config(
    page_title="DailyCoach",
    page_icon="🏋️",
    layout="wide",
    initial_sidebar_state="expanded",
)

NAV_COACH, NAV_TODAY, NAV_PROGRESS = "💬 Coach", "🏋️ Today", "📈 Progress"
NAV_OPTIONS = [NAV_COACH, NAV_TODAY, NAV_PROGRESS]

GOALS = {"Build muscle": "muscle", "Get stronger": "strength", "Lose fat": "fat_loss"}
LEVELS = {"Beginner": "beginner", "Intermediate": "intermediate", "Advanced": "advanced"}
EQUIPMENT = ["bodyweight", "dumbbell", "barbell", "cable", "machine"]
INJURY_AREAS = ["knee", "shoulder", "back", "wrist", "elbow"]


# ── Sidebar callbacks (run before the next rerun, so session state may be set) ──

def _new_chat() -> None:
    st.session_state["chat_id"] = None
    st.session_state["nav"] = NAV_COACH


def _open_chat(chat_id: int) -> None:
    st.session_state["chat_id"] = chat_id
    st.session_state["nav"] = NAV_COACH


def _delete_chat(chat_id: int) -> None:
    delete_chat_session(chat_id)
    if st.session_state.get("chat_id") == chat_id:
        st.session_state["chat_id"] = None


def _sidebar_chat_history() -> None:
    st.button("＋ New chat", key="new_chat", type="primary", width="stretch", on_click=_new_chat)
    sessions = list_chat_sessions()
    if not sessions:
        st.caption("Your chats will be saved here.")
        return
    st.caption("Recent chats")
    active = st.session_state.get("chat_id")
    for chat in sessions:
        col_title, col_del = st.columns([5, 1])
        col_title.button(
            chat["title"],
            key=f"chat_{chat['id']}",
            width="stretch",
            type="secondary" if chat["id"] != active else "primary",
            on_click=_open_chat,
            args=(chat["id"],),
        )
        col_del.button("🗑", key=f"del_{chat['id']}", help="Delete chat", on_click=_delete_chat, args=(chat["id"],))


def _sidebar_profile(profile: dict) -> None:
    with st.expander("⚙️ Profile and plan"):
        goal_label = next((k for k, v in GOALS.items() if v == profile["goal"]), "Build muscle")
        level_label = next((k for k, v in LEVELS.items() if v == profile["level"]), "Intermediate")
        current_eq = [e.strip() for e in (profile["equipment"] or "").split(",") if e.strip() in EQUIPMENT]
        current_inj = [i for i in INJURY_AREAS if i in (profile.get("injuries") or "").lower()]

        with st.form("profile_form"):
            goal = st.selectbox("Goal", list(GOALS), index=list(GOALS).index(goal_label))
            level = st.selectbox("Experience", list(LEVELS), index=list(LEVELS).index(level_label))
            days = st.slider("Training days per week", 3, 5, min(5, max(3, int(profile["days_per_week"]))))
            equipment = st.multiselect("Equipment", EQUIPMENT, default=current_eq or ["bodyweight"])
            injuries = st.multiselect("Avoid exercises that stress", INJURY_AREAS, default=current_inj)
            st.caption("Saving rebuilds this week's plan from scratch.")
            saved = st.form_submit_button("Save and rebuild plan", width="stretch")
        if saved:
            eq = equipment if "bodyweight" in equipment else ["bodyweight"] + equipment
            update_profile_and_rebuild(
                goal=GOALS[goal],
                level=LEVELS[level],
                days_per_week=days,
                equipment=",".join(eq),
                injuries=",".join(injuries) or None,
            )
            st.success("Plan rebuilt.")
            st.rerun()


def _sidebar_ai_status() -> None:
    with st.expander("🤖 AI coach connection"):
        st.caption("Uses the GEMINI_API_KEY from your .env file.")
        if st.button("Test connection", key="test_llm", width="stretch"):
            with st.spinner("Contacting Gemini…"):
                result = diagnose_llm()
            if result["ok"]:
                st.success(f"Connected · {result['model']} ({result['mode']} API)")
            else:
                st.error(result["detail"])


def main() -> None:
    """Initialise data, draw the sidebar, and route to the selected view."""
    init_db()
    inject_custom_css()
    profile = ensure_profile()
    ensure_week_plan()

    st.session_state.setdefault("nav", NAV_COACH)
    st.session_state.setdefault("chat_id", None)

    with st.sidebar:
        st.markdown("### 🏋️ DailyCoach")
        st.radio("Navigation", NAV_OPTIONS, key="nav", label_visibility="collapsed")
        st.divider()
        _sidebar_chat_history()
        st.divider()
        _sidebar_profile(profile)
        _sidebar_ai_status()
        st.caption(DISCLAIMER_TEXT)

    nav = st.session_state["nav"]
    if nav == NAV_COACH:
        render_chat()
    elif nav == NAV_TODAY:
        render_today()
    else:
        render_progress()

    if nav != NAV_COACH:
        render_medical_disclaimer_footer()


main()
