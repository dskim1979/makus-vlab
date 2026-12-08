# -*- coding: utf-8 -*-
"""일반화해서 템플릿으로 (pegaprox/api/vlab_desktpl.py start_generalize): a Windows VM set up by hand
becomes a template through a full copy - its network cut, BitLocker off, out of the domain, other people's
profiles out, sysprep - against a stand-in node (SSH) and guest agent. The VM itself is never touched."""
import pytest

from pegaprox.vlab import desktpl

CID = 'cluster_1'
SRC = {127: {'type': 'qemu', 'name': 'makus-vdi-10', 'node': 'pve1', 'status': 'stopped'},
       130: {'type': 'qemu', 'name': 'in-use', 'node': 'pve1', 'status': 'running'},
       116: {'type': 'qemu', 'name': 'win11-base', 'node': 'pve1', 'status': 'stopped', 'template': 1},
       200: {'type': 'qemu', 'name': 'ubuntu', 'node': 'pve1', 'status': 'stopped'}}
WIN_CFG = ('agent: 1\nostype: win11\nnet0: virtio=BC:24:11:00:00:01,bridge=vmbr0,firewall=1\n'
           'net1: e1000=BC:24:11:00:00:02,bridge=vmbr1\nscsi0: x\n'
           'hostpci0: mapping=a100-mig,mdev=nvidia-700\nusb0: spice\nusb1: host=0403:6010\n')


class FakeNode:
    def __init__(self):
        self.cmds, self.status = [], 'stopped'

    def run(self, cmd, label, timeout=1800, quiet=False, ok=(0,)):
        self.cmds.append(cmd)
        if cmd.startswith('pvesh get /cluster/nextid'):
            return '"9100"'
        if cmd.startswith('qm config 200'):
            return 'agent: 1\nostype: l26\n'
        if cmd.startswith('qm config'):
            return WIN_CFG
        if cmd.startswith('qm status'):
            return f'status: {self.status}'
        if cmd.startswith('qm start'):
            self.status = 'running'
        return ''

    def close(self):
        pass


@pytest.fixture
def lab(api, seed, monkeypatch):
    import pegaprox.api.vlab as core
    import pegaprox.api.vlab_desktpl as dt
    import pegaprox.api.vlab_next as nxt
    mgr = api.make_fake_manager(CID, get_vm_resources=[])
    mgr.is_connected = True
    api.set_manager(CID, mgr)
    admin = api.as_user(seed.user('root', role='admin'))
    node = FakeNode()
    monkeypatch.setattr(dt, '_Node', lambda *a, **k: node)
    monkeypatch.setattr(dt, 'POLL', 0)
    monkeypatch.setattr(dt.time, 'sleep', lambda s: None)
    monkeypatch.setattr(core, '_vm_states', lambda cid: SRC)
    agent = {'calls': [], 'prepare': ['decrypting 40', 'left-domain', 'ready MAKUS.dskim1979, kim'], 'check': ['running', 'running']}

    def run(mgr, n, vmid, argv, stdin=None, wait=None):
        text = argv[-1]
        agent['calls'].append((vmid, text))
        if 'UnjoinDomainOrWorkgroup' in text:
            return 0, agent['prepare'].pop(0) if len(agent['prepare']) > 1 else agent['prepare'][0], '', ''
        if text == desktpl.SYSPREP_CHECK:
            return 0, agent['check'].pop(0) if agent['check'] else 'running', '', ''
        if text == desktpl.SYSPREP_WINDOWS and agent.get('shuts_down', True):
            node.status = 'stopped'
        return 0, 'ok', '', ''
    monkeypatch.setattr(nxt, '_agent_run', run)
    started = []
    monkeypatch.setattr(dt.threading, 'Thread', lambda target, args, **k: started.append((target, args)) or type('T', (), {'start': lambda s: None})())
    return admin, node, agent, started


def _go(started):
    target, args = started.pop()
    target(*args)


def _build(admin, bid):
    return admin.get(f'/api/vlab/admin/desktop-templates/builds/{bid}').get_json()['build']


def test_a_copy_is_generalised_into_a_template_and_the_vm_is_left_alone(lab):
    admin, node, agent, started = lab
    r = admin.post(f'/api/vlab/admin/clusters/{CID}/vms/127/generalize', json={})
    assert r.status_code == 202, r.get_json()
    bid = r.get_json()['build']['id']
    assert r.get_json()['build']['preset'] == 'generalize' and r.get_json()['build']['name'] == 'makus-vdi-10-tpl'
    _go(started)
    b = _build(admin, bid)
    assert b['status'] == 'completed', b
    assert b['result'] == {'template_vmid': 9100} and b['vmid'] == 9100
    cmds = node.cmds
    joined = '\n'.join(cmds)
    assert 'qm clone 127 9100 --full 1 --name makus-vdi-10-tpl' in joined
    start = cmds.index('qm start 9100')
    # the network is cut before the copy ever starts, and put back only once it is generalised
    assert cmds.index('qm set 9100 --net0 virtio=BC:24:11:00:00:01,bridge=vmbr0,firewall=1,link_down=1') < start
    assert cmds.index('qm set 9100 --net1 e1000=BC:24:11:00:00:02,bridge=vmbr1,link_down=1') < start
    assert cmds.index('qm set 9100 --net0 virtio=BC:24:11:00:00:01,bridge=vmbr0,firewall=1') > start
    # passed-through devices: off before the copy starts, back before it becomes a template (SPICE USB stays)
    assert cmds.index('qm set 9100 --delete hostpci0,usb1') < start
    tpl = cmds.index('qm template 9100')
    assert start < cmds.index('qm set 9100 --hostpci0 mapping=a100-mig,mdev=nvidia-700') < tpl
    assert start < cmds.index('qm set 9100 --usb1 host=0403:6010') < tpl
    assert tpl == len(cmds) - 1
    assert 'qm reboot 9100' in joined                                  # after leaving the domain
    assert all(not c.startswith(('qm set 127', 'qm start 127', 'qm stop 127', 'qm template 127', 'qm reboot 127')) for c in cmds)
    assert {v for v, _t in agent['calls']} == {9100}                   # nothing runs in the VM itself
    assert any(t == desktpl.SYSPREP_WINDOWS for _v, t in agent['calls'])
    log = admin.get(f'/api/vlab/admin/desktop-templates/builds/{bid}').get_json()['build']['log']
    assert 'BitLocker' in log and 'MAKUS.dskim1979, kim' in log


def test_what_cannot_be_generalised_is_refused(lab):
    admin, node, agent, started = lab
    assert admin.post(f'/api/vlab/admin/clusters/{CID}/vms/999/generalize', json={}).status_code == 404
    assert admin.post(f'/api/vlab/admin/clusters/{CID}/vms/116/generalize', json={}).get_json()['code'] == 'IS_TEMPLATE'
    assert admin.post(f'/api/vlab/admin/clusters/{CID}/vms/130/generalize', json={}).get_json()['code'] == 'RUNNING'
    assert admin.post(f'/api/vlab/admin/clusters/{CID}/vms/127/generalize', json={'name': 'bad name!'}).status_code == 400
    assert admin.post(f'/api/vlab/admin/clusters/{CID}/vms/127/generalize', json={'storage': 'x; rm'}).status_code == 400
    bid = admin.post(f'/api/vlab/admin/clusters/{CID}/vms/200/generalize', json={}).get_json()['build']['id']
    _go(started)
    b = _build(admin, bid)
    assert b['status'] == 'failed' and 'not a Windows VM' in b['error']
    assert not any(c.startswith('qm clone') for c in node.cmds)


def test_a_vm_started_meanwhile_is_not_copied(lab):
    admin, node, agent, started = lab
    bid = admin.post(f'/api/vlab/admin/clusters/{CID}/vms/127/generalize', json={}).get_json()['build']['id']
    node.status = 'running'                                            # someone started it before the job ran
    _go(started)
    b = _build(admin, bid)
    assert b['status'] == 'failed' and 'shut it down first' in b['error']
    assert not any(c.startswith('qm clone') for c in node.cmds)


def test_one_at_a_time_per_vm(lab):
    admin, node, agent, started = lab
    assert admin.post(f'/api/vlab/admin/clusters/{CID}/vms/127/generalize', json={'name': 'a'}).status_code == 202
    r = admin.post(f'/api/vlab/admin/clusters/{CID}/vms/127/generalize', json={'name': 'b'})
    assert r.status_code == 409 and r.get_json()['code'] == 'BUSY'


def test_a_failure_inside_the_copy_is_told_and_no_template_is_made(lab):
    admin, node, agent, started = lab
    agent['prepare'][:] = ['failed Access is denied']
    bid = admin.post(f'/api/vlab/admin/clusters/{CID}/vms/127/generalize', json={'storage': 'local-lvm'}).get_json()['build']['id']
    _go(started)
    b = _build(admin, bid)
    assert b['status'] == 'failed' and 'Access is denied' in b['error']
    assert 'qm clone 127 9100 --full 1 --name makus-vdi-10-tpl --storage local-lvm' in node.cmds
    assert 'qm template 9100' not in node.cmds


def test_sysprep_that_gives_up_is_told_with_its_reason(lab):
    admin, node, agent, started = lab
    agent['prepare'][:] = ['ready ']
    agent['shuts_down'] = False
    agent['check'][:] = ['running'] + ['gone\nError SYSPRP Package Foo was installed for a user'] * 3
    bid = admin.post(f'/api/vlab/admin/clusters/{CID}/vms/127/generalize', json={}).get_json()['build']['id']
    _go(started)
    b = _build(admin, bid)
    assert b['status'] == 'failed' and 'installed for a user' in b['error']
    assert 'qm template 9100' not in node.cmds


def test_the_preparation_script_is_complete():
    s = desktpl.generalize_prepare()
    assert 'Disable-BitLocker' in s and 'PreventDeviceEncryption' in s
    assert 'UnjoinDomainOrWorkgroup' in s and 'FUnjoinOptions = [uint32]0' in s          # the AD account is not touched
    assert 'Remove-CimInstance' in s and 'AccountDomainSid' in s                         # other people's profiles stay out
    assert 'oobe.xml' in s and "'ready '" in s
