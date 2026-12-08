# -*- coding: utf-8 -*-
"""A running desktop whose guest agent hung gets one clean restart, then is given up (AGENT_DOWN)."""

import pytest

from pegaprox.api import vlab_agentwatch as aw

DESK = {'id': 'desk_1', 'cluster_id': 'c1', 'vmid': 127, 'node': 'pve01', 'name': 'vdi-10'}


class _Mgr:
    def __init__(self):
        self.calls = []

    def vm_action(self, node, vmid, vm_type, action):
        self.calls.append((node, vmid, vm_type, action))
        return {'success': True}


@pytest.fixture
def env(monkeypatch):
    clock = {'t': 1_000_000.0}
    live = {'status': 'running', 'node': 'pve02', 'uptime': 3600}
    sessions = []
    mgr = _Mgr()
    audits = []
    monkeypatch.setattr(aw.time, 'time', lambda: clock['t'])
    monkeypatch.setattr(aw.core, '_vm_states', lambda cid: {127: live})
    monkeypatch.setattr(aw.store, 'open_sessions', lambda: sessions)
    monkeypatch.setattr(aw, 'cluster_managers', {'c1': mgr})
    monkeypatch.setattr(aw, 'log_audit', lambda *a: audits.append(a[2]))
    aw._silent.clear()
    yield clock, live, sessions, mgr, audits
    aw._silent.clear()


def test_waits_then_restarts_once_then_gives_up(env):
    clock, live, sessions, mgr, audits = env
    assert aw.silent(DESK) == 'waiting'                      # first seen silent
    clock['t'] += aw.AGENT_STUCK_AFTER - 1
    assert aw.silent(DESK) == 'waiting'
    clock['t'] += 2
    assert aw.silent(DESK) == 'restarted'
    assert mgr.calls == [('pve02', 127, 'qemu', 'reboot')]   # where it runs now; a reboot, never a reset
    clock['t'] += aw.AGENT_REBOOT_WAIT - 1
    assert aw.silent(DESK) == 'waiting'
    clock['t'] += 2
    assert aw.silent(DESK) == 'gave_up'
    assert aw.silent(DESK) == 'gave_up'
    assert len(mgr.calls) == 1
    assert any('restarting' in a for a in audits) and any('after a restart' in a for a in audits)


def test_an_answer_forgets_the_silence(env):
    clock, live, sessions, mgr, audits = env
    aw.silent(DESK)
    clock['t'] += aw.AGENT_STUCK_AFTER - 60
    aw.answered(DESK)
    clock['t'] += 120
    assert aw.silent(DESK) == 'waiting'                      # counted again from now
    assert mgr.calls == []


def test_no_restart_while_someone_is_on_it_or_it_just_started(env):
    clock, live, sessions, mgr, audits = env
    aw.silent(DESK)
    clock['t'] += aw.AGENT_STUCK_AFTER + 1
    sessions.append({'desktop_id': 'desk_1'})
    assert aw.silent(DESK) == 'waiting'
    sessions.clear()
    live['uptime'] = 60                                      # booted a minute ago (first boot, updates)
    assert aw.silent(DESK) == 'waiting'
    live['uptime'] = 3600
    live['lock'] = 'backup'
    assert aw.silent(DESK) == 'waiting'
    live.pop('lock')
    assert aw.silent(DESK) == 'restarted'
    assert len(mgr.calls) == 1
