from typing import Annotated, Self

from pydantic import ConfigDict, Field, model_validator

from backend.modules.planner.models import GuidedScenario, Model, Revision

StepId = Annotated[str, Field(strict=True, min_length=1, max_length=80)]
StepNote = Annotated[str, Field(strict=True, max_length=4000)]


class GuidedStep(Model):
    model_config = ConfigDict(frozen=True)

    id: StepId
    title: str
    objective: str
    prompts: tuple[str, ...] = ()
    weight: Annotated[int, Field(strict=True, gt=0)]
    show_guidance: bool = True


GUIDED_SCENARIOS: dict[GuidedScenario, dict[int, tuple[GuidedStep, ...]]] = {
    "guided_practice": {
        1: (
            GuidedStep(
                id="prepare",
                title="Prepare",
                objective="Get the training material ready and choose a focus.",
                prompts=("What part of this exercise will you pay attention to?",),
                weight=1,
            ),
            GuidedStep(
                id="practice",
                title="Practice",
                objective="Work through the exercise using its instructions.",
                prompts=("Notice where you hesitate or where your approach works well.",),
                weight=3,
            ),
            GuidedStep(
                id="reflect",
                title="Reflect",
                objective="Choose one takeaway from this exercise.",
                prompts=("What would you repeat or change the next time you practice this?",),
                weight=1,
                show_guidance=False,
            ),
        ),
    },
}


class GuidedProgress(Model):
    model_config = ConfigDict(str_strip_whitespace=False)

    scenario: GuidedScenario
    version: Revision = 1
    revision: Revision = 1
    step: StepId
    notes: dict[StepId, StepNote] = Field(default_factory=dict)

    @classmethod
    def start(cls, scenario: GuidedScenario) -> Self:
        versions = GUIDED_SCENARIOS[scenario]
        version = max(versions)
        return cls(scenario=scenario, version=version, step=versions[version][0].id)

    @property
    def steps(self) -> tuple[GuidedStep, ...]:
        return GUIDED_SCENARIOS[self.scenario].get(self.version, ())

    @model_validator(mode="after")
    def validate_steps(self) -> Self:
        if not self.steps:
            raise ValueError("Unknown guided scenario version.")
        step_ids = {step.id for step in self.steps}
        if self.step not in step_ids or not step_ids.issuperset(self.notes):
            raise ValueError("Step and note IDs must belong to this guided scenario version.")
        return self
