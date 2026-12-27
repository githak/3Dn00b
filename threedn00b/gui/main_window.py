"""Main window: a small guided control panel next to a large 3D preview."""

from __future__ import annotations

import copy
import gc
import json
from dataclasses import replace
from html import escape
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import QDateTime, QLocale, QRect, QSettings, QSize, Qt, QTimer
from PySide6.QtGui import (QAction, QColor, QIcon, QKeySequence, QPainter, QShortcut,
                           QTextDocument, QUndoCommand, QUndoStack)
from PySide6.QtWidgets import (QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QFrame, QGridLayout,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
                               QListView, QListWidgetItem, QMainWindow, QMessageBox,
                               QMenu, QPushButton, QRadioButton, QScrollArea, QSizePolicy, QSpinBox,
                               QSplitter, QStyle, QStyledItemDelegate, QTabWidget, QToolBar,
                               QToolButton, QVBoxLayout, QWidget)

from .. import (APP_NAME, __version__, geometry, mounts, picking, printers, project_io, slicers, userdata,
                templates, validation)
from ..model import (ALONG_U, ALONG_V, BOTTOM, BOX, CYLINDER, FIT_LABELS, FIT_PRESETS,
                     FRONT, HOLE_DIAMETER_RANGE, HOLE_KIND_LABELS, INSIDE, LID, MIN_EDGE,
                     OUTSIDE, RECT, ROUND, SIDE, SIZE_RANGE, SURFACE_LABELS, VENT,
                     DIVIDER_RANGE, INSIDE_CORNER_LABELS, OPENING_LABELS, SIDE_LABELS, LID_STYLE_LABELS, SHARP, MAX_COMPARTMENTS, PUSH_ON, SCREWED, SCREWS, SLIDING,
                     SNAP, THREADED, TRAY_TEMPLATE, WALL_RANGE, Hole, Project, MAGNETS, MAGNET_SIZES,
                     magnet_lid_thickness, DIVIDER_PREFIX, divider_surfaces, hole_surfaces,
                     is_divider_surface, surface_label,
                     clamp_hole, compartment_depths, compartment_widths, default_project,
                     has_set_sizes, hole_limits, resized_sizes,
                     CUT_THROUGH, ENGRAVED, LABEL_DEPTH_RANGE, LABEL_SIZE_RANGE, RAISED, Label,
                     clamp_label, NOTCH, WALL_SURFACES, fix_notches, notch_v, INSERTS,
                     FIXING_SCREWS, keyhole_max_spacing, keyhole_spacing, LID_TOP, SKIRT_RANGE,
                     WEATHER, has_weather_lid, lid_is_flat_below, lid_overhang,
                     lid_prints_upright, lid_top_area)
from . import theme
from .autosave import Autosave, Backup
from .viewer import Viewer

COMMON_HOLES = [
    ("Common sizes…", None),
    ("M3 screw (3.4 mm)", 3.4),
    ("M4 screw (4.5 mm)", 4.5),
    ("Thin cable (5 mm)", 5.0),
    ("Cable with plug (8 mm)", 8.0),
    ("Thick cable / grommet (12 mm)", 12.0),
]
# Typical sizes; real parts vary, which the panel tells the user.
COMMON_RECTS = [
    ("Common sizes…", None),
    ("USB-C plug (12.5 × 7 mm)", (12.5, 7.0, 3.0)),       # width, height, corner rounding
    ("Micro-USB plug (11 × 8 mm)", (11.0, 8.0, 1.5)),
    ("USB-A plug (16 × 8.5 mm)", (16.0, 8.5, 1.0)),
    ("Slide switch (9 × 4 mm)", (9.0, 4.0, 0.5)),
    ("Rocker switch (19 × 13 mm)", (19.0, 13.0, 0.5)),
]
# Cable notches: (width, depth, unused) for a cable of a given thickness.
COMMON_NOTCHES = [
    ("Common sizes…", None),
    ("Thin cable, up to 4 mm (5 mm wide)", (5.0, 7.0, 0.0)),
    ("Power cable, up to 6 mm (7 mm wide)", (7.0, 9.0, 0.0)),
    ("Thick cable, up to 8 mm (9 mm wide)", (9.0, 11.0, 0.0)),
]
NEW_HOLE_ROUNDING = 1.0     # corner radius of new rectangles and vents
RECT_SIZE_RANGE = (1.0, 150.0)
TAB_SHAPE, TAB_HOLES, TAB_POSTS, TAB_LID, TAB_TEXT, TAB_CHECK = range(6)
# Labels and tips for the two spacing fields of each custom board.
CUSTOM_HOLE_LABELS = {
    "custom": (("Holes apart (width)", "Holes apart (depth)"),
               ("Centre to centre, left to right, measured on your board",
                "Centre to centre, front to back, measured on your board")),
    "custom2": (("Holes apart (width)", "Holes apart (depth)"),
                ("Centre to centre, left to right, measured on your board",
                 "0 if the holes are in a straight line; otherwise how far apart they are "
                 "front to back (negative flips the diagonal)")),
    "custom-fan": (("Holes apart", "Holes apart"),
                   ("From the middle of one screw hole to the middle of the next, along a side",) * 2),
    "custom1": (("Hole from middle (width)", "Hole from middle (depth)"),
                ("How far the hole is from the middle of the board, left (-) or right (+)",
                 "How far the hole is from the middle of the board, front (-) or back (+)")),
}
LID_STYLE_HINTS = {
    PUSH_ON: "A flat top with a lip that slides into the box and holds by friction.",
    SNAP: "Like the push-on lid, with small ridges on its lip that click into grooves "
          "inside the walls.",
    WEATHER: "For damp or outdoor places. The lid is wider than the box: its edge reaches down "
             "the outside of the walls and clicks on there, and a lip goes down the inside. The "
             "gap points down, so rain and splashes run off past it.",
    SLIDING: "A flat panel that slides into grooves at the top of the walls, from the side you "
             "choose. Only for boxes.",
    SCREWED: "A flat lid held by a screw in each corner. The box gets a column in each corner "
             "for the screws to bite into.",
    MAGNETS: "A flat lid held by small round magnets: one in each corner of the box, in a "
             "column, and one in each corner of the lid. It closes with a click and lifts off "
             "easily.",
    THREADED: "A screw-on lid, like a jar. The top of the container becomes a narrower neck "
              "with a thread. Only for round containers.",
}
CHECK_TAB_TITLE = "6 Check && Export"
PROJECT_URL = "https://github.com/githak/3Dn00b"
LABEL_WIDTH = 120            # the field labels of every card line up
HOLE_ICONS = {ROUND: "round-hole", RECT: "rect-hole", VENT: "vent", NOTCH: "notch"}
NOTCH_HINTS = {   # in a wall (False) or in a divider (True)
    False: "A notch down from the top of the wall, round at the bottom, so a cable can come out "
           "with the lid on. Make it a little wider than the cable. It can also go in a divider: "
           "choose one under Where.",
    True: "A notch down from the top of the divider, round at the bottom, so a cable can go from "
          "one compartment to the next. Make it a little wider than the cable.",
}
# The steps in the rail: (icon, label, tooltip). Same order as the TAB_* pages.
STEPS = (("shape", "Shape", "Shape and size"), ("holes", "Holes", "Holes, openings and vents"),
         ("posts", "Posts", "Screw posts for circuit boards, cameras and fans"), ("lid", "Lid", "The lid"),
         ("text", "Text", "Text on the outside: names and labels"),
         ("check", "Export", "Check the design and export it for printing"))
LABEL_STYLE_TEXTS = {RAISED: "Raised (stands out)", ENGRAVED: "Engraved (cut in)",
                     CUT_THROUGH: "Cut through (a hole, like a stencil)"}


class SnapshotCommand(QUndoCommand):
    """Undo step that swaps whole-project snapshots (simple and reliable)."""

    _ids: dict[str, int] = {}

    def __init__(self, window, before: dict, after: dict, label: str, merge_key: str | None):
        super().__init__(label)
        self.window, self.before, self.after, self.merge_key = window, before, after, merge_key

    def id(self):
        if self.merge_key is None:
            return -1
        return self._ids.setdefault(self.merge_key, len(self._ids) + 1)

    def mergeWith(self, other):
        if other.merge_key != self.merge_key:
            return False
        self.after = other.after
        return True

    def redo(self):
        self.window.restore(self.after)

    def undo(self):
        self.window.restore(self.before)


def spin(lo, hi, value=0.0, suffix=" mm", step=1.0, decimals=1):
    box = QDoubleSpinBox()
    box.setRange(lo, hi)
    box.setDecimals(decimals)
    box.setSingleStep(step)
    box.setSuffix(suffix)
    box.setValue(value)
    box.setAlignment(Qt.AlignmentFlag.AlignRight)
    return box


def int_spin(lo: int, hi: int) -> QSpinBox:
    box = QSpinBox()
    box.setRange(lo, hi)
    box.setAlignment(Qt.AlignmentFlag.AlignRight)
    return box


def scrolling(page: QWidget) -> QScrollArea:
    """Let a tab scroll when it is taller than the window."""
    area = QScrollArea()
    area.setWidget(page)
    area.setWidgetResizable(True)
    area.setFrameShape(QFrame.Shape.NoFrame)
    area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
    return area


def hint(text: str) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(True)
    label.setObjectName("hint")
    return label


def error_label() -> QLabel:
    """Red text under a panel saying what is wrong with the selected item."""
    label = QLabel()
    label.setWordWrap(True)
    label.setObjectName("error")
    return label


def card(title: str | None = None) -> tuple[QFrame, QVBoxLayout]:
    """A rounded panel that groups related settings, with a small heading."""
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(14, 12, 14, 14)
    layout.setSpacing(10)
    if title:
        heading = QLabel(title.upper())
        heading.setObjectName("cardTitle")
        layout.addWidget(heading)
    return frame, layout


def form_layout(parent: QWidget | None = None) -> QFormLayout:
    form = QFormLayout(parent) if parent is not None else QFormLayout()
    form.setContentsMargins(0, 0, 0, 0)
    form.setHorizontalSpacing(14)
    form.setVerticalSpacing(8)
    form.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
    form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.DontWrapRows)
    return form


def page(title: str, subtitle: str) -> tuple[QWidget, QVBoxLayout]:
    """One step's page: a title, a line saying what it's for, then cards."""
    widget = QWidget()
    widget.setObjectName("page")
    layout = QVBoxLayout(widget)
    layout.setContentsMargins(18, 18, 14, 18)
    layout.setSpacing(12)
    heading = QLabel(title)
    heading.setObjectName("pageTitle")
    sub = QLabel(subtitle)
    sub.setObjectName("pageSubtitle")
    sub.setWordWrap(True)
    layout.addWidget(heading)
    layout.addWidget(sub)
    layout.addSpacing(2)
    return widget, layout


def icon_button(text: str, icon_name: str, kind: str | None = None, tip: str = "") -> QPushButton:
    """A push button with a line icon; kind is "primary", "danger", "tile" or None."""
    button = QPushButton(text)
    color = {"primary": "#ffffff", "danger": theme.DANGER}.get(kind, theme.TEXT)
    button.setIcon(theme.icon(icon_name, color))
    button.setIconSize(theme.ICON_SIZE)
    if kind:
        button.setObjectName(kind)
    if tip:
        button.setToolTip(tip)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


class IssueDelegate(QStyledItemDelegate):
    """Draws a check: its icon, the message, and the hint in grey below, wrapped."""

    PAD, ICON = 9, 18

    def _document(self, index, font, width: int) -> QTextDocument:
        message, extra = index.data(Qt.ItemDataRole.UserRole) or (index.data(), "")
        html = f"<div style='color:{theme.TEXT}'>{escape(message)}</div>"
        if extra:
            html += f"<div style='color:{theme.MUTED}; margin-top:3px'>{escape(extra)}</div>"
        doc = QTextDocument()
        doc.setDefaultFont(font)
        doc.setDocumentMargin(0)
        doc.setHtml(html)
        doc.setTextWidth(max(width, 50))
        return doc

    def _text_width(self, total: int) -> int:
        return total - 3 * self.PAD - self.ICON

    def sizeHint(self, option, index):
        width = self.parent().viewport().width() - 4
        doc = self._document(index, option.font, self._text_width(width))
        return QSize(width, int(max(self.ICON, doc.size().height())) + 2 * self.PAD)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = option.rect.adjusted(1, 1, -1, -1)
        if option.state & QStyle.StateFlag.State_Selected:
            painter.setBrush(QColor(theme.ACCENT).darker(260))
        elif option.state & QStyle.StateFlag.State_MouseOver:
            painter.setBrush(QColor(theme.BG3))
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(rect, 6, 6)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if isinstance(icon, QIcon):
            icon.paint(painter, QRect(rect.x() + self.PAD, rect.y() + self.PAD, self.ICON, self.ICON))
        doc = self._document(index, option.font, self._text_width(rect.width()))
        painter.translate(rect.x() + 2 * self.PAD + self.ICON, rect.y() + self.PAD)
        doc.drawContents(painter)
        painter.restore()


def default_filament_price() -> float:
    """A typical price for 1 kg of PLA in the user's currency."""
    code = QLocale().currencySymbol(QLocale.CurrencySymbolFormat.CurrencyIsoCode)
    return {"NOK": 250.0, "SEK": 250.0, "DKK": 180.0, "JPY": 3000.0, "INR": 1500.0}.get(code, 25.0)


def price_suffix() -> str:
    """" kr per kg", " € per kg" … or just " per kg" when the system has no currency set."""
    symbol = QLocale().currencySymbol().strip()
    return f" {symbol} per kg" if symbol else " per kg"


def money(value: float) -> str:
    """An amount in the user's currency (plain number when the system has no currency set)."""
    return QLocale().toCurrencyString(value).strip() if QLocale().currencySymbol().strip() \
        else f"{value:.2f}"


def summary_table(rows: list[tuple[str, str]]) -> str:
    """Rich text for a small two-column summary: grey names, bright values."""
    cells = "".join(f"<tr><td style='color:{theme.MUTED}; padding:1px 14px 1px 0'>{escape(name)}</td>"
                    f"<td style='padding:1px 0'>{escape(value)}</td></tr>" for name, value in rows)
    return f"<table cellspacing='0' cellpadding='0'>{cells}</table>"


def fit_list(widget: QListWidget, rows: int) -> None:
    """Make a list as tall as its items, up to `rows` rows (then it scrolls)."""
    height = sum(widget.sizeHintForRow(i) + 2 for i in range(min(widget.count(), rows)))
    widget.setFixedHeight(max(height, 20) + 2 * widget.frameWidth() + 10)


def app_icon() -> QIcon:
    icon = QApplication.windowIcon()
    if icon.isNull():
        icon = QIcon(str(Path(__file__).resolve().parent.parent / "resources" / "3dn00b.svg"))
    return icon


def _ordinal(n: int) -> str:
    return {1: "st", 2: "nd", 3: "rd"}.get(n if n < 20 else n % 10, "th")


def _set_count(p: Project, attr: str, count: int):
    """Change the number of compartments, keeping set sizes for the ones that stay."""
    d = p.dividers
    sizes = "widths" if attr == "across" else "depths"
    if getattr(d, sizes):
        span = p.inner_width if attr == "across" else p.inner_depth
        setattr(d, sizes, resized_sizes(span, count, d.thickness, getattr(d, sizes)))
    setattr(d, attr, count)


def set_quietly(widget, value):
    widget.blockSignals(True)
    if isinstance(widget, (QDoubleSpinBox, QSpinBox)):
        widget.setValue(value)
    elif isinstance(widget, (QCheckBox, QRadioButton, QPushButton)):
        widget.setChecked(value)
    elif isinstance(widget, QLineEdit):
        if widget.text() != value:
            widget.setText(value)
    elif isinstance(widget, QComboBox):
        widget.setCurrentIndex(max(0, widget.findData(value)))
    widget.blockSignals(False)


AUTOSAVE_DELAY = 3000      # ms after the last change before the backup is written
MANAGE_TEMPLATES = "manage-my-templates"     # the last entry of "My templates"
RECENT_MAX = 8


class MainWindow(QMainWindow):
    def __init__(self, project: Project | None = None, autosave: bool = True):
        super().__init__()
        theme.apply(QApplication.instance())
        self.project = project or default_project()
        self.path: Path | None = None
        self.selected_id: str | None = None
        self.selected_label_id: str | None = None
        self.selected_mount_id: str | None = None
        self._drag: dict | None = None
        self._drag_count = 0
        self.parts: geometry.Parts | None = None
        self.issues: list[validation.Issue] = []
        self.undo_stack = QUndoStack(self)
        self.undo_stack.cleanChanged.connect(self._update_title)
        # A backup of unsaved changes, for getting them back after a crash.
        self.autosave = Autosave() if autosave else None
        self._autosave_timer = QTimer(self, singleShot=True, interval=AUTOSAVE_DELAY)
        self._autosave_timer.timeout.connect(self._write_autosave)
        self.undo_stack.indexChanged.connect(self._schedule_autosave)
        self.undo_stack.cleanChanged.connect(self._schedule_autosave)
        self.settings = QSettings(APP_NAME, APP_NAME)

        self._rebuild_timer = QTimer(self, singleShot=True, interval=60)
        self._rebuild_timer.timeout.connect(self.rebuild)

        self.viewer = Viewer()
        self.viewer.drag_handler = self
        self.viewer.surfaceDoubleClicked.connect(self._on_surface_double_clicked)

        # The steps' pages. The tab bar is hidden: the rail on the left picks the page.
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.tabBar().hide()
        for build, title in ((self._build_shape_tab, "1 Shape"), (self._build_holes_tab, "2 Holes"),
                             (self._build_posts_tab, "3 Posts"), (self._build_lid_tab, "4 Lid"),
                             (self._build_text_tab, "5 Text"), (self._build_check_tab, CHECK_TAB_TITLE)):
            self.tabs.addTab(scrolling(build()), title)
        self.tabs.currentChanged.connect(self._on_step_changed)
        for combo in self.tabs.findChildren(QComboBox):
            # Lets the style sheet give the drop-down lists roomy, rounded rows, and keeps
            # long entries (board names) from making the panel wider than the window.
            combo.setItemDelegate(QStyledItemDelegate(combo))
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(8)
        for form in self.tabs.findChildren(QFormLayout):
            # Line up the fields of every card.
            for row in range(form.rowCount()):
                item = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                if item is not None and item.widget() is not None:
                    item.widget().setMinimumWidth(LABEL_WIDTH if form.parent() is not None
                                                  and form.contentsMargins().left() == 0
                                                  else 0)

        panel = QWidget()
        panel.setObjectName("panel")
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.addWidget(self.tabs)
        panel.setMinimumWidth(390)
        panel.setMaximumWidth(560)

        splitter = QSplitter()
        splitter.setHandleWidth(1)
        splitter.addWidget(panel)
        splitter.addWidget(self.viewer)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([430, 930])
        splitter.setChildrenCollapsible(False)

        central = QWidget()
        central.setObjectName("central")
        row = QHBoxLayout(central)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        row.addWidget(self._build_rail())
        row.addWidget(splitter, 1)
        self.setCentralWidget(central)

        self._build_toolbar()
        self._build_view_overlay()
        self.status_badge = QPushButton()
        self.status_badge.setObjectName("statusChip")
        self.status_badge.setCursor(Qt.CursorShape.PointingHandCursor)
        self.status_badge.setToolTip("Open Check & Export")
        self.status_badge.clicked.connect(lambda: self.tabs.setCurrentIndex(TAB_CHECK))
        self.statusBar().addPermanentWidget(self.status_badge)
        self.statusBar().setSizeGripEnabled(False)
        self.statusBar().setContentsMargins(6, 0, 10, 0)
        self.resize(1360, 860)

        self.refresh_controls()
        self.rebuild()
        self._update_title()

    # ------------------------------------------------------------------
    # UI construction
    # ------------------------------------------------------------------
    def _build_toolbar(self):
        bar = QToolBar("Main")
        bar.setObjectName("header")
        bar.setMovable(False)
        bar.setFloatable(False)
        bar.setIconSize(theme.ICON_SIZE)
        bar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        bar.setContextMenuPolicy(Qt.ContextMenuPolicy.PreventContextMenu)
        self.addToolBar(bar)

        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(24, 24))
        bar.addWidget(logo)
        brand = QLabel(APP_NAME)
        brand.setObjectName("brand")
        bar.addWidget(brand)
        bar.addSeparator()

        def action(text, icon_name, slot, shortcut=None, tip=None, color=theme.TEXT):
            act = QAction(theme.icon(icon_name, color), text, self)
            act.triggered.connect(slot)
            if shortcut:
                act.setShortcut(shortcut)
            if tip:
                act.setToolTip(tip)
            bar.addAction(act)
            return act

        # A lambda, because triggered() would otherwise pass its 'checked' flag as `template`.
        new = action("New", "new", lambda: self.new_project(), QKeySequence.StandardKey.New,
                     "Start a new design")
        menu = QMenu(self)
        for label, template in (("Box", BOX), ("Round container", CYLINDER),
                                ("Shallow tray with compartments", TRAY_TEMPLATE)):
            menu.addAction(label, lambda t=template: self.new_project(t))
        new.setMenu(menu)
        bar.widgetForAction(new).setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        open_action = action("Open", "open", self.open_project, QKeySequence.StandardKey.Open,
                             "Open a project file (the arrow lists recent designs)")
        self.recent_menu = QMenu(self)
        self.recent_menu.aboutToShow.connect(self._fill_recent_menu)
        open_action.setMenu(self.recent_menu)
        bar.widgetForAction(open_action).setPopupMode(QToolButton.ToolButtonPopupMode.MenuButtonPopup)
        action("Save", "save", self.save_project, QKeySequence.StandardKey.Save,
               "Save an editable project file")
        save_as = QAction("Save As…", self)
        save_as.setShortcut(QKeySequence.StandardKey.SaveAs)
        save_as.triggered.connect(self.save_project_as)
        self.addAction(save_as)
        bar.addSeparator()
        undo = self.undo_stack.createUndoAction(self, "Undo")
        undo.setIcon(theme.icon("undo"))
        undo.setShortcut(QKeySequence.StandardKey.Undo)
        redo = self.undo_stack.createRedoAction(self, "Redo")
        redo.setIcon(theme.icon("redo"))
        redo.setShortcut(QKeySequence.StandardKey.Redo)
        for act in (undo, redo):
            bar.addAction(act)
            # Icon only: the text ("Undo Change width") changes and would shift the bar.
            bar.widgetForAction(act).setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)

        # The design's name in the middle.
        for _ in range(2):
            spacer = QWidget()
            spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            bar.addWidget(spacer)
            if _ == 0:
                self.title_label = QLabel()
                self.title_label.setObjectName("docTitle")
                bar.addWidget(self.title_label)

        self.export_action = action("Export for printing…", "export", self.export_stl,
                                    QKeySequence("Ctrl+E"),
                                    "Save files you can open in your slicer (Ctrl+E)", "#ffffff")
        export_button = bar.widgetForAction(self.export_action)
        export_button.setObjectName("primary")
        export_button.setCursor(Qt.CursorShape.PointingHandCursor)
        theme.repolish(export_button)
        self.export_tool_button = export_button
        gap = QWidget()
        gap.setFixedWidth(6)
        bar.addWidget(gap)
        # Help: the welcome tour and About, behind one "?" button.
        self.welcome_action = QAction(theme.icon("tour"), "Welcome tour", self)
        self.welcome_action.setShortcut(QKeySequence(Qt.Key.Key_F1))
        self.welcome_action.triggered.connect(lambda: self.show_welcome())
        self.about_action = QAction(theme.icon("info"), "About", self)
        self.about_action.triggered.connect(self.show_about)
        for act in (self.welcome_action, self.about_action):
            self.addAction(act)               # so F1 works while the menu is closed
        help_menu = QMenu(self)
        help_menu.addAction(self.welcome_action)
        help_menu.addAction(self.about_action)
        help_button = QToolButton()
        help_button.setIcon(theme.icon("help"))
        help_button.setToolTip("Help: the welcome tour (F1) and About")
        help_button.setMenu(help_menu)
        help_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        help_button.setCursor(Qt.CursorShape.PointingHandCursor)
        bar.addWidget(help_button)
        delete = QAction(self, shortcut=QKeySequence.StandardKey.Delete)
        delete.triggered.connect(self._delete_selected)
        self.addAction(delete)

    def _build_rail(self) -> QWidget:
        """The steps down the left side: Shape, Holes, Posts, Lid, Export."""
        rail = self.rail = QWidget()
        rail.setObjectName("rail")
        rail.setFixedWidth(80)
        layout = QVBoxLayout(rail)
        layout.setContentsMargins(8, 12, 8, 12)
        layout.setSpacing(6)
        self.rail_group = QButtonGroup(self)
        self.rail_buttons: list[QToolButton] = []
        for index, (icon_name, text, tip) in enumerate(STEPS):
            button = QToolButton()
            button.setObjectName("railButton")
            button.setText(text)
            button.setCheckable(True)
            button.setIcon(theme.icon(icon_name, theme.MUTED, checked=theme.ACCENT_TEXT))
            button.setIconSize(QSize(22, 22))
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            button.setMinimumHeight(60)
            button.setToolTip(f"{tip}  (Ctrl+{index + 1})")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, i=index: self.tabs.setCurrentIndex(i))
            QShortcut(QKeySequence(f"Ctrl+{index + 1}"), self,
                      lambda i=index: self.tabs.setCurrentIndex(i))
            self.rail_group.addButton(button, index)
            self.rail_buttons.append(button)
            layout.addWidget(button)
        layout.addStretch()
        self.rail_buttons[0].setChecked(True)
        return rail

    def _on_step_changed(self, index: int):
        self.rail_buttons[index].setChecked(True)
        if index == TAB_CHECK:
            self._refresh_fit_test()

    def _build_view_overlay(self):
        """Floating buttons over the 3D view: camera presets and the lid toggle."""
        frame = QFrame()
        frame.setObjectName("viewOverlay")
        row = QHBoxLayout(frame)
        row.setContentsMargins(4, 4, 4, 4)
        row.setSpacing(2)
        for key, text, tip in (("3d", "3D", "Look at it from the front left, from above (Ctrl+0)"),
                               ("front", "Front", "Look straight at the front"),
                               ("top", "Top", "Look down from above"),
                               ("side", "Side", "Look at the right side")):
            button = QToolButton()
            button.setText(text)
            button.setToolTip(tip)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _=False, k=key: self.viewer.set_view(self.project, k))
            row.addWidget(button)
        QShortcut(QKeySequence("Ctrl+0"), self, lambda: self.viewer.reset_view(self.project))
        divider = QFrame()
        divider.setObjectName("overlayDivider")
        divider.setFixedSize(1, 18)
        row.addWidget(divider)
        self.show_lid_action = QAction(theme.icon("eye", theme.MUTED, checked=theme.ACCENT_TEXT),
                                       "Lid", self, checkable=True, checked=True)
        self.show_lid_action.setToolTip("Show or hide the lid in the preview (Ctrl+L)")
        self.show_lid_action.setShortcut(QKeySequence("Ctrl+L"))
        self.show_lid_action.toggled.connect(self._on_show_lid)
        self.see_through_action = QAction(theme.icon("xray", theme.MUTED, checked=theme.ACCENT_TEXT),
                                          "See-through", self, checkable=True)
        self.see_through_action.setToolTip(
            "See through the walls and the lid, to check where holes, posts and boards sit "
            "(Ctrl+T)")
        self.see_through_action.setShortcut(QKeySequence("Ctrl+T"))
        self.see_through_action.toggled.connect(self._on_see_through)
        self.sizes_action = QAction(theme.icon("ruler", theme.MUTED, checked=theme.ACCENT_TEXT),
                                    "Sizes", self, checkable=True)
        self.sizes_action.setToolTip("Show the measurements: the outside size, and where the "
                                     "selected hole is (Ctrl+M)")
        self.sizes_action.setShortcut(QKeySequence("Ctrl+M"))
        self.sizes_action.setChecked(self.settings.value("view/sizes", True, type=bool))
        self.viewer.show_sizes = self.sizes_action.isChecked()
        self.sizes_action.toggled.connect(self._on_sizes)
        for act in (self.show_lid_action, self.see_through_action, self.sizes_action):
            self.addAction(act)                 # so the shortcuts work anywhere in the window
            button = QToolButton()
            button.setDefaultAction(act)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            button.setIconSize(QSize(16, 16))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            row.addWidget(button)
        self.view_overlay = frame
        self.viewer.set_overlay(frame)

    def _build_shape_tab(self):
        widget, layout = page("Shape & size",
                              "Choose what you're making, then type its size in millimetres.")
        box, lay = card("What are you making?")
        self.start_card = box
        row = QHBoxLayout()
        row.setSpacing(8)
        self.shape_group = QButtonGroup(self)
        self.shape_buttons = {}
        for shape, text, icon_name in ((BOX, "Box", "box"), (CYLINDER, "Round container", "cylinder")):
            btn = QPushButton(text, checkable=True)
            btn.setObjectName("tile")
            btn.setIcon(theme.icon(icon_name, theme.MUTED, checked=theme.ACCENT_TEXT))
            btn.setIconSize(QSize(22, 22))
            btn.setMinimumHeight(48)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.shape_group.addButton(btn)
            self.shape_buttons[shape] = btn
            btn.clicked.connect(lambda _=False, s=shape: self._on_shape_clicked(s))
            row.addWidget(btn)
        lay.addLayout(row)
        self.template_combo = QComboBox()
        self._fill_template_combo()
        self.template_combo.setToolTip("Ready-made boxes, sized to fit: you can change "
                                       "everything afterwards.")
        self.template_combo.activated.connect(self._on_template)
        self.template_combo.setMinimumHeight(34)
        self.template_combo.setMaxVisibleItems(20)
        lay.addWidget(self.template_combo)
        self.template_note = hint("")
        lay.addWidget(self.template_note)
        self.save_template_button = icon_button("Save as my template…", "template",
                                                tip="Keep this design in the template list, to "
                                                    "start new designs from it")
        self.save_template_button.setObjectName("flat")
        self.save_template_button.setIcon(theme.icon("template", theme.MUTED))
        self.save_template_button.clicked.connect(self.save_as_my_template)
        lay.addWidget(self.save_template_button, 0, Qt.AlignmentFlag.AlignLeft)
        form = form_layout()
        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Give it a name")
        self.name_edit.textEdited.connect(
            lambda t: self.edit("Rename", lambda p: setattr(p, "name", t), merge="name"))
        form.addRow("Name", self.name_edit)
        lay.addLayout(form)
        layout.addWidget(box)

        box, lay = card("Size")
        self.size_card = box
        row = QHBoxLayout()
        row.setSpacing(0)
        self.mode_group = QButtonGroup(self)
        self.mode_outside = QPushButton("Outside size", checkable=True)
        self.mode_inside = QPushButton("Inside space", checkable=True)
        for btn, mode, name in ((self.mode_outside, OUTSIDE, "segmentLeft"),
                                (self.mode_inside, INSIDE, "segmentRight")):
            btn.setObjectName(name)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.mode_group.addButton(btn)
            btn.toggled.connect(lambda on, m=mode: on and self.edit(
                "Change measuring", lambda p: p.set_size_mode(m)))
            row.addWidget(btn, 1)
        lay.addLayout(row)
        lay.addWidget(hint("Outside = how big the finished object is. "
                           "Inside = how much room there is for your things."))
        form = form_layout()
        self.width_spin = spin(*SIZE_RANGE)
        self.depth_spin = spin(*SIZE_RANGE)
        self.diameter_spin = spin(*SIZE_RANGE)
        self.height_spin = spin(*SIZE_RANGE)
        self.width_spin.setToolTip("Left to right")
        self.depth_spin.setToolTip("Front to back")
        self.height_spin.setToolTip("Bottom to top, without the lid")
        self.width_label, self.depth_label = QLabel("Width"), QLabel("Depth")
        self.diameter_label = QLabel("Diameter")
        form.addRow(self.width_label, self.width_spin)
        form.addRow(self.depth_label, self.depth_spin)
        form.addRow(self.diameter_label, self.diameter_spin)
        form.addRow("Height", self.height_spin)
        lay.addLayout(form)
        self.size_summary = QLabel()
        self.size_summary.setObjectName("summary")
        self.size_summary.setWordWrap(True)
        lay.addWidget(self.size_summary)
        layout.addWidget(box)

        box, lay = card("Walls & corners")
        form = form_layout()
        self.wall_spin = spin(*WALL_RANGE, step=0.2, decimals=2)
        self.bottom_spin = spin(*WALL_RANGE, step=0.2, decimals=2)
        self.corner_spin = spin(0.0, 150.0, step=1.0)
        self.corner_spin.setToolTip("How round the corners are when seen from above. 0 = sharp corners.")
        self.corner_label = QLabel("Rounded corners")
        form.addRow("Wall thickness", self.wall_spin)
        form.addRow("Bottom thickness", self.bottom_spin)
        form.addRow(self.corner_label, self.corner_spin)
        self.inside_corners = QComboBox()
        for key, text in INSIDE_CORNER_LABELS.items():
            self.inside_corners.addItem(text, key)
        self.inside_corners.setToolTip("Where the walls meet the floor (and each other). Rounded or "
                                       "angled corners are stronger and easier to clean.")
        self.inside_corners.activated.connect(
            lambda _: self.edit("Change inside corners", lambda p: setattr(
                p, "inside_corners", self.inside_corners.currentData())))
        self.inside_corner_size = spin(0.5, 20.0, step=0.5)
        self.inside_corner_size.setToolTip("How far the rounding or bevel reaches up the wall "
                                           "and across the floor")
        self.inside_corner_size.valueChanged.connect(
            lambda v: self.edit("Change inside corners",
                                lambda p: setattr(p, "inside_corner_size", v), merge="inside_size"))
        form.addRow("Inside corners", self.inside_corners)
        form.addRow("Corner size", self.inside_corner_size)
        self.shape_form = form
        lay.addLayout(form)
        layout.addWidget(box)
        for widget_, attr, label in (
                (self.width_spin, "width", "Change width"),
                (self.depth_spin, "depth", "Change depth"),
                (self.diameter_spin, "diameter", "Change diameter"),
                (self.height_spin, "height", "Change height"),
                (self.wall_spin, "wall", "Change wall thickness"),
                (self.bottom_spin, "bottom", "Change bottom thickness"),
                (self.corner_spin, "corner_radius", "Change corners")):
            widget_.valueChanged.connect(
                lambda value, a=attr, lbl=label: self.edit(lbl, lambda p: setattr(p, a, value), merge=a))

        box, lay = card("Compartments")
        self.divider_box = QWidget()
        form = self.divider_form = form_layout(self.divider_box)
        self.div_across = int_spin(1, MAX_COMPARTMENTS)
        self.div_deep = int_spin(1, MAX_COMPARTMENTS)
        self.div_across.setToolTip("How many compartments from left to right. 1 = no dividers.")
        self.div_deep.setToolTip("How many compartments from front to back. 1 = no dividers.")
        self.div_thickness = spin(*DIVIDER_RANGE, step=0.2, decimals=2)
        self.div_full = QCheckBox("Full height")
        self.div_height = spin(1.0, 300.0, step=1.0)
        self.div_height.setToolTip("Lower dividers make it easier to reach into the compartments")
        form.addRow("Left to right", self.div_across)
        self.width_sizes = self._compartment_sizes("widths", "width", "from the left")
        form.addRow(self.width_sizes.box)
        form.addRow("Front to back", self.div_deep)
        self.depth_sizes = self._compartment_sizes("depths", "depth", "from the front")
        form.addRow(self.depth_sizes.box)
        form.addRow("Divider thickness", self.div_thickness)
        form.addRow("Divider height", self.div_full)
        form.addRow("", self.div_height)
        self.div_across.valueChanged.connect(
            lambda v: self.edit("Change compartments", lambda p: _set_count(p, "across", v),
                                merge="div_across"))
        self.div_deep.valueChanged.connect(
            lambda v: self.edit("Change compartments", lambda p: _set_count(p, "deep", v),
                                merge="div_deep"))
        self.div_thickness.valueChanged.connect(
            lambda v: self.edit("Change divider thickness",
                                lambda p: setattr(p.dividers, "thickness", v), merge="div_t"))
        self.div_full.toggled.connect(self._on_divider_full)
        self.div_height.valueChanged.connect(
            lambda v: self.edit("Change divider height", lambda p: setattr(p.dividers, "height", v),
                                merge="div_h"))
        lay.addWidget(self.divider_box)
        self.divider_info = hint("")
        lay.addWidget(self.divider_info)
        layout.addWidget(box)
        layout.addWidget(self._build_fixing_card())
        layout.addStretch()
        return widget

    def _build_fixing_card(self) -> QFrame:
        """Screw tabs to screw it down, and keyholes to hang it on a wall."""
        box, lay = card("Fix it in place")
        self.fixing_card = box
        self.fix_tabs = QCheckBox("Screw tabs at the bottom, to screw it down")
        self.fix_tabs.setToolTip("Two flat tabs with a screw hole, at the left and the right")
        self.fix_keyholes = QCheckBox("Keyhole slots in the back, to hang it on a wall")
        self.fix_keyholes.setToolTip("Hang it on screws in the wall: the heads go through the "
                                     "big holes and the box slides down onto them")
        self.fix_tabs.toggled.connect(
            lambda on: self.edit("Screw tabs", lambda p: setattr(p.fixing, "tabs", on)))
        self.fix_keyholes.toggled.connect(
            lambda on: self.edit("Keyhole slots", lambda p: setattr(p.fixing, "keyholes", on)))
        lay.addWidget(self.fix_tabs)
        lay.addWidget(self.fix_keyholes)
        self.fixing_box = QWidget()
        form = self.fixing_form = form_layout(self.fixing_box)
        self.fix_screw = QComboBox()
        for size in FIXING_SCREWS:
            self.fix_screw.addItem(f"{size:g} mm (wood or M{size:g})" if size != 3.5
                                   else "3.5 mm (wood)", size)
        self.fix_screw.activated.connect(
            lambda _: self.edit("Change screw size",
                                lambda p: setattr(p.fixing, "screw", self.fix_screw.currentData())))
        form.addRow("Screws", self.fix_screw)
        self.fix_spacing = spin(0.0, 500.0, step=1.0)
        self.fix_spacing.setSpecialValueText("As far apart as fits")
        self.fix_spacing.setToolTip("Middle to middle, straight across. To hang it on two screws "
                                    "that are already in the wall, type how far apart they are.")
        self.fix_spacing.valueChanged.connect(
            lambda v: self.edit("Change keyhole spacing",
                                lambda p: setattr(p.fixing, "keyhole_spacing", v), merge="keyholes"))
        form.addRow("Keyholes apart", self.fix_spacing)
        lay.addWidget(self.fixing_box)
        self.fixing_info = hint("")
        lay.addWidget(self.fixing_info)
        return box

    def _refresh_fixing(self):
        p, f = self.project, self.project.fixing
        set_quietly(self.fix_tabs, f.tabs)
        set_quietly(self.fix_keyholes, f.keyholes)
        set_quietly(self.fix_screw, f.screw)
        set_quietly(self.fix_spacing, f.keyhole_spacing)
        self.fixing_box.setVisible(f.tabs or f.keyholes)
        self.fixing_form.setRowVisible(self.fix_spacing, f.keyholes)
        lines = []
        if f.keyholes:
            spacing = keyhole_spacing(p)
            if spacing > 0:
                lines.append(f"Hang it on two screws {spacing:.1f} mm apart (at most "
                             f"{keyhole_max_spacing(p):.1f} mm), heads about 4 mm out.")
            else:
                lines.append("One keyhole in the middle: the back is too narrow for two.")
        self.fixing_info.setText(" ".join(lines))
        self.fixing_info.setVisible(bool(lines))

    def _build_holes_tab(self):
        widget, layout = page("Holes", "Openings for cables, screws, USB plugs, switches and air.")
        box, lay = card("Add an opening")
        self.add_holes_card = box
        row = QHBoxLayout()
        row.setSpacing(8)
        self.add_hole_button = icon_button("Round", "round-hole", "tile", "A round hole: cables, screws")
        self.add_rect_button = icon_button("Rectangle", "rect-hole", "tile",
                                           "A rectangular opening: USB plugs, switches, displays")
        self.add_vent_button = icon_button("Air vent", "vent", "tile",
                                           "A row of slots that lets air in and out")
        self.add_notch_button = icon_button("Cable notch", "notch", "tile",
                                            "A notch in the top of a wall, so a cable can come out "
                                            "with the lid on, or in a divider, so it can go from "
                                            "one compartment to the next")
        grid = QGridLayout()
        grid.setSpacing(8)
        for i, button in enumerate((self.add_hole_button, self.add_rect_button,
                                    self.add_vent_button, self.add_notch_button)):
            button.setMinimumHeight(44)
            grid.addWidget(button, i // 2, i % 2)
        row.addLayout(grid)
        self.add_notch_button.clicked.connect(lambda: self.add_hole(kind=NOTCH))
        # Lambdas, because clicked() would otherwise pass its 'checked' flag as `surface`.
        self.add_hole_button.clicked.connect(lambda: self.add_hole())
        self.add_rect_button.clicked.connect(lambda: self.add_hole(kind=RECT))
        self.add_vent_button.clicked.connect(lambda: self.add_hole(kind=VENT))
        lay.addLayout(row)
        lay.addWidget(hint("Tip: double-click a wall in the 3D view to put a hole right there, "
                           "and drag holes to move them."))
        self.hole_list = QListWidget()
        self.hole_list.setMaximumHeight(150)
        self.hole_list.currentRowChanged.connect(self._on_hole_row_changed)
        lay.addWidget(self.hole_list)
        layout.addWidget(box)

        self.hole_card, lay = card("Selected opening")
        self.hole_problem = error_label()        # first, so it's seen without scrolling
        lay.addWidget(self.hole_problem)
        self.hole_box = QWidget()
        form = self.hole_form = form_layout(self.hole_box)
        self.surface_combo = QComboBox()
        self.surface_combo.activated.connect(self._on_surface_changed)
        form.addRow("Where", self.surface_combo)
        self.kind_combo = QComboBox()
        for kind, label in HOLE_KIND_LABELS.items():
            self.kind_combo.addItem(label, kind)
        self.kind_combo.activated.connect(self._on_kind_changed)
        form.addRow("Shape", self.kind_combo)
        self.hole_diameter = spin(*HOLE_DIAMETER_RANGE, step=0.5)
        self.hole_diameter.valueChanged.connect(
            lambda v: self._edit_hole("Change hole size", "diameter", v))
        form.addRow("Diameter", self.hole_diameter)
        self.hole_width = spin(*RECT_SIZE_RANGE, step=0.5)
        self.hole_height = spin(*RECT_SIZE_RANGE, step=0.5)
        self.hole_width.valueChanged.connect(lambda v: self._edit_hole("Change hole size", "width", v))
        self.hole_height.valueChanged.connect(lambda v: self._edit_hole("Change hole size", "height", v))
        self.hole_width.setToolTip("Left to right (around, on a round wall)")
        self.hole_height.setToolTip("Up and down (front to back, on the bottom or lid)")
        form.addRow("Width", self.hole_width)
        form.addRow("Height", self.hole_height)
        self.vent_slot = spin(0.5, 20.0, step=0.5)
        self.vent_gap = spin(0.5, 20.0, step=0.5)
        self.vent_slot.valueChanged.connect(lambda v: self._edit_hole("Change slot width", "slot", v))
        self.vent_gap.valueChanged.connect(lambda v: self._edit_hole("Change gap", "gap", v))
        self.vent_gap.setToolTip("Plastic left between two slots")
        self.vent_direction = QComboBox()
        self.vent_direction.activated.connect(
            lambda _: self._edit_hole("Change slot direction", "slot_direction",
                                      self.vent_direction.currentData()))
        form.addRow("Slot width", self.vent_slot)
        form.addRow("Gap", self.vent_gap)
        form.addRow("Slots run", self.vent_direction)
        self.vent_info = hint("")
        form.addRow("", self.vent_info)
        self.common_sizes = QComboBox()
        self.common_sizes.activated.connect(self._on_common_size)
        self._common_kind = None
        form.addRow("", self.common_sizes)
        self.measure_hint = hint("Plugs and switches vary: measure yours and add a little room.")
        form.addRow("", self.measure_hint)
        self.notch_hint = hint(NOTCH_HINTS[False])
        form.addRow("", self.notch_hint)
        self.hole_rounding = spin(0.0, 50.0, step=0.5)
        self.hole_rounding.setToolTip("Round corners are stronger: cracks start in sharp corners.\n"
                                      "0 = sharp corners.")
        self.hole_rounding.valueChanged.connect(
            lambda v: self._edit_hole("Change corner rounding", "rounding", v))
        form.addRow("Rounded corners", self.hole_rounding)
        self.hole_strengthen = QCheckBox("Thicker frame around it, inside")
        self.hole_strengthen.setToolTip(
            "Adds a frame on the inside of the wall around the opening, so a plug pushed in\n"
            "at an angle doesn't break the edge. Its sides slope at 45°, so it prints without support.")
        self.hole_strengthen.toggled.connect(
            lambda on: self._edit_hole("Strengthen hole edge", "strengthen", on))
        form.addRow("Strengthen", self.hole_strengthen)
        self.u_label, self.v_label = QLabel(), QLabel()
        self.hole_u = spin(-500, 500, step=1.0)
        self.hole_v = spin(-500, 500, step=1.0)
        self.hole_u.valueChanged.connect(lambda v: self._edit_hole("Move hole", "u", v))
        self.hole_v.valueChanged.connect(lambda v: self._edit_hole("Move hole", "v", v))
        form.addRow(self.u_label, self.hole_u)
        form.addRow(self.v_label, self.hole_v)
        form.addRow("", hint("Measured from the middle of the surface. 0 = centred. With "
                             "Sizes on, the 3D view shows how far it is from the edges."))
        buttons = QHBoxLayout()
        center = icon_button("Centre it", "center")
        center.clicked.connect(self._center_hole)
        remove = icon_button("Remove", "trash", "danger")
        remove.clicked.connect(self.remove_selected_hole)
        buttons.addWidget(center)
        buttons.addWidget(remove)
        form.addRow(buttons)
        lay.addWidget(self.hole_box)
        layout.addWidget(self.hole_card)
        layout.addStretch()
        return widget

    def _build_posts_tab(self):
        widget, layout = page("Screw posts", "Posts hold a circuit board, a camera or a fan: in the "
                                             "box, or under or on top of the lid.")
        box, lay = card("Add posts")
        self.add_posts_card = box
        lay.addWidget(hint("Pick what you want to screw on to add all its posts at once, in the right "
                           "pattern. "
                           "Drag the green outline in the 3D view to move them together. "
                           "Boards may overlap if one sits higher, on taller posts."))
        self.board_kind = QComboBox()
        for key, text in mounts.KIND_LABELS.items():
            self.board_kind.addItem(text, key)
        self.board_kind.setToolTip("What you want to mount; the list below shows only those")
        self.board_kind.currentIndexChanged.connect(lambda _: self._fill_board_combo())
        rows = QFormLayout()
        rows.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        rows.addRow("Kind", self.board_kind)
        self.board_combo = QComboBox()
        # Long names must not push the panel wider; the open list shows them in full.
        self.board_combo.setSizeAdjustPolicy(
            QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.board_combo.setMinimumContentsLength(16)
        self._fill_board_combo()
        self.add_posts_button = icon_button("Add", "plus", "primary")
        # A lambda, because clicked() would otherwise pass its 'checked' flag.
        self.add_posts_button.clicked.connect(
            lambda: self.add_mount(self.board_combo.currentData(), self.mount_where.currentData()))
        rows.addRow(self.board_combo)            # the whole width: the names are long
        self.mount_where = self._mount_surface_combo()
        self.mount_where.setToolTip("Where the new posts go: standing on the floor of the box, "
                                    "hanging under the lid (inside), or standing on top of the lid "
                                    "(outside)")
        rows.addRow("Put it", self.mount_where)
        lay.addLayout(rows)
        lay.addWidget(self.add_posts_button)
        self.mount_list = QListWidget()
        self.mount_list.setMaximumHeight(120)
        self.mount_list.currentRowChanged.connect(self._on_mount_row_changed)
        lay.addWidget(self.mount_list)
        layout.addWidget(box)

        self.mount_card, lay = card("Selected board")
        self.mount_problem = error_label()
        lay.addWidget(self.mount_problem)
        self.mount_box = QWidget()
        form = self.mount_form = form_layout(self.mount_box)
        self.mount_surface = self._mount_surface_combo()
        self.mount_surface.setToolTip("On the floor, hanging under the lid, or on top of the lid")
        self.mount_surface.activated.connect(
            lambda _: self._move_mount_to(self.mount_surface.currentData()))
        form.addRow("Where", self.mount_surface)
        self.screw_combo = QComboBox()
        for key, screw in mounts.SCREWS.items():
            self.screw_combo.addItem(f"{key} screw", key)
        self.screw_combo.activated.connect(
            lambda _: self._edit_mount("Change screw size", "screw", self.screw_combo.currentData()))
        form.addRow("Screw", self.screw_combo)
        self.mount_inserts = QCheckBox("Heat-set inserts")
        self.mount_inserts.setToolTip("Holes for brass threads that you melt in with a soldering "
                                      "iron, instead of letting the screw cut its own thread.\n"
                                      "The posts get a little wider. For M2 to M4 screws.")
        self.mount_inserts.toggled.connect(
            lambda on: self._edit_mount("Heat-set inserts", "inserts", on))
        form.addRow("", self.mount_inserts)
        self.post_length = spin(1.0, 100.0, step=0.5)
        self.post_length.setToolTip("How high the posts stand above the floor")
        self.post_length.valueChanged.connect(lambda v: self._edit_mount("Change post length", "length", v))
        form.addRow("Post length", self.post_length)
        self.underside = spin(0.0, 60.0, step=0.5)
        self.underside.setToolTip("Height of the tallest part on the side that faces the posts: a "
                                  "camera's cable socket, pins, or a lens. The posts must be longer.")
        self.underside.valueChanged.connect(
            lambda v: self._edit_mount("Change parts underneath", "underside", v))
        form.addRow("Parts underneath", self.underside)
        self.parts_height = spin(0.0, 60.0, step=0.5)
        self.parts_height.valueChanged.connect(self._set_parts_height)
        form.addRow("Parts on top", self.parts_height)
        self.board_w = spin(5.0, 300.0)
        self.board_d = spin(5.0, 300.0)
        # Negative values are allowed: for a 2-hole board they flip the diagonal, for a
        # 1-hole board they move the hole left or towards the front.
        self.spacing_x = spin(-300.0, 300.0, step=0.5)
        self.spacing_y = spin(-300.0, 300.0, step=0.5)
        for widget_, attr, text in ((self.board_w, "board_width", "Board width"),
                                    (self.board_d, "board_depth", "Board depth"),
                                    (self.spacing_x, "spacing_x", "Holes apart (width)"),
                                    (self.spacing_y, "spacing_y", "Holes apart (depth)")):
            widget_.valueChanged.connect(lambda v, a=attr: self._edit_mount("Change board", a, v))
            form.addRow(text, widget_)
        self.spacing_x.setToolTip("Centre to centre, measured on your board")
        self.spacing_y.setToolTip("Centre to centre, measured on your board")
        self.mount_u = spin(-500, 500)
        self.mount_v = spin(-500, 500)
        self.mount_u.valueChanged.connect(lambda v: self._edit_mount("Move posts", "u", v))
        self.mount_v.valueChanged.connect(lambda v: self._edit_mount("Move posts", "v", v))
        form.addRow("Left / right", self.mount_u)
        form.addRow("Front / back", self.mount_v)
        buttons = QHBoxLayout()
        turn = icon_button("Turn 90°", "rotate", tip="Turn the board so its connectors face another wall")
        turn.clicked.connect(self._turn_mount)
        center = icon_button("Centre", "center")
        center.clicked.connect(self._center_mount)
        remove = icon_button("Remove", "trash", "danger")
        remove.clicked.connect(self.remove_selected_mount)
        for button in (turn, center, remove):
            buttons.addWidget(button)
        form.addRow(buttons)
        lay.addWidget(self.mount_box)
        self.mount_info = hint("")
        lay.addWidget(self.mount_info)
        layout.addWidget(self.mount_card)
        self.mount_empty = hint("No posts yet. Pick a board above and press Add.")
        layout.addWidget(self.mount_empty)
        layout.addStretch()
        return widget

    def _build_lid_tab(self):
        widget, layout = page("Lid", "Add a lid and choose how it closes.")
        box, lay = card()
        self.lid_card = box
        self.lid_check = QCheckBox("Add a lid")
        self.lid_check.setObjectName("switch")
        self.lid_check.setCursor(Qt.CursorShape.PointingHandCursor)
        self.lid_check.toggled.connect(
            lambda on: self.edit("Turn lid on" if on else "Turn lid off",
                                 lambda p: setattr(p.lid, "enabled", on)))
        lay.addWidget(self.lid_check)
        self.lid_box = QWidget()
        form = self.lid_form = form_layout(self.lid_box)
        self.lid_style = QComboBox()
        for key, text in LID_STYLE_LABELS.items():
            self.lid_style.addItem(text, key)
        self.lid_style.activated.connect(
            lambda _: self.edit("Change lid type",
                                lambda p: _set_lid(p, "style", self.lid_style.currentData())))
        form.addRow("Type", self.lid_style)
        self.lid_style_hint = hint("")
        form.addRow(self.lid_style_hint)
        self.lid_screw = QComboBox()
        for key in SCREWS:
            if key not in ("M1", "M1.6"):           # too small to hold a lid down
                self.lid_screw.addItem(f"{key} screws", key)
        self.lid_screw.activated.connect(
            lambda _: self.edit("Change lid screws",
                                lambda p: setattr(p.lid, "screw", self.lid_screw.currentData())))
        form.addRow("Screws", self.lid_screw)
        self.lid_inserts = QCheckBox("Heat-set inserts in the corners")
        self.lid_inserts.setToolTip("Holes for brass threads that you melt in with a soldering "
                                    "iron, so the lid can be screwed on and off many times.")
        self.lid_inserts.toggled.connect(
            lambda on: self.edit("Heat-set inserts", lambda p: setattr(p.lid, "inserts", on)))
        form.addRow("", self.lid_inserts)
        self.lid_magnet = QComboBox()
        for key, magnet in MAGNET_SIZES.items():
            self.lid_magnet.addItem(f"{magnet.diameter:g} × {magnet.thickness:g} mm", key)
        self.lid_magnet.setToolTip("Round neodymium magnets: diameter × thickness. Bigger "
                                   "magnets hold more firmly but need bigger corner columns.")
        self.lid_magnet.activated.connect(
            lambda _: self.edit("Change magnets",
                                lambda p: _set_lid(p, "magnet", self.lid_magnet.currentData())))
        form.addRow("Magnets", self.lid_magnet)
        self.fit_combo = QComboBox()
        for key in ("tight", "normal", "loose", "custom"):
            gap = f" ({FIT_PRESETS[key]:.2f} mm gap)" if key in FIT_PRESETS else ""
            self.fit_combo.addItem(FIT_LABELS[key] + gap, key)
        self.fit_combo.activated.connect(
            lambda _: self.edit("Change lid fit",
                                lambda p: setattr(p.lid, "fit", self.fit_combo.currentData())))
        form.addRow("Fit", self.fit_combo)
        self.gap_spin = spin(0.0, 1.5, step=0.05, decimals=2)
        self.gap_spin.setToolTip("Space between the lid's lip and the wall, on each side")
        self.gap_spin.valueChanged.connect(
            lambda v: self.edit("Change lid gap", lambda p: setattr(p.lid, "custom_gap", v), merge="gap"))
        self.gap_label = QLabel("Gap per side")
        form.addRow(self.gap_label, self.gap_spin)
        self.lid_thickness = spin(*WALL_RANGE, step=0.2, decimals=2)
        self.lid_thickness.valueChanged.connect(
            lambda v: self.edit("Change lid thickness", lambda p: setattr(p.lid, "thickness", v),
                                merge="lid_t"))
        form.addRow("Lid thickness", self.lid_thickness)
        self.lip_height = spin(1.0, 50.0, step=0.5)
        self.lip_height.setToolTip("How far the lip reaches down into the box")
        self.lip_height.valueChanged.connect(
            lambda v: self.edit("Change lip depth", lambda p: setattr(p.lid, "lip_height", v),
                                merge="lip"))
        form.addRow("Lip depth", self.lip_height)
        self.skirt_height = spin(*SKIRT_RANGE, step=0.5)
        self.skirt_height.setToolTip("How far the lid's edge reaches down the outside of the walls. "
                                     "Deeper keeps more rain out.")
        self.skirt_height.valueChanged.connect(
            lambda v: self.edit("Change skirt depth", lambda p: setattr(p.lid, "skirt_height", v),
                                merge="skirt"))
        form.addRow("Skirt depth", self.skirt_height)
        self.lid_opening = QComboBox()
        for key, text in OPENING_LABELS.items():
            self.lid_opening.addItem(text, key)
        self.lid_opening.setToolTip(
            "Makes a tight lid easier to open without prying at it:\n"
            "a tab sticks out of the lid to push up with your thumb,\n"
            "a notch in the top of the wall lets a finger get under the lid.")
        self.lid_opening.activated.connect(
            lambda _: self.edit("Change lid opening",
                                lambda p: setattr(p.lid, "opening", self.lid_opening.currentData())))
        form.addRow("Easy opening", self.lid_opening)
        self.opening_side = self._side_combo("opening_side", "Move the lid's tab and notch")
        self.opening_side.setToolTip("Which side of the box the tab and the notch are on")
        form.addRow("Which side", self.opening_side)
        self.slide_from = self._side_combo("slide_from", "Change where the lid slides in")
        self.slide_from.setToolTip("The side the lid slides in from. That wall is lower at the "
                                   "top so the lid can pass.")
        form.addRow("Slides in from", self.slide_from)
        lay.addWidget(self.lid_box)
        layout.addWidget(box)
        self.lid_tip = QLabel()
        self.lid_tip.setObjectName("callout")
        self.lid_tip.setWordWrap(True)
        layout.addWidget(self.lid_tip)
        layout.addStretch()
        return widget

    def _side_combo(self, attr: str, label: str) -> QComboBox:
        combo = QComboBox()
        for key, text in SIDE_LABELS.items():
            combo.addItem(text, key)
        combo.activated.connect(
            lambda _: self.edit(label, lambda p: setattr(p.lid, attr, combo.currentData())))
        return combo

    def _build_text_tab(self):
        widget, layout = page("Text", "Names and labels on the outside, raised or cut in.")
        box, lay = card("Add text")
        self.add_text_card = box
        self.add_label_button = icon_button("Add text", "plus", "primary")
        self.add_label_button.setMinimumHeight(40)
        # A lambda, because clicked() would otherwise pass its 'checked' flag as `surface`.
        self.add_label_button.clicked.connect(lambda: self.add_label())
        lay.addWidget(self.add_label_button)
        lay.addWidget(hint("Tip: engraved (cut in) text prints neatly on the lid and the "
                           "bottom; raised text looks good on the walls. Drag text in the 3D "
                           "view to move it."))
        self.label_list = QListWidget()
        self.label_list.setMaximumHeight(150)
        self.label_list.currentRowChanged.connect(self._on_label_row_changed)
        lay.addWidget(self.label_list)
        layout.addWidget(box)

        self.label_card, lay = card("Selected text")
        self.label_problem = error_label()
        lay.addWidget(self.label_problem)
        self.label_box = QWidget()
        form = self.label_form = form_layout(self.label_box)
        self.label_text = QLineEdit()
        self.label_text.setPlaceholderText("Type the text")
        self.label_text.setMaxLength(60)
        self.label_text.textEdited.connect(lambda t: self._edit_label("Change text", "text", t))
        form.addRow("Text", self.label_text)
        self.label_surface = QComboBox()
        self.label_surface.activated.connect(self._on_label_surface_changed)
        form.addRow("Where", self.label_surface)
        self.label_style = QComboBox()
        for key, text in LABEL_STYLE_TEXTS.items():
            self.label_style.addItem(text, key)
        self.label_style.activated.connect(
            lambda _: self._edit_label("Change text style", "style", self.label_style.currentData()))
        form.addRow("Style", self.label_style)
        self.label_style_hint = hint("The letters go right through, so light shines through "
                                     "them. Letters like O and A keep their middle with thin "
                                     "bridges.")
        form.addRow("", self.label_style_hint)
        self.label_size = spin(*LABEL_SIZE_RANGE, step=0.5)
        self.label_size.setToolTip("Height of the capital letters")
        self.label_size.valueChanged.connect(lambda v: self._edit_label("Change letter size", "size", v))
        form.addRow("Letter height", self.label_size)
        self.label_depth_name = QLabel("Stands out")
        self.label_depth = spin(*LABEL_DEPTH_RANGE, step=0.1)
        self.label_depth.valueChanged.connect(lambda v: self._edit_label("Change text depth", "depth", v))
        form.addRow(self.label_depth_name, self.label_depth)
        self.label_u_name, self.label_v_name = QLabel(), QLabel()
        self.label_u = spin(-500, 500, step=1.0)
        self.label_v = spin(-500, 500, step=1.0)
        self.label_u.valueChanged.connect(lambda v: self._edit_label("Move text", "u", v))
        self.label_v.valueChanged.connect(lambda v: self._edit_label("Move text", "v", v))
        form.addRow(self.label_u_name, self.label_u)
        form.addRow(self.label_v_name, self.label_v)
        form.addRow("", hint("Measured from the middle of the surface. 0 = centred."))
        buttons = QHBoxLayout()
        center = icon_button("Centre it", "center")
        center.clicked.connect(self._center_label)
        remove = icon_button("Remove", "trash", "danger")
        remove.clicked.connect(self.remove_selected_label)
        buttons.addWidget(center)
        buttons.addWidget(remove)
        form.addRow(buttons)
        lay.addWidget(self.label_box)
        layout.addWidget(self.label_card)
        layout.addStretch()
        return widget

    def _build_check_tab(self):
        widget, layout = page("Check & export", "Check the design, then save files for your slicer.")
        box, lay = card()
        self.check_card = box
        head = QHBoxLayout()
        head.setSpacing(10)
        self.check_icon = QLabel()
        self.check_title = QLabel()
        self.check_title.setObjectName("statusTitle")
        head.addWidget(self.check_icon)
        head.addWidget(self.check_title, 1)
        lay.addLayout(head)
        self.parts_summary = QLabel()
        self.parts_summary.setObjectName("summary")
        self.parts_summary.setWordWrap(True)
        lay.addWidget(self.parts_summary)
        layout.addWidget(box)

        box, lay = card("Checks")
        self.issue_list = QListWidget()
        self.issue_list.setWordWrap(True)
        self.issue_list.setMinimumHeight(170)
        self.issue_list.setIconSize(QSize(18, 18))
        self.issue_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.issue_list.setResizeMode(QListView.ResizeMode.Adjust)
        self.issue_list.setSpacing(1)
        self.issue_list.setMouseTracking(True)
        self.issue_list.setItemDelegate(IssueDelegate(self.issue_list))
        self.issue_list.currentRowChanged.connect(self._on_issue_row_changed)
        lay.addWidget(self.issue_list, 1)
        self.fix_button = icon_button("Fix it", "tick", "primary")
        self.fix_button.clicked.connect(self._apply_fix)
        self.fix_button.setVisible(False)
        lay.addWidget(self.fix_button)
        lay.addWidget(hint("Checks catch problems in the design. They can't guarantee a "
                           "perfect print: that also depends on your printer, material "
                           "and slicer settings."))
        layout.addWidget(box, 1)

        box, lay = card("Export")
        form = form_layout()
        self.format_combo = QComboBox()
        self.format_combo.addItem("STL (one file per part)", "stl")
        self.format_combo.addItem("3MF (all parts in one file)", "3mf")
        self.format_combo.setToolTip("STL works in every slicer. 3MF keeps the parts together, "
                                     "stores the size in millimetres and is smaller.")
        set_quietly(self.format_combo, self.settings.value("export_format", "stl"))
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        form.addRow("File type", self.format_combo)
        self.slicer_combo = QComboBox()
        self.slicer_combo.setToolTip("After exporting, the files can open straight in this slicer.")
        self.slicer_combo.activated.connect(
            lambda _: self.settings.setValue("slicer", self.slicer_combo.currentData()))
        form.addRow("Open in", self.slicer_combo)
        self.export_form = form
        lay.addLayout(form)
        self.export_button = icon_button("", "export", "primary")
        self.export_button.setMinimumHeight(42)
        self.export_button.clicked.connect(self.export_stl)
        lay.addWidget(self.export_button)
        self._on_format_changed()
        self.export_hint = hint("")
        lay.addWidget(self.export_hint)
        self.slicer_hint = hint("")
        lay.addWidget(self.slicer_hint)
        self.refresh_slicers()
        layout.addWidget(box)
        layout.addWidget(self._build_fit_test_card())
        layout.addWidget(self._build_printer_card())
        return widget

    def _build_fit_test_card(self) -> QFrame:
        """Print just the parts that must fit, to check them before the whole thing."""
        box, lay = card("Fit test print")
        self.fit_card = box
        lay.addWidget(hint("Print only the parts that have to fit, to check them with a little "
                           "plastic before you print the whole thing."))
        self.fit_lid_check = QCheckBox("The lid: the top of the box and the edge of the lid")
        self.fit_openings_check = QCheckBox("Openings in the walls")
        for check in (self.fit_lid_check, self.fit_openings_check):
            check.setChecked(True)
            check.toggled.connect(self._refresh_fit_test)
            lay.addWidget(check)
        self.fit_summary = hint("")
        lay.addWidget(self.fit_summary)
        self.fit_button = icon_button("", "export")
        self.fit_button.clicked.connect(self.export_fit_test)
        lay.addWidget(self.fit_button)
        self._fit_cache: dict = {}
        self._on_format_changed()
        return box

    def fit_test_choice(self) -> tuple[bool, bool]:
        """Which tests are ticked (and possible): (lid, openings)."""
        return (self.fit_lid_check.isChecked() and not self.fit_lid_check.isHidden(),
                self.fit_openings_check.isChecked() and not self.fit_openings_check.isHidden())

    def _refresh_fit_test(self, *_):
        p = self.project
        lid_ok = (self.parts is not None and self.parts.lid is not None
                  and geometry.fit_test_lid_band(p) is not None)
        openings_ok = geometry.fit_test_openings_band(p) is not None
        posts = any(m.length > 0 for m in p.mounts)
        holes = any(h.surface in geometry.WALL_SURFACES and h.kind != VENT for h in p.holes)
        self.fit_openings_check.setText(
            "Screw posts and openings in the walls" if posts and holes else
            "Screw posts, to try the board on them" if posts else "Openings in the walls")
        self.fit_lid_check.setHidden(not lid_ok)
        self.fit_openings_check.setHidden(not openings_ok)
        lid, openings = self.fit_test_choice()
        ready = False
        if not lid_ok and not openings_ok:
            text = "Nothing to test yet: add a lid, openings in the walls or screw posts."
        elif self.parts is None or validation.has_errors(self.issues):
            text = "Fix the problems marked in red above first."
        elif not lid and not openings:
            text = "Tick what you want to test."
        elif self.tabs.currentIndex() != TAB_CHECK:
            return                      # the weight is worked out when this step is shown
        else:
            ready = True
            material = self.material_combo.currentData()
            key = (json.dumps(project_io.to_dict(p), sort_keys=True), lid, openings)
            if key not in self._fit_cache:
                pieces = geometry.fit_test_parts(p, lid, openings, self.parts)
                self._fit_cache = {key: (sum(s.volume() for s in pieces.values()),
                                         sum(s.volume() for s in self.parts.printable().values()))}
            test, whole = self._fit_cache[key]
            text = (f"About {printers.grams(test, material):.0f} g of {material}, instead of "
                    f"{printers.grams(whole, material):.0f} g for the whole thing.")
        self.fit_summary.setText(text)
        self.fit_button.setEnabled(ready)

    def _build_printer_card(self) -> QFrame:
        """The user's printer and filament: for the size checks and the plastic estimate."""
        box, lay = card("Your printer and filament")
        self.printer_card = box
        form = self.printer_form = form_layout()
        self.printer_combo = QComboBox()
        self.printer_combo.addItem("Not set", "")
        for key, printer in printers.PRINTERS.items():
            self.printer_combo.addItem(printer.name, key)
        self.printer_combo.addItem("Other (type its size)", printers.CUSTOM)
        form.addRow("Printer", self.printer_combo)
        self.bed_w, self.bed_d, self.bed_h = (spin(50.0, 1000.0, step=5.0, decimals=0)
                                              for _ in range(3))
        bed = QHBoxLayout()
        bed.setSpacing(6)
        for widget, tip in ((self.bed_w, "Plate, left to right"), (self.bed_d, "Plate, front to back"),
                            (self.bed_h, "Tallest print")):
            widget.setToolTip(tip)
            bed.addWidget(widget)
        self.bed_row = QWidget()
        self.bed_row.setLayout(bed)
        bed.setContentsMargins(0, 0, 0, 0)
        form.addRow("Build size", self.bed_row)
        self.nozzle_combo = QComboBox()
        for nozzle in printers.NOZZLES:
            self.nozzle_combo.addItem(f"{nozzle:g} mm", nozzle)
        form.addRow("Nozzle", self.nozzle_combo)
        self.material_combo = QComboBox()
        for material in printers.MATERIALS:
            self.material_combo.addItem(material, material)
        form.addRow("Filament", self.material_combo)
        self.price_spin = spin(0.0, 10000.0, step=5.0, decimals=0)
        self.price_spin.setSuffix(price_suffix())
        self.price_spin.setToolTip("What a 1 kg spool costs you, for the cost estimate. "
                                   "0 = don't show a cost.")
        form.addRow("Price", self.price_spin)
        lay.addLayout(form)
        lay.addWidget(hint("Used to check that the parts fit on your printer and to estimate "
                           "the plastic. Saved for all your designs."))
        # Load the saved choice.
        value = self.settings.value
        set_quietly(self.printer_combo, value("printer/model", ""))
        set_quietly(self.bed_w, float(value("printer/width", 220)))
        set_quietly(self.bed_d, float(value("printer/depth", 220)))
        set_quietly(self.bed_h, float(value("printer/height", 250)))
        set_quietly(self.nozzle_combo, float(value("printer/nozzle", 0.4)))
        set_quietly(self.material_combo, value("printer/material", "PLA"))
        set_quietly(self.price_spin, float(value("printer/price", default_filament_price())))
        for widget in (self.printer_combo, self.nozzle_combo, self.material_combo):
            widget.activated.connect(self._on_printer_changed)
        for widget in (self.bed_w, self.bed_d, self.bed_h, self.price_spin):
            widget.valueChanged.connect(self._on_printer_changed)
        self._show_printer_rows()
        return box

    def _show_printer_rows(self):
        self.printer_form.setRowVisible(self.bed_row, self.printer_combo.currentData() == printers.CUSTOM)

    def _on_printer_changed(self, *_):
        settings = self.settings
        settings.setValue("printer/model", self.printer_combo.currentData())
        settings.setValue("printer/width", self.bed_w.value())
        settings.setValue("printer/depth", self.bed_d.value())
        settings.setValue("printer/height", self.bed_h.value())
        settings.setValue("printer/nozzle", self.nozzle_combo.currentData())
        settings.setValue("printer/material", self.material_combo.currentData())
        settings.setValue("printer/price", self.price_spin.value())
        self._show_printer_rows()
        self.rebuild()

    def printer(self) -> printers.Printer | None:
        """The user's printer, or None when it isn't set."""
        key = self.printer_combo.currentData()
        nozzle = self.nozzle_combo.currentData()
        if key == printers.CUSTOM:
            return printers.Printer("printer", self.bed_w.value(), self.bed_d.value(),
                                    self.bed_h.value(), nozzle)
        if key in printers.PRINTERS:
            return replace(printers.PRINTERS[key], nozzle=nozzle)
        return None

    # ------------------------------------------------------------------
    # Editing + undo
    # ------------------------------------------------------------------
    def edit(self, label: str, change, merge: str | None = None):
        before = project_io.to_dict(self.project)
        trial = copy.deepcopy(self.project)
        change(trial)
        fix_notches(trial)                      # cable notches stay at the top of the wall
        after = project_io.to_dict(trial)
        if after == before:
            return
        self.undo_stack.push(SnapshotCommand(self, before, after, label, merge))

    def restore(self, data: dict):
        self.project = project_io.from_dict(data)
        if self.selected_id and not self.project.hole(self.selected_id):
            self.selected_id = None
        if self.selected_mount_id and not self.project.mount(self.selected_mount_id):
            self.selected_mount_id = None
        if self.selected_label_id and not self.project.label(self.selected_label_id):
            self.selected_label_id = None
        self.refresh_controls()
        # Throttle (not debounce) so the preview keeps up while dragging or typing.
        if not self._rebuild_timer.isActive():
            self._rebuild_timer.start()
        self.viewer.set_hole_markers(self.project, self.selected_id, self._problem_holes())
        self.viewer.set_mount_markers(self.project, self.selected_mount_id, self._problem_mounts())
        self.viewer.set_label_markers(self.project, self.selected_label_id, self._problem_labels())
        self._update_title()

    def _edit_hole(self, label, attr, value):
        hole_id = self.selected_id
        if hole_id is None:
            return
        self.edit(label, lambda p: setattr(p.hole(hole_id), attr, value), merge=f"{hole_id}:{attr}")

    # ------------------------------------------------------------------
    # Refreshing widgets from the model
    # ------------------------------------------------------------------
    def refresh_controls(self):
        p = self.project
        is_box = p.shape == BOX
        for shape, btn in self.shape_buttons.items():
            set_quietly(btn, shape == p.shape)
        set_quietly(self.name_edit, p.name)
        if p.template:
            self.template_note.setText(f"Based on {self._template_label()}. Choose Box or "
                                       "Round container to start over with a plain one.")
        self.template_note.setVisible(bool(p.template))
        for shape, btn in self.shape_buttons.items():
            what = "box" if shape == BOX else "round container"
            btn.setToolTip(f"Start over with a plain {what}" if p.template else
                           f"Make this design a {what}")
        set_quietly(self.mode_outside, p.size_mode == OUTSIDE)
        set_quietly(self.mode_inside, p.size_mode == INSIDE)
        for widget, value in ((self.width_spin, p.width), (self.depth_spin, p.depth),
                              (self.diameter_spin, p.diameter), (self.height_spin, p.height),
                              (self.wall_spin, p.wall), (self.bottom_spin, p.bottom),
                              (self.corner_spin, p.corner_radius)):
            set_quietly(widget, value)
        for widget in (self.width_spin, self.width_label, self.depth_spin, self.depth_label,
                       self.corner_spin, self.corner_label):
            widget.setVisible(is_box)
        self.diameter_spin.setVisible(not is_box)
        self.diameter_label.setVisible(not is_box)
        set_quietly(self.inside_corners, p.inside_corners)
        set_quietly(self.inside_corner_size, p.inside_corner_size)
        self.shape_form.setRowVisible(self.inside_corner_size, p.inside_corners != SHARP)
        self._refresh_size_summary()
        self._refresh_dividers()
        self._refresh_fixing()

        set_quietly(self.lid_check, p.lid.enabled)
        self.lid_box.setEnabled(p.lid.enabled)
        self.lid_box.setVisible(p.lid.enabled)
        self.show_lid_action.setEnabled(p.lid.enabled)
        self.lid_tip.setVisible(p.lid.enabled)
        style = p.lid.style
        set_quietly(self.lid_style, style)
        set_quietly(self.lid_screw, p.lid.screw)
        self.lid_form.setRowVisible(self.lid_screw, style == SCREWED)
        set_quietly(self.lid_inserts, p.lid.inserts)
        self.lid_form.setRowVisible(self.lid_inserts, style == SCREWED)
        set_quietly(self.lid_magnet, p.lid.magnet)
        self.lid_form.setRowVisible(self.lid_magnet, style == MAGNETS)
        self.lid_form.setRowVisible(self.fit_combo, style not in (SCREWED, MAGNETS))
        self.lid_form.setRowVisible(self.gap_spin, style not in (SCREWED, MAGNETS))
        self.gap_spin.setToolTip("Extra room between the threads" if style == THREADED else
                                 "Space between the lid and the walls, on each side")
        self.lid_form.setRowVisible(self.lip_height, style in (PUSH_ON, SNAP, WEATHER))
        self.lid_form.setRowVisible(self.skirt_height, style == WEATHER)
        self.lid_form.setRowVisible(self.lid_opening, style in (PUSH_ON, SNAP, MAGNETS))
        set_quietly(self.lid_opening, p.lid.opening)
        self.lid_form.setRowVisible(self.opening_side,
                                    style in (PUSH_ON, SNAP, MAGNETS) and p.lid.opening != "none")
        set_quietly(self.opening_side, p.lid.opening_side)
        self.lid_form.setRowVisible(self.slide_from, style == SLIDING)
        set_quietly(self.slide_from, p.lid.slide_from)
        side = SIDE_LABELS[p.lid.slide_from].lower()
        self.lid_style_hint.setText(LID_STYLE_HINTS[style])
        upside_down = "\n\nThe lid is exported upside down, which is the best way to print it."
        if lid_prints_upright(p):
            upside_down = "\n\nThe lid is exported the right way up, because posts stand on it."
            if not lid_is_flat_below(p):
                upside_down += " Turn on supports for it in your slicer."
        fit_tip = ("Normal fits most printers. If your lid ends up too tight, choose Loose and "
                   "print just the lid again; if it's too loose, choose Tight.")
        self.lid_tip.setText({
            PUSH_ON: fit_tip + upside_down,
            SNAP: fit_tip + " A looser fit also makes the click softer." + upside_down,
            WEATHER: fit_tip + " The fit is measured outside the walls. To open the lid, push its "
                     "lower edge up with your thumbs." + upside_down,
            SLIDING: fit_tip + f"\n\nThe lid is printed flat. Slide it in from the {side}.",
            SCREWED: "Screws cut their own thread into the plastic. Tighten them gently, just "
                     "until the lid is snug." + upside_down,
            MAGNETS: "Glue the magnets into their pockets with a drop of superglue. Put the "
                     "box's magnets in first, all the same way up; then stick a magnet onto each "
                     "one and mark its top, and glue it into the lid with the mark facing down "
                     "into the pocket, so every pair pulls together." + upside_down,
            THREADED: fit_tip + " Screw it on clockwise; the thread rises 4 mm per turn."
                      + upside_down,
        }[style])
        set_quietly(self.fit_combo, p.lid.fit)
        set_quietly(self.gap_spin, p.lid.gap)
        self.gap_spin.setEnabled(p.lid.fit == "custom")
        set_quietly(self.lid_thickness, p.lid.thickness)
        set_quietly(self.lip_height, p.lid.lip_height)
        set_quietly(self.skirt_height, p.lid.skirt_height)
        self.refresh_holes()
        self.refresh_mounts()
        self.refresh_labels()

    def _compartment_sizes(self, attr: str, word: str, where: str) -> "SimpleNamespace":
        """A switch to set each compartment's size, with one box per compartment."""
        ui = SimpleNamespace(attr=attr, box=QWidget())
        layout = QVBoxLayout(ui.box)
        layout.setContentsMargins(0, 0, 0, 0)
        ui.custom = QCheckBox(f"Set each {word}")
        ui.custom.setToolTip(f"Give the compartments different {attr}, {where}; "
                             "the last one gets the rest of the room.")
        ui.custom.toggled.connect(lambda on: self._on_custom_sizes(attr, on))
        layout.addWidget(ui.custom)
        ui.form = QFormLayout()
        ui.form.setContentsMargins(16, 0, 0, 0)
        ui.spins = []
        for i in range(MAX_COMPARTMENTS - 1):
            box = spin(1.0, 1000.0, step=1.0)
            box.valueChanged.connect(
                lambda v, i=i: self.edit(f"Change compartment {word}",
                                         lambda p: getattr(p.dividers, attr).__setitem__(i, v),
                                         merge=f"div_{attr}{i}"))
            ui.form.addRow(f"{i + 1}{_ordinal(i + 1)} {where}", box)
            ui.spins.append(box)
        ui.rest = error_label()          # red when the last one gets too little room
        ui.form.addRow("Last one", ui.rest)
        layout.addLayout(ui.form)
        return ui

    def _on_custom_sizes(self, attr: str, on: bool):
        def change(p):
            d = p.dividers
            count = d.across if attr == "widths" else d.deep
            span = p.inner_width if attr == "widths" else p.inner_depth
            setattr(d, attr, resized_sizes(span, count, d.thickness, []) if on else [])
        self.edit("Set compartment sizes" if on else "Make compartments the same size", change)

    def _refresh_sizes(self, ui, count: int, chosen: list[float], sizes: list[float]):
        custom = has_set_sizes(chosen, count)
        ui.box.setVisible(count > 1)
        set_quietly(ui.custom, custom)
        for i, box in enumerate(ui.spins):
            shown = custom and i < count - 1
            ui.form.setRowVisible(box, shown)
            if shown:
                set_quietly(box, chosen[i])
        ui.form.setRowVisible(ui.rest, custom)
        if custom:
            ui.rest.setText(f"the rest: {sizes[-1]:.1f} mm")
            theme.set_level(ui.rest, "ok" if sizes[-1] >= 3 else "")

    def _fill_template_combo(self):
        """The template list: the user's own templates first, then the built-in ones."""
        combo = self.template_combo
        combo.blockSignals(True)
        combo.clear()
        combo.addItem(theme.icon("template", theme.MUTED), "…or start from a template", None)

        def heading(text):
            # A heading that can't be picked, then the group's templates.
            combo.addItem(text, None)
            item = combo.model().item(combo.count() - 1)
            item.setEnabled(False)
            font = item.font()
            font.setBold(True)
            item.setFont(font)

        mine = userdata.my_templates()
        if mine:
            heading("My templates")
            for t in mine:
                combo.addItem("    " + t.name, userdata.MY_TEMPLATE + t.name)
                combo.setItemData(combo.count() - 1, f"Your own template, saved in {t.path.parent}",
                                  Qt.ItemDataRole.ToolTipRole)
            combo.addItem("    Rename or remove my templates…", MANAGE_TEMPLATES)
        for title, keys in templates.GROUPS:
            heading(title)
            for key in keys:
                t = templates.TEMPLATES[key]
                combo.addItem("    " + t.label, key)
                combo.setItemData(combo.count() - 1, t.description, Qt.ItemDataRole.ToolTipRole)
        combo.setCurrentIndex(0)
        combo.blockSignals(False)

    def save_as_my_template(self) -> bool:
        """Keep the design as an own template, to start new designs from."""
        name, ok = QInputDialog.getText(self, "Save as my template",
                                        "Name of the template (it will be in the template list):",
                                        text=self.project.name)
        name = name.strip()
        if not ok or not name:
            return False
        existing = userdata.find_template(name)
        if existing is not None and QMessageBox.question(
                self, APP_NAME, f"You already have a template called “{existing.name}”. "
                                "Replace it?") != QMessageBox.StandardButton.Yes:
            return False
        try:
            userdata.save_template(self.project, name)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Couldn't save the template:\n{exc}")
            return False
        self._fill_template_combo()
        self.statusBar().showMessage(f"Saved “{name}” as your template. Start from it under "
                                     "“…or start from a template”.", 8000)
        return True

    def manage_my_templates(self):
        dialog = MyTemplatesDialog(self)
        dialog.exec()
        self._fill_template_combo()

    def _on_template(self, index: int):
        key = self.template_combo.itemData(index)
        self.template_combo.setCurrentIndex(0)
        if key is None:
            return
        if key == MANAGE_TEMPLATES:
            self.manage_my_templates()
            return
        if key.startswith(userdata.MY_TEMPLATE):
            name = key[len(userdata.MY_TEMPLATE):]
            mine = userdata.find_template(name)
            if mine is None:
                self._fill_template_combo()
                return
            try:
                project = userdata.load_template(mine)
            except project_io.ProjectFileError as exc:
                QMessageBox.warning(self, APP_NAME, str(exc))
                return
            self._replace_project(f"Start from “{mine.name}”", project)
            self.statusBar().showMessage(f"Started from your template “{mine.name}”. "
                                         "Undo goes back to what you had.", 10000)
            return
        template = templates.TEMPLATES[key]
        self._replace_project(f"Start from “{template.label}”", templates.from_template(key))
        self.statusBar().showMessage(f"{template.label}: {template.description} "
                                     "Undo goes back to what you had.", 10000)

    def _on_shape_clicked(self, shape: str):
        """Box or Round container: reshape your own design, or start over after a template."""
        if not self.project.template:
            self.edit("Change shape", lambda p: p.set_shape(shape))
            return
        what = "box" if shape == BOX else "round container"
        before = self._template_label()
        self._replace_project(f"Start a plain {what}", default_project(shape))
        self.statusBar().showMessage(f"Started a plain {what}. Undo brings back {before}.",
                                     10000)

    def _replace_project(self, label: str, fresh: Project):
        """Swap in a whole new design as one undo step, and show all of it."""
        self.selected_id = self.selected_mount_id = self.selected_label_id = None
        self.edit(label, lambda p: p.__dict__.update(fresh.__dict__))
        self.viewer._fitted_size = None
        self.rebuild()

    def _template_label(self) -> str:
        """“the “Pi case” template” or “your “Screw box” template”."""
        key = self.project.template
        if key.startswith(userdata.MY_TEMPLATE):
            return f"your “{key[len(userdata.MY_TEMPLATE):]}” template"
        template = templates.TEMPLATES.get(key)
        return f"the “{template.label}” template" if template else "the template"

    def _refresh_dividers(self):
        p, d = self.project, self.project.dividers
        is_box = p.shape == BOX
        self.divider_box.setVisible(is_box)
        for widget, value in ((self.div_across, d.across), (self.div_deep, d.deep),
                              (self.div_thickness, d.thickness)):
            set_quietly(widget, value)
        set_quietly(self.div_full, d.height == 0)
        set_quietly(self.div_height, d.height if d.height > 0 else p.inner_height)
        self.divider_form.setRowVisible(self.div_height, d.height > 0)
        for widget in (self.div_thickness, self.div_full):
            widget.setEnabled(d.enabled)
        widths, depths = compartment_widths(p), compartment_depths(p)
        self._refresh_sizes(self.width_sizes, d.across, d.widths, widths)
        self._refresh_sizes(self.depth_sizes, d.deep, d.depths, depths)
        if not is_box:
            self.divider_info.setText("Dividers are available for boxes.")
        elif not d.enabled:
            self.divider_info.setText("Set more than 1 to split the box into compartments.")
        elif len(set(round(w, 1) for w in widths)) == len(set(round(x, 1) for x in depths)) == 1:
            count = d.across * d.deep
            self.divider_info.setText(f"{count} compartments, each {widths[0]:.1f} × "
                                      f"{depths[0]:.1f} mm inside.")
        else:
            def listed(sizes):
                sizes = [round(x, 1) for x in sizes]
                if len(set(sizes)) == 1:
                    return f"{sizes[0]:g} mm each"
                return " + ".join(f"{x:g}" for x in sizes) + " mm"
            self.divider_info.setText(f"{d.across * d.deep} compartments inside. "
                                      f"Widths from the left: {listed(widths)}. "
                                      f"Depths from the front: {listed(depths)}.")

    def _on_divider_full(self, full: bool):
        height = 0.0 if full else round(self.project.inner_height / 2, 1)
        self.edit("Change divider height", lambda p: setattr(p.dividers, "height", height))

    def _refresh_size_summary(self):
        p = self.project
        if p.shape == BOX:
            outer = f"{p.outer_width:g} × {p.outer_depth:g} × {p.outer_height:g} mm"
            inner = f"{p.inner_width:g} × {p.inner_depth:g} × {p.inner_height:g} mm"
        else:
            outer = f"⌀ {p.outer_diameter:g} × {p.outer_height:g} mm"
            inner = f"⌀ {p.outer_diameter - 2 * p.wall:g} × {p.inner_height:g} mm"
        rows = [("Outside", outer), ("Inside space", inner)]
        if has_weather_lid(p):                      # it's wider than the box
            wider = 2 * lid_overhang(p)
            size = (f"{p.outer_width + wider:g} × {p.outer_depth + wider:g}" if p.shape == BOX
                    else f"⌀ {p.outer_diameter + wider:g}")
            rows.append(("With the lid on", f"{size} × {p.closed_height:g} mm"))
        elif p.lid.enabled:
            rows.append(("Height with lid on", f"{p.closed_height:g} mm"))
        self.size_summary.setText(summary_table(rows))

    def refresh_holes(self):
        p = self.project
        self.hole_list.blockSignals(True)
        self.hole_list.clear()
        current = -1
        for i, hole in enumerate(p.holes):
            where = surface_label(p, hole.surface)
            item = QListWidgetItem(self._list_icon(HOLE_ICONS[hole.kind], hole_id=hole.id),
                                   f"Hole {i + 1} · {where} · {hole.size_label}")
            self.hole_list.addItem(item)
            if hole.id == self.selected_id:
                current = i
        self.hole_list.setCurrentRow(current)
        self.hole_list.blockSignals(False)
        fit_list(self.hole_list, 5)

        hole = p.hole(self.selected_id) if self.selected_id else None
        self.hole_box.setEnabled(hole is not None)
        self.hole_card.setVisible(hole is not None)
        self.hole_list.setVisible(bool(p.holes))
        self.surface_combo.blockSignals(True)
        self.surface_combo.clear()
        for s in p.surfaces():
            if hole is not None and hole.kind == NOTCH and s not in WALL_SURFACES:
                continue                                  # a notch only goes in a wall ...
            self.surface_combo.addItem(SURFACE_LABELS[s], s)
        if hole is not None and hole.kind == NOTCH:
            for s in divider_surfaces(p):                 # ... or in a divider
                self.surface_combo.addItem(surface_label(p, s), s)
        if hole is not None and hole.surface not in hole_surfaces(p):
            self.surface_combo.addItem(surface_label(p, hole.surface) + " (gone)", hole.surface)
        self.surface_combo.blockSignals(False)
        if hole is None:
            self.u_label.setText("Left / right")
            self.v_label.setText("Up / down")
            self.hole_problem.setText("")
            return
        set_quietly(self.surface_combo, hole.surface)
        set_quietly(self.kind_combo, hole.kind)
        is_round, is_vent = hole.kind == ROUND, hole.kind == VENT
        is_rect = not is_round
        set_quietly(self.hole_diameter, hole.diameter)
        set_quietly(self.hole_width, hole.width)
        set_quietly(self.hole_height, hole.height)
        set_quietly(self.vent_slot, hole.slot)
        set_quietly(self.vent_gap, hole.gap)
        flat = hole.surface in (BOTTOM, LID)
        self.vent_direction.blockSignals(True)
        self.vent_direction.clear()
        self.vent_direction.addItem("Front to back" if flat else "Up and down", ALONG_V)
        self.vent_direction.addItem("Left to right" if flat else "Sideways", ALONG_U)
        self.vent_direction.blockSignals(False)
        set_quietly(self.vent_direction, hole.slot_direction)
        if is_vent:
            tip = "" if flat or hole.slot_direction == ALONG_V else (
                " Up-and-down slots print more cleanly in walls.")
            self.vent_info.setText(f"{hole.slot_count} slots fit in this vent.{tip}")
        self.hole_form.setRowVisible(self.hole_diameter, is_round)
        self.hole_form.setRowVisible(self.hole_width, is_rect)
        self.hole_form.setRowVisible(self.hole_height, is_rect)
        for widget in (self.vent_slot, self.vent_gap, self.vent_direction, self.vent_info):
            self.hole_form.setRowVisible(widget, is_vent)
        self.hole_form.setRowVisible(self.common_sizes, not is_vent)
        self.hole_form.setRowVisible(self.measure_hint, hole.kind == RECT)
        set_quietly(self.hole_rounding, hole.rounding)
        set_quietly(self.hole_strengthen, hole.strengthen)
        is_notch = hole.kind == NOTCH
        self.hole_form.setRowVisible(self.hole_rounding, is_rect and not is_notch)
        self.hole_form.setRowVisible(self.hole_strengthen, not flat and not is_notch)
        self.hole_form.setRowVisible(self.hole_v, not is_notch)      # always at the top
        self.hole_form.setRowVisible(self.notch_hint, is_notch)
        self.notch_hint.setText(NOTCH_HINTS[is_divider_surface(hole.surface)])
        self.hole_form.labelForField(self.hole_height).setText("Depth" if is_notch else "Height")
        self.hole_height.setToolTip("Front to back" if hole.surface in (BOTTOM, LID) else "Up and down")
        if self._common_kind != hole.kind:
            self._common_kind = hole.kind
            self.common_sizes.clear()
            for text, value in {RECT: COMMON_RECTS, NOTCH: COMMON_NOTCHES}.get(hole.kind,
                                                                              COMMON_HOLES):
                self.common_sizes.addItem(text, value)
        if hole.surface == SIDE:
            self.u_label.setText("Around")
            self.hole_u.setSuffix("°")
        else:
            along_y = hole.surface.startswith(DIVIDER_PREFIX + "x")   # runs from front to back
            self.u_label.setText("Front / back" if along_y else "Left / right")
            self.hole_u.setSuffix(" mm")
        self.v_label.setText("Front / back" if hole.surface in (BOTTOM, LID) else "Up / down")
        limits = hole_limits(p, hole, MIN_EDGE)
        if limits is None:
            u_lo, u_hi, v_lo, v_hi = -1.0, 1.0, -1.0, 1.0
        else:
            u_lo, u_hi, v_lo, v_hi = limits
        if hole.surface == SIDE:
            u_lo, u_hi = -180.0, 180.0
        # Never let the spin box silently change a value that is already out of range.
        self.hole_u.blockSignals(True)
        self.hole_u.setRange(min(u_lo, hole.u), max(u_hi, hole.u))
        self.hole_u.setWrapping(hole.surface == SIDE)
        self.hole_u.blockSignals(False)
        self.hole_v.blockSignals(True)
        self.hole_v.setRange(min(v_lo, hole.v), max(v_hi, hole.v))
        self.hole_v.blockSignals(False)
        set_quietly(self.hole_u, hole.u)
        set_quietly(self.hole_v, hole.v)
        self._show_problems(self.hole_problem, [i for i in self.issues if i.hole_id == hole.id])

    def refresh_mounts(self):
        p = self.project
        self.mount_list.blockSignals(True)
        self.mount_list.clear()
        current = -1
        for i, m in enumerate(p.mounts):
            count = len(mounts.post_positions(m))
            what = f"{count} supports" if mounts.has_guides(m) else f"{m.screw} × {count}"
            if mounts.with_lid(m):
                what += " · on top of the lid" if mounts.on_top(m) else " · under the lid"
            item = QListWidgetItem(self._list_icon("posts", mount_id=m.id),
                                   f"Posts {i + 1} · {mounts.BOARDS[m.board].short} · {what}")
            item.setToolTip(mounts.label(m))
            self.mount_list.addItem(item)
            if m.id == self.selected_mount_id:
                current = i
        self.mount_list.setCurrentRow(current)
        self.mount_list.blockSignals(False)
        fit_list(self.mount_list, 4)
        m = p.mount(self.selected_mount_id) if self.selected_mount_id else None
        self.mount_box.setEnabled(m is not None)
        self.mount_card.setVisible(m is not None)
        self.mount_list.setVisible(bool(p.mounts))
        self.mount_empty.setVisible(not p.mounts)
        if m is None:
            self.mount_info.setText("" if p.mounts else "No posts yet.")
            self.mount_problem.setText("")
            for widget in (self.board_w, self.board_d, self.spacing_x, self.spacing_y):
                self.mount_form.setRowVisible(widget, False)
            return
        set_quietly(self.mount_surface, m.surface)
        lid, on_top, fan = mounts.on_lid(m), mounts.on_top(m), mounts.is_fan(m)
        ground = "lid" if on_top else "floor"
        set_quietly(self.screw_combo, m.screw)
        set_quietly(self.mount_inserts, m.inserts)
        self.mount_inserts.setEnabled(m.screw in INSERTS or m.inserts)
        guided = mounts.has_guides(m)
        self.mount_form.setRowVisible(self.screw_combo, not guided)
        self.mount_form.setRowVisible(self.mount_inserts, not guided)
        self.mount_form.labelForField(self.post_length).setText(
            "Support height" if guided else "Post length")
        self.post_length.setToolTip(f"How high the supports hold the board above the {ground}"
                                    if guided else "How far the posts reach down from the lid"
                                    if lid else f"How high the posts stand above the {ground}")
        is_custom = mounts.is_custom(m)
        labels, tips = CUSTOM_HOLE_LABELS.get(m.board, CUSTOM_HOLE_LABELS["custom"])
        for widget, text, tip in zip((self.spacing_x, self.spacing_y), labels, tips):
            self.mount_form.labelForField(widget).setText(text)
            widget.setToolTip(tip)
        has_board = mounts.board_size(m) is not None
        self.mount_form.setRowVisible(self.parts_height, has_board)
        self.mount_form.setRowVisible(self.underside, has_board and not fan)
        self.mount_form.labelForField(self.parts_height).setText(
            "Fan thickness" if fan else "Parts on top")
        self.parts_height.setToolTip(
            "How thick your fan is, from front to back. The screws go through its whole frame." if fan
            else "Height of the tallest part on top of the board (sockets, pin headers). Another "
                 "board can sit above it if there is this much room plus 1 mm.")
        self.mount_form.labelForField(self.board_w).setText("Fan width" if fan else "Board width")
        for widget, value in ((self.post_length, m.length), (self.underside, mounts.underside(m)),
                              (self.parts_height, mounts.thickness(m) if fan else mounts.parts_height(m)),
                              (self.board_w, m.board_width),
                              (self.board_d, m.board_depth), (self.spacing_x, m.spacing_x),
                              (self.spacing_y, m.spacing_y)):
            set_quietly(widget, value)
        for widget in (self.board_w, self.board_d, self.spacing_x, self.spacing_y):
            self.mount_form.setRowVisible(
                widget, is_custom and not (fan and widget in (self.board_d, self.spacing_y)))
        area = lid_top_area(p) if on_top else (p.inner_width / 2, p.inner_depth / 2)
        for widget, value, half in ((self.mount_u, m.u, area[0]), (self.mount_v, m.v, area[1])):
            widget.blockSignals(True)
            widget.setRange(-half, half)
            widget.setRange(min(widget.minimum(), value), max(widget.maximum(), value))
            widget.blockSignals(False)
            set_quietly(widget, value)
        if guided:
            info = (f"This board has no screw holes. It rests on {len(mounts.post_positions(m))} "
                    "supports, and a guide at each corner stops it sliding"
                    f"{'' if on_top else '; the lid keeps it in'}. "
                    "The green outline shows where it goes (it isn't printed).")
        else:
            info = f"Use {m.screw} screws up to {mounts.max_screw_length(m):g} mm long."
        what = "fan" if fan else "camera" if mounts.BOARDS[m.board].kind == mounts.KIND_CAMERA else "board"
        if mounts.board_size(m) and not guided and lid:
            info += (f" The {what} hangs under the lid, screwed to the ends of the posts; the "
                     "green outline shows where it goes (it isn't printed). The posts are printed "
                     "with the lid.")
        elif mounts.board_size(m) and not guided:
            info += (f" The {what} rests on top of the posts; the green outline shows where it "
                     "goes (it isn't printed).")
        if on_top:
            info += " The posts are printed with the lid."
        if mounts.BOARDS[m.board].note:
            info += "\n\n" + mounts.BOARDS[m.board].note
        if fan:
            info += (f" The {'lid' if lid or on_top else 'floor'} gets a round opening of "
                     f"{mounts.fan_opening(m):g} mm for it to blow through.")
        if mounts.board_size(m) and not mounts.BOARDS[m.board].fan:
            info += (f" Another board can {'hang below' if lid else 'sit above'} this one if "
                     f"there is {mounts.room_above(m):g} mm of room.")
        if m.screw != mounts.BOARDS[m.board].screw and not (m.board == "single" or is_custom
                                                             or guided):
            info += f" This board is usually fixed with {mounts.BOARDS[m.board].screw} screws."
        self.mount_info.setText(info)
        self._show_problems(self.mount_problem, [i for i in self.issues if i.mount_id == m.id])

    def _list_icon(self, name: str, hole_id: str | None = None, mount_id: str | None = None,
                   label_id: str | None = None) -> QIcon:
        """The item's own icon, or a red / amber sign if a check found a problem with it."""
        levels = {i.level for i in self.issues if i.level != validation.INFO and (
            (hole_id and i.hole_id == hole_id) or (mount_id and i.mount_id == mount_id)
            or (label_id and i.label_id == label_id))}
        if validation.ERROR in levels:
            return theme.icon("error", theme.DANGER)
        if validation.WARNING in levels:
            return theme.icon("warning", theme.WARNING)
        return theme.icon(name, theme.MUTED)

    def _show_problems(self, label: QLabel, issues: list) -> None:
        issues = [i for i in issues if i.level != validation.INFO]
        label.setText("\n".join(i.message for i in issues))
        label.setVisible(bool(issues))
        theme.set_level(label, "error" if any(i.level == validation.ERROR for i in issues)
                        else "warning")

    def _problem_mounts(self) -> set:
        return {i.mount_id for i in self.issues if i.mount_id and i.level != validation.INFO}

    def _problem_holes(self) -> set:
        return {i.hole_id for i in self.issues if i.hole_id and i.level != validation.INFO}

    def _problem_labels(self) -> set:
        return {i.label_id for i in self.issues if i.label_id and i.level != validation.INFO}

    # ------------------------------------------------------------------
    # Rebuilding geometry and checks
    # ------------------------------------------------------------------
    def rebuild(self):
        p = self.project
        try:
            size_issues = validation.check_size(p)
            if validation.has_errors(size_issues):
                self.parts, self.issues = None, size_issues
            else:
                self.parts = geometry.build_parts(p)
                self.issues = validation.check(p, self.parts, self.printer())
        except Exception as exc:   # never crash the editor because of geometry trouble
            self.parts = None
            self.issues = [validation.Issue(validation.ERROR, "Something went wrong building the shape.",
                                            f"Try different measurements. ({exc})")]
        self.viewer.set_parts(p, self.parts)
        self.viewer.set_hole_markers(p, self.selected_id, self._problem_holes())
        self.viewer.set_mount_markers(p, self.selected_mount_id, self._problem_mounts())
        self.viewer.set_label_markers(p, self.selected_label_id, self._problem_labels())
        self._refresh_issues()
        self.refresh_holes()
        self.refresh_mounts()
        self.refresh_labels()

    def _refresh_issues(self):
        icons = {validation.ERROR: ("error", theme.DANGER),
                 validation.WARNING: ("warning", theme.WARNING),
                 validation.INFO: ("info", theme.ACCENT_TEXT)}
        self.issue_list.blockSignals(True)
        self.issue_list.clear()
        for issue in self.issues:
            text = issue.message + (f"\n{issue.hint}" if issue.hint else "")
            name, color = icons[issue.level]
            item = QListWidgetItem(theme.icon(name, color), text)
            item.setData(Qt.ItemDataRole.UserRole, (issue.message, issue.hint))
            self.issue_list.addItem(item)
        if not any(i.level != validation.INFO for i in self.issues):
            item = QListWidgetItem(theme.icon("check", theme.SUCCESS), "No problems found.")
            self.issue_list.insertItem(0, item)
        self.issue_list.blockSignals(False)
        self.fix_button.setVisible(False)

        errors = sum(i.level == validation.ERROR for i in self.issues)
        warnings = sum(i.level == validation.WARNING for i in self.issues)
        if errors:
            level, name = "error", "error"
            title = f"{errors} problem{'s' * (errors > 1)} to fix"
            chip = title + " before export"
        elif warnings:
            level, name = "warning", "warning"
            title = f"Ready to print, with {warnings} warning{'s' * (warnings > 1)}"
            chip = f"Ready · {warnings} warning{'s' * (warnings > 1)}"
        else:
            level, name, title, chip = "ok", "check", "Ready to print", "Ready to print"
        color = theme.LEVEL_COLORS[level]
        self.status_badge.setText(chip)
        self.status_badge.setIcon(theme.icon(name, color))
        theme.set_level(self.status_badge, level)
        self.check_title.setText(title)
        self.check_icon.setPixmap(theme.pixmap(name, color, 26))
        theme.set_level(self.check_title, level)
        self.rail_buttons[TAB_CHECK].setIcon(theme.icon(name, color, checked=color))
        self.export_action.setEnabled(not errors)
        self.export_button.setEnabled(not errors)
        self.export_hint.setText("Fix the problems marked in red above to export." if errors else
                                 "Parts are placed flat side down, ready to print.")
        self.tabs.setTabText(TAB_CHECK, CHECK_TAB_TITLE + (" ✖" if errors else " ⚠" if warnings else ""))
        self._refresh_parts_summary()

    def _refresh_parts_summary(self):
        if self.parts is None:
            self.parts_summary.setText("Nothing to print yet: fix the problems below.")
            self._refresh_fit_test()
            return
        rows, weights = [], []
        names = {"body": "Box" if self.project.shape == BOX else "Container", "lid": "Lid"}
        material = self.material_combo.currentData()
        for part, solid in self.parts.printable().items():
            lo = solid.bounding_box()
            size = " × ".join(f"{lo[i + 3] - lo[i]:.1f}" for i in range(3))
            rows.append((names[part], f"{size} mm"))
            weights.append(printers.grams(solid.volume(), material))
        parts = "" if len(weights) < 2 else " (" + " + ".join(f"{g:.0f}" for g in weights) + ")"
        rows.append(("Plastic", f"about {sum(weights):.0f} g of {material}{parts}"))
        price = self.price_spin.value()
        if price > 0:
            rows.append(("Cost", "about " + money(sum(weights) / 1000 * price)))
        holes = len(self.project.holes)
        line = f"{holes} hole{'s' * (holes != 1)}"
        posts = sum(len(mounts.post_positions(m)) for m in self.project.mounts
                    if not mounts.has_guides(m))
        if posts:
            line += f", {posts} screw post{'s' * (posts != 1)}"
        held = sum(mounts.has_guides(m) for m in self.project.mounts)
        if held:
            line += f", {held} board{'s' * (held != 1)} on supports"
        texts = sum(bool(t.text.strip()) for t in self.project.labels)
        if texts:
            line += f", {texts} text{'s' * (texts != 1)}"
        rows.append(("Features", line))
        self.parts_summary.setText(summary_table(rows))
        self._refresh_fit_test()

    # ------------------------------------------------------------------
    # Hole actions
    # ------------------------------------------------------------------
    def select_hole(self, hole_id: str | None):
        self.selected_id = hole_id
        if hole_id is not None and self.selected_mount_id is not None:
            self.select_mount(None)
        self.refresh_holes()
        self.viewer.set_hole_markers(self.project, self.selected_id, self._problem_holes())

    def select_mount(self, mount_id: str | None):
        self.selected_mount_id = mount_id
        if mount_id is not None and self.selected_id is not None:
            self.select_hole(None)
        self.refresh_mounts()
        self.viewer.set_mount_markers(self.project, self.selected_mount_id, self._problem_mounts())

    def add_hole(self, surface: str | None = None, u: float = 0.0, v: float = 0.0,
                 kind: str = ROUND):
        p = self.project
        if surface is None:
            current = p.hole(self.selected_id) if self.selected_id else None
            surface = current.surface if current else (FRONT if p.shape == BOX else SIDE)
        if is_divider_surface(surface):
            kind = NOTCH                                       # only notches go in a divider
        if kind == NOTCH and surface not in WALL_SURFACES and not is_divider_surface(surface):
            surface = FRONT if p.shape == BOX else SIDE        # notches go in a wall
        if kind == NOTCH:
            size = picking.fitting_notch(p, surface)
            hole = Hole(surface=surface, kind=NOTCH, u=u, v=v)
            if size:
                hole.width, hole.height = size
                hole.v = notch_v(p, hole)
        elif kind in (RECT, VENT):
            size = (picking.fitting_rect if kind == RECT else picking.fitting_vent)(p, surface)
            hole = Hole(surface=surface, kind=kind, u=u, v=v, rounding=NEW_HOLE_ROUNDING,
                        strengthen=kind == RECT)
            if size:
                hole.width, hole.height = size
        else:
            size = picking.fitting_diameter(p, surface)
            hole = Hole(surface=surface, diameter=size or 0.0, u=u, v=v)
        if size is None:
            what = "a cable notch" if kind == NOTCH else "a hole"
            where = surface_label(p, surface)
            self.statusBar().showMessage(f"There's no room for {what} in "
                                         f"{where[0].lower() + where[1:]}.", 5000)
            return
        # Start somewhere valid: keep the clicked spot if it is safe, else the nearest safe one.
        pos = clamp_hole(p, hole) or clamp_hole(p, hole, MIN_EDGE)
        if pos:
            hole.u, hole.v = pos
        self.edit("Add hole", lambda proj: proj.holes.append(copy.deepcopy(hole)))
        self.tabs.setCurrentIndex(TAB_HOLES)
        self.select_hole(hole.id)

    def remove_selected_hole(self):
        hole_id = self.selected_id
        if hole_id is None or not self.project.hole(hole_id):
            return
        self.selected_id = None
        self.edit("Remove hole", lambda p: p.holes.remove(p.hole(hole_id)))

    def _center_hole(self):
        hole_id = self.selected_id
        if hole_id is None:
            return

        def change(p):
            h = p.hole(hole_id)
            if h.surface != SIDE:
                h.u = 0.0
            h.v = 0.0
            pos = clamp_hole(p, h)
            if pos:
                h.u, h.v = pos
        self.edit("Centre hole", change)

    def _on_surface_changed(self, _index):
        hole_id = self.selected_id
        surface = self.surface_combo.currentData()
        if hole_id is None or surface is None:
            return

        def change(p):
            h = p.hole(hole_id)
            if h.surface == surface:
                return
            h.surface, h.u, h.v = surface, 0.0, 0.0
            if h.kind == NOTCH:
                h.v = notch_v(p, h)
            pos = clamp_hole(p, h) or clamp_hole(p, h, MIN_EDGE)
            if pos is None and h.kind == NOTCH:
                size = picking.fitting_notch(p, surface)     # a divider may be lower than a wall
                if size:
                    h.width, h.height = size
                    h.v = notch_v(p, h)
                    pos = clamp_hole(p, h) or clamp_hole(p, h, MIN_EDGE)
            if pos:
                h.u, h.v = pos
        self.edit("Move hole to another surface", change)

    def _on_common_size(self, index):
        value = self.common_sizes.itemData(index)
        self.common_sizes.setCurrentIndex(0)
        hole_id = self.selected_id
        if value is None or hole_id is None:
            return
        if isinstance(value, tuple):
            def change(p):
                h = p.hole(hole_id)
                h.width, h.height, h.rounding = value
            self.edit("Change hole size", change)
        else:
            self._edit_hole("Change hole size", "diameter", value)

    def _on_kind_changed(self, _index):
        hole_id, kind = self.selected_id, self.kind_combo.currentData()
        if hole_id is None:
            return

        def change(p):
            h = p.hole(hole_id)
            if h.kind == kind:
                return
            if h.kind == ROUND and h.rounding == 0:
                h.rounding = NEW_HOLE_ROUNDING
            if is_divider_surface(h.surface):
                h.surface, h.u = (FRONT if p.shape == BOX else SIDE), 0.0   # a divider takes notches only
            h.kind = kind
            if kind == NOTCH:
                if h.surface not in WALL_SURFACES:
                    h.surface, h.u = (FRONT if p.shape == BOX else SIDE), 0.0
                h.strengthen = False
                size = picking.fitting_notch(p, h.surface)
                if size:
                    h.width, h.height = size
                h.v = notch_v(p, h)
            if kind == VENT:
                size = picking.fitting_vent(p, h.surface)
                if size:
                    h.width, h.height = size
            # Keep it on the surface after the size changes.
            pos = clamp_hole(p, h) or clamp_hole(p, h, MIN_EDGE)
            if pos:
                h.u, h.v = pos
        self.edit("Change hole shape", change)

    def _on_hole_row_changed(self, row):
        holes = self.project.holes
        self.select_hole(holes[row].id if 0 <= row < len(holes) else None)

    # ---- text --------------------------------------------------------------
    def refresh_labels(self):
        p = self.project
        self.label_list.blockSignals(True)
        self.label_list.clear()
        current = -1
        for i, label in enumerate(p.labels):
            where = SURFACE_LABELS.get(label.surface, label.surface)
            text = label.text.strip() or "(empty)"
            style = {RAISED: "raised", ENGRAVED: "engraved"}.get(label.style, "cut through")
            item = QListWidgetItem(self._list_icon("text", label_id=label.id), f"{text} · {where} · {style}")
            self.label_list.addItem(item)
            if label.id == self.selected_label_id:
                current = i
        self.label_list.setCurrentRow(current)
        self.label_list.blockSignals(False)
        fit_list(self.label_list, 5)
        self.label_list.setVisible(bool(p.labels))
        label = p.label(self.selected_label_id) if self.selected_label_id else None
        self.label_card.setVisible(label is not None)
        self.label_surface.blockSignals(True)
        self.label_surface.clear()
        for surface in p.surfaces():
            self.label_surface.addItem(SURFACE_LABELS[surface], surface)
        if label is not None and label.surface not in p.surfaces():
            self.label_surface.addItem(SURFACE_LABELS.get(label.surface, label.surface) + " (gone)",
                                       label.surface)
        self.label_surface.blockSignals(False)
        if label is None:
            self.label_problem.setText("")
            self.label_problem.setVisible(False)
            return
        if self.label_text.text() != label.text:
            set_quietly(self.label_text, label.text)
        set_quietly(self.label_surface, label.surface)
        set_quietly(self.label_style, label.style)
        set_quietly(self.label_size, label.size)
        set_quietly(self.label_depth, label.depth)
        self.label_depth_name.setText("Stands out" if label.style == RAISED else "Cut in")
        self.label_form.setRowVisible(self.label_depth, label.style != CUT_THROUGH)
        self.label_style_hint.setVisible(label.style == CUT_THROUGH)
        set_quietly(self.label_u, label.u)
        set_quietly(self.label_v, label.v)
        side, flat = label.surface == SIDE, label.surface in (BOTTOM, LID)
        self.label_u_name.setText("Around" if side else "Left / right")
        self.label_v_name.setText("Front / back" if flat else "Up / down")
        self.label_u.setSuffix("°" if side else " mm")
        self._show_problems(self.label_problem, [i for i in self.issues if i.label_id == label.id])

    def select_label(self, label_id: str | None):
        self.selected_label_id = label_id
        self.refresh_labels()
        self.viewer.set_label_markers(self.project, label_id, self._problem_labels())

    def _on_label_row_changed(self, row):
        labels = self.project.labels
        self.select_label(labels[row].id if 0 <= row < len(labels) else None)

    def _edit_label(self, name, attr, value):
        label_id = self.selected_label_id
        if label_id is None or self.project.label(label_id) is None:
            return
        self.edit(name, lambda p: setattr(p.label(label_id), attr, value), merge=f"{label_id}:{attr}")

    def add_label(self, surface: str | None = None):
        p = self.project
        if surface is None:
            current = p.label(self.selected_label_id) if self.selected_label_id else None
            if current is not None and current.surface in p.surfaces():
                surface = current.surface
            elif p.lid.enabled and LID in p.surfaces():
                surface = LID
            else:
                surface = FRONT if p.shape == BOX else SIDE
        label = Label(text="Text", surface=surface,
                      style=ENGRAVED if surface in (LID, BOTTOM) else RAISED)
        # Smaller letters when the surface is small.
        while clamp_label(p, label) is None and label.size > 3.0:
            label.size = max(3.0, label.size - 1.0)
        pos = clamp_label(p, label)
        if pos is None:
            self.statusBar().showMessage(f"There's no room for text on the "
                                         f"{SURFACE_LABELS[surface].lower()}.", 5000)
            return
        label.u, label.v = pos
        self.edit("Add text", lambda proj: proj.labels.append(copy.deepcopy(label)))
        self.tabs.setCurrentIndex(TAB_TEXT)
        self.select_label(label.id)
        self.label_text.setFocus()
        self.label_text.selectAll()

    def _delete_selected(self):
        """The Delete key: removes the selected text on the Text step, else the selected hole."""
        if self.tabs.currentIndex() == TAB_TEXT and self.selected_label_id:
            self.remove_selected_label()
        else:
            self.remove_selected_hole()

    def remove_selected_label(self):
        label_id = self.selected_label_id
        if label_id is None or not self.project.label(label_id):
            return
        self.selected_label_id = None
        self.edit("Remove text", lambda p: p.labels.remove(p.label(label_id)))

    def _center_label(self):
        label_id = self.selected_label_id
        if label_id is None:
            return

        def change(p):
            t = p.label(label_id)
            if t.surface != SIDE:
                t.u = 0.0
            t.v = 0.0
            pos = clamp_label(p, t)
            if pos:
                t.u, t.v = pos
        self.edit("Centre text", change)

    def _on_label_surface_changed(self, _index):
        label_id = self.selected_label_id
        surface = self.label_surface.currentData()
        if label_id is None or surface is None:
            return

        def change(p):
            t = p.label(label_id)
            if t.surface == surface:
                return
            t.surface, t.u, t.v = surface, 0.0, 0.0
            if surface in (LID, BOTTOM) and t.style == RAISED:
                t.style = ENGRAVED          # raised text there would need supports
            pos = clamp_label(p, t)
            if pos:
                t.u, t.v = pos
        self.edit("Move text to another surface", change)

    # ---- screw posts -----------------------------------------------------
    @staticmethod
    def _mount_surface_combo() -> QComboBox:
        combo = QComboBox()
        combo.addItem("On the floor", BOTTOM)
        combo.addItem("Under the lid (inside)", LID)
        combo.addItem("On top of the lid (outside)", LID_TOP)
        return combo

    def _fill_board_combo(self):
        """List the boards of the chosen kind."""
        self.board_combo.clear()
        for key in mounts.boards_of(self.board_kind.currentData()):
            self.board_combo.addItem(mounts.BOARDS[key].name, key)
        # The open list is as wide as its longest name needs.
        self.board_combo.view().setMinimumWidth(self.board_combo.view().sizeHintForColumn(0) + 24)

    def choose_board(self, board: str):
        """Show a board in the "Add posts" lists, ready to add."""
        self.board_kind.setCurrentIndex(self.board_kind.findData(mounts.BOARDS[board].kind))
        self.board_combo.setCurrentIndex(self.board_combo.findData(board))

    def _set_parts_height(self, value: float):
        """The "Parts on top" field; for a fan it's the fan's whole thickness."""
        m = self.project.mount(self.selected_mount_id) if self.selected_mount_id else None
        if m is None:
            return
        if mounts.is_fan(m):
            self._edit_mount("Change fan thickness", "parts_height",
                             max(0.0, round(value - mounts.BOARD_THICKNESS, 3)))
        else:
            self._edit_mount("Change parts height", "parts_height", value)

    def add_mount(self, board: str, surface: str = BOTTOM):
        p = self.project
        lid_off = surface in (LID, LID_TOP) and not p.lid.enabled
        if lid_off:                                     # posts on the lid need a lid
            trial = copy.deepcopy(p)
            trial.lid.enabled = True
            m = mounts.new_mount(trial, board, surface)
        else:
            m = mounts.new_mount(p, board, surface)
        if mounts.clamp_mount(p if not lid_off else trial, m, m.u, m.v) is None:
            self.statusBar().showMessage(f"The {mounts.label(m)} doesn't fit in this box. "
                                         "It's added anyway so you can see why.", 6000)
        elif lid_off:
            self.statusBar().showMessage("These posts go on the lid, so the lid is turned on.", 6000)

        def add(proj):
            if lid_off:
                proj.lid.enabled = True
            proj.mounts.append(copy.deepcopy(m))
        self.edit({LID: "Add posts under the lid", LID_TOP: "Add posts on top of the lid"}
                  .get(surface, "Add posts"), add)
        self.tabs.setCurrentIndex(TAB_POSTS)
        self.select_mount(m.id)

    def _move_mount_to(self, surface: str):
        """Move the selected set to the floor, or to the underside or the top of the lid."""
        mount_id = self.selected_mount_id
        if mount_id is None or surface is None:
            return

        def change(p):
            m = p.mount(mount_id)
            if m.surface == surface:
                return
            m.surface = surface
            pos = mounts.clamp_mount(p, m, m.u, m.v)
            if pos:
                m.u, m.v = pos
        self.edit({LID: "Move posts under the lid", LID_TOP: "Move posts on top of the lid"}
                  .get(surface, "Move posts to the floor"), change)

    def remove_selected_mount(self):
        mount_id = self.selected_mount_id
        if mount_id is None or not self.project.mount(mount_id):
            return
        self.selected_mount_id = None
        self.edit("Remove posts", lambda p: p.mounts.remove(p.mount(mount_id)))

    def _edit_mount(self, label, attr, value):
        mount_id = self.selected_mount_id
        if mount_id is None:
            return
        self.edit(label, lambda p: setattr(p.mount(mount_id), attr, value),
                  merge=f"{mount_id}:{attr}")

    def _turn_mount(self):
        mount_id = self.selected_mount_id
        if mount_id is None:
            return

        def change(p):
            m = p.mount(mount_id)
            m.rotation = (m.rotation + 90) % 360
            pos = mounts.clamp_mount(p, m, m.u, m.v)
            if pos:
                m.u, m.v = pos
        self.edit("Turn posts", change)

    def _center_mount(self):
        mount_id = self.selected_mount_id
        if mount_id is None:
            return

        def change(p):
            m = p.mount(mount_id)
            pos = mounts.clamp_mount(p, m, 0.0, 0.0)
            m.u, m.v = pos if pos else (0.0, 0.0)
        self.edit("Centre posts", change)

    def _on_mount_row_changed(self, row):
        items = self.project.mounts
        self.select_mount(items[row].id if 0 <= row < len(items) else None)

    # ---- dragging holes in the 3D view (called by the Viewer) ----------
    def _hole_under(self, origin, direction, mesh_distance):
        return picking.hole_under_ray(self.project, origin, direction, mesh_distance,
                                      self.viewer.lid_offset, self.viewer.show_lid)

    def _label_under(self, origin, direction, mesh_distance):
        return picking.label_under_ray(self.project, origin, direction, mesh_distance,
                                       self.viewer.lid_offset, self.viewer.show_lid)

    def hole_at(self, origin, direction, mesh_distance) -> bool:
        return (self._hole_under(origin, direction, mesh_distance) is not None
                or self._label_under(origin, direction, mesh_distance) is not None
                or picking.mount_under_ray(self.project, origin, direction, mesh_distance,
                                       self.viewer.lid_offset, self.viewer.show_lid) is not None)

    def drag_begin(self, origin, direction, mesh_distance) -> bool:
        hole = self._hole_under(origin, direction, mesh_distance)
        if hole is None:
            if self._label_drag_begin(origin, direction, mesh_distance):
                return True
            return self._mount_drag_begin(origin, direction, mesh_distance)
        self.tabs.setCurrentIndex(TAB_HOLES)
        self.select_hole(hole.id)
        hit = picking.surface_hit(self.project, hole.surface, origin, direction,
                                  self.viewer.lid_offset)
        if hit is None:
            return True
        # Remember where on the hole it was grabbed, so it doesn't jump. Each drag
        # gets its own undo merge key, so one drag = one undo step.
        self._drag_count += 1
        self._drag = {"id": hole.id, "du": hole.u - hit[1], "dv": hole.v - hit[2],
                      "key": f"drag:{self._drag_count}", "type": "hole"}
        return True

    def _label_drag_begin(self, origin, direction, mesh_distance) -> bool:
        label = self._label_under(origin, direction, mesh_distance)
        if label is None:
            return False
        self.tabs.setCurrentIndex(TAB_TEXT)
        self.select_label(label.id)
        hit = picking.surface_hit(self.project, label.surface, origin, direction,
                                  self.viewer.lid_offset)
        if hit is None:
            return True
        self._drag_count += 1
        self._drag = {"id": label.id, "du": label.u - hit[1], "dv": label.v - hit[2],
                      "key": f"drag:{self._drag_count}", "type": "label"}
        return True

    def _label_drag_move(self, origin, direction):
        drag = self._drag
        label = self.project.label(drag["id"])
        if label is None:
            return
        hit = picking.surface_hit(self.project, label.surface, origin, direction,
                                  self.viewer.lid_offset)
        if hit is None:
            return
        moved = copy.deepcopy(label)
        moved.u, moved.v = hit[1] + drag["du"], hit[2] + drag["dv"]
        notes = []
        if label.surface != SIDE and abs(moved.u) <= picking.SNAP_MM:
            moved.u = 0.0
            notes.append("centred")
        pos = clamp_label(self.project, moved)
        if pos is None:
            return
        if abs(pos[0] - moved.u) > 0.05 or abs(pos[1] - moved.v) > 0.05:
            notes = ["kept on the surface"]
        label_id = label.id
        self.edit("Move text", lambda p: _set_position(p.label(label_id), pos), merge=drag["key"])
        name = validation.label_name(self.project, self.project.label(label_id))
        self.statusBar().showMessage(f"{name}: {', '.join(notes)}" if notes else name, 1500)

    def _mount_drag_begin(self, origin, direction, mesh_distance) -> bool:
        m = picking.mount_under_ray(self.project, origin, direction, mesh_distance,
                                       self.viewer.lid_offset, self.viewer.show_lid)
        if m is None:
            return False
        self.tabs.setCurrentIndex(TAB_POSTS)
        self.select_mount(m.id)
        hit = picking.mount_plane_hit(self.project, m, origin, direction, self.viewer.lid_offset)
        self._drag_count += 1
        self._drag = {"id": m.id, "du": m.u - hit[1], "dv": m.v - hit[2],
                      "key": f"drag:{self._drag_count}", "type": "mount"}
        return True

    def _mount_drag_move(self, origin, direction):
        drag = self._drag
        m = self.project.mount(drag["id"])
        if m is None:
            return
        hit = picking.mount_plane_hit(self.project, m, origin, direction, self.viewer.lid_offset)
        if hit is None:
            return
        u, v = hit[1] + drag["du"], hit[2] + drag["dv"]
        notes = []
        if abs(u) <= picking.SNAP_MM:
            u = 0.0
            notes.append("centred left to right")
        if abs(v) <= picking.SNAP_MM:
            v = 0.0
            notes.append("centred front to back")
        # Keep the whole board inside the box with room around it.
        pos = mounts.clamp_mount(self.project, m, u, v)
        if pos is None:
            return
        if abs(pos[0] - u) > 0.05 or abs(pos[1] - v) > 0.05:
            notes = ["kept on the lid" if mounts.on_top(m) else "kept away from the walls"]
        mount_id = m.id
        self.edit("Move posts", lambda p: _set_position(p.mount(mount_id), pos), merge=drag["key"])
        name = validation.mount_name(self.project, self.project.mount(mount_id))
        self.statusBar().showMessage(f"{name}: {', '.join(notes)}" if notes else name, 1500)

    def drag_move(self, origin, direction):
        drag = self._drag
        if drag and drag["type"] == "mount":
            self._mount_drag_move(origin, direction)
            return
        if drag and drag["type"] == "label":
            self._label_drag_move(origin, direction)
            return
        hole = self.project.hole(drag["id"]) if drag else None
        if hole is None:
            return
        hit = picking.surface_hit(self.project, hole.surface, origin, direction,
                                  self.viewer.lid_offset)
        if hit is None:
            return
        u, v, note = picking.snap_drag(self.project, hole, hit[1] + drag["du"], hit[2] + drag["dv"])
        moved = copy.deepcopy(hole)
        moved.u, moved.v = u, v
        # Keep it on the surface with a safe margin; dragging never makes a broken hole.
        pos = clamp_hole(self.project, moved) or clamp_hole(self.project, moved, MIN_EDGE)
        if pos is None:
            return
        if abs(pos[0] - u) > 0.05 or abs(pos[1] - v) > 0.05:
            note = "kept away from the edge"
        hole_id = hole.id
        self.edit("Move hole", lambda p: _set_position(p.hole(hole_id), pos), merge=drag["key"])
        name = f"Hole {self.project.holes.index(self.project.hole(hole_id)) + 1}"
        self.statusBar().showMessage(f"{name}: {note}" if note else name, 1500)

    def drag_end(self):
        self._drag = None
        self.rebuild()

    def _on_surface_double_clicked(self, part, point, normal):
        found = picking.surface_at(self.project, point, normal, part)
        if not found:
            return
        surface, u, v = found
        if picking.find_hole(self.project, surface, u, v):
            return
        u, v = picking.snap(surface, u, v)
        self.add_hole(surface, u, v)

    # ------------------------------------------------------------------
    # Issues
    # ------------------------------------------------------------------
    def _issue_at(self, row):
        offset = 0 if any(i.level != validation.INFO for i in self.issues) else 1
        index = row - offset
        return self.issues[index] if 0 <= index < len(self.issues) else None

    def _on_issue_row_changed(self, row):
        issue = self._issue_at(row)
        fixable = bool(issue and (issue.fix or issue.fix_values))
        self.fix_button.setVisible(fixable)
        if fixable:
            self.fix_button.setText(issue.fix_label or "Fix it")
        if issue and issue.hole_id:
            self.select_hole(issue.hole_id)
        elif issue and issue.mount_id:
            self.select_mount(issue.mount_id)
        elif issue and issue.label_id:
            self.select_label(issue.label_id)

    def _apply_fix(self):
        issue = self._issue_at(self.issue_list.currentRow())
        if issue and issue.label_id and (issue.fix or issue.fix_values):
            label_id, pos, values = issue.label_id, issue.fix, dict(issue.fix_values or {})

            def change_label(p):
                t = p.label(label_id)
                if pos:
                    t.u, t.v = pos
                for attr, value in values.items():
                    setattr(t, attr, value)
            self.edit(issue.fix_label or "Fix text", change_label)
            self.statusBar().showMessage("Changed. Press Ctrl+Z to undo.", 5000)
            return
        if issue and issue.mount_id and issue.fix_values:
            changes, posts_id = dict(issue.fix_values), issue.mount_id

            def change_posts(p):
                for attr, value in changes.items():
                    setattr(p.mount(posts_id), attr, value)
            self.edit(issue.fix_label or "Fix posts", change_posts)
            self.statusBar().showMessage("Changed. Press Ctrl+Z to undo.", 5000)
            return
        if issue and issue.fix_values:
            values = dict(issue.fix_values)

            def set_values(p):
                for path, value in values.items():
                    target, *rest = path.split(".")
                    if rest:
                        setattr(getattr(p, target), rest[0], value)
                    else:
                        setattr(p, target, value)
            self.edit(issue.fix_label or "Fix", set_values)
            self.statusBar().showMessage("Changed. Press Ctrl+Z to undo.", 5000)
            return
        if issue and issue.fix and issue.mount_id:
            mount_id, pos = issue.mount_id, issue.fix
            self.edit("Fix post position", lambda p: _set_position(p.mount(mount_id), pos))
            self.statusBar().showMessage("Posts moved. Press Ctrl+Z to undo.", 5000)
            return
        if not issue or not issue.fix or not issue.hole_id:
            return
        hole_id, (u, v) = issue.hole_id, issue.fix

        def change(p):
            h = p.hole(hole_id)
            h.u, h.v = u, v
        self.edit("Fix hole position", change)
        self.statusBar().showMessage("Hole moved. Press Ctrl+Z to undo.", 5000)

    # ------------------------------------------------------------------
    # Files
    # ------------------------------------------------------------------
    def _confirm_discard(self) -> bool:
        if self.undo_stack.isClean():
            return True
        box, save, discard = self._save_question()
        box.exec()
        answer = box.clickedButton()
        box.deleteLater()
        if answer is save:
            return self.save_project()
        return answer is discard

    def _save_question(self) -> tuple[QMessageBox, QPushButton, QPushButton]:
        """The question before unsaved changes would be lost, and its Save and Don't save
        buttons. They have our own words, as desktops word the standard ones differently."""
        box = QMessageBox(QMessageBox.Icon.Question, APP_NAME, "Save your changes first?",
                          parent=self)
        save = box.addButton("Save", QMessageBox.ButtonRole.AcceptRole)
        discard = box.addButton("Don't save", QMessageBox.ButtonRole.DestructiveRole)
        cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(save)
        box.setEscapeButton(cancel)
        return box, save, discard

    def new_project(self, template: str = BOX):
        if not self._confirm_discard():
            return
        # The tray is a template too, so Box or Round container start over from it.
        self._load(templates.from_template("tray") if template == TRAY_TEMPLATE
                   else default_project(template), None)

    def _load(self, project: Project, path: Path | None):
        self.project = project
        self.path = path
        self.selected_id = None
        self.selected_mount_id = None
        self.selected_label_id = None
        self.undo_stack.clear()
        self.viewer._fitted_size = None
        self.refresh_controls()
        self.rebuild()
        self._update_title()

    def _last_dir(self) -> str:
        return self.settings.value("last_dir", str(Path.home()))

    def open_project(self):
        if not self._confirm_discard():
            return
        path, _ = QFileDialog.getOpenFileName(self, "Open project", self._last_dir(),
                                              f"3Dn00b projects (*{project_io.PROJECT_SUFFIX})")
        if path:
            self.open_path(Path(path))

    def open_path(self, path: Path):
        try:
            project = project_io.load_project(path)
        except project_io.ProjectFileError as exc:
            QMessageBox.warning(self, APP_NAME, str(exc))
            if not path.exists():
                self._forget_recent(path)
            return
        self.settings.setValue("last_dir", str(path.parent))
        self._load(project, path)
        self._add_recent(path)

    def save_project(self) -> bool:
        if self.path is None:
            return self.save_project_as()
        try:
            project_io.save_project(self.project, self.path)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Couldn't save the project:\n{exc}")
            return False
        self.undo_stack.setClean()
        self._add_recent(self.path)
        self.statusBar().showMessage(f"Saved {self.path.name}", 4000)
        self._update_title()
        return True

    def save_project_as(self) -> bool:
        suggested = Path(self._last_dir()) / (project_io.safe_file_stem(self.project.name)
                                              + project_io.PROJECT_SUFFIX)
        path, _ = QFileDialog.getSaveFileName(self, "Save project", str(suggested),
                                              f"3Dn00b projects (*{project_io.PROJECT_SUFFIX})")
        if not path:
            return False
        path = Path(path)
        if path.suffix != project_io.PROJECT_SUFFIX:
            path = path.with_name(path.name + project_io.PROJECT_SUFFIX)
        self.path = path
        self.settings.setValue("last_dir", str(path.parent))
        return self.save_project()

    # ---- recent designs ------------------------------------------------------
    def recent_files(self) -> list[Path]:
        value = self.settings.value("recent_files", [])
        if isinstance(value, str):
            value = [value]
        return [Path(v) for v in (value or []) if v]

    def _set_recent(self, paths: list[Path]) -> None:
        self.settings.setValue("recent_files", [str(p) for p in paths[:RECENT_MAX]])

    def _add_recent(self, path: Path) -> None:
        path = Path(path).absolute()
        self._set_recent([path] + [p for p in self.recent_files() if p != path])

    def _forget_recent(self, path: Path) -> None:
        path = Path(path).absolute()
        self._set_recent([p for p in self.recent_files() if p != path])

    def _fill_recent_menu(self) -> None:
        menu = self.recent_menu
        menu.clear()
        existing = [p for p in self.recent_files() if p.exists()]
        self._set_recent(existing)                      # forget files that are gone
        if not existing:
            menu.addAction("No recent designs").setEnabled(False)
            return
        home = str(Path.home())
        for path in existing:
            folder = str(path.parent)
            if folder.startswith(home):
                folder = "~" + folder[len(home):]
            act = menu.addAction(theme.icon("open", theme.MUTED), f"{path.stem}    {folder}")
            act.setToolTip(str(path))
            act.triggered.connect(lambda _=False, p=path: self.open_recent(p))
        menu.addSeparator()
        menu.addAction("Clear the list", lambda: self._set_recent([]))

    def open_recent(self, path: Path) -> None:
        if not self._confirm_discard():
            return
        if not path.exists():
            self._forget_recent(path)
            QMessageBox.warning(self, APP_NAME, f"{path.name} isn't there any more.\n\n{path.parent}")
            return
        self.open_path(path)

    # ---- automatic backups ---------------------------------------------------
    def _schedule_autosave(self, *_):
        if self.autosave is None:
            return
        if self.undo_stack.isClean():
            self._autosave_timer.stop()
            self.autosave.clear()                       # saved: no backup needed
        else:
            self._autosave_timer.start()

    def _write_autosave(self):
        if self.autosave is not None and not self.undo_stack.isClean():
            self.autosave.write(self.project, self.path)

    def close_autosave(self):
        self._autosave_timer.stop()
        if self.autosave is not None:
            self.autosave.close()

    def offer_recovery(self, backups: list[Backup]) -> bool:
        """After a crash: offer the newest backup. Older ones are kept for next time."""
        if not backups:
            return False
        backup, rest = backups[0], backups[1:]
        for other in rest:
            other.keep()
        when = QLocale().toString(QDateTime.fromSecsSinceEpoch(int(backup.saved_at)),
                                  QLocale.FormatType.ShortFormat)
        name = backup.file.name if backup.file else backup.project.name
        box = QMessageBox(self)
        box.setWindowTitle("Recover your design?")
        box.setIcon(QMessageBox.Icon.Question)
        box.setText(f"<b>3Dn00b didn't close properly last time.</b><br><br>Your unsaved changes "
                    f"to “{escape(name)}” (from {escape(when)}) can be recovered.")
        box.setInformativeText("If you throw them away, they can't be brought back.")
        recover = box.addButton("Recover", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Throw away", QMessageBox.ButtonRole.DestructiveRole)
        box.setDefaultButton(recover)
        box.exec()
        if box.clickedButton() is not recover:
            backup.discard()
            return False
        file = backup.file if backup.file and backup.file.exists() else None
        self._load(backup.project, file)
        self.undo_stack.resetClean()                    # it still has to be saved
        self._update_title()
        backup.discard()
        self._write_autosave()                          # now it's this window's backup
        self.statusBar().showMessage(f"Recovered “{name}”. Save it to keep it.", 10000)
        return True

    def _on_format_changed(self, _index=None):
        fmt = self.format_combo.currentData()
        self.settings.setValue("export_format", fmt)
        self.export_button.setText(f"Export for printing ({fmt.upper()})…")
        if hasattr(self, "fit_button"):
            self.fit_button.setText(f"Export fit test ({fmt.upper()})…")

    def export_stl(self):
        """Export the printable parts in the chosen file type (STL or 3MF)."""
        if validation.has_errors(self.issues):
            self.tabs.setCurrentIndex(TAB_CHECK)
            return
        fmt = self.format_combo.currentData()
        folder = QFileDialog.getExistingDirectory(
            self, f"Choose a folder for the {fmt.upper()} file{'s' * (fmt == 'stl')}", self._last_dir())
        if not folder:
            return
        stem = project_io.safe_file_stem(self.project.name)
        if fmt == "3mf":
            existing = [Path(folder) / f"{stem}.3mf"]
        else:
            existing = [Path(folder) / f"{stem}-{part}.stl" for part in ("body", "lid")]
        existing = [f for f in existing if f.exists()]
        if existing and QMessageBox.question(
                self, APP_NAME, "Replace these files?\n" + "\n".join(f.name for f in existing)
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            if fmt == "3mf":
                files = [project_io.export_3mf_file(self.project, folder)]
            else:
                files = project_io.export_stl_files(self.project, folder)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Couldn't export:\n{exc}")
            return
        self.settings.setValue("last_dir", folder)
        self._show_saved("Saved for printing:\n\n" + "\n".join(f.name for f in files)
                         + f"\n\nin {folder}", files, "Open these in your slicer to print them.")

    def export_fit_test(self):
        """Export the pieces of the fit test, in the chosen file type."""
        lid, openings = self.fit_test_choice()
        if self.parts is None or validation.has_errors(self.issues) or not (lid or openings):
            return
        fmt = self.format_combo.currentData()
        folder = QFileDialog.getExistingDirectory(self, "Choose a folder for the fit test",
                                                  self._last_dir())
        if not folder:
            return
        pieces = geometry.fit_test_parts(self.project, lid, openings, self.parts)
        existing = [f for f in project_io.fit_test_files(self.project, folder, fmt, pieces)
                    if f.exists()]
        if existing and QMessageBox.question(
                self, APP_NAME, "Replace these files?\n" + "\n".join(f.name for f in existing)
        ) != QMessageBox.StandardButton.Yes:
            return
        try:
            files = project_io.export_fit_test(self.project, folder, fmt, pieces=pieces)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Couldn't export:\n{exc}")
            return
        self.settings.setValue("last_dir", folder)
        self._show_saved("Saved the fit test:\n\n" + "\n".join(f.name for f in files)
                         + f"\n\nin {folder}\n\nPrint these first. When the lid fits and the "
                         "plugs go in, print the whole thing.", files)

    # ------------------------------------------------------------------
    # Slicers
    # ------------------------------------------------------------------
    def refresh_slicers(self):
        """Look for slicers again and offer them under Export."""
        self.slicers = slicers.find_slicers()
        self.slicer_combo.clear()
        for slicer in self.slicers:
            self.slicer_combo.addItem(slicer.name, slicer.key)
        saved = self.settings.value("slicer", "")
        index = self.slicer_combo.findData(saved)
        self.slicer_combo.setCurrentIndex(index if index >= 0 else 0)
        self.export_form.setRowVisible(self.slicer_combo, bool(self.slicers))
        self.slicer_hint.setText(
            "" if self.slicers else
            "No slicer found on this computer (PrusaSlicer, OrcaSlicer, Bambu Studio, Cura…). "
            "Open the exported files from your slicer's File menu.")
        self.slicer_hint.setVisible(not self.slicers)

    def current_slicer(self) -> "slicers.Slicer | None":
        key = self.slicer_combo.currentData()
        return next((s for s in self.slicers if s.key == key), None)

    def _show_saved(self, text: str, files: list, no_slicer: str = "") -> None:
        """Say what was saved, with a button that opens the files in the chosen slicer."""
        slicer = self.current_slicer()
        if slicer is None:
            QMessageBox.information(self, APP_NAME, text + (f"\n\n{no_slicer}" if no_slicer else ""))
            return
        box = QMessageBox(QMessageBox.Icon.Information, APP_NAME, text, parent=self)
        open_button = box.addButton(f"Open in {slicer.name}", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(QMessageBox.StandardButton.Close)
        box.setDefaultButton(open_button)
        box.exec()
        if box.clickedButton() is open_button:
            self.open_in_slicer(files)

    def open_in_slicer(self, files: list) -> None:
        slicer = self.current_slicer()
        if slicer is None:
            return
        if slicers.launch(slicer, files):
            self.statusBar().showMessage(f"Opening in {slicer.name}…", 5000)
        else:
            QMessageBox.warning(self, APP_NAME, f"Couldn't start {slicer.name}.\n\nOpen the files "
                                "from its File menu instead.")

    def about_text(self) -> str:
        return (f"<h3>{APP_NAME} {__version__}</h3>"
                "<p>A simple designer for 3D printing, made for beginners. Pick a box or a "
                "round container, type the sizes, add holes, vents, compartments, screw "
                "posts and a lid, and export files for your slicer. No CAD knowledge "
                "needed: the app checks your design and explains problems in plain words.</p>"
                "<p>Free software under the GNU GPL version 3.</p>"
                f"<p><br>Vibe-coded by Hakon Sporck<br><a href=\"{PROJECT_URL}\">{PROJECT_URL}</a></p>")

    def show_about(self):
        box = QMessageBox(self)
        box.setWindowTitle(f"About {APP_NAME}")
        box.setTextFormat(Qt.TextFormat.RichText)
        box.setText(self.about_text())
        box.setIconPixmap(app_icon().pixmap(64, 64))
        box.exec()

    def show_welcome(self) -> None:
        """The welcome tour; remembers that it was seen and whether to show it at startup."""
        from .welcome import WelcomeDialog
        dialog = WelcomeDialog(self, self.settings.value("welcome/show_at_startup", False, type=bool))
        dialog.exec()
        self.settings.setValue("welcome/seen", True)
        self.settings.setValue("welcome/show_at_startup", dialog.show_at_startup())

    def welcome_due(self) -> bool:
        """Show the tour at startup? The first time, and later only if the user asked to."""
        return (not self.settings.value("welcome/seen", False, type=bool)
                or self.settings.value("welcome/show_at_startup", False, type=bool))

    def _update_title(self, clean: bool | None = None):
        if clean is None:
            clean = self.undo_stack.isClean()
        name = self.path.name if self.path else self.project.name
        star = "" if clean else " •"
        self.setWindowTitle(f"{name}{star} — {APP_NAME}")
        edited = "" if clean else f"<span style='color:{theme.FAINT}'>  ·  edited</span>"
        self.title_label.setText(f"<span style='color:{theme.TEXT}'>{escape(name)}</span>{edited}")

    def _on_show_lid(self, on):
        self.viewer.show_lid = on
        self.rebuild()

    def _on_sizes(self, on):
        self.viewer.show_sizes = on
        self.settings.setValue("view/sizes", on)
        self.viewer.set_measurements(self.project, self.project.hole(self.selected_id)
                                     if self.selected_id else None)

    def _on_see_through(self, on):
        self.viewer.see_through = on
        self.rebuild()

    def closeEvent(self, event):
        if self._confirm_discard():
            self.close_autosave()
            event.accept()
        else:
            event.ignore()


class MyTemplatesDialog(QDialog):
    """Rename or remove the user's own templates."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("My templates")
        self.setMinimumWidth(420)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)
        self.list = QListWidget()
        self.list.setMinimumHeight(200)
        layout.addWidget(self.list)
        row = QHBoxLayout()
        self.rename_button = icon_button("Rename…", "template")
        self.remove_button = icon_button("Remove", "trash", "danger")
        close = QPushButton("Close")
        self.rename_button.clicked.connect(self.rename)
        self.remove_button.clicked.connect(self.remove)
        close.clicked.connect(self.accept)
        row.addWidget(self.rename_button)
        row.addWidget(self.remove_button)
        row.addStretch()
        row.addWidget(close)
        layout.addLayout(row)
        layout.addWidget(hint(f"Your templates are kept in {userdata.templates_dir()}. They are "
                              "ordinary project files, so you can copy them to another computer."))
        self.list.currentRowChanged.connect(self._update_buttons)
        self.refresh()

    def refresh(self, select: str | None = None):
        self.templates = userdata.my_templates()
        self.list.clear()
        for t in self.templates:
            self.list.addItem(QListWidgetItem(theme.icon("box" if t.shape == BOX else "cylinder",
                                                         theme.MUTED), t.name))
        names = [t.name for t in self.templates]
        self.list.setCurrentRow(names.index(select) if select in names else 0 if names else -1)
        self._update_buttons()

    def selected(self):
        row = self.list.currentRow()
        return self.templates[row] if 0 <= row < len(self.templates) else None

    def _update_buttons(self, *_):
        for button in (self.rename_button, self.remove_button):
            button.setEnabled(self.selected() is not None)

    def rename(self):
        t = self.selected()
        if t is None:
            return
        name, ok = QInputDialog.getText(self, "Rename template", "New name:", text=t.name)
        name = name.strip()
        if not ok or not name or name == t.name:
            return
        other = userdata.find_template(name)
        if other is not None and other.path != t.path and QMessageBox.question(
                self, APP_NAME, f"You already have a template called “{other.name}”. "
                                "Replace it?") != QMessageBox.StandardButton.Yes:
            return
        try:
            userdata.rename_template(t, name)
        except (OSError, project_io.ProjectFileError) as exc:
            QMessageBox.warning(self, APP_NAME, f"Couldn't rename it:\n{exc}")
        self.refresh(name)

    def remove(self):
        t = self.selected()
        if t is None or QMessageBox.question(
                self, APP_NAME, f"Remove your template “{t.name}”? Designs you started from it "
                                "keep working.") != QMessageBox.StandardButton.Yes:
            return
        try:
            userdata.remove_template(t)
        except OSError as exc:
            QMessageBox.warning(self, APP_NAME, f"Couldn't remove it:\n{exc}")
        self.refresh()


def _set_lid(p, attr: str, value) -> None:
    """Change a lid setting; a lid held by magnets is made thick enough to cover them."""
    setattr(p.lid, attr, value)
    if p.lid.style == MAGNETS:
        p.lid.thickness = max(p.lid.thickness, round(magnet_lid_thickness(p), 2))


def _set_position(hole: Hole, pos) -> None:
    hole.u, hole.v = pos


def release_window(window: MainWindow) -> None:
    """Drop the window's geometry before Python shuts down.

    Qt may keep the window alive until the very end; if Manifold solids are
    still referenced then, the geometry library prints scary (but harmless)
    "leaked instance" warnings in the terminal.
    """
    window._rebuild_timer.stop()
    window.close_autosave()
    window.parts = None
    window.viewer.release_geometry()
    window.undo_stack.clear()
    window.deleteLater()


def main_window_app(argv) -> int:
    app = QApplication.instance() or QApplication(argv)
    window = MainWindow()
    if len(argv) > 1:
        window.open_path(Path(argv[1]))
    window.show()
    from .autosave import leftover_backups
    backups = leftover_backups()
    if backups:                                       # it crashed last time
        QTimer.singleShot(400, lambda: window.offer_recovery(backups))
    elif window.welcome_due():
        QTimer.singleShot(400, window.show_welcome)   # once the window is on screen
    code = app.exec()
    release_window(window)
    del window
    gc.collect()
    return code
