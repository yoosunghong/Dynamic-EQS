"""Blender 5.2 background modelling pass for the Skyreach level."""
from math import sin, cos, tau, pi, atan2, hypot
from pathlib import Path
from random import Random
import sys

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import skyreach_layout as plan
import foundry as geo
from foundry import prism as box, stripe, stroke, pipe, ring, polygon, verts

geo.DEST = geo.HERE.parents[1] / 'Saved/Skyreach'
geo.DEST.mkdir(parents=True, exist_ok=True)
for key in (*plan.SURFACES, 'Flow', 'Spray', 'Halo'):
    if key not in geo.materials:
        geo.materials[key] = bpy.data.materials.new(key)
rng = Random(47)
SIGNS = (-1, 1)


def finish(name):
    # Bake the metre-to-centimetre conversion instead of relying on FBX unit metadata.
    geo.finish(name, 'FBX_SCALE_NONE',card_material='Spray')


def place(first, x, y, angle=0, z=0):
    c, s = cos(angle), sin(angle)
    for i in range(first, len(verts)):
        a,b,h = verts[i]
        verts[i] = (x+a*c-b*s, y+a*s+b*c, z+h)


def panel(x,y,z,w,d,h,m,cut=.08):
    box(x,y,z,w,d,h,m,cut,bevel=min(cut,.12*w,.12*d,.14*h))


def emblem(x,y,z,r,m='Ivory',flip=1):
    for i in range(3):
        def point(j, f):
            a = j*tau/3
            return (x, y-r*f*sin(a), z+flip*r*f*cos(a))
        face = [point(i,1),point(i+1,1),point(i+1,.48),point(i,.48)]
        polygon(face if flip<0 else face[::-1],m)


def typeface(text,x,y,z,size,mat='Frame'):
    for j,key in enumerate(text):
        k = len(verts)
        geo.label(key,0,0,0,size,mat)
        for i in range(k,len(verts)):
            a,b,h = verts[i]
            verts[i]=(x-h,y-a-(j-(len(text)-1)/2)*size*1.13,z+b)


def rail(a,b,z):
    n = max(1,round((Vector(b)-Vector(a)).length/2.4))
    for h,r in ((.33,.045),(.76,.069)):
        pipe((*a,z+h),(*b,z+h),r,'Frame',8)
    for i in range(n+1):
        x,y = Vector(a).lerp(Vector(b),i/n)
        box(x,y,z,.13,.13,.82,'Frame',.02)
        box(x,y,z,.21,.21,.18,'Edge',.02)


def plaza():
    box(0,0,-1.25,146,98,1.23,'Frame')
    for i in range(-18,18):
        for j in range(-16,16):
            x,y = i*4+2, j*3+1.5
            m = 'Service' if abs(y) in (10.5,22.5,40.5) or abs(x) in (14,46,66) else 'Pavement'
            if abs(x)<14 and abs(y)<12 and (i-j)%5==1:
                m='Pearl'
            box(x,y,-.055,3.985,2.987,.055,m,.105,bevel=.014)
            for s in SIGNS:
                stripe(x+s*1.83,y+s*1.34,.002,.048,.048,'Frame')
            if (i+j)%3 == 0:
                stripe(x-1.6,y-1.28,.003,.28,.056,'Edge')
                stripe(x-1.38,y-1.28,.003,.07,.056,'Edge')
    for s in SIGNS:
        for y in (8,25,44):
            stripe(0,s*y,.009,143,.18,'Paint')
            stripe(0,s*(y+.29),.009,143,.063,'Ivory')
        for x in (27.5,41.5,54):
            stripe(s*x,0,.006,.16,88,'Ivory')
            stripe(s*(x+.26),0,.006,.09,88,'Paint')
        # Diagonal inlaid conduits run from each entrance into the plaza.
        for offset,width,colour in [(0,.34,'Edge'),(.03,.105,'Frame'),(.33,.19,'Paint'),
                                    (.56,.09,'Ivory'),(-.36,.116,'Ivory')]:
            a=10.77+offset
            stroke(s*a,s*.32,.016 if offset else .01,s*(a-3.44),-s*7.66,width,colour)
            stroke(s*a,s*.32,.015,s*(a+.76),s*.95,width,colour)
            stroke(s*(a+.76),s*.95,.016,s*(a+4.26),s*.95,width,colour)
        for t in SIGNS:
            stroke(s*10.61,-s*1.27,.017,s*10.35,-s*1.27+t*.41,.115,'Ivory')
            for p in range(7):
                xx=8.12+p*.53
                stripe(s*xx,t*4.87,.018,.24,.066,'Ivory')
            for p in range(3):
                stripe(s*(11.9+p*2),t*4.96,.014,1.92,.073,'Paint')
            for x in range(0,72,3):
                stripe(s*(x+1.5),t*18.95,.012,2.98,.36,'Frame')
                for j in range(12):
                    stripe(s*(x+.125+j*.25),t*18.95,.015,.135,.29,'Seal')
        x = plan.SPAWN_X*s/100
        box(x,0,.002,10,18,.022,'Frame',.52)
        for j in range(-4,5):
            stripe(x,j*1.94,.027,9.35,1.907,'Service')
        for t in SIGNS:
            stripe(x+t*4.79,0,.033,.1,16.8,'Red' if s<0 else 'Ice')
            for k in range(-6,7):
                stripe(x+t*4.18,k*1.18,.03,.57,.21,'Ivory',.45)
        geo.label('0',x-1.38,0,.04,2.4,'Ivory')
        geo.label('1' if s<0 else '2',x+1.38,0,.04,2.4,'Ivory')
    for name,(cx,cy) in plan.POINTS.items():
        x,y = cx/100,-cy/100
        pipe((x,y,.002),(x,y,.033),5.7,'Frame',128)
        for r,w,m,n,g in [(5.68,.48,'Ivory',16,.007),(5.12,.12,'Paint',4,.016),
                           (4.95,.49,'Service',32,.012),(4.43,.13,'Edge',1,0),
                           (4.17,.43,'Pearl',12,.009),(3.72,.095,'Ivory',4,.009),
                           (3.61,1.32,'Service',12,.009),(2.23,.14,'Lamp',8,.029),
                           (2.02,.26,'Paint',1,0),(1.55,.08,'Ivory',1,0)]:
            ring(x,y,.068 if r<1.68 else .039,r,w,m,n,g)
        for r,z,m in ((3.66,.053,'Edge'),(3.58,.066,'Ivory'),(2.42,.051,'Frame')):
            ring(x,y,z,r,.072,m,12,.018)
        ring(x,y,.069,1.35,.086,'Lamp',1,0)
        for i in range(16):
            a = i*tau/16
            p,q = x+4.7*cos(a),y+4.7*sin(a)
            box(p,q,.038,.24,.84,.047,'Frame',.044,a,.02)
            stripe(p,q,.088,.095,.49,'Lamp' if i%2==0 else 'Pearl',a)
        geo.label(name,x,y,.073,1.44,'Ivory')
    finish('Plaza')


def freight_case(length,d,h):
    """Dark powder-coated cases with reinforced corners and recessed catches."""
    w = length-.032
    x = 0
    panel(x,0,.01,w,d,h-.04,'Frame',.09)
    panel(x,0,h-.145,w+.009,d+.009,.125,'Edge',.046)
    for s in SIGNS:
        xx=x+s*(w/2-.13)
        panel(xx,0,.022,.153,d+.045,h-.04,'Seal',.028)
        panel(xx,0,.094,.11,d+.067,.135,'Paint',.02)
        box(xx,0,h-.035,.16,d-.044,.032,'Frame',.012)
        for t in SIGNS:
            panel(xx,t*d*.27,h-.108,.32,.128,.104,'Seal',.022)
            panel(x+s*w/2,t*d*.27,h-.305,.042,.099,.253,'Seal',.012)
        panel(x+s*w/2,0,.122,.084,d*.53,.21,'Seal',.02)
        box(x+s*(w/2+.044),0,.165,.025,d*.39,.096,'Edge',.012)
        for t in SIGNS:
            box(x+s*(w/2+.013),t*(d/2-.073),.15,.035,.14,.14,'Paint')
    emblem(x-w/2-.021,0,h*.742,.114,'Pearl')
    for side in SIGNS:
        box(x-w/2-.021,side*.186,h-.198,.028,.155,.044,'Edge',.011)


def barrier(length,d,h):
    # The end shoes are wider than the armour panels between them.
    b = d/2
    count = max(2,round(length/2.35))
    w = (length-.98)/count
    panel(0,0,0,length,d,.2,'Frame')
    panel(0,0,.16,length-.26,d-.23,h-.21,'Frame')
    panel(0,0,h-.145,length-.18,d-.12,.145,'Ivory',.048)
    for side in SIGNS:
        for i in range(count):
            x = (i-(count-1)/2)*w
            panel(x,side*(b-.119),.27,w-.074,.142,h-.52,'Pearl' if i%3 else 'Edge',.052)
            for s in SIGNS:
                for z in (.4,h-.39):
                    box(x+s*(w/2-.15),side*(b-.042),z,.043,.023,.046,'Seal')
            if i%3==0:
                box(x,side*(b-.033),h*.56,w*.39,.052,.24,'Seal',.02)
                for j in range(3):
                    box(x,side*(b-.004),h*.56+.027+j*.065,w*.34,.02,.021,'Frame')
            box(x,side*(b-.04),.23,.34,.04,.072,'Paint')
        x = side*(length/2-.32)
        panel(x,0,0,.64,d,.38,'Edge')
        panel(x,0,.26,.52,d-.014,h-.24,'Ivory',.108)
        for q in SIGNS:
            panel(x,q*(b-.01),.35,.32,.06,h-.61,'Pearl',.02)
            box(x,q*b,.18,.26,.018,.087,'Lamp')
            box(x,q*(b+.028),h-.34,.062,.024,.11,'Paint')
    if h>2:
        rail((-length/2+.4,0),(length/2-.4,0),h)
    elif abs(length-3.2)<.01:
        # Recessed handrail with lugs at the panel divisions.
        for s in SIGNS:
            pipe((-1.38,s*(b-.09),h+.063),(1.38,s*(b-.09),h+.063),.047,'Frame')
            for x in (-1.25,-.38,.41,1.25):
                panel(x,s*(b-.09),h-.097,.079,.153,.22,'Frame',.024)
                box(x,s*b,h-.115,.064,.024,.079,'Edge')


def defenses():
    for x,y,w,d,h in plan.cover():
        if h==560:
            continue
        k = len(verts)
        if abs(x)==1360:
            freight_case(w/100,d/100,h/100)
        else:
            barrier(max(w,d)/100,min(w,d)/100,h/100)
        place(k,x/100,-y/100,pi/2 if d>w else 0)
    finish('Defenses')


def arch(x,y,z,w,h,r,depth,mat):
    # Chamfered jambs and soffit, in the YZ plane.
    def outline(a):
        b = w/2+a
        return [(-b,0),(-b,h-.49+.42*a),(-b+.49+.58*a,h+a),
                (b-.49-.58*a,h+a),(b,h-.49+.42*a),(b,0)]
    rings = [[(x+dx,y+t,z+v) for t,v in outline(a)]
             for dx,a in [(0,0),(0,r),(depth,r),(depth,0)]]
    for j in range(4):
        p,q = rings[j-1],rings[j]
        for i in range(5):
            polygon([q[i],q[i+1],p[i+1],p[i]],mat)


def gate():
    for t in SIGNS:
        y = t*3
        panel(0,y,0,12,1.8,8.4,'Ivory',.24)
        panel(0,y,0,12.03,1.85,.28,'Edge')
        for i in range(4):
            x = -4.5+3*i
            panel(x,t*3.9,.41,2.97,.115,6.55,'Pearl',.04)
            box(x,t*3.96,4.89,2.975,.025,.19,'Paint')
        for x in (-5.5,0,5.5):
            panel(x,t*4,0,.68,.4,7.45,'Frame')
            panel(x,t*4.14,.42,.51,.26,6.74,'Ivory')
        for i in range(7):
            x = -5.1+i*1.7
            panel(x,t*2.1,.15,1.67,.15,3.83,'Frame')
            panel(x,t*2.01,.17,1.55,.07,1.01,'Edge',.04)
            if i%2==0:
                box(x,t*2.01,1.47,.1,.06,.63,'Lamp')
    box(0,0,3.99,12,4.36,4.41,'Frame')
    for x in range(-4,5,2):
        box(x,0,3.89,.52,4.23,.17,'Seal')
        box(x,0,3.88,.11,1.72,.04,'Lamp')
    for _ in range(2):
        k = len(verts)
        panel(-5.95,0,3.99,.23,7.69,3.76,'Ivory')
        arch(-6.32,0,0,4.14,3.93,.34,.51,'Edge')
        arch(-6.21,0,0,4.08,3.87,.098,.42,'Seal')
        arch(-5.72,0,0,4.05,3.84,.24,.4,'Frame')
        for t in SIGNS:
            box(-6.33,t*2.235,1.71,.052,.115,.93,'Lamp')
        box(-6.335,0,4.04,.045,1.69,.11,'Lamp')
        box(-6.124,-2.63,2.58,.051,.68,.19,'Paint')
        start=len(verts)
        box(-6.126,-3.28,2.58,.052,.184,2.05,'Paint')
        for i in range(start,len(verts)):
            a,b,c=verts[i]
            verts[i]=(a,b-.37*(c-3.59),c)
        for y in (-3.72,-2.38,2.38,3.72):
            panel(-6.109,y,0,.093,.054,3.77 if abs(y)<3 else 6.37,'Edge',.013)
        for z in (3.82,6.06):
            box(-6.119,0,z,.04,7.56,.043,'Frame')
        for i in range(6):
            box(-6.144,1.37*i-3.48,5.97,.024,.086,.032,'Edge')
        for x in (-4.7,-1.8):
            arch(x,0,0,3.97,3.76,.18,.37,'Seal')
            box(x-.035,0,3.84,.05,1.35,.072,'Lamp')
        typeface('A1' if _==0 else 'B2',-6.15,-2.85,4.83,.61)
        panel(-6.18,0,4.29,.27,3.6,.19,'Frame',.028)
        for t in SIGNS:
            panel(-6.18,t*2.56,0,.2,.154,2.92,'Frame')
        # Hanging pennant with a white border and cut-out insignia.
        box(-6.405,.19,4.82,.075,1.76,5.86,'Frame')
        box(-6.45,.19,4.83,.02,1.76,.105,'Ivory')
        emblem(-6.46,.19,8.22,.707,'Ivory',-1)
        pipe((-6.42,-.87,10.68),(-6.42,1.25,10.68),.069,'Edge')
        rail((-5.98,-3.77),(-5.98,3.77),8.58)
        if _:
            place(k,0,0,pi)
    panel(0,0,7.64,12.25,8,.54,'Frame',.22)
    panel(0,0,8.06,12.34,8.1,.55,'Pearl',.22)
    panel(0,0,8.61,7.82,6.7,3.26,'Edge',.42)
    panel(0,0,11.69,8.86,7.91,.59,'Ivory',.33)
    for s in SIGNS:
        for i in range(5):
            panel(s*3.91,(i-2)*1.19,9.3,.14,1.12,1.87,'Glass')
        rail((-5.95,s*3.91),(5.95,s*3.91),8.6)
        # Stepped upper balcony and its shadow reveal.
        panel(0,s*4.08,5.95,10.96,1.91,.58,'Frame',.21)
        panel(0,s*4.28,6.49,11.16,1.9,.41,'Pearl',.29)
        rail((-4.73,s*5.07),(4.73,s*5.07),6.91)
        for j in range(-2,3):
            panel(j*2.03,s*4.2,5.78,.32,1.44,.41,'Edge')
            box(j*2.03,s*5.01,6.12,.9,.032,.061,'Lamp')
        panel(0,s*4.72,2,7.24,1.56,.32,'Pearl',.18)
        rail((-3.04,s*5.29),(3.04,s*5.29),2.33)


def dish(x,y,z):
    axis = Vector((-.22,.70,.68)).normalized()
    u = axis.orthogonal().normalized()
    v = axis.cross(u)
    center = Vector((x,y,z+1.94))
    pipe((x,y,z),center,.21,'Edge')
    def pt(i,r,offset=0):
        a = tau*i/48
        return center+(u*cos(a)+v*sin(a))*r+axis*(.13*r*r+offset)
    focus = center+axis*1.75
    for i in range(48):
        for j in range(6):
            r = .035+.38*j
            polygon([pt(i,r),pt(i,r+.38),pt(i+1,r+.38),pt(i+1,r)],'Pearl')
            polygon([pt(i,r,-.08),pt(i+1,r,-.08),pt(i+1,r+.38,-.08),pt(i,r+.38,-.08)],'Edge')
        pipe(pt(i,2.31),pt(i+1,2.31),.066,'Ivory',6)
        if i%16==0:
            pipe(pt(i,2.21),focus,.037,'Frame',7)
        if i%6==0:
            pipe(pt(i,.14,-.1),pt(i,2.31,-.1),.06,'Frame',6)
    pipe(focus,focus+axis*.37,.14,'Frame')


def spire(x,y,z):
    for w,h,m in [(1.6,1.25,'Edge'),(.92,1.42,'Pearl'),(.59,.8,'Frame'),(.11,2.12,'Edge')]:
        panel(x,y,z,w,w,h,m)
        z+=h
    box(x,y,z,.13,.13,.16,'Red')


def tower():
    panel(0,0,0,6.4,6.5,13.56,'Frame',.73)
    for j in range(4):
        k=len(verts)
        for s in SIGNS:
            panel(-3.18,s*2.16,0,.47,1.07,13.3,'Ivory',.15)
            panel(-3.24,s*2.16,.3,.52,1.26,.56,'Edge')
            panel(-3.24,s*2.16,5,.52,1.12,.22,'Edge')
            box(-3.51,s*2.16,5.05,.024,.48,.067,'Lamp')
        panel(-3.18,0,.24,.41,2.25,11.94,'Pearl',.14)
        panel(-3.33,0,7.41,.33,2.26,5.47,'Ivory')
        box(-3.51,0,10.68,.035,1.14,1.57,'Seal')
        for i in range(8):
            box(-3.55,0,10.76+i*.18,.08,1.02,.068,'Frame')
        box(-3.63,0,13.17,.078,3.69,.096,'Lamp')
        place(k,0,0,j*pi/2)
    panel(0,0,12.98,7.13,7.19,.29,'Edge',.67)
    panel(0,0,13.26,7.24,7.27,.76,'Ivory',.82)
    panel(-3.62,.66,2.34,.6,5.7,3.87,'Edge',.22)
    panel(-3.87,.66,2.56,.3,5.56,3.38,'Ivory',.14)
    typeface("B2",-4.031,1.76,3.98,.892)
    box(-4.044,1.72,4.83,.018,2.13,.183,'Paint')
    for s in SIGNS:
        begin=len(verts)
        box(-4.045,1.71+s*1.35,4.85,.019,.20,.53,'Paint')
        for k in range(begin,len(verts)):
            x,y,z=verts[k]
            verts[k]=(x,y+(z-5.12)*.98,z)
    panel(-3.63,1.38,.05,.27,3.23,2.25,'Frame')
    panel(-3.79,1.38,.06,.14,2.58,1.87,'Seal')
    box(-3.9,1.38,2.16,.097,1.08,.054,'Lamp')
    for t in SIGNS:
        box(-3.874,1.38+t*.9,.46,.038,.06,1.16,'Ice')
    box(-3.875,1.52,.42,.038,.94,1.09,'Glass')
    box(-3.908,1.52,.52,.038,.67,.86,'Ice')
    spire(1.44,-1.23,14)
    dish(-.34,1.86,14)


def gates():
    for t in SIGNS:
        k=len(verts)
        gate()
        for i in range(k,len(verts)):
            x,y,z=verts[i]
            if 6.05<z<10.3:
                z=6.05+(z-6.05)*.74
            elif z>=10.3:
                z-=1.105
            verts[i]=(x*plan.TUNNEL_HALF/600,y,z)
        place(k,0,-plan.PASSAGES[0 if t>0 else 1]/100,0 if t>0 else pi)
        for s in SIGNS:
            k=len(verts)
            tower()
            for i in range(k,len(verts)):
                x,y,z=verts[i]
                verts[i]=(x,y,z*.895)
            place(k,s*plan.TOWER_X/100,t*plan.TOWER_Y/100,0 if s*t<0 else pi)
    finish('Gates')


def gallery():
    for sign in SIGNS:
        k = len(verts)
        panel(22.5,0,0,5,24,6.3,'Frame',.71)
        panel(18.6,0,0,3,6.4,5.6,'Edge',.37)
        for i in (-1,0,1):
            panel(17.1,i*1.92,.29,.21,1.87,4.27,'Pearl')
        panel(17.01,0,2.35,.31,5.93,2.13,'Ivory')
        emblem(16.83,0,3.29,.85,'Frame')
        box(16.83,0,2.31,.045,5.36,.084,'Paint')
        panel(21.01,0,5.21,7.91,24.63,.54,'Edge',.98)
        panel(21.01,0,5.72,8.24,24.99,.73,'Ivory',1.22)
        rail((17.31,-11.4),(17.31,11.4),6.45)
        for i in range(-4,5):
            y=i*2.52
            panel(19.98,y,.24,.21,2.47,4.74,'Service')
            box(19.83,y,3.72,.11,2.36,1.11,'Glass')
            box(16.99,y,5.51,.12,1.22,.064,'Lamp')
            panel(16.88,y,5.78,.19,2.47,.61,'Pearl' if i%3 else 'Ivory',.035)
            box(16.77,y-.85,5.87,.03,.22,.064,'Edge')
            for t in SIGNS:
                box(16.77,y+t*1.13,6.24,.022,.059,.056,'Frame')
            box(19.81,y,2.51,.16,1.49,.052,'Lamp')
            if abs(i) in (2,4):
                panel(19.61,y,0,.88,.53,5.48,'Pearl')
        for t in SIGNS:
            y = t*8.5
            panel(18.5,y,0,3,7,2,'Pavement')
            for s in SIGNS:
                side = [(10,y+s*3.5,0),(17,y+s*3.5,0),(17,y+s*3.5,2)]
                polygon(side if s<0 else side[::-1],'Edge')
            a=len(verts)
            box(13.5,y,-.19,7,7,.19,'Edge')
            for j in range(-2,3):
                stripe(13.5,y+j*1.37,.009,6.98,1.342,'Pavement')
            for s in SIGNS:
                stripe(13.5,y+s*3.18,.017,7,.135,'Ivory')
                stripe(13.5,y+s*2.89,.017,7,.098,'Paint')
            for i in range(a,len(verts)):
                x,b,z=verts[i]
                verts[i]=(x,b,z+(x-10)*2/7)
        panel(17.05,0,.06,.51,6.28,1.77,'Service')
        panel(16.75,0,.3,.21,1.75,1.62,'Frame')
        emblem(16.61,0,1.16,.37,'Ice',-1)
        place(k,0,0,0 if sign>0 else pi)
    finish('Gallery')


def station():
    # Prefabricated hangars around the outer lanes.
    for axis in range(4):
        k=len(verts)
        extent = 48 if axis%2==0 else 72
        offset = 72 if axis%2==0 else 48
        for j in range(-extent//12,extent//12):
            y = j*12+6
            h = [8.9,7.2,11.3,6.9,6.9,10.8][j%6]
            panel(offset+4,y,-1,8,12,h+1,'Frame',.68)
            panel(offset+3.88,y,h-.89,8.8,12,.93,'Ivory',.63)
            panel(offset+4,y,h,7,10,.28,'Edge')
            for i in range(4):
                p = y+2.86*(i-1.5)
                panel(offset,p,.24,.29,2.81,h-1.6,'Pearl')
                box(offset-.18,p,h-2.82,.11,2.84,.97,'Glass')
                box(offset-.18,p,1.04,.12,2.86,.2,'Paint')
                box(offset-.33,p,h-1.08,.21,1.39,.087,'Lamp')
            for s in SIGNS:
                panel(offset,y+s*5.22,0,.81,.9,h-.54,'Ivory')
                panel(offset,y+s*5.22,0,1.02,1.25,1.77,'Edge')
            if j%3==0:
                spire(offset+2.75,y,h)
                panel(offset+3,y+3,h,4,3.5,1.33,'Edge')
            if abs(y)==6:
                panel(offset-.17,y,0,.45,8.9,4.86,'Seal')
                for i in range(10):
                    box(offset-.42,y,.44*i,.094,8.1,.41,'Edge')
                box(offset-.43,y,4.55,.12,5.76,.11,'Lamp')
            rail((offset+.29,y-5.7),(offset+.29,y+5.7),h)
        place(k,0,0,axis*pi/2)
    finish('Station')


def terrain():
    import skyreach_geology
    skyreach_geology.build()
    flow = Random(143)
    for i in range(49):
        y = -45.1+i*.168
        z = 24.04+.17*sin(i*.24)+.12*cos(i*.46)
        # The sheets accelerate over a shallow rock lip and split as they fall.
        prev = None
        bend = flow.uniform(-.069,.069)
        spread = flow.uniform(.11,.22)
        for x,h in ((89,z),(83,z),(81.5,z-.09),(80.8,z-.4),(80.1,z-1.2),
                    (79.6,z-2.3),(79.1,19),(78.6,16),(78.1,12),(77.6,6),(77,1)):
            q = x+flow.uniform(-.16,.16)+.48*cos(i*.31)
            a = y + bend*(z-h)+.093*sin(i*.41+h*.59)
            row = [(q,a,h),(q,a+spread+.004*(z-h),h)]
            if prev:
                polygon([*prev,*row[::-1]],'Flow')
            prev=row
    for i in range(22):
        # Overlapping soft spray puffs at several depths, above the parapet.
        x,y,z = flow.uniform(75.8,78.6), flow.uniform(-46,-36), flow.uniform(8.9,14.1)
        r=flow.uniform(1.6,4.3)
        a=flow.uniform(-.5,.84)
        polygon([(x+sin(a)*s*r,y+cos(a)*s*r,z+t*r*.97)
                 for s,t in [(-1,-1),(1,-1),(1,1),(-1,1)]],'Spray')
    finish('Cascade')


def arc(cx,cy,z,r,w,h,mat,segments=48,gap=.006):
    for i in range(segments):
        prev=None
        for j in range(5):
            a=(i+j*.25)*tau/segments+gap*(.5-j*.25)
            row=[(cx+(r+d)*cos(a),cy+(r+d)*sin(a),z+v)
                 for d,v in [(0,0),(w,0),(w,h),(0,h)]]
            if prev:
                for t in range(4):
                    polygon([row[t-1],row[t],prev[t],prev[t-1]],mat)
            if j==0:
                polygon(row,mat)
            if j==4:
                polygon(row[::-1],mat)
            prev=row


def orbital():
    x,y = 88,1.5
    first=len(verts)
    for r,z in ((25,32),(19,28.6)):
        arc(x,y,z,r,4.2,2.5,'Pearl')
        arc(x,y,z+.77,r-.29,4.78,.84,'Edge')
        arc(x,y,z+1.43,r-.43,5.06,1.29,'Ivory')
        arc(x,y,z-.17,r+.53,3.04,.24,'Frame')
        arc(x,y,z-.2,r+1.96,.18,.04,'Lamp',24,.044)
    for j in range(6):
        a=j*tau/6+.29
        k=len(verts)
        panel(25,0,27.9,10.97,4.68,7.67,'Pearl',.87)
        panel(25,0,29.6,11.62,3.28,6.87,'Ivory',.59)
        panel(25,0,28,11.86,.97,8.77,'Edge',.28)
        if j%2==0:
            panel(26,0,15,5.94,5.52,15.26,'Pearl',.7)
            panel(26,0,17,6.23,2.83,14,'Ivory',.48)
            panel(26,0,14,4.23,3.13,1.8,'Edge',.48)
            spire(26,0,36.6)
        place(k,x,y,a)
    for i in range(10):
        a=i*tau/10
        h=rng.uniform(16,26)
        p,q=x+8*cos(a),y+8*sin(a)
        panel(p,q,0,5,4,h,'Pearl',.86)
        panel(p,q,h,3,2,h*.16,'Ivory',.42)
        spire(p,q,h*1.16)
    pipe((x,y,2),(x,y,39),.32,'Ice',20)
    pipe((x,y,2),(x,y,39),1.09,'Halo',32)
    for i in range(first,len(verts)):
        a,b,z=verts[i]
        verts[i]=(a,y+(b-y)*1.13,z*1.105)
    finish('Orbital')


plaza()
defenses()
gates()
gallery()
station()
terrain()
orbital()
