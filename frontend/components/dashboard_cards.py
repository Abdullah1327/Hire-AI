"""
frontend/components/dashboard_cards.py
Helper functions to render those sleek stat cards matching the design screenshot.
"""
import streamlit as st

def render_metric_card(label, value, trend=None, icon="📊", type="primary"):
    """
    Renders a custom HTML metric card matching the design look.
    """
    color_map = {
        "primary": "#4e73df",
        "success": "#1cc88a",
        "info": "#36b9cc",
        "warning": "#f6c23e"
    }
    color = color_map.get(type, "#4e73df")
    
    trend_html = ""
    if trend:
        trend_color = "#1cc88a" if "+" in trend else "#e74a3b"
        trend_html = f"<div style='font-size: 0.8rem; color: {trend_color}; font-weight: 600;'>{trend} this week</div>"

    st.markdown(f"""
        <div class="metric-card" style="border-left-color: {color}">
            <div style="display: flex; justify-content: space-between; align-items: center;">
                <div>
                    <div class="metric-label" style="color: {color}">{label}</div>
                    <div class="metric-value">{value}</div>
                    {trend_html}
                </div>
                <div style="font-size: 2rem; opacity: 0.15;">
                    {icon}
                </div>
            </div>
        </div>
    """, unsafe_allow_html=True)

def render_activity_item(title, subtitle, time, icon="📌"):
    st.markdown(f"""
        <div style='display: flex; align-items: center; padding: 12px 0; border-bottom: 1px solid #F8F9FC;'>
            <div style='width: 40px; height: 40px; background-color: #F8F9FC; border-radius: 50%; display: flex; align-items: center; justify-content: center; margin-right: 15px;'>
                {icon}
            </div>
            <div style='flex: 1;'>
                <div style='font-size: 14px; font-weight: 600; color: #3a3b45;'>{title}</div>
                <div style='font-size: 12px; color: #858796;'>{subtitle}</div>
            </div>
            <div style='font-size: 11px; color: #858796;'>{time}</div>
        </div>
    """, unsafe_allow_html=True)
