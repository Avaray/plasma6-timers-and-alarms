/*
    Edit-alarm dialog. Created on demand by FullRepresentation, populated
    from the alarm item, emits saveRequested with a PATCH payload.
    Weekday checkboxes only apply to the "custom" repeat rule.
*/
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2

import org.kde.kirigami as Kirigami

import "../code/timers.js" as Timers

QQC2.Dialog {
    id: dialog

    property var alarmItem: null
    property var soundNames: []
    property string language: "en"
    property real nowSeconds: 0

    // Same chunky control padding/height as the popup (FullRepresentation).
    readonly property int controlPaddingH: Math.round(Kirigami.Units.gridUnit * 0.7)
    readonly property int controlPaddingV: Math.round(Kirigami.Units.gridUnit * 0.35)
    readonly property int controlHeight: Kirigami.Units.gridUnit * 2

    signal saveRequested(var payload)
    signal soundTestRequested(string sound)

    title: Timers.tr(dialog.language, "Edit alarm")
    modal: true
    standardButtons: QQC2.Dialog.Ok | QQC2.Dialog.Cancel
    anchors.centerIn: parent
    width: Math.min(parent ? parent.width * 0.92 : 440, Kirigami.Units.gridUnit * 27)

    readonly property var repeatValues: ["once", "daily", "weekdays", "weekends", "custom"]
    readonly property var weekdayBoxes: [monBox, tueBox, wedBox, thuBox, friBox, satBox, sunBox]

    onAboutToShow: {
        if (!dialog.alarmItem) {
            return;
        }
        nameField.text = dialog.alarmItem.name || "";
        timeField.text = dialog.alarmItem.time || "";
        dateField.text = dialog.alarmItem.date || "";
        var repeatIndex = dialog.repeatValues.indexOf(dialog.alarmItem.repeat || "once");
        repeatCombo.currentIndex = repeatIndex >= 0 ? repeatIndex : 0;
        var days = dialog.alarmItem.weekdays || [];
        for (var i = 0; i < dialog.weekdayBoxes.length; ++i) {
            dialog.weekdayBoxes[i].checked = days.indexOf(i) >= 0;
        }
        enabledBox.checked = dialog.alarmItem.enabled === true;
        soundCombo.editText = dialog.alarmItem.sound || "";
    }

    onAccepted: {
        var weekdays = [];
        if (dialog.repeatValues[repeatCombo.currentIndex] === "custom") {
            for (var i = 0; i < dialog.weekdayBoxes.length; ++i) {
                if (dialog.weekdayBoxes[i].checked) {
                    weekdays.push(i);
                }
            }
        }
        var dateText = dateField.text.trim();
        var normalizedTime = Timers.normalizeAlarmTime(timeField.text);
        dialog.saveRequested({
            "name": nameField.text.trim(),
            "time": normalizedTime !== null ? normalizedTime : timeField.text.trim(),
            "date": dateText.length > 0 ? dateText : null,
            "repeat": dialog.repeatValues[repeatCombo.currentIndex],
            "weekdays": weekdays,
            "sound": soundCombo.currentText.trim(),
            "enabled": enabledBox.checked
        });
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: Kirigami.Units.smallSpacing

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            QQC2.Label {
                text: Timers.tr(dialog.language, "Name (optional)")
            }

            QQC2.TextField {
                id: nameField
                Layout.fillWidth: true
                leftPadding: dialog.controlPaddingH
                rightPadding: dialog.controlPaddingH
                topPadding: dialog.controlPaddingV
                bottomPadding: dialog.controlPaddingV
                implicitHeight: dialog.controlHeight
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            QQC2.Label {
                text: Timers.tr(dialog.language, "Time (HH:MM):")
            }

            QQC2.TextField {
                id: timeField
                Layout.preferredWidth: Kirigami.Units.gridUnit * 5
                leftPadding: dialog.controlPaddingH
                rightPadding: dialog.controlPaddingH
                topPadding: dialog.controlPaddingV
                bottomPadding: dialog.controlPaddingV
                implicitHeight: dialog.controlHeight
                placeholderText: "07:30"
                inputMethodHints: Qt.ImhDigitsOnly
            }

            QQC2.Label {
                text: Timers.tr(dialog.language, "Date (YYYY-MM-DD, optional)")
            }

            QQC2.TextField {
                id: dateField
                Layout.fillWidth: true
                leftPadding: dialog.controlPaddingH
                rightPadding: dialog.controlPaddingH
                topPadding: dialog.controlPaddingV
                bottomPadding: dialog.controlPaddingV
                implicitHeight: dialog.controlHeight
                placeholderText: "2026-12-25"
                inputMethodHints: Qt.ImhDigitsOnly
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            QQC2.Label {
                text: Timers.tr(dialog.language, "Repeat:")
            }

            QQC2.ComboBox {
                id: repeatCombo
                Layout.fillWidth: true
                leftPadding: dialog.controlPaddingH
                rightPadding: dialog.controlPaddingH
                topPadding: dialog.controlPaddingV
                bottomPadding: dialog.controlPaddingV
                implicitHeight: dialog.controlHeight
                model: [
                    Timers.tr(dialog.language, "Once"),
                    Timers.tr(dialog.language, "Daily"),
                    Timers.tr(dialog.language, "Weekdays"),
                    Timers.tr(dialog.language, "Weekends"),
                    Timers.tr(dialog.language, "Custom")
                ]
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            visible: dialog.repeatValues[repeatCombo.currentIndex] === "custom"

            QQC2.CheckBox { id: monBox; text: Timers.tr(dialog.language, "Mon") }
            QQC2.CheckBox { id: tueBox; text: Timers.tr(dialog.language, "Tue") }
            QQC2.CheckBox { id: wedBox; text: Timers.tr(dialog.language, "Wed") }
            QQC2.CheckBox { id: thuBox; text: Timers.tr(dialog.language, "Thu") }
            QQC2.CheckBox { id: friBox; text: Timers.tr(dialog.language, "Fri") }
            QQC2.CheckBox { id: satBox; text: Timers.tr(dialog.language, "Sat") }
            QQC2.CheckBox { id: sunBox; text: Timers.tr(dialog.language, "Sun") }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            QQC2.CheckBox {
                id: enabledBox
                text: Timers.tr(dialog.language, "Enabled")
            }

            Item { Layout.fillWidth: true }

            QQC2.Label {
                text: Timers.tr(dialog.language, "Sound:")
            }

            QQC2.ComboBox {
                id: soundCombo
                Layout.preferredWidth: Kirigami.Units.gridUnit * 8
                editable: true
                model: dialog.soundNames
                leftPadding: dialog.controlPaddingH
                rightPadding: dialog.controlPaddingH
                topPadding: dialog.controlPaddingV
                bottomPadding: dialog.controlPaddingV
                implicitHeight: dialog.controlHeight
            }

            QQC2.Button {
                text: Timers.tr(dialog.language, "Test")
                icon.name: "media-playback-start"
                icon.width: Kirigami.Units.iconSizes.smallMedium
                icon.height: Kirigami.Units.iconSizes.smallMedium
                onClicked: dialog.soundTestRequested(soundCombo.currentText.trim())
            }
        }

        Kirigami.Separator {
            Layout.fillWidth: true
        }

        QQC2.Label {
            text: Timers.tr(dialog.language, "Details")
            font.bold: true
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            QQC2.Label {
                text: Timers.tr(dialog.language, "Status") + ":"
                font.bold: true
            }

            QQC2.Label {
                Layout.fillWidth: true
                text: dialog.alarmItem && dialog.alarmItem.ringing
                    ? Timers.tr(dialog.language, "Ringing")
                    : Timers.tr(dialog.language, dialog.alarmItem && dialog.alarmItem.enabled ? "Enabled" : "Disabled")
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            visible: dialog.alarmItem && dialog.alarmItem.nextAt !== null && dialog.alarmItem.nextAt !== undefined && !dialog.alarmItem.ringing

            QQC2.Label {
                text: Timers.tr(dialog.language, "Next firing") + ":"
                font.bold: true
            }

            QQC2.Label {
                Layout.fillWidth: true
                text: Timers.formatClock(dialog.alarmItem.nextAt, dialog.nowSeconds)
                    + " (" + Timers.tr(dialog.language, "in %1", Timers.formatRemaining(Math.max(0, Math.round(dialog.alarmItem.nextAt - dialog.nowSeconds)))) + ")"
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            visible: dialog.alarmItem && dialog.alarmItem.timezone

            QQC2.Label {
                text: Timers.tr(dialog.language, "Timezone") + ":"
                font.bold: true
            }

            QQC2.Label {
                Layout.fillWidth: true
                text: dialog.alarmItem ? dialog.alarmItem.timezone : ""
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            QQC2.Label {
                text: Timers.tr(dialog.language, "Favorite") + ":"
                font.bold: true
            }

            QQC2.Label {
                Layout.fillWidth: true
                text: Timers.tr(dialog.language, dialog.alarmItem && dialog.alarmItem.favorite ? "Yes" : "No")
            }
        }
    }
}
