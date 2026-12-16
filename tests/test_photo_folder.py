"""Directory indexing, selection boundaries and the thumbnail working set, without Qt."""
import ast
import base64
import json
import os
from pathlib import Path
import re
import tempfile
import unittest
from unittest.mock import patch

source=Path(__file__).resolve().parents[1]/'pdf_page_dragger.py'
tree=ast.parse(source.read_text(encoding='utf-8-sig'))
helpers={'natural_path_key','scan_photo_folder','photo_step','photo_rows',
         'image_source_path','image_source_info','is_image_source','validate_image_source'}
constants={'IMAGE_EXTENSIONS','IMAGE_SOURCE_PREFIX'}
scope=dict(Path=Path,os=os,re=re,base64=base64,json=json)
nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in helpers or
       isinstance(n,ast.Assign) and any(getattr(t,'id',None) in constants for t in n.targets)]
exec(compile(ast.Module(body=nodes,type_ignores=[]),str(source),'exec'),scope)


class FolderTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder=Path(tmp.name).resolve()/'작업 사진'
        self.folder.mkdir()
        self.photo=self.folder/'현장2.PNG'
        self.photo.write_bytes(b'png')

    def catalog(self):
        records=[]
        result=scope['scan_photo_folder'](self.photo,records.extend)
        self.assertEqual(len(records),result['count'])
        self.assertEqual(records[result['index']][0],self.photo.name)
        return records

    def test_single_level_natural_order_no_file_reads(self):
        for name in ('현장1.JPG','현장10.jpeg','문서.pdf','압축.cbz','현장3.txt','.txt','압축.zip'):
            (self.folder/name).touch()
        sub=self.folder/'폴더.jpg'
        sub.mkdir()
        (sub/'nested.bmp').touch()
        (self.folder.parent/'upper.jpg').touch()
        with patch('builtins.open',side_effect=AssertionError('unexpected decode')):
            self.assertEqual([r[0] for r in self.catalog()],['현장1.JPG','현장2.PNG','현장10.jpeg'])

    def test_supported_extensions_and_stamps(self):
        for ext in scope['IMAGE_EXTENSIONS']:
            (self.folder/('작업'+ext.upper())).touch()
        entries=self.catalog()
        self.assertEqual(len(entries),len(scope['IMAGE_EXTENSIONS'])+1)
        item=next(x for x in entries if x[0]==self.photo.name)
        locator=scope['image_source_path'](self.photo,info={'file':str(self.photo),'stamp':list(item[1:])})
        self.assertEqual(scope['validate_image_source'](locator)[1],self.photo)
        self.photo.write_bytes(b'replaced photo')
        with self.assertRaises(ValueError):scope['validate_image_source'](locator)
        self.photo.unlink()
        with self.assertRaises(OSError):scope['validate_image_source'](locator)

    def test_missing_current_does_not_pick_another_file(self):
        self.photo.unlink()
        (self.folder/'another.jpg').touch()
        with self.assertRaises(ValueError):self.catalog()

    def test_skip_links_even_when_extension_matches(self):
        link=self.folder/'linked.jpg'
        try:link.symlink_to(self.photo)
        except (OSError,NotImplementedError):self.skipTest('symlinks are unavailable')
        self.assertEqual(len(self.catalog()),1)

    def test_batches_without_opening_images(self):
        for i in range(601):(self.folder/f'{i}.jpg').touch()
        batches=[]
        result=scope['scan_photo_folder'](self.photo,batches.append)
        self.assertEqual([len(b) for b in batches],[256,256,90])
        self.assertEqual(result['count'],602)
        self.assertEqual(batches[1][0][0],'256.jpg')

    def test_bounded_visible_rows_and_edges(self):
        rows=scope['photo_rows']
        self.assertEqual(list(rows(0,3,100,0,200)),[])
        self.assertEqual(list(rows(5,3,100,0,200)),list(range(5)))
        self.assertEqual(list(rows(100000,3,100,500,200)),list(range(12,24)))
        self.assertEqual(rows(20,3,100,520,200).stop,20)

    def test_skip_known_failure_and_stay_at_boundaries(self):
        step=scope['photo_step']
        self.assertEqual(step(5,0,1,{1,2}),3)
        self.assertEqual(step(5,3,-1,{1,2}),0)
        for pos,direction in [(0,-1),(4,1)]:
            self.assertIsNone(step(5,pos,direction,set()))
        self.assertIsNone(step(4,0,1,{1,2,3}))


if __name__=='__main__':unittest.main()
