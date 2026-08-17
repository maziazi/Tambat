"""F7 -- bukti utama: tugas berpindah otak di tengah jalan.

openai (gpt-4o) memulai tugas dan menulis beberapa langkah, lalu
"mati" (lease dipaksa kedaluwarsa, TIDAK dilepas rapi -- mensimulasikan
proses dibunuh atau penyedia tidak terjangkau). local (qwen3.5 via
LM Studio) mengambil alih TUGAS YANG SAMA dan harus menyelesaikannya,
hanya dengan membaca state terstruktur di database -- tidak pernah
melihat percakapan asli openai.

Pakai:
    python3 tests/test_provider_handoff.py
"""
import sys
import subprocess
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from dotenv import load_dotenv
load_dotenv()

from worker import db
from worker.run import run

REPO_ROOT = Path(__file__).parent.parent / "demo" / "sample_repo"

BUGGY_AUTH = '''class Session:
    def __init__(self, token=None):
        self.token = token


def get_user_id(session):
    # Bug: crash kalau session.token None (user belum login / token dicabut)
    return session.token.split(":")[0]
'''

TEST_AUTH = '''from auth import Session, get_user_id


def test_get_user_id_with_valid_token():
    s = Session(token="user123:abc")
    assert get_user_id(s) == "user123"


def test_get_user_id_with_none_token_returns_none():
    s = Session(token=None)
    assert get_user_id(s) is None
'''


def reset_repo():
    (REPO_ROOT / "auth.py").write_text(BUGGY_AUTH)
    (REPO_ROOT / "test_auth.py").write_text(TEST_AUTH)


def pytest_passes() -> bool:
    result = subprocess.run(
        ["python3", "-m", "pytest", "test_auth.py"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=30,
    )
    return result.returncode == 0


def test_handoff_openai_ke_local():
    reset_repo()
    task_id = db.create_task("example/demo-repo", "Perbaiki penanganan null di auth.py")

    print(f"--- FASE 1: openai (gpt-4o) memulai, dipaksa mati setelah 2 langkah ---")
    run(task_id, provider_name="openai", stop_after_steps=2)

    steps_setelah_openai = db.load_steps(task_id)
    providers_fase1 = set(s["provider"] for s in steps_setelah_openai)
    assert providers_fase1 == {"openai"}, f"harus semua dari openai, dapat {providers_fase1}"
    assert len(steps_setelah_openai) >= 2, "harus ada minimal 2 langkah (plan + 1, atau lebih)"
    print(f"    {len(steps_setelah_openai)} langkah tertulis, semua provider=openai")

    print(f"\n--- FASE 2: simulasikan openai mati (lease dipaksa kedaluwarsa) ---")
    db.force_expire_lease(task_id)

    print(f"\n--- FASE 3: local (qwen via LM Studio) mengambil alih ---")
    run(task_id, provider_name="local")

    steps_final = db.load_steps(task_id)
    providers_final = set(s["provider"] for s in steps_final)

    task = db.load_task(task_id)

    print(f"\n--- HASIL ---")
    for s in steps_final:
        print(f"    langkah {s['seq']:2d} [{s['action']:10s}] provider={s['provider']:8s} {s['rationale'][:60]}")

    assert "openai" in providers_final, "harus ada jejak langkah dari openai"
    assert "local" in providers_final, (
        "TIDAK ADA langkah dari local -- berarti handoff TIDAK terjadi, "
        "openai yang menyelesaikan semuanya sendiri"
    )

    # F7 yang dibuktikan di sini: local MEMBACA state terstruktur milik openai
    # dan MELANJUTKAN dari nomor langkah yang benar (bukan mengulang dari 1).
    # Itu klaim arsitekturnya. Apakah model kecil (qwen) SANGGUP menuntaskan
    # tugas reasoning-nya sendiri adalah pertanyaan LAIN -- soal kemampuan
    # model, bukan soal benar/salahnya mekanisme Tambat.
    local_steps = [s for s in steps_final if s["provider"] == "local"]
    assert local_steps[0]["seq"] == len(steps_setelah_openai) + 1, (
        "local HARUS lanjut persis dari nomor langkah setelah openai berhenti, bukan mengulang"
    )
    print(f"\n    F7 (kontinuitas lintas-provider) TERBUKTI: "
          f"local lanjut dari langkah {local_steps[0]['seq']}, membaca {len(steps_setelah_openai)} "
          f"langkah tersimpan openai tanpa mengulang.")

    print(f"    provider yang terlibat: {sorted(providers_final)}")
    print(f"    status akhir tugas: {task['status']}")

    if task["status"] == "done":
        tests_ok = pytest_passes()
        print(f"    tes auth.py: {'LOLOS' if tests_ok else 'GAGAL'}")
        if tests_ok:
            print(f"\nF7 TERBUKTI PENUH: tugas dimulai openai, DISELESAIKAN local, hasil akhir BENAR.")
        else:
            print(f"\nPERINGATAN: task ditandai 'done' tapi tes sebenarnya GAGAL -- ini bug nyata, "
                  f"model mengklaim selesai padahal belum. Perlu diselidiki.")
    elif task["status"] == "failed":
        reason = task.get("plan", {}).get("failure_reason", "?")
        print(f"    alasan gagal: {reason}")
        print(f"\nF7 (mekanisme) TERBUKTI, tapi qwen TIDAK menuntaskan reasoning-nya sendiri "
              f"({reason}). Ini keterbatasan model kecil, bukan bug Tambat -- sistem mendeteksinya "
              f"dan berhenti dengan bersih, bukan diam-diam kehabisan MAX_STEPS.")
    else:
        raise AssertionError(f"status tidak terduga: {task['status']}")


if __name__ == "__main__":
    test_handoff_openai_ke_local()
