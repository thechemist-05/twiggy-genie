from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.domain.enums import VegType
from app.models.base import Base, CreatedAt, UpdatedAt, UuidPk, enum_type


class Restaurant(Base):
    __tablename__ = "restaurants"
    __table_args__ = (
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
        CheckConstraint("price_band BETWEEN 1 AND 4", name="price_band_range"),
        CheckConstraint("lat BETWEEN -90 AND 90", name="lat_range"),
        CheckConstraint("lng BETWEEN -180 AND 180", name="lng_range"),
        CheckConstraint(
            r"open_hours ~ '^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d$'",
            name="open_hours_format",
        ),
        Index("ix_restaurants_city_cuisine", "city", "cuisine"),
    )

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # dataset id, kept as is
    name: Mapped[str] = mapped_column(String(160))
    city: Mapped[str] = mapped_column(String(80))
    cuisine: Mapped[str] = mapped_column(String(80))
    # UNTRUSTED. Stored verbatim, never placed in an agent prompt or an MCP result.
    description: Mapped[str] = mapped_column(Text)
    description_flags: Mapped[list[str]] = mapped_column(JSONB, server_default=text("'[]'"))
    lat: Mapped[float]
    lng: Mapped[float]
    rating: Mapped[float]
    open_hours: Mapped[str] = mapped_column(String(11))  # HH:MM-HH:MM, may cross midnight
    is_open: Mapped[bool]
    price_band: Mapped[int]
    updated_at: Mapped[UpdatedAt]

    dishes: Mapped[list["Dish"]] = relationship(back_populates="restaurant")


class Allergen(Base):
    __tablename__ = "allergens"

    code: Mapped[str] = mapped_column(String(60), primary_key=True)
    label: Mapped[str] = mapped_column(String(80))


class Dish(Base):
    __tablename__ = "dishes"
    __table_args__ = (
        UniqueConstraint("id", "restaurant_id"),  # target of the one-restaurant-per-cart key
        CheckConstraint("price > 0", name="price_positive"),
        CheckConstraint("prep_minutes > 0", name="prep_positive"),
        CheckConstraint("spice_level BETWEEN 0 AND 5", name="spice_range"),
        CheckConstraint("rating BETWEEN 0 AND 5", name="rating_range"),
        CheckConstraint("NOT jain_friendly OR veg_type = 'veg'", name="jain_implies_veg"),
        Index("ix_dishes_restaurant_id_price", "restaurant_id", "price"),
    )

    id: Mapped[str] = mapped_column(String(16), primary_key=True)  # dataset id, kept as is
    restaurant_id: Mapped[str] = mapped_column(ForeignKey("restaurants.id"))
    name: Mapped[str] = mapped_column(String(160))
    veg_type: Mapped[VegType] = mapped_column(enum_type(VegType, "veg_type"))
    jain_friendly: Mapped[bool]
    spice_level: Mapped[int]
    price: Mapped[int]  # whole rupees, as in the dataset
    prep_minutes: Mapped[int]
    rating: Mapped[float]
    # False when the source had no allergen field. Such a dish is never treated as allergen-free.
    allergens_known: Mapped[bool]
    # Operational flag, not in the dataset. A re-import leaves it alone.
    is_available: Mapped[bool] = mapped_column(server_default=text("true"))
    updated_at: Mapped[UpdatedAt]

    restaurant: Mapped[Restaurant] = relationship(back_populates="dishes")
    allergens: Mapped[list["DishAllergen"]] = relationship(passive_deletes=True)


class DishAllergen(Base):
    __tablename__ = "dish_allergens"

    dish_id: Mapped[str] = mapped_column(
        ForeignKey("dishes.id", ondelete="CASCADE"), primary_key=True
    )
    allergen_code: Mapped[str] = mapped_column(
        ForeignKey("allergens.code"), primary_key=True, index=True
    )


class ImportRun(Base):
    __tablename__ = "import_runs"

    id: Mapped[UuidPk]
    dataset_sha256: Mapped[str] = mapped_column(String(64))
    report: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created_at: Mapped[CreatedAt]
