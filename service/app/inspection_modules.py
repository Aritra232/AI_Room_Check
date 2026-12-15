from dataclasses import dataclass


@dataclass(frozen=True)
class DescriptionField:
    """A "Description" line of the inspector's report, e.g. "Sloped roofing material: Asphalt shingles".

    name is printed as the field label; examples are typical values, written the way the report prints them.
    hint tells the AI how to choose between values that are easy to confuse.
    """

    name: str
    examples: tuple[str, ...]
    hint: str = ""


@dataclass(frozen=True)
class InspectionModule:
    key: str
    display_name: str
    subject_name: str
    # The AI's own checklist for this module: area statuses, each issue's area, and how large a box may be.
    areas: tuple[str, ...]
    # Headings for findings in the report ("SLOPED ROOFING \ Asphalt shingles"). The catch-all
    # "RECOMMENDATIONS \ General" is always allowed as well.
    report_categories: tuple[str, ...] = ()
    # Description fields the AI fills in from photos. These follow the client's sample report and are
    # placeholders until he sends his full field list.
    description_fields: tuple[DescriptionField, ...] = ()
    # Older names that still work in URLs.
    aliases: tuple[str, ...] = ()

    @property
    def names(self) -> tuple[str, ...]:
        return (self.key, *self.aliases)


INSPECTION_MODULES = {
    module.key: module
    for module in (
        InspectionModule(
            key="interior",
            display_name="Interior",
            subject_name="room",
            areas=("Ceiling", "Walls", "Windows", "Floor", "Electrical outlets", "Doors/trim"),
            report_categories=("CEILINGS", "WALLS", "FLOORS", "WINDOWS", "DOORS", "TRIM", "STAIRS", "APPLIANCES"),
            description_fields=(
                DescriptionField("Major floor finishes", ("Hardwood", "Carpet", "Ceramic tile", "Laminate", "Vinyl")),
                DescriptionField("Major wall and ceiling finishes", ("Plaster/drywall", "Paneling", "Wallpaper")),
                DescriptionField("Windows", ("Single/double hung", "Casement", "Sliders", "Fixed")),
                DescriptionField("Glazing", ("Double", "Single", "Triple")),
                DescriptionField("Exterior doors - type/material", ("Hinged", "Sliding glass", "Fiberglass", "Steel", "Wood")),
                DescriptionField("Inventory Range", ("Frigidaire", "GE", "Whirlpool", "Samsung", "LG", "KitchenAid")),
                DescriptionField("Inventory Dishwasher", ("Frigidaire", "Bosch", "GE", "Whirlpool", "KitchenAid")),
                DescriptionField("Inventory Refrigerator", ("Frigidaire", "GE", "Whirlpool", "Samsung", "LG")),
                DescriptionField("Inventory Microwave", ("Frigidaire", "GE", "Whirlpool", "Samsung", "LG")),
                DescriptionField("Inventory Range hood", ("Frigidaire", "Broan", "GE", "Whirlpool")),
                DescriptionField("Inventory Washer", ("Whirlpool", "Maytag", "Samsung", "LG", "GE")),
                DescriptionField("Inventory Dryer", ("Whirlpool", "Maytag", "Samsung", "LG", "GE")),
            ),
        ),
        InspectionModule(
            key="exterior",
            display_name="Exterior",
            subject_name="exterior area",
            areas=(
                "Foundation",
                "Siding/walls",
                "Doors/windows",
                "Drainage/gutters",
                "Exterior cracks/moisture",
                "Driveway/walkways",
                "Porches/decks/steps",
            ),
            report_categories=(
                "WALLS",
                "WINDOWS",
                "DOORS",
                "ROOF DRAINAGE",
                "LOT GRADING",
                "PORCHES, DECKS AND STEPS",
                "DRIVEWAYS",
                "WALKWAYS",
                "GARAGE",
            ),
            description_fields=(
                DescriptionField(
                    "Wall surfaces and trim",
                    ("Fiber cement", "Vinyl siding", "Brick", "Stone veneer", "Stucco", "Wood", "Engineered wood"),
                ),
                DescriptionField("Driveway", ("Concrete", "Asphalt", "Gravel", "Pavers")),
                DescriptionField("Walkway", ("Concrete", "Pavers", "Stone", "Gravel")),
                DescriptionField("Garage", ("Attached", "Detached", "Built-in", "Carport")),
            ),
        ),
        InspectionModule(
            key="roofing",
            display_name="Roofing",
            subject_name="roof",
            areas=("Shingles/tiles", "Flashing", "Gutters", "Chimney/vents", "Sagging/leaks"),
            report_categories=("SLOPED ROOFING", "FLAT ROOFING", "FLASHINGS", "CHIMNEYS", "ROOF DRAINAGE", "SKYLIGHTS"),
            description_fields=(
                DescriptionField(
                    "Sloped roofing material",
                    ("Asphalt shingles", "Metal", "Clay tile", "Concrete tile", "Slate", "Wood shakes"),
                ),
                DescriptionField("Flat roofing material", ("Modified bitumen membrane", "EPDM membrane", "TPO membrane", "Built-up")),
                DescriptionField("Gutter & downspout material", ("Aluminum", "Galvanized steel", "Vinyl/plastic", "Copper")),
                DescriptionField("Chimney material", ("Brick", "Stone", "Metal", "Siding-clad")),
            ),
            aliases=("roof",),
        ),
        InspectionModule(
            key="structure",
            display_name="Structure",
            subject_name="structure",
            areas=("Roof framing", "Roof sheathing", "Ceiling/floor framing", "Foundation", "Moisture/stains"),
            report_categories=("ROOF FRAMING", "FOUNDATIONS", "FLOORS", "WALLS"),
            description_fields=(
                DescriptionField(
                    "Roof and ceiling framing",
                    ("Rafters/roof joists", "Trusses", "Rafters/ceiling joists"),
                    hint="Trusses only when truss webs (diagonal members) or metal gusset plates are visible; "
                    "otherwise rafters.",
                ),
                DescriptionField("Foundation material", ("Poured concrete", "Concrete block", "Brick", "Stone")),
                DescriptionField("Configuration", ("Basement", "Crawlspace", "Slab-on-grade")),
                DescriptionField("Floor construction", ("Joists", "Trusses", "Concrete")),
            ),
        ),
        InspectionModule(
            key="electrical",
            display_name="Electrical",
            subject_name="electrical system",
            areas=("Service entrance", "Panel exterior", "Panel interior", "Outlets/switches", "Wiring/fixtures"),
            report_categories=("SERVICE DROP AND SERVICE ENTRANCE", "SERVICE BOX, GROUNDING AND PANEL", "DISTRIBUTION SYSTEM"),
            description_fields=(
                DescriptionField("Service size", ("100 Amps (240 Volts)", "150 Amps (240 Volts)", "200 Amps (240 Volts)")),
                DescriptionField("Main disconnect/service box rating", ("100 Amps", "150 Amps", "200 Amps")),
                DescriptionField("Distribution panel type and location", ("Breakers - garage", "Breakers - basement", "Breakers - exterior wall")),
                DescriptionField(
                    "Distribution wire (conductor) material and type",
                    ("Copper - non-metallic sheathed", "Aluminum - multi-strand"),
                ),
                DescriptionField(
                    "Type and number of outlets (receptacles)",
                    ("Grounded - typical", "Grounded - minimal", "Ungrounded - typical"),
                ),
            ),
        ),
        InspectionModule(
            key="heating",
            display_name="Heating",
            subject_name="heating system",
            areas=("Heating equipment", "Fireplace/stove", "Flue/venting", "Gas/fuel connections", "Ductwork/registers"),
            report_categories=("FURNACE", "HEAT PUMP", "BOILER", "FIREPLACE", "CHIMNEY AND VENT", "GAS PIPING", "DUCTWORK"),
            description_fields=(
                DescriptionField(
                    "Heating system type",
                    ("Furnace", "Heat pump", "Boiler", "Fireplace", "Electric baseboard", "Ductless mini-split"),
                    hint="The kind of system, never a part of it: an air handler or coil belongs to a heat pump or a "
                    "furnace system (tell which from its data plate or the outdoor unit). A fireplace is a value of "
                    "this field, next to the main system.",
                ),
                DescriptionField("Fuel/energy source", ("Gas", "Electricity", "Propane", "Oil", "Wood")),
                DescriptionField("Heat distribution", ("Ducts and registers", "Radiators", "Baseboards")),
                DescriptionField("Heating equipment manufacturer", ("Carrier", "Trane", "Lennox", "Goodman", "Rheem")),
            ),
        ),
        InspectionModule(
            key="cooling",
            display_name="Cooling & Heat Pump",
            subject_name="cooling system",
            areas=("Outdoor unit", "Pad/clearance", "Refrigerant lines", "Indoor coil/condensate", "Electrical disconnect"),
            report_categories=("AIR CONDITIONING", "HEAT PUMP", "DUCTWORK"),
            description_fields=(
                DescriptionField("Air conditioning type", ("Central", "Ductless mini-split", "Heat pump")),
                DescriptionField("Cooling equipment manufacturer", ("Carrier", "Trane", "Lennox", "Goodman", "Rheem")),
                DescriptionField("Cooling capacity", ("24,000 BTU/hr (2 tons)", "36,000 BTU/hr (3 tons)")),
            ),
        ),
        InspectionModule(
            key="insulation",
            display_name="Insulation & Ventilation",
            subject_name="attic insulation and ventilation",
            areas=("Attic insulation", "Attic ventilation", "Exhaust fan venting", "Air/vapor barrier", "Moisture/condensation"),
            report_categories=("ATTIC/ROOF", "EXHAUST FANS", "WALLS", "FOUNDATION"),
            description_fields=(
                DescriptionField("Attic/roof insulation material", ("Glass fiber", "Cellulose", "Mineral wool", "Spray foam")),
                DescriptionField("Attic/roof insulation amount/value", ("R-30", "R-38", "R-19")),
                DescriptionField("Attic/roof ventilation", ("Ridge vent", "Soffit vents", "Gable vents", "Roof vents")),
            ),
        ),
        InspectionModule(
            key="plumbing",
            display_name="Plumbing",
            subject_name="plumbing system",
            areas=("Supply piping/shutoff", "Fixtures/faucets", "Drains/traps", "Water heater", "Leaks/water damage"),
            report_categories=("SUPPLY PLUMBING", "WATER HEATER", "WASTE PLUMBING", "FIXTURES AND FAUCETS", "GAS PIPING"),
            description_fields=(
                DescriptionField("Supply piping in building", ("Copper", "PEX", "CPVC", "Galvanized steel")),
                DescriptionField("Waste and vent piping in building", ("PVC plastic", "ABS plastic", "Cast iron")),
                DescriptionField("Main water shut off valve at the", ("Near water heater", "Basement", "Garage", "Utility room")),
                DescriptionField("Water heater type", ("Tankless/On demand", "Conventional tank", "Heat pump water heater")),
                DescriptionField("Water heater fuel/energy source", ("Gas", "Electric", "Propane")),
                DescriptionField("Water heater manufacturer", ("Rinnai", "Rheem", "A.O. Smith", "Bradford White", "Navien")),
                DescriptionField("Tank capacity", ("40 gallons", "50 gallons", "75 gallons")),
            ),
        ),
        # Single-system inspections from the app's older flow. Full reports use heating, cooling and plumbing.
        InspectionModule(
            key="hvac",
            display_name="HVAC",
            subject_name="HVAC equipment",
            areas=("Outdoor unit", "Indoor unit", "Ducting", "Thermostat/wiring", "Visible leaks/rust/damage"),
            report_categories=("FURNACE", "HEAT PUMP", "AIR CONDITIONING", "DUCTWORK"),
        ),
        InspectionModule(
            key="water_heater",
            display_name="Water Heater",
            subject_name="water heater",
            areas=(
                "Tank condition",
                "Pipe connections",
                "Pressure relief valve",
                "Rust/corrosion",
                "Leakage/drain pan/venting",
            ),
            report_categories=("WATER HEATER",),
        ),
    )
}

_MODULES_BY_NAME = {name: module for module in INSPECTION_MODULES.values() for name in module.names}

# Every name accepted in URLs, including aliases.
INSPECTION_TYPE_NAMES = tuple(_MODULES_BY_NAME)


def get_inspection_module(inspection_type: str) -> InspectionModule:
    key = inspection_type.lower().replace("-", "_")
    if key not in _MODULES_BY_NAME:
        allowed = ", ".join(INSPECTION_TYPE_NAMES)
        raise ValueError(f"Unsupported inspection type '{inspection_type}'. Allowed: {allowed}.")
    return _MODULES_BY_NAME[key]
