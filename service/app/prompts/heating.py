"""Heating module: what to look for and what to ignore."""

DEFECTS = (
    "Heating equipment: rusted or corroded furnace or heat pump cabinets, missing access panels, scorch marks around burners, water staining or rust below the unit, disconnected condensate lines, damaged or missing filters, exposed wiring on the unit.",
    "Heating equipment: box the rust, scorch mark, missing panel, leak stain, or damaged component.",
    "Fireplace/stove: cracked or missing firebox panels or firebrick, damaged hearth, missing damper or damper clamp on gas logs, soot staining on the face (smoke spillage), missing glass doors or screens where required.",
    "Fireplace/stove: box the cracked panel, missing component, or soot mark.",
    "Flue/venting: disconnected, rusted, or poorly sloped vent connectors; missing vent pipe sections; gaps at joints; combustibles too close to the flue; damaged or missing vent caps; PVC vent pipes with sagging or open joints.",
    "Flue/venting: box the failed joint, gap, rust, or missing section.",
    "Gas/fuel connections: corroded or unsupported gas piping, missing sediment trap, flexible connectors passing through cabinets, missing shutoff valve at the appliance, visible fuel oil leaks.",
    "Gas/fuel connections: box the corroded pipe, missing trap, or leak evidence.",
    "Ductwork/registers: disconnected, crushed, or torn ducts; unsealed joints; missing or damaged registers; ducts lying on the ground in crawlspaces; mold-like growth at registers.",
    "Ductwork/registers: box the disconnected, crushed, or torn duct section or damaged register.",
)
IGNORE_RULES = (
    "Do not report equipment age, brand, data plate content, normal dust, or service stickers as defects.",
    "Do not infer combustion, heat exchanger, or performance problems that the photo cannot show.",
    "Normal soot inside a wood-burning firebox is not a defect; soot on the room-side face may be.",
    "Do not box a whole furnace or fireplace; box the damaged part.",
    "If equipment is hidden in a closet, behind a panel, or too dark, mark it not_visible or needs_more_photo instead of guessing.",
)
