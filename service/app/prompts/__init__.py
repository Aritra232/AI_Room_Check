"""Prompts for each inspection module.

A module's prompt file lists DEFECTS (what to look for) and IGNORE_RULES; the shared prompts in base.py
turn those into the analysis and box-finding prompts. A file can define its own
build_room_analysis_prompt / build_damage_annotation_prompt instead (interior does).
"""

from service.app.inspection_modules import InspectionModule
from service.app.prompts import (
    cooling,
    electrical,
    exterior,
    heating,
    hvac,
    insulation,
    interior,
    plumbing,
    roofing,
    structure,
    water_heater,
)
from service.app.prompts.base import build_module_analysis_prompt, build_module_annotation_prompt


PROMPT_MODULES = {
    "interior": interior,
    "exterior": exterior,
    "roofing": roofing,
    "structure": structure,
    "electrical": electrical,
    "heating": heating,
    "cooling": cooling,
    "insulation": insulation,
    "plumbing": plumbing,
    "hvac": hvac,
    "water_heater": water_heater,
}


def build_room_analysis_prompt(
    module: InspectionModule,
    user_id: str,
    room_id: str,
    photo_count: int,
    analysis_id: str,
) -> str:
    prompts = PROMPT_MODULES[module.key]
    custom = getattr(prompts, "build_room_analysis_prompt", None)
    if custom:
        return custom(module, user_id, room_id, photo_count, analysis_id)
    return build_module_analysis_prompt(
        module,
        user_id,
        room_id,
        photo_count,
        analysis_id,
        prompts.DEFECTS,
        prompts.IGNORE_RULES,
    )


def build_damage_annotation_prompt(
    module: InspectionModule,
    photo_count: int,
    expected_issues: str = "",
) -> str:
    prompts = PROMPT_MODULES[module.key]
    custom = getattr(prompts, "build_damage_annotation_prompt", None)
    if custom:
        return custom(module, photo_count, expected_issues)
    return build_module_annotation_prompt(module, photo_count, expected_issues, prompts.DEFECTS)
