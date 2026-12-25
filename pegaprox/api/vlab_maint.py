# -*- coding: utf-8 -*-
"""
MOAVI Desk 유지 관리 작업: Windows Update and Microsoft Defender scans on Windows desktops, at the
times an admin set, a few at a time. All desktops patching or scanning at once fill the SAN's link
and the nodes' disks and CPUs (as full clones did, vlab.FULL_CLONES_AT_ONCE); a job runs at most
max_total of its VMs at once, and at most max_per_node on one node counting every job's runs.

  GET    /api/vlab/admin/maintenance                     jobs, recent runs, the scripts' limits     vlab.pool.view
  POST   /api/vlab/admin/maintenance/jobs                create a job                                vlab.pool.manage
  PUT    /api/vlab/admin/maintenance/jobs/<id>           change a job                                vlab.pool.manage
  DELETE /api/vlab/admin/maintenance/jobs/<id>           delete a job (its history stays)            vlab.pool.manage
  POST   /api/vlab/admin/maintenance/jobs/<id>/run       run it now (the window is the job's length) vlab.pool.manage
  GET    /api/vlab/admin/maintenance/runs/<id>           a run and its VMs                           vlab.pool.view
  POST   /api/vlab/admin/maintenance/runs/<id>/stop      no more VMs start; the running ones finish  vlab.pool.manage

A job: kind update (COM Microsoft.Update.Session, no PSWindowsUpdate; UsoClient when the COM API is
refused) or scan (Start-MpScan QuickScan / FullScan); targets pools or VMs; start and end time (server
local time) once / daily / weekly; a desktop someone is connected to (an open portal session) is
skipped or put off to later in the window; restart never / when nobody is on it / at once.

The script runs through the guest agent (guest-exec, as SYSTEM) and is left running: each round asks
exec-status for its pid, and the script also writes its answer to C:\\ProgramData\\MOAVI\\Maint so a
lost pid (an agent restart) can still be read. At the window's end no VM starts any more; a scan
still running is stopped, an update install is left to finish (stopping it half way is worse).
"""

import base64
import json
import logging
import threading
import time
from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request

from pegaprox.api import vlab as core
from pegaprox.globals import cluster_managers
from pegaprox.utils.audit import get_client_ip, log_audit
from pegaprox.utils.auth import require_auth
from pegaprox.vlab import store

bp = Blueprint('vlab_maint', __name__)

_bad = core._bad
_user = core._user

KINDS = ('update', 'scan')
SCAN_TYPES = ('quick', 'full')
REPEATS = ('once', 'daily', 'weekly')
BUSY = ('skip', 'defer')
RESTARTS = ('never', 'idle', 'now')
MAX_TOTAL = 50
MAX_PER_NODE = 20
MAX_VMS = 500

TICK_EVERY = 30
ITEM_MAX = 8 * 3600          # a script running longer than this is stopped (TIMEOUT)
LOST_AFTER = 4               # exec-status rounds without an answer before the result file is read
RESTART_WATCH = 24 * 3600    # restart 'idle': looked for a free moment this long after the VM finished
RESTART_DELAY_NOW = 60       # seconds of warning before 'now' restarts a desktop
RESULT_DIR = r'C:\ProgramData\MOAVI\Maint'
MARK = 'MOAVI_RESULT='

_SCHEMA = (
    '''CREATE TABLE IF NOT EXISTS vlab_maint_jobs (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        kind TEXT NOT NULL,
        scan_type TEXT NOT NULL DEFAULT 'quick',
        target_type TEXT NOT NULL DEFAULT 'pools',
        targets TEXT NOT NULL DEFAULT '[]',
        start_time TEXT NOT NULL DEFAULT '02:00',
        end_time TEXT NOT NULL DEFAULT '06:00',
        repeat TEXT NOT NULL DEFAULT 'once',
        days TEXT NOT NULL DEFAULT '[]',
        run_date TEXT NOT NULL DEFAULT '',
        max_total INTEGER NOT NULL DEFAULT 2,
        max_per_node INTEGER NOT NULL DEFAULT 1,
        busy TEXT NOT NULL DEFAULT 'defer',
        restart TEXT NOT NULL DEFAULT 'idle',
        enabled INTEGER NOT NULL DEFAULT 1,
        last_key TEXT NOT NULL DEFAULT '',
        created_by TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL DEFAULT '',
        updated_at TEXT NOT NULL DEFAULT ''
    )''',
    '''CREATE TABLE IF NOT EXISTS vlab_maint_runs (
        id TEXT PRIMARY KEY,
        job_id TEXT NOT NULL,
        job_name TEXT NOT NULL DEFAULT '',
        kind TEXT NOT NULL DEFAULT '',
        scan_type TEXT NOT NULL DEFAULT '',
        trigger TEXT NOT NULL DEFAULT 'schedule',
        started_by TEXT NOT NULL DEFAULT '',
        started_at TEXT NOT NULL,
        window_end REAL NOT NULL DEFAULT 0,
        ended_at TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'running',
        stop INTEGER NOT NULL DEFAULT 0,
        settings TEXT NOT NULL DEFAULT '{}'
    )''',
    '''CREATE TABLE IF NOT EXISTS vlab_maint_items (
        id TEXT PRIMARY KEY,
        run_id TEXT NOT NULL,
        seq INTEGER NOT NULL DEFAULT 0,
        cluster_id TEXT NOT NULL,
        vmid INTEGER NOT NULL,
        node TEXT NOT NULL DEFAULT '',
        desktop_id TEXT NOT NULL DEFAULT '',
        name TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'queued',
        code TEXT NOT NULL DEFAULT '',
        detail TEXT NOT NULL DEFAULT '',
        pid INTEGER NOT NULL DEFAULT 0,
        misses INTEGER NOT NULL DEFAULT 0,
        deferrals INTEGER NOT NULL DEFAULT 0,
        started_at REAL NOT NULL DEFAULT 0,
        ended_at REAL NOT NULL DEFAULT 0,
        reboot_required INTEGER NOT NULL DEFAULT 0,
        rebooted INTEGER NOT NULL DEFAULT 0,
        result TEXT NOT NULL DEFAULT '{}'
    )''',
    'CREATE INDEX IF NOT EXISTS vlab_maint_items_run ON vlab_maint_items (run_id, seq)',
)

_schema_lock = threading.Lock()
_tick_lock = threading.Lock()


def db():
    d = store.db()
    if not getattr(d, '_vlab_maint', False):
        with _schema_lock:
            if not getattr(d, '_vlab_maint', False):
                for stmt in _SCHEMA:
                    d.execute(stmt)
                cols = {r['name'] for r in d.query('PRAGMA table_info(vlab_maint_items)')}
                if 'busy_since' not in cols:    # when a VM in use was first put off
                    d.execute('ALTER TABLE vlab_maint_items ADD COLUMN busy_since REAL NOT NULL DEFAULT 0')
                if 'retry_at' not in cols:      # a VM sent back to the queue starts again no sooner than this
                    d.execute('ALTER TABLE vlab_maint_items ADD COLUMN retry_at REAL NOT NULL DEFAULT 0')
                d._vlab_maint = True
    return d


# --- the scripts ---------------------------------------------------------------------------------

_PS_HEAD = r'''$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$r = [ordered]@{ ok = $false; reboot = $false }
function Out-Result {
  $j = $r | ConvertTo-Json -Compress -Depth 4
  try { New-Item -ItemType Directory -Force -Path '__DIR__' | Out-Null
        [IO.File]::WriteAllText('__DIR__\__ITEM__.json', $j, [Text.Encoding]::UTF8) } catch {}
  Write-Output ('__MARK__' + [Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($j)))
}
function Test-RebootPending {
  (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired') -or
  (Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Component Based Servicing\RebootPending')
}
'''

UPDATE_PS = _PS_HEAD + r'''try {
  $s = New-Object -ComObject Microsoft.Update.Session
  $s.ClientApplicationID = 'MOAVI Desk'
  $q = $s.CreateUpdateSearcher().Search("IsInstalled=0 and IsHidden=0 and Type='Software'")
  $c = New-Object -ComObject Microsoft.Update.UpdateColl
  foreach ($u in $q.Updates) { if (-not $u.EulaAccepted) { $u.AcceptEula() }; [void]$c.Add($u) }
  $r.found = $c.Count
  $r.titles = @($q.Updates | Select-Object -First 15 | ForEach-Object { $_.Title })
  $r.installed = 0; $r.failed = 0
  if ($c.Count -gt 0) {
    $d = $s.CreateUpdateDownloader(); $d.Updates = $c; [void]$d.Download()
    $i = $s.CreateUpdateInstaller(); $i.Updates = $c; $res = $i.Install()
    $r.result_code = [int]$res.ResultCode
    for ($k = 0; $k -lt $c.Count; $k++) {
      $rc = $res.GetUpdateResult($k).ResultCode
      if ($rc -eq 2 -or $rc -eq 3) { $r.installed++ } elseif ($rc -ge 4) { $r.failed++ }
    }
    if ($res.RebootRequired) { $r.reboot = $true }
  }
  $r.method = 'com'
  $r.ok = ($r.failed -eq 0)
  if (-not $r.ok) { $r.error = "$($r.failed) update(s) failed to install" }
} catch {
  $r.error = $_.Exception.Message
  $r.hresult = '0x{0:X8}' -f $_.Exception.HResult
  try {
    $uso = Join-Path $env:SystemRoot 'System32\UsoClient.exe'
    if (Test-Path $uso) {
      foreach ($a in 'StartScan', 'StartDownload', 'StartInstall') { & $uso $a; Start-Sleep -Seconds 5 }
      $r.method = 'usoclient'; $r.ok = $true
      $r.note = 'Windows Update API refused; UsoClient asked to scan, download and install'
    }
  } catch {}
}
if (Test-RebootPending) { $r.reboot = $true }
Out-Result
'''

SCAN_PS = _PS_HEAD + r'''try {
  $t0 = Get-Date
  Start-MpScan -ScanType __SCAN__
  $st = Get-MpComputerStatus
  $found = @(Get-MpThreatDetection -ErrorAction SilentlyContinue | Where-Object { $_.InitialDetectionTime -ge $t0 })
  $r.threats = $found.Count
  $names = @()
  foreach ($t in $found) {
    $n = (Get-MpThreat -ThreatID $t.ThreatID -ErrorAction SilentlyContinue).ThreatName
    if ($n) { $names += $n }
  }
  $r.threat_names = @($names | Select-Object -Unique -First 10)
  $r.signature = $st.AntivirusSignatureVersion
  if ($st.ComputerState -band 2) { $r.reboot = $true }
  $r.ok = $true
} catch {
  $r.error = $_.Exception.Message
  $r.hresult = '0x{0:X8}' -f $_.Exception.HResult
  if ($r.error -match 'in progress|already|진행 중') { $r.scan_busy = $true }
}
Out-Result
'''


def script_for(kind, scan_type, item_id):
    if kind == 'update':
        text = UPDATE_PS
    else:
        text = SCAN_PS.replace('__SCAN__', 'FullScan' if scan_type == 'full' else 'QuickScan')
    text = text.replace('__DIR__', RESULT_DIR).replace('__ITEM__', item_id).replace('__MARK__', MARK)
    enc = base64.b64encode(text.encode('utf-16-le')).decode()
    return ['powershell.exe', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-EncodedCommand', enc]


def parse_result(out):
    """The script's answer from its output: a dict, or None when there is none."""
    for line in reversed(str(out or '').splitlines()):
        line = line.strip()
        if line.startswith(MARK):
            try:
                return json.loads(base64.b64decode(line[len(MARK):]).decode('utf-8-sig'))
            except Exception:
                return None
        if line.startswith('{'):                          # the result file read back
            try:
                return json.loads(line)
            except Exception:
                return None
    return None


# --- the guest agent -------------------------------------------------------------------------------

def _agent_start(mgr, node, vmid, command):
    """Start a command and leave it running: (pid, error)."""
    from pegaprox.api.vlab_next import _agent
    try:
        resp = mgr._api_post(_agent(mgr, node, vmid, 'exec'), data={'command': command})
    except Exception as e:
        return None, str(e)[:300]
    if getattr(resp, 'status_code', 0) != 200:
        return None, (getattr(resp, 'text', '') or 'guest agent refused')[:300]
    try:
        pid = (resp.json().get('data') or {}).get('pid')
    except Exception:
        pid = None
    return (int(pid), '') if pid else (None, 'guest agent returned no pid')


def _agent_status(mgr, node, vmid, pid):
    """exec-status of a pid: the agent's dict, or None when it gives no answer (pid gone, agent down)."""
    from pegaprox.api.vlab_next import _agent
    try:
        st = mgr._api_get(_agent(mgr, node, vmid, 'exec-status'), params={'pid': pid})
    except Exception:
        return None
    if getattr(st, 'status_code', 0) != 200:
        return None
    try:
        return st.json().get('data') or {}
    except Exception:
        return None


# --- the store ----------------------------------------------------------------------------------

def _job_row(r):
    if not r:
        return None
    j = dict(r)
    for k in ('targets', 'days'):
        try:
            j[k] = json.loads(j[k] or '[]')
        except Exception:
            j[k] = []
    j['enabled'] = bool(j['enabled'])
    return j


def list_jobs():
    return [_job_row(r) for r in db().query('SELECT * FROM vlab_maint_jobs ORDER BY created_at')]


def get_job(job_id):
    return _job_row(db().query_one('SELECT * FROM vlab_maint_jobs WHERE id = ?', (job_id,)))


def _run_row(r):
    if not r:
        return None
    x = dict(r)
    try:
        x['settings'] = json.loads(x['settings'] or '{}')
    except Exception:
        x['settings'] = {}
    x['stop'] = bool(x['stop'])
    return x


def get_run(run_id):
    return _run_row(db().query_one('SELECT * FROM vlab_maint_runs WHERE id = ?', (run_id,)))


def _active_runs():
    return [_run_row(r) for r in db().query("SELECT * FROM vlab_maint_runs WHERE state = 'running' ORDER BY started_at")]


def _items(run_id):
    out = []
    for r in db().query('SELECT * FROM vlab_maint_items WHERE run_id = ? ORDER BY seq', (run_id,)):
        x = dict(r)
        try:
            x['result'] = json.loads(x['result'] or '{}')
        except Exception:
            x['result'] = {}
        out.append(x)
    return out


def _set_item(item_id, **f):
    if 'result' in f and not isinstance(f['result'], str):
        f['result'] = json.dumps(f['result'], ensure_ascii=False)[:8000]
    cols = ', '.join(f'{k} = ?' for k in f)
    db().execute(f'UPDATE vlab_maint_items SET {cols} WHERE id = ?', tuple(f.values()) + (item_id,))


def _counts(run_id):
    c = {'queued': 0, 'running': 0, 'done': 0, 'failed': 0, 'skipped': 0, 'reboot': 0}
    for r in db().query('SELECT state, COUNT(*) AS n, SUM(reboot_required) AS rb FROM vlab_maint_items '
                        'WHERE run_id = ? GROUP BY state', (run_id,)):
        c[r['state']] = int(r['n'])
        c['reboot'] += int(r['rb'] or 0)
    return c


# --- the schedule -------------------------------------------------------------------------------

def _hm(text):
    h, m = str(text).split(':')
    h, m = int(h), int(m)
    if not (0 <= h < 24 and 0 <= m < 60):
        raise ValueError(text)
    return h, m


def _window(job, day):
    """(start, end) of the job's window that starts on `day` (a date); end may be the next day."""
    sh, sm = _hm(job['start_time'])
    eh, em = _hm(job['end_time'])
    start = datetime(day.year, day.month, day.day, sh, sm)
    end = datetime(day.year, day.month, day.day, eh, em)
    if end <= start:
        end += timedelta(days=1)
    return start, end


def _runs_on(job, day):
    if job['repeat'] == 'daily':
        return True
    if job['repeat'] == 'weekly':
        return day.weekday() in (job.get('days') or [])
    return job.get('run_date') == day.isoformat()


def occurrence(job, now=None):
    """(key, start, end) of the window `now` is in, else None."""
    now = now or datetime.now()
    for back in (1, 0):
        day = (now - timedelta(days=back)).date()
        if not _runs_on(job, day):
            continue
        start, end = _window(job, day)
        if start <= now < end:
            return start.strftime('%Y-%m-%d %H:%M'), start, end
    return None


def next_start(job, now=None):
    """When the job's next window opens (an ISO local time), '' when never again."""
    if not job.get('enabled'):
        return ''
    now = now or datetime.now()
    if job['repeat'] == 'once':          # its day may be weeks ahead
        try:
            start, _end = _window(job, datetime.strptime(job.get('run_date') or '', '%Y-%m-%d').date())
        except ValueError:
            return ''
        return start.isoformat(timespec='minutes') if start > now else ''
    for ahead in range(0, 8):
        day = (now + timedelta(days=ahead)).date()
        if not _runs_on(job, day):
            continue
        start, _end = _window(job, day)
        if start > now:
            return start.isoformat(timespec='minutes')
    return ''


# --- the targets --------------------------------------------------------------------------------

def _targets(job):
    """[(cluster_id, vmid, desktop_id, name, node)] in the job's order, each VM once."""
    out, seen = [], set()

    def add(cid, vmid, did, name, node):
        key = (cid, int(vmid))
        if key not in seen:
            seen.add(key)
            out.append((cid, int(vmid), did or '', name or f'VM {vmid}', node or ''))

    if job['target_type'] == 'pools':
        for pid in job['targets']:
            desks = sorted(store.list_desktops(pid), key=lambda d: (d.get('name') or '', int(d['vmid'])))
            for d in desks:
                if d.get('vm_type', 'qemu') == 'qemu':
                    add(d['cluster_id'], d['vmid'], d['id'], d['name'], d.get('node'))
    else:
        live_of = {}
        for t in job['targets']:
            cid, vmid = t.get('cluster_id'), int(t.get('vmid'))
            if cid not in live_of:
                live_of[cid] = core._vm_states(cid)
            vm = live_of[cid].get(vmid) or {}
            desk = store.desktop_for_vm(cid, vmid)
            add(cid, vmid, desk['id'] if desk else '', vm.get('name') or (desk or {}).get('name') or t.get('name'),
                vm.get('node') or (desk or {}).get('node'))
    return out[:MAX_VMS]


SETTINGS_KEYS = ('max_total', 'max_per_node', 'busy', 'restart', 'kind', 'scan_type')


def create_run(job, trigger='schedule', who='system', window_end=None, key=None):
    rid = store.new_id('mrun')
    settings = {k: job[k] for k in SETTINGS_KEYS}
    end = window_end or (occurrence(job) or (None, None, datetime.now() + timedelta(hours=4)))[2]
    d = db()
    d.execute('INSERT INTO vlab_maint_runs (id, job_id, job_name, kind, scan_type, trigger, started_by, started_at, '
              'window_end, state, settings) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
              (rid, job['id'], job['name'], job['kind'], job['scan_type'], trigger, who, store.now(),
               end.timestamp(), 'running', json.dumps(settings)))
    for seq, (cid, vmid, did, name, node) in enumerate(_targets(job)):
        d.execute('INSERT INTO vlab_maint_items (id, run_id, seq, cluster_id, vmid, node, desktop_id, name) '
                  'VALUES (?, ?, ?, ?, ?, ?, ?, ?)', (store.new_id('mitem'), rid, seq, cid, vmid, node, did, name))
    if key:
        d.execute('UPDATE vlab_maint_jobs SET last_key = ? WHERE id = ?', (key, job['id']))
    return rid


# --- one round ----------------------------------------------------------------------------------

PORTAL_SESSION_TRUST = 4 * 3600   # without a guest agent answer, a portal session this young counts as in use
WHO_UNKNOWN = 'unknown (the guest agent does not say who is signed in)'


# The Windows sessions that are Active (someone at the screen or on a live RDP connection), by name;
# a disconnected session (state 4) or the sign-in screen is not. WTS API: no locale in the answer.
ACTIVE_PS = r"""$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System; using System.Runtime.InteropServices; using System.Text;
public static class MoaviWts {
  [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode)] static extern bool WTSEnumerateSessionsW(IntPtr h, int r, int v, out IntPtr p, out int c);
  [DllImport("wtsapi32.dll", CharSet = CharSet.Unicode)] static extern bool WTSQuerySessionInformationW(IntPtr h, int s, int cls, out IntPtr b, out int n);
  [DllImport("wtsapi32.dll")] static extern void WTSFreeMemory(IntPtr p);
  [StructLayout(LayoutKind.Sequential)] struct SI { public int Id; public IntPtr Name; public int State; }
  public static string Active() {
    IntPtr p; int c; var o = new StringBuilder();
    if (!WTSEnumerateSessionsW(IntPtr.Zero, 0, 1, out p, out c)) return "?";
    int sz = Marshal.SizeOf(typeof(SI));
    for (int i = 0; i < c; i++) {
      var s = (SI)Marshal.PtrToStructure(new IntPtr(p.ToInt64() + i * sz), typeof(SI));
      if (s.State != 0) continue;
      IntPtr b; int n;
      if (WTSQuerySessionInformationW(IntPtr.Zero, s.Id, 5, out b, out n)) {
        var u = Marshal.PtrToStringUni(b); WTSFreeMemory(b);
        if (!String.IsNullOrEmpty(u)) o.Append(u).Append(';');
      }
    }
    WTSFreeMemory(p); return o.ToString();
  }
}
'@
'active=' + [MoaviWts]::Active()
"""


def _active_users(item, node):
    """Names with an Active Windows session, [] when none, None when it cannot be told."""
    from pegaprox.api.vlab_next import _agent_run
    mgr = cluster_managers.get(item['cluster_id'])
    if not mgr:
        return None
    enc = base64.b64encode(ACTIVE_PS.encode('utf-16-le')).decode()
    try:
        rc, out, _err, _e = _agent_run(mgr, node, int(item['vmid']), ['powershell.exe', '-NoProfile', '-NonInteractive',
                                       '-ExecutionPolicy', 'Bypass', '-EncodedCommand', enc], wait=30)
    except Exception:
        return None
    for line in str(out or '').splitlines():
        if line.startswith('active=') and rc == 0:
            v = line[len('active='):].strip()
            return None if v == '?' else sorted({x for x in v.split(';') if x})
    return None


def _busy(item, node=None):
    """Who is using the desktop: '' when nobody.

    With `node` (before a VM starts): someone in an Active Windows session - at the screen or on a
    live RDP connection. A disconnected session (the client closed, the sign-in left behind) is not
    use: a scan or an update install runs beside it. Without it (before a restart): anyone signed in,
    disconnected too, as a restart would end their open work. The guest agent decides; a portal
    session row alone does not (an .rdp connect whose client never reports its end leaves it open
    for good). Only when the agent cannot tell does a portal session under 4 hours old count."""
    live = core._vm_states(item['cluster_id']).get(int(item['vmid']))
    desk = store.get_desktop(item['desktop_id']) if item['desktop_id'] else store.desktop_for_vm(item['cluster_id'], item['vmid'])
    probe = dict(desk) if desk else {'cluster_id': item['cluster_id'], 'vmid': item['vmid'], 'node': item['node'], 'vm_type': 'qemu'}
    users = core._signed_in(probe, live)
    if users is not None:
        if not users:
            return ''
        if node is None:
            return ', '.join(sorted({str(u['user']) for u in users}))[:100]
        active = _active_users(item, node)
        if active is not None:
            return ', '.join(active)[:100]
        return ', '.join(sorted({str(u['user']) for u in users}))[:100]
    if node is None and live and live.get('status') == 'running':
        # before a restart, not knowing is not 'nobody': an .rdp user of hours ago has no recent portal row
        return WHO_UNKNOWN
    if not desk:
        return ''
    from pegaprox.api.vlab_next import _age
    for sess in store.open_sessions():
        if sess.get('desktop_id') == desk['id'] and _age(sess.get('started_at')) < PORTAL_SESSION_TRUST:
            return sess.get('username') or 'portal session'
    return ''


def _check_vm(item):
    """(mgr, node, None) when the VM can run the script now, else (None, None, code)."""
    from pegaprox.api.vlab_next import _guest_os
    mgr = cluster_managers.get(item['cluster_id'])
    if not mgr or not getattr(mgr, 'is_connected', False):
        return None, None, 'NO_CLUSTER'
    live = core._vm_states(item['cluster_id']).get(int(item['vmid']))
    if not live:
        return None, None, 'NO_VM'
    if live.get('status') != 'running':
        return None, None, 'NOT_RUNNING'
    node = live.get('node') or item['node']
    osk = _guest_os(mgr, node, int(item['vmid']))
    if osk is None:
        return None, None, 'NO_AGENT'
    if osk != 'windows':
        return None, None, 'NOT_WINDOWS'
    return mgr, node, None


WAIT_FOR = ('NO_CLUSTER', 'NO_AGENT')     # passing states: the VM stays queued while the window is open
WHY = {'NO_CLUSTER': 'cluster not connected', 'NO_VM': 'VM not found', 'NOT_RUNNING': 'VM is not running',
       'NO_AGENT': 'guest agent does not answer', 'NOT_WINDOWS': 'not a Windows VM'}


def _start_item(run, item, mgr, node, note=''):
    pid, err = _agent_start(mgr, node, int(item['vmid']), script_for(run['kind'], run['scan_type'], item['id']))
    if not pid:
        from pegaprox.api.vlab_next import agent_exec_disabled
        _set_item(item['id'], state='failed', code='AGENT_EXEC_DISABLED' if agent_exec_disabled(err) else 'START_FAILED',
                  detail=err[:300], ended_at=time.time(), node=node)
        return False
    _set_item(item['id'], state='running', code='', detail=note, pid=pid, node=node, started_at=time.time(), misses=0)
    return True


SCAN_RETRY = 300      # a VM whose Defender was already scanning is tried again this much later


def _finish(run, item, res, code=None, detail=None, now_ts=None):
    res = res or {}
    if run['kind'] == 'scan' and res.get('scan_busy'):     # Defender scans already (its own or a schedule)
        _set_item(item['id'], state='queued', code='SCAN_BUSY', pid=0, started_at=0, retry_at=(now_ts or time.time()) + SCAN_RETRY,
                  detail=str(res.get('error') or 'a scan is already in progress')[:300])
        return
    ok = bool(res.get('ok'))
    if code is None:
        code = 'OK' if ok else 'FAILED'
    if detail is None:
        if run['kind'] == 'update':
            detail = (f"{res.get('installed', 0)}/{res.get('found', 0)} installed" if ok and res.get('method') != 'usoclient'
                      else (res.get('note') or res.get('error') or ''))
        else:
            detail = (f"threats {res.get('threats', 0)}" if ok else (res.get('error') or ''))
    _set_item(item['id'], state='done' if ok else 'failed', code=code, detail=str(detail)[:300], ended_at=time.time(),
              reboot_required=1 if res.get('reboot') else 0, result=res)
    if run['kind'] == 'scan' and res.get('threats'):
        log_audit('system', 'vlab.maint.threat', f"Defender found {res['threats']} threat(s) on '{item['name']}' "
                  f"(qemu/{item['vmid']}): {', '.join(res.get('threat_names') or [])[:200]}", '')


def _read_result_file(mgr, node, item):
    from pegaprox.api.vlab_next import _agent_run
    path = f"{RESULT_DIR}\\{item['id']}.json"
    rc, out, _err, _e = _agent_run(mgr, node, int(item['vmid']), [
        'powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
        f"if (Test-Path '{path}') {{ Get-Content -Raw -Encoding UTF8 '{path}' }}"], wait=15)
    return parse_result(out) if rc == 0 else None


def _poll_item(run, item, now_ts=None):
    """One look at a running VM: finished (recorded), still running, or lost."""
    mgr = cluster_managers.get(item['cluster_id'])
    node = item['node']
    st = _agent_status(mgr, node, int(item['vmid']), item['pid']) if mgr else None
    if st is None:
        misses = int(item['misses']) + 1
        if misses < LOST_AFTER:
            _set_item(item['id'], misses=misses)
            return
        res = _read_result_file(mgr, node, item) if mgr else None
        if res is not None:
            _finish(run, item, res, now_ts=now_ts)
        else:
            _set_item(item['id'], state='failed', code='LOST', ended_at=time.time(),
                      detail='the guest agent lost the script (VM restarted or agent stopped)')
        return
    if st.get('exited'):
        res = parse_result(st.get('out-data'))
        if res is None:
            err = (st.get('err-data') or st.get('out-data') or '')[:300]
            _set_item(item['id'], state='failed', code='NO_RESULT', ended_at=time.time(),
                      detail=f"exit {st.get('exitcode')}: {err}")
            return
        _finish(run, item, res, now_ts=now_ts)
        return
    if item['misses']:
        _set_item(item['id'], misses=0)


CANCEL_SCAN_PS = (
    r'$m = Get-ChildItem "$env:ProgramData\Microsoft\Windows Defender\Platform\*\MpCmdRun.exe" -ErrorAction SilentlyContinue'
    r' | Sort-Object FullName | Select-Object -Last 1; '
    r'if (-not $m) { $m = Get-Item "$env:ProgramFiles\Windows Defender\MpCmdRun.exe" -ErrorAction SilentlyContinue }; '
    r'if ($m) { & $m.FullName -Cancel | Out-Null }')


def _stop_item(item, why, code='TIMEOUT', kind='scan'):
    """Stop a running script (the guest pid is the Windows process id). Defender runs the scan
    itself: ending the script leaves it scanning (and the next Start-MpScan refused as 'in
    progress'), so a scan is cancelled with MpCmdRun -Cancel too."""
    from pegaprox.api.vlab_next import _agent_run
    mgr = cluster_managers.get(item['cluster_id'])
    if mgr:
        stop = f"Stop-Process -Id {int(item['pid'])} -Force -ErrorAction SilentlyContinue"
        if kind == 'scan':
            stop += '; ' + CANCEL_SCAN_PS
        _agent_run(mgr, item['node'], int(item['vmid']), [
            'powershell.exe', '-NoProfile', '-NonInteractive', '-Command', stop], wait=20)
    _set_item(item['id'], state='skipped' if code == 'STOPPED' else 'failed', code=code, ended_at=time.time(), detail=why)


def _restart_vm(item, delay):
    from pegaprox.api.vlab_next import _agent_run
    mgr = cluster_managers.get(item['cluster_id'])
    if not mgr:
        return False
    rc, _o, _e, err = _agent_run(mgr, item['node'], int(item['vmid']), [
        'shutdown.exe', '/r', '/t', str(int(delay)), '/c', 'MOAVI Desk: restart after maintenance'], wait=10)
    if rc == 0:
        _set_item(item['id'], rebooted=1, code='OK')
        log_audit('system', 'vlab.maint.restart', f"'{item['name']}' (qemu/{item['vmid']}) restarted after maintenance", '')
        return True
    return False


def _running_on_nodes():
    """{(cluster_id, node): running VMs} across every run."""
    out = {}
    for r in db().query("SELECT i.cluster_id, i.node, COUNT(*) AS n FROM vlab_maint_items i JOIN vlab_maint_runs r "
                        "ON r.id = i.run_id WHERE i.state = 'running' AND r.state = 'running' GROUP BY i.cluster_id, i.node"):
        out[(r['cluster_id'], r['node'])] = int(r['n'])
    return out


def _restart_due(now_ts):
    """Done VMs that want a restart: [(item, delay)] - 'now' at once, 'idle' once nobody is on it."""
    out = []
    rows = db().query("SELECT i.*, r.settings AS rs FROM vlab_maint_items i JOIN vlab_maint_runs r ON r.id = i.run_id "
                      "WHERE i.state = 'done' AND i.reboot_required = 1 AND i.rebooted = 0 AND i.ended_at > ?",
                      (now_ts - RESTART_WATCH,))
    for r in rows:
        item = dict(r)
        pol = (json.loads(item.pop('rs') or '{}')).get('restart', 'never')
        if pol == 'now':
            out.append((item, RESTART_DELAY_NOW))
        elif pol == 'idle':
            who = _busy(item)
            if not who:
                out.append((item, 15))
            elif item['code'] != 'RESTART_WAIT':     # a disconnected user's open work: restart needed, waiting
                _set_item(item['id'], code='RESTART_WAIT')
    return out


def maint_tick(now=None):
    """One round (the thread below, and tests): new runs for the windows that opened, then per run
    the running VMs looked at, the window's end, and the free places filled in order."""
    from pegaprox.core import ha
    with _tick_lock:
        now = now or datetime.now()
        now_ts = now.timestamp()
        done = {'started': 0, 'finished': 0, 'waiting': 0, 'skipped': 0, 'restarted': 0}
        running_ids = {r['job_id'] for r in _active_runs()}
        for job in list_jobs():
            if not job['enabled'] or job['id'] in running_ids:
                continue
            occ = occurrence(job, now)
            if occ and occ[0] != job['last_key']:
                create_run(job, 'schedule', 'system', occ[2], occ[0])
                if job['repeat'] == 'once':
                    db().execute('UPDATE vlab_maint_jobs SET enabled = 0 WHERE id = ?', (job['id'],))
        for run in _active_runs():
            s = run['settings']
            items = _items(run['id'])
            for item in items:
                if item['state'] != 'running':
                    continue
                if not ha.confirm_step(f"maintenance poll on qemu/{item['vmid']}"):
                    return done
                _poll_item(run, item, now_ts)
            items = _items(run['id'])
            over = now_ts >= run['window_end']
            for item in items:
                if item['state'] != 'running':
                    continue
                too_long = now_ts - float(item['started_at'] or now_ts) > ITEM_MAX
                halt = run['kind'] == 'scan' and (over or run['stop'])   # an update install is left to finish
                if halt or too_long:
                    if not ha.confirm_step(f"maintenance stop on qemu/{item['vmid']}"):
                        return done
                    if run['stop'] and not over and not too_long:
                        _stop_item(item, 'stopped by an admin', 'STOPPED', run['kind'])
                    else:
                        _stop_item(item, 'stopped at the end of the window' if over else 'ran too long', 'TIMEOUT', run['kind'])
            if over or run['stop']:
                code = 'WINDOW_END' if over else 'STOPPED'
                for item in items:
                    if item['state'] != 'queued':
                        continue
                    if over and item['code'] == 'BUSY':     # in use until the end: skipped as in use
                        _set_item(item['id'], state='skipped', code='BUSY', ended_at=now_ts,
                                  detail=item['detail'].replace(' - put off', '') + ' until the end of the window')
                    elif over and item['code'] in WAIT_FOR + ('SCAN_BUSY',):
                        _set_item(item['id'], state='skipped', code=item['code'], ended_at=now_ts, detail=item['detail'])
                    else:
                        _set_item(item['id'], state='skipped', code=code, ended_at=now_ts,
                                  detail=item['detail'] or ('the window ended' if over else 'stopped by an admin'))
            items = _items(run['id'])
            per_node = _running_on_nodes()            # after the looks above: a VM that finished frees its place
            running = [i for i in items if i['state'] == 'running']
            for item in items:
                if over or run['stop'] or len(running) >= int(s.get('max_total') or 1):
                    break
                if item['state'] != 'queued' or float(item.get('retry_at') or 0) > now_ts:
                    continue
                mgr, node, why = _check_vm(item)
                if why in WAIT_FOR:          # the engine just started, an agent still starting: again next round
                    _set_item(item['id'], code=why, detail=WHY[why])
                    done['waiting'] += 1
                    continue
                if why:
                    _set_item(item['id'], state='skipped', code=why, detail=WHY[why], ended_at=now_ts)
                    done['skipped'] += 1
                    continue
                if per_node.get((item['cluster_id'], node), 0) >= int(s.get('max_per_node') or 1):
                    done['waiting'] += 1
                    continue
                who = _busy(item, node)
                if who:
                    if s.get('busy') == 'skip':
                        _set_item(item['id'], state='skipped', code='BUSY', detail=f'signed in: {who}', ended_at=now_ts)
                        done['skipped'] += 1
                    else:
                        _set_item(item['id'], code='BUSY', detail=f'signed in: {who} - put off',
                                  deferrals=int(item['deferrals']) + 1, busy_since=item['busy_since'] or now_ts)
                        done['waiting'] += 1
                    continue
                left = _busy(item)                       # signed in but not active: a disconnected session
                note = f'disconnected: {left}' if left and left != WHO_UNKNOWN else ''
                if not ha.confirm_step(f"maintenance {run['kind']} on qemu/{item['vmid']}"):
                    return done
                if _start_item(run, item, mgr, node, note):
                    running.append(item)
                    per_node[(item['cluster_id'], node)] = per_node.get((item['cluster_id'], node), 0) + 1
                    done['started'] += 1
            c = _counts(run['id'])
            if not c['queued'] and not c['running']:
                db().execute("UPDATE vlab_maint_runs SET state = 'done', ended_at = ? WHERE id = ?", (store.now(), run['id']))
                done['finished'] += 1
                log_audit('system', 'vlab.maint.run', f"maintenance '{run['job_name']}' ({run['kind']}) finished: "
                          f"{c['done']} done, {c['failed']} failed, {c['skipped']} skipped, {c['reboot']} need a restart", '')
        for item, delay in _restart_due(now_ts):
            if not ha.confirm_step(f"maintenance restart of qemu/{item['vmid']}"):
                return done
            if _restart_vm(item, delay):
                done['restarted'] += 1
        return done


def _loop():
    while True:
        try:
            from pegaprox.core import ha
            if ha.is_active():
                maint_tick()
        except Exception as e:
            logging.error(f'[VLAB] maintenance: {e}')
        time.sleep(TICK_EVERY)


_thread = None


def start_maint_thread():
    global _thread
    if _thread is None or not _thread.is_alive():
        _thread = threading.Thread(target=_loop, daemon=True, name='vlab-maint')
        _thread.start()


# --- the API ------------------------------------------------------------------------------------

def _validate(body, old=None):
    """A job's fields from a request body (on top of `old` for a change): (fields, error)."""
    j = dict(old or {})
    j.update({k: v for k, v in (body or {}).items() if v is not None})
    name = str(j.get('name') or '').strip()
    if not name or len(name) > 100:
        return None, 'name is required (up to 100 characters)'
    if j.get('kind') not in KINDS:
        return None, f'kind: one of {KINDS}'
    j.setdefault('scan_type', 'quick')
    if j['scan_type'] not in SCAN_TYPES:
        return None, f'scan_type: one of {SCAN_TYPES}'
    if j.get('target_type') not in ('pools', 'vms'):
        return None, 'target_type: pools or vms'
    t = j.get('targets')
    if not isinstance(t, list) or not t:
        return None, 'targets: at least one pool or VM'
    if j['target_type'] == 'pools':
        if not all(isinstance(x, str) and store.get_pool(x) for x in t):
            return None, 'targets: unknown pool'
    else:
        clean = []
        for x in t:
            try:
                clean.append({'cluster_id': str(x['cluster_id']), 'vmid': int(x['vmid'])})
            except Exception:
                return None, 'targets: [{cluster_id, vmid}]'
        t = clean
    if len(t) > MAX_VMS:
        return None, f'targets: up to {MAX_VMS}'
    try:
        _hm(j.get('start_time')), _hm(j.get('end_time'))
    except Exception:
        return None, 'start_time / end_time: HH:MM'
    if j.get('start_time') == j.get('end_time'):
        return None, 'end_time must differ from start_time'
    if j.get('repeat') not in REPEATS:
        return None, f'repeat: one of {REPEATS}'
    days = j.get('days') or []
    if j['repeat'] == 'weekly':
        if not isinstance(days, list) or not days or not all(isinstance(d, int) and 0 <= d <= 6 for d in days):
            return None, 'days: weekdays 0 (Mon) .. 6 (Sun)'
    run_date = str(j.get('run_date') or '')
    if j['repeat'] == 'once':
        try:
            datetime.strptime(run_date, '%Y-%m-%d')
        except ValueError:
            return None, 'run_date: YYYY-MM-DD'
    try:
        mt, mn = int(j.get('max_total', 2)), int(j.get('max_per_node', 1))
    except (TypeError, ValueError):
        return None, 'max_total / max_per_node: numbers'
    if not (1 <= mt <= MAX_TOTAL) or not (1 <= mn <= MAX_PER_NODE):
        return None, f'max_total 1..{MAX_TOTAL}, max_per_node 1..{MAX_PER_NODE}'
    if j.get('busy', 'defer') not in BUSY:
        return None, f'busy: one of {BUSY}'
    if j.get('restart', 'idle') not in RESTARTS:
        return None, f'restart: one of {RESTARTS}'
    return {'name': name, 'kind': j['kind'], 'scan_type': j['scan_type'], 'target_type': j['target_type'],
            'targets': json.dumps(t), 'start_time': j['start_time'], 'end_time': j['end_time'], 'repeat': j['repeat'],
            'days': json.dumps(sorted(set(days)) if j['repeat'] == 'weekly' else []),
            'run_date': run_date if j['repeat'] == 'once' else '', 'max_total': mt, 'max_per_node': mn,
            'busy': j.get('busy', 'defer'), 'restart': j.get('restart', 'idle'),
            'enabled': 1 if j.get('enabled', True) else 0}, None


def _zone_text():
    """The server's zone as people read it, 'KST +09:00'. A container without time zone data
    runs in UTC whatever TZ says - this is where an admin sees it."""
    t = datetime.now().astimezone()
    off = t.strftime('%z')
    return f"{t.tzname() or ''} {off[:3]}:{off[3:]}".strip()


def _job_view(j):
    v = dict(j)
    # job times are the server's wall clock; with the offset a browser shows the same instant
    v['next_at'] = store.with_offset(next_start(j), 'minutes')
    return v


def _run_view(r):
    v = {k: r[k] for k in ('id', 'job_id', 'job_name', 'kind', 'scan_type', 'trigger', 'started_by', 'started_at',
                           'ended_at', 'state', 'stop', 'settings')}
    v['window_end'] = store.with_offset(r['window_end'], 'minutes')
    v['counts'] = _counts(r['id'])
    return v


def _item_view(i):
    v = {k: i[k] for k in ('id', 'seq', 'cluster_id', 'vmid', 'node', 'desktop_id', 'name', 'state', 'code', 'detail',
                           'deferrals', 'result')}
    v['reboot_required'] = bool(i['reboot_required'])
    v['rebooted'] = bool(i['rebooted'])
    for k in ('started_at', 'ended_at', 'busy_since'):
        v[k] = store.with_offset(i[k])
    return v


@bp.route('/api/vlab/admin/maintenance', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def maintenance_overview():
    """Jobs (with when each opens next), the last 50 runs with their counts, the limits."""
    runs = [_run_row(r) for r in db().query('SELECT * FROM vlab_maint_runs ORDER BY started_at DESC LIMIT 50')]
    return jsonify({'jobs': [_job_view(j) for j in list_jobs()], 'runs': [_run_view(r) for r in runs],
                    'limits': {'max_total': MAX_TOTAL, 'max_per_node': MAX_PER_NODE, 'max_vms': MAX_VMS},
                    # the server's wall clock as is (no offset) and its zone: job times are in it
                    'server_time': datetime.now().isoformat(timespec='minutes'), 'server_zone': _zone_text()})


@bp.route('/api/vlab/admin/maintenance/jobs', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def create_job():
    f, err = _validate(request.get_json(silent=True) or {})
    if err:
        return _bad(err)
    jid = store.new_id('mjob')
    f.update(id=jid, created_by=_user(), created_at=store.now(), updated_at=store.now())
    db().execute(f"INSERT INTO vlab_maint_jobs ({', '.join(f)}) VALUES ({', '.join('?' for _ in f)})", tuple(f.values()))
    log_audit(_user(), 'vlab.maint.job', f"maintenance job '{f['name']}' ({f['kind']}) created", get_client_ip())
    return jsonify({'job': _job_view(get_job(jid))}), 201


@bp.route('/api/vlab/admin/maintenance/jobs/<job_id>', methods=['PUT'])
@require_auth(perms=['vlab.pool.manage'])
def update_job(job_id):
    old = get_job(job_id)
    if not old:
        return _bad('Job not found', 404)
    f, err = _validate(request.get_json(silent=True) or {}, old)
    if err:
        return _bad(err)
    f['updated_at'] = store.now()
    db().execute(f"UPDATE vlab_maint_jobs SET {', '.join(f'{k} = ?' for k in f)} WHERE id = ?", tuple(f.values()) + (job_id,))
    log_audit(_user(), 'vlab.maint.job', f"maintenance job '{f['name']}' changed", get_client_ip())
    return jsonify({'job': _job_view(get_job(job_id))})


@bp.route('/api/vlab/admin/maintenance/jobs/<job_id>', methods=['DELETE'])
@require_auth(perms=['vlab.pool.manage'])
def delete_job(job_id):
    job = get_job(job_id)
    if not job:
        return _bad('Job not found', 404)
    db().execute("UPDATE vlab_maint_runs SET stop = 1 WHERE job_id = ? AND state = 'running'", (job_id,))
    db().execute('DELETE FROM vlab_maint_jobs WHERE id = ?', (job_id,))
    log_audit(_user(), 'vlab.maint.job', f"maintenance job '{job['name']}' deleted", get_client_ip())
    return jsonify({'ok': True})


@bp.route('/api/vlab/admin/maintenance/jobs/<job_id>/run', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def run_job_now(job_id):
    job = get_job(job_id)
    if not job:
        return _bad('Job not found', 404)
    if any(r['job_id'] == job_id for r in _active_runs()):
        return _bad('This job is running now', 409)
    start, end = _window(job, datetime.now().date())
    occ = occurrence(job)          # run now inside its own window: that window does not run it again
    rid = create_run(job, 'manual', _user(), datetime.now() + (end - start), occ[0] if occ else None)
    log_audit(_user(), 'vlab.maint.run', f"maintenance '{job['name']}' started now", get_client_ip())
    return jsonify({'run': _run_view(get_run(rid))}), 201


@bp.route('/api/vlab/admin/maintenance/runs/<run_id>', methods=['GET'])
@require_auth(perms=['vlab.pool.view'])
def run_detail(run_id):
    run = get_run(run_id)
    if not run:
        return _bad('Run not found', 404)
    return jsonify({'run': _run_view(run), 'items': [_item_view(i) for i in _items(run_id)]})


@bp.route('/api/vlab/admin/maintenance/runs/<run_id>/stop', methods=['POST'])
@require_auth(perms=['vlab.pool.manage'])
def stop_run(run_id):
    run = get_run(run_id)
    if not run:
        return _bad('Run not found', 404)
    if run['state'] != 'running':
        return _bad('This run has ended', 409)
    db().execute('UPDATE vlab_maint_runs SET stop = 1 WHERE id = ?', (run_id,))
    log_audit(_user(), 'vlab.maint.run', f"maintenance '{run['job_name']}' stopped", get_client_ip())
    return jsonify({'run': _run_view(get_run(run_id))})
