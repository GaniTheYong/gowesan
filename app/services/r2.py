"""Cloudflare R2 upload service."""
import uuid
import boto3
from botocore.config import Config
from flask import current_app


def get_r2_client():
    """Get or create boto3 S3 client for R2."""
    return boto3.client(
        "s3",
        endpoint_url=current_app.config["R2_ENDPOINT"],
        aws_access_key_id=current_app.config["R2_ACCESS_KEY"],
        aws_secret_access_key=current_app.config["R2_SECRET_KEY"],
        config=Config(signature_version="s3v4"),
    )


def upload_to_r2(file_data, folder, filename=None, content_type=None, client=None, bucket=None, public_base=None):
    """Upload file to R2. Returns public URL.
    Pass an optional boto3 client to reuse across multiple uploads."""
    if client is None:
        client = get_r2_client()
    if bucket is None:
        bucket = current_app.config["R2_BUCKET"]
    if public_base is None:
        public_base = current_app.config["R2_PUBLIC_URL"]

    if filename is None:
        ext = file_data.filename.rsplit(".", 1)[-1].lower() if hasattr(file_data, "filename") and "." in file_data.filename else "jpg"
        filename = f"{uuid.uuid4()}.{ext}"

    key = f"{folder}/{filename}"

    kwargs = {
        "Bucket": bucket,
        "Key": key,
        "Body": file_data,
    }
    if content_type:
        kwargs["ContentType"] = content_type
    elif hasattr(file_data, "content_type"):
        kwargs["ContentType"] = file_data.content_type
    else:
        kwargs["ContentType"] = "image/jpeg"

    client.upload_fileobj(file_data, bucket, key, ExtraArgs={"ContentType": kwargs["ContentType"]})

    return f"{public_base}/{key}"


def delete_from_r2(url_or_key):
    """Delete file from R2. Handles full URL or just key."""
    client = get_r2_client()
    bucket = current_app.config["R2_BUCKET"]
    public_base = current_app.config["R2_PUBLIC_URL"]

    key = url_or_key
    if key.startswith(public_base):
        key = key.replace(f"{public_base}/", "")
    elif key.startswith("https://"):
        # Try to extract key from full R2 URL
        endpoint = current_app.config["R2_ENDPOINT"].rstrip("/")
        if key.startswith(endpoint):
            key = key.replace(f"{endpoint}/", "").split("/", 1)[-1] if "/" in key else key

    try:
        client.delete_object(Bucket=bucket, Key=key)
        return True
    except Exception as e:
        current_app.logger.error(f"R2 delete error: {e}")
        return False


def get_allowed_folder(content_type):
    """Get R2 folder name for content type."""
    folders = {
        "listing": "listings",
        "event": "events",
        "place": "places",
        "article": "articles",
        "community": "communities",
        "profile": "avatars",
        "receipt": "receipts",
        "suggestion": "suggestions",
    }
    return folders.get(content_type, "misc")
