"""Cloudflare R2 upload service."""
import io
import uuid
import boto3
from botocore.config import Config
from flask import current_app
from PIL import Image

# Max resolution for image uploads (longest side in pixels)
MAX_IMAGE_RESOLUTION = 720


def _resize_image(file_data, max_size=MAX_IMAGE_RESOLUTION):
    """Resize image if its longest side exceeds max_size px. Returns BytesIO."""
    try:
        img = Image.open(file_data)
        # Convert RGBA/transparent PNG to RGB for JPEG
        if img.mode in ('RGBA', 'P'):
            img = img.convert('RGB')
        w, h = img.size
        longest = max(w, h)
        if longest > max_size:
            ratio = max_size / longest
            new_w = int(w * ratio)
            new_h = int(h * ratio)
            img = img.resize((new_w, new_h), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format='JPEG', quality=85, optimize=True)
        buf.seek(0)
        return buf
    except Exception:
        # If anything fails (corrupted, not an image, etc.), return original
        file_data.seek(0)
        return file_data


def _is_resizable_image(content_type, filename):
    """Check if a file is an image that should be resized."""
    if not content_type or not content_type.startswith('image/'):
        return False
    # Skip GIFs (animation) and SVGs (vector)
    if content_type in ('image/gif', 'image/svg+xml'):
        return False
    # Skip GPX/XML route files misidentified as images
    if filename:
        ext = filename.rsplit('.', 1)[-1].lower()
        if ext in ('gpx', 'xml'):
            return False
    return True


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
    Images > 720px on longest side are automatically resized.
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

    # Determine content type
    ct = content_type
    if not ct:
        if hasattr(file_data, "content_type") and file_data.content_type:
            ct = file_data.content_type
        else:
            ct = "image/jpeg"

    # Resize image if needed
    if _is_resizable_image(ct, filename):
        try:
            file_data = _resize_image(file_data)
            ct = "image/jpeg"  # output is always JPEG after resize
            # Update filename extension to .jpg
            if '.' in filename:
                filename = filename.rsplit('.', 1)[0] + '.jpg'
                key = f"{folder}/{filename}"
        except Exception:
            file_data.seek(0)

    client.upload_fileobj(file_data, bucket, key, ExtraArgs={"ContentType": ct})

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
