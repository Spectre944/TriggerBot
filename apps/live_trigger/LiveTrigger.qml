import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import QtQuick.Window
import "../common/qml"

ApplicationWindow {
    id: win
    width: 1280
    height: 860
    visible: true
    title: "Live Trigger — захват экрана и клик по движению"
    color: "#121419"

    palette.window: "#121419"
    palette.base: "#1d2027"
    palette.button: "#262a33"
    palette.text: "#e6e8ee"
    palette.buttonText: "#e6e8ee"
    palette.windowText: "#e6e8ee"
    palette.highlight: "#4c8dff"

    readonly property color panel: "#1a1d23"
    readonly property color muted: "#8a90a0"
    readonly property color okColor: "#3ddc84"
    readonly property color badColor: "#ff5a5a"
    readonly property color warnColor: "#ffc23d"
    readonly property color armColor: "#e5484d"

    onClosing: backend.stop()

    // ================================================================ рамка на экране
    // Рисуется СНАРУЖИ области захвата (на 3 px), поэтому сама в захват не попадает.
    // Мышь проходит сквозь неё (WindowTransparentForInput).
    Window {
        id: overlay
        visible: backend.showOverlay && backend.regionOk
        flags: Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool
               | Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus
        color: "transparent"
        readonly property int pad: 3
        x: backend.overlayX - pad
        y: backend.overlayY - pad
        width: backend.overlayW + 2 * pad
        height: backend.overlayH + 2 * pad

        Rectangle {
            id: overlayFrame
            anchors.fill: parent
            color: "transparent"
            border.width: 2
            border.color: !backend.running ? "#4c8dff" : (backend.armed ? win.armColor : win.okColor)
            Rectangle {   // вспышка при клике
                id: overlayFlash
                anchors.fill: parent
                color: "transparent"
                border.width: 3
                border.color: "white"
                opacity: 0
            }
        }
        NumberAnimation { id: overlayFlashAnim; target: overlayFlash; property: "opacity"; from: 1; to: 0; duration: 250 }
    }

    Connections {
        target: backend
        function onClicked() {
            overlayFlashAnim.restart()
            clickFlashAnim.restart()
        }
    }

    // ================================================================ верхняя панель
    header: ToolBar {
        background: Rectangle { color: "#171a20" }
        implicitHeight: 64
        RowLayout {
            anchors.fill: parent
            anchors.leftMargin: 12
            anchors.rightMargin: 12
            spacing: 10

            ColumnLayout {
                spacing: 2
                Layout.fillWidth: true
                RowLayout {
                    Label { text: "Область"; color: win.muted }
                    TextField {
                        id: regionField
                        Layout.fillWidth: true
                        text: backend.regionText
                        placeholderText: "100,200,400,300  ·  400x300+100+200  ·  100,200-500,500  ·  center 200x200"
                        font.family: "monospace"
                        onTextEdited: backend.regionText = text
                        onAccepted: backend.start()
                        color: backend.regionOk ? palette.text : win.badColor
                    }
                }
                Label {
                    Layout.leftMargin: 60
                    text: (backend.regionOk ? "✓ " : "✗ ") + backend.regionInfo
                          + "    экран " + backend.screenW + "×" + backend.screenH
                    color: backend.regionOk ? win.muted : win.badColor
                    font.pixelSize: 11
                    elide: Text.ElideRight
                    Layout.fillWidth: true
                }
            }

            Label { text: "FPS"; color: win.muted }
            SpinBox {
                from: 10; to: 240; editable: true
                value: backend.captureFps
                onValueModified: backend.captureFps = value
                implicitWidth: 100
            }
            ComboBox {
                model: backend.screenCapture ? ["screen", "demo"] : ["demo"]
                currentIndex: Math.max(0, model.indexOf(backend.sourceKind))
                onActivated: backend.sourceKind = currentText
                implicitWidth: 100
                ToolTip.visible: hovered
                ToolTip.text: "screen — захват экрана через wincam, demo — синтетическая картинка"
            }
            Button {
                text: backend.running ? "Перезапустить" : "▶ Старт"
                highlighted: !backend.running
                enabled: backend.regionOk
                onClicked: backend.start()
            }
            Button {
                text: "■ Стоп"
                enabled: backend.running
                onClicked: backend.stop()
            }
        }
    }

    RowLayout {
        anchors.fill: parent
        anchors.margins: 10
        spacing: 10

        // ============================================================ левая часть
        ColumnLayout {
            Layout.fillWidth: true
            Layout.fillHeight: true
            spacing: 10

            // ---- взвод
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 96
                radius: 6
                color: backend.armed ? win.armColor : win.panel
                Behavior on color { ColorAnimation { duration: 120 } }

                Rectangle {
                    id: clickFlash
                    anchors.fill: parent
                    radius: 6
                    color: "white"
                    opacity: 0
                    NumberAnimation on opacity { id: clickFlashAnim; running: false; from: 0.6; to: 0; duration: 250 }
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 14
                    spacing: 18

                    Button {
                        Layout.preferredWidth: 190
                        Layout.fillHeight: true
                        enabled: backend.running
                        text: backend.armed ? "ВКЛЮЧЁН" : "ВЫКЛЮЧЕН"
                        font.pixelSize: 20
                        font.bold: true
                        onClicked: backend.toggleArmed()
                    }

                    ColumnLayout {
                        spacing: 4
                        Layout.fillWidth: true
                        Label {
                            text: !backend.running ? "Нажми «Старт», затем включи клавишей в игре"
                                : backend.armMode === "toggle"
                                  ? backend.hotkey.toUpperCase() + " — включить / выключить (работает и в игре)"
                                  : "Кликает, пока зажата " + backend.hotkey.toUpperCase()
                            font.pixelSize: 15
                            font.bold: true
                            color: backend.armed ? "white" : palette.text
                        }
                        Label {
                            text: backend.dryRun ? "Режим dry-run: клики только считаются, мышь не нажимается"
                                                 : "Мышь: " + backend.backendName + ", кнопка " + ({ left: "ЛКМ", right: "ПКМ", middle: "средняя" })[backend.button]
                                                   + ", удержание " + backend.holdMs.toFixed(0) + " мс"
                            color: backend.armed ? "white" : (backend.dryRun ? win.warnColor : win.muted)
                            font.pixelSize: 12
                        }
                        Label {
                            visible: backend.mouseErrors > 0
                            text: "Ошибок отправки: " + backend.mouseErrors + " — " + backend.mouseLastError
                            color: backend.armed ? "white" : win.badColor
                            font.pixelSize: 12
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                    }

                    ColumnLayout {
                        spacing: 0
                        Label {
                            Layout.alignment: Qt.AlignHCenter
                            text: backend.clicks
                            font.pixelSize: 40
                            font.bold: true
                            color: backend.armed ? "white" : palette.text
                        }
                        Label {
                            Layout.alignment: Qt.AlignHCenter
                            text: "кликов · " + backend.fires + " срабат."
                            color: backend.armed ? "white" : win.muted
                            font.pixelSize: 11
                        }
                    }
                }
            }

            // ---- что видим
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 10

                Repeater {
                    model: [
                        { key: "live", title: "Захват" },
                        { key: "mask", title: "Маска изменений" }
                    ]
                    delegate: Rectangle {
                        required property var modelData
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        color: win.panel
                        radius: 6
                        clip: true

                        Label {
                            text: modelData.title
                            color: win.muted
                            font.pixelSize: 12
                            anchors { left: parent.left; top: parent.top; margins: 8 }
                        }
                        Image {
                            id: img
                            anchors { fill: parent; margins: 8; topMargin: 26 }
                            fillMode: Image.PreserveAspectFit
                            smooth: false
                            cache: false
                            source: backend.frameId > 0 ? "image://frames/" + modelData.key + "/" + backend.frameId : ""

                            Rectangle {   // зона прицела
                                visible: backend.frameId > 0
                                readonly property real k: img.paintedWidth / Math.max(1, backend.regionW)
                                readonly property int zr: backend.settings.zoneRadius
                                x: (img.width - img.paintedWidth) / 2 + (Math.floor(backend.regionW / 2) - zr) * k
                                y: (img.height - img.paintedHeight) / 2 + (Math.floor(backend.regionH / 2) - zr) * k
                                width: (2 * zr + 1) * k
                                height: width
                                color: "transparent"
                                border.color: win.warnColor
                            }
                        }
                        Label {
                            anchors.centerIn: parent
                            visible: backend.frameId === 0
                            text: "Нет кадров"
                            color: win.muted
                        }
                    }
                }
            }

            // ---- журнал + статистика
            Rectangle {
                Layout.fillWidth: true
                Layout.preferredHeight: 170
                color: win.panel
                radius: 6
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 16
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        spacing: 2
                        Label {
                            text: backend.error !== "" ? backend.error : backend.status
                            color: backend.error !== "" ? win.badColor : win.muted
                            font.pixelSize: 12
                            elide: Text.ElideRight
                            Layout.fillWidth: true
                        }
                        ListView {
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            clip: true
                            model: backend.log
                            delegate: Label {
                                required property string modelData
                                text: modelData
                                font.family: "monospace"
                                font.pixelSize: 12
                                color: modelData.indexOf("КЛИК") >= 0 ? win.armColor
                                     : modelData.indexOf("ОШИБКА") >= 0 ? win.badColor
                                     : modelData.indexOf("ВКЛЮЧЁН") >= 0 ? win.warnColor : win.muted
                            }
                        }
                    }
                    Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: "#2a2e38" }
                    ColumnLayout {
                        Layout.preferredWidth: 250
                        Layout.alignment: Qt.AlignTop
                        spacing: 3
                        Stat { name: "Состояние"; val: backend.stateName
                               valColor: backend.stateName === "задержка" ? win.warnColor : palette.text }
                        Stat { name: "Изменение в зоне"; val: backend.zonePct.toFixed(0) + " %"
                               valColor: backend.motion ? win.warnColor : palette.text }
                        Stat { name: "Изменение вокруг"; val: backend.ringPct.toFixed(1) + " %" }
                        Stat { name: "Сдвиг камеры"; val: backend.cameraShift }
                        Stat { name: "FPS захвата"; val: backend.fps.toFixed(0)
                               valColor: backend.running && backend.fps < backend.captureFps * 0.5 ? win.warnColor : palette.text }
                        Stat { name: "Обработка кадра"; val: backend.procMs.toFixed(2) + " мс" }
                    }
                }
            }
        }

        // ============================================================ настройки
        Rectangle {
            Layout.preferredWidth: 310
            Layout.maximumWidth: 310
            Layout.fillHeight: true
            color: win.panel
            radius: 6

            ScrollView {
                id: scroll
                anchors.fill: parent
                anchors.margins: 12
                contentWidth: availableWidth
                clip: true

                ColumnLayout {
                    width: scroll.availableWidth
                    spacing: 6

                    SectionLabel { text: "Включение" }
                    RowLayout {
                        Label { text: "Клавиша"; color: win.muted; font.pixelSize: 12; Layout.fillWidth: true }
                        TextField {
                            text: backend.hotkey
                            implicitWidth: 90
                            onEditingFinished: backend.hotkey = text
                            color: backend.hotkeyError === "" ? palette.text : win.badColor
                            ToolTip.visible: hovered
                            ToolTip.text: backend.hotkeyError !== "" ? backend.hotkeyError
                                          : "F1–F12, mouse4, mouse5, alt, shift, ctrl, буква или цифра"
                        }
                    }
                    RowLayout {
                        Label { text: "Режим"; color: win.muted; font.pixelSize: 12; Layout.fillWidth: true }
                        ComboBox {
                            model: [{ v: "toggle", t: "переключение" }, { v: "hold", t: "удержание" }]
                            textRole: "t"
                            valueRole: "v"
                            currentIndex: backend.armMode === "hold" ? 1 : 0
                            onActivated: backend.armMode = currentValue
                            implicitWidth: 150
                        }
                    }

                    Divider {}
                    SectionLabel { text: "Мышь" }
                    RowLayout {
                        Label { text: "Кнопка"; color: win.muted; font.pixelSize: 12; Layout.fillWidth: true }
                        ComboBox {
                            model: [{ v: "left", t: "ЛКМ" }, { v: "right", t: "ПКМ" }, { v: "middle", t: "средняя" }]
                            textRole: "t"
                            valueRole: "v"
                            currentIndex: ["left", "right", "middle"].indexOf(backend.button)
                            onActivated: backend.button = currentValue
                            implicitWidth: 110
                        }
                    }
                    SettingSlider {
                        label: "Удержание кнопки"; suffix: " мс"
                        hint: "Сколько держать нажатой. Слишком короткий клик игра может не заметить"
                        value: backend.holdMs; from: 1; to: 150
                        onMoved: (v) => backend.holdMs = v
                    }
                    SettingSlider {
                        label: "Не чаще, чем раз в"; suffix: " мс"
                        hint: "Ограничение частоты кликов поверх кулдауна детектора (0 — без ограничения)"
                        value: backend.minIntervalMs; from: 0; to: 1000; stepSize: 10
                        onMoved: (v) => backend.minIntervalMs = v
                    }
                    CheckBox {
                        text: "Dry-run (не нажимать, только считать)"
                        checked: backend.dryRun
                        onToggled: backend.dryRun = checked
                    }
                    Button {
                        Layout.fillWidth: true
                        text: backend.testCountdown > 0 ? "Клик через " + backend.testCountdown + " с…  (отмена)"
                                                        : "Тестовый клик через 3 с"
                        onClicked: backend.testCountdown > 0 ? backend.cancelTestClick() : backend.testClick(3)
                        ToolTip.visible: hovered
                        ToolTip.delay: 500
                        ToolTip.text: "Успей навести курсор / переключиться в игру — проверка, что клик доходит"
                    }

                    Divider {}
                    CheckBox {
                        text: "Рамка области на экране"
                        checked: backend.showOverlay
                        onToggled: backend.showOverlay = checked
                    }

                    Divider {}
                    DetectorSettings {
                        Layout.fillWidth: true
                        settings: backend.settings
                    }

                    Divider {}
                    Button {
                        Layout.fillWidth: true
                        flat: true
                        text: "Сохранить настройки"
                        onClicked: backend.saveConfig()
                        ToolTip.visible: hovered
                        ToolTip.text: "Сохраняются и автоматически при выходе"
                    }
                    Item { implicitHeight: 8 }
                }
            }
        }
    }
}
