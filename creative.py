"""Extensions are hints. A project boundary takes precedence over classification."""

GROUPS = {
    '05_Media/01_Photography': 'jpg jpeg jpe png tif tiff bmp gif webp avif heic heif dng cr2 cr3 nef nrw arw raf rw2 orf pef srw raw',
    '05_Media/02_Videography': 'mp4 mov m4v avi mkv webm mpg mpeg mts m2ts mxf r3d braw insv',
    '05_Media/05_Audio': 'wav wave mp3 flac m4a aac ogg opus aif aiff wma caf',
    '06_Creative/03_Graphic Design': 'svg eps ora kra',
    '06_Creative/04_3D Modeling': 'glb ply step stp iges igs',
    '06_Creative/05_3D Printing': 'stl 3mf amf gcode bgcode',
}
MEDIA = {ext:folder for folder,items in GROUPS.items() for ext in items.split()}
PROJECT = set(('blend blend1 blend2 prproj aep drp dra fcpxml fcpbundle veg kdenlive '
               'psd psb ai indd afdesign afphoto xcf lrcat als flp logicx rpp sesx aup3 ptx '
               'obj mtl gltf fbx dae ma mb c4d max hip ztl zpr f3d scad sldasm sldprt '
               'xmp aae dop pp3 thm lrv srt vtt cue exr dpx udim').split())
RESOURCES = {'textures','proxies','footage','cache','renders','audio files','image sequences','blendcache','dcim'}

def boundary(entries):
    stems=set()
    for p in entries:
        if p.suffix.lower()[1:] in MEDIA:
            stem=p.stem.casefold()
            if stem in stems: return p.name
            stems.add(stem)
        ext = p.suffix.lower()[1:]
        if ext in PROJECT or ext.startswith('blend') or p.name.casefold() in RESOURCES:
            return p.name
    return None
