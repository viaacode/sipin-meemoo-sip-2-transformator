"""
Transform the objects in PREMIS files into partial SIP.py objects.

Events and agents are handled separately, see `events.py`.
"""

from functools import partial
from itertools import chain
from pathlib import Path

import sippy

from ..models import premis
from ..nodes import Nodes
from . import film
from .identifiers import (
    find_entity,
    find_files,
    find_representation,
    is_local_identifier,
    is_primary_identifier,
    pid,
    related_object_uuid,
    uuid,
)
from ..descriptive.dc_schema import to_unique_lang_strings

from ..utils import TransformatorError


def package_entity_id(package: premis.Premis) -> str:
    """
    The UUID of the intellectual entity in the package PREMIS file.
    """
    return uuid(find_entity(package)).value.text


def parse_package_premis(package: premis.Premis) -> Nodes:
    """
    Parse the intellectual entity and, for films, the carrier representation in the package PREMIS file.
    """
    entity = find_entity(package)
    nodes: Nodes = {}

    carrier = next(
        (obj for obj in package.objects if isinstance(obj, premis.Representation)),
        None,
    )
    if carrier is not None:
        nodes[uuid(carrier).value.text] = parse_carrier_representation(carrier)

    nodes[uuid(entity).value.text] = partial(
        sippy.IntellectualEntity,
        id=uuid(entity).value.text,
        identifier=(
            entity_pid.value.text
            if (entity_pid := pid(entity))
            else uuid(entity).value.text
        ),
        primary_identifier=[
            sippy.LocalIdentifier(value=id.value.text)
            for id in entity.identifiers
            if is_primary_identifier(id)
        ],
        local_identifier=[
            sippy.LocalIdentifier(
                value=id.value.text,
                type="https://data.hetarchief.be/ns/object/" + id.type.text,
            )
            for id in entity.identifiers
            if is_local_identifier(id)
        ],
        # Films have a carrier representation in the package PREMIS
        has_carrier_copy=(
            sippy.Reference(id=uuid(carrier).value.text) if carrier else None
        ),
        has_master_copy=digital_relationships(entity.relationships, "has master copy"),
        has_mezzanine_copy=digital_relationships(
            entity.relationships, "has mezzanine copy"
        ),
        has_access_copy=digital_relationships(entity.relationships, "has access copy"),
        has_transcription_copy=digital_relationships(
            entity.relationships, "has transcription copy"
        ),
    )
    return nodes


def parse_representation_premis(representation: premis.Premis, path: Path) -> Nodes:
    """
    Parse the digital representation and its files in a representation PREMIS file.

    `path` is the directory of the representation in the SIP.
    """
    premis_repr = find_representation(representation)
    repr_id = uuid(premis_repr).value.text

    relationship_to_entity = next(
        rel
        for rel in premis_repr.relationships
        if rel.sub_type.text in sippy.Represents
    )
    reference = sippy.Reference(id=related_object_uuid(relationship_to_entity))
    copy_of = relationship_to_entity.sub_type.text

    nodes: Nodes = {
        repr_id: partial(
            sippy.DigitalRepresentation,
            id=repr_id,
            represents=reference,
            name=sippy.UniqueLangStrings.codes(nl="Digital Representation"),
            is_master_copy_of=(
                reference if copy_of == sippy.Represents.is_master_copy_of else None
            ),
            is_mezzanine_copy_of=(
                reference if copy_of == sippy.Represents.is_mezzanine_copy_of else None
            ),
            is_access_copy_of=(
                reference if copy_of == sippy.Represents.is_access_copy_of else None
            ),
            is_transcription_copy_of=(
                reference
                if copy_of == sippy.Represents.is_transcription_copy_of
                else None
            ),
        )
    }
    for file in find_files(representation):
        nodes[uuid(file).value.text] = parse_file(file, repr_id, path)
    return nodes


def parse_file(file: premis.File, repr_id: str, repr_path: Path) -> partial[sippy.File]:
    size = next((c.size for c in file.characteristics if c.size is not None))
    fixity = next(iter(next(c.fixity for c in file.characteristics)))
    format = next(iter(next(c.format for c in file.characteristics)))

    if file.original_name is None:
        raise TransformatorError()
    original_name = file.original_name.text

    return partial(
        sippy.File,
        id=uuid(file).value.text,
        is_included_in=[sippy.Reference(id=repr_id)],
        size=sippy.NonNegativeInt(value=int(size.value)),
        name=sippy.UniqueLangStrings.codes(nl="File"),
        original_name=original_name,
        fixity=sippy.Fixity(
            id=sippy.uuid4(),
            type=fixity_digest_algorithm_uri(fixity.message_digest_algorithm.text),
            value=fixity.message_digest.text,
            creator=[],
        ),
        format=sippy.FileFormat(id=file_format_uri(format)),
        stored_at=sippy.StorageLocation(
            storage_medium=[],
            file_path=str(repr_path.joinpath("data").joinpath(original_name)),
        ),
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


def digital_relationships(
    relationships: list[premis.Relationship], name: str
) -> list[sippy.Reference]:
    return [
        sippy.Reference(id=related_object_uuid(rel))
        for rel in relationships
        if rel.sub_type.text in sippy.IsRepresentedBy
        and rel.sub_type.text != sippy.IsRepresentedBy.has_carrier_copy
        and rel.sub_type.text == name
    ]


def parse_carrier_representation(
    carrier: premis.Representation,
) -> partial[sippy.CarrierRepresentation]:
    """
    Transform the carrier representation in the package premis file into a partial SIP.py CarrierRepresentation.
    """
    properties = carrier_significant_properties(carrier)
    stored_at = properties.stored_at
    entity = next(
        sippy.Reference(id=related_object_uuid(rel))
        for rel in carrier.relationships
        if rel.sub_type.text == "is carrier copy of"
    )

    return partial(
        sippy.CarrierRepresentation,
        id=uuid(carrier).value.text,
        represents=entity,
        is_carrier_copy_of=entity,
        stored_at=[
            # TODO: transform physical carrier (video)
            *(
                physical_carrier(c)
                for c in chain.from_iterable(s.physical_carriers for s in stored_at)
            ),
            *(
                image_reel(r)
                for r in chain.from_iterable(s.image_reels for s in stored_at)
            ),
            *(
                audio_reel(r)
                for r in chain.from_iterable(s.audio_reels for s in stored_at)
            ),
        ],
        has_missing_audio_reels=properties.has_missing_audio_reels,
        has_missing_image_reels=properties.has_missing_image_reels,
        number_of_reels=(
            sippy.NonNegativeInt(value=properties.number_of_reels)
            if properties.number_of_reels is not None
            else None
        ),
        number_of_missing_audio_reels=None,
        number_of_missing_image_reels=None,
        number_of_audio_tracks=None,
        number_of_audio_channels=None,
        name=sippy.UniqueLangStrings.codes(nl=f"Carrier representation of {entity.id}"),
    )


def carrier_significant_properties(
    carrier: premis.Representation,
) -> film.CarrierSignificantProperties:
    significant_properties = next(iter(carrier.significant_properties))
    extension = next(iter(significant_properties.extension))
    return film.CarrierSignificantProperties.from_xml_tree(extension)


def physical_carrier_fields(
    carrier: film.ImageReel | film.AudioReel | film.PhysicalCarrier,
) -> dict:
    """
    Fields shared by every kind of physical carrier.
    """
    return dict(
        storage_medium=sippy.StorageMedium(
            id="https://data.hetarchief.be/id/carrier-type/" + carrier.medium
        ),
        description=None,
        width=None,
        height=None,
        depth=None,
        material=carrier.material,
        material_extent=None,
        identifier=carrier.identifier,
        brand=(
            sippy.Brand(name=to_unique_lang_strings(carrier.brand.name))
            if carrier.brand
            else None
        ),
        file_path=(
            carrier.storage_location_value.value
            if carrier.storage_location_value
            else None
        ),
        preservation_problem=[
            sippy.Concept(
                id=sippy.uuid4(),
                pref_label=sippy.UniqueLangStrings.codes(nl=p),
            )
            for p in carrier.preservation_problems
        ],
    )


def physical_carrier(carrier: film.PhysicalCarrier) -> sippy.PhysicalCarrier:
    return sippy.PhysicalCarrier(
        **physical_carrier_fields(carrier),
        name=sippy.UniqueLangStrings.codes(nl="Physical Carrier"),
    )


def image_reel(reel: film.ImageReel) -> sippy.ImageReel:
    return sippy.ImageReel(
        **physical_carrier_fields(reel),
        name=sippy.UniqueLangStrings.codes(nl=f"Image Reel {reel.medium}"),
        coloring_type=[coloring_type(c) for c in reel.coloring_type],
        has_captioning=(
            [open_captions(c) for c in reel.has_captioning.open_captions]
            if reel.has_captioning
            else []
        ),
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
