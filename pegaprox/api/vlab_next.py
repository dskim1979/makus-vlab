# -*- coding: utf-8 -*-
"""
MOAVI Desk - the next-phase screens of the console (docs/vlab-design.md 4-2, 7-3, 10-2..10-4).

Copyright (C) 2025-2026 PegaProx Team / MAKUS SYSTEMS - AGPL-3.0 (see LICENSE, NOTICE).

  GET    /api/vlab/admin/departments                     the department tree, member counts   vlab.pool.view
  POST   /api/vlab/admin/departments                     {name, parent_id?, sort?}            admin.users
  PUT    /api/vlab/admin/departments/<id>                rename / move                        admin.users
  DELETE /api/vlab/admin/departments/<id>                one without sub-departments          admin.users
  GET    /api/vlab/admin/departments/<id>/members        ?children=1 includes sub-departments  vlab.pool.view
  PUT    /api/vlab/admin/users/<username>/department     {department_id|null}                 admin.users

  POST   /api/vlab/admin/users                           {username, password, display_name?, email?, role?, department_id?, must_change_password?, expires_at?}  admin.users
  PUT    /api/vlab/admin/users/<username>                {display_name?, email?, role?, enabled?, department_id?, expires_at?}  admin.users
  DELETE /api/vlab/admin/users/<username>                                                     admin.users
  PUT    /api/vlab/admin/users/<username>/password       {password, must_change_password?}    admin.users
  DELETE /api/vlab/admin/users/<username>/2fa            clear the account's TOTP             admin.users
  GET    /api/vlab/admin/locked-users, DELETE .../<username>   sign-in lockouts            security.lockout.view / manage
  GET    /api/vlab/admin/permissions, /roles, /roles/templates  the permission grid and roles  signed in
  POST   /api/vlab/admin/roles, PUT/DELETE .../<id>, POST .../templates/<id>/apply   custom roles  admin.roles
  (thin wrappers over the core routes of pegaprox/api/users.py)

  GET    /api/vlab/signup/config                         is sign-up open, the departments, mail check, terms  public
  POST   /api/vlab/signup                                {username, password, display_name?, email?, department_id?, note?, terms_version?}  public
  GET    /api/vlab/admin/signups                         ?status=pending|approved|rejected (with email_verified)  admin.users
  POST   /api/vlab/admin/signups/<id>/approve            {expires_at?} makes the account (role user, portal only)  admin.users
  POST   /api/vlab/admin/signups/<id>/reject             {reason?}                            admin.users
  GET/PUT /api/vlab/admin/signup-settings                {enabled, verify_email, auto_domains, auto_role, auto_department_id,
                                                         auto_pool_ids, auto_expires_at}      admin.settings
  (mail verification, institution auto approval, password reset, bulk import, expiry and
  terms: pegaprox/api/vlab_accounts.py)

  GET/POST /api/vlab/admin/usb-devices, PUT/DELETE .../<id>   the USB device library       vlab.pool.view / manage
  GET/POST /api/vlab/admin/external-desktops, PUT/DELETE .../<id>   physical PCs over RDP   vlab.pool.view / manage
  GET    /api/vlab/me/external                           the caller's external desktops       vlab.desk
  GET    /api/vlab/me/external/<id>/rdp                  an .rdp file for it (via 보안 게이트웨이 when its RDP switch is on)  vlab.desk
  GET    /api/vlab/me/external/<id>/web                  browser RDP through 보안 게이트웨이 (Warpgate web UI link)  vlab.desk

  GET    /api/vlab/admin/golden-images                   with their versions (snapshots)      vlab.pool.view
  POST   /api/vlab/admin/golden-images                   {cluster_id, vmid, name?, notes?}    vlab.pool.manage
  DELETE /api/vlab/admin/golden-images/<id>              stop treating the VM as one (VM kept) vlab.pool.manage
  POST   /api/vlab/admin/golden-images/<id>/versions     {description?} a new version = snapshot gold-<time>  vlab.pool.manage
  PUT    /api/vlab/admin/golden-images/<id>/current      {version}                            vlab.pool.manage
  POST   /api/vlab/admin/golden-images/<id>/deploy       {pool_id, count, name_prefix, start_vmid?} full clones of the current version  vlab.pool.manage

  GET/POST /api/vlab/admin/boards, PUT/DELETE .../<id>   the board lab (JTAG cables)          vlab.pool.view / vlab.accel.manage
  POST   /api/vlab/admin/boards/<id>/attach              {desktop_id} USB passthrough (slot usb4), or a network
                                                       board's grant (hw_server/XVC/jtagd: no VM change)  vlab.accel.manage
  POST   /api/vlab/admin/boards/<id>/detach                                                    vlab.accel.manage
  GET    /api/vlab/me/boards                             boards lent to the caller, network ones with host:port  vlab.desk
  POST   /api/vlab/admin/boards/<id>/power               {action on|off|cycle} remote power hook (501 without a driver)  vlab.accel.manage
  GET/POST /api/vlab/admin/jtag-gateways, PUT/DELETE .../<id>   JTAG gateway VMs (hw_server / XVC / jtagd)  vlab.pool.view / vlab.accel.manage
  POST   /api/vlab/admin/jtag-gateways/<id>/passthrough, DELETE .../passthrough/<slot>   a cable (USB) or a PCIe USB controller on the gateway VM  vlab.accel.manage
  POST   /api/vlab/admin/jtag-gateways/<id>/discover   the cables the gateway sees (guest agent)  vlab.accel.manage
  POST   /api/vlab/admin/jtag-gateways/<id>/check      health now (VM running, ports answering)  vlab.accel.manage

  GET    /api/vlab/admin/buildfarm                       build farm pools: size, in use, load  vlab.pool.view

  GET/POST /api/vlab/admin/license-servers, PUT/DELETE .../<id>, POST .../<id>/check   licence servers  vlab.pool.view / vlab.accel.manage
  (their seats - lmstat per feature, holders, report - are in pegaprox/api/vlab_license.py; license_tick reads them)

  GET/PUT /api/vlab/admin/pools/<id>/grants          who may claim / use a pool (user, department, group)  vlab.pool.view / manage
  GET    /api/vlab/me/pools, POST .../<id>/claim, POST .../<id>/route   claim a desktop, route into a shared pool  vlab.desk
  POST   /api/vlab/admin/golden-images/<id>/rollout   desktops of an older version replaced by the current one  vlab.pool.manage
  GET/POST /api/vlab/me/build-jobs, POST .../<id>/cancel     the caller's build jobs                vlab.desk
  GET/POST /api/vlab/admin/build-jobs, POST .../<id>/cancel  every build job                        vlab.pool.view / manage
  GET    /api/vlab/admin/reports/cards                ?days=&format=csv card loans per card       vlab.report.view

  VM build (가상머신 > ISO · 이미지 관리, VM 만들기) - thin wrappers over the core routes; each needs
  vlab.pool.view (reads) or vlab.pool.manage (changes) besides the core permission named:
  GET    /api/vlab/admin/clusters/<id>/nodes/<node>/isos              ?storage=  the ISOs     storage.view
  POST   .../nodes/<node>/storage/<storage>/upload                    multipart file, node   storage.upload
  POST   .../nodes/<node>/storage/<storage>/download-url              {url, filename, checksum?}  storage.download
  DELETE .../nodes/<node>/storage/<storage>/isos/<volid>              ?node=                 storage.delete
  GET    .../nodes/<node>/tasks/<upid>                                download/upload/create progress  storage.view
  GET    .../nodes/<node>/networks                                    bridges for a new NIC  node.view
  GET    /api/vlab/admin/clusters/<id>/nextid                         the next free VMID     vm.create
  POST   .../nodes/<node>/vms                                         a new VM from an ISO   vm.create
  POST   /api/vlab/admin/clusters/<id>/vms/<vmid>/console             noVNC while installing vm.console
  POST   /api/vlab/admin/clusters/<id>/vms/<vmid>/template            make it a template     vm.template

  GET    /api/vlab/banners                            notices for the caller that run now     signed in
  GET    /api/vlab/admin/banners                      every notice (the core banner list)     admin.settings
  POST   /api/vlab/admin/banners                      {text, severity?, starts_at?, expires_at?, audience: all|admins}  admin.settings
  PUT    /api/vlab/admin/banners/<id>                 change it (fields left out stay)        admin.settings
  DELETE /api/vlab/admin/banners/<id>                 remove it                               admin.settings

  가상머신 > 데스크톱(VM) 관리 (thin wrappers over pegaprox/api/vms.py, see the block at the end):
  GET    /api/vlab/admin/desktops/<id>/vm                the VM config, bridges, storages, nodes to move to  vlab.pool.view
  PUT    /api/vlab/admin/desktops/<id>/vm/hardware       {cores?, sockets?, memory_mb?}       vlab.pool.manage
  POST   /api/vlab/admin/desktops/<id>/vm/disks          {storage, size_gb} a new disk        vlab.pool.manage
  POST   /api/vlab/admin/desktops/<id>/vm/disks/<disk>/resize   {grow_gb}                   vlab.pool.manage
  PUT    /api/vlab/admin/desktops/<id>/vm/networks/<net> {bridge, tag|null}                   vlab.pool.manage
  DELETE /api/vlab/admin/desktops/<id>/vm                {confirm_name, force?} VM deleted, out of the pool  vlab.pool.manage
  GET/POST /api/vlab/admin/desktops/<id>/snapshots, POST .../<name>/rollback, DELETE .../<name>  vlab.pool.view / manage
  POST   /api/vlab/admin/desktops/<id>/migrate           {target, online?} not with PCI/USB passthrough  vlab.pool.manage
  GET    /api/vlab/admin/desktops/<id>/task              ?upid= how its task is going         vlab.pool.view
  POST   /api/vlab/admin/desktops/<id>/template          shut down VM -> template, out of the pool  vlab.pool.manage
  POST   /api/vlab/admin/desktops/<id>/console           noVNC for support, audited           vlab.pool.manage

  운영 기본 (작업 진행 · 노드 유지보수 · Proxmox HA, the block at the end):
  GET    /api/vlab/tasks                                 ?cluster=&limit= running and recent Proxmox tasks: all of them
                                                         with vlab.pool.view, else the caller's own   signed in
  GET    /api/vlab/tasks/log                             ?cluster=&upid= its state and log, same scope  signed in
  GET    /api/vlab/admin/clusters/<id>/nodes/<node>/maintenance          its maintenance  vlab.pool.view + node.view
  GET    .../nodes/<node>/maintenance-preview            desktops and guests on it, room elsewhere, plan  + node.maintenance
  PUT    .../nodes/<node>/maintenance                    {enable, skip_evacuation?, migrate_templates?, relax_anti_affinity?}  vlab.pool.manage + node.maintenance
  POST   .../nodes/<node>/action                         {action: reboot|shutdown, confirm: <node>}  vlab.pool.manage + node.reboot
  GET    .../nodes/<node>/syslog, /sensors, /tasks       the node's log, sensors, task history   vlab.pool.view + node.view
  GET    /api/vlab/admin/clusters/<id>/ha                Proxmox HA resources, groups, quorum   vlab.pool.view + ha.view
  POST   .../ha/resources {vmid, state?, group?, ...}, DELETE .../ha/resources/<vmid>   vlab.pool.manage + ha.config
  POST   .../ha/groups {group, nodes, ...}, DELETE .../ha/groups/<group>               vlab.pool.manage + ha.config

  공유 저장소 (shared NAS storage, pegaprox/vlab/nas.py, the block at the end):
  GET    /api/vlab/admin/pools/<id>/storage              the setting (never the password), last results  vlab.pool.view
  PUT    /api/vlab/admin/pools/<id>/storage              {enabled, kind, server, share, ..., smb_password?}  vlab.pool.manage
  POST   /api/vlab/admin/pools/<id>/storage/check        {desktop_id?} apply it now on running VMs     vlab.pool.manage
  GET    /api/vlab/me/storage                            the caller's build folders                    vlab.desk
  (applied on connect, on a shared pool's routing and before a build job starts)
"""

import json as _json
import logging
import re
import shlex
import socket
import threading
import time
from datetime import datetime

from flask import Blueprint, jsonify, request

from pegaprox.api import vlab as core
from pegaprox.api import vlab_accounts as acct
from pegaprox.core import ha
from pegaprox.globals import cluster_managers
from pegaprox.utils.audit import get_client_ip, log_audit
from pegaprox.utils.auth import require_auth
from pegaprox.vlab import catalog, datasets, directory, envcat, nas, store

bp = Blueprint('vlab_next', __name__)

_bad = core._bad
_user = core._user


def _body():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def _text(data, key, limit, required=False):
    v = str(data.get(key) or '').strip()
    if required and not v:
        raise ValueError(f'{key} is required')
    if len(v) > limit:
        raise ValueError(f'{key}: at most {limit} characters')
    return v


def _int(data, key, lo, hi, default=None):
    v = data.get(key, default)
    if v in (None, ''):
        if default is None:
            raise ValueError(f'{key} is required')
        v = default
    try:
        v = int(v)
    except (TypeError, ValueError, OverflowError):   # OverflowError: Infinity, which JSON lets through
        raise ValueError(f'{key} must be a number')
    if not lo <= v <= hi:
        raise ValueError(f'{key} must be {lo} to {hi}')
    return v


_HOST = re.compile(r'^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$|^\[?[0-9A-Fa-f:]+\]?$')


def _host(data, key):
    v = _text(data, key, 253, required=True)
    if not _HOST.match(v):
        raise ValueError(f'{key} must be a host name or an IP address')
    return v.strip('[]')


def _tcp_probe(host, port, timeout=2.0):
    """Is something listening on host:port? Returns (ok, milliseconds, error)."""
    t0 = time.monotonic()
    try:
        with socket.create_connection((host, int(port)), timeout=timeout):
            return True, int((time.monotonic() - t0) * 1000), ''
    except OSError as e:
        return False, int((time.monotonic() - t0) * 1000), (e.strerror or e.__class__.__name__)[:120]


# --- departments -------------------------------------------------------------------------

@bp.route('/api/vlab/admin/departments', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def list_departments():
    return jsonify({'departments': catalog.list_departments()})


def _department_body(dep_id=None):
    data = _body()
    name = _text(data, 'name', 80, required=True)
    parent = str(data.get('parent_id') or '').strip() or None
    if parent:
        if not catalog.get_department(parent):
            raise ValueError('parent_id: no such department')
        if dep_id and parent in catalog.descendants(dep_id):
            raise ValueError('A department cannot move under itself')
    manager = None
    if 'manager' in data:
        from pegaprox.utils.auth import load_users
        manager = str(data.get('manager') or '').strip().lower()
        if manager and manager not in (load_users() or {}):
            raise ValueError('manager: no such user')
    return name, parent, _int(data, 'sort', 0, 10000, 0), manager


@bp.route('/api/vlab/admin/departments', methods=['POST'])
@require_auth(perms=['admin.users'])
def create_department():
    try:
        name, parent, sort, manager = _department_body()
    except ValueError as e:
        return _bad(str(e))
    dep = catalog.save_department(None, name, parent, sort, manager)
    log_audit(_user(), 'vlab.department.create', f"department '{name}'", get_client_ip())
    directory.after_departments()
    return jsonify({'department': dep}), 201


@bp.route('/api/vlab/admin/departments/<dep_id>', methods=['PUT'])
@require_auth(perms=['admin.users'])
def update_department(dep_id):
    if not catalog.get_department(dep_id):
        return _bad('Department not found', 404)
    try:
        name, parent, sort, manager = _department_body(dep_id)
    except ValueError as e:
        return _bad(str(e))
    dep = catalog.save_department(dep_id, name, parent, sort, manager)
    log_audit(_user(), 'vlab.department.update', f"department '{name}'", get_client_ip())
    directory.after_departments()
    return jsonify({'department': dep})


@bp.route('/api/vlab/admin/departments/<dep_id>', methods=['DELETE'])
@require_auth(perms=['admin.users'])
def delete_department(dep_id):
    dep = catalog.get_department(dep_id)
    if not dep:
        return _bad('Department not found', 404)
    if len(catalog.descendants(dep_id)) > 1:
        return _bad('Move or delete its sub-departments first', 409)
    catalog.delete_department(dep_id)
    log_audit(_user(), 'vlab.department.delete', f"department '{dep['name']}' (its members now belong to none)", get_client_ip())
    directory.after_departments()
    return jsonify({'success': True})


@bp.route('/api/vlab/admin/departments/<dep_id>/members', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def department_members(dep_id):
    if not catalog.get_department(dep_id):
        return _bad('Department not found', 404)
    ids = catalog.descendants(dep_id) if request.args.get('children') in ('1', 'true') else {dep_id}
    return jsonify({'members': catalog.members(ids)})


@bp.route('/api/vlab/admin/users/<username>/department', methods=['PUT'])
@require_auth(perms=['admin.users'])
def set_user_department(username):
    from pegaprox.utils.auth import load_users
    if username not in load_users():
        return _bad('User not found', 404)
    dep = str(_body().get('department_id') or '').strip() or None
    if dep and not catalog.get_department(dep):
        return _bad('department_id: no such department')
    catalog.set_department(username, dep)
    log_audit(_user(), 'vlab.department.member', f"{username} -> {dep or '(none)'}", get_client_ip())
    directory.after_change(username)
    return jsonify({'username': username, 'department_id': dep})


# --- accounts and roles (사용자 > 사용자 목록, 역할 관리) --------------------------------------
#
# The console speaks /api/vlab/* only (its README, 구조), and making, changing and deleting
# accounts, resetting a password or 2FA, unlocking and the custom roles were core routes
# (pegaprox/api/users.py). These wrappers stay thin: each accepts only the fields the
# console's forms have, refuses any other key - so the core never sees a tenant_id, a
# permission grant or portal_only on an account from here - and hands the request on to the
# core route, which keeps its own permission, tenant and outrank checks, the last-admin
# guard, the password policy, the session revocation and the audit. Two things the core does
# not do are added after it answers 200: the department (catalog) and "change the password
# at the next sign-in" (force_password_change, answered by the login as
# requires_password_change and cleared by /api/auth/change-password).

_USER_CREATE_KEYS = ('username', 'password', 'display_name', 'email', 'role', 'department_id', 'must_change_password', 'expires_at')
_USER_UPDATE_KEYS = ('display_name', 'email', 'role', 'enabled', 'department_id', 'expires_at')
_OURS = ('department_id', 'expires_at')    # kept here, not by the core route
_ROLE_KEYS = ('name', 'permissions', 'tenant_id')


def _only(data, allowed):
    extra = sorted(k for k in data if k not in allowed)
    if extra:
        raise ValueError('Not accepted here: ' + ', '.join(extra))
    for k in ('must_change_password', 'enabled'):
        if k in data and not isinstance(data[k], bool):
            raise ValueError(f'{k} must be true or false')
    for k in ('id', 'role_id', 'username', 'password', 'name', 'display_name', 'email', 'role', 'tenant_id'):
        if k in data and data[k] is not None and not isinstance(data[k], str):
            raise ValueError(f'{k} must be text')
    if 'permissions' in data and not (isinstance(data['permissions'], list)
                                      and all(isinstance(p, str) for p in data['permissions'])):
        raise ValueError('permissions must be a list of names')
    dep = data.get('department_id')
    if dep is not None and (not isinstance(dep, str) or (dep and not catalog.get_department(dep))):
        raise ValueError('department_id: no such department')
    if 'expires_at' in data:
        from pegaprox.vlab import accounts
        accounts.parse_day(data['expires_at'])


def _core_ok(resp):
    """The core route's answer as (ok, body)."""
    r = resp[0] if isinstance(resp, tuple) else resp
    status = resp[1] if isinstance(resp, tuple) and len(resp) > 1 else getattr(r, 'status_code', 200)
    try:
        body = r.get_json()
    except Exception:
        body = None
    return status == 200, body


def _force_password_change(username, on):
    from pegaprox.utils.auth import load_users, save_single_user
    rec = load_users().get(username)
    if rec is not None and bool(rec.get('force_password_change')) != on:
        rec['force_password_change'] = on
        save_single_user(username, rec)


@bp.route('/api/vlab/admin/users', methods=['POST'])
@require_auth(perms=['admin.users'])
def create_account():
    """{username, password, display_name?, email?, role?, department_id?, must_change_password?}"""
    from pegaprox.api import users as core_users
    data = _body()
    try:
        _only(data, _USER_CREATE_KEYS)
    except ValueError as e:
        return _bad(str(e))
    if data.get('expires_at') and (data.get('role') or 'user') == 'admin':
        return _bad('expires_at: an administrator account does not expire')
    # the bundled directory: the first password must be one the DC takes too
    if directory.eligible(str(data.get('username') or '').strip().lower(), {'role': data.get('role') or 'user', 'auth_source': 'local'}):
        why = directory.policy_error(data.get('password') or '', str(data.get('username') or '').strip().lower(),
                                     data.get('display_name') or '')
        if why:
            return jsonify({'error': why, 'code': 'PASSWORD_POLICY'}), 400
    resp = core_users.create_user()
    ok, body = _core_ok(resp)
    if not ok:
        return resp
    name = body['user']['username']
    if data.get('department_id'):
        catalog.set_department(name, data['department_id'])
    if data.get('must_change_password'):
        _force_password_change(name, True)
    exp = None
    if data.get('expires_at'):
        exp = (acct.apply_expiry(name, data['expires_at'], _user()) or {}).get('expires_at')
    # the bundled directory: the account and the password given here go there now (none kept)
    moved = directory.after_create(name, data.get('password') or '')
    return jsonify({'user': dict(body['user'], department_id=data.get('department_id') or None,
                                 must_change_password=bool(data.get('must_change_password')), expires_at=exp,
                                 directory=bool(moved))}), 201


@bp.route('/api/vlab/admin/users/<username>', methods=['PUT'])
@require_auth(perms=['admin.users'])
def update_account(username):
    """{display_name?, email?, role?, enabled?, department_id?} - a password goes to .../password"""
    from pegaprox.api import users as core_users
    username = username.lower()
    if username not in core._visible_users():
        return _bad('User not found', 404)
    data = _body()
    try:
        _only(data, _USER_UPDATE_KEYS)
    except ValueError as e:
        return _bad(str(e))
    if 'expires_at' in data:
        from pegaprox.utils.auth import load_users
        role = data.get('role') or ((load_users() or {}).get(username) or {}).get('role')
        if data['expires_at'] and role == 'admin':
            return _bad('expires_at: an administrator account does not expire')
    if any(k in data for k in _USER_UPDATE_KEYS if k not in _OURS):
        from pegaprox.utils.auth import load_users
        was = ((load_users() or {}).get(username) or {}).get('enabled', True) is not False
        resp = core_users.update_user(username)
        if not _core_ok(resp)[0]:
            return resp
        if isinstance(data.get('enabled'), bool) and data['enabled'] != was:
            from pegaprox.api.vlab_notices import account_security
            account_security(username, 'enabled' if data['enabled'] else 'disabled', _user())
            if not data['enabled']:
                from pegaprox.vlab import warpgate as wg
                wg.account_closed(username)      # its own SSH keys at the gateway reach nothing any more
    if 'department_id' in data:
        catalog.set_department(username, data['department_id'] or None)
        log_audit(_user(), 'vlab.department.member', f"{username} -> {data['department_id'] or '(none)'}", get_client_ip())
    if 'expires_at' in data:
        row = acct.apply_expiry(username, data['expires_at'], _user())
        log_audit(_user(), 'vlab.account.expiry', f"{username}: last day {row['expires_at'] if row else 'none'}", get_client_ip())
    directory.after_change(username)
    return jsonify({'success': True})


@bp.route('/api/vlab/admin/users/<username>', methods=['DELETE'])
@require_auth(perms=['admin.users'])
def delete_account(username):
    from pegaprox.api import users as core_users
    username = username.lower()
    if username not in core._visible_users():
        return _bad('User not found', 404)
    resp = core_users.delete_user(username)
    if _core_ok(resp)[0]:
        from pegaprox.vlab import accounts
        catalog.set_department(username, None)
        accounts.forget(username)
        from pegaprox.vlab import notices
        notices.forget_user(username)
        directory.after_delete(username)
        from pegaprox.vlab import warpgate as wg
        wg.account_closed(username, deleted=True)
    return resp


@bp.route('/api/vlab/admin/users/<username>/password', methods=['PUT'])
@require_auth(perms=['admin.users'])
def reset_account_password(username):
    """{password, must_change_password?} - every session and API token of the account ends"""
    from pegaprox.api import users as core_users
    username = username.lower()
    data = _body()
    try:
        _only(data, ('password', 'must_change_password'))
    except ValueError as e:
        return _bad(str(e))
    from pegaprox.utils.auth import load_users
    if directory.owns((load_users() or {}).get(username)) and directory.active():
        return _directory_password_reset(username, data)
    resp = core_users.admin_change_password(username)
    if _core_ok(resp)[0]:
        _force_password_change(username, bool(data.get('must_change_password')))
        if username != _user():
            from pegaprox.api.vlab_notices import account_security
            account_security(username, 'password', _user())
    return resp


def _directory_password_reset(username, data):
    """An admin's reset of a bundled-directory account: the core route's checks (visible,
    tenant, outrank, policy), then the DC's own password set - no hash is kept here."""
    from pegaprox.api import users as core_users
    from pegaprox.core.db import DEFAULT_TENANT_ID
    from pegaprox.utils.auth import (invalidate_all_user_sessions, load_users, revoke_user_api_tokens,
                                     validate_password_policy)
    from pegaprox.utils.realtime import invalidate_user_sse_tokens
    if username not in core._visible_users():
        return _bad('User not found', 404)
    rec = (load_users() or {}).get(username)
    ct = core_users._caller_tenant_or_none()
    if ct is not None and rec.get('tenant_id', DEFAULT_TENANT_ID) != ct:
        return _bad('Access denied: cannot change passwords for users in other tenants', 403)
    if not core_users._caller_can_manage_user(rec):
        return _bad('Access denied: target has privileges beyond your own', 403)
    password = str(data.get('password') or '')
    ok, why = validate_password_policy(password)
    if not ok:
        return _bad(why)
    try:
        directory.set_password(username, password, rec)
    except directory.DirectoryError as e:
        if e.code in ('PASSWORD_REFUSED', 'PASSWORD_POLICY'):
            return jsonify({'error': e.detail if e.code == 'PASSWORD_POLICY' else 'The directory refused the password', 'code': e.code, 'detail': e.detail}), 400
        return jsonify({'error': 'The directory cannot be reached - try again later', 'code': e.code}), 503
    sessions = invalidate_all_user_sessions(username)
    revoke_user_api_tokens(username)
    invalidate_user_sse_tokens(username)
    _force_password_change(username, bool(data.get('must_change_password')))
    log_audit(_user(), 'user.password_reset', f"Admin reset the directory password of {username} ({sessions} sessions invalidated)",
              get_client_ip())
    if username != _user():
        from pegaprox.api.vlab_notices import account_security
        account_security(username, 'password', _user())
    resp = jsonify({'success': True, 'message': f'Password for {username} changed', 'sessions_invalidated': sessions,
                    'relogin_required': username == _user()})
    if username == _user():
        resp.delete_cookie('session_id')
    return resp


@bp.route('/api/vlab/admin/users/<username>/2fa', methods=['DELETE'])
@require_auth(perms=['admin.users'])
def reset_account_2fa(username):
    from pegaprox.api import users as core_users
    resp = core_users.admin_disable_2fa(username)
    if _core_ok(resp)[0] and username.lower() != _user():
        from pegaprox.api.vlab_notices import account_security
        account_security(username.lower(), '2fa', _user())
    return resp


@bp.route('/api/vlab/admin/locked-users', methods=['GET'])
@require_auth(perms=['security.lockout.view'])
def locked_accounts():
    """Accounts locked after failed sign-ins: [{username, locked_until, remaining_seconds, attempt_count}]"""
    from pegaprox.api import users as core_users
    resp = core_users.get_locked_ips()
    ok, body = _core_ok(resp)
    if not ok:
        return resp
    return jsonify({'users': (body or {}).get('locked_users', [])})


@bp.route('/api/vlab/admin/locked-users/<username>', methods=['DELETE'])
@require_auth(perms=['security.lockout.manage'])
def unlock_account(username):
    from pegaprox.api import users as core_users
    return core_users.unlock_user(username)


@bp.route('/api/vlab/admin/permissions', methods=['GET'])
@require_auth()
def list_permissions():
    """[{permission, description, category, warning}] - the grid a role is ticked in"""
    from pegaprox.api import users as core_users
    return core_users.get_all_permissions()


@bp.route('/api/vlab/admin/roles', methods=['GET'])
@require_auth()
def list_roles():
    """Built-in and custom roles the caller may see: [{id, name, builtin, permissions, scope, tenant_id?}]"""
    from pegaprox.api import users as core_users
    return core_users.list_all_roles()


@bp.route('/api/vlab/admin/roles/templates', methods=['GET'])
@require_auth()
def list_role_templates():
    """[{id, name, description, permissions, permission_count}]"""
    from pegaprox.api import users as core_users
    return core_users.get_role_templates()


@bp.route('/api/vlab/admin/roles', methods=['POST'])
@require_auth(perms=['admin.roles'])
def create_role():
    """{id, name?, permissions[], tenant_id?}"""
    from pegaprox.api import users as core_users
    try:
        _only(_body(), _ROLE_KEYS + ('id',))
    except ValueError as e:
        return _bad(str(e))
    return core_users.create_custom_role()


@bp.route('/api/vlab/admin/roles/templates/<template_id>/apply', methods=['POST'])
@require_auth(perms=['admin.roles'])
def create_role_from_template(template_id):
    """{role_id?, name?, tenant_id?} - a new custom role with the template's permissions"""
    from pegaprox.api import users as core_users
    try:
        _only(_body(), ('role_id', 'name', 'tenant_id'))
    except ValueError as e:
        return _bad(str(e))
    return core_users.apply_role_template(template_id)


@bp.route('/api/vlab/admin/roles/<role_id>', methods=['PUT'])
@require_auth(perms=['admin.roles'])
def update_role(role_id):
    """{name?, permissions?, tenant_id?} - tenant_id says which tenant's role it is"""
    from pegaprox.api import users as core_users
    try:
        _only(_body(), _ROLE_KEYS)
    except ValueError as e:
        return _bad(str(e))
    return core_users.update_custom_role(role_id)


@bp.route('/api/vlab/admin/roles/<role_id>', methods=['DELETE'])
@require_auth(perms=['admin.roles'])
def delete_role(role_id):
    """?tenant_id= for a tenant's role; 409 with the holders while accounts still have it"""
    from pegaprox.api import users as core_users
    return core_users.delete_custom_role(role_id)


# --- sign-up requests --------------------------------------------------------------------

_SIGNUP_KEY = 'vlab_signup'
_USERNAME = re.compile(r'^[a-z0-9][a-z0-9._-]{2,31}$')
MAX_PENDING = 200
MAX_PENDING_PER_IP = 5


def _signup_settings():
    return acct.signup_settings()


@bp.route('/api/vlab/signup/config', methods=['GET'])
def signup_config():
    """For the sign-in screen: whether to offer 가입 신청, the departments to pick, whether
    the mail is checked, the institution domains approved at once, and the terms version."""
    s = _signup_settings()
    deps = [{'id': d['id'], 'name': d['name'], 'parent_id': d['parent_id']} for d in catalog.list_departments()] if s['enabled'] else []
    t = acct.terms_settings()
    out = {'enabled': s['enabled'], 'departments': deps}
    if s['enabled']:
        out['password_policy'] = directory.password_policy()
        out.update(verify_email=s['verify_email'], auto_domains=s['auto_domains'],
                   terms={'enabled': t['enabled'], 'version': t['version']})
    return jsonify(out)


@bp.route('/api/vlab/signup', methods=['POST'])
def signup():
    """Ask for an account. An admin approves it under 사용자 > 가입 심사; approving gives no
    desktop by itself (pool rights are separate)."""
    from pegaprox.utils.auth import hash_password, load_users, validate_password_policy
    if not _signup_settings()['enabled']:
        return _bad('Sign-up is closed on this server', 403)
    data = _body()
    username = str(data.get('username') or '').strip().lower()
    if not _USERNAME.match(username):
        return _bad('username: 3-32 lower-case letters, digits, ".", "_" or "-", starting with a letter or digit')
    password = str(data.get('password') or '')
    ok, why = validate_password_policy(password)
    if not ok:
        return _bad(why)
    try:
        display = _text(data, 'display_name', 80) or username
        email = _text(data, 'email', 120)
        note = _text(data, 'note', 300)
    except ValueError as e:
        return _bad(str(e))
    if email and not re.match(r'^[^@\s]+@[^@\s]+\.[^@\s]+$', email):
        return _bad('email is not valid')
    settings = _signup_settings()
    if settings['verify_email'] == 'required' and not email:
        return _bad('email: a mail address is needed to check it')
    terms = acct.terms_settings()
    if terms['enabled'] and str(data.get('terms_version') or '') != terms['version']:
        return jsonify({'error': 'Agree to the terms of use and the privacy policy', 'code': 'TERMS_REQUIRED',
                        'version': terms['version']}), 400
    dep = str(data.get('department_id') or '').strip() or None
    if dep and not catalog.get_department(dep):
        return _bad('department_id: no such department')
    if username in load_users() or catalog.pending_signup_for(username):
        return _bad('This username is taken or already waiting for review', 409)
    ip = get_client_ip() or ''
    if catalog.count_pending() >= MAX_PENDING:
        return _bad('Too many requests are waiting - try again later', 429)
    if ip and sum(1 for s in catalog.list_signups('pending') if s['client_ip'] == ip) >= MAX_PENDING_PER_IP:
        return _bad('Too many requests from this address are waiting', 429)
    req = None
    if directory.active() and directory.NAME.match(username):
        # the bundled directory: the password goes to a disabled directory account now and the
        # request keeps no hash of it; the review enables or deletes that account
        sid = store.new_id('sig')
        try:
            directory.signup_account(username, display, email, password, sid)
            req = catalog.add_signup(username, display, email, dep, note, directory.SIGNUP_SALT, '', ip, sid=sid)
        except directory.DirectoryError as e:
            if e.code == 'EXISTS':
                return _bad('This username is taken or already waiting for review', 409)
            if e.code in ('PASSWORD_REFUSED', 'PASSWORD_POLICY'):
                return _bad(e.detail if e.code == 'PASSWORD_POLICY' else 'The password was refused - choose another one')
            logging.warning(f'[VLAB] sign-up of {username}: bundled directory away ({e.code}), kept for the portal')
    if req is None:
        salt, pw_hash = hash_password(password)
        req = catalog.add_signup(username, display, email, dep, note, salt, pw_hash, ip)
    log_audit(username, 'vlab.signup.request', f"sign-up request {req['id']}", ip)
    from pegaprox.vlab import accounts
    if terms['enabled']:
        accounts.add_consent(username, terms['version'], 'signup', ip)
    verify = acct.after_signup(req)
    if verify != 'sent':
        # with a mail code to enter first, the administrators hear of it once it is checked
        from pegaprox.api.vlab_notices import signup_waiting
        signup_waiting(req)
    return jsonify({'request': {'id': req['id'], 'status': req['status'], 'verify': verify,
                                'auto': verify != 'none' and accounts.domain_matches(email, settings['auto_domains'])}}), 201


@bp.route('/api/vlab/admin/signups', methods=['GET'])
@require_auth(perms=['admin.users'])
def list_signups():
    status = request.args.get('status') or None
    if status and status not in ('pending', 'approved', 'rejected'):
        return _bad('status must be pending, approved or rejected')
    return jsonify({'signups': acct.signup_view(catalog.list_signups(status)), 'pending': catalog.count_pending(),
                    'verify_email': _signup_settings()['verify_email']})


@bp.route('/api/vlab/admin/signups/<sid>/approve', methods=['POST'])
@require_auth(perms=['admin.users'])
def approve_signup(sid):
    """{expires_at?}: the account's last day of use (사용 기한)."""
    from pegaprox.vlab import accounts
    req = catalog.get_signup(sid, with_secret=True)
    if not req:
        return _bad('Request not found', 404)
    if req['status'] != 'pending':
        return _bad(f"This request is already {req['status']}", 409)
    try:
        day = accounts.parse_day(_body().get('expires_at'))
    except ValueError as e:
        return _bad(str(e))
    err = acct.create_from_signup(req, _user(), expires_at=day.isoformat() if day else None)
    if err:
        return _bad(err, 409)
    out = acct.signup_view([catalog.get_signup(sid)])[0]
    log_audit(_user(), 'user.created', f"Approved sign-up of {req['username']} (role: user, portal only)"
              + (f', until {day.isoformat()}' if day else '') + ('' if out['email_verified'] else ', mail not verified'),
              get_client_ip())
    from pegaprox.api.vlab_notices import signup_answered
    signup_answered(req, True)
    return jsonify({'signup': out})


@bp.route('/api/vlab/admin/signups/<sid>/reject', methods=['POST'])
@require_auth(perms=['admin.users'])
def reject_signup(sid):
    req = catalog.get_signup(sid)
    if not req:
        return _bad('Request not found', 404)
    if req['status'] != 'pending':
        return _bad(f"This request is already {req['status']}", 409)
    try:
        reason = _text(_body(), 'reason', 200)
    except ValueError as e:
        return _bad(str(e))
    out = catalog.review_signup(sid, 'rejected', _user(), reason)
    directory.after_signup_rejected(req['username'])
    log_audit(_user(), 'vlab.signup.reject', f"sign-up of {req['username']} rejected" + (f': {reason}' if reason else ''), get_client_ip())
    from pegaprox.api.vlab_notices import signup_answered
    signup_answered(req, False, reason)
    return jsonify({'signup': out})


@bp.route('/api/vlab/admin/signup-settings', methods=['GET'])
@require_auth(perms=['admin.settings'])
def get_signup_settings():
    return jsonify({'signup': _signup_settings()})


@bp.route('/api/vlab/admin/signup-settings', methods=['PUT'])
@require_auth(perms=['admin.settings'])
def put_signup_settings():
    """Keys left out stay. auto_domains: mail of these domains (and their sub-domains), once
    verified, makes the account at once with auto_role, auto_department_id, auto_pool_ids
    and auto_expires_at; any other address waits for the review as before."""
    from pegaprox.api.helpers import load_server_settings, save_server_settings
    data = _body()
    try:
        new = acct.clean_signup_settings(data)
    except ValueError as e:
        return _bad(str(e))
    settings = load_server_settings() or {}
    settings[_SIGNUP_KEY] = new
    if not save_server_settings(settings):
        return _bad('Could not save the settings', 500)
    log_audit(_user(), 'vlab.signup.settings', f"sign-up {'open' if new['enabled'] else 'closed'}, mail check "
              f"{new['verify_email']}, auto domains {', '.join(new['auto_domains']) or '-'}", get_client_ip())
    return jsonify({'signup': _signup_settings()})


# --- USB device library ------------------------------------------------------------------

def _usb_body():
    data = _body()
    name = _text(data, 'name', 80, required=True)
    vid = str(data.get('vid') or '').strip().lower()
    pid = str(data.get('pid') or '').strip().lower()
    if not catalog.HEX4.match(vid):
        raise ValueError('vid must be 4 hex digits')
    if pid and not catalog.HEX4.match(pid):
        raise ValueError('pid must be 4 hex digits, or empty for every device of the vendor')
    cat = str(data.get('category') or 'other')
    if cat not in catalog.USB_CATEGORIES:
        raise ValueError('category must be one of ' + ', '.join(catalog.USB_CATEGORIES))
    return name, vid, pid, cat, _text(data, 'notes', 300)


def _usb_refs():
    """How many pools name each library entry in their USB policy (settings.usb.devices)."""
    refs = {}
    for p in store.list_pools():
        for uid in ((p.get('settings') or {}).get('usb') or {}).get('devices') or []:
            refs[uid] = refs.get(uid, 0) + 1
    return refs


@bp.route('/api/vlab/admin/usb-devices', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def list_usb_devices():
    refs = _usb_refs()
    return jsonify({'devices': [dict(d, pools=refs.get(d['id'], 0)) for d in catalog.list_usb_devices()],
                    'categories': list(catalog.USB_CATEGORIES)})


@bp.route('/api/vlab/admin/usb-devices', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def create_usb_device():
    try:
        name, vid, pid, cat, notes = _usb_body()
    except ValueError as e:
        return _bad(str(e))
    if catalog.usb_device_by_ids(vid, pid):
        return _bad(f'{vid}:{pid or "*"} is already in the library', 409)
    dev = catalog.save_usb_device(None, name, vid, pid, cat, notes)
    log_audit(_user(), 'vlab.usb.create', f"USB {vid}:{pid or '*'} '{name}'", get_client_ip())
    return jsonify({'device': dev}), 201


@bp.route('/api/vlab/admin/usb-devices/<uid>', methods=['PUT'])
@require_auth(perms=['vlab.pool.manage'])
def update_usb_device(uid):
    if not catalog.get_usb_device(uid):
        return _bad('Device not found', 404)
    try:
        name, vid, pid, cat, notes = _usb_body()
    except ValueError as e:
        return _bad(str(e))
    other = catalog.usb_device_by_ids(vid, pid)
    if other and other['id'] != uid:
        return _bad(f'{vid}:{pid or "*"} is already in the library', 409)
    dev = catalog.save_usb_device(uid, name, vid, pid, cat, notes)
    log_audit(_user(), 'vlab.usb.update', f"USB {vid}:{pid or '*'} '{name}'", get_client_ip())
    return jsonify({'device': dev})


@bp.route('/api/vlab/admin/usb-devices/<uid>', methods=['DELETE'])
@require_auth(perms=['vlab.pool.manage'])
def delete_usb_device(uid):
    dev = catalog.get_usb_device(uid)
    if not dev:
        return _bad('Device not found', 404)
    if _usb_refs().get(uid):
        return _bad('Pools still use this device in their USB policy', 409)
    catalog.delete_usb_device(uid)
    log_audit(_user(), 'vlab.usb.delete', f"USB {dev['vid']}:{dev['pid'] or '*'} '{dev['name']}'", get_client_ip())
    return jsonify({'success': True})


# --- external desktops -------------------------------------------------------------------

def _external_body():
    from pegaprox.utils.auth import load_users
    data = _body()
    user = str(data.get('assigned_user') or '').strip() or None
    if user and user not in load_users():
        raise ValueError('assigned_user: no such user')
    return (_text(data, 'name', 80, required=True), _host(data, 'address'), _int(data, 'port', 1, 65535, 3389),
            user, _text(data, 'notes', 300))


@bp.route('/api/vlab/admin/external-desktops', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def list_external():
    return jsonify({'desktops': catalog.list_external()})


@bp.route('/api/vlab/admin/external-desktops', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def create_external():
    try:
        args = _external_body()
    except ValueError as e:
        return _bad(str(e))
    ext = catalog.save_external(None, *args)
    log_audit(_user(), 'vlab.external.create', f"external desktop '{ext['name']}' {ext['address']}:{ext['port']} -> {ext['assigned_user'] or '-'}", get_client_ip())
    return jsonify({'desktop': ext}), 201


@bp.route('/api/vlab/admin/external-desktops/<eid>', methods=['PUT'])
@require_auth(perms=['vlab.pool.manage'])
def update_external(eid):
    old = catalog.get_external(eid)
    if not old:
        return _bad('External desktop not found', 404)
    try:
        args = _external_body()
    except ValueError as e:
        return _bad(str(e))
    ext = catalog.save_external(eid, *args)
    if old and old['assigned_user'] != ext['assigned_user']:
        _forget_warpgate(eid)
    log_audit(_user(), 'vlab.external.update', f"external desktop '{ext['name']}' -> {ext['assigned_user'] or '-'}", get_client_ip())
    return jsonify({'desktop': ext})


@bp.route('/api/vlab/admin/external-desktops/<eid>', methods=['DELETE'])
@require_auth(perms=['vlab.pool.manage'])
def delete_external(eid):
    ext = catalog.get_external(eid)
    if not ext:
        return _bad('External desktop not found', 404)
    catalog.delete_external(eid)
    _forget_warpgate(eid)
    log_audit(_user(), 'vlab.external.delete', f"external desktop '{ext['name']}'", get_client_ip())
    return jsonify({'success': True})


def _forget_warpgate(eid):
    """The external desktop's 보안 게이트웨이 target goes (best effort, pegaprox/vlab/warpgate.py)."""
    try:
        from pegaprox.vlab.warpgate import forget_desktop
        forget_desktop(eid)
    except Exception as e:
        logging.warning(f'[VLAB] Warpgate cleanup for {eid} skipped: {str(e)[:200]}')


@bp.route('/api/vlab/me/external', methods=['GET'])
@require_auth(perms=['vlab.desk'])
def my_external():
    return jsonify({'desktops': [{k: e[k] for k in ('id', 'name', 'address', 'port', 'notes')} for e in catalog.list_external(_user())]})


def rdp_redirects(pol):
    """The .rdp lines a pool policy sets (pegaprox/vlab/policy.py); None = an external desktop,
    whose own RDP host decides."""
    if pol is None:
        return ['redirectclipboard:i:1']
    devices = pol.get('rdp_route') == 'devices' and pol['usb_redirect']
    from pegaprox.vlab.policy import usb_blocked, usb_rdp_lines
    # USB 정책 also holds back the PC's printers and drives when it blocks printers / storage
    printers = pol['client_printers'] and not (devices and usb_blocked(pol, 'printer'))
    drives = pol['client_drives'] and not (devices and usb_blocked(pol, 'storage'))
    lines = [f"redirectclipboard:i:{1 if pol['clipboard'] == 'both' else 0}",
             f"redirectprinters:i:{1 if printers else 0}",
             f"drivestoredirect:s:{'*' if drives else ''}", 'redirectcomports:i:0']
    if devices:
        lines += usb_rdp_lines(pol)
    return lines


# the lines that let mstsc pick the codec and transport for the link it measures (RDP 8+: UDP
# with TCP as the fallback, H.264/AVC when the host offers it)
RDP_NETWORK = ('connection type:i:7', 'networkautodetect:i:1', 'bandwidthautodetect:i:1', 'autoreconnection enabled:i:1',
               'videoplaybackmode:i:1', 'compression:i:1')


def rdp_file(ext, username, pol=None):
    lines = [f"full address:s:{ext['address']}:{ext['port']}", f'username:s:{username}', 'prompt for credentials:i:1',
             'screen mode id:i:2', 'use multimon:i:1', *rdp_redirects(pol), 'audiomode:i:0', 'authentication level:i:2']
    if pol is not None:
        lines += RDP_NETWORK
    return '\r\n'.join(lines) + '\r\n'


@bp.route('/api/vlab/me/external/<eid>/rdp', methods=['GET'])
@require_auth(perms=['vlab.desk'])
def my_external_rdp(eid):
    ext = catalog.get_external(eid)
    if not ext or ext['assigned_user'] != _user():
        return _bad('External desktop not found', 404)
    safe = re.sub(r'[^A-Za-z0-9._-]+', '-', ext['name']).strip('-') or 'desktop'
    # 보안 게이트웨이 with its RDP switch on: the .rdp goes through Warpgate (a single-use ticket);
    # off: straight to the PC as before (pegaprox/api/vlab_warpgate.py)
    from pegaprox.api.vlab_warpgate import external_rdp_via_warpgate
    answer, err = external_rdp_via_warpgate(ext, _user())
    if err:
        return err
    if answer:
        return jsonify(dict(answer, filename=f'{safe}.rdp'))
    log_audit(_user(), 'vlab.external.connect', f"RDP file for '{ext['name']}'", get_client_ip())
    return jsonify({'filename': f'{safe}.rdp', 'rdp': rdp_file(ext, _user())})


# --- golden images -----------------------------------------------------------------------

GOLD_PREFIX = 'gold-'


def _versions(img):
    mgr = cluster_managers.get(img['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return None
    try:
        snaps = mgr.get_snapshots(img['node'], int(img['vmid']), img['vm_type']) or []
    except Exception:
        return None
    out = [{'name': s.get('name'), 'description': s.get('description') or '', 'time': s.get('snaptime')}
           for s in snaps if isinstance(s, dict) and str(s.get('name') or '').startswith(GOLD_PREFIX)]
    return sorted(out, key=lambda v: v['time'] or 0, reverse=True)


def _golden_ostype(img, live):
    """The image VM's OS type (win11, l26 ...) for the template list; '' when it cannot be read."""
    mgr = cluster_managers.get(img['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return ''
    try:
        r = mgr.get_vm_config(live.get('node') or img['node'], int(img['vmid']), img['vm_type'])
        raw = r.get('config', {}).get('raw') if isinstance(r, dict) and r.get('success') else None
        return str(raw.get('ostype') or '') if isinstance(raw, dict) else ''
    except Exception:
        return ''


def _golden_or_error(gid):
    img = catalog.get_golden(gid)
    if not img or not core._can_reach(img['cluster_id']):
        return None, _bad('Golden image not found', 404)
    return img, None


@bp.route('/api/vlab/admin/golden-images', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def list_golden():
    used = {}
    for p in store.list_pools():
        gid = (p.get('settings') or {}).get('golden_id')
        if gid:
            used.setdefault(gid, []).append(p['name'])
    out = []
    for img in catalog.list_golden():
        if not core._can_reach(img['cluster_id']):
            continue
        live = core._vm_states(img['cluster_id']).get(int(img['vmid'])) or {}
        have = catalog.desktop_versions(img['id'])
        outdated = {}
        for p in store.list_pools():
            if (p.get('settings') or {}).get('golden_id') == img['id']:
                outdated[p['id']] = {'pool': p['name'], 'total': 0, 'outdated': 0}
                for d in store.list_desktops(p['id']):
                    outdated[p['id']]['total'] += 1
                    outdated[p['id']]['outdated'] += 1 if have.get(d['id']) != img['current_version'] else 0
        out.append(dict(img, versions=_versions(img), status=live.get('status') or 'unknown', pools=used.get(img['id'], []),
                        rollout=[dict(v, pool_id=k) for k, v in outdated.items()], ostype=_golden_ostype(img, live)))
    return jsonify({'images': out})


@bp.route('/api/vlab/admin/golden-images', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def create_golden():
    data = _body()
    cluster_id = str(data.get('cluster_id') or '')
    if not core._can_reach(cluster_id):
        return _bad('Cluster not found', 404)
    try:
        vmid = _int(data, 'vmid', 100, 999999999)
        name = _text(data, 'name', 80)
        notes = _text(data, 'notes', 300)
    except ValueError as e:
        return _bad(str(e))
    vm = core._vm_states(cluster_id).get(vmid)
    if not vm:
        return _bad(f'Guest {vmid} not found on this cluster', 404)
    if vm.get('template'):
        return _bad('This guest is a template: use it from 템플릿 관리. A golden image is a normal VM you keep editing', 409)
    if (vm.get('type') or 'qemu') != 'qemu':
        return _bad('Golden images are virtual machines (QEMU) only')
    if catalog.golden_for_vm(cluster_id, vmid):
        return _bad('This VM is already a golden image', 409)
    if store.desktop_for_vm(cluster_id, vmid):
        return _bad('This VM is a desktop of a pool - take it out of the pool first', 409)
    img = catalog.add_golden(cluster_id, vm.get('node') or '', vmid, 'qemu', name or vm.get('name') or f'vm-{vmid}', notes, _user())
    log_audit(_user(), 'vlab.golden.create', f"golden image '{img['name']}' (qemu/{vmid})", get_client_ip())
    return jsonify({'image': img}), 201


@bp.route('/api/vlab/admin/golden-images/<gid>', methods=['DELETE'])
@require_auth(perms=['vlab.pool.manage'])
def delete_golden(gid):
    img, err = _golden_or_error(gid)
    if err:
        return err
    catalog.delete_golden(gid)
    envcat.delete(gid)
    log_audit(_user(), 'vlab.golden.delete', f"golden image '{img['name']}' (the VM and its snapshots are kept)", get_client_ip())
    return jsonify({'success': True})


@bp.route('/api/vlab/admin/golden-images/<gid>/versions', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def make_golden_version(gid):
    img, err = _golden_or_error(gid)
    if err:
        return err
    try:
        desc = _text(_body(), 'description', 200)
    except ValueError as e:
        return _bad(str(e))
    mgr = cluster_managers.get(img['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return _bad('Cluster not connected', 503)
    live = core._vm_states(img['cluster_id']).get(int(img['vmid'])) or {}
    node = live.get('node') or img['node']
    snap = GOLD_PREFIX + datetime.now().strftime('%Y%m%d-%H%M%S')
    r = mgr.create_snapshot(node, int(img['vmid']), img['vm_type'], snap, desc or 'MOAVI Desk golden image version')
    if not isinstance(r, dict) or not r.get('success'):
        return _bad(f"Snapshot failed: {str((r or {}).get('error') if isinstance(r, dict) else r)[:200]}", 502)
    img = catalog.set_golden(gid, current_version=snap, node=node)
    log_audit(_user(), 'vlab.golden.version', f"golden image '{img['name']}': new version {snap}", get_client_ip())
    return jsonify({'image': img, 'version': snap}), 201


@bp.route('/api/vlab/admin/golden-images/<gid>/current', methods=['PUT'])
@require_auth(perms=['vlab.pool.manage'])
def set_golden_current(gid):
    img, err = _golden_or_error(gid)
    if err:
        return err
    version = str(_body().get('version') or '')
    versions = _versions(img)
    if versions is None:
        return _bad('Cluster not connected', 503)
    if version not in {v['name'] for v in versions}:
        return _bad('No such version of this image', 404)
    img = catalog.set_golden(gid, current_version=version)
    log_audit(_user(), 'vlab.golden.current', f"golden image '{img['name']}': deploys {version}", get_client_ip())
    return jsonify({'image': img})


@bp.route('/api/vlab/admin/golden-images/<gid>/deploy', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def deploy_golden(gid):
    """Full clones of the image's current version into a pool (a golden image is a normal VM,
    so its clones cannot be linked). New desktops start 'provisioning', as template clones do."""
    from pegaprox.api.helpers import acting_user
    from pegaprox.utils.rbac import TenantRangeUnknown, tenant_vmid_range
    img, err = _golden_or_error(gid)
    if err:
        return err
    if not img['current_version']:
        return _bad('Make a version of the image first', 409)
    data = _body()
    pool, err = core._pool_or_error(str(data.get('pool_id') or ''))
    if err:
        return err
    if pool['cluster_id'] != img['cluster_id']:
        return _bad('The pool is on another cluster than the image', 409)
    try:
        count = _int(data, 'count', 1, core.MAX_CLONES, 1)
        start_vmid = _int(data, 'start_vmid', 0, 999999999, 0)
    except ValueError as e:
        return _bad(str(e))
    prefix = str(data.get('name_prefix') or '').strip()
    if not core._NAME_OK.match(prefix):
        return _bad('name_prefix: letters, digits and "-", starting with a letter or digit (DNS name rules)')
    mgr = cluster_managers.get(pool['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return _bad('Cluster not connected', 503)
    live = core._vm_states(pool['cluster_id'])
    node = (live.get(int(img['vmid'])) or {}).get('node') or img['node']
    try:
        tenant_range = tenant_vmid_range((acting_user() or {}).get('tenant_id') or 'default')
    except TenantRangeUnknown:
        return _bad('Tenant settings unavailable - nothing created', 503)
    if not start_vmid and not tenant_range[0]:
        nxt = mgr.get_next_vmid()
        if isinstance(nxt, dict) and nxt.get('success'):
            start_vmid = int(nxt.get('vmid') or 0)
    vmids = core._free_vmids(pool['cluster_id'], count, start_vmid, tenant_range, live)
    if len(vmids) < count:
        return _bad(f'Only {len(vmids)} free VMIDs in range for {count} desktops', 409)
    taken = {d['name'] for d in store.list_desktops(pool['id'])}
    names, n = [], 1
    while len(names) < count:
        cand = f'{prefix}-{n:02d}'
        if cand not in taken:
            names.append(cand)
        n += 1
    created, failure = [], None
    for vmid, name in zip(vmids, names):
        r = mgr.clone_vm(node, int(img['vmid']), 'qemu', vmid, name=name, full=True, snapname=img['current_version'],
                         description=f"MOAVI Desk pool '{pool['name']}' from golden image '{img['name']}' {img['current_version']}")
        if not isinstance(r, dict) or not r.get('success'):
            failure = {'vmid': vmid, 'name': name, 'error': str((r or {}).get('error') if isinstance(r, dict) else r)[:300]}
            break
        desk = store.add_desktop(pool, node, vmid, name, 'qemu', state='provisioning')
        catalog.set_desktop_version(desk['id'], gid, img['current_version'])
        created.append({'id': desk['id'], 'vmid': vmid, 'name': name, 'task': r.get('data')})
    if created and (pool.get('settings') or {}).get('golden_id') != gid:
        store.set_pool_settings(pool['id'], dict(pool.get('settings') or {}, golden_id=gid))
    log_audit(_user(), 'vlab.golden.deploy', f"{len(created)}/{count} from golden image '{img['name']}' {img['current_version']} into pool '{pool['name']}'"
              + (f" - stopped at {failure['vmid']}: {failure['error'][:120]}" if failure else ''), get_client_ip())
    return jsonify({'created': created, 'failed': failure}), (201 if not failure else (207 if created else 502))


# --- board lab ---------------------------------------------------------------------------

BOARD_SLOT = 'usb4'     # the slot MOAVI Desk owns on a desktop VM (usb0-3 stay the admin's)
_USB_ID = re.compile(r'^([0-9a-f]{4}:[0-9a-f]{4}|\d+-\d+(\.\d+)*)$')
_HOSTRE = re.compile(r'^[A-Za-z0-9._-]+$')     # hostname or IPv4; the cable host reached over TCP
# network JTAG servers the researcher's tool dials: Xilinx hw_server (3121) / Xilinx Virtual Cable,
# Intel Quartus jtagd (1309). The port the board is shared on is whatever the server listens on.
BOARD_PROTOCOLS = {'hw_server': 3121, 'xvc': 2542, 'quartus': 1309}
_SERIAL = re.compile(r'^[A-Za-z0-9._-]{1,64}$')     # a JTAG cable serial (Digilent 210251A08870, ...)


def _port_of(data, key, default=None, required=False):
    v = data.get(key)
    if v in (None, ''):
        if required:
            raise ValueError(f'{key}: 1-65535')
        return default
    try:
        v = int(v)
    except (TypeError, ValueError):
        raise ValueError(f'{key}: 1-65535')
    if not (1 <= v <= 65535):
        raise ValueError(f'{key}: 1-65535')
    return v


def _board_body(bid=None):
    """(name, cluster_id, node, usb, kind, notes, target, host, port, protocol, label, gateway_id,
    cable_serial, uart_port, power) in catalog.save_board's order."""
    data = _body()
    cluster_id = str(data.get('cluster_id') or '')
    if not core._can_reach(cluster_id):
        raise LookupError('Cluster not found')
    target = str(data.get('target') or 'usb').strip().lower()
    if target not in ('usb', 'network'):
        raise ValueError("target: 'usb' or 'network'")
    name = _text(data, 'name', 80, required=True)
    kind, notes = _text(data, 'kind', 80), _text(data, 'notes', 300)
    power = data.get('power') or ''
    if power:
        if not isinstance(power, dict) or not str(power.get('driver') or '').strip() or len(_json.dumps(power)) > 1000:
            raise ValueError('power: {"driver": "<name>", ...} (the remote power hook, see pegaprox/vlab/jtag_gw.py)')
        power = _json.dumps(power, ensure_ascii=False)
    if target == 'usb':
        usb = str(data.get('usb') or '').strip().lower()
        if not _USB_ID.match(usb):
            raise ValueError('usb: vendor:product (03fd:0008) or a port path (1-2.3)')
        node = _text(data, 'node', 64, required=True)
        return name, cluster_id, node, usb, kind, notes, 'usb', '', None, '', '', '', '', None, power
    protocol = str(data.get('protocol') or 'hw_server').strip().lower()
    if protocol not in BOARD_PROTOCOLS:
        raise ValueError('protocol: hw_server, xvc or quartus')
    label = _text(data, 'label', 80)
    uart_port = _port_of(data, 'uart_port')
    gateway_id = str(data.get('gateway_id') or '').strip()
    serial = str(data.get('cable_serial') or '').strip()
    if serial and not _SERIAL.match(serial):
        raise ValueError('cable_serial: the cable serial number (letters, digits, - _ .)')
    if gateway_id:
        # on a JTAG gateway VM: hw_server / jtagd ports are the gateway's; an XVC board has its own
        # XVC server port on the gateway. hw_server boards are told apart by the cable serial.
        gw = catalog.get_jtag_gateway(gateway_id)
        if not gw or gw['cluster_id'] != cluster_id:
            raise LookupError('JTAG gateway not found on that cluster')
        if protocol == 'hw_server' and not serial:
            raise ValueError('cable_serial: hw_server serves every cable of the gateway - say which one is this board')
        port = _port_of(data, 'port', BOARD_PROTOCOLS['xvc']) if protocol == 'xvc' else None
        for o in catalog.boards_on_gateway(gateway_id):
            if o['id'] == bid:
                continue
            if serial and (o.get('cable_serial') or '') == serial:
                raise ValueError(f"cable_serial: cable {serial} is board '{o['name']}' already - one cable, one board")
            if port and o.get('protocol') == 'xvc' and o.get('port') == port:
                raise ValueError(f"port: XVC port {port} of this gateway is board '{o['name']}' already")
            if uart_port and o.get('uart_port') == uart_port:
                raise ValueError(f"uart_port: {uart_port} of this gateway is board '{o['name']}' already")
        return name, cluster_id, '', '', kind, notes, 'network', '', port, protocol, label, gateway_id, serial, uart_port, power
    host = str(data.get('host') or '').strip()
    if not host or not _HOSTRE.match(host) or len(host) > 255:
        raise ValueError('host: the cable host MOAVI Desk VMs reach over the network (or pick a JTAG gateway)')
    port = _port_of(data, 'port', BOARD_PROTOCOLS[protocol])
    # a network board has no usb id and no node (it is reached by host, not plugged into one)
    return name, cluster_id, '', '', kind, notes, 'network', host, port, protocol, label, '', serial, uart_port, power


def _board_addr(b, gw=None):
    """(host, port) a network board is dialled at: the gateway's for a gateway board."""
    proto = b.get('protocol') or 'hw_server'
    if b.get('gateway_id'):
        gw = gw or catalog.get_jtag_gateway(b['gateway_id']) or {}
        port = b.get('port') if proto == 'xvc' else gw.get('jtagd_port') if proto == 'quartus' else gw.get('hw_port')
        return gw.get('host') or '', port
    return b.get('host') or '', b.get('port')


def _board_conn(b, gw=None):
    """Connection info a researcher's tool dials for a network board: host:port, the cable serial,
    the board's UART and a short how-to per protocol. None for a USB board (that one goes through
    the desktop VM)."""
    if (b.get('target') or 'usb') != 'network':
        return None
    proto = b.get('protocol') or 'hw_server'
    host, port = _board_addr(b, gw)
    serial = b.get('cable_serial') or ''
    endpoint = f"{host}:{port}" if port else host
    pick = f" Then open the cable {serial} (target */xilinx_tcf/*/{serial})." if serial else ''
    how = {
        'hw_server': 'Vivado Hardware Manager > Open Target > Open New Target > Remote server: '
                     f'{endpoint} (hw_server).{pick} Or: connect_hw_server -url {endpoint}',
        'xvc': f'Vivado Hardware Manager > Open New Target > Add Xilinx Virtual Cable (XVC): {endpoint}. '
               f'Or: open_hw_target -xvc_url {endpoint}',
        'quartus': f'Quartus Programmer > Hardware Setup > JTAG Settings > Add Server: {host} (jtagd {endpoint}).'
                   + (f' Then pick the cable {serial}.' if serial else '')
                   + f' Or: jtagconfig --addserver {host} <password>  (the cable host ran jtagconfig --enableremote).',
    }
    tcl = {'hw_server': [f'connect_hw_server -url {endpoint}']
                        + ([f'open_hw_target [lindex [get_hw_targets */{serial}] 0]'] if serial else ['open_hw_target']),
           'xvc': ['connect_hw_server', f'open_hw_target -xvc_url {endpoint}'],
           'quartus': [f'jtagconfig --addserver {host} <password>', 'jtagconfig']}
    return {'target': 'network', 'protocol': proto, 'host': host, 'port': port, 'endpoint': endpoint,
            'label': b.get('label') or '', 'cable_serial': serial, 'gateway_id': b.get('gateway_id') or '',
            'uart': f"{host}:{b['uart_port']}" if b.get('uart_port') and host else '',
            'tcl': tcl.get(proto, []), 'howto': how.get(proto, '')}


def _jtag_gateway_state(gw):
    """'up' | 'down' | 'unknown' (never checked) for a gateway row."""
    if not gw:
        return 'unknown'
    return 'unknown' if gw.get('last_ok') is None else ('up' if gw['last_ok'] else 'down')


def _board_view(b, gws=None):
    """A board for the lists: its desktop, connection, gateway and whether it can be lent now."""
    gw = (gws or {}).get(b.get('gateway_id')) if gws is not None else catalog.get_jtag_gateway(b.get('gateway_id'))
    desk = store.get_desktop(b['attached_desktop']) if b['attached_desktop'] else None
    state = _jtag_gateway_state(gw) if b.get('gateway_id') else None
    return dict(b, desktop=({'id': desk['id'], 'name': desk['name'], 'assigned_user': desk['assigned_user']} if desk else None),
                connection=_board_conn(b, gw),
                gateway=({'id': gw['id'], 'name': gw['name'], 'state': state} if gw else None),
                available=state != 'down')


@bp.route('/api/vlab/admin/boards', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def list_boards():
    gws = {g['id']: g for g in catalog.list_jtag_gateways()}
    out = [_board_view(b, gws) for b in catalog.list_boards() if core._can_reach(b['cluster_id'])]
    return jsonify({'boards': out, 'slot': BOARD_SLOT, 'protocols': BOARD_PROTOCOLS})


def _board_where(b):
    """'usb 03fd:0008' or 'network hw_server host:3121 cable X' for audit lines"""
    if (b.get('target') or 'usb') == 'network':
        host, port = _board_addr(b)
        return f"network {b.get('protocol')} {host}:{port}" + (f" cable {b['cable_serial']}" if b.get('cable_serial') else '')
    return f"usb {b['usb']}"


@bp.route('/api/vlab/admin/boards', methods=['POST'])
@require_auth(perms=['vlab.accel.manage'])
def create_board():
    try:
        args = _board_body()
    except LookupError as e:
        return _bad(str(e), 404)
    except ValueError as e:
        return _bad(str(e))
    b = catalog.save_board(None, *args)
    log_audit(_user(), 'vlab.board.create', f"board '{b['name']}' {b['node'] or '-'} {_board_where(b)}", get_client_ip())
    return jsonify({'board': b}), 201


@bp.route('/api/vlab/admin/boards/<bid>', methods=['PUT'])
@require_auth(perms=['vlab.accel.manage'])
def update_board(bid):
    old = catalog.get_board(bid)
    if not old or not core._can_reach(old['cluster_id']):
        return _bad('Board not found', 404)
    if old['attached_desktop']:
        return _bad('Detach the board before changing it', 409)
    try:
        args = _board_body(bid)
    except LookupError as e:
        return _bad(str(e), 404)
    except ValueError as e:
        return _bad(str(e))
    b = catalog.save_board(bid, *args)
    log_audit(_user(), 'vlab.board.update', f"board '{b['name']}'", get_client_ip())
    return jsonify({'board': b})


@bp.route('/api/vlab/admin/boards/<bid>', methods=['DELETE'])
@require_auth(perms=['vlab.accel.manage'])
def delete_board(bid):
    b = catalog.get_board(bid)
    if not b or not core._can_reach(b['cluster_id']):
        return _bad('Board not found', 404)
    if b['attached_desktop']:
        return _bad('Detach the board first', 409)
    catalog.delete_board(bid)
    log_audit(_user(), 'vlab.board.delete', f"board '{b['name']}'", get_client_ip())
    return jsonify({'success': True})


@bp.route('/api/vlab/admin/boards/<bid>/attach', methods=['POST'])
@require_auth(perms=['vlab.accel.manage'])
def attach_board(bid):
    """Pass the board's USB device through to a desktop VM (slot usb4). The desktop must run
    on the node the board is plugged into."""
    b = catalog.get_board(bid)
    if not b or not core._can_reach(b['cluster_id']):
        return _bad('Board not found', 404)
    if b['attached_desktop']:
        return _bad('The board is attached already - detach it first', 409)
    data = _body()
    desk = store.get_desktop(str(data.get('desktop_id') or ''))
    if not desk or desk['cluster_id'] != b['cluster_id']:
        return _bad('Desktop not found on the board\'s cluster', 404)
    lease_user = str(data.get('lease_user') or '').strip() or (desk['assigned_user'] or '')
    lease_until = str(data.get('lease_until') or '').strip() or None
    if lease_until:
        try:
            if datetime.fromisoformat(lease_until[:16]) <= datetime.now():
                return _bad('lease_until must be in the future')
            lease_until = lease_until[:16]
        except ValueError:
            return _bad('lease_until must look like 2026-10-20T18:00')
    out, err = lend_board(b, desk, _user(), lease_user, lease_until)
    if err:
        return _bad(err[0], err[1])
    return jsonify({'board': out, 'connection': _board_conn(out)})


def lend_board(b, desk, by, lease_user, lease_until, ip=None):
    """Attach board b to the desktop (it must run on the board's node), lent to lease_user until
    lease_until (local 'YYYY-MM-DDTHH:MM', or None). (board, None) or (None, (message, status)).

    A network board (hw_server / XVC / jtagd) changes nothing on the VM: the grant is recorded
    and the researcher's tool dials host:port from inside the desktop, over any display protocol.
    The desktop must be able to reach the cable host's port (deploy firewall; see the README)."""
    if (b.get('target') or 'usb') == 'network':
        if b.get('gateway_id'):
            gw = catalog.get_jtag_gateway(b['gateway_id'])
            if not gw:
                return None, ("The board's JTAG gateway is gone - register it again", 409)
            if _jtag_gateway_state(gw) == 'down':
                return None, (f"The JTAG gateway {gw['name']} is down (VM stopped or hw_server not answering) - the board cannot be lent now", 409)
        # one cable, one person: the same cable may be registered once, but say no here as well
        if b.get('cable_serial') and any(o['id'] != b['id'] and o.get('attached_desktop') and o.get('cable_serial') == b['cable_serial']
                                         and (o.get('gateway_id') or o.get('host')) == (b.get('gateway_id') or b.get('host'))
                                         for o in catalog.list_boards()):
            return None, (f"Cable {b['cable_serial']} is lent already", 409)
        b = catalog.set_board_attachment(b['id'], desk['id'], desk['vmid'], by, lease_user, lease_until)
        log_audit(by, 'vlab.board.attach', f"board '{b['name']}' {_board_where(b)} -> {desk['name']} ({desk['vm_type']}/{desk['vmid']})"
                  + (f", lent to {lease_user} until {lease_until}" if lease_until else ''), ip if ip is not None else get_client_ip())
        from pegaprox.api.vlab_notices import board_lent
        board_lent(b, desk['name'], lease_user, lease_until)
        return b, None
    if desk['vm_type'] != 'qemu':
        return None, ('USB passthrough needs a virtual machine (QEMU)', 400)
    live = core._vm_states(desk['cluster_id']).get(int(desk['vmid'])) or {}
    node = live.get('node') or desk['node']
    if node != b['node']:
        return None, (f"The desktop runs on {node}, the board is on {b['node']} - move the desktop first", 409)
    # only USB boards take the slot; network boards held by the same desktop do not count
    if any(o['attached_vmid'] == int(desk['vmid']) and o['cluster_id'] == desk['cluster_id']
           and (o.get('target') or 'usb') == 'usb' for o in catalog.list_boards()):
        return None, ('Another board is attached to this desktop', 409)
    mgr = cluster_managers.get(desk['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return None, ('Cluster not connected', 503)
    r = mgr.update_vm_config(node, int(desk['vmid']), 'qemu', {BOARD_SLOT: f"host={b['usb']}"})
    if not isinstance(r, dict) or not r.get('success'):
        return None, (f"Could not attach: {str((r or {}).get('error') if isinstance(r, dict) else r)[:200]}", 502)
    b = catalog.set_board_attachment(b['id'], desk['id'], desk['vmid'], by, lease_user, lease_until)
    log_audit(by, 'vlab.board.attach', f"board '{b['name']}' {_board_where(b)} -> {desk['name']} (qemu/{desk['vmid']})"
              + (f", lent to {lease_user} until {lease_until}" if lease_until else ''), ip if ip is not None else get_client_ip())
    from pegaprox.api.vlab_notices import board_lent
    board_lent(b, desk['name'], lease_user, lease_until)
    return b, None


@bp.route('/api/vlab/admin/boards/<bid>/detach', methods=['POST'])
@require_auth(perms=['vlab.accel.manage'])
def detach_board(bid):
    b = catalog.get_board(bid)
    if not b or not core._can_reach(b['cluster_id']):
        return _bad('Board not found', 404)
    if not b['attached_desktop']:
        return _bad('The board is not attached', 409)
    desk = store.get_desktop(b['attached_desktop'])
    if desk and (b.get('target') or 'usb') == 'usb':     # a network board left the VM config alone
        mgr = cluster_managers.get(desk['cluster_id'])
        if not mgr or not getattr(mgr, 'is_connected', False):
            return _bad('Cluster not connected', 503)
        live = core._vm_states(desk['cluster_id']).get(int(desk['vmid'])) or {}
        r = mgr.update_vm_config(live.get('node') or desk['node'], int(desk['vmid']), 'qemu', {'delete': BOARD_SLOT})
        if not isinstance(r, dict) or not r.get('success'):
            return _bad(f"Could not detach: {str((r or {}).get('error') if isinstance(r, dict) else r)[:200]}", 502)
    lent_to = b.get('lease_user') or ''
    b = catalog.set_board_attachment(bid, None, None, '')
    log_audit(_user(), 'vlab.board.detach', f"board '{b['name']}' from {desk['name'] if desk else 'a removed desktop'}", get_client_ip())
    if lent_to and lent_to != _user():
        from pegaprox.api.vlab_notices import board_returned
        board_returned(b, lent_to, by=_user())
    return jsonify({'board': b})


@bp.route('/api/vlab/me/boards', methods=['GET'])
@require_auth(perms=['vlab.desk'])
def my_boards():
    """Boards lent to the caller. A network board carries its connection (host:port, protocol and
    a how-to): the researcher opens Vivado / Quartus inside the desktop and dials it, so it works
    over RDP, Warpgate or SPICE alike. A USB board is on the desktop already (connection None)."""
    me = _user()
    out = []
    for b in catalog.list_boards():
        if not b.get('attached_desktop') or not core._can_reach(b['cluster_id']):
            continue
        desk = store.get_desktop(b['attached_desktop'])
        if (b.get('lease_user') or (desk or {}).get('assigned_user')) != me:
            continue
        v = _board_view(b)
        out.append({'id': b['id'], 'name': b['name'], 'kind': b.get('kind') or '', 'target': b.get('target') or 'usb',
                    'desktop': ({'id': desk['id'], 'name': desk['name']} if desk else None),
                    'lease_until': b.get('lease_until'), 'connection': v['connection'], 'available': v['available'],
                    'gateway': ({'name': v['gateway']['name'], 'state': v['gateway']['state']} if v['gateway'] else None)})
    return jsonify({'boards': out})


@bp.route('/api/vlab/admin/boards/<bid>/power', methods=['POST'])
@require_auth(perms=['vlab.accel.manage'])
def board_power(bid):
    """Remote power for a board (smart PDU / relay): {action: on|off|cycle}. An extension point -
    answers 501 until a driver is registered (pegaprox/vlab/jtag_gw.py register_power_driver)."""
    from pegaprox.vlab import jtag_gw
    b = catalog.get_board(bid)
    if not b or not core._can_reach(b['cluster_id']):
        return _bad('Board not found', 404)
    action = str(_body().get('action') or '')
    if action not in jtag_gw.POWER_ACTIONS:
        return _bad('action: on, off or cycle')
    try:
        cfg = _json.loads(b.get('power') or '{}') or {}
    except ValueError:
        cfg = {}
    ok, why = jtag_gw.power(b, action, cfg)
    if why == 'NO_DRIVER':
        return _bad('No remote power driver for this board (see docs/board-lab-network-jtag.md)', 501)
    if not ok:
        return _bad(f'Power {action} failed: {why}', 502)
    log_audit(_user(), 'vlab.board.power', f"board '{b['name']}' power {action}", get_client_ip())
    return jsonify({'success': True})


# --- JTAG gateway VMs (board lab, network target) -----------------------------------------
#
# A gateway VM holds many JTAG cables (USB devices or a whole PCIe USB controller passed through)
# and runs hw_server / XVC / jtagd. It relays programming and debug traffic only - it does not
# build. Researchers' desktops reach it over the network and pick their cable by serial number.

GATEWAY_EVERY = 120          # seconds between health checks of the gateways (the minute loop)
_gateway_last = [0.0]


def _jtag_gateway_body():
    data = _body()
    cluster_id = str(data.get('cluster_id') or '')
    if not core._can_reach(cluster_id):
        raise LookupError('Cluster not found')
    host = str(data.get('host') or '').strip()
    if not host or not _HOSTRE.match(host) or len(host) > 255:
        raise ValueError('host: the address desktops dial the gateway at (name or IP)')
    vmid = data.get('vmid')
    try:
        vmid = int(vmid) if vmid not in (None, '') else None
    except (TypeError, ValueError):
        raise ValueError('vmid: the gateway VM id')
    if vmid is not None and not (100 <= vmid <= 999999999):
        raise ValueError('vmid: the gateway VM id')
    return (_text(data, 'name', 80, required=True), cluster_id, vmid, host,
            _port_of(data, 'hw_port', BOARD_PROTOCOLS['hw_server']), _port_of(data, 'jtagd_port', BOARD_PROTOCOLS['quartus']),
            _text(data, 'notes', 300))


def _jtag_gateway_view(g, states=None):
    states = states if states is not None else core._vm_states(g['cluster_id'])
    live = states.get(int(g['vmid'])) if g.get('vmid') else None
    boards = catalog.boards_on_gateway(g['id'])
    mapped = {b.get('cable_serial'): b['name'] for b in boards if b.get('cable_serial')}
    return dict(g, state=_jtag_gateway_state(g), vm=({'status': live.get('status'), 'node': live.get('node')} if live else None),
                boards=[{'id': b['id'], 'name': b['name'], 'cable_serial': b.get('cable_serial') or '', 'protocol': b.get('protocol'),
                         'lent': bool(b.get('attached_desktop'))} for b in boards],
                cables=[dict(c, board=mapped.get(c.get('serial'))) for c in g.get('cables') or []])


def _jtag_gateway_or_404(gid):
    g = catalog.get_jtag_gateway(gid)
    return g if g and core._can_reach(g['cluster_id']) else None


@bp.route('/api/vlab/admin/jtag-gateways', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def list_jtag_gateways():
    out, states = [], {}
    for g in catalog.list_jtag_gateways():
        if not core._can_reach(g['cluster_id']):
            continue
        if g['cluster_id'] not in states:
            states[g['cluster_id']] = core._vm_states(g['cluster_id'])
        out.append(_jtag_gateway_view(g, states[g['cluster_id']]))
    return jsonify({'gateways': out, 'every': GATEWAY_EVERY})


@bp.route('/api/vlab/admin/jtag-gateways', methods=['POST'])
@require_auth(perms=['vlab.accel.manage'])
def create_jtag_gateway():
    try:
        args = _jtag_gateway_body()
    except LookupError as e:
        return _bad(str(e), 404)
    except ValueError as e:
        return _bad(str(e))
    g = catalog.save_jtag_gateway(None, *args)
    log_audit(_user(), 'vlab.jtag_gateway.create', f"JTAG gateway '{g['name']}' {g['host']} (vm {g['vmid'] or '-'})", get_client_ip())
    return jsonify({'gateway': _jtag_gateway_view(g)}), 201


@bp.route('/api/vlab/admin/jtag-gateways/<gid>', methods=['PUT'])
@require_auth(perms=['vlab.accel.manage'])
def update_jtag_gateway(gid):
    old = _jtag_gateway_or_404(gid)
    if not old:
        return _bad('JTAG gateway not found', 404)
    try:
        args = _jtag_gateway_body()
    except LookupError as e:
        return _bad(str(e), 404)
    except ValueError as e:
        return _bad(str(e))
    if args[1] != old['cluster_id'] and catalog.boards_on_gateway(gid):
        return _bad('Boards use this gateway - it stays on its cluster', 409)
    if any(b.get('attached_desktop') for b in catalog.boards_on_gateway(gid)) and (args[3], args[4], args[5]) != (old['host'], old['hw_port'], old['jtagd_port']):
        return _bad('Boards of this gateway are lent - change its address after they come back', 409)
    g = catalog.save_jtag_gateway(gid, *args)
    log_audit(_user(), 'vlab.jtag_gateway.update', f"JTAG gateway '{g['name']}'", get_client_ip())
    return jsonify({'gateway': _jtag_gateway_view(g)})


@bp.route('/api/vlab/admin/jtag-gateways/<gid>', methods=['DELETE'])
@require_auth(perms=['vlab.accel.manage'])
def delete_jtag_gateway(gid):
    g = _jtag_gateway_or_404(gid)
    if not g:
        return _bad('JTAG gateway not found', 404)
    if catalog.boards_on_gateway(gid):
        return _bad('Boards use this gateway - move or delete them first', 409)
    catalog.delete_jtag_gateway(gid)
    log_audit(_user(), 'vlab.jtag_gateway.delete', f"JTAG gateway '{g['name']}' (the VM and its passthrough are left as they are)", get_client_ip())
    return jsonify({'success': True})


def _jtag_err(e):
    """(message, status, code) -> the JSON answer: {error, code}; the console maps the code to its text."""
    return jsonify({'error': e[0], 'code': e[2]}), e[1]


def _jtag_gateway_vm(g, running=False):
    """(mgr, node, raw config) of the gateway VM, or (None, None, (message, status, code)).
    running: the VM must be running too (the guest agent answers only then)."""
    if not g.get('vmid'):
        return None, None, ('The gateway has no VM id - say which VM it is first', 400, 'NO_VMID')
    mgr = cluster_managers.get(g['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return None, None, ('Cluster not connected', 503, 'CLUSTER')
    live = core._vm_states(g['cluster_id']).get(int(g['vmid'])) or {}
    if not live:
        return None, None, (f"VM {g['vmid']} not found on the cluster", 404, 'VM_MISSING')
    if (live.get('type') or 'qemu') != 'qemu':
        return None, None, ('The gateway must be a virtual machine (QEMU) to take USB / PCIe devices', 400, 'NOT_QEMU')
    if running and live.get('status') != 'running':
        return None, None, (f"The gateway VM {g['vmid']} is {live.get('status') or 'not running'} - start it to read its cables", 409, 'VM_STOPPED')
    node = live.get('node')
    r = mgr.get_vm_config(node, int(g['vmid']), 'qemu')
    if not isinstance(r, dict) or not r.get('success'):
        return None, None, (f"Could not read the VM config: {str((r or {}).get('error') if isinstance(r, dict) else r)[:200]}", 502, 'CONFIG')
    return mgr, node, ((r.get('config') or {}).get('raw') or {})


@bp.route('/api/vlab/admin/jtag-gateways/<gid>/passthrough', methods=['POST'])
@require_auth(perms=['vlab.accel.manage'])
def add_gateway_passthrough(gid):
    """Pass a JTAG cable {kind: 'usb', usb: '03fd:0008' | '1-4.2'} or a whole PCIe USB controller
    {kind: 'pci', pci: '0000:05:00.0'} through to the gateway VM, on the first free usbN / hostpciN.
    USB goes on while the VM runs; a PCIe controller needs a VM restart (needs_restart)."""
    from pegaprox.vlab import jtag_gw
    g = _jtag_gateway_or_404(gid)
    if not g:
        return _bad('JTAG gateway not found', 404)
    data = _body()
    kind = str(data.get('kind') or 'usb')
    if kind == 'usb':
        value = str(data.get('usb') or '').strip().lower()
        if not _USB_ID.match(value):
            return _bad('usb: vendor:product (03fd:0008) or a port path (1-2.3)')
    elif kind == 'pci':
        value = str(data.get('pci') or '').strip().lower()
        if not jtag_gw.valid_pci(value):
            return _bad('pci: the USB controller address, e.g. 0000:05:00.0')
    else:
        return _bad("kind: 'usb' or 'pci'")
    if any(p['kind'] == kind and p['value'] == value for p in g['passthrough']):
        return _bad(f'{value} is passed through to this gateway already', 409)
    mgr, node, raw = _jtag_gateway_vm(g)
    if not mgr:
        return _jtag_err(raw)
    slot = jtag_gw.free_slot(raw, kind)
    if not slot:
        return _bad('No free slot left on the VM - pass a whole PCIe USB controller, or split the cables over another gateway', 409)
    conf = f'host={value}' if kind == 'usb' else jtag_gw.pci_value(value, raw)
    r = mgr.update_vm_config(node, int(g['vmid']), 'qemu', {slot: conf})
    if not isinstance(r, dict) or not r.get('success'):
        return _bad(f"Could not pass it through: {str((r or {}).get('error') if isinstance(r, dict) else r)[:200]}", 502)
    g = catalog.set_jtag_gateway_passthrough(gid, g['passthrough'] + [{'slot': slot, 'kind': kind, 'value': value}])
    log_audit(_user(), 'vlab.jtag_gateway.passthrough', f"JTAG gateway '{g['name']}' {slot} = {conf}", get_client_ip())
    return jsonify({'gateway': _jtag_gateway_view(g), 'slot': slot, 'needs_restart': kind == 'pci'})


@bp.route('/api/vlab/admin/jtag-gateways/<gid>/passthrough/<slot>', methods=['DELETE'])
@require_auth(perms=['vlab.accel.manage'])
def remove_gateway_passthrough(gid, slot):
    g = _jtag_gateway_or_404(gid)
    if not g:
        return _bad('JTAG gateway not found', 404)
    item = next((p for p in g['passthrough'] if p['slot'] == slot), None)
    if not item:
        return _bad('MOAVI Desk did not put that slot on the gateway', 404)
    mgr, node, raw = _jtag_gateway_vm(g)
    if not mgr:
        return _jtag_err(raw)
    if slot in raw:
        r = mgr.update_vm_config(node, int(g['vmid']), 'qemu', {'delete': slot})
        if not isinstance(r, dict) or not r.get('success'):
            return _bad(f"Could not take it off: {str((r or {}).get('error') if isinstance(r, dict) else r)[:200]}", 502)
    g = catalog.set_jtag_gateway_passthrough(gid, [p for p in g['passthrough'] if p['slot'] != slot])
    log_audit(_user(), 'vlab.jtag_gateway.passthrough', f"JTAG gateway '{g['name']}' {slot} removed ({item['value']})", get_client_ip())
    return jsonify({'gateway': _jtag_gateway_view(g)})


@bp.route('/api/vlab/admin/jtag-gateways/<gid>/discover', methods=['POST'])
@require_auth(perms=['vlab.accel.manage'])
def discover_gateway_cables(gid):
    """Read the USB devices the gateway sees (guest agent, sysfs) - JTAG cables with their serial
    numbers, to map each cable to a board. Changes nothing on the gateway."""
    from pegaprox.vlab import jtag_gw
    g = _jtag_gateway_or_404(gid)
    if not g:
        return _bad('JTAG gateway not found', 404)
    mgr, node, raw = _jtag_gateway_vm(g, running=True)
    if not mgr:
        catalog.set_jtag_gateway_cables_error(gid, raw[2], raw[0])
        return _jtag_err(raw)
    code, out, err, why = _agent_run(mgr, node, int(g['vmid']), jtag_gw.LIST_CABLES, wait=15)
    if why or code is None:
        e = (f"The gateway's guest agent did not answer ({why or 'timed out'}) - install qemu-guest-agent in it and set agent: 1", 502, 'AGENT')
    elif code != 0:
        e = (f'Reading the cables failed: {(err or out)[:200]}', 502, 'READ_FAILED')
    else:
        g = catalog.set_jtag_gateway_cables(gid, jtag_gw.parse_cables(out))
        return jsonify({'gateway': _jtag_gateway_view(g)})
    catalog.set_jtag_gateway_cables_error(gid, e[2], e[0])
    return _jtag_err(e)


def _check_jtag_gateway(g, states):
    """(ok, detail) of one gateway: the VM runs and hw_server (and jtagd when a Quartus board uses
    it, and every XVC board's port) answers."""
    detail = {'vm': None, 'ports': []}
    if g.get('vmid'):
        live = states.get(int(g['vmid'])) or {}
        detail['vm'] = live.get('status') or 'missing'
    protos = {b.get('protocol') for b in catalog.boards_on_gateway(g['id'])}
    ports = [g['hw_port']] if (not protos or 'hw_server' in protos) else []
    if 'quartus' in protos:
        ports.append(g['jtagd_port'])
    ports += sorted({b['port'] for b in catalog.boards_on_gateway(g['id']) if b.get('protocol') == 'xvc' and b.get('port')})
    for port in ports:
        ok, ms, err = _tcp_probe(g['host'], port)
        detail['ports'].append({'port': port, 'ok': ok, 'ms': ms, 'error': err})
    ok = (detail['vm'] in (None, 'running')) and all(p['ok'] for p in detail['ports'])
    return ok, detail


def gateway_tick(force=False):
    """Check every JTAG gateway (every 2 minutes): VM running, hw_server / jtagd / XVC answering.
    A down gateway's boards cannot be lent; alert once when one goes down and when it is back."""
    if not force and time.time() - _gateway_last[0] < GATEWAY_EVERY:
        return 0
    _gateway_last[0] = time.time()
    n, states = 0, {}
    for g in catalog.list_jtag_gateways():
        if g['cluster_id'] not in states:
            states[g['cluster_id']] = core._vm_states(g['cluster_id'])
        ok, detail = _check_jtag_gateway(g, states[g['cluster_id']])
        catalog.mark_jtag_gateway(g['id'], ok, detail)
        n += 1
        if not ok and not g.get('alerted_at'):
            why = ', '.join([f"VM {detail['vm']}"] if detail['vm'] not in (None, 'running') else []
                            + [f"port {p['port']}" for p in detail['ports'] if not p['ok']])
            _alert(f"JTAG 게이트웨이 응답 없음: {g['name']}", f"{g['name']} ({g['host']}): {why}. 이 게이트웨이의 보드는 대여할 수 없습니다.",
                   {'kind': 'jtag_gateway_down', 'gateway': g['name'], 'host': g['host']})
            catalog.mark_jtag_gateway_alerted(g['id'], store.now())
            log_audit('system', 'vlab.jtag_gateway.down', f"JTAG gateway '{g['name']}' down: {why}", '')
        elif ok and g.get('alerted_at'):
            _alert(f"JTAG 게이트웨이 복구: {g['name']}", f"{g['name']} ({g['host']}) 가 다시 응답합니다.",
                   {'kind': 'jtag_gateway_up', 'gateway': g['name'], 'host': g['host'], 'severity': 'info'})
            catalog.mark_jtag_gateway_alerted(g['id'], None)
            log_audit('system', 'vlab.jtag_gateway.up', f"JTAG gateway '{g['name']}' answers again", '')
    return n


@bp.route('/api/vlab/admin/jtag-gateways/<gid>/check', methods=['POST'])
@require_auth(perms=['vlab.accel.manage'])
def check_jtag_gateway(gid):
    g = _jtag_gateway_or_404(gid)
    if not g:
        return _bad('JTAG gateway not found', 404)
    states = core._vm_states(g['cluster_id'])
    ok, detail = _check_jtag_gateway(g, states)
    g = catalog.mark_jtag_gateway(gid, ok, detail)
    return jsonify({'gateway': _jtag_gateway_view(g, states)})

# --- build farm --------------------------------------------------------------------------

@bp.route('/api/vlab/admin/buildfarm', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def buildfarm():
    """The build farm pools at a glance: desktops, how many are on and in use, their load."""
    from pegaprox.vlab import research
    busy = store.open_session_desktops()
    pools = []
    for p in store.list_pools():
        if p['type'] != 'buildfarm' or not core._can_reach(p['cluster_id']):
            continue
        live = core._vm_states(p['cluster_id'])
        desks = store.list_desktops(p['id'])
        rows, cpu, cpus, mem, maxmem = [], 0.0, 0, 0, 0
        for d in desks:
            v = live.get(int(d['vmid'])) or {}
            on = v.get('status') == 'running'
            used = bool(d['assigned_user']) or d['id'] in busy
            c = float(v.get('cpu') or 0) if on else 0.0
            rows.append({'id': d['id'], 'name': d['name'], 'status': v.get('status') or 'unknown', 'assigned_user': d['assigned_user'],
                         'in_session': d['id'] in busy, 'cpu': round(c * 100, 1), 'maxcpu': v.get('maxcpu'),
                         'mem': v.get('mem') if on else 0, 'maxmem': v.get('maxmem')})
            if on:
                cpu += c * float(v.get('maxcpu') or 1)
                cpus += int(v.get('maxcpu') or 1)
                mem += int(v.get('mem') or 0)
                maxmem += int(v.get('maxmem') or 0)
        running = sum(1 for r in rows if r['status'] == 'running')
        in_use = sum(1 for r in rows if r['assigned_user'] or r['in_session'])
        pools.append({'id': p['id'], 'name': p['name'], 'cluster_id': p['cluster_id'], 'total': len(rows), 'running': running,
                      'in_use': in_use, 'free': len(rows) - in_use, 'cpu_pct': round(100 * cpu / cpus, 1) if cpus else 0.0,
                      'mem_used': mem, 'mem_total': maxmem, 'desktops': rows,
                      # GPU jobs (pegaprox/vlab/research.py): GPUs per VM, kind, time limit, container runtime
                      **{('gpu_kind' if k == 'kind' else k): v for k, v in
                         research.pool_gpu_jobs(p.get('settings'), core._gpu_policy(p.get('settings'))).items()}})
    return jsonify({'pools': pools})


# --- licence servers ---------------------------------------------------------------------

def _license_body():
    data = _body()
    ports = data.get('ports')
    if isinstance(ports, str):
        ports = [p for p in re.split(r'[\s,]+', ports) if p]
    if not isinstance(ports, list) or not 1 <= len(ports) <= 10:
        raise ValueError('ports: 1 to 10 port numbers')
    try:
        ports = sorted({int(p) for p in ports})
    except (TypeError, ValueError):
        raise ValueError('ports must be numbers')
    if any(not 1 <= p <= 65535 for p in ports):
        raise ValueError('ports must be 1 to 65535')
    cluster_id = str(data.get('cluster_id') or '')
    vmid = data.get('vmid')
    if cluster_id or vmid not in (None, ''):
        if not core._can_reach(cluster_id):
            raise ValueError('cluster_id: cluster not found')
        vmid = _int(data, 'vmid', 100, 999999999)
    else:
        cluster_id, vmid = '', None
    mac = str(data.get('fixed_mac') or '').strip().lower()
    if mac and not re.match(r'^([0-9a-f]{2}:){5}[0-9a-f]{2}$', mac):
        raise ValueError('fixed_mac must look like 52:54:00:12:34:56')
    return (_text(data, 'name', 80, required=True), _host(data, 'host'), ports, cluster_id, vmid, mac, _text(data, 'notes', 300),
            data.get('watch', True) is not False)


def _license_view(s):
    out = dict(s)
    if s['cluster_id'] and s['vmid']:
        v = core._vm_states(s['cluster_id']).get(int(s['vmid'])) or {}
        out['vm_status'] = v.get('status') or 'unknown'
        out['vm_ha'] = bool(v.get('hastate'))
    return out


@bp.route('/api/vlab/admin/license-servers', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def list_license_servers():
    return jsonify({'servers': [_license_view(s) for s in catalog.list_license_servers()
                                if not s['cluster_id'] or core._can_reach(s['cluster_id'])],
                    'default_ports': [2100, 27000]})


@bp.route('/api/vlab/admin/license-servers', methods=['POST'])
@require_auth(perms=['vlab.accel.manage'])
def create_license_server():
    try:
        args = _license_body()
    except ValueError as e:
        return _bad(str(e))
    s = catalog.save_license_server(None, *args)
    log_audit(_user(), 'vlab.license.create', f"licence server '{s['name']}' {s['host']} ports {s['ports']}", get_client_ip())
    return jsonify({'server': s}), 201


@bp.route('/api/vlab/admin/license-servers/<lid>', methods=['PUT'])
@require_auth(perms=['vlab.accel.manage'])
def update_license_server(lid):
    if not catalog.get_license_server(lid):
        return _bad('Licence server not found', 404)
    try:
        args = _license_body()
    except ValueError as e:
        return _bad(str(e))
    s = catalog.save_license_server(lid, *args)
    log_audit(_user(), 'vlab.license.update', f"licence server '{s['name']}'", get_client_ip())
    return jsonify({'server': s})


@bp.route('/api/vlab/admin/license-servers/<lid>', methods=['DELETE'])
@require_auth(perms=['vlab.accel.manage'])
def delete_license_server(lid):
    s = catalog.get_license_server(lid)
    if not s:
        return _bad('Licence server not found', 404)
    catalog.delete_license_server(lid)
    from pegaprox.vlab import license_usage
    license_usage.forget(lid)
    log_audit(_user(), 'vlab.license.delete', f"licence server '{s['name']}'", get_client_ip())
    return jsonify({'success': True})


@bp.route('/api/vlab/admin/license-servers/<lid>/check', methods=['POST'])
@require_auth(perms=['vlab.pool.view'])
def check_license_server(lid):
    """Does every licence port answer? (MOAVI Desk never reads or holds licence files.)"""
    s = catalog.get_license_server(lid)
    if not s or (s['cluster_id'] and not core._can_reach(s['cluster_id'])):
        return _bad('Licence server not found', 404)
    detail = []
    for port in s['ports']:
        ok, ms, err = _tcp_probe(s['host'], port)
        detail.append({'port': port, 'ok': ok, 'ms': ms, 'error': err})
    ok = bool(detail) and all(d['ok'] for d in detail)
    s = catalog.mark_license_server(lid, ok, detail)
    return jsonify({'server': _license_view(s), 'ok': ok})


# =========================================================================================
# Access and automation (docs/vlab-design.md 6-3, 7-1, 7-3, 9, 10-2, 10-4, 12 step 4)
#
#   GET/PUT /api/vlab/admin/pools/<id>/grants          {grants:[{subject_type, subject_id, include_children}], max_sessions?}
#   GET    /api/vlab/me/pools                           pools granted to the caller (claim / shared)    vlab.desk
#   POST   /api/vlab/me/pools/<id>/claim                a free desktop of the pool, assigned to the caller
#   POST   /api/vlab/me/pools/<id>/route                shared pool: the desktop to connect to now
#   POST   /api/vlab/admin/golden-images/<id>/rollout   {pool_id, delete_old?} desktops of an older version -> current
#   GET    /api/vlab/admin/build-jobs, POST .../<id>/cancel; GET/POST /api/vlab/me/build-jobs
#   GET    /api/vlab/admin/reports/cards                ?days=30&format=csv card loans per card
# The minute loop (pegaprox/vlab/loans.py) also runs board_tick (due board loans) and
# license_tick (licence servers every 5 minutes, alerts on a change).
# =========================================================================================

MAX_SESSIONS_DEFAULT = 10


# --- pool grants -------------------------------------------------------------------------

def _user_groups(username):
    from pegaprox.core.db import get_db
    try:
        return {str(g).lower() for g in (get_db().get_user_directory_groups(username) or [])}
    except Exception:
        return set()


def granted(pool_id, username, grants=None, dep=None, groups=None):
    """Does a pool grant reach the user: by name, by department (and its sub-departments), or by directory group?"""
    grants = catalog.pool_grants(pool_id) if grants is None else grants
    if not grants:
        return False
    dep = catalog.department_of(username) if dep is None else dep
    for g in grants:
        if g['subject_type'] == 'user' and g['subject_id'] == username:
            return True
        if g['subject_type'] == 'department' and dep:
            if (dep == g['subject_id']) or (g['include_children'] and dep in catalog.descendants(g['subject_id'])):
                return True
        if g['subject_type'] == 'group':
            groups = _user_groups(username) if groups is None else groups
            if g['subject_id'].lower() in groups:
                return True
    return False


def shared_member(desk, username):
    """The core connect route asks this for a desktop not assigned to the caller: a shared pool's
    desktop is open to everyone the pool is granted to, and to whom a booking running now
    handed it (LAB > 예약)."""
    pool = store.get_pool(desk['pool_id']) or {}
    if pool.get('type') != 'shared':
        return False
    from pegaprox.api.vlab_reserve import reserved_desktop
    return granted(pool['id'], username) or reserved_desktop(desk, username)


def grant_shared(d, username):
    """Put the user on a shared pool desktop's core VM ACL (core._acl_set) and note it when this added
    the entry - an entry an administrator made stays theirs and is never taken back. False when the
    ACL store could not be read."""
    from pegaprox.utils.rbac import load_vm_acls, store_unavailable
    acls = load_vm_acls()
    if store_unavailable(acls):
        return False
    had = username in (((acls.get(d['cluster_id']) or {}).get(str(d['vmid'])) or {}).get('users') or [])
    if not core._acl_set(d['cluster_id'], d['vmid'], username, True):
        return False
    if not had:
        store.note_shared_acl(d['cluster_id'], d['vmid'], username)
    return True


def shared_acl_tick():
    """Every minute: the VM ACL entries a shared pool added (grant_shared) go again once the pool no
    longer reaches the user - their grant (or group, department) taken off, the pool or desktop
    removed, the account deleted. An entry now held by the desktop's assignment is only forgotten.
    Returns the number taken back."""
    from pegaprox.core.db import get_db
    from pegaprox.api.vlab_reserve import reserved_desktop
    done = 0
    for row in store.shared_acls():
        cid, vmid, user = row['cluster_id'], row['vmid'], row['username']
        desk = store.desktop_for_vm(cid, vmid)
        if desk and desk.get('assigned_user') == user:
            store.forget_shared_acl(cid, vmid, user)        # the assignment holds it now
            continue
        try:
            keep = bool(desk and get_db().get_user(user)
                        and ((store.get_pool(desk['pool_id']) or {}).get('type') == 'shared')
                        and (granted(desk['pool_id'], user) or reserved_desktop(desk, user)))
        except Exception as e:
            logging.warning(f"[VLAB] shared pool access of {user} on {vmid}: {str(e)[:200]}")
            continue
        if keep:
            continue
        if core._acl_set(cid, vmid, user, False):
            store.forget_shared_acl(cid, vmid, user)
            done += 1
            log_audit('system', 'vlab.desktop.acl', f"qemu/{vmid}: {user} off the VM access list "
                      "(the shared pool no longer reaches them)")
    return done


def _max_sessions(pool):
    try:
        return max(1, min(500, int(((pool.get('settings') or {}).get('shared') or {}).get('max_sessions') or MAX_SESSIONS_DEFAULT)))
    except (TypeError, ValueError):
        return MAX_SESSIONS_DEFAULT


@bp.route('/api/vlab/admin/pools/<pool_id>/grants', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def get_pool_grants(pool_id):
    pool, err = core._pool_or_error(pool_id)
    if err:
        return err
    return jsonify({'grants': catalog.pool_grants(pool_id), 'max_sessions': _max_sessions(pool), 'types': list(catalog.GRANT_TYPES)})


@bp.route('/api/vlab/admin/pools/<pool_id>/grants', methods=['PUT'])
@require_auth(perms=['vlab.pool.manage'])
def put_pool_grants(pool_id):
    from pegaprox.utils.auth import load_users
    pool, err = core._pool_or_error(pool_id)
    if err:
        return err
    data = _body()
    rows = data.get('grants')
    if not isinstance(rows, list) or len(rows) > 500:
        return _bad('grants: a list of at most 500')
    users = load_users()
    clean = []
    for g in rows:
        if not isinstance(g, dict):
            return _bad('grants: objects with subject_type and subject_id')
        t, sid = str(g.get('subject_type') or ''), str(g.get('subject_id') or '').strip()
        if t not in catalog.GRANT_TYPES or not sid or len(sid) > 300:
            return _bad('subject_type must be user, department or group, with a subject_id')
        if t == 'user' and sid not in users:
            return _bad(f'No such user: {sid}')
        if t == 'department' and not catalog.get_department(sid):
            return _bad(f'No such department: {sid}')
        clean.append({'subject_type': t, 'subject_id': sid, 'include_children': g.get('include_children', True) is not False})
    if 'max_sessions' in data:
        try:
            ms = int(data['max_sessions'])
        except (TypeError, ValueError, OverflowError):
            return _bad('max_sessions must be a number')
        if not 1 <= ms <= 500:
            return _bad('max_sessions must be 1 to 500')
        settings = dict(pool.get('settings') or {})
        settings['shared'] = dict(settings.get('shared') or {}, max_sessions=ms)
        store.set_pool_settings(pool_id, settings)
    out = catalog.set_pool_grants(pool_id, clean)
    try:
        shared_acl_tick()               # who the pool no longer reaches loses its desktops' access now
    except Exception as e:
        logging.warning(f"[VLAB] shared pool access on grant change: {e}")
    try:
        made = provision_granted(pool, [g['subject_id'] for g in clean if g['subject_type'] == 'user'])
        for u, why in made.items():
            if why:
                log_audit(_user(), 'vlab.storage.fail', f"pool '{pool['name']}': folders of {u} not made: {why}", get_client_ip())
    except Exception as e:
        logging.warning(f"[VLAB] shared storage folders on grant: {e}")
    log_audit(_user(), 'vlab.pool.grants', f"pool '{pool['name']}': {len(out)} grants "
              + ', '.join(f"{g['subject_type']}:{g['subject_id']}" for g in out[:10]), get_client_ip())
    return jsonify({'grants': out, 'max_sessions': _max_sessions(store.get_pool(pool_id))})


CLAIM_TYPES = ('dedicated', 'reset', 'buildfarm')


@bp.route('/api/vlab/me/pools', methods=['GET'])
@require_auth(perms=['vlab.desk'])
def my_pools():
    """Pools granted to the caller: claim a desktop of a dedicated / reset / build farm pool, or
    connect to a shared pool (the engine picks its least busy desktop)."""
    username = _user()
    dep, groups = catalog.department_of(username), _user_groups(username)
    busy = store.open_session_desktops()
    envs, golden = envcat.all_envs(), {g['id']: g for g in catalog.list_golden()}
    by_pool = {}
    for g in catalog.pool_grants():
        by_pool.setdefault(g['pool_id'], []).append(g)
    out = []
    for pool in store.list_pools():
        if not pool.get('enabled', True) or not core._can_reach(pool['cluster_id']):
            continue
        if not granted(pool['id'], username, by_pool.get(pool['id'], []), dep, groups):
            continue
        desks = store.list_desktops(pool['id'])
        mine = [d for d in desks if d['assigned_user'] == username]
        free = [d for d in desks if not d['assigned_user'] and d['id'] not in busy and d.get('state') not in ('provisioning', 'resetting', 'error')]
        kind = 'shared' if pool['type'] == 'shared' else ('claim' if pool['type'] in CLAIM_TYPES else 'other')
        out.append({'id': pool['id'], 'name': pool['name'], 'type': pool['type'], 'description': pool.get('description', ''),
                    'action': kind, 'desktops': len(desks), 'free': len(free), 'mine': [d['id'] for d in mine],
                    'environment': envcat.portal_view(pool, envs, golden)})
    return jsonify({'pools': out})


@bp.route('/api/vlab/me/pools/<pool_id>/claim', methods=['POST'])
@require_auth(perms=['vlab.desk'])
def claim_desktop(pool_id):
    username = _user()
    pool = store.get_pool(pool_id)
    if not pool or not core._can_reach(pool['cluster_id']) or not granted(pool_id, username):
        return _bad('Pool not found', 404)
    if not pool.get('enabled', True):
        return jsonify({'error': 'This pool is switched off', 'code': 'POOL_DISABLED'}), 409
    if pool['type'] not in CLAIM_TYPES:
        return _bad('Desktops of this pool are not handed out on request', 409)
    desks = store.list_desktops(pool_id)
    mine = next((d for d in desks if d['assigned_user'] == username), None)
    if mine:
        return jsonify({'desktop': {'id': mine['id'], 'name': mine['name']}, 'new': False})
    busy = store.open_session_desktops()
    free = [d for d in desks if not d['assigned_user'] and d['id'] not in busy and d.get('state') not in ('provisioning', 'resetting', 'error')]
    if not free:
        return jsonify({'error': 'Every desktop of this pool is taken', 'code': 'FULL'}), 409
    d = free[0]
    if not core._acl_set(d['cluster_id'], d['vmid'], username, True):
        return _bad('VM access list unavailable - try again', 503)
    store.set_assignment(d['id'], username)
    log_audit(username, 'vlab.desktop.claim', f"{d['vm_type']}/{d['vmid']} '{d['name']}' from pool '{pool['name']}'", get_client_ip())
    return jsonify({'desktop': {'id': d['id'], 'name': d['name']}, 'new': True})


@bp.route('/api/vlab/me/pools/<pool_id>/route', methods=['POST'])
@require_auth(perms=['vlab.desk'])
def route_shared(pool_id):
    """Shared pool: the running desktop with the fewest open sessions for its weight, under the
    pool's limit per desktop. The caller then connects to it like to their own desktop."""
    username = _user()
    pool = store.get_pool(pool_id)
    if not pool or not core._can_reach(pool['cluster_id']) or not granted(pool_id, username):
        return _bad('Pool not found', 404)
    if pool['type'] != 'shared':
        return _bad('Only shared pools are routed', 409)
    live = core._vm_states(pool['cluster_id'])
    weights = ((pool.get('settings') or {}).get('shared') or {}).get('weights') or {}
    counts = {}
    for s in store.open_sessions():
        counts[s['desktop_id']] = counts.get(s['desktop_id'], 0) + 1
    limit = _max_sessions(pool)
    best = None
    for d in store.list_desktops(pool_id):
        if (live.get(int(d['vmid'])) or {}).get('status') != 'running' or d.get('state') in ('provisioning', 'resetting', 'error'):
            continue
        n = counts.get(d['id'], 0)
        if n >= limit:
            continue
        try:
            w = max(1, int(weights.get(d['id'], 1)))
        except (TypeError, ValueError):
            w = 1
        key = (n / w, n, d['name'])
        if best is None or key < best[0]:
            best = (key, d)
    if not best:
        return jsonify({'error': 'Every desktop of this pool is full or off', 'code': 'FULL'}), 409
    d = best[1]
    if not grant_shared(d, username):
        return _bad('VM access list unavailable - try again', 503)
    out = {'desktop': {'id': d['id'], 'name': d['name']}, 'sessions': counts.get(d['id'], 0), 'limit': limit}
    st = storage_on_connect(d, pool, None, (live.get(int(d['vmid'])) or {}).get('node') or d['node'], username)
    if st:
        out['storage'] = st
    return jsonify(out)


# --- RDP files ---------------------------------------------------------------------------

def _guest_ipv4(mgr, node, vmid):
    try:
        ips = mgr._fetch_qemu_ips(node, int(vmid)) or []
    except Exception:
        ips = []
    for ip in ips:
        ip = str(ip)
        if re.match(r'^\d+\.\d+\.\d+\.\d+$', ip) and not ip.startswith(('127.', '169.254.')):
            return ip
    return None


# Windows, as SYSTEM through the guest agent: RDP on (and its firewall rules, by their fixed
# names - the display group is translated), and the RDS policies for H.264/AVC 444, hardware
# encoding (a GPU / vGPU desktop), the GPU for every session, UDP and TCP; off a domain, the VM's
# own accounts in Remote Desktop Users. Says changed=0/1.
RDP_TS = r'HKLM:\SOFTWARE\Policies\Microsoft\Windows NT\Terminal Services'
RDP_TUNE = (('AVC444ModePreferred', 1), ('AVCHardwareEncodePreferred', 1), ('bEnumerateHWBeforeSW', 1), ('SelectTransport', 0))
RDP_RULES = ('RemoteDesktop-UserMode-In-TCP', 'RemoteDesktop-UserMode-In-UDP')
RDP_USERS, AUTH_USERS = 'S-1-5-32-555', 'S-1-5-11'   # Remote Desktop Users, Authenticated Users
RDP_TUNE_EVERY = 6 * 3600
# Windows' logon / lock screen shows nobody else (found on 192.168.0.9: a desktop several people use
# listed the others' accounts): not the last signed-in user, not the locked user, no list of local or
# connected users, no account details, no fast user switching - only empty name / password fields
LOGON_PRIVACY = (
    (r'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Policies\System',
     (('DontDisplayLastUserName', 1), ('DontDisplayLockedUserId', 3), ('HideFastUserSwitching', 1))),
    (r'HKLM:\SOFTWARE\Policies\Microsoft\Windows\System',
     (('DontEnumerateConnectedUsers', 1), ('EnumerateLocalUsers', 0), ('BlockUserFromShowingAccountDetailsOnSignin', 1))),
)


def logon_privacy_lines():
    """PowerShell lines that set LOGON_PRIVACY (each value only when it differs; sets $changed)."""
    out = []
    for key, values in LOGON_PRIVACY:
        out.append(f"$k = '{key}'; if (-not (Test-Path $k)) {{ New-Item -Path $k -Force | Out-Null }}")
        out += [f"if ((Get-ItemProperty -Path $k -Name '{n}' -ErrorAction SilentlyContinue).'{n}' -ne {v}) "
                f"{{ Set-ItemProperty -Path $k -Name '{n}' -Value {v} -Type DWord; $changed = 1 }}" for n, v in values]
    return out
from pegaprox.vlab.rdp_done import Done as _Done
_rdp_tuned = _Done('rdp_tuned')   # desktop id -> (vmid, when); kept over a restart (pegaprox/vlab/rdp_done.py)


def rdp_prepare_script():
    sets = '; '.join(f"if ((Get-ItemProperty -Path $ts -Name '{n}' -ErrorAction SilentlyContinue).'{n}' -ne {v}) "
                     f"{{ Set-ItemProperty -Path $ts -Name '{n}' -Value {v} -Type DWord; $changed = 1 }}" for n, v in RDP_TUNE)
    rules = ', '.join(f"'{r}'" for r in RDP_RULES)
    return '\n'.join([
        "$ErrorActionPreference = 'Stop'", '$changed = 0',
        "$tk = 'HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Terminal Server'",
        "if ((Get-ItemProperty -Path $tk -Name fDenyTSConnections).fDenyTSConnections -ne 0) "
        "{ Set-ItemProperty -Path $tk -Name fDenyTSConnections -Value 0; $changed = 1 }",
        f"foreach ($r in @({rules})) {{ $f = Get-NetFirewallRule -Name $r -ErrorAction SilentlyContinue; "
        "if ($f -and $f.Enabled -ne 'True') { Enable-NetFirewallRule -Name $r; $changed = 1 } }",
        f"$ts = '{RDP_TS}'", 'if (-not (Test-Path $ts)) { New-Item -Path $ts -Force | Out-Null }', sets,
        *logon_privacy_lines(),
        # no AD: the VM's own accounts may sign in over RDP (Authenticated Users in Remote Desktop
        # Users); a domain member is left to its GPO - there that would be every domain account
        "try { if (-not (Get-CimInstance Win32_ComputerSystem).PartOfDomain) { "
        f"$m = @(Get-LocalGroupMember -SID '{RDP_USERS}' -ErrorAction SilentlyContinue | Where-Object {{ $_.SID.Value -eq '{AUTH_USERS}' }}); "
        f"if ($m.Count -eq 0) {{ Add-LocalGroupMember -SID '{RDP_USERS}' -Member '{AUTH_USERS}'; $changed = 1 }} }} }} catch {{ }}",
        '"changed=$changed"', 'exit 0']) + '\n'


def rdp_prepare(desk, mgr, node, wait=8, ip=None):
    """Make a Windows desktop ready for RDP (rdp_prepare_script), at most every RDP_TUNE_EVERY.
    Never raises; a guest still busy after `wait` seconds finishes on its own.

    With ip, a desktop whose RDP port already answers is not waited for: the script runs on in the
    background (the connect goes on at once). Only a desktop with RDP still off holds the connect -
    the first connect after an engine restart used to wait up to `wait` seconds for nothing."""
    got = _rdp_tuned.get(desk['id'])
    if got and got[0] == desk['vmid'] and time.time() - got[1] < RDP_TUNE_EVERY:
        return None
    if ip and rdp_listening(ip, 3389):
        if desk['id'] in _rdp_tuning:
            return None
        _rdp_tuning.add(desk['id'])

        def run():
            try:
                _rdp_prepare_now(desk, mgr, node, wait)
            finally:
                _rdp_tuning.discard(desk['id'])
        threading.Thread(target=ha.carry(run), name='vlab-rdp-prepare', daemon=True).start()
        return None
    return _rdp_prepare_now(desk, mgr, node, wait)


_rdp_tuning = set()   # desktop ids whose RDP setup runs in the background now


def _rdp_prepare_now(desk, mgr, node, wait):
    try:
        code, out, _err, e = _agent_run(mgr, node, desk['vmid'], ['powershell.exe', '-NoProfile', '-NonInteractive',
                                        '-ExecutionPolicy', 'Bypass', '-Command', rdp_prepare_script()], wait=wait)
    except Exception as ex:
        code, out, e = None, '', str(ex)[:200]
    if code == 0:
        _rdp_tuned[desk['id']] = (desk['vmid'], time.time())
        if 'changed=1' in (out or ''):
            log_audit('system', 'vlab.rdp.prepare', f"{desk['name']}: RDP on, H.264/AVC 444 and UDP", '')
    elif e:
        logging.info(f"[VLAB] RDP setup on {desk.get('name')}: {e}")
    return code


# the pool's device switches, kept by the desktop itself (Remote Desktop Services policy): the user
# can edit an .rdp, not these - 1 = refused (drives, printers, plug-and-play / USB devices)
_rdp_devices_set = _Done('rdp_devices')   # desktop id -> (vmid, values)


def rdp_device_values(pol):
    return (('fDisableCdm', 0 if pol['client_drives'] else 1), ('fDisableCpm', 0 if pol['client_printers'] else 1),
            ('fDisablePNPRedir', 0 if pol['usb_redirect'] else 1))


def rdp_device_script(values):
    sets = '; '.join(f"if ((Get-ItemProperty -Path $ts -Name '{n}' -ErrorAction SilentlyContinue).'{n}' -ne {v}) "
                     f"{{ Set-ItemProperty -Path $ts -Name '{n}' -Value {v} -Type DWord; $changed = 1 }}" for n, v in values)
    return '\n'.join(["$ErrorActionPreference = 'Stop'", '$changed = 0', f"$ts = '{RDP_TS}'",
                      'if (-not (Test-Path $ts)) { New-Item -Path $ts -Force | Out-Null }', sets,
                      '"changed=$changed"', 'exit 0']) + '\n'


def rdp_device_policy(desk, mgr, node, pol, wait=8):
    """Put the pool's drive / printer / USB switches into a Windows desktop (once per change).
    Never raises."""
    values = rdp_device_values(pol)
    if _rdp_devices_set.get(desk['id']) == (desk['vmid'], values):
        return None
    try:
        code, out, _err, e = _agent_run(mgr, node, desk['vmid'], ['powershell.exe', '-NoProfile', '-NonInteractive',
                                        '-ExecutionPolicy', 'Bypass', '-Command', rdp_device_script(values)], wait=wait)
    except Exception as ex:
        code, out, e = None, '', str(ex)[:200]
    if code == 0:
        _rdp_devices_set[desk['id']] = (desk['vmid'], values)
        if 'changed=1' in (out or ''):
            log_audit('system', 'vlab.rdp.devices', f"{desk['name']}: RDP devices " +
                      ', '.join(f'{n}={v}' for n, v in values), '')
    elif e:
        logging.info(f"[VLAB] RDP device policy on {desk.get('name')}: {e}")
    return code


# The desktop's own RDP certificate (self-signed by Windows), so MOAVI Desk can remember it before the
# connect the way "don't ask me again" does - the warning about the remote computer's identity no longer
# stops the first connect, and a different certificate still warns. Windows keeps that answer as the
# SHA-256 of the certificate (Terminal Server Client\Servers\<host>\CertHash, 32 bytes); the SHA-1 is the
# thumbprint Windows names the certificate by.
_rdp_cert = _Done('rdp_cert2')    # desktop id -> (vmid, sha1 hex, sha256 hex, when read)
RDP_CERT_KEEP = 12 * 3600         # read again after this: Windows renews the certificate now and then
_RDP_CERT_PS = ("$t = (Get-CimInstance -Namespace root/cimv2/TerminalServices -ClassName Win32_TSGeneralSetting "
                "-Filter \"TerminalName='RDP-tcp'\").SSLCertificateSHA1Hash; 'rdp_cert=' + $t; "
                "$c = @(Get-ChildItem 'Cert:\\LocalMachine\\Remote Desktop', 'Cert:\\LocalMachine\\My' -ErrorAction SilentlyContinue "
                "| Where-Object { $_.Thumbprint -eq $t })[0]; "
                "if ($c) { 'rdp_cert256=' + (-join ([Security.Cryptography.SHA256]::Create().ComputeHash($c.RawData) "
                "| ForEach-Object { $_.ToString('X2') })) }")


def rdp_cert_hashes(desk, mgr, node, wait=8):
    """{'sha1', 'sha256'} (hex) of the certificate the desktop's RDP listener shows, or None. Never raises."""
    import re as _re
    import time as _time
    had = _rdp_cert.get(desk['id'])
    if had and had[0] == desk['vmid'] and _time.time() - float(had[3]) < RDP_CERT_KEEP:
        return {'sha1': had[1], 'sha256': had[2]}
    try:
        code, out, _err, e = _agent_run(mgr, node, desk['vmid'], ['powershell.exe', '-NoProfile', '-NonInteractive',
                                        '-ExecutionPolicy', 'Bypass', '-Command', _RDP_CERT_PS], wait=wait)
    except Exception as ex:
        code, out, e = None, '', str(ex)[:200]
    m = _re.search(r'rdp_cert=([0-9A-Fa-f]{40})', out or '')
    m2 = _re.search(r'rdp_cert256=([0-9A-Fa-f]{64})', out or '')
    if code != 0 or not m or not m2:
        logging.info(f"[VLAB] RDP certificate of {desk.get('name')} not read: {e or (out or '').strip()[:120]}")
        return None
    sha1, sha256 = m.group(1).upper(), m2.group(1).upper()
    _rdp_cert[desk['id']] = (desk['vmid'], sha1, sha256, _time.time())
    return {'sha1': sha1, 'sha256': sha256}


def rdp_listening(ip, port=3389, timeout=1.5):
    """Does the desktop answer on its RDP port (a Linux desktop with xrdp / gnome-remote-desktop)?"""
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            return True
    except OSError:
        return False


def _side_by_side(steps):
    """{name: result} of independent steps run at once (each on the caller's HA token). A step that
    raises gives None, as the steps themselves never raise."""
    from concurrent.futures import ThreadPoolExecutor
    from flask import copy_current_request_context, has_request_context
    if len(steps) == 1:
        (k, fn), = steps.items()
        return {k: fn()}
    # each step keeps the request it serves: arming the sign-in reads the portal session and the
    # client's address from it (without, it failed quietly and no certificate was issued)
    wrap = copy_current_request_context if has_request_context() else (lambda f: f)
    with ThreadPoolExecutor(max_workers=len(steps)) as ex:
        futs = {k: ex.submit(ha.carry(wrap(fn))) for k, fn in steps.items()}
        out = {}
        for k, f in futs.items():
            try:
                out[k] = f.result()
            except Exception as e:
                logging.warning(f'[VLAB] connect step {k}: {str(e)[:200]}')
                out[k] = None
        return out


GUEST_SEEN_KEEP = 600            # the last address / OS the agent gave, for a connect while it does not answer
GUEST_OS_TIMEOUT = 4             # get-osinfo on the connect path (the manager's own timeout is 10 s)
_guest_seen_last = {}            # (cluster id, desktop id, vmid) -> {'ip': (value, when), 'os': (value, when)}
_guest_seen_lock = threading.Lock()


def _guest_seen(desk, mgr, node, vmid):
    """(ip, os, agent answered now) of a desktop for the connect: address and OS asked side by side, and
    what the agent does not give now, as it gave it in the last GUEST_SEEN_KEEP seconds (each kept with
    its own time, so a fresh one never keeps an old one alive)."""
    got = _side_by_side({'ip': lambda: _guest_ipv4(mgr, node, vmid),
                         'os': lambda: _guest_os(mgr, node, vmid, GUEST_OS_TIMEOUT)})
    key, now = (desk.get('cluster_id'), desk['id'], int(vmid)), time.time()
    with _guest_seen_lock:
        had = _guest_seen_last.setdefault(key, {})
        out = {}
        for k in ('ip', 'os'):
            if got.get(k):
                had[k] = (got[k], now)
            v = had.get(k)
            out[k] = v[0] if v and now - v[1] <= GUEST_SEEN_KEEP else None
    # either answer means the agent is there: the steps after this are agent commands
    return out['ip'], out['os'], bool(got.get('ip') or got.get('os'))


def desktop_rdp_answer(desk, mgr, node, vmid, username, protocol, pool):
    """The connect route's answer for rdp: an .rdp file (through 보안 게이트웨이 when its RDP switch is on).
    Returns (answer, None) or (None, error response). Windows: made ready on the way (rdp_tune);
    Linux: only when something listens on 3389, else NO_RDP - the client then opens SPICE / VNC."""
    if desk['vm_type'] != 'qemu':
        return None, _bad('RDP needs a virtual machine (QEMU) with its guest agent')
    ip, os_kind, agent_up = _guest_seen(desk, mgr, node, vmid)
    if not ip:
        return None, (jsonify({'error': 'The desktop has no address yet - is its guest agent running?', 'code': 'NO_IP'}), 409)
    port = 3389
    pol = core.pool_policy.effective((pool or {}).get('settings'))
    # 장치 연결 허용 대상: this user takes the devices route though the pool's own route is another one
    if pol['rdp_route'] != 'devices' and pol.get('device_route_for') and granted(None, username, grants=pol['device_route_for']):
        pol = dict(pol, rdp_route='devices')
    if os_kind == 'windows':
        if pol['rdp_tune'] and agent_up:
            rdp_prepare(desk, mgr, node, ip=ip)
    elif os_kind == 'linux' and not rdp_listening(ip, port):
        return None, (jsonify({'error': 'This Linux desktop has no RDP server (xrdp) - open it with SPICE or VNC',
                               'code': 'NO_RDP'}), 409)
    portal_user = username
    sso_rdp = False
    rdp_cert = None
    # a desktop joined to the bundled directory: the sign-in is the directory's (MOAVI\alice)
    username = directory.desktop_login(desk['id'], username)
    if protocol == 'rdp' and os_kind == 'windows' and not agent_up:
        # the agent did not answer now: every step below runs through it and would wait out its timeout
        # (the connect never answered). The .rdp goes out as it is; the desktop's sign-in screen is the fallback
        logging.info(f"[VLAB] {desk.get('name')}: guest agent did not answer - RDP connect without the desktop steps")
    elif protocol == 'rdp' and os_kind == 'windows':
        # 데스크톱 자동 로그인 (pool desktop_sso): the RDP session signs this user in with a certificate
        # of a few minutes, no password (pegaprox/api/vlab_logon.py). Through Warpgate as it is; on the
        # devices route (RD Gateway) the desktop takes RDP without NLA and the .rdp asks for nothing
        from pegaprox.api.vlab_warpgate import warpgate_serves_rdp
        from pegaprox.vlab import rdpgw
        from pegaprox.api.vlab_logon import arm_for_connect, rdp_nla_off, sso_on
        devices = pol['rdp_route'] == 'devices' and rdpgw.is_enabled()
        # the guest agent steps run side by side: each is a few guest round trips (seconds on a busy
        # desktop), one after the other they added up before the client got its .rdp
        steps = {'devices': lambda: rdp_device_policy(desk, mgr, node, pol)}
        if devices or not warpgate_serves_rdp(protocol):
            # the .rdp goes to the desktop itself (RD Gateway or direct): MOAVI Desk remembers its certificate
            steps['cert'] = lambda: rdp_cert_hashes(desk, mgr, node)
        if warpgate_serves_rdp(protocol) and not devices:
            # Warpgate opens RDP with the desktop's own NLA service account (made once per desktop).
            # Not on the devices route: the RD Gateway goes to the desktop itself, Warpgate is not on the way
            from pegaprox.api.vlab_warpgate import prepare_windows_nla
            steps['wgnla'] = lambda: prepare_windows_nla(desk, mgr, node)
        if devices and sso_on(pool):
            steps['nla'] = lambda: rdp_nla_off(desk, mgr, node)
            steps['arm'] = lambda: arm_for_connect(desk, mgr, node, portal_user, pool)
        elif warpgate_serves_rdp(protocol) and not devices:
            steps['arm'] = lambda: arm_for_connect(desk, mgr, node, portal_user, pool)
        done = _side_by_side(steps)
        sso_rdp = bool(done.get('nla'))
        if done.get('cert'):
            rdp_cert = {'host': ip, 'port': port, **done['cert']}
    if protocol == 'rdp' and pol['rdp_route'] == 'devices':
        # the pool's devices route: the .rdp through the bundled RD Gateway (rdpgw) with a token for
        # this desktop only; drives, printers and USB as the policy says (pegaprox/api/vlab_warpgate.py)
        from pegaprox.api.vlab_warpgate import rdp_answer_via_rdpgw
        answer, err = rdp_answer_via_rdpgw(desk, username, ip, port, pol, sso=sso_rdp)
        if err:
            return None, err
        if answer:
            if rdp_cert:
                answer['rdp_cert'] = rdp_cert
            return answer, None
    if protocol == 'rdp':
        # "RDP through Warpgate" on: an .rdp aimed at Warpgate with a single-use ticket
        # (pegaprox/api/vlab_warpgate.py). Warpgate down: refused (WG_DOWN) unless the admin allowed
        # the direct fallback. Switch off: the direct file as before
        from pegaprox.api.vlab_warpgate import rdp_answer_via_warpgate
        answer, err = rdp_answer_via_warpgate(desk, username, ip, pol)
        if err:
            return None, err
        if answer:
            return answer, None
        out = {'type': 'rdp', 'rdp': rdp_file({'address': ip, 'port': port}, username, pol), 'filename': f"{desk['name']}.rdp"}
        if rdp_cert:
            out['rdp_cert'] = rdp_cert
        return out, None
    return None, _bad('protocol must be rdp')


@bp.route('/api/vlab/me/external/<eid>/web', methods=['GET'])
@require_auth(perms=['vlab.desk'])
def my_external_web(eid):
    """Browser RDP to an external desktop: through 보안 게이트웨이 (its web UI opens the PC). There is no
    other browser path: with Warpgate off, WG_OFF."""
    ext = catalog.get_external(eid)
    if not ext or ext['assigned_user'] != _user():
        return _bad('External desktop not found', 404)
    from pegaprox.api.vlab_warpgate import external_web_via_warpgate
    url, err = external_web_via_warpgate(ext, _user())
    if err:
        return err
    return jsonify({'url': url, 'via': 'warpgate'})


# --- golden image rollout ----------------------------------------------------------------

MAX_ROLLOUT = 20


@bp.route('/api/vlab/admin/golden-images/<gid>/rollout', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def rollout_golden(gid):
    """Bring a pool's desktops to the image's current version (design 6-3, method A): a new full
    clone per desktop, the user moved over (VM access too), the old desktop out of the pool.
    Desktops in a session now are left for the next run. With delete_old, a stopped old VM is deleted."""
    img, err = _golden_or_error(gid)
    if err:
        return err
    if not img['current_version']:
        return _bad('Make a version of the image first', 409)
    data = _body()
    pool, err = core._pool_or_error(str(data.get('pool_id') or ''))
    if err:
        return err
    if pool['cluster_id'] != img['cluster_id']:
        return _bad('The pool is on another cluster than the image', 409)
    delete_old = data.get('delete_old') is True
    mgr = cluster_managers.get(pool['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return _bad('Cluster not connected', 503)
    from pegaprox.api.helpers import acting_user
    from pegaprox.utils.rbac import TenantRangeUnknown, tenant_vmid_range
    versions = catalog.desktop_versions(gid)
    busy = store.open_session_desktops()
    todo, skipped = [], []
    for d in store.list_desktops(pool['id']):
        if versions.get(d['id']) == img['current_version']:
            continue
        if d['id'] in busy or d.get('state') in ('provisioning', 'resetting'):
            skipped.append(d['name'])
            continue
        todo.append(d)
    todo = todo[:MAX_ROLLOUT]
    if not todo:
        return jsonify({'replaced': [], 'skipped': skipped, 'failed': None})
    live = core._vm_states(pool['cluster_id'])
    node = (live.get(int(img['vmid'])) or {}).get('node') or img['node']
    try:
        tenant_range = tenant_vmid_range((acting_user() or {}).get('tenant_id') or 'default')
    except TenantRangeUnknown:
        return _bad('Tenant settings unavailable - nothing changed', 503)
    start = 0
    if not tenant_range[0]:
        nxt = mgr.get_next_vmid()
        if isinstance(nxt, dict) and nxt.get('success'):
            start = int(nxt.get('vmid') or 0)
    vmids = core._free_vmids(pool['cluster_id'], len(todo), start, tenant_range, live)
    replaced, failure = [], None
    for old, vmid in zip(todo, vmids):
        r = mgr.clone_vm(node, int(img['vmid']), 'qemu', vmid, name=old['name'], full=True, snapname=img['current_version'],
                         description=f"MOAVI Desk pool '{pool['name']}' from golden image '{img['name']}' {img['current_version']}")
        if not isinstance(r, dict) or not r.get('success'):
            failure = {'name': old['name'], 'error': str((r or {}).get('error') if isinstance(r, dict) else r)[:300]}
            break
        new = store.add_desktop(pool, node, vmid, old['name'], 'qemu', state='provisioning')
        catalog.set_desktop_version(new['id'], gid, img['current_version'])
        user = old['assigned_user']
        if user:
            core._acl_set(pool['cluster_id'], vmid, user, True)
            store.set_assignment(new['id'], user)
            core._acl_set(old['cluster_id'], old['vmid'], user, False)
        store.remove_desktop(old['id'])
        catalog.forget_desktop_version(old['id'])
        deleted = False
        if delete_old and (live.get(int(old['vmid'])) or {}).get('status') == 'stopped':
            dr = mgr.delete_vm(live.get(int(old['vmid']), {}).get('node') or old['node'], int(old['vmid']), old['vm_type'], purge=True)
            deleted = isinstance(dr, dict) and bool(dr.get('success'))
        replaced.append({'name': old['name'], 'old_vmid': old['vmid'], 'new_vmid': vmid, 'user': user, 'old_deleted': deleted})
        if user:
            from pegaprox.api.vlab_notices import desktop_replaced
            desktop_replaced(user, old['name'], img['name'], img['current_version'])
    log_audit(_user(), 'vlab.golden.rollout', f"pool '{pool['name']}' -> {img['current_version']}: {len(replaced)} replaced, "
              f"{len(skipped)} in use" + (f", stopped at {failure['name']}" if failure else ''), get_client_ip())
    return jsonify({'replaced': replaced, 'skipped': skipped, 'failed': failure}), (200 if not failure else (207 if replaced else 502))


# --- board loans -------------------------------------------------------------------------

def _detach_board(b):
    """Take the board off its desktop. Returns an error text or None."""
    desk = store.get_desktop(b['attached_desktop']) if b['attached_desktop'] else None
    if desk and (b.get('target') or 'usb') == 'usb':     # a network board: only the grant ends
        mgr = cluster_managers.get(desk['cluster_id'])
        if not mgr or not getattr(mgr, 'is_connected', False):
            return 'cluster not connected'
        live = core._vm_states(desk['cluster_id']).get(int(desk['vmid'])) or {}
        r = mgr.update_vm_config(live.get('node') or desk['node'], int(desk['vmid']), 'qemu', {'delete': BOARD_SLOT})
        if not isinstance(r, dict) or not r.get('success'):
            return str((r or {}).get('error') if isinstance(r, dict) else r)[:200] or 'update failed'
    catalog.set_board_attachment(b['id'], None, None, '')
    return None


def board_tick(now_iso=None):
    """Detach the boards whose loan has ended (the minute loop). Returns (done, failed)."""
    from pegaprox.core import ha
    done = failed = 0
    for b in catalog.due_boards(now_iso or store.now()):
        if not ha.confirm_step(f"vLAB board loan end {b['id']}"):
            break
        err = _detach_board(b)
        from pegaprox.api import vlab_notices
        from pegaprox.vlab import notices
        if err:
            failed += 1
            logging.warning(f"[VLAB] board {b['name']} not detached at loan end: {err}")
            if notices.once(f"board_fail:{b['id']}:{b['lease_until']}"):
                vlab_notices.board_return_failed(b, err)
        else:
            done += 1
            log_audit('system', 'vlab.board.return', f"board '{b['name']}': loan to {b['lease_user'] or '-'} ended", '')
            vlab_notices.board_returned(b, b['lease_user'])
    return done, failed


# --- licence server watch ----------------------------------------------------------------

LICENSE_EVERY = 300
_license_last = [0.0]


def _alert(title, text, data, channels=None):
    """Licence alerts go to the webhook channels (every one, or the ids in `channels`) and the
    alert mail recipients."""
    try:
        from pegaprox.utils.webhooks import send_to_channels
        send_to_channels(dict(data, title=title, message=text, source='moavi-desk', severity=data.get('severity', 'critical')), channels)
    except Exception as e:
        logging.warning(f'[VLAB] licence alert webhooks: {e}')
    try:
        from pegaprox.api.helpers import load_server_settings
        from pegaprox.utils.email import send_email
        rcpt = (load_server_settings() or {}).get('alert_email_recipients') or []
        if rcpt:
            send_email(rcpt, f'[MOAVI Desk] {title}', text, None)
    except Exception as e:
        logging.warning(f'[VLAB] licence alert mail: {e}')


def license_tick(force=False):
    """Check every watched licence server's ports (every 5 minutes); alert when one stops
    answering and again when it is back. Returns the number checked."""
    if not force and time.time() - _license_last[0] < LICENSE_EVERY:
        return 0
    _license_last[0] = time.time()
    n = 0
    for s in catalog.list_license_servers():
        if not s.get('watch', 1):
            continue
        detail = []
        for port in s['ports']:
            ok, ms, err = _tcp_probe(s['host'], port)
            detail.append({'port': port, 'ok': ok, 'ms': ms, 'error': err})
        ok = bool(detail) and all(d['ok'] for d in detail)
        was = s.get('last_ok')
        catalog.mark_license_server(s['id'], ok, detail)
        n += 1
        down = ', '.join(str(d['port']) for d in detail if not d['ok'])
        if not ok and not s.get('alerted_at'):
            _alert(f"라이선스 서버 응답 없음: {s['name']}", f"{s['name']} ({s['host']}) 포트 {down} 가 응답하지 않습니다.",
                   {'kind': 'license_down', 'server': s['name'], 'host': s['host'], 'ports': down})
            catalog.mark_license_alerted(s['id'], store.now())
            log_audit('system', 'vlab.license.down', f"licence server '{s['name']}' ports {down} not answering", '')
        elif ok and s.get('alerted_at'):
            _alert(f"라이선스 서버 복구: {s['name']}", f"{s['name']} ({s['host']}) 의 모든 포트가 다시 응답합니다.",
                   {'kind': 'license_up', 'server': s['name'], 'host': s['host'], 'severity': 'info'})
            catalog.mark_license_alerted(s['id'], None)
            log_audit('system', 'vlab.license.up', f"licence server '{s['name']}' answers again", '')
        elif ok and was is None:
            pass
    # the seats of the servers that read them (lmstat per feature, pegaprox/api/vlab_license.py)
    from pegaprox.api.vlab_license import usage_tick
    try:
        usage_tick()
    except Exception as e:
        logging.warning(f'[VLAB] licence seats: {e}')
    return n


# --- build job queue ---------------------------------------------------------------------

MAX_OUTPUT = 20000


def _agent(mgr, node, vmid, path):
    return f"https://{mgr.host}:{mgr.api_port}/api2/json/nodes/{node}/qemu/{int(vmid)}/agent/{path}"


def _start_job(job, desk, mgr, node, as_user=None, argv=None):
    """as_user: a job in the user's scratch folder runs as that user (their files, their uid on
    the NAS) and makes its own folder first. argv: a GPU job's own (research.job_argv)."""
    if argv is None:
        wd = shlex.quote(job['workdir']) if job['workdir'] else ''
        cmd = job['command'] if not wd else (f"mkdir -p {wd} && cd {wd} && {job['command']}" if as_user else f"cd {wd} && {job['command']}")
        argv = ['/bin/bash', '-lc', cmd]
        if as_user:
            argv = ['runuser', '-u', as_user, '--'] + argv
    resp = mgr._api_post(_agent(mgr, node, desk['vmid'], 'exec'), data={'command': argv})
    if getattr(resp, 'status_code', 0) != 200:
        return None, (getattr(resp, 'text', '') or 'guest agent refused')[:300]
    try:
        pid = (resp.json().get('data') or {}).get('pid')
    except Exception:
        pid = None
    return pid, (None if pid else 'guest agent returned no pid')


def _stop_job(job, desk, mgr, node):
    """End a running job on its build VM: a GPU job's whole session (it runs under setsid), a
    plain build its process and the children of it. Error text or None."""
    from pegaprox.vlab import research
    pid = int(job['pid'] or 0)
    if not pid:
        return 'the job has no process id'
    if research.is_gpu_job(job):
        env = research.loads(job.get('env'), {})
        pool = store.get_pool(job['pool_id']) or {}
        runtime = research.pool_gpu_jobs(pool.get('settings'), core._gpu_policy(pool.get('settings')))['runtime']
        argv = research.stop_argv(pid, f"moavi-{job['id']}" if env.get('kind') == 'container' else None, runtime)
    else:
        argv = ['/bin/sh', '-c', f'pkill -TERM -P {pid}; kill -TERM {pid}; exit 0']
    try:
        resp = mgr._api_post(_agent(mgr, node, desk['vmid'], 'exec'), data={'command': argv})
    except Exception as e:
        return str(e)[:300]
    return None if getattr(resp, 'status_code', 0) == 200 else (getattr(resp, 'text', '') or 'guest agent refused')[:300]


def _job_node(desk):
    return (core._vm_states(desk['cluster_id']).get(int(desk['vmid'])) or {}).get('node') or desk['node']


def refresh_jobs(pool_id=None):
    """Bring the queue up to date: read the running jobs' state from the guest agent (a GPU job
    past its time limit is stopped), tell the owners of the jobs that ended, then start queued
    jobs on free build VMs (_run_queue). Runs when the job lists are read, when a job is sent
    and every minute (pegaprox/vlab/loans.py)."""
    from pegaprox.core import ha
    from pegaprox.vlab import research
    ended = []
    for job in catalog.jobs_in('running', pool_id):
        desk = store.get_desktop(job['desktop_id']) if job['desktop_id'] else None
        mgr = cluster_managers.get(desk['cluster_id']) if desk else None
        if not desk or not mgr or not getattr(mgr, 'is_connected', False):
            continue
        node = _job_node(desk)
        try:
            resp = mgr._api_get(_agent(mgr, node, desk['vmid'], 'exec-status'), params={'pid': job['pid']})
            st = (resp.json().get('data') or {}) if getattr(resp, 'status_code', 0) == 200 else {}
        except Exception:
            st = {}
        if st.get('exited'):
            code = st.get('exitcode')
            out = (st.get('out-data') or '')[-MAX_OUTPUT:]
            err = (st.get('err-data') or '')[-4000:]
            if research.is_gpu_job(job) and code not in (0, None):
                err = (research.job_error(code) or '') + ('\n' if err and research.job_error(code) else '') + err
            catalog.update_build_job(job['id'], status='done' if code in (0, None) else 'failed', exit_code=code,
                                     output=out, error=err, finished_at=store.now())
            if ha.is_active():
                # the result files: listed, and kept on the NAS (pegaprox/api/vlab_builds.py)
                from pegaprox.api.vlab_builds import collect
                collect(catalog.get_build_job(job['id']), desk, mgr, node)
            ended.append(job['id'])
        elif research.is_gpu_job(job) and _past_limit(job):
            # the guest's own timeout did not end it (no coreutils timeout, a hung container)
            if not ha.confirm_step(f"vLAB GPU job time limit {job['id']}"):
                break
            e = _stop_job(job, desk, mgr, node)
            catalog.update_build_job(job['id'], status='failed', finished_at=store.now(),
                                     error='time limit reached: stopped by MOAVI Desk' + (f' ({e})' if e else ''))
            log_audit('system', 'vlab.gpujob.timeout', f"job '{job['name']}' of {job['username']} on {desk['name']}", '')
            ended.append(job['id'])
    if ended and ha.is_active():
        from pegaprox.api.vlab_research import notify_ended
        notify_ended(ended)
    _run_queue()


def _past_limit(job, grace_min=10):
    from pegaprox.vlab import research
    start = research.parse(job.get('started_at'))
    minutes = int(job.get('max_minutes') or 0)
    return bool(start and minutes) and (research.utcnow() - start).total_seconds() > (minutes + grace_min) * 60


def _run_queue():
    """Start what the queue says may start now (research.plan: fair share, quotas, the oldest
    GPU job keeps its GPUs). A plain build takes a whole free build VM; a GPU job takes free GPUs
    of a VM of its pool - or of any GPU pool granted to its owner when it names none."""
    from pegaprox.core import ha
    from pegaprox.vlab import research
    from pegaprox.api import vlab_research as rsch
    queued = catalog.jobs_in('queued')
    if not queued:
        return
    failed = []
    try:
        _place_jobs(queued, failed)
    finally:
        if failed and ha.is_active():
            # a job that could not start is told like one that ended (notify_ended)
            rsch.notify_ended(failed)


def _place_jobs(queued, failed):
    """_run_queue's work: plan, then start each placed job (each start confirms the lease)."""
    from pegaprox.core import ha
    from pegaprox.vlab import research
    from pegaprox.api import vlab_research as rsch
    from pegaprox.api import vlab_notices
    ctx = rsch.queue_context(queued)
    placed, why, _ = research.plan(ctx['jobs'], ctx['vms'], ctx['usage'], ctx['quotas_of'],
                                   ctx['settings']['starve_minutes'])
    why.update(ctx['why'])
    for job in ctx['all']:
        reason = why.get(job['id'], '')
        if job['status'] == 'queued' and job.get('wait_reason', '') != reason and job['id'] not in {j['id'] for j, _, _ in placed}:
            catalog.update_build_job(job['id'], wait_reason=reason)
    for job, v, idx in placed:
        pool = ctx['pools'][v['pool_id']]
        d = v['desk']
        mgr = cluster_managers.get(pool['cluster_id'])
        node = v['node']
        # the build VM is asked to mount and then to run: steps an automation takes (HA 5.2)
        if not ha.confirm_step(f"vLAB build job start {job['id']}"):
            break
        st = storage_on_connect(d, pool, mgr, node, job['username'])
        cfg = storage_config(pool['id']) if st else None
        scratch = _scratch_dir(pool, job['username'])
        workdir = job['workdir'] or (f"{scratch}/{job['id']}" if scratch and research.is_gpu_job(job) else '')
        if not workdir and research.is_gpu_job(job):
            workdir = f"/var/tmp/moavi-jobs/{job['id']}"
        on_nas = bool(cfg and workdir.startswith(cfg['linux_path'] + '/'))
        if on_nas and st['ok'] is False:
            # the job would start in a folder that is not there; say why instead
            catalog.update_build_job(job['id'], status='failed', desktop_id=d['id'], pool_id=pool['id'], finished_at=store.now(),
                                     error=f"shared storage not ready on {d['name']}: {st['code']} {st['detail']}"[:300])
            failed.append(job['id'])
            continue
        mine = bool(on_nas and scratch and workdir.startswith(scratch + '/'))
        as_user = nas.guest_name(job['username']) if mine else None
        argv = None
        if research.is_gpu_job(job):
            conf = research.pool_gpu_jobs(pool.get('settings'), core._gpu_policy(pool.get('settings')))
            argv = research.job_argv(research.job_script(dict(job), workdir, idx, conf['runtime']), as_user)
        pid, err = _start_job(dict(job, workdir=workdir), d, mgr, node, as_user=as_user, argv=argv)
        if err:
            catalog.update_build_job(job['id'], status='failed', desktop_id=d['id'], pool_id=pool['id'], error=err,
                                     finished_at=store.now())
            failed.append(job['id'])
        else:
            catalog.update_build_job(job['id'], status='running', desktop_id=d['id'], pool_id=pool['id'], pid=pid,
                                     started_at=store.now(), workdir=workdir, gpu_index=','.join(str(i) for i in idx),
                                     wait_reason='')
            gpus = f" GPU {','.join(str(i) for i in idx)}" if idx else ''
            log_audit(job['username'], 'vlab.build.start', f"build '{job['name']}' on {d['name']} (qemu/{d['vmid']}){gpus}", '')
            if ha.is_active():
                vlab_notices.job_started(dict(job, workdir=workdir), d['name'], idx)


def _job_view(j):
    from pegaprox.vlab import research
    desk = store.get_desktop(j['desktop_id']) if j.get('desktop_id') else None
    pool = store.get_pool(j['pool_id']) if j.get('pool_id') else None
    from pegaprox.api.vlab_builds import job_extra_view
    return dict(j, desktop=desk['name'] if desk else None, pool=pool['name'] if pool else None,
                env=research.loads(j.get('env'), {}) or None, notify=research.loads(j.get('notify'), {}),
                gpu_index=[int(x) for x in str(j.get('gpu_index') or '').split(',') if x.strip().isdigit()],
                gpu_job=research.is_gpu_job(j), **job_extra_view(j))


def _add_job(pool, username, name, command, workdir, extra=None):
    """A queued job; with no work folder and shared storage on, it gets scratch/<user>/<job id>.
    pool None: a GPU job the queue places in any GPU pool granted to the user."""
    extra = dict(extra or {})
    if extra:
        extra['department_id'] = catalog.department_of(username) or ''
    job = catalog.add_build_job(pool['id'] if pool else '', username, name, command, workdir, **extra)
    base = '' if workdir or not pool else _scratch_dir(pool, username)
    return catalog.update_build_job(job['id'], workdir=f"{base}/{job['id']}") if base else job


def _job_body(owner=None):
    """(pool or None, name, command, workdir, GPU fields). A GPU job may leave the pool to the queue."""
    from pegaprox.vlab import research
    data = _body()
    pid = str(data.get('pool_id') or '')
    pool = store.get_pool(pid) if pid else None
    if pid and (not pool or pool['type'] != 'buildfarm' or not core._can_reach(pool['cluster_id'])):
        raise LookupError('Build farm pool not found')
    if not pool and not data.get('gpus'):
        raise LookupError('Build farm pool not found')
    name = _text(data, 'name', 80, required=True)
    command = _text(data, 'command', 2000, required=True)
    workdir = _text(data, 'workdir', 300)
    conf = research.pool_gpu_jobs(pool.get('settings'), core._gpu_policy(pool.get('settings'))) if pool else None
    gpu = bool(data.get('gpus') or data.get('env') or data.get('max_minutes'))
    extra = research.job_extra(data, conf['max_minutes'] if conf else 0,
                               research.get_settings()['default_max_minutes'] if gpu else 0)
    if extra.get('gpus'):
        if conf and (conf['gpus_per_vm'] < extra['gpus'] or not research.kind_matches(extra['gpu_kind'], conf['kind'])):
            raise ValueError(f"The build VMs of '{pool['name']}' have {conf['gpus_per_vm']} GPU(s)"
                             + (f" ({conf['kind']})" if conf['kind'] else '') + ' - fewer or of another kind than asked')
        if not pool and owner:
            from pegaprox.api.vlab_research import candidate_pools
            if not candidate_pools(owner, extra['gpus'], extra['gpu_kind']):
                raise PermissionError('No GPU build pool you may use has that many GPUs of that kind')
    return pool, name, command, workdir, extra


def _submit_error(e):
    if isinstance(e, LookupError):
        return _bad(str(e), 404)
    if isinstance(e, PermissionError):
        return jsonify({'error': str(e), 'code': 'NO_GPU_POOL'}), 409
    return _bad(str(e))


@bp.route('/api/vlab/me/build-jobs', methods=['GET'])
@require_auth(perms=['vlab.desk'])
def my_build_jobs():
    from pegaprox.vlab import research
    refresh_jobs()
    pools = []
    for p in store.list_pools():
        if p['type'] == 'buildfarm' and core._can_reach(p['cluster_id']) and granted(p['id'], _user()):
            conf = research.pool_gpu_jobs(p.get('settings'), core._gpu_policy(p.get('settings')))
            pools.append({'id': p['id'], 'name': p['name'], 'workdir': _scratch_dir(p, _user()),
                          'gpus_per_vm': conf['gpus_per_vm'], 'gpu_kind': conf['kind'], 'max_minutes': conf['max_minutes'],
                          'runtime': conf['runtime']})
    return jsonify({'jobs': [_job_view(j) for j in catalog.list_build_jobs(username=_user(), limit=100)], 'pools': pools})


@bp.route('/api/vlab/me/build-jobs', methods=['POST'])
@require_auth(perms=['vlab.desk'])
def submit_build_job():
    from pegaprox.vlab import research
    try:
        pool, name, command, workdir, extra = _job_body(owner=_user())
    except (LookupError, ValueError, PermissionError) as e:
        return _submit_error(e)
    if pool and not granted(pool['id'], _user()):
        return _bad('Build farm pool not found', 404)
    queued = catalog.jobs_in('queued')
    if len(queued) >= 500:
        return _bad('The build queue is full', 429)
    if sum(1 for j in queued if j['username'] == _user()) >= research.get_settings()['max_queued_per_user']:
        return _bad('You have as many jobs waiting as one may', 429)
    job = _add_job(pool, _user(), name, command, workdir, extra)
    where = f"pool '{pool['name']}'" if pool else 'any GPU pool'
    log_audit(_user(), 'vlab.build.submit', f"build '{name}' to {where}" + (f" ({extra['gpus']} GPU)" if extra.get('gpus') else ''),
              get_client_ip())
    refresh_jobs(pool['id'] if pool else None)
    return jsonify({'job': _job_view(catalog.get_build_job(job['id']))}), 201


def _cancel(job):
    if job['status'] != 'queued':
        return _bad('Only a queued job can be cancelled (a running build ends on its build VM)', 409)
    return jsonify({'job': _job_view(catalog.update_build_job(job['id'], status='cancelled', finished_at=store.now()))})


@bp.route('/api/vlab/me/build-jobs/<jid>/cancel', methods=['POST'])
@require_auth(perms=['vlab.desk'])
def cancel_my_build_job(jid):
    job = catalog.get_build_job(jid)
    if not job or job['username'] != _user():
        return _bad('Job not found', 404)
    return _cancel(job)


@bp.route('/api/vlab/admin/build-jobs', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def list_build_jobs():
    pool_id = request.args.get('pool_id') or None
    refresh_jobs(pool_id)
    jobs = catalog.list_build_jobs(pool_id=pool_id, limit=300)
    return jsonify({'jobs': [_job_view(j) for j in jobs],
                    'counts': {s: sum(1 for j in jobs if j['status'] == s) for s in catalog.JOB_STATES}})


@bp.route('/api/vlab/admin/build-jobs', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def admin_submit_build_job():
    """Send a job on someone's behalf (or the admin's own)."""
    from pegaprox.utils.auth import load_users
    owner = str(_body().get('username') or '').strip() or _user()
    if owner not in load_users():
        return _bad('No such user')
    try:
        pool, name, command, workdir, extra = _job_body(owner=owner)
    except (LookupError, ValueError, PermissionError) as e:
        return _submit_error(e)
    job = _add_job(pool, owner, name, command, workdir, extra)
    where = f"pool '{pool['name']}'" if pool else 'any GPU pool'
    log_audit(_user(), 'vlab.build.submit', f"build '{name}' for {owner} to {where}", get_client_ip())
    refresh_jobs(pool['id'] if pool else None)
    return jsonify({'job': _job_view(catalog.get_build_job(job['id']))}), 201


@bp.route('/api/vlab/admin/build-jobs/<jid>/cancel', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def cancel_build_job(jid):
    job = catalog.get_build_job(jid)
    if not job:
        return _bad('Job not found', 404)
    return _cancel(job)


# --- card usage report -------------------------------------------------------------------

@bp.route('/api/vlab/admin/reports/cards', methods=['GET'])
@require_auth(perms=['vlab.report.view'])
def card_report():
    """Loans per card over the last N days: how many, hours in the window, users, lent now, and
    what the card really did in that time (pegaprox/api/vlab_work.py samples): average use,
    hours under the reclaim threshold or with the desktop off, hours measured."""
    from datetime import timedelta
    from pegaprox.api.vlab_work import lease_use, settings as work_settings
    from pegaprox.vlab.workload import iso as _iso
    try:
        days = max(1, min(366, int(request.args.get('days') or 30)))
    except ValueError:
        return _bad('days must be a number')
    now = datetime.now()
    since = now - timedelta(days=days)
    parse = lambda s: datetime.fromisoformat(s[:19]) if s else None   # noqa: E731
    cards = {}
    for l in store.list_leases(active_only=False, limit=20000):
        start = parse(l['starts_at'])
        end = parse(l['returned_at']) or (now if l['state'] == 'active' else parse(l['ends_at']) or now)
        if not start or end < since:
            continue
        hours = max(0.0, (min(end, now) - max(start, since)).total_seconds() / 3600)
        key = l['resource_name'] or l['resource_id']
        c = cards.setdefault(key, {'card': key, 'resource_id': l['resource_id'], 'loans': 0, 'hours': 0.0, 'users': set(),
                                   'active': 0, 'lease_ids': []})
        c['lease_ids'].append(l['id'])
        c['loans'] += 1
        c['hours'] += hours
        c['users'].add(l['username'])
        c['active'] += 1 if l['state'] == 'active' else 0
    threshold = work_settings()['reclaim']['threshold_pct']
    use = lease_use({lid for c in cards.values() for lid in c['lease_ids']},
                    _iso(since.astimezone()), threshold)
    for c in cards.values():
        parts = [use[lid] for lid in c.pop('lease_ids') if lid in use]
        measured = sum(p['measured_hours'] for p in parts)
        c['measured_hours'] = round(measured, 1)
        c['idle_hours'] = round(sum(p['idle_hours'] for p in parts), 1)
        c['unmeasured_hours'] = round(sum(p['unmeasured_hours'] for p in parts), 1)
        c['util_avg'] = (round(sum(p['util_avg'] * p['measured_hours'] for p in parts if p['util_avg'] is not None) / measured, 1)
                         if measured else None)
    rows = sorted(({**c, 'hours': round(c['hours'], 1), 'users': sorted(c['users']),
                    'use_pct': round(100 * c['hours'] / (days * 24), 1)} for c in cards.values()),
                  key=lambda r: -r['hours'])
    if request.args.get('format') == 'csv':
        from flask import Response
        lines = ['card,loans,hours,use_pct,util_avg,idle_hours,measured_hours,users,lent_now']
        for r in rows:
            lines.append(','.join([_csv(r['card']), str(r['loans']), str(r['hours']), str(r['use_pct']),
                                   '' if r['util_avg'] is None else str(r['util_avg']), str(r['idle_hours']),
                                   str(r['measured_hours']), _csv(' '.join(r['users'])), str(r['active'])]))
        return Response('﻿' + '\n'.join(lines) + '\n', mimetype='text/csv; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="card-usage-{days}d.csv"'})
    return jsonify({'days': days, 'cards': rows, 'total_hours': round(sum(r['hours'] for r in rows), 1),
                    'idle_threshold_pct': threshold})


def _csv(v):
    v = str(v)
    return '"' + v.replace('"', '""') + '"' if any(ch in v for ch in ',"\n') else v


# --- VM build: the ISO library and new VMs (가상머신 > ISO · 이미지 관리, VM 만들기) -------
#
# The console speaks /api/vlab/* only (its README, 구조), and ISO upload, download from a
# URL and creating a VM from an ISO were core routes. These wrappers stay thin: each checks
# what the console may send, keeps it to ISOs and to the fields the wizard has, and hands
# the request on to the core route that does the work - so the core's permissions, its
# SSRF guard on URLs, the tenant quota and VMID range on a create, and its audit stay the
# one place they are. What the core has no route for (a VM's console outside a pool, turning
# a VM into a template, a task's progress) is a manager call here, gated like the core would.

_NODE_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9.-]{0,62}')
_STORE_RE = re.compile(r'[A-Za-z][A-Za-z0-9._-]{0,63}')
_ISO_NAME_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._+-]{0,190}\.iso', re.I)
_BRIDGE_RE = re.compile(r'[A-Za-z][A-Za-z0-9._-]{0,15}')
_VM_NAME_RE = re.compile(r'[A-Za-z0-9]([A-Za-z0-9.-]{0,61}[A-Za-z0-9])?')
_CHECKSUM_ALGOS = ('md5', 'sha1', 'sha224', 'sha256', 'sha384', 'sha512')
# the task kinds this page follows: an ISO download, an upload, a create, a template
_BUILD_TASKS = ('download', 'imgcopy', 'qmcreate', 'qmtemplate')


def _build_target(cluster_id, node=None, storage=None):
    """The connected manager for the cluster, else the answer to give."""
    if not core._can_reach(cluster_id):
        return None, _bad('Cluster not found', 404)
    if node is not None and not _NODE_RE.fullmatch(node):
        return None, _bad('Invalid node')
    if storage is not None and not _STORE_RE.fullmatch(storage):
        return None, _bad('Invalid storage')
    mgr = cluster_managers.get(cluster_id)
    if not mgr or not getattr(mgr, 'is_connected', False):
        return None, _bad('Cluster not connected', 503)
    if getattr(mgr, 'cluster_type', 'proxmox') != 'proxmox':
        return None, _bad('Only Proxmox clusters build VMs here')
    return mgr, None


def _iso_volid(storage, volid):
    """A volid of an ISO on that storage, nothing else."""
    prefix = f'{storage}:iso/'
    return volid.startswith(prefix) and bool(_ISO_NAME_RE.fullmatch(volid[len(prefix):]))


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/isos', methods=['GET'])
@require_auth(perms=['vlab.pool.view', 'storage.view'])
def build_isos(cluster_id, node):
    """The ISOs a node sees (?storage= for one storage), newest first."""
    storage = request.args.get('storage') or None
    mgr, err = _build_target(cluster_id, node, storage)
    if err:
        return err
    rows = mgr.get_iso_list(node, storage) or []
    out = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict) or not isinstance(r.get('volid'), str):
            continue
        vol = r['volid']
        out.append({'volid': vol, 'name': vol.split('/', 1)[-1], 'storage': r.get('storage') or vol.split(':', 1)[0],
                    'size': core._num(r.get('size')), 'ctime': core._num(r.get('ctime'))})
    out.sort(key=lambda x: (-x['ctime'], x['name']))
    return jsonify({'isos': out})


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/storage/<storage>/upload', methods=['POST'])
@require_auth(perms=['vlab.pool.manage', 'storage.upload'])
def build_upload_iso(cluster_id, node, storage):
    """multipart: file (an .iso), node (the same as the path). The core streams it on to
    the node; the request ends when the node has it."""
    from pegaprox.api import vms as core_vms
    _, err = _build_target(cluster_id, node, storage)
    if err:
        return err
    if request.form.get('node') != node:
        return _bad('node: send the node of the path as a form field')
    if request.form.get('content', 'iso') != 'iso':
        return _bad('Only ISO images are uploaded here')
    f = request.files.get('file')
    if not f or not _ISO_NAME_RE.fullmatch(f.filename or ''):
        return _bad('file: an .iso with letters, digits, dot, dash, underscore or plus in its name')
    return core_vms.upload_to_datastore(cluster_id, storage)


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/storage/<storage>/download-url', methods=['POST'])
@require_auth(perms=['vlab.pool.manage', 'storage.download'])
def build_download_iso(cluster_id, node, storage):
    """{url, filename, content: 'iso', checksum?: 'sha256:<hex>'} - the node fetches the
    URL itself; the answer carries the task (upid) to follow."""
    from pegaprox.api import storage as core_storage
    _, err = _build_target(cluster_id, node, storage)
    if err:
        return err
    data = _body()
    url = data.get('url')
    if not isinstance(url, str) or not re.fullmatch(r'https?://\S{3,2000}', url):
        return _bad('url: an http or https address')
    if not isinstance(data.get('filename'), str) or not _ISO_NAME_RE.fullmatch(data['filename']):
        return _bad('filename: an .iso with letters, digits, dot, dash, underscore or plus in its name')
    if data.get('content', 'iso') != 'iso':
        return _bad('Only ISO images are downloaded here')
    checksum = data.get('checksum')
    if checksum not in (None, ''):
        algo, _, value = str(checksum).partition(':')
        if algo not in _CHECKSUM_ALGOS or not re.fullmatch(r'[0-9a-fA-F]{32,128}', value):
            return _bad(f"checksum: <algorithm>:<hex>, algorithm one of {', '.join(_CHECKSUM_ALGOS)}")
    if set(data) - {'url', 'filename', 'content', 'checksum'}:
        return _bad('Unknown field')
    return core_storage.download_from_url(cluster_id, node, storage)


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/storage/<storage>/isos/<path:volid>', methods=['DELETE'])
@require_auth(perms=['vlab.pool.manage', 'storage.delete'])
def build_delete_iso(cluster_id, node, storage, volid):
    """Delete an ISO (?node= the node of the path); the core refuses while a VM still has it
    in a drive."""
    from pegaprox.api import vms as core_vms
    _, err = _build_target(cluster_id, node, storage)
    if err:
        return err
    if not _iso_volid(storage, volid):
        return _bad('Only ISO images of this storage are deleted here')
    if request.args.get('node') != node:
        return _bad('node: send the node of the path as ?node=')
    return core_vms.delete_datastore_content(cluster_id, storage, volid)


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/tasks/<path:upid>', methods=['GET'])
@require_auth(perms=['vlab.pool.view', 'storage.view'])
def build_task(cluster_id, node, upid):
    """How far a download, upload, create or template task is: {type, running, ok,
    exitstatus, percent, last}. Other kinds of task are not read here."""
    mgr, err = _build_target(cluster_id, node)
    if err:
        return err
    parts = upid.split(':')
    if len(parts) < 8 or parts[0] != 'UPID' or parts[1] != node or parts[5] not in _BUILD_TASKS:
        return _bad('Not a task of this page', 404)
    st = mgr.get_task_status(node, upid)
    if not isinstance(st, dict):
        return _bad('Task not found', 404)
    running = st.get('status') == 'running'
    out = {'type': parts[5], 'running': running, 'ok': (not running) and st.get('exitstatus') == 'OK',
           'exitstatus': None if running else str(st.get('exitstatus') or ''), 'percent': None, 'last': ''}
    log = mgr.get_task_log(node, upid, 50)
    lines = [ln for ln in (log.splitlines() if isinstance(log, str) else []) if ln.strip()]
    if lines:
        out['last'] = lines[-1][:300]
    for ln in reversed(lines):
        m = re.search(r'(\d{1,3}(?:\.\d+)?)\s*%', ln)
        if m:
            out['percent'] = min(100.0, float(m.group(1)))
            break
    if out['ok']:
        out['percent'] = 100.0
    return jsonify(out)


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/networks', methods=['GET'])
@require_auth(perms=['vlab.pool.view', 'node.view'])
def build_networks(cluster_id, node):
    """The bridges (and SDN VNets) a new VM's network card can go on."""
    mgr, err = _build_target(cluster_id, node)
    if err:
        return err
    out = []
    for n in mgr.get_network_list(node) or []:
        if isinstance(n, dict) and isinstance(n.get('iface'), str):
            out.append({'iface': n['iface'], 'type': n.get('type') or '', 'comments': str(n.get('comments') or '').strip(),
                        'vlan_aware': str(n.get('bridge_vlan_aware') or n.get('vlanaware') or '') in ('1', 'True', 'true'),
                        'cidr': str(n.get('cidr') or '')})
    out.sort(key=lambda x: x['iface'])
    return jsonify({'networks': out})


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nextid', methods=['GET'])
@require_auth(perms=['vlab.pool.manage', 'vm.create'])
def build_nextid(cluster_id):
    mgr, err = _build_target(cluster_id)
    if err:
        return err
    r = mgr.get_next_vmid()
    if not isinstance(r, dict) or not r.get('success'):
        return _bad('Could not read the next free VMID', 502)
    return jsonify({'vmid': int(r['vmid'])})


def _whole(lo, hi):
    return lambda v: isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi


def _flag(v):
    return isinstance(v, bool)


def _iso_ref(v):
    # the storage part goes into the drive string too (<volid>,media=cdrom): no ',' or '=' there either
    return (isinstance(v, str) and bool(_STORE_RE.fullmatch(v.split(':', 1)[0]))
            and _iso_volid(v.split(':', 1)[0], v))


# what the wizard sends, and what each may hold. The core writes several into drive strings
# (storage:size,..., bridge=..., <volid>,media=cdrom), so none may carry a comma or '='.
_CREATE_FIELDS = {
    'vmid': _whole(100, 999999999),
    'name': lambda v: isinstance(v, str) and bool(_VM_NAME_RE.fullmatch(v)),
    'ostype': lambda v: v in ('win11', 'win10', 'l26', 'other'),
    'iso': _iso_ref,
    'virtio_iso': _iso_ref,
    'sockets': _whole(1, 4),
    'cores': _whole(1, 128),
    'cpu': lambda v: v in ('host', 'x86-64-v2-AES', 'x86-64-v3', 'kvm64'),
    'memory': _whole(512, 4 * 1024 * 1024),
    'storage': lambda v: isinstance(v, str) and bool(_STORE_RE.fullmatch(v)),
    'disk_size': _whole(1, 65536),
    'disk_type': lambda v: v in ('scsi', 'virtio', 'sata'),
    'disk_discard': _flag,
    'disk_ssd': _flag,
    'disk_iothread': _flag,
    'scsihw': lambda v: v in ('virtio-scsi-single', 'virtio-scsi-pci'),
    'net_model': lambda v: v in ('virtio', 'e1000', 'e1000e', 'rtl8139'),
    'net_bridge': lambda v: isinstance(v, str) and bool(_BRIDGE_RE.fullmatch(v)),
    'net_tag': _whole(1, 4094),
    'net_firewall': _flag,
    'vga': lambda v: v in ('qxl', 'qxl2', 'std', 'virtio'),
    'agent': _flag,
    'bios': lambda v: v in ('seabios', 'ovmf'),
    'machine': lambda v: v in ('q35', 'pc'),
    'efi_storage': lambda v: isinstance(v, str) and bool(_STORE_RE.fullmatch(v)),
    'efi_pre_enroll': _flag,
    'tpm_storage': lambda v: isinstance(v, str) and bool(_STORE_RE.fullmatch(v)),
    'tpm_version': lambda v: v == 'v2.0',
    'onboot': _flag,
}


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/vms', methods=['POST'])
@require_auth(perms=['vlab.pool.manage', 'vm.create'])
def build_create_vm(cluster_id, node):
    """A new VM from an ISO: the fields of _CREATE_FIELDS (name, ostype, iso, storage,
    disk_size and net_bridge required). Windows 11 needs UEFI with q35 and a TPM 2.0 state.
    The core creates it; the answer is the core's {success, vmid, task}."""
    from pegaprox.api import vms as core_vms
    _, err = _build_target(cluster_id, node)
    if err:
        return err
    data = _body()
    unknown = sorted(set(data) - set(_CREATE_FIELDS))
    if unknown:
        return _bad(f"Unknown field: {', '.join(unknown)}")
    for key in ('name', 'ostype', 'iso', 'storage', 'disk_size', 'net_bridge'):
        if data.get(key) in (None, ''):
            return _bad(f'{key} is required')
    for key, ok in _CREATE_FIELDS.items():
        if data.get(key) is not None and not ok(data[key]):
            return _bad(f'Invalid {key}')
    if data['ostype'] == 'win11' and not (data.get('bios') == 'ovmf' and data.get('machine') == 'q35'
                                          and data.get('tpm_storage')):
        return _bad('Windows 11 needs UEFI (bios ovmf, machine q35) and a TPM 2.0 state (tpm_storage)')
    if data.get('vmid') is not None and data['vmid'] in core._vm_states(cluster_id):
        return _bad(f"VMID {data['vmid']} is taken", 409)
    return core_vms.create_vm_api(cluster_id, node)


def _build_vm(cluster_id, vmid):
    """The live guest for a VM-build call, else the answer to give."""
    vm = core._vm_states(cluster_id).get(vmid)
    if not vm:
        return None, _bad(f'VM {vmid} not found on this cluster', 404)
    if (vm.get('type') or 'qemu') != 'qemu':
        return None, _bad('Only virtual machines (QEMU)')
    if vm.get('template'):
        return None, _bad('This VM is a template', 409)
    return vm, None


@bp.route('/api/vlab/admin/clusters/<cluster_id>/vms/<int:vmid>/console', methods=['POST'])
@require_auth(perms=['vlab.pool.manage', 'vm.console'])
def build_console(cluster_id, vmid):
    """noVNC to a VM being installed: {type: 'vnc', ws_path, password, node, name}. A
    stopped VM is started first (409 STARTING, ask again in a moment); one still locked by
    its create answers 409 BUSY."""
    from urllib.parse import quote

    from pegaprox.api.ha import standby_console_refusal
    from pegaprox.utils.auth import request_credential, resolve_authz_user
    from pegaprox.utils.rbac import user_can_access_vm
    from pegaprox.utils.realtime import create_ws_token

    refused = standby_console_refusal()
    if refused:
        return refused
    mgr, err = _build_target(cluster_id)
    if err:
        return err
    vm, err = _build_vm(cluster_id, vmid)
    if err:
        return err
    user = resolve_authz_user(request.session)
    if not user or not user_can_access_vm(user, cluster_id, vmid, 'vm.console', 'qemu'):
        return _bad('Permission denied: vm.console', 403)
    node = vm.get('node') or ''
    if vm.get('status') != 'running':
        if vm.get('lock'):
            return jsonify({'error': f"The VM is locked ({vm.get('lock')}) - try again in a moment", 'code': 'BUSY'}), 409
        if not user_can_access_vm(user, cluster_id, vmid, 'vm.start', 'qemu'):
            return _bad('The VM is not running and you may not start it (vm.start)', 403)
        r = mgr.vm_action(node, vmid, 'qemu', 'start')
        if not isinstance(r, dict) or not r.get('success'):
            msg = str(r.get('error') if isinstance(r, dict) else r)[:200]
            return jsonify({'error': f'Start failed: {msg}', 'code': 'BUSY' if 'lock' in msg.lower() else 'START_FAILED'}), 409
        log_audit(_user(), 'vm.start', f"VM build: start qemu/{vmid} for its console", get_client_ip())
        return jsonify({'error': 'The VM is starting - connect again in a moment', 'code': 'STARTING'}), 409
    result = mgr.get_vnc_ticket(node, vmid, 'qemu')
    if not isinstance(result, dict) or not result.get('success'):
        return _bad(str(result.get('error', 'Console failed') if isinstance(result, dict) else 'Console failed'), 502)
    ws_token = create_ws_token(_user(), user.get('effective_role', user.get('role', 'viewer')), sid=request_credential()[0])
    ticket, port = result.get('ticket') or '', result.get('port') or ''
    ws_path = (f"/api/clusters/{quote(cluster_id, safe='')}/vms/{quote(str(node), safe='')}/"
               f"qemu/{vmid}/vncwebsocket?token={quote(ws_token, safe='')}")
    if ticket and port:
        # as on a desktop's connect: hand vncproxy's ticket/port on (PVE 9.1)
        ws_path += f"&pve_ticket={quote(str(ticket), safe='')}&pve_port={quote(str(port), safe='')}"
    log_audit(_user(), 'vm.console', f"VM build: console to qemu/{vmid}", get_client_ip())
    return jsonify({'type': 'vnc', 'ws_path': ws_path, 'password': ticket, 'node': node,
                    'name': vm.get('name') or f'vm-{vmid}'})


def _template_refused(resp):
    text = str(getattr(resp, 'text', '') or '')
    if 'contains snapshots' in text:
        return jsonify({'error': 'The VM has snapshots - delete them first', 'code': 'HAS_SNAPSHOTS'}), 409
    return _bad(f"Proxmox refused: {text[:200]}", 502)


@bp.route('/api/vlab/admin/clusters/<cluster_id>/templates/<int:vmid>', methods=['DELETE'])
@require_auth(perms=['vlab.pool.manage', 'vm.delete'])
def template_delete(cluster_id, vmid):
    """{confirm_name} - delete a Proxmox template and its disks. Desktops that are full copies of it
    stay; Proxmox itself refuses while a linked clone still needs its disks."""
    from pegaprox.api.vms import _require_vm_access
    mgr, err = _build_target(cluster_id)
    if err:
        return err
    vm = core._vm_states(cluster_id).get(vmid)
    if not vm or not vm.get('template') or vm.get('type') not in ('qemu', 'lxc'):
        return _bad('No such template on the cluster', 404)
    denied = _require_vm_access(cluster_id, vmid, 'vm.delete', vm['type'])   # per-VM ACLs, as the core routes
    if denied:
        return denied
    name = vm.get('name') or f'tpl-{vmid}'
    if str(_body().get('confirm_name') or '') != name:
        return _bad("confirm_name must be the template's name")
    node = vm.get('node') or ''
    if not _NODE_RE.fullmatch(node):
        return _bad('The template has no node', 502)
    r = mgr.delete_vm(node, vmid, vm['type'], purge=True)
    if isinstance(r, dict) and re.search(r'linked clone|in use by|has children', str(r.get('error') or ''), re.I):
        return jsonify({'error': 'A linked clone still uses this template', 'code': 'HAS_CLONES'}), 409
    failed = _failed(r, 'delete')
    if failed:
        return failed
    for p in store.list_pools():             # a later template on this VMID is not the one these pools came from
        s = p.get('settings') or {}
        if p['cluster_id'] == cluster_id and vmid in (s.get('templates') or []):
            store.set_pool_settings(p['id'], dict(s, templates=[t for t in s['templates'] if t != vmid]))
    _ha_forget(mgr, cluster_id, vmid, vm['type'])
    log_audit(_user(), 'vm.deleted', f"vLAB: template '{name}' ({vm['type']}/{vmid}) deleted from {node}", get_client_ip(),
              cluster=core._cluster_name(cluster_id, mgr))
    return jsonify({'success': True})


@bp.route('/api/vlab/admin/clusters/<cluster_id>/vms/<int:vmid>/template', methods=['POST'])
@require_auth(perms=['vlab.pool.manage', 'vm.template'])
def build_make_template(cluster_id, vmid):
    """Turn a finished, shut down VM into a template (템플릿 관리 clones from it). Not for a
    desktop of a pool or a golden image, which stay VMs."""
    mgr, err = _build_target(cluster_id)
    if err:
        return err
    vm, err = _build_vm(cluster_id, vmid)
    if err:
        return err
    from pegaprox.api.vms import _require_vm_access
    denied = _require_vm_access(cluster_id, vmid, 'vm.template', 'qemu')   # per-VM ACLs, as the core routes
    if denied:
        return denied
    if vm.get('status') != 'stopped':
        return _bad('Shut the VM down first', 409)
    if store.desktop_for_vm(cluster_id, vmid):
        return _bad('This VM is a desktop of a pool', 409)
    if catalog.golden_for_vm(cluster_id, vmid):
        return _bad('This VM is a golden image - it stays a VM', 409)
    node = vm.get('node') or ''
    if not _NODE_RE.fullmatch(node):
        return _bad('The VM has no node', 502)
    resp = mgr._api_post(f"https://{mgr.host}:{mgr.api_port}/api2/json/nodes/{node}/qemu/{vmid}/template")
    if resp is None or getattr(resp, 'status_code', 0) != 200:
        return _template_refused(resp)
    _ha_forget(mgr, cluster_id, vmid, 'qemu')      # a template never runs
    try:
        upid = (resp.json() or {}).get('data')
    except Exception:
        upid = None
    log_audit(_user(), 'vm.template', f"VM build: qemu/{vmid} ({vm.get('name') or ''}) made a template", get_client_ip())
    return jsonify({'success': True, 'vmid': vmid, 'task': upid})


# --- notices (플랫폼 설정 > 공지) -------------------------------------------------------
# The core broadcast banners (api/banners.py) with what the console asks of them: a start
# time, kept next to the list under its own key, and the audience everyone or the
# administrators (the core scope roles with the role admin). The core checks, limits and
# write lock are used as they are; a banner made elsewhere with another scope shows as
# audience 'other' and keeps its scope until the audience is set here.

BANNER_AUDIENCES = ('all', 'admins')
ADMIN_ROLE = 'admin'


def _banner_starts():
    from pegaprox.api import banners as bn
    from pegaprox.core.db import get_db
    try:
        raw = get_db().get_server_setting(bn.VLAB_STARTS_KEY, {})
    except Exception as e:
        logging.warning(f'[VLAB] notice start times unreadable: {e}')
        return {}
    return raw if isinstance(raw, dict) else {}


def _save_banner_starts(starts):
    from pegaprox.api import banners as bn
    from pegaprox.core.db import get_db
    get_db().save_server_setting(bn.VLAB_STARTS_KEY, starts)


def _audience_of(b):
    if b.get('scope') == 'everyone':
        return 'all'
    if b.get('scope') == 'roles' and b.get('roles') == [ADMIN_ROLE]:
        return 'admins'
    return 'other'


def _not_started(start, now):
    from pegaprox.api import banners as bn
    try:
        return bool(start) and bn.parse_expiry(start) > now
    except ValueError:
        return False


def _notice(b, starts, now):
    from pegaprox.api import banners as bn
    start = starts.get(b['id'])
    expires, readable = bn._expiry(b)
    if not readable or (expires is not None and expires <= now):
        state = 'ended'
    elif _not_started(start, now):
        state = 'scheduled'
    else:
        state = 'running'
    return {'id': b['id'], 'text': b['text'], 'severity': b['severity'], 'audience': _audience_of(b),
            'starts_at': start or None, 'expires_at': b.get('expires_at'), 'rev': b['rev'], 'state': state,
            'created_at': b.get('created_at'), 'created_by': b.get('created_by'),
            'updated_at': b.get('updated_at'), 'updated_by': b.get('updated_by')}


def _notice_fields(data, current=None):
    """(core fields, start ISO or None, start given) from a request body over the current banner.
    Raises the core's _Refused."""
    from pegaprox.api import banners as bn
    merged = {k: current[k] for k in bn.FIELDS} if current else {}
    for k in ('text', 'severity', 'expires_at'):
        if k in data:
            merged[k] = data[k]
    if 'audience' in data or not current:
        audience = data.get('audience') or 'all'
        if audience not in BANNER_AUDIENCES:
            raise bn._Refused('audience is all or admins')
        if audience == 'all':
            merged.update(scope='everyone', tenants=[], roles=[])
        else:
            merged.update(scope='roles', tenants=[], roles=[ADMIN_ROLE])
    fields = bn._validated(merged, new_expiry=not current or 'expires_at' in data)
    start = None
    if data.get('starts_at'):
        try:
            start = bn.parse_expiry(data['starts_at'])
        except ValueError:
            raise bn._Refused('starts_at is an ISO 8601 time with a timezone, or empty')
        if fields['expires_at'] and start >= bn.parse_expiry(fields['expires_at']):
            raise bn._Refused('The notice must start before it ends')
    return fields, (bn._iso(start) if start else None), 'starts_at' in data


@bp.route('/api/vlab/banners', methods=['GET'])
@require_auth()
def my_notices():
    """The core's banners for the caller, less those that have not started yet."""
    from pegaprox.api import banners as bn
    resp = bn.list_my_banners()
    rows = (resp.get_json(silent=True) or {}).get('banners') or []
    starts, now = _banner_starts(), bn._now()
    out = []
    for b in rows:
        start = starts.get(b['id'])
        if _not_started(start, now):
            continue
        out.append(dict(b, starts_at=start or None))
    return jsonify({'banners': out})


@bp.route('/api/vlab/admin/banners', methods=['GET'])
@require_auth(perms=['admin.settings'])
def list_notices():
    from pegaprox.api import banners as bn
    refusal = bn._refuse_confined()
    if refusal:
        return refusal
    banners = bn.stored_banners()
    if banners is None:
        return _bad('The notices cannot be read right now', 503)
    starts, now = _banner_starts(), bn._now()
    return jsonify({'banners': [_notice(b, starts, now) for b in banners],
                    'limits': {'text': bn.TEXT_MAX, 'count': bn.MAX_BANNERS}})


@bp.route('/api/vlab/admin/banners', methods=['POST'])
@require_auth(perms=['admin.settings'])
def create_notice():
    import secrets
    from pegaprox.api import banners as bn
    refusal = bn._refuse_confined()
    if refusal:
        return refusal
    try:
        fields, start, _ = _notice_fields(_body())
    except bn._Refused as e:
        return _bad(str(e), e.status)
    user, now = _user(), bn._now()
    with bn._write_lock:
        banners = bn.stored_banners()
        if banners is None:
            return _bad('The notices cannot be read right now', 503)
        if len(banners) >= bn.MAX_BANNERS:
            return _bad(f'There are already {bn.MAX_BANNERS} notices - delete one first', 409)
        banner = dict(fields, id=secrets.token_hex(8), rev=1, created_at=bn._iso(now), created_by=user,
                      updated_at=bn._iso(now), updated_by=user)
        starts = _banner_starts()
        if start:
            starts[banner['id']] = start
        try:
            bn._save(banners + [banner])
            _save_banner_starts({k: v for k, v in starts.items() if k in {b['id'] for b in banners} | {banner['id']}})
        except Exception as e:
            logging.error(f'[VLAB] notice not saved: {e}')
            return _bad('The notice could not be saved', 500)
    log_audit(user, 'settings.banner_created', f"Notice {banner['id']} created ({banner['severity']}, "
              f"{_audience_of(banner)}{', from ' + start if start else ''}): {bn._preview(banner['text'])}", get_client_ip())
    return jsonify({'banner': _notice(banner, starts, now)}), 201


@bp.route('/api/vlab/admin/banners/<banner_id>', methods=['PUT'])
@require_auth(perms=['admin.settings'])
def update_notice(banner_id):
    from pegaprox.api import banners as bn
    refusal = bn._refuse_confined()
    if refusal:
        return refusal
    data, user, now = _body(), _user(), bn._now()
    with bn._write_lock:
        banners = bn.stored_banners()
        if banners is None:
            return _bad('The notices cannot be read right now', 503)
        at = next((i for i, b in enumerate(banners) if b['id'] == banner_id), None)
        if at is None:
            return _bad('Notice not found', 404)
        current = banners[at]
        try:
            fields, start, start_given = _notice_fields(data, current)
        except bn._Refused as e:
            return _bad(str(e), e.status)
        starts = _banner_starts()
        if not start_given:
            start = starts.get(banner_id)
            if start and fields['expires_at'] and bn.parse_expiry(start) >= bn.parse_expiry(fields['expires_at']):
                return _bad('The notice must start before it ends')
        changed = [k for k in bn.FIELDS if fields[k] != current[k]]
        if start != starts.get(banner_id):
            changed.append('starts_at')
        if not changed:
            return jsonify({'banner': _notice(current, starts, now), 'changed': []})
        updated = dict(current, **fields, updated_at=bn._iso(now), updated_by=user)
        if 'text' in changed:
            updated['rev'] = current['rev'] + 1
        banners[at] = updated
        if start:
            starts[banner_id] = start
        else:
            starts.pop(banner_id, None)
        try:
            bn._save(banners)
            _save_banner_starts(starts)
        except Exception as e:
            logging.error(f'[VLAB] notice not saved: {e}')
            return _bad('The notice could not be saved', 500)
    log_audit(user, 'settings.banner_updated', f"Notice {banner_id} changed ({', '.join(changed)}): "
              f"{bn._preview(updated['text'])}", get_client_ip())
    return jsonify({'banner': _notice(updated, starts, now), 'changed': changed})


@bp.route('/api/vlab/admin/banners/<banner_id>', methods=['DELETE'])
@require_auth(perms=['admin.settings'])
def delete_notice(banner_id):
    from pegaprox.api import banners as bn
    refusal = bn._refuse_confined()
    if refusal:
        return refusal
    with bn._write_lock:
        banners = bn.stored_banners()
        if banners is None:
            return _bad('The notices cannot be read right now', 503)
        gone = next((b for b in banners if b['id'] == banner_id), None)
        if gone is None:
            return _bad('Notice not found', 404)
        starts = _banner_starts()
        starts.pop(banner_id, None)
        try:
            bn._save([b for b in banners if b['id'] != banner_id])
            _save_banner_starts(starts)
        except Exception as e:
            logging.error(f'[VLAB] notice not deleted: {e}')
            return _bad('The notice could not be deleted', 500)
    log_audit(_user(), 'settings.banner_deleted', f"Notice {banner_id} deleted: {bn._preview(gone['text'])}",
              get_client_ip())
    return jsonify({'success': True})


# --- 가상머신 > 데스크톱(VM) 관리: settings, snapshots, migration, template, delete, console -----
#
# Thin wrappers over the core VM routes (pegaprox/api/vms.py: config, disks, networks,
# snapshots, migrate, DELETE, vnc). They are here, under /api/vlab/admin/desktops/<id>/...,
# because the console only speaks /api/vlab/* (README of makus-vlab-console, 구조), and a pool
# desktop is more than its VM: deleting it or making it a template takes it out of the pool
# store (vlab_desktops) and off the VM ACL, a migration moves the node the store keeps, and the
# desktop's base snapshot is what a reset goes back to. (The VM-build routes above make a
# template of a VM that is no desktop; this one does it for a desktop and takes it out.) Every one of these is a request an
# administrator makes and waits for - no background step, so nothing here asks ha.confirm_step;
# the calls go through the manager's guarded exits like the core routes do.

_VM_NAME_OK = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$')
_DISK_KEY = re.compile(r'^(?:scsi|virtio|sata|ide)\d{1,2}$|^(?:rootfs|mp\d{1,3})$')
_NET_KEY = re.compile(r'^net\d{1,2}$')
_UPID = re.compile(r'^UPID:([A-Za-z0-9-]{1,63}):[^/?#%\s]{1,400}$')
_PASSTHROUGH = re.compile(r'^(?:hostpci\d+|usb\d+)$')


def _desk_vm(desktop_id):
    """(desk, mgr, live vm, node) or an error answer as the 5th item."""
    desk = store.get_desktop(desktop_id)
    if not desk or not core._can_reach(desk['cluster_id']):
        return None, None, None, None, _bad('Desktop not found', 404)
    mgr = cluster_managers.get(desk['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return desk, None, None, None, _bad('Cluster not connected', 503)
    vm = core._vm_states(desk['cluster_id']).get(int(desk['vmid']))
    if vm is None:
        return desk, mgr, None, None, _bad("The desktop's VM is not on the cluster any more", 404)
    return desk, mgr, vm, vm.get('node') or desk['node'], None


def _failed(r, what):
    if isinstance(r, dict) and r.get('success'):
        return None
    err = r.get('error') if isinstance(r, dict) else None
    return _bad(str(err or f'{what} failed')[:300], 502)


def _raw_config(mgr, node, desk):
    r = mgr.get_vm_config(node, int(desk['vmid']), desk['vm_type'])
    if not isinstance(r, dict) or not r.get('success'):
        return None
    cfg = r.get('config') or {}
    return cfg.get('raw') if isinstance(cfg.get('raw'), dict) else {}


def _passthrough(raw):
    """The devices that tie the VM to its node: PCI (GPU, vGPU) and host USB. A USB slot
    that only redirects over SPICE does not."""
    out = []
    for k, v in sorted((raw or {}).items()):
        if _PASSTHROUGH.match(k) and not (k.startswith('usb') and str(v).startswith('spice')):
            out.append({'key': k, 'value': str(v)[:120]})
    return out


def _size_gb(size):
    m = re.match(r'^\s*([0-9.]+)\s*([KMGT]?)', str(size or ''), re.I)
    if not m:
        return 0
    n = float(m.group(1))
    return round(n * {'': 1 / 1024 ** 3, 'K': 1 / 1024 ** 2, 'M': 1 / 1024, 'G': 1, 'T': 1024}[m.group(2).upper()], 1)


def _vm_view(desk, vm, node, raw):
    disks, nets = [], []
    for k, v in sorted(raw.items()):
        v = str(v)
        if _DISK_KEY.match(k):
            if 'media=cdrom' in v:
                continue
            opts = dict(p.split('=', 1) for p in v.split(',')[1:] if '=' in p)
            vol = v.split(',')[0]
            disks.append({'key': k, 'storage': vol.split(':')[0] if ':' in vol else '', 'volume': vol,
                          'size_gb': _size_gb(opts.get('size'))})
        elif _NET_KEY.match(k):
            parts = v.split(',')
            opts = dict(p.split('=', 1) for p in parts if '=' in p)
            model = parts[0].split('=')[0] if parts else ''
            if desk['vm_type'] == 'lxc':     # name=eth0,...,hwaddr=<mac>
                mac = opts.get('hwaddr', '')
            else:                             # <model>=<mac>,...
                mac = parts[0].split('=', 1)[1] if parts and '=' in parts[0] else opts.get('macaddr', '')
            nets.append({'key': k, 'model': opts.get('name', model) if desk['vm_type'] == 'lxc' else model,
                         'mac': mac, 'bridge': opts.get('bridge', ''), 'tag': int(opts['tag']) if str(opts.get('tag', '')).isdigit() else None,
                         'firewall': opts.get('firewall') == '1'})
    return {
        'vmid': int(desk['vmid']), 'type': desk['vm_type'], 'node': node, 'name': raw.get('name') or raw.get('hostname') or desk['name'],
        'status': vm.get('status') or 'unknown', 'lock': raw.get('lock') or vm.get('lock') or '',
        'cores': int(raw.get('cores') or 1), 'sockets': int(raw.get('sockets') or 1), 'memory_mb': int(raw.get('memory') or 512),
        'cpu': str(raw.get('cpu') or ''), 'ostype': str(raw.get('ostype') or ''),
        'disks': disks, 'networks': nets, 'passthrough': _passthrough(raw),
    }


@bp.route('/api/vlab/admin/desktops/<desktop_id>/vm', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def desktop_vm(desktop_id):
    """The desktop's VM as configured, with what the settings forms choose from: the node's
    bridges and disk storages, and the online nodes it could move to."""
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    raw = _raw_config(mgr, node, desk)
    if raw is None:
        return _bad('Could not read the VM config', 502)
    view = _vm_view(desk, vm, node, raw)
    bridges = []
    try:
        for n in mgr.get_network_list(node) or []:
            name = n.get('iface') or n.get('name') if isinstance(n, dict) else None
            if name and name not in bridges:
                bridges.append(str(name))
    except Exception as e:
        logging.debug(f'[VLAB] bridges of {node}: {e}')
    storages = []
    try:
        for s in mgr.get_storage_list(node) or []:
            if isinstance(s, dict) and 'images' in str(s.get('content', '')).split(',') and s.get('active', 1):
                storages.append({'storage': s.get('storage'), 'type': s.get('type', ''),
                                 'avail': int(s.get('avail') or 0), 'shared': bool(s.get('shared'))})
    except Exception as e:
        logging.debug(f'[VLAB] storages of {node}: {e}')
    targets = []
    try:
        status = mgr.get_node_status() or {}
        for name, s in sorted(status.items() if isinstance(status, dict) else []):
            if name != node and isinstance(s, dict):
                targets.append({'node': name, 'online': not s.get('offline') and s.get('status') == 'online',
                                'maintenance': bool(s.get('maintenance_mode'))})
    except Exception as e:
        logging.debug(f'[VLAB] nodes of {desk["cluster_id"]}: {e}')
    ips = []
    if desk['vm_type'] == 'qemu' and vm.get('status') == 'running':
        try:   # the guest agent's addresses (IPv4 first); none without an agent
            got = mgr._fetch_qemu_ips(node, int(desk['vmid']))
            ips = [str(x) for x in got] if isinstance(got, list) else []
            ips = sorted(ips, key=lambda x: x.lower().startswith(('169.254.', 'fe80:')))[:8]   # link-local ones last
        except Exception as e:
            logging.debug(f'[VLAB] ips of {desk["vmid"]}: {e}')
    view.update({'desktop_id': desk['id'], 'pool_id': desk['pool_id'], 'base_snap': desk.get('base_snap') or '',
                 'bridges': bridges, 'storages': storages, 'targets': targets, 'ips': ips})
    return jsonify({'vm': view})


def _vm_change(desk, vm, what):
    """Running VMs take a CPU/memory/NIC change on the next start: say so."""
    log_audit(_user(), 'vlab.desktop.vm', f"{desk['vm_type']}/{desk['vmid']} '{desk['name']}': {what}", get_client_ip())
    return jsonify({'success': True, 'needs_restart': vm.get('status') == 'running'})


_VM_NAME = re.compile(r'^[A-Za-z0-9][A-Za-z0-9.-]{0,62}$')


@bp.route('/api/vlab/admin/desktops/<desktop_id>/vm/hardware', methods=['PUT'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_vm_hardware(desktop_id):
    """{cores?, sockets?, memory_mb?, name?} - vCPUs, memory, and the VM's name (the desktop takes it too)."""
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    data = _body()
    upd = {}
    name = str(data.get('name') or '').strip()
    if name:
        if not _VM_NAME.match(name):
            return _bad('name: letters, digits, - and . only (at most 63, starting with a letter or digit)')
        upd['name' if desk['vm_type'] == 'qemu' else 'hostname'] = name
    try:
        if data.get('cores') not in (None, ''):
            upd['cores'] = _int(data, 'cores', 1, 256)
        if data.get('sockets') not in (None, '') and desk['vm_type'] == 'qemu':
            upd['sockets'] = _int(data, 'sockets', 1, 8)
        if data.get('memory_mb') not in (None, ''):
            upd['memory'] = _int(data, 'memory_mb', 256, 4 * 1024 * 1024)
    except ValueError as e:
        return _bad(str(e))
    if not upd:
        return _bad('Nothing to change')
    e = _failed(mgr.update_vm_config(node, int(desk['vmid']), desk['vm_type'], upd), 'config update')
    if e:
        return e
    if name:
        store.set_name(desk['id'], name)
        if len(upd) == 1:   # a new name needs no restart
            log_audit(_user(), 'vlab.desktop.vm', f"{desk['vm_type']}/{desk['vmid']} '{desk['name']}': name={name}", get_client_ip())
            return jsonify({'success': True, 'needs_restart': False})
    return _vm_change(desk, vm, ', '.join(f'{k}={v}' for k, v in upd.items()))


@bp.route('/api/vlab/admin/desktops/<desktop_id>/vm/disks/<disk>/resize', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_vm_disk_grow(desktop_id, disk):
    """{grow_gb} - a disk only grows (PVE cannot shrink one)."""
    if not _DISK_KEY.match(disk):
        return _bad('Unknown disk')
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    try:
        grow = _int(_body(), 'grow_gb', 1, 16384)
    except ValueError as e:
        return _bad(str(e))
    e = _failed(mgr.resize_vm_disk(node, int(desk['vmid']), desk['vm_type'], disk, f'+{grow}G'), 'resize')
    if e:
        return e
    log_audit(_user(), 'vlab.desktop.vm', f"{desk['vm_type']}/{desk['vmid']} '{desk['name']}': {disk} +{grow}G", get_client_ip())
    return jsonify({'success': True, 'needs_restart': False})


@bp.route('/api/vlab/admin/desktops/<desktop_id>/vm/disks', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_vm_disk_add(desktop_id):
    """{storage, size_gb} - a new SCSI disk in the next free slot (QEMU)."""
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    if desk['vm_type'] != 'qemu':
        return _bad('Disks are added to QEMU VMs only')
    data = _body()
    storage = str(data.get('storage') or '').strip()
    if not _STORE_RE.fullmatch(storage):
        return _bad('storage is required')
    try:
        size = _int(data, 'size_gb', 1, 16384)
    except ValueError as e:
        return _bad(str(e))
    raw = _raw_config(mgr, node, desk)
    if raw is None:
        return _bad('Could not read the VM config', 502)
    slot = next((f'scsi{i}' for i in range(31) if f'scsi{i}' not in raw), None)
    if not slot:
        return _bad('No free SCSI slot', 409)
    e = _failed(mgr.add_disk(node, int(desk['vmid']), 'qemu', {'storage': storage, 'size': str(size), 'disk_id': slot}), 'add disk')
    if e:
        return e
    log_audit(_user(), 'vlab.desktop.vm', f"qemu/{desk['vmid']} '{desk['name']}': {slot} {size}G on {storage}", get_client_ip())
    return jsonify({'success': True, 'disk': slot, 'needs_restart': False})


@bp.route('/api/vlab/admin/desktops/<desktop_id>/vm/networks/<net>', methods=['PUT'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_vm_network(desktop_id, net):
    """{bridge, tag|null} - the NIC keeps its model, MAC and firewall flag."""
    if not _NET_KEY.match(net):
        return _bad('Unknown network device')
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    data = _body()
    bridge = str(data.get('bridge') or '').strip()
    if not _BRIDGE_RE.fullmatch(bridge):
        return _bad('bridge is required')
    tag = None
    if data.get('tag') not in (None, ''):
        try:
            tag = _int(data, 'tag', 1, 4094)
        except ValueError as e:
            return _bad(str(e))
    raw = _raw_config(mgr, node, desk)
    if raw is None:
        return _bad('Could not read the VM config', 502)
    if not isinstance(raw.get(net), str) or not raw[net].strip():
        return _bad('Unknown network device', 404)
    # only bridge and tag change: the rest of the NIC (MAC, model, queues, MTU, rate, a container's
    # name, hwaddr and IP settings) is written back as it was - the manager's update_network would
    # rebuild it from a few fields and drop the others (a container lost its IP settings and MAC)
    parts = [p for p in raw[net].split(',') if p and p.split('=', 1)[0] not in ('bridge', 'tag')]
    parts.insert(1 if parts else 0, f'bridge={bridge}')
    if tag:
        parts.append(f'tag={tag}')
    e = _failed(mgr.update_vm_config(node, int(desk['vmid']), desk['vm_type'], {net: ','.join(parts)}), 'network update')
    if e:
        return e
    return _vm_change(desk, vm, f"{net} bridge={bridge} vlan={tag or '-'}")


# snapshots

@bp.route('/api/vlab/admin/desktops/<desktop_id>/snapshots', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def desktop_snapshots(desktop_id):
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    out, current = [], ''
    for s in mgr.get_snapshots(node, int(desk['vmid']), desk['vm_type']) or []:
        if isinstance(s, dict) and s.get('name') == 'current':
            current = str(s.get('parent') or '')   # the snapshot the VM runs on from (현재 위치)
        if not isinstance(s, dict) or s.get('name') in (None, 'current'):
            continue
        out.append({'name': s['name'], 'description': str(s.get('description') or ''), 'time': s.get('snaptime'),
                    'vmstate': bool(s.get('vmstate')), 'parent': s.get('parent') or '',
                    'base': s['name'] == (desk.get('base_snap') or '')})
    out.sort(key=lambda s: s['time'] or 0, reverse=True)
    return jsonify({'snapshots': out, 'running': vm.get('status') == 'running', 'current': current})


@bp.route('/api/vlab/admin/desktops/<desktop_id>/snapshots', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_snapshot_take(desktop_id):
    """{name, description?, vmstate?} - vmstate keeps the RAM of a running VM too."""
    from pegaprox.utils.sanitization import validate_snapshot_name
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    data = _body()
    name = str(data.get('name') or '').strip()
    if not _VM_NAME_OK.match(name) or not name[0].isalpha() or not validate_snapshot_name(name) or name == 'current':
        return _bad('name: letters, digits, "-", "_" and ".", starting with a letter (at most 40)')
    if name == core.BASE_SNAP:
        return _bad(f"'{core.BASE_SNAP}' is the base snapshot - take it from the pool's desktop list")
    try:
        description = _text(data, 'description', 200)
    except ValueError as e:
        return _bad(str(e))
    vmstate = bool(data.get('vmstate')) and desk['vm_type'] == 'qemu' and vm.get('status') == 'running'
    if vmstate:
        held = _passthrough(_raw_config(mgr, node, desk))
        if held:
            # PVE refuses it, and a rollback would restore device state the card no longer has
            return jsonify({'error': 'A snapshot with RAM is not possible with a passthrough device ('
                            + ', '.join(h['key'] for h in held) + ') - take it without RAM', 'code': 'PASSTHROUGH_RAM'}), 409
    e = _failed(mgr.create_snapshot(node, int(desk['vmid']), desk['vm_type'], name, description, vmstate), 'snapshot')
    if e:
        return e
    log_audit(_user(), 'vlab.desktop.snapshot', f"{desk['vm_type']}/{desk['vmid']} '{desk['name']}': took '{name}'"
              + (' with RAM' if vmstate else ''), get_client_ip())
    return jsonify({'success': True, 'name': name}), 201


def _snap_name(name):
    from pegaprox.utils.sanitization import validate_snapshot_name
    return name if name != 'current' and validate_snapshot_name(name) else None


@bp.route('/api/vlab/admin/desktops/<desktop_id>/snapshots/<name>/rollback', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_snapshot_rollback(desktop_id, name):
    """Back to the snapshot: what was done since is gone. Refused while someone is connected
    unless {force}."""
    if not _snap_name(name):
        return _bad('Invalid snapshot name')
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    if not bool(_body().get('force')) and desk['id'] in store.open_session_desktops():
        return jsonify({'error': 'Someone is connected to this desktop', 'code': 'IN_USE'}), 409
    e = _failed(mgr.rollback_snapshot(node, int(desk['vmid']), desk['vm_type'], name), 'rollback')
    if e:
        return e
    log_audit(_user(), 'vlab.desktop.snapshot', f"{desk['vm_type']}/{desk['vmid']} '{desk['name']}': back to '{name}'", get_client_ip())
    return jsonify({'success': True})


@bp.route('/api/vlab/admin/desktops/<desktop_id>/snapshots/<name>', methods=['DELETE'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_snapshot_delete(desktop_id, name):
    """The base snapshot is what a reset goes back to: deleting it also clears it on the
    desktop (the pool's list then offers to take a new one)."""
    if not _snap_name(name):
        return _bad('Invalid snapshot name')
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    e = _failed(mgr.delete_snapshot(node, int(desk['vmid']), desk['vm_type'], name), 'delete snapshot')
    if e:
        return e
    if name == (desk.get('base_snap') or ''):
        store.set_base_snap(desk['id'], '')
    log_audit(_user(), 'vlab.desktop.snapshot', f"{desk['vm_type']}/{desk['vmid']} '{desk['name']}': deleted '{name}'", get_client_ip())
    return jsonify({'success': True})


# migration

@bp.route('/api/vlab/admin/desktops/<desktop_id>/migrate', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_migrate(desktop_id):
    """{target, online?} - to another node of the cluster. A VM with a PCI (GPU, vGPU) or host
    USB device stays where its device is: refused with the devices (code PASSTHROUGH)."""
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    data = _body()
    target = str(data.get('target') or '').strip()
    if not _NODE_RE.fullmatch(target):
        return _bad('target is required')
    if target == node:
        return _bad('The VM is already on that node')
    from pegaprox.api.vlab_netseg import migrate_block
    why = migrate_block(desk, target)       # 네트워크 분리: not to a node without the desktop's network
    if why:
        return _bad(why, 409)
    if vm.get('lock'):
        return _bad(f"The VM is busy ({vm['lock']}) - try again shortly", 409)
    raw = _raw_config(mgr, node, desk)
    if raw is None:
        return _bad('Could not read the VM config', 502)
    held = _passthrough(raw)
    if held:
        return jsonify({'error': 'The VM uses devices of its node: ' + ', '.join(h['key'] for h in held),
                        'code': 'PASSTHROUGH', 'devices': held}), 409
    online = bool(data.get('online', True)) and vm.get('status') == 'running'
    r = mgr.migrate_vm_manual(node, int(desk['vmid']), desk['vm_type'], target, online,
                              {'online': online, 'with_local_disks': bool(data.get('with_local_disks'))})
    e = _failed(r, 'migration')
    if e:
        return e
    upid = r.get('upid') or r.get('task') or r.get('data')
    store.set_node(desk['id'], target)
    log_audit(_user(), 'vm.migrated', f"vLAB: desktop '{desk['name']}' ({desk['vm_type']}/{desk['vmid']}) {node} -> {target}"
              + (' (online)' if online else ''), get_client_ip())
    return jsonify({'success': True, 'task': upid if isinstance(upid, str) else None, 'from': node, 'to': target, 'online': online})


@bp.route('/api/vlab/admin/desktops/<desktop_id>/task', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def desktop_task(desktop_id):
    """?upid= - how a task of this desktop is going: {status: running|stopped, exitstatus}."""
    desk = store.get_desktop(desktop_id)
    if not desk or not core._can_reach(desk['cluster_id']):
        return _bad('Desktop not found', 404)
    upid = str(request.args.get('upid') or '')
    m = _UPID.match(upid)
    if not m or f":{int(desk['vmid'])}:" not in upid:
        return _bad('upid is not a task of this desktop')
    mgr = cluster_managers.get(desk['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return _bad('Cluster not connected', 503)
    st = mgr.get_task_status(m.group(1), upid)
    if not isinstance(st, dict):
        return jsonify({'status': 'unknown', 'exitstatus': ''})
    return jsonify({'status': st.get('status') or 'unknown', 'exitstatus': str(st.get('exitstatus') or '')})


# template, delete

def _ties(desk):
    """What still hangs on the desktop: a card loan or a board."""
    if store.active_lease_of_vm(desk['cluster_id'], desk['vmid']):
        return 'A card is lent to this desktop - return it first'
    if any(b.get('attached_desktop') == desk['id'] for b in catalog.list_boards()):
        return 'A board is attached to this desktop - detach it first'
    return None


def _leave_pool(desk):
    """Out of the pool store: the assigned user's grant first (False when the ACL store is
    unreadable), then the desktop and its golden-image version."""
    if desk['assigned_user'] and not core._acl_set(desk['cluster_id'], desk['vmid'], desk['assigned_user'], False):
        return False
    store.remove_desktop(desk['id'])
    catalog.forget_desktop_version(desk['id'])
    return True


@bp.route('/api/vlab/admin/desktops/<desktop_id>/template', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_to_template(desktop_id):
    """A shut down desktop VM becomes a template (템플릿 관리 clones from it). A template is no
    desktop: it leaves the pool, and its user loses access."""
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    if desk['vm_type'] != 'qemu':
        return _bad('Only QEMU VMs become templates here')
    if vm.get('status') != 'stopped':
        return _bad('Shut the VM down first', 409)
    tie = _ties(desk)
    if tie:
        return _bad(tie, 409)
    if not _NODE_RE.fullmatch(node):
        return _bad('The VM has no node', 502)
    resp = mgr._api_post(f"https://{mgr.host}:{mgr.api_port}/api2/json/nodes/{node}/qemu/{int(desk['vmid'])}/template")
    if resp is None or getattr(resp, 'status_code', 0) != 200:
        return _template_refused(resp)
    _ha_forget(mgr, desk['cluster_id'], int(desk['vmid']), 'qemu')      # a template never runs
    if not _leave_pool(desk):
        return _bad('The VM is a template now, but the VM access list was unavailable - take the desktop out of the pool', 503)
    log_audit(_user(), 'vm.template', f"vLAB: desktop '{desk['name']}' (qemu/{desk['vmid']}) made a template, out of its pool",
              get_client_ip())
    return jsonify({'success': True, 'vmid': int(desk['vmid'])})


def _ha_kind(mgr, vmid):
    """'vm' or 'ct' when Proxmox HA has an entry for this VMID, else None."""
    got = mgr.get_proxmox_ha_resources()
    sids = {str(r.get('sid') or '') for r in got if isinstance(r, dict)} if isinstance(got, list) else set()
    return next((k for k in ('vm', 'ct') if f'{k}:{int(vmid)}' in sids), None)


def _ha_forget(mgr, cluster_id, vmid, vm_type):
    """A deleted guest's HA entry goes too: left behind it stays an error on the HA page, and the
    next guest on this VMID would come under HA with it."""
    try:
        kind = _ha_kind(mgr, vmid)
        if kind == ('vm' if vm_type == 'qemu' else 'ct'):
            r = mgr.remove_vm_from_proxmox_ha(vmid, kind)
            if not (isinstance(r, dict) and r.get('success')):
                logging.warning(f"[VLAB] {kind}:{vmid} deleted but still in HA: {str((r or {}).get('error'))[:200]}")
    except Exception as e:
        logging.warning(f'[VLAB] HA entry of deleted {vm_type}/{vmid} in {cluster_id}: {e}')


@bp.route('/api/vlab/admin/desktops/<desktop_id>/vm', methods=['DELETE'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_vm_delete(desktop_id):
    """{confirm_name, force?} - delete the VM on Proxmox (disks too) and the desktop with it.
    The desktop's name is typed again to confirm. Refused while someone is connected unless
    force, and while a card or a board is on it."""
    from pegaprox.core.db import get_db
    from pegaprox.utils.rbac import invalidate_vm_acls_cache
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    data = _body()
    if str(data.get('confirm_name') or '') != desk['name']:
        return _bad("confirm_name must be the desktop's name")
    if not bool(data.get('force')) and desk['id'] in store.open_session_desktops():
        return jsonify({'error': 'Someone is connected to this desktop', 'code': 'IN_USE'}), 409
    tie = _ties(desk)
    if tie:
        return _bad(tie, 409)
    if vm.get('lock'):
        return _bad(f"The VM is busy ({vm['lock']}) - try again shortly", 409)
    e = _failed(mgr.delete_vm(node, int(desk['vmid']), desk['vm_type'], purge=True), 'delete')
    if e:
        return e
    store.remove_desktop(desk['id'])
    catalog.forget_desktop_version(desk['id'])
    _ha_forget(mgr, desk['cluster_id'], int(desk['vmid']), desk['vm_type'])
    try:
        # a recycled VMID must not inherit the old grants (as the core delete route does)
        if get_db().delete_vm_acl(desk['cluster_id'], int(desk['vmid'])):
            invalidate_vm_acls_cache()
    except Exception as ex:
        logging.error(f"[VLAB] {desk['vm_type']}/{desk['vmid']} deleted but its VM ACL was not removed: {ex}")
        log_audit(_user(), 'vm.acl_cleanup_failed', f"{desk['vm_type']}/{desk['vmid']} deleted but its VM ACL is still there "
                  f"- remove it by hand, the next guest on this VMID would inherit it", get_client_ip())
    log_audit(_user(), 'vm.deleted', f"vLAB: desktop '{desk['name']}' ({desk['vm_type']}/{desk['vmid']}) deleted from {node}",
              get_client_ip())
    return jsonify({'success': True})


# console for support

@bp.route('/api/vlab/admin/desktops/<desktop_id>/console', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def desktop_admin_console(desktop_id):
    """An administrator opens the desktop's screen to help its user: {ws_path, password} for
    noVNC, as the portal's connect answers. Every opening is in the audit log; no vLAB session
    is recorded (the desktop does not count as in use)."""
    from urllib.parse import quote

    from pegaprox.api.ha import standby_console_refusal
    from pegaprox.utils.auth import request_credential, resolve_authz_user
    from pegaprox.utils.rbac import user_can_access_vm
    from pegaprox.utils.realtime import create_ws_token

    refused = standby_console_refusal()
    if refused:
        return refused
    desk, mgr, vm, node, err = _desk_vm(desktop_id)
    if err:
        return err
    user = resolve_authz_user(request.session)
    if not user or not user_can_access_vm(user, desk['cluster_id'], int(desk['vmid']), 'vm.console', desk['vm_type']):
        return _bad('Permission denied: vm.console', 403)
    if vm.get('status') != 'running':
        return jsonify({'error': 'The desktop is not running', 'code': 'VM_STOPPED'}), 409
    vmid, vm_type = int(desk['vmid']), desk['vm_type']
    result = mgr.get_vnc_ticket(node, vmid, vm_type)
    if not isinstance(result, dict) or not result.get('success'):
        return _bad(str((result or {}).get('error') if isinstance(result, dict) else 'Console failed')[:200], 502)
    ws_token = create_ws_token(_user(), user.get('effective_role', user.get('role', 'viewer')), sid=request_credential()[0])
    ticket, port = result.get('ticket') or '', result.get('port') or ''
    ws_path = (f"/api/clusters/{quote(desk['cluster_id'], safe='')}/vms/{quote(str(node), safe='')}/"
               f"{vm_type}/{vmid}/vncwebsocket?token={quote(ws_token, safe='')}")
    if ticket and port:
        ws_path += f"&pve_ticket={quote(str(ticket), safe='')}&pve_port={quote(str(port), safe='')}"
    log_audit(_user(), 'vlab.desktop.admin_console',
              f"vLAB: administrator console to desktop '{desk['name']}' ({vm_type}/{vmid})"
              + (f", user {desk['assigned_user']}" if desk['assigned_user'] else ''), get_client_ip())
    return jsonify({'type': 'vnc', 'ws_path': ws_path, 'password': ticket, 'clipboard': 'both'})


# --- 운영 기본: 작업 진행 · 노드 유지보수 · Proxmox HA -------------------------------------
#
# The long Proxmox tasks (clones, golden deploys and rollouts, migrations, backups), the
# nodes' maintenance and the guests Proxmox HA restarts were core routes only. The console
# speaks /api/vlab/* (its README, 구조), so these wrap them: the task list and logs are read
# here, scoped to the caller (an administrator with vlab.pool.view sees every cluster they
# reach - and only their VMs where the core confines them; anyone else only the tasks of their
# own desktops and the ones they started), and the node and HA changes are handed to the core
# routes, which keep their own permissions, their unconfined-caller rule and their audit.
# Every one of these is a request an administrator makes and waits for; the evacuation thread
# of a maintenance is the core's, with its own steps. Nothing here runs in the background, so
# nothing asks ha.confirm_step.
#
# MOAVI Desk's own server pair (활성 · 대기) is not wrapped: on a standby every write but the
# HA routes is handed on to the active (app.py refuse_writes_on_standby lets /api/ha/ through),
# and a promotion handed on would land on the wrong instance. The console calls /api/ha/*
# there, as it calls /api/auth/*.

_TASKS_PROGRESS = 8          # running tasks whose progress is read from their log per call


def _sees_all_tasks():
    from pegaprox.utils.auth import build_authz_user
    from pegaprox.utils.rbac import has_permission
    return has_permission(build_authz_user(_user(), request.session), 'vlab.pool.view')


def _task_vmid(t, parts):
    for v in (t.get('id'), parts[6] if len(parts) > 6 else None):
        if str(v or '').isdigit():
            return int(v)
    return None


def _task_row(cid, cname, t, desks):
    """A Proxmox task as the console lists it. status is the exit text once it ended."""
    upid = str(t.get('upid') or '')
    parts = upid.split(':')
    vmid = _task_vmid(t, parts)
    status = str(t.get('status') or '')
    running = not t.get('endtime') and status in ('', 'running')
    d = desks.get((cid, vmid)) if vmid is not None else None
    return {
        'cluster_id': cid, 'cluster': cname, 'node': str(t.get('node') or (parts[1] if len(parts) > 1 else '')),
        'upid': upid, 'type': str(t.get('type') or (parts[5] if len(parts) > 5 else '')), 'vmid': vmid,
        'running': running, 'ok': (not running) and (status == 'OK' or status.startswith('WARNINGS')),
        'status': '' if running else status[:300],
        'starttime': core._num(t.get('starttime')) or None, 'endtime': core._num(t.get('endtime')) or None,
        'user': str(t.get('pegaprox_user') or ''),
        'desktop': {'id': d['id'], 'name': d['name'], 'pool_id': d['pool_id']} if d else None,
        'percent': None,
    }


def _task_percent(mgr, node, upid):
    log = mgr.get_task_log(node, upid, 500)
    for ln in reversed(log.splitlines() if isinstance(log, str) else []):
        m = re.search(r'(\d{1,3}(?:\.\d+)?)\s*%', ln)
        if m:
            return min(100.0, float(m.group(1)))
    return None


def _task_clusters(only=None):
    for cid, mgr in list(cluster_managers.items()):
        if only and cid != only:
            continue
        if getattr(mgr, 'cluster_type', 'proxmox') != 'proxmox' or not getattr(mgr, 'is_connected', False):
            continue
        if core._can_reach(cid):
            yield cid, mgr


@bp.route('/api/vlab/tasks', methods=['GET'])
@require_auth()
def vlab_tasks():
    """The long tasks of the clusters, running ones first, then the latest that ended:
    {scope: all|mine, running, tasks}. ?cluster= one cluster, ?limit= (1..500, 100)."""
    from pegaprox.api.helpers import caller_is_scoped
    from pegaprox.utils.auth import build_authz_user
    from pegaprox.utils.rbac import user_can_access_vm
    try:
        limit = max(1, min(500, int(request.args.get('limit') or 100)))
    except ValueError:
        return _bad('limit: a number')
    everything = _sees_all_tasks()
    me = _user()
    desks = {(d['cluster_id'], int(d['vmid'])): d for d in store.list_desktops()}
    mine = {(d['cluster_id'], int(d['vmid'])) for d in store.desktops_of_user(me)}
    authz = build_authz_user(me, request.session) if everything else None
    rows = []
    for cid, mgr in _task_clusters(request.args.get('cluster') or None):
        scoped = everything and caller_is_scoped(authz, cid)
        cname = core._cluster_name(cid, mgr)
        for t in mgr.get_tasks(limit=limit) or []:
            if not isinstance(t, dict) or not str(t.get('upid') or '').startswith('UPID:'):
                continue
            row = _task_row(cid, cname, t, desks)
            if everything:
                if scoped and (row['vmid'] is None or not user_can_access_vm(authz, cid, row['vmid'], 'vm.view')):
                    continue
            elif (cid, row['vmid']) not in mine and row['user'] != me:
                continue
            rows.append((row, mgr))
    rows.sort(key=lambda x: (not x[0]['running'], -(x[0]['starttime'] or 0)))
    rows = rows[:limit]
    for row, mgr in [x for x in rows if x[0]['running']][:_TASKS_PROGRESS]:
        try:
            row['percent'] = _task_percent(mgr, row['node'], row['upid'])
        except Exception as e:
            logging.debug(f"[VLAB] progress of {row['upid']}: {e}")
    out = [r for r, _ in rows]
    return jsonify({'scope': 'all' if everything else 'mine', 'running': sum(1 for r in out if r['running']),
                    'tasks': out})


@bp.route('/api/vlab/tasks/log', methods=['GET'])
@require_auth()
def vlab_task_log():
    """?cluster=&upid= - how the task is, and its log (the last 1000 lines)."""
    from pegaprox.api.helpers import caller_is_scoped, get_task_user
    from pegaprox.utils.auth import build_authz_user
    from pegaprox.utils.rbac import user_can_access_vm
    cid, upid = request.args.get('cluster') or '', request.args.get('upid') or ''
    m = _UPID.match(upid)
    if not m:
        return _bad('upid: a Proxmox task id')
    node = m.group(1)
    mgr = dict(_task_clusters(cid)).get(cid) if cid else None
    if not mgr:
        return _bad('Cluster not found', 404)
    parts = upid.split(':')
    vmid = _task_vmid({}, parts)
    me = _user()
    if _sees_all_tasks():
        authz = build_authz_user(me, request.session)
        if caller_is_scoped(authz, cid) and (vmid is None or not user_can_access_vm(authz, cid, vmid, 'vm.view')):
            return _bad('Task not found', 404)
    else:
        mine = {(d['cluster_id'], int(d['vmid'])) for d in store.desktops_of_user(me)}
        if (cid, vmid) not in mine and get_task_user(upid) != me:
            return _bad('Task not found', 404)
    st = mgr.get_task_status(node, upid)
    if not isinstance(st, dict):
        return _bad('Task not found', 404)
    running = st.get('status') == 'running'
    log = mgr.get_task_log(node, upid, 1000)
    lines = log.splitlines() if isinstance(log, str) else []
    return jsonify({'upid': upid, 'node': node, 'type': parts[5] if len(parts) > 5 else '', 'running': running,
                    'ok': (not running) and str(st.get('exitstatus') or '') == 'OK',
                    'status': '' if running else str(st.get('exitstatus') or '')[:300], 'lines': lines[-1000:]})


# nodes: maintenance, restart and shut down, the log, sensors and tasks of one node

@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/maintenance', methods=['GET'])
@require_auth(perms=['vlab.pool.view', 'node.view'])
def node_maintenance_status(cluster_id, node):
    """How the node's maintenance goes ({maintenance_mode: false} when it is in none)."""
    from pegaprox.api import vms as core_vms
    _, err = _build_target(cluster_id, node)
    if err:
        return err
    return core_vms.get_maintenance_status(cluster_id, node)


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/maintenance-preview', methods=['GET'])
@require_auth(perms=['vlab.pool.view', 'node.maintenance'])
def node_maintenance_preview(cluster_id, node):
    """Before maintenance: the pool desktops on the node (who is on them), its other guests,
    whether the other nodes have room for the running ones (the core's capacity preview) and
    what its templates and anti-affinity rules would do (the core's evacuation plan)."""
    from pegaprox.api import vms as core_vms
    _, err = _build_target(cluster_id, node)
    if err:
        return err
    live = core._vm_states(cluster_id)
    pools = {p['id']: p for p in store.list_pools()}
    busy = store.open_session_desktops()
    desks, desk_vmids = [], set()
    for d in store.list_desktops():
        if d['cluster_id'] != cluster_id:
            continue
        vm = live.get(int(d['vmid'])) or {}
        if (vm.get('node') or d['node']) != node:
            continue
        desk_vmids.add(int(d['vmid']))
        desks.append({'id': d['id'], 'name': d['name'], 'vmid': int(d['vmid']), 'pool_id': d['pool_id'],
                      'pool': (pools.get(d['pool_id']) or {}).get('name', ''), 'status': vm.get('status') or 'unknown',
                      'assigned_user': d.get('assigned_user') or '', 'in_use': d['id'] in busy})
    guests = [{'vmid': int(v['vmid']), 'name': v.get('name') or '', 'type': v.get('type'), 'status': v.get('status') or ''}
              for v in live.values() if v.get('node') == node and v.get('type') in ('qemu', 'lxc')
              and not v.get('template') and str(v.get('vmid', '')).isdigit() and int(v['vmid']) not in desk_vmids]
    cap = core._core_body(core_vms.maintenance_capacity_preview_api(cluster_id, node))
    plan = core._core_body(core_vms.maintenance_evacuation_plan(cluster_id, node))
    summary = None
    if isinstance(plan, dict) and plan.get('supported'):
        summary = {'templates': len(plan.get('templates') or []),
                   'blocking_rules': [r['rule'] for r in plan.get('negative_rules') or [] if r.get('blocks')],
                   'online_nodes': plan.get('online_nodes')}
    return jsonify({'node': node, 'desktops': desks, 'guests': sorted(guests, key=lambda g: g['vmid']),
                    'capacity': cap if isinstance(cap, dict) else None, 'plan': summary})


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/maintenance', methods=['PUT'])
@require_auth(perms=['vlab.pool.manage', 'node.maintenance'])
def node_maintenance_set(cluster_id, node):
    """{enable, skip_evacuation?, migrate_templates?, relax_anti_affinity?} - the core moves the
    running guests off (in its own thread) and answers with its maintenance task."""
    from pegaprox.api import vms as core_vms
    _, err = _build_target(cluster_id, node)
    if err:
        return err
    data = _body()
    if set(data) - {'enable', 'skip_evacuation', 'migrate_templates', 'relax_anti_affinity'}:
        return _bad('Unknown field')
    if any(not isinstance(v, bool) for v in data.values()) or 'enable' not in data:
        return _bad('enable, skip_evacuation, migrate_templates, relax_anti_affinity: true or false')
    out = core_vms.set_maintenance_mode(cluster_id, node)
    code = out[1] if isinstance(out, tuple) and len(out) > 1 else getattr(out, 'status_code', 200)
    if data['enable'] and not data.get('skip_evacuation') and isinstance(code, int) and code < 300:
        try:
            from pegaprox.api.vlab_notices import desktops_moving
            desktops_moving(cluster_id, node, _user())
        except Exception as e:
            logging.warning(f'[VLAB] maintenance notices: {e}')
    return out


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/action', methods=['POST'])
@require_auth(perms=['vlab.pool.manage', 'node.reboot'])
def node_power(cluster_id, node):
    """{action: reboot|shutdown, confirm: <node name>} - only a node in maintenance whose
    guests have moved off (the core refuses anything else)."""
    from pegaprox.api import vms as core_vms
    _, err = _build_target(cluster_id, node)
    if err:
        return err
    data = _body()
    action = data.get('action')
    if action not in ('reboot', 'shutdown'):
        return _bad('action: reboot or shutdown')
    if data.get('confirm') != node:
        return _bad("confirm: type the node's name")
    return core_vms.node_action_api(cluster_id, node, action)


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/syslog', methods=['GET'])
@require_auth(perms=['vlab.pool.view', 'node.view'])
def node_syslog(cluster_id, node):
    """The node's system log, newest first (?limit= 1..5000, 500)."""
    from pegaprox.api import nodes as core_nodes
    _, err = _build_target(cluster_id, node)
    if err:
        return err
    body = core._core_body(core_nodes.get_node_syslog_api(cluster_id, node))
    return jsonify({'lines': [str(x) for x in body] if isinstance(body, list) else []})


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/sensors', methods=['GET'])
@require_auth(perms=['vlab.pool.view', 'node.view'])
def node_sensors(cluster_id, node):
    """Temperatures, fans and voltages over SSH: {sensors, error} (error says why there are none)."""
    from pegaprox.api import nodes as core_nodes
    _, err = _build_target(cluster_id, node)
    if err:
        return err
    resp = core_nodes.get_node_sensors_api(cluster_id, node)
    r = resp[0] if isinstance(resp, tuple) else resp
    body = r.get_json(silent=True) if hasattr(r, 'get_json') else None
    if not isinstance(body, dict):
        return _bad('Could not read the sensors', 502)
    if body.get('error'):
        return jsonify({'sensors': [], 'error': str(body['error'])[:300]})
    rows = [{k: s.get(k) for k in ('chip', 'label', 'kind', 'value', 'max', 'crit', 'alarm')}
            for s in body.get('sensors') or [] if isinstance(s, dict)]
    return jsonify({'sensors': rows, 'error': None})


@bp.route('/api/vlab/admin/clusters/<cluster_id>/nodes/<node>/tasks', methods=['GET'])
@require_auth(perms=['vlab.pool.view', 'node.view'])
def node_tasks(cluster_id, node):
    """The node's task history (?errors=true failed ones only, ?limit= 1..1000, 50)."""
    from pegaprox.api import nodes as core_nodes
    mgr, err = _build_target(cluster_id, node)
    if err:
        return err
    body = core._core_body(core_nodes.get_node_tasks_api(cluster_id, node))
    desks = {(d['cluster_id'], int(d['vmid'])): d for d in store.list_desktops()}
    cname = core._cluster_name(cluster_id, mgr)
    rows = [_task_row(cluster_id, cname, dict(t, node=t.get('node') or node), desks)
            for t in body or [] if isinstance(t, dict) and str(t.get('upid') or '').startswith('UPID:')]
    return jsonify({'tasks': rows})


# Proxmox HA: the guests the cluster restarts elsewhere when their node fails

_HA_GROUP_RE = re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,39}')
_HA_NODES_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9.-]{0,62}(:\d{1,4})?(,[A-Za-z0-9][A-Za-z0-9.-]{0,62}(:\d{1,4})?){0,63}')
_HA_SIDS_RE = re.compile(r'(vm|ct):\d{3,9}(,(vm|ct):\d{3,9}){0,255}')
_HA_STATES = ('started', 'stopped', 'ignored', 'disabled')


def _ha_current(mgr):
    """{sid: {node, state}}, quorate and the master node, from /cluster/ha/status/current."""
    out, quorate, master = {}, None, ''
    try:
        resp = mgr._api_get(f"https://{mgr.host}:{mgr.api_port}/api2/json/cluster/ha/status/current")
        rows = resp.json().get('data', []) if resp is not None and resp.status_code == 200 else []
    except Exception as e:
        logging.debug(f'[VLAB] HA status: {e}')
        rows = []
    for r in rows if isinstance(rows, list) else []:
        if not isinstance(r, dict):
            continue
        if r.get('type') == 'service' and r.get('sid'):
            out[str(r['sid'])] = {'node': str(r.get('node') or ''), 'state': str(r.get('state') or r.get('crm_state') or '')}
        elif r.get('type') == 'quorum':
            quorate = str(r.get('status') or '').upper() == 'OK' or bool(r.get('quorate'))
        elif r.get('type') == 'master':
            master = str(r.get('node') or '')
    return out, quorate, master


@bp.route('/api/vlab/admin/clusters/<cluster_id>/ha', methods=['GET'])
@require_auth(perms=['vlab.pool.view', 'ha.view'])
def cluster_ha(cluster_id):
    """The cluster's HA resources (where each one runs and how), its groups (node-affinity
    rules on PVE 9.1+) and whether the HA manager has quorum."""
    from pegaprox.api import clusters as core_clusters
    mgr, err = _build_target(cluster_id)
    if err:
        return err
    res = core._core_body(core_clusters.get_proxmox_ha_resources(cluster_id))
    groups = core._core_body(core_clusters.get_proxmox_ha_groups(cluster_id))
    current, quorate, master = _ha_current(mgr)
    live = core._vm_states(cluster_id)
    desks = {(d['cluster_id'], int(d['vmid'])): d for d in store.list_desktops()}
    rows = []
    for r in res if isinstance(res, list) else []:
        if not isinstance(r, dict):
            continue
        sid = str(r.get('sid') or '')
        kind, _, num = sid.partition(':')
        if kind not in ('vm', 'ct') or not num.isdigit():
            continue
        vm = live.get(int(num)) or {}
        cur = current.get(sid) or {}
        d = desks.get((cluster_id, int(num)))
        rows.append({'sid': sid, 'vmid': int(num), 'type': kind, 'name': vm.get('name') or '',
                     'node': cur.get('node') or vm.get('node') or '', 'state': str(r.get('state') or 'started'),
                     'status': cur.get('state') or '', 'group': str(r.get('group') or ''),
                     'max_restart': r.get('max_restart', 1), 'max_relocate': r.get('max_relocate', 1),
                     'comment': str(r.get('comment') or ''),
                     'desktop': {'id': d['id'], 'name': d['name'], 'pool_id': d['pool_id']} if d else None})
    out_groups = [{'group': str(g.get('group') or ''), 'nodes': str(g.get('nodes') or ''),
                   'restricted': bool(g.get('restricted')), 'nofailback': bool(g.get('nofailback')),
                   'comment': str(g.get('comment') or ''), 'rule': bool(g.get('_pve_rule_id')),
                   'resources': str(g.get('_pve_rule_resources') or '')}
                  for g in (groups if isinstance(groups, list) else []) if isinstance(g, dict)]
    return jsonify({'resources': sorted(rows, key=lambda x: x['vmid']), 'groups': out_groups,
                    'quorate': quorate, 'master': master})


def _ha_guest(cluster_id, vmid):
    vm = core._vm_states(cluster_id).get(int(vmid))
    if not vm or vm.get('type') not in ('qemu', 'lxc') or vm.get('template'):
        return None
    return 'vm' if vm['type'] == 'qemu' else 'ct'


@bp.route('/api/vlab/admin/clusters/<cluster_id>/ha/resources', methods=['POST'])
@require_auth(perms=['vlab.pool.manage', 'ha.config'])
def cluster_ha_add(cluster_id):
    """{vmid, state?: started|stopped|ignored|disabled, group?, max_restart?, max_relocate?,
    comment?} - the guest goes under Proxmox HA."""
    from pegaprox.api import clusters as core_clusters
    mgr, err = _build_target(cluster_id)
    if err:
        return err
    data = _body()
    if set(data) - {'vmid', 'state', 'group', 'max_restart', 'max_relocate', 'comment'}:
        return _bad('Unknown field')
    try:
        vmid = _int(data, 'vmid', 100, 999999999)
        restarts = _int(data, 'max_restart', 0, 10, 1)
        relocates = _int(data, 'max_relocate', 0, 10, 1)
        comment = _text(data, 'comment', 200)
    except ValueError as e:
        return _bad(str(e))
    state = data.get('state') or 'started'
    if state not in _HA_STATES:
        return _bad(f"state: one of {', '.join(_HA_STATES)}")
    group = data.get('group') or None
    if group is not None and not (isinstance(group, str) and _HA_GROUP_RE.fullmatch(group)):
        return _bad('group: letters, digits, "-" and "_"')
    kind = _ha_guest(cluster_id, vmid)
    if not kind:
        return _bad('No such VM or container on the cluster', 404)
    if not core_clusters._ha_sid_authorized(cluster_id, f'{kind}:{vmid}'):
        return _bad('Access denied to this VM', 403)
    failed = _failed(mgr.add_vm_to_proxmox_ha(vmid, kind, group, restarts, relocates, state, comment), 'Adding to HA')
    if failed:
        return failed
    log_audit(_user(), 'ha.vm_added', f"{kind.upper()} {vmid} added to HA" + (f" (group: {group})" if group else ''),
              cluster=core._cluster_name(cluster_id, mgr))
    return jsonify({'success': True, 'sid': f'{kind}:{vmid}'}), 201


@bp.route('/api/vlab/admin/clusters/<cluster_id>/ha/resources/<int:vmid>', methods=['DELETE'])
@require_auth(perms=['vlab.pool.manage', 'ha.config'])
def cluster_ha_remove(cluster_id, vmid):
    """The guest leaves Proxmox HA (it keeps running where it is); also the entry of a guest that
    is gone from the cluster."""
    mgr, err = _build_target(cluster_id)
    if err:
        return err
    kind = _ha_guest(cluster_id, vmid) or _ha_kind(mgr, vmid)
    if not kind:
        return _bad('No such VM or container on the cluster', 404)
    from pegaprox.api.vms import _require_vm_access
    denied = _require_vm_access(cluster_id, vmid, 'vm.config', 'qemu' if kind == 'vm' else 'lxc')   # per-VM ACLs
    if denied:
        return denied
    failed = _failed(mgr.remove_vm_from_proxmox_ha(vmid, kind), 'Removing from HA')
    if failed:
        return failed
    log_audit(_user(), 'ha.vm_removed', f"{kind.upper()} {vmid} removed from HA", cluster=core._cluster_name(cluster_id, mgr))
    return jsonify({'success': True})


@bp.route('/api/vlab/admin/clusters/<cluster_id>/ha/groups', methods=['POST'])
@require_auth(perms=['vlab.pool.manage', 'ha.config'])
def cluster_ha_group_add(cluster_id):
    """{group, nodes: 'pve1:2,pve2', restricted?, nofailback?, comment?, resources?: 'vm:100,...'}
    - an HA group (a node-affinity rule on PVE 9.1+, which wants its guests named)."""
    from pegaprox.api import clusters as core_clusters
    _, err = _build_target(cluster_id)
    if err:
        return err
    data = _body()
    if set(data) - {'group', 'nodes', 'restricted', 'nofailback', 'comment', 'resources'}:
        return _bad('Unknown field')
    if not isinstance(data.get('group'), str) or not _HA_GROUP_RE.fullmatch(data['group']):
        return _bad('group: letters, digits, "-" and "_", starting with a letter')
    if not isinstance(data.get('nodes'), str) or not _HA_NODES_RE.fullmatch(data['nodes']):
        return _bad('nodes: node names separated by commas, each with an optional :priority')
    res = data.get('resources') or ''
    if res and not (isinstance(res, str) and _HA_SIDS_RE.fullmatch(res)):
        return _bad('resources: vm:<vmid> or ct:<vmid>, separated by commas')
    if any(k in data and not isinstance(data[k], bool) for k in ('restricted', 'nofailback')):
        return _bad('restricted, nofailback: true or false')
    try:
        _text(data, 'comment', 200)
    except ValueError as e:
        return _bad(str(e))
    return core_clusters.create_proxmox_ha_group(cluster_id)


@bp.route('/api/vlab/admin/clusters/<cluster_id>/ha/groups/<group>', methods=['DELETE'])
@require_auth(perms=['vlab.pool.manage', 'ha.config'])
def cluster_ha_group_remove(cluster_id, group):
    """The HA group (or node-affinity rule) goes; its guests stay under HA without it."""
    from pegaprox.api import clusters as core_clusters
    _, err = _build_target(cluster_id)
    if err:
        return err
    if not _HA_GROUP_RE.fullmatch(group):
        return _bad('Invalid group')
    return core_clusters.delete_proxmox_ha_group(cluster_id, group)


# --- 공유 저장소 (shared NAS storage, pegaprox/vlab/nas.py) ---------------------------------
#
# Folders by purpose (home, project, scratch), reached through autofs on Linux and a sign-in
# script in the user's own session on Windows; the engine checks through the QEMU guest agent
# that the map and the folders are there and fixes only what is missing. It runs inside the
# request that asks for it - a connect, a shared pool's routing, a build job's start
# (refresh_jobs), a pool grant - so the exits go out as that request's (ha.guard asks for a round
# of its own there) and no background step is added: nothing here asks ha.confirm_step. A guest
# without an agent, or a check that fails, never stops the connect: the answer carries it, the
# pool page shows it, the audit trail keeps it, the alert channels hear of it (once an hour per
# pool) and the support bundle has it.

STORAGE_FRESH = 300      # seconds a good result stands before the guest is asked again
STORAGE_WAIT = 8.0       # seconds a connect waits for the guest script
STORAGE_ALERT_EVERY = 3600
USAGE_EVERY = 6 * 3600   # how often a folder's size is measured (du) on a connect
CLEAN_EVERY = 24 * 3600  # how often old build job folders in scratch are removed
DATA_ON_NAS_ONLY = ('reset', 'classroom')   # pools whose desktops go back to their base
_storage_alerted = {}


def storage_config(pool_id):
    cfg = nas.get(pool_id)
    return cfg if cfg['enabled'] and cfg['server'] and cfg['share'] else None


def _dept_name(username):
    dep = catalog.department_of(username)
    d = catalog.get_department(dep) if dep else None
    return d['name'] if d else ''


def _user_folders(cfg, pool, username):
    try:
        return nas.folders_for(cfg, username, _dept_name(username), pool['name'])
    except ValueError:
        return None


def storage_paths(pool, username):
    """The user's folders in the pool: {kind, folders: {home|project|scratch: {linux, windows,
    nas, folder, quota_gb, retention_days?}}, data_on_nas_only}; None without shared storage."""
    cfg = storage_config(pool['id'])
    folders = _user_folders(cfg, pool, username) if cfg else None
    if not folders:
        return None
    out = {}
    for key, p in nas.paths(cfg, folders).items():
        f = cfg['folders'][key]
        out[key] = dict(p, folder=folders[key], quota_gb=f['quota_gb'], **({'retention_days': f['retention_days']} if key == 'scratch' else {}))
    return {'kind': cfg['kind'], 'folders': out, 'data_on_nas_only': pool.get('type') in DATA_ON_NAS_ONLY}


def _scratch_dir(pool, username):
    """Where the user's build jobs start (a folder per job under it), '' when not on the NAS."""
    cfg = storage_config(pool['id'])
    if not cfg or not cfg['build_workdir'] or not cfg['folders']['scratch']['enabled']:
        return ''
    folders = _user_folders(cfg, pool, username)
    return f"{cfg['linux_path']}/{folders['scratch']}" if folders else ''


def _guest_os(mgr, node, vmid, timeout=None):
    """'windows' or 'linux' from the agent's get-osinfo, None when the agent does not answer."""
    try:
        resp = mgr._api_get(_agent(mgr, node, vmid, 'get-osinfo'), **({'timeout': timeout} if timeout else {}))
        if getattr(resp, 'status_code', 0) != 200:
            return None
        info = ((resp.json() or {}).get('data') or {}).get('result') or {}
    except Exception:
        return None
    return 'windows' if str(info.get('id') or '').lower().startswith('mswindows') else 'linux'


# RHEL / Rocky / Alma ship qemu-guest-agent with guest-exec blocked (/etc/sysconfig/qemu-ga
# --block-rpcs); every engine step that runs something inside the desktop then fails with this
AGENT_EXEC_DISABLED_TEXT = ('이 데스크톱의 게스트 에이전트가 명령 실행(guest-exec)·파일 전송(guest-file)을 막고 있습니다. '
                            '템플릿의 qemu-guest-agent에서 허용하세요.')


def agent_exec_disabled(error_text):
    """Is this guest agent error "guest-exec is blocked by the agent's own config"?"""
    t = str(error_text or '').lower()
    return ('guest-exec' in t or 'guest-file' in t) and ('disabled' in t or 'not allowed' in t)


def _agent_run(mgr, node, vmid, command, stdin=None, wait=STORAGE_WAIT):
    """Run a command through the guest agent and wait up to `wait` seconds.
    (exit code or None while it runs, stdout, stderr, error text)."""
    data = {'command': command}
    if stdin:
        data['input-data'] = stdin
    try:
        resp = mgr._api_post(_agent(mgr, node, vmid, 'exec'), data=data)
    except Exception as e:
        return None, '', '', str(e)[:300]
    if getattr(resp, 'status_code', 0) != 200:
        return None, '', '', (getattr(resp, 'text', '') or 'guest agent refused')[:300]
    try:
        pid = (resp.json().get('data') or {}).get('pid')
    except Exception:
        pid = None
    if not pid:
        return None, '', '', 'guest agent returned no pid'
    end = time.monotonic() + wait
    while True:
        try:
            st = mgr._api_get(_agent(mgr, node, vmid, 'exec-status'), params={'pid': pid})
            st = (st.json().get('data') or {}) if getattr(st, 'status_code', 0) == 200 else {}
        except Exception:
            st = {}
        if st.get('exited'):
            return st.get('exitcode'), st.get('out-data') or '', st.get('err-data') or '', ''
        if time.monotonic() >= end:
            return None, '', '', ''
        time.sleep(0.4)


def _age(iso):
    """Seconds since a store.now() time (UTC, with its offset)."""
    from datetime import timezone
    try:
        then = datetime.fromisoformat(str(iso))
    except (TypeError, ValueError):
        return 1e9
    if then.tzinfo is None:
        then = then.replace(tzinfo=timezone.utc)
    return (datetime.now(timezone.utc) - then).total_seconds()


def _storage_view(r, pool=None):
    if not r:
        return None
    v = {k: r[k] for k in ('ok', 'code', 'detail', 'path', 'os', 'at', 'changed', 'warnings', 'usage')}
    if pool and r.get('username'):
        p = storage_paths(pool, r['username'])
        if p:
            v['paths'] = p
    return v


def _storage_failed(pool, desk, username, code, detail):
    log_audit(username or 'system', 'vlab.storage.fail',
              f"shared storage on {desk['name']} (qemu/{desk['vmid']}) for {username or '-'}: {code} {detail[:200]}", '')
    if time.time() - _storage_alerted.get(pool['id'], 0) < STORAGE_ALERT_EVERY:
        return
    _storage_alerted[pool['id']] = time.time()
    _alert(f"공유 저장소 연결 실패: {pool['name']}",
           f"{desk['name']} 에서 {username or '-'} 사용자의 공유 저장소를 준비하지 못했습니다 ({code}). {detail[:300]}",
           {'kind': 'storage_failed', 'pool': pool['name'], 'desktop': desk['name'], 'code': code, 'severity': 'warning'})


def _storage_record(desk, pool, username, ok, code, detail, path, changed, os_kind, **extra):
    nas.record(desk['id'], username, pool['id'], ok, code, detail, path, changed, os_kind, **extra)
    if extra.get('usage'):
        from pegaprox.api.vlab_notices import storage_usage
        try:
            storage_usage(pool, username, extra['usage'])
        except Exception as e:
            logging.warning(f'[VLAB] storage notices: {e}')
    return _storage_view(nas.last(desk['id'], username), pool)


def _desk_users(cfg, pool, desk, username):
    """{guest account: {template: folder}} of everyone who used the desktop, and the caller."""
    out = {}
    for u in set(nas.users_on(desk['id']) + ([username] if username else [])):
        n, f = nas.guest_name(u), _user_folders(cfg, pool, u)
        if n and f:
            out[n] = f
    return out


def _desk_datasets(pool, usernames):
    """The research datasets a desktop of the pool mounts read-only: those of the pool one of
    its users may use (usernames None: all of the pool's, for the template). Never raises."""
    try:
        from pegaprox.api.vlab_data import datasets_for
        return datasets_for(pool['id'], usernames)
    except Exception as e:
        logging.warning(f"[VLAB] datasets for pool {pool.get('name')}: {e}")
        return []


def _engine_folders(cfg, folders, keys, uid, gid):
    """create_by engine: make the missing folders on the engine host. Error text or None."""
    for key in keys:
        if key == 'project' or key not in folders:
            continue
        err = nas.engine_make(cfg, folders[key], uid, gid)
        if err:
            return err
    return None


def ensure_storage(desk, pool, username, mgr=None, node=None, force=False, wait=STORAGE_WAIT):
    """Check the pool's share on the desktop (the autofs map, or the sign-in script on Windows)
    and the user's folders; fix only what is missing. username '': the share alone. A good
    result less than STORAGE_FRESH old is answered without asking the guest. Returns the
    result view, None when the pool has no shared storage or the desktop is a container."""
    cfg = storage_config(pool['id'])
    if not cfg or desk.get('vm_type') != 'qemu':
        return None
    username = username or ''
    prev = nas.last(desk['id'], username)
    if not force and prev and prev['ok'] and _age(prev['at']) < STORAGE_FRESH:
        return _storage_view(prev, pool)
    name, folders = None, {}
    if username:
        name, folders = nas.guest_name(username), _user_folders(cfg, pool, username)
        if not name or not folders:
            return _storage_record(desk, pool, username, False, 'BAD_NAME',
                                   f'{username!r} cannot be an account or folder name on the guest', '', False, '')
    mgr = mgr or cluster_managers.get(desk['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return _storage_view(prev, pool)
    if not node:
        live = core._vm_states(desk['cluster_id']).get(int(desk['vmid'])) or {}
        if live.get('status') != 'running':
            return _storage_record(desk, pool, username, None, 'NOT_RUNNING', '', '', False, '')
        node = live.get('node') or desk['node']
    os_kind = _guest_os(mgr, node, desk['vmid'])
    if not os_kind:
        _storage_failed(pool, desk, username, 'NO_AGENT', '')
        return _storage_record(desk, pool, username, False, 'NO_AGENT',
                               'the QEMU guest agent does not answer (qemu-guest-agent installed, agent: 1 on the VM?)', '', False, '')
    first = next((folders[k] for k in ('home', 'scratch', 'project') if k in folders), '')
    users = _desk_users(cfg, pool, desk, username)
    sets = _desk_datasets(pool, set(nas.users_on(desk['id']) + ([username] if username else [])))
    if os_kind == 'windows':
        script = nas.windows_script(cfg, users, extra=datasets.windows_links(sets) if sets else ())
        command = ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-Command', script]
        path = (nas.paths(cfg, folders)[next(iter(folders))]['windows'] or '') if folders else ''
        secret, measure, clean = '', False, 0
    else:
        measure = bool(username) and (force or _age((prev or {}).get('usage_at')) > USAGE_EVERY)
        days = cfg['folders']['scratch'].get('retention_days') or 0
        clean = days if username and 'scratch' in folders and _age((prev or {}).get('cleaned_at')) > CLEAN_EVERY else 0
        script = nas.linux_script(cfg, name, folders, users=users, measure=measure, cleanup_days=clean,
                                  datasets_line=datasets.autofs_entry(sets))
        command = ['/bin/sh', '-c', script]
        path = f"{cfg['linux_path']}/{first}" if first else cfg['linux_path']
        secret = nas.password(pool['id']) if cfg['kind'] == 'smb' and cfg['smb_auth'] == 'service' else ''
    code, out, err, e = _agent_run(mgr, node, desk['vmid'], command, stdin=secret or None, wait=wait)
    if code is None:
        if e:
            _storage_failed(pool, desk, username, 'AGENT_ERROR', e)
            return _storage_record(desk, pool, username, False, 'AGENT_ERROR', e, path, False, os_kind)
        return _storage_record(desk, pool, username, None, 'PENDING', 'still running on the guest', path, False, os_kind)
    got = nas.parse_output(out)
    changed = got.get('changed') == '1'
    if code != 0:
        label = nas.CODES.get(code, 'FAILED')
        detail = (err or '').strip()[-500:] or f'exit {code}'
        _storage_failed(pool, desk, username, label, detail)
        return _storage_record(desk, pool, username, False, label, detail, path, False, os_kind)
    warnings = []
    if os_kind == 'windows':
        warnings.append('AT_SIGN_IN')        # the drives come with the user's next sign-in
    if got.get('autofs') == 'missing':
        warnings.append('NO_AUTOFS')
    if username and got.get('uid', '').isdigit() and got.get('gid', '').isdigit():
        local = got.get('local') == '1'
        nas.remember_ids(username, got['uid'], got['gid'], local)
        if local and cfg['kind'] == 'nfs':
            warnings.append('LOCAL_ACCOUNT')
        missing = [k for k in got['missing'] if k != 'project']
        if missing and cfg['create_by'] == 'engine':
            why = _engine_folders(cfg, folders, missing, got['uid'], got['gid'])
            if why:
                _storage_failed(pool, desk, username, 'ENGINE_FOLDER', why)
                return _storage_record(desk, pool, username, False, 'ENGINE_FOLDER', why, path, False, os_kind)
            changed = True
    if 'project' in got['missing']:
        warnings.append('PROJECT_MISSING')
    if got['atsignin']:
        warnings.append('AT_SIGN_IN')
    usage = got['usage']
    for key, kb in usage.items():
        q = (cfg['folders'].get(key) or {}).get('quota_gb') or 0
        if q and kb > q * 1024 * 1024 and 'OVER_QUOTA' not in warnings:
            warnings.append('OVER_QUOTA')
    if changed:
        log_audit(username or 'system', 'vlab.storage.mount', f"shared storage on {desk['name']} (qemu/{desk['vmid']}): {path}", '')
    if 'LOCAL_ACCOUNT' in warnings and not (prev and 'LOCAL_ACCOUNT' in (prev.get('warnings') or [])):
        log_audit(username, 'vlab.storage.warn', f"{desk['name']}: {name} is a local account - its uid is not the NAS's", '')
    return _storage_record(desk, pool, username, True, 'OK', '', path, changed, os_kind, warnings=sorted(set(warnings)),
                           usage=usage if measure else None, cleaned=bool(clean))


def storage_on_connect(desk, pool, mgr, node, username):
    """The connect route's step: never raises, never stops the connect."""
    try:
        return ensure_storage(desk, pool, username, mgr, node)
    except Exception as e:
        logging.warning(f"[VLAB] shared storage on {desk.get('name')}: {e}")
        return None


def provision_granted(pool, usernames):
    """create_by engine: make the folders of users a grant names, when a guest already told the
    engine their uid/gid (else at their first connect). Returns {username: error or None}."""
    cfg = storage_config(pool['id'])
    if not cfg or cfg['create_by'] != 'engine':
        return {}
    out = {}
    for u in usernames:
        ids, folders = nas.ids_of(u), _user_folders(cfg, pool, u)
        if ids and folders:
            out[u] = _engine_folders(cfg, folders, list(folders), ids['uid'], ids['gid'])
    return out


def _pool_storage_out(pool_id):
    cfg = nas.get(pool_id)
    rows = nas.results(pool_id=pool_id, limit=200)
    desks = {d['id']: d['name'] for d in store.list_desktops(pool_id)}
    for r in rows:
        r['desktop'] = desks.get(r['desktop_id'])
    status = {'ok': sum(1 for r in rows if r['ok'] is True), 'failed': sum(1 for r in rows if r['ok'] is False),
              'pending': sum(1 for r in rows if r['ok'] is None),
              'warnings': sum(1 for r in rows if r['ok'] and r['warnings']), 'last': rows[0] if rows else None}
    pool = store.get_pool(pool_id)
    files = None
    if storage_config(pool_id) and not (cfg['kind'] == 'smb' and cfg['smb_auth'] == 'service'):
        master, amap = nas.autofs_files(cfg, datasets.autofs_entry(_desk_datasets(pool or {'id': pool_id}, None)))
        files = {nas.AUTOFS_MASTER: master, nas.AUTOFS_MAP: amap}
    return {'storage': cfg, 'status': status, 'results': rows[:50], 'autofs': files,
            'data_on_nas_only': bool(pool and pool.get('type') in DATA_ON_NAS_ONLY)}


def _storage_pool(pool_id):
    pool = store.get_pool(pool_id)
    if not pool or not core._can_reach(pool['cluster_id']):
        return None, _bad('Pool not found', 404)
    return pool, None


@bp.route('/api/vlab/admin/pools/<pool_id>/storage', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def get_pool_storage(pool_id):
    _, err = _storage_pool(pool_id)
    if err:
        return err
    return jsonify(dict(_pool_storage_out(pool_id), defaults=nas.DEFAULTS))


@bp.route('/api/vlab/admin/pools/<pool_id>/storage', methods=['PUT'])
@require_auth(perms=['vlab.pool.manage'])
def set_pool_storage(pool_id):
    pool, err = _storage_pool(pool_id)
    if err:
        return err
    cfg, new_password, why = nas.validate(request.get_json(silent=True), nas.get(pool_id))
    if why:
        return _bad(why)
    saved = nas.save(pool_id, cfg, new_password)
    on = [k for k in nas.TEMPLATES if cfg['folders'][k]['enabled']]
    what = (f"{cfg['kind']} {cfg['server']}:{cfg['share']} -> {cfg['linux_path']}, folders {', '.join(on)}, "
            f"made by {cfg['create_by']}" if cfg['enabled'] else 'off')
    if new_password is not None:
        what += ', password changed' if new_password else ', password removed'
    log_audit(_user(), 'vlab.pool.storage', f"pool '{pool['name']}': {what}", get_client_ip())
    return jsonify({'storage': saved})


@bp.route('/api/vlab/admin/pools/<pool_id>/storage/check', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def check_pool_storage(pool_id):
    """Check and fix it now on the pool's running VMs (at most 10), folder sizes measured: each
    assigned user's folders, or the share alone on an unassigned one. {desktop_id?} for one."""
    pool, err = _storage_pool(pool_id)
    if err:
        return err
    if not storage_config(pool_id):
        return _bad('Shared storage is off for this pool', 409)
    mgr = cluster_managers.get(pool['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return _bad('Cluster not connected', 503)
    only = str(_body().get('desktop_id') or '')
    live = core._vm_states(pool['cluster_id'])
    out = []
    for d in store.list_desktops(pool_id):
        if (only and d['id'] != only) or d['vm_type'] != 'qemu':
            continue
        vm = live.get(int(d['vmid'])) or {}
        if vm.get('status') != 'running':
            continue
        r = ensure_storage(d, pool, d.get('assigned_user') or '', mgr, vm.get('node') or d['node'], force=True, wait=15.0)
        out.append(dict(r or {}, desktop=d['name'], desktop_id=d['id'], username=d.get('assigned_user') or ''))
        if len(out) >= 10:
            break
    log_audit(_user(), 'vlab.pool.storage.check', f"pool '{pool['name']}': {len(out)} VMs", get_client_ip())
    return jsonify(dict(_pool_storage_out(pool_id), checked=out))


@bp.route('/api/vlab/me/storage', methods=['GET'])
@require_auth(perms=['vlab.desk'])
def my_storage():
    """The caller's folders on shared storage: every pool with it the caller has a desktop in or
    is granted (shared, build farm), the paths, quota, last measured size and last check."""
    username = _user()
    pools = {}
    for d in store.desktops_of_user(username):
        p = store.get_pool(d['pool_id'])
        if p and core._can_reach(p['cluster_id']):
            pools[p['id']] = p
    for p in store.list_pools():
        if (p['id'] not in pools and p['type'] in ('shared', 'buildfarm') and core._can_reach(p['cluster_id'])
                and granted(p['id'], username)):
            pools[p['id']] = p
    out = []
    for p in sorted(pools.values(), key=lambda x: x['name']):
        paths = storage_paths(p, username)
        if not paths:
            continue
        rows = nas.results(pool_id=p['id'], username=username, limit=20)
        measured = next((r for r in rows if r.get('usage')), None)
        out.append({'pool_id': p['id'], 'pool': p['name'], 'pool_type': p['type'], 'kind': paths['kind'],
                    'folders': paths['folders'], 'data_on_nas_only': paths['data_on_nas_only'],
                    'usage': measured['usage'] if measured else {}, 'usage_at': measured['usage_at'] if measured else None,
                    'last': _storage_view(rows[0]) if rows else None})
    return jsonify({'folders': out})
