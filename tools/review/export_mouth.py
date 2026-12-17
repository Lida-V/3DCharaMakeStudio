# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright Lida. Run in a background Blender session on an inspection copy.
import bpy, sys, math, json, hashlib, struct
import numpy as np
from pathlib import Path

def export(cfg, dst):
    objects = bpy.data.objects
    parts = [(objects[item['object']],item['roles']) for item in cfg['parts']]
    face, upper, lower = [v[0] for v in parts[:3]]
    arm = objects[cfg['armature']]
    jaw = arm.pose.bones[cfg['jaw']]
    auto = arm.pose.bones[cfg['auto']]
    driver = next(d for d in arm.animation_data.drivers if d.data_path == auto.path_from_id('rotation_euler') and d.array_index==0)
    keys=face.data.shape_keys.key_blocks
    names=cfg['poses']
    paths=cfg.get('paths',[])
    segments={}
    if paths:
        a,b=paths
        left,right=cfg['landmarks'][2:4]
        edges={tuple(sorted(edge.vertices)) for edge in face.data.edges}
        for path,mid,tag in zip(paths,cfg['landmarks'],['topLip','bottomLip']):
            assert path[0]==left and path[-1]==right and mid in path and len(set(path))==len(path)
            for i,j in zip(path,path[1:]):
                assert tuple(sorted((i,j))) in edges
                segments[tuple(sorted((i,j)))]=tag
        assert set(a)&set(b)=={left,right}
        rings=cfg['lipRings']
        assert set(rings[0])==set(a+b)
        column={v:c for ring in rings for c,v in zip(rings[0],ring,strict=True)}
        def lip_role(tri):
            return segments[tuple(sorted({column[v] for v in tri.vertices}))]
    def lengths(q,path):
        steps=np.diff(q[path],axis=0)
        d=np.linalg.norm(steps,axis=1)
        if d.min()<1e-7:raise ValueError("Collapsed lip edge")
        mid=len(steps)//2
        return [float(d.sum()),float(abs(d[:mid].sum()-d[-mid:].sum()))]
    def set_pose(name,t,mode,deg=0):
        driver.mute=mode!='mixed'
        if driver.mute:auto.rotation_euler[0]=0
        jaw.rotation_euler[0]=math.radians(deg*t) if mode=='bone' else 0
        for n in names:keys[n].value=t if mode!='bone' and n==name else 0
        arm.update_tag()
        bpy.context.view_layer.update()
    def xyz(o):
        ev=o.evaluated_get(bpy.context.evaluated_depsgraph_get())
        q=np.empty((len(ev.data.vertices),3),'f')
        ev.data.vertices.foreach_get('co',q.ravel())
        m=np.array(ev.matrix_world)
        p=q[:len(o.data.vertices)]@m[:3,:3].T+m[:3,3]
        return p[:,[0,2,1]]*[1000,1000,-1000]
    def allpos():return np.vstack([xyz(o) for o,_ in parts])
    set_pose('',0,'mixed')
    base=allpos()
    origin=arm.matrix_world@jaw.bone.head_local
    axis=(arm.matrix_world.to_3x3()@jaw.bone.matrix_local.to_3x3().col[0]).normalized()
    if axis.x<.999999:raise ValueError('Requires world +X jaw hinge')
    pivot=[1000*origin.z,-1000*origin.y]
    weights=[]; batches=[]; indices=[]; offset=0; start=0
    for ob,roles in parts:
        me=ob.data
        g=ob.vertex_groups.get(jaw.name)
        for v in me.vertices:
            weights.append(next((s.weight for s in v.groups if g and s.group==g.index),0))
        groups={}
        for tri in me.loop_triangles:
            role=roles[min(tri.material_index,len(roles)-1)]
            if ob==face and paths and role=='line':role=lip_role(tri)
            groups.setdefault(role,[]).extend(offset+i for i in tri.vertices)
        for role,ids in groups.items():
            batches.append([role,start,len(ids)])
            start+=len(ids);indices.extend(ids)
        offset+=len(me.vertices)
    u=len(face.data.vertices);l=u+len(upper.data.vertices);e=l+len(lower.data.vertices)
    ids=cfg['landmarks']+[u,l-1,l,e-1]
    angles=[]; deltas=[]; tests=[]
    for index,n in enumerate(names):
        set_pose(n,1,'mixed')
        deg=math.degrees(auto.rotation_euler.x)
        angles.append(deg)
        set_pose(n,1,'shape')
        deltas.append(allpos()-base)
        for mode in ['bone','shape','mixed']:
            for s in [0,.25,.5,.75,1,.75,.5,.25,0]:
                set_pose(n,s,mode,deg)
                q=np.vstack([xyz(x) for x in (face,upper,lower)])
                record=[float(q[ids[0],1]-q[ids[1],1]),float(np.linalg.norm(q[ids[2]]-q[ids[3]])),float(np.linalg.norm(q[ids[4]]-base[ids[4]]))]
                for a,b in [(u,l),(l,e)]:record.append(float(np.linalg.norm(q[a:b]-base[a:b],axis=1).max()))
                for path in paths:record.extend(lengths(q,path))
                tests.append([index,mode,s,record])
    source=Path(bpy.data.filepath)
    info=dict(format=1,name=cfg['name'],source=source.name,sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
              n=len(base),count=len(indices),batches=batches,ids=ids,angles=angles,poses=names,pivot=pivot,jawEaseIn=float(arm.get('jaw_ease_in',0.0)),
              center=cfg['center'],span=cfg['span'],tests=tests,paths=paths)
    if "Chin_ViewPitch" in keys and "chin_pitch_span_deg" in face:
        # Optional sparse, pre-skinning displacement in viewer coordinates.
        key=keys["Chin_ViewPitch"]
        if abs(key.value)>1e-5: raise ValueError("Export the jaw at zero pitch")
        def raw(k):
            v=np.empty((len(k.data),3),'f')
            k.data.foreach_get('co',v.ravel())
            return v
        diff=(raw(key)-raw(key.relative_key))@np.array(face.matrix_world.to_3x3()).T
        diff=diff[:,[0,2,1]]*[1000,1000,-1000]
        info['chinPitch']=dict(span=list(face['chin_pitch_span_deg']),points=[
            [int(i),*diff[i].tolist()] for i in np.flatnonzero(np.linalg.norm(diff,axis=1)>1e-6)])
    header=json.dumps(info,ensure_ascii=False,separators=(',',':')).encode('utf8')
    header+=b' '*(-len(header)%4)
    dst.parent.mkdir(exist_ok=True,parents=True)
    with dst.open('xb') as stream:
        stream.write(struct.pack('<4sI',b'JAW1',len(header)));stream.write(header)
        for array in [base,weights,*deltas]:stream.write(np.asarray(array,dtype='<f4').tobytes())
        stream.write(np.asarray(indices,dtype='<u4').tobytes())
    print('review',info['n'],len(tests),angles,source.name,info['sha256'])

if __name__=='__main__':
    config,output=sys.argv[sys.argv.index('--')+1:]
    export(json.loads(Path(config).read_text(encoding='utf-8-sig')),Path(output))
