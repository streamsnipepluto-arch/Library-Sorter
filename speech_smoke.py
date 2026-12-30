"""Optional live model smoke check. Uses synthetic speech only."""
import tempfile
from pathlib import Path
import subprocess
import sys
import json
import cut_mix
import wave


def invoke(request):
    proc = subprocess.run([sys.executable,'-I','-B','cut_speech.py'],
                          input=json.dumps(request),text=True,capture_output=True,timeout=360,check=True)
    print(proc.stdout[-800:])
    return json.loads(proc.stdout.splitlines()[-1])


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)/'speech.wav'
        subprocess.run(['espeak-ng','-v','en-us','-s','140','-w',str(path),
                        'Welcome to the studio. This is a test recording. Please check the camera.'],check=True)
        with wave.open(str(path)) as src:
            duration = round(1000*src.getnframes()/src.getframerate())
        folder = str(Path(tmp)/'model')
        assert invoke(dict(download=True,folder=folder)).get('ready')
        rows = [dict(start=0,end=duration,item=cut_mix.source(path),trim=0)]
        result = invoke(dict(folder=folder,language='en',rows=rows,mix=None))
        assert result.get("missing")==0, result
        words = ' '.join(c[2] for c in result['cues']).casefold()
        print('Decoded speech',words)
        assert any(word in words for word in ('studio','camera','recording'))
        assert all(0<=a<b<=duration for a,b,_ in result['cues'])
