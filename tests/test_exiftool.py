import shutil
import tempfile
import unittest
from pathlib import Path
from PIL import Image
from photo_library import metadata

@unittest.skipUnless(metadata.exiftool(),"ExifTool não instalado")
class EmbeddedMetadataTest(unittest.TestCase):
    def test_jpeg_tags_without_reencoding(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"test.jpg"
            Image.new("RGB",(80,80),"#aabbcc").save(p)
            with Image.open(p) as im:
                original=im.tobytes()
            self.assertEqual(metadata.write_tags(p,["Natureza","Viagem SC 2016"],Path(tmp)/"backup"),"embedded")
            self.assertTrue((Path(tmp)/"backup"/p.name).is_file())
            self.assertFalse(metadata.sidecar(p).exists())
            self.assertEqual(metadata.read_tags(p)[0],["Natureza","Viagem SC 2016"])
            with Image.open(p) as im:
                self.assertEqual(im.tobytes(),original)
