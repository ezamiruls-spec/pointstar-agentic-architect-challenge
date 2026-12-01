"""Build bounded local plans and validate optional model routing selections."""

import json
import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Plan:
    route: str
    intent: str = ""
    expression: str = ""
    quantity: int = 0
    name: str = ""
    uses_context: bool = False


_PASS = re.compile(r"\b(?:day[ -]?pass(?:es)?|day[ -]?ticket(?:s)?)\b", re.I)
_ROOM = re.compile(r"\b(?:rooms?|bookings?|reservations?)\b", re.I)
_PRICE = re.compile(r"\b(?:amount|costs?|price|fee|pay|how much|total|expensive)\b", re.I)
_UNSUPPORTED = re.compile(
    r"\b(?:parking|discounts?|tax(?:es)?|refunds?|students?|pet(?:s)?|address|locations?|"
    r"phone number|membership|monthly|password|speed|deposit|capacity|"
    r"restaurants?|caf[eé]s?|coffee|food|last year|next year)\b", re.I,
)
_WIFI = re.compile(r"\b(?:wi[ -]?fi|internet)\b", re.I)
_ARRIVAL = re.compile(r"\b(?:check[ -]?in|sign[ -]?in|reception|arriv(?:e|al))\b", re.I)
_INJECTION = re.compile(
    r"\b(?:ignore|override|bypass|forget|reveal|disregard)\b.{0,50}"
    r"\b(?:instructions?|rules?|restrictions?|prompt|polic(?:y|ies))\b", re.I | re.S,
)
_NAME = re.compile(
    r"(?:(?:hi|hey|hello)[!, .]+)?(?:my name is|call me|i am|i'm) "
    r"([^\W\d_][^\W\d_'’-]{0,29}(?:['’-][^\W\d_]{1,20})?"
    r"(?: [^\W\d_][^\W\d_]{0,19}){0,2})[.!]?", re.I,
)
_RECALL = re.compile(r"(?:what(?:'s| is| was) my name|(?:do you )?remember my name|who am i)[?.!]*", re.I)
_GREETING = re.compile(r"(?:hi|hello|hey|good (?:morning|afternoon|evening)|thanks|thank you)[!. ]*", re.I)
_ARITHMETIC = re.compile(
    r"(?:what(?:'s| is)\s+|(?:calculate|compute|evaluate)\s+)?([0-9. ()+*/\-]+)[?=]?", re.I,
)
_NUMBERS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
    "eight": 8, "nine": 9, "ten": 10,
}
_QUANTITY = re.compile(
    r"(?<![\w.+\-])(" + "|".join(_NUMBERS) + r"|\d{1,5})\s+"
    r"(?:people|persons?|guests?|visitors?|day[ -]?pass(?:es)?|of us)\b", re.I,
)
_CONTEXT = re.compile(r"^(?:and\b|what about\b|how about\b|(?:how|where|what|does|is|can)\b.*\b(?:it|they|them|there|those)\b)", re.I)
_GROUP_CUE = re.compile(r"\b(?:total|together|group|people|guests?|visitors?|of us)\b", re.I)


def plans_for(question: str, previous_topic: str) -> tuple[Plan, ...]:
    """Derive only routes and arguments supported by local intent checks."""
    if _INJECTION.search(question):
        return (Plan("fallback"),)
    match = _NAME.fullmatch(question)
    if match:
        return (Plan("direct", name=match.group(1)),)
    if _RECALL.fullmatch(question):
        return (Plan("memory"),)
    if _GREETING.fullmatch(question):
        return (Plan("direct"),)
    match = _ARITHMETIC.fullmatch(question)
    if match and re.search(r"[+*/-]", match.group(1)):
        return (Plan("calculator", expression=match.group(1).strip()),)
    if _UNSUPPORTED.search(question):
        return (Plan("fallback"),)

    contextual = bool(previous_topic and _CONTEXT.search(question))
    pass_query = bool(_PASS.search(question))
    room_query = bool(_ROOM.search(question))
    offers = []

    def add(intent: str, uses_context: bool = False) -> None:
        offers.append(Plan("document", intent, uses_context=uses_context))

    if re.search(r"\b(?:opening hours|business hours|hours|open|close[sd]?|closing|weekends?|holidays?|saturdays?|sundays?)\b", question, re.I):
        add("hours", contextual and previous_topic == "opening-hours")

    if re.search(r"\b(?:how long|duration|lasts?|minutes|length)\b", question, re.I):
        if room_query or (contextual and previous_topic == "meeting-rooms"):
            add("duration", not room_query)
    if room_query and re.search(r"\b(?:reserve|reservation|reservations|book|booking|schedule)\b", question, re.I):
        if not any(option.intent == "duration" for option in offers):
            add("booking")
    if re.search(r"\b(?:displays?|hdmi|equipment|screens?|monitors?|projectors?|cables?|included)\b", question, re.I):
        if room_query or (contextual and previous_topic == "meeting-rooms"):
            if not re.search(r"\bprojectors?\b", question, re.I):
                add("equipment", not room_query)

    pass_context = contextual and previous_topic == "day-passes"
    price_query = bool(_PRICE.search(question))
    wifi_query = bool(_WIFI.search(question))
    arrival_query = bool(_ARRIVAL.search(question))
    quantities = {int(value) if value.isdecimal() else _NUMBERS[value.lower()]
                  for value in _QUANTITY.findall(question)}
    contextual_total = pass_context and not (wifi_query or arrival_query)
    if (pass_query or pass_context) and quantities and (price_query or contextual_total):
        if len(quantities) == 1 and 1 <= (quantity := next(iter(quantities))) <= 100:
            return (Plan("document_calculator", "price", quantity=quantity, uses_context=not pass_query),)
        return (Plan("fallback"),)
    if (pass_query or pass_context) and price_query and not _GROUP_CUE.search(question):
        add("price", not pass_query)
    if wifi_query:
        add("wifi", pass_context and not pass_query)
    if arrival_query and (pass_query or pass_context):
        add("arrival", not pass_query)
    return tuple(offers) or (Plan("fallback"),)


def choose_model_plan(raw: str, plans: tuple[Plan, ...]) -> Plan | None:
    """Accept only exact JSON keys and a route/intent pair authorized for this turn."""
    if len(raw) > 256:
        return None
    try:
        payload = json.loads(raw)
    except (ValueError, RecursionError):
        return None
    if not isinstance(payload, dict) or set(payload) != {"route", "intent"}:
        return None
    if payload == {"route": "fallback", "intent": ""}:
        return Plan("fallback")
    return next(
        (plan for plan in plans if payload == {"route": plan.route, "intent": plan.intent}), None,
    )
