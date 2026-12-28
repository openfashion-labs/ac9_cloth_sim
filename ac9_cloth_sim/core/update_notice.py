# SPDX-License-Identifier: GPL-3.0-or-later
"""Whether a newer version of the add-on is in the repository's index Blender already copied, without Blender.

The add-on never asks the network itself (Blender's rule for extensions: only Blender syncs a repository, and only
when online access is allowed). Blender keeps the last index it fetched at <repository>/.blender_ext/index.json; this
reads it and compares the newest version this Blender and this platform can install with the installed one.

What the person closed is kept in a small JSON next to the add-on's user files (kept across updates):
  {"dismissed": "<version>", "sync_offer_done": true}
- the line about a new version stays closed for that version only; a later version shows it again;
- the one-time offer to check for updates automatically never comes back once pressed or closed.
"""
import json
import re

INDEX_PATH = ('.blender_ext', 'index.json')     # Blender's REPO_LOCAL_JSON, relative to the repository directory
STATE_NAME = 'update_notice.json'
_VERSION_RE = re.compile(r'^\s*(\d+)\.(\d+)\.(\d+)\s*$')
_MAX_BYTES = 4 * 1024 * 1024


def parse_version(text):
    """'1.2.3' -> (1, 2, 3); anything else (a pre-release suffix too) -> None, so it never counts as newer."""
    m = _VERSION_RE.match(text) if isinstance(text, str) else None
    return tuple(int(g) for g in m.groups()) if m else None


def _blender_ok(entry, blender_version):
    low = parse_version(entry.get('blender_version_min', '0.0.0'))
    if low is None or tuple(blender_version[:3]) < low:
        return False
    high = entry.get('blender_version_max')
    if high is not None:                                   # exclusive, as Blender reads it
        high = parse_version(high)
        if high is None or tuple(blender_version[:3]) >= high:
            return False
    return True


def newest(index, package_id, blender_version, platform=None):
    """The newest version string of package_id in an index this Blender (and platform, when known) can install."""
    best = None
    rows = index.get('data') if isinstance(index, dict) else None
    for entry in rows if isinstance(rows, list) else ():
        if not isinstance(entry, dict) or entry.get('id') != package_id:
            continue
        v = parse_version(entry.get('version'))
        if v is None or not _blender_ok(entry, blender_version):
            continue
        platforms = entry.get('platforms')
        if platform and isinstance(platforms, list) and platforms and platform not in platforms:
            continue
        if best is None or v > best[0]:
            best = (v, entry['version'].strip())
    return best[1] if best else None


def read_index(path):
    """The parsed index at path, or None when it is missing, too large or not JSON."""
    try:
        with open(path, 'rb') as f:
            data = f.read(_MAX_BYTES + 1)
        if len(data) > _MAX_BYTES:
            return None
        return json.loads(data.decode('utf-8'))
    except (OSError, UnicodeError, ValueError):
        return None


def read_state(path):
    try:
        with open(path, encoding='utf-8') as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, UnicodeError, ValueError):
        return {}


def write_state(path, state):
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(state, f, ensure_ascii=False, indent=1, sort_keys=True)


def newer_to_show(installed, latest, state):
    """latest when it is newer than installed and the person has not closed the line for it, else None."""
    a, b = parse_version(installed), parse_version(latest)
    if a is None or b is None or b <= a:
        return None
    if parse_version(state.get('dismissed')) == b:
        return None
    return latest


def offer_sync(sync_on_startup, online_access, state):
    """The one-time offer: only when Blender does not check this repository at start-up, online access is allowed
    (otherwise turning it on would check nothing) and the person has not pressed or closed it before."""
    return (not sync_on_startup) and bool(online_access) and not state.get('sync_offer_done')
