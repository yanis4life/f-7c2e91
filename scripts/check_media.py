import json
import subprocess
import sys


def main():
    result = subprocess.run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json",
                             sys.argv[1]], check=True, capture_output=True, text=True)
    data = json.loads(result.stdout)
    stream = next(s for s in data["streams"] if s["codec_type"] == "video")
    assert (stream["width"], stream["height"]) == (1080, 1920)
    assert stream["codec_name"] == "h264"
    assert stream["pix_fmt"] == "yuv420p"
    assert float(data["format"]["duration"]) > 0
    print("Media verified: 1080x1920 H.264 yuv420p")


if __name__ == "__main__":
    main()
