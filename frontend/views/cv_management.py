"""
frontend/pages/cv_management.py
HR page for uploading CVs (up to 50 PDFs), ranking them vs JD, and viewing candidates.
"""
import streamlit as st
import pandas as pd
from utils.api_client import APIClient

def render_cv_management():
    st.markdown("<div class='dashboard-header'>CV & Candidate Management</div>", unsafe_allow_html=True)
    st.markdown("<div class='dashboard-subheader'>Process batches of CV candidates and track their ranking.</div>", unsafe_allow_html=True)
    
    client = APIClient(st.session_state.token)
    
    res = client.get("/cv/all")
    if isinstance(res, dict) and "error" in res:
        st.error(res["message"])
        res = []
        
    df = pd.DataFrame(res) if res else pd.DataFrame()
    
    tab_upload, tab_database = st.tabs(["📤 Upload & Rank", "👥 Candidate Database"])
    
    with tab_upload:
        col1, col2 = st.columns([1, 2])
        
        with col1:
            st.markdown("<div style='background: white; padding: 20px; border-radius: 12px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1);'>", unsafe_allow_html=True)
            with st.form("cv_upload_form"):
                job_role = st.text_input("Job Role", placeholder="e.g. Senior Python Developer")
                uploaded_files = st.file_uploader("Select CVs (PDF only, max 50)", type=["pdf"], accept_multiple_files=True)
                submit = st.form_submit_button("Start Upload & Extraction")
                
                if submit:
                    if not job_role:
                        st.error("Please specify a Job Role.")
                    elif not uploaded_files:
                        st.error("Please select at least one file.")
                    else:
                        with st.spinner(f"Uploading {len(uploaded_files)} resumes..."):
                            files_payload = [("files", (f.name, f.getvalue(), "application/pdf")) for f in uploaded_files]
                            data = {"job_role": job_role}
                            upload_res = client.post("/cv/upload", data=data, files=files_payload)
                            
                            if isinstance(upload_res, dict) and "error" in upload_res:
                                st.error(upload_res["message"])
                            else:
                                st.success(f"Successfully uploaded {len(upload_res)} CVs!")
                                st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)

        with col2:
            st.markdown("<div style='background: white; padding: 20px; border-radius: 12px; box-shadow: 0 0.15rem 1.75rem 0 rgba(58, 59, 69, 0.1);'>", unsafe_allow_html=True)
            st.markdown("<strong style='color: #4e73df;'>AI Ranking Intelligence</strong>", unsafe_allow_html=True)
            st.write("Enter the job description to rank all candidates in the database for this role.")
            
            jd = st.text_area("Job Description / Requirements", height=150)
            rank_btn = st.button("Run AI Ranking Pipeline")
            
            if rank_btn:
                if not jd:
                    st.warning("Please provide a Job Description.")
                else:
                    with st.spinner("AI is analyzing CVs..."):
                        rank_res = client.post("/cv/rank", {"job_description": jd})
                        if isinstance(rank_res, dict) and "error" in rank_res:
                            st.error(rank_res["message"])
                        else:
                            st.success("Ranking complete!")
                            st.rerun()
            st.markdown("</div>", unsafe_allow_html=True)
            
        st.markdown("---")
        if not df.empty:
            selected_id = st.selectbox("View Detailed Candidate Info:", df["id"].tolist(), format_func=lambda x: f"ID: {x} | {df[df.id==x].candidate_name.iloc[0] or df[df.id==x].file_name.iloc[0]}")
            
            cand = df[df.id == selected_id].iloc[0]
            
            c1, c2 = st.columns([2, 1])
            with c1:
                st.markdown(f"### {cand.candidate_name or cand.file_name}")
                st.write(f"**Email:** {cand.email or 'N/A'}")
                st.write(f"**Target Role:** {cand.job_role}")
                st.markdown(f"**AI Match Score:** `{cand.match_score}%`" if cand.match_score else "**AI Match Score:** `Not Ranked`")
                
                if cand.summary:
                    st.success(f"**AI Analysis:** {cand.summary}")
                else:
                    st.info("Run the ranking pipeline to generate AI analysis.")
                    
                with st.expander("Show Raw Resume Text"):
                    st.text(cand.get("raw_text", "No text available"))
                    
            with c2:
                st.markdown("#### Candidate Actions")
                status_options = ["new", "review", "shortlisted", "interview", "hired", "rejected"]
                new_status = st.selectbox("Update Status:", status_options, index=status_options.index(cand.status) if cand.status in status_options else 0)
                if st.button("Update Status"):
                    upd = client.put(f"/cv/{selected_id}/status", params={"status": new_status})
                    st.success("Status updated!")
                    st.rerun()
                    
                if st.button("Schedule Interview"):
                    st.session_state.page = "Interviews"
                    st.rerun()

    with tab_database:
        if df.empty:
            st.info("No candidates found.")
        else:
            # Display summary table
            st.markdown("### All Candidates")
            st.dataframe(
                df[["id", "candidate_name", "job_role", "match_score", "status"]].sort_values("match_score", ascending=False),
                use_container_width=True
            )
