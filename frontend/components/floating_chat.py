"""
frontend/components/floating_chat.py
Floating chat widget for HireAI.

Strategy: st.components.v1.html() renders a tiny invisible iframe.
The JS inside escapes the iframe sandbox and injects/updates the chat widget
directly into the parent Streamlit page.
"""
import streamlit.components.v1 as components


def render_floating_chat(
    token: str,
    backend_url: str = "http://localhost:5000",
    initial_is_agent: bool = False,
):
    """
    Injects a floating chat widget fixed to the bottom-right corner.
    If the widget already exists, it updates the session token and mode.
    """
    is_agent_js  = "true"  if initial_is_agent else "false"
    mode_text    = "AGENT MODE (ACTIONS)" if initial_is_agent else "CHATBOT MODE (Q&A)"
    mode_color   = "#e74a3b" if initial_is_agent else "#4e73df"
    mode_active  = "active" if initial_is_agent else ""
    welcome_msg  = (
        "Hi HR! 👋 I can automate your tasks — interview scheduling, reminders, and more."
        if initial_is_agent
        else "Hey! 👋 How can I help you today?"
    )

    html = f"""
<script>
(function() {{
  const doc = window.parent.document;
  let root = doc.getElementById('hireai-root');

  const newConfig = {{
    token: "{token}",
    backend_url: "{backend_url}",
    initial_is_agent: {is_agent_js},
    welcome_msg: `{welcome_msg}`,
    mode_text: "{mode_text}",
    mode_color: "{mode_color}",
    mode_active: "{mode_active}"
  }};

  // If already injected, update the configuration and current mode
  if (root) {{
    window.parent.__hireai_config = newConfig;
    
    // Update the mode toggle UI to match the current page's default
    const modeSwitch = doc.getElementById('hireai-mode-switch');
    const modeLabel  = doc.getElementById('hireai-mode-label');
    if (modeSwitch && modeLabel) {{
        const isCurrentlyActive = modeSwitch.classList.contains('active');
        if (isCurrentlyActive !== newConfig.initial_is_agent) {{
            modeSwitch.classList.toggle('active', newConfig.initial_is_agent);
            modeLabel.textContent = newConfig.mode_text;
            modeLabel.style.color = newConfig.mode_color;
            // Also update the local state in the existing script's closure? 
            // We can't easily, so we'll store it on the element.
            modeSwitch.__isAgent = newConfig.initial_is_agent;
        }}
    }}
    return;
  }}

  // ── First time injection ──
  window.parent.__hireai_config = newConfig;

  // ── Inject CSS into parent ──
  const style = doc.createElement('style');
  style.id = 'hireai-styles';
  style.textContent = `
    #hireai-toggle-btn {{
      position: fixed !important;
      bottom: 28px !important;
      right: 28px !important;
      width: 62px !important;
      height: 62px !important;
      border-radius: 50% !important;
      background: linear-gradient(135deg, #4e73df, #224add) !important;
      color: white !important;
      border: none !important;
      font-size: 28px !important;
      cursor: pointer !important;
      display: flex !important;
      align-items: center !important;
      justify-content: center !important;
      box-shadow: 0 8px 28px rgba(78,115,223,0.5) !important;
      z-index: 999999 !important;
      animation: hireai-pulse 2.5s infinite !important;
      transition: transform 0.2s !important;
    }}
    #hireai-toggle-btn:hover {{ transform: scale(1.1) !important; }}
    @keyframes hireai-pulse {{
      0%,100% {{ box-shadow: 0 8px 28px rgba(78,115,223,0.5); }}
      50%      {{ box-shadow: 0 8px 45px rgba(78,115,223,0.75); }}
    }}

    #hireai-chat-panel {{
      position: fixed !important;
      bottom: 105px !important;
      right: 28px !important;
      width: 400px !important;
      height: 530px !important;
      background: #fff !important;
      border-radius: 22px !important;
      box-shadow: 0 20px 70px rgba(0,0,0,0.18) !important;
      display: none;
      flex-direction: column !important;
      overflow: hidden !important;
      border: 1px solid #dce0f0 !important;
      z-index: 999998 !important;
      font-family: 'Inter', system-ui, sans-serif !important;
    }}
    #hireai-chat-panel.hireai-open {{ display: flex !important; animation: hireai-entrance 0.35s cubic-bezier(0.18,0.89,0.32,1.28); }}
    @keyframes hireai-entrance {{
      from {{ opacity:0; transform: translateY(30px) scale(0.92); }}
      to   {{ opacity:1; transform: translateY(0)   scale(1);    }}
    }}

    .hireai-header {{
      background: linear-gradient(135deg,#4e73df,#224add);
      padding: 16px 20px;
      color: white;
      display: flex;
      align-items: center;
      gap: 12px;
      flex-shrink: 0;
    }}
    .hireai-avatar {{
      width:38px; height:38px; border-radius:50%;
      border:2px solid rgba(255,255,255,0.5);
      display:flex; align-items:center; justify-content:center;
      font-size:20px; background:rgba(255,255,255,0.15);
    }}
    .hireai-htitle {{ font-weight:700; font-size:15px; flex:1; }}
    .hireai-hsub   {{ font-size:11px; opacity:0.75; }}
    #hireai-close-btn {{ cursor:pointer; font-size:24px; opacity:0.8; transition:opacity .2s; margin-left:auto; }}
    #hireai-close-btn:hover {{ opacity:1; }}

    .hireai-modebar {{
      padding:9px 18px;
      background:#f8f9fc;
      border-bottom:1px solid #eaecf4;
      display:flex; align-items:center; gap:10px;
      flex-shrink:0;
    }}
    .hireai-switch {{
      width:42px; height:24px;
      background:#cdd3df; border-radius:12px;
      position:relative; cursor:pointer; transition:background .25s;
      flex-shrink:0;
    }}
    .hireai-switch.active {{ background:#e74a3b; }}
    .hireai-knob {{
      width:18px; height:18px; background:white;
      border-radius:50%; position:absolute;
      top:3px; left:3px; transition:left .25s;
      box-shadow:0 1px 4px rgba(0,0,0,.2);
    }}
    .hireai-switch.active .hireai-knob {{ left:21px; }}
    #hireai-mode-label {{
      font-size:11px; font-weight:800; letter-spacing:.3px;
      color:{mode_color};
    }}

    #hireai-messages {{
      flex:1; overflow-y:auto; padding:16px;
      display:flex; flex-direction:column; gap:12px;
      background:#fafbfe; scroll-behavior:smooth;
    }}
    #hireai-messages::-webkit-scrollbar {{ width:4px; }}
    #hireai-messages::-webkit-scrollbar-thumb {{ background:#d0d5e8; border-radius:2px; }}

    .hireai-msg {{ display:flex; align-items:flex-end; gap:8px; }}
    .hireai-msg.user {{ flex-direction:row-reverse; }}
    .hireai-bubble {{
      max-width:82%; padding:11px 15px; border-radius:18px;
      font-size:13.5px; line-height:1.55; word-break:break-word;
      font-family:'Inter',system-ui,sans-serif;
    }}
    .hireai-msg.user .hireai-bubble {{
      background:linear-gradient(135deg,#4e73df,#224add);
      color:white; border-bottom-right-radius:4px;
    }}
    .hireai-msg.bot .hireai-bubble {{
      background:white; color:#3a3b45;
      border:1px solid #eaecf4; border-bottom-left-radius:4px;
      box-shadow:0 2px 8px rgba(0,0,0,.05);
    }}

    .hireai-typing .hireai-bubble {{
      display:flex; gap:5px; align-items:center; padding:14px 16px;
    }}
    .hireai-dot {{
      width:7px; height:7px; background:#b0b7d0; border-radius:50%;
      animation:hireai-bounce 1.2s infinite;
    }}
    .hireai-dot:nth-child(2) {{ animation-delay:.2s; }}
    .hireai-dot:nth-child(3) {{ animation-delay:.4s; }}
    @keyframes hireai-bounce {{
      0%,80%,100% {{ transform:translateY(0); }}
      40%          {{ transform:translateY(-7px); }}
    }}

    .hireai-inputarea {{
      padding:14px 16px; border-top:1px solid #eaecf4;
      display:flex; gap:10px; background:white; flex-shrink:0;
    }}
    #hireai-input {{
      flex:1; border:1.5px solid #eaecf4; border-radius:10px;
      padding:10px 14px; font-size:13.5px; outline:none;
      background:#f8f9fc; color:#3a3b45; transition:border-color .2s;
      font-family:inherit;
    }}
    #hireai-input:focus {{ border-color:#4e73df; background:white; }}
    #hireai-send-btn {{
      background:linear-gradient(135deg,#4e73df,#224add);
      color:white; border:none; border-radius:10px;
      padding:0 16px; font-size:16px; cursor:pointer;
      transition:opacity .2s, transform .1s; flex-shrink:0;
    }}
    #hireai-send-btn:hover {{ opacity:.88; }}
    #hireai-send-btn:active {{ transform:scale(.95); }}
  `;
  doc.head.appendChild(style);

  // ── Inject HTML into parent body ──
  const wrapper = doc.createElement('div');
  wrapper.id = 'hireai-root';
  wrapper.innerHTML = `
    <div id="hireai-chat-panel">
      <div class="hireai-header">
        <div class="hireai-avatar">🤖</div>
        <div>
          <div class="hireai-htitle">HireAI Assistant</div>
          <div class="hireai-hsub">Always here to help</div>
        </div>
        <span id="hireai-close-btn">×</span>
      </div>
      <div class="hireai-modebar">
        <div class="hireai-switch {mode_active}" id="hireai-mode-switch">
          <div class="hireai-knob"></div>
        </div>
        <span id="hireai-mode-label">{mode_text}</span>
      </div>
      <div id="hireai-messages">
        <div class="hireai-msg bot">
          <div class="hireai-bubble">{welcome_msg}</div>
        </div>
      </div>
      <div class="hireai-inputarea">
        <input type="text" id="hireai-input" placeholder="Ask me anything…" autocomplete="off">
        <button id="hireai-send-btn">➤</button>
      </div>
    </div>
    <button id="hireai-toggle-btn">🤖</button>
  `;
  doc.body.appendChild(wrapper);

  // ── Wire up logic ──
  const panel      = doc.getElementById('hireai-chat-panel');
  const toggleBtn  = doc.getElementById('hireai-toggle-btn');
  const closeBtn   = doc.getElementById('hireai-close-btn');
  const modeSwitch = doc.getElementById('hireai-mode-switch');
  const modeLabel  = doc.getElementById('hireai-mode-label');
  const input      = doc.getElementById('hireai-input');
  const sendBtn    = doc.getElementById('hireai-send-btn');
  const msgs       = doc.getElementById('hireai-messages');

  let isOpen  = false;
  modeSwitch.__isAgent = {is_agent_js};

  function togglePanel() {{
    isOpen = !isOpen;
    panel.classList.toggle('hireai-open', isOpen);
    toggleBtn.textContent = isOpen ? '✕' : '🤖';
    if (isOpen) setTimeout(() => input.focus(), 300);
  }}
  toggleBtn.addEventListener('click', togglePanel);
  closeBtn.addEventListener('click',  togglePanel);

  modeSwitch.addEventListener('click', () => {{
    modeSwitch.__isAgent = !modeSwitch.__isAgent;
    modeSwitch.classList.toggle('active', modeSwitch.__isAgent);
    modeLabel.textContent = modeSwitch.__isAgent ? 'AGENT MODE (ACTIONS)' : 'CHATBOT MODE (Q&A)';
    modeLabel.style.color = modeSwitch.__isAgent ? '#e74a3b' : '#4e73df';
  }});

  function addMessage(content, role) {{
    const wrap = doc.createElement('div');
    wrap.className = 'hireai-msg ' + role;
    const bubble = doc.createElement('div');
    bubble.className = 'hireai-bubble';
    bubble.innerHTML = String(content)
      .replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
      .replace(/\\n/g,'<br>');
    wrap.appendChild(bubble);
    msgs.appendChild(wrap);
    msgs.scrollTop = msgs.scrollHeight;
    return wrap;
  }}

  function addTyping() {{
    const wrap = doc.createElement('div');
    wrap.className = 'hireai-msg bot hireai-typing';
    wrap.innerHTML = '<div class="hireai-bubble"><div class="hireai-dot"></div><div class="hireai-dot"></div><div class="hireai-dot"></div></div>';
    msgs.appendChild(wrap);
    msgs.scrollTop = msgs.scrollHeight;
    return wrap;
  }}

  async function send() {{
    const text = input.value.trim();
    if (!text) return;
    input.value = '';
    addMessage(text, 'user');
    const typingEl = addTyping();

    // Always use the latest config from parent window
    const config = window.parent.__hireai_config || {{
      token: "{token}",
      backend_url: "{backend_url}"
    }};

    try {{
      const res = await fetch(config.backend_url + '/chat/', {{
        method: 'POST',
        headers: {{
          'Content-Type': 'application/json',
          'Authorization': 'Bearer ' + config.token
        }},
        body: JSON.stringify({{ message: text, mode: modeSwitch.__isAgent ? 'agent' : 'chatbot' }})
      }});
      typingEl.remove();
      if (!res.ok) {{ addMessage('Server error: ' + res.status, 'bot'); return; }}
      const data = await res.json();
      addMessage(data.reply || 'No response.', 'bot');
    }} catch(e) {{
      typingEl.remove();
      addMessage('Connection error: ' + e.message, 'bot');
    }}
  }}

  sendBtn.addEventListener('click', send);
  input.addEventListener('keydown', (e) => {{ if (e.key === 'Enter') send(); }});
}})();
</script>
"""
    components.html(html, height=1, scrolling=False)


def get_floating_chat_html(token: str, backend_url: str = "http://localhost:5000", initial_is_agent: bool = False) -> str:
    return ""
