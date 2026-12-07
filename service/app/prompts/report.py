"""Prompt text shared by every module: photo labels, Description fields and how findings are written."""

from service.app.inspection_modules import InspectionModule
from service.app.report_style import (
    COST_OPTIONS,
    GENERAL_CATEGORY,
    GENERAL_SUBCATEGORY,
    STYLE_EXAMPLES,
    TASK_OPTIONS,
    TIME_OPTIONS,
)


def _quoted(options: tuple[str, ...]) -> str:
    return ", ".join(f'"{option}"' for option in options)


def _description_instructions(module: InspectionModule) -> str:
    if not module.description_fields:
        return 'Return "descriptions" as an empty list.'

    field_lines = "\n".join(
        f'- "{field.name}": for example {_quoted(field.examples)}' for field in module.description_fields
    )
    return f"""
Fill "descriptions" with the facts the inspector's report states about this {module.subject_name}. Use only
these field names:
{field_lines}

For each fact give:
- field: one of the names above.
- value: written the way the report prints it, like the examples ("Asphalt shingles", "200 Amps (240 Volts)",
  "Tankless/On demand", "Frigidaire"). Use another value when the photos show something else.
- photoIndexes: the photos that show it, best first. Leave it empty only when the value is clear from the
  photos as a whole but no single photo shows it.
- confidence: 0-100.

Read brands, model data, amp ratings, capacities and sizes only from legible labels, data plates or panel
markings; never guess them. A field can have more than one value when the house has several (for example
"Heating system type" can be both "Fireplace" and "Heat pump"): give each value its own entry with its own
photos. Leave out fields the photos don't show.
""".strip()


def _example_lines() -> str:
    lines = []
    for number, example in enumerate(STYLE_EXAMPLES, start=1):
        condition = f'conditionLabel "{example.condition_label}"' if example.condition_label else 'conditionLabel ""'
        ttc = (
            f'; task "{example.task}", time "{example.time}", cost "{example.cost}"'
            if example.task
            else ""
        )
        lines.append(
            f"{number}. {example.section}: {example.category} \\ {example.subcategory}; {condition}{ttc}; "
            f"summarySuggested {str(example.summary).lower()}\n"
            f'   "{example.text}"'
        )
    return "\n".join(lines)


def build_report_instructions(module: InspectionModule) -> str:
    categories = _quoted((*module.report_categories, GENERAL_CATEGORY))
    return f"""
REPORT OUTPUT

These results go into the inspector's written report. Most photos in a home inspection only document the
house: in a typical report about 100 of 120 photos show nothing wrong. Never turn a normal photo into a defect.

Photo labels:
Return one "photoLabels" entry for every photo, with its photoIndex:
- kind "defect": the photo shows a defect you report in detectedIssues.
- kind "description": the photo documents materials, equipment, labels or general condition and shows nothing
  that needs a recommendation.
- caption: 2-6 words naming what the photo shows, e.g. "Asphalt shingles, rear slope", "Main electrical panel",
  "Kitchen sink and faucet".
Decide each label first, then report issues only on photos labeled "defect". Normal wear, age, dirt, minor
blemishes and typical conditions are not defects.

Descriptions:
{_description_instructions(module)}

Issues:
Report each defect once, even when several photos show it, and list all of those photos in photoIndexes, the
clearest first; photoIndex is the first of them. Besides the fields above, every issue needs:
- category and subcategory: the report heading, e.g. "SLOPED ROOFING" \\ "Asphalt shingles" or
  "CEILINGS" \\ "General notes". category is one of {categories}. subcategory names the material or component,
  or is "{GENERAL_SUBCATEGORY}" / "General notes" when none fits. Use "{GENERAL_CATEGORY}" \\ "{GENERAL_SUBCATEGORY}"
  when no specific heading fits.
- conditionLabel: a short condition name such as "Damage", "Loose", "Missing", "Leak", "Rot", "Corrosion" or
  "Typical flaws", or "" when none fits.
- reportText: the recommendation as the inspector writes it: what was found and where, then what to do and who
  should do it. Short, plain, factual sentences in the inspector's voice. No risk levels, percentages, photo
  numbers or AI wording.
- trade: who should do the work, e.g. "roofer", "masonry contractor", "plumber", "electrician",
  "HVAC technician", "painter", "contractor".
- task: one of {_quoted(TASK_OPTIONS)}.
- time: one of {_quoted(TIME_OPTIONS)}.
- cost: one of {_quoted(COST_OPTIONS)}.
- summarySuggested: true when the item belongs in the report's Summary of priority items: anything that needs
  repair, correction or evaluation by a professional, and every safety, water-entry or structural concern.
  false for minor cosmetic touch-ups and routine maintenance notes. The inspector makes the final choice.
Always choose task, time and cost; the inspector removes them where he doesn't want them printed.

The inspector's own recommendations, as examples of the headings and the writing style to follow:
{_example_lines()}
""".strip()
