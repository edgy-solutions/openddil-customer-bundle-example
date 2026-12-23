#!/usr/bin/env python3
"""Fail when two services of one compose project publish the same host port.

`docker compose config` accepts a project in which two services publish one
host port. The clash shows only at `up`, when the second container cannot
bind. This reads the resolved project and reports each clash by name.

Input: the JSON that `docker compose ... config --format json` prints, as a
file argument or on standard input. Nothing is started and no image is pulled.

    docker compose -f base.yml -f overlay.yml config --format json \
        | python3 tools/check_host_ports.py

What it covers: the services `config` prints, which are the ones with no
profile plus those of any profile switched on for that call. Two publishes
clash when the protocol is the same, the published ports overlap (a range
counts port by port), and the host addresses overlap: the same address, or
either side bound to every address (no address, 0.0.0.0 or ::). A port with
no published number gets a free one from docker and cannot clash.

Exit 0: no clash. Exit 1: at least one, each on its own line. Exit 2: the
input could not be read as a compose project.
"""
from __future__ import annotations

import json
import sys

_EVERY_ADDRESS = {"", "0.0.0.0", "::", "[::]"}


class InputError(ValueError):
    """The input is not a resolved compose project."""


def _published_range(value) -> range | None:
    """The host ports one entry publishes, or None when docker picks the port."""
    if value is None or value == "":
        return None
    text = str(value)
    first, _, last = text.partition("-")
    try:
        lo = int(first)
        hi = int(last) if last else lo
    except ValueError as exc:
        raise InputError(f"a published port is not a number or a range: {text!r}") from exc
    if lo < 1 or hi < lo or hi > 65535:
        raise InputError(f"a published port is out of range: {text!r}")
    return range(lo, hi + 1)


def publishes(project: dict) -> list[tuple[str, str, str, int]]:
    """Every (service, protocol, host address, host port) the project publishes."""
    services = project.get("services") if isinstance(project, dict) else None
    if not isinstance(services, dict):
        raise InputError("no `services` mapping; is this `docker compose config --format json` output?")
    out = []
    for name in sorted(services):
        service = services[name]
        if not isinstance(service, dict):
            raise InputError(f"service {name!r} is not a mapping")
        ports = service.get("ports") or []
        if not isinstance(ports, list):
            raise InputError(f"service {name!r}: `ports` is not a list")
        for entry in ports:
            if not isinstance(entry, dict):
                # The short form ("4197:4197") is what a compose file holds;
                # `config` always prints the long form. Refuse to guess.
                raise InputError(
                    f"service {name!r}: a port entry is not in the long form; "
                    "pass `docker compose config --format json` output, not a compose file"
                )
            ports_range = _published_range(entry.get("published"))
            if ports_range is None:
                continue
            protocol = str(entry.get("protocol") or "tcp").lower()
            address = str(entry.get("host_ip") or "")
            for port in ports_range:
                out.append((name, protocol, address, port))
    return out


def _addresses_overlap(a: str, b: str) -> bool:
    return a == b or a in _EVERY_ADDRESS or b in _EVERY_ADDRESS


def clashes(project: dict) -> list[str]:
    """One line per host port that more than one service publishes."""
    by_port: dict[tuple[str, int], list[tuple[str, str]]] = {}
    for name, protocol, address, port in publishes(project):
        by_port.setdefault((protocol, port), []).append((name, address))
    lines = []
    for (protocol, port), holders in sorted(by_port.items(), key=lambda kv: (kv[0][1], kv[0][0])):
        names = set()
        for i, (name_a, addr_a) in enumerate(holders):
            for name_b, addr_b in holders[i + 1:]:
                if name_a != name_b and _addresses_overlap(addr_a, addr_b):
                    names.update((name_a, name_b))
        if names:
            lines.append(f"host port {port}/{protocol} is published by {', '.join(sorted(names))}")
    return lines


def main(argv: list[str]) -> int:
    if len(argv) > 2:
        print("usage: check_host_ports.py [config.json]   (or the JSON on standard input)", file=sys.stderr)
        return 2
    try:
        if len(argv) == 2:
            with open(argv[1], encoding="utf-8") as handle:
                project = json.load(handle)
        else:
            project = json.load(sys.stdin)
        found = clashes(project)
        published = publishes(project)
    except (OSError, ValueError) as exc:
        # The input may hold settings from the environment: say what kind of
        # fault it was, never echo the input.
        reason = str(exc) if isinstance(exc, InputError) else type(exc).__name__
        print(f"check_host_ports: cannot read the project: {reason}", file=sys.stderr)
        return 2
    if found:
        for line in found:
            print(f"CLASH: {line}")
        print(f"check_host_ports: {len(found)} host port(s) published by more than one service")
        return 1
    services = {name for name, _, _, _ in published}
    print(f"check_host_ports: {len(services)} service(s) publish {len(published)} host port(s), none twice")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
