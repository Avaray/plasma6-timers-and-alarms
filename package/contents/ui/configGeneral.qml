import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts

import org.kde.kirigami as Kirigami
import org.kde.kcmutils as KCMUtils

KCMUtils.SimpleKCM {
    id: page

    // Skeleton settings page. Real sections (Backend/Sounds/Quick timers/
    // Data) arrive with their stages; see docs/PROJECT.md, Widget UI.
    Kirigami.FormLayout {
        QQC2.Label {
            Kirigami.FormData.label: i18n("Status:")
            text: i18n("Under development")
        }
    }
}
