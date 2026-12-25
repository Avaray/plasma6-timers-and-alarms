/*
    Popup window: quick-timer chips, Timers/Alarms tabs with action rows
    and minimal add forms. All decisions stay in the backend; this view
    only presents backend state and sends commands (docs/PROJECT.md).
*/
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2

import org.kde.plasma.plasmoid
import org.kde.kirigami as Kirigami

import "../code/timers.js" as Timers

ColumnLayout {
    id: full

    property var stateData: null
    property var summaryData: null
    property bool online: false
    property string errorText: ""
    property real nowSeconds: 0
    property string language: "en"

    signal refreshRequested()
    signal createTimerRequested(var payload)
    signal createAlarmRequested(var payload)
    signal timerActionRequested(string id, string action, var payload)
    signal alarmActionRequested(string id, string action, var payload)
    signal deleteTimerRequested(string id)
    signal deleteAlarmRequested(string id)
    signal startPresetRequested(string id)
    signal timerPatchRequested(string id, var payload)
    signal alarmPatchRequested(string id, var payload)
    signal duplicateTimerRequested(string id)
    signal duplicateAlarmRequested(string id)
    signal soundTestRequested(string sound)

    property var soundNames: []

    property string currentTab: "timers"
    // True while a row menu is open: main.qml pauses state refreshes
    // so the list is not rebuilt under the open menu.
    property bool interactionActive: false
    property QtObject tabButtonGroup: QQC2.ButtonGroup { exclusive: true }
    property string formError: ""

    readonly property var timers: stateData && stateData.timers ? stateData.timers : []
    readonly property var alarms: stateData && stateData.alarms ? stateData.alarms : []
    readonly property var presets: stateData && stateData.presets ? stateData.presets : []
    // No nowSeconds here: the row model must not rebuild every second
    // (delegate churn + scroll resets with many timers). Delegates
    // compute their countdown live from full.nowSeconds instead.
    readonly property var timerRows: Timers.buildTimerRows(full.timers)
    readonly property var alarmRows: Timers.buildAlarmRows(full.alarms)
    readonly property int activeTimerCount: Timers.countActiveRows(full.timerRows)
    readonly property int activeAlarmCount: Timers.countActiveRows(full.alarmRows)
    readonly property var quickPresets: Timers.enabledPresets(full.presets)

    // Shared chunkier padding/height for buttons and inputs, so the
    // whole popup uses one consistent control size.
    readonly property int controlPaddingH: Math.round(Kirigami.Units.gridUnit * 0.7)
    readonly property int controlPaddingV: Math.round(Kirigami.Units.gridUnit * 0.35)
    readonly property int controlHeight: Kirigami.Units.gridUnit * 2

    // List column widths measured from the widest possible texts (at
    // the General font size), so columns always show full text at any
    // system font size instead of eliding. Probes follow the theme
    // font live.
    TextMetrics {
        id: timerRemainingProbe
        text: "000:00:00"
        font: Kirigami.Theme.defaultFont
    }

    TextMetrics {
        id: timerStatusProbe
        text: Timers.longestText([Timers.statusLabel(full.language, "running"), Timers.statusLabel(full.language, "paused"), Timers.statusLabel(full.language, "ringing"), Timers.statusLabel(full.language, "done"), Timers.statusLabel(full.language, "disabled")])
        font: Kirigami.Theme.defaultFont
    }

    TextMetrics {
        id: alarmTimeProbe
        text: "00.00 00:00"
        font: Kirigami.Theme.defaultFont
    }

    TextMetrics {
        id: alarmInProbe
        text: Timers.tr(full.language, "in %1", "000:00:00")
        font: Kirigami.Theme.defaultFont
    }

    readonly property int timerRemainingWidth: Math.ceil(timerRemainingProbe.advanceWidth) + Kirigami.Units.smallSpacing
    readonly property int timerStatusWidth: Math.ceil(timerStatusProbe.advanceWidth) + Kirigami.Units.smallSpacing
    readonly property int alarmTimeWidth: Math.ceil(alarmTimeProbe.advanceWidth) + Kirigami.Units.smallSpacing
    readonly property int alarmInWidth: Math.ceil(alarmInProbe.advanceWidth) + Kirigami.Units.smallSpacing

    Layout.minimumWidth: Kirigami.Units.gridUnit * 24
    Layout.minimumHeight: Kirigami.Units.gridUnit * 28
    spacing: Kirigami.Units.smallSpacing

    Component.onCompleted: Timers.LANGUAGE = full.language

    Connections {
        target: Plasmoid.configuration
        function onLanguageChanged() { Timers.LANGUAGE = full.language; }
    }

    function submitTimer() {
        full.formError = "";
        var unit = ["s", "min", "h"][timerUnitCombo.currentIndex];
        full.createTimerRequested({
            "name": timerNameField.text.trim(),
            "duration": String(timerValueSpin.value) + unit
        });
        timerNameField.text = "";
    }

    function submitAlarm() {
        var time = Timers.normalizeAlarmTime(alarmTimeField.text);
        if (time === null) {
            full.formError = Timers.tr(full.language, "Invalid time, expected HH:MM or HH");
            return;
        }
        full.formError = "";
        var repeat = ["once", "daily", "weekdays", "weekends"][alarmRepeatCombo.currentIndex];
        full.createAlarmRequested({
            "name": alarmNameField.text.trim(),
            "time": time,
            "repeat": repeat
        });
        alarmNameField.text = "";
        alarmTimeField.text = "";
    }

    Component {
        id: editTimerComponent

        EditTimerDialog {}
    }

    Component {
        id: editAlarmComponent

        EditAlarmDialog {}
    }

    function openEditTimer(item) {
        var dlg = editTimerComponent.createObject(full);
        dlg.timerItem = item;
        dlg.soundNames = full.soundNames;
        dlg.language = full.language;
        dlg.nowSeconds = full.nowSeconds;
        dlg.saveRequested.connect(function (payload) {
            full.timerPatchRequested(item.id, payload);
            dlg.destroy();
        });
        dlg.soundTestRequested.connect(function (sound) {
            full.soundTestRequested(sound);
        });
        dlg.rejected.connect(function () {
            dlg.destroy();
        });
        dlg.open();
    }

    Component {
        id: clearComponent

        QQC2.Dialog {
            title: Timers.tr(full.language, "Delete all")
            modal: true
            standardButtons: QQC2.Dialog.Ok | QQC2.Dialog.Cancel
            anchors.centerIn: parent
            width: Math.min(parent ? parent.width * 0.92 : 360, Kirigami.Units.gridUnit * 22)

            ColumnLayout {
                anchors.fill: parent
                spacing: Kirigami.Units.smallSpacing

                QQC2.Label {
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: Timers.tr(full.language, full.currentTab === "timers" ? "Are you sure you want to delete all timers?" : "Are you sure you want to delete all alarms?")
                }
            }
        }
    }

    function openClearDialog() {
        var dlg = clearComponent.createObject(full);
        dlg.accepted.connect(function () {
            if (full.currentTab === "timers") {
                for (var i = 0; i < full.timerRows.length; ++i) {
                    full.deleteTimerRequested(full.timerRows[i].id);
                }
            } else {
                for (var j = 0; j < full.alarmRows.length; ++j) {
                    full.deleteAlarmRequested(full.alarmRows[j].id);
                }
            }
            dlg.destroy();
        });
        dlg.rejected.connect(function () {
            dlg.destroy();
        });
        dlg.open();
    }

    function openEditAlarm(item) {
        var dlg = editAlarmComponent.createObject(full);
        dlg.alarmItem = item;
        dlg.soundNames = full.soundNames;
        dlg.language = full.language;
        dlg.nowSeconds = full.nowSeconds;
        dlg.saveRequested.connect(function (payload) {
            full.alarmPatchRequested(item.id, payload);
            dlg.destroy();
        });
        dlg.soundTestRequested.connect(function (sound) {
            full.soundTestRequested(sound);
        });
        dlg.rejected.connect(function () {
            dlg.destroy();
        });
        dlg.open();
    }

    // ---- offline state ------------------------------------------------------

    ColumnLayout {
        Layout.fillWidth: true
        visible: !full.online && full.stateData === null
        spacing: Kirigami.Units.smallSpacing

        Kirigami.PlaceholderMessage {
            Layout.fillWidth: true
            icon.name: "network-disconnect"
            text: Timers.tr(full.language, "Backend offline")
            explanation: full.errorText
        }

        QQC2.Button {
            Layout.alignment: Qt.AlignHCenter
            text: Timers.tr(full.language, "Retry")
            icon.name: "view-refresh"
            icon.width: Kirigami.Units.iconSizes.smallMedium
            icon.height: Kirigami.Units.iconSizes.smallMedium
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
            onClicked: full.refreshRequested()
        }
    }

    QQC2.Label {
        Layout.fillWidth: true
        visible: full.online && full.errorText.length > 0
        color: Kirigami.Theme.negativeTextColor
        wrapMode: Text.WordWrap
        text: full.errorText
    }

    // ---- tabs ------------------------------------------------------------------

    RowLayout {
        Layout.fillWidth: true
        Layout.maximumHeight: implicitHeight
        spacing: 0
        visible: full.online

        QQC2.Button {
            text: full.activeTimerCount > 0 ? Timers.tr(full.language, "Timers (%1)", full.activeTimerCount) : Timers.tr(full.language, "Timers")
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
            checkable: true
            checked: full.currentTab === "timers"
            QQC2.ButtonGroup.group: full.tabButtonGroup
            onClicked: full.currentTab = "timers"
        }

        QQC2.Button {
            text: full.activeAlarmCount > 0 ? Timers.tr(full.language, "Alarms (%1)", full.activeAlarmCount) : Timers.tr(full.language, "Alarms")
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
            checkable: true
            checked: full.currentTab === "alarms"
            QQC2.ButtonGroup.group: full.tabButtonGroup
            onClicked: full.currentTab = "alarms"
        }

        Item { Layout.fillWidth: true }

        QQC2.ToolButton {
            contentItem: Kirigami.Icon {
                implicitWidth: Kirigami.Units.iconSizes.smallMedium
                implicitHeight: Kirigami.Units.iconSizes.smallMedium
                source: Qt.resolvedUrl("../icons/actions/timers-retry-symbolic.svg")
                isMask: true
                color: Kirigami.Theme.textColor
            }
            onClicked: full.refreshRequested()
            QQC2.ToolTip.visible: hovered
            QQC2.ToolTip.text: Timers.tr(full.language, "Refresh data")
        }

        QQC2.ToolButton {
            contentItem: Kirigami.Icon {
                implicitWidth: Kirigami.Units.iconSizes.smallMedium
                implicitHeight: Kirigami.Units.iconSizes.smallMedium
                source: Qt.resolvedUrl("../icons/actions/timers-playlist-remove-symbolic.svg")
                isMask: true
                color: parent.hovered ? Timers.COLOR_ERROR : Kirigami.Theme.textColor
            }
            enabled: full.currentTab === "timers" ? full.timerRows.length > 0 : full.alarmRows.length > 0
            onClicked: full.openClearDialog()
            QQC2.ToolTip.visible: hovered
            QQC2.ToolTip.text: Timers.tr(full.language, full.currentTab === "timers" ? "Delete all timers" : "Delete all alarms")
            Accessible.name: Timers.tr(full.language, full.currentTab === "timers" ? "Delete all timers" : "Delete all alarms")
        }
    }

    // ---- quick timers --------------------------------------------------------

    Flow {
        Layout.fillWidth: true
        spacing: Kirigami.Units.smallSpacing
        visible: full.online && full.quickPresets.length > 0

        Repeater {
            model: full.quickPresets

            QQC2.Button {
                required property var modelData
                text: Timers.presetLabel(modelData)
                leftPadding: full.controlPaddingH
                rightPadding: full.controlPaddingH
                topPadding: full.controlPaddingV
                bottomPadding: full.controlPaddingV
                implicitHeight: full.controlHeight
                onClicked: full.startPresetRequested(modelData.id)
            }
        }
    }


    // ---- add timer form ---------------------------------------------------------

    RowLayout {
        Layout.fillWidth: true
        Layout.maximumHeight: implicitHeight
        spacing: Kirigami.Units.smallSpacing
        visible: full.online && full.currentTab === "timers"

        QQC2.TextField {
            id: timerNameField
            Layout.fillWidth: true
            placeholderText: Timers.tr(full.language, "Name (optional)")
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
            onAccepted: full.submitTimer()
        }

        QQC2.SpinBox {
            id: timerValueSpin
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
            from: 1
            to: 999
            editable: true
            value: 10
            onActiveFocusChanged: {
                if (!activeFocus) {
                    value = valueFromText(timerValueSpin.editText, locale)
                }
            }
        }

        QQC2.ComboBox {
            id: timerUnitCombo
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
            model: ["s", "min", "h"]
            currentIndex: 1
            implicitWidth: Kirigami.Units.gridUnit * 3.4
        }

        QQC2.Button {
            text: Timers.tr(full.language, "Add timer")
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
            onClicked: full.submitTimer()
        }
    }

    // ---- add alarm form ---------------------------------------------------------

    RowLayout {
        Layout.fillWidth: true
        Layout.maximumHeight: implicitHeight
        spacing: Kirigami.Units.smallSpacing
        visible: full.online && full.currentTab === "alarms"

        QQC2.TextField {
            id: alarmNameField
            Layout.fillWidth: true
            placeholderText: Timers.tr(full.language, "Name (optional)")
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
        }

        QQC2.TextField {
            id: alarmTimeField
            Layout.preferredWidth: Kirigami.Units.gridUnit * 5
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
            placeholderText: "07:30"
            inputMethodHints: Qt.ImhDigitsOnly
            onAccepted: full.submitAlarm()
        }

        QQC2.ComboBox {
            id: alarmRepeatCombo
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
            model: [
                Timers.tr(full.language, "Once"),
                Timers.tr(full.language, "Daily"),
                Timers.tr(full.language, "Weekdays"),
                Timers.tr(full.language, "Weekends")
            ]
            implicitWidth: Kirigami.Units.gridUnit * 7
        }

        QQC2.Button {
            text: Timers.tr(full.language, "Add alarm")
            leftPadding: full.controlPaddingH
            rightPadding: full.controlPaddingH
            topPadding: full.controlPaddingV
            bottomPadding: full.controlPaddingV
            implicitHeight: full.controlHeight
            onClicked: full.submitAlarm()
        }
    }

    QQC2.Label {
        Layout.fillWidth: true
        visible: full.formError.length > 0
        color: Kirigami.Theme.negativeTextColor
        text: full.formError
    }

    Kirigami.Separator {
        Layout.fillWidth: true
        visible: full.online
    }

    // ---- timers list ------------------------------------------------------------

    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: Kirigami.Units.gridUnit * 6
        visible: full.online && full.currentTab === "timers" && full.timerRows.length === 0

        Column {
            anchors.centerIn: parent
            spacing: Kirigami.Units.smallSpacing

            Kirigami.Icon {
                anchors.horizontalCenter: parent.horizontalCenter
                width: Kirigami.Units.gridUnit * 4
                height: Kirigami.Units.gridUnit * 4
                source: Qt.resolvedUrl("../icons/io.github.avaray.timersandalarms.svg")
                isMask: true
                color: Kirigami.Theme.textColor
                opacity: 0.6
            }

            QQC2.Label {
                anchors.horizontalCenter: parent.horizontalCenter
                opacity: 0.75
                text: Timers.tr(full.language, "No timers yet")
            }
        }
    }

    QQC2.ScrollView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: full.online && full.currentTab === "timers" && full.timerRows.length > 0
        clip: true
        QQC2.ScrollBar.horizontal.policy: QQC2.ScrollBar.AlwaysOff

        ListView {
            id: timerList
            model: full.timerRows
            spacing: 1
            section.property: "group"
            section.delegate: Rectangle {
                required property string section
                width: parent ? parent.width : 0
                height: section === "done" && full.timerRows.some(function (r) { return r.group === "active"; }) ? Kirigami.Units.smallSpacing * 2 : 0
                color: "transparent"

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.leftMargin: Kirigami.Units.smallSpacing
                    anchors.rightMargin: Kirigami.Units.smallSpacing
                    anchors.verticalCenter: parent.verticalCenter
                    height: 1
                    color: Kirigami.Theme.textColor
                    opacity: 0.25
                }
            }

            delegate: Rectangle {
                required property var modelData
                required property int index

                readonly property var liveRemaining: Timers.timerRemaining({ "status": modelData.status, "ends_at": modelData.endsAt, "remaining_seconds": modelData.remainingSecondsRaw }, full.nowSeconds)

                width: timerList.width
                height: Kirigami.Units.gridUnit * 2
                color: index % 2 === 1
                    ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.04)
                    : "transparent"
                opacity: (modelData.status === "disabled" || modelData.status === "done") ? 0.5 : 1.0

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Kirigami.Units.smallSpacing
                    anchors.rightMargin: Kirigami.Units.smallSpacing
                    spacing: Kirigami.Units.smallSpacing

                    Rectangle {
                        width: 8
                        height: 8
                        radius: 4
                        color: modelData.status === "running" ? Timers.COLOR_SUCCESS
                            : modelData.status === "paused" ? Timers.COLOR_WARNING
                            : modelData.status === "ringing" ? Timers.COLOR_ERROR
                            : Kirigami.Theme.textColor
                    }

                    Item {
                        Layout.preferredWidth: Kirigami.Units.smallSpacing
                        implicitHeight: 1
                    }

                    QQC2.Label {
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        text: modelData.name
                    }

                    QQC2.Label {
                        Layout.preferredWidth: full.timerRemainingWidth
                        Layout.minimumWidth: full.timerRemainingWidth
                        horizontalAlignment: Text.AlignRight
                        font.bold: true
                        opacity: liveRemaining !== null ? 1.0 : 0.0
                        text: Timers.formatRemaining(liveRemaining)
                    }

                    Item {
                        Layout.preferredWidth: Kirigami.Units.smallSpacing
                        implicitHeight: 1
                    }

                    QQC2.Label {
                        Layout.preferredWidth: full.timerStatusWidth
                        Layout.minimumWidth: full.timerStatusWidth
                        // Same palette as the energy monitor bars:
                        // running (success), paused (warning),
                        // ringing (error) -- see COLOR_* in timers.js.
                        color: modelData.status === "running" ? Timers.COLOR_SUCCESS
                            : modelData.status === "paused" ? Timers.COLOR_WARNING
                            : modelData.status === "ringing" ? Timers.COLOR_ERROR
                            : Kirigami.Theme.textColor
                        text: Timers.statusLabel(full.language, modelData.status)
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl(modelData.status === "running" ? "../icons/actions/timers-pause-symbolic.svg" : "../icons/actions/timers-play-symbolic.svg")
                            isMask: true
                            color: Kirigami.Theme.textColor
                        }
                        visible: modelData.status !== "disabled"
                        onClicked: {
                            if (modelData.status === "running") {
                                full.timerActionRequested(modelData.id, "pause", {});
                            } else if (modelData.status === "paused") {
                                full.timerActionRequested(modelData.id, "resume", {});
                            } else if (modelData.status === "ringing") {
                                full.timerActionRequested(modelData.id, "pause", {});
                            } else if (modelData.status === "done") {
                                full.timerActionRequested(modelData.id, "resume", {});
                            }
                        }
                        Accessible.name: modelData.status === "running"
                            ? Timers.tr(full.language, "Paused")
                            : Timers.tr(full.language, "Resume")
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl(modelData.favorite ? "../icons/actions/timers-favorite-symbolic.svg" : "../icons/actions/timers-favorite-outline-symbolic.svg")
                            isMask: true
                            color: modelData.favorite ? "#FF8FAB" : Kirigami.Theme.textColor
                        }
                        Accessible.name: modelData.favorite
                            ? Timers.tr(full.language, "Remove from favorites")
                            : Timers.tr(full.language, "Add to favorites")
                        onClicked: full.timerPatchRequested(modelData.id, { "favorite": !modelData.favorite })
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-edit-symbolic.svg")
                            isMask: true
                            color: Kirigami.Theme.textColor
                        }
                        Accessible.name: Timers.tr(full.language, "Edit timer")
                        onClicked: full.openEditTimer(modelData)
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-clone-symbolic.svg")
                            isMask: true
                            color: Kirigami.Theme.textColor
                        }
                        Accessible.name: Timers.tr(full.language, "Duplicate")
                        onClicked: full.duplicateTimerRequested(modelData.id)
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-subtract-time-symbolic.svg")
                            isMask: true
                            color: Kirigami.Theme.textColor
                        }
                        Accessible.name: Timers.tr(full.language, "Subtract 5 min")
                        onClicked: subtractTimeMenu.popup()

                        QQC2.Menu {
                            id: subtractTimeMenu
                            onOpened: full.interactionActive = true
                            onClosed: full.interactionActive = false

                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Subtract 1 min")
                                onTriggered: full.timerActionRequested(modelData.id, "extend", { "duration_seconds": -60 })
                            }
                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Subtract 5 min")
                                onTriggered: full.timerActionRequested(modelData.id, "extend", { "duration_seconds": -300 })
                            }
                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Subtract 10 min")
                                onTriggered: full.timerActionRequested(modelData.id, "extend", { "duration_seconds": -600 })
                            }
                        }
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-add-time-symbolic.svg")
                            isMask: true
                            color: Kirigami.Theme.textColor
                        }
                        Accessible.name: Timers.tr(full.language, "Add 5 min")
                        onClicked: addTimeMenu.popup()

                        QQC2.Menu {
                            id: addTimeMenu
                            onOpened: full.interactionActive = true
                            onClosed: full.interactionActive = false

                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Add 1 min")
                                onTriggered: full.timerActionRequested(modelData.id, "extend", { "duration_seconds": 60 })
                            }
                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Add 5 min")
                                onTriggered: full.timerActionRequested(modelData.id, "extend", { "duration_seconds": 300 })
                            }
                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Add 10 min")
                                onTriggered: full.timerActionRequested(modelData.id, "extend", { "duration_seconds": 600 })
                            }
                        }
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-delete-symbolic.svg")
                            isMask: true
                            color: parent.hovered ? Timers.COLOR_ERROR : Kirigami.Theme.textColor
                        }
                        Accessible.name: Timers.tr(full.language, "Delete")
                        onClicked: full.deleteTimerRequested(modelData.id)
                    }
                }
            }
        }
    }

    // ---- alarms list --------------------------------------------------------------

    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.minimumHeight: Kirigami.Units.gridUnit * 6
        visible: full.online && full.currentTab === "alarms" && full.alarmRows.length === 0

        Column {
            anchors.centerIn: parent
            spacing: Kirigami.Units.smallSpacing

            Kirigami.Icon {
                anchors.horizontalCenter: parent.horizontalCenter
                width: Kirigami.Units.gridUnit * 4
                height: Kirigami.Units.gridUnit * 4
                source: Qt.resolvedUrl("../icons/io.github.avaray.timersandalarms.svg")
                isMask: true
                color: Kirigami.Theme.textColor
                opacity: 0.6
            }

            QQC2.Label {
                anchors.horizontalCenter: parent.horizontalCenter
                opacity: 0.75
                text: Timers.tr(full.language, "No alarms yet")
            }
        }
    }

    QQC2.ScrollView {
        Layout.fillWidth: true
        Layout.fillHeight: true
        visible: full.online && full.currentTab === "alarms" && full.alarmRows.length > 0
        clip: true
        QQC2.ScrollBar.horizontal.policy: QQC2.ScrollBar.AlwaysOff

        ListView {
            id: alarmList
            model: full.alarmRows
            spacing: 1
            section.property: "group"
            section.delegate: Rectangle {
                required property string section
                width: parent ? parent.width : 0
                height: section === "done" && full.alarmRows.some(function (r) { return r.group === "active"; }) ? Kirigami.Units.smallSpacing * 2 : 0
                color: "transparent"

                Rectangle {
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.leftMargin: Kirigami.Units.smallSpacing
                    anchors.rightMargin: Kirigami.Units.smallSpacing
                    anchors.verticalCenter: parent.verticalCenter
                    height: 1
                    color: Kirigami.Theme.textColor
                    opacity: 0.25
                }
            }

            delegate: Rectangle {
                required property var modelData
                required property int index

                width: alarmList.width
                height: Kirigami.Units.gridUnit * 2
                color: index % 2 === 1
                    ? Qt.rgba(Kirigami.Theme.textColor.r, Kirigami.Theme.textColor.g, Kirigami.Theme.textColor.b, 0.04)
                    : "transparent"
                opacity: modelData.enabled ? 1.0 : 0.5

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: Kirigami.Units.smallSpacing
                    anchors.rightMargin: Kirigami.Units.smallSpacing
                    spacing: Kirigami.Units.smallSpacing

                    Rectangle {
                        width: 8
                        height: 8
                        radius: 4
                        color: modelData.ringing ? Timers.COLOR_ERROR
                            : modelData.enabled ? Timers.COLOR_SUCCESS
                            : Kirigami.Theme.textColor
                    }

                    Item {
                        Layout.preferredWidth: Kirigami.Units.smallSpacing
                        implicitHeight: 1
                    }

                    QQC2.Label {
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        text: modelData.name.length > 0 ? modelData.name : modelData.time
                    }

                    QQC2.Label {
                        Layout.preferredWidth: full.alarmTimeWidth
                        Layout.minimumWidth: full.alarmTimeWidth
                        horizontalAlignment: Text.AlignRight
                        font.bold: true
                        color: modelData.ringing ? Timers.COLOR_ERROR : Kirigami.Theme.textColor
                        text: modelData.enabled && modelData.nextAt !== null
                            ? Timers.formatClock(modelData.nextAt, full.nowSeconds)
                            : modelData.time
                    }

                    QQC2.Label {
                        Layout.preferredWidth: full.alarmInWidth
                        Layout.minimumWidth: full.alarmInWidth
                        horizontalAlignment: Text.AlignRight
                        opacity: (modelData.enabled && modelData.nextAt !== null && !modelData.ringing) ? 0.75 : 0.0
                        text: Timers.tr(full.language, "in %1", Timers.formatRemaining(Math.max(0, Math.round(modelData.nextAt - full.nowSeconds))))
                    }

                    QQC2.ToolButton {
                        icon.name: "dialog-ok"
                        icon.width: Kirigami.Units.iconSizes.smallMedium
                        icon.height: Kirigami.Units.iconSizes.smallMedium
                        visible: modelData.ringing
                        Accessible.name: Timers.tr(full.language, "Acknowledge")
                        onClicked: full.alarmActionRequested(modelData.id, "acknowledge", {})
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-power-symbolic.svg")
                            isMask: true
                            color: modelData.enabled ? Timers.COLOR_SUCCESS : Kirigami.Theme.disabledTextColor
                        }
                        onClicked: full.alarmActionRequested(modelData.id, "toggle", {})
                        Accessible.name: modelData.enabled
                            ? Timers.tr(full.language, "Disable")
                            : Timers.tr(full.language, "Enable")
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl(modelData.favorite ? "../icons/actions/timers-favorite-symbolic.svg" : "../icons/actions/timers-favorite-outline-symbolic.svg")
                            isMask: true
                            color: modelData.favorite ? "#FF8FAB" : Kirigami.Theme.textColor
                        }
                        Accessible.name: modelData.favorite
                            ? Timers.tr(full.language, "Remove from favorites")
                            : Timers.tr(full.language, "Add to favorites")
                        onClicked: full.alarmPatchRequested(modelData.id, { "favorite": !modelData.favorite })
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-edit-symbolic.svg")
                            isMask: true
                            color: Kirigami.Theme.textColor
                        }
                        Accessible.name: Timers.tr(full.language, "Edit alarm")
                        onClicked: full.openEditAlarm(modelData)
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-clone-symbolic.svg")
                            isMask: true
                            color: Kirigami.Theme.textColor
                        }
                        Accessible.name: Timers.tr(full.language, "Duplicate")
                        onClicked: full.duplicateAlarmRequested(modelData.id)
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-subtract-time-symbolic.svg")
                            isMask: true
                            color: Kirigami.Theme.textColor
                        }
                        Accessible.name: Timers.tr(full.language, "Subtract 5 min")
                        onClicked: subtractSnoozeMenu.popup()

                        QQC2.Menu {
                            id: subtractSnoozeMenu
                            onOpened: full.interactionActive = true
                            onClosed: full.interactionActive = false

                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Subtract 1 min")
                                onTriggered: full.alarmActionRequested(modelData.id, "extend", { "duration_seconds": -60 })
                            }
                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Subtract 5 min")
                                onTriggered: full.alarmActionRequested(modelData.id, "extend", { "duration_seconds": -300 })
                            }
                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Subtract 10 min")
                                onTriggered: full.alarmActionRequested(modelData.id, "extend", { "duration_seconds": -600 })
                            }
                        }
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-add-time-symbolic.svg")
                            isMask: true
                            color: Kirigami.Theme.textColor
                        }
                        Accessible.name: Timers.tr(full.language, "Add 5 min")
                        onClicked: snoozeMenu.popup()

                        QQC2.Menu {
                            id: snoozeMenu
                            onOpened: full.interactionActive = true
                            onClosed: full.interactionActive = false

                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Add 1 min")
                                onTriggered: full.alarmActionRequested(modelData.id, "extend", { "duration_seconds": 60 })
                            }
                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Add 5 min")
                                onTriggered: full.alarmActionRequested(modelData.id, "extend", { "duration_seconds": 300 })
                            }
                            QQC2.MenuItem {
                                text: Timers.tr(full.language, "Add 10 min")
                                onTriggered: full.alarmActionRequested(modelData.id, "extend", { "duration_seconds": 600 })
                            }
                        }
                    }

                    QQC2.ToolButton {
                        contentItem: Kirigami.Icon {
                            implicitWidth: Kirigami.Units.iconSizes.smallMedium
                            implicitHeight: Kirigami.Units.iconSizes.smallMedium
                            source: Qt.resolvedUrl("../icons/actions/timers-delete-symbolic.svg")
                            isMask: true
                            color: parent.hovered ? Timers.COLOR_ERROR : Kirigami.Theme.textColor
                        }
                        Accessible.name: Timers.tr(full.language, "Delete")
                        onClicked: full.deleteAlarmRequested(modelData.id)
                    }
                }
            }
        }
    }
}
