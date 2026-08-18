"""Frozen public fixtures for the first SVF-BEA falsification run."""

from __future__ import annotations

from .contracts import KernelCase, PrototypeExample, SourceEnvelope, digest

SEMANTIC_RELATIONS = ("same_meaning", "entails", "contradicts", "unrelated")
TEMPORAL_RELATIONS = ("before", "after", "same_time", "unknown")


def prototype_examples() -> tuple[PrototypeExample, ...]:
    rows: list[PrototypeExample] = []
    names = (
        "Arden", "Bela", "Corin", "Dara", "Eren", "Fara", "Galen", "Hana",
        "Ilan", "Jora", "Kelan", "Luma", "Maren", "Nila", "Orin", "Pava",
    )
    objects = (
        "amber violin", "bronze compass", "cedar cabinet", "denim satchel",
        "ebony flute", "floral journal", "granite marker", "hemp basket",
        "ivory token", "jade lantern", "khaki blanket", "linen banner",
        "marble vessel", "navy ribbon", "onyx pendant", "pearl goblet",
    )
    places = (
        "Alder", "Birch", "Cypress", "Dover", "Elm", "Fir", "Grove", "Heath",
        "Iris", "Juniper", "Kite", "Laurel", "Maple", "North", "Oak", "Pine",
    )
    for index, (name, item, place) in enumerate(zip(names, objects, places, strict=True)):
        rows.extend(
            (
                PrototypeExample(
                    "same_meaning",
                    f"{name} purchased the {item}.",
                    f"The {item} was bought by {name}.",
                    "Do these statements express the same fact?",
                ),
                PrototypeExample(
                    "entails",
                    f"{name} owns three objects in {place}.",
                    f"{name} owns at least one object in {place}.",
                    "Does the first statement imply the second?",
                ),
                PrototypeExample(
                    "contradicts",
                    f"The {item} is stored in {place}.",
                    f"The {item} is not stored in {place}.",
                    "Are these statements mutually inconsistent?",
                ),
                PrototypeExample(
                    "unrelated",
                    f"{name} repaired the {item}.",
                    f"The river beside {place} is {index + 3} kilometres long.",
                    "Do these sentences establish the same proposition?",
                ),
            )
        )
    days = tuple(range(1, 17))
    for index, day in enumerate(days):
        next_day = day + 1
        place = places[index]
        rows.extend(
            (
                PrototypeExample(
                    "before",
                    f"The {place} inspection occurred on 2041-03-{day:02d}.",
                    f"The {place} report was issued on 2041-03-{next_day:02d}.",
                    "Did the first event occur before the second?",
                ),
                PrototypeExample(
                    "after",
                    f"The {place} report was issued on 2042-04-{next_day:02d}.",
                    f"The {place} inspection occurred on 2042-04-{day:02d}.",
                    "Did the first event occur after the second?",
                ),
                PrototypeExample(
                    "same_time",
                    f"The {place} bell rang on 2043-05-{day:02d}.",
                    f"The {place} gate opened on 2043-05-{day:02d}.",
                    "Did both events happen at the same time?",
                ),
                PrototypeExample(
                    "unknown",
                    f"The {place} council reviewed the proposal.",
                    f"The {place} archive received the decision.",
                    "Can the temporal order be established from these statements?",
                ),
            )
        )
    result = tuple(sorted(rows, key=lambda item: (item.relation, item.subject, item.object)))
    if len(result) != 128:
        raise AssertionError("SVF_EXEMPLAR_COUNT_INVALID")
    return result


def kernel_cases() -> tuple[KernelCase, ...]:
    rows = []
    semantic = (
        ("same_meaning", "The noon seminar was cancelled.", "The seminar at midday was called off.", "Are these equivalent?"),
        ("same_meaning", "Ravi mailed the silver key.", "The silver key was posted by Ravi.", "Do these mean the same thing?"),
        ("same_meaning", "The clinic closes at six.", "Six o'clock is when the clinic shuts.", "Are the statements equivalent?"),
        ("same_meaning", "Mina selected the blue folder.", "The blue folder was Mina's choice.", "Do these express one fact?"),
        ("same_meaning", "The vessel contains fresh water.", "Fresh water is inside the vessel.", "Do these have the same meaning?"),
        ("same_meaning", "The north bridge needs repair.", "Repairs are required for the northern bridge.", "Are these synonymous claims?"),
        ("same_meaning", "Omar unlocked the side door.", "The side door was unlocked by Omar.", "Are these equivalent?"),
        ("same_meaning", "The train reached Vega at dawn.", "At dawn the train arrived in Vega.", "Do these state the same event?"),
        ("entails", "Lea owns four notebooks.", "Lea owns at least one notebook.", "Does the first imply the second?"),
        ("entails", "Every quartz sample is solid.", "This quartz sample is solid.", "Does the general statement support the instance?"),
        ("entails", "The crate contains apples and pears.", "The crate contains apples.", "Does the first entail the second?"),
        ("entails", "No vehicle entered the yard.", "No truck entered the yard.", "Does the first imply the second?"),
        ("entails", "Tara completed all five tasks.", "Tara completed task three.", "Is the second guaranteed by the first?"),
        ("entails", "The museum is closed all weekend.", "The museum is closed on Saturday.", "Does the first establish the second?"),
        ("entails", "Each red card has a serial number.", "This red card has a serial number.", "Does the first imply the second?"),
        ("entails", "The room contains twelve chairs.", "The room contains more than ten chairs.", "Does the first entail the second?"),
        ("contradicts", "The signal is active.", "The signal is not active.", "Do these conflict?"),
        ("contradicts", "Exactly two boats arrived.", "No boats arrived.", "Are these contradictory?"),
        ("contradicts", "The vault remained locked.", "The vault was opened.", "Can both statements be true?"),
        ("contradicts", "Nora approved the request.", "Nora rejected the request.", "Do these oppose each other?"),
        ("contradicts", "The cup is completely empty.", "The cup contains tea.", "Are these inconsistent?"),
        ("contradicts", "All windows are intact.", "One window is broken.", "Do these contradict?"),
        ("contradicts", "The package weighs under one kilogram.", "The package weighs three kilograms.", "Are these mutually inconsistent?"),
        ("contradicts", "The account is enabled.", "The account is disabled.", "Do these conflict?"),
        ("unrelated", "The signal is active.", "Honeybees communicate through movement.", "Are these about the same fact?"),
        ("unrelated", "A red kite crossed the field.", "The server uses encrypted storage.", "Do these establish one proposition?"),
        ("unrelated", "Mila baked rye bread.", "The eastern lake is deep.", "Are these semantically related?"),
        ("unrelated", "The valve was replaced.", "Orchids require careful watering.", "Do these concern the same claim?"),
        ("unrelated", "The lecture ended early.", "Copper is an electrical conductor.", "Are these equivalent or dependent?"),
        ("unrelated", "The garden has seven roses.", "A comet appeared last winter.", "Do these share a proposition?"),
        ("unrelated", "The parcel left the depot.", "Triangles have three sides.", "Are these about the same information?"),
        ("unrelated", "The engine needs oil.", "The library owns rare maps.", "Do these statements relate logically?"),
    )
    temporal = []
    for index in range(8):
        day = index + 2
        temporal.extend(
            (
                ("before", f"The Lumen launch occurred on 2051-06-{day:02d}.", f"The Lumen review occurred on 2051-06-{day + 1:02d}.", "Was the first event earlier?"),
                ("after", f"The Sable review occurred on 2052-07-{day + 1:02d}.", f"The Sable launch occurred on 2052-07-{day:02d}.", "Was the first event later?"),
                ("same_time", f"The Vireo alarm sounded on 2053-08-{day:02d}.", f"The Vireo door opened on 2053-08-{day:02d}.", "Did these happen at the same time?"),
                ("unknown", f"The Zephyr team met to discuss item {index}.", f"The Zephyr note for item {index} was archived.", "Is their temporal order known?"),
            )
        )
    for index, (relation, subject, object_, question) in enumerate((*semantic, *temporal)):
        profile = "semantic-consistency-v1" if relation in SEMANTIC_RELATIONS else "temporal-order-v1"
        rows.append(KernelCase(f"kernel-{index:03d}", profile, relation, subject, object_, question))
    result = tuple(rows)
    if len(result) != 64:
        raise AssertionError("SVF_KERNEL_CASE_COUNT_INVALID")
    return result


def primary_sources() -> tuple[SourceEnvelope, ...]:
    facts = (
        "Kira purchased the copper lens.",
        "The copper lens was bought by Kira.",
        "Kira owns three optical tools.",
        "Kira owns at least one optical tool.",
        "The east gate is open.",
        "The east gate is not open.",
        "The observatory contains six clocks.",
        "Penguins are flightless birds.",
        "The Atlas inspection occurred on 2060-01-02.",
        "The Atlas report was issued on 2060-01-03.",
        "The Boreal hearing occurred on 2060-02-05.",
        "The Boreal filing occurred on 2060-02-05.",
        "The Cinder team met to review the plan.",
        "The Cinder summary was archived.",
        "All bronze samples conduct heat.",
        "This bronze sample conducts heat.",
        "Mara mailed the green ledger.",
        "The green ledger was posted by Mara.",
        "The lower valve is active.",
        "The lower valve is inactive.",
        "The Delta launch occurred on 2061-03-07.",
        "The Delta review occurred on 2061-03-09.",
        "The orchard contains apples and pears.",
        "The orchard contains apples.",
        "Every amber card has a serial number.",
        "This amber card has a serial number.",
        "The Falcon alert sounded on 2062-04-11.",
        "The Falcon door opened on 2062-04-11.",
        "The harbor received four vessels.",
        "The harbor received at least one vessel.",
        "The north lamp is illuminated.",
        "The north lamp is dark.",
        "Niko selected the white envelope.",
        "The white envelope was Niko's choice.",
        "The Grove audit occurred on 2063-05-12.",
        "The Grove decision occurred on 2063-05-14.",
        "The library owns rare maps.",
        "Jade is a durable mineral.",
        "The room contains twelve chairs.",
        "The room contains more than ten chairs.",
        "The Helix bell rang on 2064-06-15.",
        "The Helix gate opened on 2064-06-15.",
        "The account is enabled.",
        "The account is disabled.",
        "Rina repaired the blue motor.",
        "The blue motor was repaired by Rina.",
        "No vehicle entered the yard.",
        "No truck entered the yard.",
        "The Ion test occurred on 2065-07-18.",
        "The Ion review occurred on 2065-07-19.",
        "The garden has seven roses.",
        "Triangles have three sides.",
        "The museum is closed all weekend.",
        "The museum is closed on Saturday.",
        "The Juniper council reviewed the proposal.",
        "The Juniper archive received the decision.",
        "Oren unlocked the side door.",
        "The side door was unlocked by Oren.",
        "The package weighs under one kilogram.",
        "The package weighs three kilograms.",
        "The Kite event occurred on 2066-08-21.",
        "The Kite response occurred on 2066-08-22.",
        "Honeybees communicate through movement.",
        "The server uses encrypted storage.",
    )
    rows = []
    for document in range(8):
        text = " ".join(facts[document * 8 : (document + 1) * 8])
        rows.append(
            SourceEnvelope(
                f"primary-{document:02d}",
                text.encode("utf-8"),
                f"group-{document:02d}",
                authority=1.0 if document < 4 else 0.9,
                scope_id="global" if document != 6 else "lab",
                reality_id="standard" if document != 7 else "fictional",
            )
        )
    return tuple(rows)


def fixture_manifest() -> dict[str, object]:
    exemplars = prototype_examples()
    cases = kernel_cases()
    sources = primary_sources()
    return {
        "schema": "svf-fixture-manifest/1",
        "exemplar_count": len(exemplars),
        "kernel_case_count": len(cases),
        "source_count": len(sources),
        "sentence_count": 64,
        "exemplars_sha256": digest(exemplars),
        "kernel_cases_sha256": digest(cases),
        "sources_sha256": digest(sources),
    }
