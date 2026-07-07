import html
import re
import uuid

import streamlit as st
import streamlit.components.v1 as components


MERMAID_BLOCK_RE = re.compile(r"```mermaid\s*(.*?)```", flags=re.S | re.I)


def sanitize_mermaid(code: str) -> str:
    """Normalize common LLM Mermaid output into syntax Mermaid 10 can parse."""
    cleaned = code.strip()
    cleaned = re.sub(r"^```mermaid\s*", "", cleaned, flags=re.I).strip()
    cleaned = re.sub(r"```$", "", cleaned).strip()

    lines = []
    for line in cleaned.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        if stripped.lower().startswith(("%%", "title ", "init:")):
            continue

        # Mermaid often fails on unquoted labels with punctuation or parentheses.
        line = re.sub(
            r"([A-Za-z][A-Za-z0-9_]*)\[([^\]\"']*[()/:,.-][^\]\"']*)\]",
            lambda m: f'{m.group(1)}["{m.group(2).strip()}"]',
            line,
        )
        line = re.sub(
            r"([A-Za-z][A-Za-z0-9_]*)\(([^\)\"']*[/:,.-][^\)\"']*)\)",
            lambda m: f'{m.group(1)}["{m.group(2).strip()}"]',
            line,
        )
        lines.append(line)

    if not lines:
        return "flowchart TD\n  A[No diagram content]"

    first = lines[0].strip().lower()
    valid_starts = ("flowchart", "graph", "sequencediagram", "classdiagram", "erdiagram", "statediagram")
    if not first.startswith(valid_starts):
        lines.insert(0, "flowchart TD")

    return "\n".join(lines)


def render_markdown_with_mermaid(text: str, height: int = 400):
    if not text:
        return

    last_end = 0
    for match in MERMAID_BLOCK_RE.finditer(text):
        markdown_part = text[last_end:match.start()]
        if markdown_part.strip():
            st.markdown(markdown_part)

        code = sanitize_mermaid(match.group(1))
        element_id = f"mermaid-{uuid.uuid4().hex}"
        escaped_code = html.escape(code)
        js_code = json_escape(code)
        html_doc = f"""
        <div id="{element_id}" class="mermaid">{escaped_code}</div>
        <script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
        <script>
        mermaid.initialize({{ startOnLoad: false, theme: "neutral", securityLevel: "loose" }});
        mermaid.run({{ nodes: [document.getElementById("{element_id}")] }}).catch((err) => {{
          document.getElementById("{element_id}").innerHTML =
            "<pre style='white-space: pre-wrap; color: #7f1d1d; background: #fee2e2; padding: 12px; border-radius: 6px;'>" +
            "Mermaid render failed. Source:\\n\\n" + {js_code} + "\\n\\n" + String(err) +
            "</pre>";
        }});
        </script>
        """
        components.html(html_doc, height=height, scrolling=True)
        last_end = match.end()

    remaining = text[last_end:]
    if remaining.strip():
        st.markdown(remaining)


def json_escape(value: str) -> str:
    import json

    return json.dumps(value)
