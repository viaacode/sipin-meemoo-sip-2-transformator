from pathlib import Path
from functools import partial

from ..models import mods
import sippy
from sippy.vocabulary import Format

from ..utils import TransformatorError, local_identifier
from ..nodes import Nodes
from .dc_schema import license


def parse_mods(path: Path) -> Nodes:
    """
    Parse a MODS descriptive metadata file into a partial intellectual entity.

    The partial is keyed by the untyped mods:identifier, which holds the UUID of
    the intellectual entity in the package PREMIS file.
    """
    desc = mods.Mods.from_xml(path)

    entity_id = next(id.text for id in desc.identifiers if id.type is None)

    main_title_info = next(info for info in desc.title_infos if info.type is None)

    entity_class, entity_format = type_of_resource(desc)

    # Every field is set explicitly (see sippy's SET_FIELDS_EXPLICIT); the ones
    # set to None or [] are not mapped from MODS yet.
    entity = partial(
        sippy.IntellectualEntity,
        name=sippy.UniqueLangStrings.codes(nl=dutch_title(main_title_info)),
        local_identifier=abraham_ids(desc),
        alternative_name=None,
        duration=None,
        available=None,
        description=None,
        abstract=None,
        date_created=edtf_date(desc, "dateCreated"),
        date_published=edtf_date(desc, "dateIssued"),
        publisher=[],
        creator=[],
        contributor=[],
        spatial=places(desc),
        temporal=None,
        keywords=keywords(desc),
        in_language=[],
        license=licenses(desc),
        copyright_holder=[],
        rights=None,
        type=entity_class,
        format=sippy.String(value=entity_format.value),
        height=None,
        width=None,
        depth=None,
        weight=None,
        art_medium=None,
        artform=None,
        schema_is_part_of=[],
        credit_text=None,
        castmembers=None,
        # Other
        has_part=[],
        is_part_of=[],
        relationship=[],
        genre=genre(desc),
        # Bibliographic descriptive metadata
        number_of_pages=None,
        page_number=None,
        issue_number=None,
    )
    return {entity_id: entity}


def edtf_date(desc: mods.Mods, element: str) -> sippy.EDTF_level1:
    """
    The one mods:dateCreated or mods:dateIssued under the mods:originInfo elements,
    with @encoding="edtf".
    """
    dates = [
        date
        for info in desc.origin_infos
        for date in (
            info.dates_created if element == "dateCreated" else info.dates_issued
        )
    ]
    if len(dates) != 1:
        raise TransformatorError(
            f"Expected exactly one mods:{element}, found {len(dates)}"
        )
    [date] = dates
    if date.encoding != "edtf":
        raise TransformatorError(
            f"mods:{element} must have attribute 'encoding' set to 'edtf'"
        )
    return sippy.EDTF_level1(value=date.text)


# The entity's type and format for each mods:typeOfResource. The spec also
# allows 'Text' and 'Notated music', but sippy has no class for them yet.
TYPES_OF_RESOURCE = {
    "Newspaper Edition": (sippy.EntityClass.newspaper_edition, Format.newspaper),
}


def type_of_resource(desc: mods.Mods) -> tuple[sippy.EntityClass, Format]:
    """
    Map the one mods:typeOfResource to the entity's type and format.
    """
    types = [t.text for t in desc.type_of_resources]
    if len(types) != 1:
        raise TransformatorError(
            f"Expected exactly one mods:typeOfResource, found {len(types)}"
        )
    [value] = types
    types_by_casefold = {
        t.casefold(): mapping for t, mapping in TYPES_OF_RESOURCE.items()
    }
    if value.casefold() not in types_by_casefold:
        raise TransformatorError(
            f"Unsupported mods:typeOfResource '{value}', expected one of "
            + ", ".join(f"'{t}'" for t in TYPES_OF_RESOURCE)
        )
    return types_by_casefold[value.casefold()]


def dutch_title(main_title_info: mods.TitleInfo) -> str:
    """
    The main title in Dutch: the title tagged nl or, when there's no xml:lang,
    the first title.
    """
    titles = list(main_title_info.titles)
    return next(
        (title.text for title in titles if (title.xml_lang or "nl") == "nl"),
        titles[0].text,
    )


def genre(desc: mods.Mods) -> sippy.LangStrings | None:
    """
    Map each mods:genre to a genre in its xml:lang. A genre without one is
    taken as Dutch.
    """
    genres = [
        sippy.LangString(lang=g.xml_lang or "nl", value=g.text) for g in desc.genres
    ]
    if len(genres) == 0:
        return None
    return sippy.LangStrings(root=genres)


def keywords(desc: mods.Mods) -> sippy.LangStrings | None:
    """
    Map each mods:topic under every mods:subject to a keyword in the topic's
    xml:lang; a topic without one is taken as Dutch.
    """
    topics = [
        sippy.LangString(lang=p.xml_lang or "nl", value=p.text)
        for subject in desc.subjects
        for p in subject.properties
        if isinstance(p, mods.Topic)
    ]
    if len(topics) == 0:
        return None
    return sippy.LangStrings(root=topics)


def licenses(desc: mods.Mods) -> list[sippy.Concept]:
    """
    Map each mods:note[@type="license"] to a license, the way the dc+schema profile
    maps dcterms:license.
    """
    return [license(note.text) for note in desc.notes if note.type == "license"]


def places(desc: mods.Mods) -> list[sippy.Place]:
    """
    Map each mods:originInfo/mods:place to a place named by its mods:placeTerm
    elements.
    """
    result = []
    for info in desc.origin_infos:
        for place in info.places:
            terms = [term for term in place.terms if term.type == "text"]
            if len(terms) == 0:
                continue
            names: dict[str, str] = {}
            for term in terms:
                names.setdefault(term.xml_lang or "nl", term.text)
            if "nl" not in names:
                names = {"nl": terms[0].text, **names}
            result.append(sippy.Place(name=sippy.UniqueLangStrings.codes(**names)))
    return result


def abraham_ids(desc: mods.Mods) -> list[sippy.LocalIdentifier]:
    """
    Map the mods:identifier[@type="abraham_id"] of the
    mods:relatedItem[@type="series"] to a local identifier of type abraham_id.
    """
    return [
        local_identifier("abraham_id", p.text)
        for item in desc.related_items
        if item.type == "series"
        for p in item.properties
        if isinstance(p, mods.Identifier) and p.type == "abraham_id"
    ]
