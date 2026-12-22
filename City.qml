import QtQuick
import QtQuick3D
import QtQuick3D.Helpers

// One block per visible result. Order follows the grid; height follows file size.
View3D {
    id: city
    required property var rows      // ListModel shared with the grid
    required property var names
    required property var tones
    property string hot: ""
    property string tip: ""
    signal opened(int index)
    signal pointed(string fid)
    property bool moving: true
    property bool animate: true
    readonly property int cols: Math.max(3, Math.ceil(Math.sqrt(rows.count * 1.7)))
    readonly property int lines: Math.max(1, Math.ceil(rows.count / cols))
    readonly property real spacing: 46
    readonly property real span: Math.max(cols * spacing, lines * spacing * 1.5, 230)

    function tone(section) {
        return Qt.color(tones[Math.max(0, names.indexOf(section))])
    }

    environment: ExtendedSceneEnvironment {
        backgroundMode: SceneEnvironment.Transparent
        antialiasingMode: SceneEnvironment.MSAA
        antialiasingQuality: SceneEnvironment.High
        glowEnabled: true
        glowStrength: 1.15
        glowBloom: 0.35
        glowIntensity: 0.9
        glowHDRMinimumValue: 0.55
        glowQualityHigh: true
    }

    MouseArea {
        id: pointer
        anchors.fill: parent
        hoverEnabled: true
        property var hit: null
        cursorShape: hit ? Qt.PointingHandCursor : Qt.ArrowCursor
        function probe(x, y) {
            let found = city.pick(x, y).objectHit
            hit = found && found.fid ? found : null
            city.tip = hit ? hit.title : ""
            city.pointed(hit ? hit.fid : "")
        }
        onPositionChanged: mouse => probe(mouse.x, mouse.y)
        onExited: { hit = null; city.tip = ""; city.pointed("") }
        onClicked: mouse => { probe(mouse.x, mouse.y); if (hit) city.opened(hit.index) }
    }
    Rectangle {
        visible: city.tip !== ""
        x: Math.min(pointer.mouseX + 14, city.width - width - 6)
        y: Math.max(6, pointer.mouseY - height - 10)
        width: tipText.width + 18; height: 28; radius: 8
        color: "#e6101622"; border.color: "#334054"
        Text {
            id: tipText; anchors.centerIn: parent
            text: city.tip; color: "#f5f7fa"; font.pixelSize: 12; textFormat: Text.PlainText
            elide: Text.ElideMiddle; width: Math.min(implicitWidth, city.width * 0.6)
        }
    }

    PerspectiveCamera {
        position: Qt.vector3d(0, 400, 700)
        eulerRotation.x: -29
        fieldOfView: 38
    }
    DirectionalLight { eulerRotation.x: -52; eulerRotation.y: -28; brightness: 1.25 }
    DirectionalLight { eulerRotation.x: -18; eulerRotation.y: 150; brightness: 0.55; color: "#8b5cf6" }
    PointLight { position: Qt.vector3d(0, 160, 0); brightness: 0.7; color: "#00d9ff"; quadraticFade: 0.6 }

    Node {
        id: world
        scale: Qt.vector3d(560 / city.span, 560 / city.span, 560 / city.span)
        Behavior on scale { enabled: city.animate; Vector3dAnimation { duration: 650; easing.type: Easing.OutCubic } }

        NumberAnimation on eulerRotation.y {
            from: -24; to: 336; duration: 90000; loops: Animation.Infinite
            running: city.moving
        }

        Model {
            source: "#Cube"
            y: -4
            scale: Qt.vector3d(city.cols * city.spacing / 100 + 0.5, 0.04, city.lines * city.spacing / 100 + 0.5)
            materials: PrincipledMaterial { baseColor: "#121a28"; roughness: 0.8; opacity: 0.85 }
            Behavior on scale { enabled: city.animate; Vector3dAnimation { duration: 650; easing.type: Easing.OutCubic } }
        }

        Repeater3D {
            model: city.rows
            delegate: Model {
                id: bar
                required property int index
                required property string fid
                required property string section
                required property double size
                required property string title
                pickable: true
                readonly property bool lit: fid === city.hot
                readonly property color tint: city.tone(section)
                readonly property real tall: 14 + Math.max(0, Math.log(size + 1) / Math.LN10 - 2) * 30
                property real grow: 0
                Component.onCompleted: grow = 1

                source: "#Cube"
                position: Qt.vector3d(((index % city.cols) - (city.cols - 1) / 2) * city.spacing,
                                      tall * grow / 2 + (lit ? 18 : 0),
                                      (Math.floor(index / city.cols) - (city.lines - 1) / 2) * city.spacing)
                scale: Qt.vector3d(lit ? 0.4 : 0.32, Math.max(0.01, tall * grow / 100), lit ? 0.4 : 0.32)
                materials: PrincipledMaterial {
                    baseColor: bar.tint
                    roughness: 0.32
                    metalness: 0.15
                    emissiveFactor: Qt.vector3d(bar.tint.r, bar.tint.g, bar.tint.b).times(bar.lit ? 1.4 : 0.2)
                }
                Behavior on position {
                    enabled: city.animate
                    Vector3dAnimation { duration: 520 + (bar.index % 9) * 45; easing.type: Easing.OutCubic }
                }
                Behavior on scale { enabled: city.animate; Vector3dAnimation { duration: 260; easing.type: Easing.OutCubic } }
                Behavior on grow { enabled: city.animate; NumberAnimation { duration: 700; easing.type: Easing.OutBack } }
            }
        }
    }
}
