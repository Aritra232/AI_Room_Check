"""Plumbing module, including water heaters: what to look for and what to ignore."""

DEFECTS = (
    "Supply piping/shutoff: leaking or corroded supply pipes and fittings, mineral deposits at joints, unsupported or poorly secured pipes, polybutylene or galvanized supply pipes, missing or damaged main shutoff valve, missing insulation on pipes in unheated areas.",
    "Supply piping/shutoff: box the leaking or corroded joint, deposit, or damaged valve, not the whole pipe run.",
    "Fixtures/faucets: loose or leaking faucets, loose toilets, cracked toilet tanks or bowls, damaged sinks or tubs, missing or improperly installed drain stoppers, missing or deteriorated caulk around tubs and sinks, damaged tile in wet areas, missing anti-tip or anti-scald devices if clearly visible.",
    "Fixtures/faucets: box the loose faucet, leak, missing caulk, crack, or improperly installed stopper.",
    "Drains/traps: leaking traps and drain lines under sinks, S-traps, flexible corrugated drain pipes, missing or loose drain connections, water staining under sinks, slow-drain evidence such as standing water.",
    "Drains/traps: box the leak, stain, flexible pipe, or loose connection.",
    "Water heater: rust or corrosion on the tank or fittings, leaks or staining below the heater, missing or improper temperature and pressure relief (TPR) discharge pipe (missing, too short, capped, threaded end, or pointing up), missing drain pan where needed, disconnected or poorly sloped venting, missing seismic straps where required, tankless units with leaking or corroded connections.",
    "Water heater: box the rust, leak, TPR discharge pipe problem, or vent defect, not the whole tank.",
    "Leaks/water damage: active leaks, water stains, rot, or swelling of cabinet floors and subfloors near plumbing.",
    "Leaks/water damage: box the stain, swollen material, or drip itself.",
)
IGNORE_RULES = (
    "Do not report the pipe material, water heater type, brand, labels, or normal pipe layout as defects.",
    "Do not report normal copper patina, clean PVC, or intact fittings as corrosion or leaks.",
    "Do not infer hidden leaks, low water pressure, or sewer problems that the photo cannot show.",
    "A drain stopper is a defect only when it is visibly missing parts, disconnected, or not seated in the drain.",
    "Water running from a faucet, shower head, tub spout or hose bib is the inspector testing it, not a leak. "
    "Report a leak only where water escapes from a pipe, joint, valve body or fixture base.",
    "If a fixture or pipe is cropped out, hidden in a cabinet, or too dark, mark it not_visible or needs_more_photo instead of guessing.",
)
