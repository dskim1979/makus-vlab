# -*- coding: utf-8 -*-
"""
MOAVI Desk - the bundled directory (내장 디렉터리, pegaprox/vlab/directory.py): its state, a
reconcile on demand, the join account, and the domain join of desktops through the QEMU guest
agent.

Copyright (C) 2025-2026 PegaProx Team / MAKUS SYSTEMS - AGPL-3.0 (see LICENSE, NOTICE).

  GET    /api/vlab/admin/bundled-directory                         the DC, the engine's accounts, counts   admin.users
  PUT    /api/vlab/admin/bundled-directory                         {include_admins?, desktop_dns?, set_dns?,
                                                           computer_name?, rdp_group?, migrate_on_login?}  admin.settings
  POST   /api/vlab/admin/bundled-directory/check                   reach the DC as vlab-svc now            admin.users
  POST   /api/vlab/admin/bundled-directory/sync                    reconcile now: accounts and groups      admin.users
  POST   /api/vlab/admin/bundled-directory/join-account/rotate     a new password for vlab-join            admin.settings
  GET    /api/vlab/admin/bundled-directory/accounts                each portal account: local | directory, the last push  admin.users
  GET    /api/vlab/admin/bundled-directory/groups                  the department groups (DN for an "AD group" grant)  vlab.pool.view
  GET    /api/vlab/admin/bundled-directory/joins                   ?pool_id= the join state of each desktop  vlab.pool.view
  POST   /api/vlab/admin/desktops/<id>/domain-join      {restart?} join the domain now          vlab.pool.manage
  POST   /api/vlab/admin/desktops/<id>/domain-join/check   ask the guest whether it is joined       vlab.pool.view
  POST   /api/vlab/admin/pools/<id>/domain-join         {restart?, limit?} every running desktop not joined yet  vlab.pool.manage

Automatic join (pool policy auto_domain_join, on by default while the bundled directory is in use):
a desktop made or cloned into such a pool, one put back to its base, and the pool's desktops not
joined yet when the switch is turned on wait in vlab_directory_autojoin. One engine thread
(start_autojoin_thread, every AUTO_EVERY seconds on the active instance) takes up to AUTO_PER_ROUND of
them, confirms the lease for each and runs join_desktop - Windows restarts at once when nobody is
signed in. A desktop that is off or whose agent is not up yet is asked again later (backoff up to
10 minutes; given up after AUTO_MAX_ATTEMPTS tries, or a week off, with the reason on the desktop).
A Windows clone whose machine SID another desktop reported was not generalized: NOT_SYSPREPPED.

A join runs inside the request (the guest agent, up to JOIN_WAIT seconds per desktop): no thread
of its own. Windows: Add-Computer into OU=Desktops with vlab-join (its password on the agent's
stdin), the name computer_name, DNS pointed at the DC first when set_dns; it needs a restart,
which `restart` does 15 seconds later. The template must have been generalized with sysprep -
clones of one installed Windows share its SID and name. Linux: realm join (realmd, sssd, adcli,
oddjob-mkhomedir / pam mkhomedir in the template), short names, moavi-users allowed in.
"""

import logging
import threading
import time
from datetime import datetime, timezone

from flask import Blueprint, jsonify, request

from pegaprox.api import vlab as core
from pegaprox.core import ha
from pegaprox.globals import cluster_managers
from pegaprox.utils.audit import get_client_ip, log_audit
from pegaprox.utils.auth import require_auth
from pegaprox.vlab import catalog, directory, nas, store

bp = Blueprint('vlab_directory', __name__)

_bad = core._bad
_user = core._user

JOIN_WAIT = 150
POOL_JOIN_LIMIT = 10


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _off():
    if not directory.config()['enabled']:
        return jsonify({'error': 'The bundled directory is off (VLAB_DIRECTORY=1 in the install .env)', 'code': 'NOT_ON'}), 409
    return None


@bp.route('/api/vlab/admin/bundled-directory', methods=['GET'])
@require_auth(perms=['admin.users'])
def get_directory():
    return jsonify({'directory': directory.summary()})


@bp.route('/api/vlab/admin/bundled-directory', methods=['PUT'])
@require_auth(perms=['admin.settings'])
def put_directory():
    try:
        cfg = directory.clean_settings(_body())
    except ValueError as e:
        return _bad(str(e))
    out = directory.save_settings(cfg)
    log_audit(_user(), 'vlab.directory.settings', ', '.join(f'{k}={v}' for k, v in out.items()), get_client_ip())
    return jsonify({'settings': out})


@bp.route('/api/vlab/admin/bundled-directory/check', methods=['POST'])
@require_auth(perms=['admin.users'])
def check_directory():
    return jsonify({'check': directory.check()})


@bp.route('/api/vlab/admin/bundled-directory/sync', methods=['POST'])
@require_auth(perms=['admin.users'])
def sync_directory():
    off = _off()
    if off:
        return off
    if not directory.active():
        return jsonify({'error': 'The site has its own LDAP configured - the bundled directory is not used', 'code': 'OWN_LDAP'}), 409
    try:
        out = directory.reconcile()
    except directory.DirectoryError as e:
        return jsonify({'error': 'The directory cannot be reached', 'code': e.code, 'detail': e.detail}), 503
    log_audit(_user(), 'vlab.directory.sync', ', '.join(f'{k} {v}' for k, v in out.items()), get_client_ip())
    return jsonify({'sync': out})


@bp.route('/api/vlab/admin/bundled-directory/join-account/rotate', methods=['POST'])
@require_auth(perms=['admin.settings'])
def rotate_join_account():
    off = _off()
    if off:
        return off
    try:
        directory.rotate_join()
    except directory.DirectoryError as e:
        return jsonify({'error': 'The directory cannot be reached', 'code': e.code, 'detail': e.detail}), 503
    log_audit(_user(), 'vlab.directory.join_account', f'new password for {directory.JOIN_USER} (sealed, not shown)', get_client_ip())
    return jsonify({'success': True})


@bp.route('/api/vlab/admin/bundled-directory/accounts', methods=['GET'])
@require_auth(perms=['admin.users'])
def directory_accounts():
    from pegaprox.utils.auth import load_users
    visible = core._visible_users()
    states = directory.account_states()
    out = []
    for name, row in sorted((load_users() or {}).items()):
        if name not in visible:
            continue
        st = states.get(name) or {}
        if directory.owns(row):
            where = 'directory'
        elif (row.get('auth_source') or 'local') == 'local':
            where = 'waiting' if directory.eligible(name, row) else 'local'
        else:
            where = row.get('auth_source')
        out.append({'username': name, 'where': where, 'ok': st.get('ok'), 'code': st.get('code') or '',
                    'detail': st.get('detail') or '', 'dn': st.get('dn') or row.get('ldap_dn') or '', 'at': st.get('at')})
    return jsonify({'accounts': out})


@bp.route('/api/vlab/admin/bundled-directory/groups', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def directory_groups():
    deps = catalog.list_departments()
    return jsonify({'all': {'name': directory.ALL_GROUP, 'dn': directory.group_dn()},
                    'groups': [{'department_id': d['id'], 'name': d['name'], 'parent_id': d['parent_id'],
                                'cn': directory.group_cn(d['id']), 'dn': directory.group_dn(d['id'])} for d in deps]})


@bp.route('/api/vlab/admin/bundled-directory/joins', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def directory_joins():
    pool_id = request.args.get('pool_id') or None
    j = directory.joins()
    waiting = directory.autojoin_waiting()
    out = []
    for d in store.list_desktops(pool_id):
        r = j.get(d['id']) or {}
        q = waiting.get(d['id'])
        out.append({'desktop_id': d['id'], 'pool_id': d['pool_id'], 'vmid': d['vmid'], 'name': d.get('name') or '',
                    'state': r.get('state') or ('pending' if q else 'unknown'), 'code': r.get('code') or ('QUEUED' if q else ''),
                    'detail': r.get('detail') or '', 'computer': r.get('computer') or '', 'domain': r.get('domain') or '',
                    'os': r.get('os') or '', 'at': r.get('at'), 'auto': bool(q)})
    return jsonify({'joins': out})


# --- the join through the guest agent ------------------------------------------------------------

def _where(desk):
    """(manager, node, None) or (None, None, (code, detail))."""
    if desk.get('vm_type') != 'qemu':
        return None, None, ('UNSUPPORTED', 'a container is not joined to a domain')
    mgr = cluster_managers.get(desk['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return None, None, ('NO_CLUSTER', 'the cluster is not connected')
    live = core._vm_states(desk['cluster_id']).get(int(desk['vmid'])) or {}
    if live.get('status') != 'running':
        return None, None, ('NOT_RUNNING', 'the desktop is not running')
    return mgr, live.get('node') or desk['node'], None


def _exec_blocked(error_text):
    """The guest agent refuses guest-exec by its own config (RHEL / Rocky / Alma default): the
    template must allow it (/etc/sysconfig/qemu-ga); asking again does not help."""
    t = str(error_text or '').lower()
    return 'guest-exec' in t and ('disabled' in t or 'not allowed' in t)


def _command(os_kind, script):
    if os_kind == 'windows':
        return ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script]
    return ['/bin/sh', '-c', script]


def _free_name(desk, mgr, node, os_kind, name):
    """An account named `name` already in the domain while the desktop is in none: removed first
    (directory.free_computer_name), or the stored failure row when it may not be. None: go on."""
    from pegaprox.api import vlab_next as nx
    try:
        if not directory.computer_account(name):
            return None
    except directory.DirectoryError:
        return None                          # the DC is away: the join says so itself
    code, out, _err, _e = nx._agent_run(mgr, node, desk['vmid'], _command(os_kind, directory.status_script(os_kind)), wait=60)
    got = nas.parse_output(out) if code == 0 else {}
    if got.get('joined') != '0':             # joined already (the script looks at it), or not known: nothing removed
        return None
    try:
        dn = directory.free_computer_name(name, desk['id'])
    except directory.DirectoryError as e:
        return directory.record_join(desk['id'], 'failed', e.code, e.detail, got.get('computer', ''), '', os_kind)
    if dn:
        log_audit('system', 'vlab.directory.join', f"{desk['vm_type']}/{desk['vmid']}: old computer account {dn} removed before the join", '')
    return None


def join_desktop(desk, restart=False, check_only=False):
    """Join (or only ask) one desktop. Returns the stored join row."""
    from pegaprox.api import vlab_next as nx
    mgr, node, why = _where(desk)
    if why:
        prev = directory.join_of(desk['id']) or {}
        state = prev.get('state') if why[0] == 'NOT_RUNNING' and prev.get('state') else 'failed'
        return directory.record_join(desk['id'], state, why[0], why[1], prev.get('computer', ''), prev.get('domain', ''), prev.get('os', ''))
    os_kind = nx._guest_os(mgr, node, desk['vmid'])
    if not os_kind:
        return directory.record_join(desk['id'], 'failed', 'NO_AGENT',
                                     'the QEMU guest agent does not answer (qemu-guest-agent installed, agent: 1 on the VM?)')
    secret = None
    name = directory.computer_name(desk['vmid'])
    if check_only:
        script = directory.status_script(os_kind)
    else:
        try:
            secret = directory.join_password()
        except directory.DirectoryError as e:
            return directory.record_join(desk['id'], 'failed', e.code, e.detail, os_kind=os_kind)
        refused = _free_name(desk, mgr, node, os_kind, name)
        if refused:
            return refused
        from pegaprox.api.vlab_logon import sso_on
        script = (directory.windows_join_script(name, restart, directory.taken_sids(desk['id']),
                                                lsa_off=sso_on(store.get_pool(desk['pool_id'])))
                  if os_kind == 'windows' else directory.linux_join_script(name))
    code, out, err, e = nx._agent_run(mgr, node, desk['vmid'], _command(os_kind, script), stdin=secret, wait=JOIN_WAIT)
    secret = None
    if code is None:
        if e:
            code_txt = 'AGENT_EXEC_DISABLED' if _exec_blocked(e) else 'AGENT_ERROR'
            return directory.record_join(desk['id'], 'failed', code_txt, e, os_kind=os_kind)
        return directory.record_join(desk['id'], 'pending', 'PENDING', 'still running on the guest', os_kind=os_kind)
    got = nas.parse_output(out)
    computer, domain = got.get('computer', ''), got.get('domain', '')
    sid = got.get('sid') or None             # Windows: the machine SID, kept for the sysprep check

    def rec(*a, **k):
        return directory.record_join(*a, machine_sid=sid, **k)
    if code != 0:
        label = directory.JOIN_CODES.get(code, 'FAILED')
        detail = (err or '').strip()[-400:] or f'exit {code}'
        if label == 'OTHER_DOMAIN':
            detail = f'the guest is in another domain: {domain}'
        if label == 'NOT_SYSPREPPED':
            sid = None                       # not this desktop's own SID: keep none for it
            detail = 'the same machine SID as another desktop - generalize the template with sysprep'
        return rec(desk['id'], 'other' if label == 'OTHER_DOMAIN' else 'failed', label, detail, computer, domain, os_kind)
    if got.get('joined') != '1':
        return rec(desk['id'], 'not_joined', 'NOT_JOINED', 'the guest is in no domain', computer, '', os_kind)
    if domain and domain.lower() != directory.config()['realm']:
        return rec(desk['id'], 'other', 'OTHER_DOMAIN', f'the guest is in another domain: {domain}', computer, domain, os_kind)
    if got.get('secure') == '0':
        return rec(desk['id'], 'failed', 'TRUST_BROKEN',
                   'in the domain, but the DC does not accept its computer account (secure channel) - joined under another '
                   'name? Leave the domain on the desktop, then join again', computer, domain, os_kind)
    if got.get('reboot') == '1':
        code_txt = 'RESTARTING' if got.get('restarting') == '1' else 'RESTART_NEEDED'
        note = 'joined; Windows applies it after a restart' + ('' if got.get('rdp_group') != '0' else
                                                                '; moavi-users not added to Remote Desktop Users yet')
        return rec(desk['id'], 'joined', code_txt, note, computer, domain or directory.config()['realm'], os_kind)
    return rec(desk['id'], 'joined', 'OK', '' if got.get('rdp_group') != '0' else 'moavi-users not permitted',
               computer, domain or directory.config()['realm'], os_kind)


@bp.route('/api/vlab/admin/desktops/<desktop_id>/domain-join', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def join_one(desktop_id):
    off = _off()
    if off:
        return off
    desk = store.get_desktop(desktop_id)
    if not desk:
        return _bad('Desktop not found', 404)
    restart = _body().get('restart') is True
    row = join_desktop(desk, restart=restart)
    if _needs_look(row) and directory.active():
        look_after_restart(desk['id'])
    log_audit(_user(), 'vlab.directory.join', f"{desk['vm_type']}/{desk['vmid']}: {row['state']} {row['code']}"
              + (' (restart)' if restart else ''), get_client_ip())
    return jsonify({'join': row})


@bp.route('/api/vlab/admin/desktops/<desktop_id>/domain-join/check', methods=['POST'])
@require_auth(perms=['vlab.pool.view'])
def check_one(desktop_id):
    off = _off()
    if off:
        return off
    desk = store.get_desktop(desktop_id)
    if not desk:
        return _bad('Desktop not found', 404)
    return jsonify({'join': join_desktop(desk, check_only=True)})


@bp.route('/api/vlab/admin/pools/<pool_id>/domain-join', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def join_pool(pool_id):
    """The pool's running desktops that are not joined yet, up to `limit` (default 10, at most
    20) in this request; `remaining` says how many are left for the next call."""
    off = _off()
    if off:
        return off
    if not store.get_pool(pool_id):
        return _bad('Pool not found', 404)
    data = _body()
    restart = data.get('restart') is True
    try:
        limit = max(1, min(20, int(data.get('limit') or POOL_JOIN_LIMIT)))
    except (TypeError, ValueError):
        return _bad('limit must be a number')
    j = directory.joins()
    todo = [d for d in store.list_desktops(pool_id) if (j.get(d['id']) or {}).get('state') != 'joined']
    done = []
    for d in todo[:limit]:
        r = join_desktop(d, restart=restart)
        if _needs_look(r):
            look_after_restart(d['id'])
        done.append(r)
    joined = sum(1 for r in done if r['state'] == 'joined')
    log_audit(_user(), 'vlab.directory.join', f"pool {pool_id}: {joined} of {len(done)} joined"
              + (' (restart)' if restart else ''), get_client_ip())
    return jsonify({'joins': done, 'joined': joined, 'remaining': max(0, len(todo) - len(done))})


# --- the automatic join --------------------------------------------------------------------------

AUTO_EVERY = 20
AUTO_PER_ROUND = 3
# the agent or the VM is not there yet, or the DC is away: ask again later
_WAIT_CODES = ('NOT_RUNNING', 'NO_AGENT', 'AGENT_ERROR', 'PENDING', 'NO_CLUSTER', 'UNREACHABLE', 'NO_SERVICE_ACCOUNT')
_auto_thread = None


def _signed_in(desk):
    return any(s.get('desktop_id') == desk['id'] for s in store.open_sessions())


def _age_days(iso):
    """Days since a store.now() time (UTC, with its offset). The engine's local clock is not UTC on a
    host with TZ set (Asia/Seoul: every queued desktop looked 9 hours older)."""
    try:
        then = datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return 0
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - then).total_seconds() / 86400


AFTER_RESTART = 'after_restart'   # queue reason: the look once the join's restart is done
AFTER_RESTART_WAIT = 180


def _needs_look(row):
    """A joined desktop whose restart was not looked at yet, or without moavi-users in Remote Desktop Users."""
    detail = row.get('detail') or ''
    return row.get('state') == 'joined' and (row.get('code') in ('RESTARTING', 'RESTART_NEEDED')
                                             or 'not added' in detail or 'not permitted' in detail)


def look_after_restart(desktop_id, delay=AFTER_RESTART_WAIT):
    """Look at a desktop once more after its join's restart (moavi-users into Remote Desktop Users)."""
    directory.enqueue(desktop_id, AFTER_RESTART)
    directory.autojoin_later(desktop_id, 0, delay)


def requeue_unconfirmed():
    """At engine start: desktops joined before the after-restart look existed (or whose look gave up)
    are looked at once more. Returns how many."""
    if not directory.active():
        return 0
    waiting = directory.autojoin_waiting()
    n = 0
    for did, row in directory.joins().items():
        if did not in waiting and _needs_look(row) and store.get_desktop(did):
            look_after_restart(did, 0)
            n += 1
    if n:
        logging.warning(f'[VLAB] automatic domain join: {n} joined desktop(s) looked at again after their restart')
    return n


def autojoin_round(limit=AUTO_PER_ROUND):
    """One pass over the queue (the thread below, and tests). Returns what it did."""
    done = {'joined': 0, 'waiting': 0, 'failed': 0, 'dropped': 0}
    if not directory.active():
        return done
    for row in directory.due_autojoins(limit):
        desk = store.get_desktop(row['desktop_id'])
        after = row['reason'] == AFTER_RESTART
        auto = bool(desk) and directory.auto_join_on(store.get_pool(desk['pool_id']))
        # the look after a restart also for a pool that joins by hand (the console's 도메인 가입)
        if not desk or desk.get('vm_type') != 'qemu' or not (auto or after):
            directory.autojoin_done(row['desktop_id'])
            done['dropped'] += 1
            continue
        prev = directory.join_of(desk['id']) or {}
        if prev.get('state') == 'joined' and row['reason'] == 'new':
            directory.autojoin_done(desk['id'])
            continue
        if not ha.confirm_step(f"automatic domain join of {desk['vm_type']}/{desk['vmid']}"):
            break
        r = join_desktop(desk, restart=auto and not _signed_in(desk))
        if after:
            # the look after the join's restart: moavi-users into Remote Desktop Users now that the domain
            # answers (the already-joined branch of the script); the desktop stays 'joined' meanwhile
            detail = r.get('detail') or ''
            missing = r['state'] == 'joined' and (r['code'] in ('RESTARTING', 'RESTART_NEEDED')
                                                  or 'not permitted' in detail or 'not added' in detail)
            if r['state'] == 'joined' and not missing:
                directory.autojoin_done(desk['id'])
                continue
            if r['state'] != 'joined' and r['code'] not in _WAIT_CODES:
                # TRUST_BROKEN (the domain account does not match), a failed join, another domain: said on the desktop
                directory.autojoin_done(desk['id'])
                done['failed'] += 1
                continue
            attempts = row['attempts'] + 1
            if r['state'] != 'joined':                 # restarting (no agent yet): the joined row stays as it was
                directory.record_join(desk['id'], 'joined', prev.get('code') or 'RESTARTING', prev.get('detail') or '',
                                      prev.get('computer') or '', prev.get('domain') or '', prev.get('os') or '')
            if attempts >= directory.AUTO_MAX_ATTEMPTS:
                cur = directory.join_of(desk['id']) or {}
                if cur.get('code') in ('RESTARTING', 'RESTART_NEEDED'):
                    # not looked at again by itself: the row says what is missing (the next engine start asks once more)
                    directory.record_join(desk['id'], 'joined', 'RESTART_NEEDED',
                                          'joined; not confirmed after the restart - moavi-users not added to Remote Desktop Users yet',
                                          cur.get('computer') or '', cur.get('domain') or '', cur.get('os') or '')
                directory.autojoin_done(desk['id'])
            else:
                directory.autojoin_later(desk['id'], attempts, min(60 * attempts, 600))
                done['waiting'] += 1
            continue
        if r['state'] == 'joined':
            if r['code'] in ('RESTARTING', 'RESTART_NEEDED'):
                # Windows takes the domain group only once the join applied (makus-vdi-01 on 192.168.0.55 stayed
                # without moavi-users in Remote Desktop Users): looked at again after the restart
                look_after_restart(desk['id'])
            else:
                directory.autojoin_done(desk['id'])
            done['joined'] += 1
            continue
        if r['code'] not in _WAIT_CODES:            # NOT_SYSPREPPED, JOIN_FAILED, NO_DNS, OTHER_DOMAIN, ...
            directory.autojoin_done(desk['id'])
            done['failed'] += 1
            continue
        off = r['code'] == 'NOT_RUNNING'
        from pegaprox.api import vlab_agentwatch
        # a hung agent on a running desktop: one clean restart (vlab_agentwatch, well within the tries below);
        # still silent after that restart: stop with the reason on the desktop
        if r['code'] == 'NO_AGENT' and vlab_agentwatch.silent(desk) == 'gave_up':
            directory.record_join(desk['id'], 'failed', 'AGENT_DOWN', vlab_agentwatch.AGENT_DOWN_TEXT,
                                  r.get('computer') or '', r.get('domain') or '', r.get('os') or '')
            directory.autojoin_done(desk['id'])
            done['failed'] += 1
            continue
        if r['code'] != 'NO_AGENT':
            vlab_agentwatch.answered(desk)
        attempts = row['attempts'] + (0 if off else 1)
        if attempts >= directory.AUTO_MAX_ATTEMPTS or (off and _age_days(row['since']) > directory.AUTO_WAIT_DAYS):
            directory.record_join(desk['id'], 'failed', 'GAVE_UP' if not off else 'NOT_RUNNING',
                                  f"automatic join stopped after {attempts} tries: {r['detail'] or r['code']}",
                                  r.get('computer') or '', r.get('domain') or '', r.get('os') or '')
            directory.autojoin_done(desk['id'])
            done['failed'] += 1
            continue
        directory.record_join(desk['id'], 'pending', r['code'], r['detail'] or 'waiting for the desktop',
                              r.get('computer') or '', r.get('domain') or '', r.get('os') or '')
        directory.autojoin_later(desk['id'], attempts, 300 if off else min(30 * 2 ** attempts, 600))
        done['waiting'] += 1
    return done


def _autojoin_loop():
    while True:
        try:
            if ha.is_active():
                autojoin_round()
        except Exception as e:
            logging.error(f'[VLAB] automatic domain join: {e}')
        time.sleep(AUTO_EVERY)


def start_autojoin_thread():
    global _auto_thread
    if _auto_thread is None or not _auto_thread.is_alive():
        try:
            requeue_unconfirmed()
        except Exception as e:
            logging.warning(f'[VLAB] automatic domain join: joined desktops not looked at again ({e.__class__.__name__})')
        _auto_thread = threading.Thread(target=_autojoin_loop, daemon=True, name='vlab-autojoin')
        _auto_thread.start()
