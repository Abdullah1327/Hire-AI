"""
frontend/components/chat_interface.py
Unified chat component for both HR and Employee.
Features a TOGGLE between 'Chatbot' (Q&A) and 'Agent' (Actions) modes.
"""
import streamlit as st
from utils.api_client import APIClient

def render_mini_chat():
    """
    Renders a premium, floating chatbot interface matching the 'Tidio' design.
    """
    # Initialize chat history
    if "messages" not in st.session_state:
        st.session_state.messages = [
            {"role": "assistant", "content": "Hi! How can I help you today?"}
        ]
    if "is_thinking" not in st.session_state:
        st.session_state.is_thinking = False

    # ── HEADER (Tidio Style) ──────────────────────────────────────────
    st.markdown(f"""
        <div class="chat-header-modern">
            <div class="chat-header-grid">
                <div class="chat-avatar-group">
                    <img src="https://ui-avatars.com/api/?name=AI&background=fff&color=4e73df" style="top:0; left:0; z-index:3;">
                    <img src="https://ui-avatars.com/api/?name=HR&background=fff&color=224add" style="top:10px; left:12px; z-index:2;">
                </div>
                <div>
                    <div style="font-weight: 600; font-size: 1.1rem;">HireAI</div>
                    <div class="chat-status">● We're online</div>
                </div>
                <div style="text-align: right; cursor: pointer;">⋮</div>
            </div>
        </div>
    """, unsafe_allow_html=True)

    # ── TOGGLE & MODE (Embedded) ──────────────────────────────────────
    col_t1, col_t2 = st.columns([1, 4])
    with col_t1:
        mode = st.toggle("Agent Mode", value=False, key="agent_mode_toggle", label_visibility="collapsed")
    with col_t2:
        st.markdown(f"<div style='font-size: 0.8rem; color: #858796; margin-top: 5px;'>Mode: <b>{'Agent' if mode else 'Chatbot'}</b></div>", unsafe_allow_html=True)
    
    # ── MESSAGE AREA (Custom HTML) ─────────────────────────────────────
    st.markdown('<div class="chat-scroll-area">', unsafe_allow_html=True)
    for msg in st.session_state.messages:
        bubble_class = "message-user" if msg["role"] == "user" else "message-assistant"
        st.markdown(f"""
            <div class="message-row">
                <div class="message-bubble {bubble_class}">
                    {msg["content"]}
                </div>
            </div>
        """, unsafe_allow_html=True)
    
    if st.session_state.is_thinking:
        st.markdown("""
            <div class="thinking-indicator">
                HireAI is thinking <span>●</span><span>●</span><span>●</span>
            </div>
        """, unsafe_allow_html=True)
    st.markdown('</div>', unsafe_allow_html=True)

    # ── INPUT AREA ────────────────────────────────────────────────────
    with st.form("chat_form", clear_on_submit=True):
        col_in, col_btn = st.columns([5, 1])
        with col_in:
            user_input = st.text_input("Type in a message...", label_visibility="collapsed", placeholder="Type in a message...")
        with col_btn:
            submit = st.form_submit_button("➔")

    if submit and user_input:
        # Add user message
        st.session_state.messages.append({"role": "user", "content": user_input})
        st.session_state.is_thinking = True
        st.rerun()

    # Handle AI Response (triggered by rerun)
    if st.session_state.is_thinking:
        from utils.api_client import APIClient
        client = APIClient(st.session_state.token)
        
        mode_val = "agent" if st.session_state.agent_mode_toggle else "chatbot"
        
        # Call Backend
        res = client.post("/chat/", {
            "message": st.session_state.messages[-1]["content"],
            "mode": mode_val
        })
        
        if "error" in res:
            reply = f"❌ Error: {res['message']}"
        else:
            reply = res.get("reply", "No response from AI.")
        
        st.session_state.messages.append({"role": "assistant", "content": reply})
        st.session_state.is_thinking = False
        st.rerun()
