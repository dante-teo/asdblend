# Camera and timing (0.6.0+)

Use a free Euler perspective camera and single-user camera data. Keep the Empty returned by cameraPath and reuse it with aim:goal on revisions. Keep keys outside the replacement interval more than 0.01 frame from either endpoint. Pose rows are frame, world position, world aim (or object) and focal length in mm.

```text
cam=camera((0,-4,2))
goal=cameraPath(cam,[(1,(0,-4,2),(0,0,0),45),(9,(1,-4,2),(0,0,.2),50)])
checkCamera(range(1,10),maxTurn:5deg)
```

Use bakeCamera(cam,goal,frames) after editing position or aim. Pass a different focus object or a (scene,frame) callback for a focus pull. focus:None leaves DOF untouched. Baking replaces rotation and optional focus keys within the interval. composeCamera fits horizontal width at a normalized bottom-left anchor while preserving lens and orientation. Verify vertical clearance separately.

```text
o=lookup("Cube")
f=beat("Close",16)
animate(o,"location.y",[(1,-.5),(f,0)],ease:"CUBIC:OUT")
animate(o,"rotation_euler.z",settle(f,f+24,0,.08),ease:"LINEAR")
retime([o],1,40,offset:3,markers:["Close"])
```

Use stagger for deterministic delays. Include camera and data together when retiming a shared Action. Capture ordinary markers explicitly. Retiming does not move audio. Use a checkpoint or --atomic.

For motion checks run `asdblend preview shot.blend --movie --frames 1:24 --profile motion --size 96 -o new.mp4`. Use look for fast shading or delivery for scene settings. Add --audio only for scenes with sequencer sound. Supply a fixed --region for close review. Movies require FFmpeg with libx264, one view, consecutive frames and a fresh path. Keep PNGs for exact comparisons.
