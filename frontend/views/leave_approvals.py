"""
frontend/pages/leave_approvals.py
HR interface for approving or rejecting employee leave requests.
"""
import streamlit as st
import pandas as pd
from utils.api_client import APIClient

def render_leave_approvals():
    st.markdown("<div class='dashboard-header'>Leave Approvals</div>", unsafe_allow_html=True)
    st.markdown("<div class='dashboard-subheader'>Review and manage employee leave applications.</div>", unsafe_allow_html=True)
    
    client = APIClient(st.session_state.token)
    
    # Fetch all leaves
    with st.spinner("Fetching leave requests..."):
        leaves = client.get("/leave/all")
    
    if not isinstance(leaves, list) or not leaves:
        st.info("No leave applications found.")
        return

    # Filter by status
    status_filter = st.selectbox("Filter Status", ["All", "Pending", "Approved", "Rejected"], index=1)
    
    filtered_leaves = leaves
    if status_filter != "All":
        filtered_leaves = [l for l in leaves if l["status"].lower() == status_filter.lower()]
    
    if not filtered_leaves:
        st.info(f"No {status_filter} leave applications.")
        return

    for leave in filtered_leaves:
        with st.container():
            st.markdown(f"""
            <div style='background: white; padding: 20px; border-radius: 12px; border-left: 5px solid {"#f6c23e" if leave["status"] == "pending" else "#1cc88a" if leave["status"] == "approved" else "#e74a3b"}; margin-bottom: 15px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1);'>
                <div style='display: flex; justify-content: space-between;'>
                    <strong style='font-size: 16px; color: #4e73df;'>Leave ID: #{leave['id']}</strong>
                    <span style='font-size: 12px; color: #858796;'>{leave['created_at'][:10]}</span>
                </div>
                <div style='margin-top: 10px; display: grid; grid-template-columns: 1fr 1fr; gap: 10px;'>
                    <div><strong>User ID:</strong> {leave['user_id']}</div>
                    <div><strong>Type:</strong> {leave['leave_type'].capitalize()}</div>
                    <div><strong>From:</strong> {leave['start_date']}</div>
                    <div><strong>To:</strong> {leave['end_date']}</div>
                </div>
                <div style='margin-top: 10px;'>
                    <strong>Reason:</strong> {leave['reason'] or 'No reason provided'}
                </div>
                <div style='margin-top: 5px;'>
                    <strong>Status:</strong> {leave['status'].capitalize()}
                </div>
            </div>
            """, unsafe_allow_html=True)
            
            if leave["status"] == "pending":
                col1, col2, col3 = st.columns([1, 1, 2])
                with col1:
                    if st.button("Approve", key=f"app_{leave['id']}", use_container_width=True):
                        res = client.put(f"/leave/{leave['id']}/decision", {"status": "approved", "hr_comment": "Approved via dashboard"})
                        if res:
                            st.success(f"Leave #{leave['id']} approved!")
                            st.rerun()
                with col2:
                    if st.button("Reject", key=f"rej_{leave['id']}", type="secondary", use_container_width=True):
                        res = client.put(f"/leave/{leave['id']}/decision", {"status": "rejected", "hr_comment": "Rejected via dashboard"})
                        if res:
                            st.warning(f"Leave #{leave['id']} rejected.")
                            st.rerun()
                st.markdown("<br>", unsafe_allow_html=True)
