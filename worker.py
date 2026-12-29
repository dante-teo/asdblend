"""Main-thread Blender command loop and one-shot report entry point."""
import contextlib
import io
import hashlib
import importlib
from importlib.machinery import NamespaceLoader, PathFinder, SourceFileLoader
import json
import os
import shutil
import subprocess
from tempfile import TemporaryDirectory
from pathlib import Path
import sys
import time
import traceback
from uuid import uuid4

import bpy

ROOT = Path(__file__).resolve().parent
runtime = {}
for script in ('runtime.py','inspection.py','review.py','delivery.py'):
    path = ROOT / script
    exec(compile(path.read_text(),str(path),'exec'),runtime)
    if script=='runtime.py':
        helpers = runtime.copy()
        helper_module = sys.modules.pop('asdblend')


def write(path, data):
    text = json.dumps(data,allow_nan=False)
    tmp = path.with_suffix('.writing')
    tmp.write_text(text)
    tmp.replace(path)


def camera_parameters(o):
    if o.type=='CAMERA':
        d = o.data
        return (d.type,d.lens,d.sensor_width,d.sensor_height,d.sensor_fit,d.ortho_scale,
                d.shift_x,d.shift_y,d.clip_start,d.clip_end,d.dof.use_dof,d.dof.focus_distance,
                d.dof.aperture_fstop,d.dof.focus_object.name if d.dof.focus_object else None)


def snapshot(across_load=False):
    """Small per-object signature. Depsgraph notifications cover ID content."""
    def identity(o):
        # Loading a .blend assigns fresh session IDs even to unchanged objects.
        if across_load:
            return o.type, o.data.name if o.data else None
        return o.session_uid, o.data.session_uid if o.data else None
    return {o.name: (identity(o),
                     tuple(tuple(row) for row in o.matrix_world), o.hide_render, o.hide_viewport,
                     runtime['_custom'](o),camera_parameters(o),
                     tuple(s.name for s in o.material_slots))
            for o in bpy.context.scene.objects}


@contextlib.contextmanager
def changes(state, reset=None):
    bpy.context.view_layer.update()
    before = snapshot(reset is not None)
    recreated = set()
    if reset is not None:
        restore_copy(state,reset)
        # A name absent from the baseline but present on both sides of the
        # edit represents a replacement, even when its transform is identical.
        recreated = before.keys() - set(bpy.context.scene.objects.keys())
    # Blender clears transient handlers on load. Subscribe after the reset.
    touched = set()
    def record(scene, graph):
        for update in graph.updates:
            if update.id.id_type!='OBJECT' or update.is_updated_transform or update.is_updated_geometry:
                touched.add(update.id.original.session_uid)
    handlers = bpy.app.handlers.depsgraph_update_post
    handlers.append(record)
    try:
        yield
    finally:
        try:
            bpy.context.view_layer.update()
        finally:
            if record in handlers:
                handlers.remove(record)
        after = snapshot(reset is not None)
        modified = set()
        for o in bpy.context.scene.objects:
            if o.name not in before:
                continue
            # Cycles invalidates the camera during a render even if its pose
            # and optics are unchanged. Compare the sampled values instead.
            refs = [] if o.type=='CAMERA' else [o,o.data,getattr(o.data,'shape_keys',None)]
            for slot in o.material_slots:
                if slot.material:
                    refs.extend((slot.material,slot.material.node_tree))
            if (o.name in recreated or before[o.name] != after[o.name]
                    or any(r and r.session_uid in touched for r in refs)):
                modified.add(o.name)
        state['changed'] = dict(added=sorted(after.keys()-before.keys()),
                                removed=sorted(before.keys()-after.keys()),modified=sorted(modified))


def export_copy(filename):
    """Stage alongside the destination to preserve relative assets.

    Blender writes with overwrite semantics. Publish the completed copy with
    an exclusive link, even if another session chose the same output path.
    """
    dest = Path(filename)
    if dest.suffix!='.blend' or os.path.lexists(dest):
        raise ValueError('Expected unused .blend path: '+str(dest))
    dest = dest.parent.resolve()/dest.name
    stage = dest.with_name('.asdblend-'+uuid4().hex+'.blend')
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            runtime['save'](str(stage))
        try:
            os.link(stage,dest)
        except FileExistsError:
            raise
        except OSError:
            # Filesystems without hard links still get no-clobber semantics.
            with stage.open('rb') as src,dest.open('xb') as output:
                shutil.copyfileobj(src,output)
    finally:
        stage.unlink(missing_ok=True)


def restore(state, path, temporary=False):
    runtime['load'](str(path))
    previous = state.pop('recovery',None)
    if previous:
        previous.unlink(missing_ok=True)
    if temporary:
        # Keep bpy.data.filepath valid until the next restore or stop.
        state['recovery'] = path
    state['changed'] = {}


@contextlib.contextmanager
def edit_scope(job, state):
    # The snapshot is lazy for component builds and eager for --atomic.
    path = Path(job['file'])
    generated = '<'+path.name+' generated>'
    recovery_path = state['dir'] / (uuid4().hex + '.blend')
    saved = False
    def backup():
        nonlocal saved
        if not saved:
            with contextlib.redirect_stdout(io.StringIO()):
                runtime['save'](str(recovery_path))
            saved = True
    cwd, search = os.getcwd(),sys.path[:]
    sys.path.insert(0,str(path.parent))
    if 'import-root' in job['options']:
        sys.path.insert(1,job['options']['import-root'])
    try:
        if job['usesRuntime']:
            if sys.modules.setdefault('asdblend',helper_module) is not helper_module:
                raise ImportError('Another module already owns the name asdblend')
        if job['options'].get('atomic'):
            backup()
        yield generated,backup
    except BaseException as exc:
        locations = []
        for frame in traceback.extract_tb(exc.__traceback__):
            if frame.filename == generated and frame.lineno and frame.lineno <= len(job['map']):
                source = job['map'][frame.lineno-1]
                if source:
                    locations.append(f'{path}:{source}')
        if saved:
            restore(state,recovery_path,temporary=True)
            locations.append('Restored pre-edit snapshot')
        else:
            locations.append('Scene may contain partial changes. Use session rollback if needed.')
        raise RuntimeError(''.join(traceback.format_exception(exc))+'\n'.join(locations)) from None
    finally:
        os.chdir(cwd)
        sys.path[:] = search
        if sys.modules.get('asdblend') is helper_module:
            del sys.modules['asdblend']
        if recovery_path != state.get('recovery'):
            recovery_path.unlink(missing_ok=True)


def checkpoint(state, name):
    try:
        return state['checkpoints'][name]
    except KeyError:
        raise ValueError('Unknown checkpoint: '+str(name)) from None


@contextlib.contextmanager
def project_imports(job):
    """Run trusted local modules from source for watch and exec --reload."""
    if ('watch' not in job and not job['options'].get('reload')) or job['options'].get('no-imports'):
        yield
        return
    entry = Path(job['file']).parent
    root = Path(job['options'].get('import-root',entry)).resolve()
    if (not entry.resolve().is_relative_to(root) or
            any(Path(p).resolve().is_relative_to(root) for p in (sys.prefix,bpy.app.binary_path))):
        raise ValueError('Choose a project directory separate from Blender and Python')
    inputs = {}
    def local(path):
        # /tmp and /var may be symlinks. Resolve real targets as well so a
        # link into a different tree does not widen the reload boundary.
        return (path.is_relative_to(root) or path.is_relative_to(entry)) and path.resolve().is_relative_to(root)

    class Source(SourceFileLoader):
        def get_code(self,fullname):
            # Same length and mtime can still mean new contents. Neither
            # consult nor publish pyc files for these trusted sources.
            inputs[self.path] = None
            source = self.get_data(self.path)
            inputs[self.path] = hashlib.sha256(source).hexdigest()
            return self.source_to_code(source,self.path)

    class Finder:
        def find_spec(self,fullname,path=None,target=None):
            spec = PathFinder.find_spec(fullname,path,target)
            if spec and isinstance(spec.loader,SourceFileLoader):
                file = Path(spec.origin).absolute()
                if job['command']=='bundle' and file.is_relative_to(root) and not local(file):
                    raise ImportError('Module outside bundle root: '+str(file))
                if local(file):
                    spec.loader = Source(fullname,str(file))
            elif spec and spec.loader is None and spec.submodule_search_locations:
                # Creating __init__.py can turn a namespace into a regular
                # package and fix a failed "from package import value".
                for folder in spec.submodule_search_locations:
                    candidate = Path(folder,'__init__.py').absolute()
                    if local(candidate) and not candidate.exists():
                        inputs[str(candidate)] = None
            elif spec is None:
                # A broken or deleted sibling may be fixed without editing
                # the importer. Watch both module and package spellings.
                leaf = fullname.rsplit('.',1)[-1]
                if leaf.isidentifier():
                    for folder in sys.path if path is None else path:
                        if isinstance(folder,str) and local(Path(folder).absolute()):
                            for item in (leaf+'.py',leaf+'/__init__.py'):
                                candidate = Path(folder,item).absolute()
                                if local(candidate) and not candidate.exists():
                                    inputs[str(candidate)] = None
            return spec

    def evict():
        # Only source modules in the project tree. Never reload Blender,
        # extension modules, or modules from unrelated search roots.
        # Resolve nested namespace paths while all parents are still loaded.
        remove = []
        for name,module in list(sys.modules.items()):
            spec = getattr(module,'__spec__',None)
            if spec and ((isinstance(spec.loader,SourceFileLoader) and spec.origin and
                    local(Path(spec.origin).absolute())) or
                    (isinstance(spec.loader,NamespaceLoader) and
                     any(local(Path(p).absolute()) for p in spec.submodule_search_locations))):
                remove.append(name)
        for name in remove:
            sys.modules.pop(name,None)

    finder = Finder()
    evict()
    importlib.invalidate_caches()
    # A previous ordinary exec may have cached a different project's look.py
    # or package. Python checks sys.modules before consulting any finder.
    # Suspend the whole conflicting package, including already loaded children.
    shadowed = set()
    protected = sys.stdlib_module_names | {'bpy','bpy_extras','asdblend'}
    for folder in {entry,root}:
        for item in folder.iterdir():
            name = item.stem if item.suffix=='.py' else item.name
            if name not in sys.modules or name in protected or not name.isidentifier():
                continue
            spec = getattr(sys.modules[name],'__spec__',None)
            if not spec or not isinstance(spec.loader,(SourceFileLoader,NamespaceLoader)):
                continue
            if not local(item):
                continue
            if item.is_dir() or (item.suffix=='.py' and item.is_file()):
                shadowed.add(name)
    saved = {k:v for k,v in sys.modules.copy().items() if k.partition('.')[0] in shadowed}
    sys.meta_path.insert(sys.meta_path.index(PathFinder),finder)
    try:
        for name in saved:
            del sys.modules[name]
        yield inputs
    finally:
        sys.meta_path.remove(finder)
        try:
            evict()
        finally:
            sys.modules.update(saved)


def report(command,options,state):
    # Frame evaluation re-applies keys. Isolate a whole request, including
    # previews attached to an edit, to preserve live unkeyed overrides.
    if 'dir' in state and options.keys() & {'frame','frames','scene','scenes','scene-settings'}:
        return frame_report(dict(command=command,options=options),state)
    if command in ('preview','compare'):
        before = checkpoint(state,options['before']) if 'before' in options else None
        return runtime['_review'](options,before)
    if 'scene' in options:
        bpy.context.window.scene = bpy.data.scenes[options['scene']]
    if 'frame' in options:
        runtime['_set_time'](bpy.context.scene,runtime['_frame_list'](options['frame'])[0])
    if command=='profile':
        data = runtime['_scene_profile'](options)
        if options.get('json'):
            return data
        print(runtime['_profile_text'](data))
        return {}
    return runtime['_report'](options,state.get('changed',{}))


def execute(job,state):
    watch = state.get('watch')
    with edit_scope(job,state) as (generated,backup), project_imports(job) as inputs:
        # First attachment must discover imports even in saved components.
        # Keep refresh pending through rollback, and track failed imports so
        # a sibling-only fix can trigger the next attempt.
        tracking = watch is not None and inputs is not None
        if tracking:
            known = watch.setdefault('imports',{})
            known.update(job['changedImports'])
            watch['refresh'] = watch.get('refresh',True) or bool(job['changedImports'])
        refresh = watch['refresh'] if tracking else inputs is not None
        try:
            result = apply_edit(job,state,generated,backup,refresh)
            if tracking:
                watch['refresh'] = False
                if not result.get('kept') and not result.get('skipped'):
                    known.clear()
                result['changedImports'] = list(job['changedImports'])
        finally:
            if tracking:
                known.update(inputs)
                job['imports'] = known
        if inputs is not None:
            result['imports'] = sorted(known if tracking else inputs)
        if watch:
            watch['components'] = job['components']
            result['revision'] = job['revision']
        return result


def edit_environment(job,refresh,backup=None):
    options = job['options']
    env = helpers.copy() if job['usesRuntime'] else {}
    env.update(__name__='__main__',__file__=job['file'])
    if job['components']:
        target = options.get('component')
        controls = dict(targets=[target] if target else [],explain=options.get('explain'),refresh=refresh)
        if backup:
            controls['backup'] = backup
        env['__asdb_options__'] = controls
    return env


def apply_edit(job,state,generated,backup,refresh):
    options = job['options']
    env = edit_environment(job,refresh,backup)
    watch = state.get('watch')
    reset = None
    if watch:
        # Plain scripts may freely create objects. Replaying them on the
        # last result would accumulate copies. Also reset on removal of
        # a component, since an ordinary exec preserves omitted blocks.
        old = watch.get('components')
        if old is not None and (not old or not set(old)<=set(job['components'])):
            reset = watch['base']
    with changes(state,reset):
        exec(compile(job['code'],generated,'exec'),env)
    # Don't dump thousands of names into every agent turn. The complete
    # list remains available from inspect --changed until the next edit.
    changed = state['changed']
    limit = 20
    result = dict(changed={k:names[:limit] for k,names in changed.items()})
    if any(len(names)>limit for names in changed.values()):
        result['changeCounts'] = {k:len(names) for k,names in changed.items()}
        result['truncated'] = True
    if job['components']:
        result.update(env['__asdb_result__'])
    if 'fields' in options:
        result['object'] = runtime['_details'](bpy.context.scene.objects[options['object']],
                                               options['fields'].split(','))
    if 'preview' in options:
        result['preview'] = report('preview',dict(options,output=options['preview']),state)
    if 'output' in options:
        export_copy(options['output'])
        result['saved'] = options['output']
    return result


def restore_copy(state,source):
    # Keep the original available for repeated resets and checkpoint comparisons.
    working = source.with_name(uuid4().hex+'.blend')
    try:
        shutil.copyfile(source,working)
        restore(state,working,temporary=True)
    finally:
        if working != state.get('recovery'):
            working.unlink(missing_ok=True)


def end_watch(state):
    watch = state.pop('watch',None)
    if watch:
        watch['base'].unlink(missing_ok=True)


def status(state):
    return dict(session=state['name'],pid=os.getpid(),input=state['input'],
                scene=bpy.context.scene.name,checkpoints=list(state['checkpoints']))


class WatchSuperseded(Exception):
    pass


def command(job, state):
    cmd, opt = job['command'], job['options']
    checkpoints = state['checkpoints']
    if cmd=='beginWatch':
        base = state['dir'] / (uuid4().hex+'.blend')
        with contextlib.redirect_stdout(io.StringIO()):
            runtime['save'](str(base))
        end_watch(state)
        state['watch'] = dict(base=base,token=job['watch'])
        return dict(status(state),watching=job['file'])
    if 'watch' in job:
        if state.get('watch',{}).get('token')!=job['watch']:
            raise WatchSuperseded('Watch superseded by another edit or watcher')
        if cmd=='endWatch':
            end_watch(state)
            return dict(watchEnded=True)
    elif cmd in ('rollback','exec'):
        # An older watcher must never restore its baseline over a manual edit.
        end_watch(state)
    if cmd == 'status':
        return status(state)
    if cmd == 'stop':
        return dict(stopped=state['name'])
    if cmd == 'checkpoint':
        index = len(checkpoints)+1
        while f'checkpoint-{index}' in checkpoints:
            index += 1
        name = job.get('arg') or f'checkpoint-{index}'
        if name in checkpoints:
            raise ValueError('Checkpoint already exists: '+name)
        dest = state['dir'] / (name+'.blend')
        runtime['save'](str(dest))
        checkpoints[name] = (dest,bpy.context.scene.name)
        return dict(checkpoint=name)
    if cmd == 'save':
        export_copy(opt['output'])
        return dict(saved=opt['output'])
    if cmd == 'exec':
        return execute(job,state)
    if cmd == 'rollback':
        name = job.get('arg') or next(reversed(checkpoints),None)
        restore_copy(state,checkpoint(state,name)[0])
        return dict(restored=name)
    if cmd=='bundle':
        if opt.get('verify'):
            return runtime['_verify_bundle'](opt['output'])
        def build(stage,capture):
            state['dir'] = stage
            with edit_scope(job,state) as (generated,backup), project_imports(job) as inputs:
                # Even an unchanged saved component can import revised files.
                # This one-shot process never commits changes to its input.
                env = edit_environment(job,refresh=True)
                helper_module._record_input = capture
                try:
                    exec(compile(job['code'],generated,'exec'),env)
                finally:
                    del helper_module._record_input
            return inputs
        return runtime['_build_bundle'](job,build)
    if cmd=='handoff':
        return runtime['_handoff'](opt)
    if cmd=='render':
        return runtime['_render_job'](opt)
    if cmd in ('inspect','doctor','preview','compare','profile'):
        return report(cmd,opt,state)
    raise ValueError('Unknown command '+cmd)


def frame_report(job,state):
    # Returning to the original frame re-applies animation and loses unkeyed
    # overrides. Only evaluate explicit frame requests in a disposable copy.
    with TemporaryDirectory(dir=state['dir']) as folder:
        root = Path(folder)
        snapshot = root/'scene.blend'
        request,output = root/'request.json',root/'result.json'
        with contextlib.redirect_stdout(io.StringIO()):
            runtime['save'](str(snapshot))
        checkpoints = {k:(str(path),scene) for k,(path,scene) in state['checkpoints'].items()}
        write(request,dict(job,checkpoints=checkpoints,changed=state.get('changed',{})))
        result = subprocess.run([bpy.app.binary_path,'-b','--factory-startup','--disable-autoexec',
                                 '-t','1',str(snapshot),'--python-exit-code','1','-P',str(ROOT/'worker.py'),
                                 '--','report',str(request),str(output)],
                                stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
        if result.returncode or not output.exists():
            raise RuntimeError(result.stderr.decode(errors='replace') or 'Frame report failed')
        message = json.loads(output.read_text())
        if 'error' in message:
            raise RuntimeError(message['error'])
        return message['data']


class Output(io.StringIO):
    """Keep a noisy script from accumulating arbitrarily large IPC replies."""
    limit = 32*1024

    def write(self,text):
        space = self.limit-self.tell()
        if space>0:
            super().write(text[:space])
        if 0<=space<len(text):
            super().write(f'\n[session output truncated at {self.limit} characters]\n')
        return len(text)


def reply(job,state):
    out,err = Output(),Output()
    with contextlib.redirect_stdout(out),contextlib.redirect_stderr(err):
        try:
            message = dict(data=command(job,state))
            json.dumps(message,allow_nan=False)
        except WatchSuperseded as exc:
            message = dict(error=str(exc),superseded=True)
        except BaseException as exc:
            message = dict(error=str(exc) or type(exc).__name__)
    if 'imports' in job:
        message['imports'] = job['imports']
    return dict(message,stdout=out.getvalue(),stderr=err.getvalue())


def serve(directory,name):
    state = dict(dir=directory,name=name,checkpoints={},input=bpy.data.filepath or None)
    write(directory/'ready.json',status(state))
    while directory.is_dir():
        jobs = sorted(directory.glob('*.job'),key=lambda p:p.stat().st_mtime_ns)
        if not jobs:
            time.sleep(.015)
            continue
        for path in jobs:
            job = json.loads(path.read_text())
            path.unlink()
            message = reply(job,state)
            stopping = job['command']=='stop' or job['options'].get('stop',False)
            message['stopped'] = stopping and 'error' not in message
            write(path.with_suffix('.reply'),message)
            if message['stopped']:
                return


mode, first, second = sys.argv[-3:]
if mode=='serve':
    serve(Path(first),second)
elif mode=='report':
    job = json.loads(Path(first).read_text())
    state = dict(checkpoints=job.get('checkpoints',{}),changed=job.get('changed',{}))
    write(Path(second),reply(job,state))
