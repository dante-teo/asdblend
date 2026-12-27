"""A fictional studio set. All distances and finish choices are local to this example."""
from math import cos, sin, pi, tau
from pathlib import Path
from random import Random

import bpy
import asdblend as ab


def finish(hex_code, rough=.38, **options):
    return ab.material(ab.rgb('#'+hex_code),rough=rough,**options)


def put(obj, name, at, mat, edge=0):
    obj.name = name
    obj.location = at
    if mat:
        ab.assign(obj,mat)
    if edge:
        ab.bevel(obj,edge)
    return obj


def block(name, at, size, mat, edge=.014):
    return put(ab.box(*size),name,at,mat,edge)


def disk(name, at, r, h, mat, edge=.003):
    return put(ab.cylinder(r,h,vertices=48),name,at,mat,edge)


def finishes():
    global gold, linen, clay, cedar, paper, ink, blush
    gold = finish('e2ac67',.23,metallic=.92,anisotropy=.26)
    linen = finish('f8dfc4')
    clay = finish('ab675b')
    cedar = finish('66362e',.32,coat=.2)
    paper = finish('fff5df')
    ink = finish('331c20')
    blush = finish('dc9991',.23,coat=.6)
    ab.microSurface(linen,.025,.0005)
    ab.microSurface(clay,.01,.0006)


def palette():
    parts = [block('Enamel case',(0,0,.042),(.82,.55,.084),cedar,.038),
             block('Brass inset',(0,0,.086),(.792,.522,.024),gold,.011),
             block('Liner',(0,0,.101),(.758,.49,.014),blush,.007)]
    for i,shade in enumerate(['bc594d','db9887','cf743f','8e313b','ffcf9d','a45944']):
        x,y = ((i%3)-1)*.246, (i//3-.5)*.238
        parts.append(disk('Rim',(x,y,.116),.111,.024,gold))
        mat = finish(shade,.76)
        ab.microSurface(mat,.002,.0004,.38)
        parts.append(disk('Pigment',(x,y,.128),.102,.013,mat,.006))
        stamp = ab.curve([(x+.068*cos(t),y+.068*sin(t),.1345) for t in (i*tau/36 for i in range(36))],
                         radius=.0017,closed=True)
        ab.assign(stamp,mat)
        parts.append(stamp)
    return ab.assembly('Palette',parts)


def compact():
    parts = [disk('Powder case',(0,0,.052),.216,.104,blush,.026),
             disk('Hinge band',(0,0,.101),.217,.018,gold),
             disk('Lid',(0,0,.136),.213,.062,blush,.021)]
    seal = ab.svg(Path(__file__).with_name('seal.svg'),width=.13,name='Foil')
    ab.decal(parts[-1],seal,face='top',offset=.001)
    return ab.assembly('Compact',parts)


def bottle():
    body = put(ab.smooth(ab.revolve([(.068,0),(.083,.008),(.086,.02),(.086,.226),
        (.082,.24),(.066,.25),(.046,.258),(.046,.274)],resolution=48)),'Enamel',(0,0,0),blush)
    ab.decal(body,put(ab.text('L U M A',.026),'Bottle type',(0,0,0),ink),wrap=True,offset=.0007)
    cap = disk('Cap',(0,0,.328),.061,.1,cedar,.008)
    rim = disk('Collar',(0,0,.272),.058,.025,gold)
    kit = ab.assembly('Eau',[body,cap,rim])
    ab.anchor(kit,'Top',(0,0,.378))
    return kit


def drawer():
    pieces = [block('Floor',(0,0,.595),(3.12,1.33,.065),clay),
              block('Front',(0,-.705,.777),(3.26,.105,.40),linen,.028),
              block('Handle',(0,-.8,.81),(.49,.095,.053),gold,.018)]
    for x in (-1.535,-.97,.94,1.535):
        pieces.append(block('Divider',(x,0,.753),(.04,1.32,.285),linen))
    pieces.append(block('Back',(0,.64,.75),(3.12,.042,.28),linen))
    products = palette()
    products.location = (-.38,-.227,.628)
    products.rotation_euler.z = -.04
    case = compact()
    case.location = (.48,-.215,.628)
    pieces.extend([products,case])
    bottles = [bottle()]
    for mat in (linen,clay,cedar,blush):
        bottles.append(ab.variant(bottles[0],materials={blush:mat}))
    for i,o in enumerate(bottles):
        o.rotation_euler.x = pi/2
        o.location = (-.67+i*.31,.552,.724)
    pieces.extend(bottles)
    divider = block('Twin trays',(0,.081,.696),(1.86,.018,.129),linen,.006)
    pieces.append(divider)
    for i in (-1,1):
        for j in (-.33,.22):
            pieces.append(disk('Travel pot',(1.23*i,j,.735),.182,.205,cedar,.022))
            pieces.append(disk('Lid',(1.23*i,j,.85),.188,.062,gold,.014))
    assert ab.bbox(products,recursive=True).max.y < ab.bbox(divider).min.y
    label = put(ab.text('L U M A',.056),'Press mark',(0,0,0),gold)
    ab.decal(pieces[1],label,at=(0,0,.91))
    return ab.assembly('Tray',pieces)


def mirror():
    x,z = -.12,2.55
    def plate(name,w,h,r,y,mat):
        obj = ab.extrude(ab.roundedRect(w,h,r,segments=24),.04)
        obj.rotation_euler.x = pi/2
        return put(obj,name,(x,y,z),mat,.009)
    plate('Frame',2.26,2.83,1.11,.49,gold)
    plate('Recess',2.19,2.76,1.08,.445,cedar)
    frost = finish('e4ebe4',.35,metallic=.43)
    ab.animateInput(frost,'Roughness',[(105,.56),(165,.19)],ease='SINE:IN_OUT')
    sheen = ab.layer(frost,mask=.2,base=ab.rgb('#fff8df'),metallic=.15,rough=.6)
    ab.animateInput(sheen,'Fac',[(116,.12),(159,.68)],ease='SINE:IN_OUT')
    plate('Frosted glass',2.17,2.74,1.07,.40,frost)
    title = finish('371e1f')
    small = finish('583234')
    ab.animateInput(title,'Alpha',[(116,0),(139,1)],ease='SINE:IN_OUT')
    ab.animateInput(small,'Alpha',[(138,0),(160,1)],ease='SINE:IN_OUT')
    for body,h,size,space,color in [('LUMA',2.95,.47,.15,title),('A T E L I E R',2.63,.135,.14,title),
                                    ('MAKEUP  /  BROWS',2.26,.138,.08,small),
                                    ('B O O K I N G S',1.98,.09,.12,small),('luma.example',1.81,.158,.05,small)]:
        obj = put(ab.text(body,size,tracking=space),body,(x,.346,h),color)
        obj.rotation_euler.x = pi/2
    block('Rule',(x,.35,2.451),(.92,.009,.009),gold,.002)
    art = ab.svg(Path(__file__).with_name('seal.svg'),width=.26,name='Star')
    art.rotation_euler.x = pi/2
    art.location = (x,.341,3.41)


def flowers():
    rng = Random(11)
    straw = [finish(c,.7) for c in ('d09054','ffd68e','ead1a2')]
    vase = put(ab.smooth(ab.revolve([(.1,0),(.135,.01),(.172,.24),(.16,.295),(.074,.39),
        (.074,.45),(.063,.45),(.063,.395)],caps=False,resolution=48)),'Vase',(1.18,-.08,1.12),clay)
    collar = disk('Lip',(1.18,-.08,1.565),.079,.018,gold)
    for j in range(32):
        a = tau*j/32
        rib = ab.curve([(r*cos(a),r*sin(a),z) for z,r in
                        [(0,.1),(.01,.135),(.24,.172),(.295,.16),(.39,.074),(.44,.074)]],radius=.004)
        rib.location = vase.location
        ab.assign(rib,clay)
    sage = finish('68683d',.42)
    for side in (-1,1):
        branch = ab.curve([(1.18,-.08,1.55),(1.18+.18*side,-.21,1.80),(1.18+.34*side,-.26,2.02)],radius=.004)
        ab.assign(branch,sage)
        for i in range(7):
            dx = side*(.08+.045*i)
            leaf = ab.ellipsoid((.046,.014,.093),segments=12)
            ab.assign(leaf,sage)
            leaf.location = (1.18+dx+(-1)**i*.035,-.22-i*.012,1.67+i*.066)
            leaf.rotation_euler = (.04,(-1)**i*.65+side*.34,i*.22)
            ab.smooth(leaf)
            t = (leaf.location.z-1.55)/.47
            point = (1.18+.34*t*side,-.08-.18*t,leaf.location.z)
            stalk = ab.curve([point,tuple(leaf.location)],radius=.003)
            ab.assign(stalk,sage)
    stems = []
    for i in range(7):
        h = rng.uniform(.55,1.04)
        dx = (i-3)*.131
        dy = rng.uniform(-.19,.19)
        def center(t):
            return (dx*t**1.5,dy*t,h*t)
        stem = ab.curve([center(t/12) for t in range(13)],radius=.004)
        ab.assign(stem,straw[0])
        fibers = []
        for _ in range(560):
            t = rng.uniform(.31,.97)
            x,y,z = center(t)
            theta = rng.random()*tau
            r = (.035+.067*sin(pi*(t-.31)/.66))*rng.uniform(.6,1.05)
            lift = rng.uniform(.07,.17)
            u,v = r*cos(theta),r*sin(theta)
            fibers.append([(x,y,z),(x+u*.7+dx*.07,y+v*.7,z+lift*.36),(x+u+dx*.18,y+v,z+lift)])
        plume = ab.hairCurves(fibers,radius=[.0019,.0013,.0002]*len(fibers),material=straw[i%3])
        part = ab.assembly('Plume',[stem,plume])
        part.location = (1.18+rng.uniform(-.04,.04),-.08,1.56)
        stems.append(part)
    ab.stagger(stems,'rotation_euler.y',[(60,0),(87,.08),(107,-.04),(132,0)],delay=2,variation=.35,seed=20)
    return stems


def studio():
    finishes()
    block('Studio wall',(0,1,2.2),(16,.1,12),finish('dab096'))
    block('Plaster',(0,.88,2.4),(3.7,.11,6),linen,.05)
    for i in range(17):
        for side in (-1,1):
            block('Fluting',(side*(1.84+i*.08),.77,2.3),(.041,.16,6),clay)
    block('Table',(0,0,1.06),(3.8,1.52,.12),linen,.04)
    lip = block('Brass edge',(0,0,1.006),(3.73,1.5,.028),gold)
    block('Base',(0,0,.49),(3.64,1.42,.125),cedar)
    for x in (-1.735,1.735):
        block('Side',(x,0,.18),(.16,1.42,1.68),cedar)
    block('Lower drawer',(0,-.68,.195),(3.26,.13,.43),linen,.03)
    block('Handle',(0,-.79,.23),(.48,.095,.053),gold,.018)
    block('Floor',(0,0,-.73),(15,12,.1),clay)
    # Cool reflections in the frosted panel, behind the entire camera path.
    for i in range(-4,5):
        block('Reflected screen',(i*1.85,-7.6,2.3),(1.68,.1,9),paper if i%3 else clay)
    mirror()
    tray = drawer()
    assert ab.bbox(tray,recursive=True).max.z < ab.bbox(lip).min.z
    stems = flowers()
    goods = [bottle()]
    for mat in (linen,cedar):
        goods.append(ab.variant(goods[0],materials={blush:mat}))
    stand = disk('Stand',(-1.13,-.24,1.145),.39,.05,gold,.02)
    ab.arrange(goods,stand,columns=3,gap=.028,above=True)
    case = compact()
    case.location = (-.23,-.44,1.12)
    # Directional light broken by the mullions of a high side window.
    sun = ab.light((-6,-3.4,6.3),3.2,type='SUN',target=(0,0,1.4),color=ab.rgb('#ffe5b5'))
    sun.data.angle = .048
    for i in range(3):
        block('Rail',(-3.01,-1.2,3.29+i*1.04),(.12,6.5,.138),cedar)
    for i in range(5):
        block('Upright',(-3.01,-2.8+i*1.06,4.15),(.12,.091,5.5),cedar)
    ab.light((-2.8,-3.5,5.3),300,type='AREA',color=ab.rgb('#ffe5c4'),size=3,target=(0,0,1.6))
    ab.light((2,-3,3.7),105,type='AREA',size=2,target=(0,-1,1))
    ab.light((1.95,.5,4.6),125,type='AREA',color=ab.rgb('#ffdd9c'),size=1.5,target=(.9,0,1.4))
    return tray,stems
