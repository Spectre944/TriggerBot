import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

RowLayout {
    property string name
    property string val
    property color valColor: palette.text
    Layout.fillWidth: true
    Label { text: name; color: "#8a90a0"; font.pixelSize: 12; Layout.fillWidth: true }
    Label { text: val; color: valColor; font.family: "monospace"; font.pixelSize: 12 }
}
