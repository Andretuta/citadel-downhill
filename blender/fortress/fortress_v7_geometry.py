"""Pass 7 geometry in Blender metres. All crown dimensions are above the collision drum."""
import math
import random

import numpy as np
from mathutils import Vector
import build_fortress as kit

TAU = math.tau
STONE, TRIM, MOSS = kit.STONE, kit.TRIM, kit.MOSS


class Masonry(kit.Fabric):
    def __init__(self):
        super().__init__()
        self.chart = {}
        self.radial = set()
        self.courses = []
        self.sockets = []
        self.buttresses = []

    def uv_at(self, pos, uv):
        self.chart[tuple(round(float(p), 5) for p in pos)] = uv


def stone(g, at, w, h, rand, round_face=False, rag=.7):
    """A buried heel, a narrow worn arris and the intact quarry face."""
    chip = min(.119, w*.14, h*.30)*rag
    head = rand.uniform(.32, 1)*chip
    tail = rand.uniform(.20, 1)*chip
    outline = [(head/w,0), (1,rand.uniform(.001,.025)/h), (1,1-tail/h),
               (1-tail/w,1), (0,1-rand.uniform(.002,.023)/h), (0,head/h)]
    relief = rand.uniform(.020,.042)
    tilt = rand.uniform(-.010,.010)
    bevel = rand.uniform(.018,.041)
    cell = rand.randrange(24)
    phase, flip = rand.random()*.065, rand.choice((-1,1))
    def chart(p, u, v):
        if flip < 0:
            u = 1-u
        g.uv_at(p, ((cell%4+.04+phase+.84*u)/4, 1-(cell//4+.94-.88*v)/8))
    back, face = [], []
    for u,v in outline:
        back.append(at(u,v,-.014))
        uu = bevel/w+(1-2*bevel/w)*u
        vv = bevel/h+(1-2*bevel/h)*v
        p = at(uu,vv,relief+tilt*(uu-.5)+rand.uniform(-.005,.005))
        face.append(p)
        chart(p,uu,vv)
    middle = at(.50,.50,min(.050,relief+rand.uniform(.005,.018)))
    chart(middle,.50,.50)
    k=len(outline)
    faces=[(j,(j+1)%k,(j+1)%k+k,j+k) for j in range(k)]
    faces.extend((k+j,k+(j+1)%k,2*k) for j in range(k))
    faces.append(tuple(reversed(range(k))))
    g.part(back+face+[middle],faces,STONE,rand.uniform(.65,.99))
    g.tones[-1]=.199  # closed during normal reconstruction, removed before baking
    # Actual mortar bed subdivided at each head joint so vertex AO spans the
    # narrow visible joints instead of interpolating across a 24-metre wall.
    bed=[at(u,v,-.008) for u,v in [(-.011/w,-.012/h),(1+.011/w,-.012/h),
                                      (1+.011/w,1+.012/h),(-.011/w,1+.012/h)]]
    g.part(bed,[(0,1,2,3)] if round_face else [(3,2,1,0)],STONE,.55,0)
    if round_face:
        g.radial.update(tuple(round(float(k),5) for k in p) for p in face+[middle])


def bond(low,high,count,rand):
    sizes=np.array([rand.uniform(.71,1.26) for i in range(count)])
    return low+(high-low)*np.r_[0,np.cumsum(sizes)/sizes.sum()]


def head_joints(width,target,rand,row):
    cuts=[0]
    cursor=target*(.45 if row%2 else .91)*rand.uniform(.82,1.15)
    while cursor<width-.32:
        cuts.append(cursor)
        cursor+=target*rand.uniform(.68,1.28)
    return cuts+[width]


def footing(z):
    return 1.045-.53*max(0,1-max(0,z)/4.5)**1.36


def hole_half(hole,z):
    y,kind=hole
    if kind=='drain':
        r=kit.DRAIN_R+.45
        return math.sqrt(max(0,r*r-max(0,z-kit.DRAIN_SPRING)**2)) if z<kit.DRAIN_SPRING+r else 0
    if not 5.07<=z<=7.34:
        return 0
    return .34*min(1,max(0,(7.34-z)/.43))


def lancet(g,y):
    # A splayed aperture 0.78 m deep with a pointed head, sill and two jambs.
    outer=[(y-.34,5.06),(y-.34,6.91),(y,7.34),(y+.34,6.91),(y+.34,5.06)]
    inner=[(y-.215,5.18),(y-.215,6.88),(y,7.15),(y+.215,6.88),(y+.215,5.18)]
    rear=[(y-.145,5.26),(y-.145,6.85),(y,7.04),(y+.145,6.85),(y+.145,5.26)]
    for i in range(5):
        j=(i+1)%5
        coords=[(.998,*outer[i]),(.998,*outer[j]),(.991,*inner[j]),(.991,*inner[i]),
                (1.82,*rear[j]),(1.82,*rear[i])]
        g.part(coords,[(0,1,2,3),(3,2,4,5)],STONE,.83)
    g.part([(1.821,*p) for p in rear],[(0,1,2,3,4)],STONE,.42,0)


def return_faces(g):
    """Tile a registered scan across the cliffward wall and both bond returns."""
    heights=[0,2.68,5.36,8.04,10.72,12.42]
    for low,high in zip(heights,heights[1:]):
        for a,b in zip((0,7.2,14.4,21.6),(7.2,14.4,21.6,24)):
            g.part([(5.842,a,low),(5.842,b,low),(5.842,b,high),(5.842,a,high)],
                   [(0,1,2,3)],STONE,.196)
        for y in (0,24):
            vs=[(footing(low),y,low),(5.842,y,low),(5.842,y,high),(footing(high),y,high)]
            g.part(vs,[(0,1,2,3)] if y==0 else [(3,2,1,0)],STONE,.196)


def curtain(variant):
    g=Masonry()
    rand=random.Random(7371+variant)
    g.sockets=[(5.37,18.15),(3.78,16.31),(19.28,)][variant]
    holes=[(y,'slit') for y in g.sockets]
    if variant==2:
        holes.append((kit.DRAIN_Y,'drain'))
        kit.culvert(g,kit.DRAIN_Y,kit.DRAIN_SPRING,kit.DRAIN_R)
    holes.sort()
    g.block(.66,5.84,0,24,-2.8,.03,tone=.54,mask=0)
    cuts=sorted([0,24]+[v for y,kind in holes for v in
                        (y-(kit.DRAIN_R if kind=='drain' else .34),y+(kit.DRAIN_R if kind=='drain' else .34))])
    for a,b in zip(cuts,cuts[1:]):
        opening=next((kind for y,kind in holes if a<y<b),None)
        if opening=='drain':
            continue
        start=len(g.faces)
        g.block(1.83 if opening else 1.40,5.84,a,b,0,12.43,mask=0)
        if a==0 or b==24:
            for index in reversed(range(start,len(g.faces))):
                if any(all(abs(g.verts[v][1]-y)<.00001 for v in g.faces[index]) for y in (0,24)):
                    g.discard_face(index)
        if opening=='slit':
            g.block(1.39,1.85,a,b,0,5.05,mask=0)
            g.block(1.39,1.85,a,b,7.34,12.43,mask=0)
    for y in g.sockets:
        lancet(g,y)
    return_faces(g)
    boundaries=bond(0,12.42,[31,32,30][variant],rand)
    # Align two actual bedding joints to the sill and springing without
    # introducing tiny slivers all the way along the curtain.
    for z in ((5.07,7.34,kit.DRAIN_SPRING+kit.DRAIN_R+.45) if variant==2 else (5.07,7.34)):
        boundaries[np.argmin(abs(boundaries-z))]=z
    def settlement(y,z):
        fade=math.sin(math.pi*y/24)**2*math.sin(math.pi*z/12.42)
        return .079*fade*(math.sin(y*.69+variant)+.51*math.sin(y*1.23+z*.50))
    for row,(low,high) in enumerate(zip(boundaries,boundaries[1:])):
        g.courses.append((float(low),float(high)))
        active=[item for item in holes if hole_half(item,(low+high)/2)>0 or hole_half(item,low+.0001)>0]
        for section in range(len(active)+1):
            def ends(z):
                a=active[section-1][0]+hole_half(active[section-1],z) if section else 0
                b=active[section][0]-hole_half(active[section],z) if section<len(active) else 24
                return a,b
            bottom_left,bottom_right=ends(low+.0001)
            top_left,top_right=ends(high-.0001)
            left,right=max(bottom_left,top_left),min(bottom_right,top_right)
            div=head_joints(right-left,rand.uniform(.83,1.18),rand,row)
            if variant==1 and 3.8<low<10.5:
                crack=9.8+.28*low+.12*math.sin(low*1.7)-left
                if .45<crack<right-left-.45:
                    div=sorted([d for d in div if d in (0,right-left) or abs(d-crack)>.33]+[crack])
            for l,r in zip(div,div[1:]):
                def at(u,v,d):
                    z=low+.010+v*(high-low-.020)
                    a,b=ends(z)
                    first=a if l==0 else left+l
                    last=b if r==div[-1] else left+r
                    along=first+.011+u*(last-first-.022)
                    move=settlement(along,z)
                    if any(abs(along-y)<2.4 for y,_ in holes):
                        move*=min(1,min(abs(along-y) for y,_ in holes)/2.4)
                    return (footing(z)-d,along,z+move)
                stone(g,at,r-l,high-low,rand)
    # Continuous dressed walk and canted heel stones read as one horizontal line.
    for j in range(40):
        y=(j+.5)*24/40
        g.loft([[(x,y+dy,z) for x,dy in [(face,-width),(1.43,-width),(1.43,width),(face,width)]]
                for z,face,width in [(11.63,1.005,.095),(12.12,.69,.115),(12.45,.49,.143)]],STONE,.78)
    g.block(.47,6,0,24,12.42,12.69,TRIM)
    g.block(.55,1.16,0,24,12.69,13.38,STONE)
    g.block(5.44,5.93,0,24,12.69,13.15,STONE)
    for j in range(20):
        a=j*1.2+.009; b=(j+1)*1.2-.009
        g.block(.495,.59,a,b,12.74,13.35,TRIM,edge=.017,tone=rand.uniform(.75,.98))
    for j in range(28):
        y=(j+.5)*24/28
        width=rand.uniform(.51,.60)
        h=14 if j==1 else rand.uniform(13.915,13.99)
        if variant==1 and j==16:
            h-=.16
        g.block(.53,1.18,y-width/2,y+width/2,13.365,h,TRIM,edge=.024,tone=rand.uniform(.79,.99))
    kit.talus(g,variant)
    kit.talus(g,variant,back=True)
    return g


def annulus(g,section,n,mat):
    # Closed radial sweep: n rings at the same angles kit.sector(0,TAU,n) used,
    # minus its duplicate seam ring and the two buried end-cap ngons.
    rings=[[(r*math.cos(TAU*i/n),r*math.sin(TAU*i/n),z) for r,z in section] for i in range(n)]
    g.loft(rings,mat,1,closed=True)


def turret(large,variant=0):
    g=Masonry()
    rand=random.Random(991+int(large)*32+variant)
    r,h,spring,n=(5.55,18,13.62,26) if large else (2.40,14,11.53,18)
    base,neck=(4.47,4.03) if large else (2.00,1.84)
    soffit,collar_top=(15.95,17.37) if large else (12.60,13.55)
    def radius(z):
        f=max(0,z)/spring
        return neck+(base-neck)*(1-min(f,1))**1.4
    levels=bond(0,spring,34 if large else 29,rand)
    core=[(base-.10,-2.80)]+[(radius(z)-.079,z) for z in levels[::4]]+[(neck-.079,spring+.04),(neck-.079,soffit+.03)]
    g.disc(core,96 if large else 64,tone=.52)
    g.face_masks[:]=[0]*len(g.faces)
    for row,(low,high) in enumerate(zip(levels,levels[1:])):
        g.courses.append((float(low),float(high)))
        ring=radius((low+high)/2)
        count=round(TAU*ring/(rand.uniform(.86,1.05) if large else rand.uniform(.78,.90)))
        widths=np.asarray([rand.uniform(.71,1.27) for _ in range(count)])
        cuts=TAU*np.r_[0,np.cumsum(widths)/sum(widths)]+rand.uniform(-.57,.57)
        for a,b in zip(cuts,cuts[1:]):
            def at(u,v,d):
                t=a+.010/ring+u*(b-a-.020/ring)
                z=low+.010+v*(high-low-.020)
                z+=math.sin(math.pi*z/spring)*(.045*math.sin(3*t+variant)+.024*math.sin(7*t-.24*z))
                rr=radius(z)+d
                return (rr*math.cos(t),rr*math.sin(t),z)
            stone(g,at,ring*(b-a),high-low,rand,True)
    lip=.17 if large else .08
    annulus(g,[(neck-.13,spring-.15),(neck+lip*.22,spring-.15),(neck+lip,spring-.075),
               (neck+lip,spring+.075),(neck+.015,spring+.11),(neck-.13,spring+.11)],n*4,STONE)
    # Narrow compound brackets and actual recessed arch soffits. Each vault
    # follows the circular plan, returning to the drum behind the springers.
    pitch=TAU/n
    for i in range(n):
        t=i*pitch
        def p(rad,ang,z): return (rad*math.cos(ang),rad*math.sin(ang),z)
        for_ring=[(spring+.025,neck+.055,.093),(spring+.20*(soffit-spring),neck+.24*(r-neck),.102),
                  (spring+.72*(soffit-spring),r-.27*(r-neck),.125),(soffit+.08,r-.035,.137)]
        g.loft([[p(rr,t+ang*pitch,z) for rr,ang in [(neck-.14,-w),(outer,-w),(outer,w),(neck-.14,w)]]
                for z,outer,w in for_ring],STONE,rand.uniform(.78,.97))
        arch=[]
        for j in range(9):
            angle=math.pi*j/8
            ang=t+pitch*(.5-.365*math.cos(angle))
            z=soffit-(.54 if large else .23)+(.47 if large else .205)*math.sin(angle)
            outer=r-(.16 if large else .08)-(.12 if large else .036)*(1-math.sin(angle))
            arch.append([p(neck-.065,ang,z),p(outer,ang,z),p(r-.035,ang,soffit+.03),p(neck-.065,ang,soffit+.03)])
        g.loft(arch,STONE,.78)
    # A jointed fascia, a vertical shadow groove and two very narrow drip edges.
    d=soffit; top=collar_top
    annulus(g,[(neck-.19,d-.03),(r-.055,d-.03),(r,d+.015),(r,d+.15),
               (r-.075,d+.175),(r-.075,top-.18),(r-.025,top-.15),(r-.025,top-.08),
               (r-.075,top-.055),(r-.075,top),(r-.66,top),(r-.66,d-.03)],n*4,TRIM)
    for row in range(2):
        z0,z1=(d+.17,d+(top-d)*.57) if not row else (d+(top-d)*.57+.025,top-.181)
        for j in range(n+4):
            a=(j+.5*row)*TAU/(n+4)
            b=a+TAU/(n+4)
            kit.sector(g,[(r-.09,z0),(r-.041,z0+.02),(r-.041,z1-.015),(r-.09,z1)],
                       a+.002,b-.002,3,TRIM,rand.uniform(.73,.99))
    g.disc([(r-.60,top-.46),(r-.60,top-.41)],n*4,STONE)
    teeth=34 if large else 23
    for j in range(teeth):
        ang=(j+.26)*TAU/teeth
        half=rand.uniform(.277,.315)*TAU/teeth
        cap=h if j==0 else h-rand.uniform(.006,.065)
        if variant and j in (11,12):
            cap-=.17 if j==11 else .09
        outer=r-.088
        kit.sector(g,[(outer-.60,top-.01),(outer,top-.01),(outer,cap-.024),
                      (outer-.023,cap),(outer-.56,cap),(outer-.60,cap-.03)],ang-half,ang+half,3,TRIM,rand.uniform(.77,.97))
    kit.talus(g,variant,radius=base)
    return g
