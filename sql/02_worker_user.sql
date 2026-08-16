-- Pengguna SQL untuk pekerja lintas mesin.
-- Ganti '...' dengan password kuat sebelum dijalankan — JANGAN commit password ke repo.

CREATE USER relay_worker WITH PASSWORD '...';
GRANT SELECT, INSERT, UPDATE ON TABLE task, step, run_memory TO relay_worker;
-- Sengaja tidak ada DELETE, tidak ada DDL, tidak ada tabel lain.
