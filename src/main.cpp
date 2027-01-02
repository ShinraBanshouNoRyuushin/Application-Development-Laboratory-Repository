#include <atomic>
#include <chrono>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <string>
#include <thread>
#include <vector>

#include <QApplication>
#include <QColor>
#include <QHeaderView>
#include <QIcon>
#include <QImage>
#include <QPainter>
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

    QApplication app(argc, argv);
    app.setStyleSheet(wvs::dark_stylesheet());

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

        // Create real local sample files for Hover Mini-Viewer & One-Click Download verification
        const auto sample_img_path = tmp / "sample_family_photo.png";
        {
            QImage img(480, 320, QImage::Format_ARGB32);
            img.fill(QColor("#0f172a"));
            QPainter pt(&img);
            pt.setPen(Qt::NoPen);
            pt.setBrush(QColor("#059669"));
            pt.drawRoundedRect(24, 24, 432, 272, 18, 18);
            pt.setBrush(QColor("#0b1222"));
            pt.drawRoundedRect(44, 44, 392, 232, 12, 12);
            pt.setPen(QColor("#34d399"));
            pt.drawText(QRect(60, 80, 360, 160), Qt::AlignCenter, "WVS v3.5.0\nHover Mini-Viewer\nLive Preview Verification");
            pt.end();
            img.save(QString::fromStdString(sample_img_path.string()), "PNG");
        }
        const auto sample_txt_path = tmp / "phone_chat_notes.txt";
        {
            std::ofstream tf(sample_txt_path);
            tf << "WhatsApp Vault Studio v3.5.0\nSample text note for phone-number chat sub-folder verification.\n";
        }
        const auto sample_pend_path = tmp / "pending_sample.png";
        std::filesystem::copy_file(sample_img_path, sample_pend_path, std::filesystem::copy_options::overwrite_existing);

        // 2. ProtectedDatabase + Concurrent Lock-Free Stress Test + Deliberate Corruption Self-Heal
        wvs::ProtectedDatabase db(tmp / "_state");
        wvs::SyncedFileRow sample;
        sample.file_key = "drive:file_cpp23_001";
        sample.rel_path = "Family/Images/2026-12/IMG-20261230-WA0001.png";
        sample.file_name = "IMG-20261230-WA0001.png";
        sample.chat_id = "919999999999@s.whatsapp.net";
        sample.chat_name = "Family";
        sample.category = "Images";
        sample.month = "2026-12";
        sample.timestamp_ms = 1798599000000LL;
        sample.date_time = "2026-12-30 09:05:00";
        sample.size_bytes = static_cast<std::int64_t>(std::filesystem::file_size(sample_img_path, ec));
        sample.direction = "Received";
        sample.mime_type = "image/png";
        sample.caption = "Long caption sample to verify the single-click Cell Detail Pop-Up dialog displays full text cleanly without truncation.";
        sample.drive_file_id = "file_cpp23_001";
        sample.drive_md5 = "abc123md5cpp23";
        sample.drive_web_link = wvs::drive_file_web_url("file_cpp23_001");
        sample.drive_parent_id = "parent_cpp23";
        sample.local_path = sample_img_path.string();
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

        // Seed phone-number-only chat row + 2 pending items for sub-folder & Awaiting Backup verification
        wvs::SyncedFileRow phone_row;
        phone_row.file_key = "drive:file_phone_001";
        phone_row.rel_path = "919830123968/Documents/2027-01/phone_chat_notes.txt";
        phone_row.file_name = "phone_chat_notes.txt";
        phone_row.chat_id = "919830123968@s.whatsapp.net";
        phone_row.chat_name = "919830123968";
        phone_row.category = "Documents";
        phone_row.month = "2027-01";
        phone_row.timestamp_ms = 1798870000000LL;
        phone_row.date_time = "2027-01-02 13:15:00";
        phone_row.size_bytes = static_cast<std::int64_t>(std::filesystem::file_size(sample_txt_path, ec));
        phone_row.direction = "Received";
        phone_row.mime_type = "text/plain";
        phone_row.drive_file_id = "file_phone_001";
        phone_row.drive_web_link = wvs::drive_file_web_url("file_phone_001");
        phone_row.local_path = sample_txt_path.string();

        wvs::SyncedFileRow pend1;
        pend1.file_key = "drive:file_pending_001";
        pend1.rel_path = "WhatsApp Images/IMG-20270102-WA0009.png";
        pend1.file_name = "IMG-20270102-WA0009.png";
        pend1.chat_name = "_Pending_Next_Backup";
        pend1.category = "Images";
        pend1.month = "2027-01";
        pend1.timestamp_ms = 1798880000000LL;
        pend1.date_time = "2027-01-02 15:10:00";
        pend1.size_bytes = static_cast<std::int64_t>(std::filesystem::file_size(sample_pend_path, ec));
        pend1.direction = "Received";
        pend1.mime_type = "image/png";
        pend1.drive_file_id = "file_pending_001";
        pend1.drive_web_link = wvs::drive_file_web_url("file_pending_001");
        pend1.local_path = sample_pend_path.string();

        wvs::SyncedFileRow pend2 = pend1;
        pend2.file_key = "drive:file_orphaned_002";
        pend2.file_name = "2025_Pharmacognosy_Notes_Full_Semester.pdf";
        pend2.chat_name = "_Orphaned_Deleted_Message";
        pend2.category = "Documents";
        pend2.mime_type = "application/pdf";
        pend2.size_bytes = 4200000;
        pend2.drive_file_id = "file_orphaned_002";
        pend2.drive_web_link = wvs::drive_file_web_url("file_orphaned_002");
        pend2.local_path = sample_txt_path.string();

        db.upsert_synced_files_batch({phone_row, pend1, pend2});
        db.create_verified_snapshot();

        // Issue #72 Stress Test: 4 concurrent threads constructing independent ProtectedDatabase instances & reading/writing
        {
            std::atomic<int> lock_errors{0};
            std::vector<std::thread> threads;
            for (int t = 0; t < 4; ++t) {
                threads.emplace_back([&, t]() {
                    try {
                        for (int k = 0; k < 20; ++k) {
                            wvs::ProtectedDatabase cdb(tmp / "_state");
                            if (t % 2 == 0) {
                                cdb.set_meta("stress_" + std::to_string(t), std::to_string(k));
                            } else {
                                (void)cdb.query_explorer_files();
                                (void)cdb.get_stats();
                            }
                        }
                    } catch (...) {
                        ++lock_errors;
                    }
                });
            }
            for (auto& th : threads) th.join();
            if (lock_errors.load() != 0) {
                throw std::runtime_error("Concurrent SQLite stress test had " + std::to_string(lock_errors.load()) + " lock errors");
            }
            lines.push_back("SQLITE_CONCURRENCY_STRESS_OK: 4 threads x 20 ops = 0 database-is-locked errors");
        }

        // Benchmark batch contact upsert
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

        // Corrupt the SQLite file header & verify zero-data-loss self-heal
        {
            std::ofstream cf(db.db_path(), std::ios::binary | std::ios::trunc);
            for (int i = 0; i < 64; ++i) cf << "CORRUPTED_SQLITE_HEADER";
        }
        const auto heal = db.verify_and_heal();
        if (!heal.healthy || !heal.healed) {
            throw std::runtime_error("ProtectedDatabase self-heal failed: " + heal.detail);
        }
        const auto rows = db.query_explorer_files();
        if (rows.size() != 4) {
            throw std::runtime_error("Data lost after ProtectedDatabase heal: expected 4 rows, got " + std::to_string(rows.size()));
        }
        const auto pend_rows = db.query_pending_files();
        if (pend_rows.size() != 2) {
            throw std::runtime_error("Expected 2 pending rows, got " + std::to_string(pend_rows.size()));
        }
        lines.push_back("DB_GUARD_HEAL_OK: " + heal.detail);

        // 2b. One-Click Download & Sub-Folder Rule Verification (Default ./saved_files + Subfolders ON & OFF)
        {
            auto dl_cfg = wvs::default_config();
            dl_cfg["default_download_dir"] = ""; // Must default to <base_dir>/saved_files
            dl_cfg["download_create_subfolders"] = true;
            const auto def_dir = wvs::get_default_download_dir(dl_cfg, tmp);
            if (def_dir.filename().string() != "saved_files") {
                throw std::runtime_error("Default save path must be ./saved_files when blank, got: " + def_dir.string());
            }
            const auto out_named = wvs::save_vault_file_to_downloads(dl_cfg, sample, tmp);
            const auto out_phone = wvs::save_vault_file_to_downloads(dl_cfg, phone_row, tmp);
            const auto out_pend = wvs::save_vault_file_to_downloads(dl_cfg, pend1, tmp);
            if (out_named.parent_path().filename().string() != "Family" || !std::filesystem::exists(out_named)) {
                throw std::runtime_error("Named chat sub-folder download failed: " + out_named.string());
            }
            if (out_phone.parent_path().filename().string() != "919830123968" || !std::filesystem::exists(out_phone)) {
                throw std::runtime_error("Phone number sub-folder download failed: " + out_phone.string());
            }
            if (out_pend.parent_path().filename().string() != "Awaiting Backup" || !std::filesystem::exists(out_pend)) {
                throw std::runtime_error("Awaiting Backup sub-folder download failed: " + out_pend.string());
            }
            // Verify sub-folders OFF saves flat directly inside saved_files/
            dl_cfg["download_create_subfolders"] = false;
            const auto out_flat = wvs::save_vault_file_to_downloads(dl_cfg, sample, tmp);
            if (out_flat.parent_path().filename().string() != "saved_files" || !std::filesystem::exists(out_flat)) {
                throw std::runtime_error("Flat download (sub-folders OFF) failed: " + out_flat.string());
            }
            lines.push_back("DOWNLOAD_SUBFOLDER_RULES_OK: named=Family, phone=919830123968, pending=Awaiting Backup, flat=saved_files");
        }

        // 3. Offscreen Qt6 GUI + All 5 Tabs + v3.5.0 Feature Assertions + Visual Capture
        auto cfg = wvs::default_config();
        cfg["local_cache_dir"] = tmp.string();
        cfg["window_width"] = 1320;
        cfg["window_height"] = 810;
        cfg["sort_column"] = "file_name";
        cfg["sort_order"] = "asc";
        cfg["hover_preview_enabled"] = true;
        cfg["hover_preview_delay_ms"] = 350;
        cfg["hover_preview_width"] = 380;
        cfg["hover_preview_height"] = 340;
        cfg["column_order"] = nlohmann::json::array({"serial_number", "chat_name", "file_name", "category", "date_time", "synced_from_pending_at"});

        wvs::MainWindow win(cfg, true);
        if (win.tabs()->count() != 5) {
            throw std::runtime_error("Expected 5 tabs in MainWindow, got " + std::to_string(win.tabs()->count()));
        }
        if (!win.tabs()->tabText(2).startsWith("Awaiting Backup")) {
            throw std::runtime_error("Tab 2 must be Awaiting Backup");
        }
        if (win.width() != 1320 || win.height() != 810) {
            throw std::runtime_error("Window dimension restore failed");
        }
        auto* exp_tbl = win.explorer_table();
        auto* pend_tbl = win.pending_table();
        if (!exp_tbl || !pend_tbl) throw std::runtime_error("Explorer or Pending table null");
        if (exp_tbl->horizontalHeaderItem(0)->text() != "Serial number" ||
            pend_tbl->horizontalHeaderItem(0)->text() != "Serial number") {
            throw std::runtime_error("Locked column 0 header must be 'Serial number'");
        }
        if (exp_tbl->horizontalHeader()->isFirstSectionMovable() ||
            exp_tbl->horizontalHeader()->visualIndex(0) != 0) {
            throw std::runtime_error("Serial number column must stay locked at visual index 0");
        }
        if (exp_tbl->rowCount() != 4 || pend_tbl->rowCount() != 2) {
            throw std::runtime_error("Row count mismatch");
        }

        // Verify v3.5.0 Settings controls exist and loaded configured values
        if (!win.hover_enabled_check() || !win.hover_enabled_check()->isChecked() ||
            !win.hover_delay_spin() || win.hover_delay_spin()->value() != 350 ||
            !win.hover_width_spin() || win.hover_width_spin()->value() != 380 ||
            !win.hover_height_spin() || win.hover_height_spin()->value() != 340 ||
            !win.download_dir_edit() || !win.download_subfolders_check() || !win.download_subfolders_check()->isChecked()) {
            throw std::runtime_error("v3.5.0 Settings controls verification failed");
        }

        win.show();
        app.processEvents();

        // Verify conditional Download button & Windows Explorer selection semantics in Vault Explorer
        win.tabs()->setCurrentIndex(1);
        app.processEvents();
        if (!win.download_button() || win.download_button()->isVisible()) {
            throw std::runtime_error("Download button must be hidden when 0 items are selected");
        }
        win.apply_explorer_selection_click(false, 0, Qt::NoModifier, true); // Direct checkbox click
        if (win.checked_count_in_view(false) != 1 || !win.download_button()->isVisible() ||
            win.download_button()->text() != "Download (1)") {
            throw std::runtime_error("Direct checkbox selection did not spawn Download (1)");
        }
        win.apply_explorer_selection_click(false, 2, Qt::ControlModifier, false); // Ctrl+Click row 2
        if (win.checked_count_in_view(false) != 2 || win.download_button()->text() != "Download (2)") {
            throw std::runtime_error("Ctrl+Click multi-selection failed");
        }
        win.apply_explorer_selection_click(false, 0, Qt::ShiftModifier, false); // Shift+Click range 2..0 -> 3 items
        if (win.checked_count_in_view(false) != 3 || win.download_button()->text() != "Download (3)") {
            throw std::runtime_error("Shift+Click range selection failed");
        }
        win.select_all_in_view(false); // Ctrl+A -> 4 items
        if (win.checked_count_in_view(false) != 4 || win.download_button()->text() != "Download (4)") {
            throw std::runtime_error("Ctrl+A select-all failed");
        }

        // Capture screenshots
        if (!shot_dir.empty()) {
            std::filesystem::create_directories(shot_dir, ec);

            // Capture Vault Explorer with checked rows & visible top-bar Download (4) button!
            app.processEvents();
            const auto p_sel = shot_dir / "tab1_explorer_selected_download.png";
            win.grab().save(QString::fromStdString(p_sel.string()));
            lines.push_back("SCREENSHOT_SAVED: " + p_sel.string());

            // Clear selection -> verify Download button disappears
            win.clear_selection_in_view(false);
            app.processEvents();
            if (win.download_button()->isVisible()) {
                throw std::runtime_error("Download button must hide after clearing selection");
            }

            // Verify Hover Mini-Viewer popup on Vault Explorer image row
            int img_row = 0;
            bool found_img = false;
            for (int r = 0; r < exp_tbl->rowCount() && !found_img; ++r) {
                for (int c = 0; c < exp_tbl->columnCount(); ++c) {
                    if (exp_tbl->item(r, c) && exp_tbl->item(r, c)->text() == "IMG-20261230-WA0001.png") {
                        img_row = r;
                        found_img = true;
                        break;
                    }
                }
            }
            win.trigger_hover_preview_now(false, img_row, win.mapToGlobal(QPoint(520, 260)));
            app.processEvents();
            if (!win.hover_viewer() || !win.hover_viewer()->isVisible() ||
                win.hover_viewer()->width() != 380 || win.hover_viewer()->height() != 340) {
                throw std::runtime_error("Hover Mini-Viewer failed to spawn with configured 380x340 dimensions");
            }
            const auto p_hv = shot_dir / "tab1_hover_miniviewer.png";
            win.hover_viewer()->grab().save(QString::fromStdString(p_hv.string()));
            lines.push_back("SCREENSHOT_SAVED: " + p_hv.string());
            win.hide_hover_preview();

            // Verify Awaiting Backup selection & conditional Download button + screenshot
            win.tabs()->setCurrentIndex(2);
            app.processEvents();
            if (win.download_button()->isVisible()) {
                throw std::runtime_error("Download button must be hidden on Awaiting Backup when 0 selected");
            }
            win.apply_explorer_selection_click(true, 0, Qt::NoModifier, true);
            win.apply_explorer_selection_click(true, 1, Qt::ShiftModifier, false);
            app.processEvents();
            if (win.checked_count_in_view(true) != 2 || !win.download_button()->isVisible() ||
                win.download_button()->text() != "Download (2)") {
                throw std::runtime_error("Awaiting Backup checkbox/Shift selection failed");
            }
            const auto p_pend_sel = shot_dir / "tab2_awaiting_selected_download.png";
            win.grab().save(QString::fromStdString(p_pend_sel.string()));
            lines.push_back("SCREENSHOT_SAVED: " + p_pend_sel.string());
            win.clear_selection_in_view(true);

            // Capture all 5 standard tabs cleanly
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
            // Capture Settings scrolled to Hover Mini-Viewer & One-Click Download section
            if (auto* sa = qobject_cast<QScrollArea*>(win.tabs()->widget(4))) {
                sa->verticalScrollBar()->setValue(sa->verticalScrollBar()->maximum() / 2);
                app.processEvents();
                const auto pm = shot_dir / "tab4_settings_v350_ux.png";
                win.grab().save(QString::fromStdString(pm.string()));
                lines.push_back("SCREENSHOT_SAVED: " + pm.string());
            }
        }

        lines.push_back("V350_CHECKS_OK: hover_miniviewer=true explorer_checkbox_ctrl_shift=true conditional_download_btn=true default_saved_files=true subfolder_rules=true sqlite_lock_free=true");

        const auto live_log_src = win.session_log_path();
        win.close();
        win.close_logger();

        // Audit live session log from this run: must have 0 [ERROR] and 0 [WARN]
        if (live_log_src.empty() || !std::filesystem::exists(live_log_src, ec)) {
            throw std::runtime_error("Session log file missing after run");
        }
        int err_cnt = 0;
        int warn_cnt = 0;
        {
            std::ifstream lf(live_log_src);
            std::string l;
            while (std::getline(lf, l)) {
                if (l.find("[ERROR]") != std::string::npos) ++err_cnt;
                if (l.find("[WARN]") != std::string::npos) ++warn_cnt;
            }
        }
        if (!log_path.empty()) {
            const auto out_live_log = log_path.parent_path() / "live_vm_session.log";
            std::filesystem::create_directories(out_live_log.parent_path(), ec);
            std::filesystem::copy_file(live_log_src, out_live_log, std::filesystem::copy_options::overwrite_existing, ec);
            lines.push_back("LIVE_VM_LOG_EXPORTED: " + out_live_log.string());
        }
        if (err_cnt > 0 || warn_cnt > 0) {
            throw std::runtime_error("Live VM session log not 100% sanitized: errors=" +
                                     std::to_string(err_cnt) + ", warns=" + std::to_string(warn_cnt));
        }
        lines.push_back("LIVE_VM_LOG_SANITIZED_OK: errors=0 warns=0");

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
