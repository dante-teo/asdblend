"""Brass compass for workshop.asdb. Edit BRASS while watch is running."""
from math import cos, radians, sin, tau

import bpy
import asdblend as ab

BRASS = '#efac5e'


def marker(scene, frame):
    angle = radians(60 - 10 * (frame - scene.frame_start))
    return (-.77 * sin(angle), .77 * cos(angle), .185)


def build():
    case = bpy.data.collections.new('Compass')
    bpy.context.scene.collection.children.link(case)
    brass = ab.material(ab.rgb(BRASS), metallic=.65, rough=.28)
    glass = ab.material(ab.rgb('#136065'), coat=.32)
    silk = ab.material(ab.rgb('#ec4941'), rough=.45)
    ivory = ab.material(ab.rgb('#fff1c2'))

    def disk(name, profile, finish):
        obj = ab.revolve(profile, resolution=64, name=name, collection=case)
        ab.assign(obj, finish)
        return obj

    disk('Case', [(.96, 0), (1, .035), (1, .13), (.98, .17)], brass)
    disk('Enamel', [(.9, .17), (.88, .18)], glass)

    def lip(u, v):
        radius = .88 + .1 * v
        return radius * cos(tau * u), radius * sin(tau * u), .17 + .035 * sin(v * tau / 2)

    bezel = ab.grid(64, 9, lip, wrap=True, reverse=True, collection=case, name='Bezel')
    ab.assign(ab.smooth(bezel), brass)
    for i in range(36):
        t = tau * i / 36
        tick = ab.box(.035 if i % 3 == 0 else .015, .11 if i % 3 == 0 else .055, .01, collection=case)
        tick.location = (-.78 * sin(t), .78 * cos(t), .185)
        tick.rotation_euler.z = t
        ab.assign(tick, ivory)
    needle = ab.extrude([(0, .77), (-.085, 0), (0, -.43), (.085, 0)], .04,
                        name='Needle', collection=case)
    ab.bevel(needle, .007)
    needle.location.z = .2
    ab.assign(needle, silk)
    disk('Pin', [(.093, .18), (.093, .25), (.065, .27)], brass)
    # The marker projects the tip onto the engraved scale.
    tip = bpy.data.objects.new('Pointer', None)
    case.objects.link(tip)
    tip.parent = needle
    tip.location = (0, .77, -.015)

    knot = ab.box(.18, .19, .12, collection=case)
    knot.location = (0, 1.06, .09)
    ab.bevel(knot, .035)
    ab.assign(knot, brass)
    fringe = [[(.06*x, 1.12, .1), (.07*x, 1.22, .08), (.2*x, 1.45, .02)] for x in
              (i / 12 - 1 for i in range(25))]
    ab.hairCurves(fringe, [.014, .018, .004] * 25, 'Tassel', silk, collection=case,
                  pointAttributes={'Root': [1, .5, 0] * 25},
                  curveAttributes={'Tint': [i / 24 for i in range(25)]})
    return needle
