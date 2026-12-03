"""label-policy/index.json names files that exist, one of them nation-only.

The policy content is checked by the label library that loads it
(openddil-contracts, lib/python/openddil_labels). Here, only the index and the
two things a deployment can get wrong on its own: a file that is missing, and a
no-body policy with more than the nation dimension.
"""
import json
import pathlib

DIR = pathlib.Path(__file__).resolve().parents[1] / "label-policy"


def _load(name):
    return json.loads((DIR / name).read_text(encoding="utf-8"))


def test_the_index_names_held_files_and_each_has_its_own_id():
    index = _load("index.json")["policy_set"]
    assert set(index) == {"active", "no_body", "files"}
    assert index["active"] in index["files"] and index["no_body"] in index["files"]
    ids = [_load(name)["policy"]["id"] for name in index["files"]]
    assert len(set(ids)) == len(ids)
    on_disk = {p.name for p in DIR.glob("*.json")} - {"index.json"}
    assert on_disk == set(index["files"])


def test_the_no_body_policy_is_nation_only():
    policy = _load(_load("index.json")["policy_set"]["no_body"])["policy"]
    assert [d["name"] for d in policy["dimensions"]] == ["nation"]
    assert policy["dimensions"][0]["widen_roles"] == []
