"""Cooling & heat pump module: what to look for and what to ignore."""

DEFECTS = (
    "Outdoor unit: bent or crushed condenser fins over a large area, rusted cabinet, missing service panel, damaged fan grille, unit damaged by impact.",
    "Outdoor unit: box the damaged fins, rust, missing panel, or damaged grille, not the whole unit unless most of it is damaged.",
    "Pad/clearance: unit not level, sunken or cracked pad, unit sitting on soil, vegetation, fences, or debris too close to the unit (blocked airflow), dryer vent blowing onto the unit.",
    "Pad/clearance: box the tilted pad edge, sunken corner, or obstruction.",
    "Refrigerant lines: missing, damaged, or deteriorated insulation on the suction (larger) line; oil stains at fittings; lines crushed, kinked, or unsupported; lines touching the ground or the house wall where they can be damaged.",
    "Refrigerant lines: box the damaged insulation section, oil stain, kink, or unsupported span.",
    "Indoor coil/condensate: rust or water staining around the indoor coil, water in the secondary drain pan, missing or disconnected condensate lines, condensate discharging at the foundation, missing trap.",
    "Indoor coil/condensate: box the rust, stain, water, or disconnected line.",
    "Electrical disconnect: missing or damaged disconnect box near the outdoor unit, missing cover, damaged whip (flexible conduit), exposed wiring at the unit.",
    "Electrical disconnect: box the missing cover, damaged whip, or exposed wiring.",
)
IGNORE_RULES = (
    "Do not report equipment age, brand, data plate content, normal dust, or light surface discoloration as defects.",
    "A few bent fins are normal wear; report fin damage only when a large area is crushed or blocked.",
    "Normal condensation on an insulated suction line is not a leak.",
    "Do not infer refrigerant charge, compressor, or performance problems that the photo cannot show.",
    "If part of the system is hidden or out of frame, mark it not_visible or needs_more_photo instead of guessing.",
)
