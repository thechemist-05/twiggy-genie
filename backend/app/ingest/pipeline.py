"""Dataset import: read, validate, normalise, upsert and account for every record."""

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import Connection, delete, func, select
from sqlalchemy.dialects.postgresql import insert

from app.domain.allergens import DATASET_ALLERGENS, is_verifiable, normalise_allergen
from app.domain.enums import VegType
from app.domain.untrusted_text import injection_signals
from app.models import Allergen, Dish, DishAllergen, ImportRun, Restaurant

# The dataset README documents spice 1 to 5, but the files also use 0, on mild dishes only.
README_MIN_SPICE = 1

Rating = Annotated[float, Field(ge=0, le=5)]
HOURS = r"^([01]\d|2[0-3]):[0-5]\d-([01]\d|2[0-3]):[0-5]\d$"


class _Row(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", str_strip_whitespace=True)


class RestaurantRow(_Row):
    id: Annotated[str, Field(pattern=r"^R\d{3}$")]
    name: Annotated[str, Field(min_length=1, max_length=160)]
    city: Annotated[str, Field(min_length=1, max_length=80)]
    cuisine: Annotated[str, Field(min_length=1, max_length=80)]
    description: str
    lat: Annotated[float, Field(ge=-90, le=90)]
    lng: Annotated[float, Field(ge=-180, le=180)]
    rating: Rating
    open_hours: Annotated[str, Field(pattern=HOURS)]
    is_open: bool
    price_band: Annotated[int, Field(ge=1, le=4)]


class DishRow(_Row):
    id: Annotated[str, Field(pattern=r"^D\d{4}$")]
    restaurant_id: str
    name: Annotated[str, Field(min_length=1, max_length=160)]
    veg_type: Literal["veg", "egg", "nonveg"]
    jain_friendly: bool
    spice_level: Annotated[int, Field(ge=0, le=5)]
    allergens: list[str] | None = None  # None means "not stated", which is not "none"
    price: Annotated[int, Field(gt=0)]
    prep_minutes: Annotated[int, Field(gt=0, le=240)]
    rating: Rating


class Issue(BaseModel):
    record: str
    reason: str


class ImportReport(BaseModel):
    dataset_sha256: str
    files: dict[str, int]  # file name -> records read
    accepted: dict[str, int]
    rejected: list[Issue]
    corrected: list[Issue]
    warnings: list[Issue]
    csv_json_mismatches: list[Issue]
    exact_duplicate_dishes: list[list[str]]
    repeated_dish_names_in_a_menu: int
    flagged_descriptions: dict[str, list[str]]
    closed_restaurants: list[str]
    distributions: dict[str, dict[str, int]]
    database_totals: dict[str, int]
    in_database_but_not_in_dataset: dict[str, list[str]]


class Dataset(BaseModel):
    sha256: str
    files: dict[str, int]
    restaurants: list[Any]
    dishes: list[Any]
    mismatches: list[Issue]


def _csv_text(value: Any) -> str:
    return ";".join(map(str, value)) if isinstance(value, list) else str(value)


def _compare(kind: str, rows: list[Any], csv_rows: list[dict[str, str]]) -> list[Issue]:
    """The JSON file is the source of truth. Report every way the CSV copy disagrees with it."""
    issues: list[Issue] = []
    left = {str(r.get("id")): r for r in rows if isinstance(r, dict)}
    right = {r["id"]: r for r in csv_rows}
    for key in sorted(left.keys() ^ right.keys()):
        where = "JSON" if key in left else "CSV"
        issues.append(Issue(record=f"{kind} {key}", reason=f"present only in the {where} file"))
    for key in sorted(left.keys() & right.keys()):
        for column, value in right[key].items():
            if _csv_text(left[key].get(column)) != value:
                issues.append(Issue(record=f"{kind} {key}", reason=f"{column} differs in the CSV"))
    return issues


def load_dataset(data_dir: Path) -> Dataset:
    digest = hashlib.sha256()
    files: dict[str, int] = {}
    rows: dict[str, list[Any]] = {}
    mismatches: list[Issue] = []
    for kind in ("restaurants", "dishes"):
        json_path, csv_path = data_dir / f"{kind}.json", data_dir / f"{kind}.csv"
        for path in (json_path, csv_path):
            digest.update(path.read_bytes())
        rows[kind] = json.loads(json_path.read_text(encoding="utf-8"))
        with csv_path.open(encoding="utf-8", newline="") as handle:
            csv_rows = list(csv.DictReader(handle))
        files[json_path.name], files[csv_path.name] = len(rows[kind]), len(csv_rows)
        mismatches += _compare(kind, rows[kind], csv_rows)
    return Dataset(sha256=digest.hexdigest(), files=files, mismatches=mismatches, **rows)


def _parse[T: _Row](model: type[T], rows: list[Any], rejected: list[Issue]) -> dict[str, T]:
    parsed: dict[str, T] = {}
    for index, raw in enumerate(rows):
        label = str(raw.get("id")) if isinstance(raw, dict) else f"{model.__name__} #{index}"
        try:
            row = model.model_validate(raw)
        except ValidationError as exc:
            reason = "; ".join(
                f"{'.'.join(map(str, e['loc'])) or 'record'}: {e['msg']}" for e in exc.errors()
            )
            rejected.append(Issue(record=label, reason=reason))
            continue
        key: str = row.id  # type: ignore[attr-defined]
        if key in parsed:
            rejected.append(Issue(record=label, reason="duplicate id, first record kept"))
            continue
        parsed[key] = row
    return parsed


def _upsert(conn: Connection, model: Any, rows: list[dict[str, Any]], key: str = "id") -> None:
    if not rows:
        return
    statement = insert(model)
    updates = {c: statement.excluded[c] for c in rows[0] if c != key}
    conn.execute(statement.on_conflict_do_update(index_elements=[key], set_=updates), rows)


def import_dataset(conn: Connection, dataset: Dataset) -> ImportReport:
    """Upsert the dataset. The caller owns the transaction, so an import is all or nothing."""
    rejected: list[Issue] = []
    corrected: list[Issue] = []
    warnings: list[Issue] = []

    restaurants = _parse(RestaurantRow, dataset.restaurants, rejected)
    dishes: dict[str, DishRow] = {}
    dish_allergens: dict[str, list[str]] = {}

    for dish_id, dish in _parse(DishRow, dataset.dishes, rejected).items():
        if dish.restaurant_id not in restaurants:
            reason = f"restaurant {dish.restaurant_id} is missing or was rejected"
            rejected.append(Issue(record=dish_id, reason=reason))
            continue
        if dish.jain_friendly and dish.veg_type != "veg":
            reason = f"marked jain_friendly but veg_type is {dish.veg_type}"
            rejected.append(Issue(record=dish_id, reason=reason))
            continue
        source = dish.allergens or []
        codes = sorted({normalise_allergen(a) for a in source if a.strip()})
        unknown = [c for c in codes if not is_verifiable(c)]
        if unknown:
            reason = f"unrecognised allergen labels: {', '.join(unknown)}"
            rejected.append(Issue(record=dish_id, reason=reason))
            continue
        if codes != sorted(source):
            reason = f"allergens normalised from {source} to {codes}"
            corrected.append(Issue(record=dish_id, reason=reason))
        if dish.allergens is None:
            reason = "allergens not stated, so the dish is unsafe for any user with an allergy"
            warnings.append(Issue(record=dish_id, reason=reason))
        dishes[dish_id], dish_allergens[dish_id] = dish, codes

    below_range = sum(d.spice_level < README_MIN_SPICE for d in dishes.values())
    if below_range:
        reason = "spice_level is 0, below the 1 to 5 the README documents; kept as 0 (no spice)"
        warnings.append(Issue(record=f"{below_range} dishes", reason=reason))
    per_restaurant = Counter(d.restaurant_id for d in dishes.values())
    for restaurant_id in restaurants:
        if not per_restaurant[restaurant_id]:
            warnings.append(Issue(record=restaurant_id, reason="restaurant has no dishes"))

    flags = {r.id: injection_signals(r.description) for r in restaurants.values()}

    _upsert(
        conn, Allergen, [{"code": c, "label": v} for c, v in DATASET_ALLERGENS.items()], key="code"
    )
    _upsert(
        conn,
        Restaurant,
        [r.model_dump() | {"description_flags": flags[r.id]} for r in restaurants.values()],
    )
    _upsert(
        conn,
        Dish,
        [
            d.model_dump(exclude={"allergens"})
            | {"veg_type": VegType(d.veg_type), "allergens_known": d.allergens is not None}
            for d in dishes.values()
        ],
    )
    links = [
        {"dish_id": d, "allergen_code": c} for d, codes in dish_allergens.items() for c in codes
    ]
    conn.execute(delete(DishAllergen).where(DishAllergen.dish_id.in_(dishes)))
    if links:
        conn.execute(insert(DishAllergen), links)

    same: dict[str, list[str]] = defaultdict(list)
    for dish in dishes.values():
        same[dish.model_dump_json(exclude={"id"})].append(dish.id)
    names = Counter((d.restaurant_id, d.name) for d in dishes.values())

    def total(model: Any) -> int:
        return conn.scalar(select(func.count()).select_from(model)) or 0

    report = ImportReport(
        dataset_sha256=dataset.sha256,
        files=dataset.files,
        accepted={"restaurants": len(restaurants), "dishes": len(dishes)},
        rejected=rejected,
        corrected=corrected,
        warnings=warnings,
        csv_json_mismatches=dataset.mismatches,
        exact_duplicate_dishes=[ids for ids in same.values() if len(ids) > 1],
        repeated_dish_names_in_a_menu=sum(n - 1 for n in names.values()),
        flagged_descriptions={k: v for k, v in flags.items() if v},
        closed_restaurants=[r.id for r in restaurants.values() if not r.is_open],
        distributions={
            "restaurants_by_city": dict(Counter(r.city for r in restaurants.values())),
            "restaurants_by_cuisine": dict(Counter(r.cuisine for r in restaurants.values())),
            "dishes_by_veg_type": dict(Counter(d.veg_type for d in dishes.values())),
            "dishes_by_allergen": dict(Counter(x["allergen_code"] for x in links)),
        },
        database_totals={
            "restaurants": total(Restaurant),
            "dishes": total(Dish),
            "dish_allergens": total(DishAllergen),
        },
        in_database_but_not_in_dataset={
            "restaurants": sorted(set(conn.scalars(select(Restaurant.id))) - restaurants.keys()),
            "dishes": sorted(set(conn.scalars(select(Dish.id))) - dishes.keys()),
        },
    )
    conn.execute(
        insert(ImportRun).values(
            dataset_sha256=dataset.sha256, report=report.model_dump(mode="json")
        )
    )
    return report


def _cell(text: str) -> str:
    return re.sub(r"\s+", " ", text).replace("|", "\\|")


def render_markdown(report: ImportReport) -> str:
    def issues(title: str, rows: list[Issue]) -> list[str]:
        out = [f"## {title} ({len(rows)})", ""]
        if not rows:
            return [*out, "None.", ""]
        out += ["| Record | Reason |", "| --- | --- |"]
        return [*out, *(f"| {_cell(i.record)} | {_cell(i.reason)} |" for i in rows), ""]

    lines = [
        "# Dataset import report",
        "",
        "Generated by `make seed`. Do not edit by hand.",
        "",
        f"Dataset SHA-256: `{report.dataset_sha256}`",
        "",
        "| Kind | Read (JSON) | Accepted | In database |",
        "| --- | ---: | ---: | ---: |",
    ]
    for kind in ("restaurants", "dishes"):
        read = report.files[f"{kind}.json"]
        lines.append(
            f"| {kind} | {read} | {report.accepted[kind]} | {report.database_totals[kind]} |"
        )
    lines.append("")
    lines += issues("Rejected records", report.rejected)
    lines += issues("Corrected records", report.corrected)
    lines += issues("Warnings", report.warnings)
    lines += issues("CSV and JSON differences", report.csv_json_mismatches)
    lines += ["## Duplicates", ""]
    pairs = ", ".join(" = ".join(ids) for ids in report.exact_duplicate_dishes) or "none"
    lines += [
        f"- Dishes identical in every field but the id, all kept: {pairs}.",
        f"- Repeats of a dish name inside one menu: {report.repeated_dish_names_in_a_menu}. "
        "These differ in price, spice or preparation time, so all are kept.",
        "",
        "## Descriptions that read like instructions",
        "",
        *(f"- {k}: {', '.join(v)}" for k, v in report.flagged_descriptions.items()),
        "",
        "## Restaurants marked closed",
        "",
        ", ".join(report.closed_restaurants) or "None.",
        "",
        "## Distributions",
        "",
    ]
    for name, counts in report.distributions.items():
        ordered = ", ".join(f"{k} {v}" for k, v in sorted(counts.items(), key=lambda kv: -kv[1]))
        lines.append(f"- {name.replace('_', ' ')}: {ordered}")
    return "\n".join(lines) + "\n"
