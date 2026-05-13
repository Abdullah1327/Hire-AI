"""
frontend/pages/dashboard.py
Renders the main dashboard layout for both HR and Employee.
Matches the visual layout of the provided design screenshot for HR.
"""
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from frontend.components.dashboard_cards import render_metric_card, render_activity_item
from utils.api_client import APIClient

def play_beep():
    """Plays a beep sound using HTML audio."""
    beep_html = """
    <audio autoplay>
        <source src="https://www.soundjay.com/buttons/sounds/beep-01a.mp3" type="audio/mpeg">
    </audio>
    """
    st.markdown(beep_html, unsafe_allow_html=True)

def render_top_notification_alert(client):
    """Renders top-level alert bars for all triggered/active reminders."""
    active_reminders = client.get("/reminder/active")

    if not isinstance(active_reminders, list) or not active_reminders:
        return  # Nothing to show

    for reminder in active_reminders:
        rid   = reminder.get("id", "")
        task  = reminder.get("task", "Unnamed Task")
        dl    = reminder.get("deadline", "")

        # Format deadline for display
        deadline_display = ""
        if dl:
            try:
                from datetime import datetime as _dt
                parsed = _dt.fromisoformat(str(dl))
                deadline_display = f" · Due {parsed.strftime('%I:%M %p')}"
            except Exception:
                deadline_display = ""

        # Sound — plays once per unique trigger event
        beep_key = f"beep_{rid}_{reminder.get('last_notified', '')}"
        if beep_key not in st.session_state:
            play_beep()
            st.session_state[beep_key] = True

        # Notification bar HTML
        st.markdown(f"""
            <div style="
                background: linear-gradient(90deg, #f6c23e 0%, #f4b619 100%);
                padding: 18px 24px;
                border-radius: 14px;
                margin-bottom: 14px;
                box-shadow: 0 4px 18px rgba(0,0,0,0.12);
                border-left: 8px solid #dfa100;
                color: #3a3b45;
                animation: pulse 2s infinite;
            ">
                <style>
                @keyframes pulse {{
                    0%   {{ box-shadow: 0 4px 18px rgba(0,0,0,0.12); }}
                    50%  {{ box-shadow: 0 4px 30px rgba(246,194,62,0.55); }}
                    100% {{ box-shadow: 0 4px 18px rgba(0,0,0,0.12); }}
                }}
                </style>
                <div style="display:flex; align-items:center; gap:14px;">
                    <span style="font-size:26px;">⏰</span>
                    <div>
                        <div style="font-weight:800; font-size:16px; letter-spacing:0.4px;">
                            REMINDER ALERT{deadline_display}
                        </div>
                        <div style="font-size:15px; margin-top:3px; opacity:0.9;">
                            📝 {task}
                        </div>
                    </div>
                </div>
            </div>
        """, unsafe_allow_html=True)

        c1, c2, _ = st.columns([1, 1, 3])
        with c1:
            if st.button("✅ Done", key=f"alert_done_{rid}", use_container_width=True):
                client.put(f"/reminder/{rid}/done")
                st.toast("✅ Reminder marked as done!")
                st.rerun()
        with c2:
            if st.button("⏳ Snooze (15 min)", key=f"alert_snooze_{rid}", use_container_width=True):
                client.put(f"/reminder/{rid}/snooze")
                st.toast("⏳ Snoozed for 15 minutes.")
                st.rerun()



def render_dashboard():
    user = st.session_state.user
    role = user.get("role", "employee")
    client = APIClient(st.session_state.token)
    
    # Top Level Alarm/Reminder Bar (HR Dashboard Only as per request)
    if role == "hr":
        # Check for alerts whenever the dashboard renders
        render_top_notification_alert(client)
    
    # Header Section
    st.markdown(f"<div class='dashboard-header'>Dashboard</div>", unsafe_allow_html=True)
    st.markdown(f"<div class='dashboard-subheader'>Welcome back, {user.get('name')}! Here's your {'recruitment' if role == 'hr' else 'daily'} overview.</div>", unsafe_allow_html=True)

    # ── HR DASHBOARD (EXACT MATCH TO DESIGN) ────────────────────────────────
    if role == "hr":
        # Row 1: Stat Cards
        c1, c2, c3, c4 = st.columns(4)
        with c1: render_metric_card("Total Candidates", "124", "+12%", "👥", "primary")
        with c2: render_metric_card("Shortlisted", "32", "+5%", "✅", "success")
        with c3: render_metric_card("Interviews", "8", "+2", "📅", "info")
        with c4: render_metric_card("Avg Match Score", "82%", "+3%", "📈", "warning")
        
        # Row 2: Charts
        col_main, col_side = st.columns([2, 1])
        
        with col_main:
            st.markdown("<div style='background: white; padding: 20px; border-radius: 12px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1);'>", unsafe_allow_html=True)
            st.markdown("<strong style='color: #4e73df;'>Resumes Received This Week</strong>", unsafe_allow_html=True)
            
            # Dummy data for the bar chart
            data = pd.DataFrame({
                "Day": ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"],
                "Count": [12, 18, 8, 24, 15, 6, 3]
            })
            fig = px.bar(data, x="Day", y="Count", color_discrete_sequence=["#4e73df"])
            fig.update_layout(
                plot_bgcolor="rgba(0,0,0,0)",
                paper_bgcolor="rgba(0,0,0,0)",
                height=300,
                margin=dict(l=20, r=20, t=20, b=20),
                xaxis_title=None, yaxis_title=None
            )
            st.plotly_chart(fig, use_container_width=True)
            st.markdown("</div>", unsafe_allow_html=True)
            
        with col_side:
            st.markdown("<div style='background: white; padding: 20px; border-radius: 12px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1);'>", unsafe_allow_html=True)
            st.markdown("<strong style='color: #4e73df;'>Candidate Status</strong>", unsafe_allow_html=True)
            
            # Donut chart
            status_data = pd.DataFrame({
                "Status": ["Shortlisted", "New", "Interviewed", "Rejected"],
                "Value": [30, 45, 15, 10]
            })
            fig_donut = px.pie(status_data, values="Value", names="Status", hole=0.7,
                               color_discrete_sequence=["#4e73df", "#1cc88a", "#36b9cc", "#e74a3b"])
            fig_donut.update_layout(
                showlegend=True, 
                height=300, 
                margin=dict(l=0, r=0, t=0, b=0),
                legend=dict(orientation="h", yanchor="bottom", y=-0.2, xanchor="center", x=0.5)
            )
            st.plotly_chart(fig_donut, use_container_width=True)
            st.markdown("</div>", unsafe_allow_html=True)
            
        # Row 3: Activity & Quick Chat
        col_act, col_chat = st.columns([2, 1])
        with col_act:
            st.markdown("<div style='background: white; padding: 20px; border-radius: 12px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1); min-height: 400px;'>", unsafe_allow_html=True)
            st.markdown("<div style='display: flex; justify-content: space-between; align-items: center; margin-bottom: 20px;'>"
                        "<strong style='color: #4e73df;'>Recent Activity</strong>"
                        "<a href='#' style='font-size: 12px; color: #4e73df; text-decoration: none;'>View all</a>"
                        "</div>", unsafe_allow_html=True)
            
            render_activity_item("New resume uploaded", "Sarah Chen — AI/ML Engineer", "2 min ago", "📄")
            render_activity_item("Interview scheduled", "James Wilson for Frontend Lead", "45 min ago", "📅")
            render_activity_item("Offer letter generated", "Emily Blunt — Senior Manager", "2 hours ago", "🖋️")
            render_activity_item("Leave request approved", "Mark Zuckerberg — Engineering", "Yesterday", "✅")
            st.markdown("</div>", unsafe_allow_html=True)

            st.markdown("</div>", unsafe_allow_html=True)
            
        with col_chat:
            st.info("💡 Use the floating AI Assistant on the bottom-right to interact with HireAI.")

    # ── EMPLOYEE DASHBOARD ───────────────────────────────────────────────
    else:
        c1, c2, c3, c4 = st.columns(4)
        with c1: render_metric_card("Leave Balance", "12 Days", "Annual", "🌴", "primary")
        with c2: render_metric_card("Attendance", "98%", "This Month", "⏱️", "success")
        with c3: render_metric_card("Pending Tasks", "3", "Action Required", "📝", "warning")
        with c4: render_metric_card("Notifications", "5 New", "Unread", "🔔", "info")
        
        col_left, col_right = st.columns([2, 1])
        with col_left:
            st.markdown("<div style='background: white; padding: 20px; border-radius: 12px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1); min-height: 400px;'>", unsafe_allow_html=True)
            st.markdown("<strong style='color: #4e73df;'>Your Recent Records</strong>", unsafe_allow_html=True)
            
            # Show attendance/leave teaser
            tab_a, tab_l = st.tabs(["Recent Attendance", "Leave History"])
            with tab_a:
                att = client.get("/attendance/my")
                if isinstance(att, list) and att:
                    st.table(pd.DataFrame(att[:5])[["date", "check_in", "status"]])
                else:
                    st.info("No attendance records found.")
            with tab_l:
                leaves = client.get("/leave/my")
                if isinstance(leaves, list) and leaves:
                    st.table(pd.DataFrame(leaves[:5])[["leave_type", "start_date", "status"]])
                else:
                    st.info("No leave records found.")
            st.markdown("</div>", unsafe_allow_html=True)
            