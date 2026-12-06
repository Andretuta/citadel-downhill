"""The Grand White Citadel, in metres. Run with Blender 5.3, --python-exit-code 1.

Measured from castle_f01 and checked against castle_f14, in construction order:
1. Winding streets, retaining terraces, gabled houses and neighbourhood shrines.
2. Stepped palace courts, vaulted chapels, rounded apses and a domed basilica.
3. A 28-rib keep, radial corbels, open machicolation bays, crown and shallow dome.
4. Two load-bearing triumphal arches, seven deep upper orders, bridge, blind lancets
   and a cathedral physically set back beyond the opening.
5. Western belfries, fluted crown pylons, a vaulted eastern aisle and rear crossing towers.

The source crops both crowns and hides the right abutment behind a cliff. The
reverse elevations and concealed buildings are continuations of the visible work.
"""
import argparse
import os
import math
import random
import sys
from pathlib import Path

import bpy
from mathutils import Matrix

HERE=Path(__file__).resolve().parent
sys.dont_write_bytecode=True
sys.path.insert(0,str(HERE))
from masonry import (parts, tiers, site, box, elevation, lathe, dome, wall, curve,
                     solid, chamber, carved_face, hipped_roof,
                     gallery, needle, pinnacle, archivolt, materialize, STONE, CREAM, RECESS,
                     TILE_METRES)
from math import sin, cos, pi, radians
from town import (street_shell, terrace_foot, chimney, bell_cote, roof_dormer,
                  stepped_crossing, stepped_gable, flying_buttress)

rng=random.Random(33712)


def district_grade(x,y):
    # The exposed west climb gains 0.781 m/m. The streets then wrap the summit.
    crest=max(0,min(112,(x+304)*math.tan(radians(38))))
    t=max(.01,min(1,(x+317)/290))
    street_edge=-67-56*t-42*(1-t)**2+5*sin(x*.038)
    ridge=7*sin(x*.028+y*.031)+5*sin(x*.088-y*.061)
    approach=max(0,(y-street_edge)*1.55)
    return max(0,round(min(crest+ridge,approach+ridge*.48)/4)*4)


def roof_drum(x,y,z,r,scale,onion=False,material=STONE):
    n=8 if r<5 else 12
    rings=[(z,r*.90),(z+scale*.52,r*.94),(z+scale*.66,r*1.03)]
    if r>=5:
        rings.insert(2,(z+scale*.57,r*1.03))
    lathe(x,y,rings,n)
    dome(x,y,z+scale*.66,r,scale*.83,n,onion,material)
    if onion:
        needle(x,y,z+scale*1.44,r*.09,scale*.3,6)


def foothills():
    houses=0
    # Parallel streets meander in depth, split into neighbourhoods, and taper
    # towards the far western tip. House widths determine their street spacing.
    for street in range(10):
        x=-308+street*1.9+rng.uniform(-4,4)
        end=173+rng.uniform(-9,12)
        while x<end:
            t=max(.01,min(1,(x+317)/290))
            w=rng.uniform(7,15.5)*(0.79+.22*t)
            d=rng.uniform(7.5,14.4)
            x+=w*.54
            south=-66-56*t-42*(1-t)**2+5*sin(x*.038)
            north=-59+168*t-42*(1-t)**2+8*sin(x*.025)
            y=south+(north-south)*((street+.32)/10)**1.43+4*sin(x*.071+street*.8)+rng.uniform(-2,2)
            angle=.17*sin(x*.033+street*.9)+rng.uniform(-.24,.24)
            z=district_grade(x,y)
            h=rng.uniform(4.7,10.8)*(1.1 if street%3==1 else 1)
            choice=rng.random()
            with site(x,y,angle):
                apron=rng.uniform(1.2,3.6)
                terrace_foot(w+apron,d+apron*1.7,max(.75,z),houses)
                street_shell(w,d,z,h,houses)
                box(0,0,z+h-.2,w+.8,d+.8,.65)
                if choice<.32:
                    rr=min(w,d)*rng.uniform(.27,.47)
                    roof_drum(w*.07,0,z+h+.3,rr,rr*rng.uniform(.72,1.32),choice<.065,
                             CREAM if houses%4==0 else STONE)
                    parts['foothill domes']+=1
                    if houses%3==1:
                        chimney(-w*.38,d*.19,z+h+.35,min(1.35,w*.13))
                elif choice<.53:
                    h2=rng.uniform(2.3,5.3)
                    with site(w*.11,d*.07):
                        street_shell(w*.67,d*.68,z+h,h2,houses)
                    box(w*.11,d*.07,z+h+h2,w*.73,d*.74,.48)
                    if houses%3:
                        bell_cote(w*.14,d*.11,z+h+h2+.48,min(3.2,w*.27))
                    else:
                        chimney(-w*.14,d*.23,z+h+h2+.48,min(1.45,w*.14))
                elif choice<.85:
                    with site(w*.07,0,pi/2 if houses%3 else 0):
                        rw,rd=(d,w) if houses%3 else (w,d)
                        rise=rw*rng.uniform(.26,.55)
                        hipped_roof(0,0,z+h+.44,rw*.95,rd*.98,rise,
                                    .13 if houses%3 else .57)
                        if houses%3==1:
                            chimney(rw*.18,rd*.16,z+h+.44+rise*.54,min(1.52,w*.14))
                        else:
                            roof_dormer(z+h+.44,rw*.95,rd*.98,rise,houses)
                        if houses%5==1:
                            stepped_gable(z+h+.43,rw*.95,rd*.98,rise)
                    parts['foothill pitched roofs']+=1
                else:
                    box(0,d*.4,z+h,w,d*.12,1.25)
                    box(-w*.44,0,z+h,w*.10,d,.95)
                    if houses%3:
                        bell_cote(-w*.19,d*.23,z+h+.45,min(3.5,w*.30))
                    else:
                        chimney(w*.32,d*.23,z+h+.45,min(1.65,w*.15))
                if houses%11==0:
                    # A single hooded door under a solid stone porch.
                    door=min(2.0,w*.20)
                    box(-w*.13,-d*.5-.38,z,w*.42,.8,h*.67)
                    box(-w*.13,-d*.5-.80,z,door,.10,h*.45,RECESS)
                    hipped_roof(-w*.13,-d*.5-.3,z+h*.67,w*.49,2.5,1.33)
                if houses%19==0:
                    r=w*.21
                    lathe(w*.35,-d*.12,[(z,r),(z+h+4,r*.88),(z+h+4.5,r)],8)
                    pinnacle(w*.35,-d*.12,z+h+4.5,r*.92,rng.uniform(4.5,11))
                    parts['neighbourhood bell towers']+=1
            houses+=1
            if -300<=x<=40:
                parts['buildings in western -300 to +40 m band']+=1
            x+=w*.52+rng.uniform(.25,2.6)
    # Pocket squares crowded with smaller houses in the gaps between terrace
    # fronts. Their roof ridges run across the prevailing street direction.
    for x,y,w,z in [(-291,-74,5.7,5),(-279,-89,6.8,9),(-262,-70,6.3,16),
                    (-248,-95,7.8,19),(-229,-73,6.4,33),(-218,-80,8,31),
                    (-210,-70,6.1,46),(-192,-89,8.2,39),(-179,-100,6.5,24),
                    (-158,-78,7.1,61),(-141,-98,6.9,38),(-122,-96,7.8,45),
                    (-99,-101,7.1,31),(-75,-98,6.5,39),(-48,-105,6.4,30),
                    (-21,-100,6.8,37),(-8,-96,6.4,37),(8,-103,7.6,29),
                    (22,-99,5.9,38),(36,-104,7.2,29)]:
        with site(x,y,.27*sin(x*.047)):
            terrace_foot(w+1.1,w+2,z,houses)
            street_shell(w,w*1.1,z,w*.82,houses)
            elevation([(-w*.54,z+w*.8),(w*.54,z+w*.8),(0,z+w*1.23)],-w*.60,w*1.2)
            box(-w*.23,-w*.57,z+w*.39,w*.34,.68,.49)
            chimney(w*.20,w*.14,z+w*.94,1.1)
        houses+=1
        parts['buildings in western -300 to +40 m band']+=1
    parts['distinct foothill buildings']=houses
    assert parts['buildings in western -300 to +40 m band']>=260
    # Streets cross the contours on battered stone platforms. The offset ends
    # leave small sunlit landings between the overlapping house clusters.
    for x,y,w in [(-239,-60,36),(-189,-78,33),(-149,-95,42),(-99,-98,54),
                  (-53,-101,41),(8,-103,48),(74,-98,43),(147,-98,42)]:
        z=max(2,district_grade(x,y)-4)
        with site(x,y,rng.uniform(-.21,.17)):
            rock_terrace(w,13,z+6)
            for side in (-1,1):
                box(side*w*.39,0,z+6,w*.18,9,2.5,bevel=1.2)
            with site(-w*.21,-7.4,.20):
                stepped_crossing(w*.56,7,z-.4)
        parts['retaining terraces']+=1
    tiers['0_foothill_town']=dict(parts)


def buttress(x,y,z,h,w,projection):
    # Three descending offsets on a splayed Gothic buttress in side elevation.
    with site(x,y,-pi/2):
        outline=[(0,z),(projection,z),(projection,z+h*.37),
                 (projection*.75,z+h*.44),(projection*.75,z+h*.67),
                 (projection*.43,z+h*.75),(projection*.43,z+h),(0,z+h)]
        elevation(outline,-w/2,w)


def rock_terrace(w,d,top,base=0):
    # The bedrock follows the bends of the retaining wall. Three staggered
    # planes batter out at its foot; the upper ledge supports a level court.
    outline=[(-.53,-.22),(-.37,-.49),(-.13,-.46),(.07,-.57),(.36,-.47),
             (.52,-.25),(.46,.11),(.51,.36),(.26,.51),(-.25,.48),(-.49,.24)]
    h=top-base
    pts=[]
    levels=[(1.10,0),(1.04,.53),(.93,.89),(.94,1)]
    if w<24:
        levels.pop(1)
        outline=[outline[i] for i in (0,1,3,4,5,7,8,9,10)]
    for scale,level in levels:
        for i,(u,v) in enumerate(outline):
            shift=.024*sin(i*2.37+top) if level==.53 else 0
            dz=.11*sin(i*1.64+top) if 0<level<1 else 0
            pts.append(((u+shift)*w*scale,(v-shift)*d*scale,base+h*(level+dz)))
    n=len(outline)
    faces=[tuple(reversed(range(n))),tuple(range(len(pts)-n,len(pts)))]
    for k in range(len(levels)-1):
        for i in range(n):
            j=(i+1)%n
            a,b=k*n+i,k*n+j
            faces.extend([(a,b,b+n),(a,b+n,a+n)])
    solid(pts,faces)


def lights(width,height,centres,scale=1):
    # Splayed limestone reveals with a back only 0.8 m behind the face.
    return [(f*width,height*.42,3.6*scale,min(height*.37,8.4*scale),.80,STONE)
            for f in centres]


def lookout(x,y,z,r,h,cap='dome'):
    shaft=z+h
    rings=[(z,r*.91),(shaft-2.4,r),(shaft-1.4,r*1.13),(shaft,r*1.12)]
    if r>=5:
        rings[1:1]=[(z+h*.52,r*.95),(z+h*.54,r*1.02),(z+h*.56,r*.95)]
    lathe(x,y,rings,10,phase=pi/10)
    if cap=='spire':
        pinnacle(x,y,shaft,r,1.88*r)
    else:
        dome(x,y,shaft,r*1.1,r*(1.05 if cap=='onion' else .70),14,cap=='onion',STONE)
    parts['corner turrets']+=1


def palace_hall(x,y,base,w,d,h,angle,roof,street_detail=True):
    # A principal chamber sits back from a skewed, buttressed terrace. Its
    # projecting stair turret interrupts the entablature on the west return.
    with site(x,y,angle):
        rock_terrace(w*1.13,d*1.23,base)
        box(0,0,base-.8,w+2,d+2,2.1,bevel=2)
        if street_detail:
            front=[(w*f,h*.34,w*.105,h*.45,1.25,RECESS) for f in (-.28,-.08,.23)]
            side=[(d*f,h*.38,d*.14,h*.40,1.10,RECESS) for f in (-.24,.20)]
            wall(0,-d*.65,base-15,w*.87,d*.35,base+.4,4,w*.078,base-7.3,4.3,False,6)
            box(0,-d*.56,base-.7,w*.92,d*.23,1.4)
        else:
            front=lights(w,h,(-.30,-.13,.17) if w>40 else (-.20,.12),1.12)
            side=lights(d,h,(.17,),.94)
        chamber(0,0,base+1,w,d,h,front,side,1.7)
        eave=base+h+1
        if w>40:
            for u,sill,ww,hh,depth,mat in front:
                lintel=base+1+sill+hh
                elevation([(u-ww*.81,lintel+.5),(u+ww*.81,lintel+.5),
                           (u,lintel+3.2)],-d*.5-1.45,1.45)
                box(u,-d*.5-.6,base+sill,ww+1.35,1.6,.9)
            # A frieze of inset stone lozenges below the eaves.
            for f in (-.32,-.12,.08,.28):
                u=w*f
                elevation([(u-1.6,eave-3.2),(u,eave-4.8),(u+1.6,eave-3.2),
                           (u,eave-1.6)],-d*.5-.67,.7)
        for u in (-.40,.07,.39):
            buttress(w*u,-d*.5+.35,base,h*(.69 if u==.07 else .86),w*.073,3.6)
        if street_detail:
            flying_buttress(w*.37,-d*.5,base-3,h*.70,7.6)
            box(0,0,base+h*.28,w+.75,d+.75,.95)
        with site(-w*.51,d*.12,-pi/2):
            buttress(0,0,base,h*.84,3.2,3.4)
        box(0,0,eave-.65,w+2.5,d+2.6,1.6,bevel=1.8)
        # A small oriel bay and its triangular supporting console cast individual
        # shadows across the masonry between the windows.
        oriel=w*.27
        with site(oriel,-d*.52):
            elevation([(-3,base+h*.60),(3,base+h*.60),(2,base+h*.68),
                       (0,base+h*.72),(-2,base+h*.68)],-1.9,2.1)
            box(0,-.8,base+h*.71,6.9,3,1.15,bevel=.64)
        if roof=='gable':
            hipped_roof(0,0,eave+.8,w*1.035,d*1.035,w*.34,.12)
        else:
            # A second chamber occupies part of the roof, leaving a broad
            # parapeted terrace overlooking the lower city.
            cw,cd=w*.58,d*.66
            upper=7.4 if roof=='court' else 10.2
            chamber(w*.11,d*.08,eave+.8,cw,cd,upper,
                    lights(cw,upper,(-.22,.17),.63),(),1.4)
            box(w*.11,d*.08,eave+upper+.5,cw+1.4,cd+1.5,1.25,bevel=1.6)
            if roof=='hip':
                hipped_roof(w*.11,d*.08,eave+upper+1.65,cw+1,cd+1,cw*.33,.67)
            box(-w*.27,-d*.49,eave+.7,w*.42,1.4,2.25)
            box(w*.31,-d*.49,eave+.7,w*.28,1.4,1.9)
        lookout(-w*.45,-d*.16,base+h*.20,min(w,d)*.132,h*.80+2,
                'spire' if roof=='gable' else 'dome')
    parts['palace halls']+=1


def chapel(x,y,base,w,d,h,angle,cap='dome',street_detail=True):
    # A short gabled nave intersects a polygonal domed crossing and a lower
    # semicircular apse. Their three eaves break at different elevations.
    with site(x,y,angle):
        rock_terrace(w*1.16,d*1.15,base)
        if street_detail:
            front=[(w*f,h*.35,w*.14,h*.46,.9,RECESS) for f in (-.22,.22)]
            side=[(d*f,h*.30,d*.12,h*.49,1.1,RECESS) for f in (-.23,.24)]
        else:
            front=lights(w,h,(0,),.82)
            side=lights(d,h,(-.18,.15),.84)
        chamber(0,0,base,w,d,h,front,side)
        eave=base+h
        box(0,0,eave-.6,w+1.4,d+1.5,1.1,bevel=1)
        if cap=='vault':
            barrel=[(cos(pi*i/10)*w*.52,eave+.42+sin(pi*i/10)*w*.38) for i in range(11)]
            elevation(barrel,-d*.53,1.06*d)
            lookout(-w*.34,-d*.30,eave-3,w*.18,6,'spire')
        elif cap=='gable':
            hipped_roof(0,0,eave+.46,w+1.1,d+1,w*.54,.06)
            # Twin shoulders on the gabled street front.
            for edge in (-1,1):
                pinnacle(edge*w*.47,-d*.49,eave,w*.07,w*.27)
        else:
            hipped_roof(0,-d*.16,eave+.46,w*.94,d*.78,w*.23,.17)
            r=w*(.62 if cap=='trefoil' else .48)
            crossing_y=d*(.05 if cap=='trefoil' else .21)
            lookout(0,crossing_y,eave-4,r,4+w*(.30 if cap=='onion' else .19),cap)
            if cap=='trefoil':
                for side in (-1,1):
                    lookout(side*w*.47,0,base+h*.41,w*.33,h*.57)
        apse=w*.34
        lathe(0,-d*.46,[(base,apse),(base+h*.61,apse),
                         (base+h*.66,apse*1.12)],10)
        dome(0,-d*.46,base+h*.66,apse*1.1,apse*.48,10,material=STONE)
        for u in (-.40,.40):
            buttress(w*u,-d*.50,base,h*.87,1.6,2)
    parts['chapels']+=1


def basilica(x,y,z,r):
    # Broad uninterrupted cream shell, a short polygonal drum and a ring of
    # carved stone windows. The warm silhouette sits in front of the lower arch.
    with site(x,y):
        rock_terrace(r*2.67,r*2.52,z-8)
        # A processional walk wraps the battered outcrop under the sanctuary.
        # Real arch soffits connect the five angled landings on the valley side.
        radius=r*1.47
        span=2*radius*math.tan(pi/12)
        for order in range(-2,3):
            with site(0,0,order*pi/6):
                wall(0,-radius,z-32,span,6.8,z-8,1,span*.24,z-18,4.2,False,8)
                box(0,-radius+2.7,z-8.3,span+1,7.2,.95)
                box(0,-radius+.58,z-7.4,span,.88,1.22)
        with site(-r*.23,-radius-2.4,.10):
            stepped_crossing(22,8.8,z-24)
        n=16
        stone_r=r*.91
        shaft=r*1.00
        base=z-8
        spring=z+shaft+2
        lathe(0,0,[(base,stone_r*1.06),(z+.5,stone_r*1.06),
                   (z+1.4,stone_r*1.12),(z+2.8,stone_r*1.12)],n,phase=pi/n)
        apothem=stone_r*cos(pi/n)
        face=2*stone_r*sin(pi/n)
        for i in range(n):
            with site(0,0,2*pi*i/n):
                carved_face(face,-apothem,z+2.8,shaft-2.8,
                            [(0,shaft*.24,face*.52,shaft*.43,.9,STONE)])
        lathe(0,0,[(z+shaft,stone_r),(spring-1.28,r*1.03),(spring,r*1.03)],32)
        dome(0,0,spring,r,r*.86,48,material=CREAM)
        top=spring+r*.86
        lathe(0,0,[(top-.2,1.45),(top+.7,1.58),(top+2.4,1.05)],10)
        needle(0,0,top+2.4,1.08,3.1,8)
    parts['hero basilica dome diameter m']=2*r


def hillside_lanes():
    # Trace the little streets across the exposed fronts of the larger
    # terraces. Each control point is the elevation of the walking surface.
    paths=[
        [(-243,-68,33),(-210,-77,47),(-183,-80,56),(-154,-85,62),(-128,-92,55)],
        [(-181,-56,77),(-154,-64,85),(-135,-72,82),(-109,-82,81),(-90,-87,73)],
        [(-124,-83,55),(-94,-92,62),(-69,-101,66),(-45,-104,67),(-23,-107,63),(9,-96,60)],
        [(-105,-64,99),(-82,-74,107),(-60,-85,102),(-47,-91,91)],
        [(5,-94,60),(29,-89,63),(50,-85,73),(70,-79,75),(102,-79,90),(124,-74,94),(157,-73,93)],
        [(45,-62,102),(62,-65,105),(85,-63,119),(105,-55,123),(124,-56,119),(160,-54,131)],
        [(82,-38,148),(96,-37,163),(109,-33,169),(132,-36,156),(153,-30,162)],
        [(94,-19,188),(103,-21,193),(118,-19,184),(138,-22,173)]]
    lots=random.Random(851)
    for path in paths:
        for (ax,ay,az),(bx,by,bz) in zip(path,path[1:]):
            length=math.hypot(bx-ax,by-ay)
            count=max(1,round(length/8.3))
            # One continuous stepped retaining wall per street. Its parapet
            # follows the world-space contour through the bend into the next
            # section, so houses share a hillside rather than isolated stilts.
            points=[]
            for x,y,z in ((ax,ay,az),(bx,by,bz)):
                foot=max(2,min(z-15,district_grade(x,y-12)))
                section=[(7,0),(-11,0),(-11,foot),(-7,z-12),
                         (-4,z-10),(-3.5,z-.2),(7,z-.2)]
                points.extend((x,y+dy,level) for dy,level in section)
            n=len(section)
            polygons=[tuple(range(n)),tuple(reversed(range(n,2*n)))]
            polygons += [(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)]
            solid(points,polygons)
            for i in range(count):
                t=(i+.5)/count
                x,y=ax+(bx-ax)*t,ay+(by-ay)*t
                z=az+(bz-az)*t+lots.uniform(-1.6,1.6)
                w=length/count*lots.uniform(.78,1.13)
                d=lots.uniform(7,12)
                h=lots.uniform(4.8,10.5)
                with site(x,y+lots.uniform(-1.8,1.8),math.atan2(by-ay,bx-ax)+lots.uniform(-.29,.29)):
                    box(0,.7,z-4,w+1.1,d+2.4,4.7)
                    street_shell(w,d,z,h,i)
                    box(0,0,z+h-.45,w+.8,d+.9,.75)
                    form=lots.random()
                    if form<.36:
                        r=min(w,d)*lots.uniform(.34,.49)
                        roof_drum(w*.10,d*.05,z+h+.2,r,r*lots.uniform(.77,1.2),
                                  form<.075,CREAM if form<.095 else STONE)
                    elif form<.71:
                        rise=w*lots.uniform(.23,.57)
                        hipped_roof(0,0,z+h+.25,w+.68,d+.67,rise,.15)
                        roof_dormer(z+h+.25,w+.68,d+.67,rise,i)
                    else:
                        box(-w*.12,d*.10,z+h,w*.62,d*.68,h*.42)
                        box(-w*.12,d*.10,z+h*1.42,w*.70,d*.73,.59)
                        bell_cote(-w*.11,d*.12,z+h*1.42+.59,min(3.4,w*.29))
                    if i%2==0:
                        # A stone canopy facing onto the retaining stair.
                        box(w*.07,-d*.5,z+h*.80,w*.65,1.7,.55)
                        buttress(-w*.33,-d*.49,z-3,h*.78,1.4,1.6)
                    # A lower row faces the valley. Each little roof meets the
                    # upper street at a different height, breaking up the long
                    # exposed retaining faces below the basilica.
                    if i%3!=1:
                        eave=z-8-(i%3)*2.4
                        with site(w*.13,-d*.82):
                            terrace_foot(w*.89,d*.79,eave,i)
                        if i%3==0:
                            hipped_roof(w*.13,-d*.82,eave,w*.96,d*.85,w*.39,.20)
                        else:
                            box(w*.13,-d*.82,eave,w*.97,d*.85,.8)
                            dome(w*.2,-d*.83,eave+.8,w*.32,w*.24,8,material=STONE)
                parts['hillside lane houses']+=1


def palaces():
    before=parts.copy()
    # The west court climbs in three ledges below the keep. One broad hall
    # and a small crossing mark the crest; its side wings end in gables.
    for args in [
        (-180,5,77,32,32,25,.18,'hip'),(-150,15,99,36,37,32,-.19,'court'),
        (-119,-12,105,39,36,32,.26,'gable'),(-93,-32,118,48,41,35,-.17,'court'),
        (-62,-48,119,49,34,40,.07,'court'),(-107,55,123,42,32,36,.21,'hip'),
        (-40,62,136,43,37,34,-.14,'gable'),
        (-102,-61,89,28,28,27,-.32,'hip'),(-59,-77,87,29,24,23,.23,'gable'),
        (-24,-46,112,26,30,32,-.23,'hip')]:
        palace_hall(*args)
    for args in [
        (-144,-48,86,16,26,26,-.25,'onion'),(-121,-68,74,19,23,20,.23,'trefoil'),
        (-79,-65,111,14,19,24,-.30,'onion'),(-42,-53,149,10,16,14,.16,'dome'),
        (-115,-81,63,12,18,16,-.29,'vault')]:
        chapel(*args)
    basilica(-34,-86,97,19.4)

    # Layer the east bank: long facets at the foot, rounded chevets across
    # them and a knuckle of small turrets climbing against the arch pier.
    for x,y,w,d,z,angle in [(63,-36,66,57,99,-.17),(103,-21,64,53,137,.21),
                           (149,-4,71,61,148,-.13),(143,47,67,69,152,.14)]:
        with site(x,y,angle):
            rock_terrace(w,d,z)
    for args in [
        (37,-60,78,25,26,24,.36,'gable'),(83,-44,102,36,30,26,-.33,'court'),
        (106,-19,143,28,32,33,.22,'hip'),(151,-9,145,39,38,27,-.27,'court'),
        (147,39,151,37,33,35,.29,'gable'),(168,66,140,34,27,46,-.18,'hip')]:
        palace_hall(*args)
    for args in [
        (32,-74,65,16,22,15,-.29,'vault'),(58,-58,89,21,33,26,.30,'trefoil'),
        (79,-57,113,14,21,23,-.20,'onion'),(97,-36,138,17,25,24,.35,'dome'),
        (119,-41,117,21,30,28,-.36,'vault'),(142,-37,136,15,25,22,.18,'onion'),
        (164,-29,139,19,24,27,-.25,'gable'),(91,-11,180,13,19,25,.22,'onion'),
        (105,-11,188,11,18,17,-.37,'dome'),(133,3,167,13,19,24,.28,'onion')]:
        chapel(*args)
    # The outer face of the right pier is seen obliquely on the descent.
    # Chevets occupy the two pockets between its tall structural buttresses.
    chapel(187,6,83,13,18,19,1.28,'trefoil')
    chapel(188,34,115,12,17,19,1.78,'vault')
    lookout(188,54,69,7,47,'onion')
    lookout(187,-5,72,5,24,'spire')
    # Lower neighbourhood landmarks are separated by courts and stepped roofs.
    for args in [(-202,-54,45,13,19,20,.29,'onion'),(-169,-71,52,18,23,18,-.25,'trefoil'),
                 (-134,-88,42,13,17,19,.14,'gable'),(-81,-90,47,17,21,21,-.32,'dome'),
                 (-45,-97,42,12,21,15,.37,'onion'),(-10,-91,49,18,19,20,-.19,'vault'),
                 (54,-83,55,14,19,17,.24,'onion'),(113,-73,64,18,26,22,-.31,'gable'),
                 (155,-68,70,16,25,23,.35,'trefoil')]:
        chapel(*args)
    # The large hemispherical roof glimpsed behind the western needle.
    x,y,z,r=-175,4,159,19
    lathe(x,y,[(0,r*.95),(z-2,r*.95),(z-1.4,r*1.12),(z,r*1.12)],18)
    roof_drum(x,y,z,r,r*.83)
    for i in range(18):
        with site(x,y,2*pi*i/18):
            lathe(0,-r*.94,[(93,1),(z-3,1.2),(z-2,1.6)],6)
    for x,y,z,w in [(-198,-58,79,6),(-128,-83,80,6),(29,-48,107,6),
                    (86,-21,165,5),(132,-23,178,5)]:
        belfry(x,y,z-15,z+9,z+27,z+31,w)
    hillside_lanes()
    terrace_loggia()
    terrace_frontage()
    tiers['1_palaces']={k:parts[k] for k in ('palace halls','chapels','corner turrets',
                                              'hero basilica dome diameter m','hillside lane houses',
                                              'west terrace loggia bays','framed V balcony')}
    for key in ('recessed windows and undercroft openings','windowed dwelling and attic shells',
                'vaulted terrace foundations','arched stair crossings','flying palace buttresses',
                'gable dormers','open rooftop bell-cotes'):
        tiers['1_palaces'][key]=parts[key]-before[key]


LOGGIA_HOUSES=[(-21,-15,10,71),(-7,-18,9,63),(2,-17,7,68),(19,-16,11,72)]


def terrace_frontage():
    # The four old houses project beyond the loggia's terrace. Carry them
    # down to street level and attach inhabited bays below their original eaves.
    with site(-143,-83,-.045):
        for lot,(u,v,w,eave) in enumerate(LOGGIA_HOUSES):
            with site(u,v):
                terrace_foot(w-.1,8.9,48,lot)
                with site(0,-3.8):
                    landing=46.5+(eave-46.5)*.51
                    street_shell(w*.92,4.4,46.5,landing-46.5,lot)
                    street_shell(w*.92,4.4,landing,eave-landing,lot,paired=True)
                    box(0,0,46,w*.99,4.9,1)
                    box(0,0,landing-.28,w*.99,4.95,.64)
                    box(0,0,eave-.8,w*.99,5.1,.9)


def terrace_loggia():
    # The street turns against the west end pavilion. Its loggia looks out over
    # the cottages, with a single projecting balcony on paired diagonal corbels.
    with site(-143,-83,-.045):
        rock_terrace(56,22,70)
        chamber(0,0,68,57,23,12,lights(57,12,(-.31,-.09,.19),.75))
        box(0,0,79,58.4,24.6,1.6,bevel=.85)
        chamber(0,2.6,80.6,54,16.6,17,
                [(-16,3,5.5,10,1.2,STONE),(-7,3,5.5,10,1.2,STONE)])
        wall(-7.6,-12.6,82.1,30,6.9,97.8,3,3.65,89.3,5.3,False,12)
        for u in (-22.6,-12.6,-2.6,7.4):
            box(u,-12.7,81.1,2.8,1.8,2.1)
            box(u,-12.8,89.0,2.95,1.8,1.25)
        # The balcony back and V sit at different depths so sky light outlines
        # both arms even on the shaded return.
        for u in (8.3,26.0):
            box(u,-10.8,80.5,2.2,5,17.3)
        for side in (-1,1):
            tip,edge=17.2,17.2+side*8
            outline=[(tip,82.5),(edge,96.1),(edge-side*3.1,96.1),(tip-side*1.05,85.6)]
            elevation(outline if side>0 else list(reversed(outline)),-13.2,5.8)
        box(17.2,-12.5,95.4,20.2,6.6,2.3,bevel=.8)
        for z,w,d,h in [(80.5,57.9,25.2,1.7),(97.7,58.8,27.6,1.65),(99.35,57.6,26.5,1.1)]:
            box(0,-.6,z,w,d,h,bevel=.7)
        box(0,-12.9,100.45,56.7,1.45,1.6)
        chamber(-25,.5,80.6,7.4,26.5,22.0,[],[(0,3,8,15,2,STONE)],.65)
        box(-25,.5,102.6,8.9,27.8,1.65,bevel=.7)
        for u in (-28,-22):
            pinnacle(u,-12.3,104.2,.94,3.5)
        # The lower street passes in front of the retaining face, leaving the
        # cornice and sills free above the roofs.
        for u,v,w,eave in LOGGIA_HOUSES:
            box(u,v,48,w,9,eave-48,bevel=.7)
            box(u,v,eave-.5,w+1.1,9.8,1)
            if u==-7:
                dome(u,v,eave+.5,w*.48,3.7,12,material=STONE)
            else:
                hipped_roof(u,v,eave+.5,w+1.2,10,w*.38,.27)
    parts['west terrace loggia bays']=3
    parts['framed V balcony']=1


def keep():
    x,y=-66,-20
    r=23
    lathe(x,y,[(0,24),(148,24),(153,26),(155,26),(159,r),
               (229,r),(230,r+1),(232,r+1),(233,r),(258,r)],56)
    for i in range(28):
        with site(x,y,2*pi*i/28):
            # Pilasters are faceted, engaged columns with separate capitals.
            lathe(0,-r,[(145,1.42),(150,1.82),(229,1.72),(231,2.02),
                         (233,1.76),(259,1.82)],7,phase=pi*.5)
            with site(0,-r,-pi/2):
                elevation([(0,254),(2.1,255),(3.3,258),(4.6,260),
                           (5.5,263.3),(7.9,265.3),(7.9,269.2),(0,269.2)],-1.8,3.6)
            with site(0,-29.2):
                gallery(0,-.4,268.9,6.65,6.1,1,1.1,False,True)
            box(0,-29.3,276.7,2.5,2.5,2.4)
    lathe(x,y,[(257,23),(265,24.5),(268.2,27.5),(269.6,30.8),
               (270.9,30.8),(271.5,28.4)],56)
    lathe(x,y,[(273.9,29.9),(274.5,30.7),(275.7,30.7),(276.25,29.5),(276.9,29.5)],56)
    dome(x,y,276.55,25.4,19.5,56)
    tiers['2_drum_keep']={'shaft pilasters':28,'corbel brackets':28,'open crown gallery bays':28,'merlons':28,'hemispherical cap':1}


def belfry(x,y,base,shoulder,peak,finial,w,inner=False):
    with site(x,y):
        z1=base+(shoulder-base)*.49
        lathe(0,0,[(0,w*.53),(base,w*.58),(base+2,w*.57),
                   (z1,w*.50),(z1+1.8,w*.55),(z1+3,w*.50),
                   (shoulder-9,w*.46),(shoulder-8,w*.55),(shoulder-6.5,w*.52)],8,phase=pi/8)
        for side in range(4):
            with site(0,0,side*pi/2):
                gallery(0,-w*.47,shoulder-13,w*.61,10,2,max(.65,w*.055),True,False)
                if w>12:
                    for f in (-.22,0,.22):
                        lathe(f*w,-w*.455,[(base,w*.043),(z1,w*.048),(z1+2.1,w*.053),
                              (z1+2.6,w*.041),(shoulder-11,w*.044)],6)
                    mid=base+(shoulder-base)*.71
                    box(0,-w*.45,mid,w*.75,w*.13,1.1)
                    # Tiny pointed gables interrupt the base of the tall roof.
                    elevation([(-w*.19,shoulder-3),(w*.19,shoulder-3),(0,shoulder+w*.69)],
                              -w*.38,w*.11)
                    pinnacle(0,-w*.42,shoulder+w*.15,w*.057,w*.56)
                for a in (-1,1):
                    lathe(a*w*.30,-w*.41,[(base,.081*w),(z1,.070*w),(z1+1.5,.086*w),
                          (z1+2.6,.065*w),(shoulder-4,.066*w)],5)
        lathe(0,0,[(shoulder-5,w*.49),(shoulder-3.4,w*.55),(shoulder-2.4,w*.56),
                   (shoulder,w*.45)],8,phase=pi/8)
        needle(0,0,shoulder,w*.57,peak-shoulder,4)
        tip=.50/cos(pi/6)
        lathe(0,0,[(peak-.4,max(w*.045,tip)),(finial+.35,tip)],6,finial=True)
        for a in (-1,1):
            for b in (-1,1):
                xx,yy=a*w*.37,b*w*.37
                z=shoulder-w*.25
                pinnacle(xx,yy,z,w*.122,(peak-shoulder)*.57+w*.22)
                if w>12:
                    pinnacle(xx*1.11,yy*1.11,z-w*.62,w*.066,w*.76)
        if inner:
            for a in (-1,1):
                pinnacle(a*w*.57,0,shoulder-w*.85,w*.12,w*1.28)
    parts['belfry corner pinnacles']+=4


def crown_tower(x,y,z,cap,w,d,pinnacle_height=7):
    with site(x,y):
        # The pylon springs from the crown and the outer abutment. A full-height
        # rectangular shaft here would cut across the aperture on oblique views.
        box(0,0,z,w-3,d-3,cap-7-z,bevel=2.5)
        for side in range(4):
            width,depth=(w,d) if side%2==0 else (d,w)
            with site(0,0,side*pi/2):
                gallery(0,-depth/2-1.4,z,width,cap-z-4,5,3.5,True,True)
                gallery(0,-depth/2-2.5,cap-12,width,8,8,2.1,True,True)
        for offset,over,h in [(-6,2,1.8),(-4.2,3,1.3),(-2.9,1.6,2.9)]:
            box(0,0,cap+offset,w+over,d+over,h,bevel=1.6)
        for a in (-1,1):
            for b in (-1,1):
                pinnacle(a*(w/2-1.4),b*(d/2-1.4),cap,1.8 if pinnacle_height==7 else 2.4,
                         pinnacle_height)


def deep_portal(x,front,base,spring,outer):
    # One swept masonry section. Each nose has a splayed face, a round fillet,
    # a recessed quirk and a long soffit leading into the next face. The exact
    # same profile follows the jambs, with no seam or capital at the spring.
    # A broad outer chamfer catches the direct sun. The five inner orders use
    # the same section and pitch, keeping the rhythm into the shadowed throat.
    orders=[(3.50,3.2),(2.75,6.6)]+[(2.25,8.4)]*5
    section=[]
    radius,depth=outer,front
    for step,pitch in orders:
        for inset,offset,material in [
                (0,.9,STONE),(.46,-.12,STONE),(.78,-.19,STONE),(.94,.19,RECESS),
                (1.33,.19,STONE),(1.52,-.42,STONE),(2.17,-.19,STONE),
                (2.50,.50,STONE),(2.50,1.4,STONE),(1.74,2.1,RECESS),
                (1.57,3.6,RECESS),(1.57,6.4,STONE)]:
            section.append((radius-inset*step/2.5,depth+offset*pitch/7.4,material))
        radius-=step
        depth+=pitch
    section.extend([(radius,depth,STONE),(radius,depth+1.0,STONE),
                    (outer+.12,depth+1.0,STONE),(outer+.12,section[0][1],STONE)])
    paths=[]
    for r,y,_ in section:
        arch=[(-r,base)]+[(u,spring+v) for u,v in curve(r,r,False,64)]+[(r,base)]
        paths.append([(x+u,y,z) for u,z in arch])
    # Keep the continuous skin inside the two material meshes. Shared vertices
    # along each course also survive the AO bake at the bottom of both jambs.
    for mat in (STONE,RECESS):
        points=[]
        faces=[]
        rows={}
        for i,(_,_,material) in enumerate(section):
            if material!=mat:
                continue
            j=(i+1)%len(section)
            for row in (i,j):
                if row not in rows:
                    rows[row]=len(points)
                    points.extend(paths[row])
            a,b=rows[i],rows[j]
            faces.extend((a+k,b+k,b+k+1,a+k+1) for k in range(len(paths[i])-1))
        solid(points,faces,mat)
    for end in (0,-1):
        cap=[path[end] for path in paths]
        solid(cap,[tuple(reversed(range(len(cap)))) if end==0 else tuple(range(len(cap)))])
    depths=[y for _,y,_ in section]
    return {'upper stepped archivolts':len(orders),'upper vault depth m':round(max(depths)-min(depths),2),
            'archivolt step depths m':[d for _,d in orders],'archivolt radial steps m':[r for r,_ in orders],
            'upper inner radius m':radius,'archivolt jamb foot m':base}


def arches():
    # Lower bridge is closer to the player and offset west of the upper order.
    x,y=25,-23
    wall(x,y,93,123,32,197,1,29.4,161,30,False,30)
    for i in range(3):
        archivolt(x,y-2.2*(i+1),93,161,29.4+i*1.9,30+i*1.9,2.1,3,30)
    for side in (-1,1):
        mid=x+side*46.9
        with site(mid,y-1):
            chamber(0,0,139,25,6,53,lights(25,53,(-.20,.19),1.28))
            box(0,-.7,178,25.5,6.5,1.3,bevel=.9)
        for off in (-1,1):
            buttress(mid+off*12,y-4,97,95,3,5.5)
    box(x,y+15,196.8,126,38,1.8)
    gallery(x,y-3.7,198.6,124,8.3,23,2.6,True,True)
    gallery(x,y+29.2,198.6,124,8.3,23,2.6,True,True)
    box(x,y+15,206.8,126,39,1.65)
    for i in range(11):
        box(x-60+i*12,y-3.7,198.5,1.35,1.25,9.8)
    for i in range(13):
        pinnacle(x-61+i*122/12,y-2.8,208.2,.75,3.5 if i%3 else 5)

    # Main curtain has a true cut-through aperture 144 m wide. The front skin
    # of lancets terminates against the outer order instead of crossing the sky.
    x,y=85,24
    base,spring,outer,top=201,275,89.5,382
    wall(x,y+1,base,201,44,top,1,outer,spring,outer,False,64)
    vault=deep_portal(x,y-8.2,base,spring,outer)
    for i in range(29):
        stride=193/29
        dx=(i-14)*stride
        nearest=max(0,abs(dx)-stride*.5)
        foot=base if nearest>outer else spring+math.sqrt(max(0,outer**2-nearest**2))
        foot=min(top-10,foot)
        h=top-foot
        with site(x+dx,y-4.3):
            carved_face(stride,0,foot,h,[(0,.1,stride*.60,h-1.15,2.7,STONE)])
            # Scribe the bottom of the stone panel to the outer archivolt.
            # Corners of the rectangular lancet panels otherwise hang over
            # the curved rim like a comb when seen diagonally.
            lo,hi=dx-stride*.5,dx+stride*.5
            edges=sorted({lo,dx,hi,*[edge for edge in (-outer,outer) if lo<edge<hi]})
            for a,b in zip(edges,edges[1:]):
                if abs((a+b)*.5)<outer:
                    za,zb=(spring+math.sqrt(max(0,outer**2-u**2))-.7 for u in (a,b))
                else:
                    za=zb=base
                if min(za,zb)<foot:
                    solid([(a-dx,0,min(za,foot)),(b-dx,0,min(zb,foot)),
                           (b-dx,0,foot),(a-dx,0,foot)],[(0,1,2,3)])
            # A facet on each pilaster catches light along its full height.
            lathe(-stride*.46,.08,[(foot,.67),(top-.9,.67)],6)
    for side in (-1,1):
        mid=x+side*94
        for i in range(3):
            buttress(mid+(i-1)*3.0,y-4.1,base,top-base-3,2.35,6)
    box(x,y+18.3,top,200,56.2,2.1)
    gallery(x,y-8.2,top+2.1,197,14,34,5.0,True,True)
    gallery(x,y+35,top+2.1,197,14,34,4.4,True,True)
    box(x,y+18.3,top+16,200,56.2,2.25)
    # Alternating pierced and panelled bays in the upper stone parapet.
    for i in range(17):
        xx=x-92.7+i*11.58
        box(xx,y-7.55,top+2.15,5.55,2.1,13.7)
        box(xx,y-8.75,top+3.7,3.65,.75,1.15)
        box(xx,y-8.75,top+12.6,3.65,.95,1)
    # A deep landing connects the offset front bridge to the two portal feet.
    # Set the rear lintel level with the front bridge's load-bearing deck.
    box(x,39.8,197.8,201,59.6,base-197.8)
    for i in range(19):
        pinnacle(x-96+i*192/18,y-8.3,top+18.2,.76,3.5 if i%3 else 5.2)
    # Walls below the two bridge levels carry their loads down to the rock.
    for side in (-1,1):
        mid=x+side*87
        with site(mid,y+17,.012*side):
            rock_terrace(43,69,127)
            chamber(0,0,126,39,65,76,lights(39,76,(-.18,.21),1.32),
                    lights(65,76,(-.17,.24),1.22),2.1)
            box(0,0,201,40,66,1.9,bevel=1.8)
        with site(mid+side*17,y+18,side*pi/2):
            for offset in (-22,0,22):
                buttress(offset,-.2,2,193,3.6,8.5)
    # Stepped chevet towers break the right shoulder of the lower bridge.
    for xx,yy,zz,rr in [(89,-21,213,3.9),(95,-23,219,4.1),(103,-21,214,3.2),
                         (113,-15,202,4.5),(134,-22,187,3.8)]:
        lathe(xx,yy,[(136,rr*1.12),(zz-15,rr),(zz-2,rr*.84),(zz-1,rr*1.16),(zz,rr)],8)
        roof_drum(xx,yy,zz,rr,rr,True)
    belfry(146,128,119,271,315,353,15,True)
    tiers['3_triumphal_arches']={**vault,'lower stepped archivolts':3,
        'upper blind lancet bays':29,'upper crown frieze bays per side':34,'bridge colonnade bays per side':23,
        'recessed cathedral spire':1,'spire centre Blender Y':128,'upper portal front Blender Y':15.8}


def chapter_belfry():
    # A square-ended belfry in three planes: a lower stair block on its west
    # return, the ribbed bell chamber and a taller cathedral shoulder to the east.
    with site(-55,29):
        w,d=24.4,18.5
        box(0,0,0,w+3,d+4,159,bevel=1.5)
        for bottom,top in [(159,305),(305,355)]:
            h=top-bottom
            for angle,width,depth,bays in [(0,w,d,3),(pi,w,d,3),(-pi/2,d,w,2),(pi/2,d,w,2)]:
                stride=width/bays
                with site(0,0,angle):
                    carved_face(width,-depth/2,bottom,h,[
                        ((i+.5)*stride-width/2,1.2,stride*.70,h-3.1,2.1,STONE) for i in range(bays)])
                    for i in range(bays+1):
                        u=-width/2+i*stride
                        lathe(u,-depth/2,[(bottom,1.04),(top-2,1.04),(top-.6,1.52),(top,1.52)],8)
        for bottom,wide,h in [(303.8,2,2),(354.2,1.8,1.5),(355.7,3.4,1.2)]:
            box(0,0,bottom,w+wide,d+wide,h,bevel=.7)
        for angle,width,depth,n in [(0,w,d,5),(pi,w,d,5),(-pi/2,d,w,4),(pi/2,d,w,4)]:
            with site(0,0,angle):
                gallery(0,-depth/2-.55,356.9,width,4.4,n,1.5,False,True)
        box(0,0,361.3,w+3.1,d+2.8,1.4,bevel=.8)
        for a in (-1,1):
            for b in (-1,1):
                pinnacle(a*(w/2-.75),b*(d/2-.70),362.7,1.95,14 if a==b else 11)
        # A lower square stair turret steps towards the main western needle.
        chamber(-12,11,130,14,21,196,[(0,128,7,63,2,STONE)],[(0,122,9,70,2,STONE)])
        box(-12,11,326,15.5,23,2,bevel=.8)
        pinnacle(-17.5,3,328,1.35,8)
    with site(-19,87):
        chamber(0,0,0,44,40,323,[(-9,239,10,72,3,STONE),(9,239,10,72,3,STONE)],
                [(-9,220,11,91,3,STONE),(8,220,11,91,3,STONE)])
        box(0,0,322,45.6,42,3,bevel=1.2)
        hipped_roof(0,0,325,44.5,41.8,21,.34)


def rear_crossing_tower(x,y,w,d,cap):
    # The tower is rooted behind the arch pier. Successive setbacks expose
    # roofs around a square lantern and leave the main central opening clear.
    with site(x,y):
        box(0,0,0,w+5,d+6,177,bevel=5)
        chamber(0,0,177,w,d,199,
                [(-w*.22,44,w*.24,143,4,STONE),(w*.22,44,w*.24,143,4,STONE)],
                [(-d*.21,41,d*.24,146,4,STONE),(d*.21,41,d*.24,146,4,STONE)],2)
        for a in (-1,1):
            for b in (-1,1):
                lathe(a*(w*.5-1),b*(d*.5-1),[(0,5),(373,3.5),(378,4.5)],8)
        box(0,0,375,w+4,d+4,3,bevel=2)
        crown_tower(0,0,378,cap-48,w,d)
        crown_tower(0,0,cap-48,cap-21,w*.73,d*.76,21)
        hipped_roof(0,0,cap-21,w*.69,d*.72,18,.77)


def eastern_cathedral():
    # Four transept bays turn back along the eastern shoulder. A lower series
    # of projecting chapels breaks up the podium. The upper face is a deep
    # processional gallery in front of a separately roofed clerestory.
    w,bays=124,4
    stride=w/bays
    with site(272,109,-.52):
        rock_terrace(w+4,75,86)
        chamber(0,1,83,w,70,112,
                [((i-1.5)*stride,38,15,61,3,STONE) for i in range(bays)],
                [(0,24,24,73,3.5,STONE)],3)
        box(0,1,193,w+3,74,4,bevel=2)
        # The upper aisle has real vaulted openings, with crowns that return
        # from the outer arcade to a wall of larger, individually splayed bays.
        wall(0,-34,197,w,19,323,bays,13.2,283,24,True,20)
        for i in range(bays):
            u=(i-1.5)*stride
            for j in range(2):
                # The side-gallery portals are pointed, following their vaults.
                r=13.2+j*1.22
                arch=curve(r,24+j*1.5,True,20)
                outer=curve(r+1.17,25.4+j*1.5,True,20)
                with site(u,0):
                    path=[(-r,197)]+[(a,283+b) for a,b in arch]+[(r,197)]
                    edge=[(-r-1.17,197)]+[(a,283+b) for a,b in outer]+[(r+1.17,197)]
                    elevation(path+list(reversed(edge)),-34.5-j*1.1,1.8)
        chamber(0,17,196,w-2,51,164,
                [((i-1.5)*stride,45,11.5,71,2.7,STONE) for i in range(bays)],
                [(0,40,21,99,3.2,STONE)],2)
        box(0,-12,322.3,w+2.3,49,2.2,bevel=1.6)
        # Sloped lean-to over the aisle, with the taller nave rising behind it.
        with site(0,0,pi/2):
            elevation([(-34,324.5),(3,324.5),(3,345.8),(-34,326.3)],-w/2,w)
        box(0,17,358.8,w+1,53,3,bevel=1.5)
        with site(0,17,pi/2):
            hipped_roof(0,0,361.8,52,w,23,.23)
        for i in range(bays+1):
            u=-w/2+i*stride
            buttress(u,-32,88,232,5.8,11.5)
            box(u,-35.3,318.6,6.5,8.5,5.4,bevel=.75)
            pinnacle(u,-34.5,324,2.4,10.5)
        # Each aisle vault has two high lights in the exposed wall between
        # the lean-to roof and the upper nave cornice.
        for i in range(bays):
            with site((i-1.5)*stride,-9.8):
                carved_face(stride-.75,0,344,14.8,[
                    (-6.2,2.4,6.2,10.8,1.0,STONE),(6.2,2.4,6.2,10.8,1.0,STONE)])
        for i in range(bays):
            u=(i-1.5)*stride
            level=[131,115,97,79][i]
            with site(u,-41):
                rock_terrace(30,28,level)
                chamber(0,0,level,27,24,40,[(0,12,8.7,21,1.7,STONE)],
                        [(0,9,7,24,1.6,STONE)],1.5)
                box(0,0,level+39,28.8,25.5,2,bevel=1)
                hipped_roof(0,0,level+41,28,25,13,.21)
                lookout(0,-9,level+4,9,23,'dome')
        with site(w/2-11,13,pi/2):
            apse=22
            # A battered polygonal footing carries the east end down to the
            # rock beyond the hill. Tall paired shafts articulate its chevet.
            lathe(0,-3,[(0,apse+1.8),(29,apse+1.5),(31,apse+.8),(65,apse+.6),
                        (75,apse+1.8),(79,apse+1.8),(81,apse),(196,apse),
                        (198,apse+1.5),(201,apse+1.5),(203,apse),
                        (311,apse),(313,apse+1.6),(315,apse),(325,apse),
                        (328,apse+2)],12,phase=pi/12)
            for j in range(-2,3):
                with site(0,-3,j*pi/6):
                    for u in (-2.0,2.0):
                        lathe(u,-apse+.30,[(0,1.8),(68,1.35),(73,1.65),(81,1.42),
                              (196,1.23),(200,1.6),(203,1.19),(310,1.14),(314,1.5)],8)
                    carved_face(8,-apse-.1,315,10,[(0,1.5,4.6,7.6,1.3,STONE)])
            dome(0,-3,328,apse+1,15,24,material=STONE)
    # Deeper and taller than the nearer aisle, this axial nave ties the rear
    # crossing to the eastern choir. Its straight ridge meets the tower shaft.
    with site(276,162,-.52):
        chamber(0,0,0,88,46,343,[],[(0,220,13,92,3,STONE)],3)
        chamber(0,0,343,85,44,64,[(u,8,12,48,3.6,STONE) for u in (-30,-10,10,30)],
                [(0,8,15,48,3,STONE)],2)
        box(0,0,406,88,46,2.9,bevel=1.4)
        with site(0,0,pi/2):
            hipped_roof(0,0,408.9,45,88,26,.26)
    rear_crossing_tower(-9,89,32,37,548)
    rear_crossing_tower(242,136,43,47,560)
    # A tall, pierced passage from the arch abutment into the west end of the
    # aisle. Its open middle admits sunlight to the sanctuary behind the gate.
    with site(191,85,.94):
        rock_terrace(92,43,110)
        chamber(0,0,108,69,24,91,[(-17,22,13,56,2.4,STONE),(17,22,13,56,2.4,STONE)],
                [(0,23,9,53,2,STONE)])
        wall(0,-6,199,69,12,375,1,25,305,56,True,28)
        box(0,0,197,70.5,14.4,4)
        box(0,0,374.5,71.0,14.8,2.7,bevel=.9)
        gallery(0,-6,377.2,68,9,9,2.5,True,True)
        box(0,0,386.2,70.5,14.2,1.8,bevel=.9)
    # The lower road climbs from the original abutment into the transept
    # precinct, below the main bridge and clear of the portal.
    with site(207,56,.42):
        rock_terrace(67,50,76)
    palace_hall(205,55,76,35,26,28,-.21,'court',street_detail=False)
    chapel(225,47,61,18,26,32,.18,'trefoil',street_detail=False)


def towers():
    belfry(-177,-46,101,211,253,309,21)
    belfry(-111,20,126,321,395,417,28.5,True)
    chapter_belfry()
    # A smaller flying passage is visible between the left chapter towers.
    wall(-92,24,241,42,12,305,1,10,285,13,True,16)
    box(-92,30,305,44,14,2.4)
    crown_tower(-2,48,380,486,33,40)
    crown_tower(167,52,380,503,41,44)
    for xx,yy,w,d in [(-2,48,33,40),(167,52,41,44)]:
        for side in (-1,1):
            # The fluted return carries the rear corners of each tall crown
            # down to the two eastern/western abutment courts.
            rib_x=xx+side*(w*.5-4)
            rib_x=min(rib_x,-8.9) if xx<85 else max(rib_x,179.0)
            with site(rib_x,yy+3):
                lathe(0,0,[(177,4.9),(205,4.4),(209,3.9),(307,3.8),
                           (310,4.3),(312,3.7),(379,3.6),(383,5)],8)
    eastern_cathedral()
    tiers['4_crown_and_spires']={'western needle towers':2,'rectangular chapter belfry':1,
        'chapter belfry front shaft bays':3,'chapter belfry parapet m':362.7,
        'upper fluted crown towers':2,'upper crown corner pinnacles':8,
        'eastern vaulted gallery bays':4,'rear crossing tower heights m':[548,560]}


# ---------------------------------------------------------------- Pass 6b
# Pass 6b edits the approved Pass 6 GLB. It does not regenerate it. The 252 quads
# of the western spire's plain lower shaft, below the 265.45 m collar, are rebuilt
# from citadel_v6.blend as 14 crisp flutes. They get Pass 6's box UVs and Pass 6's
# AO recipe, cast against the whole city. The patch is exported on its own and
# spliced into the approved Limestone primitive. Every other byte of
# citadel_v6.glb is carried over and checked: materials, images, DarkRecess,
# DomeCream, and the rest of Limestone, including the upper tier's seam corners.
PASS6_BLEND=HERE/'citadel_v6.blend'
PASS6_GLB=HERE/'citadel_v6.glb'
PASS6B_GLB=HERE/'citadel_v6b.glb'
PASS6B_SCRATCH=Path(os.environ.get('IR_SCRATCH_DIR',HERE/'tmp'))/'ir-citadel-v6'
PASS6_BOUNDS=[-314.5479,0,-203.3887,349.0737,560,138.4901]
PASS6_TRIANGLES=239985

# The Pass 6 western spire shaft: one lathe of 14 bays x 6 samples on five
# rings. Its smooth grooves are R-depth*groove; the floor sits mid-bay, in the
# same phase as the open bays at 314 m. Ring 3 (265.45) is inside the middle
# collar and is shared with the approved upper tier, which stays untouched.
SHAFT_XY=(-111.0,20.0)
SHAFT_RINGS=(0.0,126.0,222.2,265.45,303.2)
SHAFT_RIDGES=(16.0,16.65,15.69,15.0,14.42)
SHAFT_GROOVE=(0,.23,.94,1,.94,.23)
SHAFT_PHASE=-pi/2
SHAFT_BAYS=14
SHAFT_SAMPLES=6
BAY=2*pi/SHAFT_BAYS
# Recut profile, bay-local. Six samples per bay keep the triangle count:
# arris, jamb foot, two floor points, jamb foot, arris; the land closes the bay.
# The jamb feet land exactly on the upper tier's floor corners (+-BAY/6), and
# the arrises open only 0.71 degrees wider, so the jambs return almost radially.
# The 222.2 and 265.45 collars are open rings whose inner rims sit at 14.22 and
# 13.57 m. The channel floor must stay outside both rims, or it runs on as a
# slot behind the collar: 1.40 m at the centre leaves 7 and 3 cm of overlap.
FLUTE_CENTRE=BAY/2
FLUTE_MOUTH=radians(5.0)
FLUTE_FLOOR=BAY/6
FLUTE_DEPTH=1.30
FLUTE_SCOOP=.10
FLUTE_OFFSETS=(FLUTE_CENTRE-FLUTE_MOUTH,FLUTE_CENTRE-FLUTE_FLOOR,FLUTE_CENTRE-FLUTE_FLOOR/3,
               FLUTE_CENTRE+FLUTE_FLOOR/3,FLUTE_CENTRE+FLUTE_FLOOR,FLUTE_CENTRE+FLUTE_MOUTH)
FLUTE_SINK=(0,FLUTE_DEPTH,FLUTE_DEPTH+FLUTE_SCOOP,FLUTE_DEPTH+FLUTE_SCOOP,FLUTE_DEPTH,0)
FLUTE_JAMB_COLUMNS=(0,4)


def _topology(me):
    import numpy as np
    co=np.empty(len(me.vertices)*3,np.float32)
    me.vertices.foreach_get('co',co)
    cv=np.empty(len(me.loops),np.int32)
    me.loops.foreach_get('vertex_index',cv)
    starts=np.empty(len(me.polygons),np.int32)
    me.polygons.foreach_get('loop_start',starts)
    totals=np.empty(len(me.polygons),np.int32)
    me.polygons.foreach_get('loop_total',totals)
    return co.reshape(-1,3),cv,starts,totals


def western_shaft(me):
    """Find the Pass 6 shaft lathe by its exact construction and return its layout."""
    import numpy as np
    co,cv,starts,totals=_topology(me)
    cx,cy=SHAFT_XY
    radius=np.hypot(co[:,0]-cx,co[:,1]-cy)
    seed=np.nonzero((abs(co[:,2]-SHAFT_RINGS[3])<1e-4)&(radius<15.2))[0]
    n=SHAFT_BAYS*SHAFT_SAMPLES
    assert len(seed)==n,len(seed)
    base=int(seed.min())-3
    rings=len(SHAFT_RINGS)
    grid=base+np.arange(n)[:,None]*rings+np.arange(rings)[None,:]
    assert np.array_equal(np.sort(grid[:,3]),seed)
    pts=co[grid].astype(np.float64)
    assert np.allclose(pts[...,2],SHAFT_RINGS,atol=1e-4)
    angle=np.arctan2(pts[...,1]-cy,pts[...,0]-cx)
    expect=SHAFT_PHASE+np.arange(n)*2*pi/n
    assert abs((angle-expect[:,None]+pi)%(2*pi)-pi).max()<1e-4
    r=radius[grid].astype(np.float64)
    ridge=r[0]
    assert np.allclose(ridge,SHAFT_RIDGES,atol=2e-3),ridge
    groove=np.array(SHAFT_GROOVE)[np.arange(n)%SHAFT_SAMPLES]
    assert np.allclose(r,ridge-groove[:,None]*(ridge-r[3]),atol=3e-3)
    face_of=np.repeat(np.arange(len(starts)),totals)
    inside=(cv>=base)&(cv<base+n*rings)
    faces=np.unique(face_of[inside])
    assert len(faces)==n*(rings-1) and (totals[faces]==4).all()
    corners=starts[faces][:,None]+np.arange(4)
    assert inside[corners].all() and inside.sum()==corners.size
    local=cv[corners]-base
    sample,ring=local//rings,local%rings
    band=ring.min(axis=1)
    assert ((ring.max(axis=1)-band)==1).all()
    lo,hi=sample.min(axis=1),sample.max(axis=1)
    return dict(points=co[grid],ridge=ridge,faces=faces,sample=sample,ring=ring,band=band,
                column=np.where(hi-lo==1,lo,hi))


def arris_radius(ridge):
    # Each land is one flat chord between arrises. Set the arrises out so the
    # middle of every land stands exactly on the Pass 6 ridge radius.
    return ridge/math.cos((BAY-2*FLUTE_MOUTH)/2)


def flute_ring(ridge,z):
    import numpy as np
    s=np.arange(SHAFT_BAYS*SHAFT_SAMPLES)
    bay,j=s//SHAFT_SAMPLES,s%SHAFT_SAMPLES
    angle=SHAFT_PHASE+bay*BAY+np.array(FLUTE_OFFSETS)[j]
    sink=np.array(FLUTE_SINK)[j]
    r=np.where(sink==0,arris_radius(ridge),ridge-sink)
    return np.column_stack((SHAFT_XY[0]+r*np.cos(angle),SHAFT_XY[1]+r*np.sin(angle),np.full(len(s),z)))


def flute_patch(limestone):
    """Rebuild the 252 lower shaft quads as a separate Limestone object, with the
    same corner order. Returns it with the Pass 6 shaft it replaces."""
    import numpy as np
    shaft=western_shaft(limestone.data)
    lower=shaft['band']<=2
    assert lower.sum()==252
    n=SHAFT_BAYS*SHAFT_SAMPLES
    co=np.vstack([flute_ring(shaft['ridge'][r],SHAFT_RINGS[r]) for r in range(4)])
    quads=shaft['ring'][lower]*n+shaft['sample'][lower]
    me=bpy.data.meshes.new('ShaftFlutes')
    me.from_pydata(co.tolist(),[],quads.tolist())
    me.materials.append(limestone.data.materials[0])
    # Jamb faces are flat, which splits them from the land and floor fans.
    # Land and floor stay smooth vertically, through the ring at 126 m.
    jamb=np.isin(shaft['column'][lower]%SHAFT_SAMPLES,FLUTE_JAMB_COLUMNS)
    me.polygons.foreach_set('use_smooth',~jamb)
    me.update()
    # Masonry box projection, exactly as materialize() assigns it.
    co,cv,starts,totals=_topology(me)
    normals=np.empty(len(me.polygons)*3,np.float32)
    me.polygons.foreach_get('normal',normals)
    normals=np.repeat(normals.reshape(-1,3),totals,axis=0)
    x,y,z=co[cv].T
    axis=np.argmax(abs(normals),axis=1)
    nx,ny,nz=normals.T
    u=np.choose(axis,[np.where(nx>0,y,-y),np.where(ny<0,x,-x),np.where(nz>0,x,-x)])
    uv=np.column_stack((u,np.where(axis==2,y,z)))/TILE_METRES
    me.uv_layers.new(name='UVMap').uv.foreach_set('vector',uv.astype(np.float32).ravel())
    # The jamb returns must face across the channel, not out of it.
    jn=normals[::4][jamb]
    centre=co[cv].reshape(-1,4,3).mean(axis=1)[jamb]
    radial=centre[:,:2]-np.array(SHAFT_XY)
    turn=np.degrees(np.arccos(abs((jn[:,:2]*radial).sum(1))/np.linalg.norm(jn[:,:2],axis=1)
                              /np.linalg.norm(radial,axis=1)))
    assert turn.min()>75,turn.min()
    obj=bpy.data.objects.new('ShaftFlutes',me)
    bpy.context.scene.collection.objects.link(obj)
    return obj,shaft['faces'][lower],shaft['points'],round(float(np.median(turn)),2)


def bake_patch_ao(patch,limestone,replaced):
    """The Pass 6 AO recipe, baked by Cycles into the patch's COLOR_0. The rest
    of the city occludes it; the replaced Pass 6 quads are deleted first."""
    import bmesh
    import numpy as np
    me=limestone.data
    count=len(me.polygons)
    bm=bmesh.new()
    bm.from_mesh(me)
    bm.faces.ensure_lookup_table()
    bmesh.ops.delete(bm,geom=[bm.faces[int(i)] for i in replaced],context='FACES_ONLY')
    bm.to_mesh(me)
    bm.free()
    me.update()
    assert len(me.polygons)==count-len(replaced)==count-252

    scene=bpy.context.scene
    scene.render.engine='CYCLES'
    prefs=bpy.context.preferences.addons['cycles'].preferences
    prefs.compute_device_type='OPTIX'
    prefs.get_devices()
    devices=[]
    for dev in prefs.devices:
        dev.use=dev.type=='OPTIX'
        if dev.use:
            devices.append(dev.name)
    assert devices,'OptiX device required'
    scene.cycles.device='GPU'
    scene.cycles.samples=24
    mat=bpy.data.materials.new('Pass6b AO bake')
    mat.use_nodes=True
    tree=mat.node_tree
    tree.nodes.clear()
    out=tree.nodes.new('ShaderNodeOutputMaterial')
    emit=tree.nodes.new('ShaderNodeEmission')
    emit.inputs['Strength'].default_value=1
    mix=tree.nodes.new('ShaderNodeMath')
    mix.operation='ADD'
    for socket,distance,weight in [(0,26,.48),(1,6.5,.52)]:
        ao=tree.nodes.new('ShaderNodeAmbientOcclusion')
        ao.samples=28
        ao.inside=False
        ao.only_local=False
        ao.inputs['Distance'].default_value=distance
        scale=tree.nodes.new('ShaderNodeMath')
        scale.operation='MULTIPLY'
        scale.inputs[1].default_value=weight
        tree.links.new(ao.outputs['AO'],scale.inputs[0])
        tree.links.new(scale.outputs[0],mix.inputs[socket])
    floor=tree.nodes.new('ShaderNodeMath')
    floor.operation='MULTIPLY_ADD'
    floor.inputs[1].default_value=.76
    floor.inputs[2].default_value=.24
    tree.links.new(mix.outputs[0],floor.inputs[0])
    tree.links.new(floor.outputs[0],emit.inputs['Color'])
    tree.links.new(emit.outputs[0],out.inputs['Surface'])

    pm=patch.data
    material=pm.materials[0]
    pm.materials[0]=mat
    color=pm.color_attributes.new('Color','BYTE_COLOR','CORNER')
    pm.color_attributes.active_color=color
    pm.color_attributes.render_color_index=pm.color_attributes.active_color_index
    for o in bpy.context.view_layer.objects:
        o.select_set(o==patch)
    bpy.context.view_layer.objects.active=patch
    scene.render.bake.use_selected_to_active=False
    scene.render.bake.target='VERTEX_COLORS'
    bpy.ops.object.bake(type='EMIT',target='VERTEX_COLORS')
    pm.materials[0]=material
    bpy.data.materials.remove(mat)
    values=np.empty(len(pm.loops)*4,np.float32)
    color.data.foreach_get('color',values)
    values=values.reshape(-1,4)
    values[:,3]=1
    color.data.foreach_set('color',values.ravel())
    pm.update()
    assert [m.name for m in pm.materials]==[limestone.data.materials[0].name]
    assert len(pm.color_attributes)==1 and pm.color_attributes.active_color.name=='Color'
    assert pm.color_attributes.render_color_index==pm.color_attributes.active_color_index
    assert np.allclose(values[:,:3],values[:,:1],atol=2e-3) and (values[:,0]>.2).all()
    return devices,values[:,0]


def _color_range(path):
    """COLOR_0 red channel, linear, per mesh, from a written GLB."""
    import numpy as np
    doc,views=_read_glb(path)
    out={}
    for m in doc['meshes']:
        acc=doc['accessors'][m['primitives'][0]['attributes']['COLOR_0']]
        assert (acc['componentType'],acc.get('normalized'),acc['type'])==(5123,True,'VEC4')
        out[m['name']]=np.frombuffer(views[acc['bufferView']],'<u2').reshape(-1,4)[:,0]/65535
    return out


def _read_glb(path):
    import json,struct
    data=Path(path).read_bytes()
    jlen=struct.unpack_from('<I',data,12)[0]
    doc=json.loads(data[20:20+jlen])
    blen=struct.unpack_from('<I',data,20+jlen)[0]
    binary=data[28+jlen:28+jlen+blen]
    views=[binary[v.get('byteOffset',0):v.get('byteOffset',0)+v['byteLength']] for v in doc['bufferViews']]
    return doc,views


def _primitive(doc,views,mesh):
    """A mesh's single primitive as {'POSITION': array, ..., 'indices': array}, plus
    its accessor ids. Every accessor here owns one tightly packed bufferView."""
    import numpy as np
    (prim,)=next(m for m in doc['meshes'] if m['name']==mesh)['primitives']
    ids=dict(prim['attributes'],indices=prim['indices'])
    assert set(ids)=={'POSITION','NORMAL','TEXCOORD_0','COLOR_0','indices'},ids
    out={}
    for key,i in ids.items():
        acc=doc['accessors'][i]
        assert 'byteOffset' not in acc and 'byteStride' not in doc['bufferViews'][acc['bufferView']]
        dtype=np.dtype({5126:'<f4',5125:'<u4',5123:'<u2'}[acc['componentType']])
        width={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[acc['type']]
        raw=views[acc['bufferView']]
        assert len(raw)==acc['count']*width*dtype.itemsize
        out[key]=np.frombuffer(raw,dtype).reshape(acc['count'],width)
    return out,ids


def _rows(*arrays):
    import numpy as np
    raw=np.hstack([np.ascontiguousarray(a).view(np.uint8).reshape(len(a),-1) for a in arrays])
    return raw.view(np.dtype((np.void,raw.shape[1]))).ravel()


def _yup(points):
    import numpy as np
    # Blender (x, y, z) -> glTF (x, z, -y); +0. folds -0 so rows compare by value.
    p=np.asarray(points,np.float32)
    return np.column_stack((p[:,0],p[:,2],-p[:,1]))+np.float32(0)


def splice_patch(shaft_points,patch_glb,out):
    """Replace the 504 lower shaft triangles of the approved Limestone primitive
    with the patch's. Returns the carried-over vertex and triangle maps."""
    import json,struct
    import numpy as np
    doc,views=_read_glb(PASS6_GLB)
    old,ids=_primitive(doc,views,'Limestone')
    pdoc,pviews=_read_glb(patch_glb)
    (pmesh,)=pdoc['meshes']
    new,pids=_primitive(pdoc,pviews,pmesh['name'])
    attrs=('POSITION','NORMAL','TEXCOORD_0','COLOR_0')
    for key in attrs:
        a,b=doc['accessors'][ids[key]],pdoc['accessors'][pids[key]]
        assert (a['componentType'],a['type'],a.get('normalized'))==(b['componentType'],b['type'],b.get('normalized')),key
    # Find the Pass 6 shaft by its exact vertex positions. Lower triangles touch
    # a ring below the collar at 265.45; the upper tier's 168 never do.
    tri=old['indices'].reshape(-1,3).astype(np.int64)
    pos=old['POSITION']+np.float32(0)
    on_shaft=np.isin(_rows(pos),_rows(_yup(shaft_points.reshape(-1,3))))
    shaft_tri=on_shaft[tri].all(axis=1)
    lower=shaft_tri&(pos[tri][...,1].min(axis=1)<SHAFT_RINGS[3]-1e-3)
    assert lower.sum()==504 and (shaft_tri&~lower).sum()==168,(lower.sum(),shaft_tri.sum())
    used=np.zeros(len(pos),bool)
    used[tri.ravel()]=True
    assert used.all()
    keep=np.zeros(len(pos),bool)
    keep[tri[~lower].ravel()]=True
    assert on_shaft[~keep].all()
    remap=np.cumsum(keep)-1
    kept=int(keep.sum())
    ptri=new['indices'].reshape(-1,3).astype(np.int64)
    assert len(ptri)==504
    arrays={k:np.concatenate([old[k][keep],new[k]]) for k in attrs}
    arrays['indices']=np.concatenate([remap[tri[~lower]],ptri+kept]).astype(old['indices'].dtype)

    # Rebuild the binary chunk view by view, 4-byte aligned like the exporter.
    # Only Limestone's five views change; JSON changes only in their counts,
    # offsets and POSITION bounds.
    for key,i in ids.items():
        acc=doc['accessors'][i]
        views[acc['bufferView']]=np.ascontiguousarray(arrays[key]).tobytes()
        acc['count']=int(arrays[key].size//{'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[acc['type']])
    p=arrays['POSITION']
    doc['accessors'][ids['POSITION']].update(min=[float(v) for v in p.min(axis=0)],
                                             max=[float(v) for v in p.max(axis=0)])
    binary=bytearray()
    for view,raw in zip(doc['bufferViews'],views):
        binary+=b'\0'*(-len(binary)%4)
        view['byteOffset']=len(binary)
        view['byteLength']=len(raw)
        binary+=raw
    binary+=b'\0'*(-len(binary)%4)
    doc['buffers'][0]['byteLength']=len(binary)
    text=json.dumps(doc,separators=(',',':')).encode()
    text+=b' '*(-len(text)%4)
    with open(out,'wb') as f:
        f.write(struct.pack('<4sII',b'glTF',2,28+len(text)+len(binary)))
        f.write(struct.pack('<I4s',len(text),b'JSON')+text)
        f.write(struct.pack('<I4s',len(binary),b'BIN\0')+binary)
    return keep,lower


def check_splice(out,keep,lower):
    """Re-read the written GLB against Pass 6: everything but the lower shaft is
    the approved data, byte for byte."""
    import numpy as np
    doc0,views0=_read_glb(PASS6_GLB)
    doc1,views1=_read_glb(out)
    old,ids=_primitive(doc0,views0,'Limestone')
    new,_=_primitive(doc1,views1,'Limestone')
    changed={doc0['accessors'][i]['bufferView'] for i in ids.values()}
    for key in doc0:
        if key not in ('accessors','bufferViews','buffers'):
            assert doc0[key]==doc1[key],key
    for i,(a,b) in enumerate(zip(doc0['accessors'],doc1['accessors'])):
        same=('count','min','max') if i in ids.values() else ()
        assert {k:v for k,v in a.items() if k not in same}=={k:v for k,v in b.items() if k not in same},i
    assert len(views0)==len(views1)
    for i,(a,b) in enumerate(zip(views0,views1)):
        assert i in changed or a==b,i
    kept=int(keep.sum())
    attrs=('POSITION','NORMAL','TEXCOORD_0','COLOR_0')
    assert (_rows(*(new[k][:kept] for k in attrs))==_rows(*(old[k][keep] for k in attrs))).all()
    tri0=old['indices'].reshape(-1,3)[~lower]
    tri1=new['indices'].reshape(-1,3)
    assert np.array_equal(tri1[:len(tri0)],(np.cumsum(keep)-1)[tri0])
    assert (tri1[len(tri0):]>=kept).all()
    p=new['POSITION'][kept:]
    radius=np.hypot(p[:,0]-SHAFT_XY[0],-p[:,2]-SHAFT_XY[1])
    assert (radius<17.2).all() and (p[:,1]<=SHAFT_RINGS[3]+1e-3).all()
    triangles=sum(doc1['accessors'][m['primitives'][0]['indices']]['count']//3 for m in doc1['meshes'])
    return {'images_materials_DarkRecess_DomeCream':'byte-identical to Pass 6',
            'limestone_vertices_pass6_pass6b':[len(old['POSITION']),len(new['POSITION'])],
            'limestone_vertices_carried_byte_identical':kept,
            'limestone_vertices_dropped_lower_shaft':int((~keep).sum()),
            'limestone_triangles_carried_byte_identical':len(tri0),
            'lower_shaft_triangles_replaced':int(lower.sum()),
            'patch_vertices':int(len(p)),'triangles':int(triangles)}


def pass_6b():
    import hashlib,json,tempfile,time
    import numpy as np
    from review import bounds,glb_contract,tri_count
    started=time.time()
    bpy.ops.wm.open_mainfile(filepath=str(PASS6_BLEND),load_ui=False)
    city=[bpy.data.objects[n] for n in ('DarkRecess','DomeCream','Limestone')]
    assert tri_count(city)==PASS6_TRIANGLES
    assert all(o.matrix_world==Matrix() for o in city)
    patch,replaced,shaft_points,jamb_turn=flute_patch(city[2])
    devices,ao=bake_patch_ao(patch,city[2],replaced)
    PASS6B_SCRATCH.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=PASS6B_SCRATCH,prefix='.pass6b-') as folder:
        patch_glb=Path(folder)/'flutes.glb'
        staged=Path(folder)/PASS6B_GLB.name
        for o in bpy.context.view_layer.objects:
            o.select_set(o==patch)
        bpy.ops.export_scene.gltf(filepath=str(patch_glb),export_format='GLB',export_yup=True,
            use_selection=True,export_texcoords=True,export_normals=True,export_vertex_color='ACTIVE',
            export_animations=False,export_cameras=False,export_lights=False,export_extras=False)
        keep,lower=splice_patch(shaft_points,patch_glb,staged)
        report=check_splice(staged,keep,lower)
        primitives,file_tris,packed=glb_contract(staged)
        assert primitives==3 and file_tris==report['triangles']==PASS6_TRIANGLES<=240000
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.ops.import_scene.gltf(filepath=str(staged))
        imported=[o for o in bpy.context.scene.objects if o.type=='MESH']
        fresh=bounds(imported)
        assert np.allclose(fresh['min']+fresh['max'],PASS6_BOUNDS,atol=.005),fresh
        assert tri_count(imported)==PASS6_TRIANGLES
        assert sorted(m.name for o in imported for m in o.data.materials)==sorted(
            ('Citadel_DarkRecess','Citadel_DomeCream','Citadel_Limestone'))
        assert all(o.data.color_attributes and o.data.uv_layers for o in imported)
        colors=_color_range(staged)
        patch_ao=colors['Limestone'][report['limestone_vertices_carried_byte_identical']:]
        assert len(patch_ao)==report['patch_vertices'] and abs(np.sort(patch_ao)[[0,-1]]-np.sort(ao)[[0,-1]]).max()<.003
        every=np.concatenate(list(colors.values()))
        global_range,global_mean=(every.min(),every.max()),every.mean()
        before=np.concatenate(list(_color_range(PASS6_GLB).values()))
        pass6_range=(before.min(),before.max())
        staged.replace(PASS6B_GLB)
    report={'asset':'Citadel Downhill / Pass 6b','source':PASS6_GLB.name,
            'change':'western spire lower shaft recut as 14 crisp flutes below the 265.45 m collar',
            'flute':{'channels':SHAFT_BAYS,'depth_at_jamb_m':FLUTE_DEPTH,'depth_at_centre_m':FLUTE_DEPTH+FLUTE_SCOOP,
                     'mouth_half_width_deg':round(math.degrees(FLUTE_MOUTH),4),
                     'floor_half_width_deg':round(math.degrees(FLUTE_FLOOR),4),
                     'jamb_normal_from_radial_deg_median':jamb_turn},
            'ao':{'attribute':'COLOR_0',
                  'recipe':'Pass 6 recipe: Cycles EMIT bake of .76*(.48*AO(26 m)+.52*AO(6.5 m))+.24 to the patch only',
                  'occluders':'whole Pass 6 city with the 252 replaced Limestone quads deleted',
                  'cycles_device':', '.join(f'{d} (OptiX)' for d in devices),
                  'ao_node_samples':28,'cycles_samples':24,'distances_m':[6.5,26],
                  'weights':{'26 m':.48,'6.5 m':.52},'floor':.24,
                  'bake_target':'BYTE_COLOR CORNER, active and render color, alpha 1',
                  'patch_material':'Citadel_Limestone restored after bake',
                  'patch_corners':int(len(ao)),
                  'patch_linear_percentiles_0_10_50_90_100':[round(float(v),4) for v in np.percentile(ao,[0,10,50,90,100])],
                  'patch_glb_linear_range':[round(float(patch_ao.min()),4),round(float(patch_ao.max()),4)],
                  'global_glb_linear_range':[round(float(v),4) for v in global_range],
                  'global_glb_linear_mean':round(float(global_mean),6),
                  'pass6_glb_linear_range':[round(float(v),4) for v in pass6_range]},
            'glb_vs_pass6':report,'bounds_three_y_up_m':fresh,'embedded_maps':packed,'fresh_import':True,
            'glb':PASS6B_GLB.name,'glb_bytes':PASS6B_GLB.stat().st_size,
            'sha256':hashlib.sha256(PASS6B_GLB.read_bytes()).hexdigest(),'seconds':round(time.time()-started,1)}
    (PASS6B_SCRATCH/'build_v6b.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('PASS6B VERIFIED',json.dumps(report,indent=2),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--draft',action='store_true',help='Produce the first comparison only')
    parser.add_argument('--reference',type=Path,default=Path(os.environ.get('IR_REFERENCE_DIR',HERE.parent/'ref'))/'crops'/'castle_f01.png')
    parser.add_argument('--pass-6b',action='store_true',
                        help='Splice the recut western spire lower shaft into the approved Pass 6 GLB')
    args=parser.parse_args(sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else [])
    if args.pass_6b:
        pass_6b()
        return
    bpy.ops.wm.read_factory_settings(use_empty=True)
    foothills()
    palaces()
    keep()
    arches()
    towers()
    meshes=materialize()
    import review
    review.finish(meshes, tiers, args.reference, args.draft)


if __name__=='__main__':
    main()
