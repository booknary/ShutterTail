"""Synthetic large-library and new workspace UI checks; all cloud requests blocked."""
import base64
import json
from pathlib import Path
import sys
import tempfile
import time
import traceback

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from PIL import Image
import desktop_app
import desktop_backend
import requests
import webview
from tests.test_birds import FakeTool


def main():
    output=Path(sys.argv[1]).resolve()
    output.mkdir(parents=True,exist_ok=True)
    report={'kind':'synthetic UI benchmark, not real-photo decoding or import benchmark'}
    def forbidden(*args,**kwargs):raise AssertionError('Live network disabled')
    requests.Session.request=forbidden
    class Metadata(FakeTool):
        def read(self,paths):
            rows=super().read(paths)
            for row in rows.values():row.update({'GPS:GPSLatitude':30.4,'GPS:GPSLongitude':114.5})
            return rows
    desktop_backend.ExifTool=Metadata
    with tempfile.TemporaryDirectory() as temporary:
        root=Path(temporary)
        photos=root/'photos';photos.mkdir()
        Image.new('RGB',(400,300),'#8caab4').save(root/'sample.jpg')
        data=(root/'sample.jpg').read_bytes()
        for i in range(2000):(photos/f'photo-{i:04}.jpg').write_bytes(data)
        backend=desktop_backend.DesktopBackend(library_path=root/'libraries.sqlite3')
        bridge=desktop_app.Bridge(backend)
        window=webview.create_window('羽迹 · 新工作流验证',html='<p>Loading</p>',js_api=bridge,width=1440,height=900)
        bridge._window=window
        window.events.loaded+=bridge.load_frontend
        window.events.closed+=backend.close
        def checks():
            js=window.evaluate_js
            from System import Action
            def wait(expression):
                limit=time.monotonic()+35
                while time.monotonic()<limit:
                    if js(expression):return
                    time.sleep(.1)
                raise AssertionError(expression+' / '+str(js("document.body.innerText.slice(-500)")))
            def protocol(method,params):
                task=[]
                window.native.Invoke(Action(lambda:task.append(window.native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(method,json.dumps(params)))))
                if not task[0].Wait(10000):raise AssertionError(method)
                return json.loads(task[0].Result)
            try:
                limit=time.monotonic()+35
                while not bridge._ui_ready and time.monotonic()<limit:time.sleep(.1)
                assert bridge._ui_ready
                wait('state!==null')
                backend.set_folder(photos)
                wait('state.groups.length===2000&&!state.job.busy')
                js("go('birds')")
                wait("page==='birds'&&viewer.image!==null")
                report['lists']=[]
                for count in (500,2000):
                    js(f"window.benchmarkGroups=state.groups;state.groups=window.benchmarkGroups.slice(0,{count});lastGroupSignature='';")
                    metrics=js("""(()=>{const start=performance.now();renderBirds(true);
                        return {milliseconds:performance.now()-start,rows:document.querySelectorAll('#birdList [data-group]').length};})()""")
                    metrics['photos']=count;report['lists'].append(metrics)
                    assert metrics['rows']<35
                    js("state.groups=window.benchmarkGroups;renderBirds(true)")
                js("$('birdList').scrollTop=$('birdList').scrollHeight")
                wait("!!document.querySelector('#birdList [data-group=\"'+state.groups.at(-1).id+'\"]')")
                js("selectPhoto(state.groups[1999].id)")
                wait('current===state.groups[1999].id&&viewer.image!==null')
                js("$('birdSearch').value='photo-000';$('birdSearch').dispatchEvent(new Event('input'))")
                assert js('filtered().length')==10
                js("selectPhoto(filtered()[0].id)")
                wait('current===filtered()[0].id')
                js("$('selectBurst').click()")
                assert js('selected.size')==10
                assert js('state.groups.filter(g=>g.checked).length')==0
                js("$('speciesInput').value='白鹭';actions.annotate()")
                wait("state.groups.filter(g=>g.labels.includes('白鹭')).length===10")
                js("actions.undo()")
                wait("state.groups.every(g=>!g.labels.includes('白鹭'))")
                report['batch_selection_undo']=True
                js("document.querySelector('#birdOrganization [data-favorite]').click()")
                wait('state.groups.filter(g=>g.favorite).length===10')
                js("document.querySelector('#birdOrganization [data-rating]').value='5';document.querySelector('#birdOrganization [data-rating]').dispatchEvent(new Event('change',{bubbles:true}))")
                wait('state.groups.filter(g=>g.rating===5).length===10')
                report['favorite_theme']=js("""(()=>{const b=document.querySelector('#birdOrganization [data-favorite]'),p=document.createElement('i');p.style.color='var(--accent)';document.body.append(p);const r={color:getComputedStyle(b).color,theme:getComputedStyle(p).color,vector:!!b.querySelector('svg')};p.remove();return r;})()""")
                assert report['favorite_theme']['color']==report['favorite_theme']['theme'] and report['favorite_theme']['vector']
                (output/'bird.png').write_bytes(base64.b64decode(protocol('Page.captureScreenshot',{'format':'png'})['data']))
                review_ids=[g['id'] for g in backend.store.active()[:2]]
                for i,identity in enumerate(review_ids):
                    frame=backend.store.target(identity,[.1,.1,.6,.7])
                    group=backend.store.get(identity)
                    target=next(t for t in group['targets'] if t['id']==frame)
                    target['suggestions']=[dict(candidates=[dict(name='白鹭',confidence=75.)])]
                    target['manual']=['苍鹭'] if i==0 else []
                    backend.store.save(group)
                backend._index_library();backend._touch()
                wait('state.groups.filter(g=>g.review_flags?.length).length===2')
                js("$('birdFilter').value='review';$('birdFilter').dispatchEvent(new Event('change'));selectPhoto(filtered()[0].id)")
                wait("!!document.querySelector('[data-keep-manual]')")
                js("document.querySelector('[data-keep-manual]').click()")
                wait("filtered().length===1&&current===filtered()[0].id")
                js("document.querySelector('[data-confirm-name]').click()")
                wait('filtered().length===0')
                report['organize_review_auto_next']=True
                js("$('birdFilter').value='all';$('birdFilter').dispatchEvent(new Event('change'))")
                js("$('comparePhotos').click()")
                wait("$('compareDialog').open && compareViewers.every(v=>v.image)")
                js("compareViewers[0].zoomTo(1/(devicePixelRatio||1))")
                assert js('compareViewers[0].scale===compareViewers[1].scale')
                report['linked_comparison']=True
                js("$('compareDialog').close()")
                # Returning now reloads the released background viewer; await that lifecycle.
                wait("viewer.image!==null&&viewer.meta?.kind==='full'&&!fullRequest&&images.workers===0")
                js("$('workspaceToolsButton').click()")
                wait("$('workspaceTools').open")
                js("$('backupRecords').click()")
                wait("$('recordSnapshots').value.endsWith('.sqlite3')")
                js("$('clearPreviewCache').click()")
                wait("$('cacheUsage').textContent.includes('0 项')")
                js("$('workspaceTools').close();go('map')")
                wait("page==='map'&&atlas.map!==null")
                js("$('mapOnline').checked=false;atlas.toggleTiles();$('mapLibraryScope').value='all';$('mapLibraryScope').dispatchEvent(new Event('change'))")
                wait("atlas.state.folder==='all-libraries'&&libraryMap.result?.total===2000&&atlas.state.groups.length===80")
                assert js("libraryMap.result.markers.length<=320&&document.querySelectorAll('#mapFilmstrip [data-map-photo]').length===80")
                js("document.querySelector('[data-library-page=\"1\"]').click()")
                wait('libraryMap.result.offset===80')
                report['bounded_library_page']={'total':2000,'page':80,'second_page_offset':80}
                assert js("$('mapBatchPresence').disabled")
                js("$('mapSearch').value='photo-0001';$('mapSearch').dispatchEvent(new Event('input'))")
                wait('libraryMap.result.total===1&&atlas.filtered().length===1')
                js('atlas.select(atlas.filtered()[0].id)')
                wait("!!$('detailLibrary')&&atlas.detailViewer?.image!==null")
                report['all_library_map_search']=True
                js("$('mapSearch').value='';$('mapSearch').dispatchEvent(new Event('input'));$('filterFavorite').checked=true;$('filterFavorite').dispatchEvent(new Event('change'))")
                wait('libraryMap.result.total===10')
                js("$('saveAlbum').click();$('albumName').value='收藏测试';$('confirmAlbum').click()")
                wait("!$('albumDialog').open&&savedAlbums.length===1")
                js("$('observationsButton').click()")
                wait("$('observationsDialog').open&&document.querySelectorAll('#observationsRows tr').length===2")
                report['smart_album_summary']=True
                js("$('observationsDialog').close();$('filterFavorite').checked=false;$('mapSearch').value='photo-0001';$('mapSearch').dispatchEvent(new Event('input'))")
                wait('libraryMap.result.total===1')
                js('atlas.select(atlas.filtered()[0].id)')
                wait("!!$('detailLibrary')&&atlas.detailViewer?.image!==null")
                screenshot=protocol('Page.captureScreenshot',{'format':'png'})
                (output/'map.png').write_bytes(base64.b64decode(screenshot['data']))
                js("atlas.openPhoto(atlas.current)")
                wait("atlas.largeViewer?.image!==null&&$('mapLightbox').open")
                js("$('mapEditToggle').click();$('mapCropRatio').value='1';$('mapCropRatio').dispatchEvent(new Event('change'))")
                ratio=js("(()=>{const b=atlas.largeViewer.constrainCrop([0,0,1,1]),m=atlas.largeViewer.meta;return (b[2]-b[0])*m.width/((b[3]-b[1])*m.height)})()")
                assert abs(ratio-1)<1e-6
                report['ratio_presets']=True
                js("$('mapLightbox').close();go('gps')")
                wait("page==='gps'")
                js("state.rows=state.groups.map((g,i)=>({index:i,group:g.id,name:g.name,capture:g.capture,delta:1,status:'可匹配',latitude:30.4,longitude:114.5,altitude:2,review:[]}));lastRowsSignature='';renderGps()")
                assert js("document.querySelectorAll('#gpsRows [data-row]').length")<40
                report['gps_table_virtualized']=True
                report['passed']=True
            except Exception:
                report['error']=traceback.format_exc()
            finally:
                (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
                window.destroy()
        webview.start(checks,gui='edgechromium',private_mode=True)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if not report.get('passed'):raise SystemExit(1)


if __name__=='__main__':main()
