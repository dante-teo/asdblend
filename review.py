"""Transient camera renders and display-space comparisons. Runs inside Blender."""
from contextlib import contextmanager, ExitStack
from pathlib import Path
from tempfile import TemporaryDirectory
import re


@contextmanager
def _settings(owner, **values):
    previous = {k:getattr(owner,k) for k in values}
    try:
        for k,v in values.items():
            setattr(owner,k,v)
        yield
    finally:
        for k,v in previous.items():
            setattr(owner,k,v)


@contextmanager
def _resolution(scene,size):
    r = scene.render
    w,h = r.resolution_x,r.resolution_y
    if size is None:
        yield _pixels(None)
        return
    if 'x' not in size:
        ratio = int(size)/max(w,h)
        w,h = round(w*ratio),round(h*ratio)
    else:
        w,h = map(int,size.split('x'))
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


@contextmanager
def _camera_view(scene,cam):
    # Blender reselects bound cameras at render time, overriding scene.camera.
    with ExitStack() as stack:
        for marker in scene.timeline_markers:
            if marker.camera:
                stack.enter_context(_settings(marker,camera=None))
        stack.enter_context(_settings(scene,camera=cam))
        yield


def _render_tile(scene,cam,size,crop,path):
    w,h = size
    x,y,width,height = crop
    # Blender truncates normalized borders to integral pixels. Stay inside
    # the intended pixel even for non-power-of-two dimensions.
    def border(value,axis):
        return min(1.,(value+.125)/axis) if value else 0.
    render = scene.render
    with _camera_view(scene,cam), _settings(render,engine='CYCLES',
            resolution_percentage=100,resolution_x=w,resolution_y=h,
            filepath=str(path),use_file_extension=True,use_border=(crop!=(0,0,w,h)),
            use_crop_to_border=True,border_min_x=border(x,w),border_max_x=border(x+width,w),
            border_min_y=border(h-y-height,h),border_max_y=border(h-y,h),
            use_sequencer=False,use_compositing=False,use_multiview=False,use_stamp=False), \
            _settings(render.image_settings,file_format='PNG',color_mode='RGBA',color_depth='8'):
        if 'FINISHED' not in _b.ops.render.render(write_still=True,scene=scene.name):
            raise RuntimeError('Render cancelled')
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


def _review(options,checkpoint):
    import shutil
    scene = _b.context.scene
    output = Path(options['output'])
    if _os.path.lexists(output):
        raise FileExistsError(output)
    output.parent.mkdir(parents=True,exist_ok=True)
    names = options.get('views',options.get('view'))
    cameras = [scene.objects[n] for n in names.split(',')] if names else [scene.camera]
    if any(not cam or cam.type!='CAMERA' for cam in cameras):
        raise ValueError('Expected a camera for every view')
    samples = int(options.get('samples',1))
    tiles,views = [],[]
    with TemporaryDirectory(dir=output.parent) as folder, \
            _resolution(scene,options.get('size','256')) as size, _previous(checkpoint,scene) as (before,added):
        tmp = Path(folder)/'tile.png'
        for cam in cameras:
            crop = _crop(cam.evaluated_get(_b.context.evaluated_depsgraph_get()),options,*size)
            report = dict(camera=cam.name,crop=crop)
            with _settings(scene.cycles,samples=samples,use_denoising=False,device='CPU'):
                tile = _render_tile(scene,cam,size,crop,tmp)
            if before:
                # Copy the evaluated current pose and optics into the baseline.
                source = cam.evaluated_get(_b.context.evaluated_depsgraph_get())
                camera = _b.data.objects.new('Review camera',source.data.copy())
                added.extend([camera,camera.data])
                camera.data.animation_data_clear()
                camera.matrix_world = source.matrix_world.copy()
                before.collection.objects.link(camera)
                with _settings(before.cycles,samples=samples,use_denoising=False,device='CPU'):
                    baseline = _render_tile(before,camera,size,crop,tmp)
                tile = _comparison(baseline,tile,options,report)
            elif 'reference' in options:
                tile = _comparison(_reference(options['reference'],size,crop),tile,options,report)
            views.append(report)
            tiles.append(tile)
        out = tiles[0] if len(tiles)==1 else _sheet(tiles,int(options.get('columns',_math.ceil(_math.sqrt(len(tiles))))))
        if len(tiles)>1 or checkpoint or 'reference' in options:
            tmp = Path(folder)/'review.png'
            _write_pixels(tmp,out)
        with tmp.open('rb') as src,output.open('xb') as dest:
            shutil.copyfileobj(src,dest)
        return dict(output=str(output),size=[out.shape[1],out.shape[0]],frameSize=size,views=views)
