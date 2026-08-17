"""Tes lease -- SRS §9 dan §11 (skenario kegagalan wajib).

FR-4: satu tugas tidak pernah dipegang dua pekerja.
FR-5: pekerja dengan lease kedaluwarsa gagal menulis langkah.
FR-6: pekerja baru lanjut dari langkah terakhir, tidak mengulang.

Pakai:
    python3 tests/test_lease.py
"""
import sys
import time
import uuid
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from worker import db
from worker.db import LeaseLost


def test_20_workers_rebutan_satu_tugas():
    """FR-4 -- 20 pekerja mencoba klaim task yang SAMA secara bersamaan.
    Harapan: tepat SATU yang menang, 19 sisanya dapat None."""
    task_id = db.create_task("example/demo-repo", "tes rebutan lease")

    def try_claim(i):
        worker_id = f"contender-{i}"
        return db.claim_specific_task(task_id, worker_id)

    with ThreadPoolExecutor(max_workers=20) as pool:
        futures = [pool.submit(try_claim, i) for i in range(20)]
        results = [f.result() for f in as_completed(futures)]

    winners = [r for r in results if r is not None]

    assert len(winners) == 1, (
        f"HARUS tepat 1 pemenang, dapat {len(winners)} -- "
        f"kalau >1, lease BOCOR dan dua pekerja bisa mengedit file bersamaan"
    )
    print(f"  20 pekerja rebutan -> {len(winners)} menang (diharapkan 1). LOLOS.")
    return task_id


def test_zombie_worker_ditolak_menulis():
    """FR-5 -- pekerja yang lease-nya kedaluwarsa tidak boleh menulis langkah."""
    task_id = db.create_task("example/demo-repo", "tes zombie worker")

    task = db.claim_specific_task(task_id, "zombie-worker", lease_seconds=1)
    assert task is not None, "klaim awal harus berhasil"

    time.sleep(2)  # lease kedaluwarsa (durasi 1 detik tadi)

    try:
        db.append_step_guarded(
            task_id=task_id, worker_id="zombie-worker",
            seq=2, action="read_file", input_={"path": "auth.py"},
            output={"content": "..."}, rationale="langkah zombie",
            status="done", provider="test",
        )
        raise AssertionError(
            "SEHARUSNYA LeaseLost -- pekerja zombie berhasil menulis, ini BUG"
        )
    except LeaseLost:
        print("  pekerja zombie ditolak menulis setelah lease kedaluwarsa. LOLOS.")

    return task_id


def test_pekerja_baru_lanjut_bukan_mengulang():
    """FR-6 -- pekerja baru mengambil alih dan melanjutkan dari langkah terakhir."""
    task_id = db.create_task("example/demo-repo", "tes resume")

    # pekerja A klaim, tulis 3 langkah, lalu lease-nya kita biarkan kedaluwarsa.
    # Semua durasi (klaim + tiap perpanjangan) harus SAMA -- kalau tidak, lease
    # bisa kedaluwarsa di tengah round-trip pertama (klaim 1s tapi network RTT
    # ke cluster cloud sudah mendekati itu) atau malah tidak pernah kedaluwarsa
    # (default 120s ikut terpakai diam-diam).
    LEASE_S = 6
    db.claim_specific_task(task_id, "worker-A", lease_seconds=LEASE_S)
    for seq in (2, 3, 4):
        db.append_step_guarded(
            task_id=task_id, worker_id="worker-A",
            seq=seq, action="read_file", input_={"path": "auth.py"},
            output={"content": f"versi-{seq}"}, rationale=f"langkah {seq} oleh A",
            status="done", provider="test",
            lease_seconds=LEASE_S,
        )

    time.sleep(LEASE_S + 3)  # simulasikan worker-A mati, tunggu lebih dari sisa lease

    # pekerja B mengambil alih tugas yang SAMA
    task = db.claim_specific_task(task_id, "worker-B")
    assert task is not None, "worker-B harus bisa klaim setelah lease-A kedaluwarsa"

    existing_steps = db.load_steps(task_id)
    assert len(existing_steps) == 3, f"harus ada 3 langkah dari worker-A, ada {len(existing_steps)}"

    next_seq = existing_steps[-1]["seq"] + 1
    assert next_seq == 5, f"langkah berikutnya harus 5 (lanjut), bukan 2 (mengulang) -- dapat {next_seq}"

    db.append_step_guarded(
        task_id=task_id, worker_id="worker-B",
        seq=next_seq, action="edit_file", input_={"path": "auth.py", "content": "..."},
        output={"ok": True}, rationale="lanjut dari worker-A", status="done",
        provider="test",
    )

    # worker-A yang zombi TIDAK boleh lagi bisa menulis (lease sudah milik B)
    try:
        db.append_step_guarded(
            task_id=task_id, worker_id="worker-A",
            seq=6, action="read_file", input_={"path": "auth.py"},
            output={"content": "..."}, rationale="worker-A mencoba menulis lagi",
            status="done", provider="test",
        )
        raise AssertionError("worker-A SEHARUSNYA ditolak -- lease sudah milik worker-B")
    except LeaseLost:
        pass

    print("  worker-B lanjut dari langkah 5 (bukan mengulang dari 2), worker-A lama ditolak. LOLOS.")


if __name__ == "__main__":
    print("Tes 1: 20 pekerja rebutan satu tugas (FR-4)")
    test_20_workers_rebutan_satu_tugas()

    print("\nTes 2: pekerja zombie ditolak menulis (FR-5)")
    test_zombie_worker_ditolak_menulis()

    print("\nTes 3: pekerja baru lanjut, bukan mengulang (FR-6)")
    test_pekerja_baru_lanjut_bukan_mengulang()

    print("\nSEMUA TES LEASE LOLOS.")
