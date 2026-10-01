from functools import partial
from pathlib import Path
from typing import Any

import sippy.utils
import sippy

from .models import premis
from .descriptive import parse_descriptive
from .nodes import Nodes, merge_nodes, build_tree
from .preservation.premis import parse_package_premis, parse_representation_premis
from .preservation.events import transform_events, premis_agents
from .mets.mets import METS, OtherContentInformationType, parse_mets, content_partner
from .utils import TransformatorError


sippy.utils.Config.SET_FIELDS_EXPLICIT = True

# Bibliographic SIPs (MODS) are not supported yet
SUPPORTED_PROFILES = [
    OtherContentInformationType.BASIC,
    OtherContentInformationType.FILM,
    OtherContentInformationType.MATERIAL_ARTWORK,
]


def transform_sip(unzipped_path: Path) -> dict[str, Any]:
    sip = transform_to_sippy(unzipped_path)
    return sip.serialize()


def transform_to_sippy(unzipped_path: Path) -> sippy.SIP:
    """
    Parse a meemoo SIP given its unzipped path.
    """
    mets = parse_mets(unzipped_path.joinpath("METS.xml"))
    if mets.other_content_information_type not in SUPPORTED_PROFILES:
        raise TransformatorError(
            f"Received SIP with unsupported profile '{mets.other_content_information_type}'."
        )
    if mets.administrative_metadata is None:
        raise TransformatorError(
            "SIP should have preservation metadata at the package level"
        )

    package = premis.Premis.from_xml(mets.administrative_metadata)
    representations = {
        path.parent: premis.Premis.from_xml(
            path.parent.joinpath("metadata", "preservation", "premis.xml")
        )
        for path in mets.representations
    }

    return sippy.SIP(
        mets_type=mets.type,
        profile=mets.other_content_information_type,
        entity=transform_objects(mets, package, representations),
        events=transform_events(package, [package, *representations.values()]),
        mets_agents=mets.agents,
        premis_agents=premis_agents(package),
    )


def transform_objects(
    mets: METS, package: premis.Premis, representations: dict[Path, premis.Premis]
) -> sippy.IntellectualEntity:
    # Get the objects out of the package premis XML. This includes the
    # intellectual entity and possibly a carrier representation.
    #
    # {
    #   "uuid-xxx": partial(IntellectualEntity, is_represented_by=...)
    #   "uuid-yyy": partial(CarrierRepresentation, name=...)
    # }
    package_objects = parse_package_premis(package)

    # Get the descriptive metadata for the intellectual entity.
    #
    # {
    #   "uuid-xxx": partial(IntellectualEntity, name=...)
    # }
    descriptive_objects = parse_descriptive(mets)

    # Get the representations premis info.
    #
    # {
    #   "uuid-zzz": partial(DigitalRepresentation, name=...)
    #   "uuid-www": partial(DigitalRepresentation, name=...)
    # }
    repr_objects = [
        parse_representation_premis(p, path) for path, p in representations.items()
    ]

    # Merge into one big dict of objects.
    #
    # {
    #   "uuid-xxx": partial(IntellectualEntity, name=..., is_represented_by=...)
    #   "uuid-yyy": partial(CarrierRepresentation, name=...)
    #   "uuid-zzz": partial(DigitalRepresentation, name=...)
    #   "uuid-www": partial(DigitalRepresentation, name=...)
    # }
    nodes = merge_nodes(package_objects, descriptive_objects, *repr_objects)

    # The METS does not identify the intellectual entity, it belongs to the package
    # FIXME: find a way to merge this together with all the other nodes
    nodes = merge_nodes(
        nodes,
        {
            entity_id(nodes): partial(
                sippy.IntellectualEntity, maintainer=content_partner(mets.agents)
            )
        },
    )
    return build_tree(nodes)


def entity_id(nodes: Nodes) -> str:
    ids = [id for id, n in nodes.items() if n.func is sippy.IntellectualEntity]
    if len(ids) != 1:
        raise TransformatorError(
            f"Expected exactly one intellectual entity, found {ids}."
        )
    return ids[0]
