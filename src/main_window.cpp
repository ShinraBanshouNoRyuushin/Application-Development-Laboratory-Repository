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
#include <QDir>
#include <QEvent>
#include <QFileDialog>
#include <QGridLayout>
#include <QGroupBox>
#include <QGuiApplication>
#include <QHBoxLayout>
#include <QHeaderView>
#include <QImageReader>
#include <QInputDialog>
#include <QKeyEvent>
#include <QMenu>
#include <QMessageBox>
#include <QMouseEvent>
#include <QMoveEvent>
#include <QPixmap>
#include <QPlainTextEdit>
#include <QResizeEvent>
#include <QScreen>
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
    int default_width;
    bool locked;
};

constexpr std::array<ColumnDef, 16> kExplorerColumns = {{
    {"serial_number", "Serial number", 124, true},
    {"file_name", "File Name", 240, false},
    {"chat_name", "Chat / Group", 175, false},
    {"category", "Category", 105, false},
    {"date_time", "Date & Time", 160, false},
    {"synced_from_pending_at", "Categorized At", 160, false},
    {"month", "Month", 90, false},
    {"size_bytes", "Size", 98, false},
    {"direction", "Direction", 92, false},
    {"sender_jid", "Sender JID", 175, false},
    {"mime_type", "MIME Type", 130, false},
    {"caption", "Caption", 210, false},
    {"message_id", "Message ID", 170, false},
    {"duration_sec", "Duration (s)", 95, false},
    {"dimensions", "Dimensions", 105, false},
    {"drive_file_id", "Drive File ID", 200, false},
}};

int find_column_index_by_key(const std::string& key) {
    for (size_t i = 0; i < kExplorerColumns.size(); ++i) {
        if (key == kExplorerColumns[i].key) return static_cast<int>(i);
    }
    return -1;
}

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
QLineEdit, QSpinBox, QComboBox, QTextEdit, QPlainTextEdit {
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
QLineEdit:focus, QSpinBox:focus, QComboBox:focus, QTextEdit:focus, QPlainTextEdit:focus {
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
QTableWidget::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #475569;
    background-color: #0b1222;
}
QTableWidget::indicator:hover {
    border-color: #34d399;
}
QTableWidget::indicator:checked {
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

CellDetailDialog::CellDetailDialog(const QString& column_name,
                                   const QString& file_name,
                                   const QString& full_value,
                                   QWidget* parent)
    : QDialog(parent) {
    setWindowTitle(QString("Cell Detail — %1").arg(column_name));
    setMinimumSize(520, 260);
    resize(580, 300);
    setModal(false);

    auto* lay = new QVBoxLayout(this);
    lay->setContentsMargins(16, 14, 16, 14);
    lay->setSpacing(10);

    auto* top_row = new QHBoxLayout();
    auto* col_badge = new QLabel(column_name, this);
    col_badge->setStyleSheet(
        "background-color: #064e3b; color: #34d399; border: 1px solid #10b981; "
        "border-radius: 12px; padding: 4px 12px; font-weight: 700;");
    auto* meta_lbl = new QLabel(
        file_name.isEmpty() ? QString("%1 chars").arg(full_value.size())
                            : QString("File: %1  (%2 chars)").arg(file_name).arg(full_value.size()),
        this);
    meta_lbl->setStyleSheet("color: #94a3b8; font-size: 12px;");
    meta_lbl->setTextInteractionFlags(Qt::TextSelectableByMouse);
    top_row->addWidget(col_badge);
    top_row->addWidget(meta_lbl, 1);
    lay->addLayout(top_row);

    auto* editor = new QPlainTextEdit(this);
    editor->setReadOnly(true);
    editor->setPlainText(full_value);
    editor->setStyleSheet(
        "QPlainTextEdit { background-color: #09101f; color: #f8fafc; border: 1px solid #334155; "
        "border-radius: 8px; padding: 10px; font-size: 13px; }");
    lay->addWidget(editor, 1);

    auto* btn_row = new QHBoxLayout();
    btn_row->addStretch(1);
    auto* btn_copy = new QPushButton("Copy Full Value", this);
    btn_copy->setObjectName("PrimaryBtn");
    connect(btn_copy, &QPushButton::clicked, this, [full_value, btn_copy]() {
        QApplication::clipboard()->setText(full_value);
        btn_copy->setText("Copied!");
        QTimer::singleShot(1400, btn_copy, [btn_copy]() { btn_copy->setText("Copy Full Value"); });
    });
    auto* btn_close = new QPushButton("Close", this);
    connect(btn_close, &QPushButton::clicked, this, &QDialog::accept);
    btn_row->addWidget(btn_copy);
    btn_row->addWidget(btn_close);
    lay->addLayout(btn_row);
}

namespace {

bool is_previewable_image_file(const std::string& file_name, const std::string& mime_type) {
    std::string ext = std::filesystem::path(file_name).extension().string();
    std::transform(ext.begin(), ext.end(), ext.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    if (ext == ".jpg" || ext == ".jpeg" || ext == ".png" || ext == ".webp" || ext == ".bmp" || ext == ".gif") {
        return true;
    }
    return mime_type.rfind("image/", 0) == 0 && ext != ".was";
}

bool is_previewable_text_file(const std::string& file_name, const std::string& mime_type) {
    std::string ext = std::filesystem::path(file_name).extension().string();
    std::transform(ext.begin(), ext.end(), ext.begin(), [](unsigned char c) { return static_cast<char>(std::tolower(c)); });
    if (ext == ".txt" || ext == ".log" || ext == ".csv" || ext == ".json" || ext == ".xml" ||
        ext == ".md" || ext == ".vcf" || ext == ".ini" || ext == ".yaml" || ext == ".yml") {
        return true;
    }
    return mime_type.rfind("text/", 0) == 0;
}

} // namespace

HoverMiniViewer::HoverMiniViewer(QWidget* parent)
    : QFrame(parent, Qt::ToolTip | Qt::FramelessWindowHint | Qt::WindowStaysOnTopHint) {
    setAttribute(Qt::WA_ShowWithoutActivating, true);
    setAttribute(Qt::WA_TransparentForMouseEvents, true);
    setObjectName("HoverMiniViewer");
    setStyleSheet(
        "QFrame#HoverMiniViewer { background-color: #0b1222; border: 1px solid #10b981; border-radius: 10px; }");

    auto* lay = new QVBoxLayout(this);
    lay->setContentsMargins(10, 10, 10, 10);
    lay->setSpacing(8);

    auto* hdr = new QHBoxLayout();
    hdr->setSpacing(8);
    badge_lbl_ = new QLabel("FILE", this);
    badge_lbl_->setStyleSheet(
        "background-color: #064e3b; color: #34d399; border: 1px solid #10b981; "
        "border-radius: 8px; padding: 2px 8px; font-size: 11px; font-weight: 700;");
    title_lbl_ = new QLabel("", this);
    title_lbl_->setStyleSheet("color: #f8fafc; font-weight: 700; font-size: 12px;");
    title_lbl_->setWordWrap(false);
    size_lbl_ = new QLabel("", this);
    size_lbl_->setStyleSheet("color: #94a3b8; font-size: 11px; font-weight: 600;");
    hdr->addWidget(badge_lbl_);
    hdr->addWidget(title_lbl_, 1);
    hdr->addWidget(size_lbl_);
    lay->addLayout(hdr);

    image_lbl_ = new QLabel(this);
    image_lbl_->setAlignment(Qt::AlignCenter);
    image_lbl_->setStyleSheet(
        "background-color: #070d1a; border: 1px solid #1e293b; border-radius: 6px; padding: 4px; color: #94a3b8;");
    image_lbl_->setMinimumHeight(110);
    lay->addWidget(image_lbl_, 1);

    text_preview_ = new QPlainTextEdit(this);
    text_preview_->setReadOnly(true);
    text_preview_->setLineWrapMode(QPlainTextEdit::WidgetWidth);
    text_preview_->setStyleSheet(
        "QPlainTextEdit { background-color: #070d1a; color: #e2e8f0; border: 1px solid #1e293b; "
        "border-radius: 6px; padding: 6px; font-family: 'Consolas', 'Cascadia Mono', monospace; font-size: 11px; }");
    text_preview_->setVisible(false);
    lay->addWidget(text_preview_, 1);

    meta_card_lbl_ = new QLabel(this);
    meta_card_lbl_->setAlignment(Qt::AlignLeft | Qt::AlignTop);
    meta_card_lbl_->setWordWrap(true);
    meta_card_lbl_->setStyleSheet(
        "background-color: #070d1a; border: 1px solid #1e293b; border-radius: 6px; "
        "padding: 10px; color: #cbd5e1; font-size: 12px;");
    meta_card_lbl_->setVisible(false);
    lay->addWidget(meta_card_lbl_, 1);

    footer_lbl_ = new QLabel("", this);
    footer_lbl_->setStyleSheet("color: #94a3b8; font-size: 11px;");
    footer_lbl_->setWordWrap(true);
    lay->addWidget(footer_lbl_);

    set_dimensions(360, 320);
}

void HoverMiniViewer::set_dimensions(int width_px, int height_px) {
    viewer_width_ = std::clamp(width_px, 220, 960);
    viewer_height_ = std::clamp(height_px, 180, 820);
    setFixedSize(viewer_width_, viewer_height_);
}

void HoverMiniViewer::show_for_row(const SyncedFileRow& row,
                                   const std::filesystem::path& local_file,
                                   bool fetching_remote,
                                   const QPoint& global_pos) {
    current_file_key_ = row.file_key;
    render_content(row, local_file, fetching_remote);
    position_near(global_pos);
    show();
    raise();
}

void HoverMiniViewer::update_loaded_file(const SyncedFileRow& row, const std::filesystem::path& local_file) {
    if (row.file_key != current_file_key_ || !isVisible()) return;
    render_content(row, local_file, false);
}

void HoverMiniViewer::update_fetch_error(const QString& err_text) {
    if (!isVisible()) return;
    image_lbl_->setVisible(true);
    text_preview_->setVisible(false);
    meta_card_lbl_->setVisible(false);
    image_lbl_->setPixmap(QPixmap());
    image_lbl_->setText(QString("Preview unavailable:\n%1").arg(err_text));
}

void HoverMiniViewer::render_content(const SyncedFileRow& row,
                                     const std::filesystem::path& local_file,
                                     bool fetching_remote) {
    const QString cat = row.category.empty() ? QString("File") : QString::fromStdString(row.category);
    badge_lbl_->setText(cat.toUpper());
    const QFontMetrics fm(title_lbl_->font());
    const QString full_name = QString::fromStdString(row.file_name);
    title_lbl_->setText(fm.elidedText(full_name, Qt::ElideMiddle, std::max(100, viewer_width_ - 155)));
    size_lbl_->setText(format_bytes_q(row.size_bytes));

    QString footer = QString("Chat: %1  |  %2")
                         .arg(QString::fromStdString(row.chat_name.empty() ? "_Pending_Next_Backup" : row.chat_name))
                         .arg(QString::fromStdString(row.date_time.empty() ? "Unknown date" : row.date_time));

    std::error_code ec;
    const bool has_local = !local_file.empty() && std::filesystem::exists(local_file, ec) &&
                           std::filesystem::file_size(local_file, ec) > 0;

    image_lbl_->setVisible(false);
    text_preview_->setVisible(false);
    meta_card_lbl_->setVisible(false);

    const int content_w = std::max(140, viewer_width_ - 32);
    const int content_h = std::max(90, viewer_height_ - 96);

    if (is_previewable_image_file(row.file_name, row.mime_type)) {
        image_lbl_->setVisible(true);
        if (has_local) {
            QImageReader reader(QString::fromStdString(local_file.string()));
            reader.setAutoTransform(true);
            const QImage img = reader.read();
            if (!img.isNull()) {
                const QPixmap pm = QPixmap::fromImage(img).scaled(
                    content_w, content_h, Qt::KeepAspectRatio, Qt::SmoothTransformation);
                image_lbl_->setPixmap(pm);
                image_lbl_->setText("");
                footer += QString("  |  %1x%2 px").arg(img.width()).arg(img.height());
            } else {
                image_lbl_->setPixmap(QPixmap());
                image_lbl_->setText("Image preview could not be decoded.");
            }
        } else if (fetching_remote) {
            image_lbl_->setPixmap(QPixmap());
            image_lbl_->setText("Loading image preview from Google Drive...");
        } else {
            image_lbl_->setPixmap(QPixmap());
            image_lbl_->setText("Image not cached locally.\nAuthorize Google Drive or double-click to fetch.");
        }
    } else if (is_previewable_text_file(row.file_name, row.mime_type) && has_local) {
        text_preview_->setVisible(true);
        std::ifstream tf(local_file, std::ios::binary);
        std::string buf(4096, '\0');
        tf.read(buf.data(), static_cast<std::streamsize>(buf.size()));
        buf.resize(static_cast<size_t>(tf.gcount()));
        text_preview_->setPlainText(QString::fromUtf8(buf.c_str(), static_cast<int>(buf.size())));
    } else {
        meta_card_lbl_->setVisible(true);
        QStringList info;
        info << QString("<b>File:</b> %1").arg(full_name.toHtmlEscaped());
        if (!row.mime_type.empty()) {
            info << QString("<b>MIME Type:</b> %1").arg(QString::fromStdString(row.mime_type).toHtmlEscaped());
        }
        info << QString("<b>Category:</b> %1  |  <b>Direction:</b> %2")
                    .arg(cat.toHtmlEscaped(), QString::fromStdString(row.direction.empty() ? "Unknown" : row.direction).toHtmlEscaped());
        if (row.width > 0 && row.height > 0) {
            info << QString("<b>Resolution:</b> %1x%2").arg(row.width).arg(row.height);
        }
        if (row.duration_sec > 0) {
            info << QString("<b>Duration:</b> %1 s").arg(row.duration_sec);
        }
        if (!row.synced_from_pending_at.empty()) {
            info << QString("<b>Categorized At:</b> %1").arg(QString::fromStdString(row.synced_from_pending_at).toHtmlEscaped());
        }
        if (!row.caption.empty()) {
            QString cap = QString::fromStdString(row.caption);
            if (cap.size() > 180) cap = cap.left(177) + "...";
            info << QString("<b>Caption:</b> %1").arg(cap.toHtmlEscaped());
        }
        info << (has_local ? "<span style='color:#34d399;'>Cached locally — double-click to open</span>"
                           : "<span style='color:#38bdf8;'>Double-click to open locally or check to Download</span>");
        meta_card_lbl_->setText(info.join("<br>"));
    }
    footer_lbl_->setText(footer);
}

void HoverMiniViewer::position_near(const QPoint& global_pos) {
    QPoint target = global_pos + QPoint(22, 18);
    QScreen* scr = QGuiApplication::screenAt(global_pos);
    if (!scr) scr = QGuiApplication::primaryScreen();
    if (scr) {
        const QRect avail = scr->availableGeometry();
        if (target.x() + viewer_width_ > avail.right() - 8) {
            target.setX(global_pos.x() - viewer_width_ - 18);
        }
        if (target.y() + viewer_height_ > avail.bottom() - 8) {
            target.setY(global_pos.y() - viewer_height_ - 18);
        }
        target.setX(std::clamp(target.x(), avail.left() + 8, std::max(avail.left() + 8, avail.right() - viewer_width_ - 8)));
        target.setY(std::clamp(target.y(), avail.top() + 8, std::max(avail.top() + 8, avail.bottom() - viewer_height_ - 8)));
    }
    move(target);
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
    auto alive = alive_;
    logger_ = std::make_shared<TraceLogger>(session_log_path_, [this, alive](const std::string& lvl, const std::string& msg) {
        if (alive && alive->load()) {
            emit log_emitted(QString::fromStdString(lvl), QString::fromStdString(msg));
        }
    }, init_lvl);

    ui_state_save_timer_ = new QTimer(this);
    ui_state_save_timer_->setSingleShot(true);
    ui_state_save_timer_->setInterval(400);
    connect(ui_state_save_timer_, &QTimer::timeout, this, &MainWindow::save_ui_state_now);

    cell_click_timer_ = new QTimer(this);
    cell_click_timer_->setSingleShot(true);
    cell_click_timer_->setInterval(220);
    connect(cell_click_timer_, &QTimer::timeout, this, [this]() {
        if (pending_click_table_ && pending_click_row_ >= 0 && pending_click_col_ >= 0) {
            show_cell_detail_popup(pending_click_table_, pending_click_row_, pending_click_col_);
        }
        pending_click_table_ = nullptr;
        pending_click_row_ = -1;
        pending_click_col_ = -1;
    });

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
        refresh_all_explorers();
        refresh_contacts();
        if (cfg_.value("cloud_auto_sync", false) && auto_sync_timer_) {
            const int mins = std::max(1, cfg_.value("cloud_sync_interval_minutes", 15));
            auto_sync_timer_->start(mins * 60 * 1000);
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
        update_sync_countdown();
    }, Qt::QueuedConnection);
    connect(this, &MainWindow::refile_finished_emitted, this, [this](int moved) {
        worker_running_ = false;
        btn_refile_->setEnabled(true);
        logger_->success("Re-resolve complete: " + std::to_string(moved) + " pending database records enriched locally.");
        refresh_dashboard_stats();
        refresh_all_explorers();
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
    connect(this, &MainWindow::preview_ready_emitted, this, [this](const QString& fid, const QString& p) {
        {
            std::lock_guard<std::mutex> lk(preview_mu_);
            inflight_previews_.erase(fid.toStdString());
        }
        const QString native_p = QDir::toNativeSeparators(p);
        status_lbl_->setText("Opened locally: " + native_p);
        logger_->success("Opened locally: " + native_p.toStdString());
        QDesktopServices::openUrl(QUrl::fromLocalFile(native_p));
    }, Qt::QueuedConnection);
    connect(this, &MainWindow::preview_failed_emitted, this, [this](const QString& fid, const QString& err) {
        {
            std::lock_guard<std::mutex> lk(preview_mu_);
            inflight_previews_.erase(fid.toStdString());
        }
        status_lbl_->setText("Local open failed: " + err);
        logger_->error("Local open failed: " + err.toStdString());
        QMessageBox::warning(this, "Local Open Failed", err);
    }, Qt::QueuedConnection);

    hover_viewer_ = new HoverMiniViewer(this);
    hover_viewer_->set_dimensions(cfg_.value("hover_preview_width", 360),
                                  cfg_.value("hover_preview_height", 320));
    hover_timer_ = new QTimer(this);
    hover_timer_->setSingleShot(true);
    connect(hover_timer_, &QTimer::timeout, this, [this]() {
        if (hover_view_ && hover_row_ >= 0) {
            show_hover_preview_for_row(*hover_view_, hover_row_, hover_global_pos_);
        }
    });

    connect(this, &MainWindow::hover_preview_ready_emitted, this,
            [this](std::uint64_t gen, const QString& fk, const QString& path_str) {
                if (!hover_viewer_ || gen != hover_generation_ || fk.toStdString() != hover_file_key_) return;
                if (!hover_view_ || hover_row_ < 0) return;
                if (const auto* r = row_data_for_table_row(*hover_view_, hover_row_)) {
                    if (r->file_key == fk.toStdString()) {
                        hover_viewer_->update_loaded_file(*r, std::filesystem::path(path_str.toStdString()));
                    }
                }
            }, Qt::QueuedConnection);

    connect(this, &MainWindow::hover_preview_failed_emitted, this,
            [this](std::uint64_t gen, const QString& fk, const QString& err) {
                if (!hover_viewer_ || gen != hover_generation_ || fk.toStdString() != hover_file_key_) return;
                hover_viewer_->update_fetch_error(err);
            }, Qt::QueuedConnection);

    connect(this, &MainWindow::download_progress_emitted, this,
            [this](int done, int total, const QString& fn) {
                if (download_btn_) {
                    download_btn_->setText(QString("Downloading %1/%2...").arg(done).arg(total));
                }
                if (status_lbl_) {
                    status_lbl_->setText(QString("Saving (%1/%2): %3").arg(done).arg(total).arg(fn));
                }
            }, Qt::QueuedConnection);

    connect(this, &MainWindow::download_finished_emitted, this,
            [this](int saved, int failed, const QString& target_dir) {
                download_running_ = false;
                update_download_button();
                const QString summary = QString("Saved %1 file(s) to %2%3")
                                            .arg(saved)
                                            .arg(QDir::toNativeSeparators(target_dir))
                                            .arg(failed > 0 ? QString(" (%1 failed)").arg(failed) : QString());
                if (status_lbl_) status_lbl_->setText(summary);
                if (logger_) {
                    if (failed > 0) logger_->warn(summary.toStdString());
                    else logger_->success(summary.toStdString());
                }
            }, Qt::QueuedConnection);

    setWindowTitle(QString("%1 v%2").arg(kAppName, kAppVersion));
    app_icon_ = QIcon(":/icons/app_icon.ico");
    if (!app_icon_.isNull()) setWindowIcon(app_icon_);

    build_ui();
    restore_window_geometry();
    setup_tray();

    auto_sync_timer_ = new QTimer(this);
    connect(auto_sync_timer_, &QTimer::timeout, this, &MainWindow::start_sync);
    countdown_timer_ = new QTimer(this);
    countdown_timer_->setInterval(1000);
    connect(countdown_timer_, &QTimer::timeout, this, &MainWindow::update_sync_countdown);
    apply_auto_sync_schedule(true);

    refresh_dashboard_stats();
    refresh_all_explorers();
    refresh_contacts();
    update_cloud_badge();
    ui_initialized_ = true;
    logger_->info("Session log file: " + session_log_path_.string());
}

MainWindow::~MainWindow() {
    if (alive_) alive_->store(false);
    cancel_hover_preview();
    close_logger();
}

void MainWindow::close_logger() {
    if (logger_) logger_->close();
}

void MainWindow::restore_window_geometry() {
    const int saved_w = std::clamp(cfg_.value("window_width", 1240), 820, 3840);
    const int saved_h = std::clamp(cfg_.value("window_height", 780), 560, 2160);
    resize(saved_w, saved_h);

    const int saved_x = cfg_.value("window_x", -1);
    const int saved_y = cfg_.value("window_y", -1);
    if (saved_x >= 0 && saved_y >= 0) {
        const QRect candidate(saved_x, saved_y, saved_w, saved_h);
        bool on_screen = false;
        for (QScreen* scr : QGuiApplication::screens()) {
            if (scr && scr->availableGeometry().intersects(candidate.adjusted(40, 40, -40, -40))) {
                on_screen = true;
                break;
            }
        }
        if (on_screen) move(saved_x, saved_y);
    }

    if (cfg_.value("window_maximized", false) && !self_test_mode_) {
        setWindowState(windowState() | Qt::WindowMaximized);
    }

    auto restore_splitter = [&](QSplitter* sp, const char* key) {
        if (!sp || !cfg_.contains(key) || !cfg_[key].is_array() || cfg_[key].size() != 2) return;
        const int s0 = std::max(180, cfg_[key][0].get<int>());
        const int s1 = std::max(360, cfg_[key][1].get<int>());
        sp->setSizes({s0, s1});
    };
    restore_splitter(explorer_view_.splitter, "explorer_splitter_sizes");
    restore_splitter(pending_view_.splitter, "pending_splitter_sizes");
}

void MainWindow::schedule_ui_state_save() {
    if (!ui_initialized_) return;
    if (ui_state_save_timer_) ui_state_save_timer_->start();
}

void MainWindow::save_ui_state_now() {
    if (!isMinimized()) {
        const bool maxd = isMaximized();
        cfg_["window_maximized"] = maxd;
        if (!maxd) {
            const QRect g = geometry();
            if (g.width() >= 640 && g.height() >= 480) {
                cfg_["window_width"] = g.width();
                cfg_["window_height"] = g.height();
                cfg_["window_x"] = g.x();
                cfg_["window_y"] = g.y();
            }
        }
    }
    if (explorer_view_.splitter) {
        const auto sz = explorer_view_.splitter->sizes();
        if (sz.size() == 2 && sz[0] > 0 && sz[1] > 0) {
            cfg_["explorer_splitter_sizes"] = nlohmann::json::array({sz[0], sz[1]});
        }
    }
    if (pending_view_.splitter) {
        const auto sz = pending_view_.splitter->sizes();
        if (sz.size() == 2 && sz[0] > 0 && sz[1] > 0) {
            cfg_["pending_splitter_sizes"] = nlohmann::json::array({sz[0], sz[1]});
        }
    }
    save_view_layout(explorer_view_, false);
    save_view_layout(pending_view_, false);
    if (!self_test_mode_) save_config(cfg_);
}

void MainWindow::resizeEvent(QResizeEvent* event) {
    QMainWindow::resizeEvent(event);
    schedule_ui_state_save();
}

void MainWindow::moveEvent(QMoveEvent* event) {
    QMainWindow::moveEvent(event);
    schedule_ui_state_save();
}

void MainWindow::closeEvent(QCloseEvent* event) {
    save_ui_state_now();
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
    if (alive_) alive_->store(false);
    cancel_hover_preview();
    if (auto_sync_timer_) auto_sync_timer_->stop();
    if (countdown_timer_) countdown_timer_->stop();
    if (tray_) tray_->hide();
    close_logger();
    QMainWindow::closeEvent(event);
}

void MainWindow::restore_from_tray() {
    show();
    setWindowState((windowState() & ~Qt::WindowMinimized) | Qt::WindowActive);
    if (cfg_.value("window_maximized", false)) {
        showMaximized();
    } else {
        showNormal();
    }
    raise();
    activateWindow();
}

void MainWindow::quit_application() {
    save_ui_state_now();
    really_quit_ = true;
    stop_flag_ = true;
    if (alive_) alive_->store(false);
    cancel_hover_preview();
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
        save_settings_from_ui(true, true);
        if (logger_) logger_->info(checked ? "Enabled Background Auto-Sync from system tray."
                                           : "Paused Background Auto-Sync from system tray.");
    });
    menu->addAction("Sync && Tray Settings...", this, [this]() {
        restore_from_tray();
        if (tabs_ && settings_tab_) tabs_->setCurrentWidget(settings_tab_);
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
    download_btn_ = new QPushButton("Download", this);
    download_btn_->setObjectName("PrimaryBtn");
    download_btn_->setCursor(Qt::PointingHandCursor);
    download_btn_->setToolTip("Save all checked files immediately to Default Save Path (no Save As dialog)");
    download_btn_->setStyleSheet(
        "QPushButton { background-color: #059669; color: #ffffff; border: 1px solid #10b981; "
        "border-radius: 14px; padding: 5px 16px; font-weight: 700; } "
        "QPushButton:hover { background-color: #10b981; } "
        "QPushButton:disabled { background-color: #1e293b; color: #64748b; border-color: #334155; }");
    download_btn_->setVisible(false);
    connect(download_btn_, &QPushButton::clicked, this, &MainWindow::start_selected_download);
    hdr->addWidget(download_btn_);
    sync_badge_ = new QPushButton("Auto-Sync: Off", this);
    sync_badge_->setCursor(Qt::PointingHandCursor);
    sync_badge_->setToolTip("Click to configure Background Auto-Sync & System Tray settings");
    connect(sync_badge_, &QPushButton::clicked, this, [this]() {
        if (tabs_ && settings_tab_) tabs_->setCurrentWidget(settings_tab_);
    });
    hdr->addWidget(sync_badge_);
    cloud_badge_ = new QLabel("Google Drive: Not Connected", this);
    cloud_badge_->setStyleSheet("background-color: #1e293b; color: #fbbf24; border: 1px solid #f59e0b; border-radius: 14px; padding: 5px 14px; font-weight: 600;");
    hdr->addWidget(cloud_badge_);
    main_lay->addLayout(hdr);

    explorer_view_.cfg_prefix = "";
    explorer_view_.pending_only = false;
    pending_view_.cfg_prefix = "pending_";
    pending_view_.pending_only = true;

    tabs_ = new QTabWidget(this);
    dashboard_tab_ = build_dashboard_tab();
    explorer_tab_ = build_explorer_view(
        explorer_view_,
        "Filter chats or groups...",
        "Global search across ALL chats (filename, category, date, caption, categorized timestamp)...",
        "Tip: Hover a row for Mini-Viewer preview. Check boxes or use Ctrl+Click / Shift+Click / Ctrl+A to spawn the top-bar Download button. Single-click a cell for full text, double-click to open locally.");
    pending_tab_ = build_explorer_view(
        pending_view_,
        "Filter awaiting buckets...",
        "Search awaiting backup items (filename, bucket, category, date, caption)...",
        "Tip: 1:1 parity with Vault Explorer — hover for Mini-Viewer preview, check / Ctrl+Click / Shift+Click to Download directly into 'Awaiting Backup', double-click to open locally, or right-click to Assign to Chat.");
    contacts_tab_ = build_contacts_tab();
    settings_tab_ = build_settings_tab();

    tabs_->addTab(dashboard_tab_, "Dashboard && Index");
    tabs_->addTab(explorer_tab_, "Vault Explorer");
    tabs_->addTab(pending_tab_, "Awaiting Backup (0)");
    tabs_->addTab(contacts_tab_, "Contacts && LID Mapper");
    tabs_->addTab(settings_tab_, "Settings && Google Drive");
    connect(tabs_, &QTabWidget::currentChanged, this, [this](int) {
        cancel_hover_preview();
        update_download_button();
    });
    main_lay->addWidget(tabs_, 1);
}

QWidget* MainWindow::build_dashboard_tab() {
    auto* w = new QWidget(this);
    auto* lay = new QVBoxLayout(w);
    lay->setSpacing(12);

    auto* cards = new QHBoxLayout();
    card_files_ = new StatCard("Indexed Cloud Files", "0", "#10b981", w);
    card_chats_ = new StatCard("Chats & Groups", "0", "#38bdf8", w);
    card_pending_ = new StatCard("Awaiting Backup", "0", "#f59e0b", w);
    card_size_ = new StatCard("Total Vault Size", "0 B", "#a78bfa", w);
    card_db_ = new StatCard("Protected Local DB", "Healthy", "#34d399", w);
    cards->addWidget(card_files_);
    cards->addWidget(card_chats_);
    cards->addWidget(card_pending_);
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
        QDesktopServices::openUrl(QUrl::fromLocalFile(QDir::toNativeSeparators(QString::fromStdString(d.string()))));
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

QWidget* MainWindow::build_explorer_view(ExplorerView& view,
                                         const QString& filter_placeholder,
                                         const QString& search_placeholder,
                                         const QString& tip_text) {
    auto* w = new QWidget(this);
    view.container = w;
    auto* lay = new QVBoxLayout(w);
    lay->setSpacing(8);

    auto* top = new QHBoxLayout();
    view.chat_filter = new QLineEdit(w);
    view.chat_filter->setPlaceholderText(filter_placeholder);
    connect(view.chat_filter, &QLineEdit::textChanged, this, [this, &view]() { filter_view_bucket_list(view); });

    view.global_search = new QLineEdit(w);
    view.global_search->setPlaceholderText(search_placeholder);
    connect(view.global_search, &QLineEdit::textChanged, this, [this, &view]() { populate_view_table(view); });

    auto* btn_csv = new QPushButton("Export CSV", w);
    connect(btn_csv, &QPushButton::clicked, this, [this, &view]() { export_view_csv(view); });
    auto* btn_ref = new QPushButton("Refresh", w);
    connect(btn_ref, &QPushButton::clicked, this, [this]() {
        refresh_dashboard_stats();
        refresh_all_explorers();
    });

    top->addWidget(view.chat_filter, 2);
    top->addWidget(view.global_search, 4);
    top->addWidget(btn_csv);
    top->addWidget(btn_ref);
    lay->addLayout(top);

    view.splitter = new QSplitter(Qt::Horizontal, w);
    connect(view.splitter, &QSplitter::splitterMoved, this, [this](int, int) { schedule_ui_state_save(); });

    view.chat_list = new QListWidget(view.splitter);
    view.chat_list->setMinimumWidth(220);
    connect(view.chat_list, &QListWidget::currentItemChanged, this, [this, &view](QListWidgetItem*, QListWidgetItem*) {
        populate_view_table(view);
    });

    view.table = new QTableWidget(0, static_cast<int>(kExplorerColumns.size()), view.splitter);
    QStringList hdrs;
    for (const auto& c : kExplorerColumns) hdrs << QString::fromUtf8(c.label);
    view.table->setHorizontalHeaderLabels(hdrs);
    view.table->verticalHeader()->setVisible(false);
    view.table->setAlternatingRowColors(true);
    view.table->setSelectionBehavior(QAbstractItemView::SelectRows);
    view.table->setSelectionMode(QAbstractItemView::ExtendedSelection);
    view.table->setEditTriggers(QAbstractItemView::NoEditTriggers);
    view.table->setSortingEnabled(true);
    view.table->setContextMenuPolicy(Qt::CustomContextMenu);
    view.table->setMouseTracking(true);
    view.table->viewport()->setMouseTracking(true);
    view.table->installEventFilter(this);
    view.table->viewport()->installEventFilter(this);

    connect(view.table, &QWidget::customContextMenuRequested, this, [this, &view](const QPoint& pos) {
        view_row_menu(view, pos);
    });
    connect(view.table, &QTableWidget::cellClicked, this, [this, &view](int r, int c) {
        handle_cell_single_click(view, r, c);
    });
    connect(view.table, &QTableWidget::cellDoubleClicked, this, [this, &view](int r, int c) {
        if (cell_click_timer_) cell_click_timer_->stop();
        pending_click_table_ = nullptr;
        open_view_row_default(view, r, c);
    });

    auto* hdr = view.table->horizontalHeader();
    hdr->setContextMenuPolicy(Qt::CustomContextMenu);
    connect(hdr, &QWidget::customContextMenuRequested, this, [this, &view](const QPoint& pos) {
        view_header_menu(view, pos);
    });
    hdr->setSectionResizeMode(QHeaderView::Interactive);
    hdr->setSectionsMovable(true);
    hdr->setFirstSectionMovable(false); // Keep logical column 0 ("Serial number") permanently locked!
    hdr->setStretchLastSection(true);
    hdr->setSortIndicatorShown(true);

    apply_view_layout(view);

    connect(hdr, &QHeaderView::sectionMoved, this, [this, &view](int logical, int, int new_visual) {
        if (view.restoring_layout) return;
        auto* h = view.table->horizontalHeader();
        if (logical == 0 && new_visual != 0) {
            view.restoring_layout = true;
            h->moveSection(new_visual, 0);
            view.restoring_layout = false;
            return;
        }
        // Ensure Serial number remains strictly at visual index 0 even if another column was dragged before it
        if (h->visualIndex(0) != 0) {
            view.restoring_layout = true;
            h->moveSection(h->visualIndex(0), 0);
            view.restoring_layout = false;
        }
        save_view_layout(view, true);
    });
    connect(hdr, &QHeaderView::sectionResized, this, [this, &view](int, int, int) {
        if (view.restoring_layout) return;
        schedule_ui_state_save();
    });
    connect(hdr, &QHeaderView::sortIndicatorChanged, this, [this, &view](int logical, Qt::SortOrder) {
        if (view.restoring_layout) return;
        if (logical == 0) {
            // Serial number is always sequential 1..N; keep display cleanly numbered
            renumber_serial_column(view.table);
            return;
        }
        renumber_serial_column(view.table);
        save_view_layout(view, true);
    });

    view.splitter->setStretchFactor(0, 1);
    view.splitter->setStretchFactor(1, 3);
    lay->addWidget(view.splitter, 1);

    auto* tip = new QLabel(tip_text, w);
    tip->setStyleSheet("color: #64748b; font-size: 12px;");
    tip->setWordWrap(true);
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

    // 2. Drive Master Source Folder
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

    // 3b. Hover Mini-Viewer & One-Click Download Settings
    auto* g_ux = new QGroupBox("Hover Mini-Viewer && One-Click Download Settings", container);
    auto* gl_ux = new QGridLayout(g_ux);
    chk_hover_preview_enabled_ = new QCheckBox("Enable Hover Mini-Viewer popup on Vault Explorer && Awaiting Backup", g_ux);
    chk_hover_preview_enabled_->setChecked(cfg_.value("hover_preview_enabled", true));

    sp_hover_delay_ = new QSpinBox(g_ux);
    sp_hover_delay_->setRange(50, 5000);
    sp_hover_delay_->setSingleStep(50);
    sp_hover_delay_->setValue(cfg_.value("hover_preview_delay_ms", 450));
    sp_hover_delay_->setSuffix(" ms");
    sp_hover_delay_->setMinimumHeight(32);

    sp_hover_width_ = new QSpinBox(g_ux);
    sp_hover_width_->setRange(220, 960);
    sp_hover_width_->setSingleStep(20);
    sp_hover_width_->setValue(cfg_.value("hover_preview_width", 360));
    sp_hover_width_->setSuffix(" px");
    sp_hover_width_->setMinimumHeight(32);

    sp_hover_height_ = new QSpinBox(g_ux);
    sp_hover_height_->setRange(180, 820);
    sp_hover_height_->setSingleStep(20);
    sp_hover_height_->setValue(cfg_.value("hover_preview_height", 320));
    sp_hover_height_->setSuffix(" px");
    sp_hover_height_->setMinimumHeight(32);

    auto* hover_dim_row = new QHBoxLayout();
    hover_dim_row->setSpacing(12);
    hover_dim_row->addWidget(new QLabel("Spawn Delay:", g_ux));
    hover_dim_row->addWidget(sp_hover_delay_);
    hover_dim_row->addWidget(new QLabel("Width:", g_ux));
    hover_dim_row->addWidget(sp_hover_width_);
    hover_dim_row->addWidget(new QLabel("Height:", g_ux));
    hover_dim_row->addWidget(sp_hover_height_);
    hover_dim_row->addStretch(1);

    ed_download_dir_ = new QLineEdit(QString::fromStdString(cfg_.value("default_download_dir", "")), g_ux);
    ed_download_dir_->setPlaceholderText("Blank = ./saved_files inside WVS directory (saves immediately without Save As dialog)");
    auto* btn_b_dl = new QPushButton("Browse...", g_ux);
    connect(btn_b_dl, &QPushButton::clicked, this, &MainWindow::browse_download_dir);

    chk_download_subfolders_ = new QCheckBox(
        "Create sub-folders per Chat / Phone Number (or 'Awaiting Backup' for pending items) when downloading", g_ux);
    chk_download_subfolders_->setChecked(cfg_.value("download_create_subfolders", true));

    gl_ux->addWidget(chk_hover_preview_enabled_, 0, 0, 1, 3);
    gl_ux->addLayout(hover_dim_row, 1, 0, 1, 3);
    gl_ux->addWidget(new QLabel("Default Save Path:", g_ux), 2, 0);
    gl_ux->addWidget(ed_download_dir_, 2, 1);
    gl_ux->addWidget(btn_b_dl, 2, 2);
    gl_ux->addWidget(chk_download_subfolders_, 3, 0, 1, 3);
    lay->addWidget(g_ux);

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
    connect(chk_auto_sync_, &QCheckBox::toggled, this, [this](bool) { save_settings_from_ui(true, true); });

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
    connect(sp_interval_, QOverload<int>::of(&QSpinBox::valueChanged), this, [this](int) { save_settings_from_ui(true, true); });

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
    connect(btn_save, &QPushButton::clicked, this, [this]() { save_settings_from_ui(false, true); });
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
    if (card_pending_) card_pending_->set_value(QString::number(st.pending_files));
    card_size_->set_value(format_bytes_q(st.total_bytes));
    card_db_->set_value(QString("Healthy (%1 snaps)").arg(st.snapshot_count));
    if (tabs_ && pending_tab_) {
        const int idx = tabs_->indexOf(pending_tab_);
        if (idx >= 0) {
            tabs_->setTabText(idx, QString("Awaiting Backup (%1)").arg(st.pending_files));
        }
    }
}

void MainWindow::apply_view_layout(ExplorerView& view) {
    if (!view.table) return;
    view.restoring_layout = true;
    auto* hdr = view.table->horizontalHeader();
    hdr->blockSignals(true);

    const std::string vis_key = view.cfg_prefix + "visible_columns";
    const std::string ord_key = view.cfg_prefix + "column_order";
    const std::string wid_key = view.cfg_prefix + "column_widths";
    const std::string sort_col_key = view.cfg_prefix + "sort_column";
    const std::string sort_ord_key = view.cfg_prefix + "sort_order";

    // 1. Visible columns (Serial number is always visible & locked)
    std::set<std::string> vis;
    if (cfg_.contains(vis_key) && cfg_[vis_key].is_array()) {
        for (const auto& v : cfg_[vis_key]) {
            if (v.is_string()) vis.insert(v.get<std::string>());
        }
    }
    if (vis.empty()) {
        vis = {"file_name", "chat_name", "category", "date_time", "size_bytes", "direction"};
        if (!view.pending_only) vis.insert("synced_from_pending_at");
    }
    vis.insert("serial_number");

    for (size_t i = 0; i < kExplorerColumns.size(); ++i) {
        const bool show = kExplorerColumns[i].locked || vis.contains(kExplorerColumns[i].key);
        view.table->setColumnHidden(static_cast<int>(i), !show);
    }

    // 2. Column order (keep logical 0 "Serial number" locked at visual 0)
    if (hdr->visualIndex(0) != 0) hdr->moveSection(hdr->visualIndex(0), 0);
    if (cfg_.contains(ord_key) && cfg_[ord_key].is_array()) {
        int target_visual = 1;
        std::set<int> placed = {0};
        for (const auto& v : cfg_[ord_key]) {
            if (!v.is_string()) continue;
            const int logical = find_column_index_by_key(v.get<std::string>());
            if (logical <= 0 || placed.contains(logical)) continue;
            const int cur_visual = hdr->visualIndex(logical);
            if (cur_visual >= 0 && cur_visual != target_visual) {
                hdr->moveSection(cur_visual, target_visual);
            }
            placed.insert(logical);
            ++target_visual;
        }
    }

    // 3. Column widths
    const nlohmann::json* widths = (cfg_.contains(wid_key) && cfg_[wid_key].is_object()) ? &cfg_[wid_key] : nullptr;
    for (size_t i = 0; i < kExplorerColumns.size(); ++i) {
        int w = kExplorerColumns[i].default_width;
        if (widths && widths->contains(kExplorerColumns[i].key) && (*widths)[kExplorerColumns[i].key].is_number_integer()) {
            w = std::clamp((*widths)[kExplorerColumns[i].key].get<int>(), 48, 900);
        }
        view.table->setColumnWidth(static_cast<int>(i), w);
    }

    // 4. Sort indicator
    int sort_col = find_column_index_by_key(cfg_.value(sort_col_key, "date_time"));
    if (sort_col <= 0) sort_col = find_column_index_by_key("date_time");
    const Qt::SortOrder sort_ord =
        (cfg_.value(sort_ord_key, "desc") == "asc") ? Qt::AscendingOrder : Qt::DescendingOrder;
    hdr->setSortIndicator(sort_col, sort_ord);

    hdr->blockSignals(false);
    view.restoring_layout = false;
}

void MainWindow::save_view_layout(ExplorerView& view, bool write_disk) {
    if (!view.table) return;
    auto* hdr = view.table->horizontalHeader();

    const std::string vis_key = view.cfg_prefix + "visible_columns";
    const std::string ord_key = view.cfg_prefix + "column_order";
    const std::string wid_key = view.cfg_prefix + "column_widths";
    const std::string sort_col_key = view.cfg_prefix + "sort_column";
    const std::string sort_ord_key = view.cfg_prefix + "sort_order";

    nlohmann::json vis_arr = nlohmann::json::array();
    nlohmann::json wid_obj = nlohmann::json::object();
    for (size_t i = 0; i < kExplorerColumns.size(); ++i) {
        if (!view.table->isColumnHidden(static_cast<int>(i))) {
            vis_arr.push_back(kExplorerColumns[i].key);
            const int cw = view.table->columnWidth(static_cast<int>(i));
            if (cw >= 40) wid_obj[kExplorerColumns[i].key] = cw;
        }
    }
    // Preserve previously saved widths for currently hidden columns
    if (cfg_.contains(wid_key) && cfg_[wid_key].is_object()) {
        for (const auto& [k, v] : cfg_[wid_key].items()) {
            if (!wid_obj.contains(k)) wid_obj[k] = v;
        }
    }

    nlohmann::json ord_arr = nlohmann::json::array();
    for (int v = 0; v < static_cast<int>(kExplorerColumns.size()); ++v) {
        const int logical = hdr->logicalIndex(v);
        if (logical >= 0 && logical < static_cast<int>(kExplorerColumns.size())) {
            ord_arr.push_back(kExplorerColumns[static_cast<size_t>(logical)].key);
        }
    }

    int sort_sec = hdr->sortIndicatorSection();
    if (sort_sec <= 0 || sort_sec >= static_cast<int>(kExplorerColumns.size())) {
        sort_sec = find_column_index_by_key("date_time");
    }
    const std::string sort_dir = (hdr->sortIndicatorOrder() == Qt::AscendingOrder) ? "asc" : "desc";

    cfg_[vis_key] = vis_arr;
    cfg_[ord_key] = ord_arr;
    cfg_[wid_key] = wid_obj;
    cfg_[sort_col_key] = kExplorerColumns[static_cast<size_t>(sort_sec)].key;
    cfg_[sort_ord_key] = sort_dir;

    if (write_disk && !self_test_mode_) save_config(cfg_);
}

void MainWindow::renumber_serial_column(QTableWidget* table) {
    if (!table) return;
    const bool was_sorting = table->isSortingEnabled();
    table->setSortingEnabled(false);
    for (int r = 0; r < table->rowCount(); ++r) {
        if (auto* it = table->item(r, 0)) {
            it->setText(QString::number(r + 1));
        }
    }
    table->setSortingEnabled(was_sorting);
}

void MainWindow::view_header_menu(ExplorerView& view, const QPoint& pos) {
    QMenu menu(this);
    for (size_t i = 0; i < kExplorerColumns.size(); ++i) {
        const auto& col = kExplorerColumns[i];
        QAction* act = menu.addAction(
            col.locked ? QString("%1 (Locked)").arg(QString::fromUtf8(col.label))
                       : QString::fromUtf8(col.label));
        act->setCheckable(true);
        act->setChecked(col.locked ? true : !view.table->isColumnHidden(static_cast<int>(i)));
        if (col.locked) {
            act->setEnabled(false);
        } else {
            connect(act, &QAction::toggled, this, [this, &view, idx = static_cast<int>(i)](bool checked) {
                view.table->setColumnHidden(idx, !checked);
                save_view_layout(view, true);
            });
        }
    }
    menu.addSeparator();
    QAction* a_reset = menu.addAction("Reset Column Order && Widths");
    connect(a_reset, &QAction::triggered, this, [this, &view]() {
        auto* hdr = view.table->horizontalHeader();
        view.restoring_layout = true;
        hdr->blockSignals(true);
        for (int logical = 0; logical < static_cast<int>(kExplorerColumns.size()); ++logical) {
            const int cur_v = hdr->visualIndex(logical);
            if (cur_v != logical) hdr->moveSection(cur_v, logical);
            view.table->setColumnWidth(logical, kExplorerColumns[static_cast<size_t>(logical)].default_width);
        }
        hdr->blockSignals(false);
        view.restoring_layout = false;
        save_view_layout(view, true);
    });
    menu.exec(view.table->horizontalHeader()->mapToGlobal(pos));
}

void MainWindow::refresh_view(ExplorerView& view) {
    auto db = get_protected_db(cfg_);
    view.buckets = view.pending_only ? db.get_pending_bucket_counts() : db.get_chat_counts();
    filter_view_bucket_list(view);
    populate_view_table(view);
}

void MainWindow::refresh_all_explorers() {
    refresh_view(explorer_view_);
    refresh_view(pending_view_);
}

void MainWindow::filter_view_bucket_list(ExplorerView& view) {
    const QString prev_sel = view.chat_list->currentItem()
                                 ? view.chat_list->currentItem()->data(Qt::UserRole).toString()
                                 : QString("__ALL__");
    const QString q = view.chat_filter->text().trimmed().toLower();
    view.chat_list->blockSignals(true);
    view.chat_list->clear();
    int total = 0;
    for (const auto& [_, cnt] : view.buckets) total += cnt;
    const QString all_label = view.pending_only
                                  ? QString("All Awaiting Backup (%1)").arg(total)
                                  : QString("All Chats (%1)").arg(total);
    auto* all_it = new QListWidgetItem(all_label, view.chat_list);
    all_it->setData(Qt::UserRole, QString("__ALL__"));
    int restore_row = 0;
    for (const auto& [name, cnt] : view.buckets) {
        const QString qn = QString::fromStdString(name);
        if (!q.isEmpty() && !qn.toLower().contains(q)) continue;
        auto* it = new QListWidgetItem(QString("%1 (%2)").arg(qn).arg(cnt), view.chat_list);
        it->setData(Qt::UserRole, qn);
        if (qn == prev_sel) restore_row = view.chat_list->count() - 1;
    }
    view.chat_list->setCurrentRow(restore_row);
    view.chat_list->blockSignals(false);
}

void MainWindow::populate_view_table(ExplorerView& view) {
    auto* cur = view.chat_list->currentItem();
    const std::string bucket_sel = cur ? cur->data(Qt::UserRole).toString().toStdString() : "__ALL__";
    const std::string search = view.global_search->text().trimmed().toStdString();
    auto db = get_protected_db(cfg_);
    view.rows = view.pending_only
                    ? db.query_pending_files(bucket_sel, search)
                    : db.query_explorer_files(bucket_sel, search);

    view.restoring_layout = true;
    view.table->setSortingEnabled(false);
    view.table->setRowCount(static_cast<int>(view.rows.size()));
    for (int r = 0; r < static_cast<int>(view.rows.size()); ++r) {
        const auto& row = view.rows[static_cast<size_t>(r)];
        const QString dims = (row.width > 0 && row.height > 0) ? QString("%1x%2").arg(row.width).arg(row.height) : "";
        auto* serial_item = new SortableTableItem(QString::number(r + 1), r + 1, true);
        serial_item->setData(Qt::UserRole, r);
        serial_item->setFlags(serial_item->flags() | Qt::ItemIsUserCheckable);
        serial_item->setCheckState(view.checked_keys.contains(row.file_key) ? Qt::Checked : Qt::Unchecked);
        serial_item->setTextAlignment(Qt::AlignVCenter | Qt::AlignLeft);
        serial_item->setForeground(QColor("#94a3b8"));

        view.table->setItem(r, 0, serial_item);
        view.table->setItem(r, 1, new SortableTableItem(QString::fromStdString(row.file_name), 0, false));
        view.table->setItem(r, 2, new SortableTableItem(QString::fromStdString(row.chat_name), 0, false));
        view.table->setItem(r, 3, new SortableTableItem(QString::fromStdString(row.category), 0, false));
        view.table->setItem(r, 4, new SortableTableItem(QString::fromStdString(row.date_time), row.timestamp_ms, true));
        auto* cat_at_item = new SortableTableItem(QString::fromStdString(row.synced_from_pending_at), 0, false);
        if (!row.synced_from_pending_at.empty()) cat_at_item->setForeground(QColor("#34d399"));
        view.table->setItem(r, 5, cat_at_item);
        view.table->setItem(r, 6, new SortableTableItem(QString::fromStdString(row.month), 0, false));
        view.table->setItem(r, 7, new SortableTableItem(format_bytes_q(row.size_bytes), row.size_bytes, true));
        view.table->setItem(r, 8, new SortableTableItem(QString::fromStdString(row.direction), 0, false));
        view.table->setItem(r, 9, new SortableTableItem(QString::fromStdString(row.sender_jid), 0, false));
        view.table->setItem(r, 10, new SortableTableItem(QString::fromStdString(row.mime_type), 0, false));
        view.table->setItem(r, 11, new SortableTableItem(QString::fromStdString(row.caption), 0, false));
        view.table->setItem(r, 12, new SortableTableItem(QString::fromStdString(row.message_id), 0, false));
        view.table->setItem(r, 13, new SortableTableItem(row.duration_sec ? QString::number(row.duration_sec) : "", row.duration_sec, true));
        view.table->setItem(r, 14, new SortableTableItem(dims, 0, false));
        view.table->setItem(r, 15, new SortableTableItem(QString::fromStdString(row.drive_file_id), 0, false));
    }

    // Re-apply persisted sort column & direction, then renumber locked Serial number column 1..N
    const std::string sort_col_key = view.cfg_prefix + "sort_column";
    const std::string sort_ord_key = view.cfg_prefix + "sort_order";
    int sort_col = find_column_index_by_key(cfg_.value(sort_col_key, "date_time"));
    if (sort_col <= 0) sort_col = find_column_index_by_key("date_time");
    const Qt::SortOrder sort_ord =
        (cfg_.value(sort_ord_key, "desc") == "asc") ? Qt::AscendingOrder : Qt::DescendingOrder;

    view.table->sortItems(sort_col, sort_ord);
    view.table->horizontalHeader()->setSortIndicator(sort_col, sort_ord);
    renumber_serial_column(view.table);
    view.table->setSortingEnabled(true);
    view.restoring_layout = false;
    sync_table_check_visuals(view);
    update_download_button();
}

std::unique_ptr<CellDetailDialog> MainWindow::create_cell_detail_dialog(QTableWidget* table, int row_idx, int col_idx) {
    if (!table || row_idx < 0 || col_idx < 0 || col_idx >= static_cast<int>(kExplorerColumns.size())) return nullptr;
    auto* item = table->item(row_idx, col_idx);
    if (!item) return nullptr;
    const QString val = item->text().trimmed();
    if (val.isEmpty()) return nullptr;
    const QString col_name = QString::fromUtf8(kExplorerColumns[static_cast<size_t>(col_idx)].label);
    const QString file_name = table->item(row_idx, 1) ? table->item(row_idx, 1)->text() : QString();
    return std::make_unique<CellDetailDialog>(col_name, file_name, val, this);
}

void MainWindow::handle_cell_single_click(ExplorerView& view, int row_idx, int col_idx) {
    if (suppress_next_cell_click_) {
        suppress_next_cell_click_ = false;
        return;
    }
    if (!view.table || col_idx <= 0) return; // Skip locked Serial number / checkbox column
    auto* it = view.table->item(row_idx, col_idx);
    if (!it || it->text().trimmed().isEmpty()) return;
    pending_click_table_ = view.table;
    pending_click_row_ = row_idx;
    pending_click_col_ = col_idx;
    if (cell_click_timer_) cell_click_timer_->start();
}

ExplorerView* MainWindow::active_explorer_view() {
    if (!tabs_) return nullptr;
    QWidget* cur = tabs_->currentWidget();
    if (cur == explorer_tab_) return &explorer_view_;
    if (cur == pending_tab_) return &pending_view_;
    return nullptr;
}

const ExplorerView* MainWindow::active_explorer_view() const {
    if (!tabs_) return nullptr;
    QWidget* cur = tabs_->currentWidget();
    if (cur == explorer_tab_) return &explorer_view_;
    if (cur == pending_tab_) return &pending_view_;
    return nullptr;
}

ExplorerView* MainWindow::view_for_table_or_viewport(QObject* obj) {
    if (!obj) return nullptr;
    if (explorer_view_.table && (obj == explorer_view_.table || obj == explorer_view_.table->viewport())) {
        return &explorer_view_;
    }
    if (pending_view_.table && (obj == pending_view_.table || obj == pending_view_.table->viewport())) {
        return &pending_view_;
    }
    return nullptr;
}

const SyncedFileRow* MainWindow::row_data_for_table_row(const ExplorerView& view, int row_idx) const {
    if (!view.table || row_idx < 0 || row_idx >= view.table->rowCount()) return nullptr;
    auto* it = view.table->item(row_idx, 0);
    if (!it) return nullptr;
    const int idx = it->data(Qt::UserRole).toInt();
    if (idx < 0 || idx >= static_cast<int>(view.rows.size())) return nullptr;
    return &view.rows[static_cast<size_t>(idx)];
}

void MainWindow::sync_table_check_visuals(ExplorerView& view) {
    if (!view.table || view.updating_checks) return;
    view.updating_checks = true;
    const bool was_sorting = view.table->isSortingEnabled();
    view.table->setSortingEnabled(false);
    QItemSelectionModel* sm = view.table->selectionModel();
    if (sm) sm->clearSelection();
    for (int r = 0; r < view.table->rowCount(); ++r) {
        auto* it = view.table->item(r, 0);
        if (!it) continue;
        const int idx = it->data(Qt::UserRole).toInt();
        const bool checked = (idx >= 0 && idx < static_cast<int>(view.rows.size()) &&
                              view.checked_keys.contains(view.rows[static_cast<size_t>(idx)].file_key));
        it->setCheckState(checked ? Qt::Checked : Qt::Unchecked);
        if (checked && sm) {
            const QModelIndex left = view.table->model()->index(r, 0);
            const QModelIndex right = view.table->model()->index(r, view.table->columnCount() - 1);
            sm->select(QItemSelection(left, right), QItemSelectionModel::Select | QItemSelectionModel::Rows);
        }
    }
    view.table->setSortingEnabled(was_sorting);
    view.updating_checks = false;
}

void MainWindow::handle_explorer_selection_click(ExplorerView& view, int row_idx, Qt::KeyboardModifiers mods, bool direct_checkbox) {
    if (!view.table || row_idx < 0 || row_idx >= view.table->rowCount()) return;
    const auto* clicked_row = row_data_for_table_row(view, row_idx);
    if (!clicked_row) return;

    const bool ctrl = (mods & Qt::ControlModifier) != 0;
    const bool shift = (mods & Qt::ShiftModifier) != 0;

    if (shift) {
        const int anchor = (view.anchor_row >= 0 && view.anchor_row < view.table->rowCount()) ? view.anchor_row : 0;
        const int lo = std::min(anchor, row_idx);
        const int hi = std::max(anchor, row_idx);
        if (!ctrl) {
            view.checked_keys.clear();
        }
        for (int r = lo; r <= hi; ++r) {
            if (const auto* rr = row_data_for_table_row(view, r)) {
                view.checked_keys.insert(rr->file_key);
            }
        }
        if (view.anchor_row < 0) view.anchor_row = anchor;
    } else if (ctrl || direct_checkbox) {
        if (view.checked_keys.contains(clicked_row->file_key)) {
            view.checked_keys.erase(clicked_row->file_key);
        } else {
            view.checked_keys.insert(clicked_row->file_key);
        }
        view.anchor_row = row_idx;
    } else {
        view.anchor_row = row_idx;
        return;
    }

    sync_table_check_visuals(view);
    update_download_button();
}

void MainWindow::select_all_rows(ExplorerView& view) {
    if (!view.table) return;
    for (int r = 0; r < view.table->rowCount(); ++r) {
        if (const auto* rr = row_data_for_table_row(view, r)) {
            view.checked_keys.insert(rr->file_key);
        }
    }
    if (view.table->rowCount() > 0 && view.anchor_row < 0) view.anchor_row = 0;
    sync_table_check_visuals(view);
    update_download_button();
}

void MainWindow::clear_checked_rows(ExplorerView& view) {
    view.checked_keys.clear();
    view.anchor_row = -1;
    sync_table_check_visuals(view);
    update_download_button();
}

void MainWindow::update_download_button() {
    if (!download_btn_) return;
    const ExplorerView* active = active_explorer_view();
    if (!active) {
        download_btn_->setVisible(false);
        return;
    }
    int count = 0;
    if (active->table) {
        for (int r = 0; r < active->table->rowCount(); ++r) {
            if (const auto* rr = row_data_for_table_row(*active, r)) {
                if (active->checked_keys.contains(rr->file_key)) ++count;
            }
        }
    }
    if (count <= 0 && !download_running_.load()) {
        download_btn_->setVisible(false);
        return;
    }
    download_btn_->setVisible(true);
    download_btn_->setEnabled(!download_running_.load());
    if (!download_running_.load()) {
        download_btn_->setText(QString("Download (%1)").arg(count));
    }
}

void MainWindow::start_selected_download() {
    ExplorerView* active = active_explorer_view();
    if (!active || !active->table) return;
    std::vector<SyncedFileRow> selected;
    for (int r = 0; r < active->table->rowCount(); ++r) {
        if (const auto* rr = row_data_for_table_row(*active, r)) {
            if (active->checked_keys.contains(rr->file_key)) {
                selected.push_back(*rr);
            }
        }
    }
    if (selected.empty()) {
        update_download_button();
        return;
    }
    if (download_running_.exchange(true)) return;
    save_settings_from_ui(true, false);
    if (download_btn_) {
        download_btn_->setEnabled(false);
        download_btn_->setText(QString("Downloading 0/%1...").arg(selected.size()));
    }
    const auto cfg_copy = cfg_;
    const auto target_root = get_default_download_dir(cfg_copy);
    auto alive = alive_;
    auto log = logger_;
    if (log) {
        log->info("Starting one-click download of " + std::to_string(selected.size()) +
                  " selected file(s) to " + target_root.string() +
                  (cfg_copy.value("download_create_subfolders", true) ? " (sub-folders enabled)" : " (flat folder)"));
    }

    std::thread([this, alive, log, cfg_copy, target_root, items = std::move(selected)]() {
        int saved = 0;
        int failed = 0;
        const int total = static_cast<int>(items.size());
        for (int i = 0; i < total; ++i) {
            if (alive && !alive->load()) return;
            const auto& row = items[static_cast<size_t>(i)];
            if (alive && alive->load()) {
                emit download_progress_emitted(i + 1, total, QString::fromStdString(row.file_name));
            }
            try {
                const auto dest = save_vault_file_to_downloads(cfg_copy, row);
                ++saved;
                if (log) log->debug("Saved file -> " + dest.string());
            } catch (const std::exception& exc) {
                ++failed;
                if (log) log->error("Download failed for '" + row.file_name + "': " + exc.what());
            }
        }
        if (alive && alive->load()) {
            emit download_finished_emitted(saved, failed, QString::fromStdString(target_root.string()));
        }
    }).detach();
}

void MainWindow::show_hover_preview_for_row(ExplorerView& view, int row_idx, const QPoint& global_pos) {
    if (!hover_viewer_ || !cfg_.value("hover_preview_enabled", true)) return;
    const auto* row = row_data_for_table_row(view, row_idx);
    if (!row) return;

    hover_viewer_->set_dimensions(cfg_.value("hover_preview_width", 360),
                                  cfg_.value("hover_preview_height", 320));

    const auto local_file = find_existing_local_or_cached_file(cfg_, *row);
    const bool want_remote = local_file.empty() &&
                             is_previewable_image_file(row->file_name, row->mime_type) &&
                             !row->drive_file_id.empty() &&
                             build_gdrive_client(cfg_).is_authorized();

    ++hover_generation_;
    const std::uint64_t gen = hover_generation_;
    hover_view_ = &view;
    hover_row_ = row_idx;
    hover_file_key_ = row->file_key;
    hover_global_pos_ = global_pos;

    hover_viewer_->show_for_row(*row, local_file, want_remote, global_pos);

    if (want_remote) {
        const auto cfg_copy = cfg_;
        const std::string fid = row->drive_file_id;
        const std::string fn = row->file_name;
        const std::string fk = row->file_key;
        auto alive = alive_;
        std::thread([this, alive, gen, cfg_copy, fid, fn, fk]() {
            try {
                const auto p = download_drive_file_for_preview(cfg_copy, fid, fn);
                if (alive && alive->load()) {
                    emit hover_preview_ready_emitted(gen, QString::fromStdString(fk), QString::fromStdString(p.string()));
                }
            } catch (const std::exception& exc) {
                if (alive && alive->load()) {
                    emit hover_preview_failed_emitted(gen, QString::fromStdString(fk), QString::fromUtf8(exc.what()));
                }
            }
        }).detach();
    }
}

void MainWindow::cancel_hover_preview() {
    if (hover_timer_) hover_timer_->stop();
    ++hover_generation_;
    hover_view_ = nullptr;
    hover_row_ = -1;
    hover_file_key_.clear();
    if (hover_viewer_) hover_viewer_->hide();
}

void MainWindow::apply_explorer_selection_click(bool pending_tab, int row_idx, Qt::KeyboardModifiers mods, bool direct_checkbox) {
    handle_explorer_selection_click(pending_tab ? pending_view_ : explorer_view_, row_idx, mods, direct_checkbox);
}

void MainWindow::select_all_in_view(bool pending_tab) {
    select_all_rows(pending_tab ? pending_view_ : explorer_view_);
}

void MainWindow::clear_selection_in_view(bool pending_tab) {
    clear_checked_rows(pending_tab ? pending_view_ : explorer_view_);
}

int MainWindow::checked_count_in_view(bool pending_tab) const {
    const auto& v = pending_tab ? pending_view_ : explorer_view_;
    return static_cast<int>(v.checked_keys.size());
}

void MainWindow::trigger_hover_preview_now(bool pending_tab, int row_idx, const QPoint& global_pos) {
    show_hover_preview_for_row(pending_tab ? pending_view_ : explorer_view_, row_idx, global_pos);
}

void MainWindow::hide_hover_preview() {
    cancel_hover_preview();
}

bool MainWindow::eventFilter(QObject* obj, QEvent* event) {
    ExplorerView* view = view_for_table_or_viewport(obj);
    if (!view || !view->table) return QMainWindow::eventFilter(obj, event);

    if (obj == view->table->viewport()) {
        if (event->type() == QEvent::MouseMove) {
            if (cfg_.value("hover_preview_enabled", true)) {
                auto* me = static_cast<QMouseEvent*>(event);
                const QModelIndex mi = view->table->indexAt(me->pos());
                if (mi.isValid()) {
                    const int r = mi.row();
                    const auto* rd = row_data_for_table_row(*view, r);
                    const std::string fk = rd ? rd->file_key : std::string{};
                    if (view != hover_view_ || r != hover_row_ || fk != hover_file_key_) {
                        if (hover_viewer_) hover_viewer_->hide();
                        hover_view_ = view;
                        hover_row_ = r;
                        hover_file_key_ = fk;
                        hover_global_pos_ = me->globalPosition().toPoint();
                        if (hover_timer_) {
                            hover_timer_->start(std::clamp(cfg_.value("hover_preview_delay_ms", 450), 50, 5000));
                        }
                    } else {
                        hover_global_pos_ = me->globalPosition().toPoint();
                    }
                } else {
                    cancel_hover_preview();
                }
            }
        } else if (event->type() == QEvent::Leave || event->type() == QEvent::Wheel || event->type() == QEvent::Hide) {
            cancel_hover_preview();
        } else if (event->type() == QEvent::MouseButtonPress) {
            cancel_hover_preview();
            auto* me = static_cast<QMouseEvent*>(event);
            if (me->button() == Qt::LeftButton) {
                const QModelIndex mi = view->table->indexAt(me->pos());
                if (mi.isValid()) {
                    const int r = mi.row();
                    const int c = mi.column();
                    const Qt::KeyboardModifiers mods = me->modifiers();
                    const bool has_ctrl = (mods & Qt::ControlModifier) != 0;
                    const bool has_shift = (mods & Qt::ShiftModifier) != 0;
                    if (c == 0 || has_ctrl || has_shift) {
                        if (cell_click_timer_) cell_click_timer_->stop();
                        pending_click_table_ = nullptr;
                        suppress_next_cell_click_ = true;
                        handle_explorer_selection_click(*view, r, mods, c == 0);
                        view->table->setFocus();
                        return true;
                    } else {
                        suppress_next_cell_click_ = false;
                        view->anchor_row = r;
                    }
                }
            }
        }
    } else if (obj == view->table) {
        if (event->type() == QEvent::KeyPress) {
            auto* ke = static_cast<QKeyEvent*>(event);
            if ((ke->modifiers() & Qt::ControlModifier) && ke->key() == Qt::Key_A) {
                cancel_hover_preview();
                select_all_rows(*view);
                return true;
            }
            if (ke->key() == Qt::Key_Escape) {
                cancel_hover_preview();
                if (!view->checked_keys.empty()) {
                    clear_checked_rows(*view);
                    return true;
                }
            }
        } else if (event->type() == QEvent::Leave || event->type() == QEvent::Hide) {
            cancel_hover_preview();
        }
    }
    return QMainWindow::eventFilter(obj, event);
}

void MainWindow::show_cell_detail_popup(QTableWidget* table, int row_idx, int col_idx) {
    auto dlg = create_cell_detail_dialog(table, row_idx, col_idx);
    if (!dlg) return;
    dlg->exec();
}

void MainWindow::open_explorer_row_local(const SyncedFileRow& row) {
    std::error_code ec;
    if (!row.local_path.empty() && std::filesystem::exists(row.local_path, ec)) {
        const QString native_p = QDir::toNativeSeparators(QString::fromStdString(row.local_path));
        logger_->info("Opening existing local file: " + native_p.toStdString());
        QDesktopServices::openUrl(QUrl::fromLocalFile(native_p));
        return;
    }
    if (row.drive_file_id.empty()) {
        QMessageBox::warning(this, "Cannot Open File", "No Google Drive File ID or local path available for this item.");
        return;
    }
    {
        std::lock_guard<std::mutex> lk(preview_mu_);
        if (inflight_previews_.contains(row.drive_file_id)) {
            logger_->debug("Preview fetch already in progress for '" + row.file_name + "' — skipping duplicate request.");
            return;
        }
        inflight_previews_.insert(row.drive_file_id);
    }
    status_lbl_->setText(QString("Fetching '%1' from Google Drive to open locally...").arg(QString::fromStdString(row.file_name)));
    logger_->info("Fetching '" + row.file_name + "' (Drive ID: " + row.drive_file_id + ") to open locally...");
    auto cfg_copy = cfg_;
    auto alive = alive_;
    std::thread([this, alive, cfg_copy, fid = row.drive_file_id, fn = row.file_name]() {
        try {
            const auto p = download_drive_file_for_preview(cfg_copy, fid, fn);
            if (alive && alive->load()) {
                emit preview_ready_emitted(QString::fromStdString(fid), QString::fromStdString(p.string()));
            }
        } catch (const std::exception& exc) {
            if (alive && alive->load()) {
                emit preview_failed_emitted(QString::fromStdString(fid), QString::fromUtf8(exc.what()));
            }
        }
    }).detach();
}

void MainWindow::open_view_row_default(ExplorerView& view, int row_idx, int) {
    auto* it = view.table->item(row_idx, 0);
    if (!it) return;
    const int idx = it->data(Qt::UserRole).toInt();
    if (idx < 0 || idx >= static_cast<int>(view.rows.size())) return;
    open_explorer_row_local(view.rows[static_cast<size_t>(idx)]);
}

void MainWindow::view_row_menu(ExplorerView& view, const QPoint& pos) {
    const QModelIndex mi = view.table->indexAt(pos);
    const int r = mi.isValid() ? mi.row() : view.table->currentRow();
    const int c = mi.isValid() ? mi.column() : view.table->currentColumn();
    if (r < 0) return;
    auto* it = view.table->item(r, 0);
    if (!it) return;
    const int idx = it->data(Qt::UserRole).toInt();
    if (idx < 0 || idx >= static_cast<int>(view.rows.size())) return;
    const auto row = view.rows[static_cast<size_t>(idx)];
    const std::string url = !row.drive_web_link.empty() ? row.drive_web_link : drive_file_web_url(row.drive_file_id);

    QMenu menu(this);
    QAction* a_cell = nullptr;
    if (c > 0 && view.table->item(r, c) && !view.table->item(r, c)->text().trimmed().isEmpty()) {
        a_cell = menu.addAction("View Full Cell Detail...");
        menu.addSeparator();
    }
    QAction* a_dl_sel = nullptr;
    if (!view.checked_keys.empty()) {
        a_dl_sel = menu.addAction(QString("Download Selected Files (%1)").arg(view.checked_keys.size()));
    }
    QAction* a_dl = menu.addAction("Open Locally (Fetch from Google Drive)");
    QAction* a_open = menu.addAction("Open in Google Drive (Browser)");
    QAction* a_copy = menu.addAction("Copy Google Drive Link");
    menu.addSeparator();
    QAction* a_sel_all = menu.addAction("Select All (Ctrl+A)");
    QAction* a_clear_sel = nullptr;
    if (!view.checked_keys.empty()) {
        a_clear_sel = menu.addAction("Clear Selection (Esc)");
    }
    menu.addSeparator();
    QAction* a_assign = menu.addAction("Assign to Chat...");
    QAction* chosen = menu.exec(view.table->viewport()->mapToGlobal(pos));
    if (a_cell && chosen == a_cell) {
        show_cell_detail_popup(view.table, r, c);
    } else if (a_dl_sel && chosen == a_dl_sel) {
        start_selected_download();
    } else if (chosen == a_dl) {
        open_explorer_row_local(row);
    } else if (chosen == a_open && !url.empty()) {
        QDesktopServices::openUrl(QUrl(QString::fromStdString(url)));
    } else if (chosen == a_copy && !url.empty()) {
        QApplication::clipboard()->setText(QString::fromStdString(url));
        logger_->info("Copied Google Drive link to clipboard.");
    } else if (chosen == a_sel_all) {
        select_all_rows(view);
    } else if (a_clear_sel && chosen == a_clear_sel) {
        clear_checked_rows(view);
    } else if (chosen == a_assign) {
        assign_row_to_chat(row);
    }
}

void MainWindow::export_view_csv(ExplorerView& view) {
    const QString def_name = view.pending_only ? "whatsapp_awaiting_backup_export.csv" : "whatsapp_vault_export.csv";
    const QString title = view.pending_only ? "Export Awaiting Backup CSV" : "Export Vault Explorer CSV";
    const QString out_p = QFileDialog::getSaveFileName(this, title, def_name, "CSV Files (*.csv)");
    if (out_p.isEmpty()) return;
    auto db = get_protected_db(cfg_);
    const auto rows = view.pending_only ? db.query_pending_files("__ALL__", "") : db.query_explorer_files();
    std::ofstream f(out_p.toStdString());
    f << "\xEF\xBB\xBF";
    for (size_t i = 0; i < kExplorerColumns.size(); ++i) {
        if (i) f << ',';
        f << csv_escape(kExplorerColumns[i].label);
    }
    f << '\n';
    for (size_t idx = 0; idx < rows.size(); ++idx) {
        const auto& r = rows[idx];
        const std::string dims = (r.width > 0 && r.height > 0) ? (std::to_string(r.width) + "x" + std::to_string(r.height)) : "";
        f << (idx + 1) << ',' << csv_escape(r.file_name) << ',' << csv_escape(r.chat_name) << ','
          << csv_escape(r.category) << ',' << csv_escape(r.date_time) << ','
          << csv_escape(r.synced_from_pending_at) << ',' << csv_escape(r.month) << ',' << r.size_bytes << ','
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
    for (const auto& [name, _] : explorer_view_.buckets) {
        if (is_pending_chat_name(name)) continue;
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
    const std::string target_chat = sanitize_folder_name(chosen.trimmed().toStdString());
    if (is_pending_chat_name(row.chat_name) && !is_pending_chat_name(target_chat)) {
        updated.synced_from_pending_at = local_now_str();
    }
    updated.chat_name = target_chat;
    auto db = get_protected_db(cfg_);
    db.upsert_synced_file(updated);
    logger_->success("Manually assigned '" + row.file_name + "' -> " + updated.chat_name);
    refresh_dashboard_stats();
    refresh_all_explorers();
}

void MainWindow::save_contact_overrides() {
    nlohmann::json cmap = cfg_.contains("contacts_map") && cfg_["contacts_map"].is_object()
                              ? cfg_["contacts_map"]
                              : nlohmann::json::object();
    auto db = get_protected_db(cfg_);
    std::vector<ContactLidRow> batch;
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
                batch.push_back({jid, name, bare, lid, "override", ""});
                files_renamed += db.update_chat_name_by_jid(jid, sanitize_folder_name(name));
            }
        }
    }
    db.upsert_contacts_lid_batch(batch);
    cfg_["contacts_map"] = cmap;
    save_config(cfg_);
    refresh_dashboard_stats();
    refresh_all_explorers();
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
    std::vector<ContactLidRow> batch;
    batch.reserve(imported.size());
    int files_renamed = 0;
    for (const auto& [digits, name] : imported) {
        const std::string full_jid = digits + "@s.whatsapp.net";
        cmap[digits] = name;
        cmap[full_jid] = name;
        batch.push_back({full_jid, name, digits, "", "imported", ""});
        files_renamed += db.update_chat_name_by_jid(digits, sanitize_folder_name(name));
    }
    db.upsert_contacts_lid_batch(batch);
    cfg_["contacts_map"] = cmap;
    save_config(cfg_);
    refresh_dashboard_stats();
    refresh_all_explorers();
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
            if (ed_download_dir_) ed_download_dir_->setText(QString::fromStdString(cfg_.value("default_download_dir", "")));
            if (chk_download_subfolders_) chk_download_subfolders_->setChecked(cfg_.value("download_create_subfolders", true));
            if (chk_hover_preview_enabled_) chk_hover_preview_enabled_->setChecked(cfg_.value("hover_preview_enabled", true));
            if (sp_hover_delay_) sp_hover_delay_->setValue(cfg_.value("hover_preview_delay_ms", 450));
            if (sp_hover_width_) sp_hover_width_->setValue(cfg_.value("hover_preview_width", 360));
            if (sp_hover_height_) sp_hover_height_->setValue(cfg_.value("hover_preview_height", 320));
            logger_->success("Imported config.json settings.");
        }
    } catch (const std::exception& exc) {
        QMessageBox::warning(this, "Import Failed", QString::fromUtf8(exc.what()));
    }
}

void MainWindow::browse_local_cache() {
    const QString d = QFileDialog::getExistingDirectory(this, "Select Local Cache Directory");
    if (!d.isEmpty()) ed_cache_dir_->setText(QDir::toNativeSeparators(d));
}

void MainWindow::browse_download_dir() {
    const QString d = QFileDialog::getExistingDirectory(this, "Select Default Download Save Path");
    if (!d.isEmpty() && ed_download_dir_) ed_download_dir_->setText(QDir::toNativeSeparators(d));
}

void MainWindow::browse_drive_folder() {
    save_settings_from_ui(true, false);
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
    save_settings_from_ui(true, false);
    if (cfg_.value("gdrive_client_id", "").empty()) {
        QMessageBox::warning(this, "Missing Client ID", "Please enter your OAuth Client ID or import client_secret.json first.");
        return;
    }
    btn_authorize_->setEnabled(false);
    auth_status_lbl_->setText("Waiting for browser authorization...");
    auto cfg_copy = cfg_;
    auto alive = alive_;
    std::thread([this, alive, cfg_copy]() {
        try {
            auto client = build_gdrive_client(cfg_copy);
            const auto about = client.authorize_interactive(180);
            std::string email = "Connected";
            if (about.contains("user") && about["user"].is_object()) {
                email = about["user"].value("emailAddress", about["user"].value("displayName", "Connected"));
            }
            if (alive && alive->load()) emit auth_finished_emitted(QString::fromStdString(email));
        } catch (const std::exception& exc) {
            if (alive && alive->load()) emit auth_failed_emitted(QString::fromUtf8(exc.what()));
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

void MainWindow::save_settings_from_ui(bool silent, bool reset_timer) {
    cfg_["gdrive_client_id"] = ed_client_id_->text().trimmed().toStdString();
    cfg_["gdrive_client_secret"] = ed_client_secret_->text().trimmed().toStdString();
    cfg_["gdrive_source_folder_id"] = parse_drive_folder_id(ed_src_folder_->text().toStdString());
    cfg_.erase("gdrive_vault_folder_id");
    cfg_.erase("gdrive_vault_folder_name");
    cfg_["local_cache_dir"] = ed_cache_dir_->text().trimmed().toStdString();
    cfg_["crypt15_key_hex"] = ed_key_hex_->text().trimmed().toStdString();
    if (chk_hover_preview_enabled_) cfg_["hover_preview_enabled"] = chk_hover_preview_enabled_->isChecked();
    if (sp_hover_delay_) cfg_["hover_preview_delay_ms"] = sp_hover_delay_->value();
    if (sp_hover_width_) cfg_["hover_preview_width"] = sp_hover_width_->value();
    if (sp_hover_height_) cfg_["hover_preview_height"] = sp_hover_height_->value();
    if (ed_download_dir_) cfg_["default_download_dir"] = ed_download_dir_->text().trimmed().toStdString();
    if (chk_download_subfolders_) cfg_["download_create_subfolders"] = chk_download_subfolders_->isChecked();
    if (hover_viewer_) {
        hover_viewer_->set_dimensions(cfg_.value("hover_preview_width", 360),
                                      cfg_.value("hover_preview_height", 320));
    }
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
    if (reset_timer) {
        apply_auto_sync_schedule(true);
    } else {
        update_sync_countdown();
    }
    if (!silent) logger_->success("Saved settings to config.json.");
}

void MainWindow::start_sync() {
    if (worker_running_.exchange(true)) return;
    save_settings_from_ui(true, false);
    stop_flag_ = false;
    btn_sync_->setEnabled(false);
    btn_refile_->setEnabled(false);
    btn_stop_->setEnabled(true);
    progress_bar_->setValue(0);
    eta_label_->setText("ETA: calculating...");
    update_sync_countdown();
    auto cfg_copy = cfg_;
    auto alive = alive_;
    auto log = logger_;
    std::thread([this, alive, log, cfg_copy]() {
        try {
            const auto res = index_google_drive_master(
                cfg_copy,
                log.get(),
                [this, alive](int d, int t, const std::string& msg, double eta) {
                    if (alive && alive->load()) {
                        emit sync_progress_emitted(d, t, QString::fromStdString(msg), eta);
                    }
                },
                &stop_flag_);
            if (alive && alive->load()) {
                emit sync_finished_emitted(res.cancelled, res.indexed, res.unchanged, res.errors);
            }
        } catch (const std::exception& exc) {
            if (alive && alive->load()) {
                emit sync_failed_emitted(QString::fromUtf8(exc.what()));
            }
        }
    }).detach();
}

void MainWindow::start_recategorize() {
    if (worker_running_.exchange(true)) return;
    save_settings_from_ui(true, false);
    stop_flag_ = false;
    btn_refile_->setEnabled(false);
    auto cfg_copy = cfg_;
    auto alive = alive_;
    auto log = logger_;
    std::thread([this, alive, log, cfg_copy]() {
        try {
            const int moved = reresolve_pending_metadata(cfg_copy, log.get(), &stop_flag_);
            if (alive && alive->load()) emit refile_finished_emitted(moved);
        } catch (const std::exception& exc) {
            if (alive && alive->load()) emit refile_failed_emitted(QString::fromUtf8(exc.what()));
        }
    }).detach();
}

void MainWindow::stop_sync() {
    stop_flag_ = true;
    logger_->warn("Stop requested — finishing active cloud call...");
}

} // namespace wvs
