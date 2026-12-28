// Keep signatures and examples in the runtime. These search terms connect
// common modeling tasks to helper names even when the words differ.
const intent: Record<string, string> = {
  preset: "reuse defaults partial function repeat settings style",
  disk: "disc cylinder round base hub foot",
  ellipsoid: "ball sphere oval wheel knob",
  ring: "circular rim hoop pipe trim torus",
  group: "empty local parent hierarchy furniture room collection",
  part: "attach child parent local position rotation finish furniture",
  box: "furniture panel cabinet desk drawer plank rounded corners shared mesh",
  grainUV: "wood grain plank texture uv projection",
  rod: "cylinder between points rail leg pole bar strut",
  curve: "editable bezier spline tube pipe cable hose handle wire",
  assembly: "group product assembly hierarchy parts pivot",
  anchor: "attach point socket snap mount pivot",
  variant: "assembly duplicate copy material overrides linked hierarchy",
  place: "surface placement rest object on top align snap",
  arrange: "grid layout pack products container padding spacing",
  material:
    "metal brass metallic glass transparent dielectric transmission anisotropy",
  microSurface:
    "procedural texture grain noise micro imperfections bump surface detail",
  mapping: "texture coordinates uv map transform scale",
  layer: "mix blend layered material shader mask",
  animateInput: "animate shader input material keyframes fade reveal opacity",
  text: "label typography font kerning tracking brand design",
  imagePlane: "image plane transparent decal logo artwork uv",
  decal: "wrap label on curved bottle cylindrical surface shrinkwrap",
  svg: "import logo vector graphic scalable artwork paths",
  grid: "quad grid winding reverse topology seam normals wrap vertices",
  mesh: "collection mesh geometry topology faces",
  hairCurves:
    "hair curves native strands batch point radius attribute tint groom",
  cameraPath:
    "cinematic camera dolly choreography path lens aim focus travel speed",
  composeCamera: "camera composition screen anchor subject width",
  bakeCamera: "camera bake aim target rack focus animated depth field",
  animate: "easing keyframes timing animation interpolation curve overshoot",
  beat: "timeline marker named timing animation frame",
  retime: "scale timing group markers animation delay keyframes",
  stagger: "cascade animation delay variation timing",
  settle: "damped spring oscillation bounce animation timing",
  keys: "keyframes shared action slot camera animation",
  clearKeys: "remove keyframes shared action slot camera animation",
  sampleTimeline: "animation fractional subframe scenes timeline samples",
  checkTimeline: "animation verify timeline limits worst frame",
  checkContact: "animation contact points gap pencil tip distance",
  checkFraming: "animation margin headroom framed visibility screen edges",
  checkCamera: "animation continuity jump cut camera speed lens focus",
  checkVisibility: "visibility silhouette visible camera blockers clipping ray",
  checkOcclusion: "occlusion specific blocker obstruction silhouette",
  checkClearance: "clearance collision interference triangle surface gap",
  checkHold: "hold drift end title pixels stability",
  checkMotion: "world motion velocity speed acceleration jerk",
  checkScreenMotion: "screen motion pixel velocity acceleration jerk",
  checkFocus: "focus error blur sharpness depth tolerance pixels",
  sound: "sound audio sequencer strip cue trim fade volume",
  packAssets: "pack assets portable project media fonts images audio",
  renderBatch:
    "resume rendering production cache frames repair interrupted sequence sample overrides",
  sweep:
    "taper tapered hair locks strand braid path profile geometry variable thickness extrusion",
  profile: "interpolate width radius thickness taper silhouette control points",
  spline: "smooth curve control points path arc length catmull rom",
  ribbon: "strip strap belt flat hair strand along curve",
  tube: "pipe cable hose circular cross section along curve",
  pathPoints: "equally spaced points along curve sample distance",
  loftSurface: "body torso clothing parametric reusable function",
  surfacePatch: "clothes clothing garment panel shirt sleeve jacket collar hem",
  offsetSurface:
    "clothes garment jacket coat shirt fit clothing following body shell",
  offsetAt: "cloth garment normal clearance",
  loftProfiles: "transition arbitrary rings cross sections",
  extrude: "plate holes cutout profile thickness",
  revolve: "lathe vase spin profile",
  scatter: "distribute randomly surface seeds",
  instances:
    "scatter trees grass vegetation repeat copies object geometry nodes",
  radialArray: "circular copies objects around center ring repeat",
  alongPath: "repeat objects along curve distribute equally spaced copies",
  duplicate: "copy linked mesh geometry",
  bind: "rigging skin skinning mesh bone heat weights",
  transferWeights: "clothing copy skin weights garment body",
  attach: "rig rigid accessory parent bone",
  bone: "skeleton joint rigging",
  armature: "skeleton rigging",
  ik: "inverse kinematics limb target",
  clip: "animation reusable walk cycle loop action motion",
  track: "animation clip channel bone pose",
  bakeTrack: "procedural motion sample walk cycle function",
  play: "action clip repeat loop animation playback",
  blendClips: "cross fade transition animation",
  toon: "toon shading anime cartoon cel shader material",
  outline: "toon ink stroke silhouette cartoon border",
  rimLight: "backlight edge lighting",
  gradient: "shader color transition",
  fresnel: "shader edge rim reflection",
  fitCamera: "camera framing fit objects in view",
  alignCamera: "camera match reference photo",
  groom: "hair strands fur grow scalp",
  deform: "sculpt face shape edit move vertices",
};

function terms(s: string) {
  return (
    s
      .toLowerCase()
      .match(/[a-z0-9]+/g)
      ?.map((t) => t.replace(/ies$/, "y").replace(/(?<!s)s$/, "")) ?? []
  );
}

export function api(
  source: string,
  names: string | string[] = [],
  category?: string,
  search?: string,
) {
  const requested = new Set(typeof names === "string" ? [names] : names);
  const marker = "# Category: ";
  const query = search?.trim().toLowerCase();
  const words = terms(query ?? "").filter(
    (t) =>
      !["a", "an", "to", "for", "the", "on", "with", "of", "how"].includes(t),
  );
  function rank(
    name: string,
    signature: string,
    details: string,
    group: string,
  ) {
    if (!query) return 0;
    const description = [signature, details, group].join(" ").toLowerCase();
    const tags = new Set(terms(intent[name] ?? ""));
    if (name.toLowerCase() === query) return 100;
    if (description.includes(query)) return 50;
    if (!words.length) return null;

    // Every word must match. Each intent tag adds one ranking point.
    const text = new Set(terms(description));
    let score = 1;
    for (const word of words) {
      if (tags.has(word)) score++;
      else if (!text.has(word)) return null;
    }
    return score;
  }

  const entries = [];
  for (const match of source.matchAll(
    /^def (([a-zA-Z]\w*)\([^\n]*\)):\n    """([^\n]*?) \| (.*?)"""/gms,
  )) {
    const [, signature, name, details, example] = match;
    const header = source.lastIndexOf(marker, match.index);
    const start = header < 0 ? 0 : header + marker.length;
    const group = source.slice(start, source.indexOf("\n", start));
    if (
      (requested.size && !requested.has(name)) ||
      (category && category !== group)
    )
      continue;
    const score = rank(name, signature, details, group);
    if (score === null) continue;
    entries.push({
      score,
      entry: { category: group, name, signature, details, example },
    });
  }
  if (Array.isArray(names) && requested.size) {
    const matches = new Map(entries.map(({ entry }) => [entry.name, entry]));
    return [...requested].map((name) => {
      const match = matches.get(name);
      if (!match) throw Error("Unknown API " + name);
      return match;
    });
  }
  return entries.sort((a, b) => b.score - a.score).map((e) => e.entry);
}
