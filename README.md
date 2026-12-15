# Property AI Inspection Service

FastAPI service for AI-powered property inspection. It looks at inspection photos with Gemini and
returns findings written in the style of the client's home inspection reports, ready for the backend
to turn into report sections.

## What it does

- Accepts one or more inspection photos for one inspection module (one report section).
- Labels every photo as a **description** photo (documents what the house has: material, type, size)
  or a **defect** photo (shows a problem). Defect boxes are only looked for on defect photos and on
  photos of reported issues, so normal photos are not turned into defects.
- Suggests the section's **description fields** from the photos, e.g. "Sloped roofing material:
  Asphalt shingles" or "Service size: 100 Amps". Only the field names the module defines are kept.
- Returns **findings** in the report's style: category and subcategory, condition label, report text,
  trade, Task / Time / Cost, whether the finding belongs in the summary, and all the photos that show it.
- Draws **red circles** around each defect: every finding photo gets its own circled JPG, and the
  circle positions are returned so the inspector can move or resize them. `POST /api/annotations/circles`
  redraws a photo with edited circles.
- Also draws numbered boxes on every photo (`annotatedImages`), which the app's analysis screen uses.
- Uploads the drawn JPGs to AWS S3 and stores each analysis in MongoDB. Uploaded photos are only kept
  while the request runs.

The default vision model is `gemini-3.1-pro-preview`. You can override it with
`GEMINI_MODEL` in `.env` if your account uses a different model.

Uploaded photos are first saved as upright JPEGs of at most 2048 px on the long edge, and
everything after that (both Gemini passes, the boxes, the circles, the drawn JPGs) uses those copies.
The damage-localization pass sends a few photos per Gemini request and runs up to
`GEMINI_MAX_PARALLEL_REQUESTS` requests at once (default 6); lower it if Gemini returns 429
rate-limit errors. If one of those requests fails, only its photos lose their boxes: the
findings are still returned.

Required storage variables in `.env`:

```text
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
S3_REGION=...
AWS_S3_BUCKET_NAME=...
```

## Inspection modules

| `inspection_type` | Report section | Areas inspected | Description fields |
| --- | --- | --- | --- |
| `roofing` (also `roof`) | Roofing | Shingles/tiles, Flashing, Gutters, Chimney/vents, Sagging/leaks | 4 |
| `exterior` | Exterior | Foundation, Siding/walls, Doors/windows, Drainage/gutters, Exterior cracks/moisture, Driveway/walkways, Porches/decks/steps | 4 |
| `structure` | Structure | Roof framing, Roof sheathing, Ceiling/floor framing, Foundation, Moisture/stains | 4 |
| `electrical` | Electrical | Service entrance, Panel exterior, Panel interior, Outlets/switches, Wiring/fixtures | 5 |
| `heating` | Heating | Heating equipment, Fireplace/stove, Flue/venting, Gas/fuel connections, Ductwork/registers | 5 |
| `cooling` | Cooling & Heat Pump | Outdoor unit, Pad/clearance, Refrigerant lines, Indoor coil/condensate, Electrical disconnect | 3 |
| `insulation` | Insulation & Ventilation | Attic insulation, Attic ventilation, Exhaust fan venting, Air/vapor barrier, Moisture/condensation | 3 |
| `plumbing` | Plumbing | Supply piping/shutoff, Fixtures/faucets, Drains/traps, Water heater, Leaks/water damage | 7 |
| `interior` | Interior | Ceiling, Walls, Windows, Floor, Electrical outlets, Doors/trim | 12 |
| `hvac` | (older app screens) | Outdoor unit, Indoor unit, Ducting, Thermostat/wiring, Visible leaks/rust/damage | 0 |
| `water_heater` | (older app screens) | Tank condition, Pipe connections, Pressure relief valve, Rust/corrosion, Leakage/drain pan/venting | 0 |

Modules, their areas, report categories and description fields are defined in
`service/app/inspection_modules.py`. The report style (Task / Time / Cost options and the client's
example findings the prompts learn from) is in `service/app/report_style.py`. Each module's defect
list and ignore rules are in `service/app/prompts/<module>.py`.

## Setup

From the project root:

```powershell
venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload
```

## Docker

Build and run the API:

```powershell
docker compose up --build
```

The API will run at:

```text
http://127.0.0.1:7421
```

## Endpoints

```text
POST /api/users/{user_id}/inspections/{inspection_type}/analyze
GET  /api/users/{user_id}/inspections/{inspection_type}/{room_id}/analysis
POST /api/users/{user_id}/inspections/{inspection_type}/{room_id}/analysis/confirm
POST /api/annotations/circles
GET  /api/report-options
```

`GET /api/report-options` returns the lists the AI writes reports with: per module its description fields
(with typical values) and finding categories, the catch-all category, and the Task / Time / Cost options.
The backend passes them to the app for its pickers (`GET /reports/options`).

In FastAPI Swagger docs, `inspection_type` appears as a dropdown with the values in the table above.

## Analyze request

Use multipart form data:

```text
photos: one or more image files (JPG, PNG or WEBP)
```

Example:

```powershell
curl.exe -X POST "http://127.0.0.1:7421/api/users/user_123/inspections/roofing/analyze" `
  -F "photos=@C:\path\to\roof.jpg"
```

Photo numbers in the response (`photoIndex`, `photoIndexes`) are positions in the uploaded list,
starting at 0.

The response includes:

- `photoLabels`: one per photo, `{photoIndex, kind: "description" | "defect", caption}`. A photo is
  `defect` exactly when a finding (other than a Safe one) is on it.
- `descriptionSuggestions`: `{field, value, photoIndexes, confidence}`. The backend shows them to the
  inspector to accept or dismiss. Each description photo is in exactly one suggestion: the first in the
  module's field order that lists it. Description photos no field uses go to a `General: Other photos`
  suggestion, listed first (the inspector puts such photos under the section's General text).
- `detectedIssues`: each finding with `photoIndex` (main photo), `photoIndexes` (all its photos, main
  first), `category`, `subcategory`, `conditionLabel`, `reportText`, `trade`, `task`, `time`, `cost`,
  `summarySuggested`, the older fields (`area`, `issueType`, `riskLevel`, `details`, `recommendation`, ...),
  and `photos`: one entry per photo with `circles` and `circledImageUrl`.
- `annotatedImageUrl` and `annotatedImages`: every photo with numbered boxes.
- `userId`, `inspectionType`, the generated `roomId`, and `reportPreview` data for the Overview,
  Finding and Recommendation tabs.

Circles are ellipses given as fractions of the upright photo: `cx`, `cy` (centre, 0 to 1) and `rx`, `ry`
(half the width and height, above 0 and at most 1). At most 20 per photo.

Raw box coordinates are used internally to draw the images but are not returned.
`originalImageUrls` is returned as an empty list.

## Redraw circles

`POST /api/annotations/circles` takes multipart form data and returns the photo as a JPG with red
circles. Nothing is stored.

```text
photo:   the original photo (JPG, PNG or WEBP)
circles: JSON list, e.g. [{"cx": 0.42, "cy": 0.6, "rx": 0.08, "ry": 0.05}]
```

The photo is made upright and shrunk the same way as in the analysis, so circle positions from the
analysis can be sent back unchanged. Invalid circles return 422; a file that is not a readable image
returns 400. An empty list returns the photo without circles.
