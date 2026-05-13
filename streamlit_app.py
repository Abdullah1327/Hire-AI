"""
streamlit_app.py
New entry point for the Streamlit application at the project root.
Fixes import issues and manages the login-first flow.
"""
import streamlit as st
import os
import sys
from dotenv import load_dotenv

# Ensure project root is in path
sys.path.append(os.path.abspath(os.path.dirname(__file__)))

load_dotenv()

# Set page config FIRST
st.set_page_config(
    page_title="HireAI | HR Automation",
    page_icon="🤖",
    layout="wide",
    initial_sidebar_state="expanded",
)

from frontend.styles import apply_styles
from frontend.components.floating_chat import render_floating_chat
from utils.api_client import APIClient

# Initialize session state for Auth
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
    
    # ── LOGIN FIRST LOGIC ──
    if not st.session_state.token:
        # User is not logged in: Show Auth page
        from frontend.views.auth import render_auth_page
        render_auth_page()
    else:
        # Show Floating Chat Assistant for logged-in users
        backend_url = os.getenv("BACKEND_URL", "http://127.0.1.0:8000")
        user_role   = st.session_state.user.get("role", "employee")
        render_floating_chat(
            token=st.session_state.token or "",
            backend_url=backend_url,
            initial_is_agent=(user_role == "hr")
        )

        # User is logged in: Show the Sidebar and Dashboard
        from frontend.components.sidebar import render_sidebar
        selection = render_sidebar()
        
        # Map selection to page rendering from frontend.views
        if selection == "Dashboard":
            from frontend.views.dashboard import render_dashboard
            render_dashboard()
        elif selection == "Candidates":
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
        elif selection == "Settings":
            st.header("⚙️ Settings")
            st.write(f"Logged in as: **{st.session_state.user.get('name')}** ({user_role.upper()})")
            if st.button("Logout", use_container_width=True):
                logout()

if __name__ == "__main__":
    main()
