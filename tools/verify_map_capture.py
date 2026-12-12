"""Exercise both map screenshot buttons in WebView2 with local fixture tiles."""
import base64
from contextlib import contextmanager
from io import BytesIO
import json
from pathlib import Path
import sys
import tempfile
import time
import traceback

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from PIL import Image
from desktop_app import Bridge, DesktopBackend
import webview


@contextmanager
def webview_test_directory():
    directory = tempfile.TemporaryDirectory()
    try:
        yield directory.name
    finally:
        # WebView2 can retain its profile lock briefly after the last window closes.
        for attempt in range(40):
            try:
                directory.cleanup()
                break
            except PermissionError:
                if attempt == 39:
                    raise
                time.sleep(.25)


def main():
    with webview_test_directory() as tmp:
        root = Path(tmp)
        photos = root / 'photos'
        photos.mkdir()
        from PIL.TiffImagePlugin import IFDRational
        for name, minutes in [('near-a', 0), ('near-b', 0), ('east', 8)]:
            exif=Image.Exif()
            exif[34853]={1:'N',2:tuple(map(IFDRational,(30,0,0))),
                         3:'E',4:tuple(map(IFDRational,(110,minutes,0)))}
            Image.new('RGB',(128,96),'#ee10be').save(photos/(name+'.jpg'),exif=exif)
        Image.new('RGB',(128,96),'white').save(photos/'unlocated.jpg')
        route = root / 'route.gpx'
        route.write_text('<gpx creator="GPS工具箱"><trk><desc>线路开始时间：2026-11-22 07:18:14,'
                         '结束时间：2026-11-22 07:19:03,长度：42.0m。</desc><trkseg>'
                         '<trkpt lat="30" lon="110"><ele>120</ele><time>2026-11-21T23:18:57Z</time></trkpt>'
                         '<trkpt lat="30.0001" lon="110"><ele>138</ele><time>2026-11-21T23:19:03Z</time></trkpt>'
                         '</trkseg></trk></gpx>', encoding='utf-8')
        backend = DesktopBackend(library_path=root/'library.sqlite3')
        with BytesIO() as buffer:
            satellite=Image.new('RGB',(256,256),'#436b79')
            satellite.paste('#507788',(8,8,18,248))
            satellite.save(buffer,'PNG')
            tile = 'data:image/png;base64,' + base64.b64encode(buffer.getvalue()).decode('ascii')
        with BytesIO() as buffer:
            terrain=Image.new('RGB',(256,256))
            terrain.putdata([(128,x//2+y//4,0) for y in range(256) for x in range(256)])
            terrain.save(buffer,'PNG')
            dem='data:image/png;base64,'+base64.b64encode(buffer.getvalue()).decode('ascii')
        requests=[]
        def test_tile(z,x,y,provider):
            requests.append((provider,z,x,y))
            return dict(labels=[[0,'测试地名',.5,.5]]) if provider=='labels' else dict(url=dem if provider=='terrain' else tile)
        backend.map_tile = test_tile
        bridge = Bridge(backend)
        window = webview.create_window('羽迹 · 地图截图验证', html='<p>Loading</p>', js_api=bridge, width=1350, height=850)
        bridge._window = window
        window.events.loaded += bridge.load_frontend
        window.events.closed += backend.close
        errors = []

        def checks():
            js = window.evaluate_js
            def wait(expression):
                limit = time.monotonic() + 25
                while time.monotonic() < limit:
                    if js(expression):
                        return
                    time.sleep(.12)
                raise AssertionError(expression + ' / ' + str(js("document.body.innerText.slice(-900)")))
            try:
                wait("typeof state!=='undefined'&&state!==null")
                backend.set_folder(photos, additional_tracks=(str(route),))
                wait("!!state.folder&&!state.job.busy")
                js("go('map')")
                wait("!!atlas.map&&atlas.shownRoutes?.length===1")
                js("$('mapBasemap').value='satellite';atlas.toggleTiles();atlas.map.setView([30,110],15)")
                wait("!atlas.tiles.isLoading()&&!atlas.labels.tiles.isLoading()&&Object.values(atlas.labels.tiles._tiles).some(t=>t.el.anchors?.length)")
                assert js("state.config.stationary_m") == 20
                for engine in ('maplibre','compat','software'):
                    print('Checking terrain renderer',engine,flush=True)
                    if engine!='maplibre':
                        js("window.savedGetContext=HTMLCanvasElement.prototype.getContext;HTMLCanvasElement.prototype.getContext=function(type,...args){return type==='webgl2'||(window.forceSoftware&&type==='webgl')?null:window.savedGetContext.call(this,type,...args)}")
                    js("window.forceSoftware="+json.dumps(engine=='software'))
                    js("$('mapTerrain').click()")
                    wait("$('terrainStatus').textContent.includes('实景地形')&&$('terrainView').open")
                    wait("document.querySelector('#terrainPhotos button img')?.naturalWidth>0")
                    assert js("$('terrainPhotos').childElementCount===1&&$('terrainPhotos').firstChild.pin.count===2")
                    js("$('terrainPhotos').firstChild.click()")
                    wait("$('mapLightbox').open&&atlas.album.length===2&&!!atlas.largeViewer?.image")
                    js("atlas.stepPhoto(1)")
                    wait("atlas.lightboxId===atlas.album[1]")
                    js("$('mapLightbox').close()")
                    if engine=='maplibre':
                        assert js("!!$('terrainNative').terrainMap&&$('terrainMode').value==='ground'")
                        js("window.testMap=$('terrainNative').terrainMap;window.beforeCenter=testMap.getCenter().lng;testMap.panBy([80,0],{duration:0});true")
                        wait("testMap.getCenter().lng!==beforeCenter")
                        js("$('terrainMode').value='gpx';$('terrainMode').dispatchEvent(new Event('change'))")
                        wait("testMap.getLayoutProperty('trail-line','visibility')==='none'")
                    else:
                        assert js("!$('terrainNative').terrainMap")
                        js("window.firstTerrain=$('terrainSurface').toDataURL()")
                        js("$('terrainStage').dispatchEvent(new KeyboardEvent('keydown',{key:'ArrowRight'}))")
                        wait("$('terrainSurface').toDataURL()!==window.firstTerrain")
                    assert js("$('terrainStatus').textContent.includes('120–138')")
                    if engine=='compat':
                        from System import Action
                        def mouse(kind,x,y,button='none',buttons=0,**extra):
                            tasks=[]
                            payload=dict(type=kind,x=x,y=y,button=button,buttons=buttons,**extra)
                            if kind in ('mousePressed','mouseReleased'):
                                payload['clickCount']=1
                            window.native.Invoke(Action(lambda:tasks.append(window.native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(
                                'Input.dispatchMouseEvent',json.dumps(payload)))))
                            tasks[0].GetAwaiter().GetResult()
                        x,y,w,h=js("(()=>{const r=$('terrainStage').getBoundingClientRect();return [r.x,r.y,r.width,r.height]})()")
                        cy=y+h/2
                        mx,my=js("(()=>{const r=$('terrainPhotos').firstChild.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()")
                        assert js(f"!!document.elementFromPoint({mx},{my}).closest('.terrain-photo')")
                        js("""window.pinEvents=[];for(const type of ['pointerdown','pointerup','click']){
                            $('terrainStage').addEventListener(type,e=>window.pinEvents.push([type,e.target.tagName,e.target.closest('button')?.title]),{capture:true,once:true})}""")
                        mouse('mousePressed',mx,my,'left',1)
                        mouse('mouseReleased',mx,my,'left')
                        if not js("$('mapLightbox').open"):
                            raise AssertionError('WebView pointer events: '+str(js('window.pinEvents')))
                        wait("!!atlas.largeViewer?.image")
                        js("$('mapLightbox').close()")
                        mouse('mousePressed',mx,my,'left',1)
                        mouse('mouseMoved',mx+45,my,'left',1)
                        mouse('mouseReleased',mx+45,my,'left')
                        assert not js("$('mapLightbox').open")
                        original_x=js("Math.floor(atlas.map.project(atlas.map.getCenter(),15).x/256)")
                        for _ in range(4):
                            mouse('mousePressed',x+w*.85,cy,'left',1)
                            mouse('mouseMoved',x+w*.15,cy,'left',1)
                            mouse('mouseReleased',x+w*.15,cy,'left')
                        wait("!$('terrainStatus').textContent.includes('GPX')&&!$('terrainStatus').textContent.includes('载入')")
                        limit=time.monotonic()+15
                        while not all(any(k==provider and level==z and tx>original_x//(2**(15-z))+extra
                                          for k,level,tx,ty in requests)
                                      for provider,z,extra in [('satellite',15,8),('terrain',13,1),('labels',14,3)]):
                            if time.monotonic()>limit:raise AssertionError('Missing tiles beyond the original viewport')
                            time.sleep(.1)
                        sample = """(()=>{const c=document.createElement('canvas');c.width=c.height=64;
                            c.getContext('2d').drawImage($('terrainSurface'),0,0,64,64);return c.toDataURL()})()"""
                        before_orbit = js(sample)
                        mouse('mousePressed',x+w*.5,cy,'right',2)
                        mouse('mouseMoved',x+w*.72,cy+h*.12,'right',2)
                        mouse('mouseReleased',x+w*.72,cy+h*.12,'right')
                        wait(sample + ' !== ' + json.dumps(before_orbit))
                        for _ in range(4):
                            mouse('mouseWheel',x+w*.55,cy,deltaX=0,deltaY=-120)
                        limit=time.monotonic()+15
                        while not any(provider=='satellite' and level==16 for provider,level,_,_ in requests):
                            if time.monotonic()>limit:raise AssertionError('Wheel zoom did not load level 16 imagery')
                            time.sleep(.1)
                        wait("!$('terrainStatus').textContent.includes('载入')")
                        wait("""(()=>{const c=document.createElement('canvas');c.width=c.height=32;
                            const ctx=c.getContext('2d');ctx.drawImage($('terrainSurface'),0,0,32,32);
                            const data=ctx.getImageData(0,0,32,32).data;
                            return [2,16,29].every(y=>[2,16,29].every(x=>{const i=(y*32+x)*4;
                              return data[i+3]===255&&data[i+2]>data[i+1]&&data[i+1]>data[i]}));})()""")
                        js("$('terrainReset').click()")
                        wait("$('terrainStatus').textContent.includes('120–138')")
                    js("$('terrainCapture').click()")
                    wait("$('routePrint').open&&$('routeProof').width>100")
                    assert js("""(()=>{const c=$('routeProof'),d=c.getContext('2d').getImageData(0,0,c.width,c.height).data;
                        let n=0;for(let i=0;i<d.length;i+=4)if(d[i]>210&&d[i+1]<55&&d[i+2]>155)n++;return n>500})()""")
                    js("$('routePrint').close();$('terrainClose').click()")
                    wait("!$('terrainView').open")
                    if engine!='maplibre':
                        js("HTMLCanvasElement.prototype.getContext=window.savedGetContext")
                fetch_tile = backend.map_tile
                backend.map_tile = lambda z,x,y,provider: (dict(url=None,error='test offline') if provider=='terrain'
                                                          else fetch_tile(z,x,y,provider))
                js("$('mapTerrain').click()")
                wait("$('terrainView').open&&$('terrainStatus').textContent.includes('地形不可用')")
                assert js("$('terrainStatus').textContent.includes('120–138')")
                js("$('terrainClose').click()")
                backend.map_tile = fetch_tile
                js("$('mapCapture').click()")
                wait("$('routePrint').open")
                assert js("routeCaption(atlas.shownRoutes).times")== '07:18  —  07:19'
                assert js("routeCaption(atlas.shownRoutes).meters")==42
                raw = js("(()=>{const c=$('routeProof');return [c.width,c.height]})()")
                if len(sys.argv)>1:
                    out = Path(sys.argv[1])
                    out.mkdir(parents=True, exist_ok=True)
                    from System import Action
                    tasks = []
                    window.native.Invoke(Action(lambda:tasks.append(window.native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync(
                        "Page.captureScreenshot", '{"format":"png"}'))))
                    (out/'map-dialog.png').write_bytes(base64.b64decode(json.loads(str(tasks[0].Result))['data']))
                js("$('routeInk').value='ink';$('routeInk').onchange()")
                target = root/'sample.png'
                window.create_file_dialog = lambda *a, **kw: (str(target),)
                js("$('routeSave').click()")
                wait("!$('routeSave').disabled&&$('routePrintInfo').textContent.includes('.png')")
                with Image.open(target) as image:
                    assert list(image.size)==raw
                    colors = image.convert('RGB').getcolors(image.width*image.height)
                    assert sum(n for n,c in colors if c==(67,107,121)) > image.width*image.height*.1
                    saved_ink=image.convert('RGB')
                js("$('routeInk').value='none';$('routeInk').onchange()")
                assert js("[$('routeProof').width,$('routeProof').height]")==raw
                from PIL import ImageChops
                def proof_image():
                    data=base64.b64decode(js("$('routeProof').toDataURL().split(',')[1]"))
                    with Image.open(BytesIO(data)) as im:
                        return im.convert('RGB')
                plain=proof_image()
                dark_box=ImageChops.difference(saved_ink,plain).getbbox()
                assert dark_box and (dark_box[2]-dark_box[0])*(dark_box[3]-dark_box[1])<plain.width*plain.height*.18
                js("$('routeInk').value='paper';$('routeInk').onchange()")
                light=proof_image()
                assert light.size==plain.size and ImageChops.difference(light,plain).getbbox()
                assert ImageChops.difference(light,saved_ink).getbbox()
                assert light.getpixel((0,0))==plain.getpixel((0,0))==saved_ink.getpixel((0,0))
                def adjust(control, value, event='input'):
                    js(f"$('{control}').value='{value}';$('{control}').dispatchEvent(new Event('{event}'))")
                assert not js("$('routeAdjust').open")
                js("$('routeAdjust').querySelector('summary').click()")
                assert js("$('routeAdjust').open&&$('routeSize').offsetWidth>0")
                adjust('routeInk','ink','change')
                adjust('routeSize',140)
                enlarged=ImageChops.difference(proof_image(),plain).getbbox()
                assert enlarged[2]-enlarged[0] > (dark_box[2]-dark_box[0])*1.35
                left,top,w,h=js("(()=>{const r=$('routeProof').getBoundingClientRect();return [r.left,r.top,r.width,r.height]})()")
                scale=min(w/plain.width,h/plain.height)
                def screen(x,y):
                    return left+(w-plain.width*scale)/2+x*scale,top+(h-plain.height*scale)/2+y*scale
                dest=(plain.width//2,plain.height//3)
                mouse('mousePressed',*screen((enlarged[0]+enlarged[2])/2,(enlarged[1]+enlarged[3])/2),'left',1)
                mouse('mouseMoved',*screen(*dest),'left',1)
                mouse('mouseReleased',*screen(*dest),'left')
                moved=ImageChops.difference(proof_image(),plain).getbbox()
                assert abs((moved[0]+moved[2])/2-dest[0])<3 and abs((moved[1]+moved[3])/2-dest[1])<3
                adjust('routeOpacity',0)
                assert ImageChops.difference(proof_image(),plain).getbbox() is None
                adjust('routeOpacity',55)
                target=root/'edited.png'
                js("$('routeSave').click()")
                wait("!$('routeSave').disabled&&$('routePrintInfo').textContent.includes('edited.png')")
                edited=proof_image()
                with Image.open(target) as image:
                    assert ImageChops.difference(image.convert('RGB'),edited).getbbox() is None
                copied=[]
                bridge._copy_picture=lambda picture:copied.append(picture.convert('RGB'))
                js("$('routeCopy').click()")
                wait("!$('routeCopy').disabled&&$('routePrintInfo').textContent.includes('已复制')")
                assert ImageChops.difference(copied[0],edited).getbbox() is None
                adjust('routeCreditMode','caption','change')
                assert not js("$('routeCreditNote').hidden")
                credit_box=ImageChops.difference(edited,proof_image()).getbbox()
                assert credit_box and credit_box[1]>plain.height*.75
                caption=[]
                bridge._copy_text=lambda value:caption.append(value)
                js("$('routeCreditCopy').click()")
                wait("$('routePrintInfo').textContent.includes('署名已复制')")
                assert caption==[js("$('routeCreditText').textContent")]
                adjust('routeCreditMode','image','change')
                js("$('routeReset').click()")
                assert ImageChops.difference(proof_image(),saved_ink).getbbox() is None
                adjust('routeSize',140)
                adjust('routeOpacity',55)
                js("$('routePrint').close()")
                wait("$('routeProof').width===1")
                js("$('mapCapture').click()")
                wait("$('routePrint').open")
                assert js("[$('routeSize').value,$('routeOpacity').value]")==['140','55']
                js("$('routeReset').click()")
                assert js("[$('routeSize').value,$('routeOpacity').value]")==['100','100']
                js("$('routePrint').close();$('mapSearch').value='near-a';$('mapSearch').dispatchEvent(new Event('input'));$('mapTerrain').click()")
                wait("$('terrainPhotos').childElementCount===1&&$('terrainPhotos').firstChild.pin.name.includes('near-a')")
                assert js("$('terrainPhotos').firstChild.pin.count===1&&$('terrainPhotos').firstChild.lastElementChild.hidden")
                js("$('terrainClose').click();$('mapSearch').value='';$('mapSearch').dispatchEvent(new Event('input'));$('mapLibraryScope').value='all';$('mapLibraryScope').dispatchEvent(new Event('change'))")
                wait("libraryMap.result?.located>=3&&!libraryMap.fitting")
                js("atlas.map.setView([30,110],15,{animate:false});$('mapTerrain').click()")
                wait("$('terrainPhotos').firstChild?.pin.count===2&&$('terrainPhotos').firstChild.querySelector('img').naturalWidth>0")
                js("$('terrainNative').terrainMap.panBy([3120,0],{duration:0});true")
                wait("$('terrainPhotos').childElementCount===1&&$('terrainPhotos').firstChild.pin.name.includes('east')")
                js("$('terrainPhotos').firstChild.click()")
                wait("$('mapLightbox').open&&$('mapLightboxTitle').textContent.includes('east')&&!!atlas.largeViewer?.image")
                js("$('mapLightbox').close();$('terrainClose').click();go('gps');document.querySelector('[data-gps-tab=tracks]').click()")
                wait("trackMap.visible()&&trackMap.shownRoutes?.length===1")
                js("$('speed').value='mixed';$('stationary').value='8';configure()")
                wait("state.config.mixed_travel&&state.config.stationary_m===8&&!state.job.busy&&trackMap.shownRoutes?.length===1")
                js("trackMap.map.getContainer().scrollIntoView({block:'center',behavior:'instant'})")
                wait("(()=>{const r=trackMap.map.getContainer().getBoundingClientRect();return trackMap.visible()&&Math.min(innerHeight,r.bottom)-Math.max(0,r.top)>=60})()")
                js("""window.trackLegend=trackMap.map.getContainer().querySelector('.motion-legend');
                    window.trackRpc=trackMap.api.rpc.bind(trackMap.api);
                    trackMap.api.rpc=(name,...args)=>{
                        if(name==='map_capture')window.legendDuringCapture=getComputedStyle(trackLegend).display;
                        return trackRpc(name,...args);
                    }""")
                assert js("trackLegend.textContent.length>0&&trackLegend.offsetWidth>0")
                js("$('trackCapture').click()")
                wait("$('routePrint').open&&$('routeProof').width>100")
                assert js("window.legendDuringCapture==='none'&&trackLegend.offsetWidth>0")
                print('PASS: current/indexed 3D thumbnails, cluster gallery, pointer click and drag, thumbnail pixels in export, DEM, navigation and route watermark',raw)
            except Exception:
                errors.append(traceback.format_exc())
            finally:
                window.destroy()
        webview.start(checks, gui='edgechromium', private_mode=True, storage_path=str(root/'webview'))
        if errors:
            raise AssertionError(errors[0])


if __name__ == '__main__':
    main()
