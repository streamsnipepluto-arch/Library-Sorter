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
    if not request.get("voices"): print(proc.stdout[-800:])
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
        assert result['timing']['words'] and 'quiet' in result['timing']
        words = ' '.join(c[2] for c in result['cues']).casefold()
        print('Decoded speech',words)
        assert any(word in words for word in ('studio','camera','recording'))
        assert all(0<=a<b<=duration for a,b,_ in result['cues'])

        # Use two synthetic voices and two distinct readings on a single cut.
        import speaker_groups as speakers
        assert invoke(dict(voices=True,download=True,folder=folder)).get('ready')
        clips = []
        at = 0
        for i,text in enumerate(('Welcome to the studio, please check the camera and the microphone.',
                                 'We are ready to begin the interview and record the next scene.')):
            for variant in ('m3','f4'):
                wav = Path(tmp)/f'{variant}{i}.wav'
                subprocess.run(['espeak-ng','-v','en-us+'+variant,'-s','140','-w',str(wav),text],check=True)
                with wave.open(str(wav)) as src:
                    end = at+int(1000*src.getnframes()/src.getframerate())
                clips.append(dict(start=at,end=end,item=cut_mix.source(wav),trim=0))
                at = end
        response = invoke(dict(voices=True,folder=folder,rows=clips,mix=None,
                          times=[[r['start'],r['end']] for r in clips]))
        groups = response['groups']
        print('Speaker groups',groups)
        assert not response['missing'] and None not in groups
        assert groups[0]!=groups[1] and groups[:2]==groups[2:]
