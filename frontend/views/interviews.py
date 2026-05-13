"""
frontend/pages/interviews.py
HR page for scheduling and tracking interviews.
"""
import streamlit as st
import pandas as pd
from utils.api_client import APIClient

def render_interviews():
    st.markdown("<div class='dashboard-header'>Interview Management</div>", unsafe_allow_html=True)
    
    client = APIClient(st.session_state.token)
    
    tab_list, tab_sched = st.tabs(["Upcoming Interviews", "Schedule New"])
    
    with tab_list:
        res = client.get("/interview/all")
        if res and not isinstance(res, dict):
            df = pd.DataFrame(res)
            st.dataframe(df[["candidate_name", "job_role", "scheduled_at", "status", "interviewer"]], use_container_width=True)
        else:
            st.info("No interviews scheduled yet.")
            
    with tab_sched:
        st.markdown("<div style='background: white; padding: 25px; border-radius: 12px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1);'>", unsafe_allow_html=True)
        with st.form("interview_form"):
            c_name = st.text_input("Candidate Name")
            c_email = st.text_input("Candidate Email")
            role = st.text_input("Job Role")
            dt = st.text_input("DateTime", value="2025-02-15 10:00")
            interviewer = st.text_input("Interviewer", value=st.session_state.user.get("name"))
            notes = st.text_area("Initial Notes")
            
            if st.form_submit_button("Schedule Interview"):
                res = client.post("/interview/schedule", {
                    "candidate_name": c_name,
                    "candidate_email": c_email,
                    "job_role": role,
                    "scheduled_at": dt,
                    "interviewer": interviewer,
                    "notes": notes
                })
                if "error" in res:
                    st.error(res["message"])
                else:
                    st.success("Interview scheduled and candidate notified!")
                    st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)
