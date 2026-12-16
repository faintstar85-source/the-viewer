"""Run with QT_QPA_PLATFORM=offscreen on Linux; uses temporary settings and generated photos."""
import sys,tempfile,time,json,hashlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pdf_page_dragger as v
from PySide6.QtTest import QTest
from PySide6.QtCore import Qt,QSettings
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFontDatabase
from PIL import Image
app=QApplication([]);app.setStyle('Fusion')
print('Qt platform:',app.platformName(),'Korean fonts:',QFontDatabase.families(QFontDatabase.WritingSystem.Korean)[:6],flush=True)
with tempfile.TemporaryDirectory() as folder:
    root=Path(folder).resolve();QSettings.setDefaultFormat(QSettings.Format.IniFormat)
    QSettings.setPath(QSettings.Format.IniFormat,QSettings.Scope.UserScope,str(root/'settings'))
    photos=root/'인천세관';photos.mkdir()
    for name,color in [('1.JPG','red'),('2.png','green'),('10.JPEG','blue')]:
        Image.new('RGB',(800,600),color).save(photos/name)
    for p in [photos/'3.zip',photos/'4.cbz',photos/'5.pdf',photos/'6.txt',root/'인천세관.zip']:
        p.write_bytes(b'invalid - must not be opened by photo navigation')
    (photos/'7').mkdir();Image.new('RGB',(16,16)).save(photos/'7'/'8.jpg')
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in photos.iterdir() if p.is_file()}
    window=v.Window(startup_pdf_count=1);window.resize(1200,760);window.show();errors=[]
    window.show_import_errors=lambda msgs:errors.extend(msgs)
    def wait(condition,label,seconds=20):
        end=time.monotonic()+seconds
        while time.monotonic()<end:
            app.processEvents();QTest.qWait(20)
            modal=QApplication.activeModalWidget()
            if modal is not None:raise AssertionError(f'unexpected modal during {label}: {modal.windowTitle()}')
            if errors:raise AssertionError(errors)
            if condition():return
        g=window.photo_folder
        print('Timeout',label,'items',len(g.entries),'index',g.current,'target',g.target,
              'thumbs',len(g.thumbs),'errors',len(g.failed),'visible',g.isVisible(),'task',bool(g.task),
              'paused',window.image_backend.render_paused,'scan',g.scanning,flush=True)
        raise AssertionError(f'timeout {label}')
    def ready(name):
        e=window.preview_dialog
        return e is not None and not e.closed and Path(window.navigation_origin()).name==name and not window.pending_import and not window.imports and e.view.item is not None
    def arrow(direction):
        e=window.preview_dialog
        assert e.end_overlay.isHidden()
        QTest.mouseClick(e.nav_next if direction>0 else e.nav_previous,Qt.MouseButton.LeftButton)
    try:
        window.add_files([str(photos/'2.png')]);wait(lambda:ready('2.png'),'open photo')
        grid=window.photo_folder
        wait(lambda:grid.isVisible() and len(grid.thumbs)==3,'visible photo thumbnails')
        assert [item[0] for item in grid.entries]==['1.JPG','2.png','10.JPEG']
        assert grid.current==1 and len(window.pages)==1
        assert not window.has_unsaved_changes() and window.preview_dialog.nav_label.text()=='2 / 3'
        assert grid.thumbs[0].toImage().pixelColor(1,1).red()>240
        assert grid.thumbs[2].toImage().pixelColor(1,1).blue()>240
        if '--capture-grid' in sys.argv:
            output=Path(__file__).resolve().parents[1]/'build'/'photo-grid.png'
            output.parent.mkdir(parents=True,exist_ok=True)
            window.import_progress.dismiss()
            assert window.grab().save(str(output))
        original_editor=window.preview_dialog
        def click(index):
            grid.reveal(index)
            QTest.mouseClick(grid.viewport(),Qt.MouseButton.LeftButton,pos=grid.card_rect(index).center())
        click(0)
        wait(lambda:ready('1.JPG') and grid.current==0,'click thumbnail')
        assert original_editor is window.preview_dialog and len(window.pages)==1
        assert window.preview_dialog.reading_base_pix.toImage().pixelColor(1,1).red()>240
        click(1)
        wait(lambda:ready('2.png') and grid.current==1,'return to selected photo')
        QTest.mouseClick(grid.toggle,Qt.MouseButton.LeftButton)
        assert window.canvas.isVisible() and not grid.isVisible() and len(window.pages)==1
        QTest.mouseClick(grid.toggle,Qt.MouseButton.LeftButton)
        assert grid.isVisible() and not window.canvas.isVisible()
        arrow(1);wait(lambda:ready('10.JPEG'),'next photo')
        uid=window.preview_dialog.page.uid
        arrow(1);wait(lambda:window.navigation_request is None and window.preview_dialog.navigation_notice.isVisible(),'last notice')
        assert window.preview_dialog.page.uid==uid
        notice=window.preview_dialog.navigation_notice
        assert notice.text()=='더 이상 읽을 파일이 없습니다.'
        wait(notice.isHidden,'notice auto hide',4)
        arrow(-1);wait(lambda:ready('2.png'),'previous photo')
        arrow(-1);wait(lambda:ready('1.JPG'),'first photo')
        uid=window.preview_dialog.page.uid
        arrow(-1);wait(lambda:window.navigation_request is None and window.preview_dialog.navigation_notice.isVisible(),'first notice')
        assert window.preview_dialog.page.uid==uid
        # Explicitly populated cached neighbors follow the same route.
        window.request_neighbor_names();wait(lambda:window.neighbor_ready,'cached neighbors')
        arrow(1);wait(lambda:ready('2.png'),'cached next arrow')
        # Left/right shortcuts must use the same page-navigation path.
        window.preview_dialog.view.setFocus()
        QTest.keyClick(window.preview_dialog.view,Qt.Key.Key_Right)
        wait(lambda:ready('10.JPEG'),'keyboard right')
        window.open_dual_mode('review')
        wait(lambda:window.dual_mode and not grid.isVisible(),'hide photo list in comparison')
        window.close_dual_mode(animate=False)
        wait(lambda:grid.isVisible() and ready('10.JPEG'),'restore list after comparison')
        # A replacement after indexing may not inherit a stale decoded pixmap.
        mixed=root/'변경 시험'
        mixed.mkdir()
        for name,color in [('1.jpg','red'),('2.jpg','green'),('4.jpg','blue')]:
            Image.new('RGB',(540,320),color).save(mixed/name)
        (mixed/'3.jpg').write_bytes(b'broken')
        window.replace_inputs([str(mixed/'1.jpg')])
        wait(lambda:ready('1.jpg') and len(grid.thumbs)==3 and 2 in grid.failed,'bad thumbnail isolation')
        uid=window.preview_dialog.page.uid
        (mixed/'2.jpg').unlink()
        click(1)
        wait(lambda:1 in grid.failed,'disappeared file')
        assert window.preview_dialog.page.uid==uid and ready('1.jpg')
        click(2)
        assert ready('1.jpg') and grid.current==0
        arrow(1)
        wait(lambda:ready('4.jpg'),'step over unreadable entries')
        Image.new('RGB',(120,80),'yellow').save(mixed/'2.jpg')
        QTest.mouseClick(grid.reload_button,Qt.MouseButton.LeftButton)
        wait(lambda:not grid.scanning and 1 in grid.thumbs and len(grid.entries)==4,'refresh changed photo')
        assert grid.current==3 and grid.thumbs[1].toImage().pixelColor(1,1).red()>240
        # A large catalog is not a large document. Do not queue the whole directory.
        many=root/'연속 이동'
        many.mkdir()
        for i in range(1,501):
            Image.new('RGB',(64,40),(i%250,32,126)).save(many/f'사진{i}.png')
        window.replace_inputs([str(many/'사진250.png')])
        wait(lambda:ready('사진250.png') and len(grid.entries)==500 and len(grid.thumbs)>1,'500 photos')
        assert grid.current==249 and grid.card_rect(249).intersects(grid.viewport().rect())
        assert len(window.pages)==1 and len(grid.thumbs)<=grid.CACHE_LIMIT
        for _ in range(25):QTest.keyClick(window.preview_dialog.view,Qt.Key.Key_Right)
        wait(lambda:ready('사진275.png') and grid.current==274,'25 consecutive right keys')
        click(470)
        click(14)
        click(421)
        wait(lambda:ready('사진422.png') and grid.current==421,'last click wins')
        assert window.preview_dialog.reading_base_pix.toImage().pixelColor(1,1).red()==422%250
        assert grid.card_rect(421).intersects(grid.viewport().rect()) and not window.has_unsaved_changes()
        assert len(window.pages)==1 and len(grid.thumbs)<=grid.CACHE_LIMIT
        click(485)
        window.replace_inputs([str(photos/'2.png'),str(photos/'10.JPEG')])
        wait(lambda:ready('2.png') and len(window.pages)==2,'explicit multi-file open')
        assert not grid.isVisible() and window.canvas.isVisible()
        assert [Path(p.input_path).name for p in window.pages]==['2.png','10.JPEG']
        print(json.dumps({'folder_thumbnails':True,'thumbnail_click':True,'document_isolated':True,
              'deleted_and_corrupt_files':True,'refresh':True,'folder_photos':500,
              'rapid_keys':25,'last_click_wins':True,'multi_selection_preserved':True}))
        # A folder of pictures stays in its loaded sequence and shows no panel.
        only=root/'only';only.mkdir();Image.new('RGB',(200,100),'yellow').save(only/'only.jpg')
        (only/'bad.zip').write_bytes(b'bad')
        window.replace_inputs([str(only/'only.jpg')]);wait(lambda:ready('only.jpg'),'single photo folder')
        wait(lambda:len(grid.entries)==1,'single item index')
        arrow(1);wait(lambda:window.navigation_request is None and window.preview_dialog.navigation_notice.isVisible(),'only photo notice')
        assert ready('only.jpg')
        assert hashes=={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in photos.iterdir() if p.is_file()}
        print(json.dumps({'actual_arrow_clicks':True,'cached_arrow_click':True,'keyboard_right':True,
          'first_last_and_single_photo_keep_current':True,'modal_errors':errors,'original_files_unchanged':True},ensure_ascii=False))
    finally:
        window.close();app.processEvents()
    print(json.dumps(v.photo_navigation_package_selftest(),ensure_ascii=False))
