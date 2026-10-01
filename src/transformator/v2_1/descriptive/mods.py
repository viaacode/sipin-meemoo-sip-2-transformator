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

    entity = partial(
        sippy.IntellectualEntity,
        name=sippy.UniqueLangStrings.codes(nl=main_title.text),
        date_created=sippy.EDTF_level1(value=date_created.text),
        format=sippy.String(value="newspaper"),
    )
    return {entity_id: entity}
