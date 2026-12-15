import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from service.app.config import settings


UPLOAD_WORKERS = 8


def _client():
    import boto3

    return boto3.client(
        "s3",
        aws_access_key_id=settings.aws_access_key_id,
        aws_secret_access_key=settings.aws_secret_access_key,
        region_name=settings.s3_region,
    )


def analysis_image_key(user_id: str, room_id: str, analysis_id: str, name: str) -> str:
    return f"users/{user_id}/rooms/{room_id}/{analysis_id}/{name}"


async def upload_images(items: list[tuple[Path, str]]) -> list[str]:
    """Uploads JPGs as (local path, S3 key) pairs, several at a time. Returns their URLs in the same order."""
    if not items:
        return []
    return await asyncio.to_thread(_upload_images, items)


def _upload_images(items: list[tuple[Path, str]]) -> list[str]:
    client = _client()

    def upload(item: tuple[Path, str]) -> str:
        path, key = item
        body = _shrink_jpeg(path)
        if body is None:
            client.upload_file(
                str(path),
                settings.aws_s3_bucket_name,
                key,
                ExtraArgs={"ContentType": "image/jpeg"},
            )
        else:
            client.upload_fileobj(
                body,
                settings.aws_s3_bucket_name,
                key,
                ExtraArgs={"ContentType": "image/jpeg"},
            )
        return _s3_url(key)

    with ThreadPoolExecutor(max_workers=UPLOAD_WORKERS) as pool:
        return list(pool.map(upload, items))


MAX_STORED_EDGE_PX = 1600
STORED_JPEG_QUALITY = 78


def _shrink_jpeg(path: Path):
    """Smaller copy for the phone (slow links). Returns None to upload the original file when it can't be shrunk."""
    try:
        from io import BytesIO

        from PIL import Image

        with Image.open(path) as img:
            img = img.convert("RGB")
            img.thumbnail((MAX_STORED_EDGE_PX, MAX_STORED_EDGE_PX))
            out = BytesIO()
            img.save(out, "JPEG", quality=STORED_JPEG_QUALITY, optimize=True)
        if out.tell() >= path.stat().st_size:
            return None
        out.seek(0)
        return out
    except Exception:
        return None


def _s3_url(key: str) -> str:
    return (
        f"https://{settings.aws_s3_bucket_name}.s3."
        f"{settings.s3_region}.amazonaws.com/{key}"
    )
