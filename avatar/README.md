# Lion cub avatar

The black glass lion cub: the profile picture and everything needed to make it again.

- `lion-avatar.png`: the avatar, 1024 px; `lion-avatar-2048.png`: the same at full size
- `lion-cub.glb`: the 3D model, opens in Blender and other 3D editors
- `lion-cub-turntable.mp4`: one full turn, 8 seconds, loops
- `source/`: the lion as code. `still.html` draws the avatar, `video.html` the turn, `mesh.html` builds the model

`still.html` runs when opened in Chrome and writes the picture as a data URL. The other two run through `run.py` (Python with numpy and av):

    python run.py /full/path/mesh.html lion-cub.glb /path/to/chrome
    python run.py /full/path/video.html lion-cub-turntable.mp4 /path/to/chrome
