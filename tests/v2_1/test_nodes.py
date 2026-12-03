from dataclasses import dataclass, field
from functools import partial

import pytest

from sippy import Reference
from transformator.v2_1.nodes import merge_nodes, build_tree
from transformator.v2_1.utils import TransformatorError


@dataclass
class Parent:
    id: str
    name: str = ""
    children: list = field(default_factory=list)


@dataclass
class Child:
    id: str
    parent: Reference


EMBED = {(Child, "parent"): (Parent, "children")}


def test_merge_combines_disjoint_keys():
    merged = merge_nodes(
        {"a": partial(Parent, id="a")}, {"a": partial(Parent, name="x")}
    )
    assert merged["a"]() == Parent(id="a", name="x")


def test_merge_allows_equal_shared_key():
    merged = merge_nodes({"a": partial(Parent, id="a")}, {"a": partial(Parent, id="a")})
    assert merged["a"]() == Parent(id="a")


def test_merge_rejects_conflicting_values():
    with pytest.raises(TransformatorError):
        merge_nodes({"a": partial(Parent, id="a")}, {"a": partial(Parent, id="b")})


def test_merge_unites_lists():
    merged = merge_nodes(
        {"a": partial(Parent, children=["x", "y"])},
        {"a": partial(Parent, children=["y", "z"])},
    )
    assert merged["a"].keywords["children"] == ["x", "y", "z"]


def test_merge_rejects_a_list_and_a_value():
    with pytest.raises(TransformatorError):
        merge_nodes(
            {"a": partial(Parent, children=["x"])}, {"a": partial(Parent, children="x")}
        )


def test_merge_rejects_different_models():
    with pytest.raises(TransformatorError):
        merge_nodes({"a": partial(Parent, id="a")}, {"a": partial(Child, id="a")})


def test_build_tree_embeds_children():
    nodes = {
        "c": partial(Child, id="c", parent=Reference(id="p")),
        "p": partial(Parent, id="p"),
    }
    tree = build_tree(nodes, EMBED)
    assert tree == Parent(id="p", children=[Child(id="c", parent=Reference(id="p"))])


def test_build_tree_sets_empty_embedding_field():
    tree = build_tree({"p": partial(Parent, id="p", children=None)}, EMBED)
    assert tree.children == []


def test_build_tree_rejects_unknown_reference():
    nodes = {
        "c": partial(Child, id="c", parent=Reference(id="missing")),
        "p": partial(Parent, id="p"),
    }
    with pytest.raises(TransformatorError):
        build_tree(nodes, EMBED)


def test_build_tree_rejects_multiple_roots():
    nodes = {"p": partial(Parent, id="p"), "q": partial(Parent, id="q")}
    with pytest.raises(TransformatorError):
        build_tree(nodes, EMBED)
