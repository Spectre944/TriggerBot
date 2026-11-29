// Настройки MotionDetector. settings — объект src.qt_detector.DetectorSettings
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    required property var settings
    spacing: 6

    RowLayout {
        Layout.fillWidth: true
        SectionLabel { text: "Детектор"; Layout.fillWidth: true }
        Button { text: "По умолчанию"; flat: true; onClicked: root.settings.resetDefaults() }
    }
    SettingSlider {
        label: "Чувствительность"
        hint: "Выше — реагирует на более слабое изменение яркости пикселя (порог сейчас: " + root.settings.pixelThreshold + ")"
        value: root.settings.sensitivity; from: 0; to: 100
        onMoved: (v) => root.settings.sensitivity = v
    }
    SettingSlider {
        label: "Радиус зоны прицела"; suffix: " px"
        hint: "Квадрат (2r+1) в центре области, в котором ищем движение"
        value: root.settings.zoneRadius; from: 1; to: 40
        onMoved: (v) => root.settings.zoneRadius = v
    }
    SettingSlider {
        label: "Мин. площадь в зоне"; suffix: " %"
        hint: "Сколько пикселей зоны должно измениться, чтобы считать это движением"
        value: root.settings.minArea * 100; from: 1; to: 100
        onMoved: (v) => root.settings.minArea = v / 100
    }
    SettingSlider {
        label: "Подтверждение"; suffix: " кадр."
        hint: "Сколько кадров подряд должно быть движение — фильтр одиночных вспышек"
        value: root.settings.confirmFrames; from: 1; to: 10
        onMoved: (v) => root.settings.confirmFrames = v
    }
    SettingSlider {
        label: "Задержка выстрела"; suffix: " мс"
        hint: "Пауза между обнаружением и выстрелом"
        value: root.settings.fireDelayMs; from: 0; to: 500; stepSize: 5
        onMoved: (v) => root.settings.fireDelayMs = v
    }
    SettingSlider {
        label: "Кулдаун"; suffix: " мс"
        hint: "Минимальный интервал между выстрелами"
        value: root.settings.cooldownMs; from: 0; to: 2000; stepSize: 10
        onMoved: (v) => root.settings.cooldownMs = v
    }
    CheckBox {
        text: "Ждать покоя в зоне после выстрела"
        checked: root.settings.rearmOnCalm
        onToggled: root.settings.rearmOnCalm = checked
    }
    RowLayout {
        Label { text: "Уменьшение кадра"; color: "#8a90a0"; font.pixelSize: 12; Layout.fillWidth: true }
        ComboBox {
            model: ["1×", "2×", "4×"]
            currentIndex: [1, 2, 4].indexOf(root.settings.downscale)
            onActivated: (i) => root.settings.downscale = [1, 2, 4][i]
            implicitWidth: 80
        }
    }

    Divider {}
    SectionLabel { text: "Движение камеры" }
    CheckBox {
        text: "Компенсировать сдвиг камеры"
        checked: root.settings.compensateCamera
        onToggled: root.settings.compensateCamera = checked
        ToolTip.visible: hovered
        ToolTip.delay: 600
        ToolTip.text: "Фазовая корреляция: находит, насколько сдвинулся весь кадр, и вычитает этот сдвиг"
    }
    CheckBox {
        text: "Игнорировать, если меняется всё вокруг"
        checked: root.settings.ignoreCamera
        onToggled: root.settings.ignoreCamera = checked
    }
    SettingSlider {
        label: "Порог «меняется всё»"; suffix: " %"
        enabled: root.settings.ignoreCamera
        value: root.settings.cameraLimit * 100; from: 1; to: 100
        onMoved: (v) => root.settings.cameraLimit = v / 100
    }
}
