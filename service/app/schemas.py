from typing import Literal

from pydantic import BaseModel, Field


InspectionArea = str
RiskLevel = Literal["Safe", "Low Risk", "Medium Risk", "High Risk", "Critical Risk"]
AreaStatus = Literal["checked", "issue_found", "not_visible", "needs_more_photo"]


class BoundingBox(BaseModel):
    x: int = Field(ge=0)
    y: int = Field(ge=0)
    width: int = Field(gt=0)
    height: int = Field(gt=0)


class AnnotationRegion(BaseModel):
    markerNumber: int = Field(ge=1)
    bbox: BoundingBox
    # The photo this box is on. Older analyses left it out: the box is then on the issue's photoIndex.
    photoIndex: int | None = Field(default=None, ge=0)


class Circle(BaseModel):
    """A red circle (ellipse) on a photo, as fractions of the upright photo's width (cx, rx) and height (cy, ry)."""

    cx: float = Field(ge=0, le=1)
    cy: float = Field(ge=0, le=1)
    rx: float = Field(gt=0, le=1)
    ry: float = Field(gt=0, le=1)


MAX_CIRCLES_PER_PHOTO = 20


class IssuePhoto(BaseModel):
    """One photo of an issue, with the circles around the defect and that photo with the circles drawn."""

    photoIndex: int = Field(ge=0)
    circles: list[Circle] = Field(default_factory=list)
    circledImageUrl: str | None = None


class PhotoLabel(BaseModel):
    photoIndex: int = Field(ge=0)
    kind: Literal["description", "defect"]
    caption: str = ""


class DescriptionSuggestion(BaseModel):
    """A Description line read from the photos ("Sloped roofing material: Asphalt shingles"), for the inspector to confirm."""

    field: str
    value: str
    photoIndexes: list[int] = Field(default_factory=list)
    confidence: int | None = Field(default=None, ge=0, le=100)


class AreaResult(BaseModel):
    name: InspectionArea
    visible: bool
    status: AreaStatus
    confidence: int | None = Field(default=None, ge=0, le=100)
    note: str


class DetectedIssue(BaseModel):
    id: str
    photoIndex: int = Field(ge=0)
    area: InspectionArea
    issueType: str
    riskLevel: RiskLevel
    confidence: int = Field(ge=0, le=100)
    location: str
    description: str
    details: str
    recommendation: str
    # All photos that show this defect, main photo first (photoIndex is the first one).
    photoIndexes: list[int] = Field(default_factory=list)
    # The inspector's report: heading, condition, text in his style, who fixes it, Task / Time / Cost.
    category: str | None = None
    subcategory: str | None = None
    conditionLabel: str | None = None
    reportText: str | None = None
    trade: str | None = None
    task: str | None = None
    time: str | None = None
    cost: str | None = None
    summarySuggested: bool | None = None
    photos: list[IssuePhoto] = Field(default_factory=list)
    bbox: BoundingBox | None = None
    annotations: list[AnnotationRegion] = Field(default_factory=list)


class PublicDetectedIssue(BaseModel):
    id: str
    photoIndex: int = Field(ge=0)
    area: InspectionArea
    issueType: str
    riskLevel: RiskLevel
    confidence: int = Field(ge=0, le=100)
    location: str
    description: str
    details: str
    recommendation: str
    # All photos that show this defect, main photo first (photoIndex is the first one).
    photoIndexes: list[int] = Field(default_factory=list)
    # The inspector's report: heading, condition, text in his style, who fixes it, Task / Time / Cost.
    category: str | None = None
    subcategory: str | None = None
    conditionLabel: str | None = None
    reportText: str | None = None
    trade: str | None = None
    task: str | None = None
    time: str | None = None
    cost: str | None = None
    summarySuggested: bool | None = None
    photos: list[IssuePhoto] = Field(default_factory=list)


class ReportFinding(BaseModel):
    id: str
    area: InspectionArea
    issueType: str
    riskLevel: RiskLevel
    confidence: int = Field(ge=0, le=100)
    location: str
    details: str
    recommendedAction: str
    imageUrl: str | None = None
    annotatedImageUrl: str | None = None
    markerNumbers: list[int] = Field(default_factory=list)


class RecommendedAction(BaseModel):
    issueType: str
    area: InspectionArea
    riskLevel: RiskLevel
    description: str
    action: str


class SeveritySummaryItem(BaseModel):
    key: str
    label: RiskLevel
    count: int = Field(ge=0)
    percentage: int = Field(ge=0, le=100)


class OverallRisk(BaseModel):
    score: int = Field(ge=0, le=100)
    level: RiskLevel
    breakdown: dict[str, int]
    breakdownPercentages: dict[str, int] = Field(default_factory=dict)


class ReportOverview(BaseModel):
    propertyName: str
    propertyAddress: str
    inspectionDate: str
    inspector: str
    executiveSummary: str


class ReportPreview(BaseModel):
    overview: ReportOverview
    findings: list[ReportFinding]
    recommendations: list[RecommendedAction]


class RoomAnalysis(BaseModel):
    analysisId: str
    userId: str
    roomId: str
    inspectionType: str = "interior"
    roomName: str
    status: Literal["completed"]
    photosAnalyzed: int
    issuesFound: int
    originalImageUrls: list[str]
    annotatedImageUrl: str | None
    annotatedImages: list[str]
    severitySummary: dict[str, int]
    severityLevelSummary: list[SeveritySummaryItem] = Field(default_factory=list)
    overallRisk: OverallRisk
    aiInsightSummary: list[str]
    recommendedActions: list[RecommendedAction]
    detectedIssues: list[DetectedIssue]
    areas: list[AreaResult]
    photoLabels: list[PhotoLabel] = Field(default_factory=list)
    descriptionSuggestions: list[DescriptionSuggestion] = Field(default_factory=list)
    reportPreview: ReportPreview | None = None


class RoomAnalysisResponse(BaseModel):
    analysisId: str
    userId: str
    roomId: str
    inspectionType: str = "interior"
    roomName: str
    status: Literal["completed"]
    photosAnalyzed: int
    issuesFound: int
    originalImageUrls: list[str]
    annotatedImageUrl: str | None
    annotatedImages: list[str]
    severitySummary: dict[str, int]
    severityLevelSummary: list[SeveritySummaryItem] = Field(default_factory=list)
    overallRisk: OverallRisk
    aiInsightSummary: list[str]
    recommendedActions: list[RecommendedAction]
    detectedIssues: list[PublicDetectedIssue]
    areas: list[AreaResult]
    photoLabels: list[PhotoLabel] = Field(default_factory=list)
    descriptionSuggestions: list[DescriptionSuggestion] = Field(default_factory=list)
    reportPreview: ReportPreview | None = None


class ConfirmAnalysisRequest(BaseModel):
    action: Literal["confirmed", "skipped", "edited"]
    userNotes: str | None = None
    confirmedIssueIds: list[str] = Field(default_factory=list)
    removedIssueIds: list[str] = Field(default_factory=list)


class ConfirmAnalysisResponse(BaseModel):
    userId: str
    roomId: str
    status: Literal["saved"]
