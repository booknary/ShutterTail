"""Offline WebView2 integration check with native file drops and pointer input."""
import base64
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import desktop_app
import desktop_backend
import requests
import webview
from PIL import Image
from session_log import SessionLog
from tests.test_birds import FakeTool


class Metadata(FakeTool):
    def read(self, paths):
        rows = super().read(paths)
        for source,row in rows.items():
            row.update({"GPS:GPSLatitude":30.45 if source.name=="outside.jpg" else 30.41,
                        "GPS:GPSLongitude":114.57})
        return rows


def main():
    report = {}
    output = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else ROOT/'build/library-ui'
    output.mkdir(parents=True,exist_ok=True)
    def reject_network(*args, **kwargs):
        raise AssertionError("Network disabled in UI verification")
    requests.Session.request = reject_network
    desktop_backend.ExifTool = Metadata
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        folders = [root / "照片 A%20", root / "照片 B"]
        for folder in folders:
            folder.mkdir()
            Image.new("RGB",(1000,700),"#669994").save(folder / "test.jpg")
        for i in range(11):
            Image.new("RGB",(320,240) if i%2 else (240,320),(40+i*10,100,150)).save(folders[0]/f"burst-{i:02}.jpg")
        Image.new("RGB",(320,240),"#ccaa88").save(folders[0]/"outside.jpg")
        track = Path(sys.argv[2]).resolve() if len(sys.argv)>2 else next(ROOT.glob("*.gpx"))
        backend = desktop_backend.DesktopBackend(library_path=root/"libraries.db", session_log=SessionLog(root/"logs"))
        # Opaque fixture tiles exercise the real compositor without a live tile service.
        tiles = {}
        for provider,color in [('street','#ecede4'),('satellite','#263d35')]:
            buf = BytesIO()
            Image.new('RGB',(256,256),color).save(buf, format='PNG')
            tiles[provider] = 'data:image/png;base64,' + base64.b64encode(buf.getvalue()).decode()
        backend.map_tile = lambda z,x,y,provider='street': dict(url=tiles[provider])
        bridge = desktop_app.Bridge(backend)
        def inspect_clipboard(data, persist, retries, delay):
            bitmap=data.GetImage()
            assert persist and bitmap.Width>0 and bitmap.Height>0
            report["clipboard_bitmap"]=[bitmap.Width,bitmap.Height]
        native_copy=bridge._copy_picture
        bridge._copy_picture=lambda picture:native_copy(picture, inspect_clipboard)
        window = webview.create_window("羽迹 · 离线交互验证",html="<p>Loading</p>",js_api=bridge,width=1100,height=680)
        bridge._window = window
        window.events.loaded += bridge.load_frontend
        window.events.closed += backend.close

        def check():
            from System import Action
            js=window.evaluate_js
            def wait(condition):
                until=time.monotonic()+20
                while time.monotonic()<until:
                    if condition():return
                    time.sleep(.08)
                raise AssertionError("UI timeout: "+str(js("document.body.innerText.slice(-600)")))
            def protocol(method, params):
                tasks=[]
                def invoke():
                    tasks.append(window.native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(method,json.dumps(params)))
                window.native.Invoke(Action(invoke))
                if not tasks[0].Wait(5000):raise AssertionError(method+" timed out")
                return json.loads(tasks[0].Result)
            def route_pixels(element, color):
                clip=js(f"(()=>{{const r=$('{element}').getBoundingClientRect();return {{x:r.x,y:r.y,width:r.width,height:r.height,scale:1}};}})()")
                data=protocol("Page.captureScreenshot",dict(format="png",clip=clip))
                picture=Image.open(BytesIO(base64.b64decode(data["data"]))).convert('RGB')
                return sum(n for n,c in picture.getcolors(picture.width*picture.height) if c == color)
            def verify_display():
                readings = []
                metrics = """(()=>{const c=$('mapLargeCanvas'),r=c.getBoundingClientRect();
                    return {ratio:devicePixelRatio,buffer:[c.width,c.height],
                        css:[r.width,r.height],percent:$('mapZoomLabel').textContent,
                        atCenter:atlas.largeViewer.normalized(r.width/2,r.height/2)};})()"""
                try:
                    # Same CSS size first: a DPR change alone must rebuild the backing store.
                    for width,height,ratio in [(1920,1080,1),(1920,1080,1.5),(1920,1080,2),
                                               (2560,1440,1.5),(3072,1728,1.25)]:
                        protocol("Emulation.setDeviceMetricsOverride",dict(width=width,height=height,
                                 screenWidth=width,screenHeight=height,deviceScaleFactor=ratio,mobile=False))
                        try:
                            wait(lambda:js("atlas.largeViewer.pixelRatio") == ratio)
                        except AssertionError as exc:
                            actual=js("[devicePixelRatio,atlas.largeViewer.pixelRatio,innerWidth,innerHeight,matchMedia('(resolution: '+devicePixelRatio+'dppx)').matches]")
                            raise AssertionError(f"DPR transition to {ratio} failed: {actual}. Prior samples: {readings}") from exc
                        if not readings:
                            js("$('mapImageActual').click()")
                            anchor = js(metrics)["atCenter"]
                        view = js(metrics)
                        assert abs(view["buffer"][0]-view["css"][0]*ratio)<=0.5, view
                        assert abs(view["buffer"][1]-view["css"][1]*ratio)<=0.5, view
                        assert view["percent"]=="100%", view
                        if width==1920:
                            assert max(abs(a-b) for a,b in zip(view["atCenter"],anchor)) < .002, view
                        readings.append(dict(viewport=[width,height],**view))
                    report["display_metrics"]=readings
                finally:
                    protocol("Emulation.clearDeviceMetricsOverride",{})
            def drop(paths):
                for event in ("dragEnter","dragOver","drop"):
                    protocol("Input.dispatchDragEvent",dict(type=event,x=400,y=200,
                             data=dict(items=[],files=[str(p) for p in paths],dragOperationsMask=1)))
            def center(selector):
                return js(f"(()=>{{const b=document.querySelector({json.dumps(selector)}).getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2]}})()")
            def pointer(selector,count=1,hold=0):
                xy=center(selector)
                for n in range(1,count+1):
                    for event in ("mousePressed","mouseReleased"):
                        protocol("Input.dispatchMouseEvent",dict(type=event,x=xy[0],y=xy[1],button="left",clickCount=n))
                        if hold and event=="mousePressed":time.sleep(hold)
            try:
                wait(lambda:bridge._ui_ready)
                wait(lambda:js("document.documentElement.dataset.theme")=="lake")
                for theme in ("glass","paper","night","lake"):
                    js(f"$('appearance').value='{theme}';$('appearance').dispatchEvent(new Event('change'))")
                    wait(lambda:js("!$('appearance').disabled && document.documentElement.dataset.theme")==theme)
                    assert backend.snapshot()["appearance"]==theme
                report["appearance_switch"]=True
                window_button="document.querySelector('[data-window=maximize]')"
                js(window_button+".click()")
                wait(lambda:js(window_button+".dataset.icon")== "restore")
                assert js(window_button+".title")=="还原窗口"
                window.restore()
                wait(lambda:js(window_button+".dataset.icon")== "maximize")
                assert js(window_button+".title")=="最大化窗口"
                report["native_window_icons"]=True
                js("openSettings()")
                help_button='#settingsDialog [data-help]'
                x,y=center(help_button)
                protocol("Input.dispatchMouseEvent",dict(type="mouseMoved",x=x,y=y))
                wait(lambda:js("document.querySelector('#inlineHelp')?.matches(':popover-open')"))
                pointer(help_button)
                assert js("""(()=>{const p=$('inlineHelp'),r=p.getBoundingClientRect(),b=document.querySelector('#settingsDialog [data-help]').getBoundingClientRect();
                    return r.width>200&&r.top>=0&&r.bottom<=b.top&&p.contains(document.elementFromPoint(r.x+8,r.y+8))&&p.textContent.includes('不重复上传')})()""")
                js("$('settingsDialog').close()")
                report["settings_help_visible"]=True
                js("$('mapOnline').checked=false;$('trackMapOnline').checked=false")
                drop([folders[0],track])
                wait(lambda:js("state.folder") == str(folders[0]) and not backend.job["busy"])
                assert backend.config["gpx"]==[str(track)]
                report["native_folder_and_gpx_drop"]=True
                js("document.querySelector('[data-page=gps]').click()")
                js("document.querySelector('[data-gps-tab=tracks]').click()")
                wait(lambda:js("!!trackMap.routes?.getLayers().length"))
                wait(lambda:js("document.querySelector('#trackDetailMap path.route-line')?.getTotalLength()>50"))
                report["track_detail_line_pixels"]=route_pixels('trackDetailMap',(23,166,128))
                assert report["track_detail_line_pixels"]>50
                assert not backend.rows and js("$('trackMapFilter').options.length") == 2
                report["route_visible_before_matching"]=True
                drop([folders[1]])
                wait(lambda:js("!state.job.busy && state.folder")==str(folders[1]))
                assert not backend.config["gpx"] and not backend.map_tracks
                drop([track])
                wait(lambda:js("state.map_tracks.length>0"))
                report["gpx_only_drop"]=True
                js("$('projectShortcut').click()")
                assert js("document.querySelectorAll('.library-choice[aria-current=true]').length")==1
                js("document.querySelector('.library-choice:not([disabled])').click()")
                wait(lambda:js("state.folder")==str(folders[0]) and not backend.job["busy"])
                assert backend.config["gpx"]==[str(track)]
                report["switch_and_restore"]=True
                js("document.querySelector('[data-page=map]').click()")
                wait(lambda:js("!!document.querySelector('[data-map-photo]')"))
                wait(lambda:js("!!document.querySelector('#photoMap path.route-line')"))
                pointer('#mapFilters summary')
                assert js("$('mapFilters').open && $('mapFilters').contains($('smartAlbum'))")
                js("$('mapCategory').value='unknown';$('mapCategory').dispatchEvent(new Event('change'))")
                assert js("$('mapFilters').classList.contains('filtered')")
                pointer('#mapFilterReset')
                assert js("$('mapCategory').value==='all' && !$('mapFilters').classList.contains('filtered')")
                pointer('#mapOptions summary')
                assert js("!$('mapFilters').open && $('mapOptions').open")
                report["map_filters"]=True
                js("$('mapOnline').click();$('mapOptions').open=true")
                wait(lambda:js("!!document.querySelector('#photoMap .leaflet-tile-loaded')"))
                assert js("$('mapOptions').contains($('mapTrackChoices')) && !$('mapTrackControl').hidden")
                # Frame the real GPX independently of the synthetic photos' positions.
                js("atlas.map.fitBounds(atlas.routes.getLayers()[0].getBounds(),{padding:[16,16],animate:false})")
                report["route_pixels"]={}
                for name in ('street','satellite','street'):
                    js(f"$('mapBasemap').value='{name}';$('mapBasemap').dispatchEvent(new Event('change'));$('mapOptions').open=false")
                    wait(lambda:js("!!document.querySelector('#photoMap .leaflet-tile-loaded')"))
                    count=route_pixels("photoMap",(23,166,128))
                    assert count>50,(name,count)
                    report["route_pixels"][name]=count
                js("$('mapFit').click();$('mapOnline').click()")
                pointer("[data-map-photo]")
                wait(lambda:js("!$('mapDetail').hidden"))
                wait(lambda:js("!!atlas.detailViewer?.image"))
                x,y=center('#mapDetailCanvas')
                before=js("[atlas.detailViewer.scale,$('mapDetail').scrollTop,atlas.map.getZoom()]")
                protocol("Input.dispatchMouseEvent",dict(type="mouseWheel",x=x,y=y,deltaX=0,deltaY=-120))
                wait(lambda:js("atlas.detailViewer.scale")>before[0])
                assert js("[$('mapDetail').scrollTop,atlas.map.getZoom()]")==before[1:]
                report["detail_photo_wheel"]=True
                assert not js("$('mapLightbox').open")
                cluster=".map-marker:has(b)"
                x,y=center(cluster)
                protocol("Input.dispatchMouseEvent",dict(type="mouseMoved",x=x,y=y))
                wait(lambda:js("!!document.querySelector('.map-cluster-hint')?.textContent.includes('长按')"))
                assert js("document.querySelectorAll('.map-cluster-hint dl dt').length===3")
                pointer(cluster)
                wait(lambda:js("atlas.listed.length===12"))
                ids=js("atlas.listed.map(g=>g.id)")
                assert js("atlas.listed.every(g=>!g.name.includes('outside'))")
                assert js("document.querySelector('.map-marker:has(b)').parentNode.getAttribute('aria-label').includes('长按')")
                pointer('.map-marker b')
                wait(lambda:js("$('mapLightbox').open && atlas.album.length===12"))
                js("$('mapLightbox').close()")
                wait(lambda:js("atlas.lightboxId===null"))
                pointer('#mapDetail [data-map-step="1"]')
                wait(lambda:js("atlas.current")==ids[1])
                pointer(cluster,hold=.7)
                wait(lambda:js("$('mapLightbox').open && !!atlas.largeViewer?.image"))
                assert js("atlas.album")==ids and js("$('mapGroupStrip').children.length")==12
                wait(lambda:js("document.querySelectorAll('#mapGroupStrip img[src]').length>1"))
                assert js("""(()=>{const r=[...$('mapGroupStrip').querySelectorAll('img')].map(el=>el.getBoundingClientRect());
                    return r.every(a=>a.width===r[0].width && a.height===r[0].height && a.width>0)
                       && !$('mapGroupStrip').innerText.trim();})()""")
                report["uniform_thumbnail_strip"]=True
                js("atlas.largeViewer.zoomTo(.9/devicePixelRatio)")
                x,y=center('#mapLargeCanvas')
                protocol("Input.dispatchMouseEvent",dict(type="mouseWheel",x=x,y=y,deltaX=0,deltaY=-120))
                wait(lambda:js("$('mapZoomLabel').textContent")=="100%")
                assert js("atlas.largeViewer.scale*devicePixelRatio")==1
                report["wheel_actual_size"]=True
                js("$('mapImageFit').click();$('mapEditToggle').click()")
                coords=js("""(()=>{const v=atlas.largeViewer,r=v.canvas.getBoundingClientRect();
                    return v.screen([.1,.1,.9,.9]).map((n,i)=>n+(i%2?r.top:r.left));})()""")
                protocol("Input.dispatchMouseEvent",dict(type="mousePressed",x=coords[0],y=coords[1],button="left",buttons=1,clickCount=1))
                assert js("atlas.largeViewer.drag?.type")== "draw", js(f"""(()=>{{const r=$('mapLargeCanvas').getBoundingClientRect(),[x,y]={coords[:2]};
                    return [atlas.largeViewer.mode,atlas.largeViewer.normalized(x-r.x,y-r.y),document.elementFromPoint(x,y)?.outerHTML.slice(0,120),r.toJSON()];}})()""")
                protocol("Input.dispatchMouseEvent",dict(type="mouseMoved",x=coords[2],y=coords[3],buttons=1))
                protocol("Input.dispatchMouseEvent",dict(type="mouseReleased",x=coords[2],y=coords[3],button="left",clickCount=1))
                wait(lambda:js("atlas.editor.box!==null"))
                js("$('mapMarkLocation').click();document.querySelector('[data-export=preview]').click()")
                wait(lambda:js("$('mapExportProof').open"))
                assert js("$('mapProofSize').textContent") and js("$('mapProofImage').src.startsWith('data:image/jpeg;')")
                js("$('mapExportProof').close();document.querySelector('[data-export=clipboard]').click()")
                wait(lambda:js("$('mapExportStatus').textContent.includes('已复制')"))
                report["crop_watermark_preview"]=True
                assert js("""(()=>{const b=document.querySelector('#mapLightbox [data-map-step="1"]'),r=b.getBoundingClientRect();
                    return b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));})()"""), js("""(()=>{
                    const b=document.querySelector('#mapLightbox [data-map-step="1"]'),r=b.getBoundingClientRect();
                    return [r.toJSON(),document.elementFromPoint(r.x+r.width/2,r.y+r.height/2)?.outerHTML.slice(0,200),$('mapLightbox').getBoundingClientRect().toJSON()];})()""")
                pointer('#mapLightbox [data-map-step="1"]')
                wait(lambda:js("atlas.lightboxId")==ids[2])
                assert js("$('mapEditTools').hidden && atlas.editor.box===null && !$('mapMarkLocation').checked")
                protocol("Input.dispatchKeyEvent",dict(type="keyDown",key="ArrowLeft",code="ArrowLeft",windowsVirtualKeyCode=37))
                protocol("Input.dispatchKeyEvent",dict(type="keyUp",key="ArrowLeft",code="ArrowLeft",windowsVirtualKeyCode=37))
                wait(lambda:js("atlas.lightboxId")==ids[1])
                js("$('mapGroupStrip').lastElementChild.click()")
                wait(lambda:js("atlas.lightboxId")==ids[-1])
                assert js("document.querySelector('#mapLightbox [data-map-step=\"1\"]').disabled")
                js("$('mapLightbox').close()")
                wait(lambda:not js("$('mapLightbox').open"))
                x,y=center(cluster)
                protocol("Input.dispatchMouseEvent",dict(type="mousePressed",x=x,y=y,button="left",buttons=1,clickCount=1))
                protocol("Input.dispatchMouseEvent",dict(type="mouseMoved",x=x+18,y=y,buttons=1))
                time.sleep(.65)
                protocol("Input.dispatchMouseEvent",dict(type="mouseReleased",x=x+18,y=y,button="left",clickCount=1))
                assert not js("$('mapLightbox').open"), "Map dragging should cancel the hold"
                report["overlapping_group_paging_and_hold"]=True
                for index,selector in enumerate((".map-film-item.active [data-map-photo]",cluster)):
                    pointer(selector,2)
                    wait(lambda:js("!!atlas.largeViewer?.image && $('mapLightbox').open"))
                    scale=js("atlas.largeViewer.scale")
                    xy=js("(()=>{const r=$('mapLargeCanvas').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()")
                    protocol("Input.dispatchMouseEvent",dict(type="mouseWheel",x=xy[0],y=xy[1],deltaX=0,deltaY=-160))
                    wait(lambda:js("atlas.largeViewer.scale")>scale)
                    if index==0:
                        verify_display()
                    js("$('mapLightbox').close()")
                    wait(lambda:not js("atlas.largeViewer.image!==null"))
                report["marker_and_filmstrip_double_click_and_wheel"]=True
                js("document.querySelector('[data-page=birds]').click()")
                wait(lambda:js("page==='birds'"))
                bulk="document.querySelector('.upload-controls details')"
                assert js("!"+bulk+".open&&document.querySelector('[data-action=prepare]').offsetWidth>0")
                pointer('.upload-controls summary')
                assert js(bulk+".open&&$('checkDetected').getBoundingClientRect().height>0")
                js("$('workspaceToolsButton').click()")
                wait(lambda:js("$('workspaceTools').open"))
                assert js("!$('syncLightroom').closest('details').open&&$('backupRecords').offsetWidth>0")
                js("$('syncLightroom').closest('details').querySelector('summary').click()")
                assert js("$('syncLightroom').getBoundingClientRect().height>0")
                js("$('workspaceTools').close()")
                report["compact_menus"]=True
                for expected in ("collapse","expand"):
                    js("focusButton.click()")
                    wait(lambda:js(f"focusButton.firstElementChild.isEqualNode(new DOMParser().parseFromString(icon('{expected}'),'text/html').querySelector('svg'))"))
                report["bird_focus_icons"]=True
                assert backend.session_log.path.is_file()
                report["passed"]=True
            except Exception:
                report["error"]=traceback.format_exc()
                report["map_diagnostics"]=js("({zoom:atlas.map?.getZoom(),size:atlas.map?.getSize(),bounds:atlas.map?.getBounds(),toolbar:$('mapLibraryScope').parentElement.getBoundingClientRect().toJSON()})")
                screenshot=protocol('Page.captureScreenshot',{'format':'png'})
                (output/'library_ui_failure.png').write_bytes(base64.b64decode(screenshot['data']))
            finally:
                window.destroy()
        webview.start(check,gui="edgechromium",private_mode=True)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    if not report.get("passed"):raise SystemExit(1)


if __name__=="__main__":
    main()
