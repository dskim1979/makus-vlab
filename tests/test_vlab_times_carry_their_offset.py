"""vLAB times the console reads have to say which zone they are in.

The engine keeps several times as the server's naive local wall clock (maintenance windows,
the audit log). A browser reads an ISO string without an offset as ITS local time, so with
the container in UTC and the admin in Korea they were 9 hours off. Stored formats stay; the
answers carry the server's offset, and message text shows server-local time, not UTC.
"""
import time
from datetime import datetime, timedelta, timezone

from pegaprox.vlab import store

from tests.test_vlab_maint import _job, mt  # noqa: F401  (fixture)


def _has_offset(s):
    t = datetime.fromisoformat(s)
    return t.tzinfo is not None


def test_a_naive_local_time_gets_the_servers_offset():
    naive = datetime(2026, 12, 25, 3, 0)
    out = store.with_offset(naive.isoformat())
    assert _has_offset(out)
    assert datetime.fromisoformat(out) == naive.astimezone()             # the same instant
    assert out.startswith('2026-12-25T03:00')                            # the wall clock is kept


def test_epoch_utc_and_empty_values():
    ts = time.time()
    out = store.with_offset(ts)
    assert _has_offset(out) and abs(datetime.fromisoformat(out).timestamp() - int(ts)) < 1
    z = store.with_offset('2026-12-25T00:00:00Z')
    assert datetime.fromisoformat(z) == datetime(2026, 12, 25, tzinfo=timezone.utc)
    assert store.with_offset('') == '' and store.with_offset(None) == '' and store.with_offset(0) == ''
    assert store.with_offset('not a time') == 'not a time'
    assert store.with_offset(datetime(2026, 1, 1, 9, 30), 'minutes').startswith('2026-01-01T09:30')


def test_local_text_is_the_servers_wall_clock():
    utc = datetime(2026, 12, 25, 0, 0, tzinfo=timezone.utc)
    assert store.local_text(utc.isoformat()) == utc.astimezone().strftime('%Y-%m-%d %H:%M')
    assert store.local_text('') == ''


def test_maintenance_times_carry_the_offset_and_the_zone(mt):  # noqa: F811
    job = _job(mt, repeat='daily', start_time='03:00', end_time='05:00')
    assert _has_offset(job['next_at'])
    nxt = datetime.fromisoformat(job['next_at'])
    assert nxt.astimezone().strftime('%H:%M') == '03:00'                 # 03:00 on the server's clock
    assert timedelta(0) < nxt - datetime.now().astimezone() <= timedelta(days=1)
    ov = mt['admin'].get('/api/vlab/admin/maintenance').get_json()
    assert ov['jobs'][0]['next_at'] == job['next_at']
    assert 'T' in ov['server_time'] and not _has_offset(ov['server_time'])   # shown as is
    off = datetime.now().astimezone().strftime('%z')
    assert ov['server_zone'].endswith(f'{off[:3]}:{off[3:]}')


def test_a_hold_reason_is_in_server_time_not_utc():
    from pegaprox.api import vlab_work
    until = datetime(2026, 12, 25, 9, 0, tzinfo=timezone.utc)
    text = vlab_work._why({'kind': 'hold', 'until': until.isoformat()})
    assert 'UTC' not in text and until.astimezone().strftime('%Y-%m-%d %H:%M') in text


def test_audit_entries_carry_the_offset(api, seed):
    from pegaprox.utils.audit import log_audit
    admin = api.as_user(seed.user('root', role='admin'))
    log_audit('root', 'vlab.test.tz', 'vLAB: time zone check')
    e = [x for x in admin.get('/api/vlab/admin/audit?q=vlab.test.tz').get_json()['entries']][0]
    t = datetime.fromisoformat(e['timestamp'])
    assert t.tzinfo is not None and abs((datetime.now().astimezone() - t).total_seconds()) < 60
    # the date filter still compares with the stored server-local text
    today = datetime.now().date().isoformat()
    got = admin.get(f'/api/vlab/admin/audit?q=vlab.test.tz&date_from={today}').get_json()
    assert got['total'] >= 1
