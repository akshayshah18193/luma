import QtQuick

// 2D hero art for the software renderer and empty libraries.
// Both layers are painted once (and again only on resize); motion is a slow GPU rotation of the ring.
// Repainting the Canvas on a timer grew memory by about 15 MB a second inside the Home page.
Item {
    id:art
    property bool moving:true
    readonly property real r:Math.min(width*.31,height*.54)

    Canvas {
        id:stars
        anchors.fill:parent
        onWidthChanged:requestPaint()
        onHeightChanged:requestPaint()
        onPaint:{
            let c=getContext("2d")
            c.reset()
            const r=art.r
            c.save()
            c.translate(width*.52,height*.5)
            let glow=c.createRadialGradient(0,0,0,0,0,1.65*r)
            glow.addColorStop(0,"#245681");glow.addColorStop(1,"#00245681")
            c.fillStyle=glow;c.fillRect(-2*r,-2*r,4*r,4*r)
            c.restore()
            for(let i=1;i<94;i++){
                c.fillStyle=i%7?"#77b8d9ff":"#dcfcff"
                c.fillRect(width*.52+(i*73%101-50)*width/96,height*.5+(i*i*47%103-51)*height/64,i%3?1:2,1.5)
            }
        }
    }

    Canvas {
        id:ring
        width:art.r*3.4; height:width
        x:art.width*.52-width/2; y:art.height*.5-height/2
        antialiasing:true
        onWidthChanged:requestPaint()
        RotationAnimation on rotation {
            from:0; to:360; duration:150000; loops:Animation.Infinite
            running:art.moving && art.visible
        }
        onPaint:{
            let c=getContext("2d")
            c.reset()
            const tau=Math.PI*2, r=art.r
            if(r<=0) return
            c.translate(width/2,height/2)
            c.rotate(-0.46)
            // Project a twisted torus with an elliptical cross section.
            let g=c.createLinearGradient(-r,-r*.4,r,r*.4)
            g.addColorStop(0,"#a78bff");g.addColorStop(.38,"#48d4ff");g.addColorStop(.76,"#abffbd");g.addColorStop(1,"#dcffa8")
            c.strokeStyle=g;c.lineWidth=1.15
            for(let i=0;i<114;i++){
                let a=tau*i/114, twist=1.5*a
                c.globalAlpha=.44+.45*(1+Math.sin(a))*.5
                c.beginPath()
                for(let j=0;j<=44;j++){
                    let b=tau*j/44, u=.38*Math.cos(b), v=.18*Math.sin(b)
                    let d=.78+u*Math.cos(twist)-v*Math.sin(twist)
                    let h=u*Math.sin(twist)+v*Math.cos(twist)
                    let p=1/(1-.19*(d*Math.sin(a)*.8-h*.6))
                    let x=r*p*d*Math.cos(a), y=r*p*(d*Math.sin(a)*.6+h*.8)
                    if(j)c.lineTo(x,y);else c.moveTo(x,y)
                }
                c.stroke()
            }
        }
    }
}
