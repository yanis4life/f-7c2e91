import base64

from app.net import checked


def synthesize(client, settings, text, output):
    key, voice = settings.require("ELEVENLABS_API_KEY", "ELEVENLABS_VOICE_ID")
    response = checked(client.post(
        f"https://api.elevenlabs.io/v1/text-to-speech/{voice}/with-timestamps",
        headers={"xi-api-key": key}, timeout=180,
        json={"text": text, "model_id": "eleven_multilingual_v2", "language_code": "ar",
              "voice_settings": {"stability": 0.55, "similarity_boost": 0.8}},
    )).json()
    output.write_bytes(base64.b64decode(response["audio_base64"]))
    alignment = response.get("normalized_alignment") or response.get("alignment")
    if not alignment:
        raise ValueError("TTS returned no caption alignment")
    chars, starts, ends = (alignment[k] for k in (
        "characters", "character_start_times_seconds", "character_end_times_seconds"))
    if not chars or not len(chars) == len(starts) == len(ends):
        raise ValueError("TTS alignment is malformed")
    captions, buffer, start = [], "", 0
    for i, char in enumerate(chars):
        if not buffer:
            start = starts[i]
        buffer += char
        if (char.isspace() and len(buffer) >= 34) or i == len(chars)-1:
            captions.append({"start": start, "end": ends[i], "text": buffer.strip()})
            buffer = ""
    return output, captions


def heygen(client, settings, text, output, sleep):
    from app.net import download
    key, avatar = settings.require("HEYGEN_API_KEY", "HEYGEN_AVATAR_ID")
    headers = {"X-Api-Key": key}
    with text.open("rb") as audio:
        asset = checked(client.post("https://upload.heygen.com/v1/asset", headers={
            **headers, "Content-Type": "audio/mpeg"}, content=audio.read())).json()["data"]["id"]
    response = checked(client.post("https://api.heygen.com/v2/video/generate", headers=headers,
                                   json={"video_inputs": [{
                                       "character": {"type": "avatar", "avatar_id": avatar},
                                       "voice": {"type": "audio", "audio_asset_id": asset},
                                   }], "dimension": {"width": 512, "height": 512}})).json()
    video_id = response["data"]["video_id"]
    for _ in range(90):
        data = checked(client.get("https://api.heygen.com/v1/video_status.get", headers=headers,
                                  params={"video_id": video_id})).json()["data"]
        if data["status"] == "completed":
            return download(client, data["video_url"], output)
        if data["status"] == "failed":
            raise RuntimeError("HeyGen generation failed")
        sleep(10)
    raise TimeoutError("HeyGen generation timed out")
