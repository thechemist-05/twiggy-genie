"""Users, credentials, profiles and addresses."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.domain.allergens import is_verifiable
from app.domain.enums import Diet, TokenPurpose, UserKind
from app.domain.geo import CITY_CENTRES
from app.errors import DomainError, ErrorCode
from app.models import Address, AuthToken, User, UserAllergen, UserProfile
from app.repositories import users
from app.schemas import (
    AddressInput,
    AddressView,
    EvalTokenRequest,
    ProfileUpdate,
    ProfileView,
    RegisterRequest,
    SessionToken,
)
from app.security import digest, hash_password, new_secret, verify_password


@dataclass(frozen=True)
class Principal:
    """The authenticated user, always resolved from a verified token."""

    user_id: uuid.UUID
    token_id: uuid.UUID | None
    diet: Diet
    allergens: frozenset[str]
    city: str
    default_budget: int | None


def _issue_token(
    session: Session, user_id: uuid.UUID, purpose: TokenPurpose, hours: int, now: datetime
) -> SessionToken:
    token, expires_at = new_secret("twg"), now + timedelta(hours=hours)
    session.add(
        AuthToken(user_id=user_id, token_hash=digest(token), purpose=purpose, expires_at=expires_at)
    )
    return SessionToken(token=token, expires_at=expires_at)


def _build_address(user_id: uuid.UUID, data: AddressInput, *, is_default: bool) -> Address:
    centre = CITY_CENTRES[data.city]
    return Address(
        user_id=user_id,
        label=data.label,
        line1=data.line1,
        city=data.city,
        lat=centre[0] if data.lat is None else data.lat,
        lng=centre[1] if data.lng is None else data.lng,
        location_approximate=data.lat is None,
        is_default=is_default,
    )


def create_evaluation_user(session: Session, data: EvalTokenRequest, now: datetime) -> str:
    """A new user every time, with a default address at the centre of the requested city."""
    user = User(kind=UserKind.EVALUATION)
    session.add(user)
    session.flush()
    session.add(
        UserProfile(user_id=user.id, city=data.city, diet=data.diet, default_budget=data.budget)
    )
    session.add_all(UserAllergen(user_id=user.id, code=code) for code in data.allergens)
    centre = AddressInput(line1=f"{data.city} city centre", city=data.city)
    session.add(_build_address(user.id, centre, is_default=True))
    hours = get_settings().evaluation_token_hours
    return _issue_token(session, user.id, TokenPurpose.EVALUATION, hours, now).token


def register(session: Session, data: RegisterRequest, now: datetime) -> SessionToken:
    user = User(
        kind=UserKind.REGISTERED,
        email=data.email.lower(),
        password_hash=hash_password(data.password),
    )
    try:
        with session.begin_nested():
            session.add(user)
    except IntegrityError as exc:
        raise DomainError(ErrorCode.EMAIL_TAKEN, "An account with this email exists.") from exc
    session.add(
        UserProfile(
            user_id=user.id,
            name=data.name,
            city=data.city,
            diet=data.diet,
            default_budget=data.default_budget,
        )
    )
    session.add_all(UserAllergen(user_id=user.id, code=code) for code in data.allergens)
    if data.address:
        session.add(_build_address(user.id, data.address, is_default=True))
    hours = get_settings().session_token_hours
    return _issue_token(session, user.id, TokenPurpose.SESSION, hours, now)


def login(session: Session, email: str, password: str, now: datetime) -> SessionToken:
    user = users.by_email(session, email.lower())
    if not verify_password(password, user.password_hash if user else None) or user is None:
        raise DomainError(ErrorCode.UNAUTHENTICATED, "The email or password is wrong.")
    hours = get_settings().session_token_hours
    return _issue_token(session, user.id, TokenPurpose.SESSION, hours, now)


def authenticate(session: Session, token: str, now: datetime) -> Principal:
    found = users.token_and_profile(session, digest(token), now)
    if found is None:
        raise DomainError(
            ErrorCode.UNAUTHENTICATED, "The token is missing, unknown, expired or revoked."
        )
    record, profile = found
    return _principal(session, profile, record.id)


def customer(session: Session, user_id: uuid.UUID) -> Principal:
    """The person an order belongs to, when the server itself acts on it. Holds no token."""
    return _principal(session, users.profile(session, user_id), None)


def _principal(session: Session, profile: UserProfile, token_id: uuid.UUID | None) -> Principal:
    return Principal(
        user_id=profile.user_id,
        token_id=token_id,
        diet=profile.diet,
        allergens=frozenset(users.allergens(session, profile.user_id)),
        city=profile.city,
        default_budget=profile.default_budget,
    )


def logout(session: Session, who: Principal, now: datetime) -> None:
    if who.token_id:
        users.revoke_token(session, who.token_id, now)


def address_view(address: Address) -> AddressView:
    return AddressView.model_validate(address, from_attributes=True)


def get_profile(session: Session, who: Principal) -> ProfileView:
    profile = users.profile(session, who.user_id)
    allergens = users.allergens(session, who.user_id)
    return ProfileView(
        email=profile.user.email,
        name=profile.name,
        city=profile.city,
        diet=profile.diet,
        allergens=allergens,
        unverifiable_allergens=[code for code in allergens if not is_verifiable(code)],
        default_budget=profile.default_budget,
        addresses=[address_view(a) for a in users.addresses(session, who.user_id)],
    )


def update_profile(session: Session, who: Principal, data: ProfileUpdate) -> ProfileView:
    sent = data.model_dump(exclude_unset=True)
    for required in ("city", "diet", "allergens"):
        if required in sent and sent[required] is None:
            raise DomainError(ErrorCode.VALIDATION, f"{required} cannot be null.")
    users.lock(session, who.user_id)
    codes = sent.pop("allergens", None)
    if codes is not None:
        users.replace_allergens(session, who.user_id, codes)
    profile = users.profile(session, who.user_id)
    for field, value in sent.items():
        setattr(profile, field, value)
    session.flush()
    return get_profile(session, who)


def add_address(session: Session, who: Principal, data: AddressInput) -> AddressView:
    users.lock(session, who.user_id)
    make_default = data.is_default or users.default_address(session, who.user_id) is None
    if make_default:
        users.clear_default(session, who.user_id)
    address = _build_address(who.user_id, data, is_default=make_default)
    session.add(address)
    session.flush()
    return address_view(address)


def _owned_address(session: Session, who: Principal, address_id: uuid.UUID) -> Address:
    address = users.address(session, who.user_id, address_id)
    if address is None:
        raise DomainError(ErrorCode.NOT_FOUND, "No such address.")
    return address


def make_default_address(session: Session, who: Principal, address_id: uuid.UUID) -> AddressView:
    users.lock(session, who.user_id)
    address = _owned_address(session, who, address_id)
    users.clear_default(session, who.user_id)
    session.refresh(address)
    address.is_default = True
    session.flush()
    return address_view(address)


def remove_address(session: Session, who: Principal, address_id: uuid.UUID, now: datetime) -> None:
    users.lock(session, who.user_id)
    address = _owned_address(session, who, address_id)
    address.deleted_at, address.is_default = now, False


def delivery_address(
    session: Session, who: Principal, address_id: uuid.UUID | None = None
) -> Address | None:
    if address_id is not None:
        return _owned_address(session, who, address_id)
    return users.default_address(session, who.user_id)
