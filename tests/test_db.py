import repo


def test_db_uses_wal_and_busy_timeout(db):
    with repo.db() as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        timeout = conn.execute("PRAGMA busy_timeout").fetchone()[0]

    assert mode == "wal"
    assert timeout >= 10000
