from itertools import chain
from pathlib import Path
from functools import partial

from ..models import mods
import sippy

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
    main_title = next(iter(main_title_info.titles))

    date_created = next(chain(*[info.dates_created for info in desc.origin_infos]))
    if date_created.encoding != "edtf":
        raise TransformatorError(
            "Date created must have attribute 'encoding' set to 'edtf'"
        )

    # Every field is set explicitly (see sippy's SET_FIELDS_EXPLICIT); the ones
    # set to None or [] are not mapped from MODS yet.
    entity = partial(
        sippy.IntellectualEntity,
        name=sippy.UniqueLangStrings.codes(nl=main_title.text),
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
        keywords=None,
        in_language=[],
        license=[],
        copyright_holder=[],
        rights=None,
        # TODO: map type and format from mods:typeOfResource (#BICP30)
        type=sippy.EntityClass.newspaper_edition,
        format=sippy.String(value="newspaper"),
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


def genre(desc: mods.Mods) -> sippy.LangStrings | None:
    """
    Map each mods:genre to a Dutch genre.
    """
    genres = [sippy.LangString(lang="nl", value=g.text) for g in desc.genres]
    if len(genres) == 0:
        return None
    return sippy.LangStrings(root=genres)
