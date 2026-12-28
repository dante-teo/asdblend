// Compare authoring styles using the same runtime. Both sides are .asdb.
export const modeling = [
  {
    name: "Shelves",
    before: `g=group("Rack")
m=material()
fn shelf(z,paint:m) { return box(.8,.34,.025,parent:g,material:paint,bevel:.002,at:(0,0,z)) }
for i in range(4) { shelf(i*.33) }
shelf(1.32,material(#253344))`,
    after: `g=group("Rack")
m=material()
shelf=preset(box,.8,.34,.025,parent:g,material:m,bevel:.002)
for i in range(4) { shelf(at:(0,0,i*.33)) }
shelf(at:(0,0,1.32),material:material(#253344))`,
  },
  {
    name: "Chair base",
    before: `g=group("Pivot")
m=material()
rod((0,0,.085),(0,0,.155),.1,24,parent:g,material:m,bevel:.004,name:"Hub")
rod((0,0,.155),(0,0,.425),.04,24,parent:g,material:m,bevel:.004,name:"Lift")
curve([(x,y,0) for x,y in ellipse(.05,.05,32)],.008,True,parent:g,at:(0,0,.38),material:m,name:"Ring")
for x,y in ellipse(.32,.32,5) {
    rod((0,0,.13),(x,y,.08),.02,parent:g,material:m)
    part(smooth(ellipsoid((.05,.04,.045))),g,(x,y,.045),material:m,name:"Caster")
}`,
    after: `g=group("Pivot")
m=material()
hub=preset(disk,parent:g,material:m,bevel:.004,rotation:(0,0,180deg))
hub(.1,.07,at:(0,0,.12),name:"Hub")
hub(.04,.27,at:(0,0,.29),name:"Lift")
ring(.05,.008,parent:g,at:(0,0,.38),material:m)
for x,y in ellipse(.32,.32,5) {
    rod((0,0,.13),(x,y,.08),.02,parent:g,material:m)
    ellipsoid((.05,.04,.045),(x,y,.045),parent:g,smooth:True,material:m,name:"Caster")
}`,
  },
  {
    name: "Repeated fittings",
    before: `g=group("Panel")
m=material()
fn trim(x,z,r:.012) { return part(smooth(ellipsoid((r,r,r))),g,(x,0,z),material:m,name:"Stud") }
for x in [-.2,0,.2] {
    for z in [.2,.36] { trim(x,z) }
}
trim(0,.48,.018)`,
    after: `g=group("Panel")
m=material()
trim=preset(ellipsoid,radii:.012,parent:g,material:m,smooth:True,name:"Stud")
for x in [-.2,0,.2] {
    for z in [.2,.36] { trim(center:(x,0,z)) }
}
trim(center:(0,0,.48),radii:.018)`,
  },
];
