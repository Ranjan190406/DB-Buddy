import os
import sys
import json
import logging
from datetime import datetime
import argparse
from dotenv import load_dotenv

# Ensure src directory is in path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from database_inspector import DatabaseInspector
from agent_core import DEArchitectAgent

# Set up logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(os.path.join(os.path.dirname(os.path.abspath(__file__)), "background_worker.log"), encoding="utf-8")
    ]
)
logger = logging.getLogger("background_worker")

STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema_state.json")

def get_schema_state(inspector: DatabaseInspector) -> dict:
    state = {}
    tables = inspector.get_all_table_names()
    for t in tables:
        details = inspector.get_table_details(t)
        if inspector.db_vendor == "mongodb":
            fields = [{"name": f["name"], "type": f["type"], "nullable": f["nullable"]} for f in details.get("fields", [])]
            indexes = [{"name": idx["name"], "keys": str(idx["keys"]), "unique": idx.get("unique", False)} for idx in details.get("indexes", [])]
            state[t] = {
                "fields": fields,
                "indexes": indexes,
                "row_count": details.get("row_count")
            }
        else:
            cols = [{"name": col["name"], "type": str(col["type"]), "nullable": col["nullable"]} for col in details.get("columns", [])]
            pks = details.get("primary_key", {})
            fks = [{"constrained_columns": fk.get("constrained_columns"), "referred_table": fk.get("referred_table"), "referred_columns": fk.get("referred_columns")} for fk in details.get("foreign_keys", [])]
            indexes = [{"name": idx.get("name"), "unique": idx.get("unique", False), "column_names": idx.get("column_names", [])} for idx in details.get("indexes", [])]
            state[t] = {
                "columns": cols,
                "primary_key": pks,
                "foreign_keys": fks,
                "indexes": indexes,
                "row_count": details.get("row_count")
            }
    return state

def diff_schema_states(old_state: dict, new_state: dict, db_vendor: str) -> list:
    diffs = []
    
    # Tables/Collections added or dropped
    old_tables = set(old_state.keys())
    new_tables = set(new_state.keys())
    
    added_tables = new_tables - old_tables
    dropped_tables = old_tables - new_tables
    
    for t in added_tables:
        diffs.append(f"Added table/collection: '{t}'")
    for t in dropped_tables:
        diffs.append(f"Dropped table/collection: '{t}'")
        
    common_tables = old_tables & new_tables
    for t in common_tables:
        old_t = old_state[t]
        new_t = new_state[t]
        
        # Columns / Fields
        if db_vendor == "mongodb":
            old_fields = {f["name"]: f for f in old_t.get("fields", [])}
            new_fields = {f["name"]: f for f in new_t.get("fields", [])}
            
            # Added/dropped fields
            for f_name in set(new_fields.keys()) - set(old_fields.keys()):
                diffs.append(f"In collection '{t}': Added field '{f_name}' (type: {new_fields[f_name]['type']})")
            for f_name in set(old_fields.keys()) - set(new_fields.keys()):
                diffs.append(f"In collection '{t}': Dropped field '{f_name}'")
                
            # Modified fields
            for f_name in set(old_fields.keys()) & set(new_fields.keys()):
                if old_fields[f_name]["type"] != new_fields[f_name]["type"]:
                    diffs.append(f"In collection '{t}': Modified field '{f_name}' type from {old_fields[f_name]['type']} to {new_fields[f_name]['type']}")
        else:
            old_cols = {c["name"]: c for c in old_t.get("columns", [])}
            new_cols = {c["name"]: c for c in new_t.get("columns", [])}
            
            # Added/dropped columns
            for c_name in set(new_cols.keys()) - set(old_cols.keys()):
                diffs.append(f"In table '{t}': Added column '{c_name}' (type: {new_cols[c_name]['type']})")
            for c_name in set(old_cols.keys()) - set(new_cols.keys()):
                diffs.append(f"In table '{t}': Dropped column '{c_name}'")
                
            # Modified columns
            for c_name in set(old_cols.keys()) & set(new_cols.keys()):
                old_c = old_cols[c_name]
                new_c = new_cols[c_name]
                if old_c["type"] != new_c["type"] or old_c["nullable"] != new_c["nullable"]:
                    diffs.append(f"In table '{t}': Modified column '{c_name}' (type: {old_c['type']}->{new_c['type']}, nullable: {old_c['nullable']}->{new_c['nullable']})")
                    
        # Indexes
        old_indexes = {idx["name"]: idx for idx in old_t.get("indexes", []) if idx.get("name")}
        new_indexes = {idx["name"]: idx for idx in new_t.get("indexes", []) if idx.get("name")}
        
        for idx_name in set(new_indexes.keys()) - set(old_indexes.keys()):
            diffs.append(f"In table/collection '{t}': Created index '{idx_name}'")
        for idx_name in set(old_indexes.keys()) - set(new_indexes.keys()):
            diffs.append(f"In table/collection '{t}': Dropped index '{idx_name}'")
            
    return diffs

def simulate_notification(diffs: list, report: any, db_name: str, db_vendor: str):
    logger.info("🔔 Generating notification payload...")
    
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    payload = {
        "timestamp": timestamp,
        "database": db_name,
        "vendor": db_vendor,
        "schema_changes": diffs,
        "critical_issues": [],
        "recommended_actions": []
    }
    
    if report:
        payload["critical_issues"] = report.key_issues
        payload["recommended_actions"] = report.recommended_actions
        payload["executive_summary"] = report.executive_summary
        
    notification_log_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "monitoring_notifications.log")
    
    with open(notification_log_path, "a", encoding="utf-8") as f:
        f.write(f"\n=== NOTIFICATION EVENT - {timestamp} ===\n")
        f.write(json.dumps(payload, indent=2))
        f.write("\n==========================================\n")
        
    logger.info(f"✨ Simulated notification logged to: {notification_log_path}")
    
    # Print a beautiful console display of the simulated notification
    print("\n" + "="*70)
    print(f"📢 SIMULATED WEBHOOK NOTIFICATION (SLACK/EMAIL)")
    print(f"Timestamp: {timestamp}")
    print(f"Database:  {db_name} ({db_vendor})")
    print("="*70)
    if diffs:
        print("\n🔍 Schema Changes Detected:")
        for diff in diffs:
            print(f"  • {diff}")
    else:
        print("\n🔍 Schema Changes: None")
        
    if report:
        print("\n🚨 Key Issues Identified by Agent Network:")
        for issue in report.key_issues:
            print(f"  • {issue}")
            
        print("\n🛠️ Recommended Actions:")
        for action in report.recommended_actions:
            print(f"  • {action}")
    print("="*70 + "\n")

def main():
    parser = argparse.ArgumentParser(description="DE Buddy Standalone Background Monitoring Worker")
    parser.add_argument("--db-uri", type=str, help="Database connection URI to scan")
    parser.add_argument("--model", type=str, default="gemini-flash-latest", help="Model name to use for analysis")
    parser.add_argument("--force-agent", action="store_true", help="Force running agent analysis even if no schema changes are detected")
    args = parser.parse_args()

    load_dotenv()
    
    # 1. Establish database connection
    db_uri = args.db_uri or os.environ.get("DATABASE_URI") or os.environ.get("DATABASE_URL") or os.environ.get("MONITOR_DATABASE_URI")
    if not db_uri:
        db_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "sample.db"))
        db_uri = f"sqlite:///{db_path}"
        logger.info(f"No database URI found. Using local sample sqlite: {db_uri}")
    else:
        # Hide password in logs if present
        safe_uri = db_uri
        if "@" in db_uri:
            prefix, rest = db_uri.split("@", 1)
            if ":" in prefix:
                proto_user = prefix.rsplit(":", 1)[0]
                safe_uri = f"{proto_user}:***@{rest}"
        logger.info(f"Connecting to database: {safe_uri}")

    try:
        inspector = DatabaseInspector(db_uri)
    except Exception as e:
        logger.error(f"Failed to initialize DatabaseInspector: {e}")
        sys.exit(1)

    profile_metadata = inspector.get_profile_metadata()
    db_vendor = profile_metadata.get("db_vendor", "unknown")
    db_name = profile_metadata.get("db_name", "unknown")

    # 2. Scan schema and load previous state
    logger.info("Scanning current database schema...")
    current_state = get_schema_state(inspector)

    old_state = None
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r", encoding="utf-8") as f:
                old_state = json.load(f)
            logger.info("Loaded previous schema state.")
        except Exception as e:
            logger.warning(f"Failed to read previous state file: {e}")

    diffs = []
    if old_state is not None:
        logger.info("Comparing schema with previous state...")
        diffs = diff_schema_states(old_state, current_state, db_vendor)
    else:
        logger.info("No previous schema state file found. This is the initial run.")

    # Save current state for next comparison
    try:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(current_state, f, indent=2)
        logger.info("Saved current schema state.")
    except Exception as e:
        logger.warning(f"Failed to write state file: {e}")

    # 3. Determine if we need to run Agent Network analysis
    run_agent = False
    if diffs:
        logger.info(f"Schema changes detected: {len(diffs)} changes found. Running Agent assessment...")
        run_agent = True
    elif args.force_agent:
        logger.info("No schema changes detected, but --force-agent is set. Running Agent assessment...")
        run_agent = True
    elif old_state is None:
        logger.info("Initial run. Running Agent assessment to build initial profile...")
        run_agent = True
    else:
        logger.info("No schema changes detected. Skipping agent assessment (use --force-agent to override).")

    report = None
    if run_agent:
        logger.info(f"Initializing agent network using model: {args.model}...")
        try:
            agent = DEArchitectAgent(model_name=args.model)
            schema_summary = inspector.get_compact_schema_summary()
            profile_text = inspector.get_database_profile()
            
            logger.info("Executing Multi-Agent Assessment flow...")
            report = agent.analyze_schema(profile_text, schema_summary, profile_metadata, inspector)
            logger.info("Agent assessment completed successfully.")
        except Exception as e:
            logger.error(f"Error running agent analysis: {e}")
            # Continue so we can log whatever we have
            
    # 4. Trigger Webhook/Notification if changes were found or issues flagged
    if diffs or (report and report.key_issues):
        simulate_notification(diffs, report, db_name, db_vendor)
    else:
        logger.info("No schema changes or critical agent warnings to notify.")

if __name__ == "__main__":
    main()
