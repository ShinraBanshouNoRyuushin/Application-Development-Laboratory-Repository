#include "main_window.hpp"

#include <algorithm>
#include <array>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <set>
#include <sstream>
#include <thread>

#include <QAbstractItemView>
#include <QAction>
#include <QApplication>
#include <QClipboard>
#include <QCloseEvent>
#include <QDateTime>
#include <QDesktopServices>
#include <QDialogButtonBox>
#include <QFileDialog>
#include <QGridLayout>
#include <QGroupBox>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QInputDialog>
#include <QMenu>
#include <QMessageBox>
#include <QScrollArea>
#include <QSplitter>
#include <QUrl>
#include <QVBoxLayout>

#include "gdrive_client.hpp"

namespace wvs {

namespace {

struct ColumnDef {
    const char* key;
    const char* label;
};

constexpr std::array<ColumnDef, 14> kExplorerColumns = {{
    {"file_name", "File Name"},
    {"chat_name", "Chat / Group"},
    {"category", "Category"},
    {"date_time", "Date & Time"},
    {"month", "Month"},
    {"size_bytes", "Size"},
    {"direction", "Direction"},
    {"sender_jid", "Sender JID"},
    {"mime_type", "MIME Type"},
    {"caption", "Caption"},
    {"message_id", "Message ID"},
    {"duration_sec", "Duration (s)"},
    {"dimensions", "Dimensions"},
    {"drive_file_id", "Drive File ID"},
}};

class SortableTableItem : public QTableWidgetItem {
public:
    SortableTableItem(const QString& text, std::int64_t num_key, bool is_num)
        : QTableWidgetItem(text), num_key_(num_key), is_num_(is_num), str_key_(text.toLower()) {}

    bool operator<(const QTableWidgetItem& other) const override {
        if (const auto* o = dynamic_cast<const SortableTableItem*>(&other)) {
            if (is_num_ && o->is_num_) return num_key_ < o->num_key_;
            return str_key_ < o->str_key_;
        }
        return QTableWidgetItem::operator<(other);
    }

private:
    std::int64_t num_key_ = 0;
    bool is_num_ = false;
    QString str_key_;
};

std::string csv_escape(const std::string& s) {
    if (s.find_first_of(",\"\r\n") == std::string::npos) return s;
    std::string out = "\"";
    for (char c : s) {
        if (c == '"') out += "\"\"";
        else out.push_back(c);
    }
    out.push_back('"');
    return out;
}

} // namespace

const char* dark_stylesheet() {
    return R"QSS(
QMainWindow, QDialog, QWidget {
    background-color: #0b1120;
    color: #e2e8f0;
    font-family: "Segoe UI", "Inter", sans-serif;
    font-size: 13px;
}
QTabWidget::pane {
    border: 1px solid #1e293b;
    border-radius: 8px;
    background-color: #0f172a;
    padding: 8px;
}
QTabBar::tab {
    background-color: #111827;
    color: #94a3b8;
    border: 1px solid #1e293b;
    border-bottom: none;
    border-top-left-radius: 7px;
    border-top-right-radius: 7px;
    padding: 9px 18px;
    margin-right: 4px;
    font-weight: 600;
}
QTabBar::tab:selected {
    background-color: #0f172a;
    color: #10b981;
    border-color: #10b981;
}
QTabBar::tab:hover:!selected {
    background-color: #1e293b;
    color: #f1f5f9;
}
QGroupBox {
    border: 1px solid #1e293b;
    border-radius: 8px;
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
    font-weight: 600;
    color: #34d399;
    background-color: #0d1526;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
}
QLineEdit, QSpinBox, QComboBox, QTextEdit {
    background-color: #0b1222;
    color: #f8fafc;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 6px 10px;
    min-height: 22px;
    selection-background-color: #10b981;
}
QSpinBox {
    min-height: 30px;
    min-width: 96px;
    padding: 4px 10px;
}
QComboBox {
    min-height: 30px;
    min-width: 110px;
    padding: 4px 10px;
}
QComboBox QAbstractItemView {
    background-color: #0b1222;
    color: #f8fafc;
    border: 1px solid #334155;
    selection-background-color: #10b981;
    selection-color: #ffffff;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus {
    border: 1px solid #10b981;
}
QPushButton {
    background-color: #1e293b;
    color: #f8fafc;
    border: 1px solid #334155;
    border-radius: 6px;
    padding: 7px 14px;
    font-weight: 600;
    min-height: 20px;
}
QPushButton:hover {
    background-color: #273549;
    border-color: #10b981;
}
QPushButton:pressed {
    background-color: #0f172a;
}
QPushButton#PrimaryBtn {
    background-color: #059669;
    border-color: #10b981;
    color: #ffffff;
}
QPushButton#PrimaryBtn:hover {
    background-color: #10b981;
}
QPushButton#DangerBtn {
    background-color: #991b1b;
    border-color: #ef4444;
    color: #ffffff;
}
QPushButton#DangerBtn:hover {
    background-color: #dc2626;
}
QTableWidget, QListWidget {
    background-color: #0b1222;
    alternate-background-color: #0f182c;
    border: 1px solid #1e293b;
    border-radius: 6px;
    gridline-color: #1e293b;
    outline: none;
}
QListWidget::item {
    padding: 6px 10px;
    border-radius: 5px;
    margin: 2px 4px;
}
QListWidget::item:selected {
    background-color: #112a23;
    border: 1px solid #10b981;
    color: #f8fafc;
}
QListWidget::item:hover:!selected {
    background-color: #162238;
}
QTableWidget::item:selected {
    background-color: #112a23;
    color: #f8fafc;
}
QHeaderView::section {
    background-color: #131f35;
    color: #cbd5e1;
    border: none;
    border-right: 1px solid #1e293b;
    border-bottom: 1px solid #1e293b;
    padding: 7px 10px;
    font-weight: 600;
}
QProgressBar {
    background-color: #111827;
    border: 1px solid #1e293b;
    border-radius: 7px;
    text-align: center;
    color: #f8fafc;
    font-weight: 600;
    min-height: 22px;
}
QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #059669, stop:1 #34d399);
    border-radius: 6px;
}
QCheckBox {
    spacing: 8px;
    color: #e2e8f0;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1px solid #475569;
    background-color: #0b1222;
}
QCheckBox::indicator:checked {
    background-color: #10b981;
    border-color: #34d399;
}
QScrollBar:vertical {
    background: #0b1222;
    width: 10px;
    margin: 2px;
    border-radius: 5px;
}
QScrollBar::handle:vertical {
    background: #334155;
    min-height: 30px;
    border-radius: 5px;
}
QScrollBar::handle:vertical:hover {
    background: #10b981;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
QScrollBar:horizontal {
    background: #0b1222;
    height: 10px;
    margin: 2px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal {
    background: #334155;
    min-width: 30px;
    border-radius: 5px;
}
QScrollBar::handle:horizontal:hover {
    background: #10b981;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0px;
}
)QSS";
}

QString format_bytes_q(std::int64_t bytes) {
    double n = static_cast<double>(std::max<std::int64_t>(0, bytes));
    static constexpr const char* kUnits[] = {"B", "KB", "MB", "GB", "TB"};
    int u = 0;
    while (n >= 1024.0 && u < 4) {
        n /= 1024.0;
        ++u;
    }
    if (u == 0) return QString("%1 B").arg(static_cast<qlonglong>(bytes));
    return QString("%1 %2").arg(n, 0, 'f', 2).arg(kUnits[u]);
}

QString format_eta_q(double seconds) {
    const int s = std::max(0, static_cast<int>(std::llround(seconds)));
    if (s < 60) return QString("%1s").arg(s);
    const int m = s / 60;
    const int sec = s % 60;
    if (m < 60) return QString("%1m %2s").arg(m).arg(sec, 2, 10, QChar('0'));
    const int h = m / 60;
    return QString("%1h %2m").arg(h).arg(m % 60, 2, 10, QChar('0'));
}

StatCard::StatCard(const QString& title, const QString& value, const QString& accent, QWidget* parent)
    : QFrame(parent) {
    setStyleSheet(QString(
        "QFrame { background-color: #111c33; border: 1px solid #1e293b; border-left: 4px solid %1; border-radius: 8px; padding: 10px; }")
                      .arg(accent));
    auto* lay = new QVBoxLayout(this);
    lay->setContentsMargins(10, 8, 10, 8);
    auto* t_lbl = new QLabel(title, this);
    t_lbl->setStyleSheet("color: #94a3b8; font-size: 12px; font-weight: 600; border: none;");
    v_lbl_ = new QLabel(value, this);
    v_lbl_->setStyleSheet("color: #f8fafc; font-size: 20px; font-weight: 700; border: none;");
    lay->addWidget(t_lbl);
    lay->addWidget(v_lbl_);
}

void StatCard::set_value(const QString& value) {
    v_lbl_->setText(value);
}

DriveFolderPickerDialog::DriveFolderPickerDialog(const nlohmann::json& cfg, const QString& title, QWidget* parent)
    : QDialog(parent), cfg_(cfg), stack_({{"root", "My Drive"}}) {
    setWindowTitle(title);
    resize(560, 440);
    auto* lay = new QVBoxLayout(this);
    auto* top = new QHBoxLayout();
    up_btn_ = new QPushButton("Up", this);
    connect(up_btn_, &QPushButton::clicked, this, &DriveFolderPickerDialog::go_up);
    path_lbl_ = new QLabel("My Drive", this);
    path_lbl_->setStyleSheet("font-weight: 600; color: #34d399;");
    top->addWidget(up_btn_);
    top->addWidget(path_lbl_, 1);
    lay->addLayout(top);

    folder_list_ = new QListWidget(this);
    connect(folder_list_, &QListWidget::itemDoubleClicked, this, &DriveFolderPickerDialog::open_item);
    lay->addWidget(folder_list_, 1);

    auto* btns = new QDialogButtonBox(QDialogButtonBox::Ok | QDialogButtonBox::Cancel, this);
    connect(btns, &QDialogButtonBox::accepted, this, &DriveFolderPickerDialog::accept_selection);
    connect(btns, &QDialogButtonBox::rejected, this, &QDialog::reject);
    lay->addWidget(btns);
    load_current();
}

void DriveFolderPickerDialog::load_current() {
    QStringList parts;
    for (const auto& [_, nm] : stack_) parts << QString::fromStdString(nm);
    path_lbl_->setText(parts.join(" / "));
    up_btn_->setEnabled(stack_.size() > 1);
    folder_list_->clear();
    try {
        auto client = build_gdrive_client(cfg_);
        const auto children = client.list_children(stack_.back().first, true);
        for (const auto& ch : children) {
            auto* it = new QListWidgetItem(QString::fromStdString(ch.name), folder_list_);
            it->setData(Qt::UserRole, QString::fromStdString(ch.id));
        }
    } catch (const std::exception& exc) {
        QMessageBox::warning(this, "Google Drive Error", QString::fromUtf8(exc.what()));
    }
}

void DriveFolderPickerDialog::go_up() {
    if (stack_.size() > 1) {
        stack_.pop_back();
        load_current();
    }
}

void DriveFolderPickerDialog::open_item(QListWidgetItem* item) {
    if (!item) return;
    const std::string fid = item->data(Qt::UserRole).toString().toStdString();
    if (!fid.empty()) {
        stack_.emplace_back(fid, item->text().toStdString());
        load_current();
    }
}

void DriveFolderPickerDialog::accept_selection() {
    if (auto* cur = folder_list_->currentItem()) {
        selected_id_ = cur->data(Qt::UserRole).toString().toStdString();
        selected_name_ = cur->text().toStdString();
    } else {
        selected_id_ = stack_.back().first;
        selected_name_ = stack_.back().second;
    }
    accept();
}

MainWindow::MainWindow(nlohmann::json cfg, bool self_test_mode, QWidget* parent)
    : QMainWindow(parent), cfg_(std::move(cfg)), self_test_mode_(self_test_mode) {
    const auto logs_dir = (self_test_mode_ ? get_local_cache_dir(cfg_) : get_app_base_dir()) / "logs";
    std::error_code lec;
    std::filesystem::create_directories(logs_dir, lec);
    const QString ts_tag = QDateTime::currentDateTime().toString("yyyyMMdd_HHmmss");
    session_log_path_ = logs_dir / ("wvs_" + ts_tag.toStdString() + ".log");
    const LogLevel init_lvl = parse_log_level(cfg_.value("log_level", "INFO"));
    logger_ = std::make_unique<TraceLogger>(session_log_path_, [this](const std::string& lvl, const std::string& msg) {
        emit log_emitted(QString::fromStdString(lvl), QString::fromStdString(msg));
    }, init_lvl);

    connect(this, &MainWindow::log_emitted, this, &MainWindow::append_log, Qt::QueuedConnection);
    connect(this, &MainWindow::sync_progress_emitted, this, [this](int done, int total, const QString& msg, double eta) {
        progress_bar_->setValue(static_cast<int>((static_cast<double>(done) / std::max(1, total)) * 100.0));
        eta_label_->setText("ETA: " + format_eta_q(eta));
        status_lbl_->setText(msg);
    }, Qt::QueuedConnection);
    connect(this, &MainWindow::sync_finished_emitted, this, [this](bool, int copied, int skipped, int errors) {
        worker_running_ = false;
        btn_sync_->setEnabled(true);
        btn_refile_->setEnabled(true);
        btn_stop_->setEnabled(false);
        progress_bar_->setValue(100);
        eta_label_->setText("ETA: Done");
        status_lbl_->setText(QString("Index complete — new: %1, unchanged: %2, errors: %3 (zero Drive duplication)").arg(copied).arg(skipped).arg(errors));
        logger_->success(status_lbl_->text().toStdString());
        refresh_dashboard_stats();
        refresh_explorer();
        refresh_contacts();
        if (cfg_.value("cloud_auto_sync", false) && auto_sync_timer_ && auto_sync_timer_->isActive()) {
            const int mins = std::max(1, cfg_.value("cloud_sync_interval_minutes", 15));
            next_sync_at_ = QDateTime::currentDateTime().addSecs(mins * 60);
            update_sync_countdown();
        }
        if (!isVisible() && tray_ && tray_->isVisible() && cfg_.value("tray_notifications", true) && (copied > 0 || errors > 0)) {
            tray_->showMessage(
                kAppName,
                QString("Background sync finished — %1 new, %2 unchanged, %3 errors.").arg(copied).arg(skipped).arg(errors),
                errors > 0 ? QSystemTrayIcon::Warning : QSystemTrayIcon::Information,
                4000);
        }
    }, Qt::QueuedConnection);
    connect(this, &MainWindow::sync_failed_emitted, this, [this](const QString& err) {
        worker_running_ = false;
        btn_sync_->setEnabled(true);
        btn_refile_->setEnabled(true);
        btn_stop_->setEnabled(false);
        eta_label_->setText("ETA: --");
        status_lbl_->setText("Index failed: " + err);
        logger_->error(err.toStdString());
    }, Qt::QueuedConnection);
    connect(this, &MainWindow::refile_finished_emitted, this, [this](int moved) {
        worker_running_ = false;
        btn_refile_->setEnabled(true);
        logger_->success("Re-resolve complete: " + std::to_string(moved) + " pending database records enriched locally.");
        refresh_explorer();
    }, Qt::QueuedConnection);
    connect(this, &MainWindow::refile_failed_emitted, this, [this](const QString& err) {
        worker_running_ = false;
        btn_refile_->setEnabled(true);
        logger_->error(err.toStdString());
    }, Qt::QueuedConnection);
    connect(this, &MainWindow::auth_finished_emitted, this, [this](const QString& email) {
        btn_authorize_->setEnabled(true);
        cloud_badge_->setText("Google Drive: " + email);
        cloud_badge_->setStyleSheet("background-color: #064e3b; color: #34d399; border: 1px solid #10b981; border-radius: 14px; padding: 5px 14px; font-weight: 600;");
        auth_status_lbl_->setText("Connected as " + email);
        auth_status_lbl_->setStyleSheet("color: #34d399; font-weight: 600;");
        logger_->success("Authorized Google Drive account: " + email.toStdString());
    }, Qt::QueuedConnection);
    connect(this, &MainWindow::auth_failed_emitted, this, [this](const QString& err) {
        btn_authorize_->setEnabled(true);
        auth_status_lbl_->setText("Authorization failed");
        auth_status_lbl_->setStyleSheet("color: #f87171; font-weight: 600;");
        QMessageBox::warning(this, "Google Drive Authorization Failed", err);
    }, Qt::QueuedConnection);
    connect(this, &MainWindow::preview_ready_emitted, this, [this](const QString& p) {
        status_lbl_->setText("Opened locally: " + p);
        logger_->success("Opened locally: " + p.toStdString());
        QDesktopServices::openUrl(QUrl::fromLocalFile(p));
    }, Qt::QueuedConnection);
    connect(this, &MainWindow::preview_failed_emitted, this, [this](const QString& err) {
        status_lbl_->setText("Local open failed: " + err);
        logger_->error("Local open failed: " + err.toStdString());
        QMessageBox::warning(this, "Local Open Failed", err);
    }, Qt::QueuedConnection);

    setWindowTitle(QString("%1 v%2").arg(kAppName, kAppVersion));
    resize(1180, 760);
    app_icon_ = QIcon(":/icons/app_icon.ico");
    if (!app_icon_.isNull()) setWindowIcon(app_icon_);

    build_ui();
    setup_tray();

    auto_sync_timer_ = new QTimer(this);
    connect(auto_sync_timer_, &QTimer::timeout, this, &MainWindow::start_sync);
    countdown_timer_ = new QTimer(this);
    countdown_timer_->setInterval(1000);
    connect(countdown_timer_, &QTimer::timeout, this, &MainWindow::update_sync_countdown);
    apply_auto_sync_schedule(true);

    refresh_dashboard_stats();
    refresh_explorer();
    refresh_contacts();
    update_cloud_badge();
    logger_->info("Session log file: " + session_log_path_.string());
}

MainWindow::~MainWindow() {
    close_logger();
}

void MainWindow::close_logger() {
    if (logger_) logger_->close();
}

void MainWindow::closeEvent(QCloseEvent* event) {
    if (!really_quit_ && !self_test_mode_ && cfg_.value("close_to_tray", true) && tray_ && tray_->isVisible()) {
        event->ignore();
        hide();
        if (!tray_notice_shown_ && cfg_.value("tray_notifications", true)) {
            tray_notice_shown_ = true;
            tray_->showMessage(
                kAppName,
                "Running in system tray. Periodic background sync stays active.",
                QSystemTrayIcon::Information,
                4000);
        }
        if (logger_) logger_->info("Minimized to system tray (Close-to-Tray active).");
        return;
    }
    stop_flag_ = true;
    if (auto_sync_timer_) auto_sync_timer_->stop();
    if (countdown_timer_) countdown_timer_->stop();
    if (tray_) tray_->hide();
    close_logger();
    QMainWindow::closeEvent(event);
}

void MainWindow::restore_from_tray() {
    show();
    setWindowState((windowState() & ~Qt::WindowMinimized) | Qt::WindowActive);
    showNormal();
    raise();
    activateWindow();
}

void MainWindow::quit_application() {
    really_quit_ = true;
    stop_flag_ = true;
    if (auto_sync_timer_) auto_sync_timer_->stop();
    if (countdown_timer_) countdown_timer_->stop();
    if (tray_) tray_->hide();
    close_logger();
    qApp->quit();
}

void MainWindow::apply_auto_sync_schedule(bool reset_countdown) {
    if (!auto_sync_timer_ || !countdown_timer_) return;
    const bool enabled = cfg_.value("cloud_auto_sync", false);
    const int mins = std::max(1, cfg_.value("cloud_sync_interval_minutes", 15));
    auto_sync_timer_->stop();
    if (enabled) {
        auto_sync_timer_->start(mins * 60 * 1000);
        if (reset_countdown || !next_sync_at_.isValid()) {
            next_sync_at_ = QDateTime::currentDateTime().addSecs(mins * 60);
        }
        if (!self_test_mode_ && !countdown_timer_->isActive()) countdown_timer_->start();
    } else {
        countdown_timer_->stop();
        next_sync_at_ = QDateTime();
    }
    if (tray_auto_sync_act_) {
        tray_auto_sync_act_->blockSignals(true);
        tray_auto_sync_act_->setChecked(enabled);
        tray_auto_sync_act_->setText(enabled ? QString("Background Auto-Sync: ON (%1m)").arg(mins)
                                             : "Background Auto-Sync: OFF");
        tray_auto_sync_act_->blockSignals(false);
    }
    update_sync_countdown();
}

void MainWindow::update_sync_countdown() {
    const bool enabled = cfg_.value("cloud_auto_sync", false);
    const int mins = std::max(1, cfg_.value("cloud_sync_interval_minutes", 15));
    QString badge_txt;
    QString detail_txt;
    if (!enabled) {
        badge_txt = "Auto-Sync: Off";
        detail_txt = "Background Auto-Sync is disabled. Enable it above to sync periodically.";
        if (sync_badge_) {
            sync_badge_->setStyleSheet("QPushButton { background-color: #111827; color: #94a3b8; border: 1px solid #334155; border-radius: 14px; padding: 5px 14px; font-weight: 600; } QPushButton:hover { border-color: #38bdf8; color: #f8fafc; }");
        }
        if (settings_sync_status_lbl_) settings_sync_status_lbl_->setStyleSheet("color: #94a3b8; font-weight: 600;");
    } else if (worker_running_.load()) {
        badge_txt = "Auto-Sync: Running...";
        detail_txt = QString("Active — syncing now (interval: every %1 min)").arg(mins);
        if (sync_badge_) {
            sync_badge_->setStyleSheet("QPushButton { background-color: #0c4a6e; color: #38bdf8; border: 1px solid #0284c7; border-radius: 14px; padding: 5px 14px; font-weight: 600; }");
        }
        if (settings_sync_status_lbl_) settings_sync_status_lbl_->setStyleSheet("color: #38bdf8; font-weight: 600;");
    } else {
        const qint64 rem = next_sync_at_.isValid()
                               ? std::max<qint64>(0, QDateTime::currentDateTime().secsTo(next_sync_at_))
                               : static_cast<qint64>(mins * 60);
        const QString rem_str = format_eta_q(static_cast<double>(rem));
        badge_txt = QString("Auto-Sync: %1").arg(rem_str);
        detail_txt = QString("Active (every %1 min) — next background sync in %2").arg(mins).arg(rem_str);
        if (sync_badge_) {
            sync_badge_->setStyleSheet("QPushButton { background-color: #082f49; color: #38bdf8; border: 1px solid #0ea5e9; border-radius: 14px; padding: 5px 14px; font-weight: 600; } QPushButton:hover { background-color: #0c4a6e; }");
        }
        if (settings_sync_status_lbl_) settings_sync_status_lbl_->setStyleSheet("color: #34d399; font-weight: 600;");
    }
    if (sync_badge_) sync_badge_->setText(badge_txt);
    if (settings_sync_status_lbl_) settings_sync_status_lbl_->setText(detail_txt);
    if (tray_) {
        tray_->setToolTip(QString("%1 v%2 — %3").arg(kAppName, kAppVersion, badge_txt));
    }
}

void MainWindow::setup_tray() {
    if (self_test_mode_ || !QSystemTrayIcon::isSystemTrayAvailable()) return;
    tray_ = new QSystemTrayIcon(app_icon_, this);
    auto* menu = new QMenu(this);
    menu->addAction("Open WhatsApp Vault Studio", this, &MainWindow::restore_from_tray);
    menu->addAction("Scan && Index Master Folder Now", this, &MainWindow::start_sync);
    menu->addAction("Re-Resolve Pending Metadata", this, &MainWindow::start_recategorize);
    menu->addSeparator();
    tray_auto_sync_act_ = menu->addAction("Background Auto-Sync");
    tray_auto_sync_act_->setCheckable(true);
    tray_auto_sync_act_->setChecked(cfg_.value("cloud_auto_sync", false));
    connect(tray_auto_sync_act_, &QAction::toggled, this, [this](bool checked) {
        if (chk_auto_sync_) chk_auto_sync_->setChecked(checked);
        save_settings_from_ui(true);
        if (logger_) logger_->info(checked ? "Enabled Background Auto-Sync from system tray."
                                           : "Paused Background Auto-Sync from system tray.");
    });
    menu->addAction("Sync && Tray Settings...", this, [this]() {
        restore_from_tray();
        if (tabs_) tabs_->setCurrentIndex(3);
    });
    menu->addSeparator();
    menu->addAction("Quit WhatsApp Vault Studio", this, &MainWindow::quit_application);
    tray_->setContextMenu(menu);
    connect(tray_, &QSystemTrayIcon::activated, this, [this](QSystemTrayIcon::ActivationReason reason) {
        if (reason == QSystemTrayIcon::Trigger || reason == QSystemTrayIcon::DoubleClick) {
            if (isVisible() && !isMinimized()) {
                raise();
                activateWindow();
            } else {
                restore_from_tray();
            }
        }
    });
    tray_->setToolTip(QString("%1 v%2").arg(kAppName, kAppVersion));
    tray_->show();
}

void MainWindow::build_ui() {
    auto* root = new QWidget(this);
    setCentralWidget(root);
    auto* main_lay = new QVBoxLayout(root);
    main_lay->setContentsMargins(14, 12, 14, 12);
    main_lay->setSpacing(10);

    auto* hdr = new QHBoxLayout();
    auto* title_lbl = new QLabel(QString("%1  v%2").arg(kAppName, kAppVersion), this);
    title_lbl->setStyleSheet("font-size: 19px; font-weight: 700; color: #f8fafc;");
    hdr->addWidget(title_lbl);
    hdr->addStretch(1);
    sync_badge_ = new QPushButton("Auto-Sync: Off", this);
    sync_badge_->setCursor(Qt::PointingHandCursor);
    sync_badge_->setToolTip("Click to configure Background Auto-Sync & System Tray settings");
    connect(sync_badge_, &QPushButton::clicked, this, [this]() {
        if (tabs_) tabs_->setCurrentIndex(3);
    });
    hdr->addWidget(sync_badge_);
    cloud_badge_ = new QLabel("Google Drive: Not Connected", this);
    cloud_badge_->setStyleSheet("background-color: #1e293b; color: #fbbf24; border: 1px solid #f59e0b; border-radius: 14px; padding: 5px 14px; font-weight: 600;");
    hdr->addWidget(cloud_badge_);
    main_lay->addLayout(hdr);

    tabs_ = new QTabWidget(this);
    tabs_->addTab(build_dashboard_tab(), "Dashboard && Index");
    tabs_->addTab(build_explorer_tab(), "Vault Explorer");
    tabs_->addTab(build_contacts_tab(), "Contacts && LID Mapper");
    tabs_->addTab(build_settings_tab(), "Settings && Google Drive");
    main_lay->addWidget(tabs_, 1);
}

QWidget* MainWindow::build_dashboard_tab() {
    auto* w = new QWidget(this);
    auto* lay = new QVBoxLayout(w);
    lay->setSpacing(12);

    auto* cards = new QHBoxLayout();
    card_files_ = new StatCard("Indexed Cloud Files", "0", "#10b981", w);
    card_chats_ = new StatCard("Chats & Groups", "0", "#38bdf8", w);
    card_size_ = new StatCard("Total Vault Size", "0 B", "#a78bfa", w);
    card_db_ = new StatCard("Protected Local DB", "Healthy", "#34d399", w);
    cards->addWidget(card_files_);
    cards->addWidget(card_chats_);
    cards->addWidget(card_size_);
    cards->addWidget(card_db_);
    lay->addLayout(cards);

    auto* btn_row = new QHBoxLayout();
    btn_sync_ = new QPushButton("Scan && Index Master Folder", w);
    btn_sync_->setObjectName("PrimaryBtn");
    connect(btn_sync_, &QPushButton::clicked, this, &MainWindow::start_sync);

    btn_refile_ = new QPushButton("Re-Resolve Pending Metadata", w);
    connect(btn_refile_, &QPushButton::clicked, this, &MainWindow::start_recategorize);

    btn_stop_ = new QPushButton("Stop", w);
    btn_stop_->setObjectName("DangerBtn");
    btn_stop_->setEnabled(false);
    connect(btn_stop_, &QPushButton::clicked, this, &MainWindow::stop_sync);

    auto* btn_logs = new QPushButton("Open Logs Folder", w);
    connect(btn_logs, &QPushButton::clicked, this, [this]() {
        const auto d = session_log_path_.parent_path();
        std::error_code ec;
        std::filesystem::create_directories(d, ec);
        QDesktopServices::openUrl(QUrl::fromLocalFile(QString::fromStdString(d.string())));
    });
    btn_row->addWidget(btn_sync_);
    btn_row->addWidget(btn_refile_);
    btn_row->addWidget(btn_stop_);
    btn_row->addStretch(1);
    btn_row->addWidget(btn_logs);
    lay->addLayout(btn_row);

    auto* prog_row = new QHBoxLayout();
    progress_bar_ = new QProgressBar(w);
    progress_bar_->setRange(0, 100);
    progress_bar_->setValue(0);
    eta_label_ = new QLabel("ETA: --", w);
    eta_label_->setMinimumWidth(130);
    eta_label_->setAlignment(Qt::AlignRight | Qt::AlignVCenter);
    eta_label_->setStyleSheet("color: #34d399; font-weight: 700; padding-left: 8px;");
    prog_row->addWidget(progress_bar_, 1);
    prog_row->addWidget(eta_label_);
    lay->addLayout(prog_row);

    status_lbl_ = new QLabel("Ready — Read-only Master Folder indexer (zero media duplication, perpetual anti-corruption database).", w);
    status_lbl_->setStyleSheet("color: #94a3b8;");
    lay->addWidget(status_lbl_);

    log_box_ = new QTextEdit(w);
    log_box_->setReadOnly(true);
    lay->addWidget(log_box_, 1);
    return w;
}

QWidget* MainWindow::build_explorer_tab() {
    auto* w = new QWidget(this);
    auto* lay = new QVBoxLayout(w);
    lay->setSpacing(8);

    auto* top = new QHBoxLayout();
    chat_filter_ = new QLineEdit(w);
    chat_filter_->setPlaceholderText("Filter chats or groups...");
    connect(chat_filter_, &QLineEdit::textChanged, this, &MainWindow::filter_chat_list);

    global_search_ = new QLineEdit(w);
    global_search_->setPlaceholderText("Global search across ALL chats (filename, category, date, caption)...");
    connect(global_search_, &QLineEdit::textChanged, this, &MainWindow::populate_explorer_table);

    auto* btn_csv = new QPushButton("Export CSV", w);
    connect(btn_csv, &QPushButton::clicked, this, &MainWindow::export_csv);
    auto* btn_ref = new QPushButton("Refresh", w);
    connect(btn_ref, &QPushButton::clicked, this, &MainWindow::refresh_explorer);

    top->addWidget(chat_filter_, 2);
    top->addWidget(global_search_, 4);
    top->addWidget(btn_csv);
    top->addWidget(btn_ref);
    lay->addLayout(top);

    auto* splitter = new QSplitter(Qt::Horizontal, w);
    chat_list_ = new QListWidget(splitter);
    chat_list_->setMinimumWidth(240);
    connect(chat_list_, &QListWidget::currentItemChanged, this, [this](QListWidgetItem*, QListWidgetItem*) { populate_explorer_table(); });

    file_table_ = new QTableWidget(0, static_cast<int>(kExplorerColumns.size()), splitter);
    QStringList hdrs;
    for (const auto& c : kExplorerColumns) hdrs << QString::fromUtf8(c.label);
    file_table_->setHorizontalHeaderLabels(hdrs);
    file_table_->setAlternatingRowColors(true);
    file_table_->setSelectionBehavior(QAbstractItemView::SelectRows);
    file_table_->setEditTriggers(QAbstractItemView::NoEditTriggers);
    file_table_->setSortingEnabled(true);
    file_table_->setContextMenuPolicy(Qt::CustomContextMenu);
    connect(file_table_, &QWidget::customContextMenuRequested, this, &MainWindow::explorer_row_menu);
    connect(file_table_, &QTableWidget::cellDoubleClicked, this, &MainWindow::open_explorer_row_default);

    auto* hdr = file_table_->horizontalHeader();
    hdr->setContextMenuPolicy(Qt::CustomContextMenu);
    connect(hdr, &QWidget::customContextMenuRequested, this, &MainWindow::explorer_header_menu);
    hdr->setSectionResizeMode(QHeaderView::Interactive);
    hdr->setSectionsMovable(true);
    hdr->setFirstSectionMovable(true);
    hdr->setStretchLastSection(true);
    file_table_->setColumnWidth(0, 250);
    file_table_->setColumnWidth(1, 170);
    file_table_->setColumnWidth(2, 105);
    file_table_->setColumnWidth(3, 170);
    file_table_->setColumnWidth(5, 100);
    apply_visible_columns();
    apply_column_order();
    connect(hdr, &QHeaderView::sectionMoved, this, [this](int, int, int) {
        save_column_order();
    });

    splitter->setStretchFactor(0, 1);
    splitter->setStretchFactor(1, 3);
    lay->addWidget(splitter, 1);

    auto* tip = new QLabel("Tip: Drag column headers to reorder columns. Click a header to sort. Right-click a header to show/hide columns. Double-click a file to fetch from Drive & open locally.", w);
    tip->setStyleSheet("color: #64748b; font-size: 12px;");
    lay->addWidget(tip);
    return w;
}

QWidget* MainWindow::build_contacts_tab() {
    auto* w = new QWidget(this);
    auto* lay = new QVBoxLayout(w);
    auto* top = new QHBoxLayout();
    contact_search_ = new QLineEdit(w);
    contact_search_->setPlaceholderText("Filter JID, phone, LID, or display name...");
    connect(contact_search_, &QLineEdit::textChanged, this, &MainWindow::refresh_contacts);
    auto* btn_imp_contacts = new QPushButton("Import Contacts (.vcf / .csv)...", w);
    connect(btn_imp_contacts, &QPushButton::clicked, this, &MainWindow::import_contacts_file);
    auto* btn_save = new QPushButton("Save Custom Overrides", w);
    btn_save->setObjectName("PrimaryBtn");
    connect(btn_save, &QPushButton::clicked, this, &MainWindow::save_contact_overrides);
    top->addWidget(contact_search_, 1);
    top->addWidget(btn_imp_contacts);
    top->addWidget(btn_save);
    lay->addLayout(top);

    contacts_table_ = new QTableWidget(0, 4, w);
    contacts_table_->setHorizontalHeaderLabels({"JID / Phone", "Resolved Display Name (Editable)", "LID", "Source"});
    contacts_table_->horizontalHeader()->setStretchLastSection(true);
    contacts_table_->setColumnWidth(0, 240);
    contacts_table_->setColumnWidth(1, 290);
    contacts_table_->setColumnWidth(2, 220);
    contacts_table_->setAlternatingRowColors(true);
    contacts_table_->setSortingEnabled(true);
    lay->addWidget(contacts_table_, 1);
    return w;
}

QWidget* MainWindow::build_settings_tab() {
    auto* scroll = new QScrollArea(this);
    scroll->setWidgetResizable(true);
    scroll->setFrameShape(QFrame::NoFrame);
    auto* container = new QWidget(scroll);
    auto* lay = new QVBoxLayout(container);
    lay->setSpacing(12);

    // 1. OAuth
    auto* g_oauth = new QGroupBox("Google Drive API v3 Authorization (OAuth 2.0 PKCE)", container);
    auto* fl_o = new QGridLayout(g_oauth);
    ed_client_id_ = new QLineEdit(QString::fromStdString(cfg_.value("gdrive_client_id", "")), g_oauth);
    ed_client_id_->setPlaceholderText("Paste your Google Cloud Desktop OAuth Client ID");
    ed_client_secret_ = new QLineEdit(QString::fromStdString(cfg_.value("gdrive_client_secret", "")), g_oauth);
    ed_client_secret_->setEchoMode(QLineEdit::Password);
    ed_client_secret_->setPlaceholderText("Paste your Google Cloud OAuth Client Secret");

    auto* btn_show_sec = new QPushButton("Show", g_oauth);
    btn_show_sec->setCheckable(true);
    connect(btn_show_sec, &QPushButton::toggled, this, [this, btn_show_sec](bool chk) {
        ed_client_secret_->setEchoMode(chk ? QLineEdit::Normal : QLineEdit::Password);
        btn_show_sec->setText(chk ? "Hide" : "Show");
    });
    auto* btn_imp_sec = new QPushButton("Import client_secret.json...", g_oauth);
    connect(btn_imp_sec, &QPushButton::clicked, this, &MainWindow::import_client_secret_json);

    btn_authorize_ = new QPushButton("Authorize Google Drive", g_oauth);
    btn_authorize_->setObjectName("PrimaryBtn");
    connect(btn_authorize_, &QPushButton::clicked, this, &MainWindow::authorize_gdrive);
    btn_disconnect_ = new QPushButton("Disconnect", g_oauth);
    btn_disconnect_->setObjectName("DangerBtn");
    connect(btn_disconnect_, &QPushButton::clicked, this, &MainWindow::disconnect_gdrive);
    auth_status_lbl_ = new QLabel("Not authorized", g_oauth);
    auth_status_lbl_->setStyleSheet("color: #fbbf24; font-weight: 600;");

    fl_o->addWidget(new QLabel("OAuth Client ID:", g_oauth), 0, 0);
    fl_o->addWidget(ed_client_id_, 0, 1, 1, 2);
    fl_o->addWidget(btn_imp_sec, 0, 3);
    fl_o->addWidget(new QLabel("OAuth Client Secret:", g_oauth), 1, 0);
    fl_o->addWidget(ed_client_secret_, 1, 1, 1, 2);
    fl_o->addWidget(btn_show_sec, 1, 3);
    auto* act_row = new QHBoxLayout();
    act_row->addWidget(btn_authorize_);
    act_row->addWidget(btn_disconnect_);
    act_row->addWidget(auth_status_lbl_, 1);
    fl_o->addLayout(act_row, 2, 0, 1, 4);
    lay->addWidget(g_oauth);

    // 2. Drive Master Source Folder (100% Read-Only — ZERO Vault Folder on Google Drive)
    auto* g_folders = new QGroupBox("Google Drive Master Source Folder (100% Read-Only — No Vault Folder on Drive)", container);
    auto* fl_f = new QGridLayout(g_folders);
    ed_src_folder_ = new QLineEdit(QString::fromStdString(cfg_.value("gdrive_source_folder_id", "")), g_folders);
    ed_src_folder_->setPlaceholderText("Google Drive Folder ID or URL for FolderSync Master WhatsApp folder (read-only)");
    auto* btn_b_src = new QPushButton("Browse Drive...", g_folders);
    connect(btn_b_src, &QPushButton::clicked, this, &MainWindow::browse_drive_folder);

    fl_f->addWidget(new QLabel("FolderSync Master Folder:", g_folders), 0, 0);
    fl_f->addWidget(ed_src_folder_, 0, 1);
    fl_f->addWidget(btn_b_src, 0, 2);
    lay->addWidget(g_folders);

    // 3. Local Database-Only Vault & Key
    auto* g_local = new QGroupBox("Local Database-Only Vault && WhatsApp 64-Digit Encryption Key", container);
    auto* fl_l = new QGridLayout(g_local);
    ed_cache_dir_ = new QLineEdit(QString::fromStdString(cfg_.value("local_cache_dir", "")), g_local);
    ed_cache_dir_->setPlaceholderText("Blank = Local _local_cache inside WVS operation directory (DB files only)");
    auto* btn_b_cache = new QPushButton("Browse...", g_local);
    connect(btn_b_cache, &QPushButton::clicked, this, &MainWindow::browse_local_cache);
    auto* btn_imp_cfg = new QPushButton("Import config.json...", g_local);
    connect(btn_imp_cfg, &QPushButton::clicked, this, &MainWindow::import_config_json);

    ed_key_hex_ = new QLineEdit(QString::fromStdString(cfg_.value("crypt15_key_hex", "")), g_local);
    ed_key_hex_->setEchoMode(QLineEdit::Password);
    connect(ed_key_hex_, &QLineEdit::textChanged, this, &MainWindow::validate_key_indicator);
    auto* btn_show_key = new QPushButton("Show", g_local);
    btn_show_key->setCheckable(true);
    connect(btn_show_key, &QPushButton::toggled, this, [this, btn_show_key](bool chk) {
        ed_key_hex_->setEchoMode(chk ? QLineEdit::Normal : QLineEdit::Password);
        btn_show_key->setText(chk ? "Hide" : "Show");
    });
    key_valid_lbl_ = new QLabel("", g_local);
    validate_key_indicator();

    fl_l->addWidget(new QLabel("Local Vault Dir (_state / _preview_cache):", g_local), 0, 0);
    fl_l->addWidget(ed_cache_dir_, 0, 1);
    fl_l->addWidget(btn_b_cache, 0, 2);
    fl_l->addWidget(btn_imp_cfg, 0, 3);
    fl_l->addWidget(new QLabel("64-Digit Backup Key:", g_local), 1, 0);
    fl_l->addWidget(ed_key_hex_, 1, 1);
    fl_l->addWidget(btn_show_key, 1, 2);
    fl_l->addWidget(key_valid_lbl_, 1, 3);
    lay->addWidget(g_local);

    // 4. System Tray & Periodic Background Sync Scheduler
    auto* g_tray = new QGroupBox("System Tray && Periodic Background Sync Scheduler", container);
    auto* gl_t = new QGridLayout(g_tray);
    chk_close_to_tray_ = new QCheckBox("Close to System Tray instead of quitting (keeps background sync running)", g_tray);
    chk_close_to_tray_->setChecked(cfg_.value("close_to_tray", true));
    chk_start_minimized_ = new QCheckBox("Start minimized in System Tray", g_tray);
    chk_start_minimized_->setChecked(cfg_.value("start_minimized_to_tray", false));
    chk_tray_notify_ = new QCheckBox("Show tray notifications when background sync finds new/resolved files", g_tray);
    chk_tray_notify_->setChecked(cfg_.value("tray_notifications", true));
    chk_auto_sync_ = new QCheckBox("Enable Periodic Background Auto-Sync Timer", g_tray);
    chk_auto_sync_->setChecked(cfg_.value("cloud_auto_sync", false));
    connect(chk_auto_sync_, &QCheckBox::toggled, this, [this](bool) { save_settings_from_ui(true); });

    gl_t->addWidget(chk_close_to_tray_, 0, 0);
    gl_t->addWidget(chk_start_minimized_, 0, 1);
    gl_t->addWidget(chk_tray_notify_, 1, 0);
    gl_t->addWidget(chk_auto_sync_, 1, 1);

    auto* sched_row = new QHBoxLayout();
    sched_row->setSpacing(12);
    sp_interval_ = new QSpinBox(g_tray);
    sp_interval_->setRange(1, 1440);
    sp_interval_->setValue(cfg_.value("cloud_sync_interval_minutes", 15));
    sp_interval_->setMinimumHeight(32);
    connect(sp_interval_, QOverload<int>::of(&QSpinBox::valueChanged), this, [this](int) { save_settings_from_ui(true); });

    settings_sync_status_lbl_ = new QLabel("Background Auto-Sync is disabled.", g_tray);
    settings_sync_status_lbl_->setStyleSheet("color: #94a3b8; font-weight: 600;");

    auto* btn_sync_now = new QPushButton("Sync Now", g_tray);
    btn_sync_now->setObjectName("PrimaryBtn");
    connect(btn_sync_now, &QPushButton::clicked, this, &MainWindow::start_sync);

    auto* btn_reset_timer = new QPushButton("Reset Timer", g_tray);
    connect(btn_reset_timer, &QPushButton::clicked, this, [this]() {
        apply_auto_sync_schedule(true);
        if (logger_) logger_->info("Reset background auto-sync countdown timer.");
    });

    sched_row->addWidget(new QLabel("Sync Interval (minutes):", g_tray));
    sched_row->addWidget(sp_interval_);
    sched_row->addWidget(settings_sync_status_lbl_, 1);
    sched_row->addWidget(btn_reset_timer);
    sched_row->addWidget(btn_sync_now);
    gl_t->addLayout(sched_row, 2, 0, 1, 2);
    lay->addWidget(g_tray);

    // 5. Indexing Filters, Anti-Corruption Database & Elevation
    auto* g_opts = new QGroupBox("Indexing Filters, Anti-Corruption Database && Elevation", container);
    auto* gl_o = new QGridLayout(g_opts);
    chk_media_ = new QCheckBox("Index Media Files (Read-Only, Zero Duplication)", g_opts);
    chk_media_->setChecked(cfg_.value("sync_media", true));
    chk_dbs_ = new QCheckBox("Decrypt All msgstore*.db.crypt15 (Perpetual History)", g_opts);
    chk_dbs_->setChecked(cfg_.value("sync_databases", true));
    chk_wa_ = new QCheckBox("Decrypt wa*.db.crypt15 (Auto-resolve Contact Names)", g_opts);
    chk_wa_->setChecked(cfg_.value("sync_wa_db", true));
    chk_sent_ = new QCheckBox("Include 'Sent' subfolder", g_opts);
    chk_sent_->setChecked(cfg_.value("include_sent_folder", true));
    chk_stickers_ = new QCheckBox("Skip WhatsApp Stickers (STK-* / .was)", g_opts);
    chk_stickers_->setChecked(cfg_.value("skip_stickers", false));
    chk_refile_ = new QCheckBox("Auto-resolve _Pending_Next_Backup && renamed chats", g_opts);
    chk_refile_->setChecked(cfg_.value("auto_refile_pending", true));
    chk_admin_ = new QCheckBox("Always launch as Administrator (UAC)", g_opts);
    chk_admin_->setChecked(cfg_.value("always_admin", false));

    gl_o->addWidget(chk_media_, 0, 0);
    gl_o->addWidget(chk_dbs_, 0, 1);
    gl_o->addWidget(chk_wa_, 1, 0);
    gl_o->addWidget(chk_sent_, 1, 1);
    gl_o->addWidget(chk_stickers_, 2, 0);
    gl_o->addWidget(chk_refile_, 2, 1);
    gl_o->addWidget(chk_admin_, 3, 0);

    auto* spin_row = new QHBoxLayout();
    spin_row->setSpacing(14);
    sp_workers_ = new QSpinBox(g_opts);
    sp_workers_->setRange(1, 16);
    sp_workers_->setValue(cfg_.value("cloud_workers", 6));
    sp_workers_->setMinimumHeight(32);

    auto* btn_heal = new QPushButton("Verify && Heal Databases", g_opts);
    connect(btn_heal, &QPushButton::clicked, this, &MainWindow::verify_and_heal_db);

    cmb_log_level_ = new QComboBox(g_opts);
    cmb_log_level_->addItems({"TRACE", "DEBUG", "INFO", "WARN", "ERROR"});
    const QString cur_lvl = QString::fromStdString(log_level_to_string(parse_log_level(cfg_.value("log_level", "INFO"))));
    const int lvl_idx = cmb_log_level_->findText(cur_lvl);
    cmb_log_level_->setCurrentIndex(lvl_idx >= 0 ? lvl_idx : 2);
    cmb_log_level_->setMinimumHeight(32);
    connect(cmb_log_level_, &QComboBox::currentTextChanged, this, [this](const QString& txt) {
        const LogLevel lv = parse_log_level(txt.toStdString());
        if (logger_) logger_->set_min_level(lv);
        cfg_["log_level"] = log_level_to_string(lv);
    });

    spin_row->addWidget(new QLabel("Cloud Workers:", g_opts));
    spin_row->addWidget(sp_workers_);
    spin_row->addWidget(new QLabel("Log Level:", g_opts));
    spin_row->addWidget(cmb_log_level_);
    spin_row->addStretch(1);
    spin_row->addWidget(btn_heal);
    gl_o->addLayout(spin_row, 4, 0, 1, 2);
    lay->addWidget(g_opts);

    auto* save_row = new QHBoxLayout();
    save_row->addStretch(1);
    auto* btn_save = new QPushButton("Save Settings", container);
    btn_save->setObjectName("PrimaryBtn");
    connect(btn_save, &QPushButton::clicked, this, [this]() { save_settings_from_ui(false); });
    save_row->addWidget(btn_save);
    lay->addLayout(save_row);
    lay->addStretch(1);

    scroll->setWidget(container);
    return scroll;
}

void MainWindow::append_log(const QString& level, const QString& msg) {
    QString color = "#cbd5e1";
    if (level == "TRACE") color = "#94a3b8";
    else if (level == "DEBUG") color = "#38bdf8";
    else if (level == "SUCCESS") color = "#34d399";
    else if (level == "WARN") color = "#fbbf24";
    else if (level == "ERROR") color = "#f87171";
    const QString ts = QDateTime::currentDateTime().toString("HH:mm:ss");
    log_box_->append(QString("<span style='color:#64748b'>[%1]</span> <span style='color:%2'>[%3] %4</span>")
                         .arg(ts, color, level, msg.toHtmlEscaped()));
}

void MainWindow::validate_key_indicator() {
    const std::string raw = ed_key_hex_->text().toStdString();
    int hex_cnt = 0;
    for (unsigned char c : raw) if (std::isxdigit(c)) ++hex_cnt;
    if (hex_cnt == 64) {
        key_valid_lbl_->setText("Valid 64-hex");
        key_valid_lbl_->setStyleSheet("color: #34d399; font-weight: 600;");
    } else if (hex_cnt == 0) {
        key_valid_lbl_->setText("Optional");
        key_valid_lbl_->setStyleSheet("color: #94a3b8;");
    } else {
        key_valid_lbl_->setText(QString("%1/64 hex").arg(hex_cnt));
        key_valid_lbl_->setStyleSheet("color: #f87171; font-weight: 600;");
    }
}

void MainWindow::update_cloud_badge() {
    auto client = build_gdrive_client(cfg_);
    if (client.is_authorized()) {
        cloud_badge_->setText("Google Drive: Authorized");
        cloud_badge_->setStyleSheet("background-color: #064e3b; color: #34d399; border: 1px solid #10b981; border-radius: 14px; padding: 5px 14px; font-weight: 600;");
        auth_status_lbl_->setText("Authorized (token active)");
        auth_status_lbl_->setStyleSheet("color: #34d399; font-weight: 600;");
    } else {
        cloud_badge_->setText("Google Drive: Not Connected");
        cloud_badge_->setStyleSheet("background-color: #1e293b; color: #fbbf24; border: 1px solid #f59e0b; border-radius: 14px; padding: 5px 14px; font-weight: 600;");
        auth_status_lbl_->setText("Not authorized");
        auth_status_lbl_->setStyleSheet("color: #fbbf24; font-weight: 600;");
    }
}

void MainWindow::refresh_dashboard_stats() {
    auto db = get_protected_db(cfg_);
    const auto st = db.get_stats();
    card_files_->set_value(QString::number(st.synced_files));
    card_chats_->set_value(QString::number(st.chat_count));
    card_size_->set_value(format_bytes_q(st.total_bytes));
    card_db_->set_value(QString("Healthy (%1 snaps)").arg(st.snapshot_count));
}

void MainWindow::apply_visible_columns() {
    std::set<std::string> vis;
    if (cfg_.contains("visible_columns") && cfg_["visible_columns"].is_array()) {
        for (const auto& v : cfg_["visible_columns"]) {
            if (v.is_string()) vis.insert(v.get<std::string>());
        }
    }
    if (vis.empty()) {
        for (int i = 0; i < 6; ++i) vis.insert(kExplorerColumns[static_cast<size_t>(i)].key);
    }
    for (size_t i = 0; i < kExplorerColumns.size(); ++i) {
        file_table_->setColumnHidden(static_cast<int>(i), !vis.contains(kExplorerColumns[i].key));
    }
}

void MainWindow::apply_column_order() {
    if (!cfg_.contains("column_order") || !cfg_["column_order"].is_array()) return;
    auto* hdr = file_table_->horizontalHeader();
    hdr->blockSignals(true);
    int target_visual = 0;
    for (const auto& v : cfg_["column_order"]) {
        if (!v.is_string()) continue;
        const std::string key = v.get<std::string>();
        for (size_t logical = 0; logical < kExplorerColumns.size(); ++logical) {
            if (key == kExplorerColumns[logical].key) {
                const int cur_visual = hdr->visualIndex(static_cast<int>(logical));
                if (cur_visual >= 0 && cur_visual != target_visual) {
                    hdr->moveSection(cur_visual, target_visual);
                }
                ++target_visual;
                break;
            }
        }
    }
    hdr->blockSignals(false);
}

void MainWindow::save_column_order() {
    auto* hdr = file_table_->horizontalHeader();
    nlohmann::json arr = nlohmann::json::array();
    for (int v = 0; v < static_cast<int>(kExplorerColumns.size()); ++v) {
        const int logical = hdr->logicalIndex(v);
        if (logical >= 0 && logical < static_cast<int>(kExplorerColumns.size())) {
            arr.push_back(kExplorerColumns[static_cast<size_t>(logical)].key);
        }
    }
    cfg_["column_order"] = arr;
    if (!self_test_mode_) save_config(cfg_);
    if (logger_) logger_->trace("Saved dragged Vault Explorer column order.");
}

void MainWindow::explorer_header_menu(const QPoint& pos) {
    QMenu menu(this);
    for (size_t i = 0; i < kExplorerColumns.size(); ++i) {
        QAction* act = menu.addAction(QString::fromUtf8(kExplorerColumns[i].label));
        act->setCheckable(true);
        act->setChecked(!file_table_->isColumnHidden(static_cast<int>(i)));
        connect(act, &QAction::toggled, this, [this, idx = static_cast<int>(i)](bool checked) {
            file_table_->setColumnHidden(idx, !checked);
            nlohmann::json arr = nlohmann::json::array();
            for (size_t c = 0; c < kExplorerColumns.size(); ++c) {
                if (!file_table_->isColumnHidden(static_cast<int>(c))) arr.push_back(kExplorerColumns[c].key);
            }
            cfg_["visible_columns"] = arr;
            if (!self_test_mode_) save_config(cfg_);
        });
    }
    menu.addSeparator();
    QAction* a_reset = menu.addAction("Reset Column Order");
    connect(a_reset, &QAction::triggered, this, [this]() {
        auto* hdr = file_table_->horizontalHeader();
        hdr->blockSignals(true);
        for (int logical = 0; logical < static_cast<int>(kExplorerColumns.size()); ++logical) {
            const int cur_v = hdr->visualIndex(logical);
            if (cur_v != logical) hdr->moveSection(cur_v, logical);
        }
        hdr->blockSignals(false);
        save_column_order();
    });
    menu.exec(file_table_->horizontalHeader()->mapToGlobal(pos));
}

void MainWindow::refresh_explorer() {
    auto db = get_protected_db(cfg_);
    all_chats_ = db.get_chat_counts();
    filter_chat_list();
    populate_explorer_table();
}

void MainWindow::filter_chat_list() {
    const QString q = chat_filter_->text().trimmed().toLower();
    chat_list_->blockSignals(true);
    chat_list_->clear();
    int total = 0;
    for (const auto& [_, cnt] : all_chats_) total += cnt;
    auto* all_it = new QListWidgetItem(QString("All Chats (%1)").arg(total), chat_list_);
    all_it->setData(Qt::UserRole, QString("__ALL__"));
    for (const auto& [name, cnt] : all_chats_) {
        const QString qn = QString::fromStdString(name);
        if (!q.isEmpty() && !qn.toLower().contains(q)) continue;
        auto* it = new QListWidgetItem(QString("%1 (%2)").arg(qn).arg(cnt), chat_list_);
        it->setData(Qt::UserRole, qn);
    }
    chat_list_->setCurrentRow(0);
    chat_list_->blockSignals(false);
}

void MainWindow::populate_explorer_table() {
    auto* cur = chat_list_->currentItem();
    const std::string chat_sel = cur ? cur->data(Qt::UserRole).toString().toStdString() : "__ALL__";
    const std::string search = global_search_->text().trimmed().toStdString();
    auto db = get_protected_db(cfg_);
    current_rows_ = db.query_explorer_files(chat_sel, search);

    file_table_->setSortingEnabled(false);
    file_table_->setRowCount(static_cast<int>(current_rows_.size()));
    for (int r = 0; r < static_cast<int>(current_rows_.size()); ++r) {
        const auto& row = current_rows_[static_cast<size_t>(r)];
        const QString dims = (row.width > 0 && row.height > 0) ? QString("%1x%2").arg(row.width).arg(row.height) : "";
        auto* c0 = new SortableTableItem(QString::fromStdString(row.file_name), 0, false);
        c0->setData(Qt::UserRole, r);
        file_table_->setItem(r, 0, c0);
        file_table_->setItem(r, 1, new SortableTableItem(QString::fromStdString(row.chat_name), 0, false));
        file_table_->setItem(r, 2, new SortableTableItem(QString::fromStdString(row.category), 0, false));
        file_table_->setItem(r, 3, new SortableTableItem(QString::fromStdString(row.date_time), row.timestamp_ms, true));
        file_table_->setItem(r, 4, new SortableTableItem(QString::fromStdString(row.month), 0, false));
        file_table_->setItem(r, 5, new SortableTableItem(format_bytes_q(row.size_bytes), row.size_bytes, true));
        file_table_->setItem(r, 6, new SortableTableItem(QString::fromStdString(row.direction), 0, false));
        file_table_->setItem(r, 7, new SortableTableItem(QString::fromStdString(row.sender_jid), 0, false));
        file_table_->setItem(r, 8, new SortableTableItem(QString::fromStdString(row.mime_type), 0, false));
        file_table_->setItem(r, 9, new SortableTableItem(QString::fromStdString(row.caption), 0, false));
        file_table_->setItem(r, 10, new SortableTableItem(QString::fromStdString(row.message_id), 0, false));
        file_table_->setItem(r, 11, new SortableTableItem(row.duration_sec ? QString::number(row.duration_sec) : "", row.duration_sec, true));
        file_table_->setItem(r, 12, new SortableTableItem(dims, 0, false));
        file_table_->setItem(r, 13, new SortableTableItem(QString::fromStdString(row.drive_file_id), 0, false));
    }
    file_table_->setSortingEnabled(true);
}

void MainWindow::open_explorer_row_local(const SyncedFileRow& row) {
    std::error_code ec;
    if (!row.local_path.empty() && std::filesystem::exists(row.local_path, ec)) {
        logger_->info("Opening existing local file: " + row.local_path);
        QDesktopServices::openUrl(QUrl::fromLocalFile(QString::fromStdString(row.local_path)));
        return;
    }
    if (row.drive_file_id.empty()) {
        QMessageBox::warning(this, "Cannot Open File", "No Google Drive File ID or local path available for this item.");
        return;
    }
    status_lbl_->setText(QString("Fetching '%1' from Google Drive to open locally...").arg(QString::fromStdString(row.file_name)));
    logger_->info("Fetching '" + row.file_name + "' (Drive ID: " + row.drive_file_id + ") to open locally...");
    auto cfg_copy = cfg_;
    std::thread([this, cfg_copy, fid = row.drive_file_id, fn = row.file_name]() {
        try {
            const auto p = download_drive_file_for_preview(cfg_copy, fid, fn);
            emit preview_ready_emitted(QString::fromStdString(p.string()));
        } catch (const std::exception& exc) {
            emit preview_failed_emitted(QString::fromUtf8(exc.what()));
        }
    }).detach();
}

void MainWindow::open_explorer_row_default(int row_idx, int) {
    auto* it = file_table_->item(row_idx, 0);
    if (!it) return;
    const int idx = it->data(Qt::UserRole).toInt();
    if (idx < 0 || idx >= static_cast<int>(current_rows_.size())) return;
    open_explorer_row_local(current_rows_[static_cast<size_t>(idx)]);
}

void MainWindow::explorer_row_menu(const QPoint& pos) {
    const int r = file_table_->currentRow();
    if (r < 0) return;
    auto* it = file_table_->item(r, 0);
    if (!it) return;
    const int idx = it->data(Qt::UserRole).toInt();
    if (idx < 0 || idx >= static_cast<int>(current_rows_.size())) return;
    const auto row = current_rows_[static_cast<size_t>(idx)];
    const std::string url = !row.drive_web_link.empty() ? row.drive_web_link : drive_file_web_url(row.drive_file_id);

    QMenu menu(this);
    QAction* a_dl = menu.addAction("Open Locally (Fetch from Google Drive)");
    QAction* a_open = menu.addAction("Open in Google Drive (Browser)");
    QAction* a_copy = menu.addAction("Copy Google Drive Link");
    menu.addSeparator();
    QAction* a_assign = menu.addAction("Assign to Chat...");
    QAction* chosen = menu.exec(file_table_->viewport()->mapToGlobal(pos));
    if (chosen == a_dl) {
        open_explorer_row_local(row);
    } else if (chosen == a_open && !url.empty()) {
        QDesktopServices::openUrl(QUrl(QString::fromStdString(url)));
    } else if (chosen == a_copy && !url.empty()) {
        QApplication::clipboard()->setText(QString::fromStdString(url));
        logger_->info("Copied Google Drive link to clipboard.");
    } else if (chosen == a_assign) {
        assign_row_to_chat(row);
    }
}

void MainWindow::export_csv() {
    const QString out_p = QFileDialog::getSaveFileName(this, "Export Vault Explorer CSV", "whatsapp_vault_export.csv", "CSV Files (*.csv)");
    if (out_p.isEmpty()) return;
    auto db = get_protected_db(cfg_);
    const auto rows = db.query_explorer_files();
    std::ofstream f(out_p.toStdString());
    f << "\xEF\xBB\xBF";
    for (size_t i = 0; i < kExplorerColumns.size(); ++i) {
        if (i) f << ',';
        f << csv_escape(kExplorerColumns[i].label);
    }
    f << '\n';
    for (const auto& r : rows) {
        const std::string dims = (r.width > 0 && r.height > 0) ? (std::to_string(r.width) + "x" + std::to_string(r.height)) : "";
        f << csv_escape(r.file_name) << ',' << csv_escape(r.chat_name) << ',' << csv_escape(r.category) << ','
          << csv_escape(r.date_time) << ',' << csv_escape(r.month) << ',' << r.size_bytes << ','
          << csv_escape(r.direction) << ',' << csv_escape(r.sender_jid) << ',' << csv_escape(r.mime_type) << ','
          << csv_escape(r.caption) << ',' << csv_escape(r.message_id) << ',' << r.duration_sec << ','
          << csv_escape(dims) << ',' << csv_escape(r.drive_file_id) << '\n';
    }
    logger_->success("Exported " + std::to_string(rows.size()) + " rows to " + out_p.toStdString());
}

void MainWindow::refresh_contacts() {
    auto db = get_protected_db(cfg_);
    const auto rows = db.query_contacts_lid(contact_search_->text().trimmed().toStdString());
    contacts_table_->setSortingEnabled(false);
    contacts_table_->setRowCount(static_cast<int>(rows.size()));
    for (int i = 0; i < static_cast<int>(rows.size()); ++i) {
        auto* c0 = new QTableWidgetItem(QString::fromStdString(rows[static_cast<size_t>(i)].jid));
        c0->setFlags(c0->flags() & ~Qt::ItemIsEditable);
        auto* c1 = new QTableWidgetItem(QString::fromStdString(rows[static_cast<size_t>(i)].display_name));
        auto* c2 = new QTableWidgetItem(QString::fromStdString(rows[static_cast<size_t>(i)].lid));
        c2->setFlags(c2->flags() & ~Qt::ItemIsEditable);
        auto* c3 = new QTableWidgetItem(QString::fromStdString(rows[static_cast<size_t>(i)].source));
        c3->setFlags(c3->flags() & ~Qt::ItemIsEditable);
        contacts_table_->setItem(i, 0, c0);
        contacts_table_->setItem(i, 1, c1);
        contacts_table_->setItem(i, 2, c2);
        contacts_table_->setItem(i, 3, c3);
    }
    contacts_table_->setSortingEnabled(true);
}

void MainWindow::assign_row_to_chat(const SyncedFileRow& row) {
    QStringList choices;
    for (const auto& [name, _] : all_chats_) {
        if (name == "_Pending_Next_Backup" || name == "_Orphaned_Deleted_Message") continue;
        choices << QString::fromStdString(name);
    }
    bool ok = false;
    const QString chosen = QInputDialog::getItem(
        this,
        "Assign File to Chat",
        QString("Select or type a chat name for '%1':").arg(QString::fromStdString(row.file_name)),
        choices,
        0,
        true,
        &ok);
    if (!ok || chosen.trimmed().isEmpty()) return;
    SyncedFileRow updated = row;
    updated.chat_name = sanitize_folder_name(chosen.trimmed().toStdString());
    auto db = get_protected_db(cfg_);
    db.upsert_synced_file(updated);
    logger_->success("Manually assigned '" + row.file_name + "' -> " + updated.chat_name);
    refresh_dashboard_stats();
    refresh_explorer();
}

void MainWindow::save_contact_overrides() {
    nlohmann::json cmap = cfg_.contains("contacts_map") && cfg_["contacts_map"].is_object()
                              ? cfg_["contacts_map"]
                              : nlohmann::json::object();
    auto db = get_protected_db(cfg_);
    int files_renamed = 0;
    for (int i = 0; i < contacts_table_->rowCount(); ++i) {
        const std::string jid = contacts_table_->item(i, 0)->text().trimmed().toStdString();
        const std::string name = contacts_table_->item(i, 1)->text().trimmed().toStdString();
        const std::string lid = contacts_table_->item(i, 2) ? contacts_table_->item(i, 2)->text().trimmed().toStdString() : "";
        if (!jid.empty() && !name.empty()) {
            const auto at = jid.find('@');
            const std::string bare = (at != std::string::npos) ? jid.substr(0, at) : jid;
            if (name != bare) {
                cmap[jid] = name;
                cmap[bare] = name;
                db.upsert_contact_lid({jid, name, bare, lid, "override", ""});
                files_renamed += db.update_chat_name_by_jid(jid, sanitize_folder_name(name));
            }
        }
    }
    cfg_["contacts_map"] = cmap;
    save_config(cfg_);
    refresh_dashboard_stats();
    refresh_explorer();
    refresh_contacts();
    logger_->success("Saved contact & LID name overrides (" + std::to_string(files_renamed) + " indexed file rows updated).");
}

void MainWindow::import_contacts_file() {
    const QString p = QFileDialog::getOpenFileName(
        this,
        "Import Contacts (vCard .vcf or Google Contacts .csv)",
        "",
        "Contacts Files (*.vcf *.vcard *.csv);;All Files (*)");
    if (p.isEmpty()) return;
    const auto imported = parse_contacts_file(p.toStdString());
    if (imported.empty()) {
        QMessageBox::warning(this, "No Contacts Found", "Could not parse any phone/name entries from the selected file.");
        return;
    }
    nlohmann::json cmap = cfg_.contains("contacts_map") && cfg_["contacts_map"].is_object()
                              ? cfg_["contacts_map"]
                              : nlohmann::json::object();
    auto db = get_protected_db(cfg_);
    int files_renamed = 0;
    for (const auto& [digits, name] : imported) {
        const std::string full_jid = digits + "@s.whatsapp.net";
        cmap[digits] = name;
        cmap[full_jid] = name;
        db.upsert_contact_lid({full_jid, name, digits, "", "imported", ""});
        files_renamed += db.update_chat_name_by_jid(digits, sanitize_folder_name(name));
    }
    cfg_["contacts_map"] = cmap;
    save_config(cfg_);
    refresh_dashboard_stats();
    refresh_explorer();
    refresh_contacts();
    logger_->success("Imported " + std::to_string(imported.size()) + " contacts (" +
                     std::to_string(files_renamed) + " indexed file rows updated immediately).");
}

void MainWindow::import_client_secret_json() {
    const QString p = QFileDialog::getOpenFileName(this, "Import Google Cloud client_secret.json", "", "JSON Files (*.json)");
    if (p.isEmpty()) return;
    try {
        auto [cid, csec] = load_client_secrets_json(p.toStdString());
        ed_client_id_->setText(QString::fromStdString(cid));
        ed_client_secret_->setText(QString::fromStdString(csec));
        logger_->success("Imported Google Cloud OAuth Client ID and Secret.");
    } catch (const std::exception& exc) {
        QMessageBox::warning(this, "Invalid JSON", QString::fromUtf8(exc.what()));
    }
}

void MainWindow::import_config_json() {
    const QString p = QFileDialog::getOpenFileName(this, "Import Existing config.json", "", "JSON Files (*.json)");
    if (p.isEmpty()) return;
    try {
        std::ifstream f(p.toStdString());
        const auto loaded = nlohmann::json::parse(f);
        if (loaded.is_object()) {
            for (const auto& [k, v] : loaded.items()) cfg_[k] = v;
            save_config(cfg_);
            ed_key_hex_->setText(QString::fromStdString(cfg_.value("crypt15_key_hex", "")));
            ed_cache_dir_->setText(QString::fromStdString(cfg_.value("local_cache_dir", "")));
            logger_->success("Imported config.json settings.");
        }
    } catch (const std::exception& exc) {
        QMessageBox::warning(this, "Import Failed", QString::fromUtf8(exc.what()));
    }
}

void MainWindow::browse_local_cache() {
    const QString d = QFileDialog::getExistingDirectory(this, "Select Local Cache Directory");
    if (!d.isEmpty()) ed_cache_dir_->setText(d);
}

void MainWindow::browse_drive_folder() {
    save_settings_from_ui(true);
    if (!build_gdrive_client(cfg_).is_authorized()) {
        QMessageBox::information(this, "Authorize First", "Please authorize Google Drive before browsing Drive folders.");
        return;
    }
    DriveFolderPickerDialog dlg(cfg_, "Select FolderSync Master Folder (Read-Only)", this);
    if (dlg.exec() == QDialog::Accepted && !dlg.selected_id().empty()) {
        ed_src_folder_->setText(QString::fromStdString(dlg.selected_id()));
        cfg_["gdrive_source_folder_name"] = dlg.selected_name();
    }
}

void MainWindow::authorize_gdrive() {
    save_settings_from_ui(true);
    if (cfg_.value("gdrive_client_id", "").empty()) {
        QMessageBox::warning(this, "Missing Client ID", "Please enter your OAuth Client ID or import client_secret.json first.");
        return;
    }
    btn_authorize_->setEnabled(false);
    auth_status_lbl_->setText("Waiting for browser authorization...");
    auto cfg_copy = cfg_;
    std::thread([this, cfg_copy]() {
        try {
            auto client = build_gdrive_client(cfg_copy);
            const auto about = client.authorize_interactive(180);
            std::string email = "Connected";
            if (about.contains("user") && about["user"].is_object()) {
                email = about["user"].value("emailAddress", about["user"].value("displayName", "Connected"));
            }
            emit auth_finished_emitted(QString::fromStdString(email));
        } catch (const std::exception& exc) {
            emit auth_failed_emitted(QString::fromUtf8(exc.what()));
        }
    }).detach();
}

void MainWindow::disconnect_gdrive() {
    build_gdrive_client(cfg_).disconnect();
    update_cloud_badge();
    logger_->info("Disconnected Google Drive account token.");
}

void MainWindow::verify_and_heal_db() {
    auto db = get_protected_db(cfg_);
    const auto res = db.verify_and_heal();
    refresh_dashboard_stats();
    QMessageBox::information(this, "Database Integrity Check", QString::fromStdString(res.detail));
}

void MainWindow::save_settings_from_ui(bool silent) {
    cfg_["gdrive_client_id"] = ed_client_id_->text().trimmed().toStdString();
    cfg_["gdrive_client_secret"] = ed_client_secret_->text().trimmed().toStdString();
    cfg_["gdrive_source_folder_id"] = parse_drive_folder_id(ed_src_folder_->text().toStdString());
    cfg_.erase("gdrive_vault_folder_id");
    cfg_.erase("gdrive_vault_folder_name");
    cfg_["local_cache_dir"] = ed_cache_dir_->text().trimmed().toStdString();
    cfg_["crypt15_key_hex"] = ed_key_hex_->text().trimmed().toStdString();
    cfg_["sync_media"] = chk_media_->isChecked();
    cfg_["sync_databases"] = chk_dbs_->isChecked();
    cfg_["sync_wa_db"] = chk_wa_->isChecked();
    cfg_["include_sent_folder"] = chk_sent_->isChecked();
    cfg_["skip_stickers"] = chk_stickers_->isChecked();
    cfg_["auto_refile_pending"] = chk_refile_->isChecked();
    if (chk_close_to_tray_) cfg_["close_to_tray"] = chk_close_to_tray_->isChecked();
    if (chk_start_minimized_) cfg_["start_minimized_to_tray"] = chk_start_minimized_->isChecked();
    if (chk_tray_notify_) cfg_["tray_notifications"] = chk_tray_notify_->isChecked();
    cfg_["cloud_auto_sync"] = chk_auto_sync_->isChecked();
    cfg_["always_admin"] = chk_admin_->isChecked();
    cfg_["cloud_sync_interval_minutes"] = sp_interval_->value();
    cfg_["cloud_workers"] = sp_workers_->value();
    if (cmb_log_level_) {
        const LogLevel lv = parse_log_level(cmb_log_level_->currentText().toStdString());
        cfg_["log_level"] = log_level_to_string(lv);
        if (logger_) logger_->set_min_level(lv);
    }
    if (!self_test_mode_) save_config(cfg_);
    apply_auto_sync_schedule(true);
    if (!silent) logger_->success("Saved settings to config.json.");
}

void MainWindow::start_sync() {
    if (worker_running_.exchange(true)) return;
    save_settings_from_ui(true);
    stop_flag_ = false;
    btn_sync_->setEnabled(false);
    btn_refile_->setEnabled(false);
    btn_stop_->setEnabled(true);
    progress_bar_->setValue(0);
    eta_label_->setText("ETA: calculating...");
    auto cfg_copy = cfg_;
    std::thread([this, cfg_copy]() {
        try {
            const auto res = index_google_drive_master(
                cfg_copy,
                logger_.get(),
                [this](int d, int t, const std::string& msg, double eta) {
                    emit sync_progress_emitted(d, t, QString::fromStdString(msg), eta);
                },
                &stop_flag_);
            emit sync_finished_emitted(res.cancelled, res.indexed, res.unchanged, res.errors);
        } catch (const std::exception& exc) {
            emit sync_failed_emitted(QString::fromUtf8(exc.what()));
        }
    }).detach();
}

void MainWindow::start_recategorize() {
    if (worker_running_.exchange(true)) return;
    save_settings_from_ui(true);
    stop_flag_ = false;
    btn_refile_->setEnabled(false);
    auto cfg_copy = cfg_;
    std::thread([this, cfg_copy]() {
        try {
            const int moved = reresolve_pending_metadata(cfg_copy, logger_.get(), &stop_flag_);
            emit refile_finished_emitted(moved);
        } catch (const std::exception& exc) {
            emit refile_failed_emitted(QString::fromUtf8(exc.what()));
        }
    }).detach();
}

void MainWindow::stop_sync() {
    stop_flag_ = true;
    logger_->warn("Stop requested — finishing active cloud call...");
}

} // namespace wvs
