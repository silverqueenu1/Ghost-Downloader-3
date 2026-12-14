from __future__ import annotations

from dataclasses import replace
from datetime import date

from PySide6.QtCore import QCoreApplication, Signal
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QHBoxLayout, QVBoxLayout, QWidget
from qfluentwidgets import (
    Action, BodyLabel, CaptionLabel, ComboBox, DropDownPushButton, EditableComboBox, FluentIcon,
    InfoBar, LineEdit, MessageBoxBase, PushButton, RoundMenu, StrongBodyLabel, SubtitleLabel,
    TeachingTip, TeachingTipTailPosition, ToolButton, ToolTipFilter, TransparentToolButton,
)

from app.i18n import N
from app.naming import (
    BUILTIN_NAMES, CASES, NamingRule, NamingSettings, PageVariable, SourcePage, Style,
    buildName, isVariableName, isXPath, toCase, toDomain, toStyledText, unknownTokens,
)
from app.view.components.token_line_edit import TokenLineEdit

CASE_LABELS = {
    "asIs": N("NamingEdit", "保持原样"),
    "lower": N("NamingEdit", "全部小写"),
    "upper": N("NamingEdit", "全部大写"),
    "capitalized": N("NamingEdit", "首字母大写"),
    "title": N("NamingEdit", "每个词首字母大写"),
    "kebab": N("NamingEdit", "短横线连接"),
    "snake": N("NamingEdit", "下划线连接"),
    "pascal": N("NamingEdit", "首字母大写并连写"),
}
# 空格和空串在输入框里看不见，用文字表示
SEPARATOR_TEXTS = {" ": N("NamingEdit", "空格"), "": N("NamingEdit", "无")}
SEPARATOR_CHOICES = (" ", "", " - ", "_", ".")
SAMPLE_NAME = "Never Gonna Give You Up.mp4"
SAMPLE_VALUE = "Rick Astley"
SAMPLE_HOSTS = ("www.youtube.com", "youtube.in", "music.youtube.com")


def translate(text: str) -> str:
    return QCoreApplication.translate("NamingEdit", text)


def toSeparatorText(separator: str) -> str:
    return translate(SEPARATOR_TEXTS[separator]) if separator in SEPARATOR_TEXTS else separator


def toSeparator(text: str) -> str:
    return next((separator for separator, label in SEPARATOR_TEXTS.items() if translate(label) == text), text)


def toSampleHost(hosts: tuple[str, ...]) -> str:
    return hosts[0].removeprefix("*.") if hosts else SAMPLE_HOSTS[0]


class StyleForm(QWidget):
    styleChanged = Signal()

    def __init__(self, sample: str, parent=None, *, hasSeparator: bool = True):
        super().__init__(parent)
        self._sample = sample
        self._hasSeparator = hasSeparator

        self.caseCombo = ComboBox(self)
        self.prefixEdit = LineEdit(self)
        self.suffixEdit = LineEdit(self)
        self.separatorLabel = BodyLabel(self.tr("分隔符"), self)
        self.separatorCombo = EditableComboBox(self)

        self._initWidget()
        self._initLayout()
        self._bind()

    def _initWidget(self) -> None:
        for case in CASES:
            self.caseCombo.addItem(f"{translate(CASE_LABELS[case])}（{toCase(self._sample, case)}）", userData=case)
        self.prefixEdit.setPlaceholderText(self.tr("前缀，如 #"))
        self.suffixEdit.setPlaceholderText(self.tr("后缀，可留空"))
        self.separatorCombo.addItems([toSeparatorText(separator) for separator in SEPARATOR_CHOICES])
        self.separatorCombo.setToolTip(self.tr("写在变量与 {name} 之间，变量为空时一并省略"))
        self.separatorCombo.installEventFilter(ToolTipFilter(self.separatorCombo))
        self.separatorLabel.setVisible(self._hasSeparator)
        self.separatorCombo.setVisible(self._hasSeparator)

    def _initLayout(self) -> None:
        affixLayout = QHBoxLayout()
        affixLayout.setContentsMargins(0, 0, 0, 0)
        affixLayout.setSpacing(8)
        affixLayout.addWidget(self.prefixEdit)
        affixLayout.addWidget(self.suffixEdit)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(BodyLabel(self.tr("大小写"), self))
        layout.addWidget(self.caseCombo)
        layout.addWidget(BodyLabel(self.tr("前缀与后缀"), self))
        layout.addLayout(affixLayout)
        layout.addWidget(self.separatorLabel)
        layout.addWidget(self.separatorCombo)

    def _bind(self) -> None:
        self.caseCombo.currentIndexChanged.connect(self.styleChanged)
        self.prefixEdit.textChanged.connect(self.styleChanged)
        self.suffixEdit.textChanged.connect(self.styleChanged)
        self.separatorCombo.textChanged.connect(self.styleChanged)
        self.separatorCombo.currentTextChanged.connect(self.styleChanged)

    def setStyle(self, style: Style) -> None:
        self.caseCombo.setCurrentIndex(max(0, self.caseCombo.findData(style.case)))
        self.prefixEdit.setText(style.prefix)
        self.suffixEdit.setText(style.suffix)
        self.separatorCombo.setText(toSeparatorText(style.separator))

    def style(self) -> Style:
        return Style(
            case=self.caseCombo.currentData() or "asIs",
            prefix=self.prefixEdit.text(),
            suffix=self.suffixEdit.text(),
            separator=toSeparator(self.separatorCombo.text()) if self._hasSeparator else " ",
        )


class StyleDialog(MessageBoxBase):

    def __init__(self, parent=None, *, title: str, style: Style, sample: str, hasSeparator: bool = True):
        super().__init__(parent)
        self._sample = sample

        self.titleLabel = SubtitleLabel(title, self)
        self.styleForm = StyleForm(sample, self, hasSeparator=hasSeparator)
        self.previewLabel = CaptionLabel(self)

        self._initWidget(style)
        self._initLayout()
        self._bind()

    def _initWidget(self, style: Style) -> None:
        self.widget.setMinimumWidth(480)
        self.yesButton.setText(self.tr("确定"))
        self.cancelButton.setText(self.tr("取消"))
        self.styleForm.setStyle(style)
        self._refreshPreview()

    def _initLayout(self) -> None:
        self.viewLayout.setSpacing(8)
        self.viewLayout.addWidget(self.titleLabel)
        self.viewLayout.addSpacing(8)
        self.viewLayout.addWidget(self.styleForm)
        self.viewLayout.addWidget(self.previewLabel)

    def _bind(self) -> None:
        self.styleForm.styleChanged.connect(self._refreshPreview)

    def _refreshPreview(self) -> None:
        self.previewLabel.setText(self.tr("预览：{0}").format(toStyledText(self._sample, self.styleForm.style())))

    def style(self) -> Style:
        return self.styleForm.style()


class DomainTagDialog(MessageBoxBase):

    def __init__(self, parent=None, *, settings: NamingSettings):
        super().__init__(parent)

        self.titleLabel = SubtitleLabel(self.tr("域名标签"), self)
        self.styleForm = StyleForm("youtube.in", self)
        self.endingsEdit = TokenLineEdit(self)
        self.prefixesEdit = TokenLineEdit(self)
        self.previewLabel = CaptionLabel(self)

        self._initWidget(settings)
        self._initLayout()
        self._bind()

    def _initWidget(self, settings: NamingSettings) -> None:
        self.widget.setMinimumWidth(480)
        self.yesButton.setText(self.tr("确定"))
        self.cancelButton.setText(self.tr("取消"))
        self.styleForm.setStyle(settings.domainStyle)
        self.endingsEdit.setPlaceholderText(self.tr("输入域名结尾后按回车添加，如 .com"))
        self.endingsEdit.setTokens(list(settings.hiddenEndings))
        self.prefixesEdit.setPlaceholderText(self.tr("输入前缀后按回车添加，如 www"))
        self.prefixesEdit.setTokens(list(settings.droppedPrefixes))
        self._refreshPreview()

    def _initLayout(self) -> None:
        self.viewLayout.setSpacing(8)
        self.viewLayout.addWidget(self.titleLabel)
        self.viewLayout.addSpacing(8)
        self.viewLayout.addWidget(self.styleForm)
        self.viewLayout.addWidget(BodyLabel(self.tr("省去的域名结尾"), self))
        self.viewLayout.addWidget(self.endingsEdit)
        self.viewLayout.addWidget(BodyLabel(self.tr("省去的域名前缀"), self))
        self.viewLayout.addWidget(self.prefixesEdit)
        self.viewLayout.addWidget(self.previewLabel)

    def _bind(self) -> None:
        self.styleForm.styleChanged.connect(self._refreshPreview)
        self.endingsEdit.tokensChanged.connect(self._refreshPreview)
        self.prefixesEdit.tokensChanged.connect(self._refreshPreview)

    def _refreshPreview(self) -> None:
        style = self.styleForm.style()
        lines = [
            f"{host} -> {toStyledText(toDomain(host, self.hiddenEndings(), self.droppedPrefixes()), style)}"
            for host in SAMPLE_HOSTS
        ]
        self.previewLabel.setText(self.tr("预览：") + "\n" + "\n".join(lines))

    def style(self) -> Style:
        return self.styleForm.style()

    def hiddenEndings(self) -> list[str]:
        endings = (token.strip(" .").lower() for token in self.endingsEdit.tokens())
        return list(dict.fromkeys(f".{ending}" for ending in endings if ending))

    def droppedPrefixes(self) -> list[str]:
        prefixes = (token.strip(" .").lower() for token in self.prefixesEdit.tokens())
        return list(dict.fromkeys(prefix for prefix in prefixes if prefix))


class PageVariableDialog(MessageBoxBase):

    def __init__(self, parent=None, *, variable: PageVariable | None = None, takenNames: set[str]):
        super().__init__(parent)
        self._takenNames = takenNames

        self.titleLabel = SubtitleLabel(
            self.tr("编辑页面变量") if variable else self.tr("添加页面变量"), self
        )
        self.nameEdit = LineEdit(self)
        self.xpathEdit = LineEdit(self)
        self.fallbackEdit = LineEdit(self)
        self.styleForm = StyleForm(SAMPLE_VALUE, self)
        self.previewLabel = CaptionLabel(self)

        self._initWidget(variable)
        self._initLayout()
        self._bind()

    def _initWidget(self, variable: PageVariable | None) -> None:
        self.widget.setMinimumWidth(520)
        self.yesButton.setText(self.tr("确定"))
        self.cancelButton.setText(self.tr("取消"))
        self.nameEdit.setPlaceholderText(self.tr("小写字母、数字和下划线，如 username"))
        self.xpathEdit.setPlaceholderText("//ytd-video-owner-renderer//*[@id='channel-name']//a/text()")
        self.xpathEdit.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.fallbackEdit.setPlaceholderText(self.tr("读取不到时使用，可留空"))
        if variable is None:
            self.styleForm.setStyle(Style())
        else:
            self.nameEdit.setText(variable.name)
            self.xpathEdit.setText(variable.xpath)
            self.fallbackEdit.setText(variable.fallback)
            self.styleForm.setStyle(variable.style)
        self._refreshPreview()

    def _initLayout(self) -> None:
        self.viewLayout.setSpacing(8)
        self.viewLayout.addWidget(self.titleLabel)
        self.viewLayout.addSpacing(8)
        self.viewLayout.addWidget(BodyLabel(self.tr("变量名"), self))
        self.viewLayout.addWidget(self.nameEdit)
        self.viewLayout.addWidget(BodyLabel("XPath", self))
        self.viewLayout.addWidget(self.xpathEdit)
        self.viewLayout.addWidget(BodyLabel(self.tr("后备值"), self))
        self.viewLayout.addWidget(self.fallbackEdit)
        self.viewLayout.addWidget(self.styleForm)
        self.viewLayout.addWidget(self.previewLabel)

    def _bind(self) -> None:
        self.styleForm.styleChanged.connect(self._refreshPreview)

    def _refreshPreview(self) -> None:
        self.previewLabel.setText(
            self.tr("预览：{0}").format(toStyledText(SAMPLE_VALUE, self.styleForm.style()))
        )

    def validate(self) -> bool:
        name = self.nameEdit.text().strip()
        if not isVariableName(name):
            InfoBar.warning(
                self.tr("变量名无效"),
                self.tr("只能使用小写字母、数字和下划线，以字母开头，且不能是 name、domain 或 date"),
                parent=self,
            )
            return False
        if name in self._takenNames:
            InfoBar.warning(self.tr("变量名重复"), self.tr("这条规则已有同名变量"), parent=self)
            return False
        if not isXPath(self.xpathEdit.text().strip()):
            InfoBar.warning(self.tr("XPath 无效"), self.tr("请检查引号和括号是否成对"), parent=self)
            return False
        return True

    def variable(self) -> PageVariable:
        return PageVariable(
            name=self.nameEdit.text().strip(),
            xpath=self.xpathEdit.text().strip(),
            style=self.styleForm.style(),
            fallback=self.fallbackEdit.text().strip(),
        )


class PageVariableRow(QWidget):
    editRequested = Signal(int)
    removeRequested = Signal(int)

    def __init__(self, index: int, variable: PageVariable, parent=None):
        super().__init__(parent)
        self._index = index

        self.nameLabel = StrongBodyLabel(f"{{{variable.name}}}", self)
        self.xpathLabel = CaptionLabel(variable.xpath, self)
        self.editButton = ToolButton(FluentIcon.EDIT, self)
        self.removeButton = ToolButton(FluentIcon.DELETE, self)

        self._initWidget()
        self._initLayout()
        self._bind()

    def _initWidget(self) -> None:
        self.xpathLabel.setMinimumWidth(1)
        self.editButton.setToolTip(self.tr("编辑"))
        self.editButton.installEventFilter(ToolTipFilter(self.editButton))
        self.removeButton.setToolTip(self.tr("删除"))
        self.removeButton.installEventFilter(ToolTipFilter(self.removeButton))

    def _initLayout(self) -> None:
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.nameLabel)
        layout.addWidget(self.xpathLabel, 1)
        layout.addWidget(self.editButton)
        layout.addWidget(self.removeButton)

    def _bind(self) -> None:
        self.editButton.clicked.connect(lambda: self.editRequested.emit(self._index))
        self.removeButton.clicked.connect(lambda: self.removeRequested.emit(self._index))


class NamingRuleDialog(MessageBoxBase):
    # rule 为 None 时添加规则；isDefault 时只编辑默认规则的 Template
    def __init__(self, parent=None, *, settings: NamingSettings, rule: NamingRule | None = None,
                 isDefault: bool = False):
        super().__init__(parent)
        self._settings = settings
        self._rule = rule
        self._isDefault = isDefault
        self._variables: list[PageVariable] = list(rule.variables) if rule else []
        self._variableRows: list[PageVariableRow] = []

        if isDefault:
            title = self.tr("编辑默认规则")
        else:
            title = self.tr("编辑命名规则") if rule else self.tr("添加命名规则")
        self.titleLabel = SubtitleLabel(title, self)
        self.labelTitle = BodyLabel(self.tr("名称"), self)
        self.labelEdit = LineEdit(self)
        self.hostsLabel = BodyLabel(self.tr("适用域名"), self)
        self.hostsHelpButton = TransparentToolButton(FluentIcon.QUESTION, self)
        self.hostsEdit = TokenLineEdit(self)
        self.templateEdit = LineEdit(self)
        self.insertButton = DropDownPushButton(FluentIcon.ADD, self.tr("插入变量"), self)
        self.errorLabel = CaptionLabel(self)
        self.variablesLabel = StrongBodyLabel(self.tr("页面变量"), self)
        self.variablesContainer = QWidget(self)
        self.addVariableButton = PushButton(FluentIcon.ADD, self.tr("添加页面变量"), self)
        self.previewLabel = CaptionLabel(self)

        self._initWidget()
        self._initLayout()
        self._bind()
        self._reloadVariables()

    def _initWidget(self) -> None:
        self.widget.setMinimumWidth(560)
        self.yesButton.setText(self.tr("确定"))
        self.cancelButton.setText(self.tr("取消"))
        self.labelEdit.setPlaceholderText(self.tr("规则名称，如 YouTube"))
        self.hostsEdit.setPlaceholderText(self.tr("输入域名后按回车添加，如 *.youtube.com"))
        self.templateEdit.setPlaceholderText("{username} {name} {domain}")
        self.errorLabel.setTextColor("#c42b1c", "#ff99a4")
        self.errorLabel.hide()

        for widget in (self.labelTitle, self.labelEdit, self.hostsLabel, self.hostsHelpButton, self.hostsEdit,
                       self.variablesLabel, self.variablesContainer, self.addVariableButton):
            widget.setVisible(not self._isDefault)

        if self._isDefault:
            self.templateEdit.setText(self._settings.defaultTemplate)
        elif self._rule is not None:
            self.labelEdit.setText(self._rule.label)
            self.hostsEdit.setTokens(list(self._rule.hosts))
            self.templateEdit.setText(self._rule.template)
        else:
            self.templateEdit.setText("{name} {domain}")

    def _initLayout(self) -> None:
        hostsRow = QHBoxLayout()
        hostsRow.setContentsMargins(0, 0, 0, 0)
        hostsRow.setSpacing(4)
        hostsRow.addWidget(self.hostsLabel)
        hostsRow.addWidget(self.hostsHelpButton)
        hostsRow.addStretch(1)

        templateRow = QHBoxLayout()
        templateRow.setContentsMargins(0, 0, 0, 0)
        templateRow.setSpacing(8)
        templateRow.addWidget(self.templateEdit, 1)
        templateRow.addWidget(self.insertButton)

        self.variablesLayout = QVBoxLayout(self.variablesContainer)
        self.variablesLayout.setContentsMargins(0, 0, 0, 0)
        self.variablesLayout.setSpacing(4)

        self.viewLayout.setSpacing(8)
        self.viewLayout.addWidget(self.titleLabel)
        self.viewLayout.addSpacing(8)
        self.viewLayout.addWidget(self.labelTitle)
        self.viewLayout.addWidget(self.labelEdit)
        self.viewLayout.addLayout(hostsRow)
        self.viewLayout.addWidget(self.hostsEdit)
        self.viewLayout.addWidget(BodyLabel(self.tr("模板"), self))
        self.viewLayout.addLayout(templateRow)
        self.viewLayout.addWidget(self.errorLabel)
        self.viewLayout.addWidget(self.variablesLabel)
        self.viewLayout.addWidget(self.variablesContainer)
        self.viewLayout.addWidget(self.addVariableButton)
        self.viewLayout.addWidget(self.previewLabel)

    def _bind(self) -> None:
        self.hostsHelpButton.clicked.connect(self._onHostsHelpClicked)
        self.hostsEdit.tokensChanged.connect(self._refreshPreview)
        self.templateEdit.textChanged.connect(self._refreshPreview)
        self.addVariableButton.clicked.connect(self._onAddVariableClicked)

    def _reloadVariables(self) -> None:
        for row in self._variableRows:
            self.variablesLayout.removeWidget(row)
            row.deleteLater()
        self._variableRows.clear()
        for index, variable in enumerate(self._variables):
            row = PageVariableRow(index, variable, self.variablesContainer)
            row.editRequested.connect(self._onEditVariableClicked)
            row.removeRequested.connect(self._onRemoveVariableClicked)
            self.variablesLayout.addWidget(row)
            self._variableRows.append(row)

        menu = RoundMenu(parent=self)
        for name in (*BUILTIN_NAMES, *(variable.name for variable in self._variables)):
            action = Action(f"{{{name}}}", menu)
            action.triggered.connect(lambda checked=False, n=name: self._insertToken(n))
            menu.addAction(action)
        self.insertButton.setMenu(menu)
        self._refreshPreview()

    def _insertToken(self, name: str) -> None:
        self.templateEdit.insert(f"{{{name}}}")
        self.templateEdit.setFocus()

    def _onHostsHelpClicked(self) -> None:
        TeachingTip.create(
            self.hostsHelpButton,
            self.tr("域名匹配规则"),
            self.tr(
                "输入域名后按回车添加，支持两种格式：\n\n"
                "精确匹配：youtube.in\n"
                "通配符：*.youtube.com（匹配 youtube.com 及其所有子域名）"
            ),
            tailPosition=TeachingTipTailPosition.BOTTOM,
            isClosable=True,
            duration=-1,
            parent=self,
        )

    def _onAddVariableClicked(self) -> None:
        dialog = PageVariableDialog(self, takenNames={variable.name for variable in self._variables})
        if dialog.exec():
            self._variables.append(dialog.variable())
            self._reloadVariables()
        dialog.deleteLater()

    def _onEditVariableClicked(self, index: int) -> None:
        takenNames = {variable.name for i, variable in enumerate(self._variables) if i != index}
        dialog = PageVariableDialog(self, variable=self._variables[index], takenNames=takenNames)
        if dialog.exec():
            self._variables[index] = dialog.variable()
            self._reloadVariables()
        dialog.deleteLater()

    def _onRemoveVariableClicked(self, index: int) -> None:
        del self._variables[index]
        self._reloadVariables()

    def _refreshPreview(self) -> None:
        unknown = unknownTokens(self.templateEdit.text(), [variable.name for variable in self._variables])
        self.errorLabel.setText(self.tr("模板中有未知变量：{0}").format("、".join(f"{{{t}}}" for t in unknown)))
        self.errorLabel.setVisible(bool(unknown))

        rule = self.rule()
        if self._isDefault:
            settings = replace(self._settings, isEnabled=True, rules=(), defaultTemplate=rule.template)
        else:
            settings = replace(self._settings, isEnabled=True, rules=(replace(rule, isEnabled=True),))
        # 页面变量的示例值取变量名本身，一眼就能看出它落在哪里
        page = SourcePage(toSampleHost(rule.hosts), {variable.name: variable.name for variable in rule.variables})
        name = buildName(SAMPLE_NAME, False, page, settings, date.today())
        self.previewLabel.setText(self.tr("预览：{0}").format(name))

    def validate(self) -> bool:
        rule = self.rule()
        if not self._isDefault and not rule.hosts:
            InfoBar.warning(self.tr("请添加适用域名"), self.tr("规则需要至少一个域名才能匹配任务"), parent=self)
            return False
        if not rule.template.strip():
            InfoBar.warning(self.tr("请填写模板"), self.tr("模板决定新任务的文件名"), parent=self)
            return False
        unknown = unknownTokens(rule.template, [variable.name for variable in rule.variables])
        if unknown:
            InfoBar.warning(
                self.tr("模板中有未知变量"),
                "、".join(f"{{{token}}}" for token in unknown),
                parent=self,
            )
            return False
        return True

    def rule(self) -> NamingRule:
        return NamingRule(
            label=self.labelEdit.text().strip() or self.tr("未命名规则"),
            hosts=tuple(host.strip().lower() for host in self.hostsEdit.tokens() if host.strip()),
            template=self.templateEdit.text().strip(),
            variables=tuple(self._variables),
            isEnabled=self._rule.isEnabled if self._rule else True,
        )
