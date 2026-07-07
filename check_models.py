import os
import google.generativeai as genai
from dotenv import load_dotenv

# Load the .env file
load_dotenv()
api_key = os.environ.get("GEMINI_API_KEY")

if not api_key or api_key == "your_gemini_api_key_here":
    print("No valid GEMINI_API_KEY found in .env")
    exit(1)

genai.configure(api_key=api_key)

print(f"Checking models for API key: {api_key[:5]}...{api_key[-4:]}")
print("-" * 30)

try:
    available_models = []
    for m in genai.list_models():
        if 'generateContent' in m.supported_generation_methods:
            available_models.append(m.name)
            print(f"Found model: {m.name}")
    
    if not available_models:
        print("Your API key is valid, but it does not have access to any models that support 'generateContent'.")
except Exception as e:
    print(f"Error checking models: {e}")
    print("\nThis usually means:")
    print("1. Your API key is invalid or has been revoked.")
    print("2. You are using a Google Cloud Vertex AI key instead of a Google AI Studio key.")
