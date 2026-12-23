import { spawnSync } from "node:child_process";
// Tokenize within an open delimiter so Python ignores the host indentation.
const scan = String.raw`
import sys,io,tokenize,json
s=sys.stdin.read()
lines=s.split('\n')
depth=0
protected=set()
try:
 for t in tokenize.generate_tokens(io.StringIO('{'+s).readline):
    a,b=t.start
    if t.type==tokenize.OP:
        depth+=(t.string=='{')-(t.string=='}')
        if not depth:
            lines=lines[:a]
            lines[-1]=lines[-1][:b-(a==1)]
            break
    if t.end[0]>a:
        protected.update(range(a+1,t.end[0]+1))
 else: raise ValueError('missing }')
except Exception as e:
 sys.exit(str(e))
prefix=next((l[:len(l)-len(l.lstrip())] for l in lines if l.strip() and not l.lstrip().startswith('#')), '')
print(json.dumps([len("\n".join(lines))+1,[[l if i in protected else l.removeprefix(prefix),i in protected] for i,l in enumerate(lines,1)]]))
`;
export function native(s: string) {
  const r = spawnSync(process.env.PYTHON || "python3", ["-I", "-c", scan], {
    input: s,
    encoding: "utf8",
    maxBuffer: 64 * 1024 ** 2,
  });
  if (r.error || r.status) throw Error(String(r.error || r.stderr));
  return JSON.parse(r.stdout) as [number, [string, boolean][]];
}
