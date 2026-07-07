from fastapi import FastAPI, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse, FileResponse
from pydantic import BaseModel
import os
import sys
import base64
import redis
import hashlib
import json
import logging
import io
import urllib.request
from typing import List, Optional, Dict, Any

# Ensure imports from same directory
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv
load_dotenv()

from database_inspector import DatabaseInspector
from agent_core import DEArchitectAgent, DataEngineeringReport
from pdf_generator import generate_report_pdf

# Set up logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("de-buddy-api")

app = FastAPI(title="DE Buddy API")

# Enable CORS for React development server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # During development we allow all origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/logo")
def get_logo():
    logo_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logo.png")
    if os.path.exists(logo_path):
        return FileResponse(logo_path, media_type="image/png")
    raise HTTPException(status_code=404, detail="Logo not found")

@app.get("/api/mascot")
def get_mascot():
    mascot_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assistant_mascot.png")
    if os.path.exists(mascot_path):
        return FileResponse(mascot_path, media_type="image/png")
    raise HTTPException(status_code=404, detail="Mascot not found")

@app.get("/api/wallpaper")
def get_wallpaper():
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    wallpaper_path = os.path.join(base_dir, "de_buddy_wallpaper.png")
    if os.path.exists(wallpaper_path):
        return FileResponse(wallpaper_path, media_type="image/png")
    raise HTTPException(status_code=404, detail="Wallpaper not found")


# Helper functions for dynamic models list (copied from app.py to avoid streamlit import side-effects)
def fetch_openrouter_models() -> list:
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

# Redis connection helpers
redis_host = os.getenv("REDIS_HOST")
redis_port = int(os.getenv("REDIS_PORT", 6379))
redis_password = os.getenv("REDIS_PASSWORD", None)

def get_redis_client():
    if not redis_host:
        return None
    try:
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
    except Exception:
        return None

def get_report_cache_key(schema_ddl: str, model_name: str, run_agentic: bool) -> str:
    ddl_str = schema_ddl or ""
    unique_str = f"ddl:{ddl_str}|model:{model_name}|agentic:{run_agentic}"
    ddl_hash = hashlib.sha256(unique_str.encode("utf-8")).hexdigest()
    return f"de_buddy:report_v3:{ddl_hash}"

# Pydantic models for API request validation
class ConnectRequest(BaseModel):
    db_uri: str

class GenerateReportRequest(BaseModel):
    db_uri: str
    model_name: str
    run_agentic: bool = False
    bypass_cache: bool = False

class SchemaDiffRequest(BaseModel):
    db_uri: str

class AnalyzeQueryRequest(BaseModel):
    db_uri: str
    model_name: str
    query: str

class ChatRequest(BaseModel):
    model_name: str
    schema_ddl: str
    report_summary: str
    question: str
    chat_history: List[Dict[str, str]]

@app.get("/api/models")
def get_models():
    try:
        openrouter_fetched = fetch_openrouter_models()
    except Exception:
        openrouter_fetched = []
        
    if not openrouter_fetched:
        openrouter_fetched = [
            "openrouter/meta-llama/llama-3.3-70b-instruct:free",
            "openrouter/qwen/qwen3-coder:free",
            "openrouter/nvidia/nemotron-3-ultra-550b-a55b:free",
            "openrouter/google/gemma-4-26b-a4b-it:free",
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
            
    models_list = [{"id": m, "name": format_model_name(m)} for m in all_models]
    return {"models": models_list}

@app.post("/api/connect")
def connect_db(req: ConnectRequest):
    try:
        logger.info(f"Connecting to database with URI: {req.db_uri[:20]}...")
        inspector = DatabaseInspector(req.db_uri)
        schema_ddl = inspector.generate_database_schema_ddl()
        schema_summary = inspector.get_compact_schema_summary()
        profile_text = inspector.get_database_profile()
        profile_metadata = inspector.get_profile_metadata()
        all_objects = inspector.get_all_table_names()
        
        # Gather metrics for Dashboard Charts (Feature 6)
        object_metrics = []
        for obj_name in all_objects:
            try:
                details = inspector.get_table_details(obj_name)
                # MongoDB collections have "fields", SQL tables have "columns"
                field_count = len(details.get("fields", []) or details.get("columns", []))
                # Row count might be in details if it's MongoDB, or we might not have it for SQL easily without a count query.
                # database_inspector.py adds "row_count" to mongo details. 
                row_count = details.get("row_count", 0)
                if row_count == "unknown":
                    row_count = 0
                object_metrics.append({
                    "name": obj_name,
                    "columns": field_count,
                    "rows": row_count
                })
            except Exception:
                pass
        
        return {
            "success": True,
            "schema_ddl": schema_ddl,
            "schema_summary": schema_summary,
            "profile_text": profile_text,
            "profile_metadata": profile_metadata,
            "all_objects": all_objects,
            "object_metrics": object_metrics
        }
    except Exception as e:
        logger.error(f"Database connection error: {e}")
        raise HTTPException(status_code=400, detail=str(e))

@app.post("/api/generate-report")
def generate_report(req: GenerateReportRequest):
    try:
        # Connect to get schema parameters
        inspector = DatabaseInspector(req.db_uri)
        schema_ddl = inspector.generate_database_schema_ddl()
        schema_summary = inspector.get_compact_schema_summary()
        profile_text = inspector.get_database_profile()
        profile_metadata = inspector.get_profile_metadata()
        
        redis_client = get_redis_client()
        if redis_client and not req.bypass_cache:
            cache_key = get_report_cache_key(schema_ddl, req.model_name, req.run_agentic)
            cached_data = redis_client.get(cache_key)
            if cached_data:
                logger.info("Found cached report in Redis.")
                return {
                    "success": True,
                    "cached": True,
                    "report": json.loads(cached_data),
                    "schema_ddl": schema_ddl
                }
        
        logger.info(f"Generating database report using model: {req.model_name}...")
        agent = DEArchitectAgent(model_name=req.model_name)
        report = agent.analyze_schema(
            profile_text,
            schema_summary,
            profile_metadata,
            inspector,
            run_agentic=req.run_agentic
        )
        
        report_json = report.model_dump()
        
        if redis_client:
            try:
                cache_key = get_report_cache_key(schema_ddl, req.model_name, req.run_agentic)
                ttl = int(os.getenv("REDIS_TTL", 86400))
                redis_client.setex(cache_key, ttl, report.model_dump_json())
                logger.info("Saved new report to Redis cache.")
            except Exception as cache_err:
                logger.warning(f"Failed to cache report in Redis: {cache_err}")
                
        return {
            "success": True,
            "cached": False,
            "report": report_json,
            "schema_ddl": schema_ddl
        }
    except Exception as e:
        logger.error(f"Report generation error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/chat")
def chat_answer(req: ChatRequest):
    try:
        logger.info(f"Processing follow-up assistant question using model: {req.model_name}...")
        agent = DEArchitectAgent(model_name=req.model_name)
        response_text = agent.answer_question(
            schema_text=req.schema_ddl,
            report_summary=req.report_summary,
            question=req.question,
            chat_history=req.chat_history
        )
        return {
            "success": True,
            "answer": response_text
        }
    except Exception as e:
        logger.error(f"AI Chat error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/export-pdf")
def export_pdf(report_data: Dict[str, Any]):
    try:
        logger.info("Generating PDF for report...")
        report_obj = DataEngineeringReport(**report_data)
        pdf_bytes = generate_report_pdf(report_obj)
        
        # Stream the PDF bytes back to the client
        return StreamingResponse(
            io.BytesIO(pdf_bytes),
            media_type="application/pdf",
            headers={"Content-Disposition": "attachment; filename=de-buddy-report.pdf"}
        )
    except Exception as e:
        logger.error(f"PDF export error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

import hashlib
import json
import os

SCHEMA_HISTORY_FILE = os.path.join(os.path.dirname(__file__), "schema_history.json")

@app.post("/api/schema-diff")
def schema_diff(req: SchemaDiffRequest):
    try:
        inspector = DatabaseInspector(req.db_uri)
        all_objects = inspector.get_all_table_names()
        
        current_state = {}
        for obj in all_objects:
            details = inspector.get_table_details(obj)
            fields = details.get("fields", []) or details.get("columns", [])
            current_state[obj] = [f["name"] for f in fields]

        uri_hash = hashlib.md5(req.db_uri.encode()).hexdigest()
        
        history = {}
        if os.path.exists(SCHEMA_HISTORY_FILE):
            with open(SCHEMA_HISTORY_FILE, "r") as f:
                try:
                    history = json.load(f)
                except Exception:
                    pass

        old_state = history.get(uri_hash)
        
        diff_result = {
            "has_history": old_state is not None,
            "added_tables": [],
            "removed_tables": [],
            "added_columns": {},
            "removed_columns": {}
        }

        if old_state is not None:
            old_tables = set(old_state.keys())
            new_tables = set(current_state.keys())
            
            diff_result["added_tables"] = list(new_tables - old_tables)
            diff_result["removed_tables"] = list(old_tables - new_tables)
            
            for table in new_tables.intersection(old_tables):
                old_cols = set(old_state[table])
                new_cols = set(current_state[table])
                added = list(new_cols - old_cols)
                removed = list(old_cols - new_cols)
                if added:
                    diff_result["added_columns"][table] = added
                if removed:
                    diff_result["removed_columns"][table] = removed

        # Save new state
        history[uri_hash] = current_state
        with open(SCHEMA_HISTORY_FILE, "w") as f:
            json.dump(history, f, indent=2)

        return diff_result
    except Exception as e:
        logger.error(f"Schema diff error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/analyze-query")
def analyze_query(req: AnalyzeQueryRequest):
    try:
        inspector = DatabaseInspector(req.db_uri)
        explain_output = ""
        
        if inspector.db_vendor == "mongodb":
            explain_output = "Query analyzer via EXPLAIN is currently only supported for SQL databases in this interface. For MongoDB, please use the native db.collection.explain() method."
        else:
            from sqlalchemy import text
            with inspector.engine.connect() as conn:
                # Add EXPLAIN prefix if not present
                query = req.query.strip()
                if not query.lower().startswith("explain"):
                    # For postgres, EXPLAIN ANALYZE is better but requires execution. We'll stick to EXPLAIN for safety
                    query = f"EXPLAIN {query}"
                
                result = conn.execute(text(query)).fetchall()
                explain_output = "\n".join([str(row) for row in result])
                
        agent = DEArchitectAgent(req.model_name)
        analysis = agent.analyze_query_plan(req.query, explain_output)
        
        return {
            "success": True,
            "explain_output": explain_output,
            "analysis": analysis
        }
    except Exception as e:
        logger.error(f"Query analysis error: {e}")
        raise HTTPException(status_code=500, detail=str(e))

# Serve static assets from React production build folder
from fastapi.staticfiles import StaticFiles

react_build_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "dist")

if os.path.exists(react_build_path):
    # Mount assets folder for static JS/CSS files
    assets_path = os.path.join(react_build_path, "assets")
    if os.path.exists(assets_path):
        app.mount("/assets", StaticFiles(directory=assets_path), name="assets")
        logger.info("Mounted static assets directory.")
        
    # Catch-all endpoint to serve index.html for React SPA
    @app.get("/{catchall:path}")
    def read_index(catchall: str):
        # Ignore API calls so they fallback correctly to 404
        if catchall.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        index_file = os.path.join(react_build_path, "index.html")
        if os.path.exists(index_file):
            return FileResponse(index_file)
        raise HTTPException(status_code=404, detail="Index file not found")

