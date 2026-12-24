# -*- coding: utf-8 -*-
"""
MOAVI Desk: a running desktop whose QEMU guest agent stopped answering.

The domain join and the desktop sign-in install both work through the guest agent. A Windows desktop
whose agent hung (e.g. a restart that Windows cancelled, leaving the agent service stopped on a
signed-in desktop) answered NO_AGENT forever: the join and the install only waited. Here, a desktop
running for AGENT_STUCK_AFTER with no agent answer in all that time gets one clean restart (ACPI
reboot, never a reset), when nobody is on it through MOAVI Desk. If the agent is still silent
AGENT_REBOOT_WAIT after that restart, the engine stops trying and says so (AGENT_DOWN).
"""

import logging
import threading
import time

from pegaprox.api import vlab as core
from pegaprox.globals import cluster_managers
from pegaprox.utils.audit import log_audit
from pegaprox.vlab import store

AGENT_STUCK_AFTER = 15 * 60     # running, and no answer from its agent, this long: one restart
AGENT_REBOOT_WAIT = 15 * 60     # still no answer this long after that restart: given up (AGENT_DOWN)
# not seen silent for this long: whether it answered meanwhile is not known (a join that went through
# says nothing here), so the silence is counted again from now - not from a moment days ago
AGENT_SEEN_GAP = 2 * AGENT_STUCK_AFTER

AGENT_DOWN_TEXT = ('the QEMU guest agent stopped answering and still does not after a restart: '
                   'check the QEMU Guest Agent service in the desktop (and agent: 1 on the VM)')

_lock = threading.Lock()
_silent = {}                    # (cluster id, vmid) -> {'since': ts, 'restarted': ts or 0, 'gave_up': bool, 'seen': ts}


def answered(desk):
    """The agent answered: forget it was ever silent."""
    with _lock:
        _silent.pop((desk.get('cluster_id'), int(desk.get('vmid') or 0)), None)


def silent(desk, who='system'):
    """The agent of this running desktop does not answer. 'waiting' (nothing done), 'restarted'
    (a clean restart was asked now) or 'gave_up' (still silent after that restart)."""
    key = (desk.get('cluster_id'), int(desk.get('vmid') or 0))
    now = time.time()
    with _lock:
        s = _silent.get(key)
        if s is None or (not s['gave_up'] and now - s.get('seen', now) > AGENT_SEEN_GAP):
            s = _silent[key] = {'since': now, 'restarted': 0, 'gave_up': False}
        s['seen'] = now
        if s['gave_up']:
            return 'gave_up'
        if s['restarted']:
            if now - s['restarted'] < AGENT_REBOOT_WAIT:
                return 'waiting'
            s['gave_up'] = True
            gave_up = True
        else:
            gave_up = False
    if gave_up:
        logging.warning(f"[VLAB] qemu/{key[1]}: guest agent still silent {AGENT_REBOOT_WAIT // 60} min after a restart")
        log_audit(who, 'vlab.desktop.agent', f"'{desk.get('name')}' (qemu/{key[1]}): the guest agent does not answer "
                  "after a restart; automatic domain join and desktop sign-in stopped", '')
        return 'gave_up'
    if now - s['since'] < AGENT_STUCK_AFTER:
        return 'waiting'
    live = core._vm_states(desk['cluster_id']).get(key[1]) or {}
    if live.get('status') != 'running' or live.get('lock') or float(live.get('uptime') or 0) < AGENT_STUCK_AFTER:
        return 'waiting'                        # just started (first boot, updates), or something else works on it
    if any(x.get('desktop_id') == desk.get('id') for x in store.open_sessions()):
        return 'waiting'                        # someone is on it: no restart under them
    mgr = cluster_managers.get(desk['cluster_id'])
    if not mgr:
        return 'waiting'
    node = live.get('node') or desk.get('node')
    try:
        r = mgr.vm_action(node, key[1], 'qemu', 'reboot')
    except Exception as e:
        r = {'success': False, 'error': str(e)[:200]}
    ok = isinstance(r, dict) and r.get('success')
    with _lock:
        s['restarted'] = now                    # asked once: a failed ask is not repeated every round either
    log_audit(who, 'vlab.desktop.agent', f"'{desk.get('name')}' (qemu/{key[1]}): no answer from the guest agent for "
              f"{int((now - s['since']) // 60)} min; restarting the desktop"
              + ('' if ok else f" (restart refused: {(r or {}).get('error', '')})"), '')
    return 'restarted'
