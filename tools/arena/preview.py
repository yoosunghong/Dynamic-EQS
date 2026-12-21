"""Blender stills from the FBX sources. Particle positions are sampled at t=2.4 s."""
import math

import bpy as b
from mathutils import Vector

from finishes import PARTICLES, SURFACES
from layout import POINTS


def render(objects, materials, dest):
    scene = b.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 10
    scene.cycles.max_bounces = 3
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - Medium High Contrast'
    scene.world = b.data.worlds.new('Overcast')
    sky = scene.world.node_tree.nodes.get('Background')
    sky.inputs['Color'].default_value = (.43,.62,.92,1)
    sky.inputs['Strength'].default_value = .73

    def texture(name):
        img = b.data.images.load(str(dest/(name+'.tga')))
        img.colorspace_settings.name = 'Non-Color'
        return img

    patina, stone, metal = [texture(name) for name in ('T_Patina','T_Stone_N','T_Alloy_N')]
    for name, (color, metallic, roughness, strength) in SURFACES.items():
        mat = materials[name]
        nodes, links = mat.node_tree.nodes, mat.node_tree.links
        bs = nodes.get('Principled BSDF')
        bs.inputs['Metallic'].default_value = metallic
        bs.inputs['Roughness'].default_value = roughness
        bs.inputs['Emission Color'].default_value = (*color,1)
        bs.inputs['Emission Strength'].default_value = strength
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = patina
        channels = nodes.new('ShaderNodeSeparateColor')
        links.new(tex.outputs[0], channels.inputs[0])
        tint = nodes.new('ShaderNodeMixRGB')
        tint.blend_type = 'MULTIPLY'
        tint.inputs[0].default_value = 1
        tint.inputs[1].default_value = (*color,1)
        links.new(channels.outputs[0], tint.inputs[2])
        links.new(tint.outputs[0], bs.inputs['Base Color'])
        tex = nodes.new('ShaderNodeTexImage')
        tex.image = stone if name in ('Pavement','Service','Cement') else metal
        normal = nodes.new('ShaderNodeNormalMap')
        links.new(tex.outputs[0], normal.inputs[1])
        links.new(normal.outputs[0], bs.inputs['Normal'])

    for name, (base, height) in PARTICLES.items():
        obj = objects[name]
        color = SURFACES[base][0]
        bs = materials[name].node_tree.nodes.get('Principled BSDF')
        bs.inputs['Emission Color'].default_value = (*color,1)
        bs.inputs['Emission Strength'].default_value = 10
        for f in obj.data.polygons:
            seed, rate = obj.data.uv_layers[1].data[f.loop_start].uv
            rate = 1-rate
            age = (seed+2.4*(.28+.32*rate)) % 1
            a = seed*62.831853+age*3
            offset = Vector((math.cos(a)*age*.16, math.sin(a)*age*.16, height*age*(.45+.55*rate)))
            center = f.center.copy()
            for k in f.vertices:
                v = obj.data.vertices[k]
                v.co = center + (v.co-center)*(.26*(1-age)**.5) + offset
        if name == 'Claim':
            for x,y in POINTS.values():
                cp = obj.copy()
                b.context.collection.objects.link(cp)
                cp.location = (x/100,-y/100,0)
                b.ops.mesh.primitive_cylinder_add(vertices=64,radius=1.68,depth=.02,location=(x/100,-y/100,.05))
                b.context.object.data.materials.append(materials['Steel'])
            obj.hide_render = True
        else:
            obj.location.x = -51 if name == 'DeployRed' else 51
    b.ops.mesh.primitive_plane_add(size=2000, location=(0,0,-1.23))
    backdrop = b.data.materials.new('Backdrop')
    backdrop.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value = (.025,.036,.046,1)
    b.context.object.data.materials.append(backdrop)
    b.ops.object.light_add(type='SUN',location=(-60,-70,48))
    sun = b.context.object
    sun.rotation_euler = Vector((.85,.53,-.72)).to_track_quat('-Z','Y').to_euler()
    sun.data.color = (1,.81,.62)
    sun.data.energy = 4.4
    sun.data.angle = math.radians(2.5)
    # Keep the bloom modest so all five markers remain legible.
    tree = b.data.node_groups.new('Lens','CompositorNodeTree')
    scene.compositing_node_group = tree
    tree.interface.new_socket(name='Image',in_out='OUTPUT',socket_type='NodeSocketColor')
    source = tree.nodes.new('CompositorNodeRLayers')
    glare = tree.nodes.new('CompositorNodeGlare')
    glare.inputs['Type'].default_value = 'Fog Glow'
    glare.inputs['Quality'].default_value = 'High'
    glare.inputs['Threshold'].default_value = 1.6
    glare.inputs['Strength'].default_value = .5
    glare.inputs['Size'].default_value = .35
    output = tree.nodes.new('NodeGroupOutput')
    tree.links.new(source.outputs[0],glare.inputs[0])
    tree.links.new(glare.outputs[0],output.inputs[0])

    b.ops.object.camera_add()
    cam = b.context.object
    scene.camera = cam
    cam.data.clip_end = 1400
    for name, loc, target, lens in [
        ('Foundry',(-36,-214,182),(0,-4,1.6),56),
        ('Capture',(-14,-9,3.1),(3,1,1.47),32),
        ('Deploy',(-43,-12,5.8),(-51,1,1.05),24),
    ]:
        cam.location = loc
        cam.rotation_euler = (Vector(target)-cam.location).to_track_quat('-Z','Y').to_euler()
        cam.data.lens = lens
        scene.render.filepath = str(dest/(name+'.png'))
        b.ops.render.render(write_still=True)
