"""Structure module: what to look for and what to ignore."""

DEFECTS = (
    "Roof framing: cracked, split, broken, notched, or cut rafters and trusses; sagging or bowed members; missing or damaged truss webs and gusset plates; rafters pulling away from the ridge; makeshift repairs; damaged collar ties or purlins.",
    "Roof framing: box the cracked, notched, sagging, or repaired member or connection, not the whole attic.",
    "Roof sheathing: water stains, delaminated or rotten sheathing, dark moisture marks around nails or roof penetrations, daylight through the roof deck, sagging between rafters, mold-like growth on sheathing.",
    "Roof sheathing: box the stained, delaminated, sagging, or damaged sheathing area, not the whole roof deck.",
    "Ceiling/floor framing: cracked, split, notched, or over-drilled joists; sagging or deflecting joists; missing joist hangers or blocking; damaged beams, posts, or bearing points.",
    "Ceiling/floor framing: box the damaged joist, beam, post, or connection.",
    "Foundation: cracks in foundation walls or slabs (stair-step, horizontal, diagonal, or wide vertical), bowing or leaning walls, spalling, efflorescence, settlement gaps, damaged piers, water entry marks.",
    "Foundation: box the crack, bowed section, spalled area, or water mark, not the whole wall.",
    "Moisture/stains: active leaks, water stains, rot, mold-like growth, or condensation damage on structural members.",
    "Moisture/stains: box the stain, rot, or growth itself.",
)
IGNORE_RULES = (
    "Do not report normal wood grain, knots, checking (small surface splits along the grain), manufacturer stamps, or dust on framing as defects.",
    "Do not report normal truss layouts, metal plates, hangers, or blocking as defects when they are intact.",
    "Do not infer structural failure from shadows, insulation covering the members, or the camera angle.",
    "Do not report hairline shrinkage cracks in poured concrete as structural defects unless they are wide, displaced, or leaking.",
    "If framing is hidden by insulation, storage, or darkness, mark it not_visible or needs_more_photo instead of guessing.",
)
