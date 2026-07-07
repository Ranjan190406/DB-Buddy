# DE Buddy Project History & Development Phases

This document tracks all the updates, refactoring, and features implemented in the **DE Buddy** application up to now, divided into core application phases and a dedicated section for the AI and Agentic framework.

---

## Phase 1: Core UI/UX & Layout Foundation
Focuses on custom branding, styling alignment, theme resilience, and navigation controls.

* **Streamlit Branding Override**:
  * Implemented `patch_streamlit_branding()` to inject JavaScript that overrides and locks `document.title` to "DE Buddy", preventing Streamlit's default title flash.
  * Replaced default icons with a custom logo (`logo.png`) and added cache-busting queries (`favicon.png?v=3`) to immediately update browser tabs.
  * Replaced the page title's crane emoji with a flexbox-aligned base64 logo container.
* **Sidebar Layout & Locking**:
  * Aligned the **Database Connection** header with the **Agent Settings** card style.
  * Fixed the sidebar width to `340px` and hid the native resize border handle and mouse hover resizing cues.
  * Forced a standard arrow cursor (`cursor: default !important;`) on model select dropdowns and hover overlays.
* **UI Stability & Theme Styling**:
  * Implemented state-driven reruns (`generate_report` flag) and CSS rules to hide stale DOM elements instantly when regenerating a report, eliminating Streamlit "ghosting".
  * Customized collapsibles (`st.expander` for telemetry logs and extracted schema) with light-themed glass backgrounds, high-contrast text, and dark-colored icons, ensuring visibility in both dark and light OS modes.
  * Removed redundant success/info banners above the status box to optimize vertical spacing.
* **Scroll Controls**:
  * Added a **Floating Scroll-to-Top Button** at the bottom-right corner of the page that triggers smooth HTML5 anchor scrolling.
  * Added a **Floating AI Assistant Button** (top-right) that toggles the chat panel and automatically scrolls to the bottom of the chat drawer.
  * Injected a late-execution JavaScript block using timestamped comments (`<!-- {time.time()} -->`) to force iframe reloads, ensuring programmatic scroll locks execute correctly at the end of the Streamlit run.

---

## Phase 2: Caching & Data Layer Optimization
Implements performance and report retrieval logic.

* **Redis Caching Wrapper**:
  * Configured Redis connection pooling with a graceful offline fallback if `REDIS_HOST` is missing or the server is unreachable.
  * Configured the client to enforce the **RESP2 protocol** (`protocol=2`) to guarantee compatibility with older Redis versions (v3.x / v5.x) running on target environments.
* **Iterative Refinement Flow**:
  * Added a **Regenerate & Refine** button.
  * Bypasses the cache and feeds the previous report back into the agent context, prompting the LLM to improve and refine weaknesses.

---

## Phase 3: Reporting & Formatting Engine
Upgraded report aesthetics, export engines, and output rendering.

* **PDF Export Upgrades**:
  * Implemented a hanging-indent layout parser in `pdf_generator.py` that dynamically shifts page margins to keep multi-line list text aligned cleanly beneath the bullet point.
  * Set up styled table headers with light-slate backgrounds and body cells with clean white backgrounds.
  * Fixed color leakage bugs by explicitly resetting fill/stroke states after rendering colored accents or code cards.
* **List Parser Rebuild**:
  * Rewrote `parse_list()` in [agent_core.py](file:///c:/Users/Akash%20Ranjan/Downloads/Internal%20docs/DE%20Buddy/src/agent_core.py) to parse nested hierarchical markdown bullet points.
  * Replaced the greedy regex (which stripped `**` bold tokens and flattened list elements) with an indent-aware parser that groups nested lists under their parent items, eliminating empty recommendation cards in the Streamlit frontend.

---

## Phase 4: Local Packaging & Tooling
Scripts for code compilation and packaging.

* **Tarball Packager**:
  * Wrote `scratch/package_tar.py` to automatically package the workspace into `de-buddy.tar` while excluding virtual environments (`venv`) and cached folders (`__pycache__`).

---

# Separated AI & Agentic Framework Architecture
This section details the custom multi-agent network, toolsets, background monitoring, and model configurations that power the intelligence of DE Buddy.

```mermaid
flowchart TD
  User[User / Cron Worker] --> DB[Database Inspector]
  DB --> DQ[DataQualityAgent]
  DB --> OPT[OptimizationAgent]
  DQ -->|anomaly_sampler| DQ_Res[Data Quality Findings]
  OPT -->|fetch_slow_queries| OPT_Res[Performance Findings]
  DQ_Res --> Master[MasterArchitect LLM]
  OPT_Res --> Master
  Master -->|Synthesize Report| Output[DataEngineeringReport Schema]
```

### 1. Multi-Agent Sequential Pipeline
Refactored the agent core to route tasks through specialized agents:
* **`DataQualityAgent`**: Runs inspections on schema samples to check for anomalies, null values, and structure gaps.
* **`OptimizationAgent`**: Analyzes slow queries, index cardinality, and execution metrics to locate bottlenecks.
* **`MasterArchitect`**: Synthesizes the sub-agents' findings and generates the final, high-fidelity engineering report.

### 2. Autonomous Agent Toolsets
Equipped sub-agents with executable database tools in `src/tools.py`:
* **`anomaly_sampler`**: Scans targeted collection fields/columns to calculate null rates and structure anomalies.
* **`fetch_slow_queries`**: Fetches slow-running queries and execution metrics from active databases or performance logs.

### 3. Background Monitoring (Cron Agent)
Created [background_worker.py](file:///c:/Users/Akash%20Ranjan/Downloads/Internal%20docs/DE%20Buddy/src/background_worker.py) to run background diagnostics:
* **State Cache**: Keeps snapshots of the database layout in `schema_state.json`.
* **Diff Engine**: Computes schema changes (added/removed tables, columns, indexes, PKs/FKs).
* **Auto-Trigger**: Automatically kicks off the full multi-agent assessment if a change is detected.
* **Notification Webhook**: Packages schema diffs and agent warnings into Slack/Email payloads (logged to `monitoring_notifications.log`).

### 4. Dynamic LLM Routing & Provider Integrations
* **NVIDIA NIM Integration**: Connects to the NVIDIA API (`https://integrate.api.nvidia.com/v1`) using `NVIDIA_API_KEY` to support Llama 3.1/3.3 70B and Mistral Large.
* **Dynamic OpenRouter Fetching**: Queries OpenRouter's active endpoints at runtime to dynamically display free models, with a static fallback if the API is offline.
* **GitHub Model Inference**: Added support for free developer testing using GitHub token authorizations.
* **AWS Bedrock & Gemini Support**: Built-in clients for enterprise-grade LLM execution.
* **UI Model Formatting**: Mapped selectboxes with vendor-specific icons and emojis.

### 5. Architectural Optimizations & Safety Rules
* **React Loop Bypass (Synthesis Fix)**: Changed the `MasterArchitect` from a LangGraph React Agent (with tool access) to a **direct LLM call**. This prevents open-source models (like Llama) from getting stuck in tool-calling loops, emitting intermediate thought snippets, or running out of tokens.
* **Mermaid Prompt Constraints**: Reinforced system instructions to strictly prevent the model from listing fields or columns inside the Mermaid architecture block, keeping diagrams clean and preventing output truncation.
