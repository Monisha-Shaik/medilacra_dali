from utils import db


def test_get_db_path_defaults_to_data_dir(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    path = db.get_db_path()
    expected = tmp_path / "data" / "medilacra.duckdb"
    assert path == str(expected)
    assert expected.parent.exists()


def test_get_db_path_honors_env_override(tmp_path, monkeypatch):
    override = tmp_path / "custom" / "file.duckdb"
    monkeypatch.setenv("MEDILACRA_DB_PATH", str(override))
    path = db.get_db_path()
    assert path == str(override.resolve())
    assert override.parent.exists()


def test_writer_and_reader_round_trip(tmp_path):
    db_path = tmp_path / "medilacra.duckdb"
    with db.writer(str(db_path)) as con:
        con.execute("CREATE TABLE IF NOT EXISTS demo (id INTEGER)")
        con.execute("INSERT INTO demo VALUES (42)")

    with db.reader(db_path=str(db_path)) as con:
        result = con.execute("SELECT id FROM demo").fetchall()

    assert result == [(42,)]

def test_connection_modes_serialize(tmp_path):
    """A writer and restricted SQL connection must wait for open readers."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event
    from workbench import select_query

    path = str(tmp_path / "modes.duckdb")
    with db.writer(path) as con:
        con.execute("CREATE TABLE demo (id INTEGER)")
        con.execute("INSERT INTO demo VALUES (42)")

    def write():
        attempted.set()
        with db.writer(path) as con:
            con.execute("INSERT INTO demo VALUES (43)")

    def query():
        attempted.set()
        return select_query(path, "SELECT sum(id) AS total FROM demo")

    with ThreadPoolExecutor(max_workers=1) as executor:
        for task in (write, query):
            attempted = Event()
            with db.reader(db_path=path) as con:
                future = executor.submit(task)
                assert attempted.wait(5)
                # Before the fix, the conflicting connect fails immediately.
                from concurrent.futures import TimeoutError
                import pytest
                with pytest.raises(TimeoutError):
                    future.result(timeout=0.2)
                assert con.execute("SELECT count(*) FROM demo").fetchone()[0] >= 1
            result = future.result(timeout=10)
            if task is query:
                assert result[0].iloc[0]["total"] == 85

    # Confirm SQL Viewer still blocks external access.
    import pytest
    with pytest.raises(Exception, match="(?i)(permission|disabled|external|not allowed)"):
        select_query(path, "SELECT * FROM read_csv_auto('/nonexistent-dali-test.csv')")

