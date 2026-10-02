"""
Classify and look up the identifiers of PREMIS objects and agents.

These are meemoo-specific (they depend on the identifier types meemoo uses), so
they live here rather than as methods on the eark_models PREMIS models.
"""

from ..models import premis

Identifier = premis.ObjectIdentifier | premis.AgentIdentifier
Object = (
    premis.IntellectualEntity | premis.Representation | premis.File | premis.Bitstream
)


def is_uuid(identifier: Identifier) -> bool:
    return identifier.type.text == "UUID"


def is_pid(identifier: Identifier) -> bool:
    return identifier.type.text == "MEEMOO-PID"


def is_primary_identifier(identifier: Identifier) -> bool:
    return identifier.type.text == "MEEMOO-LOCAL-ID"


def is_local_identifier(identifier: Identifier) -> bool:
    return (
        not is_uuid(identifier)
        and not is_pid(identifier)
        and not is_primary_identifier(identifier)
    )


def is_or_id(identifier: premis.AgentIdentifier) -> bool:
    return identifier.type.text == "MEEMOO-OR-ID"


def get_uuid(obj: Object) -> premis.ObjectIdentifier:
    return next(id for id in obj.identifiers if is_uuid(id))


def get_pid(entity: premis.IntellectualEntity) -> premis.ObjectIdentifier | None:
    return next((id for id in entity.identifiers if is_pid(id)), None)


def get_agent_uuid(agent: premis.Agent) -> premis.AgentIdentifier:
    return next(id for id in agent.identifiers if is_uuid(id))


def get_agent_or_id(agent: premis.Agent) -> premis.AgentIdentifier:
    return next(id for id in agent.identifiers if is_or_id(id))


def get_agent_primary_identifier(agent: premis.Agent) -> premis.AgentIdentifier:
    """
    The OR-id of the agent, else its UUID, else its first identifier.
    """
    or_ids = [id for id in agent.identifiers if is_or_id(id)]
    if or_ids:
        return or_ids[0]
    uuids = [id for id in agent.identifiers if is_uuid(id)]
    if uuids:
        return uuids[0]
    return next(id for id in agent.identifiers)


def get_related_object_uuid(relationship: premis.Relationship) -> str:
    return next(
        id.value.text
        for id in relationship.related_object_identifiers
        if id.type.text == "UUID"
    )


def find_entity(premis_file: premis.Premis) -> premis.IntellectualEntity:
    """
    The first intellectual entity in the PREMIS file.
    """
    return next(
        obj for obj in premis_file.objects if isinstance(obj, premis.IntellectualEntity)
    )


def find_representation(premis_file: premis.Premis) -> premis.Representation:
    """
    The first representation in the PREMIS file.
    """
    return next(
        obj for obj in premis_file.objects if isinstance(obj, premis.Representation)
    )


def find_files(premis_file: premis.Premis) -> list[premis.File]:
    return [obj for obj in premis_file.objects if isinstance(obj, premis.File)]
