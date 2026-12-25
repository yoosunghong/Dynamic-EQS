"""Connected, weathered ridges and fractured granite slabs. Coordinates in metres."""
from math import cos, sin, pi, tau
from random import Random

import bpy
import bmesh
import numpy as np
from mathutils import Vector, noise

import foundry as geo
import skyreach_layout as plan


class RockMesh:
    def __init__(self):
        self.points = []
        self.faces = []
        self.mats = []

    def grid(self, coords, material, reverse=False, moss=False):
        """Join successive closed contours. Share vertices for continuous normals."""
        base = len(self.points)
        rows,n = coords.shape[:2]
        self.points.extend(coords.reshape(-1,3).tolist())
        for row in range(rows-1):
            for i in range(n):
                a = base+row*n+i
                b = base+row*n+(i+1)%n
                face = (a,b,b+n,a+n)
                if reverse:
                    face = face[::-1]
                centre = coords[row,i]
                if material == 'Ridge' or moss:
                    p,q,r = (Vector(self.points[k]) for k in face[:3])
                    slope = (q-p).cross(r-p).normalized().z
                    height = centre[2]
                    if material == 'Ridge':
                        snow = height > 25+3*sin(centre[1]*.17) and slope > .44-.012*(height-25)
                        m = 'Snow' if snow else 'Shale' if slope>.32 else 'Basalt'
                    else:
                        m = 'Lichen' if slope>.82 and height>12 else material
                else:
                    m = material
                self.faces.append(face)
                self.mats.append(m)

    def export(self):
        name = 'SM_Massif'
        mesh = bpy.data.meshes.new(name)
        mesh.from_pydata(self.points, [], self.faces)
        mesh.update()
        obj = bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(obj)
        slots = sorted(set(self.mats))
        for key in slots:
            mesh.materials.append(geo.materials[key])
        for face,mat in zip(mesh.polygons,self.mats):
            face.material_index = slots.index(mat)
            face.use_smooth = True
        # Project after triangulation. On a warped quad the two triangles can
        # have different dominant axes and one projection can collapse an edge.
        bm = bmesh.new()
        bm.from_mesh(mesh)
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        bmesh.ops.dissolve_degenerate(bm,dist=.0005,edges=list(bm.edges))
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        uv = mesh.uv_layers.new(name='Strata')
        for face in mesh.polygons:
            axis = max(range(3), key=lambda k: abs(face.normal[k]))
            size = 3.95 if abs(face.center.x)<20 and abs(face.center.y)<30 else 13.2
            orientation = -1 if face.normal[axis] < 0 else 1
            for k in face.loop_indices:
                x,y,z = mesh.vertices[mesh.loops[k].vertex_index].co
                s,t = ((y,z),(-x,z),(x,y))[axis]
                # Bend the strata through the cliff without introducing UV seams
                # between triangles on the same projected face.
                u = (orientation*s+t*.13)/size
                v = t/size
                uv.data[k].uv = (u+.093*sin(v*4.42+u*1.27), v+.147*cos(u*3.61+v*1.2))
        mesh.set_sharp_from_angle(angle=.68)
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        bpy.context.view_layer.objects.active=obj
        bpy.ops.export_scene.fbx(filepath=str(geo.DEST/(name+'.fbx')), use_selection=True,
            axis_forward='-Y',axis_up='Z',apply_scale_options='FBX_SCALE_NONE',
            mesh_smooth_type='FACE',add_leaf_bones=False)
        print(name, len(self.faces),'faces')


def ridge(mesh):
    # Multiple overlapping ridgelines with cirques and wind-scoured snow shelves.
    # The inner wall follows the rectangular playing area, the peaks follow an ellipse.
    rings = []
    steps, samples = 64, 832
    for row in range(steps+1):
        line = []
        t = row/steps
        for i in range(samples):
            a = i*tau/samples
            c,s = cos(a),sin(a)
            x0,y0 = 81*c,58*s
            k = 1 / (abs(c)**8+abs(s)**8)**.125
            x = (1-t)*x0*k + t*169*c
            y = (1-t)*y0*k + t*154*s
            p = Vector((x*.032,y*.032,1.27))
            crest = noise.ridged_multi_fractal(p,.85,2.1,5,1.,1.95,noise_basis='PERLIN_ORIGINAL')
            gully = noise.fractal(p*2.52,.82,2.1,4,noise_basis='PERLIN_ORIGINAL')
            peak = .69 + .098*sin(5*a) + .055*cos(14*a)
            z = -5 + min(1,t*4.8)*(8+13*crest+4*gully)
            z += max(0,1-abs(t-peak)*3.36)*(13+18*crest+6*gully)
            z -= 14*max(0,cos(3*a))**12
            z -= max(0,t-.84)*212
            # Leave a saddle behind the orbital gantry and expose the snow line.
            z *= .74-.24*max(0,cos(a*4))**4
            line.append((x,y,z))
        rings.append(line)
    terrain = np.array(rings)
    # Round isolated needles but keep the long creases of each cirque.
    heights = terrain[:,:,2]
    for _ in range(2):
        band = heights[1:-1]
        local = (np.roll(band,1,1)+np.roll(band,-1,1)+heights[:-2]+heights[2:])*.25
        band += np.where(band-local>2.4,.65,.19)*(local-band)
    mesh.grid(terrain,'Ridge',reverse=True)
    mesh.points.extend([(-179,-159,-11),(179,-159,-11),(179,159,-11),(-179,159,-11)])
    mesh.faces.append(tuple(range(len(mesh.points)-4,len(mesh.points))))
    mesh.mats.append('Basalt')


def slab(mesh, rng, x,y,z,w,d,h,angle,detail=1,mat='Basalt',moss=False):
    """Bedding planes, vertical joints and weathered edges on a sheared rock block."""
    n = (16,28,52,84)[detail]
    m = (8,12,21,38)[detail]
    theta = np.arange(n)[None,:]*tau/n
    f = np.linspace(0,1,m)[:,None]
    phase = rng.uniform(0,tau)
    lean = rng.uniform(-.17,.17)
    tilt = rng.uniform(-.108,.108)
    a = theta+.11*f*sin(phase)
    # Sheared outcrops have a broader crown, with oblique fractures across
    # the sunward side. Keep the buried footprint fixed against the blockers.
    near = abs(x)<20 and abs(y)<30
    if near:
        a = a + .22*f*cos(phase)
        lean += .25
        tilt += .24
    cap_start = .63 if near else .79
    cap = np.maximum(0,(f-cap_start)/(1-cap_start))
    width = 1-.099*f-.12*cap**2-.75*cap**11
    norm = (np.abs(np.cos(a))**5+np.abs(np.sin(a))**5)**.2
    u,v = np.cos(a)/norm,np.sin(a)/norm
    fracture = np.maximum(0,1-np.abs(np.sin(3*a+.47*f+phase))*5)
    beds = f*3.3+u*.56+v*.15+phase
    flake = np.maximum(0,1-abs(np.sin(beds*pi))*4)
    if near:
        width *= 1-.16*f
        fracture = np.maximum(0,1-np.abs(np.sin(2*a+1.27*f+phase))*3)
    width = width*(1-.115*fracture-.038*flake+.053*np.cos(5*a+phase)
                   + .039*np.sin(8*a+1.5*f)+.02*np.sin(15*a+4*f+phase))
    u = u*width + lean*(f-.5)
    v = v*width - tilt*(f-.5)
    xx = w*.5*u
    yy = d*.5*v
    zz = h*(f+u*tilt+v*.046)
    if near:
        # Intersect the crown with two planes. The front facet faces the
        # camera and the second catches a strip of late afternoon sunlight.
        crown = np.minimum(.082*u+.024*v, np.minimum(.14+.52*u-.18*v,
                                                       .16+.11*u+.48*v))
        zz = h*f*(1+crown)
    xx,yy = x+xx*cos(angle)-yy*sin(angle), y+xx*sin(angle)+yy*cos(angle)
    coords = np.stack([xx,yy,z+zz],axis=2)
    for point in coords.reshape(-1,3):
        p = Vector(point)*(.85 if detail>=2 else .24)
        displacement = noise.noise_vector(p,noise_basis='PERLIN_ORIGINAL')
        sub = noise.noise_vector(p*3.9,noise_basis='PERLIN_ORIGINAL')
        scale = min(w,d,h) * (.076 if near else .056 if detail>1 else .084)
        point += [(displacement[j]+.32*sub[j])*scale for j in range(3)]
    mesh.grid(coords,mat,moss=moss)
    mesh.faces.append(tuple(range(len(mesh.points)-n,len(mesh.points))))
    mesh.mats.append(mat)


def build():
    mesh = RockMesh()
    rng = Random(9271)
    noise.seed_set(57)
    ridge(mesh)
    # Break up the perimeter with columns offset along fracture lines.
    for i in range(78):
        a = tau*i/78
        c,s = cos(a),sin(a)
        r = min(92/max(.01,abs(c)),69/max(.01,abs(s)))
        if c*r > 65 and -67 < s*r < -18:
            continue
        slab(mesh,rng,c*r,s*r,-7,rng.uniform(11,19),rng.uniform(11,23),
             rng.uniform(14,32),a+.28,0, rng.choice(('Shale','Basalt')))
    # A dark backing wall, a recessed water channel and two staggered cliff shoulders.
    for i in range(13):
        slab(mesh,rng,93,-63+i*3.9,-4,13,9,31+3*cos(i*1.7),.27,1)
    for side in (-1,1):
        for i in range(6):
            y = -41+side*(6.7+2.97*i)
            h = 28.4 + 2.5*cos(i*.86) - i*1.65
            slab(mesh,rng,83-i*.6,y,-3,10,6.2,h,.21,2,'Basalt',True)
            slab(mesh,rng,79-i*.78,y-.4,-2,5,4.3,h*.88,-.16,2,'Shale',True)
            slab(mesh,rng,76.9-i*.55,y-.55,0,4.2,3.3,h*.68,.31,1)
    # Break up the regular channel with overlapping strata at the waterline.
    banks = Random(9181)
    for i in range(23):
        side = (-1,1)[i%2]
        y = -41+side*banks.uniform(2.1,11.3)
        x = banks.uniform(77.8,81.4)
        height = banks.uniform(20.5,25.2) if abs(y+41)>3.7 else banks.uniform(10,15.1)
        slab(mesh,banks,x,y,7.4,banks.uniform(1,3.8),banks.uniform(1.1,3.7),height-7.4,
             banks.uniform(-.71,.44),1,'Basalt' if i%3 else 'Shale',True)
    # The upper ledges catch the sun above the darker eroded toe of each outcrop.
    for x,y,w,d,h in plan.OUTCROPS:
        px,py = x/100,-y/100
        slab(mesh,rng,px,py,-.8,w/100,d/100,h/100+.8,-.18,3,'Shale')
        if x:
            slab(mesh,rng,px-1.49,py+.49,-.5,2.18,3.68,4.41,-.27,2,'Shale')
            slab(mesh,rng,px-1.79,py-.83,-.45,1.78,2.42,3.91,.33,2)
            slab(mesh,banks,px-1.94,py+.3,-.4,1.44,2.9,3.48,-.21,2,'Shale')
        for i in range(5):
            a=1.2+i*1.19
            slab(mesh,rng,px+.36*w*cos(a)/100,py+.36*d*sin(a)/100,-.3,
                 .47*w/100,.44*d/100,h/100*rng.uniform(.32,.91),a+.4,2,
                 'Shale' if i==1 else 'Basalt')
        for i in range(9):
            a = banks.uniform(.36,2.76)
            r = banks.uniform(.23,.69)
            slab(mesh,banks,px+.487*w*cos(a)/100,py+.48*d*sin(a)/100,
                 -.17,r,r*.83,r*.78+.2,a,0,'Shale' if i%3==0 else 'Basalt')
    mesh.export()
