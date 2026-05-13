"""
frontend/pages/employee.py
Employee pages for marking attendance and applying for leave.
"""
import streamlit as st
import pandas as pd
from datetime import date
from utils.api_client import APIClient

def render_apply_leave():
    st.markdown("<div class='dashboard-header'>Apply for Leave</div>", unsafe_allow_html=True)
    
    client = APIClient(st.session_state.token)
    
    col1, col2 = st.columns([1, 1.5])
    
    with col1:
        st.markdown("<div style='background: white; padding: 25px; border-radius: 12px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1);'>", unsafe_allow_html=True)
        with st.form("leave_form"):
            l_type = st.selectbox("Leave Type", ["Casual", "Sick", "Annual", "Maternity", "Paternity"])
            start = st.date_input("Start Date", min_value=date.today())
            end = st.date_input("End Date", min_value=date.today())
            reason = st.text_area("Reason for leave")
            
            submit = st.form_submit_button("Submit Application")
            if submit:
                if start > end:
                    st.error("End date cannot be before start date.")
                else:
                    res = client.post("/leave/apply", {
                        "leave_type": l_type,
                        "start_date": str(start),
                        "end_date": str(end),
                        "reason": reason
                    })
                    if "error" in res:
                        st.error(res["message"])
                    else:
                        st.success("Leave application submitted successfully!")
        st.markdown("</div>", unsafe_allow_html=True)

    with col2:
        st.markdown("<div style='background: white; padding: 25px; border-radius: 12px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1);'>", unsafe_allow_html=True)
        st.markdown("<strong>Recent Leave Requests</strong>", unsafe_allow_html=True)
        res = client.get("/leave/my")
        if res and not isinstance(res, dict):
            df = pd.DataFrame(res)
            st.dataframe(df[["leave_type", "start_date", "end_date", "status"]], use_container_width=True)
        else:
            st.info("No leave requests found.")
        st.markdown("</div>", unsafe_allow_html=True)

def render_attendance():
    st.markdown("<div class='dashboard-header'>Attendance Tracking</div>", unsafe_allow_html=True)
    
    client = APIClient(st.session_state.token)
    
    # Fetch today's record to determine state
    today_record = client.get("/attendance/today")
    is_checked_in = False
    is_checked_out = False
    
    if today_record and not "error" in today_record:
        is_checked_in = True
        if today_record.get("check_out"):
            is_checked_out = True

    c1, c2 = st.columns([1, 1.5])
    
    with c1:
        st.markdown("<div class='metric-card'>", unsafe_allow_html=True)
        st.write(f"Current Date: **{date.today()}**")
        
        if not is_checked_in:
            st.markdown("""
                <div class='swipe-container'>
                    <div class='swipe-text'>SWIPE TO CHECK IN</div>
                </div>
            """, unsafe_allow_html=True)
            if st.button("Check In Now", use_container_width=True, type="primary"):
                res = client.post("/attendance/mark", {})
                if "error" in res:
                    st.error(res["message"])
                else:
                    st.success("Checked in successfully!")
                    st.rerun()
        
        elif is_checked_in and not is_checked_out:
            st.info(f"Checked in at: **{today_record.get('check_in')}**")
            st.markdown("""
                <div class='swipe-container' style='background: #fff4e0;'>
                    <div class='swipe-text' style='color: #f6c23e;'>SWIPE TO CHECK OUT</div>
                </div>
            """, unsafe_allow_html=True)
            if st.button("Check Out Now", use_container_width=True):
                res = client.post("/attendance/mark", {})
                if "error" in res:
                    st.error(res["message"])
                else:
                    st.success("Checked out successfully!")
                    st.rerun()
        
        else:
            st.success("Attendance completed for today!")
            st.write(f"In: **{today_record.get('check_in')}** | Out: **{today_record.get('check_out')}**")
            st.markdown("<div class='status-badge present'>Completed</div>", unsafe_allow_html=True)
                
        st.markdown("</div>", unsafe_allow_html=True)
        
    with c2:
        st.markdown("<div class='metric-card'>", unsafe_allow_html=True)
        st.markdown("<strong>Attendance History</strong>", unsafe_allow_html=True)
        res = client.get("/attendance/my")
        if res and not isinstance(res, dict):
            df = pd.DataFrame(res)
            # Ensure columns exist before displaying
            cols = ["date", "check_in", "check_out", "status"]
            existing_cols = [c for c in cols if c in df.columns]
            st.dataframe(df[existing_cols], use_container_width=True)
        else:
            st.info("No attendance records found.")
        st.markdown("</div>", unsafe_allow_html=True)
