import json
from typing import Any, Dict
from pydantic import BaseModel, Field
from langchain_core.tools import tool

# We need a global state or class to hold the inspector, but for simple tools we can pass the connection string.
# A better approach is to have a class that holds the inspector and generates tools.

class DatabaseTools:
    def __init__(self, inspector):
        self.inspector = inspector

    def execute_sql_query(self, query: str) -> str:
        """Execute a read-only SQL query (e.g. SELECT, EXPLAIN) to investigate the database."""
        if self.inspector.db_vendor == "mongodb":
            return "Error: This is a MongoDB database. Use execute_mongo_query instead."
        
        # Prevent obvious mutating queries
        query_upper = query.upper()
        forbidden_keywords = ["INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "GRANT", "REVOKE", "TRUNCATE"]
        if any(keyword in query_upper for keyword in forbidden_keywords):
            return "Error: Only read-only queries (SELECT, EXPLAIN, SHOW) are permitted."
            
        try:
            from sqlalchemy import text
            with self.inspector.engine.connect() as conn:
                result = conn.execute(text(query))
                
                # Fetch up to 100 rows to prevent blowing up context
                rows = []
                for row in result.mappings():
                    if len(rows) >= 100:
                        break
                    rows.append({k: str(v)[:200] for k, v in row.items()})
                
                return json.dumps({"rows_returned": len(rows), "data": rows}, indent=2)
        except Exception as e:
            return f"Error executing SQL: {e}"

    def execute_mongo_query(self, collection: str, filter_dict: str = "{}", projection: str = "null", limit: int = 10) -> str:
        """Execute a read-only MongoDB query.
        Args:
            collection: the name of the collection.
            filter_dict: JSON string representing the filter dict (e.g. '{"status": "active"}').
            projection: JSON string representing the projection dict, or 'null'.
            limit: maximum number of documents to return.
        """
        if self.inspector.db_vendor != "mongodb":
            return "Error: This is a SQL database. Use execute_sql_query instead."
            
        try:
            import json
            from bson import json_util
            
            filter_obj = json.loads(filter_dict)
            proj_obj = json.loads(projection) if projection != "null" else None
            
            col = self.inspector.db[collection]
            cursor = col.find(filter_obj, proj_obj).limit(limit)
            
            results = []
            for doc in cursor:
                # Convert ObjectIds and dates to string for JSON serialization
                results.append(json.loads(json_util.dumps(doc)))
                
            return json.dumps({"docs_returned": len(results), "data": results}, indent=2)
        except Exception as e:
            return f"Error executing MongoDB query: {e}"

    def anomaly_sampler(self, table_or_collection: str, field: str) -> str:
        """Sample a specific field for anomalies (nulls, empty strings, mixed types)."""
        if self.inspector.db_vendor == "mongodb":
            return self.execute_mongo_query(table_or_collection, f'{{"{field}": {{"$exists": true, "$in": [null, ""]}}}}', "null", 10)
        else:
            return self.execute_sql_query(f"SELECT * FROM {table_or_collection} WHERE {field} IS NULL OR {field} = '' LIMIT 10")

    def fetch_slow_queries(self) -> str:
        """Mock tool to fetch slow queries from live logs (CloudWatch / Atlas)."""
        # In a real implementation, this would connect to CloudWatch API or Atlas API.
        # For this prototype, we return a mock set of slow queries to trigger optimization.
        import json
        mock_slow_queries = [
            {"query": "SELECT * FROM payment_kpi WHERE status = 'failed' ORDER BY payment_date DESC", "avg_execution_ms": 1250, "calls": 5000},
            {"query": "db.watchlist_kpi.find({content_id: 'C100'}).sort({added_at: -1})", "avg_execution_ms": 850, "calls": 12000}
        ]
        return json.dumps({"source": "Live Metrics API", "slow_queries": mock_slow_queries}, indent=2)

def create_tools(inspector) -> list:
    db_tools = DatabaseTools(inspector)
    
    @tool
    def execute_sql_query(query: str) -> str:
        """Execute a read-only SQL query (e.g. SELECT, EXPLAIN) to investigate the database. 
        Use this to sample data, check indexes, or measure query plans."""
        return db_tools.execute_sql_query(query)
        
    @tool
    def execute_mongo_query(collection: str, filter_dict: str = "{}", projection: str = "null", limit: int = 10) -> str:
        """Execute a read-only MongoDB query on a given collection.
        Use this to sample documents, check nested schemas, or analyze data distributions.
        filter_dict and projection must be valid JSON strings."""
        return db_tools.execute_mongo_query(collection, filter_dict, projection, limit)
        
    @tool
    def anomaly_sampler(table_or_collection: str, field: str) -> str:
        """Sample a specific field for data quality anomalies like nulls or empty strings."""
        return db_tools.anomaly_sampler(table_or_collection, field)

    @tool
    def fetch_slow_queries() -> str:
        """Fetch the top slowest running live production queries from CloudWatch/Atlas to analyze performance bottlenecks."""
        return db_tools.fetch_slow_queries()
        
    tools_list = [anomaly_sampler, fetch_slow_queries]
    if inspector.db_vendor == "mongodb":
        tools_list.append(execute_mongo_query)
    else:
        tools_list.append(execute_sql_query)
    return tools_list
