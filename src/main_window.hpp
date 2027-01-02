#pragma once

#include <atomic>
#include <filesystem>
#include <memory>
#include <mutex>
#include <set>
#include <string>
#include <utility>
#include <vector>

#include <QAction>
#include <QCheckBox>
#include <QComboBox>
#include <QDateTime>
#include <QDialog>
#include <QFrame>
#include <QIcon>
#include <QLabel>
#include <QLineEdit>
#include <QListWidget>
#include <QMainWindow>
#include <QProgressBar>
#include <QPushButton>
#include <QSpinBox>
#include <QSplitter>
#include <QSystemTrayIcon>
#include <QTabWidget>
#include <QTableWidget>
#include <QTextEdit>
#include <QThread>
#include <QTimer>

#include <nlohmann/json.hpp>

#include "db_guard.hpp"
#include "trace_logger.hpp"
#include "vault_engine.hpp"

namespace wvs {

inline constexpr const char* kAppName = "WhatsApp Vault Studio";
inline constexpr const char* kAppVersion = "3.4.0-cpp23";

const char* dark_stylesheet();
QString format_bytes_q(std::int64_t bytes);
QString format_eta_q(double seconds);

class StatCard : public QFrame {
    Q_OBJECT
public:
    StatCard(const QString& title, const QString& value, const QString& accent, QWidget* parent = nullptr);
    void set_value(const QString& value);

private:
    QLabel* v_lbl_ = nullptr;
};

class CellDetailDialog : public QDialog {
    Q_OBJECT
public:
    CellDetailDialog(const QString& column_name,
                     const QString& file_name,
                     const QString& full_value,
                     QWidget* parent = nullptr);
};

class DriveFolderPickerDialog : public QDialog {
    Q_OBJECT
public:
    DriveFolderPickerDialog(const nlohmann::json& cfg, const QString& title, QWidget* parent = nullptr);
    std::string selected_id() const { return selected_id_; }
    std::string selected_name() const { return selected_name_; }

private:
    void load_current();
    void go_up();
    void open_item(QListWidgetItem* item);
    void accept_selection();

    nlohmann::json cfg_;
    std::vector<std::pair<std::string, std::string>> stack_;
    std::string selected_id_;
    std::string selected_name_;
    QPushButton* up_btn_ = nullptr;
    QLabel* path_lbl_ = nullptr;
    QListWidget* folder_list_ = nullptr;
};

struct ExplorerView {
    std::string cfg_prefix;
    bool pending_only = false;
    QWidget* container = nullptr;
    QLineEdit* chat_filter = nullptr;
    QLineEdit* global_search = nullptr;
    QListWidget* chat_list = nullptr;
    QTableWidget* table = nullptr;
    QSplitter* splitter = nullptr;
    std::vector<std::pair<std::string, int>> buckets;
    std::vector<SyncedFileRow> rows;
    bool restoring_layout = false;
};

class MainWindow : public QMainWindow {
    Q_OBJECT
public:
    explicit MainWindow(nlohmann::json cfg, bool self_test_mode = false, QWidget* parent = nullptr);
    ~MainWindow() override;

    QTabWidget* tabs() const { return tabs_; }
    QSpinBox* interval_spin() const { return sp_interval_; }
    QSpinBox* workers_spin() const { return sp_workers_; }
    QComboBox* log_level_combo() const { return cmb_log_level_; }
    QTableWidget* explorer_table() const { return explorer_view_.table; }
    QTableWidget* pending_table() const { return pending_view_.table; }
    QCheckBox* close_to_tray_check() const { return chk_close_to_tray_; }
    QCheckBox* auto_sync_check() const { return chk_auto_sync_; }
    QPushButton* sync_badge_button() const { return sync_badge_; }
    const nlohmann::json& current_config() const { return cfg_; }
    void save_ui_state_now();
    std::unique_ptr<CellDetailDialog> create_cell_detail_dialog(QTableWidget* table, int row_idx, int col_idx);
    void close_logger();
    const std::filesystem::path& session_log_path() const { return session_log_path_; }

signals:
    void log_emitted(const QString& level, const QString& msg);
    void sync_progress_emitted(int done, int total, const QString& msg, double eta_sec);
    void sync_finished_emitted(bool cancelled, int copied, int skipped, int errors);
    void sync_failed_emitted(const QString& err);
    void refile_finished_emitted(int moved);
    void refile_failed_emitted(const QString& err);
    void auth_finished_emitted(const QString& email);
    void auth_failed_emitted(const QString& err);
    void preview_ready_emitted(const QString& drive_file_id, const QString& path);
    void preview_failed_emitted(const QString& drive_file_id, const QString& err);

protected:
    void closeEvent(QCloseEvent* event) override;
    void resizeEvent(QResizeEvent* event) override;
    void moveEvent(QMoveEvent* event) override;

private:
    void build_ui();
    void restore_window_geometry();
    void schedule_ui_state_save();
    void setup_tray();
    void restore_from_tray();
    void quit_application();
    void apply_auto_sync_schedule(bool reset_countdown = true);
    void update_sync_countdown();
    QWidget* build_dashboard_tab();
    QWidget* build_explorer_view(ExplorerView& view,
                                 const QString& filter_placeholder,
                                 const QString& search_placeholder,
                                 const QString& tip_text);
    QWidget* build_contacts_tab();
    QWidget* build_settings_tab();

    void append_log(const QString& level, const QString& msg);
    void validate_key_indicator();
    void update_cloud_badge();
    void refresh_dashboard_stats();

    void apply_view_layout(ExplorerView& view);
    void save_view_layout(ExplorerView& view, bool write_disk = true);
    void renumber_serial_column(QTableWidget* table);
    void refresh_view(ExplorerView& view);
    void refresh_all_explorers();
    void filter_view_bucket_list(ExplorerView& view);
    void populate_view_table(ExplorerView& view);
    void view_header_menu(ExplorerView& view, const QPoint& pos);
    void view_row_menu(ExplorerView& view, const QPoint& pos);
    void handle_cell_single_click(ExplorerView& view, int row_idx, int col_idx);
    void show_cell_detail_popup(QTableWidget* table, int row_idx, int col_idx);
    void open_view_row_default(ExplorerView& view, int row_idx, int col_idx);
    void open_explorer_row_local(const SyncedFileRow& row);
    void export_view_csv(ExplorerView& view);
    void assign_row_to_chat(const SyncedFileRow& row);
    void refresh_contacts();
    void save_contact_overrides();
    void import_contacts_file();

    void import_client_secret_json();
    void import_config_json();
    void browse_local_cache();
    void browse_drive_folder();
    void authorize_gdrive();
    void disconnect_gdrive();
    void verify_and_heal_db();
    void save_settings_from_ui(bool silent = false, bool reset_timer = true);

    void start_sync();
    void start_recategorize();
    void stop_sync();

    nlohmann::json cfg_;
    bool self_test_mode_ = false;
    bool ui_initialized_ = false;
    std::atomic<bool> stop_flag_{false};
    std::atomic<bool> worker_running_{false};
    std::filesystem::path session_log_path_;
    std::unique_ptr<TraceLogger> logger_;
    QIcon app_icon_;
    bool really_quit_ = false;
    bool tray_notice_shown_ = false;
    QDateTime next_sync_at_;
    QSystemTrayIcon* tray_ = nullptr;
    QAction* tray_auto_sync_act_ = nullptr;
    QTimer* auto_sync_timer_ = nullptr;
    QTimer* countdown_timer_ = nullptr;
    QTimer* ui_state_save_timer_ = nullptr;
    QTimer* cell_click_timer_ = nullptr;
    QTableWidget* pending_click_table_ = nullptr;
    int pending_click_row_ = -1;
    int pending_click_col_ = -1;
    std::mutex preview_mu_;
    std::set<std::string> inflight_previews_;

    QPushButton* sync_badge_ = nullptr;
    QLabel* cloud_badge_ = nullptr;
    QTabWidget* tabs_ = nullptr;
    QWidget* dashboard_tab_ = nullptr;
    QWidget* explorer_tab_ = nullptr;
    QWidget* pending_tab_ = nullptr;
    QWidget* contacts_tab_ = nullptr;
    QWidget* settings_tab_ = nullptr;

    // Dashboard
    StatCard* card_files_ = nullptr;
    StatCard* card_chats_ = nullptr;
    StatCard* card_pending_ = nullptr;
    StatCard* card_size_ = nullptr;
    StatCard* card_db_ = nullptr;
    QPushButton* btn_sync_ = nullptr;
    QPushButton* btn_refile_ = nullptr;
    QPushButton* btn_stop_ = nullptr;
    QProgressBar* progress_bar_ = nullptr;
    QLabel* eta_label_ = nullptr;
    QLabel* status_lbl_ = nullptr;
    QTextEdit* log_box_ = nullptr;

    // Vault Explorer & Awaiting Backup (1:1 parity)
    ExplorerView explorer_view_;
    ExplorerView pending_view_;

    // Contacts
    QLineEdit* contact_search_ = nullptr;
    QTableWidget* contacts_table_ = nullptr;

    // Settings
    QLineEdit* ed_client_id_ = nullptr;
    QLineEdit* ed_client_secret_ = nullptr;
    QPushButton* btn_authorize_ = nullptr;
    QPushButton* btn_disconnect_ = nullptr;
    QLabel* auth_status_lbl_ = nullptr;
    QLineEdit* ed_src_folder_ = nullptr;
    QLineEdit* ed_cache_dir_ = nullptr;
    QLineEdit* ed_key_hex_ = nullptr;
    QLabel* key_valid_lbl_ = nullptr;
    QCheckBox* chk_media_ = nullptr;
    QCheckBox* chk_dbs_ = nullptr;
    QCheckBox* chk_wa_ = nullptr;
    QCheckBox* chk_sent_ = nullptr;
    QCheckBox* chk_stickers_ = nullptr;
    QCheckBox* chk_refile_ = nullptr;
    QCheckBox* chk_close_to_tray_ = nullptr;
    QCheckBox* chk_start_minimized_ = nullptr;
    QCheckBox* chk_tray_notify_ = nullptr;
    QCheckBox* chk_auto_sync_ = nullptr;
    QCheckBox* chk_admin_ = nullptr;
    QLabel* settings_sync_status_lbl_ = nullptr;
    QSpinBox* sp_interval_ = nullptr;
    QSpinBox* sp_workers_ = nullptr;
    QComboBox* cmb_log_level_ = nullptr;
};

} // namespace wvs
