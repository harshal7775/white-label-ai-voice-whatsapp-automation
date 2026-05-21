import json
import sys
import urllib.request
from pathlib import Path


def load_env(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def get_json(url: str, api_key: str) -> dict:
    request = urllib.request.Request(url, headers={"xi-api-key": api_key})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)


def main() -> int:
    env_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".env")
    env = load_env(env_path)
    agent_id = env.get("ELEVENLABS_AGENT_ID")
    api_key = env.get("ELEVENLABS_API_KEY")
    if not agent_id or not api_key:
        print("Missing ELEVENLABS_AGENT_ID or ELEVENLABS_API_KEY in .env")
        return 1

    agent_url = f"https://api.elevenlabs.io/v1/convai/agents/{agent_id}"
    agent_data = get_json(agent_url, api_key)
    conv = agent_data.get("conversation_config", {})
    tts = conv.get("tts", {})
    agent = conv.get("agent", {})
    prompt = agent.get("prompt", {})
    voice_id = tts.get("voice_id")

    result = {
        "agent_id": agent_data.get("agent_id") or agent_id,
        "name": agent_data.get("name"),
        "voice_id": voice_id,
        "tts_model_id": tts.get("model_id"),
        "tts_speed": tts.get("speed"),
        "tts_stability": tts.get("stability"),
        "tts_similarity_boost": tts.get("similarity_boost"),
        "turn_timeout": agent.get("turn_timeout"),
        "turn_eagerness": agent.get("turn_eagerness"),
        "max_tokens": prompt.get("llm_max_tokens"),
    }

    if voice_id:
        voice_url = f"https://api.elevenlabs.io/v1/voices/{voice_id}"
        voice_data = get_json(voice_url, api_key)
        result["voice"] = {
            "voice_id": voice_data.get("voice_id"),
            "name": voice_data.get("name"),
            "category": voice_data.get("category"),
            "labels": voice_data.get("labels", {}),
        }

    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
