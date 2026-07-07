import os
import re
import datetime
import urllib.request
import base64
from fpdf import FPDF
from agent_core import DataEngineeringReport

def sanitize_text(text: str) -> str:
    """Normalize unicode quotes, dashes, checkmarks and strip emojis for safe standard fonts."""
    if not text:
        return ""
    
    # Strip markdown links: [text](url) or [text](#anchor) -> just keep text
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    
    replacements = {
        "\u2013": "-",  # en dash
        "\u2014": "-",  # em dash
        "\u2018": "'",  # left single quote
        "\u2019": "'",  # right single quote
        "\u201c": '"',  # left double quote
        "\u201d": '"',  # right double quote
        "\u2192": "->", # right arrow
        "\u2190": "<-", # left arrow
        "\u2191": "^",  # up arrow
        "\u2193": "v",  # down arrow
        "\u2713": "[x]", # checkmark
        "\u2714": "[x]", # checkmark
        "\u2022": "*",  # bullet
    }
    for orig, repl in replacements.items():
        text = text.replace(orig, repl)
        
    cleaned_chars = []
    for char in text:
        code = ord(char)
        if 32 <= code <= 126 or code in (10, 13): # Printable ASCII + newlines
            cleaned_chars.append(char)
        elif 160 <= code <= 255: # Latin-1 supplement
            cleaned_chars.append(char)
        else:
            # Fallback translations
            if code == 8226: # bullet point
                cleaned_chars.append("*")
            elif code == 8217: # apostrophe
                cleaned_chars.append("'")
            elif code in (10003, 10004): # checkmarks
                cleaned_chars.append("[x]")
            else:
                pass # Skip unsupported emojis or symbols to avoid PDF crash
    return "".join(cleaned_chars)


def strip_markdown(text: str) -> str:
    """Strip markdown formatting characters (**, *, `, ~~) from table cells."""
    if not text:
        return ""
    return text.replace("**", "").replace("*", "").replace("`", "").replace("~~", "").strip()


class EngineeringReportPDF(FPDF):
    def header(self):
        # We don't want the header on the cover page (page 1)
        if self.page_no() == 1:
            return
            
        self.set_font('Helvetica', 'B', 8.5)
        self.set_text_color(100, 116, 139) # Slate 500
        self.cell(0, 10, 'AI Data Engineering Architect - Assessment Report', border=0, ln=1, align='L')
        # Slate divider line
        self.set_draw_color(226, 232, 240) # Slate 200
        self.set_line_width(0.2)
        self.line(15, 18, 195, 18)
        self.ln(2)

    def footer(self):
        self.set_y(-15)
        self.set_font('Helvetica', 'I', 8)
        self.set_text_color(148, 163, 184) # Slate 400
        
        # Horizontal rule in footer
        self.set_draw_color(226, 232, 240)
        self.set_line_width(0.2)
        self.line(15, self.get_y() - 2, 195, self.get_y() - 2)
        
        self.cell(0, 10, f'Page {self.page_no()}/{{nb}}', border=0, ln=0, align='C')


def download_mermaid_image(mermaid_code: str) -> str:
    """Fetch generated PNG image from mermaid.ink by base64-encoding the code."""
    if not mermaid_code:
        return None
    # Strip out the wrapper code block markers
    cleaned = mermaid_code.strip()
    
    # Replace markdown backticks if present
    cleaned = re.sub(r"^```[a-zA-Z]*\n?", "", cleaned)
    cleaned = re.sub(r"```$", "", cleaned)
    cleaned = cleaned.strip()
    
    # Prevent duplicate headers (e.g. erDiagram erDiagram)
    lines = cleaned.split("\n")
    if len(lines) >= 2:
        first = lines[0].strip()
        second = lines[1].strip()
        if first == second and first in ["erDiagram", "classDiagram", "flowchart TD", "flowchart"]:
            lines = lines[1:]
            cleaned = "\n".join(lines)
            
    # Base64 encode the clean diagram definition safely for URL embedding
    encoded = base64.urlsafe_b64encode(cleaned.encode('utf-8')).decode('utf-8')
    url = f"https://mermaid.ink/img/{encoded}"
    
    # Bypass user-agent blocks using browser header simulation
    req = urllib.request.Request(
        url,
        headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
    )
    
    temp_filename = "temp_architecture_diagram.png"
    try:
        with urllib.request.urlopen(req, timeout=12) as response:
            with open(temp_filename, "wb") as f:
                f.write(response.read())
        return temp_filename
    except Exception:
        # Fallback cleanup
        if os.path.exists(temp_filename):
            try:
                os.remove(temp_filename)
            except Exception:
                pass
        return None


def check_page_break(pdf: FPDF, needed_space: float):
    """If the remaining vertical space on the current page is less than needed, force a page break."""
    # Printable height = Page height (297) - Margin bottom (15)
    remaining_space = 297 - pdf.get_y() - 15
    if remaining_space < needed_space:
        pdf.add_page()


def render_pdf_table(pdf: FPDF, table_lines: list):
    """Parse Markdown table block and render formatted grid natively in FPDF."""
    rows_data = []
    for line in table_lines:
        parts = [p.strip() for p in line.split("|")]
        # Remove empty outer indices resulting from leading/trailing pipe symbols
        if parts and parts[0] == "":
            parts = parts[1:]
        if parts and parts[-1] == "":
            parts = parts[:-1]
            
        # Skip markdown alignment dividers e.g., |---|---|
        if parts and all(re.match(r'^:?-+:?$', p) for p in parts):
            continue
            
        rows_data.append(parts)
        
    if not rows_data:
        return
        
    pdf.set_font('Helvetica', '', 8.5)
    
    # Check space for at least 3 rows of table
    check_page_break(pdf, 25)
    
    from fpdf.fonts import FontFace
    from fpdf.drawing_primitives import DeviceRGB
    
    headings_style = FontFace(
        color=DeviceRGB(15/255.0, 23/255.0, 42/255.0),
        fill_color=DeviceRGB(241/255.0, 245/255.0, 249/255.0),
        emphasis="B"
    )
    
    pdf.set_draw_color(226, 232, 240)
    pdf.set_fill_color(255, 255, 255)
    pdf.set_line_width(0.15)
    
    try:
        # Construct table using context manager
        with pdf.table(col_widths=None, headings_style=headings_style) as t:
            for r_idx, row_cells in enumerate(rows_data):
                row = t.row()
                for cell_text in row_cells:
                    # Clean and strip markdown bolding from table cells
                    clean_cell = strip_markdown(cell_text)
                    clean_cell = sanitize_text(clean_cell)
                    if r_idx == 0:
                        # Bold slate header
                        pdf.set_font('Helvetica', 'B', 8.5)
                        pdf.set_text_color(15, 23, 42)
                        row.cell(clean_cell)
                    else:
                        # Regular body text
                        pdf.set_font('Helvetica', '', 8)
                        pdf.set_text_color(30, 41, 59)
                        row.cell(clean_cell)
    except Exception:
        # Fallback to simple printing if table class crashes
        pdf.set_font('Courier', '', 8)
        pdf.set_text_color(71, 85, 105)
        for row_cells in rows_data:
            pdf.multi_cell(0, 4.5, " | ".join(row_cells))
            pdf.ln(0.5)
            
    # Reset fonts, drawing colors and line thickness
    pdf.set_font('Helvetica', '', 9.5)
    pdf.set_text_color(30, 41, 59)
    pdf.set_draw_color(0, 0, 0)
    pdf.set_fill_color(255, 255, 255)
    pdf.set_line_width(0.2)
    pdf.ln(2.5)


def render_markdown_content(pdf: FPDF, content: str):
    """Parse Markdown lines block by block for PDF typography mapping."""
    lines = content.split("\n")
    
    in_code_block = False
    code_lines = []
    
    in_table = False
    table_lines = []
    
    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        
        # 1. Code Block parsing
        if stripped.startswith("```"):
            if in_code_block:
                in_code_block = False
                code_text = sanitize_text("\n".join(code_lines))
                
                pdf.set_font('Courier', '', 8.5)
                pdf.set_text_color(9, 79, 114) # Slate blue
                pdf.set_fill_color(248, 250, 252) # Light gray
                pdf.set_draw_color(139, 92, 246) # Violet
                pdf.set_line_width(0.6)
                
                # Check page space for code block (estimated 5 lines minimum)
                check_page_break(pdf, 25)
                
                # Left-border accent card styling with comfortable line height
                pdf.multi_cell(0, 6.0, code_text, border="L", fill=True)
                pdf.ln(4)
                
                # Reset font, text color, fill/draw colors and line width
                pdf.set_font('Helvetica', '', 9.5)
                pdf.set_text_color(30, 41, 59)
                pdf.set_fill_color(255, 255, 255)
                pdf.set_draw_color(0, 0, 0)
                pdf.set_line_width(0.2)
                code_lines = []
            else:
                in_code_block = True
            i += 1
            continue
            
        if in_code_block:
            code_lines.append(line)
            i += 1
            continue
            
        # 2. Table parsing
        if stripped.startswith("|"):
            if not in_table:
                in_table = True
                table_lines = []
            table_lines.append(stripped)
            i += 1
            continue
        else:
            if in_table:
                render_pdf_table(pdf, table_lines)
                in_table = False
                table_lines = []
                
        # 3. Headings parsing
        if stripped.startswith("#"):
            hashes = len(stripped) - len(stripped.lstrip("#"))
            heading_text = stripped.lstrip("#").strip()
            
            # Prevent orphaned headings by ensuring space exists
            check_page_break(pdf, 25)
            
            if hashes == 1:
                pdf.set_font('Helvetica', 'B', 13.5)
                pdf.set_text_color(15, 23, 42)
                pdf.ln(5)
                pdf.cell(0, 8, sanitize_text(heading_text), ln=1)
                pdf.ln(3.5)
            elif hashes == 2:
                pdf.set_font('Helvetica', 'B', 12)
                pdf.set_text_color(15, 23, 42)
                pdf.ln(4)
                pdf.cell(0, 7, sanitize_text(heading_text), ln=1)
                pdf.ln(2.5)
            else:
                pdf.set_font('Helvetica', 'B', 10.5)
                pdf.set_text_color(30, 41, 59)
                pdf.ln(3.5)
                pdf.cell(0, 6, sanitize_text(heading_text), ln=1)
                pdf.ln(2)
                
            pdf.set_font('Helvetica', '', 9.5)
            pdf.set_text_color(30, 41, 59)
            i += 1
            continue
            
        # 4. Standalone Bold Subheadings (e.g., **Critical Observations**)
        if stripped.startswith("**") and stripped.endswith("**"):
            sub_text = stripped.replace("**", "").strip()
            check_page_break(pdf, 15)
            pdf.set_font('Helvetica', 'B', 10.5)
            pdf.set_text_color(15, 23, 42) # Slate 900
            pdf.ln(4)
            pdf.cell(0, 5, sanitize_text(sub_text), ln=1)
            pdf.ln(2.5)
            
            pdf.set_font('Helvetica', '', 9.5)
            pdf.set_text_color(30, 41, 59)
            i += 1
            continue
            
        # 5. Blank lines
        if not stripped:
            pdf.ln(4)
            i += 1
            continue
            
        # 6. Lists & Paragraph parsing
        # Check if list item
        is_list_item = False
        bullet_text = ""
        content_text = ""
        
        # Check bullet list
        if stripped.startswith("- ") or stripped.startswith("* "):
            is_list_item = True
            bullet_text = "-"
            content_text = stripped[2:].strip()
        else:
            num_match = re.match(r'^(\d+\.)\s+(.*)', stripped)
            if num_match:
                is_list_item = True
                bullet_text = num_match.group(1)
                content_text = num_match.group(2).strip()
                
        if is_list_item:
            check_page_break(pdf, 12)
            old_margin = pdf.l_margin
            pdf.set_x(old_margin)
            
            # Left shift width offset based on indicator length
            offset = 7 if len(bullet_text) > 2 else 5
            
            # Render bullet/number in violet bold
            pdf.set_font('Helvetica', 'B', 9.5)
            pdf.set_text_color(139, 92, 246)
            pdf.cell(offset, 6.0, bullet_text, border=0, ln=0)
            
            # Render multi_cell content with temporary left margin to align wrapped lines cleanly
            pdf.set_font('Helvetica', '', 9.5)
            pdf.set_text_color(30, 41, 59)
            pdf.set_left_margin(old_margin + offset)
            
            clean_content = sanitize_text(content_text)
            pdf.multi_cell(0, 6.0, clean_content, markdown=True)
            
            pdf.set_left_margin(old_margin)
            pdf.ln(3.5)
        else:
            # Check space for paragraph line
            check_page_break(pdf, 10)
            
            # Pass raw line to fpdf2 inline-markdown parser
            clean_line = sanitize_text(line)
            pdf.set_font('Helvetica', '', 9.5)
            pdf.set_text_color(30, 41, 59)
            pdf.multi_cell(0, 6.0, clean_line, markdown=True)
            pdf.ln(4.5)
            
        i += 1
        
    if in_table:
        render_pdf_table(pdf, table_lines)
    if in_code_block:
        code_text = sanitize_text("\n".join(code_lines))
        pdf.set_font('Courier', '', 8.5)
        pdf.set_text_color(9, 79, 114)
        pdf.set_fill_color(248, 250, 252)
        pdf.set_draw_color(139, 92, 246)
        pdf.set_line_width(0.6)
        check_page_break(pdf, 20)
        pdf.multi_cell(0, 6.0, code_text, border="L", fill=True)
        pdf.ln(4)
        pdf.set_font('Helvetica', '', 9.5)
        pdf.set_text_color(30, 41, 59)
        pdf.set_fill_color(255, 255, 255)
        pdf.set_draw_color(0, 0, 0)
        pdf.set_line_width(0.2)
        



def generate_report_pdf(report: DataEngineeringReport) -> bytes:
    # Initialize FPDF object with 15mm margins
    pdf = EngineeringReportPDF()
    pdf.set_margins(15, 20, 15)
    pdf.alias_nb_pages()
    
    # ------------------ PAGE 1: COVER PAGE ------------------
    pdf.add_page()
    
    # Elegant left side vertical color bar
    pdf.set_fill_color(95, 59, 238) # Primary #5F3BEE
    pdf.rect(15, 30, 4, 230, style='F')
    
    # Title
    pdf.ln(30)
    pdf.set_x(25)
    pdf.set_font('Helvetica', 'B', 24)
    pdf.set_text_color(15, 23, 42) # Slate 900
    pdf.multi_cell(160, 12, sanitize_text("Database Architecture\nAssessment Report"), ln=1)
    pdf.ln(5)
    
    # Subtitle
    pdf.set_x(25)
    pdf.set_font('Helvetica', '', 12)
    pdf.set_text_color(71, 85, 105) # Slate 600
    pdf.multi_cell(160, 6, sanitize_text("A comprehensive engineering audit of schema models, data profiles, structural risks, and optimization recommendations."), ln=1)
    
    # Divider line
    pdf.set_x(25)
    pdf.ln(10)
    pdf.set_draw_color(226, 232, 240)
    pdf.set_line_width(0.5)
    pdf.line(25, pdf.get_y(), 185, pdf.get_y())
    pdf.ln(25)
    
    # Metadata Block
    metadata = [
        ("Document Type:", "Database Architecture Assessment"),
        ("Assessor:", "DE Buddy AI Architect Agent"),
        ("Active Model:", "Generative AI Data Engine"),
        ("Assessment Date:", datetime.datetime.now().strftime("%B %d, %Y")),
        ("Status:", "Ready for Management Review")
    ]
    
    for label, val in metadata:
        pdf.set_x(25)
        pdf.set_font('Helvetica', 'B', 9.5)
        pdf.set_text_color(100, 116, 139) # Slate 500
        pdf.cell(40, 6, sanitize_text(label), ln=0)
        
        pdf.set_font('Helvetica', '', 9.5)
        if label == "Status:":
            pdf.set_text_color(22, 163, 74) # Soothing Green
            pdf.set_font('Helvetica', 'B', 9.5)
        else:
            pdf.set_text_color(30, 41, 59) # Slate 800
        pdf.cell(100, 6, sanitize_text(val), ln=1)
        pdf.ln(1)
        
    # ------------------ PAGE 2 onwards: REPORT CONTENT ------------------
    pdf.add_page()
    
    # Reset draw color and line width for content pages
    pdf.set_draw_color(226, 232, 240)
    pdf.set_line_width(0.2)
    
    # Render sections
    sections = [
        ("Executive Summary", report.executive_summary),
        ("Database Profile", report.database_profile),
        ("Key Issues Identified", report.key_issues, True), # List
        ("Recommended Actions", report.recommended_actions, True), # List
        ("Why This Matters (Reasoning)", report.reasoning),
        ("Assumptions Made", report.assumptions),
        ("Next Validation Steps", report.next_validation_steps),
        ("Implementation Steps", report.implementation_steps),
        ("Risks and Mitigations", report.risks_and_mitigations),
    ]
    
    for title, content, *is_list in sections:
        # Prevent rendering empty sections
        if not content:
            continue
            
        # Ensure section header + vertical accent bar doesn't get orphaned
        check_page_break(pdf, 35)
        
        pdf.ln(5)
        x = pdf.get_x()
        y = pdf.get_y()
        
        pdf.set_fill_color(139, 92, 246) # Violet accent
        pdf.rect(x, y + 1.5, 2.5, 5.5, style='F')
        pdf.set_fill_color(255, 255, 255)
        
        # Section Header Text
        pdf.set_xy(x + 5, y)
        pdf.set_font('Helvetica', 'B', 11.5)
        pdf.set_text_color(15, 23, 42) # Slate 900
        pdf.cell(0, 8, sanitize_text(title), ln=1)
        pdf.ln(1.5)
        
        # Render markdown content cleanly
        if is_list and is_list[0]:
            content_str = "\n".join(f"- {item}" for item in content)
        else:
            content_str = content
            
        render_markdown_content(pdf, content_str)
        
    # Include Visual Architecture Diagram (downloads PNG from mermaid.ink)
    if hasattr(report, 'architecture_diagram') and report.architecture_diagram:
        # Ensure section header doesn't get orphaned
        check_page_break(pdf, 35)
        
        pdf.ln(5)
        x = pdf.get_x()
        y = pdf.get_y()
        
        pdf.set_fill_color(6, 182, 212) # Cyan accent for diagrams
        pdf.rect(x, y + 1.5, 2.5, 5.5, style='F')
        pdf.set_fill_color(255, 255, 255)
        
        pdf.set_xy(x + 5, y)
        pdf.set_font('Helvetica', 'B', 11.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(0, 8, sanitize_text("Data Architecture Diagram"), ln=1)
        pdf.ln(2.5)
        
        # Try to fetch visual PNG
        temp_img = download_mermaid_image(report.architecture_diagram)
        if temp_img and os.path.exists(temp_img):
            try:
                from PIL import Image
                with Image.open(temp_img) as img:
                    img_w, img_h = img.size
                
                # Check aspect ratio
                aspect = img_h / img_w
                max_w = 150
                max_h = 105
                
                # Default scale
                w = max_w
                h = w * aspect
                
                # Constrain height to avoid huge vertical stretch
                if h > max_h:
                    h = max_h
                    w = h / aspect
                    
                x_pos = (210 - w) / 2
                
                # Prevent diagram image from breaking in an awkward spot
                # If there's not enough room for the image on this page, push to next page
                check_page_break(pdf, h + 10)
                
                # Render diagram centered
                pdf.image(temp_img, x=x_pos, y=pdf.get_y(), w=w, h=h)
                pdf.set_y(pdf.get_y() + h + 4)
            except Exception:
                # Fallback message
                pdf.set_font('Helvetica', 'I', 9.5)
                pdf.set_text_color(100, 116, 139)
                pdf.multi_cell(0, 5, sanitize_text("[Architecture Diagram: A visual model of the database entities and their connections is available for interactive inspection in the web application.]"))
                pdf.ln(2)
            finally:
                # Clean up the temp file
                if os.path.exists(temp_img):
                    try:
                        os.remove(temp_img)
                    except Exception:
                        pass
        else:
            # Fallback message
            pdf.set_font('Helvetica', 'I', 9.5)
            pdf.set_text_color(100, 116, 139)
            pdf.multi_cell(0, 5, sanitize_text("[Architecture Diagram: A visual model of the database entities and their connections is available for interactive inspection in the web application.]"))
            pdf.ln(2)
        
    return bytes(pdf.output())
