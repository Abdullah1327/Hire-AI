"""
frontend/pages/complaints.py
HR-only page to view and manage all employee complaints submitted via the chatbot.
Displays: Ticket ID, Employee Name, Department, Category, Issue, Status, Date.
"""
import streamlit as st
import pandas as pd
from datetime import datetime
from utils.api_client import APIClient


_STATUS_COLORS = {
    "open":        ("#e74c3c", "🔴"),
    "in_progress": ("#f39c12", "🟡"),
    "resolved":    ("#27ae60", "🟢"),
}


def render_complaints():
    st.markdown(
        "<div class='dashboard-header'>Employee Complaints</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        "<div class='dashboard-subheader'>Review and manage complaints raised by employees via the HireAI chatbot.</div>",
        unsafe_allow_html=True,
    )

    client = APIClient(st.session_state.token)
    res    = client.get("/complaint/all")

    if isinstance(res, dict) and res.get("error"):
        st.error(f"Could not load complaints: {res.get('message')}")
        return

    if not res:
        st.info("✅ No complaints have been raised yet.")
        return

    df = pd.DataFrame(res)

    # ── Summary metrics ──────────────────────────────────────────────
    total      = len(df)
    open_cnt   = len(df[df["status"] == "open"])
    inprog_cnt = len(df[df["status"] == "in_progress"])
    resolved   = len(df[df["status"] == "resolved"])

    m1, m2, m3, m4 = st.columns(4)
    _metric_card(m1, "Total Complaints", total, "#4e73df")
    _metric_card(m2, "Open",             open_cnt,   "#e74c3c")
    _metric_card(m3, "In Progress",      inprog_cnt, "#f39c12")
    _metric_card(m4, "Resolved",         resolved,   "#27ae60")

    st.markdown("<br>", unsafe_allow_html=True)

    # ── Filter bar ───────────────────────────────────────────────────
    col_f1, col_f2 = st.columns([1, 3])
    with col_f1:
        status_filter = st.selectbox(
            "Filter by Status",
            ["All", "open", "in_progress", "resolved"],
        )

    if status_filter != "All":
        df = df[df["status"] == status_filter]

    if df.empty:
        st.info("No complaints match the selected filter.")
        return

    st.markdown("---")

    # ── Complaint cards ──────────────────────────────────────────────
    for _, row in df.iterrows():
        _render_complaint_card(row, client)
        st.markdown("<hr style='margin: 8px 0; border-color: #eaecf4;'>", unsafe_allow_html=True)


def _metric_card(col, label, value, color):
    col.markdown(
        f"""
        <div style='
            background: white;
            border-left: 4px solid {color};
            border-radius: 8px;
            padding: 16px 20px;
            box-shadow: 0 0.15rem 1.75rem 0 rgba(58,59,69,0.1);
            margin-bottom: 8px;
        '>
            <div style='font-size:11px; font-weight:700; text-transform:uppercase;
                        letter-spacing:0.8px; color:{color};'>{label}</div>
            <div style='font-size:28px; font-weight:700; color:#3a3b45;
                        margin-top:4px;'>{value}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _render_complaint_card(row, client: APIClient):
    status      = row.get("status", "open")
    color, icon = _STATUS_COLORS.get(status, ("#858796", "⚪"))
    ticket      = row.get("ticket_id", "N/A")
    emp_name    = row.get("employee_name") or "Unknown Employee"
    dept        = row.get("department")   or "N/A"
    category    = (row.get("category") or "other").title()
    title       = row.get("title", "No title")
    description = row.get("description", "")
    created_str = str(row.get("created_at", ""))[:10]
    cid         = row.get("id")

    with st.container():
        col_info, col_action = st.columns([3, 1])

        with col_info:
            st.markdown(
                f"""
                <div style='padding: 16px 20px; background: white;
                            border-radius: 12px; border: 1px solid #eaecf4;
                            box-shadow: 0 0.1rem 0.8rem rgba(58,59,69,0.08);'>
                    <div style='display:flex; align-items:center; gap:12px; flex-wrap:wrap;'>
                        <span style='background:{color}22; color:{color};
                                     border-radius:20px; padding:3px 12px;
                                     font-size:12px; font-weight:700;'>
                            {icon} {status.replace("_"," ").upper()}
                        </span>
                        <span style='font-family:monospace; background:#f0f3ff;
                                     color:#4e73df; padding:3px 10px; border-radius:6px;
                                     font-size:12px; font-weight:700;'>
                            🎫 {ticket}
                        </span>
                        <span style='font-size:12px; color:#858796;'>📅 {created_str}</span>
                    </div>
                    <div style='margin-top: 10px;'>
                        <span style='font-size:16px; font-weight:700; color:#3a3b45;'>{title}</span>
                    </div>
                    <div style='margin-top:6px; display:flex; gap:20px; flex-wrap:wrap;'>
                        <span style='font-size:13px; color:#555;'>
                            👤 <strong>Employee:</strong> {emp_name}
                        </span>
                        <span style='font-size:13px; color:#555;'>
                            🏢 <strong>Department:</strong> {dept}
                        </span>
                        <span style='font-size:13px; color:#555;'>
                            🏷️ <strong>Category:</strong> {category}
                        </span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

            with st.expander("📄 View Full Issue Description"):
                st.markdown(
                    f"""
                    <div style='padding:12px; background:#f8f9fc; border-radius:8px;
                                border-left:3px solid #4e73df; font-size:14px;
                                color:#3a3b45; line-height:1.7;'>
                        {description or "No description provided."}
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

        with col_action:
            st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
            st.markdown("**Update Status**")
            status_options = ["open", "in_progress", "resolved"]
            current_idx    = status_options.index(status) if status in status_options else 0
            new_status = st.selectbox(
                "Status",
                status_options,
                index=current_idx,
                key=f"status_sel_{cid}",
                label_visibility="collapsed",
            )
            if st.button("✅ Update", key=f"upd_btn_{cid}"):
                upd = client.put(f"/complaint/{cid}/status", params={"status": new_status})
                if isinstance(upd, dict) and upd.get("error"):
                    st.error(upd.get("message"))
                else:
                    st.success("Status updated!")
                    st.rerun()
