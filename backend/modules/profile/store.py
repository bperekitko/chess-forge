from uuid import UUID, uuid4

from sqlalchemy import Column, Connection, Engine, MetaData, Table, Uuid, select, update
from sqlalchemy.dialects.sqlite import insert

from backend.modules.profile.schema import (
    WEEKDAYS,
    CampaignConfiguration,
    Configuration,
    PlayerProfile,
    SavedConfiguration,
    TrainingSchedule,
)


class ConfigurationConflict(Exception):
    pass


class ProfileStore:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine
        metadata = MetaData()
        self.profiles = Table(
            "user_profile", metadata, Column("id", Uuid(), primary_key=True), autoload_with=engine
        )

        def owned_table(name: str) -> Table:
            return Table(
                name,
                metadata,
                Column("id", Uuid(), primary_key=True),
                Column("profile_id", Uuid(), nullable=False),
                autoload_with=engine,
            )

        self.availability = owned_table("training_availability")
        self.settings = owned_table("settings")
        self.campaigns = owned_table("campaign")

    def read(self, connection: Connection) -> SavedConfiguration | None:
        p, a, s, c = self.profiles, self.availability, self.settings, self.campaigns
        query = (
            select(
                p.c.display_name,
                p.c.chess_com_username,
                p.c.rating,
                a.c.weekday_mask,
                a.c.session_minutes,
                s.c.revision,
                c.c.active,
                c.c.goal,
                c.c.target_date,
                c.c.time_control,
            )
            .select_from(
                p.join(s, p.c.id == s.c.profile_id)
                .join(a, p.c.id == a.c.profile_id)
                .outerjoin(c, p.c.id == c.c.profile_id)
            )
            .where(s.c.onboarding_completed.is_(True))
        )
        row = connection.execute(query).one_or_none()
        if row is None:
            return None
        return SavedConfiguration(
            profile=PlayerProfile(
                display_name=row.display_name,
                chess_com_username=row.chess_com_username,
                rating=row.rating,
            ),
            schedule=TrainingSchedule(
                days=[day for i, day in enumerate(WEEKDAYS) if row.weekday_mask & (1 << i)],
                session_minutes=row.session_minutes,
            ),
            campaign=CampaignConfiguration(
                goal=row.goal,
                target_date=row.target_date,
                time_control=row.time_control,
            )
            if row.active
            else None,
            revision=row.revision,
        )

    def get(self) -> SavedConfiguration | None:
        with self.engine.connect() as connection:
            return self.read(connection)

    def create(self, data: Configuration) -> SavedConfiguration:
        with self.engine.begin() as connection:
            profile_id = uuid4()
            inserted = connection.execute(
                insert(self.profiles)
                .values(id=profile_id, slot=1, **data.profile.model_dump())
                .on_conflict_do_nothing(index_elements=["slot"])
                .returning(self.profiles.c.id)
            ).scalar_one_or_none()
            if inserted is None:
                saved = self.read(connection)
                if saved and saved.model_dump(exclude={"revision"}) == data.model_dump():
                    return saved
                raise ConfigurationConflict

            connection.execute(
                insert(self.availability).values(
                    id=uuid4(), profile_id=profile_id, **self.schedule_values(data.schedule)
                )
            )
            self.write_campaign(connection, profile_id, data.campaign)
            connection.execute(
                insert(self.settings).values(
                    id=uuid4(),
                    profile_id=profile_id,
                    onboarding_completed=True,
                    revision=1,
                )
            )
        return SavedConfiguration(**data.model_dump(), revision=1)

    def save(self, data: SavedConfiguration) -> SavedConfiguration:
        with self.engine.begin() as connection:
            # Write first so SQLite serializes the revision check with the transaction.
            profile_id = connection.execute(
                update(self.settings)
                .where(
                    self.settings.c.revision == data.revision,
                    self.settings.c.onboarding_completed.is_(True),
                )
                .values(revision=data.revision + 1)
                .returning(self.settings.c.profile_id)
            ).scalar_one_or_none()
            if profile_id is None:
                raise ConfigurationConflict
            connection.execute(
                update(self.profiles)
                .where(self.profiles.c.id == profile_id)
                .values(**data.profile.model_dump())
            )
            connection.execute(
                update(self.availability)
                .where(self.availability.c.profile_id == profile_id)
                .values(**self.schedule_values(data.schedule))
            )
            self.write_campaign(connection, profile_id, data.campaign)
        return data.model_copy(update={"revision": data.revision + 1})

    @staticmethod
    def schedule_values(schedule: TrainingSchedule) -> dict[str, int]:
        return {
            "weekday_mask": sum(1 << WEEKDAYS.index(day) for day in schedule.days),
            "session_minutes": schedule.session_minutes,
        }

    def write_campaign(
        self,
        connection: Connection,
        profile_id: UUID,
        campaign: CampaignConfiguration | None,
    ) -> None:
        table = self.campaigns
        if campaign is None:
            connection.execute(
                update(table).where(table.c.profile_id == profile_id).values(active=False)
            )
            return
        values = campaign.model_dump()
        connection.execute(
            insert(table)
            .values(id=uuid4(), profile_id=profile_id, active=True, **values)
            .on_conflict_do_update(index_elements=["profile_id"], set_={"active": True, **values})
        )
