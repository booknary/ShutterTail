from hashlib import sha256
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from PIL import Image, ImageChops, ImageOps
from desktop_app import Bridge
from photo_export import render_photo, save_jpeg, watermark_lines


class PhotoExportTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "camera.jpg"
        image = Image.new("RGB",(900,600),"#587150")
        image.paste("#daa984",(0,0,430,600))
        tags = Image.Exif()
        tags[274],tags[315] = 6,"Private photographer"
        image.save(self.path,exif=tags,quality=97)
        self.digest = sha256(self.path.read_bytes()).digest()
        self.stat = self.path.stat()
        self.group = dict(source=str(self.path), signatures=[(str(self.path),self.stat.st_size,self.stat.st_mtime_ns)],
                          labels=["花彩雀莺"],targets=[dict(manual=["花彩雀莺","白鹭|Little Egret"],
                          suggestions=[dict(candidates=[dict(name="苍鹭")])])],
                          map_info=dict(gps=[-32.4,0.0],altitude=-12))

    def test_oriented_crop_matches_original_pixels_and_strips_exif(self):
        with render_photo(self.group,[0,.2,.8,.9]) as crop, Image.open(self.path) as original:
            expected = ImageOps.exif_transpose(original).crop((0,180,480,810))
            self.assertIsNone(ImageChops.difference(crop,expected).getbbox())
            output = self.root/"crop.jpg"
            save_jpeg(crop,output)
            with Image.open(output) as jpg:
                self.assertEqual(jpg.size,(480,630))
                self.assertFalse(jpg.getexif())
            for existing in (self.path,output):
                with self.assertRaises(FileExistsError):
                    save_jpeg(crop,existing)
            with self.assertRaisesRegex(ValueError, "jpg"):
                save_jpeg(crop,self.root/"edited.ARW")
            self.assertFalse((self.root/"edited.ARW").exists())
        self.assertEqual(sha256(self.path.read_bytes()).digest(),self.digest)
        self.assertEqual(self.path.stat().st_mtime_ns,self.stat.st_mtime_ns)

    def test_watermarks_are_independent_and_use_only_confirmed_names(self):
        names = watermark_lines(self.group,True,False)
        self.assertEqual(names,[("花彩雀莺、白鹭",True)])
        self.assertEqual(watermark_lines(self.group,False,True),[("32.4000°S  ·  0.0000°E  ·  海拔 -12 m",False)])
        self.assertFalse(watermark_lines({},True,True))
        with render_photo(self.group,None) as plain:
            for species,location in ((True,False),(False,True),(True,True)):
                with render_photo(self.group,None,species,location) as marked:
                    left,top,right,bottom=ImageChops.difference(plain,marked).getbbox()
                    self.assertGreater(top,plain.height*.65)
                    self.assertGreater(left,0)
                    self.assertLess(right,plain.width)
                    self.assertLess(bottom,plain.height)

    def test_dialog_cancel_file_copy_and_invalid_selection(self):
        backend = Mock()
        backend.export_photo_group.return_value = self.group
        backend.libraries.option.return_value = {}
        bridge = Bridge(backend)
        bridge._window = Mock()
        request = dict(id="photo",folder=str(self.root),box=[0,0,.5,.5],location=True)
        bridge._window.create_file_dialog.return_value=None
        self.assertEqual(bridge._map_export(dict(request,destination="file")),{"cancelled":True})
        out = self.root/"new.jpg"
        bridge._window.create_file_dialog.return_value=(str(out),)
        saved = bridge._map_export(dict(request,destination="file"))
        self.assertEqual(saved,dict(width=300,height=450,path=str(out)))
        backend.record_photo_export.assert_called_once_with('photo',str(out),dict(request,destination='file'),(300,450))
        backend.libraries.option.assert_any_call('export_folder',dict(folder=str(self.root)))
        sizes=[]
        bridge._copy_picture=lambda pic:sizes.append(pic.size)
        bridge._map_export(dict(request,destination="clipboard"))
        self.assertEqual(sizes,[(300,450)])
        with self.assertRaises(ValueError):
            render_photo(self.group,[0,0,0,.5])
