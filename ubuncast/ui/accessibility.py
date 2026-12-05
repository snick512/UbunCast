"""Shared native-widget labels, readable notifications and stable list updates."""

from ..qt import Qt, QtGui, QtWidgets as W


def identify(widget, name, description=""):
    if widget.accessibleName() != name:
        widget.setAccessibleName(name)
    if description and widget.accessibleDescription() != description:
        widget.setAccessibleDescription(description)
    if isinstance(widget, W.QAbstractSpinBox):
        editor = widget.findChild(W.QLineEdit)
        if editor:
            if editor.accessibleName() != name:
                editor.setAccessibleName(name)
            if editor.accessibleDescription() != description:
                editor.setAccessibleDescription(description)
    return widget


def label_tabs(tabs, name):
    identify(tabs, name, "Use Left and Right to choose a tab; Tab moves into its controls.")
    bar = tabs.tabBar()
    identify(bar, name)
    for button in bar.findChildren(W.QToolButton):
        if button.arrowType() in {Qt.ArrowType.LeftArrow, Qt.ArrowType.RightArrow}:
            identify(button, "Previous tabs" if button.arrowType() == Qt.ArrowType.LeftArrow else "Next tabs")


def announce(widget, text, urgent=False):
    """Use Qt announcements when exposed by the binding; retain native fallbacks."""
    if not text or widget.property("lastAnnouncement") == text:
        return
    widget.setProperty("lastAnnouncement", text)
    accessible = getattr(QtGui, "QAccessible", None)
    event_type = getattr(QtGui, "QAccessibleAnnouncementEvent", None)
    if accessible and event_type:
        event = event_type(widget, text)
        event.setPoliteness(accessible.AnnouncementPoliteness.Assertive if urgent else accessible.AnnouncementPoliteness.Polite)
        accessible.updateAccessibility(event)
    elif isinstance(widget.window(), W.QMainWindow):
        # PyQt does not expose QAccessible; QStatusBar retains Qt's native bridge.
        widget.window().statusBar().showMessage(text, 8000)


class Message(W.QLabel):
    def __init__(self, name, text="", parent=None):
        super().__init__(parent)
        self.message_name = name
        self.setWordWrap(True)
        self.setTextFormat(Qt.TextFormat.PlainText)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByKeyboard | Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setText(text)

    def setText(self, text):
        if self.text() == text and self.accessibleName():
            return
        super().setText(text)
        self.setAccessibleName(f"{self.message_name}: {text}" if text else self.message_name)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus if text else Qt.FocusPolicy.NoFocus)

    def show_message(self, text, *, error=False, focus=False):
        self.setText(text)
        announce(self, text, urgent=error)
        if focus and text:
            self.setFocus(Qt.FocusReason.OtherFocusReason)

    def clear(self):
        self.setText("")
        self.setProperty("lastAnnouncement", None)


def sync_tree(tree, rows):
    """Update native items in place so polling does not destroy reader / keyboard focus."""
    selected = tree.currentItem()
    selected_key = selected.data(0, Qt.ItemDataRole.UserRole) if selected else None
    selected_index = tree.indexOfTopLevelItem(selected) if selected else -1
    scroll = tree.verticalScrollBar().value()
    wanted = {key for key, columns in rows}
    for index in range(tree.topLevelItemCount() - 1, -1, -1):
        if tree.topLevelItem(index).data(0, Qt.ItemDataRole.UserRole) not in wanted:
            tree.takeTopLevelItem(index)
    existing = {tree.topLevelItem(i).data(0, Qt.ItemDataRole.UserRole): tree.topLevelItem(i)
                for i in range(tree.topLevelItemCount())}
    for index, (key, columns) in enumerate(rows):
        item = existing.get(key)
        if item is None:
            item = W.QTreeWidgetItem(columns)
            item.setData(0, Qt.ItemDataRole.UserRole, key)
            tree.insertTopLevelItem(index, item)
            existing[key] = item
        elif tree.indexOfTopLevelItem(item) != index:
            tree.takeTopLevelItem(tree.indexOfTopLevelItem(item))
            tree.insertTopLevelItem(index, item)
        for column, text in enumerate(columns):
            if item.text(column) != text:
                item.setText(column, text)
    if selected_key in existing and selected_key in wanted:
        if tree.currentItem() is not existing[selected_key]:
            tree.setCurrentItem(existing[selected_key])
    elif selected_index >= 0 and rows:
        tree.setCurrentItem(tree.topLevelItem(min(selected_index, len(rows) - 1)))
    tree.verticalScrollBar().setValue(scroll)
    return existing
