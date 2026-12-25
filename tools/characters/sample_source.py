"""Sample source clips at 60 Hz into npz: world matrices (cm) of the core bones."""
import bpy,sys,os
import numpy as np
from mathutils import Matrix
d,*names=sys.argv[sys.argv.index('--')+1:]
B=['pelvis','spine_01','spine_02','spine_03','neck_01','head']+[b+s for s in('_l','_r') for b in('clavicle','upperarm','lowerarm','hand','thigh','calf','foot','ball')]
for n in names:
    bpy.ops.wm.read_factory_settings(use_empty=True);bpy.ops.import_scene.fbx(filepath=f'{d}/{n}.fbx')
    sc=bpy.context.scene;a=[o for o in sc.objects if o.type=='ARMATURE'][0]
    f0,f1=a.animation_data.action.frame_range;fps=sc.render.fps/sc.render.fps_base;T=(f1-f0)/fps
    k=int(round(T*60));M=np.zeros((k+1,len(B),4,4))
    C=Matrix.Scale(100,4)
    rest=np.array([(C@a.matrix_world@a.data.bones[b].matrix_local) for b in B])
    for i in range(k+1):
        f=f0+(f1-f0)*i/k;sc.frame_set(int(f),subframe=f-int(f))
        for j,b in enumerate(B): M[i,j]=np.array(C@a.matrix_world@a.pose.bones[b].matrix)
    def orth(X):
        R=X[...,:3,:3];return np.concatenate([np.concatenate([R/np.linalg.norm(R,axis=-2,keepdims=True),X[...,:3,3:]],-1),X[...,3:,:]],-2)
    np.savez(f'{d}/{n}.npz',M=orth(M),rest=orth(rest),bones=B,T=T)
    p=lambda b:M[:,B.index(b),:3,3]
    fl=p('foot_l')-p('pelvis');q=np.concatenate([fl,p('foot_r')-p('pelvis')],1);L=[]
    for lag in range(20,min(k-5,110)):
        L.append((np.abs(q[lag:]-q[:-lag]).mean(),lag))
    print('CLIP %-16s T %.2f best lags %s footz %.0f-%.0f rest %.0f pelvisz %.0f-%.0f rest %.0f foot_y %.0f..%.0f foot_lx %.0f..%.0f rootdrift %s'%(n,T,[(round(l/60,3),round(e,1)) for e,l in sorted(L)[:3]],p('foot_l')[:,2].min(),p('foot_l')[:,2].max(),rest[B.index('foot_l'),2,3],p('pelvis')[:,2].min(),p('pelvis')[:,2].max(),rest[0,2,3],p('foot_l')[:,1].min(),p('foot_l')[:,1].max(),p('foot_l')[:,0].min(),p('foot_l')[:,0].max(),np.round(p('pelvis')[-1]-p('pelvis')[0],1)))
