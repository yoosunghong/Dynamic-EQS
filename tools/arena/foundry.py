"""Build and render the actual mesh set for Crosscourt using Blender 5.2 in background."""
from math import atan2, cos, sin, hypot, pi, tau
from pathlib import Path
from random import Random
import sys

import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from finishes import SURFACES, PARTICLES
import layout

DEST = HERE.parents[1] / "Saved/CrosscourtArt"
DEST.mkdir(exist_ok=True, parents=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
rng = Random(115)
verts, faces, finishes, seeds = [], [], [], []
materials = {name: bpy.data.materials.new(name) for name in (*SURFACES, *PARTICLES)}
objects = {}


def polygon(points, mat, seed=None):
    i = len(verts)
    verts.extend(points)
    faces.append(tuple(range(i, len(verts))))
    finishes.append(mat)
    seeds.append(seed)


def prism(x, y, z, w, d, h, mat, cut=0, rot=0, bevel=0):
    """Extrude an octagonal footprint, with optional upper shoulder."""
    def corners(inset, level):
        a, b = w/2-inset, d/2-inset
        c = min(cut, min(a,b)*.9)
        xy = [(-a+c,-b), (a-c,-b), (a,-b+c), (a,b-c), (a-c,b),
              (-a+c,b), (-a,b-c), (-a,-b+c)] if c else [(-a,-b),(a,-b),(a,b),(-a,b)]
        return [(x+u*cos(rot)-v*sin(rot), y+u*sin(rot)+v*cos(rot), level) for u,v in xy]
    prev = corners(0, z)
    polygon(prev[::-1], mat)
    for inset, level in ([(0,z+h-bevel), (bevel,z+h)] if bevel else [(0,z+h)]):
        top = corners(inset, level)
        for i in range(len(top)):
            polygon([prev[i-1], prev[i], top[i], top[i-1]], mat)
        prev = top
    polygon(top, mat)


def stripe(x, y, z, w, d, mat, rot=0):
    polygon([(x+u*cos(rot)-v*sin(rot), y+u*sin(rot)+v*cos(rot), z)
             for u,v in [(-w/2,-d/2),(w/2,-d/2),(w/2,d/2),(-w/2,d/2)]], mat)


def stroke(x, y, z, x2, y2, width, mat):
    stripe((x+x2)/2, (y+y2)/2, z, hypot(y2-y,x2-x), width, mat, atan2(y2-y,x2-x))


def pipe(a, b, radius, mat, steps=12):
    a, b = Vector(a), Vector(b)
    n = (b-a).normalized()
    u = n.orthogonal().normalized()
    v = n.cross(u)
    rays = [radius*(u*cos(i*tau/steps)+v*sin(i*tau/steps)) for i in range(steps)]
    polygon([tuple(a+r) for r in rays[::-1]], mat)
    polygon([tuple(b+r) for r in rays], mat)
    for i,r in enumerate(rays):
        q = rays[i-1]
        polygon([tuple(a+q), tuple(a+r), tuple(b+r), tuple(b+q)], mat)


def ring(x, y, z, r, width, mat, count=1, gap=0, start=0):
    n = max(1, 112//count)
    for j in range(count):
        def point(i, radius):
            a = start + j*tau/count + (tau/count-gap)*i/n
            return x+radius*cos(a), y+radius*sin(a), z
        for i in range(n):
            polygon([point(i,r), point(i+1,r), point(i+1,r-width), point(i,r-width)], mat)


def finish(name, scale_mode='FBX_SCALE_ALL', card_material=None):
    mesh = bpy.data.meshes.new('SM_'+name)
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(mesh.name, mesh)
    bpy.context.collection.objects.link(obj)
    objects[name] = obj
    slots = sorted(set(finishes))
    for key in slots:
        mesh.materials.append(materials[key])
    uv = mesh.uv_layers.new(name="Surface")
    if name in PARTICLES:
        mesh.uv_layers.new(name="Motion")
        uv = mesh.uv_layers[0]
    for f, key, seed in zip(mesh.polygons, finishes, seeds):
        f.material_index = slots.index(key)
        axis = max(range(3), key=lambda i: abs(f.normal[i]))
        for j, k in enumerate(f.loop_indices):
            if key == card_material:
                uv.data[k].uv = [(0,0),(1,0),(1,1),(0,1)][j]
            elif seed is None:
                x,y,z = verts[mesh.loops[k].vertex_index]
                s,t = ((y,z),(x,z),(x,y))[axis]
                uv.data[k].uv = (s/4, t/4)
            else:
                uv.data[k].uv = [(0,0),(1,0),(1,1),(0,1)][j]
                mesh.uv_layers[1].data[k].uv = (seed[0], 1-seed[1])
    if '--render' not in sys.argv:
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.export_scene.fbx(filepath=str(DEST/(mesh.name+'.fbx')), use_selection=True,
            axis_forward='-Y', axis_up='Z', apply_scale_options=scale_mode,
            mesh_smooth_type='FACE', add_leaf_bones=False)
    print(name, len(faces), 'faces')
    verts.clear()
    faces.clear()
    finishes.clear()
    seeds.clear()

# Each letter is painted directly onto its pad. Coordinates are in metres.
GLYPHS = {
    'A': [[(-.48,-.64),(-.17,.64),(.17,.64),(.48,-.64)], [(-.36,-.14),(.36,-.14)]],
    'B': [[(-.39,-.64),(-.39,.64),(.21,.64),(.4,.45),(.4,.16),(.21,0),(-.39,0)],
          [(.21,0),(.4,-.16),(.4,-.45),(.21,-.64),(-.39,-.64)]],
    'C': [[(.39,.34),(.39,.45),(.2,.64),(-.2,.64),(-.4,.44),(-.4,-.44),
           (-.2,-.64),(.2,-.64),(.39,-.45),(.39,-.34)]],
    'D': [[(-.4,-.64),(-.4,.64),(.15,.64),(.4,.39),(.4,-.39),(.15,-.64),(-.4,-.64)]],
    'E': [[(.4,.64),(-.4,.64),(-.4,-.64),(.4,-.64)],[(-.4,0),(.28,0)]],
    '0': [[(-.36,-.4),(-.36,.4),(-.18,.64),(.18,.64),(.36,.4),(.36,-.4),
           (.18,-.64),(-.18,-.64),(-.36,-.4)]],
    '1': [[(-.29,.35),(0,.64),(0,-.64)],[(-.30,-.64),(.30,-.64)]],
    '2': [[(-.36,.38),(-.19,.64),(.22,.64),(.36,.46),(.36,.2),(-.36,-.46),
           (-.36,-.64),(.4,-.64)]],
}


def label(letter, x, y, z, size, mat):
    # Join the stencilled strokes at their mitres, avoiding overlapping coplanar quads.
    for index, path in enumerate(GLYPHS[letter]):
        points = [Vector((x+a*size, y+b*size)) for a,b in path]
        dirs = [(b-a).normalized() for a,b in zip(points, points[1:])]
        normals = [Vector((-d.y, d.x)) for d in dirs]
        loop = points[0] == points[-1]
        for i, p in enumerate(points):
            before = normals[i-1] if (i or loop) else normals[0]
            after = normals[i % len(normals)] if i<len(normals) or loop else normals[-1]
            offset = (before+after)*(.0825*size/(1+before.dot(after)))
            a,b = [(*q, z+index*.001) for q in (p-offset, p+offset)]
            if i:
                polygon([prev_a, a, b, prev_b], mat)
            prev_a, prev_b = a, b


def deck():
    prism(0,0,-1.2,123,83,1.20,'Inset')
    for i in range(-15,15):
        for j in range(-10,10):
            x,y = 4*i+2, 4*j+2
            # Service lanes and the aprons use a darker grade of concrete.
            mat = 'Service' if abs(y) in (18,34) or abs(x) in (46,50,54,58) else 'Pavement'
            stripe(x, y, .008, 3.962, 3.962, mat)
            for s in (-1,1):
                stripe(x+s*1.78, y+1.79, .012, .095, .057, 'Gunmetal')
    for s in (-1,1):
        for x in range(-58,59,4):
            stripe(x, 34*s, .018, 3.97, .61, 'Inset')
            for i in range(-8,9):
                stripe(x+.23*i, 34*s, .020, .083, .57, 'Gunmetal')
        for i in range(-14,15):
            stripe(4*i, s*20.32, .018, 2.5, .12, 'Enamel')
        stripe(0, s*37.8, .025, 118, .14, 'Ochre')
        stripe(0, s*19.72, .021, 118, .07, 'Ochre')
        for x in (-44,44):
            stripe(x, s*19.7, .023, .13, 36, 'Enamel')
        for y in (-27,0,27):
            stripe(s*21, y, .023, 27, .12, 'Enamel')
            for i in range(3):
                for q in (-1,1):
                    stroke(s*(20+i*.8),y,.027,s*(20.7+i*.8),y+q*.95,.2,'Enamel')
    for letter, (cx,cy) in layout.POINTS.items():
        x,y = cx/100,-cy/100
        pipe((x,y,.01),(x,y,.036),5.28,'Gunmetal',96)
        for r,w,m,n,gap in [(5.23,.12,'Steel',1,0),(5.02,.18,'Amber',4,.045),
                            (4.70,.32,'Inset',24,.018),(4.29,.06,'Enamel',4,.11),
                            (3.98,.08,'Ochre',64,.05),(3.65,1.5,'Service',8,.008),
                            (2.13,.07,'Steel',8,.05),(1.85,.09,'Amber',4,.09)]:
            ring(x,y,.043,r,w,m,n,gap)
        for i in range(8):
            a = tau*i/8
            xx, yy = x+5.17*cos(a), y+5.17*sin(a)
            prism(xx,yy,.018,.94,.58,.10,'Inset',.10,a)
            stripe(xx,yy,.122,.58,.23,'Amber',a)
        label(letter,x,y,.075,1.62,'Enamel')
    for s,paint,glow,num in [(-1,'Signal','Hot','1'),(1,'Marine','Cold','2')]:
        x = s*51
        prism(x,0,.01,10.3,18.4,.03,'Gunmetal',.7)
        for j in range(-4,5):
            stripe(x,j*1.93,.044,9.30,1.88,paint if abs(j)>2 else 'Service')
        for side in (-1,1):
            stripe(x+side*4.76,0,.052,.16,17.05,glow)
            stripe(x,side*8.68,.052,9.4,.16,glow)
            for i in range(-6,7):
                stripe(x+side*4.11,i*1.20,.06,.60,.26,'Enamel',.48)
            for i in range(3):
                stroke(x-s*(i*.76+1.7), side*3.4,.062,x-s*(i*.76+2.4),side*2.5,.30,glow)
        label('0',x-1.58,0,.067,2.68,'Enamel')
        label(num,x+1.58,0,.067,2.68,'Enamel')
    finish('Deck')


def barricades():
    for cx,cy,dx,dy,dz in layout.cover():
        x,y,w,d,h = cx/100,-cy/100,dx/100,dy/100,dz/100
        paint = ('Signal' if x<0 else 'Marine') if abs(x)>35 else 'Ochre'
        # Reinforced precast barrier with steel feet, armour skin and lifting sockets.
        prism(x,y,0,w,d,.38,'Gunmetal',.19,bevel=.055)
        prism(x,y,.31,w-.13,d-.13,h-.40,'Cement',.23,bevel=.1)
        prism(x,y,h-.35,w-.06,d-.06,.27,paint,.22,bevel=.045)
        prism(x,y,h-.09,w-.02,d-.02,.09,'Steel',.21,bevel=.025)
        prism(x,y,h,w-.41,d-.41,.014,'Gunmetal',.14)
        along_x = w>d
        length,depth = max(w,d),min(w,d)

        def part(a,b,z,ww,dd,hh,material,cut=0):
            if along_x:
                prism(x+a,y+b,z,ww,dd,hh,material,cut)
            else:
                prism(x+b,y+a,z,dd,ww,hh,material,cut)

        count = max(1,round(length/2.8))
        step = (length-.96)/count
        for i in range(count):
            t = (i+.5-count/2)*step
            part(t,0,h+.02,step-.12,depth-.77,.025,'Service',.12)
            part(t,0,h+.055,step-.40,depth-1.15,.015,paint,.075)
            for s in (-1,1):
                part(t,s*(depth/2-.08),.57,step-.14,.07,h-1.18,'Service')
                part(t,s*(depth/2-.05),.68,step-.30,.055,h-1.40,'Cement')
                part(t,s*(depth/2-.018),h-.92,step*.55,.03,.10,'Inset')
                for q in (-1,1):
                    part(t+q*step*.32,s*(depth/2-.48),h+.048,.18,.23,.012,'Inset')
        for s in (-1,1):
            part(s*(length/2-.34),0,.12,.31,depth,h-.08,'Gunmetal',.06)
            part(s*(length/2-.34),0,h+.045,.18,depth-.63,.025,'Steel')
            part(s*(length/2-.06),0,.49,.12,depth-.84,h-1.02,'Gunmetal')
            for j in range(5):
                part(s*(length/2-.016),0,.73+j*.18,.074,depth-1.19,.095,'Steel')
            part(s*(length/2+.012),0,h-.68,.044,depth*.42,.094,'Lamp')
    finish('Barricades')

def perimeter():
    # The 5 m retaining walls stay on the original collision line. All superstructure
    # sits outside the playable rectangle.
    for s in (-1,1):
        for end in (False, True):
            side = 60 if end else 40
            span = 40 if end else 60
            paint = ('Signal' if s<0 else 'Marine') if end else 'Ochre'

            def panel(a,b,z,w,d,h,m,cut=0):
                p = s*(side+b)
                if end:
                    prism(p,a,z,d,w,h,m,cut)
                else:
                    prism(a,p,z,w,d,h,m,cut)

            def conduit(start,stop,off,z,r,m):
                p = s*(side+off)
                pipe((p,start,z) if end else (start,p,z), (p,stop,z) if end else (stop,p,z), r, m)

            panel(0,.78,-1,2*span+2.9,1.50,6,'Gunmetal')
            panel(0,2.9,-1,2*span+3,3.25,4.8,'Service')
            panel(0,2.9,3.8,2*span+3,3.3,.18,'Steel')
            for z,r,m in [(4.45,.19,'Copper'),(4.94,.24,'Steel'),(5.55,.062,'Ochre')]:
                conduit(-span,span,3.85,z,r,m)
            for a in range(-span+2,span,4):
                if end and abs(a)<8:
                    continue
                panel(a,.145,.12,3.82,.32,3.54,'Cement',.12)
                panel(a,.105,2.74,3.73,.27,.5,paint)
                panel(a,.08,.19,3.94,.26,.36,'Gunmetal')
                panel(a,.23,3.78,3.86,.50,1.03,'Inset')
                for j in range(4):
                    panel(a,.058,3.9+.20*j,3.49,.2,.082,'Steel')
                panel(a,.64,4.99,3.92,1.44,.22,'Service')
                panel(a,0,3.48,1.57,.11,.11,'Lamp')
                panel(a-1.94,.44,0,.36,1.03,5.59,'Gunmetal',.1)
                panel(a-1.94,.06,1.88,.27,.27,1.6,'Steel')
                panel(a-1.94,3.85,3.93,.12,.14,1.68,'Ochre')
                for i in range(5):
                    panel(a-1.55+i*.29,-.013,.64,.16,.036,.18,'Enamel')
            # Enclosed operator gallery and hangar shutters.
            panel(0,4.58,0,23,5.7,9.35,'Service',.40)
            panel(0,4.58,5.10,23.4,6.0,.46,'Gunmetal')
            panel(0,4.58,5.59,22.2,6.04,.24,paint)
            panel(0,4.58,8.62,23.7,6.39,.62,'Gunmetal')
            for a in range(-10,11,2):
                panel(a,1.54,6.14,1.84,.27,2.05,'Glass')
                panel(a,1.34,7.99,1.68,.08,.075,'Lamp')
                panel(a+.975,1.5,5.88,.16,.59,2.73,'Steel')
            if end:
                panel(0,.60,.04,16,1.22,5.44,'Gunmetal')
                for j in range(10):
                    panel(0,-.048,.08+j*.48,13.95,.10,.43,'Service')
                for sign in (-1,1):
                    panel(sign*7.38,.05,.1,.59,.31,5.14,paint)
                    panel(sign*6.92,-.14,.6,.10,.05,3.96,'Hot' if s<0 else 'Cold')
            for a in (-7,0,7):
                panel(a,4.50,9.35,5.2,3.4,1.36,'Steel',.15)
                for i in range(12):
                    panel(a-2.1+.38*i,4.5,10.71,.26,2.95,.05,'Inset')
            for a in range(-span+10,span,20):
                if abs(a)<10:
                    continue
                panel(a,2.25,2.64,.46,.46,9.52,'Gunmetal')
                panel(a,2.25,11.32,3.80,.75,1.66,'Inset')
                for k in range(5):
                    for j in range(2):
                        panel(a+(k-2)*.70,1.83,11.49+j*.71,.53,.19,.51,'Lamp')
                panel(a,2.25,13,.16,.16,.27,'Hot')
        for sign in (-1,1):
            # Tanks, manifolds and pipe collars beyond the four corners.
            for i in range(2):
                x,y = (49+i*7.5)*sign, s*46.4
                h = 9.7 + i*3.2
                pipe((x,y,-1),(x,y,h),3.3,'Steel',32)
                for z in (1.2, h*.5, h-1.6, h-.1):
                    pipe((x,y,z),(x,y,z+.21),3.44,'Gunmetal',32)
                pipe((x,y,h-3.3),(x,y,h-2.1),3.32,'Signal' if sign<0 else 'Marine',32)
                pipe((x,y,h),(x,y,h+.53),2.65,'Service',32)
                pipe((x,y,h+.53),(x,y,h+.66),1.53,'Inset',24)
                for j in range(-4,5):
                    stripe(x+j*.31,y,h+.69,.15,2.58,'Steel')
                pipe((x,y-s*3.42,0),(x,y-s*3.42,h+.64),.18,'Copper')
                pipe((x,y-s*3.42,h+.64),(x,y,h+.64),.18,'Copper')
            for j in range(3):
                x = sign*(62.4+j*1.28)
                pipe((x,s*13,3.9),(x,s*42.4,3.9),.55,'Copper' if j==1 else 'Steel')
                for k in range(6):
                    pipe((x,s*(14+k*5),3.9),(x,s*(14.32+k*5),3.9),.65,'Gunmetal')
    finish('Perimeter')


def sparks(name):
    for i in range(144 if name=='Claim' else 192):
        if name == 'Claim':
            a = rng.random()*tau
            r = rng.uniform(4.66,5.04)
            x,y = r*cos(a),r*sin(a)
        else:
            x,y = rng.choice((-1,1))*rng.uniform(4.52,4.85),rng.uniform(-8.48,8.48)
        phase,rate = rng.random(),rng.random()
        half = rng.uniform(.066,.17)
        length = rng.uniform(.19,.59) if name=='Claim' else rng.uniform(.29,1.12)
        for a in (0,pi/2):
            polygon([(x+u*cos(a),y+u*sin(a),.13+z) for u,z in
                     [(-half,0),(half,0),(half,length),(-half,length)]], name, (phase,rate))
    finish(name)


if __name__ == '__main__':
    deck()
    barricades()
    perimeter()
    for kind in PARTICLES:
        sparks(kind)
    if '--render' in sys.argv:
        import preview
        preview.render(objects, materials, DEST)
