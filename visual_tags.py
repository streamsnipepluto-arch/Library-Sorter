"""Local thumbnail classification. Predictions never enter manual annotations."""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile
from urllib.request import urlopen

from duplicates import checkpoint
import media_catalog
import receipts

REV = '6b7c523703ae26e39be4b03774966f8571c7f523'
BASE = 'https://huggingface.co/Xenova/clip-vit-base-patch32/resolve/'+REV+'/'
FILES = {
    'tokenizer.json': (2224119,'f7f3b7af117d467b58374797691a6438d3e6b9e9cef800dfd5dced7f697a90cd'),
    'onnx/text_model_quantized.onnx': (64504507,'73baab855d406190da9faa498cfedf65f15cf309f4cc7385b7b032e6d08e5c3a'),
    'onnx/vision_model_quantized.onnx': (89117001,'583fd1110a514667812fee7d684952aaf82a99b959760c8d7dca7e0ab9839299')
}
PACKAGES = {'Pillow':'12.2.0','onnxruntime':'1.24.4' if sys.version_info>=(3,14) else '1.23.2',
            'tokenizers':'0.22.2'}
VERSION = 'clip-b32-q8-v1'
PROMPTS = {
    'helmet':'a science fiction armor helmet prop on display', 'cosplay':'people dressed in cosplay costumes',
    'workshop':'a fabrication workshop with workbenches and tools',
    'painting':'an artist painting with a brush or airbrush','3D printing':'a 3D printer printing a part',
    'convention':'a busy comic convention exhibition hall','stage':'a performance on stage',
    'crowd':'a large crowd of people','portrait':'a portrait photograph of a person posing for the camera',
    'camera':'a camera and filming equipment','vehicle':'a car or truck',
    'outdoors':'an outdoor landscape with sky','forest':'trees in a forest',
    'beach':'a beach by the ocean','city':'a city street and buildings',
    'flowers':'flowers in bloom','architecture':'a historic building','animal':'a pet or wild animal','food':'a plate of food','document':'a printed document',
    'screen':'a computer screen','': 'a blank surface or an abstract pattern'
}


def prepare(folder,progress,cancel,*,download=True):
    folder.mkdir(parents=True,exist_ok=True)
    for name,(size,digest) in FILES.items():
        checkpoint(cancel)
        dest = folder/Path(name).name
        if dest.is_file() and dest.stat().st_size==size and sha256(dest.read_bytes()).hexdigest()==digest:
            continue
        if not download: raise ValueError('Run Scan scenes to install or repair the local model.')
        progress('Downloading '+dest.name)
        with NamedTemporaryFile(dir=folder,delete=False) as tmp:
            path = Path(tmp.name)
        try:
            h = sha256()
            with urlopen(BASE+name,timeout=45) as response,path.open('wb') as output:
                while True:
                    checkpoint(cancel)
                    block = response.read(1024*512)
                    if not block: break
                    if output.tell()+len(block)>size: raise ValueError('Unexpected model size.')
                    output.write(block)
                    h.update(block)
                    progress(f'{dest.name} · {output.tell()*100//size}%')
            if path.stat().st_size!=size or h.hexdigest()!=digest:
                raise ValueError('Visual model verification failed. Retry the download.')
            path.replace(dest)
        finally:
            path.unlink(missing_ok=True)


class Encoder:
    def __init__(self,folder):
        self.folder = folder
        self.vision = self.language = None

    def session(self,name):
        import onnxruntime as ort
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        return ort.InferenceSession(str(self.folder/(name+'_model_quantized.onnx')),
                                    options,providers=['CPUExecutionProvider'])

    def encode(self,phrases):
        import numpy as np
        from tokenizers import Tokenizer
        tokenizer = Tokenizer.from_file(str(self.folder/'tokenizer.json'))
        tokenizer.enable_padding(pad_id=49407,pad_token='<|endoftext|>')
        ids = [x.ids for x in tokenizer.encode_batch(phrases)]
        if len(ids[0])>77: raise ValueError('Use a shorter description (up to 77 model tokens).')
        if self.language is None: self.language = self.session('text')
        text = self.language.run(['text_embeds'],{'input_ids':np.asarray(ids,dtype=np.int64)})[0]
        return text/np.linalg.norm(text,axis=1,keepdims=True)

    def image(self,jpeg):
        import numpy as np
        from PIL import Image,ImageOps
        try:
            with Image.open(BytesIO(jpeg)) as image:
                if max(image.size)>2048: return None
                rgb = ImageOps.fit(image.convert('RGB'),(224,224),method=Image.Resampling.BICUBIC)
        except (OSError,ValueError,Image.DecompressionBombError): return None
        pixels = np.asarray(rgb)/255.
        pixels = (pixels-[.48145466,.4578275,.40821073])/[.26862954,.26130258,.27577711]
        data = pixels.transpose(2,0,1)[None].astype(np.float32)
        if self.vision is None: self.vision = self.session('vision')
        vector = self.vision.run(['image_embeds'],{'pixel_values':data})[0][0]
        return vector/np.linalg.norm(vector)


class Classifier(Encoder):
    def __init__(self,folder):
        super().__init__(folder)
        self.text = self.encode(['a photo of '+p for p in PROMPTS.values()])
        self.language = None

    def classify(self,jpeg):
        vector = self.image(jpeg)
        if vector is None: return None,None
        return choose(dict(zip(PROMPTS,self.text@vector))),vector

    def __call__(self,jpeg):
        return self.classify(jpeg)[0]


def choose(scores):
    # Cosine similarity is a ranking signal, not a probability.
    best = max(scores.values())
    return [k for k in sorted(scores,key=scores.get,reverse=True)
            if k and scores[k]>=max(.245,best-.017,scores['']+.012)][:3]


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS visual_tags(
        uid TEXT,pathkey TEXT,signature TEXT,model TEXT,labels TEXT,hidden TEXT DEFAULT '',
        PRIMARY KEY(uid,pathkey,signature))""")


def review(directory,item,hidden):
    with closing(receipts.connect(directory)) as db,db:
        schema(db)
        if db.execute("""UPDATE visual_tags SET hidden=? WHERE uid=? AND pathkey=? AND signature=?
                     AND labels=? AND model=? AND hidden=?""",
                     (','.join(hidden),*media_catalog.identity(item),item['predictions'],VERSION,item['hidden'])).rowcount!=1:
            raise ValueError('Suggestions changed. Refresh the library.')


def visible(labels,hidden):
    return ', '.join(x for x in (labels or '').split(',') if x and x not in (hidden or '').split(','))


def analyze(directory,progress,cancel,engine=None,setup=None):
    done = skipped = tagged = 0
    with closing(receipts.connect(directory)) as db:
        media_catalog.schema(db)
        schema(db)
        after = 0
        while True:
            checkpoint(cancel)
            batch = db.execute("""SELECT t.rowid AS id,t.* FROM thumbnails t
                JOIN catalog c USING(uid,pathkey,signature)
                LEFT JOIN visual_tags a USING(uid,pathkey,signature)
                WHERE t.rowid>? AND c.missing=0 AND (a.model IS NULL OR a.model<>?)
                ORDER BY t.rowid LIMIT 16""",(after,VERSION)).fetchall()
            if not batch: break
            if engine is None:
                if setup: setup()
                checkpoint(cancel)
                folder = directory/'visual-model'/REV
                prepare(folder,progress,cancel)
                progress('Loading visual model…')
                engine = Classifier(folder)
            for row in batch:
                checkpoint(cancel)
                after = row['id']
                labels = engine(row['jpeg'])
                checkpoint(cancel)
                if labels is None:
                    skipped += 1
                    continue
                with db:
                    db.execute("""INSERT INTO visual_tags(uid,pathkey,signature,model,labels)
                        VALUES(?,?,?,?,?) ON CONFLICT(uid,pathkey,signature)
                        DO UPDATE SET model=excluded.model,labels=excluded.labels""",
                        (*media_catalog.identity(row),VERSION,','.join(labels)))
                done += 1
                tagged += bool(labels)
                if done==1 or done%10==0: progress(f'Analyzed {done:,} previews · {tagged:,} tagged')
    if not done and not skipped: return 'No new previews. Index media with offline previews enabled.'
    return f'{done:,} previews analyzed · {tagged:,} with suggestions · {skipped:,} unreadable'
