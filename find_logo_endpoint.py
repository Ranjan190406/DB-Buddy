with open("src/api.py", "r", encoding="utf-8") as f:
    lines = f.readlines()

for idx, line in enumerate(lines, 1):
    if "/api/logo" in line or "/api/mascot" in line:
        print(f"Line {idx}: {line.strip()}")
