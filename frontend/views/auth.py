"""
frontend/pages/auth.py
Auth page rendering Login and Signup forms.
"""
import streamlit as st
from utils.api_client import APIClient

def render_auth_page():
    # Use columns to center the auth card
    _, col, _ = st.columns([1, 1, 1])
    
    with col:
        st.markdown("""
            <div style='text-align: center; margin-bottom: 30px;'>
                <div style='background-color: #4e73df; width: 60px; height: 60px; border-radius: 15px; display: inline-flex; align-items: center; justify-content: center; margin-bottom: 15px;'>
                    <span style='color: white; font-size: 30px;'>🤖</span>
                </div>
                <h1 style='color: #3a3b45; font-size: 24px; font-weight: 700;'>Welcome to HireAI</h1>
                <p style='color: #858796;'>Please login or sign up to continue</p>
            </div>
        """, unsafe_allow_html=True)
        
        tab1, tab2 = st.tabs(["Login", "Sign Up"])
        
        client = APIClient()
        
        with tab1:
            with st.form("login_form"):
                email = st.text_input("Email Address")
                password = st.text_input("Password", type="password")
                submit = st.form_submit_button("Login")
                
                if submit:
                    if not email or not password:
                        st.error("Please fill in all fields")
                    else:
                        res = client.post("/auth/login", {"email": email, "password": password})
                        if "error" in res:
                            st.error(res["message"])
                        else:
                            st.session_state.token = res["access_token"]
                            st.session_state.user = {
                                "id": res["user_id"],
                                "name": res["name"],
                                "role": res["role"]
                            }
                            st.success("Login successful!")
                            st.rerun()
                            
        with tab2:
            with st.form("signup_form"):
                new_name = st.text_input("Full Name")
                new_email = st.text_input("Email Address")
                new_pass = st.text_input("Password", type="password")
                new_role = st.selectbox("I am an...", ["employee", "hr"])
                new_dept = st.text_input("Department (Optional)")
                
                signup_submit = st.form_submit_button("Create Account")
                
                if signup_submit:
                    if not new_name or not new_email or not new_pass:
                        st.error("Please fill in all required fields")
                    else:
                        signup_payload = {
                            "name": new_name,
                            "email": new_email,
                            "password": new_pass,
                            "role": new_role,
                            "department": new_dept
                        }
                        res = client.post("/auth/signup", signup_payload)
                        if "error" in res:
                            st.error(res["message"])
                        else:
                            st.session_state.token = res["access_token"]
                            st.session_state.user = {
                                "id": res["user_id"],
                                "name": res["name"],
                                "role": res["role"],
                                "employee_id": res.get("employee_id"),
                            }
                            emp_id = res.get("employee_id", "N/A")
                            st.success(f"Account created! Your Employee ID is: **{emp_id}**")
                            st.rerun()
