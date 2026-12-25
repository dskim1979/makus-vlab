"""시간 동기화: the NTP setting, the bundled DC's hand-over, the desktops through the guest agent,
the minute loop and the status the console shows."""
import json
import struct
import time

import pytest

from pegaprox.vlab import ntp

CID = 'ntp_c1'


# --- the setting -------------------------------------------------------------------------------------

def test_servers_are_checked():
    assert ntp.clean_servers(['time.example.com', '192.168.0.1', ' 192.168.0.1 ']) == (['time.example.com', '192.168.0.1'], None)
    assert ntp.clean_servers('a.example.com, b.example.com  10.0.0.1') == (['a.example.com', 'b.example.com', '10.0.0.1'], None)
    assert ntp.clean_servers(['[2001:db8::1]']) == (['2001:db8::1'], None)
    assert ntp.clean_servers(['Time.Example.COM']) == (['time.example.com'], None)
    assert ntp.clean_servers([]) == ([], None) and ntp.clean_servers(None) == ([], None)
    for bad in (['127.0.0.1'], ['0.0.0.0'], ['a b'], ['x;reboot'], ["a'b"], ['-x'], ['999.1.1.1'], ['a..b'],
                ['a', 'b', 'c', 'd', 'e'], [1], {'a': 1}):
        assert ntp.clean_servers(bad)[1], bad


def test_the_install_value_counts_until_the_console_saves_one(db, monkeypatch):
    monkeypatch.setenv('VLAB_NTP_SERVERS', 'ntp1.example.com,ntp2.example.com')
    assert ntp.servers() == ['ntp1.example.com', 'ntp2.example.com']
    assert ntp.config()['updated_by'] == 'install'
    ntp.save([], 'root')
    assert ntp.servers() == []                       # turned off on purpose: the .env no longer counts
    monkeypatch.setenv('VLAB_NTP_SERVERS', 'bad value;')
    ntp.save(['10.0.0.1'], 'root')
    assert ntp.servers() == ['10.0.0.1']


def test_desktops_follow_the_bundled_dc_when_it_runs(db, monkeypatch):
    monkeypatch.delenv('VLAB_DIRECTORY', raising=False)
    ntp.save(['time.example.com'])
    assert ntp.desktop_servers() == ['time.example.com']
    monkeypatch.setenv('VLAB_DIRECTORY', '1')
    monkeypatch.setenv('VLAB_DIRECTORY_IP', '192.168.0.55')
    assert ntp.desktop_servers() == ['192.168.0.55']
    ntp.save([])
    assert ntp.desktop_servers() == []               # off is off, DC or not


# --- what runs inside the desktops ----------------------------------------------------------------------

def test_windows_outside_a_domain_gets_a_manual_peer_list():
    s = ntp.windows_script(['time.example.com', '10.0.0.1'])
    assert "$peers = 'time.example.com,0x8 10.0.0.1,0x8'" in s
    assert '/manualpeerlist:$peers" /syncfromflags:manual /reliable:no /update' in s
    assert 'Set-Service W32Time -StartupType Automatic' in s and 'Start-Service W32Time' in s
    assert 'w32tm.exe /resync' in s and "exit 23" in s


def test_windows_in_a_domain_keeps_nt5ds():
    s = ntp.windows_script(['time.example.com'])
    dom = s.index('PartOfDomain')
    # the domain branch ends before anything sets a peer list, and only takes back MOAVI's own
    end = s.index("'DOMAIN'; exit 0")
    assert dom < end < s.index('/manualpeerlist:$peers')
    assert '/syncfromflags:domhier' in s[dom:end] and 'if ($mine)' in s[dom:end]


def test_windows_off_puts_back_only_what_moavi_set():
    s = ntp.windows_script([])
    assert "$peers = ''" in s and 'time.windows.com,0x9' in s and "'OFF'; exit 0" in s


def test_linux_chrony_or_timesyncd():
    s = ntp.linux_script(['time.example.com', '10.0.0.1'])
    assert s.startswith("S='time.example.com 10.0.0.1'\n")
    assert 'server $h iburst # moavi-ntp' in s and '#moavi# ' in s
    assert '/etc/systemd/timesyncd.conf.d/moavi.conf' in s and 'NTP=%s' in s and 'FallbackNTP=' in s
    assert 'exit 24' in s
    assert ntp.linux_script([]).startswith("S=''\n")


# --- the clocks ------------------------------------------------------------------------------------------

def _ntp_answer(t2, t3, stratum=2, mode=4):
    def ts(t):
        return struct.pack('!II', int(t) + ntp.NTP_EPOCH, int((t % 1) * (1 << 32)))
    return bytes([(4 << 3) | mode, stratum]) + b'\x00' * 30 + ts(t2) + ts(t3)


def test_sntp_offset_and_delay():
    # this host sent at 100.0 and got the answer at 100.2; the server got it at 105.1, answered at 105.1
    r = ntp.parse_sntp(_ntp_answer(105.1, 105.1), 100.0, 100.2)
    assert r['stratum'] == 2 and abs(r['offset'] - 5.0) < 0.01 and abs(r['delay'] - 0.2) < 0.01
    with pytest.raises(ValueError):
        ntp.parse_sntp(_ntp_answer(1, 1, stratum=0), 0, 0)      # kiss-o'-death / unsynchronised
    with pytest.raises(ValueError):
        ntp.parse_sntp(b'\x24' * 20, 0, 0)


def test_chrony_tracking_is_read():
    synced = 'C0A80001,192.168.0.1,3,1766620000.1,0.000123,0,0,0,0,0,0,0,64.0,Normal'
    assert ntp.parse_tracking(synced) == {'source': '192.168.0.1', 'stratum': 3, 'offset': -0.0001, 'synced': True}
    local = '7F7F0101,,8,1766620000.1,0.0,0,0,0,0,0,0,0,0.0,Normal'
    assert ntp.parse_tracking(local)['synced'] is False
    assert ntp.parse_tracking('7F7F0101,127.127.1.1,8,1,0.0,0,0,0,0,0,0,0,0,Not synchronised')['synced'] is False
    assert ntp.parse_tracking('') == {}


def test_dc_state_from_its_file(db, monkeypatch, tmp_path):
    monkeypatch.setenv('VLAB_DIRECTORY', '1')
    monkeypatch.setenv('VLAB_DIRECTORY_IP', '192.168.0.55')
    monkeypatch.setenv('VLAB_DIRECTORY_FILES', str(tmp_path))
    assert ntp.dc_state()['state'] == 'unknown'
    (tmp_path / 'ntp-state').write_text(
        f"servers=time.example.com\ntracking=C0A80001,192.168.0.1,3,1,-1.5,0,0,0,0,0,0,0,64,Normal\nat={int(time.time())}\n",
        encoding='utf-8')
    st = ntp.dc_state()
    assert st['state'] == 'synced' and st['servers'] == ['time.example.com'] and st['offset'] == 1.5
    assert st['mode'] == ''
    (tmp_path / 'ntp-state').write_text(f"servers=time.example.com\nmode=fallback\ntracking=\nat={int(time.time())}\n",
                                        encoding='utf-8')
    st = ntp.dc_state()
    assert st['state'] == 'fallback' and st['mode'] == 'fallback'      # no SYS_TIME: the console says so
    (tmp_path / 'ntp-state').write_text(f"servers=time.example.com\nmode=discipline\n"
                                        f"tracking=C0A80001,192.168.0.1,3,1,0.25,0,0,0,0,0,0,0,64,Normal\nat={int(time.time())}\n",
                                        encoding='utf-8')
    st = ntp.dc_state()
    assert st['state'] == 'synced' and st['mode'] == 'discipline' and st['offset'] == -0.25   # 0.25 s slow of NTP time
    (tmp_path / 'ntp-state').write_text(f"servers=\ntracking=\nat={int(time.time())}\n", encoding='utf-8')
    assert ntp.dc_state()['state'] == 'host'
    (tmp_path / 'ntp-state').write_text("servers=a\ntracking=\nat=1000\n", encoding='utf-8')
    assert ntp.dc_state()['state'] == 'stale'
    monkeypatch.setenv('VLAB_DIRECTORY', '0')
    assert ntp.dc_state()['state'] == 'off'


# --- the desktops: the minute loop ------------------------------------------------------------------------

class Guests:
    """The guest agent of each VM: its OS, and the scripts it was given."""

    def __init__(self):
        self.os = {}
        self.ran = []
        self.answer = {}

    def guest_os(self, mgr, node, vmid):
        return self.os.get(int(vmid))

    def agent_run(self, mgr, node, vmid, command, stdin=None, wait=0):
        self.ran.append((int(vmid), command))
        return self.answer.get(int(vmid), (0, 'OK\n', '', ''))


@pytest.fixture
def desks(api, seed, monkeypatch):
    from pegaprox.api import vlab_next, vlab_ntp
    monkeypatch.delenv('VLAB_DIRECTORY', raising=False)
    monkeypatch.delenv('VLAB_NTP_SERVERS', raising=False)
    admin = api.as_user(seed.user('root', role='admin'))
    mgr = api.make_fake_manager(CID, get_vm_resources=[
        {'vmid': 400, 'node': 'pve1', 'name': 'win-01', 'type': 'qemu', 'status': 'running'},
        {'vmid': 401, 'node': 'pve1', 'name': 'ubuntu-01', 'type': 'qemu', 'status': 'running'},
        {'vmid': 402, 'node': 'pve1', 'name': 'win-off', 'type': 'qemu', 'status': 'stopped'},
        {'vmid': 403, 'node': 'pve1', 'name': 'ct-01', 'type': 'lxc', 'status': 'running'}])
    mgr.is_connected = True
    api.set_manager(CID, mgr)
    pool = admin.post('/api/vlab/admin/pools', json={'name': '설계팀', 'type': 'dedicated', 'cluster_id': CID}).get_json()['pool']
    ids = {}
    for vmid in (400, 401, 402, 403):
        r = admin.post(f"/api/vlab/admin/pools/{pool['id']}/desktops", json={'vmid': vmid})
        assert r.status_code in (200, 201), r.get_json()
        ids[vmid] = r.get_json()['desktop']['id']
    g = Guests()
    g.os = {400: 'windows', 401: 'linux', 402: 'windows'}
    monkeypatch.setattr(vlab_next, '_guest_os', g.guest_os)
    monkeypatch.setattr(vlab_next, '_agent_run', g.agent_run)
    vlab_ntp.kick()
    return admin, g, ids, mgr


def test_nothing_while_off(desks):
    from pegaprox.api import vlab_ntp
    admin, g, ids, _ = desks
    assert vlab_ntp.ntp_tick() == {'done': 0, 'failed': 0}
    assert g.ran == []
    assert admin.get('/api/vlab/admin/ntp?live=0').get_json()['desktops'] == {'done': 0, 'pending': 0, 'failed': 0, 'total': 0}


def test_the_loop_gives_running_vms_the_setting_once(desks):
    from pegaprox.api import vlab_ntp
    admin, g, ids, _ = desks
    assert admin.put('/api/vlab/admin/ntp', json={'servers': ['time.example.com']}).status_code == 200
    vlab_ntp.ntp_tick()
    ran = {vmid: cmd for vmid, cmd in g.ran}
    assert set(ran) == {400, 401}                    # not the stopped VM, never the container
    assert ran[400][0] == 'powershell.exe' and "'time.example.com,0x8'" in ran[400][-1]
    assert ran[401][:2] == ['/bin/sh', '-c'] and ran[401][2].startswith("S=time.example.com\n")
    assert ntp.applied(ids[400])['state'] == 'done' and ntp.applied(ids[400])['target'] == 'time.example.com'
    st = admin.get('/api/vlab/admin/ntp?live=0').get_json()
    assert st['desktops'] == {'done': 2, 'pending': 1, 'failed': 0, 'total': 3}

    # the next round within NTP_EVERY does nothing; after it only what changed
    g.ran.clear()
    vlab_ntp.ntp_tick()
    vlab_ntp.kick()
    vlab_ntp.ntp_tick()
    assert g.ran == []

    # a new value reaches them again
    admin.put('/api/vlab/admin/ntp', json={'servers': ['10.0.0.1']})
    vlab_ntp.ntp_tick()
    assert {v for v, _ in g.ran} == {400, 401}


def test_a_failure_is_listed_and_tried_again_later(desks, monkeypatch):
    from pegaprox.api import vlab_ntp
    admin, g, ids, _ = desks
    g.answer[401] = (24, '', 'neither chrony nor systemd-timesyncd is installed\n', '')
    admin.put('/api/vlab/admin/ntp', json={'servers': ['time.example.com']})
    vlab_ntp.ntp_tick()
    row = ntp.applied(ids[401])
    assert row['state'] == 'failed' and row['code'] == 'NO_TOOLS' and 'chrony' in row['detail']
    st = admin.get('/api/vlab/admin/ntp?live=0').get_json()
    assert st['desktops']['failed'] == 1 and st['failed'][0]['name'] == 'ubuntu-01' and st['failed'][0]['code'] == 'NO_TOOLS'

    g.ran.clear()
    vlab_ntp.kick()
    vlab_ntp.ntp_tick()
    assert g.ran == []                                # not again within RETRY_FAILED
    monkeypatch.setattr(vlab_ntp, 'RETRY_FAILED', 0)
    vlab_ntp.kick()
    vlab_ntp.ntp_tick()
    assert [v for v, _ in g.ran] == [401]


def test_agent_problems_are_named(desks):
    from pegaprox.api import vlab_ntp
    admin, g, ids, _ = desks
    g.os.pop(401)
    g.answer[400] = (None, '', '', 'QEMU guest agent: guest-exec is disabled')
    admin.put('/api/vlab/admin/ntp', json={'servers': ['time.example.com']})
    vlab_ntp.ntp_tick()
    assert ntp.applied(ids[401])['code'] == 'NO_AGENT'
    assert ntp.applied(ids[400])['code'] == 'AGENT_EXEC_DISABLED'


def test_a_domain_member_is_left_to_its_dc(desks):
    from pegaprox.api import vlab_ntp
    admin, g, ids, _ = desks
    g.answer[400] = (0, 'DOMAIN\n', '', '')
    admin.put('/api/vlab/admin/ntp', json={'servers': ['time.example.com']})
    vlab_ntp.ntp_tick()
    assert ntp.applied(ids[400])['state'] == 'done' and ntp.applied(ids[400])['code'] == 'DOMAIN'


def test_turning_it_off_takes_moavis_setting_back(desks):
    from pegaprox.api import vlab_ntp
    admin, g, ids, _ = desks
    admin.put('/api/vlab/admin/ntp', json={'servers': ['time.example.com']})
    vlab_ntp.ntp_tick()
    g.ran.clear()
    admin.put('/api/vlab/admin/ntp', json={'servers': []})
    vlab_ntp.ntp_tick()
    ran = dict(g.ran)
    assert set(ran) == {400, 401} and "$peers = ''" in ran[400][-1] and ran[401][2].startswith("S=''\n")
    assert ntp.applied(ids[400])['target'] == ''
    g.ran.clear()
    vlab_ntp.kick()
    vlab_ntp.ntp_tick()
    assert g.ran == []


def test_a_round_has_a_limit_and_the_rest_comes_next_minute(desks, monkeypatch):
    from pegaprox.api import vlab_ntp
    admin, g, ids, _ = desks
    monkeypatch.setattr(vlab_ntp, 'PER_ROUND', 1)
    admin.put('/api/vlab/admin/ntp', json={'servers': ['time.example.com']})
    vlab_ntp.ntp_tick()
    assert len(g.ran) == 1
    vlab_ntp.ntp_tick()                                # kicked by the limit: no NTP_EVERY wait
    assert len(g.ran) == 2


def test_no_lease_no_round(desks, monkeypatch):
    from pegaprox.api import vlab_ntp
    from pegaprox.core import ha
    admin, g, ids, _ = desks
    monkeypatch.setattr(ha, 'confirm_step', lambda what, *a, **k: False)
    admin.put('/api/vlab/admin/ntp', json={'servers': ['time.example.com']})
    vlab_ntp.ntp_tick()
    assert g.ran == []


def test_a_new_desktop_and_a_reset_are_given_it_again(desks):
    from pegaprox.api import vlab_ntp
    from pegaprox.vlab import store
    admin, g, ids, _ = desks
    admin.put('/api/vlab/admin/ntp', json={'servers': ['time.example.com']})
    vlab_ntp.ntp_tick()
    assert vlab_ntp._last['at'] > 0
    store.add_desktop(store.get_pool(store.get_desktop(ids[400])['pool_id']), 'pve1', 499, 'new')
    assert vlab_ntp._last['at'] == 0                   # the next minute's tick runs a round
    ntp.forget(ids[400])                               # as a reset does
    g.ran.clear()
    vlab_ntp.ntp_tick()
    assert [v for v, _ in g.ran] == [400]
    assert admin.delete(f"/api/vlab/admin/desktops/{ids[401]}").status_code == 200
    assert ntp.applied(ids[401]) is None


# --- routes ----------------------------------------------------------------------------------------------

def test_routes_need_settings_rights_and_are_audited(desks, api, seed, db):
    admin, g, ids, _ = desks
    user = api.as_user(seed.user('kim', role='user'))
    assert user.get('/api/vlab/admin/ntp').status_code == 403
    assert user.put('/api/vlab/admin/ntp', json={'servers': ['a.example.com']}).status_code == 403
    r = admin.put('/api/vlab/admin/ntp', json={'servers': ['x;y']})
    assert r.status_code == 400 and 'x;y' in r.get_json()['error']
    r = admin.put('/api/vlab/admin/ntp', json={'servers': 'time.example.com, 10.0.0.1'})
    assert r.status_code == 200 and r.get_json()['servers'] == ['time.example.com', '10.0.0.1']
    rows = db.query("SELECT * FROM audit_log WHERE action = 'vlab.ntp.settings'")
    assert rows and '10.0.0.1' in dict(rows[-1])['details']


def test_the_dc_reads_the_servers_but_not_through_the_proxy(desks, api):
    admin, *_ = desks
    admin.put('/api/vlab/admin/ntp', json={'servers': ['time.example.com', '10.0.0.1']})
    anon = api.anon()
    r = anon.get('/api/vlab/ntp/servers')
    assert r.status_code == 200 and r.get_data(as_text=True) == 'time.example.com\n10.0.0.1\n'
    assert anon.get('/api/vlab/ntp/servers', headers={'X-Forwarded-For': '1.2.3.4'}).status_code == 404
    admin.put('/api/vlab/admin/ntp', json={'servers': []})
    assert anon.get('/api/vlab/ntp/servers').get_data(as_text=True) == ''


class _Resp:
    def __init__(self, data, code=200):
        self.status_code, self._d, self.text = code, data, ''

    def json(self):
        return {'data': self._d}


def test_status_with_the_clocks(desks, monkeypatch):
    admin, g, ids, mgr = desks
    mgr.cluster_type = 'proxmox'
    mgr.host, mgr.api_port = 'pve1', 8006
    mgr._api_get.side_effect = lambda url, **kw: _Resp([{'node': 'pve1', 'status': 'online'},
                                                        {'node': 'pve2', 'status': 'offline'}])
    mgr.get_node_time.side_effect = lambda node: {'time': int(time.time()) + 30}
    monkeypatch.setattr(ntp, 'check_servers', lambda s: [
        {'host': s[0], 'ok': False, 'offset': None, 'delay': None, 'stratum': None, 'error': 'timed out'},
        {'host': s[1], 'ok': True, 'offset': 0.5, 'delay': 0.01, 'stratum': 2, 'error': ''}])
    admin.put('/api/vlab/admin/ntp', json={'servers': ['a.example.com', '10.0.0.1']})
    st = admin.get('/api/vlab/admin/ntp').get_json()
    assert st['engine'] == {'ok': True, 'offset': -0.5, 'server': '10.0.0.1', 'error': ''}
    pve1 = next(n for n in st['nodes'] if n['node'] == 'pve1')
    assert pve1['ok'] and 28 <= pve1['offset'] <= 31
    assert next(n for n in st['nodes'] if n['node'] == 'pve2')['error'] == 'offline'
    assert st['warn_seconds'] == 2.0 and st['dc']['state'] == 'off'
    assert st['desktops']['pending'] == 3


def test_table_is_shared_and_files_ship():
    from pegaprox.core import ha
    assert set(ntp.TABLES) <= set(ha.SYNC_TABLES)
    with open('version.json', encoding='utf-8') as f:
        files = json.load(f)['update_files']
    assert 'pegaprox/vlab/ntp.py' in files and 'pegaprox/api/vlab_ntp.py' in files
