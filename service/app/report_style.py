"""How findings are written in the inspector's report (the client's sample report, No. 4573).

The option lists are placeholders until the client sends his recommendation library
(categories, condition labels and the Task / Time / Cost options).
"""

from dataclasses import dataclass


# The heading used when no specific one fits ("RECOMMENDATIONS \ General" in the sample report).
GENERAL_CATEGORY = "RECOMMENDATIONS"
GENERAL_SUBCATEGORY = "General"

TASK_OPTIONS = ("Repair", "Replace", "Correct", "Improve", "Service", "Clean", "Monitor", "Further evaluation")
TIME_OPTIONS = ("Immediate", "Less than 1 year", "Regular maintenance", "Discretionary", "If necessary")
COST_OPTIONS = ("Minor", "Major", "Depends on approach", "Regular maintenance cost")

PHOTO_KINDS = ("description", "defect")


@dataclass(frozen=True)
class StyleExample:
    section: str
    category: str
    subcategory: str
    condition_label: str | None
    text: str
    summary: bool
    task: str | None = None
    time: str | None = None
    cost: str | None = None


# The 8 recommendations of the sample report, with spelling and grammar fixed.
STYLE_EXAMPLES = (
    StyleExample(
        "Roofing",
        "SLOPED ROOFING",
        "Asphalt shingles",
        "Damage",
        "Shingles were found to be damaged in various areas of the roof. "
        "Recommend correction as needed by a qualified roofer.",
        True,
    ),
    StyleExample(
        "Exterior",
        GENERAL_CATEGORY,
        GENERAL_SUBCATEGORY,
        None,
        "Flashing and drainage provisions were not visible at the horizontal transition between the painted brick "
        "and stone veneer. Recommend that a qualified masonry contractor verify how water drains at this transition "
        "and correct any deficiencies. Preserve any intentional weep openings during repairs. Flashing may be needed.",
        True,
    ),
    StyleExample(
        "Exterior",
        GENERAL_CATEGORY,
        GENERAL_SUBCATEGORY,
        None,
        "Siding was found to be loose in two separate areas on the left side of the home. "
        "Recommend correction as needed by a qualified contractor.",
        True,
    ),
    StyleExample(
        "Plumbing",
        GENERAL_CATEGORY,
        GENERAL_SUBCATEGORY,
        None,
        "The master bathroom drain stopper was found not to be properly installed. "
        "Recommend correction as needed by a qualified plumber.",
        True,
    ),
    StyleExample(
        "Interior",
        GENERAL_CATEGORY,
        GENERAL_SUBCATEGORY,
        None,
        "Drywall was found to be damaged. Recommend repair as needed by a qualified contractor.",
        True,
    ),
    StyleExample(
        "Interior",
        GENERAL_CATEGORY,
        GENERAL_SUBCATEGORY,
        None,
        "Baseboards in the linen closet on the second floor were found not to be painted or caulked. "
        "Recommend correction as needed.",
        False,
    ),
    StyleExample(
        "Interior",
        GENERAL_CATEGORY,
        GENERAL_SUBCATEGORY,
        None,
        "The hallway closet door and the master bathroom door were found to need painting. "
        "The damage is typical, and repairs were already made.",
        True,
    ),
    StyleExample(
        "Interior",
        "CEILINGS",
        "General notes",
        "Typical flaws",
        "Typical flaws on drywall in the master bedroom. It is recommended that these areas be sanded, primed "
        "and repainted.",
        True,
        task="Repair",
        time="Immediate",
        cost="Minor",
    ),
)
