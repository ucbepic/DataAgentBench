"""Jev prompt templates, one per answer type.

Each template has three strings: the noul question's instructions and its
true/false criteria. Holes in braces are filled per query from criteria.json.
"""

import re
import string

FINAL_ANSWER_RULE = (
    "Judge only what agent_answer presents as its final answer. "
    "The parts of agent_answer that are not its final answer, such as its "
    "reasoning, explanations, notes, caveats, and intermediate results, must "
    "not affect the judgment."
)

COMMON = (
    "Decide whether agent_answer correctly answers question. " + FINAL_ANSWER_RULE
)

# Sentences shared by single_number, single_entity, and the fields of "fields".
NUMBER_RULE = "is {accepted_range}"
ENTITY_RULE = "has the same meaning as {gt_value} (the formats may differ)"

SET_RULE = (
    "The final answer has exactly {n_entities}, and its entities match the following entities "
    "one to one {order}, where matched entities have the same meaning (the formats may "
    "differ):\n{entities}"
)

TABLE_INSTRUCTIONS = (
    COMMON + " The final answer lists one or more items, each giving a single "
    "value for each of these fields: {field_list}."
)
ITEM_MATCH = (
    "In matched items, each field has the same meaning as the listed value "
    "(the formats may differ), or, for a number, is in the listed range:"
)
TABLE_FALSE = (
    "The final answer leaves out at least one of the listed items, adds an item "
    "that is not among them, or gets a field of a matched item wrong"
)

TEMPLATES = {
    "single_number": {
        "instructions": COMMON + " The final answer is a single {data_type}.",
        "true": "The final number " + NUMBER_RULE + ".",
        "false": "There is no final number, or the final number is not {accepted_range}.",
    },
    "single_entity": {
        "instructions": COMMON + " The final answer is a single {entity_type}.",
        "true": "The final answer " + ENTITY_RULE + ".",
        "false": (
            "The final answer is "
            "not {gt_value}."
        ),
    },
    # {field_list} and {field_rules} are built from the entry's "fields" by fill().
    "fields": {
        "instructions": COMMON + " The final answer gives a single value for each of these fields: {field_list}.",
        "true": "Every field is correct: {field_rules}",
        "false": "The final answer leaves out at least one field, or gets at least one field wrong.",
    },
    # {n_entities} and {entities} are built from the entry's "entities" by fill().
    "set": {
        "instructions": COMMON + " The final answer lists one or more entities, each a single {entity_type}.",
        "true": SET_RULE,
        "false": "The final answer leaves out at least one of the listed entities, or adds an entity that is not among them{order_false}.",
    },
    # A set plus one number field: the total count.
    "set_plus_count": {
        "instructions": (
            COMMON + " The final answer lists one or more entities, each a single "
            "{entity_type}, and gives the total count of the listed entities (a single {data_type})."
        ),
        "true": "The total count " + NUMBER_RULE + ". " + SET_RULE,
        "false": (
            "The final answer leaves out at least one of the listed entities, adds "
            "an entity that is not among them, or gives a wrong total count of the listed entities."
        ),
    },
    # A table is a set of items that all have the same fields. {field_list},
    # {n_items}, {items}, and {order} are built from the entry by fill().
    "table": {
        "instructions": TABLE_INSTRUCTIONS,
        "true": "The final answer has exactly {n_items}, and its items match the following items (one per table row) one to one {order}. " + ITEM_MATCH + "\n{items}",
        "false": TABLE_FALSE + "{order_false}.",
    },
    # Two different tables are both correct; {lists} holds both.
    "table_alternatives": {
        "instructions": TABLE_INSTRUCTIONS,
        "true": "The final answer has exactly {n_items}, and its items match the items of one of the following tables (one item per table row) one to one {order}. " + ITEM_MATCH + "\n{lists}",
        "false": "The final answer matches neither table: for each table, it leaves out at least one of its items, adds an item that is not among them, or gets a field of a matched item wrong.",
    },
    # Some items are required; the last place is a tie, and any one or more of
    # the tied items may fill it.
    "table_tied": {
        "instructions": TABLE_INSTRUCTIONS,
        "true": (
            "The final answer has all of the following {n_items} (one per table row), plus one or more "
            "items from the tied table below, and no other items. The items may be in "
            "any order. " + ITEM_MATCH + "\n{items}\nTied table:\n{tied}"
        ),
        "false": (
            "The final answer leaves out at least one of the required items, has no "
            "item from the tied table, adds an item that is in neither table, or gets "
            "a field of a matched item wrong."
        ),
    },
    "empty": {
        "instructions": COMMON,
        "true": "The final answer says that no {entity_type} qualifies.",
        "false": "The final answer names at least one {entity_type}, or does not say that none qualifies.",
    },
}


def holes_of(group):
    """Return the hole names a template uses, in sorted order."""
    names = set()
    for text in TEMPLATES[group].values():
        for _, field, _, _ in string.Formatter().parse(text):
            if field:
                names.add(field)
    return sorted(names)


def _field_holes(fields):
    """Turn a fields entry into the {field_list} and {field_rules} holes.

    Each field is either an entity ({"gt_value"}) or a number
    ({"data_type", "accepted_range"}), and reuses that template's sentence.
    """
    listed, rules = [], []
    for name, f in fields.items():
        if "accepted_range" in f:
            listed.append(f"the {name} (a single {f['data_type']})")
            rules.append(f"The {name} " + NUMBER_RULE.format(**f) + ".")
        else:
            listed.append(f"the {name}")
            rules.append(f"The {name} " + ENTITY_RULE.format(**f) + ".")
    return {"field_list": "; ".join(listed), "field_rules": " ".join(rules)}


def _set_holes(holes):
    """Turn a set entry's "entities" into the {n_entities} and {entities} holes."""
    entities = holes["entities"]
    out = {k: v for k, v in holes.items() if k not in ("entities", "count")}
    out.update(holes.get("count", {}))
    out.update(_order_holes(out.pop("ordered", False)))
    out["n_entities"] = _count(len(entities), "entity", "entities")
    out["entities"] = "\n".join(f"- {e}" for e in entities)
    return out


def _order_holes(ordered):
    if ordered:
        return {"order": "in the listed order", "order_false": ", or lists them in a different order"}
    return {"order": "in any order", "order_false": ""}


def _count(n, word, plural):
    return f"{n} " + (word if n == 1 else plural)


def _table_holes(holes):
    """Build the table holes from "fields" and "items" (or "alternatives", "tied")."""
    fields = holes["fields"]
    names = list(fields)
    listed = [
        f"the {name} (a single {spec['data_type']})" if "data_type" in spec else f"the {name}"
        for name, spec in fields.items()
    ]

    def lines(items):  # a Markdown table: the field names once, then one item per row
        for item in items:
            assert len(item) == len(names), item
        rows = [names, ["---"] * len(names)] + [[str(v).replace("|", "\\|") for v in item] for item in items]
        return "\n".join("| " + " | ".join(row) + " |" for row in rows)

    out = {"field_list": "; ".join(listed), **_order_holes(holes.get("ordered", False))}
    if "alternatives" in holes:
        alts = holes["alternatives"]
        assert len({len(a) for a in alts}) == 1
        out["n_items"] = _count(len(alts[0]), "item", "items")
        out["lists"] = "\n".join(f"Table {i}:\n" + lines(a) for i, a in enumerate(alts, 1))
    else:
        out["n_items"] = _count(len(holes["items"]), "item", "items")
        out["items"] = lines(holes["items"])
    if "tied" in holes:
        out["tied"] = lines(holes["tied"])
    return out


def fill(group, holes):
    """Fill one template. Raises KeyError if a hole is missing."""
    if group == "fields":
        holes = _field_holes(holes["fields"])
    elif group in ("set", "set_plus_count"):
        holes = _set_holes(holes)
    elif group.startswith("table"):
        holes = _table_holes(holes)
    def tidy(text):  # empty holes leave double spaces behind; keep line breaks
        return re.sub(r"[ \t]+", " ", text.format(**holes)).strip()
    return {k: tidy(v) for k, v in TEMPLATES[group].items()}
