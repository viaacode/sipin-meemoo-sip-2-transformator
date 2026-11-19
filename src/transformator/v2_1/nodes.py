"""
Partial sippy objects keyed by UUID, and how to turn them into a tree.

Every metadata file in a SIP is parsed into `Nodes`: a dict from the UUID of an
object to a partial of its sippy model. A partial holds only the fields its own
file can fill completely, i.e. plain values and `sippy.Reference`s. Partials for
the same UUID coming from different files are merged: a field both of them set
must have the same value, except a list, which gets the items of both, e.g. the
local identifiers of an entity in its PREMIS and in its MODS.

Fields that embed another object (e.g. the files of a representation) are never
part of a partial. The XML only links a child to its parent by UUID, so these
fields are filled in by `build_tree`, which follows the edges in `EMBED`.
"""

from collections import defaultdict
from functools import partial
from typing import Any

import sippy

from .utils import TransformatorError

Node = partial[Any]
Nodes = dict[str, Node]
Embed = dict[tuple[type, str], tuple[type, str]]


# (child model, child field referencing its parent) -> (parent model, parent field embedding the child)
EMBED: Embed = {
    (sippy.File, "is_included_in"): (sippy.DigitalRepresentation, "includes"),
    (sippy.DigitalRepresentation, "represents"): (
        sippy.IntellectualEntity,
        "is_represented_by",
    ),
    (sippy.CarrierRepresentation, "represents"): (
        sippy.IntellectualEntity,
        "is_represented_by",
    ),
}


def merge_nodes(*parts: Nodes) -> Nodes:
    merged: Nodes = {}
    for nodes in parts:
        for id, node in nodes.items():
            merged[id] = merge_node(id, merged[id], node) if id in merged else node
    return merged


def merge_node(id: str, a: Node, b: Node) -> Node:
    if a.func is not b.func:
        raise TransformatorError(
            f"Object {id} is both a {model_name(a)} and a {model_name(b)}."
        )
    shared = {
        key: merge_value(id, key, a.keywords[key], b.keywords[key])
        for key in a.keywords.keys() & b.keywords.keys()
    }
    return partial(a.func, **(a.keywords | b.keywords | shared))


def merge_value(id: str, key: str, a: Any, b: Any) -> Any:
    """
    The value of a field set by two files: the value they agree on, or for a
    list, the items of `a` followed by the items of `b` that `a` lacks.
    """
    if a == b:
        return a
    if isinstance(a, list) and isinstance(b, list):
        return a + [item for item in b if item not in a]
    raise TransformatorError(f"Object {id} has conflicting values for {key}.")


def build_tree(nodes: Nodes, embed: Embed = EMBED) -> Any:
    """
    Build the single root object of `nodes`, embedding every child in its parent.
    """
    children: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    child_ids: set[str] = set()

    for id, node in nodes.items():
        for (child_model, ref_field), (_, embed_field) in embed.items():
            if node.func is not child_model:
                continue
            for ref in as_list(node.keywords[ref_field]):
                if ref.id not in nodes:
                    raise TransformatorError(
                        f"Object {id} references unknown object {ref.id}."
                    )
                children[ref.id][embed_field].append(id)
                child_ids.add(id)

    roots = [id for id in nodes if id not in child_ids]
    if len(roots) != 1:
        raise TransformatorError(f"Expected exactly one root object, found {roots}.")

    return build_node(roots[0], nodes, children, embed)


def build_node(
    id: str, nodes: Nodes, children: dict[str, dict[str, list[str]]], embed: Embed
) -> Any:
    """
    Build a node after building its children, so every embedding field is filled in.
    """
    node = nodes[id]
    embed_fields = {
        field for parent_model, field in embed.values() if node.func is parent_model
    }
    return node(
        **{
            field: [build_node(c, nodes, children, embed) for c in children[id][field]]
            for field in embed_fields
        }
    )


def as_list(value: sippy.Reference | list[sippy.Reference]) -> list[sippy.Reference]:
    return value if isinstance(value, list) else [value]


def model_name(node: Node) -> str:
    return getattr(node.func, "__name__", repr(node.func))
