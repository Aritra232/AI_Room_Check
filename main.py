import asyncio
from datetime import date
from enum import StrEnum
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from fastapi import FastAPI, File, Form, HTTPException, Query, UploadFile
from fastapi import Path as PathParam
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from PIL import Image
from pydantic import TypeAdapter, ValidationError

from service.app import progress
from service.app.config import settings
from service.app.db import get_room_analysis, save_room_analysis, save_room_confirmation
from service.app.inspection_modules import INSPECTION_MODULES, INSPECTION_TYPE_NAMES, get_inspection_module
from service.app.report_style import (
    COST_OPTIONS,
    GENERAL_CATEGORY,
    GENERAL_SUBCATEGORY,
    STYLE_EXAMPLES,
    TASK_OPTIONS,
    TIME_OPTIONS,
)
from service.app.schemas import (
    MAX_CIRCLES_PER_PHOTO,
    Circle,
    ConfirmAnalysisRequest,
    ConfirmAnalysisResponse,
    RoomAnalysis,
    RoomAnalysisResponse,
)
from service.app.services.annotation import create_annotated_images, create_circled_images, draw_circles
from service.app.services.gemini_room_analyzer import analyze_room_photos
from service.app.services.s3_storage import analysis_image_key, upload_images
from service.app.services.storage import (
import utils.transport
import utils.session
    MAX_UPLOAD_BYTES,
    UnsupportedImageError,
    load_working_image,
    save_uploads,
)


app = FastAPI(title=settings.app_name)


# Every module name and alias ("roof" is the older name of "roofing").
InspectionType = StrEnum("InspectionType", {name: name for name in INSPECTION_TYPE_NAMES})

CIRCLES_ADAPTER = TypeAdapter(list[Circle])

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post(
    "/api/users/{user_id}/inspections/{inspection_type}/analyze",
    response_model=RoomAnalysisResponse,
)
async def analyze_inspection(
    user_id: str,
    inspection_type: InspectionType,
    photos: list[UploadFile] = File(...),
    progress_id: str | None = Query(None, alias="progressId", pattern=r"^[A-Za-z0-9_-]{8,100}$"),
) -> RoomAnalysis:
    try:
        return await _analyze_inspection(user_id, inspection_type.value, photos, progress_id)
    except Exception:
        progress.update(progress_id, 0, "Failed")
        raise


@app.get("/api/progress/{progress_id}")
async def analysis_progress(progress_id: str = PathParam(..., pattern=r"^[A-Za-z0-9_-]{8,100}$")) -> dict:
    """How far a running analysis is: {"percent": 0-100, "stage": "...", "done": bool}. See service/app/progress.py."""
    return progress.get(progress_id)


async def _analyze_inspection(
    user_id: str,
    inspection_type: str,
    photos: list[UploadFile],
    progress_id: str | None = None,
) -> RoomAnalysis:
    if not photos:
        raise HTTPException(status_code=400, detail="At least one inspection photo is required.")

    try:
        module = get_inspection_module(inspection_type)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    room_id = f"{module.key}_{uuid4().hex}"
    analysis_id = uuid4().hex

    progress.update(progress_id, 1, "Preparing the photos")
    with TemporaryDirectory(prefix="room-inspection-") as temp_dir:
        analysis_dir = Path(temp_dir) / "analysis"
        original_paths = await save_uploads(photos, analysis_dir / "originals")
        progress.update(progress_id, 5, "AI is reading the photos")

        ai_result = await analyze_room_photos(
            user_id,
            room_id,
            original_paths,
            analysis_id,
            module.key,
            progress_id,
        )
        progress.update(progress_id, 90, "Marking the photos")
        # Numbered boxes on every photo (the app's analysis screen), and each issue's photos with
        # only its own red circles (the report).
        annotated_paths = await asyncio.to_thread(
            create_annotated_images,
            original_paths,
            ai_result.detectedIssues,
            analysis_dir / "annotated",
            f"{room_id}_{analysis_id}",
        )
        circled_images = await asyncio.to_thread(
            create_circled_images,
            original_paths,
            ai_result.detectedIssues,
            analysis_dir / "circled",
        )
        uploads = [
            (path, analysis_image_key(user_id, room_id, analysis_id, f"annotated/photo-{index + 1}.jpg"))
            for index, path in enumerate(annotated_paths)
        ] + [
            (
                image.path,
                analysis_image_key(
                    user_id,
                    room_id,
                    analysis_id,
                    f"circled/issue-{image.issue_index + 1}-photo-{image.photo_index + 1}.jpg",
                ),
            )
            for image in circled_images
        ]
        progress.update(progress_id, 94, "Saving the images")
        urls = await upload_images(uploads)

    annotated_urls = urls[: len(annotated_paths)]
    for image, url in zip(circled_images, urls[len(annotated_paths):]):
        ai_result.detectedIssues[image.issue_index].photos[image.slot].circledImageUrl = url

    analysis_data = ai_result.model_dump()
    analysis_data.update(
        {
            "userId": user_id,
            "inspectionType": module.key,
            "originalImageUrls": [],
            "annotatedImageUrl": annotated_urls[0] if annotated_urls else None,
            "annotatedImages": annotated_urls,
        }
    )
    analysis_data["reportPreview"] = _build_report_preview(analysis_data)
    analysis = RoomAnalysis(**analysis_data)

    await save_room_analysis(user_id, room_id, analysis.model_dump())
    progress.update(progress_id, 100, "Done", done=True)
    return analysis


@app.get(
    "/api/users/{user_id}/inspections/{inspection_type}/{room_id}/analysis",
    response_model=RoomAnalysisResponse,
)
async def inspection_analysis(
    user_id: str,
    inspection_type: InspectionType,
    room_id: str,
) -> RoomAnalysis:
    try:
        module = get_inspection_module(inspection_type.value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    analysis = await get_room_analysis(user_id, room_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="No analysis found for this inspection.")
    # Older analyses were saved under a module's old name ("roof").
    if analysis.get("inspectionType", "interior") not in module.names:
        raise HTTPException(status_code=404, detail="No analysis found for this inspection type.")
    return RoomAnalysis(**analysis)


@app.post(
    "/api/users/{user_id}/inspections/{inspection_type}/{room_id}/analysis/confirm",
    response_model=ConfirmAnalysisResponse,
)
async def confirm_inspection_analysis(
    user_id: str,
    inspection_type: InspectionType,
    room_id: str,
    payload: ConfirmAnalysisRequest,
) -> ConfirmAnalysisResponse:
    try:
        get_inspection_module(inspection_type.value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    await save_room_confirmation(user_id, room_id, payload.model_dump())
    return ConfirmAnalysisResponse(userId=user_id, roomId=room_id, status="saved")


@app.get("/api/report-options")
async def report_options() -> dict:
    """The lists the AI writes reports with, so the app can offer the same choices when the inspector types.

    Per module: its description fields (with typical values) and finding categories. Then the catch-all
    category and the Task / Time / Cost options. All are placeholders until the client sends his own lists.
    """
    condition_labels: list[str] = []
    for example in STYLE_EXAMPLES:
        if example.condition_label and example.condition_label not in condition_labels:
            condition_labels.append(example.condition_label)
    return {
        "modules": {
            key: {
                "displayName": module.display_name,
                "descriptionFields": [
                    {"name": field.name, "examples": list(field.examples)} for field in module.description_fields
                ],
                "categories": list(module.report_categories),
            }
            for key, module in INSPECTION_MODULES.items()
        },
        "generalCategory": {"category": GENERAL_CATEGORY, "subcategory": GENERAL_SUBCATEGORY},
        "conditionLabelExamples": condition_labels,
        "taskOptions": list(TASK_OPTIONS),
        "timeOptions": list(TIME_OPTIONS),
        "costOptions": list(COST_OPTIONS),
    }


@app.post("/api/annotations/circles", response_class=Response)
async def draw_photo_circles(
    photo: UploadFile = File(...),
    circles: str = Form(..., description='JSON list of {"cx", "cy", "rx", "ry"}, fractions of the upright photo.'),
) -> Response:
    """Draws red circles on a photo (the inspector moved or resized them) and returns the JPG.

    The photo is made upright and shrunk the same way as for analysis, so circle positions mean the
    same thing here as in the analysis results. Nothing is stored.
    """
    try:
        parsed = CIRCLES_ADAPTER.validate_json(circles)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=f"Invalid circles: {exc.errors()[0]['msg']}") from exc
    if len(parsed) > MAX_CIRCLES_PER_PHOTO:
        raise HTTPException(status_code=422, detail=f"At most {MAX_CIRCLES_PER_PHOTO} circles per photo.")
    contents = await photo.read(MAX_UPLOAD_BYTES + 1)
    if not contents:
        raise HTTPException(status_code=400, detail=f"{photo.filename} is empty.")
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail=f"{photo.filename} is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.")
    try:
        image = await asyncio.to_thread(load_working_image, contents)
    except UnsupportedImageError as exc:
        raise HTTPException(status_code=400, detail=f"{photo.filename} must be a JPG, PNG, or WEBP image.") from exc
    except (OSError, ValueError, Image.DecompressionBombError) as exc:
        raise HTTPException(status_code=400, detail=f"{photo.filename} could not be read as an image.") from exc

    def render() -> bytes:
        buffer = BytesIO()
        draw_circles(image, parsed).save(buffer, format="JPEG", quality=90, optimize=True)
        return buffer.getvalue()

    return Response(content=await asyncio.to_thread(render), media_type="image/jpeg")


def _build_report_preview(analysis: dict) -> dict:
    findings = []
    original_urls = analysis["originalImageUrls"]
    annotated_urls = analysis["annotatedImages"]

    for issue in analysis["detectedIssues"]:
        photo_index = issue["photoIndex"]
        # The preview shows the issue's main photo, so only the numbers drawn on that photo.
        annotations = [
            item
            for item in issue.get("annotations", [])
            if item.get("photoIndex") in (None, photo_index)
        ]
        findings.append(
            {
                "id": issue["id"],
                "area": issue["area"],
                "issueType": issue["issueType"],
                "riskLevel": issue["riskLevel"],
                "confidence": issue["confidence"],
                "location": issue["location"],
                "details": issue["details"],
                "recommendedAction": issue["recommendation"],
                "imageUrl": original_urls[photo_index] if photo_index < len(original_urls) else None,
                "annotatedImageUrl": annotated_urls[photo_index] if photo_index < len(annotated_urls) else None,
                "markerNumbers": [item["markerNumber"] for item in annotations],
            }
        )

    severity = analysis["severitySummary"]
    executive_summary = (
        f"A total of {analysis['issuesFound']} issues were identified during the inspection. "
        f"{severity['critical'] + severity['high']} high risk issues require immediate attention."
    )

    return {
        "overview": {
            "propertyName": "Property Inspection",
            "propertyAddress": "Address not provided",
            "inspectionDate": date.today().strftime("%b %d, %Y"),
            "inspector": "PropertyGuard AI",
            "executiveSummary": executive_summary,
        },
        "findings": findings,
        "recommendations": analysis["recommendedActions"],
    }
