.pragma library

/*
    Widget-side presentation logic: translations, remaining-time and
    next-alarm formatting, list row building/sorting. Pure functions with
    no QML or Plasma dependencies, so they can be tested outside Plasma
    (widget/tests/test_timers_js.py).

    Firing decisions always stay in the backend; this file only formats
    what the backend already computed (ends_at, next_at).
*/

var LANGUAGE = "en";

var STRINGS_PL = {
    "Add alarm": "Dodaj alarm",
    "Add timer": "Dodaj timer",
    "Alarms": "Alarmy",
    "Alarms (%1)": "Alarmy (%1)",
    "Alarm": "Alarm",
    "Active timers: %1": "Aktywne timery: %1",
    "Active alarms: %1": "Aktywne alarmy: %1",
    "Backend address:": "Adres backendu:",
    "Backend does not respond": "Backend nie odpowiada",
    "Backend error (HTTP %1)": "Błąd backendu (HTTP %1)",
    "Backend offline": "Backend offline",
    "Backend": "Backend",
    "General": "Ogólne",
    "Daily": "Codziennie",
    "Delete": "Usuń",
    "Delete all": "Usuń wszystkie",
    "Delete all timers": "Usuń wszystkie timery",
    "Delete all alarms": "Usuń wszystkie alarmy",
    "Are you sure you want to delete all timers?": "Czy na pewno chcesz usunąć wszystkie timery?",
    "Are you sure you want to delete all alarms?": "Czy na pewno chcesz usunąć wszystkie alarmy?",
    "Duration:": "Czas trwania:",
    "Repeat:": "Powtarzanie:",
    "Sound:": "Dźwięk:",
    "Time (HH:MM):": "Godzina (GG:MM):",
    "Disable": "Wyłącz",
    "Disabled": "Wyłączony",
    "Done": "Zakończony",
    "Enable": "Włącz",
    "HH:MM": "GG:MM",
    "Invalid backend response": "Nieprawidłowa odpowiedź backendu",
    "in %1": "za %1",
    "Invalid time, expected HH:MM": "Nieprawidłowa godzina, oczekiwano GG:MM",
    "Invalid time, expected HH:MM or HH": "Nieprawidłowa godzina, oczekiwano GG:MM lub GG",
    "Language:": "Język:",
    "Name (optional)": "Nazwa (opcjonalnie)",
    "Next alarm: %1 — %2": "Najbliższy alarm: %1 — %2",
    "Next timer: %1 — %2": "Najbliższy timer: %1 — %2",
    "No alarms yet": "Brak alarmów",
    "No timers yet": "Brak timerów",
    "Once": "Jednorazowo",
    "Paused": "Wstrzymany",
    "Reading refresh (s):": "Odświeżanie odczytów (s):",
    "Refresh data": "Odśwież dane",
    "Repeat": "Powtarzanie",
    "Retry": "Spróbuj ponownie",
    "Resume": "Wznów",
    "Ringing": "Dzwoni",
    "Add 1 min": "Dodaj 1 min",
    "Add 5 min": "Dodaj 5 min",
    "Add 10 min": "Dodaj 10 min",
    "Subtract 1 min": "Odejmij 1 min",
    "Subtract 5 min": "Odejmij 5 min",
    "Subtract 10 min": "Odejmij 10 min",
    "Add to favorites": "Dodaj do ulubionych",
    "Remove from favorites": "Usuń z ulubionych",
    "Custom": "Własne",
    "Date (YYYY-MM-DD, optional)": "Data (RRRR-MM-DD, opcjonalnie)",
    "Duplicate": "Duplikuj",
    "Edit alarm": "Edytuj alarm",
    "Edit timer": "Edytuj timer",
    "Enabled": "Włączony",
    "Acknowledge": "Potwierdź",
    "Details": "Szczegóły",
    "Duration": "Czas trwania",
    "Ends at": "Kończy się o",
    "Favorite": "Ulubione",
    "Next firing": "Następne uruchomienie",
    "No": "Nie",
    "Remaining": "Pozostało",
    "Status": "Status",
    "Switch between timers and alarms": "Przełącz między timerami a alarmami",
    "Timezone": "Strefa czasowa",
    "Yes": "Tak",
    "Mon": "Pon",
    "Save": "Zapisz",
    "Sound": "Dźwięk",
    "Test": "Test",
    "Tue": "Wt",
    "Wed": "Śr",
    "Thu": "Czw",
    "Fri": "Pt",
    "Sat": "Sob",
    "Sun": "Nd",
    "Running": "Działa",
    "Settings": "Ustawienia",
    "Stop ringing": "Przestań dzwonić",
    "Time (HH:MM)": "Godzina (GG:MM)",
    "Timers": "Timery",
    "Timers (%1)": "Timery (%1)",
    "Timers and Alarms": "Timery i alarmy",
    "Timed out waiting for backend": "Przekroczono czas oczekiwania na backend",
    "Add preset": "Dodaj preset",
    "Browse…": "Przeglądaj…",
    "Cancel editing": "Anuluj edycję",
    "Data": "Dane",
    "Default alarm sound:": "Domyślny dźwięk alarmu:",
    "Default timer sound:": "Domyślny dźwięk timera:",
    "Export": "Eksportuj",
    "Exported to %1": "Wyeksportowano do %1",
    "Fade-in:": "Łagodny start:",
    "Application sounds:": "Dźwięki aplikacji:",
    "Fade-in ramp (s):": "Czas rampy (s):",
    "File:": "Plik:",
    "Immediately": "Natychmiast",
    "Import": "Importuj",
    "Import mode:": "Tryb importu:",
    "Imported (%1)": "Zaimportowano (%1)",
    "Max ring time (s):": "Maks. czas dzwonienia (s):",
    "Merge": "Połącz",
    "Missed events:": "Pominięte zdarzenia:",
    "Missed limit (min):": "Limit pominięcia (min):",
    "Notification language:": "Język powiadomień:",
    "Preset name:": "Nazwa presetu:",
    "Presets:": "Presety:",
    "Quick timers": "Szybkie timery",
    "Replace": "Zastąp",
    "Ring repeats (0 = until max time):": "Powtórzenia dzwonka (0 = do maks. czasu):",
    "Save preset": "Zapisz preset",
    "Save sound settings": "Zapisz ustawienia dźwięku",
    "Silent": "Cicho",
    "Sounds": "Dźwięki",
    "Volume (%):": "Głośność (%):",
    "Within limit": "W limicie czasu",
    "Saved": "Zapisano",
    "Weekdays": "W dni robocze",
    "Weekends": "W weekendy",
    "s": "s",
    "min": "min",
    "h": "h"
};

function _lang(lang) {
    return lang ? lang : LANGUAGE;
}

function tr(lang, text) {
    var useLang = _lang(lang);
    var template = text;
    if (useLang === "pl" && STRINGS_PL.hasOwnProperty(text)) {
        template = STRINGS_PL[text];
    }
    var result = template;
    for (var i = 1; i < arguments.length; ++i) {
        // arguments[0] is the language, arguments[1] the source text,
        // so placeholder %i takes arguments[i + 1].
        result = result.replace("%" + i, String(arguments[i + 1]));
    }
    return result;
}

function isNumber(value) {
    return typeof value === "number" && isFinite(value);
}

function pad2(value) {
    return ("0" + value).slice(-2);
}

// The three basic status colors used across the widget UI. Single source
// of truth: QML references these names instead of repeating hex values.
//   COLOR_SUCCESS - active/running/enabled (green)
//   COLOR_WARNING - paused (yellow)
//   COLOR_ERROR   - ringing (red)
var COLOR_SUCCESS = "#6EE06E";
var COLOR_WARNING = "#E6C229";
var COLOR_ERROR = "#EE5B5B";

// Seconds -> "MM:SS" under an hour, "H:MM:SS" above. Negative/missing -> "--:--".
function formatRemaining(seconds) {
    if (!isNumber(seconds)) {
        return "--:--";
    }
    var total = Math.max(0, Math.floor(seconds));
    var hours = Math.floor(total / 3600);
    var minutes = Math.floor((total % 3600) / 60);
    var secs = total % 60;
    if (hours > 0) {
        return hours + ":" + pad2(minutes) + ":" + pad2(secs);
    }
    return pad2(minutes) + ":" + pad2(secs);
}

// Epoch seconds -> local "HH:MM" for today, "DD.MM HH:MM" otherwise.
function formatClock(epochSeconds, nowSeconds) {
    if (!isNumber(epochSeconds)) {
        return "--:--";
    }
    var date = new Date(epochSeconds * 1000);
    var now = isNumber(nowSeconds) ? new Date(nowSeconds * 1000) : new Date();
    var time = pad2(date.getHours()) + ":" + pad2(date.getMinutes());
    var sameDay = date.getFullYear() === now.getFullYear()
        && date.getMonth() === now.getMonth()
        && date.getDate() === now.getDate();
    if (sameDay) {
        return time;
    }
    return pad2(date.getDate()) + "." + pad2(date.getMonth() + 1) + " " + time;
}

// Alarm time input -> normalized "HH:MM", or null when invalid.
// A bare hour means the full hour ("12" -> "12:00"); "24"/"24:00" is
// midnight ("00:00"). Mirrors the backend's normalize_time.
function normalizeAlarmTime(value) {
    if (typeof value !== "string") {
        return null;
    }
    var match = /^\s*(\d{1,2})(?::(\d{1,2}))?\s*$/.exec(value);
    if (!match) {
        return null;
    }
    var hour = parseInt(match[1], 10);
    var minute = match[2] !== undefined ? parseInt(match[2], 10) : 0;
    if (hour === 24 && minute === 0) {
        hour = 0;
    }
    if (!(hour >= 0 && hour <= 23 && minute >= 0 && minute <= 59)) {
        return null;
    }
    return pad2(hour) + ":" + pad2(minute);
}

function timerRemaining(timer, nowSeconds) {
    if (!timer) {
        return null;
    }
    if (timer.status === "running" && isNumber(timer.ends_at)) {
        return Math.max(0, timer.ends_at - nowSeconds);
    }
    if (timer.status === "paused" && isNumber(timer.remaining_seconds)) {
        return timer.remaining_seconds;
    }
    if (timer.status === "ringing") {
        return 0;
    }
    return null;
}

var TIMER_STATUS_ORDER = { running: 0, paused: 1, ringing: 2, done: 3, disabled: 4 };

// Timers enriched with display fields, sorted: running first (soonest
// deadline first), then the rest by remaining time. The widget calls
// this WITHOUT nowSeconds so the row model does not rebuild every
// second (that destroyed delegate items and reset scroll position);
// delegates compute the live countdown from full.nowSeconds instead
// (remainingSecondsRaw + endsAt). Passing nowSeconds still fills
// remainingSeconds directly (used by tests).
function buildTimerRows(timers, nowSeconds) {
    if (!Array.isArray(timers)) {
        return [];
    }
    var rows = timers.map(function (timer) {
        return {
            id: timer.id,
            name: timer.name || "",
            status: timer.status,
            sound: timer.sound || "",
            icon: timer.icon || "",
            remainingSeconds: isNumber(nowSeconds) ? timerRemaining(timer, nowSeconds) : null,
            remainingSecondsRaw: isNumber(timer.remaining_seconds) ? timer.remaining_seconds : null,
            durationSeconds: timer.duration_seconds || 0,
            favorite: timer.favorite === true,
            group: (timer.status === "done" || timer.status === "disabled") ? "done" : "active",
            endsAt: isNumber(timer.ends_at) ? timer.ends_at : null
        };
    });
    rows.sort(function (a, b) {
        var oa = TIMER_STATUS_ORDER.hasOwnProperty(a.status) ? TIMER_STATUS_ORDER[a.status] : 5;
        var ob = TIMER_STATUS_ORDER.hasOwnProperty(b.status) ? TIMER_STATUS_ORDER[b.status] : 5;
        if (oa !== ob) {
            return oa - ob;
        }
        var ka = a.endsAt !== null ? a.endsAt : (a.remainingSecondsRaw !== null ? a.remainingSecondsRaw : (a.remainingSeconds !== null ? a.remainingSeconds : Infinity));
        var kb = b.endsAt !== null ? b.endsAt : (b.remainingSecondsRaw !== null ? b.remainingSecondsRaw : (b.remainingSeconds !== null ? b.remainingSeconds : Infinity));
        return ka - kb;
    });
    return rows;
}

// Alarms enriched with display fields, sorted: enabled by next firing
// first, disabled last.
function buildAlarmRows(alarms) {
    if (!Array.isArray(alarms)) {
        return [];
    }
    var rows = alarms.map(function (alarm) {
        return {
            id: alarm.id,
            name: alarm.name || "",
            time: alarm.time || "",
            date: alarm.date || null,
            repeat: alarm.repeat || "once",
            weekdays: alarm.weekdays || [],
            enabled: alarm.enabled === true,
            favorite: alarm.favorite === true,
            ringing: alarm.ringing === true,
            group: (alarm.enabled === true || alarm.ringing === true) ? "active" : "done",
            nextAt: isNumber(alarm.next_at) ? alarm.next_at : null,
            timezone: alarm.timezone || "local",
            sound: alarm.sound || "",
            icon: alarm.icon || ""
        };
    });
    rows.sort(function (a, b) {
        if (a.enabled !== b.enabled) {
            return a.enabled ? -1 : 1;
        }
        var ka = a.nextAt !== null ? a.nextAt : Infinity;
        var kb = b.nextAt !== null ? b.nextAt : Infinity;
        return ka - kb;
    });
    return rows;
}

// Enabled presets in display order (for the quick-timer chips row).
function enabledPresets(presets) {
    if (!Array.isArray(presets)) {
        return [];
    }
    return presets.filter(function (p) { return p.enabled === true; })
        .sort(function (a, b) { return (a.order || 0) - (b.order || 0); });
}

// Green tray icon state: any active timer, any enabled alarm, or an
// alarm ringing unacknowledged (a fired one-shot alarm is disabled but
// stays ringing until acknowledged).
function hasActiveSummary(summary) {
    if (!summary) {
        return false;
    }
    return (summary.active_timers || 0) > 0
        || (summary.active_alarms || 0) > 0
        || (summary.ringing_alarms || 0) > 0;
}

// Number of rows in the "active" group (running/paused/ringing timers,
// enabled or ringing alarms); shown on the tab buttons.
function countActiveRows(rows) {
    if (!Array.isArray(rows)) {
        return 0;
    }
    var count = 0;
    for (var i = 0; i < rows.length; ++i) {
        if (rows[i].group === "active") {
            count++;
        }
    }
    return count;
}

// Longest string by character count (column probes measure its pixel
// width with TextMetrics to size list columns to the widest entry).
function longestText(texts) {
    var longest = "";
    if (Array.isArray(texts)) {
        for (var i = 0; i < texts.length; ++i) {
            if (String(texts[i]).length > longest.length) {
                longest = String(texts[i]);
            }
        }
    }
    return longest;
}

function presetLabel(preset) {
    if (preset.name) {
        return preset.name;
    }
    return formatRemaining(preset.duration_seconds);
}

function statusLabel(lang, status) {
    switch (status) {
    case "running": return tr(lang, "Running");
    case "paused": return tr(lang, "Paused");
    case "ringing": return tr(lang, "Ringing");
    case "done": return tr(lang, "Done");
    case "disabled": return tr(lang, "Disabled");
    default: return status || "";
    }
}
