"""Transactional import and read-only context and preview snapshots."""

import hashlib
import json
import re
from collections import OrderedDict, defaultdict
from dataclasses import dataclass
from datetime import UTC, date, datetime
from threading import Lock
from time import monotonic
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import UUID, uuid4

import sqlalchemy as sa
from sqlalchemy.dialects.sqlite import insert

from backend.modules.calendar.service import TrainingCalendar
from backend.modules.library.models import Resource
from backend.modules.performance.cache import PerformanceCache
from backend.modules.planner.context_analytics import export_analytics
from backend.modules.planner.interchange import (
    Eligibility,
    ExportedCampaign,
    ExportedExecution,
    ExportedProfile,
    ExportedResource,
    ExportedSchedule,
    ExportedSession,
    ExportedTemplate,
    PhaseSummary,
    PlanSummary,
    TrainingContext,
    TrainingContextV2,
)
from backend.modules.planner.models import Model, SavedPlan, Template, TrainingPlan
from backend.modules.planner.rules import (
    PlannerConflict,
    mission_locations,
    validate_structure,
    warnings,
)
from backend.modules.planner.service import TrainingPlanner

PREVIEW_SECONDS = 15 * 60
MAX_PREVIEWS = 32


class Confirmation(Model):
    path: str
    day: date
    exercise: str
    resource: str


class Preview(Model):
    token: UUID
    plan: TrainingPlan
    campaign_goal: str | None
    weekly_planned_minutes: dict[date, int]
    weekly_budget_minutes: int
    daily_budget_minutes: int
    resource_names: dict[UUID, str]
    template_names: dict[UUID, str]
    confirmations: list[Confirmation]


@dataclass(frozen=True)
class Pending:
    plan: TrainingPlan
    fingerprint: bytes
    confirmations: frozenset[str]
    expires: float


def eligibility(resource: Resource | None) -> Eligibility:
    if resource is None or resource.archived or resource.effective_availability == "unavailable":
        return "blocked"
    return "confirmation_required" if resource.effective_availability == "unknown" else "allowed"


# Preserve known material selectors and drop arbitrary query values and fragments.
MATERIAL_SELECTORS = {"id", "v", "list", "chapter", "lesson", "course", "p", "page", "t", "start"}
SELECTOR_VALUE = re.compile(r"[a-zA-Z0-9._~-]{1,80}")


def export_url(url: str | None) -> str | None:
    if url is None:
        return None
    try:
        parsed = urlsplit(url)
        if parsed.scheme not in {"https", "http"} or not parsed.hostname:
            return None
        query = urlencode(
            [
                (key, value)
                for key, value in parse_qsl(parsed.query)
                if key.casefold() in MATERIAL_SELECTORS and SELECTOR_VALUE.fullmatch(value)
            ]
        )
    except ValueError:
        return None
    return urlunsplit((parsed.scheme, parsed.netloc.rsplit("@", 1)[-1], parsed.path, query, ""))


PRIVATE_TEXT = re.compile(
    r"(?i)(?:\b(?:https?|file)://[^\s\"'<>]+"
    r"|[\"'](?:[a-z]:[\\/]|\\\\|~/|/|\.\.?[\\/])[^\"']+[\"']"
    r"|(?<!\w)(?:[a-z]:[\\/]|\\\\|~/|/|\.\.?[\\/]|[\w.-]+[\\/](?=[\w.-]+[\\/.]))"
    r"[^\s\"'<>;,]+"
    r"|\b(?:password|passwd|secret|api[_ -]?key|(?:access[_ -]?|refresh[_ -]?)?token|"
    r"session[_ -]?id)\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^\s,;]+)"
    r"|\bbearer\s+[^\s,;]+)"
)


def export_text(text: str | None) -> str:
    return PRIVATE_TEXT.sub("…", text or "")


def export_reference(reference: str | None) -> str | None:
    def replace(match: re.Match[str]) -> str:
        return export_url(match.group()) or "…"

    sanitized = PRIVATE_TEXT.sub(replace, reference or "")
    return sanitized if sanitized.strip(" …") else None


def export_template(template: Template, resources: dict[UUID, Resource]) -> ExportedTemplate:
    raw = template.model_dump(exclude={"archived", "built_in", "guided_scenario"})
    for key in (
        "name",
        "category",
        "difficulty",
        "tool",
        "instructions",
        "completion_criteria",
        "result_metrics",
        "repetition_rules",
    ):
        if raw[key] is not None:
            raw[key] = export_text(raw[key])
    raw["competency_labels"] = [export_text(label) for label in template.competency_labels]
    raw["eligibility"] = (
        "allowed"
        if template.resource_id is None
        else eligibility(resources.get(template.resource_id))
    )
    return ExportedTemplate.model_validate(raw)


class PlanTransfer:
    def __init__(
        self, planner: TrainingPlanner, calendar: TrainingCalendar, performance: PerformanceCache
    ) -> None:
        self.planner = planner
        self.calendar = calendar
        self.performance = performance
        self.pending: OrderedDict[UUID, Pending] = OrderedDict()
        self.lock = Lock()
        self.receipts = sa.Table(
            "plan_import_receipt",
            sa.MetaData(),
            sa.Column("token", sa.Uuid(), primary_key=True),
            sa.Column("plan_id", sa.Uuid(), nullable=False),
            autoload_with=planner.engine,
        )

    def export_context(self) -> TrainingContextV2:
        with self.planner.engine.connect() as connection:
            context = self._saved_context(connection)
            history = self._export_history(connection)
        performance, provenance = export_analytics(self.performance, export_text)
        return TrainingContextV2(
            **context.model_dump(exclude={"schema_version"}),
            training_history=history,
            game_performance=performance,
            analytical_provenance=provenance,
        )

    def _export_history(self, connection: sa.Connection) -> list[ExportedSession]:
        history = self.calendar._history(connection, date.min, date.max)
        return [
            ExportedSession(
                id=session.id,
                version_id=session.version_id,
                mission_id=session.mission_id,
                day=session.day,
                kind=session.kind,
                status=session.status,
                manual=item.manual,
                corrected=bool(item.changes[1:] if item.manual else item.changes),
                budget_minutes=session.budget_minutes,
                planned_minutes=session.planned_minutes,
                active_ms=session.active_ms,
                completion_percentage=session.completion_percentage,
                exercises=[
                    ExportedExecution(
                        exercise_id=exercise.exercise_id,
                        template_id=exercise.definition.template_id,
                        name=export_text(exercise.definition.name),
                        exercise_type=exercise.definition.exercise_type,
                        status=exercise.status,
                        planned_minutes=exercise.planned_minutes,
                        active_ms=exercise.active_ms,
                        planned_difficulty=export_text(exercise.definition.difficulty) or None,
                        difficulty=exercise.difficulty,
                        result=export_text(exercise.result) or None,
                        notes=export_text(exercise.notes) or None,
                    )
                    for exercise in session.exercises
                ],
            )
            for day in sorted(history)
            for item in history[day]
            if (session := item.session).status != "in_progress"
        ]

    def _saved_context(self, connection: sa.Connection) -> TrainingContext:
        planner = self.planner
        context = planner._context(connection)
        config = planner.profiles.read(connection)
        assert config is not None
        resources = planner.library.read_active(connection)
        resource_by_id = {resource.id: resource for resource in resources}
        templates = planner.store.template_rows(connection)
        heads = planner.store.plans
        active = connection.execute(heads.select().where(heads.c.status == "active")).first()
        summary = None
        if active:
            plan = planner.store.read(connection, active.id, active.revision, active.status)
            summary = PlanSummary(
                id=active.id,
                revision=active.revision,
                name=export_text(plan.name),
                objective=export_text(plan.objective),
                rationale=export_text(plan.rationale),
                campaign_id=plan.campaign_id,
                start_date=plan.starts_on,
                end_date=plan.ends_on,
                phases=[
                    PhaseSummary(
                        name=export_text(phase.name),
                        objective=export_text(phase.objective),
                        start_date=phase.starts_on,
                        end_date=phase.ends_on,
                    )
                    for phase in plan.phases
                ],
            )
        campaign = config.campaign
        return TrainingContext(
            exported_at=datetime.now(UTC),
            profile=ExportedProfile(rating=config.profile.rating),
            schedule=ExportedSchedule(
                **context.schedule.model_dump(),
                weekly_budget_minutes=len(context.schedule.days) * context.schedule.session_minutes,
            ),
            campaign=ExportedCampaign(
                id=context.campaign_id,
                goal=export_text(campaign.goal),
                target_date=campaign.target_date,
                time_control=export_text(campaign.time_control),
            )
            if campaign and context.campaign_id
            else None,
            resources=[
                ExportedResource(
                    id=item.id,
                    name=export_text(item.name),
                    description=export_text(item.description)
                    if item.description is not None
                    else None,
                    resource_type=item.resource_type,
                    category=export_text(item.category) if item.category is not None else None,
                    competency_labels=[export_text(label) for label in item.competency_labels],
                    recommended_level=export_text(item.recommended_level)
                    if item.recommended_level is not None
                    else None,
                    difficulty=export_text(item.difficulty)
                    if item.difficulty is not None
                    else None,
                    url=export_url(item.url),
                    reference=export_reference(item.reference),
                    availability=item.availability,
                    access_status=item.access_status,
                    access_model=item.access_model,
                    eligibility=eligibility(item),
                )
                for item in resources
            ],
            exercise_templates=[
                export_template(template, resource_by_id)
                for template in templates
                if not template.archived
            ],
            active_plan=summary,
        )

    def _assignment_context(
        self, connection: sa.Connection, plan: TrainingPlan
    ) -> tuple[
        dict[UUID, Resource],
        list[Template],
        bytes,
    ]:
        planner = self.planner
        config = planner.profiles.read(connection)
        if config is None:
            raise PlannerConflict("Complete setup before importing a training plan.")
        resources = planner._resources(connection, plan)
        templates = planner.store.template_rows(
            connection,
            {
                exercise.template_id
                for _, mission in mission_locations(plan)
                for exercise in mission.exercises
                if exercise.template_id is not None
            },
        )
        context_data = {
            "schedule": config.schedule.model_dump(mode="json"),
            "campaign": config.campaign.model_dump(mode="json")
            if plan.campaign_id and config.campaign
            else None,
            "campaign_id": str(planner._context(connection).campaign_id)
            if plan.campaign_id
            else None,
            "resources": [resources[key].model_dump(mode="json") for key in sorted(resources)],
            "templates": [
                template.model_dump(mode="json")
                for template in sorted(templates, key=lambda item: item.id)
            ],
        }
        fingerprint = hashlib.sha256(json.dumps(context_data, sort_keys=True).encode()).digest()
        return resources, templates, fingerprint

    def preview(self, plan: TrainingPlan) -> Preview:
        validate_structure(plan)
        validation_copy = plan.model_copy(deep=True)
        confirmations = []
        with self.planner.engine.connect() as connection:
            context = self.planner._context(connection)
            self.planner.validate_campaign(plan, None, context)
            resources, templates, fingerprint = self._assignment_context(connection, plan)
            for path, mission in mission_locations(validation_copy):
                for index, exercise in enumerate(mission.exercises):
                    resource = resources.get(exercise.resource_id) if exercise.resource_id else None
                    if resource is not None and eligibility(resource) == "confirmation_required":
                        confirmations.append(
                            Confirmation(
                                path=f"{path}/exercises/{index}/resource_id",
                                day=mission.day,
                                exercise=exercise.name,
                                resource=resource.name,
                            )
                        )
                        exercise.confirm_access = True
            self.planner.validate_assignments(connection, validation_copy, None, context, resources)
        weekly: defaultdict[date, int] = defaultdict(int)
        for phase in plan.phases:
            for week in phase.weeks:
                weekly[week.starts_on] += sum(mission.planned_minutes for mission in week.missions)
        token = uuid4()
        with self.lock:
            self.pending[token] = Pending(
                plan,
                fingerprint,
                frozenset(item.path for item in confirmations),
                monotonic() + PREVIEW_SECONDS,
            )
            if len(self.pending) > MAX_PREVIEWS:
                self.pending.popitem(last=False)
        return Preview(
            token=token,
            plan=plan,
            campaign_goal=context.campaign_goal if plan.campaign_id else None,
            weekly_planned_minutes=dict(weekly),
            weekly_budget_minutes=len(context.schedule.days) * context.schedule.session_minutes,
            daily_budget_minutes=context.schedule.session_minutes,
            resource_names={key: item.name for key, item in resources.items()},
            template_names={item.id: item.name for item in templates},
            confirmations=confirmations,
        )

    def commit(self, token: UUID, confirmations: list[str]) -> SavedPlan:
        planner = self.planner
        plan_id = uuid4()
        receipts = self.receipts
        approval_digest = hashlib.sha256(json.dumps(sorted(confirmations)).encode()).digest()
        with planner.engine.begin() as connection:
            # The first write serializes commits and locks the current assignment context.
            claimed = connection.execute(
                insert(receipts)
                .values(token=token, plan_id=plan_id, approval_digest=approval_digest)
                .on_conflict_do_nothing(index_elements=["token"])
                .returning(receipts.c.plan_id)
            ).scalar_one_or_none()
            if claimed is None:
                receipt = connection.execute(
                    receipts.select().where(receipts.c.token == token)
                ).one()
                if receipt.approval_digest != approval_digest:
                    raise PlannerConflict("This preview was saved with different confirmations.")
                heads = planner.store.plans
                head = connection.execute(heads.select().where(heads.c.id == receipt.plan_id)).one()
                plan = planner.store.read(connection, head.id, head.revision, head.status)
                context = planner._context(connection)
                return SavedPlan(
                    **plan.model_dump(),
                    id=head.id,
                    revision=head.revision,
                    campaign_goal=planner._campaign_goal(connection, plan.campaign_id),
                    warnings=warnings(plan, context.schedule, planner._resources(connection, plan)),
                )
            with self.lock:
                pending = self.pending.get(token)
            if pending is None or pending.expires <= monotonic():
                raise PlannerConflict("The preview expired. Preview the file and approve it again.")
            if (
                len(confirmations) != len(pending.confirmations)
                or set(confirmations) != pending.confirmations
            ):
                raise PlannerConflict("Confirm access for each listed assignment before saving.")
            _, _, current = self._assignment_context(connection, pending.plan)
            if current != pending.fingerprint:
                raise PlannerConflict(
                    "Settings or references changed. Preview the file and approve it again."
                )
            plan = pending.plan.model_copy(deep=True)
            selected = set(confirmations)
            for path, mission in mission_locations(plan):
                for index, exercise in enumerate(mission.exercises):
                    exercise.confirm_access = f"{path}/exercises/{index}/resource_id" in selected
            return planner.save_in_transaction(connection, plan, new_plan_id=plan_id)
