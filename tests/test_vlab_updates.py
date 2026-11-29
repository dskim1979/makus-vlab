"""MOAVI Desk releases and updates (pegaprox/api/vlab_updates.py): GitHub's newest releases kept
once a day, a pinned or typed-in client, what each OS's client is offered, and the users' client
versions. GitHub is a fake."""
import pytest

from pegaprox.api import vlab_updates as u


def _gh(tag, assets=(), body='notes'):
    return {'tag_name': tag, 'name': f'MOAVI Desk {tag}', 'body': body, 'published_at': '2026-11-29T08:30:39Z',
            'html_url': f'https://github.com/x/releases/tag/{tag}',
            'assets': [{'name': n, 'size': 100 + i, 'browser_download_url': f'https://dl/{n}'}
                       for i, n in enumerate(assets)]}


CLIENT_FILES = ('moavi-desk-1.1.11-android.apk', 'moavi-desk-1.1.11-macos-arm64.dmg',
                'moavi-desk-1.1.11-macos-x64.dmg', 'moavi-desk-1.1.11-win-x64.exe', 'MOAVI-Desk-1.1.11-x64.msi')


class _R:
    def __init__(self, code, data=None):
        self.status_code, self._d = code, data

    def json(self):
        return self._d


class GitHub:
    def __init__(self):
        self.calls = []
        self.releases = {
            ('makus-vlab', 'latest'): _gh('v9.9.0', body='엔진 노트'),
            ('makus-vlab-console', 'latest'): _gh('v9.9.0'),
            ('moavi-desk', 'latest'): _gh('v1.1.11', CLIENT_FILES, body='## 새 기능\n- 업데이트 알림'),
            ('moavi-desk', 'v1.1.9'): _gh('v1.1.9', ('MOAVI-Desk-1.1.9-x64.msi',)),
        }
        self.down = False

    def get(self, url, headers=None, timeout=None):
        self.calls.append(url)
        if self.down:
            raise ConnectionError('no route')
        repo = url.split('/repos/dskim1979/')[1].split('/')[0]
        key = url.rsplit('/', 1)[-1]
        rel = self.releases.get((repo, key))
        return _R(200, rel) if rel else _R(404)


@pytest.fixture
def gh(monkeypatch):
    g = GitHub()
    monkeypatch.setattr(u.requests, 'get', g.get)
    return g


@pytest.fixture
def admin(api, seed):
    return api.as_user(seed.user('root', role='admin'))


def test_versions_compare_like_numbers():
    assert u.is_older('1.1.9', '1.1.10')
    assert not u.is_older('v1.1.10', '1.1.10')
    assert not u.is_older('1.2', '1.2.0')
    assert not u.is_older('', '1.0') and not u.is_older('1.0', '')


def test_release_files_are_sorted_by_os():
    assert [u.slot_of(n) for n in CLIENT_FILES] == ['android', 'macos-arm64', 'macos-x64', 'windows-exe', 'windows']
    assert u.slot_of('README.md') is None


def test_a_check_keeps_the_three_releases(admin, gh):
    r = admin.post('/api/vlab/admin/updates/check')
    assert r.status_code == 200, r.get_json()
    d = r.get_json()
    assert d['server']['latest']['version'] == '9.9.0' and d['server']['update_available']
    assert d['server']['latest']['notes'] == '엔진 노트'
    assert d['console']['latest']['version'] == '9.9.0'
    c = d['client']['latest']
    assert c['version'] == '1.1.11' and c['source'] == 'github'
    assert c['downloads']['windows'] == {'name': 'MOAVI-Desk-1.1.11-x64.msi', 'url': 'https://dl/MOAVI-Desk-1.1.11-x64.msi', 'size': 104}
    assert d['errors'] == {} and d['checked_at']


def test_each_os_gets_its_own_installer(api, admin, gh):
    admin.post('/api/vlab/admin/updates/check')
    w = api.anon().get('/api/vlab/client/update?os=windows&version=1.1.10').get_json()
    assert w['latest_version'] == '1.1.11' and w['update_available'] and not w['required']
    assert w['download']['slot'] == 'windows' and w['download']['url'].endswith('.msi')
    assert w['notes'].startswith('## 새 기능')
    mac = api.anon().get('/api/vlab/client/update?os=macos&arch=x64&version=1.1.11').get_json()
    assert mac['download']['slot'] == 'macos-x64' and not mac['update_available']
    assert api.anon().get('/api/vlab/client/update?os=macos').get_json()['download']['slot'] == 'macos-arm64'
    assert api.anon().get('/api/vlab/client/update?os=android').get_json()['download']['url'].endswith('.apk')
    # the OS from the browser when it is not said
    a = api.anon().get('/api/vlab/client/update', headers={'User-Agent': 'Mozilla/5.0 (Linux; Android 14)'}).get_json()
    assert a['os'] == 'android'


def test_below_the_minimum_is_required_before_sign_in(api, admin, gh):
    admin.post('/api/vlab/admin/updates/check')
    r = admin.put('/api/vlab/admin/updates', json={'min_version': '1.1.10'})
    assert r.status_code == 200 and r.get_json()['client']['min_version'] == '1.1.10'
    d = api.anon().get('/api/vlab/client/update?os=windows&version=1.1.9').get_json()
    assert d['required'] and d['min_version'] == '1.1.10'
    assert not api.anon().get('/api/vlab/client/update?os=windows&version=1.1.10').get_json()['required']


def test_a_pinned_client_is_read_from_its_tag(admin, gh):
    r = admin.put('/api/vlab/admin/updates', json={'client_pin': 'v1.1.9'})
    assert r.status_code == 200, r.get_json()
    d = r.get_json()
    assert d['settings']['client_pin'] == '1.1.9'
    assert d['client']['latest']['version'] == '1.1.9'
    assert any(c.endswith('/releases/tags/v1.1.9') for c in gh.calls)


def test_a_typed_in_client_needs_no_github(api, admin, gh):
    gh.down = True
    r = admin.put('/api/vlab/admin/updates', json={
        'client_source': 'manual', 'auto_check': False,
        'manual': {'version': '1.1.12', 'notes': '사내 배포',
                   'downloads': {'windows': 'http://files.local/MOAVI-Desk-1.1.12-x64.msi'}}})
    assert r.status_code == 200, r.get_json()
    d = api.anon().get('/api/vlab/client/update?os=windows&version=1.1.10').get_json()
    assert d['latest_version'] == '1.1.12' and d['notes'] == '사내 배포'
    assert d['download']['url'] == 'http://files.local/MOAVI-Desk-1.1.12-x64.msi'
    assert api.anon().get('/api/vlab/client/update?os=android').get_json()['download'] is None
    bad = admin.put('/api/vlab/admin/updates', json={'manual': {'downloads': {'windows': 'ftp://x'}}})
    assert bad.status_code == 400
    assert admin.put('/api/vlab/admin/updates', json={'manual': {'downloads': {'linux': 'http://x'}}}).status_code == 400
    assert admin.put('/api/vlab/admin/updates', json={'nope': 1}).status_code == 400


def test_a_failed_read_keeps_the_last_release(admin, gh):
    admin.post('/api/vlab/admin/updates/check')
    gh.down = True
    d = admin.post('/api/vlab/admin/updates/check').get_json()
    assert set(d['errors']) == {'server', 'console', 'client'}
    assert d['client']['latest']['version'] == '1.1.11'


def test_the_daily_round_waits_a_day_and_never_runs_air_gapped(admin, gh, monkeypatch):
    assert u.update_tick() is True
    n = len(gh.calls)
    assert u.update_tick() is False and len(gh.calls) == n
    monkeypatch.setattr(u, 'CHECK_EVERY', 0)
    monkeypatch.setattr(u, 'air_gap', lambda: True)
    assert u.update_tick() is False and len(gh.calls) == n
    assert admin.post('/api/vlab/admin/updates/check').status_code == 409
    monkeypatch.setattr(u, 'air_gap', lambda: False)
    admin.put('/api/vlab/admin/updates', json={'auto_check': False})
    assert u.update_tick() is False and len(gh.calls) == n


def test_clients_are_counted_by_user_os_and_version(api, seed, admin, gh):
    admin.post('/api/vlab/admin/updates/check')
    admin.put('/api/vlab/admin/updates', json={'min_version': '1.1.9'})
    for name, os_name, v in (('kim', 'windows', '1.1.8'), ('lee', 'windows', '1.1.10'),
                             ('park', 'macos', '1.1.11'), ('choi', 'windows', '1.1.10')):
        c = api.as_user(seed.user(name))
        d = c.get(f'/api/vlab/client/config?version={v}&os={os_name}').get_json()
        assert d['latest_version'] == '1.1.11'
        assert d['required'] == (v == '1.1.8')
    # a second call from the same user and OS moves them, it does not add one
    api.as_user(seed.user('kim2'))  # noise: a user without a client
    d = admin.get('/api/vlab/admin/updates').get_json()
    dist = {(g['os'], g['version']): (g['users'], g['state']) for g in d['distribution']}
    assert dist == {('windows', '1.1.10'): (2, 'update'), ('windows', '1.1.8'): (1, 'old'),
                    ('macos', '1.1.11'): (1, 'current')}
    assert d['users'] == {'total': 4, 'outdated': 3, 'below_min': 1}


def test_the_portal_shows_my_client(api, seed, admin, gh):
    admin.post('/api/vlab/admin/updates/check')
    me = api.as_user(seed.user('kim'))
    me.get('/api/vlab/client/config?version=1.1.10&os=windows')
    d = me.get('/api/vlab/me/client?os=windows').get_json()
    assert d['version'] == '1.1.10' and d['update_available']
    assert d['my_clients'][0]['version'] == '1.1.10'
    assert {x['slot'] for x in d['downloads']} == {'windows', 'windows-exe', 'macos-arm64', 'macos-x64', 'android'}
    # no client used yet: the newest one to install, nothing to update
    other = api.as_user(seed.user('lee')).get('/api/vlab/me/client?os=macos').get_json()
    assert other['version'] == '' and not other['update_available'] and other['download']['slot'] == 'macos-arm64'


def test_only_admins_see_and_change_the_settings(api, seed, gh):
    user = api.as_user(seed.user('kim'))
    assert user.get('/api/vlab/admin/updates').status_code == 403
    assert user.put('/api/vlab/admin/updates', json={'auto_check': False}).status_code == 403
    assert user.post('/api/vlab/admin/updates/check').status_code == 403
