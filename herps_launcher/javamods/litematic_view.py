"""Read-only layer and block-state guide for Litematica schematics."""
from collections import Counter

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDialog, QHBoxLayout,
    QHeaderView, QLabel, QPushButton, QScrollArea, QSlider, QSpinBox,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from .litematic import Region, Schematic


class LayerMap(QWidget):
    hovered = Signal(int, int)

    def __init__(self):
        super().__init__()
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.zoom = 1
        self.image = QImage()
        self.cell = None

    def show_layer(self, region: Region, indices, colors, highlight):
        width, _, length = region.size
        image = QImage(width, length, QImage.Format.Format_RGB32)
        background = QColor("#18222d")
        pixels = []
        for state in region.palette:
            color = colors.get(state.name, background)
            if highlight and state.name != highlight:
                color = color.darker(280)
            pixels.append(color.rgb())
        for i, index in enumerate(indices):
            image.setPixel(i % width, i // width, pixels[index])
        self.image = image
        self.update()

    def set_zoom(self, zoom):
        self.zoom = zoom
        self.setFixedSize(self.image.size() * zoom)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.drawImage(self.rect(), self.image)
        if self.zoom >= 7:
            painter.setPen(QColor("#10151d"))
            for x in range(0, self.width(), self.zoom):
                painter.drawLine(x, 0, x, self.height())
            for z in range(0, self.height(), self.zoom):
                painter.drawLine(0, z, self.width(), z)
        if self.cell is not None:
            x, z = self.cell
            painter.setPen(QColor("#ffffff"))
            painter.drawRect(x * self.zoom, z * self.zoom, self.zoom - 1, self.zoom - 1)
        painter.end()

    def mouseMoveEvent(self, event):
        point = event.position()
        cell = int(point.x() // self.zoom), int(point.y() // self.zoom)
        if self.image.valid(*cell) and cell != self.cell:
            self.cell = cell
            self.hovered.emit(*cell)
            self.update()


class SchematicDialog(QDialog):
    def __init__(self, schematic: Schematic, parent):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setWindowTitle(f"Litematica · {schematic.name[:120]}")
        self.resize(1000, 740)
        self.schematic = schematic
        self.page = parent.java_mods
        self.profile = parent.launcher.config["profile"]
        layout = QVBoxLayout(self)
        info = QLabel()
        info.setTextFormat(Qt.TextFormat.PlainText)
        info.setText(f"{schematic.name[:80]}  ·  {schematic.author[:60] or 'Unknown author'}  ·  "
                     f"Format {schematic.version}  ·  Minecraft data version {schematic.data_version}")
        info.setWordWrap(True)
        layout.addWidget(info)
        row = QHBoxLayout()
        row.addWidget(QLabel("Region"))
        self.regions = QComboBox()
        self.regions.addItems([region.name[:100] for region in schematic.regions])
        self.regions.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        row.addWidget(self.regions, 1)
        row.addWidget(QLabel("Placement origin"))
        self.origin = []
        for axis in "XYZ":
            field = QSpinBox()
            field.setRange(-30_000_000, 30_000_000)
            field.setPrefix(axis + " ")
            field.valueChanged.connect(self.update_position)
            self.origin.append(field)
            row.addWidget(field)
        layout.addLayout(row)
        self.summary = QLabel()
        layout.addWidget(self.summary)

        body = QHBoxLayout()
        self.map = LayerMap()
        self.map.hovered.connect(self.update_position)
        scroll = QScrollArea()
        scroll.setWidget(self.map)
        scroll.setAlignment(Qt.AlignmentFlag.AlignCenter)
        body.addWidget(scroll, 3)
        legend = QVBoxLayout()
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Block", "Layer", "Region"])
        self.table.verticalHeader().hide()
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        for column in (1, 2):
            self.table.horizontalHeader().setSectionResizeMode(column, QHeaderView.ResizeMode.ResizeToContents)
        self.table.setMinimumWidth(320)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.itemSelectionChanged.connect(self.draw_map)
        legend.addWidget(self.table)
        clear = QPushButton("Show all blocks")
        clear.clicked.connect(self.table.clearSelection)
        legend.addWidget(clear)
        body.addLayout(legend, 2)
        layout.addLayout(body, 1)

        row = QHBoxLayout()
        row.addWidget(QLabel("Layer"))
        self.layer = QSpinBox()
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.layer.valueChanged.connect(self.slider.setValue)
        self.slider.valueChanged.connect(self.layer.setValue)
        self.layer.valueChanged.connect(self.show_layer)
        row.addWidget(self.layer)
        row.addWidget(self.slider, 2)
        row.addWidget(QLabel("Zoom"))
        self.zoom = QSlider(Qt.Orientation.Horizontal)
        self.zoom.setRange(1, 32)
        self.zoom.valueChanged.connect(self.map.set_zoom)
        row.addWidget(self.zoom, 1)
        layout.addLayout(row)

        self.position = QLabel()
        self.position.setTextFormat(Qt.TextFormat.PlainText)
        self.position.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.position.setWordWrap(True)
        self.position.setMinimumHeight(44)
        layout.addWidget(self.position)
        actions = QHBoxLayout()
        self.stage = QPushButton(f"Stage region for {self.profile}")
        self.stage.clicked.connect(lambda: parent.guard(self.stage_placement))
        actions.addWidget(self.stage)
        self.instructions = QLabel("Requires a game build with the Herps schematic guide.")
        self.instructions.setWordWrap(True)
        actions.addWidget(self.instructions, 1)
        layout.addLayout(actions)
        self.regions.currentIndexChanged.connect(self.show_region)
        self.show_region(0)

    def stage_placement(self):
        launcher = self.page.launcher
        if launcher.config["profile"] != self.profile:
            raise ValueError(f"Switch back to profile {self.profile} to stage this guide")
        origin = tuple(field.value() for field in self.origin)
        self.page.library.stage_schematic(self.region, origin, self.layer.value() - 1)
        self.instructions.setText("Staged. Type /lite load in game. Use /lite here to move the region to your feet.")

    def show_region(self, index):
        self.region = self.schematic.regions[index]
        width, height, length = self.region.size
        self.map.cell = None
        self.names = [name for name, _ in self.region.counts.most_common()]
        self.colors = {name: QColor.fromHsv((i * 137 + 191) % 360, 132 + i % 3 * 32, 230)
                       for i, name in enumerate(self.names)}
        self.table.blockSignals(True)
        self.table.clearSelection()
        self.table.setRowCount(len(self.names))
        for row, name in enumerate(self.names):
            item = QTableWidgetItem(name.removeprefix("minecraft:"))
            item.setToolTip(name)
            item.setData(Qt.ItemDataRole.DecorationRole, self.colors[name])
            self.table.setItem(row, 0, item)
            self.table.setItem(row, 1, QTableWidgetItem())
            self.table.setItem(row, 2, QTableWidgetItem(f"{self.region.counts[name]:,}"))
        self.table.blockSignals(False)
        with QSignalBlocker(self.layer), QSignalBlocker(self.slider):
            self.layer.setRange(1, height)
            self.slider.setRange(1, height)
            self.layer.setValue(1)
            self.slider.setValue(1)
        self.show_layer()
        self.zoom.setValue(min(24, max(1, 470 // max(width, length))))
        self.map.set_zoom(self.zoom.value())

    def show_layer(self):
        self.indices = self.region.layer(self.layer.value() - 1)
        counts = Counter(self.region.palette[i].name for i in self.indices)
        self.layer_total = sum(counts[name] for name in self.names)
        for row, name in enumerate(self.names):
            self.table.item(row, 1).setText(f"{counts[name]:,}")
        self.draw_map()
        self.update_position()

    def draw_map(self):
        selected = self.table.selectionModel().selectedRows()
        highlight = self.names[selected[0].row()] if selected else None
        self.map.show_layer(self.region, self.indices, self.colors, highlight)

    def update_position(self):
        width, height, length = self.region.size
        x, y, z = (field.value() + offset for field, offset in zip(self.origin, self.region.minimum))
        y += self.layer.value() - 1
        self.summary.setText(f"{width} × {height} × {length}  ·  {self.region.counts.total():,} blocks  ·  "
                             f"Y = {y}  ·  {self.layer_total:,} on this layer  ·  +X right, +Z down")
        if self.map.cell is None:
            self.position.setText("Hover over a cell for coordinates and block state. Select a block in the table to highlight it.")
            return
        dx, dz = self.map.cell
        state = self.region.palette[self.indices[dz * width + dx]]
        self.position.setText(f"X {x + dx}   Y {y}   Z {z + dz}    ·    {str(state)[:300]}")
