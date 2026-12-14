from __future__ import annotations

from dataclasses import asdict, replace
from datetime import date

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    ComboBox, FluentIcon, IconWidget, PrimaryPushButton, PrimaryToolButton, PushButton,
    SettingCard, StrongBodyLabel, SwitchButton, ToolButton, ToolTipFilter,
)

from app.config.cfg import cfg, currentNamingSettings
from app.naming import DOMAIN_STYLE_PRESETS, NamingRule, Style, toDomain, toStyledText
from app.view.components.labels import IconBodyLabel
from app.view.components.setting_card_group import CollapsibleSettingCard
from app.view.components.setting_cards import addCardWidget

PRESET_SAMPLE = "youtube.in"


def toPresetIndex(style: Style) -> int:
    # 前缀、后缀和大小写与某个预设一致即视为该预设，分隔符不参与比较
    for index, preset in enumerate(DOMAIN_STYLE_PRESETS):
        if (preset.case, preset.prefix, preset.suffix) == (style.case, style.prefix, style.suffix):
            return index
    return len(DOMAIN_STYLE_PRESETS)


class DomainTagCard(SettingCard):

    def __init__(self, parent=None):
        super().__init__(FluentIcon.GLOBE, self.tr("域名标签"), "", parent)
        self.presetCombo = ComboBox(self)
        self.editButton = PushButton(self.tr("编辑"), self)

        self._initWidget()
        self._initLayout()
        self._bind()

    def _initWidget(self) -> None:
        for preset in DOMAIN_STYLE_PRESETS:
            self.presetCombo.addItem(toStyledText(PRESET_SAMPLE, preset))
        self.presetCombo.addItem(self.tr("自定义"))
        self.presetCombo.setMinimumWidth(150)
        self._refresh()

    def _initLayout(self) -> None:
        addCardWidget(self, self.presetCombo)
        addCardWidget(self, self.editButton)

    def _bind(self) -> None:
        self.presetCombo.activated.connect(self._onPresetActivated)
        self.editButton.clicked.connect(self._onEditClicked)
        for item in (cfg.domainStyle, cfg.hiddenEndings, cfg.droppedPrefixes):
            item.valueChanged.connect(self._refresh)

    def _refresh(self, *_args) -> None:
        settings = currentNamingSettings()
        self.presetCombo.setCurrentIndex(toPresetIndex(settings.domainStyle))
        common, regional = (
            toStyledText(toDomain(host, settings.hiddenEndings, settings.droppedPrefixes), settings.domainStyle)
            for host in ("www.youtube.com", "youtube.in")
        )
        self.setContent(self.tr("youtube.com 写作 {0}，youtube.in 写作 {1}").format(common, regional))

    def _onPresetActivated(self, index: int) -> None:
        if index >= len(DOMAIN_STYLE_PRESETS):
            self._onEditClicked()
            return
        preset = DOMAIN_STYLE_PRESETS[index]
        style = replace(currentNamingSettings().domainStyle, case=preset.case, prefix=preset.prefix, suffix=preset.suffix)
        cfg.set(cfg.domainStyle, asdict(style))

    def _onEditClicked(self) -> None:
        from app.view.dialogs.naming_edit import DomainTagDialog
        dialog = DomainTagDialog(self.window(), settings=currentNamingSettings())
        if dialog.exec():
            cfg.set(cfg.domainStyle, asdict(dialog.style()))
            cfg.set(cfg.hiddenEndings, dialog.hiddenEndings())
            cfg.set(cfg.droppedPrefixes, dialog.droppedPrefixes())
        dialog.deleteLater()
        self._refresh()


class VariableStyleCard(SettingCard):

    def __init__(self, configItem, icon, title: str, sample: str, parent=None, *, hasSeparator: bool = True):
        super().__init__(icon, title, "", parent)
        self._configItem = configItem
        self._sample = sample
        self._hasSeparator = hasSeparator
        self.editButton = PushButton(self.tr("编辑"), self)

        self._initWidget()
        self._initLayout()
        self._bind()

    def _initWidget(self) -> None:
        self._refresh()

    def _initLayout(self) -> None:
        addCardWidget(self, self.editButton)

    def _bind(self) -> None:
        self.editButton.clicked.connect(self._onEditClicked)
        self._configItem.valueChanged.connect(self._refresh)

    def _refresh(self, *_args) -> None:
        text = toStyledText(self._sample, Style.fromDict(self._configItem.value))
        self.setContent(self.tr("示例：{0}").format(text))

    def _onEditClicked(self) -> None:
        from app.view.dialogs.naming_edit import StyleDialog
        dialog = StyleDialog(
            self.window(), title=self.titleLabel.text(), style=Style.fromDict(self._configItem.value),
            sample=self._sample, hasSeparator=self._hasSeparator,
        )
        if dialog.exec():
            cfg.set(self._configItem, asdict(dialog.style()))
        dialog.deleteLater()


class NamingRuleRow(QWidget):
    editRequested = Signal(int)
    removeRequested = Signal(int)
    moveRequested = Signal(int, int)
    toggled = Signal(int, bool)

    # index 为 -1 时是默认规则：匹配所有域名，不能停用、移动或删除
    def __init__(self, index: int, rule: NamingRule, count: int, parent=None):
        super().__init__(parent)
        self._index = index
        self._count = count
        self._isDefault = index < 0

        self.iconWidget = IconWidget(FluentIcon.TAG, self)
        self.nameLabel = StrongBodyLabel(self.tr("默认规则") if self._isDefault else rule.label, self)
        self.hostsLabel = IconBodyLabel(self._toHostsText(rule), FluentIcon.GLOBE, self, size=12)
        self.templateLabel = IconBodyLabel(rule.template, FluentIcon.EDIT, self, size=12)
        self.switchButton = SwitchButton(self)
        self.upButton = ToolButton(FluentIcon.UP, self)
        self.downButton = ToolButton(FluentIcon.DOWN, self)
        self.editButton = PrimaryToolButton(FluentIcon.EDIT, self)
        self.removeButton = ToolButton(FluentIcon.DELETE, self)

        self._initWidget(rule)
        self._initLayout()
        self._bind()

    def _initWidget(self, rule: NamingRule) -> None:
        self.iconWidget.setFixedSize(16, 16)
        self.switchButton.setChecked(rule.isEnabled)
        self.switchButton.setOnText("")
        self.switchButton.setOffText("")
        for button, tip in ((self.upButton, self.tr("上移")), (self.downButton, self.tr("下移")),
                            (self.editButton, self.tr("编辑")), (self.removeButton, self.tr("删除"))):
            button.setToolTip(tip)
            button.installEventFilter(ToolTipFilter(button))
        self.upButton.setEnabled(self._index > 0)
        self.downButton.setEnabled(0 <= self._index < self._count - 1)
        for widget in (self.switchButton, self.upButton, self.downButton, self.removeButton):
            widget.setVisible(not self._isDefault)
        self._refreshOpacity(rule.isEnabled)

    def _initLayout(self) -> None:
        descLayout = QHBoxLayout()
        descLayout.setContentsMargins(0, 0, 0, 0)
        descLayout.setSpacing(8)
        descLayout.addWidget(self.hostsLabel)
        descLayout.addWidget(self.templateLabel)
        descLayout.addStretch(1)

        textLayout = QVBoxLayout()
        textLayout.setContentsMargins(0, 0, 0, 0)
        textLayout.setSpacing(2)
        textLayout.addWidget(self.nameLabel)
        textLayout.addLayout(descLayout)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(48, 12, 24, 12)
        layout.setSpacing(12)
        layout.addWidget(self.iconWidget)
        layout.addLayout(textLayout, 1)
        layout.addWidget(self.switchButton)
        layout.addWidget(self.upButton)
        layout.addWidget(self.downButton)
        layout.addWidget(self.editButton)
        layout.addWidget(self.removeButton)

    def _bind(self) -> None:
        self.editButton.clicked.connect(lambda: self.editRequested.emit(self._index))
        self.removeButton.clicked.connect(lambda: self.removeRequested.emit(self._index))
        self.upButton.clicked.connect(lambda: self.moveRequested.emit(self._index, -1))
        self.downButton.clicked.connect(lambda: self.moveRequested.emit(self._index, 1))
        self.switchButton.checkedChanged.connect(self._onSwitchCheckedChanged)

    def _toHostsText(self, rule: NamingRule) -> str:
        if self._isDefault:
            return self.tr("其他所有域名")
        hosts = ", ".join(rule.hosts[:3])
        return self.tr("{0} 等 {1} 个").format(hosts, len(rule.hosts)) if len(rule.hosts) > 3 else hosts

    def _onSwitchCheckedChanged(self, isChecked: bool) -> None:
        self._refreshOpacity(isChecked)
        self.toggled.emit(self._index, isChecked)

    def _refreshOpacity(self, isEnabled: bool) -> None:
        for widget in (self.nameLabel, self.hostsLabel, self.templateLabel):
            widget.setEnabled(isEnabled)


class NamingRulesCard(CollapsibleSettingCard):

    def __init__(self, parent=None):
        super().__init__(
            FluentIcon.DICTIONARY,
            self.tr("命名规则"),
            self.tr("按域名套用模板，自上而下第一条匹配的规则生效"),
            parent,
        )
        self._rowWidgets: list[NamingRuleRow] = []

        self.buttonContainer = QWidget(self.view)
        self.buttonLayout = QHBoxLayout(self.buttonContainer)
        self.addButton = PrimaryPushButton(FluentIcon.ADD, self.tr("添加规则"), self.buttonContainer)

        self._initLayout()
        self._bind()
        self._reload()

    def _initLayout(self) -> None:
        self.viewLayout.setContentsMargins(0, 0, 0, 0)
        self.viewLayout.setSpacing(0)
        self.buttonLayout.setContentsMargins(48, 8, 24, 8)
        self.buttonLayout.addStretch(1)
        self.buttonLayout.addWidget(self.addButton)

    def _bind(self) -> None:
        self.addButton.clicked.connect(self._onAddClicked)

    def _rules(self) -> list[NamingRule]:
        return list(currentNamingSettings().rules)

    def _saveRules(self, rules: list[NamingRule]) -> None:
        cfg.set(cfg.namingRules, [asdict(rule) for rule in rules])

    def _reload(self) -> None:
        for row in self._rowWidgets:
            self.viewLayout.removeWidget(row)
            row.deleteLater()
        self._rowWidgets.clear()
        self.viewLayout.removeWidget(self.buttonContainer)

        rules = self._rules()
        defaultRule = NamingRule("", (), cfg.defaultNamingTemplate.value)
        for index, rule in [*enumerate(rules), (-1, defaultRule)]:
            row = NamingRuleRow(index, rule, len(rules), self.view)
            row.editRequested.connect(self._onEditClicked)
            row.removeRequested.connect(self._onRemoveClicked)
            row.moveRequested.connect(self._onMoveRequested)
            row.toggled.connect(self._onToggled)
            self.viewLayout.addWidget(row)
            self._rowWidgets.append(row)

        self.viewLayout.addWidget(self.buttonContainer)
        self.card.setContent(self.tr("已配置 {0} 条规则，其余网站使用默认规则").format(len(rules)))

    def _onAddClicked(self) -> None:
        from app.view.dialogs.naming_edit import NamingRuleDialog
        dialog = NamingRuleDialog(self.window(), settings=currentNamingSettings())
        if dialog.exec():
            self._saveRules([*self._rules(), dialog.rule()])
            self._reload()
            self.setExpand(True)
        dialog.deleteLater()

    def _onEditClicked(self, index: int) -> None:
        from app.view.dialogs.naming_edit import NamingRuleDialog
        rules = self._rules()
        isDefault = index < 0
        dialog = NamingRuleDialog(
            self.window(), settings=currentNamingSettings(),
            rule=None if isDefault else rules[index], isDefault=isDefault,
        )
        if dialog.exec():
            if isDefault:
                cfg.set(cfg.defaultNamingTemplate, dialog.rule().template)
            else:
                rules[index] = dialog.rule()
                self._saveRules(rules)
            self._reload()
        dialog.deleteLater()

    def _onRemoveClicked(self, index: int) -> None:
        rules = self._rules()
        del rules[index]
        self._saveRules(rules)
        self._reload()

    def _onMoveRequested(self, index: int, offset: int) -> None:
        rules = self._rules()
        target = index + offset
        rules[index], rules[target] = rules[target], rules[index]
        self._saveRules(rules)
        self._reload()

    def _onToggled(self, index: int, isEnabled: bool) -> None:
        rules = self._rules()
        rules[index] = replace(rules[index], isEnabled=isEnabled)
        self._saveRules(rules)
