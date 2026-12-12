"""Check actual local LR renditions through the native WebView2 UI, with cloud blocked."""
import base64,json,sys,time,traceback
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import desktop_app,desktop_backend,webview,requests

def main():
    photos=Path(sys.argv[1]).resolve();output=Path(sys.argv[2]).resolve();output.mkdir(parents=True,exist_ok=True)
    def forbidden(*a,**kw):raise AssertionError('Live network disabled')
    requests.Session.request=forbidden
    backend=desktop_backend.DesktopBackend(library_path=output/'ui-libraries.sqlite3')
    bridge=desktop_app.Bridge(backend)
    window=webview.create_window('羽迹 · Lightroom 编辑版验证',html='<p>Loading</p>',js_api=bridge,width=1440,height=900)
    bridge._window=window;window.events.loaded+=bridge.load_frontend;window.events.closed+=backend.close
    report={}
    def checks():
        from System import Action
        js=window.evaluate_js
        def wait(condition):
            deadline=time.monotonic()+45
            while time.monotonic()<deadline:
                if condition():return
                time.sleep(.1)
            raise AssertionError('UI timeout: '+str(js("document.body.innerText.slice(-800)")))
        try:
            wait(lambda:bridge._ui_ready)
            backend.set_folder(photos)
            wait(lambda:js('!!state?.groups.length&&!state.job.busy'))
            js("$('mapOnline').checked=false;go('map')")
            wait(lambda:js("page==='map'&&!!atlas.map"))
            js('atlas.select(state.groups[0].id)')
            wait(lambda:js("!!$('mapVersion')&&!!atlas.detailViewer?.image"))
            assert js("$('mapVersion').options.length")==2
            js('atlas.openPhoto(state.groups[0].id)')
            wait(lambda:js("!!atlas.largeViewer?.image&&$('mapLightbox').open"))
            edited=js('[atlas.largeViewer.meta.width,atlas.largeViewer.meta.height]')
            js("$('mapLightbox').close();$('mapVersion').value='';$('mapVersion').dispatchEvent(new Event('change'))")
            wait(lambda:js('!!atlas.detailViewer?.image'))
            js('atlas.openPhoto(state.groups[0].id)')
            wait(lambda:js("!!atlas.largeViewer?.image&&$('mapLightbox').open"))
            original=js('[atlas.largeViewer.meta.width,atlas.largeViewer.meta.height]')
            assert edited[0]<original[0] and edited[1]<original[1],(edited,original)
            js("$('mapLightbox').close();$('mapVersion').selectedIndex=1;$('mapVersion').dispatchEvent(new Event('change'))")
            wait(lambda:js('!!atlas.detailViewer?.image'))
            js('atlas.openPhoto(state.groups[0].id)')
            wait(lambda:js("!!atlas.largeViewer?.image&&$('mapLightbox').open"))
            assert js('[atlas.largeViewer.meta.width,atlas.largeViewer.meta.height]')==edited
            js("window.savedAnnotations={labels:state.groups[0].labels,targets:state.groups[0].targets};state.groups[0].labels=[];state.groups[0].targets=[{manual:['白鹭']}];atlas.editor.setActive(true)")
            assert js("$('mapMarkSpecies').disabled"), 'Original-frame species must not label an LR crop'
            js("state.groups[0].labels=['白鹭'];atlas.editor.setActive(true)")
            assert not js("$('mapMarkSpecies').disabled"), 'Photo-level names should remain available'
            js("Object.assign(state.groups[0],savedAnnotations);atlas.editor.setActive(false)")
            js("$('mapEditToggle').click();$('mapCropRatio').value='1';$('mapCropRatio').dispatchEvent(new Event('change'));atlas.editor.setBox(atlas.largeViewer.constrainCrop([0,0,1,1]));document.querySelector('[data-export=preview]').click()")
            wait(lambda:js("$('mapExportProof').open&&$('mapProofImage').complete"))
            proof=js("$('mapProofSize').textContent");assert len(set(proof.split(' 像素')[0].split(' × ')))==1,proof
            task=[]
            window.native.Invoke(Action(lambda:task.append(window.native.webview.CoreWebView2.CallDevToolsProtocolMethodAsync('Page.captureScreenshot','{"format":"png"}'))))
            assert task[0].Wait(10000)
            (output/'edited_export.png').write_bytes(base64.b64decode(json.loads(task[0].Result)['data']))
            report.update(edited_size=edited,original_size=original,square_export=proof,version_switch=True,
                          edited_watermark_uses_photo_labels=True,passed=True)
        except Exception:report['error']=traceback.format_exc()
        finally:
            (output/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            window.destroy()
    webview.start(checks,gui='edgechromium',private_mode=True)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if not report.get('passed'):raise SystemExit(1)

if __name__=='__main__':main()
