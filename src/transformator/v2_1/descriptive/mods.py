from itertools import chain
from pathlib import Path
from functools import partial

from ..models import mods
import sippy
from sippy.vocabulary import Format

from ..utils import TransformatorError
from ..nodes import Nodes


def parse_mods(path: Path) -> Nodes:
    """
    Parse a MODS descriptive metadata file into a partial intellectual entity.

    The partial is keyed by the untyped mods:identifier, which holds the UUID of
    the intellectual entity in the package PREMIS file.
    """
    desc = mods.Mods.from_xml(path)

    entity_id = next(id.text for id in desc.identifiers if id.type is None)

    main_title_info = next(info for info in desc.title_infos if info.type is None)

    date_created = next(chain(*[info.dates_created for info in desc.origin_infos]))
    if date_created.encoding != "edtf":
        raise TransformatorError(
            "Date created must have attribute 'encoding' set to 'edtf'"
        )

    entity_class, entity_format = type_of_resource(desc)

    # Every field is set explicitly (see sippy's SET_FIELDS_EXPLICIT); the ones
    # set to None or [] are not mapped from MODS yet.
    entity = partial(
        sippy.IntellectualEntity,
        name=sippy.UniqueLangStrings.codes(nl=dutch_title(main_title_info)),
        alternative_name=None,
        duration=None,
        available=None,
        description=None,
        abstract=None,
        date_created=sippy.EDTF_level1(value=date_created.text),
        date_published=None,
        publisher=[],
        creator=[],
        contributor=[],
        spatial=[],
        temporal=None,
        keywords=keywords(desc),
        in_language=[],
        license=[],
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
    if value not in TYPES_OF_RESOURCE:
        raise TransformatorError(
            f"Unsupported mods:typeOfResource '{value}', expected one of "
            + ", ".join(f"'{t}'" for t in TYPES_OF_RESOURCE)
        )
    return TYPES_OF_RESOURCE[value]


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
