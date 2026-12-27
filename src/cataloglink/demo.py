from pathlib import Path

from cataloglink.contracts import ProductText
from cataloglink.matching.bundle import write_bundle
from cataloglink.matching.model import Matcher, TrainingPair
from cataloglink.matching.policy import Policy


def fictional_bundle(destination: Path, *, study_id: str = "fictional-demo") -> str:
    """Build an offline bundle for reviewing fictional feeds."""
    phone128 = ProductText("Aster X4 128 GB graphite", "Aster")
    phone256 = ProductText("Aster X4 256 GB graphite", "Aster")
    case = ProductText("Protective case for Aster X4", "Slate")
    pro = ProductText("Aster X4 Pro 256 GB graphite", "Aster")
    bowl = ProductText("Orion bowl 2.5 L", "Orion")
    variants = [
        (phone128, ProductText("Aster X4 graphite 128GB", "Aster")),
        (phone256, ProductText("Aster X4 256GB graphite", "Aster")),
        (case, ProductText("Aster X4 case", "Slate")),
        (pro, ProductText("Graphite Aster X4 256GB Pro", "Aster")),
        (bowl, ProductText("Orion ceramic bowl 2.5L", "Orion")),
    ]
    examples = [TrainingPair(left, right, 1) for left, right in variants]
    examples.extend(
        TrainingPair(left, right, 0)
        for i, (left, _) in enumerate(variants)
        for j, (_, right) in enumerate(variants)
        if i != j
    )
    model = Matcher.fit(examples, [item for variant in variants for item in variant])
    destination.parent.mkdir(parents=True, exist_ok=True)
    return write_bundle(
        destination,
        model,
        Policy(None, 0.0, 0.2),
        "sparse",
        0.5,
        {"study_id": study_id, "seed": 42},
    )
