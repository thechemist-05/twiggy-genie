"""Fixed messages about money and orders. The model does not write these, so they are always
complete and always correct."""

from typing import Any

from app.domain.hours import spoken


def preview_text(preview: dict[str, Any], hinglish: bool) -> str:
    items = "\n".join(
        f"- {i['quantity']} × {i['name']}: ₹{i['line_total']}" for i in preview["items"]
    )
    charges = "".join(f"\n- {c['label']}: ₹{c['amount']}" for c in preview["charges"])
    address = preview["delivery_address"]
    later = preview["deliver_at"]
    changes = preview["changes_order_id"]
    title = "Changed pre-order" if changes else "Pre-order preview" if later else "Order preview"
    lines = [
        f"**{title}: {preview['restaurant']['name']}**",
        "",
        items + charges,
        "",
        f"**Total: ₹{preview['total']}**",
        "",
        f"Deliver to: {address['line1']}, {address['city']}  ",
        f"Scheduled for: **{spoken(later)}**, India time"
        if later
        else f"Estimated delivery: {preview['eta_minutes']} minutes",
    ]
    if preview["allergens_avoided"]:
        avoided = ", ".join(a.replace("_", " ") for a in preview["allergens_avoided"])
        lines += ["", f"Checked for your allergies: {avoided}"]
    lines += [f"\n{w['message']}" for w in preview["warnings"]]
    ask = (
        "Order place kar doon? Confirm karne ke liye **haan, order kar do** boliye."
        if hinglish
        else "Shall I place this order? Say **yes, place the order** to confirm."
    )
    return "\n".join([*lines, "", ask])


def ask_again_text(total: int, hinglish: bool) -> str:
    if hinglish:
        return (
            f"Abhi order place nahi hua hai. Total **₹{total}** hai, isliye ek baar aur confirm "
            "kijiye: **haan, order kar do**."
        )
    return (
        f"This order is not placed yet. The total is **₹{total}**, which is high enough that "
        "I need to ask twice. Say **yes, place the order** once more to confirm."
    )


def placed_text(order: dict[str, Any], hinglish: bool) -> str:
    items = ", ".join(f"{i['quantity']} × {i['name']}" for i in order["items"])
    name, total, eta = order["restaurant_name"], order["total"], order["eta_minutes"]
    if order["is_preorder"]:
        at = spoken(order["scheduled_for"])
        start = (
            f"Pre-order schedule ho gaya! **{name}** se {items}. Total ₹{total}. Delivery {at}."
            if hinglish
            else f"Pre-order scheduled with **{name}**: {items}. The total is ₹{total}, and it "
            f"should arrive on {at}. You can change or cancel it under Orders."
        )
        return f"{start}\n\nOrder ID: `{order['order_id']}`"
    if hinglish:
        return (
            f"Order place ho gaya! **{name}** se {items}. Total ₹{total}, lagbhag {eta} minute "
            f"mein pahunch jayega.\n\nOrder ID: `{order['order_id']}`"
        )
    return (
        f"Order placed with **{name}**: {items}. The total is ₹{total} and it should arrive in "
        f"about {eta} minutes.\n\nOrder ID: `{order['order_id']}`"
    )


def refused_text(message: str, hinglish: bool) -> str:
    start = "Order place nahi hua." if hinglish else "The order was not placed."
    return f"{start} {message}"


def tool_label(name: str) -> str:
    return {
        "search_restaurants": "Searching restaurants",
        "get_menu": "Reading the menu",
        "add_to_cart": "Updating your cart",
        "view_cart": "Checking your cart",
        "preview_order": "Preparing the order preview",
        "place_order": "Placing your approved order",
        "track_order": "Tracking your order",
        "cancel_order": "Cancelling your order",
        "remember_constraints": "Noting your preferences",
    }.get(name, "Working")


def tool_summary(name: str, result: dict[str, Any], failed: bool) -> str:
    """One plain line about what a tool call did."""
    if failed:
        error = result.get("error", {})
        return str(error.get("message", "That did not work."))
    if name == "search_restaurants":
        count = result["total_restaurants"]
        return f"Found {count} matching restaurant{'' if count == 1 else 's'} in {result['city']}"
    if name == "get_menu":
        good = sum(d["suitable_for_you"] for d in result["dishes"])
        return f"{result['restaurant']['name']}: {good} of {len(result['dishes'])} dishes suit you"
    if name in ("add_to_cart", "view_cart"):
        count = sum(i["quantity"] for i in result["items"])
        return f"{count} item{'' if count == 1 else 's'} in your cart, ₹{result['total']}"
    if name == "preview_order":
        if result["deliver_at"]:
            return f"Total ₹{result['total']}, for {spoken(result['deliver_at'])}"
        return f"Total ₹{result['total']}, about {result['eta_minutes']} minutes"
    if name == "place_order":
        return "Order placed" if result["status"] == "placed" else "Needs a second confirmation"
    if name in ("track_order", "cancel_order"):
        return f"Order is {str(result['status']).replace('_', ' ').lower()}"
    return "Noted"
