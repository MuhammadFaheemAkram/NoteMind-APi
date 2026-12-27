from fastapi import APIRouter, Request, status

from app.api.deps import CurrentUser, Db
from app.api.routes.auth import TOO_MANY
from app.api.routes.notes import Service as Notes
from app.schemas.auth import AskMyNotesRequest, DeleteAccountRequest, UserOut
from app.schemas.errors import ErrorResponse
from app.services.auth_service import AuthService
from app.services.rate_limit import LoginLimit

router = APIRouter(
    prefix="/me",
    tags=["Accounts"],
    responses={503: {"model": ErrorResponse, "description": "No database (`UNAVAILABLE`)."}},
)


@router.get("")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.put("/ask-my-notes")
async def ask_my_notes(body: AskMyNotesRequest, user: CurrentUser, notes: Notes) -> UserOut:
    """
    On: Gemini gets all notes of this account, now and after every change, to prepare them for
    questions. Off: the notes stay, but what was prepared and all saved answers are deleted.
    """
    await notes.ask_my_notes(user, body.on)
    return UserOut.model_validate(user)


@router.post(
    "/delete",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        422: {
            "model": ErrorResponse,
            "description": "The password is wrong (`WRONG_PASSWORD`), or a field is invalid.",
        },
        429: TOO_MANY,
    },
)
async def delete_account(
    body: DeleteAccountRequest, request: Request, user: CurrentUser, db: Db
) -> None:
    """Delete the account and everything in it, at once. It can't be undone."""
    limit: LoginLimit = request.app.state.login_limit
    limit.check_email(user.email)
    await AuthService(db).delete_account(user, body.password)
