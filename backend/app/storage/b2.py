import re
import uuid
from urllib.parse import urlparse

import boto3
from botocore.config import Config

_REGION_RE = re.compile(r"^s3\.([a-z0-9-]+)\.backblazeb2\.com$", re.I)
_PRESIGN_MIN = 60
_PRESIGN_MAX = 7 * 24 * 60 * 60


def region_from_s3_endpoint(endpoint: str) -> str:
    """Backblaze S3 endpoints look like https://s3.ca-east-006.backblazeb2.com."""
    host = urlparse(endpoint if "://" in (endpoint or "") else f"https://{endpoint}").hostname or ""
    match = _REGION_RE.match(host)
    if not match:
        raise ValueError(
            "B2_S3_ENDPOINT must look like https://s3.ca-east-006.backblazeb2.com"
        )
    return match.group(1)


def _safe_filename(name: str) -> str:
    base = (name or "file").rsplit("/", 1)[-1]
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)[:120]
    return cleaned or "file"


def _clamp_expires(seconds: int) -> int:
    return max(_PRESIGN_MIN, min(int(seconds), _PRESIGN_MAX))


class B2Storage:
    """Private Backblaze B2 bucket over the S3-compatible API.

    Objects are stored by key. Playback URLs are presigned GET links minted
    when a thread is loaded, so they are not stuck at the upload-time expiry.
    Set a public base URL only if the bucket (or a download domain in front of
    it) is actually public.
    """

    def __init__(
        self,
        key_id: str,
        application_key: str,
        bucket_name: str,
        endpoint: str,
        *,
        public_url_base: str = "",
        presign_expires: int = 24 * 60 * 60,
    ):
        self.bucket = bucket_name
        self.endpoint = endpoint
        self.region = region_from_s3_endpoint(endpoint)
        self.public_url_base = (public_url_base or "").rstrip("/")
        self.presign_expires = _clamp_expires(presign_expires)
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=key_id,
            aws_secret_access_key=application_key,
            region_name=self.region,
            config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
        )

    def upload(self, data: bytes, *, filename: str, content_type: str, folder: str) -> dict:
        key = f"{folder.strip('/')}/{uuid.uuid4().hex}_{_safe_filename(filename)}"
        self.client.put_object(
            Bucket=self.bucket,
            Key=key,
            Body=data,
            ContentType=content_type or "application/octet-stream",
        )
        return {"url": self.url_for(key), "public_id": key, "bytes": len(data)}

    def url_for(self, key: str) -> str:
        if self.public_url_base:
            return f"{self.public_url_base}/{key}"
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=self.presign_expires,
        )
