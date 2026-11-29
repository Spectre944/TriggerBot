import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: ss
    property string label
    property real value
    property real from: 0
    property real to: 100
    property real stepSize: 1
    property int decimals: 0
    property string suffix: ""
    property string hint: ""
    signal moved(real v)
    Layout.fillWidth: true
    spacing: 0
    RowLayout {
        Layout.fillWidth: true
        Label { text: ss.label; color: "#8a90a0"; font.pixelSize: 12; Layout.fillWidth: true }
        Label { text: ss.value.toFixed(ss.decimals) + ss.suffix; font.family: "monospace"; font.pixelSize: 12 }
    }
    Slider {
        Layout.fillWidth: true
        from: ss.from; to: ss.to; stepSize: ss.stepSize
        value: ss.value
        onMoved: ss.moved(value)
        ToolTip.visible: ss.hint !== "" && hovered
        ToolTip.text: ss.hint
        ToolTip.delay: 600
    }
}
