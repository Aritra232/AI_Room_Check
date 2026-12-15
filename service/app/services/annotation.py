from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from service.app.schemas import AnnotationRegion, BoundingBox, Circle, DetectedIssue


# Numbered dashed boxes: the app's room analysis screen.
ANNOTATION_COLOR = "#DC2626"
# Plain red circles: the inspector's report.
CIRCLE_COLOR = (220, 0, 0)
# Line width as a share of the photo's shorter side.
CIRCLE_LINE_WIDTH = 0.006


def create_annotated_images(
    original_paths: list[Path],
    issues: list[DetectedIssue],
    output_dir: Path,
    filename_prefix: str = "annotated",
) -> list[Path]:
    """One JPG per photo with every issue's numbered boxes on it (the app's room analysis screen)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    annotated_paths: list[Path] = []

    boxes_by_photo: dict[int, list[AnnotationRegion]] = {}
    for issue in issues:
        for annotation in issue.annotations:
            photo_index = annotation.photoIndex if annotation.photoIndex is not None else issue.photoIndex
            boxes_by_photo.setdefault(photo_index, []).append(annotation)

    for index, original_path in enumerate(original_paths):
        output_path = output_dir / f"{filename_prefix}_photo-{index + 1}.jpg"
        with Image.open(original_path) as image:
            canvas = image.convert("RGB")
            draw = ImageDraw.Draw(canvas)
            marker_font = _load_font(16)

            for annotation in boxes_by_photo.get(index, []):
                _draw_box_with_marker(draw, annotation.bbox, annotation.markerNumber, marker_font)

            canvas.save(output_path, format="JPEG", quality=92, optimize=True)
        annotated_paths.append(output_path)

    return annotated_paths


@dataclass(frozen=True)
class CircledImage:
    issue_index: int
    # Position in the issue's photos list.
    slot: int
    photo_index: int
    path: Path


def create_circled_images(
    original_paths: list[Path],
    issues: list[DetectedIssue],
    output_dir: Path,
) -> list[CircledImage]:
    """For the report: each issue photo that has circles, with only that issue's red circles drawn."""
    output_dir.mkdir(parents=True, exist_ok=True)
    images: list[CircledImage] = []

    for issue_index, issue in enumerate(issues):
        for slot, photo in enumerate(issue.photos):
            if not photo.circles or photo.photoIndex >= len(original_paths):
                continue
            output_path = output_dir / f"issue-{issue_index + 1}-photo-{photo.photoIndex + 1}.jpg"
            with Image.open(original_paths[photo.photoIndex]) as image:
                draw_circles(image, photo.circles).save(output_path, format="JPEG", quality=90, optimize=True)
            images.append(CircledImage(issue_index, slot, photo.photoIndex, output_path))

    return images


def draw_circles(image: Image.Image, circles: list[Circle]) -> Image.Image:
    """Plain red circles, as in the inspector's report. Drawn at 2x and scaled down for smooth edges."""
    canvas = image.convert("RGB")
    width, height = canvas.size
    scale = 2
    mask = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(mask)
    line_width = max(3, round(min(width, height) * CIRCLE_LINE_WIDTH)) * scale

    for circle in circles:
        cx, cy = circle.cx * width * scale, circle.cy * height * scale
        rx, ry = circle.rx * width * scale, circle.ry * height * scale
        draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), outline=255, width=line_width)

    mask = mask.resize((width, height), Image.Resampling.LANCZOS)
    canvas.paste(Image.new("RGB", (width, height), CIRCLE_COLOR), (0, 0), mask)
    return canvas


def _draw_box_with_marker(
    draw: ImageDraw.ImageDraw,
    bbox: BoundingBox,
    marker_number: int,
    marker_font: ImageFont.ImageFont,
) -> None:
    x1 = bbox.x
    y1 = bbox.y
    x2 = bbox.x + bbox.width
    y2 = bbox.y + bbox.height

    _draw_dashed_rectangle(draw, (x1, y1, x2, y2), ANNOTATION_COLOR)

    marker_radius = 13
    marker_x = max(x1, marker_radius + 2)
    marker_y = max(y1, marker_radius + 2)
    draw.ellipse(
        (
            marker_x - marker_radius,
            marker_y - marker_radius,
            marker_x + marker_radius,
            marker_y + marker_radius,
        ),
        fill=ANNOTATION_COLOR,
    )
    draw.text((marker_x - 5, marker_y - 9), str(marker_number), fill="white", font=marker_font)


def _draw_dashed_rectangle(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    color: str,
    dash_length: int = 6,
    gap_length: int = 4,
    width: int = 2,
) -> None:
    x1, y1, x2, y2 = box
    _draw_dashed_line(draw, (x1, y1), (x2, y1), color, dash_length, gap_length, width)
    _draw_dashed_line(draw, (x2, y1), (x2, y2), color, dash_length, gap_length, width)
    _draw_dashed_line(draw, (x2, y2), (x1, y2), color, dash_length, gap_length, width)
    _draw_dashed_line(draw, (x1, y2), (x1, y1), color, dash_length, gap_length, width)


def _draw_dashed_line(
    draw: ImageDraw.ImageDraw,
    start: tuple[int, int],
    end: tuple[int, int],
    color: str,
    dash_length: int,
    gap_length: int,
    width: int,
) -> None:
    x1, y1 = start
    x2, y2 = end
    horizontal = y1 == y2
    total_length = abs(x2 - x1) if horizontal else abs(y2 - y1)
    direction = 1 if (x2 >= x1 if horizontal else y2 >= y1) else -1
    position = 0

    while position < total_length:
        dash_end = min(position + dash_length, total_length)
        if horizontal:
            draw.line(
                ((x1 + direction * position, y1), (x1 + direction * dash_end, y1)),
                fill=color,
                width=width,
            )
        else:
            draw.line(
                ((x1, y1 + direction * position), (x1, y1 + direction * dash_end)),
                fill=color,
                width=width,
            )
        position += dash_length + gap_length


def _load_font(size: int) -> ImageFont.ImageFont:
    try:
        return ImageFont.truetype("arial.ttf", size)
    except OSError:
        return ImageFont.load_default()
