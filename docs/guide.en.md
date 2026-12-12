# From a morning walk to a labeled bird photo

[English overview](../README.en.md) · [中文图解](guide.zh.md)

The app uses Simplified Chinese. Match the numbers in each screenshot to the steps below. The example uses a simulated 30-minute walk and copies of one AI-generated kingfisher image. No image was submitted to an identification service.

**No GPX?** Choose your folder in step 1, then go to step 3. You can label birds without a location.

## Record your walk and export a GPX file

Before taking photos, check the date and time on your camera and start recording your track on the phone. Stop and save it at the end. Choose **your own recording from that outing**. A planned route or someone else’s track cannot tell you where you were when you took a photo.

### GPS 工具箱 (GPS Toolbox)

1. Look under **线路追踪** (Track recording) for saved tracks. Open the recording for the day.
2. Check the track details or the More menu for **导出** (Export) or **分享** (Share). Choose **GPX** and save the file on your phone. If you see a picture of the route, go back and look for a file export.
3. The [Android listing](https://m.app.mi.com/details?id=com.leduoworks.gpstoolbox) confirms GPX export. Menu names vary, so use these as navigation hints. ShutterTail has been tested with a GPX file recorded by this app.

### 两步路 (2bulu)

1. Open **我的** (Me) and find the recording in your tracks. Open it and tap **分享** (Share) at the top right.
2. Choose **轨迹文件** (Track file), select **GPX**, then save the file or send it to your own computer using the phone’s share menu. A shared link alone won’t work.
3. If the web version does not offer GPX, try the mobile app. [Supported formats](https://www.2bulu.com/community/gotohuatinfo.htm?id=BPCP9YZtbLFciwa7gLKT7g%3D%3D) · [Sharing example](https://www.2bulu.com/community/gotohuatinfo.htm?id=uo6VZkUeLZVbSs4wTme4Ww%3D%3D)

### 奥维互动地图 (Ovital)

1. Save the track in Favorites. On the phone, open **收藏 → 菜单 → 导入导出 → 导出对象** (Favorites → Menu → Import/export → Export objects).
2. Select just that track and confirm. Set **文件类型** (File type) to **GPX** and tap **保存到文件** (Save to file). Keep the track point times intact.
3. [Ovital’s plan table](https://www.ovital.com/135224-2/) lists GPX export for VIP and SVIP. If it is unavailable, consider recording your next outing with a GPX-capable app. [Export menu](https://www.ovital.com/147202/) · [Track timestamps](https://www.ovital.com/147624/)

### Transfer and check the file

Use USB or a private file transfer to copy the `.gpx` file to Windows. Make sure it is a file rather than a link, screenshot or `.gpx.txt` document. The 2bulu and Ovital instructions are based on published information. We have not tested exports from those apps directly.

When you add the file, inspect **轨迹详情** (Track details). Check the points, start time and end time. [Download the simulated example GPX](Lake-Walk.gpx) to see the expected format. Its times will not match your own outing. KML, KMZ, FIT and TCX files need to be exported again as GPX or converted with the original point timestamps preserved. Renaming a file does not convert it.

## 1. Choose a folder

![Choose a folder, a task and a theme](images/start.png)

1. **选择文件夹** opens a photo folder, including subfolders. Start with copies of a few images.
2. **轨迹定位** adds GPS, **鸟种识别** lets you label birds and **定位与识别** takes you through both.
3. Choose a theme. The app remembers it.

## 2. Match times before writing locations

GPX 1.0 and 1.1 tracks need coordinates and a timestamp with a time zone on each usable track point, such as `2026-05-16T07:05:30+08:00`. A start time alone cannot locate a photo. Missing elevation stays blank. See [tested formats and cameras](compatibility.md).

**Back up originals first.** Each time you open a library, **GPS 写入范围** resets to JPEG only. Changing it requires a fresh preview.

| Choice | What changes in a JPEG + RAW pair |
| --- | --- |
| 仅 JPEG | Only the JPEG |
| JPEG 和 RAW | Both files, matched and checked separately |
| 仅 RAW | Only the RAW file |

The confirmation lists file counts for the entire folder, including subfolders and rows hidden by filters. Test RAW copies in your usual editor first. Check skipped or failed rows before continuing. Undo removes the added GPS fields. It does not guarantee a byte-for-byte restore.

![Matching a photo to a track point two seconds earlier](images/match.png)

1. **添加轨迹** adds one or more GPX files. Set **照片时区** to the time zone used by your camera. The screenshot shows Beijing time (UTC+8). Use the offset in effect on the day of the shoot, including daylight saving time where applicable.
2. **预览匹配结果** previews the results. Here, four of ten files already have GPS. The other six have matches. Previewing leaves the originals untouched.
3. Select a row. A photo taken at 07:05:32 matches a point recorded at 07:05:30. Check the two-second difference and the location.
4. **Back up your files first.** **写入原照片** writes GPS directly into matched files that lack it. Stop at the preview if you only want to check the results.

**Wrong time?** Check the date and time zone first. Under **时间与匹配精度** (Time and matching), enter 30 in **相机时间偏快** if the camera was 30 seconds fast, or -30 if it was slow.

**Long stops?** If the nearest point exceeds the default 60-second limit, the app checks the points on either side of the shutter time. If they belong to one continuous segment and are within 20 metres of each other, it can use the closer one in time. This helps during tripod sessions. An out-and-back walk can also end near its starting point, so review the result. Set **停留点最大间距** to 0 to disable this fallback.

**No matches?** Look for `trkpt` elements with coordinates and `time` inside a `trkseg`. Waypoints, a route outline or a single start time are insufficient. Make sure your photo retains the original capture time. For RAW-only shoots, the default scope skips every file. Test copies with **仅 RAW** and preview again. If validation fails, export a JPEG with its original capture time and geotag that copy.

## 3. Label individual birds

The first time you click **本地识别**, confirm the download of YOLOX-S (about 36 MB) from the official GitHub release. No photo is sent. After verification, the model stays in `%LOCALAPPDATA%\ShutterTail\models` for offline use. You can also get `yolox_s.onnx` from the [official release](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0) and place it in a `models` folder beside the EXE. See [model terms and checksum](../models/README.md).

![Local detection, a manual box and the optional upload button](images/birds.png)

1. **本地识别** scans the current folder for likely birds. You can also draw a box and drag its handles to refine it.
2. Select the box, enter a name under **人工标注** and click **添加到鸟框**. Draw a separate box for each bird. **返回照片级标注** returns to whole-photo labels.
3. **上传识别** requests optional Dongniao suggestions. Clicking a row opens the photo. Check the boxes next to the photos you want to submit to enable **上传识别**. Review the list and quota before confirming. Never submit an image you do not want a third party to see.

Local detection finds birds, but you supply or confirm their names. The settings button at the top right can save a Dongniao API key in Windows Credential Manager. Manual labels require no key.

## 4. Find a shot on the map

![The four photos with existing GPS shown on the recorded route](images/map.png)

1. Search by species or filename in the current folder or across all libraries.
2. **筛选** opens filters. **未上图** shows photos without coordinates. Only four groups appear here because we stopped at the preview.
3. **图层与选项** controls the basemap, tracks and thumbnail clustering. Try **尽量分开** to spread out nearby photos.
4. Select a marker and click **查看大图** (View large). Click a count badge or press and hold a group to browse nearby shots.

**3D view.** Enable **在线底图** (Online map), choose **卫星影像** (Satellite) and click **三维视角**. Drag to pan, right-drag or Shift-drag to rotate and tilt, and scroll to zoom. The route follows terrain by default. You can switch to recorded GPX elevation. Height measurements can disagree with the terrain. Online tiles reveal the area you view to the provider.

![Filters, smart albums and the observation summary](images/filter.png)

1. Choose a category and date. **包含 AI 候选** includes unconfirmed suggestions.
2. Expand **高级筛选与相册** for favorites, ratings and review status.
3. **保存筛选** creates a smart album that reruns the search without duplicating photos.
4. **观察记录汇总** exports a CSV or JSON summary. It counts photo groups. Ten shots of one bird don’t mean ten birds.

## 5. Share a photo or route

![Crop handles and optional species and location watermarks](images/export.png)

1. Click **裁切与导出** (Crop and export). The button changes to **结束编辑** while editing.
2. Pick an aspect ratio and drag out the crop.
3. Check **鸟种水印** for a species label. Keep **位置水印** off to withhold coordinates. Click **效果预览** to inspect the result.
4. **另存 JPEG** creates a new file. **复制图片** copies the picture instead.

![Preview with a species label and no location watermark](images/proof.png)

![Choosing a track for a map screenshot](images/route.png)

1. Open **轨迹详情** (Track details) under **轨迹定位**.
2. Select a track and frame the area.
3. Click **地图截图** (Map screenshot).

![Moving and resizing the date, time and distance watermark](images/watermark.png)

1. Drag the watermark directly on the map.
2. Expand **调整与署名** to change size and opacity.
3. Click **保存 PNG** or copy the picture. Keep attribution when sharing online maps. If you choose a separate caption, publish it with the map.

## 6. Back up records and use Lightroom Classic

![Library tools for refresh, record backups, GPS undo and Lightroom](images/tools.png)

- **照片库工具 → 备份记录** keeps up to five snapshots. When moving your library, copy your originals, `ShutterTrail.birds.sqlite3`, `.shuttertail-record-backups` and any `.shuttertail-lightroom` folder together.
- **撤销定位** removes recorded GPS additions. External changes can prevent undo, so keep an independent backup.
- Export the plug-in from **照片库工具 → Lightroom Classic**. Add the `.lrplugin` folder in Lightroom Classic’s Plug-in Manager. Select the edited photos and run the sync command under File → Plug-in Extras. ShutterTail picks up the rendered JPEGs. Run the command again after further edits.
