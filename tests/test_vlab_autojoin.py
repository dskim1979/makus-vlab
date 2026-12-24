"""MOAVI Desk: the automatic domain join (pegaprox/api/vlab_directory.py autojoin_round, the queue in
pegaprox/vlab/directory.py, the pool policy switch auto_domain_join). The DC is the ldap3 MOCK_SYNC
directory of tests/test_vlab_directory.py, the guest agent a fake."""
from pegaprox.api import vlab_directory as vd
from pegaprox.vlab import directory, store
from test_vlab_directory import CID, JOIN_DN, dc, env  # noqa: F401

WIN_OK = 'sid=S-1-5-21-111\ndomain=moavi.lan\ncomputer=MD-{vmid}\njoined=1\nreboot=1\nrdp_group=1\nrestarting=1\n'


class _Resp:
    def __init__(self, data, status=200):
        self.status_code, self._data, self.text = status, data, ''

    def json(self):
        return {'data': self._data}


class Guest:
    """One fake guest agent for the cluster: up or not, its OS, what the join script answers."""

    def __init__(self, mgr):
        self.up, self.os_id, self.code, self.out = False, 'mswindows', 0, WIN_OK
        self.runs = []
        self.queue = []                      # answers for the next runs, before self.out
        mgr._api_get.side_effect = self.get
        mgr._api_post.side_effect = self.post

    def get(self, url, params=None):
        if not self.up:
            return _Resp(None, 500)
        if url.endswith('/agent/get-osinfo'):
            return _Resp({'result': {'id': self.os_id}})
        if url.endswith('/agent/exec-status'):
            vmid = url.split('/qemu/')[1].split('/')[0]
            out = self.queue.pop(0) if self.queue else self.out
            return _Resp({'exited': 1, 'exitcode': self.code, 'out-data': out.replace('{vmid}', vmid), 'err-data': 'x'})
        return _Resp({}, 404)

    def post(self, url, data=None):
        self.runs.append((url, data))
        return _Resp({'pid': 9})

    def scripts(self):
        return [d['command'][-1] for u, d in self.runs if u.endswith('/agent/exec')]


def _setup(env, statuses=('running', 'running')):
    api, seed, admin, dc, _ = env
    res = [{'vmid': 300 + i, 'node': 'pve1', 'name': f'win-{i}', 'type': 'qemu', 'status': s} for i, s in enumerate(statuses)]
    mgr = api.make_fake_manager(CID, get_vm_resources=res)
    mgr.is_connected = True
    api.set_manager(CID, mgr)
    g = Guest(mgr)
    pool = admin.post('/api/vlab/admin/pools', json={'name': '사무', 'type': 'dedicated', 'cluster_id': CID}).get_json()['pool']
    desks = [admin.post(f"/api/vlab/admin/pools/{pool['id']}/desktops", json={'vmid': 300 + i}).get_json()['desktop']
             for i in range(len(statuses))]
    return admin, g, pool, desks


def _due_now():
    directory.db().execute('UPDATE vlab_directory_autojoin SET next_at = 0')


def test_a_new_desktop_waits_for_its_agent_then_joins_and_restarts(env):
    admin, g, pool, (d1, d2) = _setup(env)
    assert set(directory.autojoin_waiting()) == {d1['id'], d2['id']}           # queued when made
    out = vd.autojoin_round()
    assert out['waiting'] == 2 and out['joined'] == 0
    row = directory.autojoin_waiting()[d1['id']]
    assert row['attempts'] == 1 and row['next_at'] > 0
    j = directory.join_of(d1['id'])
    assert j['state'] == 'pending' and j['code'] == 'NO_AGENT'
    assert vd.autojoin_round()['joined'] == 0                                   # not due yet: nothing asked
    g.up = True
    _due_now()
    out = vd.autojoin_round()
    assert out['joined'] == 2
    # looked at once more after the join's restart (moavi-users into Remote Desktop Users)
    assert {r['reason'] for r in directory.autojoin_waiting().values()} == {vd.AFTER_RESTART}
    j = directory.join_of(d1['id'])
    assert j['state'] == 'joined' and j['code'] == 'RESTARTING' and j['machine_sid'] == 'S-1-5-21-111'
    assert 'shutdown.exe /r' in g.scripts()[0]                                  # nobody signed in: restart now
    rows = {r['desktop_id']: r for r in admin.get(f"/api/vlab/admin/bundled-directory/joins?pool_id={pool['id']}").get_json()['joins']}
    assert rows[d1['id']]['state'] == 'joined'


def test_a_clone_with_another_desktops_sid_is_not_joined(env):
    admin, g, pool, (d1, d2) = _setup(env)
    g.up = True
    directory.autojoin_done(d2['id'])
    vd.autojoin_round()
    assert directory.join_of(d1['id'])['machine_sid'] == 'S-1-5-21-111'
    directory.enqueue(d2['id'], 'new')
    g.code, g.out = 26, 'sid=S-1-5-21-111\n'
    vd.autojoin_round()
    assert "$taken = @('S-1-5-21-111')" in g.scripts()[-1] and 'exit 26' in g.scripts()[-1]
    j = directory.join_of(d2['id'])
    assert j['state'] == 'failed' and j['code'] == 'NOT_SYSPREPPED' and 'sysprep' in j['detail']
    assert d2['id'] not in directory.autojoin_waiting()                         # stopped, not retried
    assert directory.taken_sids(d1['id']) == []                                 # d2 did not take d1's SID


def test_it_gives_up_after_the_limit_and_a_stopped_vm_only_waits(env):
    admin, g, pool, (d1, d2) = _setup(env, ('running', 'stopped'))
    for _ in range(directory.AUTO_MAX_ATTEMPTS):
        _due_now()
        vd.autojoin_round()
    j = directory.join_of(d1['id'])
    assert j['state'] == 'failed' and j['code'] == 'GAVE_UP' and d1['id'] not in directory.autojoin_waiting()
    off = directory.autojoin_waiting()[d2['id']]
    assert off['attempts'] == 0 and directory.join_of(d2['id'])['code'] == 'NOT_RUNNING'   # off: waits, not counted


def test_the_policy_switch(env):
    admin, g, pool, (d1, d2) = _setup(env)
    pol = admin.get(f"/api/vlab/admin/pools/{pool['id']}/policy").get_json()['policy']
    assert pol['auto_domain_join'] is None                                      # follows the bundled directory
    assert admin.put(f"/api/vlab/admin/pools/{pool['id']}/policy", json={'auto_domain_join': 'yes'}).status_code == 400
    assert admin.put(f"/api/vlab/admin/pools/{pool['id']}/policy", json={'auto_domain_join': False}).status_code == 200
    assert vd.autojoin_round()['dropped'] == 2 and directory.autojoin_waiting() == {}
    d3 = store.add_desktop(store.get_pool(pool['id']), 'pve1', 302, 'win-2')
    assert d3['id'] not in directory.autojoin_waiting()                          # off: not queued
    assert admin.put(f"/api/vlab/admin/pools/{pool['id']}/policy", json={'auto_domain_join': True}).status_code == 200
    assert set(directory.autojoin_waiting()) == {d1['id'], d2['id'], d3['id']}  # turned on: the ones not joined
    g.up = True
    vd.autojoin_round()
    # a reset puts it back in the queue even though it was joined
    directory.queue_new(store.get_desktop(d1['id']), 'reset')
    assert directory.autojoin_waiting()[d1['id']]['reason'] == 'reset'
    _due_now()
    vd.autojoin_round()
    assert directory.join_of(d1['id'])['state'] == 'joined'
    assert directory.autojoin_waiting()[d1['id']]['reason'] == vd.AFTER_RESTART   # looked at once more after its restart


def test_off_without_the_bundled_directory(api, seed, monkeypatch):
    monkeypatch.delenv('VLAB_DIRECTORY', raising=False)
    admin = api.as_user(seed.user('root', role='admin'))
    mgr = api.make_fake_manager(CID, get_vm_resources=[{'vmid': 300, 'node': 'pve1', 'name': 'w', 'type': 'qemu', 'status': 'running'}])
    mgr.is_connected = True
    api.set_manager(CID, mgr)
    pool = admin.post('/api/vlab/admin/pools', json={'name': 'x', 'type': 'dedicated', 'cluster_id': CID}).get_json()['pool']
    admin.post(f"/api/vlab/admin/pools/{pool['id']}/desktops", json={'vmid': 300})
    assert directory.autojoin_waiting() == {} and vd.autojoin_round() == {'joined': 0, 'waiting': 0, 'failed': 0, 'dropped': 0}


def test_after_the_restart_moavi_users_goes_into_remote_desktop_users(env):
    """Right after Add-Computer the domain group cannot be resolved yet (rdp_group=0): the desktop is
    looked at again once it restarted, through the already-joined branch (makus-vdi-01 on 192.168.0.55)."""
    admin, g, pool, (d1, d2) = _setup(env)
    directory.autojoin_done(d2['id'])
    g.up = True
    g.out = WIN_OK.replace('rdp_group=1', 'rdp_group=0')
    vd.autojoin_round()
    j = directory.join_of(d1['id'])
    assert j['state'] == 'joined' and j['code'] == 'RESTARTING' and 'not added' in j['detail']
    assert directory.autojoin_waiting()[d1['id']]['reason'] == vd.AFTER_RESTART
    assert vd.autojoin_round()['joined'] == 0                                   # not before the restart is done
    g.up = False                                                                # still restarting: no agent
    _due_now()
    vd.autojoin_round()
    j = directory.join_of(d1['id'])
    assert j['state'] == 'joined' and d1['id'] in directory.autojoin_waiting()  # stays joined, asked again
    g.up = True
    g.out = 'sid=S-1-5-21-111\ndomain=moavi.lan\ncomputer=MD-{vmid}\njoined=1\nrdp_group=1\n'
    _due_now()
    vd.autojoin_round()
    j = directory.join_of(d1['id'])
    assert j['state'] == 'joined' and j['code'] == 'OK' and j['detail'] == ''
    assert directory.autojoin_waiting() == {}
    assert 'Add-LocalGroupMember' in g.scripts()[-1]


DESKTOPS = 'OU=Desktops,OU=MOAVI,DC=moavi,DC=lan'
NOT_JOINED = 'sid=S-1-5-21-111\ncomputer=MAKUS-FM29VAJKL\njoined=0\n'


def _computer(dc, name, parent=DESKTOPS):
    dn = f'CN={name},{parent}'
    dc.conn().strategy.add_entry(dn, {'objectClass': ['top', 'person', 'organizationalPerson', 'user', 'computer'],
                                      'sAMAccountName': f'{name}$'})
    return dn


def test_an_old_account_of_the_same_name_is_removed_before_the_join(env):
    """MD-116 on 192.168.0.55: an earlier VM's MD-116$ made Windows join under its sysprep name."""
    admin, g, pool, (d1, d2) = _setup(env)
    dc = env[3]
    _computer(dc, 'MD-300')
    g.up = True
    g.queue = [NOT_JOINED]
    r = admin.post(f"/api/vlab/admin/desktops/{d1['id']}/domain-join", json={}).get_json()['join']
    assert r['state'] == 'joined'
    assert directory.computer_account('MD-300') == ''
    assert 'Add-Computer' in g.scripts()[-1] and 'joined=' in g.scripts()[-2]       # asked first, then joined
    assert directory.autojoin_waiting()[d1['id']]['reason'] == vd.AFTER_RESTART       # a console join is looked at too


def test_the_name_of_another_joined_desktop_or_outside_our_ou_is_not_removed(env):
    admin, g, pool, (d1, d2) = _setup(env)
    dc = env[3]
    _computer(dc, 'MD-300')
    directory.record_join(d2['id'], 'joined', 'OK', '', 'MD-300', 'moavi.lan', 'windows')
    g.up = True
    g.queue = [NOT_JOINED]
    r = admin.post(f"/api/vlab/admin/desktops/{d1['id']}/domain-join", json={}).get_json()['join']
    assert r['state'] == 'failed' and r['code'] == 'NAME_TAKEN' and directory.computer_account('MD-300')
    assert not any('Add-Computer' in x for x in g.scripts())
    _computer(dc, 'MD-301', 'DC=moavi,DC=lan')
    g.queue = [NOT_JOINED]
    r = admin.post(f"/api/vlab/admin/desktops/{d2['id']}/domain-join", json={}).get_json()['join']
    assert r['code'] == 'NAME_TAKEN' and 'outside' in r['detail'] and directory.computer_account('MD-301')


def test_a_deleted_desktop_holds_no_name(env):
    """MD-116 on 192.168.0.55: the join row of a deleted desktop (MD-116, 11-27) blocked the cleanup."""
    admin, g, pool, (d1, d2) = _setup(env)
    dc = env[3]
    _computer(dc, 'MD-300')
    directory.record_join('desk_gone', 'joined', 'OK', '', 'MD-300', 'moavi.lan', 'windows')
    g.up = True
    g.queue = [NOT_JOINED]
    r = admin.post(f"/api/vlab/admin/desktops/{d1['id']}/domain-join", json={}).get_json()['join']
    assert r['state'] == 'joined' and directory.computer_account('MD-300') == ''
    directory.record_join(d2['id'], 'joined', 'OK', '', 'MD-301', 'moavi.lan', 'windows')
    store.remove_desktop(d2['id'])                       # its join row goes with it
    assert directory.join_of(d2['id']) is None


def test_a_joined_desktop_is_not_asked_about_its_name_and_a_broken_channel_is_said(env):
    admin, g, pool, (d1, d2) = _setup(env)
    dc = env[3]
    _computer(dc, 'MD-300')
    g.up = True
    g.out = 'sid=S-1-5-21-111\ndomain=moavi.lan\ncomputer=MD-300\njoined=1\nsecure=0\nrdp_group=0\n'
    r = admin.post(f"/api/vlab/admin/desktops/{d1['id']}/domain-join", json={}).get_json()['join']
    assert r['state'] == 'failed' and r['code'] == 'TRUST_BROKEN' and directory.computer_account('MD-300')
    # in the look after a restart it stops there instead of trying again
    directory.record_join(d1['id'], 'joined', 'RESTARTING', '', 'MD-300', 'moavi.lan', 'windows')
    directory.autojoin_done(d2['id'])
    vd.look_after_restart(d1['id'], 0)
    vd.autojoin_round()
    assert directory.join_of(d1['id'])['code'] == 'TRUST_BROKEN' and directory.autojoin_waiting() == {}


def test_the_join_script_checks_the_channel_only_after_the_restart(env):
    script = directory.windows_join_script('MD-300')
    assert 'Test-ComputerSecureChannel' in script and 'Netlogon\\JoinDomain' in script


def test_desktops_joined_before_the_look_are_looked_at_again_at_start(env):
    """makus-vdi-01 (118) on 192.168.0.55: joined RESTARTING before the look existed, in a pool that
    joins by hand."""
    admin, g, pool, (d1, d2) = _setup(env)
    assert admin.put(f"/api/vlab/admin/pools/{pool['id']}/policy", json={'auto_domain_join': False}).status_code == 200
    vd.autojoin_round()
    assert directory.autojoin_waiting() == {}
    directory.record_join(d1['id'], 'joined', 'RESTARTING', 'joined; moavi-users not added to Remote Desktop Users yet',
                          'MD-300', 'moavi.lan', 'windows')
    directory.record_join(d2['id'], 'joined', 'OK', '', 'MD-301', 'moavi.lan', 'windows')
    assert vd.requeue_unconfirmed() == 1
    g.up = True
    g.out = 'sid=S-1-5-21-111\ndomain=moavi.lan\ncomputer=MD-{vmid}\njoined=1\nsecure=1\nrdp_group=1\n'
    vd.autojoin_round()
    j = directory.join_of(d1['id'])
    assert j['state'] == 'joined' and j['code'] == 'OK' and directory.autojoin_waiting() == {}
    assert "shutdown.exe /r /t 15 /c 'MOAVI Desk: domain join'" not in g.scripts()[-1]   # a pool that joins by hand: no restart


def test_how_long_a_desktop_waited_is_counted_in_utc_whatever_the_hosts_zone(monkeypatch):
    """The queue's `since` is store.now() (UTC with its offset); an engine host with TZ=Asia/Seoul made
    every queued desktop look 9 hours older (a week off was dropped after 6 days 15 hours)."""
    from datetime import datetime, timedelta, timezone

    class Seoul(datetime):
        @classmethod
        def now(cls, tz=None):
            utc = datetime.now(timezone.utc)
            return utc.astimezone(tz) if tz else (utc + timedelta(hours=9)).replace(tzinfo=None)
    monkeypatch.setattr(vd, 'datetime', Seoul)
    assert abs(vd._age_days(store.now())) < 0.01
    week = (datetime.now(timezone.utc) - timedelta(days=7, hours=1)).isoformat(timespec='seconds')
    assert 7 < vd._age_days(week) < 7.1
    assert vd._age_days('not a time') == 0
