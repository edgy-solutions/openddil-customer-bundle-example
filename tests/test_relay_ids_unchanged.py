"""The relay's consumer identities keep their pre-rename values.

The relay configs were renamed from Connect to relay, but a consumer group or
AMQP consumer tag is the broker's record of who has read what. Renaming one
would start the relay over from the configured offset and leave the old group
behind. These values are pinned literals; this test fails if a rename reaches
them.
"""
from __future__ import annotations

import pathlib

import pytest
import yaml

BUNDLE_ROOT = pathlib.Path(__file__).resolve().parents[1]

PINNED = [
    ("relay/openddil-customer-relay.yaml", ("input", "kafka_franz", "consumer_group"), "connect-sim-a-mapper"),
    ("relay/relay-egress.yaml", ("input", "kafka_franz", "consumer_group"), "connect-system-b-egress"),
    ("relay/relay-sim-a-amqp.yaml", None, "openddil-connect-sim-a"),
]


def _find(node, key):
    """Every value under `key` anywhere in a parsed YAML tree."""
    if isinstance(node, dict):
        for k, v in node.items():
            if k == key:
                yield v
            yield from _find(v, key)
    elif isinstance(node, list):
        for v in node:
            yield from _find(v, key)


@pytest.mark.parametrize("path,keys,expected", PINNED, ids=[p[0] for p in PINNED])
def test_consumer_identity_is_unchanged(path, keys, expected):
    doc = yaml.safe_load((BUNDLE_ROOT / path).read_text())
    if keys is None:
        assert expected in list(_find(doc, "consumer_tag"))
    else:
        node = doc
        for k in keys:
            node = node[k]
        assert node == expected
