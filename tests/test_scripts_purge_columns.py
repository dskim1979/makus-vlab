"""The nightly purge of deleted scripts must work on a server where nobody has opened the
scripts list yet. The soft-delete columns used to be added only by that list, so the purge
logged "no such column: deleted_by" every night (seen on the 1.5.4 test server)."""
import logging
from datetime import datetime, timedelta

import pegaprox.core.db as dbmod


def _reopen():
    old = getattr(getattr(dbmod._db, '_local', None), 'conn', None)
    if old is not None:
        old.close()
    dbmod._db = None
    dbmod.PegaProxDB._instance = None
    return dbmod.get_db()


def _columns(db):
    return {r[1] for r in db.conn.execute('PRAGMA table_info(custom_scripts)').fetchall()}


def _old_shape(db):
    db.conn.execute('DROP TABLE custom_scripts')
    db.conn.execute('''CREATE TABLE custom_scripts (
        id TEXT PRIMARY KEY, cluster_id TEXT NOT NULL, name TEXT NOT NULL,
        description TEXT DEFAULT '', type TEXT DEFAULT 'bash', content TEXT NOT NULL,
        target_nodes TEXT DEFAULT 'all', enabled INTEGER DEFAULT 1, last_run TEXT,
        last_status TEXT, created_at TEXT, updated_at TEXT)''')
    db.conn.execute("INSERT INTO custom_scripts (id, cluster_id, name, content) "
                    "VALUES ('s1', 'c1', 'keep me', 'echo hi')")
    db.conn.commit()


NEW = {'last_output', 'created_by', 'deleted_at', 'deleted_by'}


def test_a_fresh_database_has_the_columns(db):
    assert NEW <= _columns(db)


def test_an_old_table_gets_the_columns_at_start_up_and_keeps_its_rows(db):
    _old_shape(db)
    db = _reopen()
    assert NEW <= _columns(db)
    assert db.conn.execute("SELECT name FROM custom_scripts WHERE id = 's1'").fetchone()[0] == 'keep me'
    # a second start changes nothing
    before = _columns(db)
    assert _columns(_reopen()) == before


def test_the_purge_runs_without_an_error_and_only_takes_old_deletes(db, caplog):
    from pegaprox.api import nodes
    _old_shape(db)
    db = _reopen()
    old = (datetime.now() - timedelta(days=30)).isoformat()
    new = (datetime.now() - timedelta(days=1)).isoformat()
    db.conn.execute("INSERT INTO custom_scripts (id, cluster_id, name, content, deleted_at, deleted_by) "
                    "VALUES ('s2', 'c1', 'old delete', 'x', ?, 'admin')", (old,))
    db.conn.execute("INSERT INTO custom_scripts (id, cluster_id, name, content, deleted_at, deleted_by) "
                    "VALUES ('s3', 'c1', 'new delete', 'x', ?, 'admin')", (new,))
    db.conn.commit()
    with caplog.at_level(logging.ERROR):
        nodes.cleanup_deleted_scripts()
    assert not [r for r in caplog.records if 'cleaning up deleted scripts' in r.getMessage()]
    left = {r[0] for r in db.conn.execute('SELECT id FROM custom_scripts').fetchall()}
    assert left == {'s1', 's3'}
