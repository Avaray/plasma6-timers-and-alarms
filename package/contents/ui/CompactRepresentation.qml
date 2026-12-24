/*
    Tray icon: alarm clock glyph. Full color/opacity while anything is
    active (running/paused timer or enabled alarm), dimmed otherwise.
    The author-supplied SVG replaces the theme icon in a later stage.
*/
import QtQuick
import QtQuick.Layouts

import org.kde.kirigami as Kirigami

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
        color: compact.hasActive ? "#6EE06E" : Kirigami.Theme.textColor
    }

    MouseArea {
        anchors.fill: parent
        onClicked: compact.clicked()
    }
}
