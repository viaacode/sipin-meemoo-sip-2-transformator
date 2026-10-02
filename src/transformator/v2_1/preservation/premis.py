"""
Transform the objects in PREMIS files into partial SIP.py objects.
"""

from functools import partial
from itertools import chain
from pathlib import Path
from typing import TypeGuard

import sippy

from ..models import premis
from ..nodes import Nodes
from . import film
from .identifiers import (
    find_entity,
    find_files,
    find_representation,
    get_pid,
    get_related_object_uuid,
    get_uuid,
    is_local_identifier,
    is_primary_identifier,
)
from ..descriptive.dc_schema import to_unique_lang_strings

from ..utils import TransformatorError


def package_entity_id(package: premis.Premis) -> str:
    """
    The UUID of the intellectual entity in the package PREMIS file.
    """
    return get_uuid(find_entity(package)).value.text


def parse_package_premis(package: premis.Premis) -> Nodes:
    """
    Parse the intellectual entity and, for films, the carrier representation in the package PREMIS file.
    """
    entity = find_entity(package)
    entity_id = get_uuid(entity).value.text
    entity_pid = get_pid(entity)
    rels = entity.relationships

    # Films have a carrier representation in the package PREMIS
    carrier = find_carrier(package)
    carrier_id = get_uuid(carrier).value.text if carrier else None

    nodes: Nodes = {}
    if carrier is not None:
        nodes[get_uuid(carrier).value.text] = parse_carrier_representation(carrier)

    nodes[entity_id] = partial(
        sippy.IntellectualEntity,
        id=entity_id,
        identifier=entity_pid.value.text if entity_pid else entity_id,
        primary_identifier=primary_identifiers(entity),
        local_identifier=local_identifiers(entity),
        has_carrier_copy=sippy.Reference(id=carrier_id) if carrier_id else None,
        has_master_copy=digital_relationships(rels, "has master copy"),
        has_mezzanine_copy=digital_relationships(rels, "has mezzanine copy"),
        has_access_copy=digital_relationships(rels, "has access copy"),
        has_transcription_copy=digital_relationships(rels, "has transcription copy"),
    )
    return nodes


def primary_identifiers(
    entity: premis.IntellectualEntity,
) -> list[sippy.LocalIdentifier]:
    return [
        sippy.LocalIdentifier(value=id.value.text)
        for id in entity.identifiers
        if is_primary_identifier(id)
    ]


def local_identifiers(entity: premis.IntellectualEntity) -> list[sippy.LocalIdentifier]:
    return [
        sippy.LocalIdentifier(
            value=id.value.text,
            type="https://data.hetarchief.be/ns/object/" + id.type.text,
        )
        for id in entity.identifiers
        if is_local_identifier(id)
    ]


def digital_relationships(
    relationships: list[premis.Relationship], name: str
) -> list[sippy.Reference]:
    return [
        sippy.Reference(id=get_related_object_uuid(rel))
        for rel in relationships
        if rel.sub_type.text in sippy.IsRepresentedBy
        and rel.sub_type.text != sippy.IsRepresentedBy.has_carrier_copy
        and rel.sub_type.text == name
    ]


def parse_representation_premis(representation: premis.Premis, path: Path) -> Nodes:
    """
    Parse the digital representation and its files in a representation PREMIS file.

    `path` is the directory of the representation in the SIP.
    """
    premis_repr = find_representation(representation)
    repr_id = get_uuid(premis_repr).value.text

    relationship_to_entity = find_relationship_to_entity(premis_repr)
    entity = sippy.Reference(id=get_related_object_uuid(relationship_to_entity))

    # The representation is exactly one kind of copy of the entity
    copy_of = {relationship_to_entity.sub_type.text: entity}

    digital_representation = partial(
        sippy.DigitalRepresentation,
        id=repr_id,
        represents=entity,
        name=sippy.UniqueLangStrings.codes(nl="Digital Representation"),
        is_master_copy_of=copy_of.get(sippy.Represents.is_master_copy_of),
        is_mezzanine_copy_of=copy_of.get(sippy.Represents.is_mezzanine_copy_of),
        is_access_copy_of=copy_of.get(sippy.Represents.is_access_copy_of),
        is_transcription_copy_of=copy_of.get(sippy.Represents.is_transcription_copy_of),
    )

    nodes: Nodes = {repr_id: digital_representation}
    for file in find_files(representation):
        file_id = get_uuid(file).value.text
        nodes[file_id] = parse_file(file, repr_id, path)
    return nodes


def find_relationship_to_entity(
    representation: premis.Representation,
) -> premis.Relationship:
    return next(
        rel
        for rel in representation.relationships
        if rel.sub_type.text in sippy.Represents
    )


def parse_file(file: premis.File, repr_id: str, repr_path: Path) -> partial[sippy.File]:
    size = next((c.size for c in file.characteristics if c.size is not None))
    fixity = next(iter(next(c.fixity for c in file.characteristics)))
    format = next(iter(next(c.format for c in file.characteristics)))

    if file.original_name is None:
        raise TransformatorError()
    original_name = file.original_name.text
    file_path = repr_path.joinpath("data").joinpath(original_name)
    file_id = get_uuid(file).value.text

    return partial(
        sippy.File,
        id=file_id,
        is_included_in=[sippy.Reference(id=repr_id)],
        size=sippy.NonNegativeInt(value=int(size.value)),
        name=sippy.UniqueLangStrings.codes(nl="File"),
        original_name=original_name,
        fixity=parse_fixity(fixity),
        format=sippy.FileFormat(id=file_format_uri(format)),
        stored_at=sippy.StorageLocation(storage_medium=[], file_path=str(file_path)),
    )


def parse_fixity(fixity: premis.Fixity) -> sippy.Fixity:
    return sippy.Fixity(
        id=sippy.uuid4(),
        type=fixity_digest_algorithm_uri(fixity.message_digest_algorithm.text),
        value=fixity.message_digest.text,
        creator=[],
    )


def fixity_digest_algorithm_uri(algorithm: str) -> str:
    if algorithm == "md5" or algorithm == "MD5":
        return (
            "http://id.loc.gov/vocabulary/preservation/cryptographicHashFunctions/md5"
        )

    raise TransformatorError(f"Unknown fixity message digest algorithm {algorithm}")


def file_format_uri(format: premis.Format) -> str:
    if not format.registry:
        raise TransformatorError("Format registry must be present")
    if format.registry.name.text != "PRONOM":
        raise TransformatorError("Only the PRONOM format registry is supported")

    return "https://www.nationalarchives.gov.uk/pronom/" + format.registry.key.text


def parse_carrier_representation(
    carrier: premis.Representation,
) -> partial[sippy.CarrierRepresentation]:
    """
    Transform the carrier representation in the package premis file into a partial SIP.py CarrierRepresentation.
    """
    carrier_id = get_uuid(carrier).value.text
    properties = carrier_significant_properties(carrier)
    entity = next(
        sippy.Reference(id=get_related_object_uuid(rel))
        for rel in carrier.relationships
        if is_carrier_relationship(rel)
    )
    name = f"Carrier representation of {entity.id}"
    n_reels = properties.number_of_reels
    number_of_reels = (
        sippy.NonNegativeInt(value=n_reels) if n_reels is not None else None
    )

    return partial(
        sippy.CarrierRepresentation,
        id=carrier_id,
        represents=entity,
        is_carrier_copy_of=entity,
        stored_at=carriers(properties.stored_at),
        has_missing_audio_reels=properties.has_missing_audio_reels,
        has_missing_image_reels=properties.has_missing_image_reels,
        number_of_reels=number_of_reels,
        number_of_missing_audio_reels=None,
        number_of_missing_image_reels=None,
        number_of_audio_tracks=None,
        number_of_audio_channels=None,
        name=sippy.UniqueLangStrings.codes(nl=name),
    )


def find_carrier(package: premis.Premis) -> premis.Representation | None:
    return next((obj for obj in package.objects if is_carrier(obj)), None)


def is_carrier(obj: premis.Object) -> TypeGuard[premis.Representation]:
    return isinstance(obj, premis.Representation) and any(
        is_carrier_relationship(rel) for rel in obj.relationships
    )


def is_carrier_relationship(relationship: premis.Relationship) -> bool:
    return relationship.sub_type.text == "is carrier copy of"


def carrier_significant_properties(
    carrier: premis.Representation,
) -> film.CarrierSignificantProperties:
    significant_properties = next(iter(carrier.significant_properties))
    extension = next(iter(significant_properties.extension))
    return film.CarrierSignificantProperties.from_xml_tree(extension)


def carriers(stored_at: list[film.StoredAt]) -> list[sippy.AnyPhysicalCarrier]:
    """
    Every physical carrier, image reel and audio reel the carrier representation is stored at.
    """
    # TODO: transform physical carrier (video)
    physical_carriers = chain.from_iterable(s.physical_carriers for s in stored_at)
    image_reels = chain.from_iterable(s.image_reels for s in stored_at)
    audio_reels = chain.from_iterable(s.audio_reels for s in stored_at)
    return [
        *(physical_carrier(c) for c in physical_carriers),
        *(image_reel(r) for r in image_reels),
        *(audio_reel(r) for r in audio_reels),
    ]


def physical_carrier_fields(
    carrier: film.ImageReel | film.AudioReel | film.PhysicalCarrier,
) -> dict:
    """
    Fields shared by every kind of physical carrier.
    """
    medium = "https://data.hetarchief.be/id/carrier-type/" + carrier.medium
    brand = carrier.brand
    location = carrier.storage_location_value
    problems = [preservation_problem(p) for p in carrier.preservation_problems]

    return dict(
        storage_medium=sippy.StorageMedium(id=medium),
        description=None,
        width=None,
        height=None,
        depth=None,
        material=carrier.material,
        material_extent=None,
        identifier=carrier.identifier,
        brand=sippy.Brand(name=to_unique_lang_strings(brand.name)) if brand else None,
        file_path=location.value if location else None,
        preservation_problem=problems,
    )


def preservation_problem(problem: str) -> sippy.Concept:
    return sippy.Concept(
        id=sippy.uuid4(),
        pref_label=sippy.UniqueLangStrings.codes(nl=problem),
    )


def physical_carrier(carrier: film.PhysicalCarrier) -> sippy.PhysicalCarrier:
    return sippy.PhysicalCarrier(
        **physical_carrier_fields(carrier),
        name=sippy.UniqueLangStrings.codes(nl="Physical Carrier"),
    )


def image_reel(reel: film.ImageReel) -> sippy.ImageReel:
    captioning = reel.has_captioning
    captions = (
        [open_captions(c) for c in captioning.open_captions] if captioning else []
    )

    return sippy.ImageReel(
        **physical_carrier_fields(reel),
        name=sippy.UniqueLangStrings.codes(nl=f"Image Reel {reel.medium}"),
        coloring_type=[coloring_type(c) for c in reel.coloring_type],
        has_captioning=captions,
        aspect_ratio=reel.aspect_ratio,
        stock_type=reel.stock_type,
    )


def audio_reel(reel: film.AudioReel) -> sippy.AudioReel:
    return sippy.AudioReel(
        **physical_carrier_fields(reel),
        aspect_ratio=reel.aspect_ratio,
        stock_type=reel.stock_type,
        name=sippy.UniqueLangStrings.codes(nl="Audio Reel"),
    )


def open_captions(open_captions: film.OpenCaptions) -> sippy.OpenCaptions:
    return sippy.OpenCaptions(
        in_language=open_captions.in_languages,
        name=sippy.UniqueLangStrings.codes(nl="Open Captions"),
    )


def coloring_type(coloring_type: str) -> sippy.URIRef[sippy.ColoringType]:
    iri = "https://data.hetarchief.be/id/color-type/" + coloring_type
    coloring_types = [c for c in sippy.ColoringType]
    if iri not in coloring_types:
        raise TransformatorError(
            f"Unkown coloring type {coloring_type}. Coloring type must be one of {coloring_types}"
        )
    return sippy.URIRef(id=sippy.ColoringType(iri))
