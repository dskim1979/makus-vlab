# -*- coding: utf-8 -*-
"""
MOAVI Desk - 시간 동기화 (MAKUS): one NTP setting for the whole platform.

An administrator names up to MAX_SERVERS NTP servers (플랫폼 설정 > 시간 동기화). Empty is off:
everything keeps the clock it had before (the bundled DC serves the host's clock, desktops keep
their own setting). Set, it reaches:

  bundled DC   its start script (deploy/directory/entrypoint.sh in the console repository) asks
               GET /api/vlab/ntp/servers every minute over the compose network. With servers its
               chrony runs without -x (cap_add SYS_TIME) and sets the host's kernel clock from them
               (makestep 1 3): one clock for the KDC (Kerberos), the engine and the desktops. No
               servers: -x as before (serves the host's clock, never sets it). chronyd refused
               without -x (no SYS_TIME): -x on the local clock only, mode=fallback. It writes what
               it does to ntp-state in the vlab-directory-out volume, read here (dc_state).
  desktops     through the guest agent (pegaprox/api/vlab_ntp.py, the minute loop at most every
               NTP_EVERY): Windows in a domain keeps NT5DS (it follows its DC; a manual peer list
               MOAVI set before goes back to the domain hierarchy), Windows outside one gets a
               manual peer list (w32tm), Linux chrony or systemd-timesyncd. With the bundled DC on,
               desktops are pointed at the DC instead of the servers: the DC follows them, it is
               on the desktop network already (their DNS), and members and non-members then read
               one clock - the one Kerberos checks against.
  nodes        shown only. The Proxmox nodes are the site's: their offset is read, never changed.
  templates    left alone.

What each desktop got is kept in vlab_ntp_applied (shared with the HA partner: a new leader
does not apply everything again).
"""

import ipaddress
import logging
import os
import re
import shlex
import socket
import struct
import threading
import time

from pegaprox.vlab.store import db as _store_db, now

SETTINGS_KEY = 'vlab_ntp'
MAX_SERVERS = 4
SNTP_TIMEOUT = 2.0
DC_STATE_STALE = 300            # the DC writes its state every minute
NTP_EPOCH = 2208988800          # 1900-01-01 to 1970-01-01

_HOST = re.compile(r'^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$')

_SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS vlab_ntp_applied (
        desktop_id TEXT PRIMARY KEY,
        target TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT '',
        code TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '',
        os TEXT NOT NULL DEFAULT '',
        at TEXT NOT NULL
    )''',
)
TABLES = ('vlab_ntp_applied',)

_lock = threading.Lock()


def db():
    d = _store_db()
    if not getattr(d, '_vlab_ntp', False):
        with _lock:
            if not getattr(d, '_vlab_ntp', False):
                for stmt in _SCHEMA:
                    d.execute(stmt)
                d._vlab_ntp = True
    return d


# --- the setting ---------------------------------------------------------------------------------

def clean_servers(v):
    """(servers, None) or (None, error). A list or a comma / space separated string; host names,
    IPv4 or IPv6, at most MAX_SERVERS, no repeats. Empty is off."""
    if v is None:
        v = []
    if isinstance(v, str):
        v = re.split(r'[\s,]+', v)
    if not isinstance(v, list):
        return None, 'servers: a list of host names or addresses'
    out = []
    for x in v:
        if not isinstance(x, str):
            return None, 'servers: a list of host names or addresses'
        x = x.strip().strip('[]')
        if not x:
            continue
        try:
            ip = ipaddress.ip_address(x)
        except ValueError:
            ip = None
        if ip is not None:
            if ip.is_loopback or ip.is_unspecified or ip.is_multicast:
                return None, f'{x}: not an address the desktops can reach'
            x = str(ip)
        elif not _HOST.match(x) or x.replace('.', '').isdigit():
            return None, f'{x}: not a host name or an IP address'
        else:
            x = x.lower()
        if x not in out:
            out.append(x)
    if len(out) > MAX_SERVERS:
        return None, f'at most {MAX_SERVERS} servers'
    return out, None


def _settings():
    from pegaprox.api.helpers import load_server_settings
    return load_server_settings() or {}


def config():
    """{'servers': [...], 'updated_at', 'updated_by'}. Never saved: VLAB_NTP_SERVERS (install.sh)."""
    saved = _settings().get(SETTINGS_KEY)
    if isinstance(saved, dict):
        servers, err = clean_servers(saved.get('servers'))
        return {'servers': servers if not err else [], 'updated_at': saved.get('updated_at') or '',
                'updated_by': saved.get('updated_by') or ''}
    servers, err = clean_servers(os.environ.get('VLAB_NTP_SERVERS') or '')
    if err:
        logging.warning(f'[VLAB] VLAB_NTP_SERVERS ignored: {err}')
    return {'servers': servers if not err else [], 'updated_at': '', 'updated_by': 'install' if servers and not err else ''}


def servers():
    return config()['servers']


def save(servers_, by=''):
    from pegaprox.api.helpers import save_server_settings
    s = _settings()
    s[SETTINGS_KEY] = {'servers': list(servers_), 'updated_at': now(), 'updated_by': by}
    save_server_settings(s)
    return config()


def dc_address():
    """The bundled DC's address on the desktop network, '' when it is off."""
    from pegaprox.vlab import directory
    d = directory.config()
    return d['ip'] if d['enabled'] and d['ip'] else ''


def desktop_servers():
    """What the desktops are given: the bundled DC when it runs (it follows the servers), else the
    servers themselves. [] while the setting is off."""
    s = servers()
    if not s:
        return []
    dc = dc_address()
    return [dc] if dc else s


def target_text(servers_):
    return ' '.join(servers_)


# --- the desktops ----------------------------------------------------------------------------------

def windows_script(servers_):
    """PowerShell for a Windows desktop. Exit 0 with OK / DOMAIN / OFF, 23 when the setting did not
    take. In a domain NT5DS stays (only a peer list MOAVI set before is taken back); outside one the
    servers go in as a manual peer list (0x8: client mode); [] takes MOAVI's list back to Windows'
    own default (time.windows.com)."""
    peers = ' '.join(f'{h},0x8' for h in servers_)
    return '\n'.join([
        "$ErrorActionPreference = 'Stop'",
        f"$peers = '{peers}'",
        r"$mark = 'HKLM:\SOFTWARE\MOAVI\TimeSync'",
        r"$par = 'HKLM:\SYSTEM\CurrentControlSet\Services\W32Time\Parameters'",
        "$mine = (Get-ItemProperty -Path $mark -Name Peers -ErrorAction SilentlyContinue).Peers",
        "function Start-Time { Set-Service W32Time -StartupType Automatic; "
        "if ((Get-Service W32Time).Status -ne 'Running') { Start-Service W32Time } }",
        "if ((Get-CimInstance Win32_ComputerSystem).PartOfDomain) {",
        "  if ($mine) { Start-Time; & w32tm.exe /config /syncfromflags:domhier /update | Out-Null;"
        " Remove-Item -Path $mark -Force -ErrorAction SilentlyContinue; & w32tm.exe /resync /nowait | Out-Null }",
        "  'DOMAIN'; exit 0",
        "}",
        "if (-not $peers) {",
        "  if ($mine) { Start-Time; & w32tm.exe /config '/manualpeerlist:time.windows.com,0x9' /syncfromflags:manual /update | Out-Null;"
        " Remove-Item -Path $mark -Force -ErrorAction SilentlyContinue; & w32tm.exe /resync /nowait | Out-Null }",
        "  'OFF'; exit 0",
        "}",
        "Start-Time",
        '& w32tm.exe /config "/manualpeerlist:$peers" /syncfromflags:manual /reliable:no /update | Out-Null',
        "$now = Get-ItemProperty -Path $par",
        "if ($now.NtpServer -ne $peers -or $now.Type -ne 'NTP') {",
        "  Set-ItemProperty -Path $par -Name NtpServer -Value $peers",
        "  Set-ItemProperty -Path $par -Name Type -Value 'NTP'",
        "  & w32tm.exe /config /update | Out-Null",
        "  if ((Get-ItemProperty -Path $par).NtpServer -ne $peers) { 'CONFIG_FAILED'; exit 23 }",
        "}",
        "New-Item -Path $mark -Force | Out-Null",
        "Set-ItemProperty -Path $mark -Name Peers -Value $peers",
        "& w32tm.exe /resync /nowait | Out-Null",
        "'OK'",
    ])


def linux_script(servers_):
    """sh for a Linux desktop: chrony when it is there (MOAVI's `server` lines in its config, the
    site's own server / pool lines commented out while they are), else systemd-timesyncd (a
    drop-in). Exit 0 with CHRONY / TIMESYNCD / OFF, 23 when the service did not restart, 24 when
    neither is installed. [] takes MOAVI's lines out and the site's back."""
    s = shlex.quote(target_text(servers_))
    return f'''S={s}
conf=''
for f in /etc/chrony/chrony.conf /etc/chrony.conf; do [ -f "$f" ] && conf=$f && break; done
if [ -n "$conf" ] && command -v chronyd >/dev/null 2>&1; then
  tmp="$conf.moavi.$$"
  sed -e '/ # moavi-ntp$/d' -e 's/^#moavi# //' "$conf" > "$tmp" || exit 23
  if [ -n "$S" ]; then
    sed -E 's/^((server|pool|peer)[[:space:]].*)$/#moavi# \\1/' "$tmp" > "$tmp.2" && mv "$tmp.2" "$tmp"
    for h in $S; do echo "server $h iburst # moavi-ntp" >> "$tmp"; done
  fi
  if cmp -s "$tmp" "$conf"; then rm -f "$tmp"; else
    cat "$tmp" > "$conf" && rm -f "$tmp"
    systemctl restart chronyd >/dev/null 2>&1 || systemctl restart chrony >/dev/null 2>&1 || service chronyd restart >/dev/null 2>&1 || service chrony restart >/dev/null 2>&1 || exit 23
  fi
  chronyc -a makestep >/dev/null 2>&1 || true
  echo CHRONY; exit 0
fi
if [ -x /lib/systemd/systemd-timesyncd ] || [ -x /usr/lib/systemd/systemd-timesyncd ]; then
  f=/etc/systemd/timesyncd.conf.d/moavi.conf
  changed=''
  if [ -n "$S" ]; then
    mkdir -p /etc/systemd/timesyncd.conf.d
    printf '[Time]\\nNTP=%s\\nFallbackNTP=\\n' "$S" > "$f.new"
    if cmp -s "$f.new" "$f"; then rm -f "$f.new"; else mv "$f.new" "$f"; changed=1; fi
    timedatectl set-ntp true >/dev/null 2>&1 || true
  elif [ -e "$f" ]; then
    rm -f "$f"; changed=1
  fi
  [ -z "$changed" ] || systemctl restart systemd-timesyncd >/dev/null 2>&1 || exit 23
  echo TIMESYNCD; exit 0
fi
[ -n "$S" ] || {{ echo OFF; exit 0; }}
echo 'neither chrony nor systemd-timesyncd is installed' >&2
exit 24
'''


EXIT_CODES = {23: 'CONFIG_FAILED', 24: 'NO_TOOLS'}


def applied(desktop_id):
    return db().query_one('SELECT * FROM vlab_ntp_applied WHERE desktop_id = ?', (desktop_id,))


def applied_map():
    return {r['desktop_id']: dict(r) for r in db().query('SELECT * FROM vlab_ntp_applied')}


def record(desktop_id, target, state, code='', detail='', os_kind=''):
    db().execute('''INSERT INTO vlab_ntp_applied (desktop_id, target, state, code, detail, os, at)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(desktop_id) DO UPDATE SET target = excluded.target, state = excluded.state,
                    code = excluded.code, detail = excluded.detail, os = excluded.os, at = excluded.at''',
                 (desktop_id, target, state, code, (detail or '')[:300], os_kind or '', now()))
    return applied(desktop_id)


def forget(desktop_id):
    """The desktop is gone, or back on a base that predates what it was given: applied again."""
    db().execute('DELETE FROM vlab_ntp_applied WHERE desktop_id = ?', (desktop_id,))


def desktop_state(row, target):
    """'done', 'failed' or 'pending' of a desktop against the current target; None when there is
    nothing to do (the setting off and nothing applied before)."""
    if not row:
        return 'pending' if target else None
    if row['target'] != target:
        return 'pending'
    return row['state'] if row['state'] in ('done', 'failed') else 'pending'


# --- the clocks ------------------------------------------------------------------------------------

def sntp_offset(host, timeout=SNTP_TIMEOUT):
    """{'offset': s (the server's time minus this host's), 'delay': s, 'stratum': n} from one SNTP
    request. Raises OSError / ValueError when the server does not answer properly."""
    info = socket.getaddrinfo(host, 123, 0, socket.SOCK_DGRAM)
    if not info:
        raise OSError('no address')
    family, _t, _p, _c, addr = info[0]
    s = socket.socket(family, socket.SOCK_DGRAM)
    try:
        s.settimeout(timeout)
        t1 = time.time()
        sec = int(t1) + NTP_EPOCH
        frac = int((t1 % 1) * (1 << 32))
        s.sendto(b'\x23' + b'\x00' * 39 + struct.pack('!II', sec, frac), addr)    # LI 0, VN 4, client
        data, _ = s.recvfrom(512)
        t4 = time.time()
    finally:
        s.close()
    return parse_sntp(data, t1, t4)


def parse_sntp(data, t1, t4):
    if len(data) < 48:
        raise ValueError('short NTP answer')
    mode, stratum = data[0] & 7, data[1]
    if mode not in (4, 5) or stratum == 0 or stratum > 15:
        raise ValueError(f'the server is not synchronised (stratum {stratum})')

    def ts(off):
        sec, frac = struct.unpack('!II', data[off:off + 8])
        return sec - NTP_EPOCH + frac / float(1 << 32)
    t2, t3 = ts(32), ts(40)
    return {'offset': round(((t2 - t1) + (t3 - t4)) / 2, 4), 'delay': round((t4 - t1) - (t3 - t2), 4),
            'stratum': stratum}


def check_servers(servers_):
    """Each server from this host: [{'host', 'ok', 'offset', 'delay', 'stratum', 'error'}]."""
    out = []
    for h in servers_:
        try:
            r = sntp_offset(h)
            out.append({'host': h, 'ok': True, 'error': '', **r})
        except Exception as e:
            out.append({'host': h, 'ok': False, 'offset': None, 'delay': None, 'stratum': None,
                        'error': (str(e) or e.__class__.__name__)[:200]})
    return out


def parse_tracking(csv_line):
    """`chronyc -n -c tracking` into {'source', 'stratum', 'offset', 'synced'}; {} when unreadable.
    offset: the DC's (the host's) clock minus the NTP time, positive when it is fast - chrony's
    "System time" correction turned round (a positive correction means the clock is slow)."""
    parts = (csv_line or '').strip().split(',')
    if len(parts) < 14:
        return {}
    try:
        stratum, offset = int(parts[2]), float(parts[4])
    except ValueError:
        return {}
    local = parts[0].upper() == '7F7F0101' or parts[1] in ('127.127.1.1', '')
    leap = parts[13].strip()
    return {'source': '' if local else parts[1], 'stratum': stratum, 'offset': round(-offset, 4),
            'synced': not local and leap.lower() != 'not synchronised'}


def dc_state():
    """The bundled DC's NTP as its start script last wrote it (ntp-state in vlab-directory-out)."""
    from pegaprox.vlab import directory
    d = directory.config()
    out = {'on': bool(d['enabled']), 'address': d['ip'], 'servers': [], 'mode': '',
           'state': 'off' if not d['enabled'] else 'unknown',
           'source': '', 'offset': None, 'stratum': None, 'at': None}
    if not d['enabled']:
        return out
    try:
        with open(os.path.join(d['files'], 'ntp-state'), encoding='utf-8') as f:
            kv = dict(line.rstrip('\n').split('=', 1) for line in f if '=' in line)
    except OSError:
        return out
    try:
        at = int(kv.get('at') or 0)
    except ValueError:
        at = 0
    out['servers'] = (kv.get('servers') or '').split()
    out['mode'] = (kv.get('mode') or '').strip()      # serve | discipline | fallback
    out['at'] = at or None
    tr = parse_tracking(kv.get('tracking') or '')
    out.update({k: tr.get(k) for k in ('source', 'offset', 'stratum') if k in tr})
    if not at or time.time() - at > DC_STATE_STALE:
        out['state'] = 'stale'
    elif out['mode'] == 'fallback':
        out['state'] = 'fallback'       # servers set, but chronyd could not follow them (no SYS_TIME, or a start error in the DC log)
    elif not out['servers']:
        out['state'] = 'host'           # serving the host's clock (the setting off, or not taken yet)
    else:
        out['state'] = 'synced' if tr.get('synced') else 'unsynced'
    return out
