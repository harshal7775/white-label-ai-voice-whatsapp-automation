import json
import os
import sys
import urllib.error
import urllib.request


agent_id = os.environ["ELEVENLABS_AGENT_ID"]
api_key = os.environ["ELEVENLABS_API_KEY"]

base_urls = {
    "default": "https://api.elevenlabs.io",
    "us": "https://api.us.elevenlabs.io",
    "eu": "https://api.eu.residency.elevenlabs.io",
    "india": "https://api.in.residency.elevenlabs.io",
}


for region, base_url in base_urls.items():
    url = f"{base_url}/v1/convai/agents/{agent_id}"
    req = urllib.request.Request(url, headers={"xi-api-key": api_key})
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode("utf-8"))
        name = data.get("name") or data.get("agent", {}).get("name") or "(name not returned)"
        print(f"{region}: status=200 name={name}")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        body = body.replace(api_key, "[redacted]")
        print(f"{region}: status={exc.code} body={body[:240]}")
    except Exception as exc:
        print(f"{region}: error={type(exc).__name__}: {str(exc)[:240]}")
