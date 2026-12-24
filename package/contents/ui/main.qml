/*
    Timers and Alarms: Plasma 6 widget (skeleton).

    The widget is only an interface: timers, alarms and all decisions live
    in the backend service (docs/PROJECT.md). This skeleton only proves
    that the plasmoid loads in the tray and in plasmoidviewer; the real
    popup (quick timers, lists, editors) arrives in later stages.
*/
import QtQuick

import org.kde.plasma.plasmoid
import org.kde.plasma.core as PlasmaCore
import org.kde.kirigami as Kirigami

PlasmoidItem {
    id: root

    Plasmoid.icon: "alarmclock"
    Plasmoid.status: PlasmaCore.Types.ActiveStatus

    toolTipMainText: i18n("Timers and Alarms")
    toolTipSubText: i18n("No timers or alarms yet")

    preferredRepresentation: Plasmoid.formFactor === PlasmaCore.Types.Planar ? fullRepresentation : null

    compactRepresentation: Kirigami.Icon {
        source: "alarmclock"
        active: true
    }

    fullRepresentation: Item {
        Kirigami.PlaceholderMessage {
            anchors.centerIn: parent
            width: parent.width - Kirigami.Units.largeSpacing * 2
            icon.name: "alarmclock"
            text: i18n("Timers and Alarms")
            explanation: i18n("Under development — the backend service and timer lists are being built (docs/PROJECT.md, Roadmap).")
        }
    }
}
