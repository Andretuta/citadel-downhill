"""Assemble original-resolution review plates with the system Python + Pillow."""
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont
import numpy as np


def sky(size,stops):
    w,h=size
    strip=Image.new('RGB',(1,h))
    colors=[]
    for j in range(h):
        v=j/(h-1)
        for (a,ca),(b,cb) in zip(stops,stops[1:]):
            if a<=v<=b:
                t=(v-a)/(b-a)
                colors.append(tuple(round(i+(k-i)*t) for i,k in zip(ca,cb)))
                break
    strip.putdata(colors)
    return strip.resize((w,h))


def smoothstep(low,high,value):
    t=np.clip((value-low)/(high-low),0,1)
    return t*t*(3-2*t)


def foreground(path,backdrop):
    rgba=np.asarray(Image.open(path).convert('RGBA')).astype(np.float32)
    response,elevation,finish=np.moveaxis(rgba[:,:,:3]/255,-1,0)
    height=(elevation*560)[:,:,None]
    cream=smoothstep(.52,.63,finish)[:,:,None]
    recess=(1-smoothstep(.11,.26,finish))[:,:,None]
    pigment=np.clip((finish[:,:,None]-(.27+.38*cream))/.22,.44,1)
    light=smoothstep(.26,.76,response)[:,:,None]
    # Both plates use world elevation for aerial perspective. A low roof
    # takes the same periwinkle fill when viewed from above or from the front.
    core=np.array([56,92,230])
    shade=core+(np.array([133,142,241])-core)*(1-smoothstep(12,174,height))
    shade+=(np.array([205,198,250])-shade)*(.58*(1-smoothstep(0,61,height)))
    sky_access=smoothstep(.015,.45,response)[:,:,None]
    shade+=(np.array([157,171,247])-shade)*(.53*sky_access)
    # The deep-cut stone has a lower reflectance in skylight as well as sun.
    # Apply its albedo to the cobalt fill on the actual recessed surfaces.
    shade*=1-recess*np.array([.42,.43,.31])
    lit=np.array([255,253,246])*(1-cream)+np.array([255,247,210])*cream
    lit=lit*(1-recess)+np.array([148,166,239])*recess
    pigment=np.clip(1+(pigment-(.87-.04*cream))*.57,.76,1.035)
    rgba[:,:,:3]=(shade*(1-light)+lit*light)*(pigment*(1-recess)+recess)
    layer=Image.fromarray(np.uint8(np.clip(rgba,0,255)))
    backdrop.paste(layer,mask=layer.getchannel('A'))
    return backdrop


work,reference,output=map(Path,sys.argv[1:4])
ref=Image.open(reference).convert('RGB')
size=ref.size
sky_stops=[(0,(37,72,229)),(.46,(56,92,230)),(.72,(72,131,239)),
           (.93,(152,174,246)),(.965,(194,206,254)),(1,(205,198,250))]
render=foreground(work/'reference.png',sky(size,sky_stops))
sheet=Image.new('RGB',(size[0]*2,size[1]))
sheet.paste(ref)
sheet.paste(render,(size[0],0))
sheet.save(output/'review_compare.png')
if sys.argv[4]=='final':
    w,h,gap,label=820,735,8,45
    board=Image.new('RGB',(w*2+gap,2*(h+label)+gap),(26,35,61))
    draw=ImageDraw.Draw(board)
    fontfile=Path('C:/Windows/Fonts/segoeui.ttf')
    font=ImageFont.truetype(str(fontfile),22) if fontfile.exists() else ImageFont.load_default(size=22)
    def street_image(name):
        shot=Image.open(work/(name+'.png')).convert('RGBA')
        background=sky(shot.size,sky_stops)
        background.paste(shot,mask=shot.getchannel('A'))
        return background
    close=street_image('streets')
    detail=street_image('detail')
    x,y=close.width-detail.width-22,close.height-detail.height-52
    pen=ImageDraw.Draw(close)
    pen.rectangle((x-3,y-3,x+detail.width+3,y+detail.height+31),fill=(42,52,76))
    close.paste(detail,(x,y))
    inset_font=ImageFont.truetype(str(fontfile),18) if fontfile.exists() else ImageFont.load_default(size=18)
    pen.text((x+10,y+detail.height+3),'Western terrace   /   32 m across',font=inset_font,fill=(244,242,235))
    close.save(output/'review_closeup.png')
    for i,name in enumerate(('Front','Left three-quarter','Right three-quarter','High overview')):
        view=foreground(work/f'view{i}.png',sky((w,h),sky_stops))
        x,y=(i%2)*(w+gap),(i//2)*(h+label+gap)
        board.paste(view,(x,y))
        draw.text((x+18,y+h+7),name,font=font,fill=(232,237,246))
    board.save(output/'review_turnaround.png')
