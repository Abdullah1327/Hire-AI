"""
frontend/app.py
Main entry point for the Streamlit application.
Handles routing, session state, and layout.
"""
import streamlit as st
import os
import sys
from dotenv import load_dotenv

# Ensure project root is in path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

load_dotenv()

# Set page config FIRST
st.set_page_config(
    page_title="HireAI | HR Automation",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

from frontend.styles import apply_styles
from frontend.components.floating_chat import get_floating_chat_html
from utils.api_client import APIClient

# Initialize session state
if "token" not in st.session_state:
    st.session_state.token = None
if "user" not in st.session_state:
    st.session_state.user = None
if "page" not in st.session_state:
    st.session_state.page = "Dashboard"

def logout():
    st.session_state.token = None
    st.session_state.user = None
    st.rerun()

def main():
    apply_styles()

    # Simple Auth Routing
    if not st.session_state.token:
        show_login()
    else:
        # Show Dashboard (with routing)
        show_dashboard()

def show_login():
    from frontend.views.auth import render_auth_page
    render_auth_page()

def show_dashboard():
    from frontend.components.sidebar import render_sidebar

    # Render Sidebar and get selection
    selection = render_sidebar()

    # ── Page Routing ──────────────────────────────────────────────────────────
    if selection == "Dashboard":
        from frontend.views.dashboard import render_dashboard
        render_dashboard()

    elif selection in ("Upload Resumes", "Candidates"):
        from frontend.views.cv_management import render_cv_management
        render_cv_management()

    elif selection == "Interviews":
        from frontend.views.interviews import render_interviews
        render_interviews()

    elif selection == "Complaints":
        from frontend.views.complaints import render_complaints
        render_complaints()

    elif selection == "Leave Requests":
        from frontend.views.leave_approvals import render_leave_approvals
        render_leave_approvals()

    elif selection == "Policy Manager":
        from frontend.views.policy_management import render_policy_management
        render_policy_management()

    elif selection == "Offer Letters":
        from frontend.views.offer_letters import render_offer_letters
        render_offer_letters()

    elif selection == "Apply Leave":
        from frontend.views.employee import render_apply_leave
        render_apply_leave()

    elif selection == "Attendance":
        from frontend.views.employee import render_attendance
        render_attendance()

    if selection == "Settings":
        st.header("⚙️ Settings")
        st.write("Profile and configuration settings.")
        user = st.session_state.user or {}
        st.info(f"Logged in as **{user.get('name', 'User')}** ({user.get('role', '').upper()})")
        if st.button("🚪 Logout", use_container_width=True):
            logout()

    # ── Final Floating Chat Injection ─────────────────────────────────────────
    # Official components.html is the only way to ensure JS execution in modern Streamlit.
    import streamlit.components.v1 as components
    backend_url = os.getenv("BACKEND_URL", "http://127.0.0.1:5000")
    user        = st.session_state.user or {}
    is_hr       = user.get("role", "") == "hr"
    
    chat_html = get_floating_chat_html(
        st.session_state.token,
        backend_url=backend_url,
        initial_is_agent=is_hr,
    )
    # We set a large height/width to contain the chat panel. 
    # CSS in styles.py will position this iframe fixed in the corner.
    components.html(chat_html, height=650, width=450)

if __name__ == "__main__":
    main()
