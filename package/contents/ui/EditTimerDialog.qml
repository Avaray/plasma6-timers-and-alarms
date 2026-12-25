/*
    Edit-timer dialog. Created on demand by FullRepresentation (Component.createObject),
    populated from the timer item, emits saveRequested with a PATCH payload.
    Duration is sent as backend grammar text ("90s", "10m", "1h30m") so the
    backend stays the single place that parses durations.
*/
import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2

import org.kde.kirigami as Kirigami

import "../code/timers.js" as Timers

QQC2.Dialog {
    id: dialog

    property var timerItem: null
    property var soundNames: []
    property string language: "en"
    property real nowSeconds: 0

    // Same chunky control padding/height as the popup (FullRepresentation).
    readonly property int controlPaddingH: Math.round(Kirigami.Units.gridUnit * 0.7)
    readonly property int controlPaddingV: Math.round(Kirigami.Units.gridUnit * 0.35)
    readonly property int controlHeight: Kirigami.Units.gridUnit * 2

    signal saveRequested(var payload)
    signal soundTestRequested(string sound)

    title: Timers.tr(dialog.language, "Edit timer")
    modal: true
    standardButtons: QQC2.Dialog.Ok | QQC2.Dialog.Cancel
    anchors.centerIn: parent
    width: Math.min(parent ? parent.width * 0.92 : 400, Kirigami.Units.gridUnit * 24)

    onAboutToShow: {
        if (!dialog.timerItem) {
            return;
        }
        nameField.text = dialog.timerItem.name || "";
        var seconds = dialog.timerItem.durationSeconds || 0;
        if (seconds > 0 && seconds % 3600 === 0) {
            unitCombo.currentIndex = 2;
            valueSpin.value = seconds / 3600;
        } else if (seconds > 0 && seconds % 60 === 0) {
            unitCombo.currentIndex = 1;
            valueSpin.value = seconds / 60;
        } else {
            unitCombo.currentIndex = 0;
            valueSpin.value = Math.max(1, seconds);
        }
        soundCombo.editText = dialog.timerItem.sound || "";
    }

    onAccepted: {
        var unit = ["s", "min", "h"][unitCombo.currentIndex];
        dialog.saveRequested({
            "name": nameField.text.trim(),
            "duration": String(valueSpin.value) + unit,
            "sound": soundCombo.currentText.trim()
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
                text: Timers.tr(dialog.language, "Duration:")
            }

            QQC2.SpinBox {
                id: valueSpin
                leftPadding: dialog.controlPaddingH
                rightPadding: dialog.controlPaddingH
                topPadding: dialog.controlPaddingV
                bottomPadding: dialog.controlPaddingV
                implicitHeight: dialog.controlHeight
                from: 1
                to: 999
                editable: true
                onActiveFocusChanged: {
                    if (!activeFocus) {
                        value = valueFromText(valueSpin.editText, locale)
                    }
                }
            }

            QQC2.ComboBox {
                id: unitCombo
                leftPadding: dialog.controlPaddingH
                rightPadding: dialog.controlPaddingH
                topPadding: dialog.controlPaddingV
                bottomPadding: dialog.controlPaddingV
                implicitHeight: dialog.controlHeight
                model: ["s", "min", "h"]
                implicitWidth: Kirigami.Units.gridUnit * 3.4
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            QQC2.Label {
                text: Timers.tr(dialog.language, "Sound:")
            }

            QQC2.ComboBox {
                id: soundCombo
                Layout.fillWidth: true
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
                text: Timers.statusLabel(dialog.language, dialog.timerItem ? dialog.timerItem.status : "")
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            visible: dialog.timerItem && dialog.timerItem.remainingSeconds !== null && dialog.timerItem.remainingSeconds !== undefined

            QQC2.Label {
                text: Timers.tr(dialog.language, "Remaining") + ":"
                font.bold: true
            }

            QQC2.Label {
                Layout.fillWidth: true
                text: Timers.formatRemaining(dialog.timerItem ? dialog.timerItem.remainingSeconds : 0)
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing
            visible: dialog.timerItem && dialog.timerItem.endsAt !== null && dialog.timerItem.endsAt !== undefined

            QQC2.Label {
                text: Timers.tr(dialog.language, "Ends at") + ":"
                font.bold: true
            }

            QQC2.Label {
                Layout.fillWidth: true
                text: Timers.formatClock(dialog.timerItem.endsAt, dialog.nowSeconds)
            }
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: Kirigami.Units.smallSpacing

            QQC2.Label {
                text: Timers.tr(dialog.language, "Duration") + ":"
                font.bold: true
            }

            QQC2.Label {
                Layout.fillWidth: true
                text: Timers.formatRemaining(dialog.timerItem ? dialog.timerItem.durationSeconds : 0)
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
                text: Timers.tr(dialog.language, dialog.timerItem && dialog.timerItem.favorite ? "Yes" : "No")
            }
        }
    }
}
