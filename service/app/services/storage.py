import asyncio
from io import BytesIO
from pathlib import Path
import shutil

from fastapi import HTTPException, UploadFile
from PIL import Image, ImageOps


ALLOWED_CONTENT_TYPES = {"image/jpeg", "image/png", "image/webp"}

# Uploads are stored as working copies: upright (EXIF rotation applied) JPEGs at most this many
# pixels on the long edge. Both Gemini passes, the box coordinates and the annotated JPGs all use
# these files, so a box is always drawn on the same pixels it was found on. Phone photos are
# 4000+ px, which only slows uploads to Gemini, and portrait shots would otherwise be sideways.
WORKING_PHOTO_MAX_EDGE = 2048
WORKING_PHOTO_JPEG_QUALITY = 90


async def save_uploads(files: list[UploadFile], output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    saved_paths: list[Path] = []

    for index, file in enumerate(files):
        if file.content_type not in ALLOWED_CONTENT_TYPES:
            raise HTTPException(
                status_code=400,
                detail=f"{file.filename} must be a JPG, PNG, or WEBP image.",
            )

        output_path = output_dir / f"photo-{index + 1}.jpg"
        contents = await file.read()
        try:
            await asyncio.to_thread(_save_working_copy, contents, output_path)
        except (OSError, Image.DecompressionBombError) as exc:
            raise HTTPException(
                status_code=400,
                detail=f"{file.filename} could not be read as an image.",
            ) from exc
        saved_paths.append(output_path)

    return saved_paths


def _save_working_copy(contents: bytes, output_path: Path) -> None:
    load_working_image(contents).save(output_path, format="JPEG", quality=WORKING_PHOTO_JPEG_QUALITY, optimize=True)


def load_working_image(contents: bytes) -> Image.Image:
    """The photo upright (EXIF rotation applied), RGB, at most WORKING_PHOTO_MAX_EDGE on the long edge.

    Raises OSError or Image.DecompressionBombError when the bytes aren't a readable image.
    """
    with Image.open(BytesIO(contents)) as image:
        # Lets the JPEG decoder skip detail we would throw away (48 MP photos decode at 1/2 or 1/4).
        image.draft("RGB", (WORKING_PHOTO_MAX_EDGE, WORKING_PHOTO_MAX_EDGE))
        upright = ImageOps.exif_transpose(image).convert("RGB")

    upright.thumbnail((WORKING_PHOTO_MAX_EDGE, WORKING_PHOTO_MAX_EDGE), Image.Resampling.LANCZOS)
    return upright


def delete_paths(paths: list[Path]) -> None:
    for path in paths:
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        elif path.exists():
            path.unlink(missing_ok=True)
