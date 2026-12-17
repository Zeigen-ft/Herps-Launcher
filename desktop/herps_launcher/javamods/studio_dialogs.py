"""Explicit asset and provider choices on the GUI thread."""
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFormLayout,
                               QInputDialog, QLabel, QLineEdit, QMessageBox)

from .modrinth import parse_selection


def choose_assets(parent, inventory):
    dialog = QDialog(parent)
    dialog.setWindowTitle("Export model v1")
    form = QFormLayout(dialog)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
    form.addRow(QLabel("Choose the exact texture and optional rotation clip source."))
    model = QLineEdit()
    model.setPlaceholderText("namespace:model")
    form.addRow("Model ID", model)
    choices = {}
    for field, title in (("geometry", "Geometry"), ("textures", "Texture"), ("animations", "Animation")):
        combo = QComboBox()
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(28)
        combo.addItem("Static model" if field == "animations" else "Choose…", None)
        for value in inventory[field]:
            combo.addItem(value, value)
        form.addRow(title, combo)
        choices[field] = combo
    buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    buttons.accepted.connect(dialog.accept)
    buttons.rejected.connect(dialog.reject)
    form.addRow(buttons)
    if not dialog.exec():
        return None
    texture = choices["textures"].currentData()
    geometry = choices["geometry"].currentData()
    if not geometry or not texture or not texture.startswith("assets/"):
        raise ValueError("Select geometry and a texture under assets/<namespace>/textures/")
    namespace, marker, path = texture[7:-4].partition("/textures/")
    if not marker:
        raise ValueError("Invalid texture path")
    return dict(geometry=geometry, animation=choices["animations"].currentData(),
                texture=namespace + ":" + path, model_id=model.text().strip())


def choose_providers(parent):
    text, accepted = QInputDialog.getMultiLineText(
        parent, "Review Modrinth sources",
        'Enter exact IDs for approved missing dependencies, including transitive ones.\n'
        'Example  {"library":{"project":"ProjectID","version":"VersionID"}}\n'
        'Only use files you have permission to download. Local resolution remains available.', '{}')
    if not accepted:
        return None
    pins = parse_selection(text)
    labels = [f"{key} → {v['project']} / {v['version']}" for key, v in pins.items()]
    if QMessageBox.question(parent, "Download for analysis?",
            "Contact api.modrinth.com and cdn.modrinth.com for these missing sources? "
            "Verified archives stay cached locally. No activation.\n\n" + "\n".join(labels),
            QMessageBox.Yes | QMessageBox.Cancel, QMessageBox.Cancel) == QMessageBox.Yes:
        return pins
    return None
