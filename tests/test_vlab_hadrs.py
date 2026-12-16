"""MOAVI Desk: 고가용성 · 부하 분산 (pegaprox/vlab/hadrs.py): what cannot live-migrate, the recommend-only
plan (no move is made), the pool policy 'HA 사용' defaults."""
from types import SimpleNamespace

from pegaprox.vlab import hadrs, policy

GB = 1024 ** 3


def test_passthrough_is_read_from_the_config():
    assert hadrs.passthrough_of({'hostpci0': '0000:41:00,pcie=1'}) == 'pci'
    assert hadrs.passthrough_of({'usb0': 'host=1234:5678'}) == 'usb'
    assert hadrs.passthrough_of({'usb0': 'spice'}) is None
    assert hadrs.passthrough_of({'scsi0': 'ceph:vm-1-disk-0'}) is None


def test_why_a_guest_stays():
    vm = {'type': 'qemu'}
    assert hadrs.why_stays(vm, {'hostpci0': 'x'}, 'shared') == 'pci'
    assert hadrs.why_stays(vm, {}, 'local') == 'local_disk'
    assert hadrs.why_stays(vm, {}, 'local', balance_local_disks=True) is None
    assert hadrs.why_stays({'type': 'lxc'}, {}, 'shared') == 'container'
    assert hadrs.why_stays(vm, {}, 'shared') is None


def test_ha_enabled_defaults_by_pool_type():
    assert policy.defaults_for('dedicated')['ha_enabled'] is True
    for t in ('reset', 'classroom', 'shared', 'buildfarm'):
        assert policy.defaults_for(t)['ha_enabled'] is False
    # a saved policy without it keeps the type's default; one with it keeps the choice
    out, err = policy.validate({}, 'reset')
    assert err is None and 'ha_enabled' not in out
    out, err = policy.validate({'ha_enabled': True}, 'reset')
    assert err is None and out['ha_enabled'] is True
    assert policy.effective({'policy': {'ha_enabled': True}}, 'classroom')['ha_enabled'] is True


class FakeMgr:
    """check_balance_needed / find_migration_candidate as the core decides, on two nodes."""

    def __init__(self, vms):
        self.config = SimpleNamespace(migration_threshold=20, migration_tolerance=0, excluded_nodes=[],
                                      balance_cpu_weight=1.0, balance_mem_weight=1.0, balance_io_weight=0.0)
        self.vms = vms
        self.migrated = []

    def check_balance_needed(self, status):
        s = sorted(status.items(), key=lambda x: x[1]['score'])
        lo, hi = s[0], s[-1]
        return (hi[1]['score'] - lo[1]['score'] > 20, hi[0], lo[0])

    def find_migration_candidate(self, src, dst, exclude_vmids=None, node_status=None):
        c = [v for v in self.vms if v['node'] == src and v['vmid'] not in (exclude_vmids or [])]
        return dict(sorted(c, key=lambda v: v['mem'])[0]) if c else None

    def migrate_vm(self, *a, **k):     # the plan must never call it
        self.migrated.append(a)
        return True


def _node(cpu, mem_used, mem_total=100 * GB):
    return {'status': 'online', 'cpu_percent': cpu, 'mem_used': mem_used, 'mem_total': mem_total,
            'mem_percent': 100.0 * mem_used / mem_total, 'disk_percent': 0, 'cpuinfo': {'cpus': 32},
            'score': cpu + 100.0 * mem_used / mem_total}


def test_plan_proposes_moves_without_making_them():
    vms = [{'vmid': 101 + i, 'name': f'd{i}', 'node': 'pve1', 'type': 'qemu', 'mem': 8 * GB, 'cpu': 0.1, 'maxcpu': 4}
           for i in range(6)]
    mgr = FakeMgr(vms)
    status = {'pve1': _node(40, 70 * GB), 'pve2': _node(10, 10 * GB)}
    moves = hadrs.plan(mgr, max_moves=5, node_status=status)
    assert moves and all(m['from'] == 'pve1' and m['to'] == 'pve2' for m in moves)
    assert len({m['vmid'] for m in moves}) == len(moves)
    assert moves[-1]['after'] < moves[0]['before']
    assert mgr.migrated == []
    # the caller's status is not touched
    assert status['pve1']['mem_used'] == 70 * GB


def test_plan_stops_when_balanced():
    mgr = FakeMgr([{'vmid': 101, 'name': 'a', 'node': 'pve1', 'type': 'qemu', 'mem': GB, 'cpu': 0, 'maxcpu': 1}])
    assert hadrs.plan(mgr, node_status={'pve1': _node(20, 30 * GB), 'pve2': _node(20, 25 * GB)}) == []


class _HaMgr:
    """One VM on pve1: what Proxmox says of it now, and what it was put under HA with."""
    host, api_port, is_connected = 'pve', 8006, True

    def __init__(self, status='running', tasks=(), lock='', code=200):
        self.status, self.tasks, self.lock, self.code = status, list(tasks), lock, code
        self.added, self.removed = [], []

    def _api_get(self, url, params=None, **k):
        data = self.tasks if url.endswith('/tasks') else {'status': self.status, **({'lock': self.lock} if self.lock else {})}
        return SimpleNamespace(status_code=self.code, json=lambda: {'data': data})

    def add_vm_to_proxmox_ha(self, *a, **k):
        self.added.append(a)
        return {'success': True}

    def remove_vm_from_proxmox_ha(self, *a, **k):
        self.removed.append(a)
        return {'success': True}


def test_ha_state_is_the_vms_own_now_not_the_cached_one():
    from pegaprox.api.vlab_hadrs import power_to_keep
    assert power_to_keep(_HaMgr('running'), 'pve1', 124) == 'started'
    assert power_to_keep(_HaMgr('stopped'), 'pve1', 124) == 'stopped'
    assert power_to_keep(_HaMgr('stopped', tasks=[{'type': 'qmstart', 'id': '124'}]), 'pve1', 124) is None
    assert power_to_keep(_HaMgr('running', tasks=[{'type': 'vncproxy', 'id': '124'}]), 'pve1', 124) == 'started'
    assert power_to_keep(_HaMgr('stopped', lock='clone'), 'pve1', 124) is None
    assert power_to_keep(_HaMgr('stopped', code=500), 'pve1', 124) is None
    assert power_to_keep(_HaMgr('running'), '', 124) is None


def test_ha_tick_waits_for_a_starting_vm_and_never_stops_a_running_one(monkeypatch):
    from pegaprox.api import vlab_hadrs as api
    desk = {'id': 'd1', 'name': 'qa', 'pool_id': 'p1', 'cluster_id': 'c1', 'vmid': 124, 'vm_type': 'qemu', 'state': 'ready'}
    here = [desk]
    log = []
    monkeypatch.setattr(api.hadrs, 'due', lambda limit: [{'desktop_id': 'd1', 'attempts': 0}])
    monkeypatch.setattr(api.hadrs, 'done', lambda i: log.append('done'))
    monkeypatch.setattr(api.hadrs, 'later', lambda i, n, s: log.append(('later', n, s)))
    monkeypatch.setattr(api.store, 'get_desktop', lambda i: here[0] if here else None)
    monkeypatch.setattr(api.store, 'get_pool', lambda i: {'id': 'p1', 'name': 'P', 'type': 'dedicated', 'settings': {}})
    monkeypatch.setattr(api.core, '_vm_states', lambda c: {124: {'node': 'pve1', 'status': 'stopped'}})   # stale
    monkeypatch.setattr(api.core, '_cluster_name', lambda *a: 'c1')
    monkeypatch.setattr(api.ha, 'confirm_step', lambda what: True)
    monkeypatch.setattr(api, 'log_audit', lambda *a, **k: None)

    mgr = _HaMgr('stopped', tasks=[{'type': 'qmstart', 'id': '124'}])
    monkeypatch.setitem(api.cluster_managers, 'c1', mgr)
    api.ha_tick()
    assert mgr.added == [] and log == [('later', 1, 60)]

    mgr.status, mgr.tasks, log[:] = 'running', [], []
    api.ha_tick()
    assert mgr.added[0][:6] == (124, 'vm', None, 1, 1, 'started') and log == ['done'] and mgr.removed == []

    # deleted while it was being added: the entry goes again
    real = mgr.add_vm_to_proxmox_ha
    monkeypatch.setattr(mgr, 'add_vm_to_proxmox_ha', lambda *a, **k: (here.clear(), real(*a))[1], raising=False)
    api.ha_tick()
    assert mgr.removed == [(124, 'vm')]
