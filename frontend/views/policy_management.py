"""
frontend/pages/policy_management.py
HR interface for managing company policies and FAQs.
"""
import streamlit as st
import pandas as pd
from utils.api_client import APIClient

def render_policy_management():
    st.markdown("<div class='dashboard-header'>Policy Manager</div>", unsafe_allow_html=True)
    st.markdown("<div class='dashboard-subheader'>Add or remove policies to update the AI's knowledge base.</div>", unsafe_allow_html=True)
    
    client = APIClient(st.session_state.token)
    
    # Policy Addition Form
    with st.expander("➕ Add New Policy", expanded=False):
        with st.form("new_policy_form"):
            title = st.text_input("Policy Title")
            category = st.selectbox("Category", ["Standard", "Benefit", "Legal", "General", "FAQ"])
            content = st.text_area("Content", height=200)
            submitted = st.form_submit_button("Create & Ingest")
            
            if submitted:
                if not title or not content:
                    st.error("Title and Content are required.")
                else:
                    res = client.post("/policy/", {"title": title, "content": content, "category": category})
                    if res:
                        st.success(f"Policy '{title}' created and ingested into RAG.")
                        st.rerun()

    # List Policies
    st.markdown("### Existing Policies")
    with st.spinner("Loading policies..."):
        policies = client.get("/policy/")
    
    if not isinstance(policies, list) or not policies:
        st.info("No policies found.")
        return

    for p in policies:
        with st.container():
            st.markdown(f"""
            <div style='background: white; padding: 20px; border-radius: 12px; margin-bottom: 15px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1);'>
                <div style='display: flex; justify-content: space-between; align-items: start;'>
                    <div>
                        <strong style='font-size: 16px; color: #4e73df;'>{p['title']}</strong><br>
                        <span style='font-size: 11px; color: #858796;'>Category: {p.get('category', 'N/A')} | Published: {p['created_at'][:10]}</span>
                    </div>
                </div>
                <div style='margin-top: 10px; font-size: 14px; color: #5a5c69; line-height: 1.6;'>
                    {p['content'][:300] + "..." if len(p['content']) > 300 else p['content']}
                </div>
            </div>
            """, unsafe_allow_html=True)
            
            # Simple delete button for each policy
            if st.button("Delete", key=f"del_{p['id']}", type="secondary"):
                if client.delete(f"/policy/{p['id']}"):
                    st.warning(f"Policy '{p['title']}' deleted.")
                    st.rerun()
            st.markdown("<br>", unsafe_allow_html=True)
