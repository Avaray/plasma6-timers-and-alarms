/*
    Tray icon: stopwatch glyph. Green while a timer is active, an alarm
    is set, or an alarm is ringing unacknowledged; theme color otherwise.
*/
import QtQuick
import QtQuick.Layouts

import org.kde.kirigami as Kirigami

import "../code/timers.js" as Timers

Item {
    id: compact

    property bool hasActive: false

    signal clicked()

    Layout.minimumWidth: Kirigami.Units.iconSizes.small
    Layout.minimumHeight: Kirigami.Units.iconSizes.small
    Layout.preferredWidth: Kirigami.Units.iconSizes.medium
    Layout.preferredHeight: Kirigami.Units.iconSizes.medium

    Kirigami.Icon {
        anchors.fill: parent
        // Shipped stopwatch icon (game-icons, CC BY 3.0): monochrome mask
        // tinted by the theme like the other tray icons.
        source: Qt.resolvedUrl("../icons/io.github.avaray.timersandalarms.svg")
        isMask: true
        // Green while anything is active (like the energy monitor's bars);
        // theme text color otherwise, matching the other tray icons.
        color: compact.hasActive ? Timers.COLOR_SUCCESS : Kirigami.Theme.textColor
    }

    MouseArea {
        anchors.fill: parent
        onClicked: compact.clicked()
    }
}
