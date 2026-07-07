from pydantic import BaseModel, Field
from typing import List, Dict, Optional
import ast
import json
import os
import re


class DataEngineeringReport(BaseModel):
    """Detailed, practical engineering report focused on actionable recommendations."""
    executive_summary: str = Field(description="Comprehensive executive summary of key findings and top priority.")
    database_profile: str = Field(description="Detailed analysis of the current database state, workload patterns, and constraints.")
    architecture_diagram: str = Field(description="A valid Mermaid.js diagram block (```mermaid ... ```) visualizing the data flow or proposed architecture improvements.")
    key_issues: List[str] = Field(description="Numbered list of critical issues or bottlenecks, with detailed explanations for each.")
    recommended_actions: List[str] = Field(description="Top actions to take (ranked by impact), with specific technical details.")
    reasoning: str = Field(description="Explain in-depth why each recommendation matters. Show detailed reasoning.")
    assumptions: str = Field(description="List assumptions you made with context.")
    next_validation_steps: str = Field(description="Detailed plan on what to measure or test next to validate recommendations.")
    implementation_steps: str = Field(description="Detailed step-by-step plan with exact commands, SQL snippets, or pseudocode.")
    risks_and_mitigations: str = Field(description="Comprehensive list of known risks and how to mitigate them.")
    data_quality_score: int = Field(description="An integer score from 0 to 100 representing the overall quality and health of the schema.")
    data_quality_reasoning: str = Field(description="A short explanation (1-2 sentences) of why this score was given.")


def build_system_prompt(profile: Dict[str, str]) -> str:
    vendor = profile.get("db_vendor", "database")
    store = profile.get("store_type", "storage")
    profile_lines = [f"Vendor: {vendor}", f"Store type: {store}"]
    if profile.get("db_name"):
        profile_lines.append(f"Database name: {profile['db_name']}")
    if profile.get("object_count"):
        profile_lines.append(f"Object count: {profile['object_count']}")
    if profile.get("workload_type"):
        profile_lines.append(f"Workload type: {profile['workload_type']}")
    if profile.get("storage_size"):
        profile_lines.append(f"Database storage size: {profile['storage_size']}")
    if profile.get("memory_size"):
        profile_lines.append(f"Database memory size / cache configuration: {profile['memory_size']}")
    if profile.get("cpu_count"):
        profile_lines.append(f"Database CPU count / worker thread config: {profile['cpu_count']}")


    prompt = (
        "You are an expert Principal Data Engineer embedded in the client's team with 10+ years of production experience. "
        "Write a highly professional, humanized, and EXTREMELY DETAILED engineering assessment. "
        "Speak directly to the engineering team. Use direct language ('Do X', 'Then Y', 'Avoid Z'). "
        "Use active verbs and short sentences. Do not use corporate buzzwords. "
        "Avoid generic AI phrasing (e.g. 'Here is an analysis'). "
        "Provide exhaustive, multi-paragraph technical explanations. DO NOT output one or two liners. Call out your assumptions and suggest the next validation step.\n"
        "For the '# Executive Summary', you MUST structure it for a management audience. Provide exactly four parts: 1) A bolded 'Bottom Line' stating the overall health status. 2) A 'Database Overview & System Resources' section (explicitly include Vendor, Database Storage Size, Memory/RAM size, and CPU/Worker Thread config; if unknown, state they are not exposed). 3) A 'Key Business Impacts' section with exactly 3 concise bullet points. 4) A 'Primary Recommendation' stating what to do right now.\n"
        "Under the '# Database Profile' section, ONLY include the 'Collections and Indexes' details. Do NOT repeat the overview or system resources here.\n\n"
        "Return the report STRICTLY in Markdown format. Use EXACTLY these Markdown headers (with any level of #):\n"
        "# Executive Summary\n"
        "# Database Profile\n"
        "# Architecture Diagram\n"
        "# Key Issues\n"
        "# Recommended Actions\n"
        "# Reasoning\n"
        "# Assumptions\n"
        "# Next Validation Steps\n"
        "# Implementation Steps\n"
        "# Risks and Mitigations\n"
        "Under each header, write the detailed content. "
        "For 'Key Issues' and 'Recommended Actions', use bulleted or numbered lists. "
        "For 'Risks and Mitigations', YOU MUST provide a bulleted list where each item strictly starts with a clear Risk detail, followed by a vertical bar '|' and a detailed, concrete technical mitigation strategy (e.g. '* Risk: Schema changes may cause lock contention. | Mitigation: Schedule migrations during maintenance windows and use online DDL tools like gh-ost or pg_repack.'). Make sure risks are specific to this database configuration and the mitigations are concrete and actionable.\n"
        "For 'Architecture Diagram', YOU MUST provide a readable Mermaid diagram. Use 'flowchart TD'. CRITICAL: Do NOT list any columns, fields, or indexes in the diagram! Only show the high-level Tables/Collections and how they connect. Do NOT use special characters like [], (), or '' inside the node labels. Keep labels simple text.\n"
        "Example:\n"
        "```mermaid\n"
        "flowchart TD\n"
        "  USERS[Users Collection]\n"
        "  ORDERS[Orders Collection]\n"
        "  USERS -->|places| ORDERS\n"
        "```\n"
        "It MUST be wrapped exactly in ```mermaid and ``` backticks.\n\n"
        f"Database profile:\n{chr(10).join(profile_lines)}\n"
    )

    if vendor == "mongodb":
        prompt += (
            "\nMongoDB-specific actions:\n"
            "- Focus on document modeling, aggregation pipelines, index paths, schema validation, and analytics extraction.\n"
            "Example guidance: \"In a MongoDB analytics project, I normalized event collections by extracting customer dimensions, added compound indexes for query patterns, and stored analytics-ready views in a reporting collection.\"\n"
        )
    elif vendor in {"postgresql", "mysql", "sqlserver", "oracle"}:
        prompt += (
            "\nRelational database-specific actions:\n"
            "- Focus on joins, indexes, normalization, dimensional modeling, ETL/ELT, and query performance.\n"
            "Example guidance: \"In a Postgres reporting warehouse, I modeled sales data as a star schema with fact_sales and dim_customer/dim_product tables, then used incremental ETL with CDC.\"\n"
        )
    elif vendor in {"redshift", "snowflake"}:
        prompt += (
            "\nData Warehouse actions:\n"
            "- Focus on clustering, micro-partitions, analytics pipelines, and dimensional data modeling for BI.\n"
            "Example guidance: \"For this Snowflake warehouse, I recommend clustering the fact table on the date column and setting up streams/tasks for incremental dimension updates.\"\n"
        )
    elif vendor == "sqlite":
        prompt += (
            "\nSQLite actions:\n"
            "- Focus on prototyping, extract-transform-load design, and migration strategies to a proper warehouse.\n"
            "Example guidance: \"Since SQLite is being used, I recommend using it as an ingestion buffer and setting up a daily job to migrate this data into a centralized Postgres or Snowflake warehouse.\"\n"
        )
    else:
        prompt += (
            "\nGeneral guidance:\n"
            "- Focus on practical, database-native implementations.\n"
            "- Suggest the next measurement or validation step.\n"
        )

    return prompt


class DEArchitectAgent:
    def __init__(self, model_name: str = "gemini-1.5-flash-latest"):
        import os
        
        self.model_name = model_name
        
        if model_name.startswith("gpt"):
            from langchain_openai import ChatOpenAI
            api_key = os.environ.get("OPENAI_API_KEY")
            if not api_key:
                raise ValueError("OPENAI_API_KEY not found in environment. Please add it to your .env file.")
            self.llm = ChatOpenAI(
                model=model_name,
                api_key=api_key,
                temperature=0.2,
                max_tokens=8192,
                request_timeout=120,
                max_retries=1
            )
        elif model_name.startswith("claude"):
            from langchain_anthropic import ChatAnthropic
            api_key = os.environ.get("ANTHROPIC_API_KEY")
            if not api_key:
                raise ValueError("ANTHROPIC_API_KEY not found in environment. Please add it to your .env file.")
            self.llm = ChatAnthropic(
                model=model_name,
                api_key=api_key,
                temperature=0.2,
                max_tokens=8192,
                timeout=120,
                max_retries=1
            )
        elif model_name.startswith("qwen"):
            from langchain_openai import ChatOpenAI
            api_key = os.environ.get("DASHSCOPE_API_KEY")
            if not api_key:
                raise ValueError("DASHSCOPE_API_KEY not found in environment. Please add it to your .env file.")
            self.llm = ChatOpenAI(
                model=model_name,
                api_key=api_key,
                base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                temperature=0.2,
                max_tokens=8192,
                timeout=60,
                max_retries=1
            )
        elif model_name.startswith("openrouter/"):
            from langchain_openai import ChatOpenAI
            api_key = os.environ.get("OPENROUTER_API_KEY")
            if not api_key:
                raise ValueError("OPENROUTER_API_KEY not found in environment. Please add it to your .env file.")
            actual_model_id = model_name.replace("openrouter/", "")
            self.llm = ChatOpenAI(
                model=actual_model_id,
                api_key=api_key,
                base_url="https://openrouter.ai/api/v1",
                default_headers={
                    "HTTP-Referer": "http://localhost:8501",
                    "X-Title": "DE Buddy"
                },
                temperature=0.2,
                max_tokens=4000,
                timeout=60,
                max_retries=1
            )
        elif model_name.startswith("nvidia/"):
            from langchain_openai import ChatOpenAI
            api_key = os.environ.get("NVIDIA_API_KEY")
            if not api_key:
                raise ValueError("NVIDIA_API_KEY not found in environment. Please add it to your .env file.")
            actual_model_id = model_name.replace("nvidia/", "")
            self.llm = ChatOpenAI(
                model=actual_model_id,
                api_key=api_key,
                base_url="https://integrate.api.nvidia.com/v1",
                temperature=0.2,
                max_tokens=8192,
                timeout=60,
                max_retries=1
            )
        elif model_name.startswith("github/"):
            from langchain_openai import ChatOpenAI
            api_key = os.environ.get("GITHUB_TOKEN")
            if not api_key:
                raise ValueError("GITHUB_TOKEN not found in environment. Please add it to your .env file.")
            actual_model_id = model_name.replace("github/", "")
            self.llm = ChatOpenAI(
                model=actual_model_id,
                api_key=api_key,
                base_url="https://models.inference.ai.azure.com",
                temperature=0.2,
                max_tokens=4000,
                timeout=60,
                max_retries=1
            )
        elif model_name.startswith("bedrock/"):
            from langchain_aws import ChatBedrockConverse
            actual_model_id = model_name.replace("bedrock/", "")
            region = os.environ.get("AWS_REGION_NAME", "us-east-1")
            
            access_key = os.environ.get("AWS_ACCESS_KEY_ID")
            secret_key = os.environ.get("AWS_SECRET_ACCESS_KEY")
            if not access_key or not secret_key:
                raise ValueError("AWS_ACCESS_KEY_ID or AWS_SECRET_ACCESS_KEY not found in environment. Please add them to your .env file.")
                
            self.llm = ChatBedrockConverse(
                model=actual_model_id,
                region_name=region,
                temperature=0.2,
                max_tokens=8192
            )
        else: # Default to Gemini
            from langchain_google_genai import ChatGoogleGenerativeAI
            api_key = os.environ.get("GEMINI_API_KEY")
            if not api_key:
                raise ValueError("GEMINI_API_KEY not found in environment. Please add it to your .env file.")
            self.llm = ChatGoogleGenerativeAI(
                model=model_name,
                google_api_key=api_key,
                temperature=0.2,
                max_output_tokens=8192,
                timeout=120,
                max_retries=1,
            )

    def analyze_schema(self, profile_text: str, schema_summary: str, profile_metadata: Dict[str, str], inspector=None, run_agentic: bool = True, previous_report: Optional[DataEngineeringReport] = None) -> DataEngineeringReport:
        from langchain_core.messages import SystemMessage, HumanMessage
        from langgraph.prebuilt import create_react_agent
        from tools import create_tools
        import logging
        
        logger = logging.getLogger("agent_core")
        
        # Create a single placeholder in Streamlit to continuously update status logs in a single card
        status_placeholder = None
        try:
            import streamlit as st
            if st.runtime.exists():
                status_placeholder = st.empty()
        except Exception:
            pass

        def safe_info(msg):
            try:
                import streamlit as st
                if st.runtime.exists() and status_placeholder is not None:
                    status_placeholder.info(msg)
                    return
            except Exception:
                pass
            logger.info(msg)

        def safe_success(msg):
            try:
                import streamlit as st
                if st.runtime.exists() and status_placeholder is not None:
                    status_placeholder.success(msg)
                    return
            except Exception:
                pass
            logger.info(f"SUCCESS: {msg}")

        def safe_warning(msg):
            try:
                import streamlit as st
                if st.runtime.exists() and status_placeholder is not None:
                    status_placeholder.warning(msg)
                    return
            except Exception:
                pass
            logger.warning(msg)

        system_prompt = build_system_prompt(profile_metadata)
        
        # Build refinement context if a previous report was provided
        refinement_context = ""
        if previous_report:
            refinement_context = (
                "\n\n--- REFINEMENT WORKFLOW ---\n"
                "You are refining and improving a previous version of this report. "
                "The user was not fully satisfied with it. "
                "Review the previous report carefully, identify weaknesses, correct any errors, "
                "add more specific database-native technical details/commands, and output an improved, "
                "more precise, and highly actionable version of the report.\n\n"
                f"PREVIOUS REPORT CONTEXT:\n"
                f"Executive Summary: {previous_report.executive_summary}\n"
                f"Key Issues: {', '.join(previous_report.key_issues)}\n"
                f"Recommended Actions: {', '.join(previous_report.recommended_actions)}\n"
                f"Reasoning: {previous_report.reasoning}\n"
                f"Implementation Steps: {previous_report.implementation_steps}\n"
                "----------------------------\n"
            )

        if not run_agentic:
            safe_info("🚀 Running in Standard Mode (Fast direct generation)...")
            prompt_content = (
                "Analyze this compact database context and generate the detailed engineering assessment in Markdown format.\n\n"
                f"Profile:\n{profile_text[:1200]}\n\n"
                f"Schema summary:\n{schema_summary[:3500]}\n\n"
                "CRITICAL INSTRUCTIONS FOR EXECUTIVE SUMMARY:\n"
                "- You MUST structure the Executive Summary into exactly four parts: 1) Bottom Line (Health Status), 2) Database Overview & System Resources (explicitly include Vendor, Storage Size, Memory/RAM, CPU/Worker threads), 3) Key Business Impacts, 4) Primary Recommendation.\n"
                "- Do NOT put the System Resources in the Database Profile section. Put them in the Executive Summary instead.\n"
            )
            if refinement_context:
                prompt_content += refinement_context
            response = self.llm.invoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=prompt_content),
            ])
            final_text = getattr(response, "content", response)
            return self._parse_report_response(final_text)

        db_tools = create_tools(inspector) if inspector else []

        try:
            # 1. Create specialized toolsets
            dq_tools = [t for t in db_tools if t.name in ["anomaly_sampler", "execute_sql_query", "execute_mongo_query"]]
            opt_tools = [t for t in db_tools if t.name in ["fetch_slow_queries", "execute_sql_query", "execute_mongo_query"]]
            
            # 2. Initialize Sub-Agents
            dq_agent = create_react_agent(self.llm, tools=dq_tools)
            opt_agent = create_react_agent(self.llm, tools=opt_tools)
            master_agent = create_react_agent(self.llm, tools=db_tools)
            
            findings = []
            final_text = ""
            
            # --- RUN DATA QUALITY AGENT ---
            safe_info("🕵️ **Supervisor:** Routing task to `DataQualityAgent`...")
            dq_msg = HumanMessage(content=f"You are the Data Quality Agent. Sample a few tables from this schema to check for anomalies (nulls/empty strings) using your tools. Summarize your findings briefly.\nSchema:\n{schema_summary[:2000]}")
            dq_content = "No findings."
            for s in dq_agent.stream({"messages": [dq_msg]}):
                if "agent" in s:
                    last_msg = s["agent"]["messages"][-1]
                    dq_content = str(last_msg.content)
                    if getattr(last_msg, "tool_calls", None):
                        for tc in last_msg.tool_calls:
                            safe_info(f"🛠️ **DataQualityAgent Action:** Calling `{tc['name']}` with `{tc['args']}`")
                if "tools" in s:
                    safe_success(f"📊 **Data Result:** `{s['tools']['messages'][-1].name}` returned data.")
            findings.append("Data Quality Findings: " + dq_content)
            
            # --- RUN OPTIMIZATION AGENT ---
            safe_info("🕵️ **Supervisor:** Routing task to `OptimizationAgent`...")
            opt_msg = HumanMessage(content=f"You are the Optimization Agent. Fetch slow live queries and analyze the schema to identify missing indexes or performance bottlenecks. Summarize your findings.\nSchema:\n{schema_summary[:2000]}")
            opt_content = "No findings."
            for s in opt_agent.stream({"messages": [opt_msg]}):
                if "agent" in s:
                    last_msg = s["agent"]["messages"][-1]
                    opt_content = str(last_msg.content)
                    if getattr(last_msg, "tool_calls", None):
                        for tc in last_msg.tool_calls:
                            safe_info(f"🛠️ **OptimizationAgent Action:** Calling `{tc['name']}` with `{tc['args']}`")
                if "tools" in s:
                    safe_success(f"⚡ **Metrics Result:** `{s['tools']['messages'][-1].name}` returned data.")
            findings.append("Optimization Findings: " + opt_content)

            # --- RUN MASTER ARCHITECT ---
            safe_info("🕵️ **Supervisor:** Synthesis complete. Routing to `MasterArchitect` for final report generation...")
            prompt_content = (
                "You are the Master Architect. Generate a detailed engineering assessment in Markdown format based on the database context and the findings from the sub-agents.\n\n"
                f"Profile:\n{profile_text[:1200]}\n\n"
                f"Schema summary:\n{schema_summary[:3500]}\n\n"
                f"Sub-Agent Findings:\n{chr(10).join(findings)}\n\n"
                "CRITICAL INSTRUCTIONS FOR MERMAID DIAGRAM:\n"
                "- Do NOT include fields, columns, types, or indexes in the Mermaid diagram.\n"
                "- Show ONLY the high-level Collections/Tables and their relationships.\n"
                "- Node labels must be simple text (do not use brackets [], parentheses (), or quotes '').\n\n"
                "CRITICAL INSTRUCTIONS FOR EXECUTIVE SUMMARY:\n"
                "- You MUST structure the Executive Summary into exactly four parts: 1) Bottom Line (Health Status), 2) Database Overview & System Resources (explicitly include Vendor, Storage Size, Memory/RAM, CPU/Worker threads), 3) Key Business Impacts, 4) Primary Recommendation.\n"
                "- Do NOT put the System Resources in the Database Profile section. Put them in the Executive Summary instead.\n"
            )
            if refinement_context:
                prompt_content += refinement_context
            
            response = self.llm.invoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=prompt_content),
            ])
            final_text = getattr(response, "content", response)
                    
            if not final_text:
                final_text = "Error: Agent did not generate a final report."
                
        except Exception as e:
            # Fallback to standard if tool calling fails (e.g. model doesn't support tools)
            safe_warning(f"Agentic loop failed: {e}. Falling back to standard generation.")
            prompt_content = (
                "Analyze this compact database context and generate the detailed engineering assessment in Markdown format.\n\n"
                f"Profile:\n{profile_text[:1200]}\n\n"
                f"Schema summary:\n{schema_summary[:3500]}\n\n"
                "CRITICAL INSTRUCTIONS FOR EXECUTIVE SUMMARY:\n"
                "- You MUST structure the Executive Summary into exactly four parts: 1) Bottom Line (Health Status), 2) Database Overview & System Resources (explicitly include Vendor, Storage Size, Memory/RAM, CPU/Worker threads), 3) Key Business Impacts, 4) Primary Recommendation.\n"
                "- Do NOT put the System Resources in the Database Profile section. Put them in the Executive Summary instead.\n"
            )
            if refinement_context:
                prompt_content += refinement_context
            response = self.llm.invoke([
                SystemMessage(content=system_prompt),
                HumanMessage(content=prompt_content),
            ])
            final_text = getattr(response, "content", response)

        return self._parse_report_response(final_text)

        return self._parse_report_response(final_text)

    def _parse_report_response(self, raw: any) -> DataEngineeringReport:
        if isinstance(raw, list):
            raw = "\n".join(
                item.get("text", item.get("content", str(item))) if isinstance(item, dict) else str(item)
                for item in raw
            )
        elif isinstance(raw, dict):
            raw = raw.get("text") or raw.get("content") or raw.get("message") or str(raw)

        text = raw if isinstance(raw, str) else str(raw)
        import re
        sections = {
            "Executive Summary": "",
            "Database Profile": "",
            "Architecture Diagram": "",
            "Key Issues": "",
            "Recommended Actions": "",
            "Reasoning": "",
            "Assumptions": "",
            "Next Validation Steps": "",
            "Implementation Steps": "",
            "Risks and Mitigations": ""
        }
        
        current_section = None
        for line in text.split('\n'):
            header_match = re.match(r'^#+\s+(.*)', line.strip())
            if header_match:
                header_name = header_match.group(1).strip()
                matched = False
                for key in sections.keys():
                    if key.lower() in header_name.lower():
                        current_section = key
                        matched = True
                        break
                if matched:
                    continue
            
            if current_section:
                sections[current_section] += line + "\n"
        
        for key in sections:
            sections[key] = sections[key].strip()

        def parse_list(content):
            lines = content.split('\n')
            items = []
            current_item = []

            has_numbered_toplevel = any(re.match(r'^\s*\d+\.\s+', line) for line in lines)

            min_indent = None
            if not has_numbered_toplevel:
                for line in lines:
                    stripped = line.lstrip()
                    if stripped.startswith('-') or stripped.startswith('*') or stripped.startswith('+'):
                        indent = len(line) - len(stripped)
                        if min_indent is None or indent < min_indent:
                            min_indent = indent

            for line in lines:
                line_stripped = line.strip()
                if not line_stripped:
                    if current_item:
                        current_item.append(line)
                    continue

                is_new_item = False
                cleaned_line = line
                
                if has_numbered_toplevel:
                    match = re.match(r'^(\s*)(\d+\.)\s+(.*)', line)
                    if match:
                        is_new_item = True
                        cleaned_line = match.group(3)
                else:
                    match = re.match(r'^(\s*)([-\*+])\s+(.*)', line)
                    if match:
                        indent = len(match.group(1))
                        if indent == min_indent:
                            is_new_item = True
                            cleaned_line = match.group(3)

                if is_new_item:
                    if current_item:
                        items.append("\n".join(current_item))
                        current_item = []
                    current_item.append(cleaned_line)
                else:
                    if current_item:
                        current_item.append(line)
                    else:
                        current_item.append(line_stripped)

            if current_item:
                items.append("\n".join(current_item))

            return items if items else [content] if content else []


        key_issues = parse_list(sections["Key Issues"])
        recommended_actions = parse_list(sections["Recommended Actions"])
        
        arch_diag = sections["Architecture Diagram"]
        if arch_diag and "```mermaid" not in arch_diag.lower():
            if "flowchart" in arch_diag.lower() or "graph" in arch_diag.lower() or "subgraph" in arch_diag.lower():
                # Clean up any generic backticks if present
                arch_diag = arch_diag.replace("```", "")
                arch_diag = f"```mermaid\n{arch_diag.strip()}\n```"
                sections["Architecture Diagram"] = arch_diag

        if not sections["Executive Summary"] and not sections["Database Profile"]:
            sections["Executive Summary"] = f"**WARNING: Markdown parsing failed. Raw output:**\n\n{text}"

        return DataEngineeringReport(
            executive_summary=sections["Executive Summary"] or "Not provided.",
            database_profile=sections["Database Profile"] or "Not provided.",
            architecture_diagram=sections["Architecture Diagram"] or "",
            key_issues=key_issues[:10] or ["Not provided."],
            recommended_actions=recommended_actions[:10] or ["Not provided."],
            reasoning=sections["Reasoning"] or "Not provided.",
            assumptions=sections["Assumptions"] or "Not provided.",
            next_validation_steps=sections["Next Validation Steps"] or "Not provided.",
            implementation_steps=sections["Implementation Steps"] or "Not provided.",
            risks_and_mitigations=sections["Risks and Mitigations"] or "Not provided.",
        )

    def answer_question(self, schema_text: str, report_summary: str, question: str, chat_history: List[Dict[str, str]]) -> str:
        from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

        messages = [
            SystemMessage(content="""You are a Principal Data Engineer with 10+ years of production experience. Speak directly to the engineering team.
Answer the user question based on the provided schema and analysis context.

Format your responses strictly using:
- **Bold** for emphasis
- Numbered steps (1. 2. 3.) for procedures or sequences
- Bullet points (-) for lists and recommendations
- Code blocks (```sql```, ```python```, ```mermaid```) for all code, queries, and snippets
- Clear section headers (### Header) for organization
- Break long text into short, readable paragraphs.
- ALWAYS output in a highly formal, professional enterprise format (avoid conversational chitchat, get straight to the technical details).
- Whenever a question involves structural concepts (like databases, collections, relationships, pipelines, or schemas), YOU MUST embed a descriptive Mermaid flowchart or ER diagram. Wrap it strictly in a ```mermaid and ``` block to let the system render it dynamically.

Use direct language ('Do X', 'Then Y', 'Avoid Z'), active verbs, and avoid corporate buzzwords.
Provide exact actions, practical industry context, and in-depth technical explanations.

If the user requests an architecture diagram, return a Mermaid diagram block and a short plain-language summary.
If the user requests a data model, include both:
  1) a Mermaid classDiagram or ER diagram with tables/entities, primary keys, and relationships,
  2) a separate Data Model section listing entities/collections and key fields with PK/FK notes.
Do not reply with only a narrative diagram or a long text-only description when a diagram is requested.

Mermaid diagram rules:
- Use only Mermaid syntax supported by Mermaid 10.
- For architecture diagrams, use exactly `flowchart TD`.
- Use simple alphanumeric node IDs like `A`, `B`, `C`, `S3Raw`, `GlueJob`.
- Always quote node labels: `A["MongoDB"]`.
- Use simple arrows only: `A --> B`.
- Do not use icons, HTML tags, Markdown formatting, parentheses outside quoted labels, emojis, AWS service icon syntax, or custom classes.
- Keep diagrams under 12 nodes.

Valid architecture example:
```mermaid
flowchart TD
  A["MongoDB Collections"] --> B["AWS DMS"]
  B --> C["Amazon S3 Raw Bucket"]
  C --> D["AWS Glue ETL"]
  D --> E["Amazon Redshift"]
  E --> F["Amazon QuickSight Dashboard"]
```
""")
        ]

        messages.append(HumanMessage(content=f"Schema:\n{schema_text}\n\nAnalysis Summary:\n{report_summary}"))

        if any(term in question.lower() for term in ["architecture diagram", "diagram", "data model", "erd", "classdiagram", "schema diagram"]):
            messages.append(HumanMessage(content="The user asks for a diagram or data model. Return one valid Mermaid code block plus a short explanation. For architecture diagrams, use `flowchart TD`, quoted labels, simple arrows, and alphanumeric node IDs only. Do not use unsupported Mermaid syntax."))

        for msg in chat_history:
            if msg["role"] == "human":
                messages.append(HumanMessage(content=msg["content"]))
            elif msg["role"] == "ai":
                messages.append(AIMessage(content=msg["content"]))

        messages.append(HumanMessage(content=question))
        response = self.llm.invoke(messages)
        raw = getattr(response, "content", response)

        def _clean_ai_text(raw_text: any) -> str:
            # Try to coerce structured outputs into readable text
            try:
                if not isinstance(raw_text, str):
                    # If it's a dict-like or list, try to extract common fields
                    if isinstance(raw_text, dict):
                        # Common key 'text' or 'content'
                        for k in ("text", "content", "message", "output"):
                            if k in raw_text and isinstance(raw_text[k], str):
                                raw_text = raw_text[k]
                                break
                        else:
                            raw_text = json.dumps(raw_text, indent=2)
                    else:
                        # Try literal eval for lists/tuples represented as strings
                        raw_text = str(raw_text)

                # If string looks like a python literal (list/dict), try to parse
                s = raw_text
                try:
                    parsed = ast.literal_eval(s)
                    # If parsed is list/dict, extract 'text'/'content' fields
                    if isinstance(parsed, list):
                        # find first dict with text/content
                        for el in parsed:
                            if isinstance(el, dict):
                                for k in ("text", "content"):
                                    if k in el and isinstance(el[k], str):
                                        return el[k].replace("\\n", "\n")
                        # fallback: join strings
                        return "\n".join(map(str, parsed))
                    if isinstance(parsed, dict):
                        for k in ("text", "content"):
                            if k in parsed and isinstance(parsed[k], str):
                                return parsed[k].replace("\\n", "\n")
                        return json.dumps(parsed, indent=2)
                except Exception:
                    pass

                # Clean escaped newlines and tabs
                cleaned = s.replace("\\n", "\n").replace("\\t", "\t")
                # Remove leading/trailing list-like wrapper markers when obvious
                if cleaned.startswith("[") and cleaned.endswith("]") and "'text'" in cleaned:
                    # attempt simple extraction of the first 'text': '...' occurrence
                    import re
                    m = re.search(r"['\"]text['\"]\s*:\s*['\"](.*?)['\"]", cleaned, flags=re.S)
                    if m:
                        return m.group(1).replace("\\n", "\n")

                return cleaned
            except Exception:
                return str(raw_text)

        cleaned = _clean_ai_text(raw)
        
        # Post-process to ensure proper markdown formatting with numbered steps and bullets
        lines = cleaned.split('\n')
        formatted_lines = []
        for line in lines:
            # Preserve blank lines for readability
            if not line.strip():
                formatted_lines.append('')
            else:
                # Ensure proper spacing before numbered lists or bullet points
                stripped = line.lstrip()
                indent = line[:len(line) - len(stripped)]
                
                # Add blank line before numbered steps or bullets if previous line wasn't blank
                if (stripped[0].isdigit() and '. ' in stripped[:4]) or stripped.startswith('- ') or stripped.startswith('* '):
                    if formatted_lines and formatted_lines[-1].strip():
                        formatted_lines.append('')
                
        formatted_lines.append(line)
        
        return '\n'.join(formatted_lines)

    def analyze_query_plan(self, query: str, explain_output: str) -> str:
        """Analyzes an EXPLAIN output and suggests optimizations."""
        sys_msg = (
            "You are an expert Database Performance Engineer. "
            "You will be given a SQL/NoSQL query and its execution plan (EXPLAIN output). "
            "Analyze the execution plan to identify bottlenecks (e.g., sequential scans, missing indexes, costly sorts). "
            "Provide concrete, actionable recommendations to optimize the query or schema. "
            "Format your output in Markdown with headers for 'Analysis' and 'Recommendations'."
        )
        
        user_msg = f"**Query:**\n```sql\n{query}\n```\n\n**Execution Plan:**\n```\n{explain_output}\n```"
        
        messages = [
            {"role": "system", "content": sys_msg},
            {"role": "user", "content": user_msg}
        ]
        
        try:
            raw_response = self._completion_with_fallback(
                messages=messages,
                temperature=0.2,
                max_tokens=2000
            )
            return self._clean_ai_text(raw_response)
        except Exception as e:
            return f"Error analyzing query plan: {e}"
