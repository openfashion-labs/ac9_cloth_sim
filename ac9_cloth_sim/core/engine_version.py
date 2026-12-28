# SPDX-License-Identifier: GPL-3.0-or-later
"""Whether the physics engine in Blender's shared wheel folder is the one this build was made for. No bpy.

Blender keeps one copy of a package for all extensions, the newest version any enabled one bundles
(_bpy_internal/extensions/wheel_manager.py). An extension with a newer newton or warp-lang therefore replaces this
add-on's: a newer newton stopped every run with a reason about solver/newton_patch, a newer warp alone was not noticed
at all (public issue 43, 2026-12-24)."""
import json
import re
import tomllib
from importlib import metadata
from pathlib import Path

PACKAGES = {'newton': 'newton', 'warp': 'warp-lang'}      # module -> distribution
LABELS = {'newton': 'Newton', 'warp': 'Warp'}


def _canonical(name):
    return re.sub(r'[-_.]+', '-', name).lower()


def _manifest(folder):
    try:
        with (Path(folder) / 'blender_manifest.toml').open('rb') as stream:
            return tomllib.load(stream)
    except (OSError, ValueError):
        return {}


def bundled(folder):
    """{module: version} of the engine wheels an extension's manifest lists; {} when it lists none or is unreadable."""
    wheels = _manifest(folder).get('wheels')
    modules = {dist: module for module, dist in PACKAGES.items()}
    found = {}
    for wheel in wheels if isinstance(wheels, list) else ():
        parts = str(wheel).replace('\\', '/').rsplit('/', 1)[-1].split('-')
        if len(parts) >= 5 and _canonical(parts[0]) in modules:
            found[modules[_canonical(parts[0])]] = parts[1]
    return found


def expected(addon):
    """What this build needs: the split release's contract, else the wheels of its own manifest (the all-in-one ZIP).
    {} for a checkout, which bundles nothing."""
    path = Path(addon) / 'runtime_contract.json'
    if path.is_file():
        return dict(json.loads(path.read_text(encoding='utf8'))['modules'])
    return bundled(addon)


def installed(module, origin):
    """The version of the package beside `origin` (the module's __init__.py), or None when it cannot be told."""
    site = Path(origin).parent.parent
    versions = {d.version for d in metadata.distributions(name=PACKAGES[module], path=[str(site)])}
    return versions.pop() if len(versions) == 1 else None


def mismatches(needed, origins):
    """[(module, installed version, needed version)] of the packages whose version is known and is another one."""
    rows = []
    for module, version in needed.items():
        origin = origins.get(module)
        have = installed(module, origin) if origin and module in PACKAGES else None
        if have is not None and have != version:
            rows.append((module, have, version))
    return rows


def _number(version):
    return tuple(int(n) for n in re.findall(r'\d+', version)[:3])


def sources(rows, folders):
    """The shown names of the extensions (their folders) that bundle a mismatched package newer than needed: all of
    them, since Blender goes on to the next newest when only the first is disabled."""
    names = []
    for folder in folders:
        wheels = bundled(folder)
        if any(module in wheels and _number(wheels[module]) > _number(need) for module, _have, need in rows):
            name = str(_manifest(folder).get('name') or Path(folder).name)
            if name not in names:
                names.append(name)
    return names
