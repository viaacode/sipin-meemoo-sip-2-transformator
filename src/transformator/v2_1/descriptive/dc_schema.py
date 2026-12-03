from pathlib import Path
from functools import partial

import sippy

from ..utils import TransformatorError
from ..models import dcs
from ..nodes import Nodes


def parse_dc_schema(path: Path) -> Nodes:
    """
    Parse a dc+schema descriptive metadata file into a partial intellectual entity.

    The partial is keyed by dcterms:identifier, which holds the UUID of the
    intellectual entity in the package PREMIS file.
    """
    dc = dcs.DCPlusSchema.from_xml(path)

    entity = partial(
        sippy.IntellectualEntity,
        name=to_unique_lang_strings(dc.title),
        alternative_name=optional_lang_strings(dc.alternative),
        duration=sippy.Duration(value=dc.extent) if dc.extent is not None else None,
        available=(
            sippy.DateTime(value=dc.available) if dc.available is not None else None
        ),
        description=optional_unique_lang_strings(dc.description),
        abstract=optional_unique_lang_strings(dc.abstract),
        # TODO: check all EDTF levels in transformator
        date_created=to_sippy_edtf(dc.created),
        date_published=to_sippy_edtf(dc.issued) if dc.issued is not None else None,
        publisher=[role(r) for r in dc.publisher],
        creator=[role(r) for r in dc.creator],
        contributor=[role(r) for r in dc.contributor],
        spatial=[
            sippy.Place(name=sippy.UniqueLangStrings.codes(nl=s)) for s in dc.spatial
        ],
        temporal=optional_lang_strings(dc.temporal),
        keywords=optional_lang_strings(dc.subject),
        in_language=dc.language,
        license=[license(lic) for lic in dc.license],
        copyright_holder=copyright_holder(dc),
        rights=optional_lang_strings(dc.rights),
        type=entity_type(dc.type),
        format=sippy.String(value=dc.format),
        height=quantitative_value(dc.height),
        width=quantitative_value(dc.width),
        depth=quantitative_value(dc.depth),
        weight=quantitative_value(dc.weight),
        art_medium=optional_lang_strings(dc.art_medium),
        artform=optional_lang_strings(dc.artform),
        schema_is_part_of=[creative_work(cw) for cw in dc.is_part_of],
        credit_text=optional_lang_strings(dc.credit_text),
        castmembers=castmembers(dc.actors),
        # Other
        has_part=[],
        is_part_of=[],
        relationship=[],
        genre=optional_lang_strings(dc.genre),
        # Bibliographic descriptive metadata
        number_of_pages=None,
        page_number=None,
        issue_number=None,
    )
    return {dc.identifier: entity}


def license(license: str) -> sippy.Concept:
    return sippy.Concept(
        id="https://data.hetarchief.be/id/license/" + license,
        pref_label=sippy.UniqueLangStrings.codes(nl=license),
    )


def copyright_holder(
    dc: dcs.DCPlusSchema,
) -> list[sippy.Thing | sippy.AnyOrganization | sippy.Person]:
    if len(dc.rights_holder) == 0:
        return []
    return [sippy.Thing(name=to_unique_lang_strings(dc.rights_holder))]


def entity_type(type: str) -> sippy.EntityClass:
    type_iri = "haDes:" + type
    entity_classes = [c.value for c in sippy.EntityClass]
    if type_iri not in entity_classes:
        raise TransformatorError(
            f"dcterms:type must be the local part of one of {entity_classes}"
        )
    return sippy.EntityClass(type_iri)


def role(role: dcs.Creator | dcs.Publisher | dcs.Contributor) -> sippy.Role:
    is_person = role.birth_date or role.death_date
    if is_person:
        member = sippy.Person(
            name=to_unique_lang_strings(role.name),
            birth_date=(
                sippy.EDTF_level1(value=role.birth_date.text)
                if role.birth_date
                else None
            ),
            death_date=(
                sippy.EDTF_level1(value=role.death_date.text)
                if role.death_date
                else None
            ),
        )
    else:
        member = sippy.Thing(name=to_unique_lang_strings(role.name))

    match role:
        case dcs.Contributor():
            default_role_name = "Bijdrager"
        case dcs.Publisher():
            default_role_name = "Publisher"
        case dcs.Creator():
            default_role_name = "Maker"
        case _:
            raise AssertionError("Role should be creator, publisher or contributor.")
    role_name = role.role_name if role.role_name else default_role_name

    return sippy.Role(
        role_name=role_name,
        creator=member if isinstance(role, dcs.Creator) else None,
        publisher=member if isinstance(role, dcs.Publisher) else None,
        contributor=member if isinstance(role, dcs.Contributor) else None,
        name=sippy.UniqueLangStrings.codes(nl=role_name),
    )


def quantitative_value(
    measurement: dcs._Measurement | None,
) -> sippy.QuantitativeValue | None:
    if measurement is None:
        return None

    match measurement.unit_text:
        case "mm":
            unit_code = "MMT"
        case "cm":
            unit_code = "CMT"
        case "m":
            unit_code = "MTR"
        case "kg":
            unit_code = "KGM"

    return sippy.QuantitativeValue(
        value=sippy.Float(value=float(measurement.value)),
        unit_text=measurement.unit_text,
        unit_code=unit_code,
        name=sippy.UniqueLangStrings.codes(nl="Quantitative Value"),
    )


def creative_work(
    sip_creative_work: dcs.AnyCreativeWork | dcs.BroadcastEvent,
) -> sippy.AnyCreativeWork | sippy.BroadcastEvent:
    name = to_unique_lang_strings(sip_creative_work.name)
    match sip_creative_work:
        case dcs.BroadcastEvent():
            return sippy.BroadcastEvent(name=name)
        case dcs.Episode():
            return sippy.Episode(name=name, has_part=[])
        case dcs.ArchiveComponent():
            return sippy.ArchiveComponent(
                name=name,
                has_part=[
                    sippy.ArchiveComponent(
                        name=to_unique_lang_strings(has_part.name),
                        has_part=[],
                    )
                    for has_part in sip_creative_work.has_part
                ],
            )
        case dcs.CreativeWorkSeries():
            return sippy.CreativeWorkSeries(
                name=name,
                position=sip_creative_work.position,
                has_part=[
                    sippy.CreativeWorkSeries(
                        name=to_unique_lang_strings(has_part.name),
                        position=None,
                        has_part=[],
                    )
                    for has_part in sip_creative_work.has_part
                ],
            )
        case dcs.CreativeWorkSeason():
            return sippy.CreativeWorkSeason(
                name=name,
                season_number=sip_creative_work.season_number,
                has_part=[],
            )


def castmembers(actors: list[dcs.Actor]) -> str | None:
    if len(actors) == 0:
        return None

    return "; ".join(
        [
            next(name.value for name in actor.name if name.lang == "nl")
            + " - "
            + (actor.character_name if actor.character_name else "")
            for actor in actors
        ]
    )


def optional_lang_strings(langstrings: dcs.LangStrings) -> sippy.LangStrings | None:
    if len(langstrings) == 0:
        return None
    return to_lang_strings(langstrings)


def optional_unique_lang_strings(
    langstrings: dcs.UniqueLang,
) -> sippy.UniqueLangStrings | None:
    if len(langstrings) == 0:
        return None
    return to_unique_lang_strings(langstrings)


def to_unique_lang_strings(
    langstrings: dcs.UniqueLang,
) -> sippy.UniqueLangStrings:
    return sippy.UniqueLangStrings(
        root=[
            sippy.LangString(lang=lang.lang, value=lang.value) for lang in langstrings
        ]
    )


def to_lang_strings(langstrings: dcs.LangStrings) -> sippy.LangStrings:
    return sippy.LangStrings(
        root=[
            sippy.LangString(lang=lang.lang, value=lang.value) for lang in langstrings
        ]
    )


def to_sippy_edtf(edtf: dcs.EDTF) -> sippy.EDTF:
    match edtf.xsi_type:
        case "{http://id.loc.gov/datatypes/edtf/}EDTF-level0":
            return sippy.EDTF_level0(value=edtf.text)
        case "{http://id.loc.gov/datatypes/edtf/}EDTF-level1":
            return sippy.EDTF_level1(value=edtf.text)
        case "{http://id.loc.gov/datatypes/edtf/}EDTF-level2":
            return sippy.EDTF_level2(value=edtf.text)
