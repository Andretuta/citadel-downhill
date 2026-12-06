"""Street-scale masonry. Each opening has a reveal and a recessed back."""
from math import pi

from masonry import RECESS, box, elevation, hipped_roof, parts, site, solid, wall


def street_face(width, y, z, height, bays, sill, light_height, fraction, depth):
    # Tile the wall around the lights. Five stones describe a lancet in silhouette
    # even when the entire dwelling occupies only a few pixels in the air shot.
    stride = width / bays
    for bay in range(bays):
        centre = stride * (bay + .5) - width / 2
        half = stride * fraction / 2
        foot = z + sill
        head = foot + light_height
        spring = head - min(half * 1.12, light_height * .34)
        opening = [(-half, foot), (half, foot), (half, spring), (0, head), (-half, spring)]
        surround = [(-stride/2, z), (stride/2, z), (stride/2, z+height), (-stride/2, z+height)]
        frame = [(centre + u, y, v) for u, v in surround + opening]
        back = [(centre + u*.82, y+depth, foot + .08*light_height + (v-foot)*.88)
                for u, v in opening]
        faces = [(0,1,5,4), (1,2,6,5), (2,7,6), (2,3,7), (3,8,7), (3,0,4,8)]
        faces += [(4+i, 4+(i+1)%5, 9+(i+1)%5, 9+i) for i in range(5)]
        solid(frame + back, faces)
        solid(back, [(0,1,2,3,4)], RECESS)
        parts['recessed windows and undercroft openings'] += 1


def street_shell(w, d, z, h, lot, foundation=False, paired=False):
    a, b = w/2, d/2
    xy = [(-a,-b), (a,-b), (a,b), (-a,b)]
    points = [(x,y,level) for level in (z,z+h) for x,y in xy]
    west = lot % 4 != 2
    east_wall,west_wall = (1,2,6,5),(3,0,4,7)
    faces = [(0,3,2,1), (4,5,6,7), (2,3,7,6), east_wall if west else west_wall]
    if foundation:
        if h>38 and lot%9==0:
            with site(0,0,-pi/2 if west else pi/2):
                street_face(d,-a,z,h,1,h-12,9,.26,1)
        else:
            faces.append(west_wall if west else east_wall)
        lower=h-16 if h>42 else 0
        if lower:
            light=min(lower*.64,12.5)
            street_face(w,-b,z,lower,1,lower-light-2,light,.30,1.2)
        attic=h-lower
        light=min(12,attic*.66)
        street_face(w,-b,z+lower,attic,1,attic-light-min(2,attic*.14),light,.32,min(1.3,d*.12))
    else:
        # Front lights occupy about an eighth of the wall, with generous white
        # piers between them. Rotate the return elevation into its own local frame.
        bays = 2 if paired or (w>9 and lot%4!=0) else 1
        street_face(w,-b,z,h,bays,h*.23,h*.55,.26,min(.88,d*.10))
        with site(0,0, -pi/2 if west else pi/2):
            street_face(d,-a,z,h,1,h*.32,h*.47,.26,min(.82,w*.10))
        parts['windowed dwelling and attic shells'] += 1
    solid(points, faces)


def terrace_foot(w,d,h,lot):
    if h<9:
        box(0,0,0,w,d,h)
        return
    street_shell(w,d,0,h,lot,foundation=True)
    if h>23 and lot%3!=1:
        # A change of course carries the impost through to the returns.
        box(0,0,h-14.4,w+.56,d+.56,.68)
    parts['vaulted terrace foundations'] += 1


def chimney(x,y,top,w):
    # A shouldered flue with a projecting cap, all one profile.
    shaft=w*.50
    profile=[(x-shaft,top),(x+shaft,top),(x+shaft,top+1.6*w),
             (x+.66*w,top+1.6*w),(x+.66*w,top+2*w),(x-.66*w,top+2*w),
             (x-.66*w,top+1.6*w),(x-shaft,top+1.6*w)]
    elevation(profile,y-w*.45,w*.90)
    parts['capped chimneys'] += 1


def bell_cote(x,y,top,w):
    wall(x,y-w*.15,top,w,w*.32,top+w*.95,1,w*.23,top+w*.38,w*.30,False,4)
    elevation([(x-w*.58,top+w*.93),(x+w*.58,top+w*.93),(x,top+w*1.39)],
              y-w*.22,w*.44)
    parts['open rooftop bell-cotes'] += 1


def roof_dormer(eave,w,d,rise,lot):
    # The cheeks start inside the slope. The little gabled opening faces
    # across the ridge, so it changes both the eave shadow and its silhouette.
    sign = -1 if lot%2 else 1
    with site(sign*w*.31, d*(.14 if lot%3 else -.13), sign*pi/2):
        span=min(2.7,w*.27)
        base=eave+rise*.20
        wall(0,-span*.50,base,span,span*.83,base+span*.85,1,span*.20,
             base+span*.42,span*.23,True,2)
        hipped_roof(0,0,base+span*.82,span*1.23,span*1.28,span*.59,.06)
    parts['gable dormers'] += 1


def stepped_gable(eave,w,d,rise):
    # Crow steps cap one end of the ridge. The top stage is a broad coping.
    outline=[(-w*.50,eave),(w*.50,eave)]
    for i in range(7):
        level=eave+rise*(1-abs(i-3)/4)+.32
        outline.extend([(w*(.5-i/7),level),(w*(.5-(i+1)/7),level)])
    elevation(outline,-d*.48,max(.52,d*.06))
    parts['crow-stepped gables'] += 1


def stepped_crossing(run,rise,z,steps=12):
    # A stair bridge between street landings. A solid sloping spandrel above
    # three through-arches carries the treads; its outer cheek is the parapet.
    left=-run/2
    span=run/3
    foot=max(0,z-4.2)
    outline=[(left,foot)]
    for i in range(3):
        x=left+span*(i+.5)
        crown=z-1.1+rise*(i+.5)/3
        r=span*.32
        outline.extend([(x-r,foot),(x-r,crown-r),(x-r*.70,crown-r*.27),
                        (x,crown),(x+r*.70,crown-r*.27),(x+r,crown-r),(x+r,foot)])
    outline.append((-left,foot))
    for i in reversed(range(steps)):
        tread=z+rise*(i+1)/steps
        outline.extend([(left+run*(i+1)/steps,tread),(left+run*i/steps,tread)])
    elevation(outline,-1.30,2.6)
    for y in (-1.48,1.12):
        elevation([(left,z),(-left,z+rise),(-left,z+rise+1.05),(left,z+1.05)],y,.36)
    parts['arched stair crossings'] += 1


def flying_buttress(x,y,z,rise,reach):
    # The sloping strut springs from a freestanding pier and leaves a pointed
    # clear space beneath the climbing arm against the palace wall.
    with site(x,y,pi/2):
        profile=[(-reach,z),(-reach+1.8,z),(-reach+1.8,z+rise*.46),
                 (-reach*.61,z+rise*.68),(.25,z+rise*.84),(.25,z+rise),
                 (-reach*.62,z+rise*.82),(-reach*.62,z+rise*.75),
                 (-reach+.9,z+rise*.61),(-reach,z+rise*.61)]
        elevation(profile,-.62,1.24)
    parts['flying palace buttresses'] += 1
