# -*- coding: utf-8 -*-
"""
시간 동기화 (MAKUS): the platform's NTP servers and how far everything is from them
(what goes where: pegaprox/vlab/ntp.py).

  GET  /api/vlab/admin/ntp        the servers and the state: each server from this host (SNTP),
                                  this host's clock, the bundled DC, each Proxmox node's offset
                                  (read only), the desktops done / pending / failed   admin.settings
  PUT  /api/vlab/admin/ntp        {servers: [host or IP]} - [] is off                admin.settings
  GET  /api/vlab/ntp/servers      the servers, one per line, for the bundled DC's start script on
                                  the compose network; refused through the proxy     no sign-in

Offsets in the status are that clock minus the NTP time (positive: ahead); checks[].offset is the
raw SNTP one (the server minus this host).

The minute loop (pegaprox/vlab/loans.py) calls ntp_tick: at most every NTP_EVERY (sooner after a
change or a new desktop) the running desktops whose applied value differs from the current one
get it through the guest agent, PER_ROUND at a time; a failed one is tried again after
RETRY_FAILED. A desktop that is off waits until it runs.
"""

import logging
import time
from datetime import datetime, timezone

from flask import Blueprint, Response, jsonify, request

from pegaprox.api import vlab as core
from pegaprox.core import ha
from pegaprox.globals import cluster_managers
from pegaprox.utils.audit import get_client_ip, log_audit
from pegaprox.utils.auth import require_auth
from pegaprox.vlab import ntp, store

bp = Blueprint('vlab_ntp', __name__)

NTP_EVERY = 600
RETRY_FAILED = 3600
PER_ROUND = 20
AGENT_WAIT = 60
OFFSET_WARN = 2.0               # seconds; the console shows more than this in red
_last = {'at': 0.0}


def kick():
    """The setting changed or a desktop came: the next minute's tick runs a round."""
    _last['at'] = 0.0


def _user():
    return request.session.get('user', '') if hasattr(request, 'session') else ''


def _age(iso):
    try:
        then = datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return 1e9
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - then).total_seconds()


# --- desktops --------------------------------------------------------------------------------------

def _command(os_kind, script):
    if os_kind == 'windows':
        return ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script]
    return ['/bin/sh', '-c', script]


def apply_desktop(desk, servers, node=None):
    """Give one running desktop `servers` ([] takes MOAVI's setting back out). Returns its row."""
    from pegaprox.api import vlab_next as nx
    target = ntp.target_text(servers)
    mgr = cluster_managers.get(desk['cluster_id'])
    if not mgr:
        return ntp.record(desk['id'], target, 'failed', 'NO_CLUSTER', 'the cluster is not connected')
    node = node or desk['node']
    os_kind = nx._guest_os(mgr, node, desk['vmid'])
    if not os_kind:
        return ntp.record(desk['id'], target, 'failed', 'NO_AGENT',
                          'the QEMU guest agent does not answer (qemu-guest-agent installed, agent: 1 on the VM?)')
    script = ntp.windows_script(servers) if os_kind == 'windows' else ntp.linux_script(servers)
    code, out, err, e = nx._agent_run(mgr, node, desk['vmid'], _command(os_kind, script), wait=AGENT_WAIT)
    if e:
        return ntp.record(desk['id'], target, 'failed', 'AGENT_EXEC_DISABLED' if nx.agent_exec_disabled(e) else 'AGENT_ERROR',
                          e, os_kind)
    if code is None:
        return ntp.record(desk['id'], target, 'failed', 'TIMEOUT', f'no answer within {AGENT_WAIT} s', os_kind)
    said = (out or '').strip().splitlines()
    said = said[-1].strip() if said else ''
    if code == 0:
        return ntp.record(desk['id'], target, 'done', said or 'OK', '', os_kind)
    return ntp.record(desk['id'], target, 'failed', ntp.EXIT_CODES.get(code, f'EXIT_{code}'),
                      ((err or '').strip() or said)[:300], os_kind)


def _due(target):
    """Desktops (VMs) whose applied value is not the current one, in name order."""
    rows = ntp.applied_map()
    out = []
    for d in store.list_desktops():
        if d.get('vm_type', 'qemu') != 'qemu':
            continue                    # a container runs on the node's clock
        r = rows.get(d['id'])
        st = ntp.desktop_state(r, target)
        if st is None or st == 'done':
            continue
        if st == 'failed' and _age(r['at']) < RETRY_FAILED:
            continue
        out.append(d)
    return out


def ntp_tick():
    """The minute loop: a round at most every NTP_EVERY, or at once after kick()."""
    if time.time() - _last['at'] < NTP_EVERY:
        return None
    _last['at'] = time.time()
    servers = ntp.desktop_servers()
    target = ntp.target_text(servers)
    vms, done, failed, n = {}, [], [], 0
    for d in _due(target):
        if d['cluster_id'] not in vms:
            vms[d['cluster_id']] = core._vm_states(d['cluster_id'])
        vm = vms[d['cluster_id']].get(int(d['vmid'])) or {}
        if vm.get('status') != 'running':
            continue
        if n >= PER_ROUND:
            kick()                      # more next minute
            break
        if not ha.confirm_step(f"time sync on qemu/{d['vmid']}"):
            break
        row = apply_desktop(d, servers, vm.get('node') or d['node'])
        n += 1
        (done if row and row['state'] == 'done' else failed).append(d['name'])
    if done or failed:
        log_audit('system', 'vlab.ntp.apply', f"NTP {target or '(off)'}: {len(done)} desktop(s) set"
                  + (f", {len(failed)} failed: {', '.join(failed)[:300]}" if failed else ''), '')
    return {'done': len(done), 'failed': len(failed)}


def desktop_counts():
    target = ntp.target_text(ntp.desktop_servers())
    rows = ntp.applied_map()
    c = {'done': 0, 'pending': 0, 'failed': 0, 'total': 0}
    failed = []
    for d in store.list_desktops():
        if d.get('vm_type', 'qemu') != 'qemu':
            continue
        st = ntp.desktop_state(rows.get(d['id']), target)
        if st is None:
            continue
        c['total'] += 1
        c[st] += 1
        if st == 'failed':
            r = rows[d['id']]
            failed.append({'id': d['id'], 'name': d['name'], 'vmid': d['vmid'], 'code': r['code'],
                           'detail': r['detail'], 'at': store.with_offset(r['at'])})
    return c, failed


# --- clocks ----------------------------------------------------------------------------------------

def _node_offsets(ref_offset):
    """Each Proxmox node: its clock minus the NTP time (1 s resolution: PVE gives whole seconds)."""
    out = []
    for cid, mgr in list(cluster_managers.items()):
        if getattr(mgr, 'cluster_type', 'proxmox') != 'proxmox':
            continue
        name = getattr(getattr(mgr, 'config', None), 'name', '')
        name = name if isinstance(name, str) and name else cid
        try:
            r = mgr._api_get(f"https://{mgr.host}:{mgr.api_port}/api2/json/nodes", timeout=8)
            nodes = (r.json().get('data') or []) if r is not None and r.status_code == 200 else None
        except Exception:
            nodes = None
        if nodes is None:
            out.append({'cluster': name, 'node': '', 'ok': False, 'offset': None, 'error': 'the cluster does not answer'})
            continue
        for n in sorted((x for x in nodes if x.get('node')), key=lambda x: x['node']):
            if n.get('status') not in (None, 'online'):
                out.append({'cluster': name, 'node': n['node'], 'ok': False, 'offset': None, 'error': 'offline'})
                continue
            t0 = time.time()
            t = (mgr.get_node_time(n['node']) or {}).get('time')
            t1 = time.time()
            if not isinstance(t, (int, float)):
                out.append({'cluster': name, 'node': n['node'], 'ok': False, 'offset': None, 'error': 'no answer'})
                continue
            # the node's whole second against this host's clock in the middle of the call, then onto NTP time
            off = t + 0.5 - (t0 + t1) / 2 - (ref_offset or 0.0)
            out.append({'cluster': name, 'node': n['node'], 'ok': True, 'offset': round(off, 1), 'error': ''})
    return out


def status(live=True):
    cfg = ntp.config()
    counts, failed = desktop_counts()
    out = {'servers': cfg['servers'], 'updated_at': store.with_offset(cfg['updated_at']) if cfg['updated_at'] else '',
           'updated_by': cfg['updated_by'], 'desktop_servers': ntp.desktop_servers(),
           'warn_seconds': OFFSET_WARN, 'dc': ntp.dc_state(), 'desktops': counts, 'failed': failed,
           'checks': [], 'engine': None, 'nodes': []}
    if live and cfg['servers']:
        checks = ntp.check_servers(cfg['servers'])
        ref = next((c for c in checks if c['ok']), None)
        out['checks'] = checks
        # this host's clock (the engine's and the bundled DC's: containers share it) against the first that answered
        out['engine'] = {'ok': bool(ref), 'offset': round(-ref['offset'], 3) if ref else None,
                         'server': ref['host'] if ref else '', 'error': '' if ref else 'no NTP server answered'}
        out['nodes'] = _node_offsets(ref['offset'] if ref else None) if ref else []
    return out


# --- routes ----------------------------------------------------------------------------------------

@bp.route('/api/vlab/admin/ntp', methods=['GET'])
@require_auth(perms=['admin.settings'])
def get_ntp():
    return jsonify(status(live=request.args.get('live', '1') != '0'))


@bp.route('/api/vlab/admin/ntp', methods=['PUT'])
@require_auth(perms=['admin.settings'])
def put_ntp():
    data = request.get_json(silent=True) or {}
    servers, err = ntp.clean_servers(data.get('servers'))
    if err:
        return jsonify({'error': err}), 400
    before = ntp.servers()
    cfg = ntp.save(servers, _user())
    if servers != before:
        log_audit(_user(), 'vlab.ntp.settings', f"NTP servers: {', '.join(before) or '(off)'} -> {', '.join(servers) or '(off)'}",
                  get_client_ip())
        kick()
    return jsonify({'servers': cfg['servers'], 'desktop_servers': ntp.desktop_servers()})


@bp.route('/api/vlab/ntp/servers', methods=['GET'])
def dc_servers():
    """For the bundled DC on the compose network (deploy/directory/entrypoint.sh). Not through the
    console's proxy: a request that came through it (X-Forwarded-For / X-Real-IP) gets a 404."""
    if request.headers.get('X-Forwarded-For') or request.headers.get('X-Real-IP'):
        return Response('', status=404)
    body = ''.join(f'{h}\n' for h in ntp.servers())
    return Response(body, mimetype='text/plain', headers={'Cache-Control': 'no-store'})
