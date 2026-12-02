from uuid import UUID

from backend.modules.library.models import Resource, ResourceInput


def built_in(resource_id: str, **fields: str) -> Resource:
    definition = ResourceInput.model_validate({"resource_type": "platform", **fields})
    return Resource(
        **definition.model_dump(), id=UUID(resource_id), origin="built_in", archived=False
    )


CATALOGUE = (
    built_in(
        "03319b77-a09e-5b3b-b6d5-993c019e6b30",
        name="Lichess Puzzles",
        description="Solve tactical puzzles from real games and practice selected themes.",
        category="Tactics",
        url="https://lichess.org/training",
        access_model="free",
        availability="available",
    ),
    built_in(
        "820585ee-bde8-5a75-837a-7f03c69b051b",
        name="Lichess Practice",
        description="Practice guided checkmates, tactics and endgames on an interactive board.",
        category="Endgames",
        url="https://lichess.org/practice",
        access_model="free",
        availability="available",
    ),
    built_in(
        "4a64ad8f-1731-5776-8cee-e10f0ef1fea7",
        name="Chess.com Puzzles",
        description="Solve tactical puzzles. Basic access is limited and Premium expands access.",
        category="Tactics",
        url="https://www.chess.com/puzzles",
        access_model="partial",
    ),
    built_in(
        "0010f68c-ea9f-55e1-9627-a3424f21aced",
        name="Chess.com Lessons",
        description="Follow interactive chess lessons. Basic members have a limited selection.",
        category="General",
        url="https://www.chess.com/lessons",
        access_model="partial",
    ),
    built_in(
        "f99e6e6b-80c8-569f-ab72-5b1ba9eea279",
        name="ChessTempo",
        description=("Train tactics, endgames and openings. Paid memberships expand access."),
        category="Tactics",
        url="https://chesstempo.com/",
        access_model="partial",
    ),
    built_in(
        "5f45b312-f09c-5a15-a8f7-dcf4d196eb5e",
        name="Chessable",
        description=(
            "Browse interactive courses from Chessable through Chess.com Courses. "
            "Includes free starter material and paid courses."
        ),
        category="General",
        url="https://www.chess.com/courses",
        access_model="partial",
    ),
)
