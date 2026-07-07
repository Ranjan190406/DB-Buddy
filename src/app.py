import streamlit as st
import os
import sys
import time

def patch_streamlit_branding():
    try:
        import shutil
        streamlit_dir = os.path.dirname(st.__file__)
        logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
        if os.path.exists(logo_path):
            static_favicon_path = os.path.join(streamlit_dir, 'static', 'favicon.png')
            shutil.copyfile(logo_path, static_favicon_path)
            
        index_html_path = os.path.join(streamlit_dir, 'static', 'index.html')
        if os.path.exists(index_html_path):
            with open(index_html_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            modified = False
            if '<title>Streamlit</title>' in content:
                content = content.replace('<title>Streamlit</title>', '<title>DE Buddy</title>')
                modified = True
            
            # Inject JS getter/setter to lock document.title at document load
            head_tag = '<head>'
            lock_script = '<head><script>Object.defineProperty(document,"title",{get:function(){return"DE Buddy";},set:function(v){},configurable:true});</script>'
            if head_tag in content and lock_script not in content:
                content = content.replace(head_tag, lock_script)
                modified = True
            
            # Restore standard favicon link with a cache-busting query parameter so Tornado serves the copied logo.png as favicon.png immediately
            old_data_favicon = '<link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>🏗️</text></svg>">'
            old_shortcut_favicon = '<link rel="shortcut icon" href="./favicon.png" />'
            new_favicon = '<link rel="icon" href="./favicon.png?v=3" type="image/png" />'
            if old_data_favicon in content:
                content = content.replace(old_data_favicon, new_favicon)
                modified = True
            elif old_shortcut_favicon in content:
                content = content.replace(old_shortcut_favicon, new_favicon)
                modified = True
            
            if modified:
                with open(index_html_path, 'w', encoding='utf-8') as f:
                    f.write(content)
    except Exception:
        pass

patch_streamlit_branding()

from dotenv import load_dotenv


# Ensure we can import from src directory
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# Load env variables
load_dotenv()

def render_text_with_mermaid(text: str, height: int = 400):
    from mermaid_utils import render_markdown_with_mermaid

    render_markdown_with_mermaid(text, height=height)

from agent_core import DEArchitectAgent, DataEngineeringReport
from report_builder import render_report
import redis
import hashlib
import json

def get_redis_client(raise_exceptions=False):
    redis_host = os.getenv("REDIS_HOST")
    if not redis_host:
        if raise_exceptions:
            raise ValueError("REDIS_HOST environment variable not set.")
        return None
    try:
        redis_port = int(os.getenv("REDIS_PORT", 6379))
        redis_password = os.getenv("REDIS_PASSWORD", None)
        client = redis.Redis(
            host=redis_host,
            port=redis_port,
            password=redis_password if redis_password else None,
            socket_timeout=2.0,
            decode_responses=True,
            protocol=2
        )
        client.ping()
        return client
    except Exception as e:
        if raise_exceptions:
            raise e
        return None

def get_report_cache_key(schema_ddl: str, model_name: str, run_agentic: bool) -> str:
    ddl_str = schema_ddl or ""
    unique_str = f"ddl:{ddl_str}|model:{model_name}|agentic:{run_agentic}"
    ddl_hash = hashlib.sha256(unique_str.encode("utf-8")).hexdigest()
    return f"de_buddy:report_v3:{ddl_hash}"


def get_database_inspector_class():
    from database_inspector import DatabaseInspector

    return DatabaseInspector


def render_analysis_activity(panel, steps, details, progress_value):
    with panel.container(border=True):
        st.subheader("📡 Diagnostic Pipeline Activity", anchor=False)
        st.progress(progress_value)

        for label, state in steps:
            if state == "done":
                marker = "🟢"
                label_style = f"<span style='color: #16a34a; font-weight: 500;'>{label}</span>"
            elif state == "running":
                marker = "🔵"
                label_style = f"<span style='color: #2563eb; font-weight: bold;'>{label} (running...)</span>"
            else:
                marker = "⚫"
                label_style = f"<span style='color: #475569;'>{label}</span>"
            st.markdown(f"{marker} {label_style}", unsafe_allow_html=True)

        if details:
            with st.expander("System Telemetry"):
                for detail in details:
                    st.markdown(f"<span style='color: #334155; font-family: monospace; font-size: 0.9em;'>• {detail}</span>", unsafe_allow_html=True)


def set_step(steps, label, state):
    for index, (existing_label, _) in enumerate(steps):
        if existing_label == label:
            steps[index] = (existing_label, state)
            return
    steps.append((label, state))


def short_list(items, limit=8):
    visible = [str(item) for item in items[:limit]]
    if len(items) > limit:
        visible.append(f"+ {len(items) - limit} more")
    return ", ".join(visible) if visible else "none"

logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
page_icon = logo_path if os.path.exists(logo_path) else "🏗️"
st.set_page_config(page_title="DE Buddy", page_icon=page_icon, layout="wide")

# Inject Custom CSS
css_path = os.path.join(os.path.dirname(__file__), "style.css")
if os.path.exists(css_path):
    with open(css_path, "r", encoding="utf-8") as f:
        st.markdown(f"<style>{f.read()}</style>", unsafe_allow_html=True)

# Initialize Session State
if "chat_history" not in st.session_state:
    st.session_state.chat_history = []
if "generate_ai_response" not in st.session_state:
    st.session_state.generate_ai_response = False
if "generate_report" not in st.session_state:
    st.session_state.generate_report = False
if "report" not in st.session_state:
    st.session_state.report = None
if "schema_ddl" not in st.session_state:
    st.session_state.schema_ddl = None
if "schema_summary" not in st.session_state:
    st.session_state.schema_summary = None
if "profile_text" not in st.session_state:
    st.session_state.profile_text = None
if "db_connected" not in st.session_state:
    st.session_state.db_connected = False
if "db_inspector" not in st.session_state:
    st.session_state.db_inspector = None
if "connection_info" not in st.session_state:
    st.session_state.connection_info = None
if "scroll_to_index" not in st.session_state:
    st.session_state.scroll_to_index = None
if "scroll_to_top" not in st.session_state:
    st.session_state.scroll_to_top = False
if "current_model" not in st.session_state:
    st.session_state.current_model = None
if "current_mode" not in st.session_state:
    st.session_state.current_mode = None
if "chat_expanded" not in st.session_state:
    st.session_state.chat_expanded = False
if "scroll_to_bottom" not in st.session_state:
    st.session_state.scroll_to_bottom = False

@st.cache_data(ttl=3600)
def fetch_openrouter_models() -> list:
    import urllib.request
    import json
    try:
        url = "https://openrouter.ai/api/v1/models"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": "DE-Buddy-App"}
        )
        with urllib.request.urlopen(req, timeout=5) as response:
            if response.status == 200:
                data = json.loads(response.read().decode('utf-8'))
                models = data.get("data", [])
                return [f"openrouter/{m.get('id')}" for m in models if m.get('id') and m.get('id').endswith(":free")]
    except Exception:
        pass
    return []

def format_model_name(model_id: str) -> str:
    if model_id.startswith("gemini"):
        return f"🌟 {model_id} (Google Gemini)"
    elif model_id.startswith("github/"):
        clean_name = model_id.replace("github/", "")
        return f"🐙 {clean_name} (GitHub Free)"
    elif model_id.startswith("gpt"):
        return f"🟢 {model_id} (OpenAI)"
    elif model_id.startswith("claude"):
        return f"🧡 {model_id} (Anthropic Claude)"
    elif model_id.startswith("qwen"):
        return f"🌀 {model_id} (Alibaba Qwen)"
    elif model_id.startswith("nvidia/"):
        clean_name = model_id.replace("nvidia/", "").rsplit("/", 1)[-1]
        return f"💚 {clean_name} (NVIDIA NIM)"
    elif model_id.startswith("openrouter/"):
        clean_name = model_id.replace("openrouter/", "")
        if "openai" in model_id:
            return f"🟢 {clean_name} (OpenAI via OpenRouter)"
        return f"🌐 {clean_name} (OpenRouter)"
    elif model_id.startswith("bedrock/"):
        provider = "AWS Bedrock"
        clean_name = model_id.replace("bedrock/", "").rsplit(".", 1)[-1].replace("-v1:0", "")
        return f"🧱 {clean_name} ({provider})"
    return model_id

# Build models list dynamically
openrouter_fetched = fetch_openrouter_models()
if not openrouter_fetched:
    openrouter_fetched = [
        "openrouter/meta-llama/llama-3.3-70b-instruct:free",
        "openrouter/qwen/qwen3-coder:free",
        "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
        "openrouter/google/gemma-4-26b-a4b-it:free",
    ]

base_models = [
    "gemini-flash-latest", 
    "gemini-pro-latest", 
    "gemini-2.5-flash", 
    "gemini-2.5-pro", 
    "gemini-2.0-flash",
    "github/gpt-4o",
    "github/gpt-4o-mini",
    "nvidia/meta/llama-3.3-70b-instruct",
    "nvidia/meta/llama-3.1-70b-instruct",
    "nvidia/mistralai/mistral-large-3-675b-instruct-2512",
]

bedrock_models = [
    "bedrock/us.meta.llama3-1-70b-instruct-v1:0",
    "bedrock/us.meta.llama3-1-8b-instruct-v1:0",
    "bedrock/us.meta.llama3-70b-instruct-v1:0",
    "bedrock/us.meta.llama3-8b-instruct-v1:0",
    "bedrock/us.amazon.nova-pro-v1:0",
    "bedrock/us.amazon.nova-lite-v1:0",
    "bedrock/us.amazon.nova-micro-v1:0",
    "bedrock/mistral.mistral-large-2402-v1:0"
]

all_models = base_models.copy()
seen = set(base_models)

for m in openrouter_fetched:
    if m not in seen:
        all_models.append(m)
        seen.add(m)

for m in bedrock_models:
    if m not in seen:
        all_models.append(m)
        seen.add(m)

st.sidebar.header("Agent Settings")
model_name = st.sidebar.selectbox(
    "Select Model",
    all_models,
    index=5,
    format_func=format_model_name,
    help="If one model throws an error, make sure your provider keys are correctly configured."
)

generation_mode = st.sidebar.radio(
    "Analysis Mode",
    ["Standard (Fast)", "Agentic (Deep Scan)"],
    index=0,
    help="Standard mode generates the report in 5-15 seconds using direct LLM analysis. Agentic mode launches a multi-agent network (Data Quality & Optimization agents) to inspect live data using tools, which takes 1-3 minutes."
)

run_agentic = (generation_mode == "Agentic (Deep Scan)")

# Check if settings changed after a report was generated
if st.session_state.report:
    if (st.session_state.get("current_model") != model_name or 
        st.session_state.get("current_mode") != run_agentic):
        st.session_state.report = None
        st.session_state.chat_history = []
        st.session_state.schema_ddl = None
        st.session_state.schema_summary = None
        st.session_state.profile_text = None
        st.session_state.current_model = None
        st.session_state.current_mode = None
        st.session_state.scroll_to_top = True
        st.rerun()

st.sidebar.markdown("---")

st.sidebar.header("Database Connection")

db_uri_input = st.sidebar.text_input(
    "Connection String", 
    placeholder="postgresql://user:pass@localhost:5432/dbname"
)

# Connection management columns
col1, col2 = st.sidebar.columns(2)

with col1:
    if st.button("🔗 Connect", use_container_width=True):
        if not db_uri_input.strip():
            st.sidebar.error("Please enter a connection string.")
        else:
            with st.spinner("Connecting to database..."):
                try:
                    DatabaseInspector = get_database_inspector_class()
                    inspector = DatabaseInspector(db_uri_input.strip())
                    st.session_state.db_inspector = inspector
                    st.session_state.db_connected = True
                    st.session_state.connection_info = db_uri_input.strip()
                    st.session_state.report = None
                    st.session_state.schema_ddl = None
                    st.session_state.schema_summary = None
                    st.session_state.profile_text = None
                    st.session_state.chat_history = []
                except Exception as e:
                    st.sidebar.error(f"❌ Connection failed: {e}")
                    st.session_state.db_connected = False

with col2:
    if st.button("🔌 Disconnect", use_container_width=True):
        st.session_state.db_connected = False
        st.session_state.db_inspector = None
        st.session_state.connection_info = None
        st.session_state.report = None
        st.session_state.schema_ddl = None
        st.session_state.schema_summary = None
        st.session_state.profile_text = None
        st.session_state.chat_history = []

# Show connection status
if st.session_state.db_connected:
    st.sidebar.success("✅ **Database Connected**")
else:
    st.sidebar.warning("⚠️ **Not Connected**")

st.markdown('<div id="top-anchor"></div>', unsafe_allow_html=True)
import base64
def get_image_base64(path):
    try:
        with open(path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode('utf-8')
    except Exception:
        return ""

logo_base64 = get_image_base64(logo_path)
if logo_base64:
    st.markdown(
        f"""
        <div style="display: flex; align-items: center; gap: 15px; margin-top: 10px; margin-bottom: 10px;">
            <img src="data:image/png;base64,{logo_base64}" style="width: 55px; height: 55px; border-radius: 50%; object-fit: cover;" />
            <h1 style="margin: 0; font-family: 'Outfit', sans-serif; font-size: 2.8rem; font-weight: 700; color: #1e293b;">DE Buddy</h1>
        </div>
        """,
        unsafe_allow_html=True
    )
else:
    st.title("🏗️ DE Buddy", anchor=False)
if st.session_state.get("scroll_to_top"):
    st.markdown('<input autofocus style="position: absolute; top: 0; left: 0; width: 0; height: 0; border: none; padding: 0; opacity: 0; pointer-events: none;" />', unsafe_allow_html=True)
st.markdown("Enter your database connection string on the left to generate practical, implementation-ready analytics and engineering recommendations.")

def trigger_report_generation():
    st.session_state.report = None
    st.session_state.schema_ddl = None
    st.session_state.schema_summary = None
    st.session_state.profile_text = None
    st.session_state.chat_history = []
    st.session_state.generate_report = True

action_cols = st.columns([3, 2, 3, 4])
with action_cols[0]:
    if st.button("Generate Architecture Report", type="primary", on_click=trigger_report_generation, use_container_width=True):
        st.rerun()

with action_cols[1]:
    if st.session_state.report:
        if "report_pdf_bytes" not in st.session_state or st.session_state.get("report_pdf_key") != st.session_state.report:
            try:
                from pdf_generator import generate_report_pdf
                st.session_state.report_pdf_bytes = generate_report_pdf(st.session_state.report)
                st.session_state.report_pdf_key = st.session_state.report
            except (ImportError, ModuleNotFoundError):
                st.session_state.report_pdf_bytes = "missing_dependency"
                st.session_state.report_pdf_key = st.session_state.report
            except Exception as e:
                st.session_state.report_pdf_bytes = None
                st.error(f"Error preparing PDF download: {e}")
                
        if st.session_state.get("report_pdf_bytes") == "missing_dependency":
            st.warning("⚠️ Run `pip install fpdf2` to enable PDF downloads.")
        elif st.session_state.get("report_pdf_bytes"):
            st.download_button(
                label="📥 Download PDF",
                data=st.session_state.report_pdf_bytes,
                file_name="Data_Engineering_Architecture_Report.pdf",
                mime="application/pdf",
                use_container_width=True
            )

with action_cols[2]:
    if st.session_state.report:
        if st.button("🔄 Regenerate & Refine", type="primary", help="Bypass the Redis cache and prompt the model to generate a refined and improved report using the previous version as context.", use_container_width=True):
            st.session_state.previous_report_for_refinement = st.session_state.report
            st.session_state.bypass_cache = True
            st.session_state.generate_report = True
            st.rerun()


if st.session_state.get("generate_report"):
    if not st.session_state.db_connected:
        st.error("Please connect to a database first using the Connect button.")
        st.session_state.generate_report = False
    else:
        inspector = st.session_state.db_inspector
        if inspector is None:
            st.error("No active database inspector found.")
            st.session_state.generate_report = False
        else:
            activity_panel = st.empty()
            steps = [
                ("Validate active database connection", "queued"),
                ("Read database profile metadata", "queued"),
                ("Map schema objects and fields", "queued"),
                ("Build compact analysis context", "queued"),
                ("Generating database report", "queued"),
                ("Render final report", "queued"),
            ]
            details = []

            try:
                set_step(steps, "Validate active database connection", "running")
                render_analysis_activity(activity_panel, steps, details, 8)
                if not hasattr(inspector, "get_database_profile"):
                    if st.session_state.connection_info:
                        DatabaseInspector = get_database_inspector_class()
                        inspector = DatabaseInspector(st.session_state.connection_info)
                        st.session_state.db_inspector = inspector
                    else:
                        raise ValueError("The stored database connection is invalid. Please reconnect.")

                set_step(steps, "Validate active database connection", "done")
                set_step(steps, "Read database profile metadata", "running")
                render_analysis_activity(activity_panel, steps, details, 18)

                profile_metadata = inspector.get_profile_metadata() if hasattr(inspector, "get_profile_metadata") else {
                    "db_vendor": getattr(inspector, "db_vendor", "unknown"),
                    "store_type": getattr(inspector, "store_type", "unknown"),
                    "db_name": getattr(inspector, "db_name", None) or str(st.session_state.connection_info)
                }

                all_objects = inspector.get_all_table_names() if hasattr(inspector, "get_all_table_names") else []
                object_label = "collections" if profile_metadata.get("db_vendor") == "mongodb" else "tables"
                sampled_objects = all_objects[:10]
                summary_objects = all_objects[:5]
                details.append(
                    f"Detected {profile_metadata.get('db_vendor', 'unknown')} / {profile_metadata.get('store_type', 'unknown')} with {len(all_objects)} {object_label}."
                )
                details.append(f"Schema scan target: {short_list(sampled_objects)}.")
                details.append(f"Compact summary target: {short_list(summary_objects)}.")
                details.append(
                    f"Signals checked: indexes ({profile_metadata.get('index_count', 'unknown')}), workload type ({profile_metadata.get('workload_type', 'unknown')}), JSON/nested fields."
                )

                set_step(steps, "Read database profile metadata", "done")
                set_step(steps, "Map schema objects and fields", "running")
                render_analysis_activity(activity_panel, steps, details, 35)

                schema_ddl = st.session_state.schema_ddl
                schema_summary = st.session_state.schema_summary
                profile_text = st.session_state.profile_text

                if not schema_ddl or not schema_summary or not profile_text:
                    schema_ddl = inspector.generate_database_schema_ddl()
                    details.append("Generated schema DDL with capped field/object scan for faster analysis.")
                    render_analysis_activity(activity_panel, steps, details, 48)

                    schema_summary = inspector.get_compact_schema_summary()
                    profile_text = inspector.get_database_profile()
                    st.session_state.schema_ddl = schema_ddl
                    st.session_state.schema_summary = schema_summary
                    st.session_state.profile_text = profile_text
                else:
                    details.append("Reused cached schema DDL, compact summary, and profile from this session.")

                set_step(steps, "Map schema objects and fields", "done")
                set_step(steps, "Build compact analysis context", "running")
                details.append(f"Prepared compact model context: schema summary {len(schema_summary)} chars, profile {len(profile_text)} chars.")
                render_analysis_activity(activity_panel, steps, details, 62)

                set_step(steps, "Build compact analysis context", "done")
            except Exception as e:
                st.error(f"Failed to introspect schema: {e}")
                st.session_state.generate_report = False
                st.stop()

            with st.expander("View Extracted Schema"):
                st.code(st.session_state.schema_ddl or schema_ddl, language="sql")

            report = None
            cache_hit = False
            bypass_cache = st.session_state.get("bypass_cache", False)

            # Check Redis Cache
            redis_client = None
            if not bypass_cache:
                try:
                    redis_client = get_redis_client(raise_exceptions=True)
                    if redis_client:
                        cache_key = get_report_cache_key(st.session_state.schema_ddl or schema_ddl, model_name, run_agentic)
                        details.append(f"Querying Redis cache with key prefix: {cache_key[:35]}...")
                        cached_data = redis_client.get(cache_key)
                        if cached_data:
                            report = DataEngineeringReport.model_validate_json(cached_data)
                            cache_hit = True
                            details.append("Cache hit! Found cached report in Redis.")
                        else:
                            details.append("Cache miss. Redis query returned no data.")
                    else:
                        details.append("Redis caching skipped (REDIS_HOST not set).")
                except Exception as cache_err:
                    details.append(f"Redis cache check failed: {cache_err}")
            else:
                details.append("Bypassing Redis cache on user request to regenerate & refine.")
                try:
                    redis_client = get_redis_client()
                except Exception:
                    pass

            if cache_hit and report:
                set_step(steps, "Generating database report", "done")
                set_step(steps, "Render final report", "running")
                details.append("Found cached report in Redis. Loading instantly.")
                render_analysis_activity(activity_panel, steps, details, 92)
                time.sleep(0.5)

                st.session_state.report = report
                st.session_state.chat_history = []
                st.session_state.generate_report = False
                st.session_state.scroll_to_top = True
                st.session_state.current_model = model_name
                st.session_state.current_mode = run_agentic

                set_step(steps, "Render final report", "done")
                render_analysis_activity(activity_panel, steps, details, 100)
                st.success("Analysis complete (loaded from Redis cache).")
                time.sleep(0.5)
                st.rerun()
            else:
                try:
                    set_step(steps, "Generating database report", "running")
                    details.append(f"Sent request to model: {model_name}. Waiting for detailed markdown report.")
                    render_analysis_activity(activity_panel, steps, details, 75)

                    agent = DEArchitectAgent(model_name=model_name)

                    # Create a placeholder for agent streaming
                    agent_output_placeholder = st.empty()
                    with agent_output_placeholder.container():
                        if run_agentic:
                            st.info("Agent is autonomously investigating the database. This may take a few minutes...")
                        else:
                            st.info("Compiling fast database architecture analysis...")
                        
                        # Fetch previous report if refinement was requested
                        prev_report = st.session_state.get("previous_report_for_refinement", None)
                        if prev_report:
                            st.info("🔄 Refining and improving based on the previous report...")
                        
                        # We pass the inspector and the previous report so the agent can build on it
                        report = agent.analyze_schema(
                            profile_text, 
                            schema_summary, 
                            profile_metadata, 
                            inspector, 
                            run_agentic=run_agentic,
                            previous_report=prev_report
                        )
                        
                        # Clean up refinement state
                        st.session_state.previous_report_for_refinement = None
                        st.session_state.bypass_cache = False
                    agent_output_placeholder.empty() # Clear the info box when done

                    set_step(steps, "Generating database report", "done")
                    set_step(steps, "Render final report", "running")
                    details.append("Received structured report: summary, profile, issues, actions, reasoning, validation, implementation, risks.")
                    render_analysis_activity(activity_panel, steps, details, 92)

                    st.session_state.report = report
                    st.session_state.chat_history = []
                    st.session_state.generate_report = False
                    st.session_state.scroll_to_top = True
                    st.session_state.current_model = model_name
                    st.session_state.current_mode = run_agentic

                    # Store in Redis Cache
                    if redis_client:
                        try:
                            cache_key = get_report_cache_key(st.session_state.schema_ddl or schema_ddl, model_name, run_agentic)
                            ttl = int(os.getenv("REDIS_TTL", 86400))
                            redis_client.setex(cache_key, ttl, report.model_dump_json())
                            details.append("Saved generated report to Redis cache.")
                        except Exception as cache_save_err:
                            details.append(f"Could not save to Redis cache: {cache_save_err}")

                    set_step(steps, "Render final report", "done")
                    render_analysis_activity(activity_panel, steps, details, 100)
                    st.success("Analysis complete.")
                    time.sleep(0.5)
                    st.rerun()
                except Exception as e:
                    st.error(f"Error generating report: {e}")
                    st.session_state.generate_report = False

# Render Report and Chat UI if report exists
# Render Report and Chat UI if report exists
if st.session_state.report:
    st.markdown('<div class="scroll-to-top-btn" id="dynamic-scroll-btn" style="opacity: 0; pointer-events: none;"><span>↑ Scroll to Top</span></div>', unsafe_allow_html=True)
    
    # Hidden button for toggling assistant visibility
    if st.button("Toggle Assistant Drawer", key="toggle_drawer_btn"):
        new_state = not st.session_state.get("chat_expanded", False)
        st.session_state.chat_expanded = new_state
        if new_state:
            st.session_state.scroll_to_bottom = True
        st.rerun()
    
    # Custom HTML floating assistant trigger button in top-right
    btn_class = "assistant-trigger-btn active" if st.session_state.get("chat_expanded") else "assistant-trigger-btn"
    mascot_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assistant_mascot.png")
    mascot_base64 = get_image_base64(mascot_path)
    mascot_img = f'<img src="data:image/png;base64,{mascot_base64}" style="width: 58px; height: 58px; object-fit: contain;" />' if mascot_base64 else "🤖"
    st.markdown(f'<div class="{btn_class}">{mascot_img}<span class="assistant-trigger-text">Ask AI</span></div>', unsafe_allow_html=True)

    render_report(st.session_state.report)
    
    # Conditionally render the chat block at the bottom of the page
    if st.session_state.get("chat_expanded"):
        st.markdown("---")
        st.header("💬 Chat with your Database Architect", anchor=False)
        st.markdown("Ask follow-up questions about the architecture, get specific SQL queries, or request deeper analysis on specific tables.")
        
        # 1. Render chat history
        for index, msg in enumerate(st.session_state.chat_history):
            with st.chat_message(msg["role"]):
                if st.session_state.get("scroll_to_index") == index:
                    st.markdown(f'<div id="scroll-target-{index}"></div>', unsafe_allow_html=True)
                    import streamlit.components.v1 as components
                    components.html(f"""
                    <script>
                        setTimeout(function() {{
                            var el = window.parent.document.getElementById("scroll-target-{index}");
                            if (el) {{
                                el.scrollIntoView({{behavior: "smooth", block: "start"}});
                            }}
                        }}, 150);
                    </script>
                    """, height=0)
                    st.session_state.scroll_to_index = None
                render_text_with_mermaid(msg["content"])
                
        # 2. Define placeholder for the AI thinking spinner
        spinner_placeholder = st.empty()
        
        # 3. Chat input
        prompt = st.chat_input("Ask a question about the database...")
        
        # 4. Process new prompt
        if prompt:
            # Append human message to history
            st.session_state.chat_history.append({"role": "human", "content": prompt})
            # Set generation flag
            st.session_state.generate_ai_response = True
            st.rerun()
            
        # 5. Check if we need to generate AI response
        if st.session_state.get("generate_ai_response"):
            with spinner_placeholder:
                with st.chat_message("ai"):
                    with st.spinner("Thinking..."):
                        try:
                            agent = DEArchitectAgent(model_name=model_name)
                            report_summary = st.session_state.report.executive_summary
                            
                            response_text = agent.answer_question(
                                schema_text=st.session_state.schema_ddl,
                                report_summary=report_summary,
                                question=st.session_state.chat_history[-1]["content"],
                                chat_history=st.session_state.chat_history[:-1]
                            )
                            render_text_with_mermaid(response_text)
                            st.session_state.chat_history.append({"role": "ai", "content": response_text})
                            st.session_state.scroll_to_index = len(st.session_state.chat_history) - 2
                        except Exception as e:
                            st.error(f"Error answering question: {e}")
                         # Force scroll/bind manager and title lock
import streamlit.components.v1 as components
scroll_action = "none"
if st.session_state.get("scroll_to_top"):
    scroll_action = "top"
    st.session_state.scroll_to_top = False

js_manager = f"""
<script>
    (function(){{
        try {{
            var iframes = window.parent.document.querySelectorAll('iframe');
            for (var i = 0; i < iframes.length; i++) {{
                if (iframes[i].contentWindow === window) {{
                    var el = iframes[i];
                    if (el) {{
                        el.style.setProperty('display', 'none', 'important');
                        el.style.setProperty('height', '0', 'important');
                        el.style.setProperty('min-height', '0', 'important');
                    }}
                    var p1 = el ? el.parentElement : null;
                    if (p1) {{
                        p1.style.setProperty('display', 'none', 'important');
                        p1.style.setProperty('height', '0', 'important');
                        p1.style.setProperty('min-height', '0', 'important');
                        p1.style.setProperty('margin', '0', 'important');
                        p1.style.setProperty('padding', '0', 'important');
                        p1.style.setProperty('border', 'none', 'important');
                        p1.style.setProperty('box-shadow', 'none', 'important');
                        p1.style.setProperty('background', 'transparent', 'important');
                        p1.style.setProperty('background-color', 'transparent', 'important');
                    }}
                    break;
                }}
            }}
        }} catch(e) {{}}

        var doc = window.parent.document || document;
        var win = window.parent || window;

        doc.title = "DE Buddy";
        document.title = "DE Buddy";
        if (!win._titleInterval) {{
            win._titleInterval = setInterval(function() {{
                if (doc.title !== "DE Buddy") doc.title = "DE Buddy";
                if (document.title !== "DE Buddy") document.title = "DE Buddy";
            }}, 200);
        }}

        function scrollToTop() {{
            try {{
                var main = doc.querySelector('.main') || document.querySelector('.main');
                var bc = doc.querySelector('.block-container') || document.querySelector('.block-container');
                if (main) main.scrollTop = 0;
                if (bc) bc.scrollTop = 0;
                win.scrollTo({{top: 0, behavior: 'smooth'}});
                window.scrollTo({{top: 0, behavior: 'smooth'}});
            }} catch(e) {{}}
        }}

        function bindTrigger() {{
            try {{
                var trig = document.querySelector('.assistant-trigger-btn') || doc.querySelector('.assistant-trigger-btn');
                if (trig && !trig.hasAttribute('data-bound')) {{
                    trig.setAttribute('data-bound', 'true');
                    trig.addEventListener('click', function() {{
                        var btn = document.querySelector('button[data-testid="stBaseButton-toggle_drawer_btn"]') ||
                                  doc.querySelector('button[data-testid="stBaseButton-toggle_drawer_btn"]') ||
                                  Array.from(document.querySelectorAll('button')).find(function(el) {{
                                      return el.textContent.trim() === 'Toggle Assistant Drawer';
                                  }}) ||
                                  Array.from(doc.querySelectorAll('button')).find(function(el) {{
                                      return el.textContent.trim() === 'Toggle Assistant Drawer';
                                  }});
                        if (btn) btn.click();
                    }});
                }}
            }} catch(e) {{}}
        }}

        function bindScroll() {{
            try {{
                var sbtn = document.querySelector('.scroll-to-top-btn') || doc.querySelector('.scroll-to-top-btn');
                if (sbtn && !sbtn.hasAttribute('data-bound-scroll')) {{
                    sbtn.setAttribute('data-bound-scroll', 'true');
                    sbtn.addEventListener('click', function() {{
                        scrollToTop();
                        setTimeout(upd, 100);
                        setTimeout(upd, 350);
                    }});

                    function upd() {{
                        var main = doc.querySelector('.main') || document.querySelector('.main');
                        var bc = doc.querySelector('.block-container') || document.querySelector('.block-container');
                        var top = Math.max(
                            win.pageYOffset || 0,
                            window.pageYOffset || 0,
                            doc.documentElement.scrollTop || 0,
                            document.documentElement.scrollTop || 0,
                            main ? main.scrollTop : 0,
                            bc ? bc.scrollTop : 0
                        );
                        if (top < 300) {{
                            sbtn.style.setProperty('opacity', '0', 'important');
                            sbtn.style.setProperty('pointer-events', 'none', 'important');
                        }} else {{
                            sbtn.style.setProperty('opacity', '1', 'important');
                            sbtn.style.setProperty('pointer-events', 'auto', 'important');
                            sbtn.innerHTML = '<span>↑ Scroll to Top</span>';
                        }}
                    }}

                    win.addEventListener('scroll', upd, true);
                    window.addEventListener('scroll', upd, true);
                    doc.addEventListener('scroll', upd, true);
                    document.addEventListener('scroll', upd, true);
                    setInterval(upd, 500);
                    upd();
                }}
            }} catch(e) {{}}
        }}

        bindTrigger();
        bindScroll();
        var id = setInterval(function() {{
            bindTrigger();
            bindScroll();
        }}, 500);

        var action = "{scroll_action}";
        if (action === "top") {{
            scrollToTop();
            var count = 0;
            var tid = setInterval(function() {{
                scrollToTop();
                count++;
                if (count > 30) {{
                    clearInterval(tid);
                }}
            }}, 50);
        }}
    }})()
</script>
"""

components.html(js_manager, height=0)
