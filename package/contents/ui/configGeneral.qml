import QtQuick
import QtQuick.Controls as QQC2
import QtQuick.Layouts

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

    Component.onCompleted: {
        languageCombo.currentIndex = page.cfg_language === "pl" ? 1 : 0
        Timers.LANGUAGE = page.cfg_language
        page.settingsReady = true
    }

    Kirigami.FormLayout {
        Kirigami.Separator {
            Kirigami.FormData.label: Timers.tr(page.cfg_language, "General")
            Kirigami.FormData.isSection: true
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

        Kirigami.Separator {
            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Backend")
            Kirigami.FormData.isSection: true
        }

        QQC2.TextField {
            id: backendUrlField

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Backend address:")
            placeholderText: "http://127.0.0.1:8788"
        }

        QQC2.SpinBox {
            id: refreshSpin

            Kirigami.FormData.label: Timers.tr(page.cfg_language, "Reading refresh (s):")
            from: 1
            to: 60
            editable: true
            // Explicit id below: bare `editText` throws ReferenceError in
            // focus handlers on some Qt versions (learned the hard way in
            // the sibling project) and typed values would be lost.
            onActiveFocusChanged: {
                if (!activeFocus) {
                    value = valueFromText(refreshSpin.editText, locale)
                }
            }
        }
    }
}
