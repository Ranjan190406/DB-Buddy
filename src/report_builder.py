import streamlit as st
from agent_core import DataEngineeringReport
from mermaid_utils import render_markdown_with_mermaid
import re


def _strip_leading_number(text: str) -> str:
    """Remove leading '1. ', '2. ' etc. from text if present."""
    return re.sub(r'^\d+\.\s+', '', text.strip())


def _render_markdown_with_mermaid(text: str, height: int = 350):
    """Render markdown text and Mermaid diagrams if present."""
    render_markdown_with_mermaid(text, height=height)


def render_report(report: DataEngineeringReport):
    """Render a simplified, human-focused engineering report."""
    
    st.header("🎯 Executive Summary", anchor=False)
    _render_markdown_with_mermaid(report.executive_summary)
    
    st.markdown("---")
    st.header("📊 Database Profile", anchor=False)
    _render_markdown_with_mermaid(report.database_profile)
    
    st.markdown("---")
    st.header("🏗️ Architecture Diagram", anchor=False)
    if hasattr(report, 'architecture_diagram') and report.architecture_diagram:
        _render_markdown_with_mermaid(report.architecture_diagram)
    
    st.markdown("---")
    st.header("⚠️ Key Issues", anchor=False)
    for i, issue in enumerate(report.key_issues, 1):
        clean_issue = _strip_leading_number(issue)
        st.markdown(f"{i}. {clean_issue}")
    
    st.markdown("---")
    st.header("✅ Recommended Actions", anchor=False)
    st.markdown("*Ranked by impact. Do these first:*")
    for i, action in enumerate(report.recommended_actions, 1):
        clean_action = _strip_leading_number(action)
        st.markdown(f"{i}. {clean_action}")
    
    st.markdown("---")
    st.header("💭 Why This Matters (Reasoning)", anchor=False)
    _render_markdown_with_mermaid(report.reasoning)
    
    st.markdown("---")
    st.header("📌 Assumptions We Made", anchor=False)
    _render_markdown_with_mermaid(report.assumptions)
    
    st.markdown("---")
    st.header("✔️ How to Validate (Next Steps)", anchor=False)
    _render_markdown_with_mermaid(report.next_validation_steps)
    
    st.markdown("---")
    st.header("📝 Implementation Steps", anchor=False)
    _render_markdown_with_mermaid(report.implementation_steps)
    
    st.markdown("---")
    st.header("⚡ Risks & Mitigations", anchor=False)
    _render_markdown_with_mermaid(report.risks_and_mitigations)
