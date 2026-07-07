import os
import json

transcript_path = r"C:\Users\Akash Ranjan\.gemini\antigravity\brain\1bbd2daf-aa57-4b03-90a1-f7b15ca50b58\.system_generated\logs\transcript.jsonl"

if not os.path.exists(transcript_path):
    print("Transcript does not exist!")
    sys.exit(1)

with open(transcript_path, "r", encoding="utf-8") as f:
    for line in f:
        try:
            step = json.loads(line)
            # check content
            content = step.get("content", "")
            if not content:
                content = ""
            
            # check tool calls
            tool_calls = step.get("tool_calls", [])
            tool_str = ""
            if tool_calls:
                tool_str = json.dumps(tool_calls)
                
            combined = (content + " " + tool_str).lower()
            if "ssh" in combined or "pem" in combined or "ec2" in combined or "ubuntu@" in combined or "13." in combined or "3." in combined:
                # Print relevant part
                print(f"Step {step.get('step_index')}:")
                if content:
                    print("  Content:", content.strip()[:300])
                if tool_calls:
                    print("  Tool Calls:", tool_str[:300])
        except Exception as e:
            pass
