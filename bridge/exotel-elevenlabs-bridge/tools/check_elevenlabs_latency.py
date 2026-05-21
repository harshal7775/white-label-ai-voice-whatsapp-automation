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


def main() -> int:
    env_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(".env")
    env = load_env(env_path)
    agent_id = env["ELEVENLABS_AGENT_ID"]
    api_key = env["ELEVENLABS_API_KEY"]
    request = urllib.request.Request(
        f"https://api.elevenlabs.io/v1/convai/agents/{agent_id}",
        headers={"xi-api-key": api_key},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        agent = json.load(response)

    config = agent.get("conversation_config", {})
    prompt = config.get("agent", {}).get("prompt", {})
    result = {
        "agent_id": agent.get("agent_id") or agent_id,
        "name": agent.get("name"),
        "first_message": config.get("agent", {}).get("first_message"),
        "llm": prompt.get("llm"),
        "temperature": prompt.get("temperature"),
        "max_tokens": prompt.get("max_tokens"),
        "turn": {
            "mode": config.get("turn", {}).get("mode"),
            "turn_timeout": config.get("turn", {}).get("turn_timeout"),
            "turn_eagerness": config.get("turn", {}).get("turn_eagerness"),
            "initial_wait_time": config.get("turn", {}).get("initial_wait_time"),
            "speculative_turn": config.get("turn", {}).get("speculative_turn"),
            "retranscribe_on_turn_timeout": config.get("turn", {}).get(
                "retranscribe_on_turn_timeout"
            ),
        },
        "tts": {
            "model_id": config.get("tts", {}).get("model_id"),
            "optimize_streaming_latency": config.get("tts", {}).get(
                "optimize_streaming_latency"
            ),
            "speed": config.get("tts", {}).get("speed"),
            "stability": config.get("tts", {}).get("stability"),
            "similarity_boost": config.get("tts", {}).get("similarity_boost"),
            "voice_id": config.get("tts", {}).get("voice_id"),
            "text_normalisation_type": config.get("tts", {}).get(
                "text_normalisation_type"
            ),
        },
        "asr": {
            "quality": config.get("asr", {}).get("quality"),
            "keywords_count": len(config.get("asr", {}).get("keywords", [])),
        },
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
