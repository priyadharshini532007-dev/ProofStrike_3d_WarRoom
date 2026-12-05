"""tests_py/test_ledger_threads.py - the ledger read and written from many threads at once (a bug the benchmark found)."""
from concurrent.futures import ThreadPoolExecutor


def test_reads_stay_correct_while_other_threads_write(ledger):
    ledger.upsert_run("R-20261205-0001", status="finished")
    for i in range(40):
        ledger.append("run", {"i": i}, run_id="R-20261205-0001")
        ledger.store_event({"run_id": "R-20261205-0001", "seq": i + 1, "type": "t"})

    def read(_):
        assert ledger.run("R-20261205-0001")["status"] == "finished"
        assert len(ledger.events("R-20261205-0001")) == 40
        assert len(list(ledger.read_lines())) >= 40

    def write(i):
        ledger.append("run", {"w": i})

    with ThreadPoolExecutor(16) as pool:
        list(pool.map(lambda i: write(i) if i % 5 == 0 else read(i), range(300)))
    assert ledger.verify()["ok"] and ledger.seq == 100
    assert ledger.db.execute("SELECT 1").fetchall()[0][0] == 1
