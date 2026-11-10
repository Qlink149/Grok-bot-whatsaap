import base64
import re

import cloudinary
import cloudinary.uploader


def _safe_filename(name: str) -> str:
    base = (name or "file").rsplit("/", 1)[-1]
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)[:120]
    return cleaned or "file"


class CloudinaryStorage:
    """Images go up as images. Audio and video use the video resource type so
    the dashboard can play them. Documents and everything else are raw files.
    """

    def __init__(self, cloud_name: str, api_key: str, api_secret: str):
        self.cloud_name = cloud_name
        self.api_key = api_key
        self.api_secret = api_secret

    def upload(self, data: bytes, *, filename: str, content_type: str, folder: str) -> dict:
        cloudinary.config(
            cloud_name=self.cloud_name,
            api_key=self.api_key,
            api_secret=self.api_secret,
            secure=True,
        )
        content_type = content_type or "application/octet-stream"
        if content_type.startswith("image/"):
            resource_type = "image"
        elif content_type.startswith(("audio/", "video/")):
            resource_type = "video"
        else:
            resource_type = "raw"
        encoded = base64.b64encode(data).decode("ascii")
        result = cloudinary.uploader.upload(
            f"data:{content_type};base64,{encoded}",
            resource_type=resource_type,
            folder=folder,
            use_filename=True,
            filename_override=_safe_filename(filename),
            unique_filename=True,
            overwrite=False,
        )
        return {
            "url": result.get("secure_url") or result.get("url"),
            "public_id": result.get("public_id"),
            "bytes": result.get("bytes", len(data)),
        }
