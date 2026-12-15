import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass
from io import BytesIO
import json
import logging
from pathlib import Path
import threading

from google import genai
from google.genai import types
from PIL import Image

from service.app import progress
from service.app.config import settings
from service.app.inspection_modules import InspectionModule, get_inspection_module
from service.app.prompts import build_damage_annotation_prompt, build_room_analysis_prompt
from service.app.report_style import (
    COST_OPTIONS,
    GENERAL_CATEGORY,
    GENERAL_SUBCATEGORY,
    PHOTO_KINDS,
    TASK_OPTIONS,
    TIME_OPTIONS,
)
from service.app.schemas import MAX_CIRCLES_PER_PHOTO, RoomAnalysis


RISK_LEVELS = {"Safe", "Low Risk", "Medium Risk", "High Risk", "Critical Risk"}
MIN_ANNOTATION_CONFIDENCE = 60

# Gemini rejects requests over 20 MB, and inline images travel base64-encoded (+33%),
# so the raw image bytes in one request stay well below that.
GEMINI_REQUEST_IMAGE_BYTES = 13 * 1024 * 1024
# Gemini 3 reads each image at a fixed token budget, so pixels beyond ~1500 px mostly add upload time.
# The analysis request holds every photo: these sizes are tried in order until they all fit.
ANALYSIS_IMAGE_MAX_EDGES = (1536, 1280, 1024, 768, 512)
ANNOTATION_VIEW_MAX_EDGE = 1280
GEMINI_JPEG_QUALITY = 85
# Each photo becomes up to 12 zoomed views. A box request holds whole photos, at most this many views.
MAX_ANNOTATION_VIEWS_PER_REQUEST = 48
# A red circle is drawn around each box: its radii are half the box sides times this, so it clears the box
# corners a little, and never smaller than this share of the photo's shorter side.
CIRCLE_PADDING = 1.3
MIN_CIRCLE_RADIUS = 0.06
MAX_TEXT_LENGTH = 1500
# The suggestion that holds the description photos no field uses.
GENERAL_FIELD = "General"
GENERAL_PHOTOS_VALUE = "Other photos"

logger = logging.getLogger(__name__)

# How large a box may be, by the issue's area (see _is_oversized_bbox). Areas in none of these sets
# (outlets, switches) get the strictest limits.
BROAD_SURFACE_AREAS = {"Ceiling", "Shingles/tiles", "Sagging/leaks", "Roof sheathing"}
WALL_LIKE_AREAS = {
    "Walls",
    "Foundation",
    "Siding/walls",
    "Exterior cracks/moisture",
    "Driveway/walkways",
    "Roof framing",
    "Ceiling/floor framing",
    "Moisture/stains",
    "Attic insulation",
    "Moisture/condensation",
    "Leaks/water damage",
}
OPENING_AREAS = {"Windows", "Doors/windows", "Doors/trim"}
COMPONENT_AREAS = {
    "Outdoor unit",
    "Indoor unit",
    "Ducting",
    "Thermostat/wiring",
    "Visible leaks/rust/damage",
    "Tank condition",
    "Pipe connections",
    "Pressure relief valve",
    "Rust/corrosion",
    "Leakage/drain pan/venting",
    "Flashing",
    "Gutters",
    "Chimney/vents",
    "Drainage/gutters",
    "Porches/decks/steps",
    "Service entrance",
    "Panel exterior",
    "Panel interior",
    "Wiring/fixtures",
    "Heating equipment",
    "Fireplace/stove",
    "Flue/venting",
    "Gas/fuel connections",
    "Ductwork/registers",
    "Pad/clearance",
    "Refrigerant lines",
    "Indoor coil/condensate",
    "Electrical disconnect",
    "Attic ventilation",
    "Exhaust fan venting",
    "Air/vapor barrier",
    "Supply piping/shutoff",
    "Fixtures/faucets",
    "Drains/traps",
    "Water heater",
}


@dataclass(frozen=True)
class AnnotationView:
    original_photo_index: int
    crop_box: tuple[int, int, int, int]
    image_size: tuple[int, int]
    data: bytes
    label: str


RISK_LEVEL_ENUM = ["Safe", "Low Risk", "Medium Risk", "High Risk", "Critical Risk"]


def _severity_counts_schema() -> dict:
    return {
        "type": "object",
        "additionalProperties": False,
        "properties": {key: {"type": "integer"} for key in ("critical", "high", "medium", "low", "safe")},
        "required": ["critical", "high", "medium", "low", "safe"],
    }


def _analysis_schema_for(module: InspectionModule) -> dict:
    """Gemini's response schema for the analysis request. Boxes come from the separate box-finding requests."""
    areas = list(module.areas)
    string = {"type": "string"}
    issue_properties = {
        "id": string,
        "photoIndex": {"type": "integer"},
        "photoIndexes": {"type": "array", "items": {"type": "integer"}},
        "area": {"type": "string", "enum": areas},
        "issueType": string,
        "riskLevel": {"type": "string", "enum": RISK_LEVEL_ENUM},
        "confidence": {"type": "integer"},
        "location": string,
        "description": string,
        "details": string,
        "recommendation": string,
        "category": {"type": "string", "enum": [*module.report_categories, GENERAL_CATEGORY]},
        "subcategory": string,
        "conditionLabel": string,
        "reportText": string,
        "trade": string,
        "task": {"type": "string", "enum": list(TASK_OPTIONS)},
        "time": {"type": "string", "enum": list(TIME_OPTIONS)},
        "cost": {"type": "string", "enum": list(COST_OPTIONS)},
        "summarySuggested": {"type": "boolean"},
    }
    properties = {
        "roomName": string,
        "photoLabels": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "photoIndex": {"type": "integer"},
                    "kind": {"type": "string", "enum": list(PHOTO_KINDS)},
                    "caption": string,
                },
                "required": ["photoIndex", "kind", "caption"],
            },
        },
        "severitySummary": _severity_counts_schema(),
        "overallRisk": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "score": {"type": "integer"},
                "level": {"type": "string", "enum": RISK_LEVEL_ENUM},
                "breakdown": _severity_counts_schema(),
            },
            "required": ["score", "level", "breakdown"],
        },
        "aiInsightSummary": {"type": "array", "items": string},
        "recommendedActions": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "issueType": string,
                    "area": {"type": "string", "enum": areas},
                    "riskLevel": {"type": "string", "enum": RISK_LEVEL_ENUM},
                    "description": string,
                    "action": string,
                },
                "required": ["issueType", "area", "riskLevel", "description", "action"],
            },
        },
        "detectedIssues": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": issue_properties,
                "required": list(issue_properties),
            },
        },
        "areas": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "name": {"type": "string", "enum": areas},
                    "visible": {"type": "boolean"},
                    "status": {
                        "type": "string",
                        "enum": ["checked", "issue_found", "not_visible", "needs_more_photo"],
                    },
                    "confidence": {"type": "integer"},
                    "note": string,
                },
                "required": ["name", "visible", "status", "confidence", "note"],
            },
        },
    }
    required = [
        "roomName",
        "photoLabels",
        "severitySummary",
        "overallRisk",
        "aiInsightSummary",
        "recommendedActions",
        "detectedIssues",
        "areas",
    ]
    if module.description_fields:
        properties["descriptions"] = {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "field": {"type": "string", "enum": [field.name for field in module.description_fields]},
                    "value": string,
                    "photoIndexes": {"type": "array", "items": {"type": "integer"}},
                    "confidence": {"type": "integer"},
                },
                "required": ["field", "value", "photoIndexes", "confidence"],
            },
        }
        required.append("descriptions")
    return {"type": "object", "additionalProperties": False, "properties": properties, "required": required}


DAMAGE_ANNOTATION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "damageAnnotations": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "properties": {
                    "photoIndex": {"type": "integer"},
                    "issueId": {"type": "string"},
                    "area": {
                        "type": "string",
                        "enum": ["Ceiling", "Walls", "Windows", "Floor", "Electrical outlets"],
                    },
                    "issueType": {"type": "string"},
                    "riskLevel": {
                        "type": "string",
                        "enum": ["Low Risk", "Medium Risk", "High Risk", "Critical Risk"],
                    },
                    "confidence": {"type": "integer"},
                    "evidence": {"type": "string"},
                    "box_2d": {
                        "type": "array",
                        "items": {"type": "integer"},
                    },
                },
                "required": [
                    "photoIndex",
                    "issueId",
                    "area",
                    "issueType",
                    "riskLevel",
                    "confidence",
                    "evidence",
                    "box_2d",
                ],
            },
        }
    },
    "required": ["damageAnnotations"],
}


def _annotation_schema_for(areas: tuple[str, ...]) -> dict:
    schema = deepcopy(DAMAGE_ANNOTATION_SCHEMA)
    schema["properties"]["damageAnnotations"]["items"]["properties"]["area"]["enum"] = list(areas)
    return schema


async def analyze_room_photos(
    user_id: str,
    room_id: str,
    image_paths: list[Path],
    analysis_id: str,
    inspection_type: str = "interior",
    progress_id: str | None = None,
) -> RoomAnalysis:
    module = get_inspection_module(inspection_type)
    photo_count = len(image_paths)
    # The AI reads all photos in one request with no events: estimate its progress (5% -> 55%) meanwhile.
    reading = asyncio.create_task(
        progress.creep(progress_id, 5, 55, "AI is reading the photos", 20 + 8 * photo_count)
    )
    try:
        payload = await asyncio.to_thread(
            _generate_gemini_analysis,
            user_id,
            room_id,
            image_paths,
            analysis_id,
            module,
        )
    finally:
        reading.cancel()
    progress.update(progress_id, 58, "Finding the damage on the photos")

    payload["analysisId"] = analysis_id
    payload["userId"] = user_id
    payload["roomId"] = room_id
    payload["inspectionType"] = module.key
    payload["status"] = "completed"
    payload["photosAnalyzed"] = photo_count
    payload["originalImageUrls"] = []
    payload["annotatedImageUrl"] = None
    payload["annotatedImages"] = []
    _normalize_photo_labels(payload, photo_count)
    _normalize_detected_issues(payload)
    for issue in payload["detectedIssues"]:
        _normalize_issue_photos(issue, photo_count)
        _normalize_report_fields(issue, module)

    # Boxes are only looked for on photos with a reported defect or labeled as defect photos:
    # most photos just document the house, and a box there would invent a defect.
    box_photos = sorted(_issue_photo_indexes(payload["detectedIssues"]) | _defect_photo_indexes(payload))
    for issue in payload["detectedIssues"]:
        issue["annotations"] = []
        issue["bbox"] = None
    if box_photos:
        annotation_payload = await asyncio.to_thread(
            _generate_gemini_damage_annotations,
            image_paths,
            payload,
            module,
            box_photos,
            lambda fraction: progress.update(progress_id, 58 + 24 * fraction, "Finding the damage on the photos"),
        )
        _attach_damage_annotations(payload, annotation_payload, image_paths, module)
        _normalize_annotations(payload, image_paths)
    missing_issues = _issues_without_annotations(payload)
    progress.update(progress_id, 84, "Checking every finding")
    if missing_issues:
        focused_annotation_payload = await asyncio.to_thread(
            _generate_gemini_damage_annotations,
            image_paths,
            {"detectedIssues": missing_issues},
            module,
            sorted(_issue_photo_indexes(missing_issues)),
        )
        _attach_damage_annotations(
            payload,
            focused_annotation_payload,
            image_paths,
            module,
            clear_existing=False,
        )
        _normalize_annotations(payload, image_paths)

    for issue in payload["detectedIssues"]:
        _order_issue_photos(issue)
    _normalize_recommended_actions(payload)
    _normalize_area_statuses(payload)
    _normalize_risk_summary(payload)
    _finalize_photo_labels(payload, photo_count)
    _normalize_description_suggestions(payload, module, photo_count)
    _assign_description_photos(payload, module)
    _attach_issue_circles(payload, image_paths)
    progress.update(progress_id, 88, "Drawing the circles")
    payload["issuesFound"] = len(payload.get("detectedIssues", []))
    return RoomAnalysis(**payload)


def _generate_gemini_analysis(
    user_id: str,
    room_id: str,
    image_paths: list[Path],
    analysis_id: str,
    module: InspectionModule,
) -> dict:
    client = genai.Client(api_key=settings.gemini_api_key)
    contents = [
        build_room_analysis_prompt(module, user_id, room_id, len(image_paths), analysis_id),
        *_analysis_image_contents(image_paths),
    ]

    response = client.models.generate_content(
        model=settings.gemini_model,
        contents=contents,
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=_gemini_compatible_schema(_analysis_schema_for(module)),
        ),
    )

    return json.loads(_response_text(response))


def _generate_gemini_damage_annotations(
    image_paths: list[Path],
    payload: dict,
    module: InspectionModule,
    photo_indexes: list[int] | None = None,
    on_progress: Callable[[float], None] | None = None,
) -> dict:
    """Asks Gemini for damage boxes on zoomed views of the photos (all of them unless photo_indexes is given).

    The views go out in requests of a few whole photos each, run in parallel. A failed request only loses
    the boxes for its own photos: the findings already exist, and the focused pass retries their issues.
    """
    if photo_indexes is None:
        photo_indexes = list(range(len(image_paths)))

    with ThreadPoolExecutor(max_workers=max(1, settings.gemini_max_parallel_requests)) as pool:
        views_by_photo = list(
            pool.map(
                lambda photo_index: _build_annotation_views(image_paths[photo_index], photo_index),
                photo_indexes,
            )
        )
        batches = _batch_annotation_views(views_by_photo)
        finished = 0
        finished_lock = threading.Lock()

        def run_batch(views: list[AnnotationView]) -> list[dict]:
            nonlocal finished
            result = _request_damage_annotations(views, payload, module)
            with finished_lock:
                finished += 1
                if on_progress:
                    on_progress(finished / max(1, len(batches)))
            return result

        batch_annotations = list(pool.map(run_batch, batches))

    return {
        "damageAnnotations": [
            annotation for annotations in batch_annotations for annotation in annotations
        ]
    }


def _request_damage_annotations(
    annotation_views: list[AnnotationView],
    payload: dict,
    module: InspectionModule,
) -> list[dict]:
    photo_indexes = sorted({view.original_photo_index for view in annotation_views})
    # Only the issues reported on this request's photos; the other photos are in other requests.
    expected_issues = [
        issue
        for issue in payload.get("detectedIssues", [])
        if set(_issue_photos(issue)) & set(photo_indexes)
    ]
    contents = [
        build_damage_annotation_prompt(
            module,
            len(annotation_views),
            _expected_issue_context({"detectedIssues": expected_issues}),
        ),
        *_gemini_annotation_view_contents(annotation_views),
    ]

    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=contents,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=_gemini_compatible_schema(_annotation_schema_for(module.areas)),
            ),
        )
        annotation_payload = json.loads(_response_text(response))
    except Exception:
        logger.exception(
            "Damage box request failed for photos %s; continuing without their boxes.",
            photo_indexes,
        )
        return []

    return _map_annotation_payload_to_original(annotation_payload, annotation_views)["damageAnnotations"]


def _batch_annotation_views(views_by_photo: list[list[AnnotationView]]) -> list[list[AnnotationView]]:
    """Groups views into requests within the view-count and byte limits, keeping each photo's views
    together unless one photo alone is over the limits."""
    batches: list[list[AnnotationView]] = []
    batch: list[AnnotationView] = []
    batch_bytes = 0

    def fits(view_count: int, byte_count: int) -> bool:
        return (
            len(batch) + view_count <= MAX_ANNOTATION_VIEWS_PER_REQUEST
            and batch_bytes + byte_count <= GEMINI_REQUEST_IMAGE_BYTES
        )

    for photo_views in views_by_photo:
        if batch and not fits(len(photo_views), sum(len(view.data) for view in photo_views)):
            batches.append(batch)
            batch, batch_bytes = [], 0
        for view in photo_views:
            if batch and not fits(1, len(view.data)):
                batches.append(batch)
                batch, batch_bytes = [], 0
            batch.append(view)
            batch_bytes += len(view.data)

    if batch:
        batches.append(batch)
    return batches


def _expected_issue_context(payload: dict) -> str:
    lines = []
    for issue in payload.get("detectedIssues", []):
        lines.append(
            "- "
            f"id={issue.get('id')}; "
            f"original photos={','.join(str(index) for index in _issue_photos(issue))}; "
            f"area={issue.get('area')}; "
            f"type={issue.get('issueType')}; "
            f"location={issue.get('location')}; "
            f"description={issue.get('description')}"
        )
    return "\n".join(lines)


def _build_annotation_views(path: Path, photo_index: int) -> list[AnnotationView]:
    views = []

    with Image.open(path) as image:
        image = image.convert("RGB")
        width, height = image.size

        for label, crop_box in _annotation_regions(width, height):
            views.append(
                AnnotationView(
                    original_photo_index=photo_index,
                    crop_box=crop_box,
                    # Size of the crop in original pixels: box_2d is relative to the view, so the
                    # view being shrunk for upload doesn't change where the box lands.
                    image_size=(crop_box[2] - crop_box[0], crop_box[3] - crop_box[1]),
                    data=_crop_to_jpeg_bytes(image, crop_box),
                    label=label,
                )
            )

    return views


def _annotation_regions(width: int, height: int) -> list[tuple[str, tuple[int, int, int, int]]]:
    x25 = round(width * 0.25)
    x35 = round(width * 0.35)
    x50 = round(width * 0.5)
    x65 = round(width * 0.65)
    x75 = round(width * 0.75)
    y35 = round(height * 0.35)
    y48 = round(height * 0.48)
    y42 = round(height * 0.42)
    y62 = round(height * 0.62)

    regions = [
        ("full room view", (0, 0, width, height)),
        ("ceiling and upper wall full-width view", (0, 0, width, max(y48, 1))),
        ("left wall full-height detail view", (0, 0, max(x50, 1), height)),
        ("right wall full-height detail view", (min(x50, width - 1), 0, width, height)),
        ("left side wall edge view", (0, 0, max(x35, 1), height)),
        ("right side wall edge view", (min(x65, width - 1), 0, width, height)),
        ("left upper corner and ceiling edge view", (0, 0, max(x50, 1), max(y62, 1))),
        ("right upper corner and ceiling edge view", (min(x50, width - 1), 0, width, max(y62, 1))),
        ("left lower wall and floor edge view", (0, min(y35, height - 1), max(x50, 1), height)),
        ("right lower wall and floor edge view", (min(x50, width - 1), min(y35, height - 1), width, height)),
        ("center wall/window detail view", (max(0, x25), 0, min(width, x75), height)),
        ("floor and lower wall full-width view", (0, min(y42, height - 1), width, height)),
    ]

    return _dedupe_regions(regions)


def _dedupe_regions(
    regions: list[tuple[str, tuple[int, int, int, int]]],
) -> list[tuple[str, tuple[int, int, int, int]]]:
    seen = set()
    result = []

    for label, crop_box in regions:
        left, top, right, bottom = crop_box
        if right - left < 80 or bottom - top < 80 or crop_box in seen:
            continue
        seen.add(crop_box)
        result.append((label, crop_box))

    return result


def _crop_to_jpeg_bytes(image: Image.Image, crop_box: tuple[int, int, int, int]) -> bytes:
    return _encode_jpeg(image.crop(crop_box), ANNOTATION_VIEW_MAX_EDGE)


def _encode_jpeg(image: Image.Image, max_edge: int) -> bytes:
    """JPEG bytes for Gemini. Shrinks image in place so its long edge is at most max_edge."""
    image.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    buffer = BytesIO()
    image.save(buffer, format="JPEG", quality=GEMINI_JPEG_QUALITY)
    return buffer.getvalue()


def _gemini_annotation_view_contents(annotation_views: list[AnnotationView]) -> list[str | types.Part]:
    contents: list[str | types.Part] = [
        "The uploaded images below are annotation views, not separate rooms. "
        "If the same damage appears in multiple views, return the best/tightest visible box."
    ]

    for index, view in enumerate(annotation_views):
        contents.extend(
            [
                (
                    f"Annotation view {index}. Use photoIndex {index}. "
                    f"Original photo {view.original_photo_index}. {view.label}. "
                    f"Crop box in original pixels: {view.crop_box}."
                ),
                types.Part.from_bytes(data=view.data, mime_type="image/jpeg"),
            ]
        )

    return contents


def _map_annotation_payload_to_original(
    annotation_payload: dict,
    annotation_views: list[AnnotationView],
) -> dict:
    mapped_annotations = []

    for annotation in annotation_payload.get("damageAnnotations", []):
        view_index = _safe_photo_index(annotation.get("photoIndex"), len(annotation_views))
        if view_index >= len(annotation_views):
            continue

        view = annotation_views[view_index]
        crop_bbox = _box_2d_to_bbox(annotation.get("box_2d"), view.image_size)
        if not crop_bbox:
            continue

        left, top, _, _ = view.crop_box
        annotation["photoIndex"] = view.original_photo_index
        annotation["bbox"] = {
            "x": left + crop_bbox["x"],
            "y": top + crop_bbox["y"],
            "width": crop_bbox["width"],
            "height": crop_bbox["height"],
        }
        mapped_annotations.append(annotation)

    annotation_payload["damageAnnotations"] = mapped_annotations
    return annotation_payload


def _attach_damage_annotations(
    payload: dict,
    annotation_payload: dict,
    image_paths: list[Path],
    module: InspectionModule,
    clear_existing: bool = True,
) -> None:
    if clear_existing:
        for issue in payload.get("detectedIssues", []):
            issue["annotations"] = []
            issue["bbox"] = None

    image_sizes = [_image_size(path) for path in image_paths]
    allowed_areas = set(module.areas)
    defect_photos = _defect_photo_indexes(payload)
    # Photos the analysis already reported on: an unmatched box there is part of that finding or noise,
    # never a finding of its own.
    reported_photos = _issue_photo_indexes(payload.get("detectedIssues", []))
    fallback_issues: dict[tuple[int, str], dict] = {}
    # Boxes Gemini tied to an issue that the analysis didn't report on that photo.
    other_photo_boxes: list[tuple[dict, int, dict]] = []

    for annotation in annotation_payload.get("damageAnnotations", []):
        if _clamp_confidence(annotation.get("confidence")) < MIN_ANNOTATION_CONFIDENCE:
            continue

        area = annotation.get("area")
        if area not in allowed_areas:
            continue

        photo_index = _safe_photo_index(annotation.get("photoIndex"), len(image_paths))
        annotation["photoIndex"] = photo_index
        image_size = image_sizes[photo_index] if photo_index < len(image_sizes) else None
        bbox = annotation.get("bbox") or _box_2d_to_bbox(annotation.get("box_2d"), image_size)
        if not bbox:
            continue

        target_issue = _find_issue_for_annotation(payload, annotation)
        if target_issue and photo_index not in _issue_photos(target_issue):
            other_photo_boxes.append((target_issue, photo_index, bbox))
            continue
        if not target_issue:
            # Damage the analysis didn't report becomes a new issue only on a photo labeled as a defect
            # photo; on the photos that just document the house it would be an invented defect.
            if photo_index not in defect_photos or photo_index in reported_photos:
                continue
            target_issue = _fallback_issue_for_annotation(
                payload,
                fallback_issues,
                annotation,
                photo_index,
                module,
            )

        target_issue.setdefault("annotations", []).append(
            {"markerNumber": 1, "bbox": bbox, "photoIndex": photo_index}
        )

    # Boxes are drawn on the photo they were found on. An issue with no box on any of its own photos
    # takes the photo where its box was found (the same defect seen in another photo); an issue that
    # already has a box ignores boxes on photos it wasn't reported on.
    for issue, photo_index, bbox in other_photo_boxes:
        photos = _issue_photos(issue)
        if photo_index not in photos:
            if issue.get("annotations"):
                continue
            issue["photoIndexes"] = [*photos, photo_index]
        issue.setdefault("annotations", []).append({"markerNumber": 1, "bbox": bbox, "photoIndex": photo_index})


def _issues_without_annotations(payload: dict) -> list[dict]:
    return [
        issue
        for issue in payload.get("detectedIssues", [])
        if issue.get("riskLevel") != "Safe" and not issue.get("annotations")
    ]


def _safe_photo_index(value: object, photo_count: int) -> int:
    try:
        photo_index = int(value)
    except (TypeError, ValueError):
        return 0

    if photo_count <= 0:
        return 0
    return min(max(photo_index, 0), photo_count - 1)


def _box_2d_to_bbox(
    box_2d: list[int] | None,
    image_size: tuple[int, int] | None,
) -> dict | None:
    if not image_size or not isinstance(box_2d, list) or len(box_2d) != 4:
        return None

    image_width, image_height = image_size
    try:
        ymin, xmin, ymax, xmax = [int(value) for value in box_2d]
    except (TypeError, ValueError):
        return None

    ymin = min(max(ymin, 0), 1000)
    xmin = min(max(xmin, 0), 1000)
    ymax = min(max(ymax, 0), 1000)
    xmax = min(max(xmax, 0), 1000)

    if xmax <= xmin or ymax <= ymin:
        return None

    x = round(xmin * image_width / 1000)
    y = round(ymin * image_height / 1000)
    width = round((xmax - xmin) * image_width / 1000)
    height = round((ymax - ymin) * image_height / 1000)

    return _clamp_bbox(
        {"x": x, "y": y, "width": width, "height": height},
        image_width,
        image_height,
    )


def _find_issue_for_annotation(payload: dict, annotation: dict) -> dict | None:
    issue_id = annotation.get("issueId")
    if issue_id and issue_id != "extra":
        for issue in payload.get("detectedIssues", []):
            if issue.get("id") == issue_id:
                return issue

    # Without an issue id, only issues on the same photo can match: a box from another photo
    # would be drawn on pixels it was not found on.
    area = annotation.get("area")
    issue_type = _normalize_text(annotation.get("issueType", ""))
    candidates = [
        issue
        for issue in payload.get("detectedIssues", [])
        if issue.get("area") == area
        and annotation.get("photoIndex", 0) in _issue_photos(issue)
    ]

    if not candidates:
        return None

    for issue in candidates:
        existing_type = _normalize_text(issue.get("issueType", ""))
        if issue_type and (
            issue_type in existing_type
            or existing_type in issue_type
            or any(token in existing_type for token in issue_type.split())
        ):
            return issue

    return candidates[0]


def _fallback_issue_for_annotation(
    payload: dict,
    fallback_issues: dict[tuple[int, str], dict],
    annotation: dict,
    photo_index: int,
    module: InspectionModule,
) -> dict:
    area = annotation["area"]
    key = (photo_index, area)
    if key in fallback_issues:
        return fallback_issues[key]

    issue_type = annotation.get("issueType") or f"{area} damage"
    risk_level = annotation.get("riskLevel")
    if risk_level not in RISK_LEVELS:
        risk_level = "High Risk" if area in {"Ceiling", "Electrical outlets"} else "Medium Risk"

    confidence = _clamp_confidence(annotation.get("confidence"))
    issue_id = f"issue_{_area_slug(area)}_{len(payload.get('detectedIssues', [])) + 1:03d}"
    issue = {
        "id": issue_id,
        "photoIndex": photo_index,
        "area": area,
        "issueType": issue_type,
        "riskLevel": risk_level,
        "confidence": confidence,
        "location": f"Detected near {area.lower()}",
        "description": annotation.get("evidence") or f"Visible {issue_type.lower()} detected.",
        "details": annotation.get("evidence") or f"Visible {issue_type.lower()} detected.",
        "recommendation": _default_recommendation(area),
        "conditionLabel": _clean_text(issue_type, 60),
        "photoIndexes": [photo_index],
        "bbox": None,
        "annotations": [],
    }
    _normalize_report_fields(issue, module)
    payload.setdefault("detectedIssues", []).append(issue)
    _append_fallback_recommendation(payload, issue)
    fallback_issues[key] = issue
    return issue


def _append_fallback_recommendation(payload: dict, issue: dict) -> None:
    actions = payload.setdefault("recommendedActions", [])
    issue_type = _normalize_text(issue["issueType"])

    for action in actions:
        if action.get("area") != issue["area"]:
            continue
        action_type = _normalize_text(action.get("issueType", ""))
        if issue_type in action_type or action_type in issue_type:
            return

    actions.append(
        {
            "issueType": issue["issueType"],
            "area": issue["area"],
            "riskLevel": issue["riskLevel"],
            "description": issue["description"],
            "action": issue["recommendation"],
        }
    )


def _clamp_confidence(value: object) -> int:
    try:
        confidence = int(value)
    except (TypeError, ValueError):
        return 0
    return min(max(confidence, 0), 100)


def _area_slug(area: str) -> str:
    return area.lower().replace(" ", "_")


def _default_recommendation(area: str) -> str:
    if area == "Ceiling":
        return "Inspect the damaged ceiling area, repair the source of moisture or structural failure, and replace unstable material."
    if area == "Walls":
        return "Inspect the wall damage source, remove loose material, and repair plaster or finish."
    if area == "Windows":
        return "Inspect the damaged frame, sill, glass, and seals, then repair or replace affected parts."
    if area == "Floor":
        return "Inspect the damaged floor surface and repair cracks, holes, unevenness, or water damage."
    if area == "Electrical outlets":
        return "Turn off power to the affected circuit and have a licensed electrician inspect and repair it."
    return "Inspect and repair the visible damage."


def _gemini_compatible_schema(schema: dict) -> dict:
    unsupported_keys = {"additionalProperties"}
    converted = {}

    for key, value in schema.items():
        if key in unsupported_keys:
            continue

        if isinstance(value, dict):
            converted[key] = _gemini_compatible_schema(value)
        elif isinstance(value, list):
            converted[key] = [
                _gemini_compatible_schema(item) if isinstance(item, dict) else item
                for item in value
            ]
        else:
            converted[key] = value

    return converted


def _response_text(response) -> str:
    text_parts: list[str] = []

    for candidate in response.candidates or []:
        if not candidate.content:
            continue

        for part in candidate.content.parts or []:
            if getattr(part, "text", None):
                text_parts.append(part.text)

    return "".join(text_parts)


def _normalize_annotations(payload: dict, image_paths: list[Path]) -> None:
    image_sizes = [_image_size(path) for path in image_paths]
    normalized_issues = []

    for issue in payload.get("detectedIssues", []):
        annotations = issue.get("annotations") or []
        if not annotations and issue.get("bbox"):
            annotations = [{"markerNumber": 1, "bbox": issue["bbox"]}]

        # Each box is cleaned against its own photo.
        by_photo: dict[int, list[dict]] = {}
        for annotation in annotations:
            photo_index = annotation.get("photoIndex")
            if photo_index is None:
                photo_index = issue.get("photoIndex", 0)
            by_photo.setdefault(photo_index, []).append(annotation)

        cleaned = []
        for photo_index, photo_annotations in by_photo.items():
            image_size = image_sizes[photo_index] if photo_index < len(image_sizes) else None
            for annotation in _clean_annotations(photo_annotations, image_size, issue.get("area", "")):
                cleaned.append({**annotation, "photoIndex": photo_index})

        issue["annotations"] = cleaned
        issue.setdefault("location", f"Detected near {issue.get('area', 'room area')}")
        issue.setdefault("details", issue.get("description", "Visible damage detected."))
        normalized_issues.append(issue)

    if payload.get("inspectionType") != "interior":
        normalized_issues = _remove_cross_issue_overlaps(normalized_issues)

    marker_number = 1
    for issue in normalized_issues:
        for annotation in issue.get("annotations", []):
            annotation["markerNumber"] = marker_number
            marker_number += 1
        _set_legacy_bbox(issue)

    payload["detectedIssues"] = normalized_issues


def _set_legacy_bbox(issue: dict) -> None:
    """bbox: the first box on the issue's main photo (older clients read only this)."""
    main_photo = issue.get("photoIndex", 0)
    issue["bbox"] = next(
        (annotation["bbox"] for annotation in issue.get("annotations", []) if annotation.get("photoIndex") == main_photo),
        None,
    )


def _normalize_detected_issues(payload: dict) -> None:
    payload["detectedIssues"] = [
        issue
        for issue in payload.get("detectedIssues", [])
        if _is_valid_detected_issue(issue)
    ]


def _is_valid_detected_issue(issue: dict) -> bool:
    area = issue.get("area", "")
    text = _issue_text(issue)

    if area == "Floor" and not _mentions_actual_floor_damage(text):
        return False

    if area == "Windows" and _is_only_whole_window_description(text):
        issue["annotations"] = []
        issue["bbox"] = None

    return True


def _issue_text(issue: dict) -> str:
    return " ".join(
        str(issue.get(key, ""))
        for key in ("issueType", "location", "description", "details", "recommendation")
    ).lower()


def _mentions_actual_floor_damage(text: str) -> bool:
    floor_damage_terms = (
        "crack",
        "cracked",
        "broken tile",
        "broken flooring",
        "warped",
        "water-damaged floor",
        "water damaged floor",
        "floor stain",
        "floor hole",
        "uneven floor",
        "damaged floor surface",
        "floor surface damage",
        "subfloor damage",
        "slab crack",
    )
    debris_terms = ("debris", "rubble", "fallen plaster", "plaster chunks", "loose material")

    has_floor_damage = any(term in text for term in floor_damage_terms)
    has_debris_only_language = any(term in text for term in debris_terms)
    return has_floor_damage and not (has_debris_only_language and "crack" not in text)


def _is_only_whole_window_description(text: str) -> bool:
    whole_window_terms = ("window glass", "multi-pane window", "whole window", "window structure")
    specific_damage_terms = (
        "broken glass",
        "cracked glass",
        "damaged frame",
        "rotted frame",
        "seal failure",
        "damaged seal",
        "crumbling sill",
        "missing sill",
    )
    return any(term in text for term in whole_window_terms) and not any(
        term in text for term in specific_damage_terms
    )


def _normalize_recommended_actions(payload: dict) -> None:
    issue_areas = {issue["area"] for issue in payload.get("detectedIssues", [])}
    issue_types = {_normalize_text(issue["issueType"]) for issue in payload.get("detectedIssues", [])}
    actions = []

    for action in payload.get("recommendedActions", []):
        area = action.get("area")
        issue_type = _normalize_text(action.get("issueType", ""))
        if area not in issue_areas:
            continue
        if not any(issue_type in existing or existing in issue_type for existing in issue_types):
            if area == "Floor":
                continue
        actions.append(action)

    payload["recommendedActions"] = actions


def _normalize_area_statuses(payload: dict) -> None:
    issue_areas = {issue["area"] for issue in payload.get("detectedIssues", [])}

    for area in payload.get("areas", []):
        if not area.get("visible"):
            area["status"] = "not_visible"
            area["confidence"] = None
            continue
        if area["name"] in issue_areas:
            area["status"] = "issue_found"
        elif area.get("status") == "issue_found":
            area["status"] = "checked"
            area["note"] = "Visible area checked; no reportable issue confirmed."


def _normalize_risk_summary(payload: dict) -> None:
    severity = {"critical": 0, "high": 0, "medium": 0, "low": 0, "safe": 0}

    for issue in payload.get("detectedIssues", []):
        key = _risk_key(issue.get("riskLevel", "Safe"))
        severity[key] += 1

    if not payload.get("detectedIssues"):
        severity["safe"] = 1

    payload["severitySummary"] = severity
    severity_percentages = _risk_percentages(severity)
    payload["severityLevelSummary"] = [
        {
            "key": key,
            "label": label,
            "count": severity[key],
            "percentage": severity_percentages[key],
        }
        for key, label in (
            ("critical", "Critical Risk"),
            ("high", "High Risk"),
            ("medium", "Medium Risk"),
            ("low", "Low Risk"),
            ("safe", "Safe"),
        )
    ]
    risk_score = _risk_score(severity)
    payload["overallRisk"] = {
        "score": risk_score,
        "level": _risk_level(risk_score),
        "breakdown": {
            "critical": severity["critical"],
            "high": severity["high"],
            "medium": severity["medium"],
            "low": severity["low"],
            "safe": severity["safe"],
        },
        "breakdownPercentages": severity_percentages,
    }


def _risk_key(risk_level: str) -> str:
    if risk_level == "Critical Risk":
        return "critical"
    if risk_level == "High Risk":
        return "high"
    if risk_level == "Medium Risk":
        return "medium"
    if risk_level == "Low Risk":
        return "low"
    return "safe"


def _risk_score(severity: dict[str, int]) -> int:
    total = sum(severity.values()) or 1
    weighted = (
        severity["critical"] * 100
        + severity["high"] * 80
        + severity["medium"] * 50
        + severity["low"] * 25
        + severity["safe"] * 0
    )
    return round(weighted / total)


def _risk_percentages(severity: dict[str, int]) -> dict[str, int]:
    total = sum(severity.values()) or 1
    percentages = {
        key: round((value / total) * 100)
        for key, value in severity.items()
    }
    drift = 100 - sum(percentages.values())
    if drift and severity:
        largest_key = max(severity, key=lambda key: severity[key])
        percentages[largest_key] += drift
    return percentages


def _risk_level(score: int) -> str:
    if score >= 90:
        return "Critical Risk"
    if score >= 70:
        return "High Risk"
    if score >= 40:
        return "Medium Risk"
    if score > 0:
        return "Low Risk"
    return "Safe"


def _normalize_text(value: str) -> str:
    return " ".join(value.lower().replace("/", " ").replace("-", " ").split())


def _image_size(path: Path) -> tuple[int, int] | None:
    try:
        with Image.open(path) as image:
            return image.size
    except OSError:
        return None


def _clean_annotations(
    annotations: list[dict],
    image_size: tuple[int, int] | None,
    area: str,
) -> list[dict]:
    if not image_size:
        return annotations

    image_width, image_height = image_size
    cleaned = []

    for annotation in annotations:
        bbox = _clamp_bbox(annotation.get("bbox"), image_width, image_height)
        if not bbox or _is_oversized_bbox(bbox, image_width, image_height, area):
            continue
        cleaned.append({"markerNumber": annotation.get("markerNumber", 1), "bbox": bbox})

    if area not in {"Ceiling", "Walls"}:
        cleaned = _remove_containing_boxes(cleaned)

    prefer_larger_boxes = area in {"Ceiling", "Walls"}
    cleaned.sort(
        key=lambda item: item["bbox"]["width"] * item["bbox"]["height"],
        reverse=prefer_larger_boxes,
    )
    selected = []
    for annotation in cleaned:
        if any(_overlaps_too_much(annotation["bbox"], kept["bbox"]) for kept in selected):
            continue
        selected.append(annotation)

    selected = _remove_near_duplicate_boxes(selected)

    selected.sort(key=lambda item: (item["bbox"]["y"], item["bbox"]["x"]))
    return selected


def _remove_near_duplicate_boxes(annotations: list[dict]) -> list[dict]:
    result = []

    for annotation in annotations:
        bbox = annotation["bbox"]
        if any(_is_near_duplicate_bbox(bbox, kept["bbox"]) for kept in result):
            continue
        result.append(annotation)

    return result


def _remove_cross_issue_overlaps(issues: list[dict]) -> list[dict]:
    selected_by_photo: dict[int, list[dict]] = {}

    candidates = []
    for issue_index, issue in enumerate(issues):
        for annotation_index, annotation in enumerate(issue.get("annotations", [])):
            photo_index = annotation.get("photoIndex", issue.get("photoIndex", 0))
            candidates.append(
                {
                    "issue_index": issue_index,
                    "annotation_index": annotation_index,
                    "photo_index": photo_index,
                    "bbox": annotation["bbox"],
                    "score": _annotation_keep_score(issue, annotation),
                }
            )

    candidates.sort(key=lambda item: item["score"], reverse=True)
    kept_keys: set[tuple[int, int]] = set()

    for candidate in candidates:
        photo_index = candidate["photo_index"]
        selected = selected_by_photo.setdefault(photo_index, [])
        if any(_is_same_visual_area(candidate["bbox"], kept["bbox"]) for kept in selected):
            continue

        selected.append(candidate)
        kept_keys.add((candidate["issue_index"], candidate["annotation_index"]))

    for issue_index, issue in enumerate(issues):
        annotations = []
        for annotation_index, annotation in enumerate(issue.get("annotations", [])):
            if (issue_index, annotation_index) in kept_keys:
                annotations.append(annotation)

        issue["annotations"] = annotations

    return issues


def _annotation_keep_score(issue: dict, annotation: dict) -> tuple[int, int, int]:
    bbox = annotation["bbox"]
    area = bbox["width"] * bbox["height"]
    return (
        -area,
        _risk_priority(issue.get("riskLevel", "Safe")),
        _clamp_confidence(issue.get("confidence")),
    )


def _risk_priority(risk_level: str) -> int:
    if risk_level == "Critical Risk":
        return 4
    if risk_level == "High Risk":
        return 3
    if risk_level == "Medium Risk":
        return 2
    if risk_level == "Low Risk":
        return 1
    return 0


def _is_same_visual_area(first: dict, second: dict) -> bool:
    intersection = _intersection_area(first, second)
    if intersection == 0:
        return False

    first_area = first["width"] * first["height"]
    second_area = second["width"] * second["height"]
    smaller_area = min(first_area, second_area)
    larger_area = max(first_area, second_area)
    union_area = first_area + second_area - intersection
    size_similarity = smaller_area / larger_area
    center_distance = _bbox_center_distance_ratio(first, second)

    if intersection / union_area > 0.48:
        return True

    if size_similarity > 0.55 and intersection / smaller_area > 0.72:
        return True

    return center_distance < 0.12 and intersection / smaller_area > 0.55


def _bbox_center_distance_ratio(first: dict, second: dict) -> float:
    first_center_x = first["x"] + first["width"] / 2
    first_center_y = first["y"] + first["height"] / 2
    second_center_x = second["x"] + second["width"] / 2
    second_center_y = second["y"] + second["height"] / 2

    first_area = first["width"] * first["height"]
    second_area = second["width"] * second["height"]
    average_box_size = ((first_area + second_area) / 2) ** 0.5
    if average_box_size <= 0:
        return 1

    distance = (
        (first_center_x - second_center_x) ** 2
        + (first_center_y - second_center_y) ** 2
    ) ** 0.5
    return distance / average_box_size


def _is_near_duplicate_bbox(first: dict, second: dict) -> bool:
    intersection = _intersection_area(first, second)
    if intersection == 0:
        return False

    first_area = first["width"] * first["height"]
    second_area = second["width"] * second["height"]
    smaller_area = min(first_area, second_area)
    larger_area = max(first_area, second_area)

    similar_size = smaller_area / larger_area > 0.55
    return similar_size and intersection / smaller_area > 0.55


def _clamp_bbox(bbox: dict | None, image_width: int, image_height: int) -> dict | None:
    if not bbox:
        return None

    x = max(0, int(bbox.get("x", 0)))
    y = max(0, int(bbox.get("y", 0)))
    width = max(0, int(bbox.get("width", 0)))
    height = max(0, int(bbox.get("height", 0)))

    if _looks_normalized_bbox(x, y, width, height, image_width, image_height):
        x = round(x * image_width / 1000)
        y = round(y * image_height / 1000)
        width = round(width * image_width / 1000)
        height = round(height * image_height / 1000)

    x2 = min(image_width, x + width)
    y2 = min(image_height, y + height)
    width = x2 - x
    height = y2 - y

    if width < 8 or height < 8:
        return None

    return {"x": x, "y": y, "width": width, "height": height}


def _looks_normalized_bbox(
    x: int,
    y: int,
    width: int,
    height: int,
    image_width: int,
    image_height: int,
) -> bool:
    values = [x, y, width, height]
    fits_normalized_range = all(0 <= value <= 1000 for value in values)
    exceeds_image_bounds = x + width > image_width or y + height > image_height
    return fits_normalized_range and exceeds_image_bounds


def _is_oversized_bbox(bbox: dict, image_width: int, image_height: int, area: str) -> bool:
    area_ratio = (bbox["width"] * bbox["height"]) / (image_width * image_height)
    width_ratio = bbox["width"] / image_width
    height_ratio = bbox["height"] / image_height
    touches_left_or_right = bbox["x"] <= 2 or bbox["x"] + bbox["width"] >= image_width - 2
    touches_top_or_bottom = bbox["y"] <= 2 or bbox["y"] + bbox["height"] >= image_height - 2

    if area in BROAD_SURFACE_AREAS:
        max_area_ratio = 0.32
        max_width_ratio = 0.9
        max_height_ratio = 0.75 if area != "Ceiling" else 0.55
        edge_area_ratio = 0.18
    elif area in WALL_LIKE_AREAS:
        max_area_ratio = 0.26
        max_width_ratio = 0.72
        max_height_ratio = 0.58
        edge_area_ratio = 0.18
    elif area == "Floor":
        max_area_ratio = 0.16
        max_width_ratio = 0.65
        max_height_ratio = 0.5
        edge_area_ratio = 0.09
    elif area in OPENING_AREAS:
        max_area_ratio = 0.16
        max_width_ratio = 0.46
        max_height_ratio = 0.82
        edge_area_ratio = 0.08
    elif area in COMPONENT_AREAS:
        max_area_ratio = 0.28
        max_width_ratio = 0.8
        max_height_ratio = 0.8
        edge_area_ratio = 0.16
    else:
        # Small parts such as outlets and switches.
        max_area_ratio = 0.06
        max_width_ratio = 0.35
        max_height_ratio = 0.35
        edge_area_ratio = 0.04

    clipped_large_box = (
        (touches_left_or_right or touches_top_or_bottom)
        and area_ratio > edge_area_ratio
    )

    return (
        area_ratio > max_area_ratio
        or width_ratio > max_width_ratio
        or height_ratio > max_height_ratio
        or clipped_large_box
    )


def _remove_containing_boxes(annotations: list[dict]) -> list[dict]:
    result = []
    for annotation in annotations:
        bbox = annotation["bbox"]
        contains_smaller = False

        for other in annotations:
            other_bbox = other["bbox"]
            if bbox == other_bbox:
                continue

            bbox_area = bbox["width"] * bbox["height"]
            other_area = other_bbox["width"] * other_bbox["height"]
            if other_area >= bbox_area or bbox_area / other_area < 2.5:
                continue

            if _intersection_area(bbox, other_bbox) / other_area > 0.9:
                contains_smaller = True
                break

        if not contains_smaller:
            result.append(annotation)

    return result


def _overlaps_too_much(first: dict, second: dict) -> bool:
    intersection = _intersection_area(first, second)
    if intersection == 0:
        return False

    first_area = first["width"] * first["height"]
    second_area = second["width"] * second["height"]
    smaller_area = min(first_area, second_area)
    union_area = first_area + second_area - intersection

    return intersection / union_area > 0.28 or intersection / smaller_area > 0.68


def _intersection_area(first: dict, second: dict) -> int:
    left = max(first["x"], second["x"])
    top = max(first["y"], second["y"])
    right = min(first["x"] + first["width"], second["x"] + second["width"])
    bottom = min(first["y"] + first["height"], second["y"] + second["height"])

    if right <= left or bottom <= top:
        return 0
    return (right - left) * (bottom - top)


def _analysis_image_contents(image_paths: list[Path]) -> list[str | types.Part]:
    """Every photo, labeled with its photoIndex, shrunk until all of them fit in one request."""
    for max_edge in ANALYSIS_IMAGE_MAX_EDGES:
        images = [_photo_jpeg_bytes(path, max_edge) for path in image_paths]
        if sum(len(data) for data in images) <= GEMINI_REQUEST_IMAGE_BYTES:
            break

    contents: list[str | types.Part] = []
    for photo_index, data in enumerate(images):
        # Without a label the model has to count images to know a photo's index, which is
        # error-prone in large uploads and would put findings on the wrong photo.
        contents.extend(
            [
                f"Photo {photo_index}. Use photoIndex {photo_index} for issues seen in this photo.",
                types.Part.from_bytes(data=data, mime_type="image/jpeg"),
            ]
        )
    return contents


def _photo_jpeg_bytes(path: Path, max_edge: int) -> bytes:
    with Image.open(path) as image:
        return _encode_jpeg(image.convert("RGB"), max_edge)


# ---------------------------------------------------------------- report fields, photo labels, circles


def _issue_photos(issue: dict) -> list[int]:
    """All photos of an issue, main photo first."""
    photos = issue.get("photoIndexes") or []
    return photos if photos else [issue.get("photoIndex", 0)]


def _issue_photo_indexes(issues: list[dict]) -> set[int]:
    return {photo for issue in issues for photo in _issue_photos(issue)}


def _defect_photo_indexes(payload: dict) -> set[int]:
    return {label["photoIndex"] for label in payload.get("photoLabels", []) if label.get("kind") == "defect"}


def _clean_text(value: object, max_length: int = MAX_TEXT_LENGTH) -> str:
    return " ".join(str(value).split())[:max_length] if isinstance(value, str) else ""


def _normalize_issue_photos(issue: dict, photo_count: int) -> None:
    """photoIndexes: valid, unique, main photo first; photoIndex is the main photo."""
    photos = []
    candidates = issue.get("photoIndexes") if isinstance(issue.get("photoIndexes"), list) else []
    if not candidates or issue.get("photoIndex") not in candidates:
        candidates = [issue.get("photoIndex", 0), *candidates]
    for value in candidates:
        photo = _safe_photo_index(value, photo_count)
        if photo not in photos:
            photos.append(photo)
    issue["photoIndexes"] = photos
    issue["photoIndex"] = photos[0]


def _order_issue_photos(issue: dict) -> None:
    """Puts the photos that have boxes first, so the main photo shows the defect marked."""
    boxed = {annotation.get("photoIndex") for annotation in issue.get("annotations", [])}
    photos = _issue_photos(issue)
    issue["photoIndexes"] = [photo for photo in photos if photo in boxed] + [
        photo for photo in photos if photo not in boxed
    ]
    issue["photoIndex"] = issue["photoIndexes"][0]
    _set_legacy_bbox(issue)


def _option(value: object, options: tuple[str, ...]) -> str | None:
    text = _clean_text(value, 100).lower()
    return next((option for option in options if option.lower() == text), None)


def _normalize_report_fields(issue: dict, module: InspectionModule) -> None:
    category = _clean_text(issue.get("category"), 100).upper()
    allowed_categories = {*module.report_categories, GENERAL_CATEGORY}
    issue["category"] = category if category in allowed_categories else GENERAL_CATEGORY
    issue["subcategory"] = _clean_text(issue.get("subcategory"), 100) or GENERAL_SUBCATEGORY
    issue["conditionLabel"] = _clean_text(issue.get("conditionLabel"), 60) or None
    issue["trade"] = _clean_text(issue.get("trade"), 60) or None
    issue["task"] = _option(issue.get("task"), TASK_OPTIONS)
    issue["time"] = _option(issue.get("time"), TIME_OPTIONS)
    issue["cost"] = _option(issue.get("cost"), COST_OPTIONS)
    summary = issue.get("summarySuggested")
    issue["summarySuggested"] = (
        summary
        if isinstance(summary, bool)
        else issue.get("riskLevel") in {"Medium Risk", "High Risk", "Critical Risk"}
    )
    report_text = _clean_text(issue.get("reportText"))
    if not report_text:
        report_text = " ".join(
            _as_sentence(issue.get(key)) for key in ("details", "recommendation") if _as_sentence(issue.get(key))
        )
    report_text = report_text or _as_sentence(issue.get("issueType")) or "Defect observed."
    issue["reportText"] = report_text[0].upper() + report_text[1:]


def _as_sentence(value: object) -> str:
    text = _clean_text(value)
    if not text:
        return ""
    return text if text[-1] in ".!?" else f"{text}."


def _normalize_photo_labels(payload: dict, photo_count: int) -> None:
    """One label per photo, in photo order; photos the model left out count as description photos."""
    labels: dict[int, dict] = {}
    for label in payload.get("photoLabels") or []:
        if not isinstance(label, dict):
            continue
        try:
            photo = int(label.get("photoIndex"))
        except (TypeError, ValueError):
            continue
        if not 0 <= photo < photo_count or photo in labels:
            continue
        kind = label.get("kind") if label.get("kind") in PHOTO_KINDS else "description"
        labels[photo] = {"photoIndex": photo, "kind": kind, "caption": _clean_text(label.get("caption"), 120)}
    payload["photoLabels"] = [
        labels.get(photo, {"photoIndex": photo, "kind": "description", "caption": ""})
        for photo in range(photo_count)
    ]


def _finalize_photo_labels(payload: dict, photo_count: int) -> None:
    """A photo is a defect photo exactly when one of the reported (not "Safe") issues is on it."""
    defect_photos = _issue_photo_indexes(
        [issue for issue in payload.get("detectedIssues", []) if issue.get("riskLevel") != "Safe"]
    )
    for label in payload["photoLabels"]:
        label["kind"] = "defect" if label["photoIndex"] in defect_photos else "description"


def _normalize_description_suggestions(payload: dict, module: InspectionModule, photo_count: int) -> None:
    """Known fields only, valid photos, and one entry per field and value (their photos merged)."""
    fields = {field.name.lower(): field.name for field in module.description_fields}
    merged: dict[tuple[str, str], dict] = {}
    for item in payload.pop("descriptions", None) or []:
        if not isinstance(item, dict):
            continue
        field = fields.get(_clean_text(item.get("field"), 200).rstrip(":").lower())
        value = _clean_text(item.get("value"), 200)
        if not field or not value:
            continue
        photos = []
        for photo in item.get("photoIndexes") or []:
            try:
                photo = int(photo)
            except (TypeError, ValueError):
                continue
            if 0 <= photo < photo_count and photo not in photos:
                photos.append(photo)
        key = (field, value.lower())
        if key in merged:
            merged[key]["photoIndexes"] += [photo for photo in photos if photo not in merged[key]["photoIndexes"]]
            continue
        confidence = item.get("confidence")
        merged[key] = {
            "field": field,
            "value": value,
            "photoIndexes": photos,
            "confidence": _clamp_confidence(confidence) if confidence is not None else None,
        }
    payload["descriptionSuggestions"] = list(merged.values())


def _assign_description_photos(payload: dict, module: InspectionModule) -> None:
    """Every description photo in the report once, as in the inspector's reports.

    Suggestions go in the module's field order, and a photo stays only with the first one that lists it. The
    description photos no suggestion uses go to a "General" suggestion, as the inspector puts his other photos
    under the section's General text.
    """
    order = {field.name: position for position, field in enumerate(module.description_fields)}
    suggestions = sorted(payload["descriptionSuggestions"], key=lambda item: order.get(item["field"], len(order)))
    used: set[int] = set()
    for suggestion in suggestions:
        suggestion["photoIndexes"] = [photo for photo in suggestion["photoIndexes"] if photo not in used]
        used.update(suggestion["photoIndexes"])
    leftover = [
        label["photoIndex"]
        for label in payload["photoLabels"]
        if label["kind"] == "description" and label["photoIndex"] not in used
    ]
    if leftover:
        # First, as his General photos come right after the section's General text.
        suggestions.insert(
            0, {"field": GENERAL_FIELD, "value": GENERAL_PHOTOS_VALUE, "photoIndexes": leftover, "confidence": None}
        )
    payload["descriptionSuggestions"] = suggestions


def _attach_issue_circles(payload: dict, image_paths: list[Path]) -> None:
    """issue["photos"]: each photo of the issue with red circles around its boxes (fractions of the photo)."""
    image_sizes = [_image_size(path) for path in image_paths]
    for issue in payload.get("detectedIssues", []):
        photos = []
        for photo in _issue_photos(issue):
            size = image_sizes[photo] if photo < len(image_sizes) else None
            boxes = [
                annotation["bbox"]
                for annotation in issue.get("annotations", [])
                if annotation.get("photoIndex") == photo and size
            ]
            circles = [_circle_for_bbox(box, size) for box in _merge_overlapping_boxes(boxes)] if size else []
            photos.append({"photoIndex": photo, "circles": circles[:MAX_CIRCLES_PER_PHOTO], "circledImageUrl": None})
        issue["photos"] = photos


CIRCLE_MERGE_OVERLAP = 0.1


def _merge_overlapping_boxes(boxes: list[dict]) -> list[dict]:
    """Joins boxes whose circles would overlap a lot into one box around them, so one defect gets one
    circle instead of a tangle of crossing ellipses. Overlap is measured on the circles' padded extents:
    the shared area as a share of the smaller one."""

    def padded(box: dict) -> tuple[float, float, float, float]:
        cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
        half_w, half_h = box["width"] / 2 * CIRCLE_PADDING, box["height"] / 2 * CIRCLE_PADDING
        return cx - half_w, cy - half_h, cx + half_w, cy + half_h

    def overlap(a: dict, b: dict) -> float:
        ax0, ay0, ax1, ay1 = padded(a)
        bx0, by0, bx1, by1 = padded(b)
        shared = max(0.0, min(ax1, bx1) - max(ax0, bx0)) * max(0.0, min(ay1, by1) - max(ay0, by0))
        smaller = min((ax1 - ax0) * (ay1 - ay0), (bx1 - bx0) * (by1 - by0))
        return shared / smaller if smaller > 0 else 0.0

    merged = [dict(box) for box in boxes]
    changed = True
    while changed:
        changed = False
        for i in range(len(merged)):
            for j in range(i + 1, len(merged)):
                if overlap(merged[i], merged[j]) >= CIRCLE_MERGE_OVERLAP:
                    a, b = merged[i], merged[j]
                    x0, y0 = min(a["x"], b["x"]), min(a["y"], b["y"])
                    x1 = max(a["x"] + a["width"], b["x"] + b["width"])
                    y1 = max(a["y"] + a["height"], b["y"] + b["height"])
                    merged[i] = {"x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0}
                    del merged[j]
                    changed = True
                    break
            if changed:
                break
    return merged


def _circle_for_bbox(bbox: dict, image_size: tuple[int, int]) -> dict:
    width, height = image_size
    min_radius = MIN_CIRCLE_RADIUS * min(width, height)
    rx = max(bbox["width"] / 2 * CIRCLE_PADDING, min_radius)
    ry = max(bbox["height"] / 2 * CIRCLE_PADDING, min_radius)
    return {
        "cx": round(min(max((bbox["x"] + bbox["width"] / 2) / width, 0), 1), 4),
        "cy": round(min(max((bbox["y"] + bbox["height"] / 2) / height, 0), 1), 4),
        "rx": round(min(rx / width, 1), 4),
        "ry": round(min(ry / height, 1), 4),
    }
