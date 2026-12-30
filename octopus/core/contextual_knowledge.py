"""Contextual Intelligence & Autonomous Knowledge Exploration Engine for Octopus."""

from __future__ import annotations

import copy
import re
import threading
import uuid
from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from octopus.core.intent_router import IntentClassification, IntentRouter
from octopus.core.models import InformationPreferences, VizType
from octopus.presentation.preference_engine import InformationPreferenceEngine, PolicyLevel

KnowledgeDomain = Literal[
    "Science",
    "Biology",
    "Physics",
    "Chemistry",
    "Mathematics",
    "Engineering",
    "Electronics",
    "Mechanical Engineering",
    "Computer Science",
    "Artificial Intelligence",
    "Software Development",
    "History",
    "Geography",
    "Economics",
    "Business",
    "Technology",
    "Medicine and Health Information",
    "Nature and Environment",
    "General Knowledge",
]

KnowledgePriority = Literal["ESSENTIAL", "RELEVANT", "OPTIONAL"]
BriefingLayer = Literal[
    "overview",
    "fundamental",
    "functional",
    "practical",
    "broader_context",
    "continuation",
]
CompletionStatus = Literal["planned", "in_progress", "completed", "skipped"]
VerificationStatus = Literal[
    "VERIFIED",
    "PRELIMINARY",
    "UNVERIFIED",
    "DISPUTED",
    "FAILED_TO_VERIFY",
]


def _utc_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class EvidenceItem(BaseModel):
    """Supporting evidence or citation attached to a knowledge dimension."""

    model_config = ConfigDict(extra="allow")
    source_name: str
    source_url: str = ""
    excerpt: str = ""
    is_historical: bool = False
    retrieved_at: str = Field(default_factory=_utc_iso)


class KnowledgeLevelContent(BaseModel):
    """Three-tier progressive disclosure content (Overview -> Detailed -> Advanced)."""

    model_config = ConfigDict(extra="allow")
    level_1_overview: str = ""
    level_2_detailed: str = ""
    level_3_advanced: str = ""
    key_points: list[str] = Field(default_factory=list)
    equations: list[str] = Field(default_factory=list)
    examples: list[str] = Field(default_factory=list)


class KnowledgeDimension(BaseModel):
    """Structured dimension inside a contextual knowledge exploration plan."""

    model_config = ConfigDict(extra="allow")
    dimension_id: str
    title: str
    description: str
    relevance: str
    priority: KnowledgePriority = "RELEVANT"
    layer: BriefingLayer = "fundamental"
    content: KnowledgeLevelContent = Field(default_factory=KnowledgeLevelContent)
    information_content: dict[str, Any] = Field(default_factory=dict)
    supporting_evidence: list[EvidenceItem] = Field(default_factory=list)
    related_concepts: list[str] = Field(default_factory=list)
    dependencies: list[str] = Field(default_factory=list)
    suitable_visualization: VizType = "information"
    completion_status: CompletionStatus = "planned"
    confidence: float = Field(default=0.75, ge=0.0, le=1.0)
    verification_status: VerificationStatus = "PRELIMINARY"
    expanded_level: int = Field(default=1, ge=1, le=3)

    def enforce_verification_integrity(self) -> None:
        """Never allow VERIFIED status without supporting evidence or source."""
        if self.verification_status == "VERIFIED" and not any(
            (ev.source_name or ev.source_url or ev.excerpt) for ev in self.supporting_evidence
        ):
            self.verification_status = "UNVERIFIED"


class KnowledgeBriefingLayers(BaseModel):
    """Six-layer structured educational briefing (Phase 5)."""

    model_config = ConfigDict(extra="allow")
    layer_1_overview: dict[str, Any] = Field(default_factory=dict)
    layer_2_fundamental: list[dict[str, Any]] = Field(default_factory=list)
    layer_3_functional: list[dict[str, Any]] = Field(default_factory=list)
    layer_4_practical: list[dict[str, Any]] = Field(default_factory=list)
    layer_5_broader_context: list[dict[str, Any]] = Field(default_factory=list)
    layer_6_continuation: dict[str, Any] = Field(default_factory=dict)


class KnowledgePlan(BaseModel):
    """Complete contextual knowledge plan, relationship graph, briefing, and HUD orchestration."""

    model_config = ConfigDict(extra="allow")
    plan_id: str
    session_id: str = "default"
    query: str
    subject: str
    domain: KnowledgeDomain
    secondary_domains: list[KnowledgeDomain] = Field(default_factory=list)
    intent: dict[str, Any] = Field(default_factory=dict)
    should_open_briefing: bool = True
    dimensions: list[KnowledgeDimension] = Field(default_factory=list)
    dependency_order: list[str] = Field(default_factory=list)
    relationship_graph: dict[str, Any] = Field(default_factory=dict)
    briefing: Optional[KnowledgeBriefingLayers] = None
    hud_plan: dict[str, Any] = Field(default_factory=dict)
    coverage_metrics: dict[str, Any] = Field(default_factory=dict)
    projected_viz_ids: list[str] = Field(default_factory=list)
    created_at: str = Field(default_factory=_utc_iso)
    updated_at: str = Field(default_factory=_utc_iso)


# ---------------------------------------------------------------------------
# Phase 3 — Domain-Aware Classification
# ---------------------------------------------------------------------------

_DOMAIN_RULES: tuple[tuple[KnowledgeDomain, re.Pattern[str], list[KnowledgeDomain]], ...] = (
    (
        "Artificial Intelligence",
        re.compile(
            r"\b(transformer|attention|self[- ]attention|llm|neural\s+network|deep\s+learning|machine\s+learning|reinforcement\s+learning|backpropagation|gradient\s+descent|diffusion|embedding|tokenization|gpt|bert|rag|ai\s+model)\b",
            re.IGNORECASE,
        ),
        ["Computer Science", "Mathematics"],
    ),
    (
        "Computer Science",
        re.compile(
            r"\b(operating\s+system|kernel|process|thread|scheduling|virtual\s+memory|file\s+system|compiler|cpu\s+architecture|data\s+structure|algorithm|b[- ]tree|hash\s+table|distributed\s+system|database|tcp/ip|network\s+protocol)\b",
            re.IGNORECASE,
        ),
        ["Software Development", "Technology"],
    ),
    (
        "Software Development",
        re.compile(
            r"\b(python|javascript|typescript|rust|c\+\+|java|programming\s+language|docker|kubernetes|git|api|rest|graphql|framework|react|django|fastapi|testing|ci/cd)\b",
            re.IGNORECASE,
        ),
        ["Computer Science", "Technology"],
    ),
    (
        "Electronics",
        re.compile(
            r"\b(transistor|mosfet|diode|capacitor|inductor|resistor|op[- ]?amp|pcb|microcontroller|arduino|pwm|semiconductor|rectifier|amplifier|oscillator|circuit)\b",
            re.IGNORECASE,
        ),
        ["Engineering", "Physics"],
    ),
    (
        "Engineering",
        re.compile(
            r"\b(dc\s+motor|ac\s+motor|induction\s+motor|stepper\s+motor|generator|alternator|transformer\s+(?:coil|electrical)|turbine|compressor|robotics|control\s+system|actuator|bridge\s+structure|hvac|solar\s+panel)\b",
            re.IGNORECASE,
        ),
        ["Electronics", "Mechanical Engineering", "Physics"],
    ),
    (
        "Mechanical Engineering",
        re.compile(
            r"\b(thermodynamics|heat\s+engine|internal\s+combustion|gearbox|fluid\s+mechanics|stress|strain|cantilever|bearing|kinematics|torque\s+transmission)\b",
            re.IGNORECASE,
        ),
        ["Engineering", "Physics"],
    ),
    (
        "Physics",
        re.compile(
            r"\b(electromagnetic|induction|faraday|maxwell|quantum|relativity|gravity|momentum|torque|force|energy|optics|laser|thermodynamic|entropy|wave|photon|electron|magnetism)\b",
            re.IGNORECASE,
        ),
        ["Science", "Mathematics"],
    ),
    (
        "Biology",
        re.compile(
            r"\b(tree|plant|photosynthesis|cell|mitochondria|dna|rna|genetics|evolution|organism|species|bacteria|virus|neuron|ecosystem|botany|zoology|respiration|transpiration)\b",
            re.IGNORECASE,
        ),
        ["Nature and Environment", "Science"],
    ),
    (
        "Chemistry",
        re.compile(
            r"\b(atom|molecule|chemical|reaction|acid|base|ph|covalent|ionic|polymer|catalyst|periodic\s+table|oxidation|electrochemistry|battery\s+chemistry)\b",
            re.IGNORECASE,
        ),
        ["Science", "Physics"],
    ),
    (
        "Mathematics",
        re.compile(
            r"\b(calculus|integral|derivative|matrix|eigenvalue|probability|statistics|fourier|laplace|theorem|geometry|algebra|topology|vector\s+space)\b",
            re.IGNORECASE,
        ),
        ["Science"],
    ),
    (
        "Medicine and Health Information",
        re.compile(
            r"\b(heart|lung|brain|blood|immune\s+system|vaccine|antibiotic|diabetes|metabolism|anatomy|physiology|disease|nutrition|sleep)\b",
            re.IGNORECASE,
        ),
        ["Biology", "Science"],
    ),
    (
        "History",
        re.compile(
            r"\b(war|revolution|empire|dynasty|civilization|ancient|medieval|renaissance|treaty|cold\s+war|industrial\s+revolution|historical)\b",
            re.IGNORECASE,
        ),
        ["Geography"],
    ),
    (
        "Geography",
        re.compile(
            r"\b(continent|ocean|river|mountain|tectonic|volcano|glacier|desert|monsoon|latitude|climate\s+zone)\b",
            re.IGNORECASE,
        ),
        ["Nature and Environment"],
    ),
    (
        "Nature and Environment",
        re.compile(
            r"\b(climate\s+change|forest|biodiversity|carbon\s+cycle|water\s+cycle|ecology|habitat|wildlife|coral\s+reef|renewable\s+energy)\b",
            re.IGNORECASE,
        ),
        ["Biology", "Geography"],
    ),
    (
        "Economics",
        re.compile(
            r"\b(inflation|gdp|monetary\s+policy|fiscal|supply\s+and\s+demand|interest\s+rate|market|trade|recession|macroeconomics|microeconomics)\b",
            re.IGNORECASE,
        ),
        ["Business"],
    ),
    (
        "Business",
        re.compile(
            r"\b(startup|saas|supply\s+chain|marketing|strategy|valuation|revenue|product\s+management|crm|erp)\b",
            re.IGNORECASE,
        ),
        ["Economics"],
    ),
    (
        "Technology",
        re.compile(
            r"\b(blockchain|5g|cloud\s+computing|semiconductor\s+fab|vr|ar|iot|internet\s+of\s+things|satellite|quantum\s+computing)\b",
            re.IGNORECASE,
        ),
        ["Engineering", "Computer Science"],
    ),
    (
        "Science",
        re.compile(r"\b(scientific\s+method|experiment|hypothesis|astronomy|planet|star|galaxy|universe)\b", re.IGNORECASE),
        ["Physics"],
    ),
)


class KnowledgeDomainClassifier:
    """Classifies a subject/query into one of the 19 knowledge domains."""

    def classify(
        self,
        query: str,
        *,
        subject: str = "",
        explicit_domain: Optional[KnowledgeDomain] = None,
    ) -> tuple[KnowledgeDomain, list[KnowledgeDomain]]:
        if explicit_domain:
            return explicit_domain, []
        text = f"{subject} {query}".strip()
        for domain, pattern, secondary in _DOMAIN_RULES:
            if pattern.search(text):
                return domain, list(secondary)
        return "General Knowledge", ["Science"]


# ---------------------------------------------------------------------------
# Phase 2 & 3 — Curated Subject Profiles + Domain-Adapted Dimension Templates
# ---------------------------------------------------------------------------

def _dim(
    dim_id: str,
    title: str,
    desc: str,
    relevance: str,
    *,
    priority: KnowledgePriority = "RELEVANT",
    layer: BriefingLayer = "fundamental",
    viz: VizType = "information",
    l1: str = "",
    l2: str = "",
    l3: str = "",
    key_points: list[str] | None = None,
    equations: list[str] | None = None,
    examples: list[str] | None = None,
    related: list[str] | None = None,
    deps: list[str] | None = None,
    info_content: dict[str, Any] | None = None,
) -> KnowledgeDimension:
    return KnowledgeDimension(
        dimension_id=dim_id,
        title=title,
        description=desc,
        relevance=relevance,
        priority=priority,
        layer=layer,
        content=KnowledgeLevelContent(
            level_1_overview=l1 or desc,
            level_2_detailed=l2 or desc,
            level_3_advanced=l3 or "",
            key_points=key_points or [],
            equations=equations or [],
            examples=examples or [],
        ),
        information_content=info_content or {},
        related_concepts=related or [],
        dependencies=deps or [],
        suitable_visualization=viz,
        completion_status="completed" if l1 else "planned",
        confidence=0.88 if l1 else 0.72,
        verification_status="PRELIMINARY",
    )


def _dc_motor_dimensions() -> list[KnowledgeDimension]:
    return [
        _dim(
            "definition",
            "Definition & Purpose",
            "What a DC motor is and why it exists",
            "Establishes core identity: direct-current electromechanical energy conversion.",
            priority="ESSENTIAL",
            layer="overview",
            viz="information",
            l1="A **DC motor** is an electromechanical machine that converts **direct current (DC) electrical energy** into **mechanical rotational energy** (torque and shaft rotation).",
            l2="Unlike AC motors powered by alternating grid waveforms, DC motors operate directly from batteries, DC power supplies, or PWM motor controllers, enabling smooth, wide-range speed and torque control.",
            l3="From an energy-conversion viewpoint, a DC motor is bidirectional: driven mechanically, the same machine acts as a DC generator producing back-EMF $E_b \\propto \\Phi \\omega$.",
            key_points=[
                "Input: Direct Current (DC) voltage & current",
                "Output: Mechanical torque and angular velocity",
                "Core strength: Precise speed control & high starting torque",
            ],
            related=["Electromagnetic Principle", "DC Generator", "PWM Control"],
        ),
        _dim(
            "electromagnetic_principle",
            "Electromagnetic Principle",
            "Lorentz force and motor action",
            "Explains the physical law that creates rotation.",
            priority="ESSENTIAL",
            layer="fundamental",
            viz="information",
            deps=["definition"],
            l1="Operates on the **Lorentz force principle**: a current-carrying conductor placed inside a magnetic field experiences a mechanical force perpendicular to both field and current.",
            l2="Direction of force is given by **Fleming's Left-Hand Rule** (First finger = Magnetic Field $B$, Second finger = Current $I$, Thumb = Force/Motion $F$). Opposing forces on opposite sides of a coil produce a rotational couple (torque).",
            l3="In vector form, $\\mathbf{F} = I(\\mathbf{L} \\times \\mathbf{B})$, giving magnitude $F = B I L \\sin\\theta$. As the armature turns, cutting magnetic flux induces a counter-voltage (Back-EMF) opposing the applied supply.",
            key_points=[
                "F = B * I * L (for perpendicular conductor)",
                "Fleming's Left-Hand Rule predicts rotation direction",
                "Back-EMF limits armature current during steady speed",
            ],
            equations=["F = B * I * L * sin(theta)", "T = k * Phi * Ia"],
            related=["Magnetic Field", "Current", "Force", "Back-EMF"],
        ),
        _dim(
            "construction",
            "Construction & Architecture",
            "Internal mechanical and magnetic assembly",
            "Shows how stationary and rotating assemblies fit together.",
            priority="ESSENTIAL",
            layer="fundamental",
            viz="diagram",
            deps=["electromagnetic_principle"],
            l1="A brushed DC motor consists of a stationary outer **stator** (producing magnetic flux) and a rotating inner **armature** connected via a split-ring **commutator** and **brushes**.",
            l2="The stator yoke forms the outer frame and magnetic return path. Field poles (permanent magnets or field windings) create north/south flux across an air gap where the slotted laminated silicon-steel armature core rotates on bearings.",
            l3="Laminating the armature core minimizes eddy-current losses, while skewed slots reduce cogging torque. Commutator segments are insulated with mica and soldered to armature coil leads.",
            key_points=[
                "Stator: Outer frame + field poles (permanent magnet or electromagnet)",
                "Air gap: Narrow clearance separating stator and rotor",
                "Rotor/Armature: Laminated iron core + copper windings + shaft",
            ],
            related=["Armature", "Stator", "Commutator", "Brushes"],
            info_content={
                "diagram_type": "flowchart",
                "mermaid_code": (
                    "flowchart LR\n"
                    "  Supply[DC Power Supply] --> Brushes[Carbon Brushes]\n"
                    "  Brushes --> Commutator[Split-Ring Commutator]\n"
                    "  Commutator --> Armature[Armature Windings / Rotor]\n"
                    "  Stator[Stator Field Poles] -->|Magnetic Flux| Armature\n"
                    "  Armature -->|Electromagnetic Torque| Shaft[Output Shaft & Load]"
                ),
                "caption": "DC Motor Power & Flux Architecture (Supply -> Commutation -> Torque)",
            },
        ),
        _dim(
            "components",
            "Major Components",
            "Role of armature, stator, commutator, brushes, shaft, and bearings",
            "Clarifies what each physical part does.",
            priority="ESSENTIAL",
            layer="fundamental",
            viz="information",
            deps=["construction"],
            key_points=[
                "Stator / Field Poles: Establishes stationary magnetic flux",
                "Armature (Rotor): Carries current-carrying coils that generate torque",
                "Commutator: Mechanical rectifier reversing coil current every half-turn",
                "Carbon Brushes: Sliding contacts delivering DC current to commutator",
                "Shaft & Bearings: Transmit mechanical torque with minimal friction",
            ],
            l1="Six core components work together: **Stator**, **Armature**, **Commutator**, **Brushes**, **Shaft**, and **Bearings**.",
            l2="Without the split-ring commutator, a loop in a uniform magnetic field would flip back and forth instead of rotating continuously. The commutator reverses coil current at the magnetic neutral plane.",
            l3="Brushless DC (BLDC) motors replace the mechanical commutator and brushes with Hall-effect/sensorless rotor position feedback and a 3-phase electronic MOSFET inverter.",
            related=["Armature", "Stator", "Commutator", "Brushes", "BLDC Motor"],
        ),
        _dim(
            "working_principle",
            "Step-by-Step Working",
            "How continuous rotation and back-EMF occur",
            "Walks through the dynamic operating cycle.",
            priority="ESSENTIAL",
            layer="functional",
            viz="workflow_simulator",
            deps=["components"],
            l1="1) DC enters via brushes -> 2) Commutator feeds armature coils -> 3) Magnetic interaction creates torque -> 4) Every 180°, commutator swaps coil polarity to keep torque unidirectional.",
            l2="As speed rises, conductors cut flux lines and generate **Back-EMF ($E_b$)** opposing supply voltage $V$. Net armature current settles at $I_a = (V - E_b)/R_a$, automatically regulating current to match mechanical load.",
            l3="At stall ($N=0$), $E_b=0$, so inrush current $I_{stall} = V/R_a$ is very high—requiring current limiting or soft-start on large motors.",
            key_points=[
                "Step 1: Energize field & armature via brushes",
                "Step 2: Opposite coil sides experience opposing forces -> torque",
                "Step 3: Commutator reverses coil current at neutral axis",
                "Step 4: Back-EMF stabilizes speed under load",
            ],
            related=["Back-EMF", "Commutation", "Stall Current"],
            info_content={
                "workflow_name": "DC Motor Operating Cycle",
                "states": [
                    {"id": "s1", "label": "1. DC Supply Applied", "kind": "start", "status": "completed", "description": "Voltage V feeds brushes & stator poles"},
                    {"id": "s2", "label": "2. Armature Current Flows", "kind": "task", "status": "completed", "description": "Current Ia enters rotor coils via commutator"},
                    {"id": "s3", "label": "3. Lorentz Torque", "kind": "task", "status": "active", "description": "F = BIL produces rotational couple"},
                    {"id": "s4", "label": "4. Half-Turn Commutation", "kind": "decision", "status": "pending", "description": "Split-ring reverses current at neutral axis"},
                    {"id": "s5", "label": "5. Back-EMF Equilibrium", "kind": "end", "status": "pending", "description": "Eb rises until torque matches load"},
                ],
                "transitions": [
                    {"from_state": "s1", "to_state": "s2", "label": "brushes contact"},
                    {"from_state": "s2", "to_state": "s3", "label": "flux interaction"},
                    {"from_state": "s3", "to_state": "s4", "label": "180 deg turn"},
                    {"from_state": "s4", "to_state": "s5", "label": "continuous spin"},
                ],
                "initial_state": "s1",
                "active_state": "s3",
            },
        ),
        _dim(
            "types",
            "Types & Classification",
            "PMDC, Series, Shunt, Compound, and BLDC motors",
            "Distinguishes architectures by field excitation and torque-speed behavior.",
            priority="ESSENTIAL",
            layer="fundamental",
            viz="information",
            deps=["working_principle"],
            l1="DC motors are classified by field excitation: **Permanent-Magnet (PMDC)**, **Series-Wound**, **Shunt-Wound**, **Compound-Wound**, and electronically commutated **Brushless (BLDC)**.",
            l2="Series motors connect field and armature in series for very high starting torque (traction/cranes) but speed rises dangerously at no-load. Shunt motors wire them in parallel for nearly constant speed.",
            l3="Compound motors combine series and shunt windings (cumulative or differential) to balance high starting torque with safe no-load speed limits.",
            key_points=[
                "PMDC: Compact, permanent magnet stator, linear speed-torque",
                "Series DC: High starting torque, variable speed (never run unloaded)",
                "Shunt DC: Constant speed regulation under varying load",
                "Compound DC: Combines series starting torque + shunt speed stability",
                "BLDC: Electronic commutation, high efficiency, zero brush wear",
            ],
            related=["Series Motor", "Shunt Motor", "Compound Motor", "BLDC Motor"],
        ),
        _dim(
            "characteristics",
            "Torque-Speed Characteristics",
            "Speed, torque, voltage, and current relationships",
            "Quantifies how motor types behave under load.",
            priority="RELEVANT",
            layer="functional",
            viz="chart",
            deps=["types"],
            l1="Torque is proportional to armature current ($T \\propto \\Phi I_a$), while speed falls gently with load torque in shunt/PMDC motors and drops steeply in series motors.",
            l2="Increasing terminal voltage shifts the speed-torque curve upward linearly, whereas weakening field flux increases no-load speed at the cost of lower torque per amp.",
            l3="Mechanical power $P_{mech} = T \\omega$ peaks at half no-load speed ($\\omega_0 / 2$) and half stall torque ($T_{stall} / 2$) for an ideal PMDC motor.",
            info_content={
                "chart_type": "line",
                "x_label": "Load Torque (% of Rated)",
                "y_label": "Relative Speed (%)",
                "series": [
                    {"name": "Shunt / PMDC Motor", "x": ["0%", "25%", "50%", "75%", "100%"], "y": [100, 97, 94, 91, 88]},
                    {"name": "Compound Motor", "x": ["0%", "25%", "50%", "75%", "100%"], "y": [108, 96, 86, 78, 70]},
                    {"name": "Series Motor (Loaded)", "x": ["25%", "50%", "75%", "100%"], "y": [145, 105, 82, 66]},
                ],
            },
            related=["Back-EMF", "Stall Torque", "Speed Regulation"],
        ),
        _dim(
            "equations",
            "Core Governing Equations",
            "Back-EMF, voltage loop, torque, and speed formulas",
            "Provides exact mathematical relationships for analysis.",
            priority="RELEVANT",
            layer="functional",
            viz="information",
            deps=["electromagnetic_principle"],
            l1="Core DC motor equations link terminal voltage $V$, back-EMF $E_b$, armature current $I_a$, flux $\\Phi$, speed $N$, and torque $T$.",
            l2="Voltage balance: $V = E_b + I_a R_a$. Since $E_b = K_e \\Phi \\omega$, angular speed is $\\omega = (V - I_a R_a)/(K_e \\Phi)$.",
            l3="Efficiency $\\eta = \\frac{E_b I_a - P_{rot}}{V I_a + P_{field}}$, demonstrating why low armature resistance $R_a$ and strong flux reduce copper losses.",
            equations=[
                "V = Eb + Ia * Ra",
                "Eb = (P * Phi * Z * N) / (60 * A)",
                "T = (P * Phi * Z * Ia) / (2 * pi * A)",
                "N proportional to (V - Ia * Ra) / Phi",
            ],
            key_points=[
                "V = Eb + Ia*Ra (Armature voltage equation)",
                "T = Kt * Ia (For constant flux PMDC)",
                "Speed rises with V and drops if flux Phi increases",
            ],
            related=["Armature Resistance", "Torque Constant Kt"],
        ),
        _dim(
            "applications",
            "Real-World Applications",
            "Where DC motors are used in industry and daily life",
            "Connects theory to tangible devices and systems.",
            priority="ESSENTIAL",
            layer="practical",
            viz="information",
            deps=["types"],
            l1="DC motors power **robotics**, **electric vehicles** (traction BLDC/PMSM & auxiliary brushed actuators), **cooling fans**, **power tools**, **elevators**, and **precision servo systems**.",
            l2="Small PMDC motors excel in battery-powered tools, drones, toys, and automotive actuators (wipers, windows, seats), while heavy series/shunt/BLDC machines drive industrial cranes, conveyors, and EV drivetrains.",
            l3="Servo-grade DC motors paired with optical encoders achieve sub-degree closed-loop positioning in CNC axes and robotic manipulators.",
            examples=[
                "Robotics & CNC: Closed-loop servo joints and wheel drives",
                "Electric Vehicles: High-torque traction & power-steering actuators",
                "Consumer & Industrial: Cordless drills, fans, treadmills, hoists",
            ],
            related=["Robotics", "Electric Vehicles", "Industrial Machinery", "Servo Control"],
        ),
        _dim(
            "advantages_limitations",
            "Advantages & Limitations",
            "Strengths and engineering trade-offs",
            "Balances where DC motors excel versus where maintenance or limits arise.",
            priority="RELEVANT",
            layer="practical",
            viz="information",
            deps=["working_principle"],
            l1="**Advantages**: Smooth speed control, high starting torque, simple battery compatibility. **Limitations**: Brushed models suffer brush/commutator wear, sparking (EMI), and maintenance.",
            l2="Because brushed contacts arc during commutation, brushed DC motors are unsuitable for explosive atmospheres without sealing; BLDC motors eliminate brushes at the cost of requiring an electronic controller.",
            l3="Thermal dissipation in the rotating armature is harder than in stator-wound AC/BLDC machines because heat must cross the air gap or shaft.",
            key_points=[
                "Pro: Simple speed control via voltage or PWM",
                "Pro: High starting torque (especially series & PMDC)",
                "Con: Brush friction, dust, acoustic noise & commutator wear",
                "Con: Commutation sparking limits high-speed/hazardous use",
            ],
            related=["Brush Wear", "BLDC Motor", "EMI"],
        ),
        _dim(
            "comparison",
            "DC Motor vs AC Motor",
            "Key engineering differences against AC induction/synchronous motors",
            "Helps learners choose between DC and AC machines.",
            priority="RELEVANT",
            layer="practical",
            viz="comparison",
            deps=["types", "advantages_limitations"],
            l1="DC motors excel at **variable-speed battery operation and high starting torque**, whereas AC induction motors dominate **rugged, low-maintenance grid-powered industry**.",
            info_content={
                "entities": [
                    {"id": "dc", "name": "DC Motor (Brushed / PMDC)", "badge": "High Control", "pros": ["Simple PWM speed control", "High starting torque", "Battery native"], "cons": ["Brush/commutator wear", "Sparking risk"]},
                    {"id": "ac", "name": "AC Induction Motor", "badge": "Rugged Grid", "pros": ["No brushes or commutator", "Low maintenance", "High power grid ready"], "cons": ["Needs VFD for variable speed", "Lower starting torque direct-on-line"]},
                ],
                "criteria": [
                    {"key": "supply", "label": "Power Supply"},
                    {"key": "commutation", "label": "Brushes / Commutator"},
                    {"key": "speed_ctrl", "label": "Speed Control Complexity"},
                    {"key": "maintenance", "label": "Maintenance"},
                    {"key": "starting_torque", "label": "Starting Torque"},
                ],
                "values": {
                    "dc": {"supply": "DC / Battery / PWM", "commutation": "Yes (mechanical, unless BLDC)", "speed_ctrl": "Simple (voltage / PWM)", "maintenance": "Moderate (brush replacement)", "starting_torque": "Very High"},
                    "ac": {"supply": "Single / 3-Phase AC", "commutation": "None (rotating stator field)", "speed_ctrl": "Requires VFD inverter", "maintenance": "Very Low", "starting_torque": "Moderate (unless VFD/wound)"},
                },
                "verdict": "Choose DC/BLDC for battery, robotic, and compact variable-speed drives; choose 3-phase AC induction for continuous industrial loads.",
            },
            related=["AC Induction Motor", "VFD", "BLDC Motor"],
        ),
        _dim(
            "practical_example",
            "Practical Demonstration",
            "How a DC motor drives a real robotic wheel",
            "Grounds equations and parts in a concrete scenario.",
            priority="RELEVANT",
            layer="practical",
            viz="information",
            deps=["working_principle", "applications"],
            l1="Consider a **12V rover wheel** driven through an H-bridge MOSFET driver: 50% PWM duty cycle delivers ~6V average, spinning at half speed; reversing H-bridge polarity reverses wheel direction instantly.",
            l2="When the rover climbs a ramp, load torque rises -> rotor slows slightly -> Back-EMF $E_b$ drops -> armature current $I_a$ increases automatically -> torque rises to climb without stalling.",
            l3="Adding a wheel encoder lets a PID loop adjust PWM duty cycle every 10 ms to maintain constant ground speed regardless of incline or battery sag.",
            examples=["12V PMDC + L298N / MOSFET H-Bridge + 20kHz PWM + PID velocity loop"],
            related=["PWM", "H-Bridge", "PID Control"],
        ),
        _dim(
            "further_learning",
            "Further Exploration",
            "Next concepts: PWM, H-bridge drivers, BLDC, and closed-loop control",
            "Guides natural next learning steps after mastering DC motor basics.",
            priority="OPTIONAL",
            layer="continuation",
            viz="information",
            deps=["practical_example"],
            l1="Natural next topics: **PWM speed regulation**, **H-Bridge motor drivers**, **Brushless DC (BLDC) commutation**, and **PID closed-loop motor control**.",
            key_points=[
                "How does PWM control DC motor speed efficiently without wasting heat?",
                "How does an H-Bridge reverse motor direction safely?",
                "How do BLDC motors eliminate brushes using 3-phase ESCs?",
                "How does regenerative braking convert kinetic energy back into battery charge?",
            ],
            related=["PWM Speed Control", "H-Bridge Driver", "BLDC Motor", "Regenerative Braking"],
        ),
    ]


def _tree_dimensions() -> list[KnowledgeDimension]:
    return [
        _dim(
            "definition",
            "Definition & Identity",
            "What constitutes a tree botanically and ecologically",
            "Defines perennial woody structure and longevity.",
            priority="ESSENTIAL",
            layer="overview",
            viz="information",
            l1="A **tree** is a perennial woody plant characterized by an elongated self-supporting **trunk** that supports **branches** and **leaves** forming a crown above the ground.",
            l2="Botanically, trees span both flowering plants (**angiosperms**, mostly broadleaf) and non-flowering seed plants (**gymnosperms**, mostly conifers), united by secondary woody growth rather than a single taxonomic family.",
            l3="True wood consists of secondary xylem produced by the vascular cambium, enabling trees to grow tens of meters tall and survive for centuries or millennia.",
            key_points=[
                "Perennial woody plant with single or dominant stem (trunk)",
                "Contains vascular tissue (xylem & phloem) for long-distance transport",
                "Exists across diverse evolutionary lineages (convergent growth form)",
            ],
            related=["Botany", "Vascular Plants", "Forest Ecology"],
        ),
        _dim(
            "appearance_structure",
            "Appearance & Structural Anatomy",
            "Roots, trunk layers, branches, and crown/leaves",
            "Visualizes structural organization from soil to canopy.",
            priority="ESSENTIAL",
            layer="fundamental",
            viz="diagram",
            deps=["definition"],
            l1="A tree comprises four integrated zones: **Root system** (anchorage & absorption), **Trunk** (support & transport), **Branches** (canopy scaffolding), and **Leaves** (solar energy & gas exchange).",
            l2="Inside the trunk from center outward: **Heartwood** (dead structural core) -> **Sapwood** (active xylem transporting water upward) -> **Cambium** (thin dividing growth ring) -> **Inner Bark/Phloem** (sugar transport) -> **Outer Bark** (protective armor).",
            l3="Root architecture often extends 1.5–3x wider than the canopy drip line in the upper soil layers where oxygen, water, and nutrients are richest.",
            info_content={
                "diagram_type": "flowchart",
                "mermaid_code": (
                    "flowchart BT\n"
                    "  Soil[Soil Water & Minerals] --> Roots[Root System & Root Hairs]\n"
                    "  Roots -->|Water via Xylem| Trunk[Trunk: Heartwood / Sapwood / Cambium / Bark]\n"
                    "  Trunk --> Branches[Branches & Twigs]\n"
                    "  Branches --> Leaves[Leaves: Photosynthesis & Transpiration]\n"
                    "  Leaves -->|Sugars via Phloem| Trunk\n"
                    "  Trunk -->|Sugars| Roots"
                ),
                "caption": "Tree Structural Anatomy & Bidirectional Vascular Transport",
            },
            related=["Xylem", "Phloem", "Cambium", "Root System"],
        ),
        _dim(
            "part_functions",
            "Functions of Each Part",
            "What roots, trunk, bark, and leaves do",
            "Explains how structure supports survival.",
            priority="ESSENTIAL",
            layer="fundamental",
            viz="information",
            deps=["appearance_structure"],
            l1="Every organ performs a vital role: **Roots** absorb water/minerals and anchor the trunk; **Trunk** elevates leaves toward sunlight; **Leaves** synthesize sugars; **Bark** shields against pests and fire.",
            key_points=[
                "Roots: Water & mineral uptake, anchorage, starch storage, mycorrhizal symbiosis",
                "Xylem (Sapwood): Unidirectional upward transport of water & dissolved ions",
                "Phloem (Inner Bark): Bidirectional transport of photosynthetic sugars",
                "Leaves & Stomata: Light capture, CO2 intake, O2 release, transpirational cooling",
            ],
            related=["Stomata", "Chlorophyll", "Sapwood"],
        ),
        _dim(
            "biological_processes",
            "Biological Processes",
            "Photosynthesis, cellular respiration, and transpiration",
            "Explains the living biochemistry inside a tree.",
            priority="ESSENTIAL",
            layer="functional",
            viz="information",
            deps=["part_functions"],
            l1="Trees run three coupled vital processes: **Photosynthesis** (making glucose from sunlight, $CO_2$, and water), **Respiration** (burning glucose for cellular energy), and **Transpiration** (evaporating water through stomata to pull sap upward).",
            l2="During daylight, chloroplasts capture light energy to convert $6CO_2 + 6H_2O \\rightarrow C_6H_{12}O_6 + 6O_2$. Cohesion-tension in narrow xylem vessels lets transpiration pull water over 100 meters high without a mechanical pump.",
            l3="Stomatal guard cells dynamically balance carbon gain against water loss—closing during drought stress to prevent xylem cavitation (air embolisms).",
            equations=["6 CO2 + 6 H2O + Light -> C6H12O6 + 6 O2"],
            key_points=[
                "Photosynthesis: Converts solar energy + CO2 + H2O into glucose & O2",
                "Respiration: Converts glucose + O2 into ATP for root & cambium growth",
                "Transpiration: Water vapor exit creates negative pressure pulling sap up",
            ],
            related=["Photosynthesis", "Transpiration", "Cellular Respiration"],
        ),
        _dim(
            "growth_reproduction",
            "Growth & Reproduction",
            "Primary/secondary growth, annual rings, seeds, cones, flowers, and fruits",
            "Shows how trees grow taller/wider and produce the next generation.",
            priority="ESSENTIAL",
            layer="functional",
            viz="information",
            deps=["biological_processes"],
            l1="Trees grow **taller** from apical meristems (bud tips) and **wider** from the vascular cambium (forming annual growth rings). They reproduce via **seeds** enclosed in fruits/flowers (angiosperms) or naked cones (gymnosperms).",
            l2="Spring earlywood forms large thin-walled xylem cells for rapid water flow; late-summer latewood forms dense thick-walled cells, creating visible yearly rings that record climate history.",
            l3="Many species also reproduce vegetatively via root suckers or stump sprouts—clonal colonies like *Pando* (quaking aspen) share one ancient root system.",
            key_points=[
                "Primary growth: Elongation at shoot and root tips",
                "Secondary growth: Cambium adds yearly xylem rings & outward bark",
                "Pollination & dispersal: Wind, insects, birds, and mammals spread pollen/seeds",
            ],
            related=["Meristem", "Annual Rings", "Pollination", "Seed Dispersal"],
        ),
        _dim(
            "types",
            "Types & Classification",
            "Deciduous vs Evergreen, Angiosperms vs Gymnosperms",
            "Clarifies major tree groups and adaptations.",
            priority="ESSENTIAL",
            layer="fundamental",
            viz="comparison",
            deps=["definition"],
            l1="Trees are broadly grouped into **Deciduous** (shedding broad leaves seasonally) and **Evergreen** (retaining foliage year-round), or botanically into **Angiosperms** (hardwoods) and **Gymnosperms** (softwoods/conifers).",
            info_content={
                "entities": [
                    {"id": "deciduous", "name": "Deciduous (Broadleaf)", "badge": "Angiosperms", "pros": ["High summer photosynthesis", "Conserves water in winter"], "cons": ["Dormant leafless season"]},
                    {"id": "evergreen", "name": "Evergreen (Conifers)", "badge": "Gymnosperms", "pros": ["Photosynthesizes year-round", "Needle leaves resist frost"], "cons": ["Slower peak growth rate"]},
                ],
                "criteria": [
                    {"key": "leaf_habit", "label": "Leaf Retention"},
                    {"key": "leaf_shape", "label": "Typical Foliage"},
                    {"key": "seeds", "label": "Seed Structure"},
                    {"key": "examples", "label": "Examples"},
                ],
                "values": {
                    "deciduous": {"leaf_habit": "Shed annually", "leaf_shape": "Broad, flat leaves", "seeds": "Enclosed in fruits/nuts", "examples": "Oak, Maple, Banyan, Mango"},
                    "evergreen": {"leaf_habit": "Persistent multi-year", "leaf_shape": "Needles or scales", "seeds": "Cones (naked seeds)", "examples": "Pine, Spruce, Cedar, Redwood"},
                },
                "verdict": "Tropical rainforest evergreens stay broadleaf year-round, while temperate deciduous trees drop leaves to survive freezing winters.",
            },
            related=["Angiosperms", "Gymnosperms", "Tropical vs Temperate Trees"],
        ),
        _dim(
            "ecology_relationships",
            "Ecology & Environmental Relationships",
            "Interactions with soil, water, sunlight, fungi, animals, and climate",
            "Captures the networked ecosystem around every tree.",
            priority="ESSENTIAL",
            layer="broader_context",
            viz="knowledge_graph",
            deps=["biological_processes"],
            l1="Trees anchor terrestrial ecosystems by connecting **soil microbes/fungi**, **water cycles**, **atmospheric carbon**, and **animal habitats**.",
            l2="Underground **mycorrhizal fungal networks** trade mineral phosphorus and nitrogen from soil for photosynthetic sugars from roots, while canopies moderate local temperature and rainfall infiltration.",
            related=["Soil", "Water", "Sunlight", "Mycorrhizal Fungi", "Climate", "Wildlife"],
        ),
        _dim(
            "benefits_uses",
            "Benefits & Human Applications",
            "Oxygen, carbon storage, habitat, timber, food, medicine, and construction",
            "Explains ecological value and practical human uses.",
            priority="RELEVANT",
            layer="practical",
            viz="information",
            deps=["ecology_relationships"],
            l1="Ecologically, trees produce **oxygen**, sequester **carbon**, prevent **soil erosion**, and cool cities. Practically, humans rely on trees for **timber/construction**, **fruits/nuts**, **paper**, and **medicines** (e.g., aspirin precursor from willow bark).",
            examples=[
                "Ecosystem services: Urban heat-island cooling, watershed filtration, biodiversity shelter",
                "Materials & food: Timber framing, cellulose fiber, apples/citrus/cocoa/spices",
                "Medicine: Salicin (willow), taxol (Pacific yew), quinine (cinchona)",
            ],
            related=["Carbon Sequestration", "Forestry", "Agroforestry"],
        ),
        _dim(
            "challenges_limitations",
            "Challenges & Limitations",
            "Deforestation, climate stress, pests, and slow regeneration",
            "Highlights environmental vulnerabilities and constraints.",
            priority="RELEVANT",
            layer="practical",
            viz="information",
            deps=["ecology_relationships"],
            l1="Trees face **deforestation**, **drought/heat stress**, **invasive pests & fungal blights**, and **wildfires**—and because mature forests take decades to centuries to grow, lost old-growth ecosystems cannot be rapidly replaced.",
            key_points=[
                "Slow maturity: Decades required for full canopy and carbon capacity",
                "Monoculture plantations lack the resilience and biodiversity of natural forests",
                "Urban compaction & drought stress damage shallow feeder roots",
            ],
            related=["Deforestation", "Reforestation", "Urban Forestry"],
        ),
        _dim(
            "evolution_history",
            "Evolution & History",
            "From Devonian origins to human civilization",
            "Places trees in deep evolutionary and cultural time.",
            priority="OPTIONAL",
            layer="broader_context",
            viz="timeline",
            deps=["definition"],
            l1="Tree-like plants first evolved ~385 million years ago in the Devonian, transforming Earth's atmosphere and soils before flowering broadleaf trees diversified alongside pollinators.",
            info_content={
                "orientation": "horizontal",
                "events": [
                    {"id": "ev-1", "date": "~385 MYA", "title": "First Woody Trees (Archaeopteris)", "summary": "Woody trunks and deep roots formed Earth's first forests in the Devonian.", "category": "Evolution"},
                    {"id": "ev-2", "date": "~300 MYA", "title": "Carboniferous Coal Forests", "summary": "Vast swamp forests buried carbon, shaping fossil coal beds.", "category": "Geology"},
                    {"id": "ev-3", "date": "~200 MYA", "title": "Gymnosperm / Conifer Dominance", "summary": "Pines, cycads, and ginkgos thrived across Mesozoic continents.", "category": "Evolution"},
                    {"id": "ev-4", "date": "~125 MYA", "title": "Rise of Angiosperms", "summary": "Flowering broadleaf trees co-evolved with insect and bird pollinators.", "category": "Evolution"},
                    {"id": "ev-5", "date": "Present", "title": "Human Forestry & Conservation", "summary": "Balancing timber agriculture, urban canopies, and climate restoration.", "category": "Human Era"},
                ],
            },
            related=["Paleobotany", "Carboniferous Period"],
        ),
        _dim(
            "practical_understanding",
            "How a Tree Survives Day to Day",
            "Real-world seasonal and resource-balancing behavior",
            "Synthesizes structure and biology into everyday observation.",
            priority="RELEVANT",
            layer="practical",
            viz="information",
            deps=["biological_processes", "growth_reproduction"],
            l1="On a hot afternoon, a mature oak can transpire hundreds of liters of water to cool its leaves while pulling dissolved minerals upward; in autumn, it reabsorbs chlorophyll nutrients before sealing leaf stems and entering winter dormancy.",
            related=["Dormancy", "Cohesion-Tension Theory"],
        ),
        _dim(
            "further_learning",
            "Further Exploration",
            "Dendrochronology, mycorrhizal networks, and forest biomes",
            "Opens deeper biological and ecological inquiry.",
            priority="OPTIONAL",
            layer="continuation",
            viz="information",
            key_points=[
                "How do scientists reconstruct past droughts from tree rings (dendrochronology)?",
                "How do underground mycorrhizal fungi transfer nutrients between neighboring trees?",
                "Why do tropical rainforests, boreal taigas, and savannas host completely different trees?",
            ],
            related=["Dendrochronology", "Mycorrhizal Networks", "Forest Biomes"],
        ),
    ]


def _operating_system_dimensions() -> list[KnowledgeDimension]:
    return [
        _dim(
            "definition",
            "Purpose & Definition",
            "What an operating system is and why computers need one",
            "Establishes the OS as hardware-software mediator.",
            priority="ESSENTIAL",
            layer="overview",
            viz="information",
            l1="An **operating system (OS)** is system software that manages computer hardware resources (CPU, RAM, storage, I/O) and provides common services, isolation, and execution abstractions for applications and users.",
            l2="Without an OS, every application would need custom hardware drivers, manual memory mapping, and direct interrupt handling—and multiple programs could not safely share one machine.",
            key_points=[
                "Resource Manager: Allocates CPU time, memory, disk, and network fairly",
                "Abstraction Layer: Exposes uniform APIs (files, sockets, processes) over diverse hardware",
                "Isolation & Protection: Prevents one faulty app from crashing or reading another's memory",
            ],
            related=["Kernel", "System Calls", "Computer Architecture"],
        ),
        _dim(
            "architecture",
            "OS Architecture & Privilege Rings",
            "User space, system calls, kernel space, and hardware",
            "Shows layered separation of privilege.",
            priority="ESSENTIAL",
            layer="fundamental",
            viz="architecture_map",
            deps=["definition"],
            l1="Modern OSes divide memory and CPU execution into **User Space** (unprivileged apps & shell) and **Kernel Space** (privileged hardware & resource control), bridged by **System Calls**.",
            info_content={
                "layout": "breadthfirst",
                "nodes": [
                    {"id": "apps", "label": "Applications & Shell", "layer": "user_space", "description": "Unprivileged Ring 3 user processes"},
                    {"id": "libc", "label": "System Libraries (libc / Win32)", "layer": "user_space", "description": "User-mode API wrappers invoking syscalls"},
                    {"id": "syscall", "label": "System Call Interface", "layer": "boundary", "description": "Controlled trap/syscall gate into kernel mode"},
                    {"id": "kernel", "label": "OS Kernel", "layer": "kernel_space", "description": "Scheduler, VMM, VFS, IPC, Security"},
                    {"id": "drivers", "label": "Device Drivers", "layer": "kernel_space", "description": "Hardware-specific I/O control modules"},
                    {"id": "hw", "label": "Hardware (CPU, RAM, NVMe, NIC)", "layer": "hardware", "description": "Physical compute, memory, and peripherals"},
                ],
                "edges": [
                    {"source": "apps", "target": "libc", "protocol": "API"},
                    {"source": "libc", "target": "syscall", "protocol": "trap/syscall"},
                    {"source": "syscall", "target": "kernel", "protocol": "Ring 0"},
                    {"source": "kernel", "target": "drivers", "protocol": "driver ABI"},
                    {"source": "drivers", "target": "hw", "protocol": "MMIO/DMA/IRQ"},
                ],
            },
            related=["User Space", "Kernel Space", "System Calls"],
        ),
        _dim(
            "kernel",
            "Kernel Architectures",
            "Monolithic, microkernel, and hybrid kernel designs",
            "Explains the core engine inside the OS.",
            priority="ESSENTIAL",
            layer="fundamental",
            viz="information",
            deps=["architecture"],
            l1="The **kernel** is the always-resident core of the OS running in privileged CPU mode. Main designs are **Monolithic** (Linux), **Microkernel** (seL4, QNX), and **Hybrid** (Windows NT, macOS XNU).",
            key_points=[
                "Monolithic: Drivers, VFS, and networking run in kernel space for high throughput",
                "Microkernel: Only IPC, minimal scheduling, and address spaces in kernel; drivers in user space",
                "Hybrid: Combines monolithic speed with modular/microkernel abstractions",
            ],
            related=["Monolithic Kernel", "Microkernel", "Interrupts"],
        ),
        _dim(
            "process_management",
            "Process & Thread Management",
            "Process lifecycle, PCB, context switching, and threads",
            "Explains how concurrent programs execute.",
            priority="ESSENTIAL",
            layer="functional",
            viz="workflow_simulator",
            deps=["kernel"],
            l1="A **process** is an isolated running program with its own virtual address space; **threads** share that address space for parallel work. The OS tracks each via a **Process Control Block (PCB)** and performs rapid **context switches**.",
            info_content={
                "workflow_name": "Process State Lifecycle",
                "states": [
                    {"id": "new", "label": "New", "kind": "start", "status": "completed", "description": "Process created, PCB allocated"},
                    {"id": "ready", "label": "Ready", "kind": "task", "status": "completed", "description": "Waiting in run queue for CPU core"},
                    {"id": "running", "label": "Running", "kind": "task", "status": "active", "description": "Instructions executing on CPU"},
                    {"id": "waiting", "label": "Blocked / Waiting", "kind": "decision", "status": "pending", "description": "Sleeping for disk/network I/O or mutex"},
                    {"id": "terminated", "label": "Terminated", "kind": "end", "status": "pending", "description": "Exited; OS reclaims memory & descriptors"},
                ],
                "transitions": [
                    {"from_state": "new", "to_state": "ready", "label": "admitted"},
                    {"from_state": "ready", "to_state": "running", "label": "scheduler dispatch"},
                    {"from_state": "running", "to_state": "ready", "label": "preempt / time slice"},
                    {"from_state": "running", "to_state": "waiting", "label": "I/O wait"},
                    {"from_state": "waiting", "to_state": "ready", "label": "I/O complete"},
                    {"from_state": "running", "to_state": "terminated", "label": "exit"},
                ],
                "initial_state": "new",
                "active_state": "running",
            },
            related=["Thread", "Context Switch", "Concurrency", "Deadlock"],
        ),
        _dim(
            "scheduling",
            "CPU Scheduling",
            "FCFS, SJF, Round Robin, Priority, and CFS",
            "Shows how the OS decides which thread runs next.",
            priority="RELEVANT",
            layer="functional",
            viz="information",
            deps=["process_management"],
            l1="CPU schedulers balance **throughput**, **low response latency**, and **fairness** across competing runnable threads.",
            key_points=[
                "Round Robin: Fixed time quantum; fair for interactive timesharing",
                "Priority / Multilevel Feedback Queue: Boosts interactive/I/O-bound tasks",
                "Linux CFS / EEVDF: Tracks virtual runtime to allocate fair CPU shares",
                "Real-Time (EDF / Rate-Monotonic): Guarantees strict hard deadlines",
            ],
            related=["Preemption", "Starvation", "Time Quantum"],
        ),
        _dim(
            "memory_management",
            "Memory Management & Virtual Memory",
            "Paging, page tables, TLB, and virtual-to-physical translation",
            "Explains memory isolation and overcommitment.",
            priority="ESSENTIAL",
            layer="functional",
            viz="information",
            deps=["process_management"],
            l1="Using hardware MMU + **paging**, the OS gives every process a private contiguous **virtual address space** mapped in fixed-size pages (typically 4 KB) onto physical RAM frames or swap storage.",
            key_points=[
                "MMU & TLB: Hardware translates virtual pages to physical frames at nanosecond speed",
                "Page Fault: Triggers OS to load demand-paged data from disk or allocate zeroed RAM",
                "Isolation: One process cannot directly address another process's physical pages",
            ],
            related=["Virtual Memory", "Paging", "TLB", "Swap"],
        ),
        _dim(
            "file_systems",
            "File Systems & Storage",
            "VFS, directories, inodes, journaling, and permissions",
            "Explains persistent data organization.",
            priority="RELEVANT",
            layer="fundamental",
            viz="information",
            deps=["kernel"],
            l1="A **file system** organizes raw disk blocks into hierarchical files and directories, storing metadata (size, timestamps, permissions, block pointers) in structures like **inodes** or Master File Table entries.",
            key_points=[
                "Virtual File System (VFS): Unified open/read/write interface across ext4, NTFS, APFS, FAT32",
                "Journaling / Copy-on-Write: Prevents metadata corruption after power loss",
                "Page Cache: Buffers hot disk blocks in spare RAM for fast reads",
            ],
            related=["Inode", "Journaling", "NVMe"],
        ),
        _dim(
            "types",
            "Types & Examples of Operating Systems",
            "Desktop/Server, Mobile, Real-Time (RTOS), Distributed, and Embedded",
            "Maps OS categories to real platforms.",
            priority="RELEVANT",
            layer="practical",
            viz="comparison",
            deps=["definition"],
            l1="OSes vary by workload: **General-Purpose** (Linux, Windows, macOS), **Mobile** (Android, iOS), **Real-Time/RTOS** (FreeRTOS, Zephyr), and **Distributed/Cloud** orchestrators.",
            info_content={
                "entities": [
                    {"id": "linux", "name": "Linux", "badge": "Monolithic / Open"},
                    {"id": "windows", "name": "Windows (NT)", "badge": "Hybrid Kernel"},
                    {"id": "macos", "name": "macOS (XNU)", "badge": "Hybrid / POSIX"},
                    {"id": "rtos", "name": "FreeRTOS / Zephyr", "badge": "Real-Time"},
                ],
                "criteria": [
                    {"key": "kernel", "label": "Kernel Model"},
                    {"key": "primary_use", "label": "Primary Domain"},
                    {"key": "scheduling", "label": "Scheduling Focus"},
                ],
                "values": {
                    "linux": {"kernel": "Monolithic (modular)", "primary_use": "Servers, Cloud, Android, Desktop", "scheduling": "Fair throughput & low latency"},
                    "windows": {"kernel": "Hybrid NT", "primary_use": "Desktop, Enterprise, Gaming", "scheduling": "Interactive priority threads"},
                    "macos": {"kernel": "XNU Hybrid (Mach+BSD)", "primary_use": "Apple Desktop / Mobile", "scheduling": "QoS-aware interactive"},
                    "rtos": {"kernel": "Minimal Real-Time", "primary_use": "Microcontrollers, Robotics, Avionics", "scheduling": "Deterministic hard deadlines"},
                },
                "verdict": "General-purpose OSes optimize fairness and throughput; RTOSes guarantee deterministic worst-case response times.",
            },
            related=["Linux", "Windows", "macOS", "RTOS"],
        ),
        _dim(
            "security",
            "Security, Isolation & Advantages/Limitations",
            "Access control, sandboxing, overhead, and complexity trade-offs",
            "Covers OS protection boundaries and practical trade-offs.",
            priority="RELEVANT",
            layer="practical",
            viz="information",
            deps=["architecture", "memory_management"],
            l1="OS security enforces **user/group permissions**, **privilege separation**, **ASLR**, and **namespaces/containers**—while introducing context-switch and abstraction overhead compared to bare-metal firmware.",
            key_points=[
                "Advantage: Safe multitasking, hardware portability, standardized security boundaries",
                "Limitation: Memory/CPU overhead and kernel bugs affect entire host stability",
            ],
            related=["Containers", "Virtualization", "Privilege Escalation"],
        ),
        _dim(
            "related_concepts",
            "Broader Context & Further Learning",
            "Hypervisors, containers, IPC, and deadlocks",
            "Connects OS fundamentals to modern systems engineering.",
            priority="OPTIONAL",
            layer="continuation",
            viz="knowledge_graph",
            deps=["process_management", "memory_management"],
            related=["Virtualization", "Containers", "Deadlocks", "IPC", "Device Drivers"],
        ),
    ]


def _transformer_dimensions() -> list[KnowledgeDimension]:
    return [
        _dim(
            "definition",
            "Foundations & Definition",
            "What a Transformer model is and why it replaced RNNs",
            "Introduces parallel attention-based sequence modeling.",
            priority="ESSENTIAL",
            layer="overview",
            viz="information",
            l1="A **Transformer** is a deep learning architecture introduced in *Attention Is All You Need* (Vaswani et al., 2017) that models sequence relationships directly via **self-attention** rather than sequential recurrence (RNN/LSTM).",
            l2="By computing pairwise interactions across all tokens simultaneously during training, Transformers unlock massive GPU parallelism and capture long-range dependencies without vanishing recurrent gradients.",
            key_points=[
                "Core breakthrough: Parallel self-attention over entire context window",
                "Foundation of modern LLMs (GPT, Gemini, Claude, LLaMA) & Vision Transformers",
                "Replaces step-by-step recurrence with matrix multiplications",
            ],
            related=["Self-Attention", "LLM", "RNN", "Seq2Seq"],
        ),
        _dim(
            "tokenization_embeddings",
            "Tokenization & Embeddings",
            "Converting raw text into dense vector representations",
            "Explains how text enters the neural network.",
            priority="ESSENTIAL",
            layer="functional",
            viz="information",
            deps=["definition"],
            l1="Input text is split into subword **tokens** (e.g., BPE, WordPiece, SentencePiece) and mapped via an embedding lookup matrix into dense $d_{\\text{model}}$-dimensional vectors.",
            l2="Subword tokenization balances vocabulary compactness (~32k–256k tokens) with zero out-of-vocabulary failures, representing rare words as familiar morpheme/byte pieces.",
            related=["BPE", "Embedding Space", "Vocabulary"],
        ),
        _dim(
            "positional_encoding",
            "Positional Information",
            "Sinusoidal, learned, and Rotary (RoPE) position encodings",
            "Explains how order is preserved without recurrence.",
            priority="RELEVANT",
            layer="functional",
            viz="information",
            deps=["tokenization_embeddings"],
            l1="Because self-attention is permutation-equivariant, Transformers inject token order via **positional encodings** (sinusoidal waves, learned embeddings, or **RoPE** relative rotations inside attention).",
            equations=["PE(pos, 2i) = sin(pos / 10000^(2i / d_model))"],
            related=["RoPE", "ALiBi", "Context Window"],
        ),
        _dim(
            "architecture",
            "Transformer Architecture",
            "Encoder-decoder blocks, residual streams, LayerNorm, and FFN",
            "Visualizes how layers stack together.",
            priority="ESSENTIAL",
            layer="fundamental",
            viz="diagram",
            deps=["tokenization_embeddings", "positional_encoding"],
            l1="Each Transformer block combines **Multi-Head Self-Attention** (token mixing) and a **Position-wise Feed-Forward Network** (channel mixing), wrapped in **Residual Connections** and **LayerNorm/RMSNorm**.",
            info_content={
                "diagram_type": "flowchart",
                "mermaid_code": (
                    "flowchart BT\n"
                    "  In[Input Text] --> Tok[Tokenization + Embeddings]\n"
                    "  Tok --> Pos[+ Positional Encoding / RoPE]\n"
                    "  Pos --> Norm1[LayerNorm / RMSNorm]\n"
                    "  Norm1 --> MHA[Multi-Head Self-Attention]\n"
                    "  MHA -->|Residual Add| Norm2[LayerNorm / RMSNorm]\n"
                    "  Norm2 --> FFN[Feed-Forward MLP / SwiGLU]\n"
                    "  FFN -->|Residual Add x N Layers| Head[LM Head + Softmax Probabilities]"
                ),
                "caption": "Modern Pre-Norm Transformer Block & Output Projection",
            },
            related=["Residual Connection", "LayerNorm", "SwiGLU"],
        ),
        _dim(
            "attention_self_attention",
            "Attention & Self-Attention Mechanism",
            "Query, Key, Value projections and Multi-Head Attention",
            "Clarifies the mathematical core of the Transformer.",
            priority="ESSENTIAL",
            layer="functional",
            viz="information",
            deps=["architecture"],
            l1="For every token, learned projections produce **Query ($Q$)**, **Key ($K$)**, and **Value ($V$)** vectors. Attention weights $\\text{softmax}(QK^T / \\sqrt{d_k})$ measure relevance between tokens and blend their $V$ vectors.",
            l2="**Multi-Head Attention** runs several attention heads in parallel across smaller subspaces so different heads can track syntax, coreference, long-range definitions, or spatial patterns simultaneously.",
            l3="Decoder-only LLMs apply a **causal triangular mask** setting future-token logits to $-\\infty$ so token $t$ attends only to positions $\\le t$.",
            equations=["Attention(Q, K, V) = softmax((Q * K^T) / sqrt(d_k)) * V"],
            key_points=[
                "Query asks what information a token needs; Key advertises what each token offers",
                "Scaling by 1/sqrt(d_k) prevents softmax saturation in high dimensions",
                "Causal masking enables autoregressive next-token prediction",
            ],
            related=["Query Key Value", "Multi-Head Attention", "Causal Mask"],
        ),
        _dim(
            "training_inference",
            "Training & Autoregressive Inference",
            "Pre-training objectives, teacher forcing, and KV caching",
            "Explains how Transformers learn and generate tokens.",
            priority="RELEVANT",
            layer="functional",
            viz="information",
            deps=["attention_self_attention"],
            l1="**Training** evaluates all target positions in parallel using cross-entropy loss (causal LM or masked LM). **Inference** generates one token at a time, caching past Key/Value tensors (**KV Cache**) to avoid recomputing earlier tokens.",
            key_points=[
                "Pre-training: Self-supervised next-token prediction on massive corpora",
                "Post-training: Supervised fine-tuning (SFT) & RLHF/preference alignment",
                "KV Cache: Cuts per-step decode cost from O(N^2) to O(N) per generated token",
            ],
            related=["KV Cache", "Teacher Forcing", "Fine-Tuning"],
        ),
        _dim(
            "applications",
            "Applications & Practical Uses",
            "LLMs, translation, vision, audio, code, and biology",
            "Shows breadth beyond text generation.",
            priority="RELEVANT",
            layer="practical",
            viz="information",
            deps=["training_inference"],
            examples=[
                "Natural Language & Coding: Chat assistants, summarization, code synthesis",
                "Multimodal & Vision: ViT, CLIP, image/video understanding",
                "Science: AlphaFold protein structure prediction & molecular modeling",
            ],
            l1="Transformers power **Large Language Models**, **machine translation**, **code assistants**, **Vision Transformers (ViT)**, **speech recognition**, and **protein structure prediction**.",
            related=["Vision Transformer", "Multimodal AI"],
        ),
        _dim(
            "limitations",
            "Limitations & Trade-Offs",
            "Quadratic attention cost, hallucinations, and compute footprint",
            "Highlights scaling bottlenecks and reliability boundaries.",
            priority="RELEVANT",
            layer="practical",
            viz="information",
            deps=["attention_self_attention"],
            l1="Standard dense attention scales **$O(N^2)$** in sequence length $N$ for compute and memory, models can **hallucinate** plausible-sounding falsehoods, and training large models requires massive GPU clusters.",
            key_points=[
                "Quadratic O(N^2) context scaling -> mitigated via FlashAttention, GQA, sparse/linear attention",
                "KV-cache memory bandwidth bottleneck during long-context inference",
                "No inherent ground-truth verification without retrieval/tool grounding",
            ],
            related=["FlashAttention", "Hallucination", "Context Window"],
        ),
        _dim(
            "related_architectures",
            "Related & Derivative Architectures",
            "Encoder-only (BERT), Decoder-only (GPT), Encoder-Decoder (T5), MoE",
            "Compares major Transformer variants and successors.",
            priority="RELEVANT",
            layer="broader_context",
            viz="comparison",
            deps=["architecture"],
            l1="Three main Transformer families exist: **Encoder-Only** (bidirectional understanding), **Decoder-Only** (autoregressive generation), and **Encoder-Decoder** (seq2seq translation/summarization), alongside **Mixture-of-Experts (MoE)** sparse scaling.",
            info_content={
                "entities": [
                    {"id": "enc", "name": "Encoder-Only (BERT)", "badge": "Bidirectional"},
                    {"id": "dec", "name": "Decoder-Only (GPT/LLaMA)", "badge": "Causal LLM"},
                    {"id": "encdec", "name": "Encoder-Decoder (T5)", "badge": "Seq2Seq"},
                ],
                "criteria": [
                    {"key": "mask", "label": "Attention Mask"},
                    {"key": "strength", "label": "Primary Strength"},
                    {"key": "examples", "label": "Representative Models"},
                ],
                "values": {
                    "enc": {"mask": "Bidirectional (full)", "strength": "Classification, embeddings, NER", "examples": "BERT, RoBERTa"},
                    "dec": {"mask": "Causal (left-to-right)", "strength": "Open-ended reasoning & generation", "examples": "GPT, Gemini, Claude, LLaMA"},
                    "encdec": {"mask": "Full Enc + Causal Dec", "strength": "Translation & structured seq2seq", "examples": "T5, BART, Original Transformer"},
                },
                "verdict": "Decoder-only architectures dominate general-purpose generative AI due to unified scaling and prompt flexibility.",
            },
            related=["BERT", "GPT", "T5", "Mixture of Experts", "Mamba / SSM"],
        ),
    ]


_CURATED_SUBJECTS: dict[str, Any] = {
    "dc motor": _dc_motor_dimensions,
    "dc motors": _dc_motor_dimensions,
    "direct current motor": _dc_motor_dimensions,
    "tree": _tree_dimensions,
    "trees": _tree_dimensions,
    "operating system": _operating_system_dimensions,
    "operating systems": _operating_system_dimensions,
    "os": _operating_system_dimensions,
    "transformer": _transformer_dimensions,
    "transformer model": _transformer_dimensions,
    "transformers": _transformer_dimensions,
}


class KnowledgeCoveragePlanner:
    """Selects and adapts knowledge dimensions to the subject and domain without forcing irrelevant slots."""

    # Domain blueprints select only dimensions relevant to that domain
    _DOMAIN_BLUEPRINTS: dict[KnowledgeDomain, list[dict[str, Any]]] = {
        "Engineering": [
            {"id": "definition", "title": "Definition & Purpose", "layer": "overview", "priority": "ESSENTIAL", "viz": "information"},
            {"id": "principle", "title": "Core Physical Principle", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "information", "deps": ["definition"]},
            {"id": "construction", "title": "Construction & Architecture", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "diagram", "deps": ["principle"]},
            {"id": "components", "title": "Major Components", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "information", "deps": ["construction"]},
            {"id": "working_principle", "title": "Step-by-Step Working", "layer": "functional", "priority": "ESSENTIAL", "viz": "workflow_simulator", "deps": ["components"]},
            {"id": "types", "title": "Types & Classification", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "information", "deps": ["working_principle"]},
            {"id": "equations", "title": "Governing Equations & Characteristics", "layer": "functional", "priority": "RELEVANT", "viz": "information", "deps": ["principle"]},
            {"id": "applications", "title": "Real-World Applications", "layer": "practical", "priority": "ESSENTIAL", "viz": "information", "deps": ["types"]},
            {"id": "advantages_limitations", "title": "Advantages & Limitations", "layer": "practical", "priority": "RELEVANT", "viz": "information", "deps": ["working_principle"]},
            {"id": "further_learning", "title": "Further Exploration", "layer": "continuation", "priority": "OPTIONAL", "viz": "information", "deps": ["applications"]},
        ],
        "Biology": [
            {"id": "definition", "title": "Definition & Identity", "layer": "overview", "priority": "ESSENTIAL", "viz": "information"},
            {"id": "structure", "title": "Structure & Anatomy", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "diagram", "deps": ["definition"]},
            {"id": "biological_processes", "title": "Biological Processes", "layer": "functional", "priority": "ESSENTIAL", "viz": "information", "deps": ["structure"]},
            {"id": "growth_reproduction", "title": "Growth & Reproduction", "layer": "functional", "priority": "ESSENTIAL", "viz": "information", "deps": ["biological_processes"]},
            {"id": "types", "title": "Classification & Types", "layer": "fundamental", "priority": "RELEVANT", "viz": "information", "deps": ["definition"]},
            {"id": "ecology_relationships", "title": "Ecology & Relationships", "layer": "broader_context", "priority": "ESSENTIAL", "viz": "knowledge_graph", "deps": ["biological_processes"]},
            {"id": "benefits_uses", "title": "Importance & Uses", "layer": "practical", "priority": "RELEVANT", "viz": "information", "deps": ["ecology_relationships"]},
            {"id": "further_learning", "title": "Further Exploration", "layer": "continuation", "priority": "OPTIONAL", "viz": "information"},
        ],
        "Computer Science": [
            {"id": "definition", "title": "Purpose & Foundations", "layer": "overview", "priority": "ESSENTIAL", "viz": "information"},
            {"id": "architecture", "title": "Internal Architecture", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "architecture_map", "deps": ["definition"]},
            {"id": "mechanisms", "title": "Core Mechanisms & Execution", "layer": "functional", "priority": "ESSENTIAL", "viz": "diagram", "deps": ["architecture"]},
            {"id": "types", "title": "Variants & Models", "layer": "fundamental", "priority": "RELEVANT", "viz": "information", "deps": ["definition"]},
            {"id": "applications", "title": "Real-World Examples & Uses", "layer": "practical", "priority": "RELEVANT", "viz": "information", "deps": ["mechanisms"]},
            {"id": "advantages_limitations", "title": "Trade-Offs, Security & Limits", "layer": "practical", "priority": "RELEVANT", "viz": "information", "deps": ["mechanisms"]},
            {"id": "related_concepts", "title": "Related Concepts", "layer": "broader_context", "priority": "OPTIONAL", "viz": "knowledge_graph"},
        ],
        "Artificial Intelligence": [
            {"id": "definition", "title": "Foundations & Intuition", "layer": "overview", "priority": "ESSENTIAL", "viz": "information"},
            {"id": "architecture", "title": "Model Architecture", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "diagram", "deps": ["definition"]},
            {"id": "mathematics", "title": "Mathematical Formulation", "layer": "functional", "priority": "ESSENTIAL", "viz": "information", "deps": ["definition"]},
            {"id": "training_inference", "title": "Training & Inference", "layer": "functional", "priority": "ESSENTIAL", "viz": "information", "deps": ["architecture", "mathematics"]},
            {"id": "applications", "title": "Use Cases & Applications", "layer": "practical", "priority": "RELEVANT", "viz": "information", "deps": ["training_inference"]},
            {"id": "limitations", "title": "Assumptions & Limitations", "layer": "practical", "priority": "RELEVANT", "viz": "information", "deps": ["training_inference"]},
            {"id": "related_architectures", "title": "Related Architectures", "layer": "broader_context", "priority": "RELEVANT", "viz": "knowledge_graph"},
        ],
        "Software Development": [
            {"id": "definition", "title": "Overview & Purpose", "layer": "overview", "priority": "ESSENTIAL", "viz": "information"},
            {"id": "execution_model", "title": "Syntax, Runtime & Execution Model", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "diagram", "deps": ["definition"]},
            {"id": "ecosystem", "title": "Core Libraries & Ecosystem", "layer": "functional", "priority": "RELEVANT", "viz": "information", "deps": ["definition"]},
            {"id": "practical_example", "title": "Practical Code Example", "layer": "practical", "priority": "ESSENTIAL", "viz": "code", "deps": ["execution_model"]},
            {"id": "advantages_limitations", "title": "Strengths & Trade-Offs", "layer": "practical", "priority": "RELEVANT", "viz": "information", "deps": ["execution_model"]},
            {"id": "further_learning", "title": "Broader Context & Next Steps", "layer": "continuation", "priority": "OPTIONAL", "viz": "knowledge_graph"},
        ],
        "History": [
            {"id": "definition", "title": "Historical Overview", "layer": "overview", "priority": "ESSENTIAL", "viz": "information"},
            {"id": "chronology", "title": "Chronology & Key Events", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "timeline", "deps": ["definition"]},
            {"id": "causes", "title": "Root Causes & Context", "layer": "functional", "priority": "ESSENTIAL", "viz": "information", "deps": ["definition"]},
            {"id": "participants", "title": "Key Participants & Powers", "layer": "fundamental", "priority": "RELEVANT", "viz": "knowledge_graph", "deps": ["definition"]},
            {"id": "consequences", "title": "Consequences & Legacy", "layer": "practical", "priority": "ESSENTIAL", "viz": "information", "deps": ["chronology", "causes"]},
            {"id": "evidence", "title": "Historical Evidence & Sources", "layer": "broader_context", "priority": "RELEVANT", "viz": "research"},
        ],
        "Physics": [
            {"id": "definition", "title": "Definition & Physical Meaning", "layer": "overview", "priority": "ESSENTIAL", "viz": "information"},
            {"id": "principles", "title": "Fundamental Laws & Principles", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "information", "deps": ["definition"]},
            {"id": "mechanism", "title": "Physical Mechanism", "layer": "functional", "priority": "ESSENTIAL", "viz": "diagram", "deps": ["principles"]},
            {"id": "equations", "title": "Mathematical Equations & Units", "layer": "functional", "priority": "ESSENTIAL", "viz": "information", "deps": ["principles"]},
            {"id": "applications", "title": "Real-World Applications", "layer": "practical", "priority": "RELEVANT", "viz": "information", "deps": ["mechanism"]},
            {"id": "further_learning", "title": "Related Phenomena", "layer": "continuation", "priority": "OPTIONAL", "viz": "knowledge_graph"},
        ],
    }

    def plan_dimensions(
        self,
        *,
        subject: str,
        domain: KnowledgeDomain,
        secondary_domains: list[KnowledgeDomain] | None = None,
        overrides: list[dict[str, Any]] | None = None,
    ) -> list[KnowledgeDimension]:
        key = subject.lower().strip()
        if key in _CURATED_SUBJECTS:
            dims = _CURATED_SUBJECTS[key]()
        else:
            dims = self._build_domain_template_dimensions(subject, domain, secondary_domains or [])

        if overrides:
            dims = self._merge_overrides(dims, overrides)

        for d in dims:
            d.enforce_verification_integrity()
        return dims

    def _build_domain_template_dimensions(
        self,
        subject: str,
        domain: KnowledgeDomain,
        secondary_domains: list[KnowledgeDomain],
    ) -> list[KnowledgeDimension]:
        blueprint = self._DOMAIN_BLUEPRINTS.get(domain)
        if blueprint is None:
            for sec in secondary_domains:
                if sec in self._DOMAIN_BLUEPRINTS:
                    blueprint = self._DOMAIN_BLUEPRINTS[sec]
                    break
        if blueprint is None:
            blueprint = [
                {"id": "definition", "title": "Definition & Identity", "layer": "overview", "priority": "ESSENTIAL", "viz": "information"},
                {"id": "structure", "title": "Structure & Components", "layer": "fundamental", "priority": "ESSENTIAL", "viz": "diagram", "deps": ["definition"]},
                {"id": "working_principle", "title": "How It Works", "layer": "functional", "priority": "ESSENTIAL", "viz": "information", "deps": ["structure"]},
                {"id": "types", "title": "Types & Classification", "layer": "fundamental", "priority": "RELEVANT", "viz": "information", "deps": ["definition"]},
                {"id": "applications", "title": "Applications & Real-World Uses", "layer": "practical", "priority": "RELEVANT", "viz": "information", "deps": ["working_principle"]},
                {"id": "advantages_limitations", "title": "Advantages & Limitations", "layer": "practical", "priority": "RELEVANT", "viz": "information"},
                {"id": "relationships", "title": "Relationships & Broader Context", "layer": "broader_context", "priority": "RELEVANT", "viz": "knowledge_graph"},
                {"id": "further_learning", "title": "Further Exploration", "layer": "continuation", "priority": "OPTIONAL", "viz": "information"},
            ]

        dims: list[KnowledgeDimension] = []
        subj_title = subject.strip() or "Subject"
        for spec in blueprint:
            did = spec["id"]
            viz: VizType = spec.get("viz", "information")
            info_extra: dict[str, Any] = {}
            if viz == "diagram":
                info_extra = {
                    "diagram_type": "flowchart",
                    "mermaid_code": (
                        f"flowchart LR\n"
                        f"  Core[{subj_title}] --> Part1[Primary Mechanism]\n"
                        f"  Core --> Part2[Core Structure]\n"
                        f"  Part1 --> Out[Practical Behavior]"
                    ),
                    "caption": f"{subj_title} Structural & Functional Flow",
                }
            dims.append(
                _dim(
                    did,
                    spec["title"],
                    f"{spec['title']} of {subj_title} ({domain})",
                    f"Selected for {domain} domain coverage of {subj_title}.",
                    priority=spec.get("priority", "RELEVANT"),
                    layer=spec.get("layer", "fundamental"),
                    viz=viz,
                    l1=f"Contextual dimension covering **{spec['title']}** for **{subj_title}** within {domain}.",
                    l2=f"Inspect or expand this dimension with live research/agent findings to explore {spec['title'].lower()} in detail.",
                    deps=list(spec.get("deps") or []),
                    info_content=info_extra,
                )
            )
        return dims

    @staticmethod
    def _merge_overrides(
        base_dims: list[KnowledgeDimension],
        overrides: list[dict[str, Any]],
    ) -> list[KnowledgeDimension]:
        by_id = {d.dimension_id: d for d in base_dims}
        ordered = list(base_dims)
        for raw in overrides:
            if not isinstance(raw, dict):
                continue
            did = str(raw.get("dimension_id") or raw.get("id") or "").strip()
            if not did:
                continue
            existing = by_id.get(did)
            evidence_raw = raw.get("supporting_evidence") or []
            evidence = [
                EvidenceItem.model_validate(e) for e in evidence_raw if isinstance(e, dict) and e.get("source_name")
            ]
            if existing is None:
                c_raw = raw.get("content") if isinstance(raw.get("content"), dict) else {}
                new_dim = KnowledgeDimension(
                    dimension_id=did,
                    title=str(raw.get("title") or did.replace("_", " ").title()),
                    description=str(raw.get("description") or ""),
                    relevance=str(raw.get("relevance") or "Agent-identified dimension"),
                    priority=raw.get("priority", "RELEVANT"),
                    layer=raw.get("layer", "fundamental"),
                    content=KnowledgeLevelContent(
                        level_1_overview=str(c_raw.get("level_1_overview") or raw.get("summary") or raw.get("overview") or ""),
                        level_2_detailed=str(c_raw.get("level_2_detailed") or raw.get("detailed") or ""),
                        level_3_advanced=str(c_raw.get("level_3_advanced") or raw.get("advanced") or ""),
                        key_points=[str(x) for x in (c_raw.get("key_points") or raw.get("key_points") or [])],
                        equations=[str(x) for x in (c_raw.get("equations") or raw.get("equations") or [])],
                        examples=[str(x) for x in (c_raw.get("examples") or raw.get("examples") or [])],
                    ),
                    information_content=dict(raw.get("information_content") or {}),
                    supporting_evidence=evidence,
                    related_concepts=[str(x) for x in (raw.get("related_concepts") or [])],
                    dependencies=[str(x) for x in (raw.get("dependencies") or [])],
                    suitable_visualization=raw.get("suitable_visualization", "information"),
                    completion_status=raw.get("completion_status", "completed"),
                    confidence=float(raw.get("confidence", 0.85)),
                    verification_status=raw.get("verification_status", "VERIFIED" if evidence else "PRELIMINARY"),
                )
                new_dim.enforce_verification_integrity()
                by_id[did] = new_dim
                ordered.append(new_dim)
            else:
                if raw.get("title"):
                    existing.title = str(raw["title"])
                if raw.get("description"):
                    existing.description = str(raw["description"])
                if raw.get("priority") in {"ESSENTIAL", "RELEVANT", "OPTIONAL"}:
                    existing.priority = raw["priority"]
                c_raw = raw.get("content") if isinstance(raw.get("content"), dict) else {}
                l1 = c_raw.get("level_1_overview") or raw.get("summary") or raw.get("overview")
                l2 = c_raw.get("level_2_detailed") or raw.get("detailed")
                l3 = c_raw.get("level_3_advanced") or raw.get("advanced")
                if l1:
                    existing.content.level_1_overview = str(l1)
                if l2:
                    existing.content.level_2_detailed = str(l2)
                if l3:
                    existing.content.level_3_advanced = str(l3)
                if c_raw.get("key_points") or raw.get("key_points"):
                    existing.content.key_points = [str(x) for x in (c_raw.get("key_points") or raw.get("key_points"))]
                if c_raw.get("equations") or raw.get("equations"):
                    existing.content.equations = [str(x) for x in (c_raw.get("equations") or raw.get("equations"))]
                if isinstance(raw.get("information_content"), dict) and raw["information_content"]:
                    existing.information_content = {**existing.information_content, **raw["information_content"]}
                if evidence:
                    existing.supporting_evidence.extend(evidence)
                if raw.get("verification_status"):
                    existing.verification_status = raw["verification_status"]
                existing.completion_status = raw.get("completion_status", "completed")
                existing.enforce_verification_integrity()
        return ordered


# ---------------------------------------------------------------------------
# Phase 4 — Dependency Resolution & Preference-Backed Prioritization
# ---------------------------------------------------------------------------


class KnowledgeDependencyResolver:
    """Computes safe prerequisite ordering across knowledge dimensions."""

    def resolve_order(self, dimensions: list[KnowledgeDimension]) -> list[str]:
        by_id = {d.dimension_id: d for d in dimensions}
        prio_rank = {"ESSENTIAL": 0, "RELEVANT": 1, "OPTIONAL": 2}
        in_degree: dict[str, int] = {d.dimension_id: 0 for d in dimensions}
        dependents: dict[str, list[str]] = {d.dimension_id: [] for d in dimensions}

        for d in dimensions:
            for dep in d.dependencies:
                if dep in by_id and dep != d.dimension_id:
                    in_degree[d.dimension_id] += 1
                    dependents[dep].append(d.dimension_id)

        ready = [did for did, deg in in_degree.items() if deg == 0]
        ready.sort(key=lambda did: prio_rank.get(by_id[did].priority, 1))
        order: list[str] = []

        while ready:
            cur = ready.pop(0)
            order.append(cur)
            for nxt in dependents[cur]:
                in_degree[nxt] -= 1
                if in_degree[nxt] == 0:
                    ready.append(nxt)
            ready.sort(key=lambda did: prio_rank.get(by_id[did].priority, 1))

        # Cycle fallback: append any remaining dimensions deterministically
        for d in dimensions:
            if d.dimension_id not in order:
                order.append(d.dimension_id)
        return order


class KnowledgePriorityScorer:
    """Scores and selects dimensions/HUDs using Octopus's existing InformationPreferenceEngine."""

    def __init__(self, preference_engine: Optional[InformationPreferenceEngine] = None) -> None:
        self.preference_engine = preference_engine or InformationPreferenceEngine()

    def score_and_filter(
        self,
        *,
        query: str,
        intent: IntentClassification,
        dimensions: list[KnowledgeDimension],
        preferences: Optional[InformationPreferences] = None,
        has_sources: bool = False,
    ) -> dict[str, Any]:
        prefs = preferences or InformationPreferences()
        pref_eval = self.preference_engine.evaluate(
            user_request=query,
            intent=intent,
            preferences=prefs,
            has_sources=has_sources,
            has_findings=True,
        )

        mode = prefs.presentation_mode
        if mode == "focus":
            allowed_priorities: set[KnowledgePriority] = {"ESSENTIAL"}
            max_huds = 3
        elif mode == "balanced":
            allowed_priorities = {"ESSENTIAL", "RELEVANT"}
            max_huds = 5
        else:  # developer
            allowed_priorities = {"ESSENTIAL", "RELEVANT", "OPTIONAL"}
            max_huds = 6

        selected_dims = [d for d in dimensions if d.priority in allowed_priorities]
        if not selected_dims:
            selected_dims = list(dimensions[:3])

        policy_map: dict[str, PolicyLevel] = {
            d.dimension_id: d.priority for d in dimensions
        }
        return {
            "preference_evaluation": pref_eval,
            "dimension_policies": policy_map,
            "selected_dimensions": selected_dims,
            "max_huds": max_huds,
        }


# ---------------------------------------------------------------------------
# Phase 7 — Contextual Knowledge Graph Builder
# ---------------------------------------------------------------------------


class KnowledgeRelationshipBuilder:
    """Builds a semantically clustered, 3-level hierarchical, inspectable KnowledgeGraphPayload."""

    _DIM_TO_CLUSTER: dict[str, tuple[str, str]] = {
        "definition": ("fundamentals", "Fundamentals"),
        "electromagnetic_principle": ("fundamentals", "Fundamentals"),
        "principle": ("fundamentals", "Fundamentals"),
        "principles": ("fundamentals", "Fundamentals"),
        "foundations": ("fundamentals", "Fundamentals"),
        "construction": ("structure", "Structure & Components"),
        "components": ("structure", "Structure & Components"),
        "appearance_structure": ("structure", "Structure & Components"),
        "part_functions": ("structure", "Structure & Components"),
        "architecture": ("structure", "Structure & Components"),
        "kernel": ("structure", "Structure & Components"),
        "file_systems": ("structure", "Structure & Components"),
        "structure": ("structure", "Structure & Components"),
        "working_principle": ("working", "Working Principle"),
        "biological_processes": ("working", "Working Principle"),
        "growth_reproduction": ("working", "Working Principle"),
        "process_management": ("working", "Working Principle"),
        "scheduling": ("working", "Working Principle"),
        "memory_management": ("working", "Working Principle"),
        "tokenization_embeddings": ("working", "Working Principle"),
        "positional_encoding": ("working", "Working Principle"),
        "attention_self_attention": ("working", "Working Principle"),
        "training_inference": ("working", "Working Principle"),
        "mechanism": ("working", "Working Principle"),
        "mechanisms": ("working", "Working Principle"),
        "execution_model": ("working", "Working Principle"),
        "types": ("classification", "Types & Classification"),
        "comparison": ("classification", "Types & Classification"),
        "related_architectures": ("classification", "Types & Classification"),
        "examples": ("classification", "Types & Classification"),
        "characteristics": ("equations", "Characteristics & Equations"),
        "equations": ("equations", "Characteristics & Equations"),
        "mathematics": ("equations", "Characteristics & Equations"),
        "applications": ("applications", "Applications & Examples"),
        "benefits_uses": ("applications", "Applications & Examples"),
        "practical_example": ("applications", "Applications & Examples"),
        "practical_understanding": ("applications", "Applications & Examples"),
        "ecosystem": ("applications", "Applications & Examples"),
        "advantages_limitations": ("tradeoffs", "Advantages & Limitations"),
        "challenges_limitations": ("tradeoffs", "Advantages & Limitations"),
        "limitations": ("tradeoffs", "Advantages & Limitations"),
        "security": ("tradeoffs", "Advantages & Limitations"),
        "ecology_relationships": ("broader_context", "Broader Context"),
        "evolution_history": ("broader_context", "Broader Context"),
        "related_concepts": ("broader_context", "Broader Context"),
        "further_learning": ("broader_context", "Broader Context"),
        "relationships": ("broader_context", "Broader Context"),
    }

    _LAYER_FALLBACK: dict[str, tuple[str, str]] = {
        "overview": ("fundamentals", "Fundamentals"),
        "fundamental": ("structure", "Structure & Components"),
        "functional": ("working", "Working Principle"),
        "practical": ("applications", "Applications & Examples"),
        "broader_context": ("broader_context", "Broader Context"),
        "continuation": ("broader_context", "Broader Context"),
    }

    def build_graph(
        self,
        *,
        plan_id: str,
        subject: str,
        domain: KnowledgeDomain,
        dimensions: list[KnowledgeDimension],
    ) -> dict[str, Any]:
        nodes: list[dict[str, Any]] = []
        edges: list[dict[str, Any]] = []
        seen_ids: set[str] = set()

        root_id = "subject_root"
        nodes.append(
            {
                "id": root_id,
                "label": subject,
                "group": "Root",
                "category": domain,
                "importance": 1,
                "level": 1,
                "cluster_id": "root",
                "parent_id": None,
                "expanded": True,
                "dimension_id": "definition",
                "description": f"Central subject ({domain})",
                "metadata": {
                    "plan_id": plan_id,
                    "dimension_id": "definition",
                    "cluster_id": "root",
                    "expandable": True,
                },
            }
        )
        seen_ids.add(root_id)

        # Group dimensions into semantic clusters (Level 1 primary branches)
        clusters_dims: dict[str, tuple[str, list[KnowledgeDimension]]] = {}
        for dim in dimensions:
            cid, clabel = self._DIM_TO_CLUSTER.get(
                dim.dimension_id,
                self._LAYER_FALLBACK.get(dim.layer, ("broader_context", "Broader Context")),
            )
            if cid not in clusters_dims:
                clusters_dims[cid] = (clabel, [])
            clusters_dims[cid][1].append(dim)

        dim_to_cluster_node: dict[str, str] = {}
        for cid, (clabel, cdims) in clusters_dims.items():
            cluster_node_id = f"cluster_{cid}"
            dim_titles = [d.title for d in cdims]
            nodes.append(
                {
                    "id": cluster_node_id,
                    "label": clabel,
                    "group": clabel,
                    "category": clabel,
                    "importance": 2,
                    "level": 1,
                    "cluster_id": cid,
                    "parent_id": root_id,
                    "expanded": False,
                    "dimension_id": cdims[0].dimension_id,
                    "description": f"{clabel} of {subject}: " + ", ".join(dim_titles),
                    "metadata": {
                        "plan_id": plan_id,
                        "cluster_id": cid,
                        "dimension_id": cdims[0].dimension_id,
                        "dimension_ids": [d.dimension_id for d in cdims],
                        "is_cluster": True,
                        "expandable": True,
                    },
                }
            )
            seen_ids.add(cluster_node_id)
            edges.append(
                {
                    "source": root_id,
                    "target": cluster_node_id,
                    "label": cid.replace("_", " "),
                    "relation_type": "hierarchy",
                    "directed": True,
                }
            )
            for d in cdims:
                dim_to_cluster_node[d.dimension_id] = cluster_node_id

        # Level 2: Dimension nodes under their semantic cluster
        for dim in dimensions:
            cid, clabel = self._DIM_TO_CLUSTER.get(
                dim.dimension_id,
                self._LAYER_FALLBACK.get(dim.layer, ("broader_context", "Broader Context")),
            )
            cluster_node_id = dim_to_cluster_node[dim.dimension_id]
            dim_node_id = f"dim_{dim.dimension_id}"
            if dim_node_id not in seen_ids:
                nodes.append(
                    {
                        "id": dim_node_id,
                        "label": dim.title,
                        "group": clabel,
                        "category": clabel,
                        "importance": 3 if dim.priority == "ESSENTIAL" else 4,
                        "level": 2,
                        "cluster_id": cid,
                        "parent_id": cluster_node_id,
                        "dimension_id": dim.dimension_id,
                        "description": dim.content.level_1_overview or dim.description,
                        "metadata": {
                            "plan_id": plan_id,
                            "dimension_id": dim.dimension_id,
                            "cluster_id": cid,
                            "priority": dim.priority,
                            "viz_type": dim.suitable_visualization,
                            "expandable": True,
                        },
                    }
                )
                seen_ids.add(dim_node_id)

            edges.append(
                {
                    "source": cluster_node_id,
                    "target": dim_node_id,
                    "label": "contains",
                    "relation_type": "hierarchy",
                    "directed": True,
                }
            )
            # Cross-dimension prerequisite / dependency edge (avoid redundant root edges)
            for dep in dim.dependencies[:1]:
                dep_id = f"dim_{dep}"
                if dep_id in seen_ids and dim_to_cluster_node.get(dep) != cluster_node_id:
                    edges.append(
                        {
                            "source": dep_id,
                            "target": dim_node_id,
                            "label": "enables",
                            "relation_type": "prerequisite",
                            "directed": True,
                        }
                    )

            # Level 3: Grounded child concepts under each dimension
            for idx, rel in enumerate(dim.related_concepts[:4]):
                slug = re.sub(r"[^a-z0-9]+", "_", rel.lower()).strip("_") or f"c_{idx}"
                conc_id = f"concept_{slug}"
                if conc_id not in seen_ids:
                    nodes.append(
                        {
                            "id": conc_id,
                            "label": rel,
                            "group": clabel,
                            "category": clabel,
                            "importance": 4,
                            "level": 3,
                            "cluster_id": cid,
                            "parent_id": dim_node_id,
                            "dimension_id": dim.dimension_id,
                            "description": f"Concept connected to {dim.title} of {subject}.",
                            "metadata": {
                                "plan_id": plan_id,
                                "dimension_id": dim.dimension_id,
                                "cluster_id": cid,
                                "concept": rel,
                                "expandable": True,
                            },
                        }
                    )
                    seen_ids.add(conc_id)
                edges.append(
                    {
                        "source": dim_node_id,
                        "target": conc_id,
                        "label": "includes",
                        "relation_type": "component" if cid == "structure" else "mechanism" if cid == "working" else "related",
                        "directed": True,
                    }
                )

        return {
            "nodes": nodes,
            "edges": edges,
            "layout": "auto",
            "density_mode": "auto",
            "initial_expanded_clusters": ["fundamentals"] if len(nodes) > 15 else list(clusters_dims.keys()),
        }


# ---------------------------------------------------------------------------
# Phase 5 & 6 — Briefing & Non-Redundant Spatial Multi-HUD Planner
# ---------------------------------------------------------------------------


class KnowledgeBriefingGenerator:
    """Produces a 6-layer knowledge briefing and maps dimensions across distinct HUD types."""

    def generate_briefing(
        self,
        *,
        subject: str,
        domain: KnowledgeDomain,
        dimensions: list[KnowledgeDimension],
    ) -> KnowledgeBriefingLayers:
        by_layer: dict[BriefingLayer, list[KnowledgeDimension]] = {
            "overview": [],
            "fundamental": [],
            "functional": [],
            "practical": [],
            "broader_context": [],
            "continuation": [],
        }
        for d in dimensions:
            by_layer.setdefault(d.layer, []).append(d)

        ov_dim = by_layer["overview"][0] if by_layer["overview"] else (dimensions[0] if dimensions else None)
        overview_dict = {
            "subject": subject,
            "domain": domain,
            "what_is_it": ov_dim.content.level_1_overview if ov_dim else f"Overview of {subject}",
            "why_important": ov_dim.relevance if ov_dim else "",
            "key_points": ov_dim.content.key_points if ov_dim else [],
            "understand_first": [d.title for d in by_layer["fundamental"][:3]],
        }

        def _serialize_dim(d: KnowledgeDimension) -> dict[str, Any]:
            return {
                "dimension_id": d.dimension_id,
                "title": d.title,
                "priority": d.priority,
                "level_1_overview": d.content.level_1_overview,
                "level_2_detailed": d.content.level_2_detailed,
                "level_3_advanced": d.content.level_3_advanced,
                "key_points": d.content.key_points,
                "equations": d.content.equations,
                "examples": d.content.examples,
                "verification_status": d.verification_status,
                "suitable_visualization": d.suitable_visualization,
            }

        cont_dims = by_layer["continuation"]
        next_questions: list[str] = []
        related_next: list[str] = []
        for cd in cont_dims:
            next_questions.extend(cd.content.key_points)
            related_next.extend(cd.related_concepts)
        if not related_next:
            for d in dimensions:
                related_next.extend(d.related_concepts[:2])
        dedup_related = list(dict.fromkeys(related_next))[:8]

        return KnowledgeBriefingLayers(
            layer_1_overview=overview_dict,
            layer_2_fundamental=[_serialize_dim(d) for d in by_layer["fundamental"]],
            layer_3_functional=[_serialize_dim(d) for d in by_layer["functional"]],
            layer_4_practical=[_serialize_dim(d) for d in by_layer["practical"]],
            layer_5_broader_context=[_serialize_dim(d) for d in by_layer["broader_context"]],
            layer_6_continuation={
                "next_questions": next_questions[:6] or [f"How is {subject} used in advanced systems?"],
                "related_topics": dedup_related,
                "unexplored_dimensions": [d.title for d in dimensions if d.completion_status != "completed"],
            },
        )

    @staticmethod
    def _format_sources(sources: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        seen: set[str] = set()
        for s in sources or []:
            if not isinstance(s, dict):
                continue
            url = str(s.get("url") or s.get("source_url") or "").strip()
            if not url.lower().startswith(("http://", "https://")):
                continue
            key = url.rstrip("/").lower()
            if key in seen:
                continue
            seen.add(key)
            out.append(
                {
                    "source_id": str(s.get("source_id") or s.get("id") or f"source_{len(out) + 1:03d}"),
                    "title": str(s.get("title") or s.get("source_name") or s.get("source") or url),
                    "url": url,
                    "source": str(s.get("source") or s.get("source_name") or ""),
                    "snippet": str(s.get("snippet") or s.get("excerpt") or ""),
                    "credibility": str(s.get("credibility") or "web"),
                    "verified": bool(s.get("verified", True)),
                }
            )
        return out

    def build_hud_plan(
        self,
        *,
        plan: KnowledgePlan,
        max_huds: int = 6,
        sources: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Map non-overlapping knowledge dimensions to distinct Octopus HUD types (Phase 6 & 12)."""
        panels: list[dict[str, Any]] = []
        covered_dims: set[str] = set()
        dims = plan.dimensions
        prefix = plan.plan_id
        formatted_sources = self._format_sources(sources)

        # 1. Primary Overview + Core Textual Dimensions HUD (information)
        ov = next((d for d in dims if d.dimension_id == "definition"), dims[0] if dims else None)
        text_dims = [
            d
            for d in dims
            if d.suitable_visualization == "information"
            or d.dimension_id in {"definition", "components", "types", "applications", "advantages_limitations", "equations"}
        ]
        sections: list[dict[str, Any]] = []
        dim_cards: list[dict[str, Any]] = []
        for d in text_dims:
            covered_dims.add(d.dimension_id)
            bullets = list(d.content.key_points or d.content.examples or [])
            if d.content.equations:
                bullets.extend(f"`{eq}`" for eq in d.content.equations)
            sections.append(
                {
                    "heading": d.title,
                    "body_markdown": d.content.level_1_overview,
                    "bullets": bullets,
                }
            )
            dim_cards.append(
                {
                    "dimension_id": d.dimension_id,
                    "title": d.title,
                    "priority": d.priority,
                    "layer": d.layer,
                    "suitable_visualization": d.suitable_visualization,
                    "level_1": d.content.level_1_overview,
                    "level_2": d.content.level_2_detailed,
                    "level_3": d.content.level_3_advanced,
                    "equations": d.content.equations,
                    "verification_status": d.verification_status,
                }
            )

        next_qs = list((plan.briefing.layer_6_continuation.get("next_questions") if plan.briefing else []) or [])
        panels.append(
            {
                "viz_id": f"{prefix}-overview",
                "viz_type": "information",
                "title": f"{plan.subject} // Knowledge Briefing",
                "zone": "left",
                "emphasis": "primary",
                "content": {
                    "plan_id": plan.plan_id,
                    "summary": ov.content.level_1_overview if ov else f"Comprehensive briefing on {plan.subject}.",
                    "facts": [
                        {"label": "Domain", "value": plan.domain},
                        {"label": "Dimensions", "value": str(len(dims))},
                        {"label": "Essential", "value": str(sum(1 for d in dims if d.priority == "ESSENTIAL"))},
                    ],
                    "sections": sections[:6],
                    "knowledge_dimensions": dim_cards,
                    "next_questions": next_qs[:5],
                    "tags": [plan.domain.lower().replace(" ", "-"), plan.subject.lower()],
                    "sources": formatted_sources[:5],
                },
            }
        )

        # 2. Structural / Architecture Diagram HUD (diagram or architecture_map)
        diag_dim = next(
            (d for d in dims if d.suitable_visualization in {"diagram", "architecture_map"} and d.information_content),
            None,
        )
        if diag_dim is not None and len(panels) < max_huds:
            covered_dims.add(diag_dim.dimension_id)
            panels.append(
                {
                    "viz_id": f"{prefix}-architecture",
                    "viz_type": diag_dim.suitable_visualization,
                    "title": f"{plan.subject} // {diag_dim.title}",
                    "zone": "center",
                    "emphasis": "primary",
                    "content": copy.deepcopy(diag_dim.information_content),
                }
            )

        # 3. Contextual Knowledge Graph HUD (always meaningful for relationships)
        if plan.relationship_graph and plan.relationship_graph.get("nodes") and len(panels) < max_huds:
            panels.append(
                {
                    "viz_id": f"{prefix}-graph",
                    "viz_type": "knowledge_graph",
                    "title": f"{plan.subject} // Knowledge Graph",
                    "zone": "right",
                    "emphasis": "secondary",
                    "content": copy.deepcopy(plan.relationship_graph),
                }
            )

        # 4. Specialized Quantitative / Process / Comparison / Timeline / Code HUDs (no duplicates!)
        priority_viz_order: list[VizType] = [
            "comparison",
            "chart",
            "workflow_simulator",
            "timeline",
            "code",
            "decision_matrix",
        ]
        zone_cycle = ["bottom_right", "bottom_left", "bottom", "top_right"]
        z_idx = 0
        for vtype in priority_viz_order:
            if len(panels) >= max_huds:
                break
            cand = next(
                (
                    d
                    for d in dims
                    if d.suitable_visualization == vtype
                    and d.dimension_id not in covered_dims
                    and d.information_content
                ),
                None,
            )
            if cand is not None:
                covered_dims.add(cand.dimension_id)
                panels.append(
                    {
                        "viz_id": f"{prefix}-{cand.dimension_id}",
                        "viz_type": vtype,
                        "title": f"{plan.subject} // {cand.title}",
                        "zone": zone_cycle[z_idx % len(zone_cycle)],
                        "emphasis": "secondary",
                        "content": copy.deepcopy(cand.information_content),
                    }
                )
                z_idx += 1

        # 5. Evidence & Research HUD when verified web sources are attached
        if formatted_sources and len(panels) < max_huds:
            lead_src = formatted_sources[0]
            findings = [
                {
                    "claim": d.content.level_1_overview[:220],
                    "status": "verified" if d.verification_status == "VERIFIED" else "probable",
                    "confidence": d.confidence,
                    "evidence": d.supporting_evidence[0].source_name if d.supporting_evidence else "Domain knowledge + search",
                    "source_url": (
                        d.supporting_evidence[0].source_url
                        if d.supporting_evidence and d.supporting_evidence[0].source_url
                        else lead_src["url"]
                    ),
                    "source_name": (
                        d.supporting_evidence[0].source_name
                        if d.supporting_evidence and d.supporting_evidence[0].source_name
                        else lead_src["title"]
                    ),
                }
                for d in dims[:4]
                if d.content.level_1_overview
            ]
            panels.append(
                {
                    "viz_id": f"{prefix}-research",
                    "viz_type": "research",
                    "title": f"{plan.subject} // Evidence & Sources",
                    "zone": "top_left",
                    "emphasis": "secondary",
                    "content": {
                        "query": plan.query,
                        "summary": f"Evidence and citations gathered for {plan.subject} ({plan.domain}).",
                        "findings": findings,
                        "results": formatted_sources[:5],
                        "sources": formatted_sources[:5],
                        "related_topics": list((plan.briefing.layer_6_continuation.get("related_topics") if plan.briefing else []) or [])[:5],
                    },
                }
            )

        if formatted_sources:
            for p in panels:
                if isinstance(p.get("content"), dict) and not p["content"].get("sources"):
                    p["content"]["sources"] = formatted_sources[:5]
        for p in panels:
            if isinstance(p.get("content"), dict):
                p["content"].setdefault("research_session_id", plan.session_id)

        return {
            "title": f"{plan.subject} — Spatial Knowledge Exploration",
            "plan_summary": f"Multi-HUD {plan.domain} briefing across {len(panels)} complementary perspectives.",
            "layout": "spatial",
            "research_session_id": plan.session_id,
            "sources": formatted_sources[:5],
            "interactions": {
                "disable_auto_visuals": False,
                "user_request": plan.query,
                "plan_id": plan.plan_id,
                "research_session_id": plan.session_id,
            },
            "panels": panels,
        }


# ---------------------------------------------------------------------------
# Phase 2 & 4 — Main ContextualKnowledgeEngine Orchestrator
# ---------------------------------------------------------------------------


class ContextualKnowledgeEngine:
    """Transforms simple user queries into structured, domain-aware, multi-HUD knowledge experiences."""

    def __init__(
        self,
        *,
        intent_router: Optional[IntentRouter] = None,
        preference_engine: Optional[InformationPreferenceEngine] = None,
        search_service: Any = None,
        agent_intelligence: Any = None,
    ) -> None:
        self._lock = threading.RLock()
        self.intent_router = intent_router or IntentRouter()
        self.domain_classifier = KnowledgeDomainClassifier()
        self.coverage_planner = KnowledgeCoveragePlanner()
        self.dependency_resolver = KnowledgeDependencyResolver()
        self.priority_scorer = KnowledgePriorityScorer(preference_engine)
        self.relationship_builder = KnowledgeRelationshipBuilder()
        self.briefing_generator = KnowledgeBriefingGenerator()
        self.search_service = search_service
        self.agent_intelligence = agent_intelligence

        self._plans: dict[str, KnowledgePlan] = {}
        self._active_plan_id: str = ""

    def plan_knowledge(
        self,
        query: str,
        *,
        domain: Optional[KnowledgeDomain] = None,
        session_id: str = "default",
        task_id: Optional[str] = None,
        preferences: Optional[InformationPreferences] = None,
        dimensions_override: list[dict[str, Any]] | None = None,
        sources: list[dict[str, Any]] | None = None,
        gather_evidence: bool = False,
        plan_id: Optional[str] = None,
    ) -> KnowledgePlan:
        """Analyze query intent & domain and generate a complete structured KnowledgePlan."""
        intent = self.intent_router.classify(query)
        subject = intent.subject or query.strip(" ?.!")
        primary_domain, secondary_domains = self.domain_classifier.classify(
            query, subject=subject, explicit_domain=domain
        )

        # Optional live search retrieval when requested for evidence-backed grounding
        retrieved_sources = list(sources or [])
        if gather_evidence and self.search_service is not None and not retrieved_sources:
            try:
                resp = self.search_service.search(subject, max_results=4)
                retrieved_sources = [s.to_dict() for s in resp.results]
            except Exception:
                retrieved_sources = []

        raw_dims = self.coverage_planner.plan_dimensions(
            subject=subject,
            domain=primary_domain,
            secondary_domains=secondary_domains,
            overrides=dimensions_override,
        )

        # Attach retrieved evidence to core overview dimensions without fabricating verification
        if retrieved_sources:
            ev_items = [
                EvidenceItem(
                    source_name=str(s.get("source") or s.get("title") or "Web Source"),
                    source_url=str(s.get("url") or ""),
                    excerpt=str(s.get("snippet") or "")[:240],
                )
                for s in retrieved_sources[:3]
            ]
            for d in raw_dims[:3]:
                if not d.supporting_evidence:
                    d.supporting_evidence.extend(ev_items)
                    if any(s.get("verified") for s in retrieved_sources):
                        d.verification_status = "VERIFIED"
                d.enforce_verification_integrity()

        dep_order = self.dependency_resolver.resolve_order(raw_dims)
        dim_map = {d.dimension_id: d for d in raw_dims}
        ordered_dims = [dim_map[did] for did in dep_order if did in dim_map]

        scoring = self.priority_scorer.score_and_filter(
            query=query,
            intent=intent,
            dimensions=ordered_dims,
            preferences=preferences,
            has_sources=bool(retrieved_sources),
        )

        pid = (plan_id or "").strip() or f"kp-{uuid.uuid4().hex[:8]}"
        graph = self.relationship_builder.build_graph(
            plan_id=pid,
            subject=subject,
            domain=primary_domain,
            dimensions=ordered_dims,
        )
        briefing = self.briefing_generator.generate_briefing(
            subject=subject,
            domain=primary_domain,
            dimensions=ordered_dims,
        )

        should_open = bool(intent.needs_knowledge_briefing or domain is not None or dimensions_override)
        plan = KnowledgePlan(
            plan_id=pid,
            session_id=session_id,
            query=query,
            subject=subject,
            domain=primary_domain,
            secondary_domains=secondary_domains,
            intent={
                "category": intent.category,
                "learning_intent": intent.learning_intent,
                "needs_knowledge_briefing": intent.needs_knowledge_briefing,
                "compact_only": intent.compact_only,
                "confidence": intent.confidence,
            },
            should_open_briefing=should_open,
            dimensions=ordered_dims,
            dependency_order=dep_order,
            relationship_graph=graph,
            briefing=briefing,
            coverage_metrics=self._compute_coverage(ordered_dims),
        )

        if should_open:
            plan.hud_plan = self.briefing_generator.build_hud_plan(
                plan=plan,
                max_huds=int(scoring["max_huds"]),
                sources=retrieved_sources,
            )
        else:
            # Focused query -> 1 concise HUD without unnecessary multi-HUD workspace
            ov = ordered_dims[0] if ordered_dims else None
            focused_sources = self.briefing_generator._format_sources(retrieved_sources)[:5]
            plan.hud_plan = {
                "title": subject,
                "plan_summary": f"Focused answer for '{query}'.",
                "layout": "spatial",
                "sources": focused_sources,
                "panels": [
                    {
                        "viz_id": f"{pid}-focused",
                        "viz_type": "information",
                        "title": subject,
                        "zone": "center",
                        "emphasis": "compact",
                        "content": {
                            "summary": ov.content.level_1_overview if ov else query,
                            "tags": [primary_domain.lower().replace(" ", "-"), "focused"],
                            "sources": focused_sources,
                        },
                    }
                ],
            }

        with self._lock:
            self._plans[pid] = plan
            self._active_plan_id = pid

        if self.agent_intelligence is not None and task_id:
            self._publish_to_intelligence(task_id, plan)

        return plan

    def _publish_to_intelligence(self, task_id: str, plan: KnowledgePlan) -> None:
        try:
            self.agent_intelligence.publish_intent(
                task_id=task_id,
                session_id=plan.session_id,
                user_request=plan.query,
                interpreted_intent=f"Explore {plan.subject} ({plan.domain}) across {len(plan.dimensions)} knowledge dimensions",
                main_objective=f"Deliver structured {plan.domain} briefing for {plan.subject}",
                category=plan.intent.get("category", "research"),
                expected_deliverables=[p.get("title", "") for p in plan.hud_plan.get("panels", [])],
                recommended_huds=["research", "technical"],
            )
            steps = [
                {
                    "step_id": f"dim-{d.dimension_id}",
                    "title": f"{d.title} [{d.priority}]",
                    "status": "completed" if d.completion_status == "completed" else "pending",
                }
                for d in plan.dimensions[:8]
            ]
            self.agent_intelligence.publish_execution_plan(
                task_id=task_id,
                session_id=plan.session_id,
                steps=steps,
                plan_note=f"Knowledge coverage plan ({plan.domain})",
            )
        except Exception:
            pass

    def get_plan(self, plan_id: Optional[str] = None) -> Optional[KnowledgePlan]:
        with self._lock:
            pid = plan_id or self._active_plan_id
            return self._plans.get(pid)

    def get_briefing(
        self,
        query_or_plan_id: str,
        *,
        domain: Optional[KnowledgeDomain] = None,
        dimensions_override: list[dict[str, Any]] | None = None,
        sources: list[dict[str, Any]] | None = None,
        preferences: Optional[InformationPreferences] = None,
        session_id: str = "default",
    ) -> KnowledgePlan:
        with self._lock:
            existing = self._plans.get(query_or_plan_id)
        if existing is not None:
            if dimensions_override or sources:
                return self.plan_knowledge(
                    existing.query,
                    domain=domain or existing.domain,
                    session_id=existing.session_id,
                    preferences=preferences,
                    dimensions_override=dimensions_override,
                    sources=sources,
                    plan_id=existing.plan_id,
                )
            return existing
        return self.plan_knowledge(
            query_or_plan_id,
            domain=domain,
            session_id=session_id,
            preferences=preferences,
            dimensions_override=dimensions_override,
            sources=sources,
        )

    def expand_dimension(
        self,
        plan_id: Optional[str],
        dimension_id: str,
        *,
        level: int = 2,
        detail_content: Optional[dict[str, Any]] = None,
        sources: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Expand a dimension to Level 2 (Detailed) or Level 3 (Advanced) and return HUD update payload."""
        with self._lock:
            plan = self.get_plan(plan_id)
            if plan is None:
                raise KeyError(f"Knowledge plan '{plan_id}' not found.")
            dim = next((d for d in plan.dimensions if d.dimension_id == dimension_id), None)
            if dim is None:
                raise KeyError(f"Dimension '{dimension_id}' not found in plan '{plan.plan_id}'.")

            target_lvl = max(1, min(3, int(level)))
            dim.expanded_level = max(dim.expanded_level, target_lvl)
            dim.completion_status = "completed"

            if detail_content:
                if detail_content.get("level_2_detailed"):
                    dim.content.level_2_detailed = str(detail_content["level_2_detailed"])
                if detail_content.get("level_3_advanced"):
                    dim.content.level_3_advanced = str(detail_content["level_3_advanced"])
                if detail_content.get("equations"):
                    dim.content.equations = [str(x) for x in detail_content["equations"]]
                if detail_content.get("examples"):
                    dim.content.examples = [str(x) for x in detail_content["examples"]]

            if sources:
                for s in sources:
                    if isinstance(s, dict) and (s.get("title") or s.get("url")):
                        dim.supporting_evidence.append(
                            EvidenceItem(
                                source_name=str(s.get("source") or s.get("title") or "Source"),
                                source_url=str(s.get("url") or ""),
                                excerpt=str(s.get("snippet") or "")[:240],
                            )
                        )
                dim.verification_status = "VERIFIED"
            dim.enforce_verification_integrity()

            plan.coverage_metrics = self._compute_coverage(plan.dimensions)
            plan.updated_at = _utc_iso()

            sections: list[dict[str, Any]] = [
                {"heading": "Level 1 // Overview", "body_markdown": dim.content.level_1_overview}
            ]
            if target_lvl >= 2 and dim.content.level_2_detailed:
                sections.append({"heading": "Level 2 // Detailed Mechanism", "body_markdown": dim.content.level_2_detailed})
            if target_lvl >= 3 and dim.content.level_3_advanced:
                sections.append({"heading": "Level 3 // Advanced Theory", "body_markdown": dim.content.level_3_advanced})
            if dim.content.equations:
                sections.append({"heading": "Equations & Formulas", "bullets": [f"`{eq}`" for eq in dim.content.equations]})
            if dim.content.examples:
                sections.append({"heading": "Practical Examples", "bullets": dim.content.examples})

            dim_sources = [
                {
                    "title": ev.source_name or "Source",
                    "url": ev.source_url,
                    "source": ev.source_name,
                    "snippet": ev.excerpt,
                    "verified": dim.verification_status == "VERIFIED",
                }
                for ev in dim.supporting_evidence
                if ev.source_url and ev.source_url.startswith(("http://", "https://"))
            ]
            hud_payload = {
                "viz_id": f"{plan.plan_id}-dim-{dim.dimension_id}",
                "viz_type": dim.suitable_visualization if dim.information_content and dim.suitable_visualization != "information" else "information",
                "title": f"{plan.subject} // {dim.title} (L{target_lvl})",
                "content": (
                    {**copy.deepcopy(dim.information_content), **({"sources": dim_sources} if dim_sources and not dim.information_content.get("sources") else {})}
                    if dim.information_content and dim.suitable_visualization != "information"
                    else {
                        "plan_id": plan.plan_id,
                        "summary": dim.content.level_2_detailed if target_lvl >= 2 and dim.content.level_2_detailed else dim.content.level_1_overview,
                        "sections": sections,
                        "facts": [
                            {"label": "Subject", "value": plan.subject},
                            {"label": "Layer", "value": dim.layer.upper()},
                            {"label": "Priority", "value": dim.priority},
                            {"label": "Verification", "value": dim.verification_status},
                        ],
                        "sources": dim_sources,
                        "tags": [dim.dimension_id, f"level-{target_lvl}", plan.domain.lower()],
                    }
                ),
            }

            return {
                "ok": True,
                "plan_id": plan.plan_id,
                "dimension": dim.model_dump(),
                "hud": hud_payload,
                "coverage": plan.coverage_metrics,
            }

    def explore_related_concept(
        self,
        plan_id: Optional[str],
        concept: str,
        *,
        node_id: Optional[str] = None,
        relation_label: str = "related_to",
    ) -> dict[str, Any]:
        """Expand a related concept node while preserving subject context and updating the graph."""
        with self._lock:
            plan = self.get_plan(plan_id)
            if plan is None:
                raise KeyError(f"Knowledge plan '{plan_id}' not found.")

            clean_concept = concept.strip()
            graph = copy.deepcopy(plan.relationship_graph or {"nodes": [], "edges": [], "layout": "cose"})
            nodes = list(graph.get("nodes") or [])
            edges = list(graph.get("edges") or [])
            existing_ids = {n["id"] for n in nodes}

            slug = re.sub(r"[^a-z0-9]+", "_", clean_concept.lower()).strip("_") or uuid.uuid4().hex[:6]
            target_node_id = node_id if (node_id and node_id in existing_ids) else f"concept_{slug}"
            parent_cluster = "broader_context"
            parent_node = "cluster_broader_context" if "cluster_broader_context" in existing_ids else "subject_root"
            if target_node_id not in existing_ids:
                nodes.append(
                    {
                        "id": target_node_id,
                        "label": clean_concept,
                        "group": "Broader Context",
                        "category": "Broader Context",
                        "importance": 3,
                        "level": 2,
                        "cluster_id": parent_cluster,
                        "parent_id": parent_node,
                        "expanded": True,
                        "description": f"Expanded concept connected to {plan.subject}.",
                        "metadata": {"plan_id": plan.plan_id, "cluster_id": parent_cluster, "concept": clean_concept, "expandable": True},
                    }
                )
                edges.append({"source": parent_node, "target": target_node_id, "label": relation_label, "relation_type": "related", "directed": True})
            else:
                for n in nodes:
                    if n["id"] == target_node_id:
                        n["expanded"] = True
                        if n.get("cluster_id"):
                            parent_cluster = str(n["cluster_id"])

            # Spawn a sub-exploration dimension if not already tracked
            sub_plan = self.coverage_planner.plan_dimensions(
                subject=clean_concept,
                domain=self.domain_classifier.classify(clean_concept)[0],
            )
            sub_ov = sub_plan[0] if sub_plan else None
            for rel in (sub_ov.related_concepts[:3] if sub_ov else []):
                rslug = re.sub(r"[^a-z0-9]+", "_", rel.lower()).strip("_")
                rid = f"concept_{rslug}"
                if rslug and rid not in existing_ids:
                    existing_ids.add(rid)
                    nodes.append(
                        {
                            "id": rid,
                            "label": rel,
                            "group": "Broader Context",
                            "category": "Broader Context",
                            "importance": 4,
                            "level": 3,
                            "cluster_id": parent_cluster,
                            "parent_id": target_node_id,
                            "expanded": True,
                            "description": f"Related to {clean_concept} (in {plan.subject} context).",
                            "metadata": {"plan_id": plan.plan_id, "cluster_id": parent_cluster, "concept": rel, "expandable": True},
                        }
                    )
                    edges.append({"source": target_node_id, "target": rid, "label": "connects", "relation_type": "related", "directed": True})

            exp_clusters = list(graph.get("initial_expanded_clusters") or [])
            if parent_cluster not in exp_clusters:
                exp_clusters.append(parent_cluster)
            graph["initial_expanded_clusters"] = exp_clusters

            graph["nodes"] = nodes
            graph["edges"] = edges
            plan.relationship_graph = graph
            plan.updated_at = _utc_iso()

            # Check if the clicked concept maps to an existing dimension in the subject plan
            matched_dim = next(
                (
                    d
                    for d in plan.dimensions
                    if d.title.lower() == clean_concept.lower()
                    or d.dimension_id.lower() == clean_concept.lower()
                    or any(c.lower() == clean_concept.lower() for c in d.related_concepts)
                ),
                None,
            )

            concept_hud = {
                "viz_id": f"{plan.plan_id}-concept-{slug[:24]}",
                "viz_type": "information",
                "title": f"{clean_concept} // Context: {plan.subject}",
                "content": {
                    "plan_id": plan.plan_id,
                    "summary": (
                        f"**{clean_concept}** in the context of **{plan.subject}** ({plan.domain}): "
                        + (matched_dim.content.level_2_detailed or matched_dim.content.level_1_overview if matched_dim else (sub_ov.content.level_1_overview if sub_ov else ""))
                    ),
                    "facts": [
                        {"label": "Parent Subject", "value": plan.subject},
                        {"label": "Related Dimension", "value": matched_dim.title if matched_dim else "Broader Context"},
                    ],
                    "sections": [
                        {
                            "heading": f"Role in {plan.subject}",
                            "body_markdown": matched_dim.content.level_1_overview if matched_dim else f"{clean_concept} extends your understanding of {plan.subject}.",
                            "bullets": (matched_dim.content.key_points if matched_dim else [])[:4],
                        }
                    ],
                    "tags": [plan.subject.lower(), clean_concept.lower()],
                },
            }
            return {
                "ok": True,
                "plan_id": plan.plan_id,
                "subject": plan.subject,
                "concept": clean_concept,
                "graph_viz_id": f"{plan.plan_id}-graph",
                "updated_graph": graph,
                "concept_hud": concept_hud,
            }

    # --- Phase 11: Knowledge Graph Cluster, Node, Search & Filter Operations ---

    def _require_plan_graph(self, plan_id: Optional[str]) -> tuple[KnowledgePlan, dict[str, Any]]:
        plan = self.get_plan(plan_id)
        if plan is None:
            raise KeyError(f"Knowledge plan '{plan_id}' not found.")
        graph = plan.relationship_graph or {"nodes": [], "edges": [], "layout": "auto"}
        return plan, graph

    def expand_cluster(self, plan_id: Optional[str], cluster_id: str) -> dict[str, Any]:
        with self._lock:
            plan, graph = self._require_plan_graph(plan_id)
            cid = cluster_id.removeprefix("cluster_")
            exp = list(graph.get("initial_expanded_clusters") or [])
            if cid not in exp:
                exp.append(cid)
            graph["initial_expanded_clusters"] = exp
            for n in graph.get("nodes") or []:
                if n.get("cluster_id") == cid or n.get("id") == cluster_id:
                    n["expanded"] = True
            plan.relationship_graph = graph
            plan.updated_at = _utc_iso()
            return {
                "ok": True,
                "plan_id": plan.plan_id,
                "graph_viz_id": f"{plan.plan_id}-graph",
                "cluster_id": cid,
                "expanded_clusters": exp,
                "graph_action": {"action": "expand_cluster", "cluster_id": cid},
            }

    def collapse_cluster(self, plan_id: Optional[str], cluster_id: str) -> dict[str, Any]:
        with self._lock:
            plan, graph = self._require_plan_graph(plan_id)
            cid = cluster_id.removeprefix("cluster_")
            exp = [c for c in (graph.get("initial_expanded_clusters") or []) if c != cid]
            graph["initial_expanded_clusters"] = exp
            for n in graph.get("nodes") or []:
                if n.get("cluster_id") == cid or n.get("id") == cluster_id:
                    n["expanded"] = False
            plan.relationship_graph = graph
            plan.updated_at = _utc_iso()
            return {
                "ok": True,
                "plan_id": plan.plan_id,
                "graph_viz_id": f"{plan.plan_id}-graph",
                "cluster_id": cid,
                "expanded_clusters": exp,
                "graph_action": {"action": "collapse_cluster", "cluster_id": cid},
            }

    def focus_node(self, plan_id: Optional[str], node_id: str, *, isolate: bool = False) -> dict[str, Any]:
        with self._lock:
            plan, graph = self._require_plan_graph(plan_id)
            node = next((n for n in (graph.get("nodes") or []) if n.get("id") == node_id), None)
            if node is None:
                raise KeyError(f"Node '{node_id}' not found in knowledge graph.")
            cid = str(node.get("cluster_id") or "")
            if cid and cid != "root":
                exp = list(graph.get("initial_expanded_clusters") or [])
                if cid not in exp:
                    exp.append(cid)
                    graph["initial_expanded_clusters"] = exp
            graph["focused_node_id"] = node_id
            plan.relationship_graph = graph
            plan.updated_at = _utc_iso()
            return {
                "ok": True,
                "plan_id": plan.plan_id,
                "graph_viz_id": f"{plan.plan_id}-graph",
                "node": node,
                "isolate": isolate,
                "graph_action": {"action": "focus_node", "node_id": node_id, "isolate": isolate},
            }

    def search_nodes(self, plan_id: Optional[str], query: str) -> dict[str, Any]:
        with self._lock:
            plan, graph = self._require_plan_graph(plan_id)
            q = (query or "").strip().lower()
            matches = [
                {
                    "id": n.get("id"),
                    "label": n.get("label"),
                    "cluster_id": n.get("cluster_id"),
                    "category": n.get("category") or n.get("group"),
                    "level": n.get("level", 1),
                    "description": n.get("description", ""),
                }
                for n in (graph.get("nodes") or [])
                if not q
                or q in str(n.get("label") or "").lower()
                or q in str(n.get("description") or "").lower()
                or q in str(n.get("category") or n.get("group") or "").lower()
            ]
            graph["search_query"] = query
            return {
                "ok": True,
                "plan_id": plan.plan_id,
                "graph_viz_id": f"{plan.plan_id}-graph",
                "query": query,
                "match_count": len(matches),
                "matches": matches,
                "graph_action": {"action": "search", "query": query},
            }

    def filter_graph(
        self,
        plan_id: Optional[str],
        *,
        category: Optional[str] = None,
        layout: Optional[str] = None,
        relation_type: Optional[str] = None,
    ) -> dict[str, Any]:
        with self._lock:
            plan, graph = self._require_plan_graph(plan_id)
            if category is not None:
                graph["active_category"] = category
            if layout is not None:
                graph["layout"] = layout
            if relation_type is not None:
                graph["active_relation_type"] = relation_type
            plan.relationship_graph = graph
            plan.updated_at = _utc_iso()
            return {
                "ok": True,
                "plan_id": plan.plan_id,
                "graph_viz_id": f"{plan.plan_id}-graph",
                "category": category,
                "layout": graph.get("layout", "auto"),
                "relation_type": relation_type,
                "graph_action": {
                    "action": "filter",
                    "category": category,
                    "layout": layout,
                    "relation_type": relation_type,
                },
            }

    def get_graph_state(self, plan_id: Optional[str] = None) -> dict[str, Any]:
        with self._lock:
            plan, graph = self._require_plan_graph(plan_id)
            nodes = list(graph.get("nodes") or [])
            edges = list(graph.get("edges") or [])
            clusters = [n for n in nodes if n.get("metadata", {}).get("is_cluster") or n.get("level") == 1]
            return {
                "ok": True,
                "plan_id": plan.plan_id,
                "subject": plan.subject,
                "graph_viz_id": f"{plan.plan_id}-graph",
                "total_nodes": len(nodes),
                "total_edges": len(edges),
                "layout": graph.get("layout", "auto"),
                "density_mode": graph.get("density_mode", "auto"),
                "expanded_clusters": list(graph.get("initial_expanded_clusters") or []),
                "focused_node_id": graph.get("focused_node_id"),
                "clusters": [
                    {
                        "id": c.get("id"),
                        "cluster_id": c.get("cluster_id"),
                        "label": c.get("label"),
                        "child_count": sum(1 for n in nodes if n.get("cluster_id") == c.get("cluster_id") and n.get("id") != c.get("id")),
                    }
                    for c in clusters
                ],
            }

    def get_coverage(self, plan_id: Optional[str] = None) -> dict[str, Any]:
        with self._lock:
            plan = self.get_plan(plan_id)
            if plan is None:
                return {"ok": False, "error": "No contextual knowledge plan found."}
            metrics = self._compute_coverage(plan.dimensions)
            plan.coverage_metrics = metrics
            return {
                "ok": True,
                "plan_id": plan.plan_id,
                "subject": plan.subject,
                "domain": plan.domain,
                "coverage": metrics,
                "dimensions": [
                    {
                        "dimension_id": d.dimension_id,
                        "title": d.title,
                        "priority": d.priority,
                        "layer": d.layer,
                        "completion_status": d.completion_status,
                        "expanded_level": d.expanded_level,
                        "verification_status": d.verification_status,
                        "suitable_visualization": d.suitable_visualization,
                    }
                    for d in plan.dimensions
                ],
            }

    @staticmethod
    def _compute_coverage(dimensions: list[KnowledgeDimension]) -> dict[str, Any]:
        total = len(dimensions)
        completed = sum(1 for d in dimensions if d.completion_status == "completed")
        essential = [d for d in dimensions if d.priority == "ESSENTIAL"]
        essential_done = sum(1 for d in essential if d.completion_status == "completed")
        verified = sum(1 for d in dimensions if d.verification_status == "VERIFIED")
        return {
            "total_dimensions": total,
            "completed_dimensions": completed,
            "coverage_percent": round((completed / total) * 100.0, 1) if total else 0.0,
            "essential_total": len(essential),
            "essential_completed": essential_done,
            "essential_coverage_percent": round((essential_done / len(essential)) * 100.0, 1) if essential else 100.0,
            "verified_dimensions": verified,
        }
