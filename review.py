"""Transient camera renders and display-space comparisons. Runs inside Blender."""
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
import re


def _dimensions(scene,size):
    if size is None or size=='native':
        return None
    if 'x' in size:
        w,h = map(int,size.split('x'))
        return w,h
    w,h = scene.render.resolution_x,scene.render.resolution_y
    ratio = int(size)/max(w,h)
    return round(w*ratio),round(h*ratio)


@contextmanager
def _resolution(scene,size):
    dimensions = _dimensions(scene,size)
    if dimensions is None:
        yield _pixels(None)
        return
    r = scene.render
    w,h = dimensions
    with _settings(r,resolution_x=w,resolution_y=h,resolution_percentage=100):
        if (r.resolution_x,r.resolution_y)!=(w,h):
            raise ValueError('Preview size outside Blender resolution range')
        yield w,h


def _crop(cam,options,w,h):
    region = options.get('region','')
    if 'region' in options and re.fullmatch(r'-?\d+,-?\d+,\d+,\d+',region):
        x,y,width,height = map(int,region.split(','))
    elif 'object' in options or region:
        obj = _b.context.scene.objects[options.get('object',region)]
        lo,hi = screenBounds(cam,obj,recursive=True)
        x,y,width,height = lo.x*w,(1-hi.y)*h,(hi.x-lo.x)*w,(hi.y-lo.y)*h
    else:
        return 0,0,w,h
    pad = options.get('padding','0')
    fraction = pad.endswith('%')
    n = float(pad.rstrip('%'))
    dx,dy = (width*n/100,height*n/100) if fraction else (n,n)
    left,top = max(0,_math.floor(x-dx)),max(0,_math.floor(y-dy))
    right,bottom = min(w,_math.ceil(x+width+dx)),min(h,_math.ceil(y+height+dy))
    if width<=0 or height<=0 or left>=right or top>=bottom:
        raise ValueError('Region has no area in frame')
    return left,top,right-left,bottom-top


def _read_pixels(path):
    import numpy as np
    img = _b.data.images.load(str(path),check_existing=False)
    try:
        img.colorspace_settings.name = 'Non-Color'
        w,h = img.size
        if not w or not h:
            raise ValueError('Image did not decode: '+str(path))
        rgba = np.empty(w*h*4,dtype=np.float32)
        img.pixels.foreach_get(rgba)
        return rgba.reshape(h,w,4)[::-1]
    finally:
        _b.data.images.remove(img)


def _write_pixels(path,pixels):
    import numpy as np
    h,w,_ = pixels.shape
    image = _b.data.images.new('Review',width=w,height=h,alpha=True)
    try:
        image.colorspace_settings.name = 'Non-Color'
        image.pixels.foreach_set(np.ascontiguousarray(pixels[::-1]).ravel())
        image.file_format = 'PNG'
        image.filepath_raw = str(path)
        image.save()
    finally:
        _b.data.images.remove(image)


def _render_tile(scene,cam,size,crop,path,options):
    native = options.get('scene-settings',False)
    samples = int(options['samples']) if 'samples' in options else (None if native else 1)
    _render_still(scene,cam,size,crop,path,samples,native)
    width,height = crop[2:]
    tile = _read_pixels(path)
    if tile.shape[:2]!=(height,width):
        raise ValueError(f'Unexpected render size {tile.shape[1]}x{tile.shape[0]}, expected {width}x{height}')
    return tile


@contextmanager
def _previous(checkpoint,current):
    if not checkpoint:
        yield None,None
        return
    path,name = checkpoint
    # Append a temporary scene instead of opening another project over the
    # live one. Reclaim only IDs introduced by this comparison.
    existing = {x.session_uid for x in _b.data.user_map()}
    added = []
    try:
        with _b.data.libraries.load(str(path),link=False) as (_,dst):
            dst.scenes = [name]
        # Capture only appended IDs. Render handlers may create unrelated
        # data later and those IDs must survive comparison.
        added.extend(x for x in _b.data.user_map() if x.session_uid not in existing)
        before = dst.scenes[0]
        if not before:
            raise ValueError('Checkpoint scene unavailable')
        before.frame_set(current.frame_current,subframe=current.frame_subframe)
        before.render.pixel_aspect_x = current.render.pixel_aspect_x
        before.render.pixel_aspect_y = current.render.pixel_aspect_y
        yield before,added
    finally:
        if added:
            _b.data.batch_remove(ids=added)


def _reference(path,size,crop):
    import numpy as np
    img = _read_pixels(path)
    w,h = size
    x,y,width,height = crop
    ih,iw = img.shape[:2]
    if (iw,ih)==(width,height):
        return img
    if abs(iw*h-ih*w)>max(iw,ih,w,h):
        raise ValueError(f'Reference {iw}x{ih} must match full frame aspect ratio or exact crop size')
    rows = ((np.arange(y,y+height)+.5)*ih/h).astype(int)
    cols = ((np.arange(x,x+width)+.5)*iw/w).astype(int)
    return img[rows[:,None],cols]


def _sheet(images,columns):
    import numpy as np
    columns = min(columns,len(images))
    h,w = (max(img.shape[i] for img in images) for i in (0,1))
    sheet = np.zeros((((len(images)+columns-1)//columns)*h,columns*w,4),dtype=np.float32)
    sheet[:,:,3] = 1
    for i,image in enumerate(images):
        r,c = divmod(i,columns)
        ih,iw = image.shape[:2]
        x,y = c*w+(w-iw)//2,r*h+(h-ih)//2
        sheet[y:y+ih,x:x+iw] = image
    return sheet


def _comparison(before,after,options,report):
    import numpy as np
    mode = options.get('mode','sheet')
    opacity = float(options.get('opacity',.5))
    diff = np.abs(after-before)
    report.update(mae=float(diff[:,:,:3].mean()),maxError=float(diff.max()),
                  changedPixels=int(np.any(diff>0.5/255,axis=2).sum()))
    diff[:,:,:3] = np.maximum(diff[:,:,:3],diff[:,:,3:])
    diff[:,:,3] = 1
    overlay = before*(1-opacity)+after*opacity
    if mode=='side':
        return _sheet([before,after],2)
    if mode=='diff':
        return diff
    if mode=='overlay':
        return overlay
    return _sheet([before,after,overlay,diff],2)


def _frame_list(text):
    from decimal import Decimal
    frames = []
    for item in text.split(','):
        parts = item.split(':')
        if len(parts)>3 or not all(re.fullmatch(r'-?(?:\d+(?:\.\d+)?|\.\d+)',p) for p in parts):
            raise ValueError('Expected frame numbers or start:end[:step]')
        start = Decimal(parts[0])
        end = Decimal(parts[1]) if len(parts)>1 else start
        step = Decimal(parts[2]) if len(parts)>2 else Decimal(1)
        if step<=0 or end<start:
            raise ValueError('Expected ascending range and positive step')
        intervals = (end-start)/step
        if intervals>1_000_000:
            raise ValueError('Too many frame samples in one range')
        for i in range(int(intervals)+1):
            f = start+i*step
            whole = int(f)
            frames.append(whole if f==whole else float(f))
    return _times(frames)


def _review_views(options):
    # Repeated scenes are useful for checking several cameras in one scene
    # alongside the active camera of another.
    scenes = ([_b.data.scenes[name] for name in options['scenes'].split(',')]
              if 'scenes' in options else _scene_list(options.get('scene')))
    names = options['views'].split(',') if 'views' in options else [options.get('view')]
    sizes = options['sizes'].split(',') if 'sizes' in options else [options.get('size','256')]
    columns = scenes,names,sizes
    count = max(map(len,columns))
    if any(len(items) not in (1,count) for items in columns):
        raise ValueError('Pair one camera and size per scene, or supply one value to reuse')
    result = []
    for i in range(count):
        scene,cam,size = (items[0] if len(items)==1 else items[i] for items in columns)
        if cam is not None and (cam not in scene.objects or scene.objects[cam].type!='CAMERA'):
            raise ValueError(f'Expected camera {cam} in {scene.name}')
        result.append((scene,cam,size))
    return result


def _reference_path(pattern,report,index):
    frame = report['frame']
    fields = dict(scene=report['scene'],camera=report['camera'],
                  frame=int(frame) if frame==int(frame) else frame,index=index)
    def substitute(match):
        value = fields[match[1]]
        if match[2]:
            if type(value)!=int:
                raise ValueError('Zero padding requires an integer frame or index')
            return str(value).zfill(int(match[2]))
        return str(value)
    return re.sub(r'\{(scene|camera|frame|index)(?::0([1-9][0-9]?)d)?\}',substitute,pattern)


def _review_tile(scene,name,requested,time,options,tmp,before,added,index):
    if time is not None:
        _set_time(scene,time)
        if before:
            _set_time(before,time)
    cam = scene.objects[name] if name is not None else scene.camera
    if not cam or cam.type!='CAMERA':
        raise ValueError('Expected a camera for every view')
    with _resolution(scene,requested) as size:
        graph = _b.context.evaluated_depsgraph_get()
        crop = _crop(cam.evaluated_get(graph),options,*size)
        frame = time if time is not None else _current_frame(scene)
        report = dict(scene=scene.name,camera=cam.name,frame=frame,frameSize=size,crop=crop)
        if 'reference' in options:
            ref = _reference_path(options['reference'],report,index)
            report['reference'] = ref
            reference = _reference(ref,size,crop)
        tile = _render_tile(scene,cam,size,crop,tmp,options)
        if before:
            # Match the evaluated current pose and optics in the baseline.
            source = cam.evaluated_get(_b.context.evaluated_depsgraph_get())
            camera = _b.data.objects.new('Review camera',source.data.copy())
            added.extend([camera,camera.data])
            camera.data.animation_data_clear()
            camera.matrix_world = source.matrix_world.copy()
            before.collection.objects.link(camera)
            reference = _render_tile(before,camera,size,crop,tmp,options)
        if before or 'reference' in options:
            tile = _comparison(reference,tile,options,report)
        return tile,report


def _review(options,checkpoint):
    import shutil
    output = Path(options['output'])
    if _os.path.lexists(output):
        raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    specs = _review_views(options)
    selection = options.get('frames',options.get('frame'))
    times = _frame_list(selection) if selection else [None]
    tiles,views = [],[]
    # Keep existing view order. Render one scene at a time so differently
    # framed cameras each use their own projection and compositor.
    with TemporaryDirectory(dir=output.parent) as folder:
        tmp = Path(folder)/'tile.png'
        for scene,name,requested in specs:
            baseline = checkpoint
            if checkpoint and ('scene' in options or 'scenes' in options):
                baseline = (checkpoint[0],scene.name)
            with _active_scene(scene), _previous(baseline,scene) as (before,added):
                for time in times:
                    tile,report = _review_tile(scene,name,requested,time,options,tmp,before,added,len(views)+1)
                    views.append(report)
                    tiles.append(tile)
        columns = int(options.get('columns',len(times) if selection and len(times)>1 and len(specs)>1
                                  else _math.ceil(_math.sqrt(len(tiles)))))
        out = tiles[0] if len(tiles)==1 else _sheet(tiles,columns)
        if len(tiles)>1 or checkpoint or 'reference' in options:
            tmp = Path(folder)/'review.png'
            _write_pixels(tmp,out)
        with tmp.open('rb') as src,output.open('xb') as dest:
            shutil.copyfileobj(src,dest)
        size = views[0]['frameSize']
        common = size if all(v['frameSize']==size for v in views) else None
        return dict(output=str(output),size=[out.shape[1],out.shape[0]],frameSize=common,views=views)


def _render_job(options):
    import sys
    scene = _scene_list(options.get('scene'))[0]
    def progress(number,time,path):
        print(f'{scene.name} frame {number} at {time:g} -> {path}',file=sys.__stderr__,flush=True)
    return renderBatch(options['output'],_frame_list(options['frames']),options.get('revision','saved'),
                       scene=scene,camera=options.get('view'),size=_dimensions(scene,options.get('size')),
                       samples=int(options['samples']) if 'samples' in options else None,
                       depth=int(options.get('depth',16)),fps=int(options['fps']) if 'fps' in options else None,
                       resume=options.get('resume',False),repair=options.get('repair',False),
                       progress=None if options.get('json') else progress)
