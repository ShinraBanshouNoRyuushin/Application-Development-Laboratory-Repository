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

        // 2. ProtectedDatabase + Deliberate Corruption + Zero-Data-Loss Self-Heal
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
        sample.drive_file_id = "file_cpp23_001";
        sample.drive_md5 = "abc123md5cpp23";
        sample.drive_web_link = wvs::drive_file_web_url("file_cpp23_001");
        sample.drive_parent_id = "parent_cpp23";
        db.upsert_synced_file(sample);
        db.create_verified_snapshot();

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
        if (rows.size() != 1 || rows[0].drive_file_id != "file_cpp23_001") {
            throw std::runtime_error("Data lost after ProtectedDatabase heal");
        }
        lines.push_back("DB_GUARD_HEAL_OK: " + heal.detail);

        // 2b. Legacy v2.x vault_index.sqlite Migration Test (missing month, file_key, drive_file_id, etc.)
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
            lines.push_back("LEGACY_V2_MIGRATION_OK: preserved legacy row + upserted v3 row (2 total)");
        }

        // 3. Offscreen Qt6 GUI + All 4 Tabs + Anti-Cutoff SpinBox Check + Multi-Tab Visual Capture
        QApplication app(argc, argv);
        app.setStyleSheet(wvs::dark_stylesheet());
        auto cfg = wvs::default_config();
        cfg["local_cache_dir"] = tmp.string();

        wvs::MainWindow win(cfg, true);
        if (win.tabs()->count() != 4) {
            throw std::runtime_error("Expected 4 tabs in MainWindow");
        }
        if (win.interval_spin()->minimumHeight() < 30 || win.workers_spin()->minimumHeight() < 30) {
            throw std::runtime_error("SpinBox anti-cutoff height check failed");
        }
        if (!win.log_level_combo() || win.log_level_combo()->count() != 5) {
            throw std::runtime_error("Log Level chooser check failed");
        }
        if (!win.explorer_table() || !win.explorer_table()->horizontalHeader()->sectionsMovable()) {
            throw std::runtime_error("Draggable Vault Explorer columns check failed");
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
        lines.push_back("V322_CHECKS_OK: stem_ext_fallback=true size_ts_fallback=true separate_log_file=true draggable_columns=true");

        // 2d. v3.3.0 Checks: wa.db multi-table (nickname/wa_vnames), VCF/CSV import, live-notif correlation, Close-to-Tray & Auto-Sync UI
        {
            // (a) wa.db fallback columns (nickname + wa_vnames)
            const auto wa_p = tmp / "test_wa.sqlite";
            sqlite3* wconn = nullptr;
            if (sqlite3_open(wa_p.string().c_str(), &wconn) != SQLITE_OK) throw std::runtime_error("wa test db open failed");
            const char* wa_ddl =
                "CREATE TABLE wa_contacts (jid TEXT, display_name TEXT, wa_name TEXT, nickname TEXT);"
                "INSERT INTO wa_contacts VALUES ('919830123968@s.whatsapp.net', '', '', 'Mom');"
                "CREATE TABLE wa_vnames (jid TEXT, verified_name TEXT);"
                "INSERT INTO wa_vnames VALUES ('916289056675@s.whatsapp.net', 'College Office');";
            char* werr = nullptr;
            if (sqlite3_exec(wconn, wa_ddl, nullptr, nullptr, &werr) != SQLITE_OK) {
                if (werr) sqlite3_free(werr);
                sqlite3_close(wconn);
                throw std::runtime_error("wa test ddl failed");
            }
            sqlite3_close(wconn);
            const auto cmap = wvs::load_wa_contacts_map(wa_p, nlohmann::json::object());
            if (!cmap.contains("919830123968") || cmap.at("919830123968") != "Mom" ||
                !cmap.contains("916289056675") || cmap.at("916289056675") != "College Office") {
                throw std::runtime_error("v3.3.0 wa.db nickname/wa_vnames fallback check failed");
            }

            // (b) VCF & CSV contact import
            const auto vcf_p = tmp / "contacts.vcf";
            {
                std::ofstream vf(vcf_p);
                vf << "BEGIN:VCARD\nVERSION:3.0\nFN:Rahul Sen\nTEL;TYPE=CELL:+91 76768-91678\nEND:VCARD\n";
            }
            const auto parsed_vcf = wvs::parse_contacts_file(vcf_p);
            if (!parsed_vcf.contains("917676891678") || parsed_vcf.at("917676891678") != "Rahul Sen") {
                throw std::runtime_error("v3.3.0 VCF contact import check failed");
            }

            // (c) Real-time Android Notification Event Log correlation (wvs_notif_events.jsonl)
            const auto nf_p = tmp / "wvs_notif_events.jsonl";
            {
                std::ofstream nf(nf_p);
                nf << R"({"ts_ms":1798761500000,"chat":"TIU-STUDENTS","sender":"Rahul","category":"Videos","text":"🎥 Video"})" << "\n";
            }
            const auto nevs = wvs::load_notif_events_file(nf_p);
            const auto* nhit = wvs::match_notif_event(nevs, "Videos", 1798761545000LL, "VID-20270101-WA0001.mp4");
            if (!nhit || nhit->chat_name != "TIU-STUDENTS") {
                throw std::runtime_error("v3.3.0 live notification event correlation check failed");
            }

            // (d) Close-to-Tray & Auto-Sync Settings UI controls
            if (!win.close_to_tray_check() || !win.close_to_tray_check()->isChecked() ||
                !win.auto_sync_check() || !win.sync_badge_button()) {
                throw std::runtime_error("v3.3.0 Close-to-Tray / Auto-Sync UI controls check failed");
            }
        }
        lines.push_back("V330_CHECKS_OK: wa_multitable=true vcf_import=true live_notif_correlator=true close_to_tray_ui=true");
        win.show();
        app.processEvents();

        if (!shot_dir.empty()) {
            std::filesystem::create_directories(shot_dir, ec);
            static constexpr const char* kShotNames[4] = {
                "tab0_dashboard.png",
                "tab1_explorer.png",
                "tab2_contacts.png",
                "tab3_settings.png",
            };
            for (int i = 0; i < 4; ++i) {
                win.tabs()->setCurrentIndex(i);
                app.processEvents();
                const auto p = shot_dir / kShotNames[i];
                win.grab().save(QString::fromStdString(p.string()));
                lines.push_back("SCREENSHOT_SAVED: " + p.string());
            }
            if (auto* sa = qobject_cast<QScrollArea*>(win.tabs()->widget(3))) {
                sa->verticalScrollBar()->setValue(sa->verticalScrollBar()->maximum());
                app.processEvents();
                const auto pb = shot_dir / "tab3_settings_bottom.png";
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
