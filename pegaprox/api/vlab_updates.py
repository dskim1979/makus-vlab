# -*- coding: utf-8 -*-
"""
MOAVI Desk releases and updates: what the newest engine, console and MOAVI Desk client are, for
the admin's 업데이트 screen, the web portal's client notice and the client's own update check.

  GET    /api/vlab/client/update                  ?os=windows|macos|android&arch=x64|arm64&version=  public
                                                  the client release for that OS (before sign-in too)
  GET    /api/vlab/me/client                      ?os=&arch=  the caller's client: newest, the versions
                                                  they last used, the downloads                vlab.desk
  GET    /api/vlab/admin/updates                  server / console / client releases, settings,
                                                  the users' client versions                  admin.settings
  PUT    /api/vlab/admin/updates                  {auto_check?, client_source?, client_pin?, manual?,
                                                  min_version?}                                admin.settings
  POST   /api/vlab/admin/updates/check            read the releases from GitHub now            admin.settings

Once a day (thread `vlab-updates`, the active HA instance, never in air-gap mode) the newest GitHub
release of the engine, the console and moavi-desk is read: version, notes, each OS's installer and
its size. They are kept in the server settings (`vlab_releases`), so HA peers have them too.

An admin may fix the client to one release (client_pin '1.1.9': that tag is read instead of the
newest) or type it in (client_source 'manual': version, notes, a download address per OS) - a
closed network has no GitHub. The oldest client still taken is the existing vlab_client.min_version.

Every signed-in client's /api/vlab/client/config call is counted (user, OS, version, last seen) for
the admin's 사용자 클라이언트 table.
"""

import logging
import os
import re
import threading
import time
from datetime import datetime, timezone

import requests
from flask import Blueprint, jsonify, request

from pegaprox.api import vlab as core
from pegaprox.utils.audit import get_client_ip, log_audit
from pegaprox.utils.auth import require_auth
from pegaprox.vlab import store

bp = Blueprint('vlab_updates', __name__)

_bad = core._bad
_user = core._user

REPOS = {
    'server': os.environ.get('VLAB_UPDATE_REPO_SERVER', 'dskim1979/makus-vlab'),
    'console': os.environ.get('VLAB_UPDATE_REPO_CONSOLE', 'dskim1979/makus-vlab-console'),
    'client': os.environ.get('VLAB_UPDATE_REPO_CLIENT', 'dskim1979/moavi-desk'),
}
GITHUB_API = os.environ.get('VLAB_UPDATE_GITHUB_API', 'https://api.github.com').rstrip('/')

SETTINGS_KEY = 'vlab_updates'
CACHE_KEY = 'vlab_releases'
CHECK_EVERY = 24 * 3600     # GitHub is read once a day
TICK_EVERY = 15 * 60        # the loop looks that often whether a day has passed
FIRST_DELAY = 90            # after a start, once the engine is up
NOTES_MAX = 20000
SEEN_DAYS = 30              # 사용자 클라이언트 counts clients seen this many days back

# installer slots: what a release's file is for
SLOTS = ('windows', 'windows-exe', 'macos-arm64', 'macos-x64', 'android')
SOURCES = ('github', 'manual')
OSES = ('windows', 'macos', 'android')

DEFAULTS = {
    'auto_check': True,
    'client_source': 'github',
    'client_pin': '',
    'manual': {'version': '', 'notes': '', 'published_at': '', 'downloads': {s: '' for s in SLOTS}},
}

_VERSION_RE = re.compile(r'^\d+(\.\d+){0,3}$')
_check_lock = threading.Lock()


# --- versions -------------------------------------------------------------------------------

def clean_version(v):
    v = str(v or '').strip()
    return v[1:] if v[:1] in ('v', 'V') else v


def vtuple(v):
    out = []
    for p in clean_version(v).split('.'):
        m = re.match(r'\d+', p)
        out.append(int(m.group()) if m else 0)
    while out and out[-1] == 0:
        out.pop()
    return tuple(out)


def is_older(current, other):
    """current < other (both like 1.2.3); False when either is missing."""
    if not clean_version(current) or not clean_version(other):
        return False
    return vtuple(current) < vtuple(other)


# --- settings -------------------------------------------------------------------------------

def _load(key):
    from pegaprox.api.helpers import load_server_settings
    v = (load_server_settings() or {}).get(key) or {}
    if isinstance(v, str):
        import json
        try:
            v = json.loads(v)
        except ValueError:
            v = {}
    return v if isinstance(v, dict) else {}


def _save(key, value):
    from pegaprox.api.helpers import load_server_settings, save_server_settings
    s = load_server_settings() or {}
    s[key] = value
    return save_server_settings(s)


def get_settings():
    saved = _load(SETTINGS_KEY)
    out = {k: saved.get(k, v) for k, v in DEFAULTS.items() if k != 'manual'}
    m = saved.get('manual') if isinstance(saved.get('manual'), dict) else {}
    dl = m.get('downloads') if isinstance(m.get('downloads'), dict) else {}
    out['manual'] = {'version': str(m.get('version') or ''), 'notes': str(m.get('notes') or ''),
                     'published_at': str(m.get('published_at') or ''),
                     'downloads': {s: str(dl.get(s) or '') for s in SLOTS}}
    return out


def air_gap():
    from pegaprox.api.helpers import load_server_settings
    return bool((load_server_settings() or {}).get('air_gap_mode', False))


def get_cache():
    return _load(CACHE_KEY)


# --- GitHub ---------------------------------------------------------------------------------

def slot_of(name):
    """Which installer a release file is: windows (MSI), windows-exe, macos-arm64, macos-x64, android."""
    n = (name or '').lower()
    if n.endswith('.msi'):
        return 'windows'
    if n.endswith('.exe'):
        return 'windows-exe'
    if n.endswith('.dmg') or n.endswith('.pkg'):
        if 'arm64' in n or 'aarch64' in n or 'apple' in n:
            return 'macos-arm64'
        return 'macos-x64'
    if n.endswith('.apk'):
        return 'android'
    return None


def _from_github(rel):
    """The parts of a GitHub release kept: version, title, notes, page, date, installers."""
    files = {}
    for a in rel.get('assets') or []:
        slot = slot_of(a.get('name'))
        if slot and slot not in files:
            files[slot] = {'name': a.get('name') or '', 'url': a.get('browser_download_url') or '',
                           'size': int(a.get('size') or 0)}
    return {
        'version': clean_version(rel.get('tag_name')),
        'tag': rel.get('tag_name') or '',
        'title': rel.get('name') or '',
        'notes': (rel.get('body') or '')[:NOTES_MAX],
        'url': rel.get('html_url') or '',
        'published_at': rel.get('published_at') or '',
        'downloads': files,
    }


def _fetch(repo, tag=''):
    path = f'releases/tags/{tag}' if tag else 'releases/latest'
    headers = {'Accept': 'application/vnd.github+json', 'User-Agent': 'MOAVI-Desk-Engine'}
    token = os.environ.get('VLAB_UPDATE_GITHUB_TOKEN', '').strip()
    if token:
        headers['Authorization'] = f'Bearer {token}'
    r = requests.get(f'{GITHUB_API}/repos/{repo}/{path}', headers=headers, timeout=15)
    if r.status_code == 404:
        raise LookupError(f'{repo}: no release {tag or "(latest)"}')
    if r.status_code != 200:
        raise RuntimeError(f'{repo}: GitHub answered {r.status_code}')
    return _from_github(r.json())


def check_now(who='system'):
    """Read the three releases and keep them. Returns the cache. A part that fails keeps what
    was read before and its error is listed."""
    with _check_lock:
        st = get_settings()
        old = get_cache()
        new = {'checked_at': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'errors': {}}
        for part, repo in REPOS.items():
            tag = ''
            if part == 'client' and st['client_pin']:
                tag = 'v' + clean_version(st['client_pin'])
            try:
                new[part] = _fetch(repo, tag)
            except Exception as e:
                new['errors'][part] = str(e)[:300]
                if isinstance(old.get(part), dict):
                    new[part] = old[part]
        if not _save(CACHE_KEY, new):
            logging.warning('[VLAB] updates: could not save the releases')
        if who != 'system' or new['errors']:
            logging.info(f"[VLAB] updates read by {who}: "
                         + ', '.join(f"{p} {(new.get(p) or {}).get('version', '-')}" for p in REPOS)
                         + (f" (errors: {new['errors']})" if new['errors'] else ''))
        return new


def _due():
    c = get_cache()
    try:
        last = datetime.fromisoformat(c.get('checked_at')).timestamp()
    except Exception:
        return True
    return time.time() - last >= CHECK_EVERY


def update_tick():
    """One round of the loop: read GitHub when a day has passed (auto_check on, no air gap)."""
    if air_gap() or not get_settings()['auto_check'] or not _due():
        return False
    check_now()
    return True


def _loop():
    time.sleep(FIRST_DELAY)
    while True:
        try:
            from pegaprox.core import ha
            if ha.is_active():
                update_tick()
        except Exception as e:
            logging.error(f'[VLAB] updates: {e}')
        time.sleep(TICK_EVERY)


_thread = None


def start_update_thread():
    global _thread
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=_loop, daemon=True, name='vlab-updates')
        _thread.start()


# --- what a client is offered ---------------------------------------------------------------

def client_release():
    """The client release on offer: typed in (manual), else GitHub's (pinned or newest), else the
    older hand-typed latest_version / download_url of the client settings. None when none."""
    st = get_settings()
    legacy = core._client_settings()
    if st['client_source'] == 'manual':
        m = st['manual']
        if m['version']:
            return {'version': clean_version(m['version']), 'title': f"MOAVI Desk {clean_version(m['version'])}",
                    'notes': m['notes'], 'url': '', 'published_at': m['published_at'], 'source': 'manual',
                    'downloads': {s: {'name': u.rsplit('/', 1)[-1], 'url': u, 'size': 0}
                                  for s, u in m['downloads'].items() if u}}
    else:
        rel = get_cache().get('client')
        if isinstance(rel, dict) and rel.get('version'):
            return {**rel, 'source': 'github'}
    if legacy.get('latest_version'):
        url = legacy.get('download_url') or ''
        return {'version': clean_version(legacy['latest_version']), 'title': '', 'notes': '', 'url': url,
                'published_at': '', 'source': 'settings',
                'downloads': {'windows': {'name': url.rsplit('/', 1)[-1], 'url': url, 'size': 0}} if url else {}}
    return None


def norm_os(os_name, ua=''):
    o = (os_name or '').strip().lower()
    if o in ('win', 'windows', 'win32', 'win64'):
        return 'windows'
    if o in ('mac', 'macos', 'osx', 'darwin'):
        return 'macos'
    if o == 'android':
        return 'android'
    u = (ua or '').lower()
    if 'android' in u:
        return 'android'
    if 'mac os' in u or 'macintosh' in u or 'macos' in u:
        return 'macos'
    if 'windows' in u or 'moavi-desk-client' in u:
        return 'windows'
    return ''


def download_for(rel, os_name, arch=''):
    """The installer for an OS: the MSI on Windows (the exe when there is none), the dmg of the
    Mac's chip (the other one when only that one is there), the APK on Android."""
    dl = (rel or {}).get('downloads') or {}
    order = {
        'windows': ['windows', 'windows-exe'],
        'macos': ['macos-x64', 'macos-arm64'] if (arch or '').lower() in ('x64', 'x86_64', 'intel', 'amd64')
                 else ['macos-arm64', 'macos-x64'],
        'android': ['android'],
    }.get(os_name, [])
    for s in order:
        if dl.get(s, {}).get('url'):
            return {'slot': s, **dl[s]}
    return None


def offer(os_name, arch='', version=''):
    """What a client of that OS at that version is told."""
    rel = client_release()
    min_v = clean_version(core._client_settings().get('min_version'))
    latest = (rel or {}).get('version', '')
    d = download_for(rel, os_name, arch) if rel else None
    return {
        'product': 'MOAVI Desk',
        'os': os_name,
        'latest_version': latest,
        'min_version': min_v,
        'version': clean_version(version),
        'update_available': bool(version and latest and is_older(version, latest)),
        'required': bool(version and min_v and is_older(version, min_v)),
        'notes': (rel or {}).get('notes', ''),
        'title': (rel or {}).get('title', ''),
        'published_at': (rel or {}).get('published_at', ''),
        'release_url': (rel or {}).get('url', ''),
        'download': d,
        'download_url': (d or {}).get('url') or core._client_settings().get('download_url') or '',
    }


# --- the users' clients ---------------------------------------------------------------------

_SCHEMA = '''CREATE TABLE IF NOT EXISTS vlab_client_seen (
    username TEXT NOT NULL,
    os TEXT NOT NULL,
    version TEXT NOT NULL,
    first_seen REAL NOT NULL DEFAULT 0,
    last_seen REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (username, os)
)'''
_schema_lock = threading.Lock()


def db():
    d = store.db()
    if not getattr(d, '_vlab_client_seen', False):
        with _schema_lock:
            if not getattr(d, '_vlab_client_seen', False):
                d.execute(_SCHEMA)
                d._vlab_client_seen = True
    return d


def record_client(username, os_name, version):
    """A signed-in client said its version: one row per user and OS, the newest version it said."""
    v = clean_version(version)
    if not username or not os_name or not _VERSION_RE.match(v or ''):
        return
    now = time.time()
    try:
        db().execute('INSERT INTO vlab_client_seen (username, os, version, first_seen, last_seen) '
                     'VALUES (?, ?, ?, ?, ?) ON CONFLICT(username, os) DO UPDATE SET '
                     'version = excluded.version, last_seen = excluded.last_seen',
                     (username, os_name, v, now, now))
    except Exception as e:
        logging.debug(f'[VLAB] client seen not recorded: {e}')


def seen_rows(days=SEEN_DAYS, username=None):
    since = time.time() - days * 86400
    q = 'SELECT username, os, version, first_seen, last_seen FROM vlab_client_seen WHERE last_seen >= ?'
    args = [since]
    if username:
        q += ' AND username = ?'
        args.append(username)
    return [dict(r) for r in db().query(q + ' ORDER BY last_seen DESC', tuple(args))]


def distribution(rows, latest, min_v):
    """Users per OS and version, newest version first."""
    groups = {}
    for r in rows:
        k = (r['os'], r['version'])
        g = groups.setdefault(k, {'os': r['os'], 'version': r['version'], 'users': 0, 'last_seen': 0})
        g['users'] += 1
        g['last_seen'] = max(g['last_seen'], r['last_seen'])
    out = []
    for g in groups.values():
        g['state'] = ('old' if min_v and is_older(g['version'], min_v)
                      else 'update' if latest and is_older(g['version'], latest) else 'current')
        g['last_seen'] = datetime.fromtimestamp(g['last_seen'], timezone.utc).isoformat(timespec='seconds')
        out.append(g)
    out.sort(key=lambda g: (g['os'], tuple(-x for x in vtuple(g['version']))))
    return out


# --- the API --------------------------------------------------------------------------------

@bp.route('/api/vlab/client/update', methods=['GET'])
def client_update():
    """For a MOAVI Desk client, signed in or not: the newest release for its OS, whether its own
    version is older than the oldest one still taken, the notes and the installer. Release
    information is public on GitHub anyway; nothing here is the users'."""
    o = norm_os(request.args.get('os'), request.headers.get('User-Agent', ''))
    return jsonify(offer(o, request.args.get('arch', ''), request.args.get('version', '')))


@bp.route('/api/vlab/me/client', methods=['GET'])
@require_auth(perms=['vlab.desk'])
def my_client():
    """For the web portal: the client for the browser's OS, the versions the caller's clients last
    reported, and every installer of the release."""
    o = norm_os(request.args.get('os'), request.headers.get('User-Agent', ''))
    mine = seen_rows(username=_user())
    mine_os = next((r for r in mine if r['os'] == o), None)
    out = offer(o, request.args.get('arch', ''), mine_os['version'] if mine_os else '')
    rel = client_release()
    out['my_clients'] = [{'os': r['os'], 'version': r['version'],
                          'last_seen': datetime.fromtimestamp(r['last_seen'], timezone.utc).isoformat(timespec='seconds')}
                         for r in mine]
    out['downloads'] = [{'slot': s, **v} for s, v in ((rel or {}).get('downloads') or {}).items()]
    return jsonify(out)


def _server_part(cache):
    from pegaprox.api import settings as cs
    from pegaprox.constants import PEGAPROX_BUILD, PEGAPROX_VERSION
    rel = cache.get('server') if isinstance(cache.get('server'), dict) else None
    try:
        root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        method = cs._detect_install_method(root)
    except Exception:
        method = 'source'
    return {'current_version': clean_version(PEGAPROX_VERSION), 'current_build': PEGAPROX_BUILD,
            'latest': rel, 'update_available': bool(rel and is_older(PEGAPROX_VERSION, rel.get('version'))),
            'install_method': method}


@bp.route('/api/vlab/admin/updates', methods=['GET'])
@require_auth(perms=['admin.settings'])
def updates_overview():
    """The 업데이트 screen: this engine's version and the newest one, the console's newest (the
    console compares its own), the client on offer and its downloads, the settings, and which
    client versions the users ran in the last 30 days."""
    cache = get_cache()
    rel = client_release()
    min_v = clean_version(core._client_settings().get('min_version'))
    rows = seen_rows()
    latest = (rel or {}).get('version', '')
    return jsonify({
        'server': _server_part(cache),
        'console': {'latest': cache.get('console') if isinstance(cache.get('console'), dict) else None},
        'client': {'latest': rel, 'min_version': min_v,
                   'github': cache.get('client') if isinstance(cache.get('client'), dict) else None},
        'settings': get_settings(),
        'repos': REPOS,
        'checked_at': cache.get('checked_at', ''),
        'errors': cache.get('errors') or {},
        'air_gap': air_gap(),
        'distribution': distribution(rows, latest, min_v),
        'users': {'total': len({r['username'] for r in rows}),
                  'outdated': len({r['username'] for r in rows if latest and is_older(r['version'], latest)}),
                  'below_min': len({r['username'] for r in rows if min_v and is_older(r['version'], min_v)})},
        'seen_days': SEEN_DAYS,
    })


@bp.route('/api/vlab/admin/updates', methods=['PUT'])
@require_auth(perms=['admin.settings'])
def updates_save():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return _bad('JSON body required')
    unknown = sorted(set(data) - {'auto_check', 'client_source', 'client_pin', 'manual', 'min_version'})
    if unknown:
        return _bad(f"unknown fields: {', '.join(unknown)}")
    st = get_settings()
    old_pin = st['client_pin']
    if 'auto_check' in data:
        if not isinstance(data['auto_check'], bool):
            return _bad('auto_check must be true or false')
        st['auto_check'] = data['auto_check']
    if 'client_source' in data:
        if data['client_source'] not in SOURCES:
            return _bad('client_source: github or manual')
        st['client_source'] = data['client_source']
    if 'client_pin' in data:
        pin = clean_version(data['client_pin'])
        if pin and not _VERSION_RE.match(pin):
            return _bad('client_pin must look like 1.2.3')
        st['client_pin'] = pin
    if 'manual' in data:
        m = data['manual']
        if not isinstance(m, dict):
            return _bad('manual must be an object')
        cur = st['manual']
        if 'version' in m:
            v = clean_version(m['version'])
            if v and not _VERSION_RE.match(v):
                return _bad('manual.version must look like 1.2.3')
            cur['version'] = v
        if 'notes' in m:
            cur['notes'] = str(m['notes'] or '')[:NOTES_MAX]
        if 'published_at' in m:
            cur['published_at'] = str(m['published_at'] or '')[:40]
        if 'downloads' in m:
            if not isinstance(m['downloads'], dict) or set(m['downloads']) - set(SLOTS):
                return _bad(f'manual.downloads: {", ".join(SLOTS)}')
            for s, u in m['downloads'].items():
                u = str(u or '').strip()
                if u and not re.match(r'^https?://', u):
                    return _bad(f'manual.downloads.{s} must start with http:// or https://')
                cur['downloads'][s] = u
    if 'min_version' in data:
        mv = clean_version(data['min_version'])
        if mv and not _VERSION_RE.match(mv):
            return _bad('min_version must look like 1.2.3')
        c = core._client_settings()
        c['min_version'] = mv
        if not _save(core._CLIENT_KEY, c):
            return _bad('Could not save the settings', 500)
    if not _save(SETTINGS_KEY, st):
        return _bad('Could not save the settings', 500)
    log_audit(_user(), 'vlab.updates.settings',
              f"updates: client {st['client_source']}"
              + (f" pinned {st['client_pin']}" if st['client_pin'] else '')
              + (f", manual {st['manual']['version']}" if st['client_source'] == 'manual' else '')
              + f", auto check {'on' if st['auto_check'] else 'off'}"
              + (f", min {clean_version(data['min_version']) or '-'}" if 'min_version' in data else ''),
              get_client_ip())
    # a new pin is read at once (when GitHub can be reached)
    if st['client_pin'] != old_pin and st['client_source'] == 'github' and not air_gap():
        try:
            check_now(_user())
        except Exception as e:
            logging.warning(f'[VLAB] updates: {e}')
    return updates_overview()


@bp.route('/api/vlab/admin/updates/check', methods=['POST'])
@require_auth(perms=['admin.settings'])
def updates_check():
    if air_gap():
        return jsonify({'error': 'Air-gap mode is on - releases are not read from GitHub', 'code': 'AIR_GAP'}), 409
    check_now(_user())
    log_audit(_user(), 'vlab.updates.check', 'releases read from GitHub', get_client_ip())
    return updates_overview()
