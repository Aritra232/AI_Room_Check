"""Insulation & ventilation module: what to look for and what to ignore."""

DEFECTS = (
    "Attic insulation: gaps or bare areas between joists, compressed or displaced insulation, insulation missing over the attic hatch, insulation pulled back from walls, wet or matted insulation, insulation blocking soffit vents, insulation in contact with recessed lights that aren't rated for it.",
    "Attic insulation: box each bare, compressed, wet, or displaced area separately.",
    "Attic ventilation: blocked soffit vents, missing baffles at the eaves, damaged or blocked roof or gable vents, signs of poor ventilation such as frost marks or dark staining on the roof sheathing.",
    "Attic ventilation: box the blocked vent, missing baffle area, or staining.",
    "Exhaust fan venting: bathroom or kitchen exhaust fans venting into the attic instead of outside, disconnected or crushed exhaust ducts, ducts ending at a soffit vent, dryer vents ending in the attic.",
    "Exhaust fan venting: box the fan housing, the open duct end, or the disconnected duct.",
    "Air/vapor barrier: vapor barrier facing the wrong side, torn or missing barrier where visible, open gaps around attic penetrations (plumbing stacks, wiring, chimneys).",
    "Air/vapor barrier: box the tear, gap, or open penetration.",
    "Moisture/condensation: mold-like growth, water stains, rust on nails, wet insulation, or condensation marks in the attic.",
    "Moisture/condensation: box the growth, stain, or wet area itself.",
)
IGNORE_RULES = (
    "Do not report the insulation type, its color, or normal settling as a defect.",
    "Do not estimate an R-value as a defect unless the depth is clearly very low or insulation is missing.",
    "Insulation that is thinner or pushed aside around ducts, equipment, the attic access or a walkway is normal. "
    "Report missing insulation only where a clear area of the ceiling (bare drywall or joists between the "
    "insulation) is exposed.",
    "Do not report normal wood darkening on old sheathing as mold unless the growth or staining is clear.",
    "If the attic is only partly visible from the hatch, report only what is visible and mark the rest not_visible.",
)
