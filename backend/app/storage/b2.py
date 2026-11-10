import re
import uuid

import boto3


def _safe_filename(name: str) -> str:
    base = (name or "file").rsplit("/", 1)[-1]
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)[:120]
    return cleaned or "file"


class B2Storage:
    """S3-compatible Backblaze B2. Prefer B2_PUBLIC_URL_BASE for stable playback URLs.
    Without it, the stored URL is a 7-day presigned link.
    """

    def __init__(self, key_id: str, application_key: str, bucket: str, endpoint: str, region: str, public_url_base: str = ""):
        self.bucket = bucket
        self.public_url_base = public_url_base.rstrip("/")
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=key_id,
            aws_secret_access_key=application_key,
            region_name=region or "us-west-004",
        )

    def upload(self, data: bytes, *, filename: str, content_type: str, folder: str) -> dict:
        key = f"{folder.strip('/')}/{uuid.uuid4().hex}_{_safe_filename(filename)}"
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type or "application/octet-stream",
        )
        if self.public_url_base:
            url = f"{self.public_url_base}/{key}"
        else:
            url = self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": key},
                ExpiresIn=60 * 60 * 24 * 7,
            )
        return {"url": url, "public_id": key, "bytes": len(data)}
