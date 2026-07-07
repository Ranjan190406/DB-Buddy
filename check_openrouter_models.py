import urllib.request
import json
import os
from dotenv import load_dotenv

# Load .env
load_dotenv()

url = "https://openrouter.ai/api/v1/models"
req = urllib.request.Request(
    url,
    headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
    }
)

print("Fetching models from OpenRouter...")
try:
    with urllib.request.urlopen(req) as response:
        if response.status == 200:
            data = json.loads(response.read().decode('utf-8'))
            models = data.get("data", [])
            
            output_file = "openrouter_models.txt"
            with open(output_file, "w", encoding="utf-8") as f:
                f.write(f"Total models found: {len(models)}\n")
                f.write("=" * 60 + "\n")
                for m in models:
                    model_id = m.get("id")
                    model_name = m.get("name")
                    context_length = m.get("context_length", "unknown")
                    f.write(f"ID: {model_id}\nName: {model_name}\nContext Length: {context_length}\n")
                    f.write("-" * 40 + "\n")
            
            print(f"Successfully saved {len(models)} models to {output_file}")
            
            # Print first 10 models as a preview
            print("\nFirst 10 models preview:")
            for m in models[:10]:
                print(f"- {m.get('name')} ({m.get('id')})")
        else:
            print(f"Failed to fetch models: HTTP {response.status}")
except Exception as e:
    print(f"Error fetching models: {e}")
