import os

for root, dirs, files in os.walk("."):
    # skip venv, node_modules, .git
    if "venv" in root or "node_modules" in root or ".git" in root:
        continue
    for file in files:
        if file.endswith(".py"):
            path = os.path.join(root, file)
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
                if "def generate_report_pdf" in content:
                    print(f"Found in {path}")
