"""One-shot project packaging and verified frame delivery, loaded by worker.py."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil


def _local_input(root,path):
    path = Path(_os.path.abspath(path))
    if not path.is_relative_to(root) or not path.is_file() or path.resolve()!=path:
        raise ValueError(f'Expected a regular file inside {root} without symlinks: {path}')
    return path


def _bundle_inputs(root,snapshots):
    import hashlib
    files = {}
    def add(path,role,expected=None):
        source = _local_input(root,path)
        digest = _sha256(source)
        if expected and expected!=digest:
            raise ValueError('Input changed during build: '+str(source))
        files.setdefault(source,(role,digest))
    # A file may have several roles. Check every snapshot, retaining the first role.
    for role,inputs in snapshots:
        for path,digest in inputs.items():
            if digest is not None:
                add(path,role,digest)
    if _b.data.libraries:
        raise ValueError('Make linked libraries local before bundling')
    assets = set(_packable())
    packed = _packed_strip_paths()
    for asset in assets:
        add(_b.path.abspath(asset.filepath),'asset')
    # A packed ID can retain a stale path from a base project. Only infer
    # an additional source when its bytes match the embedded asset.
    for asset in [*_b.data.images,*_b.data.sounds,*_b.data.fonts]:
        if asset.packed_file and asset.filepath:
            path = Path(_os.path.abspath(_b.path.abspath(asset.filepath)))
            if path not in files and path.is_relative_to(root) and path.is_file():
                source = _local_input(root,path)
                digest = hashlib.sha256(asset.packed_file.data).hexdigest()
                if _sha256(source)==digest:
                    files[source] = ('asset',digest)
    known = {_os.path.normpath(_b.path.abspath(a.filepath)) for a in assets}|packed
    for owner,paths in _b.data.file_path_map().items():
        for path in paths:
            if path and _os.path.normpath(_b.path.abspath(path)) not in known:
                raise ValueError(f'Unsupported external dependency on {owner.name}: {path}')
    return files


def _build_bundle(job,build):
    options = job['options']
    root = Path(options['import-root'])
    output = Path(options['output'])
    if _os.path.lexists(output):
        raise FileExistsError(output)
    if root==root.parent or not Path(job['file']).is_relative_to(root):
        raise ValueError('Choose a project root containing the entry')
    entry = _local_input(root,job['file'])
    def snapshot(paths):
        return {path:_sha256(_local_input(root,path)) for path in paths}
    includes = snapshot(root/p for p in job['includes'])
    base = snapshot([options['input']]) if options.get('input') else {}
    captured = {}
    def capture(path):
        asset = _local_input(root,path)
        if asset not in captured:
            captured[asset] = _sha256(asset)
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder)
        previous = Path.cwd()
        try:
            _os.chdir(root)
            imports = build(stage,capture)
            files = _bundle_inputs(root,[
                ('entry',{entry:job['entryHash']}),('base',base),('asset',captured),
                ('module',imports),('module',job.get('dependencies',{})),('include',includes),
            ])
            packed = packAssets()
            scene = _b.context.scene
            render = scene.render
            metadata = dict(scene=scene.name,camera=scene.camera.name if scene.camera else None,
                            engine=render.engine,resolution=list(_pixels(None)),fps=render.fps/render.fps_base,
                            start=scene.frame_start,end=scene.frame_end,samples=scene.cycles.samples if render.engine=='CYCLES' else None,
                            view=scene.view_settings.view_transform)
            save(str(stage/'scene.blend'))
        finally:
            _os.chdir(previous)
        def relative(path):
            return (Path('source')/Path(path).relative_to(root)).as_posix()
        entries = []
        for source,(role,digest) in sorted(files.items()):
            dest = stage/relative(source)
            dest.parent.mkdir(parents=True,exist_ok=True)
            with dest.open('xb') as to,source.open('rb') as src:
                shutil.copyfileobj(src,to)
            if _sha256(dest)!=digest:
                raise ValueError('Input changed while copying: '+str(source))
            entries.append(dict(path=relative(source),role=role,sha256=digest))
        entries.append(dict(path='scene.blend',role='scene',sha256=_sha256(stage/'scene.blend')))
        manifest = dict(format=1,asdblend=job['version'],blender=_b.app.version_string,
                        build=_b.app.build_hash.decode(),entry=relative(job['file']),
                        noLib=bool(options.get('no-lib')),
                        base=relative(options['input']) if options.get('input') else None,
                        render=metadata,files=entries)
        (stage/'bundle.json').write_text(json.dumps(manifest,ensure_ascii=False,allow_nan=False,indent=2)+'\n')
        # Reserve a new directory even when another command won a race to the path.
        output.mkdir()
        for item in [e['path'] for e in entries]+['bundle.json']:
            dest = output/item
            dest.parent.mkdir(parents=True,exist_ok=True)
            _os.link(stage/item,dest)
    return dict(output=str(output),entry=manifest['entry'],files=len(entries),packed=len(packed),render=metadata)


def _verify_bundle(path):
    root = Path(path).resolve()
    manifest = json.loads(_local_input(root,root/'bundle.json').read_text())
    if manifest['format']!=1:
        raise ValueError('Unknown bundle format')
    roles = {}
    for item in manifest['files']:
        rel = item['path']
        if Path(rel).is_absolute() or '..' in Path(rel).parts or rel in roles:
            raise ValueError('Invalid bundle path: '+rel)
        file = _local_input(root,root/rel)
        if _sha256(file)!=item['sha256']:
            raise ValueError('Bundle content changed: '+rel)
        roles[rel] = item['role']
    if (roles.get(manifest['entry'])!='entry' or roles.get('scene.blend')!='scene' or
        manifest['base'] is not None and roles.get(manifest['base'])!='base'):
        raise ValueError('Incomplete bundle')
    return dict(verified=True,files=len(roles),entry=manifest['entry'],output=str(root))


def _batch_source(root):
    manifest = root/'asdblend.json'
    if root.is_symlink() or manifest.is_symlink() or not manifest.is_file():
        raise ValueError('Missing or unsafe batch manifest: '+str(manifest))
    raw = manifest.read_bytes()
    config = json.loads(raw)
    digest,receipts = _batch_receipts(root,raw)
    if config.get('format')!=1 or receipts.is_symlink() or not receipts.is_dir():
        raise ValueError('Unknown or unverified batch: '+str(root))
    return config,digest,receipts


def _copy_info(path,rate,length):
    from fractions import Fraction
    import hashlib,subprocess
    probe = shutil.which('ffprobe')
    if not probe:
        raise ValueError('Copying an audio stream needs ffprobe')
    args = [probe,'-v','error','-select_streams','a:0']
    streams = json.loads(subprocess.check_output(args+['-show_streams','-of','json',str(path)]))['streams']
    if not streams or streams[0]['codec_name']!='aac':
        raise ValueError('Expected an AAC stream for --copy-audio')
    track = streams[0]
    timebase = Fraction(track['time_base'])
    if track.get('start_pts')!=0 or 'duration_ts' not in track or abs(
            track['duration_ts']*timebase-length/rate)*int(track['sample_rate'])>1:
        raise ValueError('Copied audio must start at zero and match the selected video duration')
    # Stream packet metadata to keep memory independent of shot length.
    with subprocess.Popen(args+['-show_packets','-show_data_hash','sha256','-show_entries',
            'packet=pts,dts,duration,data_hash','-of','csv',str(path)],stdout=subprocess.PIPE) as proc:
        digest = hashlib.file_digest(proc.stdout,'sha256').hexdigest()
    if proc.returncode:
        raise ValueError('Audio packet check failed')
    return dict(timeBase=str(timebase),packetsSha256=digest,sampleRate=int(track['sample_rate']),
                channels=track['channels'],durationTicks=track['duration_ts'])


def _handoff_segments(options,frames):
    root = Path(options['batch'])
    first,end = frames[0],frames[-1]+1
    if 'splice' not in options:
        return [(root,range(first,end))]
    start,sep,path = options['splice'].partition('=')
    cut = int(start) if sep and path and re.fullmatch(r'-?\d+',start) else None
    if cut is None or not first<cut<end:
        raise ValueError('Expected splice FRAME=DIR inside the selected range after the first frame')
    return [(root,range(first,cut)),(Path(path).absolute(),range(cut,end))]


def _handoff_frame(src,proofs,cfg,staged):
    if src.is_symlink() or not src.is_file():
        raise ValueError('Missing or unsafe frame '+str(src))
    if staged is not None:
        try:
            _os.link(src,staged)
        except OSError:
            shutil.copyfile(src,staged)
    digest,verified = _check_frame(staged or src,proofs,tuple(cfg['resolution']),cfg['depth'],src.name)
    if not verified:
        raise ValueError('Unverified frame '+str(src))
    return digest


def _handoff_timeline(segments,relative,movie_dir):
    entries,sources = [],[]
    # Revisions and sampling plans may differ across the cut.
    shared = ('start','sourceFPS','remap','deliveryRemap','resolution','depth',
              'pixelAspect','colorMode','transparent','view')
    for root,segment in segments:
        cfg,manifest_hash,proofs = _batch_source(root)
        fps = cfg['fps'] or cfg['sourceFPS']
        if not sources:
            base,base_fps = cfg,fps
            rate = _movie_rate(fps)
        elif fps!=base_fps or any(base[k]!=cfg[k] for k in shared):
            raise ValueError('Incompatible timing, size or color settings at splice')
        sources.append(dict(start=segment.start,path=relative(root/'asdblend.json'),
                            sha256=manifest_hash,revision=cfg['revision']))
        _,times = _source_frames(segment,cfg['start'],cfg['sourceFPS'],fps)
        for f,source in zip(segment,times):
            i = len(entries)
            src = root/f'{f:04d}.png'
            staged = movie_dir/f'{i:08d}.png' if movie_dir else None
            digest = _handoff_frame(src,proofs,cfg,staged)
            entries.append(dict(number=f,pts=i,sourceFrame=source,file=relative(src),sha256=digest))
    return base,rate,sources,entries


def _handoff(options):
    output = Path(options['output'])
    movie = output.with_suffix('.mp4') if options.get('movie') else None
    if _os.path.lexists(output) or movie and _os.path.lexists(movie):
        raise FileExistsError('Expected unused handoff paths')
    frames = _frame_list(options['frames'])
    if not _consecutive(frames):
        raise ValueError('Handoff needs consecutive integer frames')
    segments = _handoff_segments(options,frames)
    def relative(path):
        return _os.path.relpath(path,output.parent)
    output.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        stage = Path(folder)
        base,rate,sources,entries = _handoff_timeline(segments,relative,stage if movie else None)
        record = dict(format=1,start=frames[0],end=frames[-1],fps=float(rate),timeBase=[rate.denominator,rate.numerator],
                      durationFrames=len(frames),durationSeconds=float(len(frames)/rate),
                      resolution=base['resolution'],pixelAspect=base['pixelAspect'],depth=base['depth'],
                      sources=sources,frames=entries)
        audio = options.get('sound')
        offset = frames[0]-base['start']
        if audio:
            if offset<0:
                raise ValueError('Audio starts at the scene start')
            record['sound'] = dict(file=relative(audio),sha256=_sha256(Path(audio)),offsetSeconds=float(offset/rate))
        copy = options.get('copy-audio',False)
        if copy:
            if offset:
                raise ValueError('Audio copy requires a range starting at the scene start')
            before = _copy_info(audio,rate,len(frames))
        if movie:
            preview = _encode_movie(_movie_encoder(),stage,rate,len(frames),audio,offset,base['pixelAspect'],copy)
            if audio and _sha256(Path(audio))!=record['sound']['sha256']:
                raise ValueError('Audio changed during encoding')
            if copy:
                if before!=_copy_info(preview,rate,len(frames)):
                    raise ValueError('Audio stream or packet timing changed')
                record['sound']['copied'] = before
            record['movie'] = dict(file=relative(movie),sha256=_sha256(preview))
        staged = stage/'handoff.json'
        staged.write_text(json.dumps(record,allow_nan=False,ensure_ascii=False,indent=2)+'\n')
        if movie:
            _os.link(preview,movie)
        _os.link(staged,output)
    return dict(output=str(output),frames=len(entries),fps=float(rate),batches=len(sources),
                movie=str(movie) if movie else None)
