import os

for root, dirs, files in os.walk("."):
    if "venv" in root or "node_modules" in root or ".git" in root:
        continue
    for file in files:
        # Search for pem keys, deploy scripts, env guides
        if file.endswith((".pem", ".sh", ".bat", ".md", ".json")):
            path = os.path.join(root, file)
            # Check if file name contains "deploy", "ec2", "ssh", "key", "config"
            lower_name = file.lower()
            if any(k in lower_name for k in ["deploy", "ec2", "ssh", "key", "pem"]):
                print("Found file:", path)
