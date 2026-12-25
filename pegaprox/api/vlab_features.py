"""MOAVI Desk: the site profile and its feature groups (pegaprox/vlab/features.py).

  GET  /api/vlab/features          {profile, groups, chosen, catalog}   signed in
  PUT  /api/vlab/admin/features    {profile, groups}                    admin.settings
  GET  /api/vlab/admin/install     the install's address, ports and bundled domain   admin.settings

The install values come from the install .env (deploy/install.sh asks them): shown, not changed here.
The ports are published by Docker on the host and the domain is made on the DC's first start, so a
change goes through the .env and `docker compose up -d` - the domain only before the first start.
"""
import os

from flask import Blueprint, jsonify, request

from pegaprox.utils.audit import get_client_ip, log_audit
from pegaprox.utils.auth import require_auth
from pegaprox.vlab import features, directory, logon_ca

bp = Blueprint('vlab_features', __name__)


def _catalog():
    return {'groups': list(features.GROUPS), 'bundles': list(features.BUNDLES),
            'profiles': {k: list(v) for k, v in features.PROFILES.items()}}


@bp.route('/api/vlab/features', methods=['GET'])
@require_auth()
def get_features():
    return jsonify(dict(features.get(), catalog=_catalog()))


@bp.route('/api/vlab/admin/features', methods=['PUT'])
@require_auth(perms=['admin.settings'])
def put_features():
    data = request.get_json(silent=True) or {}
    profile = data.get('profile')
    if profile not in features.PROFILES:
        return jsonify({'error': 'profile must be one of ' + ', '.join(features.PROFILES)}), 400
    groups = data.get('groups')
    if groups is None:
        groups = features.defaults_for(profile, data.get('bundles') or ())
    if not isinstance(groups, list) or any(g not in features.GROUPS for g in groups):
        return jsonify({'error': 'groups: a list of ' + ', '.join(features.GROUPS)}), 400
    user = request.session.get('user', '')
    saved = features.save(profile, groups, by=user)
    log_audit(user, 'vlab.features', f"profile {saved['profile']}, groups {', '.join(saved['groups']) or '(core only)'}", get_client_ip())
    return jsonify(dict(saved, catalog=_catalog()))


def _port(name, default):
    v = (os.environ.get(name) or '').strip()
    return int(v) if v.isdigit() and 0 < int(v) < 65536 else default


def install_settings():
    """What the install was set up with, read from the engine's environment."""
    from urllib.parse import urlsplit
    host = (os.environ.get('VLAB_HOSTNAME') or '').strip() or 'vlab.local'
    https = _port('VLAB_HTTPS_PORT', 443)
    wg_on = (os.environ.get('VLAB_WARPGATE') or '0').strip() == '1'
    try:
        wg_http = urlsplit(os.environ.get('VLAB_WARPGATE_URL') or '').port or 8888
    except ValueError:
        wg_http = 8888
    d = directory.config()
    return {
        'hostname': host,
        'url': f"https://{host}{'' if https == 443 else f':{https}'}",
        'ports': {'https': https, 'http': _port('VLAB_HTTP_PORT', 80)},
        'warpgate': {'on': wg_on, 'http': wg_http, 'rdp': _port('VLAB_WARPGATE_RDP_PORT', 3389),
                     'ssh': _port('VLAB_WARPGATE_SSH_PORT', 2222), 'vnc': _port('VLAB_WARPGATE_VNC_PORT', 5900)},
        'directory': {'on': d['enabled'], 'realm': d['realm'], 'domain': d['domain'], 'fqdn': d['fqdn'], 'ip': d['ip']},
        'crl_url': (os.environ.get('VLAB_LOGON_CRL_URL') or '').strip() or logon_ca.default_crl_url(),
        'ntp_servers': _ntp_servers(),
    }


def _ntp_servers():
    """시간 동기화's servers (install.sh's VLAB_NTP_SERVERS until the console saves its own)."""
    try:
        from pegaprox.vlab import ntp
        return ntp.servers()
    except Exception:
        return []


@bp.route('/api/vlab/admin/install', methods=['GET'])
@require_auth(perms=['admin.settings'])
def get_install():
    return jsonify(install_settings())
