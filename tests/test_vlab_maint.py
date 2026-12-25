"""MOAVI Desk 유지 관리 작업 (pegaprox/api/vlab_maint.py): Windows Update / Defender scans at the
times an admin set, no more VMs at once than the job allows, in order. The guest agent is a fake
whose scripts run until the test lets them finish."""
import base64
import json
from datetime import datetime, timedelta

import pytest

from pegaprox.api import vlab_maint as m
from pegaprox.vlab import store

CID = 'cluster_1'
VMS = [{'vmid': 113, 'node': 'pve1', 'name': 'win-113', 'type': 'qemu', 'status': 'running'},
       {'vmid': 119, 'node': 'pve1', 'name': 'win-119', 'type': 'qemu', 'status': 'running'},
       {'vmid': 120, 'node': 'pve2', 'name': 'win-120', 'type': 'qemu', 'status': 'running'},
       {'vmid': 121, 'node': 'pve2', 'name': 'lin-121', 'type': 'qemu', 'status': 'running'}]


class _Resp:
    def __init__(self, data, status=200, text=''):
        self.status_code, self._data, self.text = status, data, text

    def json(self):
        return {'data': self._data}


class Guest:
    """Every VM's agent: a started script keeps running until finish(vmid)."""

    def __init__(self, mgr):
        self.started, self.pids, self.exited, self.commands = [], {}, {}, []
        self.results = {}
        self.linux = {121}
        self.lost = set()
        self.users = {}           # vmid -> signed-in user names (get-users)
        self.no_users = set()     # vmids whose agent does not answer get-users
        self.disconnected = set() # vmids whose signed-in users are all disconnected (WTS state 4)
        mgr._api_get.side_effect = self.get
        mgr._api_post.side_effect = self.post

    @staticmethod
    def _vmid(url):
        return int(url.split('/qemu/')[1].split('/')[0])

    def post(self, url, data=None):
        vmid = self._vmid(url)
        cmd = data['command']
        pid = 1000 + len(self.commands)
        self.commands.append((vmid, cmd))
        if '-EncodedCommand' in cmd and 'MoaviWts' in base64.b64decode(cmd[-1]).decode('utf-16-le'):
            active = [] if vmid in self.disconnected else self.users.get(vmid, [])
            self.exited[pid] = {'exitcode': 0, 'out-data': 'active=' + ''.join(u + ';' for u in active)}
            return _Resp({'pid': pid})
        if '-EncodedCommand' in cmd:
            self.started.append(vmid)
            self.pids[pid] = vmid
            script = base64.b64decode(cmd[-1]).decode('utf-16-le')
            self.exited[pid] = None
            self.scripts = getattr(self, 'scripts', {})
            self.scripts[vmid] = script
        else:
            self.exited[pid] = {'exitcode': 0, 'out-data': self.side(vmid, cmd)}
        return _Resp({'pid': pid})

    def side(self, vmid, cmd):
        if cmd[0] == 'shutdown.exe':
            self.results.setdefault('restarts', []).append(vmid)
        if 'Get-Content' in cmd[-1] and vmid in self.results:
            return json.dumps(self.results[vmid])
        return ''

    def get(self, url, params=None, **_kw):
        vmid = self._vmid(url)
        if url.endswith('/agent/get-osinfo'):
            return _Resp({'result': {'id': 'linux' if vmid in self.linux else 'mswindows'}})
        if url.endswith('/agent/get-users'):
            if vmid in self.no_users:
                return _Resp(None, 500, 'command not supported')
            return _Resp({'result': [{'user': u, 'login-time': 1.0} for u in self.users.get(vmid, [])]})
        if url.endswith('/agent/exec-status'):
            if vmid in self.lost and params['pid'] in self.pids:      # the script's pid is gone
                return _Resp(None, 500, 'no such pid')
            st = self.exited.get(params['pid'])
            return _Resp({'exited': 0} if st is None else dict(exited=1, **st))
        return _Resp({}, 404)

    def finish(self, vmid, **res):
        res.setdefault('ok', True)
        res.setdefault('reboot', False)
        out = m.MARK + base64.b64encode(json.dumps(res).encode()).decode()
        for pid, v in self.pids.items():
            if v == vmid and self.exited[pid] is None:
                self.exited[pid] = {'exitcode': 0, 'out-data': 'noise\r\n' + out + '\r\n'}

    def running(self):
        return [v for p, v in self.pids.items() if self.exited[p] is None]


@pytest.fixture
def mt(api, seed):
    admin = api.as_user(seed.user('root', role='admin'))
    mgr = api.make_fake_manager(CID, get_vm_resources=VMS)
    mgr.is_connected = True
    api.set_manager(CID, mgr)
    pool = admin.post('/api/vlab/admin/pools', json={'name': '실습실', 'type': 'dedicated', 'cluster_id': CID}).get_json()['pool']
    desks = {}
    for v in VMS:
        d = admin.post(f"/api/vlab/admin/pools/{pool['id']}/desktops", json={'vmid': v['vmid']}).get_json()['desktop']
        desks[v['vmid']] = d
    g = Guest(mgr)
    m.db().execute('DELETE FROM vlab_maint_items')
    m.db().execute('DELETE FROM vlab_maint_runs')
    m.db().execute('DELETE FROM vlab_maint_jobs')
    return dict(api=api, seed=seed, admin=admin, mgr=mgr, pool=pool, desks=desks, g=g)


def _job(mt, **kw):
    body = dict(name='주간 빠른 검사', kind='scan', scan_type='quick', target_type='vms',
                targets=[{'cluster_id': CID, 'vmid': v} for v in (113, 119)], start_time='02:00', end_time='05:00',
                repeat='daily', max_total=1, max_per_node=1, busy='defer', restart='never')
    body.update(kw)
    r = mt['admin'].post('/api/vlab/admin/maintenance/jobs', json=body)
    assert r.status_code == 201, r.get_json()
    return r.get_json()['job']


def _tick(mt, at=None):
    from pegaprox.api import vlab as core
    core._signed_in_cache.clear()
    with mt['api'].app.app_context():
        return m.maint_tick(at)


def _detail(mt, run_id):
    return mt['admin'].get(f'/api/vlab/admin/maintenance/runs/{run_id}').get_json()


def _states(mt, run_id):
    return {i['vmid']: i['state'] for i in _detail(mt, run_id)['items']}


# --- the schedule -----------------------------------------------------------------------------------

def test_a_window_is_found_daily_weekly_once_and_across_midnight():
    job = {'start_time': '23:00', 'end_time': '02:00', 'repeat': 'daily', 'days': [], 'run_date': '', 'enabled': True}
    assert m.occurrence(job, datetime(2026, 11, 30, 1, 0))[0] == '2026-11-29 23:00'
    assert m.occurrence(job, datetime(2026, 11, 30, 3, 0)) is None
    weekly = dict(job, start_time='02:00', end_time='04:00', repeat='weekly', days=[6])     # Sunday
    assert m.occurrence(weekly, datetime(2026, 11, 29, 3, 0))                # 2026-11-29 is a Sunday
    assert m.occurrence(weekly, datetime(2026, 11, 30, 3, 0)) is None
    once = dict(job, start_time='02:00', end_time='04:00', repeat='once', run_date='2026-12-01')
    assert m.occurrence(once, datetime(2026, 12, 1, 2, 30)) and not m.occurrence(once, datetime(2026, 12, 2, 2, 30))
    assert m.next_start(weekly, datetime(2026, 11, 29, 5, 0)) == '2026-12-06T02:00'
    # a one-off set weeks ahead opens then (not 'never'), one in the past never
    assert m.next_start(once, datetime(2026, 11, 10, 9, 0)) == '2026-12-01T02:00'
    assert m.next_start(once, datetime(2026, 12, 1, 3, 0)) == ''


def test_a_job_is_checked_before_it_is_kept(mt):
    a = mt['admin']
    bad = [dict(kind='reboot'), dict(start_time='25:00'), dict(targets=[]), dict(repeat='weekly', days=[]),
           dict(max_total=0), dict(busy='wait'), dict(target_type='pools', targets=['nope']),
           dict(repeat='once', run_date='tomorrow'), dict(end_time='02:00')]
    base = dict(name='x', kind='scan', target_type='vms', targets=[{'cluster_id': CID, 'vmid': 113}],
                start_time='02:00', end_time='03:00', repeat='daily')
    for b in bad:
        assert a.post('/api/vlab/admin/maintenance/jobs', json=dict(base, **b)).status_code == 400, b
    viewer = mt['api'].as_user(mt['seed'].user('v1', role='viewer'))
    assert viewer.post('/api/vlab/admin/maintenance/jobs', json=base).status_code == 403


# --- running, in order, a few at a time ---------------------------------------------------------

def test_the_window_opens_a_run_and_the_vms_go_one_at_a_time_in_order(mt):
    job = _job(mt)
    g = mt['g']
    at = datetime.combine(datetime.now().date(), datetime.min.time()) + timedelta(hours=2, minutes=1)
    assert _tick(mt, at - timedelta(hours=1))['started'] == 0           # before the window: nothing
    assert _tick(mt, at)['started'] == 1
    run = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs'][0]
    assert run['job_id'] == job['id'] and run['trigger'] == 'schedule'
    assert g.running() == [113] and _states(mt, run['id']) == {113: 'running', 119: 'queued'}
    assert 'Start-MpScan -ScanType QuickScan' in g.scripts[113]
    assert _tick(mt, at)['started'] == 0                                 # 113 still scanning
    g.finish(113, threats=0, signature='1.421.0')
    assert _tick(mt, at)['started'] == 1
    assert g.running() == [119]
    g.finish(119, threats=2, threat_names=['EICAR'], reboot=True)
    r = _tick(mt, at)
    assert r['finished'] == 1
    d = _detail(mt, run['id'])
    assert d['run']['state'] == 'done' and d['run']['counts']['done'] == 2 and d['run']['counts']['reboot'] == 1
    by = {i['vmid']: i for i in d['items']}
    assert by[119]['detail'] == 'threats 2' and by[119]['reboot_required'] and not by[119]['rebooted']   # restart: never
    assert g.started == [113, 119]
    assert _tick(mt, at)['started'] == 0                                 # the same window runs once
    audit = mt['seed'].db.conn.execute("SELECT details FROM audit_log WHERE action = 'vlab.maint.threat'").fetchall()
    assert 'EICAR' in audit[-1][0]


def test_the_node_limit_counts_every_job_and_the_total_limit_the_job(mt):
    g = mt['g']
    _job(mt, name='a', target_type='pools', targets=[mt['pool']['id']], max_total=3, max_per_node=1)
    at = datetime.combine(datetime.now().date(), datetime.min.time()) + timedelta(hours=2, minutes=1)
    r = _tick(mt, at)
    # pve1: 113 starts, 119 waits; pve2: 120 starts; 121 is Linux
    assert sorted(g.running()) == [113, 120] and r['skipped'] == 1
    _job(mt, name='b', kind='update', target_type='vms', targets=[{'cluster_id': CID, 'vmid': 119}], max_total=5, max_per_node=1)
    _tick(mt, at)
    assert sorted(g.running()) == [113, 120]                             # pve1 is full with job a's 113
    g.finish(113)
    _tick(mt, at)
    assert 119 in g.running() and len([v for v in g.running() if v == 119]) == 1


def test_a_desktop_in_use_is_put_off_or_skipped(mt):
    g = mt['g']
    g.users[113] = ['alice']
    job = _job(mt, max_total=2, max_per_node=2)
    at = datetime.combine(datetime.now().date(), datetime.min.time()) + timedelta(hours=2, minutes=1)
    _tick(mt, at)
    assert g.running() == [119]                                         # 113 put off, the next one went
    run_id = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs'][0]['id']
    item = {i['vmid']: i for i in _detail(mt, run_id)['items']}[113]
    assert item['state'] == 'queued' and item['code'] == 'BUSY' and item['deferrals'] == 1 and 'alice' in item['detail']
    assert item['busy_since'] == at.astimezone().isoformat(timespec='seconds')
    g.users[113] = []
    _tick(mt, at)
    assert sorted(g.running()) == [113, 119]
    # skip: a new job's run marks it skipped at once
    g.users[120] = ['bob']
    j2 = _job(mt, name='skip', targets=[{'cluster_id': CID, 'vmid': 120}], busy='skip')
    _tick(mt, at)
    runs = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs']
    r2 = [r for r in runs if r['job_id'] == j2['id']][0]
    assert _detail(mt, r2['id'])['items'][0]['code'] == 'BUSY' and _states(mt, r2['id']) == {120: 'skipped'}
    assert job['id']


def test_a_desktop_in_use_until_the_end_is_skipped_as_in_use(mt):
    g = mt['g']
    g.users[113] = ['alice']
    _job(mt, targets=[{'cluster_id': CID, 'vmid': 113}])
    day = datetime.combine(datetime.now().date(), datetime.min.time())
    _tick(mt, day + timedelta(hours=2, minutes=1))
    first = day + timedelta(hours=2, minutes=1)
    _tick(mt, day + timedelta(hours=3))
    run_id = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs'][0]['id']
    item = _detail(mt, run_id)['items'][0]
    assert item['busy_since'] == first.astimezone().isoformat(timespec='seconds') and item['deferrals'] == 2   # since the first time
    _tick(mt, day + timedelta(hours=5, minutes=1))
    d = _detail(mt, run_id)
    assert d['run']['state'] == 'done'
    assert d['items'][0]['state'] == 'skipped' and d['items'][0]['code'] == 'BUSY' and 'alice' in d['items'][0]['detail']
    assert g.started == []


def test_a_disconnected_session_does_not_hold_a_vm_back(mt):
    """'test' left signed in on a closed RDP connection: the scan runs; a restart still waits for them."""
    g = mt['g']
    g.users[113] = ['test']
    g.disconnected.add(113)
    _job(mt, targets=[{'cluster_id': CID, 'vmid': 113}], restart='idle')
    at = datetime.combine(datetime.now().date(), datetime.min.time()) + timedelta(hours=2, minutes=1)
    _tick(mt, at)
    assert g.running() == [113]
    run_id = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs'][0]['id']
    assert _detail(mt, run_id)['items'][0]['detail'] == 'disconnected: test'
    g.finish(113, reboot=True)
    _tick(mt, at)
    assert 'restarts' not in g.results                                  # signed in (disconnected): no restart
    item = _detail(mt, run_id)['items'][0]
    assert item['code'] == 'RESTART_WAIT' and item['reboot_required']
    g.users[113] = []
    _tick(mt, at)
    assert g.results['restarts'] == [113]


def test_a_cluster_not_connected_yet_waits_instead_of_ending_the_run(mt):
    """After an engine restart the cluster connects a little later: the run must not end on it."""
    g = mt['g']
    _job(mt, targets=[{'cluster_id': CID, 'vmid': 113}])
    day = datetime.combine(datetime.now().date(), datetime.min.time())
    mt['mgr'].is_connected = False
    _tick(mt, day + timedelta(hours=2, minutes=1))
    run_id = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs'][0]['id']
    d = _detail(mt, run_id)
    assert d['run']['state'] == 'running' and d['items'][0]['state'] == 'queued' and d['items'][0]['code'] == 'NO_CLUSTER'
    mt['mgr'].is_connected = True
    _tick(mt, day + timedelta(hours=2, minutes=2))
    assert g.running() == [113]


def test_a_portal_session_left_open_does_not_block_when_nobody_is_signed_in(mt):
    """An .rdp connect whose client never reports its end leaves its session row open; the guest
    agent says nobody is on the desktop, so it runs. Without an agent answer a recent row still counts."""
    g = mt['g']
    store.start_session('alice', mt['desks'][113], 'rdp', '10.0.0.1')
    store.start_session('alice', mt['desks'][119], 'rdp', '10.0.0.1')
    g.no_users.add(119)
    _job(mt, max_total=2, max_per_node=2)
    at = datetime.combine(datetime.now().date(), datetime.min.time()) + timedelta(hours=2, minutes=1)
    _tick(mt, at)
    assert g.running() == [113]                                         # 119: no answer, a fresh portal session
    store.db().execute("UPDATE vlab_sessions SET started_at = '2026-01-01T00:00:00+00:00'")
    _tick(mt, at)
    assert sorted(g.running()) == [113, 119]                            # an old row alone does not count


def test_the_window_end_skips_the_rest_and_stops_a_scan(mt):
    g = mt['g']
    _job(mt)
    day = datetime.combine(datetime.now().date(), datetime.min.time())
    _tick(mt, day + timedelta(hours=2, minutes=1))
    run_id = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs'][0]['id']
    _tick(mt, day + timedelta(hours=5, minutes=1))
    d = _detail(mt, run_id)
    by = {i['vmid']: i for i in d['items']}
    assert by[113]['code'] == 'TIMEOUT' and by[119]['code'] == 'WINDOW_END' and d['run']['state'] == 'done'
    assert any('Stop-Process' in c[-1] for v, c in g.commands if v == 113)


def test_restart_when_nobody_is_on_it_waits_for_the_session_to_end(mt):
    g = mt['g']
    _job(mt, kind='update', targets=[{'cluster_id': CID, 'vmid': 113}], restart='idle')
    at = datetime.combine(datetime.now().date(), datetime.min.time()) + timedelta(hours=2, minutes=1)
    _tick(mt, at)
    assert 'Microsoft.Update.Session' in g.scripts[113] and 'PSWindowsUpdate' not in g.scripts[113]
    g.users[113] = ['alice']
    g.finish(113, found=3, installed=3, method='com', reboot=True)
    _tick(mt, at)
    assert 'restarts' not in g.results                                  # someone is on it
    g.users[113] = []
    assert _tick(mt, at)['restarted'] == 1 and g.results['restarts'] == [113]
    assert _tick(mt, at)['restarted'] == 0
    run_id = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs'][0]['id']
    item = _detail(mt, run_id)['items'][0]
    assert item['detail'] == '3/3 installed' and item['rebooted']


def test_restart_when_nobody_is_on_it_waits_while_the_agent_cannot_tell(mt):
    """After the install the agent does not answer get-users (busy, restarting): someone may be on
    the desktop - an .rdp session opened hours ago is no longer 'recent' - so no restart until it can tell."""
    g = mt['g']
    _job(mt, kind='update', targets=[{'cluster_id': CID, 'vmid': 113}], restart='idle')
    at = datetime.combine(datetime.now().date(), datetime.min.time()) + timedelta(hours=2, minutes=1)
    _tick(mt, at)
    store.start_session('alice', mt['desks'][113], 'rdp', '10.0.0.1')
    store.db().execute("UPDATE vlab_sessions SET started_at = '2026-01-01T00:00:00+00:00'")
    g.finish(113, found=1, installed=1, method='com', reboot=True)
    g.no_users.add(113)
    _tick(mt, at)
    assert 'restarts' not in g.results
    g.no_users.discard(113)
    assert _tick(mt, at)['restarted'] == 1 and g.results['restarts'] == [113]


def test_a_lost_script_is_read_from_its_result_file(mt):
    g = mt['g']
    _job(mt, targets=[{'cluster_id': CID, 'vmid': 113}])
    at = datetime.combine(datetime.now().date(), datetime.min.time()) + timedelta(hours=2, minutes=1)
    _tick(mt, at)
    g.lost.add(113)
    g.results[113] = {'ok': True, 'threats': 0, 'reboot': False}
    for _ in range(m.LOST_AFTER):
        _tick(mt, at)
    run_id = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs'][0]['id']
    assert _detail(mt, run_id)['items'][0]['state'] == 'done'


def test_run_now_and_stop(mt):
    g = mt['g']
    job = _job(mt, start_time='02:00', end_time='03:00')
    r = mt['admin'].post(f"/api/vlab/admin/maintenance/jobs/{job['id']}/run")
    assert r.status_code == 201 and r.get_json()['run']['trigger'] == 'manual'
    assert mt['admin'].post(f"/api/vlab/admin/maintenance/jobs/{job['id']}/run").status_code == 409
    run_id = r.get_json()['run']['id']
    _tick(mt)
    assert g.running() == [113]
    assert mt['admin'].post(f'/api/vlab/admin/maintenance/runs/{run_id}/stop').status_code == 200
    _tick(mt)
    d = _detail(mt, run_id)                                             # the running scan is stopped too
    assert {i['vmid']: (i['state'], i['code']) for i in d['items']} == {113: ('skipped', 'STOPPED'), 119: ('skipped', 'STOPPED')}
    assert d['run']['state'] == 'done'
    assert any('Stop-Process' in c[-1] and 'MpCmdRun' in c[-1] and '-Cancel' in c[-1] for v, c in g.commands if v == 113)


def test_a_defender_already_scanning_puts_the_vm_back_in_the_queue(mt):
    g = mt['g']
    _job(mt, max_total=1, max_per_node=2)
    day = datetime.combine(datetime.now().date(), datetime.min.time())
    at = day + timedelta(hours=2, minutes=1)
    _tick(mt, at)
    g.finish(113, ok=False, scan_busy=True, error='이 장치에서 검사가 이미 진행 중입니다.')
    _tick(mt, at)
    run_id = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs'][0]['id']
    by = {i['vmid']: i for i in _detail(mt, run_id)['items']}
    assert by[113]['state'] == 'queued' and by[113]['code'] == 'SCAN_BUSY'
    assert g.running() == [119]                                         # the next one goes meanwhile
    g.finish(119)
    _tick(mt, at + timedelta(minutes=1))
    assert g.running() == []                                            # 113 not before its retry time
    _tick(mt, at + timedelta(minutes=6))
    assert g.running() == [113]


def test_stop_leaves_an_update_install_to_finish(mt):
    g = mt['g']
    job = _job(mt, kind='update')
    run_id = mt['admin'].post(f"/api/vlab/admin/maintenance/jobs/{job['id']}/run").get_json()['run']['id']
    _tick(mt)
    mt['admin'].post(f'/api/vlab/admin/maintenance/runs/{run_id}/stop')
    _tick(mt)
    assert _states(mt, run_id) == {113: 'running', 119: 'skipped'}
    g.finish(113, found=1, installed=1)
    _tick(mt)
    assert _detail(mt, run_id)['run']['state'] == 'done'


def test_a_failed_script_and_a_stopped_vm_are_recorded(mt):
    g = mt['g']
    VMS[1]['status'] = 'stopped'
    try:
        _job(mt, max_total=2, max_per_node=2)
        at = datetime.combine(datetime.now().date(), datetime.min.time()) + timedelta(hours=2, minutes=1)
        _tick(mt, at)
        g.finish(113, ok=False, error='Defender is off')
        _tick(mt, at)
        run_id = mt['admin'].get('/api/vlab/admin/maintenance').get_json()['runs'][0]['id']
        by = {i['vmid']: i for i in _detail(mt, run_id)['items']}
        assert by[113]['state'] == 'failed' and 'Defender is off' in by[113]['detail']
        assert by[119]['state'] == 'skipped' and by[119]['code'] == 'NOT_RUNNING'
    finally:
        VMS[1]['status'] = 'running'


def test_the_result_line_is_found_among_other_output():
    line = m.MARK + base64.b64encode('{"ok": true, "titles": ["누적 업데이트"]}'.encode()).decode()
    assert m.parse_result('WARNING: x\n' + line + '\n') == {'ok': True, 'titles': ['누적 업데이트']}
    assert m.parse_result('nothing') is None
    cmd = m.script_for('scan', 'full', 'mitem_1')
    assert 'FullScan' in base64.b64decode(cmd[-1]).decode('utf-16-le')
