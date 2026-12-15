"""Electrical module: what to look for and what to ignore."""

DEFECTS = (
    "Service entrance: damaged or loose service drop, meter base, or mast; deteriorated service entrance cable insulation; missing drip loop; vegetation on the service drop; damaged meter seal or cover.",
    "Service entrance: box the damaged cable, mast, meter base, or connection.",
    "Panel exterior: missing or loose panel cover, missing dead-front screws, rust or water staining on the panel, panel blocked or hard to reach, missing circuit directory labels.",
    "Panel exterior: box the missing cover, rust, stain, or missing label area.",
    "Panel interior: double-tapped breakers (two wires under one screw), missing filler plates or knockouts (open slots), scorch or burn marks, melted insulation, corrosion, loose or unprotected conductors, wrong-size wire on a breaker if clearly visible, neutrals and grounds sharing a terminal, aluminum branch wiring.",
    "Panel interior: box each double tap, open slot, scorch mark, or damaged conductor separately.",
    "Outlets/switches: missing or broken cover plates, cracked or loose receptacles, scorch marks, an outlet tester showing an open ground, reversed polarity, or no power; missing GFCI protection in wet areas when an outlet clearly isn't GFCI; missing weather covers on exterior outlets.",
    "Outlets/switches: box the outlet, switch, or tester showing the problem.",
    "Wiring/fixtures: exposed splices outside junction boxes, open junction boxes, loose or hanging wiring, damaged cords, missing light fixture globes or covers, ungrounded extension wiring.",
    "Wiring/fixtures: box the exposed splice, open box, or damaged wiring.",
)
IGNORE_RULES = (
    "Do not report brand names, panel labels, normal breaker layouts, tidy wiring, or normal wire colors as defects.",
    "Read amp ratings and voltages only from legible labels, breaker handles, or data plates.",
    "An outlet tester showing two amber lights (correct wiring) is normal; report only readings that show a fault.",
    "Do not guess hidden wiring faults or test results that the photo does not show.",
    "If the panel cover is on, report only what is visible outside the panel and mark the interior not_visible.",
)
