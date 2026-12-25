import QtQuick
import QtQuick.Layouts
import QtQuick.Controls as QQC2
import QtQuick.Dialogs

import org.kde.kirigami as Kirigami
import org.kde.kcmutils as KCMUtils

import "../code/timers.js" as Timers

KCMUtils.SimpleKCM {
    id: page

    // Plasma fills cfg_* with configuration values and reads them back on apply.
    property alias cfg_backendUrl: backendUrlField.text
    property alias cfg_refreshSeconds: refreshSpin.value
    // Plain cfg_* property (not an alias): setting the combo index does not
    // update the stored value, so we synchronize manually (see sibling
    // project for the rationale).
    property string cfg_language: "en"

    property bool settingsReady: false

    property string cfg_languageDefault: "en"
    property string cfg_backendUrlDefault: "http://127.0.0.1:8788"
    property int cfg_refreshSecondsDefault: 5

    // Backend-owned data (loaded via the HTTP API, applied immediately):
    property var backendSettings: null
    property var soundNames: []
    property var presetsList: []
    property string editingPresetId: ""
    property string soundsStatus: ""
    property string dataStatus: ""

    function baseUrl() {
        return backendUrlField.text.replace(/\/+$/, "");
    }

    function api(method, path, payload, onSuccess, onFailure) {
        var xhr = new XMLHttpRequest();
        var finished = false;
        xhr.timeout = 8000;
        xhr.ontimeout = function () {
            if (!finished) {
                finished = true;
                onFailure(Timers.tr(page.cfg_language, "Timed out waiting for backend"));
            }
        };
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== XMLHttpRequest.DONE || finished) {
                return;
            }
            finished = true;
            if (xhr.status !== 200 && xhr.status !== 201) {
                var message = xhr.status === 0
                    ? Timers.tr(page.cfg_language, "Backend does not respond")
                    : Timers.tr(page.cfg_language, "Backend error (HTTP %1)", xhr.status);
                if (xhr.status > 0 && xhr.responseText) {
                    try {
                        var err = JSON.parse(xhr.responseText);
                        if (err && err.error) {
                            message = err.error;
                        }
                    } catch (e) {
                        // keep the generic HTTP message
                    }
                }
                onFailure(message);
                return;
            }
            var data = null;
            if (xhr.responseText) {
                try {
                    data = JSON.parse(xhr.responseText);
                } catch (e) {
                    onFailure(Timers.tr(page.cfg_language, "Invalid backend response"));
                    return;
                }
            }
            onSuccess(data);
        };
        xhr.open(method, baseUrl() + path);
        if (payload !== null && payload !== undefined) {
            xhr.setRequestHeader("Content-Type", "application/json");
            xhr.send(JSON.stringify(payload));
        } else {
            xhr.send();
        }
    }

    function applyBackendSettings(s) {
        if (!s) {
            return;
        }
        page.backendSettings = s;
        timerSoundCombo.editText = s.default_timer_sound || "";
        alarmSoundCombo.editText = s.default_alarm_sound || "";
        volumeSpin.value = s.volume_percent !== undefined ? s.volume_percent : 80;
        repeatsSpin.value = s.ring_repeats !== undefined ? s.ring_repeats : 10;
        maxRingSpin.value = s.max_ring_seconds !== undefined ? s.max_ring_seconds : 60;
        fadeBox.checked = s.fade_in === true;
        uiSoundsBox.checked = s.ui_sounds_enabled !== false;
        fadeSecsSpin.value = s.fade_in_seconds !== undefined ? s.fade_in_seconds : 3;
        var missedIndex = ["immediate", "within_limit", "silent"].indexOf(s.missed_policy || "immediate");
        missedCombo.currentIndex = missedIndex >= 0 ? missedIndex : 0;
        missedLimitSpin.value = s.missed_limit_minutes !== undefined ? s.missed_limit_minutes : 15;
        notifLangCombo.currentIndex = s.language === "pl" ? 1 : 0;
    }

    function refreshBackendData() {
        api("GET", "/settings", null, function (data) {
            applyBackendSettings(data);
            page.soundsStatus = "";
        }, function (message) {
            page.soundsStatus = message;
        });
        api("GET", "/sounds", null, function (data) {
            page.soundNames = data && data.sounds ? data.sounds : [];
        }, function () {
            page.soundNames = [];
        });
        api("GET", "/state", null, function (data) {
            if (data && data.state && data.state.presets) {
                page.presetsList = data.state.presets.slice().sort(function (a, b) {
                    return (a.order || 0) - (b.order || 0);
                });
            }
        }, function (message) {
            page.dataStatus = message;
        });
    }

    function saveSoundSettings() {
        var payload = {
            "default_timer_sound": timerSoundCombo.currentText.trim(),
            "default_alarm_sound": alarmSoundCombo.currentText.trim(),
            "volume_percent": volumeSpin.value,
            "ring_repeats": repeatsSpin.value,
            "max_ring_seconds": maxRingSpin.value,
            "fade_in": fadeBox.checked,
            "ui_sounds_enabled": uiSoundsBox.checked,
            "fade_in_seconds": fadeSecsSpin.value,
            "missed_policy": ["immediate", "within_limit", "silent"][missedCombo.currentIndex],
            "missed_limit_minutes": missedLimitSpin.value,
            "language": notifLangCombo.currentIndex === 1 ? "pl" : "en"
        };
        api("POST", "/settings", payload, function (data) {
            applyBackendSettings(data);
            page.soundsStatus = Timers.tr(page.cfg_language, "Saved");
        }, function (message) {
            page.soundsStatus = message;
        });
    }

    function presetPayload() {
        var unit = ["s", "min", "h"][presetUnitCombo.currentIndex];
        return {
            "name": presetNameField.text.trim(),
            "duration": String(presetValueSpin.value) + unit,
            "sound": presetSoundCombo.currentText.trim(),
            "enabled": presetEnabledBox.checked
        };
    }

    function savePresetForm() {
        var payload = presetPayload();
        if (page.editingPresetId.length > 0) {
            api("PATCH", "/presets/" + page.editingPresetId, payload, function () {
                page.editingPresetId = "";
                refreshBackendData();
            }, function (message) {
                page.dataStatus = message;
            });
        } else {
            api("POST", "/presets", payload, function () {
                presetNameField.text = "";
                refreshBackendData();
            }, function (message) {
                page.dataStatus = message;
            });
        }
    }

    function fillPresetForm(preset) {
        page.editingPresetId = preset.id;
        presetNameField.text = preset.name || "";
        var seconds = preset.duration_seconds || 0;
        if (seconds > 0 && seconds % 3600 === 0) {
            presetUnitCombo.currentIndex = 2;
            presetValueSpin.value = seconds / 3600;
        } else if (seconds > 0 && seconds % 60 === 0) {
            presetUnitCombo.currentIndex = 1;
            presetValueSpin.value = seconds / 60;
        } else {
            presetUnitCombo.currentIndex = 0;
            presetValueSpin.value = Math.max(1, seconds);
        }
        presetSoundCombo.editText = preset.sound || "";
        presetEnabledBox.checked = preset.enabled === true;
    }

    function movePreset(id, direction) {
        var ids = page.presetsList.map(function (p) { return p.id; });
        var index = ids.indexOf(id);
        var other = index + direction;
        if (index < 0 || other < 0 || other >= ids.length) {
            return;
        }
        var tmp = ids[index];
        ids[index] = ids[other];
        ids[other] = tmp;
        api("POST", "/presets/reorder", { "ids": ids }, function () {
            refreshBackendData();
        }, function (message) {
            page.dataStatus = message;
        });
    }

    function exportToFile() {
        api("POST", "/export-file", { "path": pathField.text.trim() }, function (data) {
            page.dataStatus = Timers.tr(page.cfg_language, "Exported to %1", data.path);
        }, function (message) {
            page.dataStatus = message;
        });
    }

    function importFromFile() {
        var mode = importModeCombo.currentIndex === 1 ? "merge" : "replace";
        api("POST", "/import-file", { "path": pathField.text.trim(), "mode": mode }, function () {
            page.dataStatus = Timers.tr(page.cfg_language, "Imported (%1)", mode);
            refreshBackendData();
        }, function (message) {
            page.dataStatus = message;
        });
    }

    Component.onCompleted: {
        languageCombo.currentIndex = page.cfg_language === "pl" ? 1 : 0
        Timers.LANGUAGE = page.cfg_language
        page.settingsReady = true
        page.refreshBackendData()
    }

    Kirigami.FormLayout {
        RowLayout {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: ""

            spacing: Kirigami.Units.largeSpacing

            QQC2.Label {
                text: Timers.tr(page.cfg_language, "General")
                font.bold: true
            }

            Kirigami.Separator {
                Layout.fillWidth: true
            }
        }

        QQC2.ComboBox {
            id: languageCombo

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Language:")
            model: ["English", "Polski"]
            onCurrentIndexChanged: {
                if (page.settingsReady) {
                    page.cfg_language = currentIndex === 1 ? "pl" : "en"
                    Timers.LANGUAGE = page.cfg_language
                }
            }
        }

        RowLayout {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: ""

            spacing: Kirigami.Units.largeSpacing

            QQC2.Label {
                text: Timers.tr(page.cfg_language, "Backend")
                font.bold: true
            }

            Kirigami.Separator {
                Layout.fillWidth: true
            }
        }

        QQC2.TextField {
            id: backendUrlField

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Backend address:")
            placeholderText: "http://127.0.0.1:8788"
            onTextChanged: {
                // Backend sections read from this address; refetch when the
                // user has finished editing it (focus loss), not per keystroke.
            }
            onEditingFinished: page.refreshBackendData()
        }

        QQC2.SpinBox {
            id: refreshSpin

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Reading refresh (s):")
            from: 1
            to: 60
            editable: true
            // Explicit id below: bare `editText` throws ReferenceError in
            // focus handlers on some Qt versions and typed values would be lost.
            onActiveFocusChanged: {
                if (!activeFocus) {
                    value = valueFromText(refreshSpin.editText, locale)
                }
            }
        }

        RowLayout {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: ""

            spacing: Kirigami.Units.largeSpacing

            QQC2.Label {
                text: Timers.tr(page.cfg_language, "Sounds")
                font.bold: true
            }

            Kirigami.Separator {
                Layout.fillWidth: true
            }
        }

        QQC2.ComboBox {
            id: timerSoundCombo

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Default timer sound:")
            editable: true
            model: page.soundNames
        }

        QQC2.ComboBox {
            id: alarmSoundCombo

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Default alarm sound:")
            editable: true
            model: page.soundNames
        }

        QQC2.CheckBox {
            id: uiSoundsBox

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Application sounds:")
            text: Timers.tr(page.cfg_language, "Application sounds:")
            checked: true
            // Applies immediately (unlike the Save button below): the
            // backend plays add/delete sounds itself, so the switch
            // must reach it right away.
            onToggled: {
                page.api("POST", "/settings", { "ui_sounds_enabled": checked }, function (data) {
                    page.applyBackendSettings(data);
                    page.soundsStatus = Timers.tr(page.cfg_language, "Saved");
                }, function (message) {
                    page.soundsStatus = message;
                });
            }
        }

        QQC2.SpinBox {
            id: volumeSpin

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Volume (%):")
            from: 0
            to: 100
            editable: true
            onActiveFocusChanged: {
                if (!activeFocus) {
                    value = valueFromText(volumeSpin.editText, locale)
                }
            }
        }

        QQC2.SpinBox {
            id: repeatsSpin

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Ring repeats (0 = until max time):")
            from: 0
            to: 1000
            editable: true
            onActiveFocusChanged: {
                if (!activeFocus) {
                    value = valueFromText(repeatsSpin.editText, locale)
                }
            }
        }

        QQC2.SpinBox {
            id: maxRingSpin

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Max ring time (s):")
            from: 1
            to: 3600
            editable: true
            onActiveFocusChanged: {
                if (!activeFocus) {
                    value = valueFromText(maxRingSpin.editText, locale)
                }
            }
        }

        QQC2.CheckBox {
            id: fadeBox

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Fade-in:")
            text: Timers.tr(page.cfg_language, "Fade-in:")
        }

        QQC2.SpinBox {
            id: fadeSecsSpin

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Fade-in ramp (s):")
            from: 0
            to: 60
            editable: true
            onActiveFocusChanged: {
                if (!activeFocus) {
                    value = valueFromText(fadeSecsSpin.editText, locale)
                }
            }
        }

        QQC2.ComboBox {
            id: missedCombo

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Missed events:")
            model: [
                Timers.tr(page.cfg_language, "Immediately"),
                Timers.tr(page.cfg_language, "Within limit"),
                Timers.tr(page.cfg_language, "Silent")
            ]
        }

        QQC2.SpinBox {
            id: missedLimitSpin

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Missed limit (min):")
            from: 0
            to: 100000
            editable: true
            onActiveFocusChanged: {
                if (!activeFocus) {
                    value = valueFromText(missedLimitSpin.editText, locale)
                }
            }
        }

        QQC2.ComboBox {
            id: notifLangCombo

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Notification language:")
            model: ["English", "Polski"]
        }

        RowLayout {
            Kirigami.FormData.label: ""

            QQC2.Button {
                text: Timers.tr(page.cfg_language, "Save sound settings")
                icon.name: "document-save"
                icon.width: Kirigami.Units.iconSizes.smallMedium
                icon.height: Kirigami.Units.iconSizes.smallMedium
                onClicked: page.saveSoundSettings()
            }

            QQC2.Label {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                opacity: 0.85
                text: page.soundsStatus
            }
        }

        RowLayout {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: ""

            spacing: Kirigami.Units.largeSpacing

            QQC2.Label {
                text: Timers.tr(page.cfg_language, "Quick timers")
                font.bold: true
            }

            Kirigami.Separator {
                Layout.fillWidth: true
            }
        }

        RowLayout {
            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Preset name:")

            QQC2.TextField {
                id: presetNameField
                Layout.fillWidth: true
                placeholderText: Timers.tr(page.cfg_language, "Name (optional)")
            }

            QQC2.SpinBox {
                id: presetValueSpin
                from: 1
                to: 999
                editable: true
                value: 5
                onActiveFocusChanged: {
                    if (!activeFocus) {
                        value = valueFromText(presetValueSpin.editText, locale)
                    }
                }
            }

            QQC2.ComboBox {
                id: presetUnitCombo
                model: ["s", "min", "h"]
                currentIndex: 1
                implicitWidth: Kirigami.Units.gridUnit * 3.4
            }
        }

        RowLayout {
            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Sound:")

            QQC2.ComboBox {
                id: presetSoundCombo
                Layout.fillWidth: true
                editable: true
                model: page.soundNames
            }

            QQC2.CheckBox {
                id: presetEnabledBox
                text: Timers.tr(page.cfg_language, "Enabled")
                checked: true
            }
        }

        RowLayout {
            Kirigami.FormData.label: ""

            QQC2.Button {
                text: page.editingPresetId.length > 0
                    ? Timers.tr(page.cfg_language, "Save preset")
                    : Timers.tr(page.cfg_language, "Add preset")
                icon.name: "list-add"
                icon.width: Kirigami.Units.iconSizes.smallMedium
                icon.height: Kirigami.Units.iconSizes.smallMedium
                onClicked: page.savePresetForm()
            }

            QQC2.Button {
                visible: page.editingPresetId.length > 0
                text: Timers.tr(page.cfg_language, "Cancel editing")
                icon.name: "dialog-cancel"
                icon.width: Kirigami.Units.iconSizes.smallMedium
                icon.height: Kirigami.Units.iconSizes.smallMedium
                onClicked: page.editingPresetId = ""
            }
        }

        ColumnLayout {
            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Presets:")

            Repeater {
                model: page.presetsList

                RowLayout {
                    required property var modelData
                    Layout.fillWidth: true
                    spacing: Kirigami.Units.smallSpacing

                    QQC2.CheckBox {
                        checked: modelData.enabled === true
                        onToggled: {
                            var enabled = checked;
                            page.api("PATCH", "/presets/" + modelData.id, { "enabled": enabled }, function () {
                                page.refreshBackendData();
                            }, function (message) {
                                page.dataStatus = message;
                            });
                        }
                        QQC2.ToolTip.visible: hovered
                        QQC2.ToolTip.text: Timers.tr(page.cfg_language, "Enabled")
                    }

                    QQC2.Label {
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                        text: (modelData.name && modelData.name.length > 0 ? modelData.name : Timers.formatRemaining(modelData.duration_seconds))
                    }

                    QQC2.Label {
                        opacity: 0.75
                        text: Timers.formatRemaining(modelData.duration_seconds)
                    }

                    QQC2.ToolButton {
                        icon.name: "go-up"
                        icon.width: Kirigami.Units.iconSizes.smallMedium
                        icon.height: Kirigami.Units.iconSizes.smallMedium
                        onClicked: page.movePreset(modelData.id, -1)
                    }

                    QQC2.ToolButton {
                        icon.name: "go-down"
                        icon.width: Kirigami.Units.iconSizes.smallMedium
                        icon.height: Kirigami.Units.iconSizes.smallMedium
                        onClicked: page.movePreset(modelData.id, 1)
                    }

                    QQC2.ToolButton {
                        icon.name: "document-edit"
                        icon.width: Kirigami.Units.iconSizes.smallMedium
                        icon.height: Kirigami.Units.iconSizes.smallMedium
                        onClicked: page.fillPresetForm(modelData)
                        QQC2.ToolTip.visible: hovered
                        QQC2.ToolTip.text: Timers.tr(page.cfg_language, "Edit timer")
                    }

                    QQC2.ToolButton {
                        icon.name: "edit-delete"
                        icon.width: Kirigami.Units.iconSizes.smallMedium
                        icon.height: Kirigami.Units.iconSizes.smallMedium
                        onClicked: {
                            page.api("DELETE", "/presets/" + modelData.id, null, function () {
                                page.refreshBackendData();
                            }, function (message) {
                                page.dataStatus = message;
                            });
                        }
                        QQC2.ToolTip.visible: hovered
                        QQC2.ToolTip.text: Timers.tr(page.cfg_language, "Delete")
                    }
                }
            }
        }

        RowLayout {
            Kirigami.FormData.isSection: true
            Kirigami.FormData.label: ""

            spacing: Kirigami.Units.largeSpacing

            QQC2.Label {
                text: Timers.tr(page.cfg_language, "Data")
                font.bold: true
            }

            Kirigami.Separator {
                Layout.fillWidth: true
            }
        }

        RowLayout {
            Kirigami.FormData.label: Timers.tr(page.cfg_language, "File:")

            QQC2.TextField {
                id: pathField
                Layout.fillWidth: true
                placeholderText: "~/timers-and-alarms-export.json"
            }

            QQC2.Button {
                text: Timers.tr(page.cfg_language, "Browse…")
                icon.name: "document-open"
                icon.width: Kirigami.Units.iconSizes.smallMedium
                icon.height: Kirigami.Units.iconSizes.smallMedium
                onClicked: {
                    fileDialog.fileMode = FileDialog.SaveFile;
                    fileDialog.open();
                }
            }
        }

        RowLayout {
            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Import mode:")

            QQC2.ComboBox {
                id: importModeCombo
                model: [
                    Timers.tr(page.cfg_language, "Replace"),
                    Timers.tr(page.cfg_language, "Merge")
                ]
                implicitWidth: Kirigami.Units.gridUnit * 7
            }

            QQC2.Button {
                text: Timers.tr(page.cfg_language, "Export")
                icon.name: "document-save"
                icon.width: Kirigami.Units.iconSizes.smallMedium
                icon.height: Kirigami.Units.iconSizes.smallMedium
                onClicked: page.exportToFile()
            }

            QQC2.Button {
                text: Timers.tr(page.cfg_language, "Import")
                icon.name: "document-open"
                icon.width: Kirigami.Units.iconSizes.smallMedium
                icon.height: Kirigami.Units.iconSizes.smallMedium
                onClicked: page.importFromFile()
            }
        }

        QQC2.Label {
            Kirigami.FormData.label: ""
            Layout.fillWidth: true
            visible: page.dataStatus.length > 0
            wrapMode: Text.WordWrap
            text: page.dataStatus
        }
    }

    FileDialog {
        id: fileDialog

        title: Timers.tr(page.cfg_language, "File:")
        nameFilters: ["JSON files (*.json)", "All files (*)"]
        onAccepted: {
            var chosen = String(fileDialog.selectedFile).replace(/^file:\/\//, "");
            pathField.text = decodeURIComponent(chosen);
        }
    }
}
