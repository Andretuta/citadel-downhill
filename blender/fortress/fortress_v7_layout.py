"""Compose the four review pages from Cycles photographs and unmodified reference crops.
With --final, also write the art-direction iteration sheet and fold the WebGPU draw into stats.json."""
import hashlib
import json
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageOps

HERE=Path(__file__).resolve().parent
V7=HERE/'v7'
import os
REF=Path(os.environ.get('IR_REFERENCE_DIR',HERE.parent/'ref'))
DARK='#182224'; PAPER='#eeeae0'; SUB='#455348'
NAMES=['fortress_wall_bay','fortress_wall_bay_b','fortress_wall_bay_c','fortress_turret_large','fortress_turret_large_b','fortress_turret_small','aqueduct_arch','gate_arch','bastion_ramp']
TITLES=['Curtain with paired lancets','Settled curtain','Coursed culvert bay','Great turret','Weathered great turret','Watch turret','Aqueduct span','Gallery gate','Bastion ramp']


def font(size,bold=False):
    return ImageFont.truetype('C:/Windows/Fonts/'+('segoeuib.ttf' if bold else 'segoeui.ttf'),size)


def main(folder,dest):
    def pic(n): return Image.open(folder/(n+'.png')).convert('RGB')
    def canvas(w,h): return Image.new('RGB',(w,h),PAPER)
    def label(im,xy,txt,size=17,bold=False): ImageDraw.Draw(im).text(xy,txt,font=font(size,bold),fill=DARK)
    def paste(im,img,xy,wh): im.paste(ImageOps.fit(img,wh,method=Image.Resampling.LANCZOS),xy)
    frame=Image.open(REF/'frames'/'frame_01.png').convert('RGB')
    full=canvas(1664,1390)
    label(full,(14,9),'The outer ward',35,True)
    for i,(title,wide,tight) in enumerate([('Reference  /  frame 01',frame,frame.crop((1100,150,1920,950))),
                                           ('Rebuilt kit  /  Cycles',pic('full'),pic('ward'))]):
        x=8+i*832
        label(full,(x,61),title,19,True)
        paste(full,wide,(x,96),(820,461))
        paste(full,tight,(x,568),(820,800))
    full.save(dest/'review_compare_v7.png')
    zoom=canvas(1740,799)
    label(zoom,(12,8),'Great turret and curtain',35,True)
    refzoom=Image.open(REF/'audit'/'zoom_wall.png').convert('RGB')
    for i,(lab,img) in enumerate([('Reference  /  frame 01 detail',refzoom.crop((433,50,944,485))),('Staged GLB  /  low afternoon sun',pic('arcade'))]):
        x=8+i*870;label(zoom,(x,59),lab,18,True);paste(zoom,img,(x,95),(852,687))
    zoom.save(dest/'review_zoom_turret_v7.png')
    close=canvas(1740,1064);label(close,(12,9),'Coursing and culvert interior',35,True)
    for i,(lab,img) in enumerate([('Reference  /  frame 06',Image.open(REF/'crops'/'wall_moss_cliff_f06.png').crop((791,0,1420,462))),('Staged culvert  /  dressed ring, splayed returns and cobbled invert',pic('invert'))]):
        x=8+870*i;label(close,(x,60),lab,18,True);paste(close,img,(x,96),(852,568))
    for j,(name,lab) in enumerate([('visibility','R   /   Ambient visibility'),('joints','G   /   Stone face and mortar'),('patina','B   /   Moss and weathering')]):
        x=8+j*578;label(close,(x,697),lab,20,True);paste(close,pic(name),(x,740),(565,298))
    close.save(dest/'review_close_masonry_v7.png')
    kit=canvas(1584,1281);label(kit,(14,8),'Fortress kit',35,True)
    for i,(n,title) in enumerate(zip(NAMES,TITLES)):
        x=8+i%3*526;y=68+i//3*403
        paste(kit,pic(n),(x,y),(514,351));label(kit,(x,y+355),title,20,True)
    kit.save(dest/'review_kit_v7.png')


ROUNDS=['first','second','final']
ITERATION_VIEWS=[('full','Outer ward'),('ward','Curtain and turret'),('arcade','Turret arcade'),
                 ('invert','Culvert invert'),('patina','Moss and weathering mask')]


def iteration_sheet(work,dest,width=400):
    """One sheet of the same five photographs across the three art-direction rounds, uncropped."""
    rows=[[Image.open(work/r/(n+'.png')).convert('RGB') for r in ROUNDS] for n,_ in ITERATION_VIEWS]
    heights=[round(width*row[0].height/row[0].width) for row in rows]
    left=150;top=96;gap=8
    sheet=Image.new('RGB',(left+3*(width+gap),top+sum(heights)+gap*len(rows)),PAPER)
    draw=ImageDraw.Draw(sheet)
    draw.text((14,8),'Art-direction rounds',font=font(32,True),fill=DARK)
    for i,r in enumerate(ROUNDS):
        draw.text((left+i*(width+gap),58),r.capitalize(),font=font(20,True),fill=DARK)
    y=top
    for (_,title),row,h in zip(ITERATION_VIEWS,rows,heights):
        draw.multiline_text((14,y+4),title.replace(' ','\n',1),font=font(18,True),fill=SUB,spacing=2)
        for i,img in enumerate(row):
            sheet.paste(img.resize((width,h),Image.Resampling.LANCZOS),(left+i*(width+gap),y))
        y+=h+gap
    sheet.save(dest/'review_iterations_v7.png')


def attach_webgpu():
    """Fold the Three WebGPU smoke result into stats.json only when it drew these exact bytes."""
    stats_path=V7/'stats.json'
    stats=json.loads(stats_path.read_text())
    gpu=json.loads((V7/'.work'/'webgpu.json').read_text())
    disk={p.stem:hashlib.sha256(p.read_bytes()).hexdigest() for p in V7.glob('*.glb')}
    drawn={n.removesuffix('.glb'):a for n,a in gpu['assets'].items()}
    problems=[]
    if not set(disk)==set(stats['assets'])==set(drawn):
        problems.append(f'asset sets differ: disk {sorted(disk)}, stats {sorted(stats["assets"])}, webgpu {sorted(drawn)}')
    for name in sorted(set(disk)&set(stats['assets'])&set(drawn)):
        rec,g=stats['assets'][name],drawn[name]
        if not disk[name]==rec.get('sha256')==g.get('sha256'):
            problems.append(f'{name}: disk {disk[name][:12]}, stats {str(rec.get("sha256"))[:12]}, webgpu {str(g.get("sha256"))[:12]}')
        elif g['triangles']!=rec['triangles'] or g['drawn_triangles']!=rec['triangles']:
            problems.append(f'{name}: stats {rec["triangles"]} triangles, WebGPU loaded {g["triangles"]} and drew {g["drawn_triangles"]}')
    if gpu.get('validation_errors') or gpu.get('backend')!='WebGPU':
        problems.append(f'WebGPU run not clean: backend {gpu.get("backend")}, errors {gpu.get("validation_errors")}')
    if problems:
        raise SystemExit('stats.json left unchanged; rerun verify and the loader on the final GLBs.\n'+'\n'.join(problems))
    for name,rec in stats['assets'].items():
        rec['webgpu']={k:drawn[name][k] for k in ('drawn_triangles','pixel_coverage','texture_sizes')}
    stats['webgpu_verification']={'matched_by':'sha256 of each GLB on disk, in stats.json and as hashed in the page',
                                  **{k:gpu[k] for k in ('backend','three_revision','browser','readback','validation_errors')}}
    stats_path.write_text(json.dumps(stats,indent=2)+'\n')
    print('stats.json: WebGPU draw of all',len(disk),'GLBs matched by SHA-256')


if __name__=='__main__':
    folder=V7/'.work'/sys.argv[1]
    final='--final' in sys.argv
    main(folder,V7 if final else folder)
    if final:
        iteration_sheet(V7/'.work',V7)
        attach_webgpu()
