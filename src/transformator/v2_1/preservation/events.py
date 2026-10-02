"""
Transform PREMIS events into SIP.py events.

Events reference agents and objects that can live in any PREMIS file of the SIP,
so they are transformed after all PREMIS files are parsed, using an index of
every agent and object by each of its identifiers.
"""

from typing import cast

import sippy
from eark_models.namespaces import schema

from ..models import premis
from ..utils import TransformatorError
from .identifiers import get_agent_primary_identifier, get_agent_uuid, get_uuid, is_uuid

# (identifier type, identifier value)
Identifier = tuple[str, str]
Agents = dict[Identifier, premis.Agent]
# Maps every identifier of an object to the UUID of that object
ObjectIds = dict[Identifier, str]


def transform_events(
    package: premis.Premis, all_premis: list[premis.Premis]
) -> list[sippy.Event]:
    """
    Transform the events of the package PREMIS file.
    """
    agents = index_agents(all_premis)
    object_ids = index_objects(all_premis)
    return [parse_event(event, agents, object_ids) for event in package.events]


def index_agents(all_premis: list[premis.Premis]) -> Agents:
    return {
        (id.type.text, id.value.text): agent
        for p in all_premis
        for agent in p.agents
        for id in agent.identifiers
    }


def index_objects(all_premis: list[premis.Premis]) -> ObjectIds:
    return {
        (id.type.text, id.value.text): get_uuid(obj).value.text
        for p in all_premis
        for obj in p.objects
        for id in obj.identifiers
    }


def premis_agents(package: premis.Premis) -> list[sippy.PremisAgent]:
    return [
        sippy.PremisAgent(
            identifier=get_agent_uuid(agent).value.text,
            name=agent.name.text,
            type=agent.type.text,
        )
        for agent in package.agents
        if any(is_uuid(id) for id in agent.identifiers)
    ]


def parse_event(
    event: premis.Event, agents: Agents, object_ids: ObjectIds
) -> sippy.Event:
    type = cast(
        sippy.EventClass, "https://data.hetarchief.be/id/event-type/" + event.type.text
    )

    return sippy.Event(
        id=event.identifier.value.text,
        type=type,
        was_associated_with=[person(a) for a in linked_agents(event, agents, None)],
        started_at_time=sippy.DateTime(value=event.datetime.text),
        ended_at_time=sippy.DateTime(value=event.datetime.text),
        implemented_by=implementer(linked_agents(event, agents, "implementer")[0]),
        note=note(event),
        outcome=outcome(event),
        outcome_note=outcome_note(event),
        executed_by=next(
            (
                software_agent(a)
                for a in linked_agents(event, agents, "executing program")
            ),
            None,
        ),
        source=[
            sippy.Reference(id=object_uuid(link, object_ids))
            for link in linked_objects(event, "source")
        ],
        result=results(linked_objects(event, "outcome"), object_ids),
        instrument=[
            hardware_agent(a) for a in linked_agents(event, agents, "instrument")
        ],
        event_detail_extension={},
    )


def linked_agents(
    event: premis.Event, agents: Agents, role: str | None
) -> list[premis.Agent]:
    """
    The agents linked to the event with the given role, or without any role if role is None.
    """
    return [
        agents[(link.type.text, link.value.text)]
        for link in event.linking_agent_identifiers
        if has_role(link, role)
    ]


def linked_objects(
    event: premis.Event, role: str
) -> list[premis.LinkingObjectIdentifier]:
    return [link for link in event.linking_object_identifiers if has_role(link, role)]


def has_role(
    link: premis.LinkingAgentIdentifier | premis.LinkingObjectIdentifier,
    role: str | None,
) -> bool:
    """
    Whether the link has the given role, or has no roles at all if role is None.
    """
    if role is None:
        return len(link.roles) == 0
    return any(r.text == role for r in link.roles)


def object_uuid(link: premis.LinkingObjectIdentifier, object_ids: ObjectIds) -> str:
    """
    UUID of the linked object, or the link itself when no PREMIS object has it.
    """
    id = (link.type.text, link.value.text)
    if id in object_ids:
        return object_ids[id]
    if link.type.text != "UUID":
        raise TransformatorError(
            f"Event links to unknown object {link.value.text} by a non-UUID identifier."
        )
    return link.value.text


def results(
    links: list[premis.LinkingObjectIdentifier], object_ids: ObjectIds
) -> list[sippy.Reference | sippy.Object]:
    """
    References to the objects produced by an event, followed by its temporary objects.

    Temporary objects are objects that are produced by one event and immediately consumed by another event.
    They are not persisted as a premis:object because they are not relevant.
    """
    known = [link for link in links if (link.type.text, link.value.text) in object_ids]
    temporary = [
        link for link in links if (link.type.text, link.value.text) not in object_ids
    ]
    return [
        *(sippy.Reference(id=object_uuid(link, object_ids)) for link in known),
        *(sippy.Object(id=object_uuid(link, object_ids)) for link in temporary),
    ]


def note(event: premis.Event) -> str | None:
    details = [info.detail.text for info in event.detail_information if info.detail]
    if len(details) == 0:
        return None
    return "\\n".join(details)


def outcome(event: premis.Event) -> sippy.URIRef[sippy.EventOutcome] | None:
    outcomes = [info.outcome.text for info in event.outcome_information if info.outcome]
    if len(outcomes) == 0:
        return None
    return sippy.URIRef[sippy.EventOutcome](id=outcome_uri(outcomes[0]))


def outcome_uri(outcome: str) -> sippy.EventOutcome:
    match outcome:
        case "success":
            return "http://id.loc.gov/vocabulary/preservation/eventOutcome/suc"
        case "fail":
            return "http://id.loc.gov/vocabulary/preservation/eventOutcome/fai"
        case "warning":
            return "http://id.loc.gov/vocabulary/preservation/eventOutcome/war"

    raise TransformatorError("Event outcome must be one of success, fail or warning.")


def outcome_note(event: premis.Event) -> str | None:
    outcome_note = "\\n".join(
        [
            "\\n".join(
                [detail.note.text for detail in info.outcome_detail if detail.note]
            )
            for info in event.outcome_information
        ]
    )
    if outcome_note == "":
        return None
    return outcome_note


def implementer(agent: premis.Agent) -> sippy.Thing:
    return sippy.Thing(name=sippy.UniqueLangStrings.codes(nl=agent.name.text))


def person(agent: premis.Agent) -> sippy.Person:
    # TODO: could also be an organization
    return sippy.Person(
        id=get_agent_uuid(agent).value.text,
        name=sippy.UniqueLangStrings.codes(nl=agent.name.text),
        birth_date=None,
        death_date=None,
    )


def software_agent(agent: premis.Agent) -> sippy.SoftwareAgent:
    return sippy.SoftwareAgent(
        id=get_agent_primary_identifier(agent).value.text,
        name=sippy.UniqueLangStrings.codes(nl=agent.name.text),
        model=model(agent.extension),
        brand=brand(agent.extension),
        serial_number=serial_number(agent.extension),
        version=None,
    )


def hardware_agent(agent: premis.Agent) -> sippy.HardwareAgent:
    return sippy.HardwareAgent(
        name=sippy.UniqueLangStrings.codes(nl=agent.name.text),
        model=model(agent.extension),
        brand=brand(agent.extension),
        serial_number=serial_number(agent.extension),
        version=None,
    )


def brand(agent_ext: list[premis._Element]) -> sippy.Brand | None:
    brands = (
        sippy.Brand(name=sippy.UniqueLangStrings.codes(nl=element.text))
        for element in agent_ext
        if element.tag == schema.brand and element.text is not None
    )
    return next(brands, None)


def serial_number(agent_ext: list[premis._Element]) -> str | None:
    serial_numbers = (
        element.text for element in agent_ext if element.tag == schema.serialNumber
    )
    return next(serial_numbers, None)


def model(agent_ext: list[premis._Element]) -> str | None:
    models = (element.text for element in agent_ext if element.tag == schema.model)
    return next(models, None)
