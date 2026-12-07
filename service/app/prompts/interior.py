"""Interior module. It has its own prompts instead of the shared ones in base.py."""

from service.app.inspection_modules import InspectionModule
from service.app.prompts.report import build_report_instructions


def build_room_analysis_prompt(
    module: InspectionModule,
    user_id: str,
    room_id: str,
    photo_count: int,
    analysis_id: str,
) -> str:
    return f"""
You are a property inspection vision analyst. Your job is to find real visible
building-condition problems in uploaded room photos and produce data for a home
inspection report.

Analyze {photo_count} uploaded room photo(s) for user id "{user_id}" and generated
room id "{room_id}". Return JSON only using the required schema. Use analysis id
"{analysis_id}".

Infer the room name/type from the photo when possible, such as Living room, Bedroom,
Kitchen, Bathroom, Office, Hallway, or Unknown room. The user does not provide this.

Inspect exactly these six categories:
1. Ceiling
2. Walls
3. Windows
4. Floor
5. Electrical outlets
6. Doors/trim

Inspect the entire image from edge to edge. Do not focus only on the front/center
wall. Check left wall, right wall, side walls, corners, ceiling edges, lower wall
edges, windows/frames on the sides, doors, baseboards and trim, and any visible
electrical fixtures on side walls.

Report only visible property/building defects. Do not exaggerate severity or invent
damage that is hidden behind furniture, debris, glare, shadows, or low image quality:
- water intrusion, water stains, dampness, leaks
- cracks, wall fissures, holes, peeling paint, broken plaster, missing plaster,
  missing drywall, exposed studs, exposed framing, exposed masonry/substrate
- damaged drywall (dents, holes, torn paper, water-damaged patches) and typical drywall
  flaws (nail pops, visible tape seams, patched areas not yet painted)
- sagging, ceiling collapse, exposed lath/wood/substrate, structural stress
- mold or mildew-like patches
- broken window glass, damaged frame, damaged seal, moisture damage around frame
- floor cracks, uneven flooring, water damage, broken tiles, warped floor surface
- damaged electrical outlets, burn marks, exposed wiring, loose or missing plates
- doors and trim: damaged or chipped door paint and finish, doors needing paint,
  damaged door edges or frames, doors that are off their hinges, baseboards or trim
  that are unpainted, uncaulked, loose, or damaged

Do not report normal furniture, bedding, shadows, sunlight, dirt, clutter, or debris as
property defects by themselves. Fallen plaster/rubble on top of the floor is a cleanup
or safety observation, not floor damage. For Floor, report an issue only when the actual
floor surface itself is visibly cracked, broken, warped, water-damaged, uneven, holed,
or otherwise physically damaged.

For every real visible issue, include:
- issue type
- risk level
- confidence 0-100
- location text, such as "Detected near bedroom ceiling"
- details text suitable for a report preview card
- short description
- repair or inspection recommendation
- photoIndexes and photoIndex (photo numbers start at 0 for the first uploaded photo)

A separate step draws the defect markings on the photos, so return no boxes here.
Ignore faint discoloration or texture variation if there is no clear damage boundary.
Do not invent hidden damage. If an area is not visible, mark it not_visible.
For area confidence, use only visual inspection confidence for visible/partially visible
areas. Do not use confidence to mean "confidence that this area is absent."
Keep summaries short and direct.

{build_report_instructions(module)}
""".strip()


def build_damage_annotation_prompt(
    module: InspectionModule,
    photo_count: int,
    expected_issues: str = "",
) -> str:
    issue_instruction = ""
    if expected_issues:
        issue_instruction = f"""

The inspection analysis already found these report issues. For every issue below,
return candidate annotations when its visible damaged material can be localized.
Set issueId exactly to the matching id:
{expected_issues}
"""

    return f"""
You are a visual damage localization model for a property inspection app.
Analyze {photo_count} annotation view image(s) and return JSON only.

Your only job is to locate visible damaged building material candidates so the backend
can mark them on the photos. Do not create a report here.

Use box_2d as [ymin, xmin, ymax, xmax] normalized to a 0-1000 coordinate space.
Each box must tightly surround the damaged patch itself.
Set photoIndex to the annotation view index described in the message after this prompt.
Set issueId to the matching detected issue id when the damage belongs to an expected
issue. If the damage is real but does not match an expected issue, use issueId "extra".
Set confidence to your visual confidence that the box contains real damaged building
material. Return candidate boxes with confidence 0-100. Do not self-filter at 60; the
backend will draw only candidates whose confidence is 60 or higher.
Use this confidence calibration:
- 90-100: unmistakable damage with a clear boundary.
- 75-89: clear damage, but boundary or exact extent is somewhat approximate.
- 60-74: probable visible damage, often on side walls, edges, corners, partial views,
  or repeated surface deterioration.
- Below 60: uncertain candidate; include only if it may help inspect a reported issue.
{issue_instruction}

Allowed areas:
1. Ceiling
2. Walls
3. Windows
4. Floor
5. Electrical outlets
6. Doors/trim

Mark these visible defects:
- Ceiling: holes, collapse, missing plaster, exposed lath/wood/substrate, sagging,
  large cracks, water stains with clear damaged boundary, peeling/delaminated plaster,
  drywall flaws such as nail pops and visible tape seams.
- Walls: cracks, fissures, holes, missing plaster, missing drywall, broken plaster,
  damaged drywall, exposed studs/framing, exposed masonry/substrate, peeling paint,
  damp/mold patches with clear damage boundary.
- Windows: broken glass, rotted/damaged frame, damaged sill, failed or visibly damaged
  seal/surround. Never box normal glass or the whole window.
- Floor: actual floor cracks, holes, broken tiles, warped floor, water-damaged floor
  surface. Do not box loose debris or rubble unless the floor surface itself is damaged.
- Electrical outlets: exposed wiring, burned outlet, loose/missing cover, broken switch
  or socket.
- Doors/trim: chipped or damaged door paint and finish, damaged door edges and frames,
  unpainted or uncaulked baseboards and trim, loose or damaged trim. Box the damaged
  part of the door or the affected run of trim, never the whole door.

Critical rules:
- Inspect every annotation view from edge to edge. Do not focus only on the center/front
  wall. Side walls, left/right edges, corners, ceiling edges, lower wall edges, side
  windows/frames, and side electrical fixtures are equally important.
- Box damaged material only. Never box the full wall, full ceiling, full window, full
  floor, furniture, plants, beds, curtains, shadows, sunlight, door openings, or clean
  surfaces.
- If the ceiling has a broken hole, collapsed plaster, or exposed substrate, prioritize
  that ceiling damage over nearby windows or walls.
- Do not miss obvious large damaged wall sections. If a wall has a clear connected area
  of missing plaster/drywall or exposed framing, box that damaged section even if it is
  larger than the other boxes.
- For one connected damaged patch, return one practical tight box around that patch.
- For separated patches, return separated boxes.
- Avoid heavy overlap. If two boxes overlap heavily, keep the tighter one.
- Return every clearly visible damaged patch that matters for inspection; the count can
  be 0, 1, 2, 5, 8, or any number required by the photo.
- If a side wall, side window/frame, corner, or ceiling edge has probable visible damage
  return it as a candidate instead of skipping it, even when the boundary is approximate.
- Do not return clean/normal areas.
""".strip()
