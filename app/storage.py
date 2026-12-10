import os
from pathlib import Path
from urllib.parse import quote

import httpx

from app.config import Settings
from app.net import checked, https_url


class Storage:
    def __init__(self, s3, bucket: str, public_base_url: str, client: httpx.Client):
        self.s3 = s3
        self.bucket = bucket
        self.base = https_url(public_base_url).rstrip("/")
        self.client = client

    @classmethod
    def from_env(cls, settings: Settings, client: httpx.Client):
        import boto3

        access, secret, bucket, public = settings.require(
            "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY", "S3_BUCKET", "S3_PUBLIC_BASE_URL"
        )
        s3 = boto3.client(
            "s3", endpoint_url=os.getenv("S3_ENDPOINT_URL") or None,
            aws_access_key_id=access, aws_secret_access_key=secret,
            region_name=os.getenv("S3_REGION", "auto"),
        )
        return cls(s3, bucket, public, client)

    def upload_video(self, path: Path, key: str) -> str:
        if path.suffix.lower() != ".mp4" or not key.endswith(".mp4"):
            raise ValueError("Only MP4 video is accepted")
        self.s3.upload_file(str(path), self.bucket, key, ExtraArgs={
            "ContentType": "video/mp4", "CacheControl": "public, max-age=86400"
        })
        url = f"{self.base}/{quote(key, safe='/')}"
        self.verify_public(url)
        return url

    def verify_public(self, url: str):
        https_url(url)
        with self.client.stream("GET", url, headers={"Range": "bytes=0-4095"},
                                follow_redirects=True) as response:
            checked(response)
            https_url(str(response.url))
            if response.status_code not in (200, 206):
                raise ValueError("Video is not publicly accessible")
            if response.headers.get("content-type", "").split(";")[0] != "video/mp4":
                raise ValueError("Public video must use video/mp4")
            prefix = b""
            for chunk in response.iter_bytes(chunk_size=4096):
                prefix += chunk
                if len(prefix) >= 32:
                    break
            if b"ftyp" not in prefix[:32]:
                raise ValueError("Public response is not an MP4 file")
