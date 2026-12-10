import os
import sqlite3
from pathlib import Path


class CloudState:
    def __init__(self, settings):
        import boto3
        access, secret, self.bucket = settings.require(
            "S3_ACCESS_KEY_ID", "S3_SECRET_ACCESS_KEY", "STATE_BUCKET")
        if self.bucket == os.getenv("S3_BUCKET"):
            raise ValueError("STATE_BUCKET must be separate and private")
        self.client = boto3.client("s3", endpoint_url=os.getenv("S3_ENDPOINT_URL") or None,
                                   aws_access_key_id=access, aws_secret_access_key=secret,
                                   region_name=os.getenv("S3_REGION", "auto"))
        self.path = settings.data_dir / "state.sqlite"
        self.key = "service/state.sqlite"

    def restore(self):
        from botocore.exceptions import ClientError
        try:
            self.client.download_file(self.bucket, self.key, str(self.path))
        except ClientError as error:
            if error.response["Error"]["Code"] not in ("404", "NoSuchKey"):
                raise

    def save(self):
        snapshot = Path(str(self.path) + ".snapshot")
        source = sqlite3.connect(self.path)
        target = sqlite3.connect(snapshot)
        try:
            source.backup(target)
        finally:
            target.close()
            source.close()
        try:
            self.client.upload_file(str(snapshot), self.bucket, self.key,
                                    ExtraArgs={"ContentType": "application/octet-stream"})
        finally:
            snapshot.unlink(missing_ok=True)
