/*
    Timers and Alarms: Plasma 6 widget root (docs/PROJECT.md).

    The widget is only an interface: all state lives in the backend
    (local HTTP JSON API). This root polls /summary for the tray icon and
    tooltip, and /state while the popup is expanded.
*/
import QtQuick

import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.kirigami as Kirigami

import "../code/timers.js" as Timers

PlasmoidItem {
    id: root

    // Last successful GET /state and GET /summary payloads (or null).
    property var stateData: null
    property var soundNamesData: []
    property var summaryData: null
    property bool backendOnline: false
    property string backendError: ""
    // Epoch seconds of the last poll; drives countdown rendering.
    property real nowSeconds: Date.now() / 1000
    // Serialized last payloads: identical polls must not reassign
    // stateData/summaryData, or every binding downstream (timer/alarm
    // row models) rebuilds and the lists lose scroll position.
    property string _lastStateJson: ""
    property string _lastSummaryJson: ""

    readonly property string language: Plasmoid.configuration.language
    // Green tray icon: any active timer or enabled alarm (see
    // Timers.hasActiveSummary).
    readonly property bool hasActive: Timers.hasActiveSummary(root.summaryData)

    Plasmoid.icon: "io.github.avaray.timersandalarms"
    Plasmoid.status: PlasmaCore.Types.ActiveStatus

    toolTipMainText: Timers.tr(root.language, "Timers and Alarms")
    toolTipSubText: {
        if (!root.backendOnline) {
            return root.backendError.length > 0
                ? root.backendError
                : Timers.tr(root.language, "Backend offline")
        }
        if (!root.summaryData) {
            return "";
        }
        var lines = [];
        var nextTimer = root.summaryData.next_timer;
        if (nextTimer) {
            lines.push(Timers.tr(root.language, "Next timer: %1 — %2",
                                 nextTimer.name || Timers.tr(root.language, "Timers"),
                                 Timers.formatRemaining(nextTimer.remaining_seconds)));
        }
        var nextAlarm = root.summaryData.next_alarm;
        if (nextAlarm) {
            lines.push(Timers.tr(root.language, "Next alarm: %1 — %2",
                                 nextAlarm.name || Timers.tr(root.language, "Alarm"),
                                 Timers.formatClock(nextAlarm.at, root.nowSeconds)));
        }
        if (root.summaryData.active_timers > 0) {
            lines.push(Timers.tr(root.language, "Active timers: %1", root.summaryData.active_timers));
        }
        if (root.summaryData.active_alarms > 0) {
            lines.push(Timers.tr(root.language, "Active alarms: %1", root.summaryData.active_alarms));
        }
        return lines.join("\n");
    }

    switchWidth: Kirigami.Units.gridUnit * 24
    switchHeight: Kirigami.Units.gridUnit * 30
    preferredRepresentation: Plasmoid.formFactor === PlasmaCore.Types.Planar ? fullRepresentation : null

    compactRepresentation: CompactRepresentation {
        hasActive: root.hasActive
        onClicked: root.expanded = !root.expanded
    }

    fullRepresentation: FullRepresentation {
        id: fullRep
        stateData: root.stateData
        summaryData: root.summaryData
        online: root.backendOnline
        errorText: root.backendError
        nowSeconds: root.nowSeconds
        language: root.language
        soundNames: root.soundNamesData

        onRefreshRequested: root.refreshAll()
        onCreateTimerRequested: payload => root.postJson("/timers", payload, function () { root.refreshState(); root.refreshSummary(); })
        onCreateAlarmRequested: payload => root.postJson("/alarms", payload, function () { root.refreshState(); root.refreshSummary(); })
        onTimerActionRequested: (id, action, payload) => root.postJson("/timers/" + id + "/" + action, payload || {}, function () { root.refreshState(); root.refreshSummary(); })
        onAlarmActionRequested: (id, action, payload) => root.postJson("/alarms/" + id + "/" + action, payload || {}, function () { root.refreshState(); root.refreshSummary(); })
        onDeleteTimerRequested: id => root.deleteJson("/timers/" + id, function () { root.refreshState(); root.refreshSummary(); })
        onDeleteAlarmRequested: id => root.deleteJson("/alarms/" + id, function () { root.refreshState(); root.refreshSummary(); })
        onStartPresetRequested: id => root.postJson("/presets/" + id + "/start", {}, function () { root.refreshState(); root.refreshSummary(); })
        onTimerPatchRequested: (id, payload) => root.patchJson("/timers/" + id, payload, function () { root.refreshState(); root.refreshSummary(); })
        onAlarmPatchRequested: (id, payload) => root.patchJson("/alarms/" + id, payload, function () { root.refreshState(); root.refreshSummary(); })
        onDuplicateTimerRequested: id => root.postJson("/timers/" + id + "/duplicate", {}, function () { root.refreshState(); root.refreshSummary(); })
        onDuplicateAlarmRequested: id => root.postJson("/alarms/" + id + "/duplicate", {}, function () { root.refreshState(); root.refreshSummary(); })
        onSoundTestRequested: sound => root.postJson("/sound/test", { "sound": sound }, null)
    }

    // ---- HTTP communication ---------------------------------------------------

    function request(method, path, payload, onSuccess, onFailure) {
        var base = Plasmoid.configuration.backendUrl.replace(/\/+$/, "");
        var xhr = new XMLHttpRequest();
        var finished = false;
        xhr.timeout = 8000;
        xhr.ontimeout = function () {
            if (finished) {
                return;
            }
            finished = true;
            onFailure(Timers.tr(root.language, "Timed out waiting for backend"));
        };
        xhr.onreadystatechange = function () {
            if (xhr.readyState !== XMLHttpRequest.DONE || finished) {
                return;
            }
            finished = true;
            if (xhr.status !== 200 && xhr.status !== 201) {
                var message = xhr.status === 0
                    ? Timers.tr(root.language, "Backend does not respond")
                    : Timers.tr(root.language, "Backend error (HTTP %1)", xhr.status);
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
                    onFailure(Timers.tr(root.language, "Invalid backend response"));
                    return;
                }
            }
            onSuccess(data);
        };
        xhr.open(method, base + path);
        if (payload !== null && payload !== undefined) {
            xhr.setRequestHeader("Content-Type", "application/json");
            xhr.send(JSON.stringify(payload));
        } else {
            xhr.send();
        }
    }

    function postJson(path, payload, onSuccess) {
        request("POST", path, payload, function (data) {
            root.backendOnline = true;
            root.backendError = "";
            if (onSuccess) {
                onSuccess(data);
            }
        }, function (message) {
            root.backendOnline = false;
            root.backendError = message;
        });
    }

    function patchJson(path, payload, onSuccess) {
        request("PATCH", path, payload, function (data) {
            root.backendOnline = true;
            root.backendError = "";
            if (onSuccess) {
                onSuccess(data);
            }
        }, function (message) {
            root.backendOnline = false;
            root.backendError = message;
        });
    }

    function deleteJson(path, onSuccess) {
        request("DELETE", path, null, function (data) {
            root.backendOnline = true;
            root.backendError = "";
            if (onSuccess) {
                onSuccess(data);
            }
        }, function (message) {
            root.backendOnline = false;
            root.backendError = message;
        });
    }

    function refreshSummary() {
        root.nowSeconds = Date.now() / 1000;
        request("GET", "/summary", null, function (data) {
            var serialized = JSON.stringify(data);
            if (serialized !== root._lastSummaryJson) {
                root._lastSummaryJson = serialized;
                root.summaryData = data;
            }
            root.backendOnline = true;
            root.backendError = "";
        }, function (message) {
            root.backendOnline = false;
            root.backendError = message;
        });
    }

    function refreshState() {
        root.nowSeconds = Date.now() / 1000;
        request("GET", "/state", null, function (data) {
            var serialized = JSON.stringify(data ? data.state : null);
            if (serialized !== root._lastStateJson) {
                root._lastStateJson = serialized;
                root.stateData = data ? data.state : null;
            }
            root.backendOnline = true;
            root.backendError = "";
        }, function (message) {
            root.backendOnline = false;
            root.backendError = message;
        });
    }

    function refreshSounds() {
        request("GET", "/sounds", null, function (data) {
            root.soundNamesData = data && data.sounds ? data.sounds : [];
        }, function () {
            root.soundNamesData = [];
        });
    }

    function refreshAll() {
        refreshSummary();
        refreshState();
    }

    Timer {
        interval: Math.max(1, Plasmoid.configuration.refreshSeconds) * 1000
        running: true
        repeat: true
        onTriggered: root.refreshSummary()
    }

    Timer {
        interval: 1000
        running: root.expanded
        repeat: true
        // fullRep is undefined in tray mode (the representation object is
        // owned by the tray host), which made this throw every second and
        // froze the countdown; go through the PlasmoidItem property.
        onTriggered: {
            var rep = root.fullRepresentation;
            if (!rep || !rep.interactionActive) {
                root.refreshState();
            }
        }
    }

    onExpandedChanged: {
        if (root.expanded) {
            root.refreshState();
            root.refreshSummary();
            root.refreshSounds();
        }
    }

    Component.onCompleted: {
        Timers.LANGUAGE = root.language;
        root.refreshSummary();
        root.refreshSounds();
    }

    Connections {
        target: Plasmoid.configuration
        function onLanguageChanged() { Timers.LANGUAGE = root.language; }
    }
}
