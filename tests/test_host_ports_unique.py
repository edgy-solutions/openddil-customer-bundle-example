"""tools/check_host_ports.py: two services of one project must not publish one host port.

Pure unit tests on small projects in the shape `docker compose config
--format json` prints. No docker, no container, no port bound. The real
base-plus-overlay project is checked by the compose-validate workflow, which
has both repositories side by side.
"""
from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path

import pytest

_PATH = Path(__file__).resolve().parents[1] / "tools" / "check_host_ports.py"
_spec = importlib.util.spec_from_file_location("check_host_ports", _PATH)
chp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(chp)


def _port(published, target=4197, protocol="tcp", host_ip=None):
    entry = {"mode": "ingress", "target": target, "protocol": protocol}
    if published is not None:
        entry["published"] = str(published)
    if host_ip is not None:
        entry["host_ip"] = host_ip
    return entry


def _project(**services):
    return {"name": "p", "services": {name.replace("_", "-"): {"ports": ports} for name, ports in services.items()}}


def test_two_services_on_one_host_port_clash_and_both_are_named():
    project = _project(cm_intake_01=[_port(4197)], relay_egress=[_port(4197)], other=[_port(8080, 80)])
    assert chp.clashes(project) == ["host port 4197/tcp is published by cm-intake-01, relay-egress"]


def test_same_container_port_on_different_host_ports_is_no_clash():
    project = _project(cm_intake_01=[_port(4197)], relay_egress=[_port(4199)])
    assert chp.clashes(project) == []


def test_a_published_port_given_as_a_number_is_read_like_its_text():
    # `config --format json` writes the published port as text; a project
    # written by hand, or by another tool, may hold a number.
    number = {"mode": "ingress", "target": 4197, "protocol": "tcp", "published": 4197}
    project = _project(a=[number], b=[_port(4197)])
    assert chp.clashes(project) == ["host port 4197/tcp is published by a, b"]
    assert chp.clashes(_project(a=[number], b=[dict(number, published=4199)])) == []


@pytest.mark.parametrize("value", [4197.5, True, [4197]])
def test_a_published_port_that_is_no_whole_number_is_refused(value):
    entry = {"mode": "ingress", "target": 4197, "protocol": "tcp", "published": value}
    with pytest.raises(chp.InputError):
        chp.publishes(_project(a=[entry]))


def test_three_services_on_one_port_give_one_line_naming_all_three():
    project = _project(a=[_port(9000)], b=[_port(9000)], c=[_port(9000)])
    assert chp.clashes(project) == ["host port 9000/tcp is published by a, b, c"]


def test_tcp_and_udp_on_one_number_do_not_clash():
    project = _project(a=[_port(3000, protocol="tcp")], b=[_port(3000, protocol="udp")])
    assert chp.clashes(project) == []


def test_two_different_host_addresses_do_not_clash():
    project = _project(a=[_port(5000, host_ip="127.0.0.1")], b=[_port(5000, host_ip="127.0.0.2")])
    assert chp.clashes(project) == []


@pytest.mark.parametrize("every", [None, "", "0.0.0.0", "::"])
def test_every_address_clashes_with_one_address(every):
    project = _project(a=[_port(5000, host_ip="127.0.0.1")], b=[_port(5000, host_ip=every)])
    assert chp.clashes(project) == ["host port 5000/tcp is published by a, b"]


def test_a_range_clashes_port_by_port():
    project = _project(a=[_port("8000-8002")], b=[_port(8001)], c=[_port(8003)])
    assert chp.clashes(project) == ["host port 8001/tcp is published by a, b"]


def test_a_port_docker_picks_cannot_clash():
    project = _project(a=[_port(None)], b=[_port(None)], c=[_port("")])
    assert chp.clashes(project) == []
    assert chp.publishes(project) == []


def test_one_service_publishing_a_port_twice_is_not_reported_as_two_services():
    project = _project(a=[_port(7000, host_ip="127.0.0.1"), _port(7000, host_ip="127.0.0.1")])
    assert chp.clashes(project) == []


def test_services_without_ports_are_fine():
    assert chp.clashes({"services": {"a": {}, "b": {"ports": None}, "c": {"ports": []}}}) == []


@pytest.mark.parametrize(
    "project",
    [
        [],
        {},
        {"services": []},
        {"services": {"a": []}},
        {"services": {"a": {"ports": "4197:4197"}}},
        {"services": {"a": {"ports": ["4197:4197"]}}},
        {"services": {"a": {"ports": [{"published": "http", "target": 80}]}}},
        {"services": {"a": {"ports": [{"published": "9-3", "target": 80}]}}},
        {"services": {"a": {"ports": [{"published": "70000", "target": 80}]}}},
    ],
)
def test_input_that_is_not_a_resolved_project_is_refused(project):
    with pytest.raises(chp.InputError):
        chp.clashes(project)


def _run(monkeypatch, capsys, text=None, argv=("check_host_ports.py",)):
    if text is not None:
        monkeypatch.setattr("sys.stdin", io.StringIO(text))
    rc = chp.main(list(argv))
    captured = capsys.readouterr()
    return rc, captured.out, captured.err


def test_main_exit_1_names_the_port_and_the_services(monkeypatch, capsys):
    project = _project(cm_intake_01=[_port(4197)], relay_egress=[_port(4197)])
    rc, out, _ = _run(monkeypatch, capsys, json.dumps(project))
    assert rc == 1
    assert out.splitlines() == [
        "CLASH: host port 4197/tcp is published by cm-intake-01, relay-egress",
        "check_host_ports: 1 host port(s) published by more than one service",
    ]


def test_main_exit_0_counts_what_it_read(monkeypatch, capsys):
    project = _project(a=[_port(4197), _port(8080, 80)], b=[_port(4199)], c=[])
    rc, out, _ = _run(monkeypatch, capsys, json.dumps(project))
    assert rc == 0
    assert out.strip() == "check_host_ports: 2 service(s) publish 3 host port(s), none twice"


def test_main_reads_a_file_argument(tmp_path, monkeypatch, capsys):
    path = tmp_path / "config.json"
    path.write_text(json.dumps(_project(a=[_port(1234)], b=[_port(1234)])), encoding="utf-8")
    rc, out, _ = _run(monkeypatch, capsys, argv=("check_host_ports.py", str(path)))
    assert rc == 1 and "host port 1234/tcp is published by a, b" in out


@pytest.mark.parametrize("text", ["", "not json {", "services:\n  a: {}\n", "[1, 2]"])
def test_main_exit_2_on_unreadable_input_without_echoing_it(monkeypatch, capsys, text):
    rc, out, err = _run(monkeypatch, capsys, text + "SENTINEL-VALUE" if text else text)
    assert rc == 2
    assert out == ""
    assert err.startswith("check_host_ports: cannot read the project: ")
    assert "SENTINEL-VALUE" not in err


def test_main_exit_2_on_a_missing_file(tmp_path, monkeypatch, capsys):
    rc, out, err = _run(monkeypatch, capsys, argv=("check_host_ports.py", str(tmp_path / "absent.json")))
    assert rc == 2 and out == ""
    assert err.strip() == "check_host_ports: cannot read the project: FileNotFoundError"
