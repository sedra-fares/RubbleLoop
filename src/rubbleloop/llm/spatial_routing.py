
"""Spatial query intent detection for RubbleLoop."""
from rubbleloop.llm.conversation import ConversationContext
import re
from rubbleloop.llm.provider import ToolResult
from rubbleloop.llm.response_validation import is_usable_evidence
from rubbleloop.llm.error_handling import detect_language
from rubbleloop.llm.geographic_guard import (
    explicitly_strip_wide,
    blocks_geographic_analysis,
    requires_geographic_clarification,
)


PRIORITY_CRITERIA_PATTERN = re.compile(
r"\b(?:based on|considering|using|weighted by|according to)\b|"
r"بناءً على|بناء على|استناداً إلى|استنادا إلى|حسب|وفقاً لـ|وفقا لـ",
re.IGNORECASE,
)

INDEPENDENT_RESIDENTIAL_PATTERN = re.compile(
r"\b(?:exposure|distribution|boundaries|boundary|map)\b|"
r"التعرض|توزيع|حدود|الخريطة",
re.IGNORECASE,
)

FACTORY_PATTERN = re.compile(
    r"\b(?:fact(?:ory|ories)|industrial sites?|recycling plants?|"
    r"waste processing plants?|recycling facilities|processing facilities)\b|"
    r"مصنع(?:ة|ين|ات)?|مصانع|معمل(?:ة|ين|ات)?|معامل|"
    r"منشآت صناعية|مرافق تدوير",
    re.IGNORECASE,
)

FACTORY_SITING_PATTERN = re.compile(
    r"\b(?:suitab|feasib|site selection|establish|build|construct|"
    r"recommend)\w*\b|"
    r"ملائم|مناسب|جدوى|إنشاء|انشاء|بناء|اختيار موقع",
    re.IGNORECASE,
)

INDEPENDENT_REQUEST_PATTERN = re.compile(
    r"\b(?:and also|also provide|also show|also calculate|additionally|"
    r"in addition|plus|as well as)\b|وكذلك|بالإضافة إلى|اضافة إلى|"
    r"أيضاً|أيضا|كمان",
    re.IGNORECASE,
)

UNSUPPORTED_FACTORY_CLAIM_PATTERN = re.compile(
    r"\b(?:fact(?:ory|ories)|recycling plants?|industrial sites?|"
    r"waste processing plants?|recycling facilities|processing facilities|"
    r"suitab\w*|feasib\w*|recommend\w*|choose|select)\b|"
    r"مصنع(?:ة|ين|ات)?|مصانع|منشأة صناعية|مرافق تدوير|"
    r"ملائم|مناسب|جدوى|أوصي|اوصي|اختيار موقع",
    re.IGNORECASE,
)


SPATIAL_INTENT_PATTERNS = {
    "debris": (
        r"\b(debris|rubble)\b",
        r"ركام|أنقاض|انقاض",
    ),
    "buildings": (
        r"\b(buildings?|structures?)\b",
        r"مباني|المباني|مبنى|بنايات",
    ),
    "roads": (
        r"\b(roads?|streets?|highways?)\b",
        r"طرق|طريق|شوارع|شارع",
    ),
    "population": (
        r"\b(population|inhabitants|residents)\b",
        r"سكان|السكان",
    ),
    "clusters": (
        r"\b(clusters?|hotspots?)\b",
        r"تجمعات الركام|بؤر الركام|عناقيد",
    ),
    "priority": (
        r"\b(priorit(?:y|ies|iz(?:e|ed|ing|ation)|is(?:e|ed|ing|ation))|"
        r"rank(?:ing|ed|ings?))\b",
        r"أولوية|اولوية|أولويات|اولويات",
    ),
    "facilities": (
        r"\b(facilit(?:y|ies)|hospitals?|schools?)\b",
        r"مرافق|مستشفى|مستشفيات|مدارس|مدرسة",
    ),
    "residential": (
        r"\bresidential (?:areas?|zones?|polygons?)\b",
        r"مناطق سكنية|المناطق السكنية|منطقة سكنية",
    ),
    "proximity": (
        r"\b(near|nearby|proximity|within|distance)\b",
        r"\b(?:exposed to|exposure to)\s+(?:the )?(?:debris|rubble)\b",
        r"بالقرب|قرب|مسافة|محيط",
        r"معرض(?:ة|ون|ات)?\s+للركام|التعرض\s+للركام",
    ),
    "geography": (
        r"\b(boundar(?:y|ies)|location|geometry|where)\b",
        r"حدود|موقع|أين|اين",
    ),
}


def is_factory_siting_request(question: str) -> bool:
    """Identify factory and recycling-site suitability requests."""

    return bool(
        FACTORY_PATTERN.search(question)
        and FACTORY_SITING_PATTERN.search(question)
    )


def factory_siting_unavailable_message(question: str) -> str:
    """Explain that available analyses cannot assess industrial-site suitability."""

    if detect_language(question) == "ar":
        return (
            "الأدوات المكانية المتاحة لا تقيّم ملاءمة مواقع مصانع "
            "إعادة التدوير أو المنشآت الصناعية. كميات الركام أو القرب "
            "منه لا تكفي لإثبات الجدوى البيئية أو سلامة الوصول أو "
            "الملاءمة التشغيلية، لذلك لا يمكن التوصية بموقع."
        )

    return (
        "The available spatial tools do not assess recycling-factory "
        "or industrial-site suitability. Debris quantities or proximity "
        "alone cannot establish environmental feasibility, safe access, "
        "or operational suitability, so no site recommendation can be made."
    )


def guard_factory_siting_answer(
    question: str,
    answer: str,
) -> str:
    """Keep independent content while removing unsupported site claims."""

    segments = re.split(r"(?<=[.!?؟؛;])\s+|\n+", answer)
    supported = [
        segment.strip()
        for segment in segments
        if segment.strip()
        and not UNSUPPORTED_FACTORY_CLAIM_PATTERN.search(segment)
    ]
    refusal = factory_siting_unavailable_message(question)
    if not supported:
        return refusal
    supported_answer = "\n".join(supported)
    return f"{supported_answer}\n\n{refusal}"


def detect_spatial_intents(
    question: str,
) -> frozenset[str]:
    """Identify candidate spatial topics in a question."""

    return frozenset(
        intent
        for intent, patterns in SPATIAL_INTENT_PATTERNS.items()
        if any(
            re.search(
                pattern,
                question,
                flags=re.IGNORECASE,
            )
            for pattern in patterns
        )
    )


def get_analysis_intents(question: str) -> frozenset[str]:
    """Separate requested analyses from priority criteria and target scope."""

    intents = set(detect_spatial_intents(question))

    if "priority" not in intents:
        return frozenset(intents)

    criteria = PRIORITY_CRITERIA_PATTERN.search(question)
    if criteria:
        tail = question[criteria.end():]
        independent = INDEPENDENT_REQUEST_PATTERN.search(tail)
        criteria_end = independent.start() if independent else len(tail)
        criteria_text = tail[:criteria_end]
        outside_criteria = (
            question[:criteria.start()]
            + tail[criteria_end:]
        )
        for intent in ("buildings", "debris", "population", "facilities"):
            patterns = SPATIAL_INTENT_PATTERNS[intent]
            appears_in_criteria = any(
                re.search(pattern, criteria_text, re.IGNORECASE)
                for pattern in patterns
            )
            appears_elsewhere = any(
                re.search(pattern, outside_criteria, re.IGNORECASE)
                for pattern in patterns
            )
            if appears_in_criteria and not appears_elsewhere:
                intents.discard(intent)

    if (
        "residential" in intents
        and not INDEPENDENT_RESIDENTIAL_PATTERN.search(question)
    ):
        intents.remove("residential")

    return frozenset(intents)


INFORMATIONAL_PATTERNS = (
    r"^\s*what (?:is|are) (?:the )?(?:definition|meaning) of\b",
    r"^\s*what does .+ mean\??\s*$",
    r"^\s*define\b",
    r"^\s*explain the concept of\b",
    r"^\s*ما معنى",
    r"^\s*ما المقصود",
    r"^\s*عرف\b",
    r"^\s*اشرح مفهوم",
)


DATA_REQUEST_PATTERNS = (
    r"\b(how much|how many|how far)\b",
    r"\b(show|display|locate|find|list|identify|analy[sz]e)\b",
    r"\b(calculate|estimate|compare|rank|count)\b",
    r"\b(total|quantity|amount|statistics|percentage)\b",
    r"\b(where|which)\b",
    r"\bwhat is the population\b",
    r"\bwhat is the reconstruction priority\b",
    r"كم|اعرض|أعرض|احسب|قارن|حلل|حلّل|تحليل",
    r"حدد|أين|اين|إحصائيات|احصائيات|أولوية|اولوية|أولويات|اولويات",
    r"كمية|عدد|نسبة|إجمالي|اجمالي",
)


def requires_spatial_data(question: str) -> bool:
    """Identify explicit spatial data requests."""

    if is_factory_siting_request(question):
        return True

    if not detect_spatial_intents(question):
        return False

    if any(
        re.search(pattern, question, flags=re.IGNORECASE)
        for pattern in INFORMATIONAL_PATTERNS
    ):
        return False

    return any(
        re.search(pattern, question, flags=re.IGNORECASE)
        for pattern in DATA_REQUEST_PATTERNS
    )


INTENT_TO_TOOLS = {
    "debris": frozenset({
        "get_debris_statistics",
        "get_debris_by_area",
        "get_residential_debris_exposure",
    }),
    "buildings": frozenset({
        "get_building_damage",
        "get_features_by_area",
    }),
    "roads": frozenset({
        "get_road_damage",
        "get_features_by_area",
    }),
    "population": frozenset({
        "get_locality_population",
        "get_population_exposure",
    }),
    "clusters": frozenset({
        "get_debris_clusters",
    }),
    "priority": frozenset({
        "get_priority_ranking",
        "get_locality_priority_comparison",
    }),
    "facilities": frozenset({
        "get_features_by_area",
    }),
    "residential": frozenset({
        "get_residential_exposure",
        "get_residential_debris_exposure",
        "get_population_exposure",
        "get_features_by_area",
    }),
    "proximity": frozenset({
        "find_nearby_features",
    }),
    "geography": frozenset({
        "resolve_location",
        "get_area_geometry",
        "get_area_relationships",
    }),
}


def get_tools_for_intents(
    intents: frozenset[str],
) -> frozenset[str]:
    """Map spatial intents to relevant MCP tool candidates."""

    if {"population", "proximity", "debris"} <= intents:
        return frozenset({
            "get_population_near_debris",
        })

    if {"clusters", "facilities", "proximity"} <= intents:
        return frozenset({
            "get_cluster_facility_proximity",
        })

    if (
        {"debris", "proximity"} <= intents
        and intents & {"roads", "buildings", "facilities"}
    ):
        return frozenset({
            "find_nearby_features",
        })

    candidates: set[str] = set()

    for intent in intents:
        candidates.update(
            INTENT_TO_TOOLS.get(intent, frozenset())
        )

    return frozenset(candidates)


def is_facility_debris_proximity_request(question: str) -> bool:
    """Identify supported requests for mapped facilities near known debris."""

    return {"facilities", "proximity", "debris"} <= get_analysis_intents(
        question
    )


def facility_proximity_answer(question: str, result: ToolResult) -> str:
    """Describe facility matches without claiming exposure or risk."""

    payload = result.result
    if not isinstance(payload, dict):
        return missing_spatial_evidence_message(question)

    matched = payload.get("matched_features")
    returned = payload.get("returned_features")
    distance = payload.get("distance_m")
    target_layer = payload.get("target_layer")
    if (
        type(matched) is not int
        or type(returned) is not int
        or type(distance) not in (int, float)
        or not isinstance(target_layer, str)
    ):
        return missing_spatial_evidence_message(question)

    if detect_language(question) == "ar":
        return (
            f"رُصدت {matched} معالم مرافق مكانية ضمن طبقة "
            f"{target_layer} وعلى مسافة لا تتجاوز {distance:g} مترًا "
            "من خلايا الركام ذات الكميات الموجبة المعروفة. "
            f"تتوفر {returned} سجلات للعرض. هذه نتيجة قرب مكاني، "
            "وليست قياسًا لتعرض المرافق أو للمخاطر الصحية أو السلامة، "
            "ولا تحسب أعدادًا منفصلة حسب نوع المرفق."
        )

    return (
        f"The proximity analysis matched {matched} mapped features in "
        f"{target_layer} within {distance:g} m of cells with positive "
        f"known debris; {returned} feature records are available. "
        "These are proximity matches, not a measured facility-exposure "
        "count or health/safety assessment, and the tool does not "
        "calculate separate totals by facility type."
    )


def needs_strip_road_comparison(question: str) -> bool:
    """Only supplement an unparameterized strip-wide road exposure and inventory request."""
    return (
        explicitly_strip_wide(question)
        and detect_language(question) == "en"
        and {"roads", "debris", "proximity"} <= get_analysis_intents(question)
        and bool(re.search(r"\broad exposure to (?:the )?(?:debris|rubble)\b", question, re.I))
        and bool(re.search(r"\broad type\b", question, re.I))
        and bool(re.search(r"\blength\b", question, re.I))
        and not re.search(r"\d|\b(?:within|distance|radius|metres?|meters?|km|except|excluding)\b", question, re.I)
        and not is_factory_siting_request(question)
    )


def road_comparison_answer(results: tuple[ToolResult, ...]) -> str:
    """Never attribute inventory lengths to the proximity subset."""
    parts = []
    for result in results:
        if not is_usable_evidence(result):
            continue
        data = result.result
        distance = data.get("distance_m")
        if type(distance) not in (int, float):
            continue
        if (result.name == "find_nearby_features"
                and data.get("target_layer") == "unosat_roads_gaza"
                and data.get("source_layer") == "unep_debris_gaza"
                and type(data.get("matched_features")) is int
                and type(data.get("returned_features")) is int):
            parts.append(
                f"**Debris proximity (UNEP and UNOSAT)**\n\nUsing a {distance:g} m search radius, "
                f"{data['matched_features']:,} road segments matched cells with positive known debris. "
                f"The tool returned {data['returned_features']:,} matching records. "
                "It does not calculate total length or a road-type breakdown for those matches."
            )
        elif (result.name == "get_road_damage" and data.get("length_unit") == "metres"
              and type(data.get("total_road_segments")) is int
              and type(data.get("total_road_length_m")) in (int, float)):
            parts.append(
                f"**Full UNOSAT road assessment**\n\n{data['total_road_segments']:,} recorded segments "
                f"span {data['total_road_length_m']:,.2f} m. These geometry-derived lengths cover "
                f"the full assessment. The separate {distance:g} m buffer counts nearby building "
                "assessment features only."
            )
            rows = data.get("by_road_type")
            if isinstance(rows, list) and rows and all(
                isinstance(row, dict) and type(row.get("road_count")) is int
                and type(row.get("total_length_m")) in (int, float) for row in rows
            ):
                table = ["| All assessed roads by type | Segments | Length (m) |", "|---|---:|---:|"]
                for row in rows:
                    name = str(row.get("road_type") or "Unclassified").replace("|", r"\|")
                    table.append(f"| {name} | {row['road_count']:,} | {row['total_length_m']:,.2f} |")
                parts.append("\n".join(table))
    if not parts:
        return ""
    parts.append("Proximity alone does not establish debris damage, closure or current passability.")
    return "\n\n".join(parts)


def get_candidate_tools(
    question: str,
) -> frozenset[str]:
    """Return relevant MCP tool candidates for a question."""

    if not requires_spatial_data(question):
        return frozenset()

    if needs_strip_road_comparison(question):
        return frozenset({"find_nearby_features", "get_road_damage"})

    return get_tools_for_intents(
        get_analysis_intents(question)
    )


def has_relevant_tool_evidence(
    question: str,
    tool_results: tuple[ToolResult, ...],
) -> bool:
    """Check whether relevant tools returned usable evidence."""

    candidates = get_candidate_tools(question)

    if not candidates:
        return False

    return any(
        result.name in candidates
        and is_usable_evidence(result)
        for result in tool_results
    )


def has_missing_spatial_evidence(
    question: str,
    tool_results: tuple[ToolResult, ...] = (),
) -> bool:
    """Identify explicit spatial requests without relevant evidence."""

    if not requires_spatial_data(question):
        return False

    return not has_relevant_tool_evidence(
        question,
        tool_results,
    )


def build_spatial_routing_guidance(
    question: str,
) -> str:
    """Build tool selection guidance for explicit spatial requests."""

    candidates = get_candidate_tools(question)

    if not candidates:
        return ""

    tool_names = ", ".join(sorted(candidates))

    return (
        "\n\nSpatial routing guidance for the current question:\n"
        f"Relevant MCP tool candidates: {tool_names}.\n"
        "Use the appropriate tools to obtain evidence before "
        "answering the spatial request.\n"
        "These candidates are not an exclusive allowlist. "
        "Use supporting geographic tools when necessary.\n"
        "Resolve named geographic areas before area-specific "
        "analysis.\n"
        "Respect the requested geographic scope and analysis "
        "parameters.\n"
        "Do not substitute Gaza-wide results for area-specific "
        "statistics.\n"
        "If the requested analysis is unsupported, explain "
        "the limitation rather than inventing results.\n"
        "Ask for clarification when the geographic scope "
        "or requested analysis is ambiguous."
    )

def should_apply_spatial_routing_fallback(
    question: str,
    tool_results: tuple[ToolResult, ...] = (),
) -> bool:
    """Determine whether spatial routing evidence is missing."""

    if any(blocks_geographic_analysis(result) for result in tool_results):
        return False

    return has_missing_spatial_evidence(
        question,
        tool_results,
    )


def apply_spatial_routing_fallback(
    question: str,
    answer: str,
    tool_results: tuple[ToolResult, ...] = (),
) -> str:
    """Prevent unsupported answers to explicit spatial requests."""

    if not should_apply_spatial_routing_fallback(
        question,
        tool_results,
    ):
        return answer

    return missing_spatial_evidence_message(question)


def missing_spatial_evidence_message(question: str) -> str:
    """Shared fallback for missing tool, scope or follow-up evidence."""
    if detect_language(question) == "ar":
        return (
            "لم يتم الحصول على نتائج مكانية مناسبة "
            "للإجابة عن هذا الطلب. "
            "لا يمكن تقديم نتائج أو إحصائيات موثوقة "
            "دون الرجوع إلى البيانات المكانية المطلوبة."
        )

    return (
        "Relevant spatial results were not obtained "
        "for this request. "
        "Reliable spatial statistics or conclusions "
        "cannot be provided without the required data."
    )


def location_not_found_message(question: str) -> str:
    """Explain that the requested place is not in the geographic dataset."""

    if detect_language(question) == "ar":
        return (
            "لم يتم العثور على الموقع المطلوب في البيانات الجغرافية. "
            "يرجى التحقق من اسم المكان أو تحديد منطقة معروفة."
        )

    return (
        "The requested location was not found in the geographic dataset. "
        "Please check the place name or provide a recognized area."
    )


FOLLOW_UP_PATTERNS = (
    r"^\s*the one (?:in|at|from)\b",
    r"بنفس المنطقة|في نفس المنطقة|نفس المكان",
    r"\bin (?:this|the same) area\b",
    r"^\s*what about\b",
    r"^\s*how about\b",
    r"^\s*and what about\b",
    r"^\s*and (?:in|for|the)\b",
    r"^\s*what about there\b",
    r"^\s*وماذا عن",
    r"^\s*ماذا عن",
    r"^\s*وماذا بالنسبة",
    r"^\s*بالنسبة ل",
    r"^\s*طيب ماذا عن",
    r"^\s*وفي\s+",
    r"^\s*وماذا في",
)


def is_contextual_follow_up(question: str) -> bool:
    """Detect explicit contextual follow-up questions."""

    return any(
        re.search(
            pattern,
            question,
            flags=re.IGNORECASE,
        )
        for pattern in FOLLOW_UP_PATTERNS
    )


def get_contextual_spatial_intents(
    question: str,
    context: ConversationContext | None = None,
) -> frozenset[str]:
    """Identify spatial intents using recent conversation context."""

    current_intents = get_analysis_intents(question)

    # Explicit current topics take precedence.
    if current_intents:
        return current_intents

    # Only contextual follow-ups can inherit previous topics.
    if not is_contextual_follow_up(question):
        return frozenset()

    if context is None:
        return frozenset()

    previous_turn = context.latest_turn

    if previous_turn is None:
        return frozenset()

    # Do not inherit topics from general informational questions.
    if not requires_spatial_data(previous_turn.question):
        return frozenset()

    return get_analysis_intents(previous_turn.question)


def get_contextual_candidate_tools(
    question: str,
    context: ConversationContext | None = None,
) -> frozenset[str]:
    """Return candidate tools for explicit and contextual requests."""

    direct_candidates = get_candidate_tools(question)

    if direct_candidates:
        return direct_candidates

    if any(
        re.search(pattern, question, flags=re.IGNORECASE)
        for pattern in INFORMATIONAL_PATTERNS
    ):
        return frozenset()

    if not is_contextual_follow_up(question):
        return frozenset()

    if context is None or context.latest_turn is None:
        return frozenset()

    if not requires_spatial_data(
        context.latest_turn.question
    ):
        return frozenset()

    intents = get_contextual_spatial_intents(
        question,
        context,
    )

    return get_tools_for_intents(intents)


def build_contextual_routing_guidance(
    question: str,
    context: ConversationContext | None = None,
) -> str:
    """Build routing guidance for contextual spatial requests."""

    if context is None:
        return ""

    if not is_contextual_follow_up(question):
        return ""

    candidates = get_contextual_candidate_tools(
        question,
        context,
    )

    if not candidates:
        return ""

    tool_names = ", ".join(sorted(candidates))

    guidance = (
        "\n\nContextual spatial routing guidance:\n"
        f"Candidate MCP tools: {tool_names}.\n"
        "These candidates are advisory, not mandatory.\n"
        "Confirm that the current question refers to "
        "the previous spatial analysis.\n"
        "If the user names a new location, resolve it "
        "before performing area-specific analysis.\n"
        "Do not reuse previous numerical results for "
        "a different geographic area.\n"
        "Verify that the selected tool supports the "
        "requested geographic scope.\n"
    )

    geographic_context = context.geographic_context

    if geographic_context.active_area is not None:
        guidance += (
            "Reuse the verified geographic area only "
            "when the user clearly refers to that area.\n"
        )

    elif geographic_context.status == "multiple":
        guidance += (
            "Multiple geographic areas are present. "
            "Ask for clarification if the intended "
            "area is ambiguous.\n"
        )

    elif geographic_context.requires_clarification:
        guidance += (
            "The previous geographic location is unresolved. "
            "Do not reuse an unverified geographic area.\n"
        )

    else:
        guidance += (
            "No verified geographic area is available. "
            "Resolve the location when required.\n"
        )

    return guidance


HISTORICAL_REUSE_PATTERNS = (
    r"repeat (?:the |your )?(?:previous )?(?:result|answer|results)",
    r"summarize (?:the |your )?(?:previous )?(?:result|answer|results)",
    r"restate (?:the |your )?(?:previous )?(?:result|answer|results)",
    r"أعد النتيجة",
    r"اعد النتيجة",
    r"كرر النتيجة",
    r"لخص النتيجة السابقة",
    r"لخص النتائج السابقة",
    r"أعد الإجابة السابقة",
)


def is_historical_reuse_request(question: str) -> bool:
    """Detect explicit requests to repeat previous results."""

    normalized = question.strip().rstrip("?.!؟").strip()

    return any(
        re.fullmatch(
            pattern,
            normalized,
            flags=re.IGNORECASE,
        )
        for pattern in HISTORICAL_REUSE_PATTERNS
    )


def can_reuse_historical_spatial_evidence(
    question: str,
    context: ConversationContext | None = None,
) -> bool:
    """Check whether the latest spatial result can be reused."""

    if not is_historical_reuse_request(question):
        return False

    if context is None:
        return False

    if context.geographic_context.requires_clarification:
        return False

    previous_turn = context.latest_turn

    if previous_turn is None:
        return False

    candidates = get_candidate_tools(
        previous_turn.question
    )

    if not candidates:
        return False

    if any(
        requires_geographic_clarification(result)
        for result in previous_turn.tool_results
    ):
        return False

    if len(previous_turn.tool_calls) != len(
        previous_turn.tool_results
    ):
        return False

    return any(
        call.name == result.name
        and result.name in candidates
        and is_usable_evidence(result)
        for call, result in zip(
            previous_turn.tool_calls,
            previous_turn.tool_results,
            strict=True,
        )
    )


def build_historical_reuse_guidance(
    question: str,
    context: ConversationContext | None = None,
) -> str:
    """Provide guidance for explicit historical reuse requests."""

    if not is_historical_reuse_request(question):
        return ""

    if can_reuse_historical_spatial_evidence(
        question,
        context,
    ):
        return (
            "\n\nHistorical spatial evidence guidance:\n"
            "The latest conversation turn contains relevant "
            "historical spatial evidence.\n"
            "Use only the relevant evidence from that turn "
            "when repeating or summarizing the result.\n"
            "Preserve the original geographic scope, "
            "analysis parameters, units and limitations.\n"
            "Do not present historical results as newly "
            "executed analysis.\n"
        )

    return (
        "\n\nHistorical spatial evidence guidance:\n"
        "No eligible spatial evidence was identified "
        "in the latest conversation turn.\n"
        "Do not substitute unrelated historical statistics.\n"
        "If the user is requesting a spatial result, "
        "explain the limitation or ask for clarification.\n"
        "Ordinary non-spatial answers may still be repeated.\n"
    )
