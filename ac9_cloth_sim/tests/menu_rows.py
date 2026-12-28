# SPDX-License-Identifier: GPL-3.0-or-later
"""Every row of the right-click menus, with what it was opened on: for the contracts (test_context_contracts.py), the
tooltip test (test_context_tips.py) and the text catalog's right-click section."""
import json
import types

import bpy

from ac9_cloth_sim import draft_tool as T
from ac9_cloth_sim.core import draft as D,iline as IL,dart as DA,spec as S
from symmetry_fixture import fixture


def key(tool,hit,row):
    props={k:v for k,v in row[3].items() if k not in ('piece','line','corner','vertex','thing','items','_off')}
    return json.dumps([tool,hit[0],row[1],row[2],props],sort_keys=True)


def inventory(rows=None):
    """{contract key: operator} of every row a pattern hit gives; rows: a list that gets (tool, hit, row) of each."""
    found={}
    def add(tool,hit,row):
        if row is None:return
        found[key(tool,hit,row)]=row[1]
        if rows is not None:rows.append((tool,hit,row))
    for closed in (False,True):
     for smooth in (False,True):
      for hole in ((False,True) if closed else (False,)):
        sp,n,l,_=fixture('self',closed=closed)
        if smooth:
            IL.set_smooth(sp,n,l,1,True);D.set_smooth(sp,n,1,True)
        if hole:D.set_hole(sp,n,l,True)
        hits=[('piece',n),('edge',n,'E2',.3),('corner',n,1),('handle',n,'E2',0),
              ('iline',n,l,0),('inode',n,l,1),('ihandle',n,l,0,0),('iend',n,l,'start'),('notch',n,'N1')]
        for tool in ('EDIT_PATTERN','TRANSFORM_PATTERN','DRAW'):
         for hit in hits:
          for row in T.menu_items(sp,hit,tool):
            add(tool,hit,row)
    sp,n,l,_=fixture('self')
    pc=D.piece(sp,n)
    joint=D.add_internal(sp,n,[D.corners(pc)[0].tolist(),[80,80]],mirror=False)
    for hit in [('corner',n,0),('inode',n,joint,0)]:
        for row in T.menu_items(sp,hit,'EDIT_PATTERN'):
            add('EDIT_PATTERN',hit,row)
    sp,n,l,_=fixture('self')
    for p in sp['pieces']:p['internals']=[]
    DA.add_dart(sp,n,'E2',.3,width=20,length=40)
    dt=DA.find_darts(sp,n)[0]
    for hit in [('edge',n,dt['leg_edges'][0],.2),('corner',n,dt['apex'])]:
      for row in T.menu_items(sp,hit,'EDIT_PATTERN'):
        add('EDIT_PATTERN',hit,row)
    sp,n,l,_=fixture('self')                         # a notch on an internal line (0.8.0)
    from ac9_cloth_sim.core import line_notch as LN
    nid=next(iter(LN.add(sp,n,l,.5,twins=False).values()))
    for tool in ('EDIT_PATTERN','TRANSFORM_PATTERN','DRAW'):
        for row in T.menu_items(sp,('inotch',n,l,nid),tool):
            add(tool,('inotch',n,l,nid),row)
    sp,n,l,_=fixture('pair_x')
    for tool in ('EDIT_PATTERN','TRANSFORM_PATTERN','DRAW'):
        for row in T.menu_items(sp,('piece',n),tool):
            add(tool,('piece',n),row)
    return found


# the add-on's menus all_rows() covers; a new one is added there and here (test_context_tips.py: none is missing)
MENUS={'AC9_MT_SimContext','AC9_MT_SimContextState','AC9_MT_SimButtonContext','AC9_MT_SimGuideContext'}


HIT_JA={'piece':'ピース','edge':'辺','corner':'角','handle':'辺のハンドル','iline':'内部線','inode':'内部線の点','ihandle':'内部線のハンドル',
        'iend':'内部線の端','notch':'合印','inotch':'内部線の合印','placed':'3D に置いたピース','garment':'着せたピース','seam':'縫い目',
        'measure':'採寸の線・テープ','state':'状態のサブメニュー','all':'メニューの末尾','button':'ボタン','guide':'配置ガイド（編集中）','box_guide':'箱の配置ガイド（編集中）','no_guide':'ガイドの編集中、何もない所'}


def all_rows():
    """[(kind, tool, hit, label, operator, properties as set on the button)] of every right-click row: the pattern's
    hits (inventory), a placed and a dressed piece, a seam, a measurement, the states' submenu and the last two."""
    rows=[];inventory(rows)
    sp,n,l,_=fixture('self')
    e=[x['id'] for x in D.piece(sp,n)['edges']][:2]
    side=lambda x:{'piece':n,'from':[x,0.],'to':[x,1.],'dir':1}
    sp['seams']=[dict(id='U1',a=side(e[0]),b=side(e[1]),source='user',check='')]
    was=T._experimental
    T._experimental=lambda:True                      # Band on Edge's row too
    try:
        for hit in (('placed',n),('garment',n),('seam','U1','a'),('measure','tape:T'),('measure','item:bust')):
            rows+=[('',hit,r) for r in T.menu_items(sp,hit) if r is not None]
    finally:T._experimental=was
    out=[(hit[0],tool,hit,r[0],r[1],dict(T.action_kwargs(r[2]),**{k:v for k,v in r[3].items() if not k.startswith('_')}))
         for tool,hit,r in rows if not r[1].startswith('MENU:')]
    out+=[('state','',('placed',n),label,'ac9_cloth_sim.piece_state',{'state':k}) for label,k,_cur in T.state_rows(sp,n)]
    out+=[('all','',('piece',n),'Select All','ac9_cloth_sim.select_all_pieces',{'action':'SELECT'}),
          ('all','',('piece',n),'Deselect All','ac9_cloth_sim.select_all_pieces',{'action':'DESELECT'})]
    # the buttons' own menu (button_tool.py): what its draw puts there
    from ac9_cloth_sim import button_tool
    got=[]
    class Layout:
        def operator(self,op,text='',**kw):
            got.append((text,op,types.SimpleNamespace()));return got[-1][2]
        def separator(self,**kw):pass
        def prop(self,data,name,text='',**kw):       # a setting's row: its own name and tooltip
            got.append((text or data.bl_rna.properties[name].name,'prop:'+name,types.SimpleNamespace()))
    button_tool.AC9_MT_SimButtonContext.draw(types.SimpleNamespace(layout=Layout()),bpy.context)
    out+=[('button','',('button',''),text,op,dict(vars(props))) for text,op,props in got]
    # Edit Guides' own menu (guide_edit.py): a pair, a box alone, no guide
    from ac9_cloth_sim import guide_edit as GE
    was=(GE.picked,GE.live,dict(GE._menu))
    polls=dict(guide_make_pair=False,guide_unpair=True,guide_set_shape=True)
    real,GE.bpy=GE.bpy,types.SimpleNamespace(ops=types.SimpleNamespace(ac9_cloth_sim=types.SimpleNamespace(
        **{k:types.SimpleNamespace(poll=lambda k=k:polls[k]) for k in polls})))
    try:
        GE.picked=lambda:['G']
        for kind,on,g,pair in (('guide',True,{},True),('box_guide',True,{'shape':'box'},False),('no_guide',False,{},True)):
            GE.live=lambda g=g:{'G':g}
            polls.update(guide_make_pair=not pair,guide_unpair=pair);GE._menu['on']=on;got.clear()
            GE.AC9_MT_SimGuideContext.draw(types.SimpleNamespace(layout=Layout()),bpy.context)
            for text,op,props in got:
                row=(kind,'',(kind,''),text or getattr(bpy.types,'AC9_CLOTH_SIM_OT_'+op.split('.')[1]).bl_label,op,dict(vars(props)))
                if row not in out:out.append(row)
    finally:
        GE.bpy=real;GE.picked,GE.live=was[:2];GE._menu.update(was[2])
    return out


def tip_of(context,row):
    """The tooltip Blender shows on that row, through the operator the menu gives the button."""
    _kind,_tool,hit,_label,op,props=row
    if op.startswith('prop:'):
        return bpy.app.translations.pgettext_tip(context.scene.bl_rna.properties[op[5:]].description)
    from ac9_cloth_sim import measure_edit as ME,store
    was,sel,get=T._menu['hit'],ME.sel,store.get
    T._menu['hit']=hit
    if hit[0]=='measure':ME.sel=lambda c:hit[1]      # its rows act on the selected one, the one clicked
    if _label=='Fill Hole':                          # a piece with that hole, as the menu was opened on
        store.get=lambda c:({'pieces':[{'name':props['piece'],'internals':[{'id':props['line'],'hole':True}]}]},{})
    try:return T.operator_tip(context,op,props)
    finally:T._menu['hit'],ME.sel,store.get=was,sel,get
