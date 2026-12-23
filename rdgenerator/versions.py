"""Discover official RustDesk releases without changing the fork's default."""
import logging
import re

import requests
from django.core.cache import cache

logger = logging.getLogger(__name__)

RELEASES_URL = 'https://api.github.com/repos/rustdesk/rustdesk/releases'
MASTER = 'master'
DEFAULT_VERSION = '1.5.5'
MIN_VERSION = (1, 5, 0)
LEGACY_VERSIONS = [f'1.4.{patch}' for patch in range(9, -1, -1)]

CACHE_KEY = 'rustdesk_release_versions'
CACHE_TIMEOUT = 60 * 60          # refresh the list at most once an hour
FAILURE_CACHE_TIMEOUT = 5 * 60   # retry a failed refresh after five minutes
REQUEST_TIMEOUT = 5

# Used only when GitHub cannot be reached and nothing has been cached yet.
# Every tag here is still published, so these stay buildable.
FALLBACK_VERSIONS = [
    (DEFAULT_VERSION, False),
    ('1.5.4', False),
    ('1.5.3', False),
    ('1.5.1', False),
    ('1.5.0', False),
]

# Release tags look like "1.5.4" or "1.5.0-beta.1"; non-version tags such as
# "nightly" and "fdroid-version" do not match.
_VERSION_RE = re.compile(r'([0-9]{1,6})\.([0-9]{1,6})\.([0-9]{1,6})(?:[-+][A-Za-z0-9.-]+)?')

# Last successful result in this process, so a GitHub outage falls back to a
# recent list instead of the hard-coded one.
_last_good = None


def _parse_version(tag):
    """Return (major, minor, patch) for a release tag, or None."""
    match = _VERSION_RE.fullmatch(tag)
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


def _fetch_versions():
    """Fetch and filter the official releases, newest first.

    Returns a list of ``(tag, is_prerelease)`` tuples.
    """
    response = requests.get(
        RELEASES_URL,
        params={'per_page': 100},
        headers={'Accept': 'application/vnd.github+json'},
        timeout=REQUEST_TIMEOUT,
    )
    response.raise_for_status()

    versions = []
    seen = set()
    for release in response.json():
        tag = (release.get('tag_name') or '').strip()
        parsed = _parse_version(tag)
        if release.get('draft') or tag in seen:
            continue
        if parsed is None or parsed < MIN_VERSION:
            continue
        seen.add(tag)
        versions.append((tag, bool(release.get('prerelease'))))

    # Highest version first; a stable release wins over a pre-release of the
    # same base version (e.g. 1.5.0 before 1.5.0-beta.1).
    versions.sort(key=lambda item: (_parse_version(item[0]), not item[1]), reverse=True)
    return versions


def get_release_versions():
    """Return ``[(tag, is_prerelease)]`` for supported releases, newest first."""
    global _last_good

    versions = cache.get(CACHE_KEY)
    if versions:
        return versions

    try:
        versions = _fetch_versions()
        if not versions:
            raise ValueError('GitHub returned no usable release versions')
    except Exception as exc:
        logger.warning('Could not fetch RustDesk releases: %s', exc)
        versions = list(_last_good or FALLBACK_VERSIONS)
        cache.set(CACHE_KEY, versions, FAILURE_CACHE_TIMEOUT)
        return versions

    _last_good = versions
    cache.set(CACHE_KEY, versions, CACHE_TIMEOUT)
    return versions


def version_choices():
    """Choices for the version picker: master first, then releases."""
    choices = [(MASTER, 'master (nightly build)')]
    # A stale or incomplete response must not make the browser select master.
    releases = dict(get_release_versions())
    for tag, prerelease in FALLBACK_VERSIONS:
        releases.setdefault(tag, prerelease)
    releases[DEFAULT_VERSION] = False
    for tag in sorted(releases, key=_parse_version, reverse=True):
        prerelease = releases[tag]
        label = f'{tag} (pre-release)' if prerelease else tag
        choices.append((tag, label))
    choices.extend((tag, tag) for tag in LEGACY_VERSIONS)
    return choices


def is_supported_version(value):
    """Only allow known tags, including the fork's offline and legacy choices."""
    if not isinstance(value, str):
        return False
    if value == MASTER or value in LEGACY_VERSIONS or value in dict(FALLBACK_VERSIONS):
        return True
    return _parse_version(value) is not None and value in dict(get_release_versions())
