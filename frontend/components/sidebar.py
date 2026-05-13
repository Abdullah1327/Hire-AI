"""
frontend/components/sidebar.py
Custom sidebar matching the dashboard design using streamlit-option-menu.
"""
import streamlit as st
from streamlit_option_menu import option_menu

def render_sidebar():
    with st.sidebar:
        # Logo section
        st.markdown("""
            <div style='display: flex; align-items: center; padding: 20px 0; margin-bottom: 20px;'>
                <div style='background-color: #4e73df; border-radius: 8px; padding: 8px; margin-right: 12px;'>
                    <span style='color: white; font-size: 20px;'>🤖</span>
                </div>
                <div>
                    <div style='font-size: 18px; font-weight: 700; color: #3a3b45;'>HireAI</div>
                    <div style='font-size: 11px; color: #858796;'>Recruitment Agent</div>
                </div>
            </div>
        """, unsafe_allow_html=True)
        
        user = st.session_state.user
        role = user.get("role", "employee") if user else "employee"
        
        # Menu Options based on role
        if role == "hr":
            options = ["Dashboard", "Leave Requests", "Candidates", "Interviews", "Complaints", "Policy Manager", "Offer Letters", "Settings"]
            icons = ["house", "calendar-check", "people", "calendar-event", "chat-left-text", "journal-text", "file-earmark-text", "gear"]
        else:
            options = ["Dashboard", "Apply Leave", "Attendance", "Settings"]
            icons = ["house", "calendar-check", "clock", "gear"]
            
        selection = option_menu(
            None, 
            options, 
            icons=icons, 
            menu_icon="cast", 
            default_index=0,
            styles={
                "container": {"padding": "0!important", "background-color": "transparent"},
                "icon": {"color": "#858796", "font-size": "16px"}, 
                "nav-link": {
                    "font-size": "14px", 
                    "text-align": "left", 
                    "margin": "0px", 
                    "padding": "12px 20px",
                    "color": "#858796",
                    "font-weight": "500",
                    "font-family": "Inter"
                },
                "nav-link-selected": {
                    "background-color": "#F8F9FC", 
                    "color": "#4e73df", 
                    "font-weight": "600",
                    "border-left": "4px solid #4e73df"
                },
            }
        )
        
        # User Info at bottom
        st.markdown("---")
        if user:
            st.markdown(f"""
                <div style='padding: 10px; display: flex; align-items: center;'>
                    <div style='width: 35px; height: 35px; background-color: #E3E6F0; border-radius: 50%; display: flex; align-items: center; justify-content: center; margin-right: 10px; font-weight: 700; color: #4e73df;'>
                        {user.get('name', 'U')[0]}
                    </div>
                    <div>
                        <div style='font-size: 13px; font-weight: 600; color: #3a3b45;'>{user.get('name', 'User')}</div>
                        <div style='font-size: 11px; color: #858796;'>{user.get('role', 'employee').upper()}</div>
                    </div>
                </div>
            """, unsafe_allow_html=True)
            
        return selection
