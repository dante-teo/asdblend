With a sibling tools_local.py defining adjust(obj, amount), and an input containing Head and group cheek.L:

```
py {
    from tools_local import adjust
    def report(o):
        print(len(o.data.vertices))
}
o=lookup("Head")
report(o)
adjust(o,amount:1mm)
displace(o@cheek.L,.2mm,key:"Test")
camera((0,-5,1))
render(out:"candidate.png",size:64,samples:1)
```

Match camera distance to asset size. Inspect key deltas after reopening.
