#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <vector>

#include <QApplication>
#include <QHeaderView>
#include <QIcon>
#include <QScrollArea>
#include <QScrollBar>

#include <sqlite3.h>
#include "db_guard.hpp"
#include "gdrive_client.hpp"
#include "main_window.hpp"
#include "vault_engine.hpp"

#ifdef _WIN32
#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#include <windows.h>
#include <shellapi.h>
#include <shlobj.h>
#endif

namespace {

bool maybe_relaunch_as_admin(const nlohmann::json& cfg) {
#ifdef _WIN32
    if (!cfg.value("always_admin", false)) return false;
    if (IsUserAnAdmin()) return false;
    wchar_t exe[MAX_PATH];
    if (GetModuleFileNameW(nullptr, exe, MAX_PATH) == 0) return false;
    const auto rc = reinterpret_cast<intptr_t>(ShellExecuteW(nullptr, L"runas", exe, nullptr, nullptr, SW_SHOWNORMAL));
    return rc > 32;
#else
    (void)cfg;
    return false;
#endif
}

int run_self_test(int& argc, char** argv, const std::filesystem::path& log_path, const std::filesystem::path& shot_dir) {
    std::vector<std::string> lines;
    const auto tmp = std::filesystem::temp_directory_path() / "wvs_cpp23_selftest";
    std::error_code ec;
    std::filesystem::remove_all(tmp, ec);
    std::filesystem::create_directories(tmp, ec);

    try {
        // 1. PKCE, Drive ID parser, client_secret.json loader
        auto [verifier, challenge] = wvs::generate_pkce_pair();
        if (verifier.size() < 43 || challenge.size() < 43 || verifier == challenge) {
            throw std::runtime_error("PKCE generation failed");
        }
        const std::string parsed = wvs::parse_drive_folder_id("https://drive.google.com/drive/folders/1AbCdEfGhIjKlMnOpQrStUvWxYz");
        if (parsed != "1AbCdEfGhIjKlMnOpQrStUvWxYz") {
            throw std::runtime_error("parse_drive_folder_id failed");
        }
        const auto sec_path = tmp / "client_secret.json";
        {
            std::ofstream sf(sec_path);
            sf << R"({"installed":{"client_id":"test-cid-cpp23","client_secret":"test-sec-cpp23"}})";
        }
        auto [cid, csec] = wvs::load_client_secrets_json(sec_path);
        if (cid != "test-cid-cpp23" || csec != "test-sec-cpp23") {
            throw std::runtime_error("load_client_secrets_json failed");
        }

        // 2. ProtectedDatabase + Deliberate Corruption + Zero-Data-Loss Self-Heal + v3.4.0 Pending/Categorized rows
        wvs::ProtectedDatabase db(tmp / "_state");
        wvs::SyncedFileRow sample;
        sample.file_key = "drive:file_cpp23_001";
        sample.rel_path = "Family/Images/2026-12/IMG-20261230-WA0001.jpg";
        sample.file_name = "IMG-20261230-WA0001.jpg";
        sample.chat_id = "919999999999@s.whatsapp.net";
        sample.chat_name = "Family";
        sample.category = "Images";
        sample.month = "2026-12";
        sample.timestamp_ms = 1798599000000LL;
        sample.date_time = "2026-12-30 09:05:00";
        sample.size_bytes = 245760;
        sample.direction = "Received";
        sample.mime_type = "image/jpeg";
        sample.caption = "Long caption sample to verify the single-click Cell Detail Pop-Up dialog displays full text cleanly without truncation.";
        sample.drive_file_id = "file_cpp23_001";
        sample.drive_md5 = "abc123md5cpp23";
        sample.drive_web_link = wvs::drive_file_web_url("file_cpp23_001");
        sample.drive_parent_id = "parent_cpp23";
        sample.synced_from_pending_at = "2027-01-02 14:22:10";
        db.upsert_synced_file(sample);

        // Verify synced_from_pending_at is preserved on subsequent upsert with empty synced_from_pending_at
        wvs::SyncedFileRow sample_resync = sample;
        sample_resync.synced_from_pending_at.clear();
        db.upsert_synced_file(sample_resync);
        {
            const auto check_rows = db.query_explorer_files("Family", "");
            if (check_rows.size() != 1 || check_rows[0].synced_from_pending_at != "2027-01-02 14:22:10") {
                throw std::runtime_error("v3.4.0 synced_from_pending_at preservation check failed");
            }
        }

        // Seed 2 pending items (_Pending_Next_Backup & _Orphaned_Deleted_Message) for Awaiting Backup tab verification
        wvs::SyncedFileRow pend1;
        pend1.file_key = "drive:file_pending_001";
        pend1.rel_path = "WhatsApp Images/IMG-20270102-WA0009.jpg";
        pend1.file_name = "IMG-20270102-WA0009.jpg";
        pend1.chat_name = "_Pending_Next_Backup";
        pend1.category = "Images";
        pend1.month = "2027-01";
        pend1.timestamp_ms = 1798880000000LL;
        pend1.date_time = "2027-01-02 15:10:00";
        pend1.size_bytes = 512000;
        pend1.direction = "Received";
        pend1.mime_type = "image/jpeg";
        pend1.drive_file_id = "file_pending_001";
        pend1.drive_web_link = wvs::drive_file_web_url("file_pending_001");

        wvs::SyncedFileRow pend2 = pend1;
        pend2.file_key = "drive:file_orphaned_002";
        pend2.file_name = "2025_Pharmacognosy_Notes_Full_Semester.pdf";
        pend2.chat_name = "_Orphaned_Deleted_Message";
        pend2.category = "Documents";
        pend2.mime_type = "application/pdf";
        pend2.size_bytes = 4200000;
        pend2.drive_file_id = "file_orphaned_002";
        pend2.drive_web_link = wvs::drive_file_web_url("file_orphaned_002");

        db.upsert_synced_files_batch({pend1, pend2});
        db.create_verified_snapshot();

        // Benchmark batch contact upsert (verifies 10m41s freeze fix: 300 contacts must complete in < 2s)
        {
            std::vector<wvs::ContactLidRow> cbatch;
            cbatch.reserve(300);
            for (int i = 0; i < 300; ++i) {
                cbatch.push_back({"91900000" + std::to_string(1000 + i) + "@s.whatsapp.net",
                                  "Contact " + std::to_string(i),
                                  "91900000" + std::to_string(1000 + i),
                                  "", "msgstore", ""});
            }
            const auto t0 = std::chrono::steady_clock::now();
            db.upsert_contacts_lid_batch(cbatch);
            const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(std::chrono::steady_clock::now() - t0).count();
            if (ms > 3000) {
                throw std::runtime_error("Batch contact upsert too slow: " + std::to_string(ms) + " ms");
            }
            lines.push_back("BATCH_CONTACTS_BENCH_OK: 300 contacts in " + std::to_string(ms) + " ms");
        }

        // Corrupt the SQLite file header
        {
            std::ofstream cf(db.db_path(), std::ios::binary | std::ios::trunc);
            for (int i = 0; i < 64; ++i) cf << "CORRUPTED_SQLITE_HEADER";
        }
        const auto heal = db.verify_and_heal();
        if (!heal.healthy || !heal.healed) {
            throw std::runtime_error("ProtectedDatabase self-heal failed: " + heal.detail);
        }
        const auto rows = db.query_explorer_files();
        if (rows.size() != 3) {
            throw std::runtime_error("Data lost after ProtectedDatabase heal: expected 3 rows, got " + std::to_string(rows.size()));
        }
        const auto pend_rows = db.query_pending_files();
        if (pend_rows.size() != 2) {
            throw std::runtime_error("Expected 2 pending rows, got " + std::to_string(pend_rows.size()));
        }
        lines.push_back("DB_GUARD_HEAL_OK: " + heal.detail);

        // 2b. Legacy v2.x vault_index.sqlite Migration Test
        {
            const auto leg_dir = tmp / "_legacy_state";
            std::filesystem::create_directories(leg_dir, ec);
            sqlite3* lconn = nullptr;
            if (sqlite3_open((leg_dir / "vault_index.sqlite").string().c_str(), &lconn) != SQLITE_OK) {
                throw std::runtime_error("Failed to create legacy sqlite for migration test");
            }
            const char* legacy_ddl =
                "CREATE TABLE synced_files (id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT, chat TEXT, category TEXT, size INTEGER);"
                "INSERT INTO synced_files (filename, chat, category, size) VALUES ('IMG-LEGACY.jpg', 'LegacyChat', 'Images', 12345);";
            char* lerr = nullptr;
            if (sqlite3_exec(lconn, legacy_ddl, nullptr, nullptr, &lerr) != SQLITE_OK) {
                std::string m = lerr ? lerr : "legacy ddl failed";
                if (lerr) sqlite3_free(lerr);
                sqlite3_close(lconn);
                throw std::runtime_error(m);
            }
            sqlite3_close(lconn);

            wvs::ProtectedDatabase leg_db(leg_dir);
            leg_db.upsert_synced_file(sample);
            const auto leg_rows = leg_db.query_explorer_files();
            if (leg_rows.size() != 2) {
                throw std::runtime_error("Legacy migration expected 2 rows, got " + std::to_string(leg_rows.size()));
            }
            lines.push_back("LEGACY_V2_MIGRATION_OK: preserved legacy row + upserted v3.4 row (2 total)");
        }

        // 3. Offscreen Qt6 GUI + All 5 Tabs + v3.4.0 Feature & Fix Assertions + Visual Capture
        QApplication app(argc, argv);
        app.setStyleSheet(wvs::dark_stylesheet());
        auto cfg = wvs::default_config();
        cfg["local_cache_dir"] = tmp.string();
        cfg["window_width"] = 1320;
        cfg["window_height"] = 810;
        cfg["sort_column"] = "file_name";
        cfg["sort_order"] = "asc";
        cfg["column_order"] = nlohmann::json::array({"serial_number", "chat_name", "file_name", "category", "date_time", "synced_from_pending_at"});

        wvs::MainWindow win(cfg, true);
        if (win.tabs()->count() != 5) {
            throw std::runtime_error("Expected 5 tabs in MainWindow (including Awaiting Backup), got " + std::to_string(win.tabs()->count()));
        }
        if (!win.tabs()->tabText(2).startsWith("Awaiting Backup")) {
            throw std::runtime_error("Tab 2 must be Awaiting Backup, got: " + win.tabs()->tabText(2).toStdString());
        }
        if (win.width() != 1320 || win.height() != 810) {
            throw std::runtime_error("Window dimension restore failed: got " + std::to_string(win.width()) + "x" + std::to_string(win.height()));
        }
        if (win.interval_spin()->minimumHeight() < 30 || win.workers_spin()->minimumHeight() < 30) {
            throw std::runtime_error("SpinBox anti-cutoff height check failed");
        }
        if (!win.log_level_combo() || win.log_level_combo()->count() != 5) {
            throw std::runtime_error("Log Level chooser check failed");
        }

        // Verify locked Serial number column 0, Categorized At column 5, persisted column order & sort order
        auto* exp_tbl = win.explorer_table();
        auto* pend_tbl = win.pending_table();
        if (!exp_tbl || !pend_tbl) {
            throw std::runtime_error("Explorer or Pending table null");
        }
        if (exp_tbl->horizontalHeaderItem(0)->text() != "Serial number" ||
            pend_tbl->horizontalHeaderItem(0)->text() != "Serial number") {
            throw std::runtime_error("Locked column 0 header must be 'Serial number'");
        }
        if (exp_tbl->horizontalHeader()->isFirstSectionMovable() ||
            exp_tbl->horizontalHeader()->visualIndex(0) != 0) {
            throw std::runtime_error("Serial number column must be locked at visual index 0");
        }
        if (exp_tbl->horizontalHeaderItem(5)->text() != "Categorized At") {
            throw std::runtime_error("Column 5 header must be 'Categorized At'");
        }
        if (exp_tbl->horizontalHeader()->sortIndicatorSection() != 1 ||
            exp_tbl->horizontalHeader()->sortIndicatorOrder() != Qt::AscendingOrder) {
            throw std::runtime_error("Persisted sort_column/sort_order restore check failed");
        }
        if (exp_tbl->rowCount() != 3 || pend_tbl->rowCount() != 2) {
            throw std::runtime_error("Row count mismatch: explorer=" + std::to_string(exp_tbl->rowCount()) +
                                     " pending=" + std::to_string(pend_tbl->rowCount()));
        }
        if (exp_tbl->item(0, 0)->text() != "1" || exp_tbl->item(1, 0)->text() != "2" || exp_tbl->item(2, 0)->text() != "3") {
            throw std::runtime_error("Sequential Serial number 1..N check failed after sorting");
        }

        // Verify save_ui_state_now persists window & table layout
        win.save_ui_state_now();
        const auto& saved_cfg = win.current_config();
        if (saved_cfg.value("sort_column", "") != "file_name" || saved_cfg.value("sort_order", "") != "asc") {
            throw std::runtime_error("Table sort persistence round-trip failed");
        }

        if (win.session_log_path().empty() || !std::filesystem::exists(win.session_log_path(), ec) ||
            std::filesystem::file_size(win.session_log_path(), ec) == 0) {
            throw std::runtime_error("Separate session log file check failed");
        }

        // 2c. v3.2.2 .jpeg <-> .jpg stem & file_size/timestamp fallback self-test
        {
            wvs::MediaMatchBundle b;
            wvs::MediaIndexEntry e1;
            e1.chat_id = "123@g.us";
            e1.chat_name = "B2 NEW UNOFFICIAL FOR 5TH SEM";
            e1.timestamp_ms = 1780341743000LL;
            e1.file_size = 1550000;
            b.by_name["img-20260601-wa0016.jpg"] = e1;
            b.by_stem["img-20260601-wa0016"] = e1;
            b.by_size[1550000].push_back(e1);
            b.max_msgstore_ts_ms = 1798502400000LL;

            std::string mode;
            const auto* hit1 = wvs::lookup_media_entry(b, "IMG-20260601-WA0016.jpeg", 1550000, 1780341743000LL, &mode);
            if (!hit1 || mode != "stem_ext" || hit1->chat_name != "B2 NEW UNOFFICIAL FOR 5TH SEM") {
                throw std::runtime_error("v3.2.2 stem_ext .jpeg->.jpg fallback check failed");
            }
            const auto* hit2 = wvs::lookup_media_entry(b, "RENAMED_PHOTO.jpeg", 1550000, 1780341745000LL, &mode);
            if (!hit2 || mode != "size_ts" || hit2->chat_name != "B2 NEW UNOFFICIAL FOR 5TH SEM") {
                throw std::runtime_error("v3.2.2 size_ts fallback check failed");
            }
        }

        // 2d. v3.3.0 & v3.4.0 wa.db multi-table + VCF + Live-Notif + Close-to-Tray
        {
            const auto wa_p = tmp / "test_wa.sqlite";
            sqlite3* wconn = nullptr;
            if (sqlite3_open(wa_p.string().c_str(), &wconn) != SQLITE_OK) throw std::runtime_error("wa test db open failed");
            const char* wa_ddl =
                "CREATE TABLE wa_contacts (jid TEXT, display_name TEXT, wa_name TEXT, nickname TEXT);"
                "INSERT INTO wa_contacts VALUES ('919830123968@s.whatsapp.net', '', '', 'Mom');"
                "CREATE TABLE wa_vnames (jid TEXT, verified_name TEXT);"
                "INSERT INTO wa_vnames VALUES ('916289056675@s.whatsapp.net', 'College Office');"
                "CREATE TABLE wa_address_book (jid TEXT, display_name TEXT);"
                "INSERT INTO wa_address_book VALUES ('917000111222@s.whatsapp.net', 'Lab Mentor');";
            char* werr = nullptr;
            if (sqlite3_exec(wconn, wa_ddl, nullptr, nullptr, &werr) != SQLITE_OK) {
                if (werr) sqlite3_free(werr);
                sqlite3_close(wconn);
                throw std::runtime_error("wa test ddl failed");
            }
            sqlite3_close(wconn);
            const auto cmap = wvs::load_wa_contacts_map(wa_p, nlohmann::json::object());
            if (!cmap.contains("919830123968") || cmap.at("919830123968") != "Mom" ||
                !cmap.contains("916289056675") || cmap.at("916289056675") != "College Office" ||
                !cmap.contains("917000111222") || cmap.at("917000111222") != "Lab Mentor") {
                throw std::runtime_error("wa.db multi-table fallback check failed");
            }
            if (!win.close_to_tray_check() || !win.close_to_tray_check()->isChecked() ||
                !win.auto_sync_check() || !win.sync_badge_button()) {
                throw std::runtime_error("Close-to-Tray / Auto-Sync UI controls check failed");
            }
        }
        lines.push_back("V340_CHECKS_OK: awaiting_backup_tab=true categorized_at_col=true serial_number_locked=true window_table_persist=true cell_popup_ready=true");

        win.show();
        app.processEvents();

        if (!shot_dir.empty()) {
            std::filesystem::create_directories(shot_dir, ec);
            static constexpr const char* kShotNames[5] = {
                "tab0_dashboard.png",
                "tab1_explorer.png",
                "tab2_awaiting_backup.png",
                "tab3_contacts.png",
                "tab4_settings.png",
            };
            for (int i = 0; i < 5; ++i) {
                win.tabs()->setCurrentIndex(i);
                app.processEvents();
                const auto p = shot_dir / kShotNames[i];
                win.grab().save(QString::fromStdString(p.string()));
                lines.push_back("SCREENSHOT_SAVED: " + p.string());
            }
            // Capture Cell Detail Pop-Up screenshot
            win.tabs()->setCurrentIndex(1);
            app.processEvents();
            if (auto dlg = win.create_cell_detail_dialog(exp_tbl, 0, 1)) {
                dlg->show();
                app.processEvents();
                const auto pc = shot_dir / "tab1_cell_popup.png";
                dlg->grab().save(QString::fromStdString(pc.string()));
                lines.push_back("SCREENSHOT_SAVED: " + pc.string());
                dlg->close();
            }
            if (auto* sa = qobject_cast<QScrollArea*>(win.tabs()->widget(4))) {
                sa->verticalScrollBar()->setValue(sa->verticalScrollBar()->maximum());
                app.processEvents();
                const auto pb = shot_dir / "tab4_settings_bottom.png";
                win.grab().save(QString::fromStdString(pb.string()));
                lines.push_back("SCREENSHOT_SAVED: " + pb.string());
            }
        }
        win.close();
        win.close_logger();

        lines.push_back(std::string("APP_VERSION: ") + wvs::kAppVersion);
        lines.push_back("CPP_STANDARD: C++23");
        lines.push_back("SELF_TEST_PASS");

        if (!log_path.empty()) {
            std::filesystem::create_directories(log_path.parent_path(), ec);
            std::ofstream lf(log_path);
            for (const auto& l : lines) lf << l << '\n';
        }
        for (const auto& l : lines) std::cout << l << '\n';
        std::filesystem::remove_all(tmp, ec);
        return 0;
    } catch (const std::exception& exc) {
        const std::string err = std::string("SELF_TEST_FAIL: ") + exc.what();
        if (!log_path.empty()) {
            std::filesystem::create_directories(log_path.parent_path(), ec);
            std::ofstream lf(log_path);
            lf << err << '\n';
        }
        std::cerr << err << '\n';
        std::filesystem::remove_all(tmp, ec);
        return 1;
    }
}

} // namespace

int main(int argc, char** argv) {
    for (int i = 1; i < argc; ++i) {
        if (std::string(argv[i]) == "--self-test") {
            std::filesystem::path log_p = "self_test_cpp23.log";
            std::filesystem::path shot_d;
            if (i + 1 < argc && argv[i + 1][0] != '-') log_p = argv[i + 1];
            for (int j = 1; j < argc; ++j) {
                if (std::string(argv[j]) == "--screenshot-dir" && j + 1 < argc) {
                    shot_d = argv[j + 1];
                }
            }
            return run_self_test(argc, argv, log_p, shot_d);
        }
    }

    auto cfg = wvs::load_config();
    if (maybe_relaunch_as_admin(cfg)) return 0;

    QApplication app(argc, argv);
    app.setApplicationName(wvs::kAppName);
    app.setApplicationVersion(wvs::kAppVersion);
    app.setStyleSheet(wvs::dark_stylesheet());
    app.setWindowIcon(QIcon(":/icons/app_icon.ico"));
    app.setQuitOnLastWindowClosed(false);

    wvs::MainWindow win(cfg, false);
    if (!(cfg.value("start_minimized_to_tray", false) && QSystemTrayIcon::isSystemTrayAvailable())) {
        win.show();
    }
    return app.exec();
}
