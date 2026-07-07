import logging
from urllib.parse import urlparse
from typing import Any, Dict, List, Optional

PyMongoError = Exception
MONGO_SAMPLE_LIMIT = 3
SQL_SAMPLE_LIMIT = 3

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def _infer_mongo_type(value: Any) -> str:
    if value is None:
        return "Object"
    if isinstance(value, bool):
        return "Boolean"
    if isinstance(value, int):
        return "Integer"
    if isinstance(value, float):
        return "Float"
    if isinstance(value, str):
        return "String"
    if isinstance(value, list):
        return "Array"
    if isinstance(value, dict):
        return "Object"
    return type(value).__name__


def _infer_db_vendor(connection_string: str) -> str:
    if connection_string.startswith("mongodb://") or connection_string.startswith("mongodb+srv://"):
        return "mongodb"
    if connection_string.startswith("postgresql://") or connection_string.startswith("postgres://"):
        return "postgresql"
    if connection_string.startswith("mysql://"):
        return "mysql"
    if connection_string.startswith("sqlite://"):
        return "sqlite"
    if connection_string.startswith("mssql://") or connection_string.startswith("mssql+"):
        return "sqlserver"
    if connection_string.startswith("oracle://"):
        return "oracle"
    if "redshift" in connection_string:
        return "redshift"
    if "snowflake" in connection_string:
        return "snowflake"
    return "sql"


class DatabaseInspector:
    def __init__(self, connection_string: str):
        self.connection_string = connection_string.strip()
        self.db_vendor = _infer_db_vendor(self.connection_string.lower())
        self.store_type = "relational"
        self.db_name = None
        self.db = None
        self.collections = []
        self.engine = None
        self.inspector = None
        self.metadata = None
        self.object_count = 0
        self.sample_objects = []
        self.has_nested_documents = False
        self.has_json_fields = False
        self.index_count = 0
        self.workload_type = "unknown"

        try:
            if self.db_vendor == "mongodb":
                try:
                    from pymongo import MongoClient
                    from pymongo.errors import PyMongoError as ImportedPyMongoError
                    globals()["PyMongoError"] = ImportedPyMongoError
                except ImportError:
                    raise ImportError(
                        "MongoDB support requires pymongo. Install it with `pip install pymongo[srv]`.")

                self.store_type = "document"
                parsed = urlparse(self.connection_string)
                self.db_name = parsed.path.lstrip("/").split("/")[0] if parsed.path else None
                self.mongo_client = MongoClient(
                    self.connection_string,
                    serverSelectionTimeoutMS=15000,
                    connectTimeoutMS=15000,
                    socketTimeoutMS=5000,
                    appname="de-buddy",
                )

                if self.db_name:
                    self.db = self.mongo_client[self.db_name]
                else:
                    self.db = self.mongo_client.get_default_database()
                    if self.db is None:
                        admin_db = self.mongo_client["admin"]
                        try:
                            db_list = admin_db.command("listDatabases")["databases"]
                            available = [d["name"] for d in db_list if d["name"] not in ["admin", "config", "local"]]
                            if available:
                                self.db_name = available[0]
                                self.db = self.mongo_client[self.db_name]
                                logger.info(f"Auto-selected MongoDB database: {self.db_name}")
                            else:
                                raise ValueError(
                                    "No user databases found. MongoDB URI must include a database name.")
                        except Exception as err:
                            raise ValueError(
                                f"No database specified in MongoDB URI and auto-detection failed: {err}")

                self.collections = self.db.list_collection_names()
                self.object_count = len(self.collections)
                self.sample_objects = self.collections[:MONGO_SAMPLE_LIMIT]
                self.has_nested_documents = self._detect_mongo_nested_documents()
                self.index_count = self._build_mongo_index_summary()
                self.workload_type = self._infer_mongo_workload()
            else:
                from sqlalchemy import create_engine, inspect

                self.engine = create_engine(self.connection_string)
                self.inspector = inspect(self.engine)
                table_names = self.inspector.get_table_names()
                self.object_count = len(table_names)
                self.sample_objects = table_names[:SQL_SAMPLE_LIMIT]
                self.has_json_fields = self._detect_sql_json()
                self.index_count = self._build_sql_index_summary()
                self.workload_type = self._infer_sql_workload(table_names)
        except Exception as e:
            logger.error(f"Failed to connect to database: {e}")
            raise

    def get_all_table_names(self) -> List[str]:
        if self.db_vendor == "mongodb":
            return self.collections
        return self.inspector.get_table_names()


    def get_system_resources(self) -> dict:
        resources = {
            "storage_size": "unknown",
            "memory_size": "unknown",
            "cpu_count": "unknown"
        }
        
        if self.db_vendor == "mongodb":
            try:
                # Run dbStats command
                stats = self.db.command("dbStats")
                storage_bytes = stats.get("storageSize")
                if storage_bytes is not None:
                    mb = storage_bytes / (1024 * 1024)
                    if mb > 1024:
                        resources["storage_size"] = f"{mb/1024:.2f} GB"
                    else:
                        resources["storage_size"] = f"{mb:.2f} MB"
            except Exception:
                pass
                
            try:
                # serverStatus command might contain mem info
                status = self.db.command("serverStatus")
                mem = status.get("mem", {})
                if mem.get("resident"):
                    resources["memory_size"] = f"{mem['resident']} MB (Resident RAM)"
            except Exception:
                pass
                
            try:
                # Host info contains CPU core count
                host_info = self.mongo_client.admin.command("hostInfo")
                system = host_info.get("system", {})
                if system.get("numCores"):
                    resources["cpu_count"] = f"{system['numCores']} Cores"
            except Exception:
                pass
                
        elif self.db_vendor == "sqlite":
            try:
                with self.engine.connect() as conn:
                    from sqlalchemy import text
                    page_count = conn.execute(text("PRAGMA page_count;")).scalar()
                    page_size = conn.execute(text("PRAGMA page_size;")).scalar()
                    if page_count and page_size:
                        bytes_size = page_count * page_size
                        mb = bytes_size / (1024 * 1024)
                        resources["storage_size"] = f"{mb:.2f} MB"
            except Exception:
                pass
                
        elif self.db_vendor == "postgresql":
            try:
                from sqlalchemy import text
                with self.engine.connect() as conn:
                    # Database size
                    db_size = conn.execute(text("SELECT pg_size_pretty(pg_database_size(current_database()))")).scalar()
                    if db_size:
                        resources["storage_size"] = db_size
                        
                    # Shared buffers
                    shared_buffers = conn.execute(text("SHOW shared_buffers;")).scalar()
                    if shared_buffers:
                        resources["memory_size"] = f"{shared_buffers} (shared_buffers)"
                        
                    # Worker processes for CPU indicator
                    max_workers = conn.execute(text("SHOW max_worker_processes;")).scalar()
                    if max_workers:
                        resources["cpu_count"] = f"{max_workers} Workers configured"
            except Exception:
                pass
                
        elif self.db_vendor == "mysql":
            try:
                from sqlalchemy import text
                with self.engine.connect() as conn:
                    # Database size
                    q = f"SELECT ROUND(SUM(data_length + index_length) / 1024 / 1024, 2) FROM information_schema.TABLES WHERE table_schema = '{self.db_name}'"
                    mb = conn.execute(text(q)).scalar()
                    if mb is not None:
                        resources["storage_size"] = f"{mb} MB"
                        
                    # Innodb pool size
                    pool_bytes = conn.execute(text("SHOW VARIABLES LIKE 'innodb_buffer_pool_size'")).fetchone()
                    if pool_bytes:
                        bytes_val = int(pool_bytes[1])
                        resources["memory_size"] = f"{bytes_val / (1024 * 1024):.2f} MB (innodb_buffer_pool_size)"
            except Exception:
                pass
                
        return resources

    def get_profile_metadata(self) -> Dict[str, str]:
        resources = self.get_system_resources()
        return {
            "db_vendor": self.db_vendor,
            "store_type": self.store_type,
            "db_name": self.db_name or "unknown",
            "object_count": str(self.object_count),
            "sample_objects": ", ".join(self.sample_objects) if self.sample_objects else "none",
            "has_nested_documents": str(self.has_nested_documents),
            "has_json_fields": str(self.has_json_fields),
            "index_count": str(self.index_count),
            "workload_type": self.workload_type,
            "storage_size": resources["storage_size"],
            "memory_size": resources["memory_size"],
            "cpu_count": resources["cpu_count"],
        }

    def get_database_profile(self) -> str:
        metadata = self.get_profile_metadata()
        res_str = f"Storage Size: {metadata['storage_size']}, Memory: {metadata['memory_size']}, CPU/Worker Threads: {metadata['cpu_count']}"
        if self.db_vendor == "mongodb":
            nested_hint = "contains nested documents" if self.has_nested_documents else "is largely flat"
            return (
                f"MongoDB database `{self.db_name}` with {metadata['object_count']} collections. "
                f"Sample collections: {metadata['sample_objects']}. The document model {nested_hint}. "
                f"System resources detected - {res_str}. "
                f"Suggest collection-level schema validation, index design on query paths, and aggregation pipeline optimization."
            )

        table_names = self.get_all_table_names()
        sample_tables = ", ".join(table_names[:SQL_SAMPLE_LIMIT])
        return (
            f"Relational database vendor `{self.db_vendor}` with {metadata['object_count']} tables. "
            f"Sample tables: {sample_tables}. "
            f"System resources detected - {res_str}. "
            f"Use normalized or dimensional modeling depending on analytics requirements, and prioritize FK/index review for high-cardinality joins."
        )

    def get_compact_schema_summary(self, max_objects: int = 5, max_fields: int = 6) -> str:
        lines = [
            f"Vendor: {self.db_vendor}",
            f"Store type: {self.store_type}",
            f"Object count: {self.object_count}",
            f"Workload type: {self.workload_type}",
        ]

        for obj_name in self.get_all_table_names()[:max_objects]:
            details = self.get_table_details(obj_name)
            if self.db_vendor == "mongodb":
                lines.append(f"Collection: {obj_name}")
                for field in details["fields"][:max_fields]:
                    lines.append(f"  - {field['name']} ({field['type']})")
                if details.get("indexes"):
                    index_lines = ", ".join(str(idx["keys"]) for idx in details["indexes"][:3])
                    lines.append(f"  Indexes: {index_lines}")
                continue

            lines.append(f"Table: {obj_name}")
            for col in details["columns"][:max_fields]:
                lines.append(f"  - {col['name']} ({col['type']})")
            if details["primary_key"] and details["primary_key"].get("constrained_columns"):
                keys = ", ".join(details["primary_key"]["constrained_columns"])
                lines.append(f"  Primary key: {keys}")
            if details.get("indexes"):
                index_names = ", ".join(idx.get("name", "") for idx in details["indexes"][:3])
                lines.append(f"  Indexes: {index_names}")

        return "\n".join(lines)

    def get_table_details(self, table_name: str) -> Dict[str, Any]:
        if self.db_vendor == "mongodb":
            return self._get_mongo_collection_details(table_name)

        columns = self.inspector.get_columns(table_name)
        pks = self.inspector.get_pk_constraint(table_name)
        fks = self.inspector.get_foreign_keys(table_name)
        indexes = self.inspector.get_indexes(table_name)

        sample_data = []
        row_count = "unknown"
        try:
            from sqlalchemy import text
            with self.engine.connect() as conn:
                try:
                    res = conn.execute(text(f"SELECT COUNT(*) FROM {table_name}"))
                    row_count = res.scalar()
                except Exception:
                    pass
                
                try:
                    res = conn.execute(text(f"SELECT * FROM {table_name} LIMIT 2"))
                    for row in res.mappings():
                        sample_data.append({k: str(v)[:100] for k, v in row.items()})
                except Exception:
                    pass
        except Exception:
            pass

        return {
            "table_name": table_name,
            "columns": columns,
            "primary_key": pks,
            "foreign_keys": fks,
            "indexes": indexes,
            "sample_data": sample_data,
            "row_count": row_count,
        }

    def _get_mongo_collection_details(self, collection_name: str) -> Dict[str, Any]:
        collection = self.db[collection_name]
        sample_doc = collection.find_one(max_time_ms=1000)

        row_count = "unknown"
        try:
            row_count = collection.estimated_document_count()
        except PyMongoError:
            pass

        sample_data = []
        fields = []
        nested = False
        if sample_doc:
            clean_doc = {k: str(v)[:100] for k, v in sample_doc.items()}
            sample_data.append(clean_doc)
            
            for key, value in sample_doc.items():
                if isinstance(value, (dict, list)):
                    nested = True
                fields.append({
                    "name": key,
                    "type": _infer_mongo_type(value),
                    "nullable": value is None,
                })

        indexes = []
        try:
            for name, spec in collection.index_information().items():
                indexes.append({
                    "name": name,
                    "keys": spec.get("key"),
                    "unique": spec.get("unique", False),
                })
        except PyMongoError:
            indexes = []

        return {
            "table_name": collection_name,
            "fields": fields,
            "nested_document": nested,
            "indexes": indexes,
            "sample_data": sample_data,
            "row_count": row_count,
        }

    def _detect_mongo_nested_documents(self) -> bool:
        for collection in self.collections[:MONGO_SAMPLE_LIMIT]:
            details = self._get_mongo_collection_details(collection)
            if details["nested_document"]:
                return True
        return False

    def _build_mongo_index_summary(self) -> int:
        count = 0
        for collection in self.collections[:MONGO_SAMPLE_LIMIT]:
            try:
                count += len(self.db[collection].index_information())
            except PyMongoError:
                continue
        return count

    def _infer_mongo_workload(self) -> str:
        names = " ".join(self.collections).lower()
        if any(token in names for token in ["event", "audit", "log", "stream", "sensor"]):
            return "Time-Series / Event-Driven"
        if any(token in names for token in ["customer", "order", "user", "session", "profile"]):
            return "OLTP / Document Store"
        return "Mixed Document Workload"

    def _detect_sql_json(self) -> bool:
        for table in self.inspector.get_table_names()[:SQL_SAMPLE_LIMIT]:
            for col in self.inspector.get_columns(table):
                if "json" in str(col["type"]).lower():
                    return True
        return False

    def _build_sql_index_summary(self) -> int:
        count = 0
        for table in self.inspector.get_table_names()[:SQL_SAMPLE_LIMIT]:
            try:
                count += len(self.inspector.get_indexes(table))
            except Exception:
                continue
        return count

    def _infer_sql_workload(self, table_names: List[str]) -> str:
        names = " ".join(table_names).lower()
        if any(token in names for token in ["fact", "dim", "report", "analytics", "cube"]):
            return "OLAP / Analytical Data Warehouse"
        if any(token in names for token in ["event", "log", "audit", "stream", "metric"]):
            return "Time-Series / Event-Driven"
        if any(token in names for token in ["order", "customer", "inventory", "user", "payment", "txn"]):
            return "OLTP / Transactional"
        return "Hybrid Operational/Analytics"



    def generate_database_schema_ddl(self, max_objects: int = 10, max_fields: int = 12) -> str:
        tables = self.get_all_table_names()
        schema_text = [f"Database Vendor: {self.db_vendor}", f"Storage Type: {self.store_type}"]
        scanned_tables = tables[:max_objects]

        for table in scanned_tables:
            title = "Collection" if self.db_vendor == "mongodb" else "Table"
            schema_text.append(f"{title}: {table}")
            schema_text.append("-" * 20)
            details = self.get_table_details(table)

            if self.db_vendor == "mongodb":
                schema_text.append(f"  Row Count: {details.get('row_count', 'unknown')}")
                if details.get('sample_data'):
                    schema_text.append(f"  Sample Document: {details['sample_data'][0]}")
                for field in details["fields"][:max_fields]:
                    nullable = "NULL" if field["nullable"] else "NOT NULL"
                    schema_text.append(f"  - {field['name']} ({field['type']}, {nullable})")
                if details.get("indexes"):
                    schema_text.append("  Indexes:")
                    for idx in details["indexes"]:
                        schema_text.append(f"    - {idx['name']} : {idx['keys']}")
                schema_text.append("\n")
                continue

            schema_text.append(f"  Row Count: {details.get('row_count', 'unknown')}")
            if details.get('sample_data'):
                schema_text.append(f"  Sample Rows: {details['sample_data']}")

            for col in details["columns"][:max_fields]:
                col_name = col["name"]
                col_type = str(col["type"])
                nullable = "NULL" if col["nullable"] else "NOT NULL"
                schema_text.append(f"  - {col_name} ({col_type}, {nullable})")

            if details["primary_key"] and details["primary_key"].get("constrained_columns"):
                pk_cols = ", ".join(details["primary_key"]["constrained_columns"])
                schema_text.append(f"  PRIMARY KEY ({pk_cols})")

            for fk in details["foreign_keys"]:
                fk_cols = ", ".join(fk["constrained_columns"])
                ref_table = fk["referred_table"]
                ref_cols = ", ".join(fk["referred_columns"])
                schema_text.append(
                    f"  FOREIGN KEY ({fk_cols}) REFERENCES {ref_table}({ref_cols})"
                )

            if details.get("indexes"):
                schema_text.append("  Indexes:")
                for idx in details["indexes"]:
                    key_desc = idx.get("keys") or idx.get("key")
                    schema_text.append(f"    - {idx.get('name')} : {key_desc}")

            schema_text.append("\n")

        if len(tables) > max_objects:
            schema_text.append(
                f"Schema output truncated to first {max_objects} of {len(tables)} objects for faster analysis."
            )

        return "\n".join(schema_text)
