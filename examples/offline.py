"""Two deterministic fixtures for the tutorial. No model, network or account."""
import json
import sys

request = json.load(sys.stdin)
if request["task"]["role"] == "writer":
    print("Exports keep the original column order. The first column stays first.")
else:
    text = request["inputs"]["draft"]["text"]
    print("Check numerical claims." if any(c.isdigit() for c in text)
          else "No digits found. A person should still verify the claims.")
