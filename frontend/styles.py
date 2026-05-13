"""
frontend/styles.py
Custom CSS to match the dashboard design:
- Clean white sidebar
- Light grey-blue background
- #4E73DF Primary Blue
- Glassmorphism effects
- Modern typography
"""
import streamlit as st

def apply_styles():
    st.markdown(f"""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;500;600;700&display=swap');

        /* Main app background */
        .stApp {{
            background-color: #F8F9FC;
            font-family: 'Inter', sans-serif;
        }}

        /* Sidebar Styling */
        [data-testid="stSidebar"] {{
            background-color: #FFFFFF;
            border-right: 1px solid #E3E6F0;
        }}
        
        /* Sidebar active item */
        .st-emotion-cache-16idsys p {{
            font-weight: 500;
        }}

        /* Custom Card */
        .metric-card {{
            background: white;
            border-radius: 12px;
            padding: 24px;
            box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1);
            border-left: 0.25rem solid #4e73df;
            margin-bottom: 20px;
        }}
        
        .metric-card.success {{ border-left-color: #1cc88a; }}
        .metric-card.info {{ border-left-color: #36b9cc; }}
        .metric-card.warning {{ border-left-color: #f6c23e; }}

        .metric-label {{
            font-size: 0.7rem;
            font-weight: 700;
            color: #4e73df;
            text-transform: uppercase;
            margin-bottom: 5px;
        }}
        
        .metric-value {{
            font-size: 1.25rem;
            font-weight: 700;
            color: #5a5c69;
        }}

        /* Chat styles */
        .chat-container {{
            border-radius: 15px;
            padding: 15px;
            margin-bottom: 15px;
            max-width: 80%;
        }}
        
        .user-chat {{
            background-color: #4e73df;
            color: white;
            margin-left: auto;
            border-bottom-right-radius: 2px;
        }}
        
        .bot-chat {{
            background-color: white;
            color: #5a5c69;
            margin-right: auto;
            border-bottom-left-radius: 2px;
            border: 1px solid #E3E6F0;
        }}

        /* Header */
        .dashboard-header {{
            font-size: 1.8rem;
            font-weight: 700;
            color: #3a3b45;
            margin-bottom: 0.5rem;
        }}
        
        .dashboard-subheader {{
            font-size: 1rem;
            color: #858796;
            margin-bottom: 2rem;
        }}

        /* Button styling */
        .stButton>button {{
            background-color: #4e73df;
            color: white;
            border-radius: 8px;
            border: None;
            padding: 10px 24px;
            font-weight: 600;
            transition: 0.3s;
        }}
        
        .stButton>button:hover {{
            background-color: #2e59d9;
            box-shadow: 0 0.5rem 1rem 0 rgba(0, 0, 0, 0.1);
        }}

        /* Navigation */
        .nav-link {{
            display: flex;
            align-items: center;
            padding: 12px 20px;
            border-radius: 10px;
            color: #858796;
            text-decoration: none;
            font-weight: 500;
            margin-bottom: 5px;
        }}
        
        /* --- MODERN CHAT UI (TIDIO STYLE) --- */
        .chat-header-modern {{
            background: linear-gradient(135deg, #4e73df 0%, #224add 100%);
            padding: 20px;
            color: white;
            border-bottom-left-radius: 0;
            border-bottom-right-radius: 0;
            position: relative;
        }}
        
        .chat-header-grid {{
            display: grid;
            grid-template-columns: 50px 1fr 40px;
            align-items: center;
        }}
        
        .chat-avatar-group {{
            display: flex;
            position: relative;
            width: 45px;
            height: 45px;
        }}
        
        .chat-avatar-group img {{
            width: 25px;
            height: 25px;
            border-radius: 50%;
            border: 2px solid white;
            position: absolute;
        }}
        
        .chat-status {{
            font-size: 0.8rem;
            opacity: 0.9;
            margin-top: 4px;
        }}
        
        /* Message Area */
        .chat-scroll-area {{
            padding: 15px;
            background: #f8f9fc;
            min-height: 350px;
            max-height: 500px;
            overflow-y: auto;
        }}
        
        .message-row {{
            margin-bottom: 20px;
            display: flex;
            flex-direction: column;
        }}
        
        .message-bubble {{
            max-width: 85%;
            padding: 12px 18px;
            border-radius: 20px;
            font-size: 0.95rem;
            line-height: 1.4;
            position: relative;
        }}
        
        .message-user {{
            align-self: flex-end;
            background: linear-gradient(135deg, #4e73df 0%, #224add 100%);
            color: white;
            border-bottom-right-radius: 4px;
        }}
        
        .message-assistant {{
            align-self: flex-start;
            background: white;
            color: #4e73df;
            border: 1px solid #e3e6f0;
            border-bottom-left-radius: 4px;
            box-shadow: 0 2px 5px rgba(0,0,0,0.05);
        }}
        
        .thinking-indicator {{
            align-self: flex-start;
            padding: 10px 15px;
            background: white;
            border: 1px solid #e3e6f0;
            border-radius: 20px;
            color: #4e73df;
            font-size: 0.85rem;
            display: flex;
            align-items: center;
            gap: 8px;
            margin-top: 10px;
        }}
        
        @keyframes blink {{
            0% {{ opacity: .2; }}
            20% {{ opacity: 1; }}
            100% {{ opacity: .2; }}
        }}
        
        .thinking-indicator span {{
            animation-name: blink;
            animation-duration: 1.4s;
            animation-iteration-count: infinite;
            animation-fill-mode: both;
        }}
        
        .thinking-indicator span:nth-child(2) {{ animation-delay: .2s; }}
        .thinking-indicator span:nth-child(3) {{ animation-delay: .4s; }}

        /* Input Area */
        .chat-input-modern {{
            padding: 20px;
            background: white;
            border-top: 1px solid #e3e6f0;
            display: flex;
            gap: 10px;
            align-items: center;
        }}

        /* Attendance Swipe Component */
        .swipe-container {{
            position: relative;
            width: 100%;
            height: 60px;
            background: #f1f3f9;
            border-radius: 30px;
            display: flex;
            align-items: center;
            justify-content: center;
            overflow: hidden;
            border: 1px solid #e3e6f0;
            margin-top: 15px;
        }}

        .swipe-text {{
            color: #858796;
            font-size: 0.9rem;
            font-weight: 600;
            z-index: 1;
            pointer-events: none;
            user-select: none;
            text-align: center;
        }}

        .status-badge {{
            display: inline-block;
            padding: 5px 12px;
            border-radius: 20px;
            font-size: 0.75rem;
            font-weight: 700;
            text-transform: uppercase;
        }}
        .status-badge.present {{ background: #e1f7ef; color: #1cc88a; }}
        .status-badge.absent {{ background: #fdeaea; color: #e74a3b; }}
        .status-badge.half-day {{ background: #fff4e0; color: #f6c23e; }}

        /* --- Floating Chat Component Frame --- */
        /* Target the Streamlit element container that holds the chatbot iframe */
        div.element-container:has(iframe[title="streamlit_components.v1.components.html"]),
        div.element-container:has(iframe[height="650"]) {{
            position: fixed !important;
            bottom: 0px !important;
            right: 0px !important;
            z-index: 999999 !important;
            width: 0px !important;
            height: 0px !important;
            overflow: visible !important;
        }}

        iframe[height="650"], iframe[title="streamlit_components.v1.components.html"] {{
            position: fixed !important;
            bottom: 0px !important;
            right: 0px !important;
            z-index: 999999 !important;
            border: none !important;
        }}
    </style>
    """, unsafe_allow_html=True)
