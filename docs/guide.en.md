# ShutterTail user guide

[Project home](../README.en.md) · [中文](guide.zh.md) · [Windows downloads](https://github.com/booknary/ShutterTail/releases/latest)

Windows x64 · 2026.12.26.1

**Video tutorial · 10 min 56 sec · Mandarin audio and Chinese captions**

https://github.com/user-attachments/assets/3183ea8b-c2df-46ac-98d8-345e967d3388

[Download the 1080p video](https://github.com/booknary/ShutterTail/releases/download/v2026.12.26.1/ShutterTail-Tutorial-zh.mp4) · [Chinese subtitles](https://github.com/booknary/ShutterTail/releases/download/v2026.12.26.1/ShutterTail-Tutorial-zh.srt) · [Practice pack](https://github.com/booknary/ShutterTail/releases/download/v2026.12.26.1/Lake-Birds.zip)

<details>
<summary>Video chapter timestamps</summary>

- 00:00  Meet the practice photos
- 00:58  Export a GPX track
- 02:07  Correct camera time and match
- 04:06  Write and verify GPS
- 04:50  Compare and label photos
- 06:11  Optional Dongniao identification
- 06:48  Map search and summaries
- 07:53  3D view and screenshots
- 08:52  Crop and protect locations
- 09:44  Edits, backups and undo

</details>

Use the chapter that fits your task. Start with the sample files in chapter 1 if you are new to the app. Chinese labels match the Windows interface. Orange numbers refer to the screenshots.

1. [Try ShutterTail with three photos](#quick)
2. [Open and manage photo libraries](#library)
3. [Record a track on your phone and export GPX](#phone)
4. [Add locations to photos](#gps)
5. [Find birds and record species](#birds)
6. [Find photos on the map and create smart albums](#map)
7. [View a route in 3D and save a map](#terrain)
8. [Crop a photo and add a species watermark](#export)
9. [Sync Lightroom Classic edits](#lightroom)
10. [Protect records and undo changes](#backup)
11. [Shortcuts and troubleshooting](#help)

The screenshots use the three Great Egret photos in the practice pack. The track and timestamps are simulated. No images were uploaded to Dongniao.

<a id="quick"></a>

## Try ShutterTail with three photos

ShutterTail helps you organize bird photos on Windows. Record your route on your phone while you shoot, then use the track to add locations to your photos. You can also label birds without a track and find the photos by name months later.

The app uses Simplified Chinese. This guide pairs the labels you see on screen with their English meanings.

### Download and launch

1. Choose one build from the [Windows download page](https://github.com/booknary/ShutterTail/releases/latest). Double-click `ShutterTail.exe` for the single-file build. It unpacks its runtime on every launch. For the portable build, extract all of `ShutterTailPortable.zip`, run `ShutterTailPortable.exe` and keep the adjacent `_internal` folder in place.
2. You need 64-bit Windows (x64) and the Microsoft Edge WebView2 Runtime. ExifTool is included. You do not need Python. The Source code downloads are for developers.
3. For offline use, turn off **在线底图** (online basemap) separately in the track details and photo map views. Manual labels and track matching work offline. Local bird detection requires a model before the first scan. The 懂鸟 identification service requires internet access and available account credits.

### Practice matching, labeling and exporting

[Download the Great Egret practice pack](Lake-Birds.zip). It contains three photos and a simulated 30-minute GPX track. **Extract it into a new, empty folder, separate from your own photos.** If GitHub opens a file page, click the download button to save the ZIP.

1. Click **选择文件夹** (Choose folder) and select the extracted `Lake-Birds` folder. Wait for the progress indicator at the bottom to finish. You should see three photo groups.
2. Choose **给照片补位置** (Geotag photos) on the home screen, then **添加轨迹** (Add track). Open `Lake-Walk.gpx` from the pack. Use **北京时间** (Beijing time), **步行** (Walking), a clock offset of 0 seconds and **仅 JPEG** (JPEG only). Click **预览匹配结果** (Preview matches). All three files should match, each with a 2-second difference.
3. Check that only the practice photos are in this library. Clear the search field and leave **待核对** (Needs review) unchecked. Click **写入原照片** (Write to originals). Confirm the dialog lists 3 JPEGs and 0 RAW files. Check that the app reports three files written. To try labeling only, skip this step and use **未上图** (Unmapped) in step 5.
4. Open **鸟种识别** (Bird identification) from the sidebar and click the `Egret-01.jpg` row. In the right panel, paste `大白鹭` (Great Egret) and click **添加到 Egret-01.jpg** (Add to Egret-01.jpg). Leave the upload checkbox clear. No model or API key is needed.
5. In **照片地图** (Photo map), select **当前照片库** (Current library) and search for `大白鹭`. If you labeled only the first photo, you should find one group. Open **查看大图** (Large view), then **裁切与导出** (Crop and export). Enable **鸟种水印** (Species watermark) and leave **位置水印** (Location watermark) off. Click **效果预览** (Preview), then **另存 JPEG** (Save JPEG as) and choose a folder outside the practice library.
6. If you wrote locations, try undoing that batch. Open **照片库工具 → 撤销定位** (Library tools → Undo geotagging), select the batch of three files and click **撤销这批定位…** (Undo this batch). Return to **鸟种识别** to check that the first photo still has its `大白鹭` label. To start over, extract the original ZIP into another empty folder.

> **Back up your own photos before using them.** Writing GPS data modifies the matched originals. A later section explains where the app saves screenshots, labels, cropped exports and library records.

### Choose a starting point

| What you have | Where to start |
| --- | --- |
| Photos without a track | Choose **记录鸟名** (Label birds) to compare and label photos. Use **未上图** on the photo map to browse and export photos without coordinates. |
| Photos and a GPX track | Choose **给照片补位置** to add locations. To label birds afterward, start with **定位与识别** (Geotag and identify), review the results and click **继续识别鸟种** (Continue to bird identification). |
| Photos that already have GPS | Choose **在地图上找照片** (Find photos on the map). There is no need to write GPS again. |
| Photos edited in Lightroom | Sync through the Lightroom Classic plug-in, then select the edited version on the photo map for export. |

<a id="library"></a>

## Open and manage photo libraries

![Overview screen with ① folder selection, ② task shortcuts and ③ the theme menu](images/start.png)

### Import and switch folders

① Choose a photo folder you can write to. ShutterTail scans subfolders automatically. You can also drag **one folder and one or more GPX files** from File Explorer. Once a library is open, you can drop GPX files alone. Import photos by dragging their folder. Keep backups outside the folder tree you scan.

② The home screen has three shortcuts. **给照片补位置** opens the geotagging page (轨迹定位), **记录鸟名** opens bird labeling (鸟种识别), and **在地图上找照片** opens the photo map (照片地图). In narrow windows, labels appear below the sidebar icons. Open the library menu in the sidebar to check paths, switch libraries, import a folder or refresh. For large collections, let the progress indicator at the bottom finish before switching. Check **任务记录** (Task log) in the lower left if a task fails.

③ The upper-right menu offers **湖光画册** (Lake), **夜色暗房** (Darkroom), **自然手记** (Field notes) and **灰绿玻璃** (Sage glass). The app remembers your choice on this computer. Photo colors and watermarks stay unchanged. Click a question mark for help. Double-click the title bar to maximize or restore the window, or drag the lower-right corner to resize it.

### Supported cameras and file formats

| Camera or file type | Recognized extensions |
| --- | --- |
| JPEG from any brand | JPG, JPEG |
| Sony | ARW |
| Nikon | NEF, NRW |
| Canon | CR2, CR3 |
| Panasonic | RW2 |
| Olympus, OM SYSTEM | ORF |

**Photo groups and file counts can differ.** A JPEG and a RAW file in the same folder with the same base name and matching capture times usually form one group in the bird and map views. Geotagging checks each file separately and can update both if you select JPEG and RAW. Individual frames from a burst remain separate groups.

ShutterTail uses embedded JPEG previews for RAW files. Some camera models or compression settings prevent the app from verifying a preview or confirming that GPS fields are empty. These files may be unreadable or skipped for safety. A tested Nikon P7800 sample was skipped. To keep RAW files untouched, export JPEGs that retain the original capture time. [See camera tests and limitations](compatibility.md)

### Add photos, move a library or rename a folder

- After copying photos into a library or changing or deleting files elsewhere, choose **照片库工具 → 增量刷新** (Library tools → Incremental refresh). The app rereads only new files and files whose size or modification time changed. **刷新当前库** (Refresh current library) in the library list also starts a refresh.
- Choose **完整重读元数据** (Reread all metadata) if another app changed EXIF data while preserving both file size and modification time. This takes longer on large libraries.
- Before moving a library to another drive or renaming its top folder, close ShutterTail. Keep photos and records together and preserve the internal folder structure, filenames and modification times. Once the old path is unavailable, switch to another library, open **全部照片库** and click **重新关联…** (Relink) beside the old path. Select the new folder, check the path and group count, then confirm.
- If the records do not match, recover the original library database and any missing photos first. Avoid relinking if you renamed individual photos, copied only part of the folder or can still access the old path. Relinking updates the library location. If you moved GPX files stored elsewhere, select their new paths separately.

<a id="phone"></a>

## Record a track on your phone and export GPX

### Before and after your outing

Check the camera date, time zone and clock. Photograph your phone's clock with the seconds visible so you can calibrate the camera later. Start recording as you set out. Stop and save the track when you finish. Choose the track you actually recorded that day and check its start and end times. A planned route, someone else's track or a route poster cannot tell you where you were when you took a photo.

### GPS 工具箱 (GPS Toolbox)

Open the day's recording in **线路追踪** (Track recording) or the saved tracks list. Look for **导出** (Export) or **分享文件** (Share file) in the details or more menu. Choose GPX and save it to a folder on your phone. If you get a poster, return to the details and look for file export. The [Android app listing](https://m.app.mi.com/details?id=com.leduoworks.gpstoolbox) lists GPX export. Menu names vary by version. ShutterTail has been tested with an actual export from this app.

### 两步路户外助手 (2bulu)

Open **我的** (Me), find your tracks and select the day's recording. Tap the share icon at the upper right, choose **轨迹文件 → GPX** (Track file → GPX), then save or transfer the file using the system share menu. If you only copied a web link, go back and choose the file option. See the 2bulu community's [format guide](https://www.2bulu.com/community/gotohuatinfo.htm?id=BPCP9YZtbLFciwa7gLKT7g%3D%3D) and [sharing example](https://www.2bulu.com/community/gotohuatinfo.htm?id=uo6VZkUeLZVbSs4wTme4Ww%3D%3D).

### 奥维互动地图 (Ovital)

Save the recorded track to Favorites. On your phone, tap **收藏 → 菜单 → 导入导出 → 导出对象** (Favorites → Menu → Import/Export → Export objects). Select only that day's track, confirm, set the file type to GPX and save it to a file. Leave **去除轨迹点时间** (Remove track point times) off. See the [mobile export instructions](https://www.ovital.com/147202/), [track time settings](https://www.ovital.com/147624/) and [account feature table](https://www.ovital.com/135224-2/). The table lists GPX export as a VIP or SVIP feature. Check the options available to your account.

### Check the file on Windows

Copy the file to Windows over USB or with a file transfer tool you trust. Check that its extension is `.gpx`, then open it in a text editor without saving changes. Keep private tracks out of public chats and online conversion services.

- ShutterTail reads GPX 1.0 and 1.1 track points (`trkpt`). Each usable point needs latitude, longitude and a `time` with a time zone, such as `2026-05-16T07:05:30+08:00` or the equivalent `2026-05-15T23:05:30Z`. Elevation is optional.
- If the file has only start and end times, waypoints (`wpt`) or planned route points (`rtept`), export the recorded track again. If you have only KML, KMZ, FIT or TCX, try exporting GPX directly from the recording app. Renaming an extension cannot convert a file, and conversion cannot recover missing timestamps.
- [Download the sample GPX](Lake-Walk.gpx) to compare its structure. The 2bulu and Ovital steps are based on public documentation. Actual exports from those two apps have not been tested. Menus and permissions can vary by mobile app version.

<a id="gps"></a>

## Add locations to photos

ShutterTail matches the camera’s capture time to your phone’s track. The marker shows **where the photographer stood**. If you photographed a bird across a river with a long lens, the marker stays on your bank.

> Practice with copies of a few photos and the matching GPX in a separate folder. Back up originals outside the working library before writing. **Preview leaves files untouched. Confirming a write changes the original files.**

### Add the day’s tracks

Open the photo folder and choose **轨迹定位**. Click ① **添加轨迹** to select one or more GPX files. Add more later or drag them in from File Explorer. Each library remembers its own paths. Click × beside a track to remove it from the list. Its GPX file stays on disk.

![Geotagging. ① Add tracks, ② preview matches, ③ inspect a photo, ④ write GPS](images/match.png)

Leave ④ for later. Add separate legs of the same outing together. If two phones recorded the same leg, keep the more reliable track. ShutterTail skips affected matches when the nearest points at the same time disagree on coordinates.

### Inspect the route and choose how you traveled

![① Track details, ② route selector, ③ map capture](images/route.png)

1. Before previewing, click ① **轨迹详情**. Use ② **全部轨迹** to check each track’s start and end times, usable points, isolated jumps, suspect points and midnight corrections. Remove and replace the wrong track. For a temporary read error, click **重新读取**.
2. Turn off **在线底图** to view the route offline. When enabled, the map service receives requests for the area you view. Frame the route and click ③ **地图截图** to capture it. Selecting one route here affects the view and screenshot. **Matching still uses every track on the left.**
3. Choose **活动方式**. Walking, cycling and driving use speed limits of 5, 15 and 50 m/s respectively to flag implausible movement. For a walk with a taxi ride, choose **步行＋乘车** to retain sustained, directionally consistent fast travel.

Colors reflect sustained speed. Green means walking or slow travel, orange means cycling speed, blue means vehicle speed and purple marks brief high speed. A dashed pink line marks suspect movement. A short run or a traffic stop may keep the surrounding color. The map preserves these sections for review. Matching excludes abnormal points separately.

### Align the camera clock

Set **照片时区** to the time zone the camera displayed. If you took photos in Tokyo with the camera still on Beijing time, choose Beijing. An explicit capture offset in the photo takes precedence. Matching uses EXIF capture time. Copying or modifying a file does not set its capture time.

Expand **时间与匹配精度**. For a camera 30 seconds fast, enter `30` under **相机时间偏快**. For 30 seconds slow, enter `-30`. The offset only affects matching. The photo’s timestamp stays intact.

If you are unsure, use the camera to photograph a phone clock showing seconds on the day of the outing. Keep that reference shot.

1. Click **用参考照片校准** and choose the shot.
2. Enter the actual date, time and zone shown on the phone. In the screenshot we use a practice photo and assume the real time was `2026-05-16T07:04:32+08:00`. The camera recorded 07:05:02.
3. Click **计算偏移** (Calculate offset). The camera in the example was **30 seconds fast**. For your own photos, check the sign, click **应用偏移** (Apply offset) and preview again. **Keep the practice pack at 0 seconds.** If you try this calculation, close the dialog without applying the offset or set it back to 0.

![Clock calibration with 07:05:02 on the camera and 07:04:32 as the reference. The camera is 30 seconds fast.](images/calibrate.png)

Switching to another library clears the geotagging search and the review filter. It resets the time zone to Beijing, the activity to walking, the clock offset to 0 seconds, the time limit to 60 seconds, the stationary distance to 20 m and the file scope to JPEG only. Refreshing the same folder can retain your clock calibration. If two cameras have different clock errors, use separate folders and calibrate each one.

### Understand the 60-second and 20-meter rules

| Setting | How it works |
| --- | --- |
| **最大匹配时间差** | The maximum time gap defaults to 60 seconds and must be positive. ShutterTail normally uses the nearest valid point in time. An exact time tie can use the midpoint within one segment. It never joins different tracks or segments for this calculation. |
| **停留点最大间距** | The maximum distance between stationary points defaults to 20 m. Enter `0` to disable it. Beyond the time limit, a shot between consecutive points in one segment can still match if the points are within this distance and no anomalies or conflicts intervene. The closer point in time supplies the location. |

Suppose you stayed by a tripod. Your phone logged points 12 m apart at 08:10 and 08:16. A shot at 08:12 can use the 08:10 position even though it is 120 seconds away. If you left and came back, the endpoints cannot reveal the detour. Disable stationary matching and preview again.

### Choose which files to modify

Each time you open a library, **GPS 写入范围** resets to **仅 JPEG（默认）**. Select the scope before previewing.

| Scope | When both JPEG and RAW exist |
| --- | --- |
| 仅 JPEG（默认） | Update JPEG only. Keep RAW unchanged. |
| JPEG 和 RAW | Match and verify each file independently. One may succeed while the other fails. |
| 仅 RAW | Update RAW only. Keep JPEG unchanged. |

Before writing RAW, try writing, developing and undoing on a few copies. If you shoot RAW only and want to keep originals untouched, export JPEGs with capture times and tag those.

### Preview and check matches

Return to **照片匹配** and click ② **预览匹配结果** in the first screenshot. All three practice photos should match on the first preview. Click a row at ③ to inspect the thumbnail, nearby route, coordinates, elevation and source track. `Egret-01.jpg` was taken at 07:05:02 and matched a point at 07:05:00, a gap of 2 seconds. The time gap alone cannot tell you the error in meters.

- Check **待核对** for failed writes, skipped files that need attention, gaps over 30 seconds, missing elevation, and matches near endpoints, gaps in recording or suspect sections. Without elevation, ShutterTail can still write latitude, longitude and GPS time.
- Search by filename or status. If the previous selection disappears, the detail pane switches to the first visible result. It clears when no files match. Preview again after changing the settings, file scope or tracks. **历史** at the bottom marks a past run for reference only.
- If many photos exceed the limit, check the date, time zone and clock offset first. For missing `DateTimeOriginal`, find an original with capture metadata. If GPX parsing fails, export the actual recorded trip with a timestamp and zone on each point. Existing GPS and ambiguous location fields are protected.

### Write, verify and undo

> **The search field and 待核对 (Needs review) narrow the write scope. Clicking a row only opens its details.** With both filters active, only eligible files that pass both filters will be updated. Check **显示** (shown) and **可写入** (ready to write) below the list.

- **Write a subset.** For example, search for `Egret-01.jpg` on the first preview. Verify that one file is shown and one can be written. Button ④ changes to **写入筛选结果** (Write filtered results). The other two files are excluded. Cancel the dialog to try filtering without writing anything.
- **Write all matches.** Clear the search and uncheck **待核对**. Button ④ returns to **写入原照片**. This includes eligible matches in the current folder and subfolders within your JPEG/RAW scope.

1. Check your backup and stop other applications from editing the files. Click ④. Verify the library name, JPEG and RAW counts, any excluded files, time zone, activity, clock offset, time limit and stationary distance. For a single file the dialog also shows its name. Cancel if anything looks wrong.
2. ShutterTail verifies and replaces files individually. Check the written count and **全库失败** (failures across the library). After writing a subset, preview again before processing the rest. To inspect failures, clear the search and check **待核对**, or search for **失败** (Failed). Click the row for details. Coordinates on a failed row are only a preview. Check the task log, disk space, permissions and whether files changed after preview. Keep any recovery file the app reports along with your backup.
3. Use the folder button at the lower right to inspect files, or spot-check **照片地图**. If you started with **定位与识别**, click **继续识别鸟种** to proceed.
4. To undo, open **照片库工具 → 撤销定位**, pick the batch by time and file count, and click **撤销这批定位…**. Only successful writes with complete recovery records qualify. Missing or changed files stop the batch during preflight. A disk error partway through does not reverse changes already completed.

Undo restores location fields only. For a byte-for-byte copy of the original, use your independent backup.

<a id="birds"></a>

## Find birds and record species

Choose **记录鸟名** on the home screen or **鸟种识别** in the sidebar. If you know the species, click the photo on the left, type its name on the right and check the filename after **添加到** (Add to) before clicking. You can do this offline without a GPX track or an API key. Reopen the folder to see your notes.

![① Local bird detection, ② manual labels, ③ upload list review](images/birds.png)

① **本地找鸟框** (Find birds locally) draws boxes around likely birds on your computer. ② **人工标注** saves names you confirm. ③ **核对上传清单** (Review upload list) shows the images you plan to send to Dongniao (懂鸟). Only the final upload confirmation sends images. A tag reading 大白鹭 means Great Egret is saved. **暂无懂鸟候选** means the box has no Dongniao suggestions.

### Pick a sharp shot

JPEG and RAW files in the same folder usually form one group when the base name and precise capture time match. Missing or inconsistent timestamps can split a pair. ShutterTail shows the JPEG first. For a RAW-only group, **100%** shows the detail available in the camera’s embedded preview.

| Goal | Controls |
| --- | --- |
| Find a shot | Search by filename or confirmed species on the left. Filter for checked groups, boxes, missing or existing labels, favorites, or 4 stars and above. |
| Inspect the eye or feathers | Scroll to zoom at the pointer. Drag with the hand tool or hold Alt and drag. Click **100%** for detail or **适应画布** to fit. |
| Browse | Use the arrows beside the filename, or click the canvas and press ← or →. Toggle **专注看图** to hide or restore both side panels. |
| Pick favorites | Click **收藏** or choose 1–5 stars on the right. Click **已收藏** to remove a favorite or choose **未评级** to clear a rating. You can change several groups together. |

![Compare two photos with independent image selectors and linked zoom and pan](images/compare.png)

With at least two groups in the list, click one, Ctrl-click another and choose **双图比较** below the photo. Switch either image using its dropdown. Clear **同步缩放和平移** to zoom and pan independently. Close the comparison and click the shot you want to keep.

### Detect birds locally and add missing boxes

1. Click **本地找鸟框**. It scans every group in the current folder and subfolders once, including hidden results. **暂停新任务** stops further work. Start detection again to reuse available results.
2. On first use, review the prompt and confirm the download. ShutterTail verifies the official YOLOX model (about 36 MB) and stores it in `%LOCALAPPDATA%\ShutterTail\models`. No photos are sent. You can then detect birds offline. If the download fails, get `yolox_s.onnx` from the [official YOLOX release](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0) and put it in a `models` folder beside the EXE you launch.
3. For a missed bird, choose **添加鸟框** and drag a rectangle with the left mouse button. Switch to the selection tool to move the box or drag a handle to resize it. Click × on the box or its numbered card to delete it. With the canvas in focus, Delete removes the selected box and Esc cancels selection or a drag.

### Label several birds or a burst of photos

For a Little Egret and a Grey Heron in one shot, choose **返回照片级标注** and add both names to the photo for easy searching. To record which bird is which, draw a box around each bird. Click a box or its numbered card, check the number on **添加到 鸟框 1** and add that bird’s name. Repeat for the other bird.

Separate names with a comma, **、** or a semicolon. In the dropdown, use ↑ or ↓ and Enter to fill in a saved name, then click Add. Enter submits the text directly when no suggestion is highlighted. To correct a name, remove its tag with × and add the right name.

| Action on the left | What it does |
| --- | --- |
| Click a row, Ctrl-click to toggle, or Shift-click a range | Use the selection for labels, favorites and ratings. Deselect the current photo to return to a remaining selection. Deselect all to clear the preview. Filters remove excluded groups from the selection. Check the filename or group count on the Add button. |
| **选择这组连拍** | Select a burst from the current list, up to 3 seconds between shots and 30 seconds overall. Verify the species before applying one label to the selection. |
| Check a box beside a photo | Mark it for Dongniao. Browsing or selecting a burst leaves these checkboxes alone. |

> Photo-level and batch labels preserve earlier names and clear the affected upload checkboxes. Labeling an individual box leaves the upload checkmark in place. Check the total at the lower left before requesting suggestions.

### Ask Dongniao for suggestions

![Dongniao settings for the API key, quota and submitted requests](images/settings.png)

1. Open **识别设置** at the top right. Enter your Dongniao API key, click **保存密钥**, then **免费查询额度** to check your balance. Windows Credential Manager saves the key for this account. Set it up again on a new computer. **清除已保存密钥** clears both the saved and active key.
2. For a single bird, check the photo, click its box and choose **仅补识别这个框**. For whole images, check the photos and choose **核对上传清单**. This prepares the full image even when boxes are present.
3. **勾选列表待上传** checks the current list. Under **批量勾选**, **反选** reverses checkmarks in that list and **勾选有鸟框的照片** checks photos with boxes. This includes hand-drawn boxes and any boxes left on photos classified as non-birds. **Hidden upload checkmarks still count for whole-image uploads.** If unsure, use **批量勾选 → 清空** to clear all, then check only the photos you intend to send.
4. Wait for local compression. Review filenames, whole images versus crops, cached results and new requests. You can open **API 设置** and return to this list. Click **下一步：确认额度** to check the maximum estimated use and balance, then **确认上传**. For reuse or status checks only, the button reads **确认复用／查询**.

Allow one credit per new image or crop. Dongniao determines the actual charge. Reusing results and checking accepted jobs add no new submissions. ShutterTail removes EXIF and GPS metadata from uploads. People, addresses and landmarks may still be visible.

### Pause, check progress and review results

Expand the progress bar for each photo’s status and errors. **暂停新任务** stops new submissions. Uncheck waiting photos to skip them. Already sent images cannot be recalled. If your quota runs out, replenish it and review the remaining list.

- **待继续查询** means the job ID is saved. Click **继续查询已有任务** or open settings and click **继续查询已提交任务**. No re-upload is needed.
- For **提交结果待核查** or **提交失败**, read the error and check your Dongniao account history and balance. ShutterTail does not resend these jobs automatically.
- Review candidates per box on the right. Click **确认** to accept one or type a better name. Expand **查看 AI 候选** to revisit suggestions after confirmation.

Choose **全部待复核** on the left or narrow the queue to unlabeled detections, unconfirmed candidates or disagreements. **保留人工判断** keeps your decision and retains the suggestions. **确认非鸟类** marks a photo as having no birds and clears its upload checkmark. With **确认后下一张** enabled, review advances when the photo leaves the active review filter. **下一张待复核** skips ahead.

### Undo edits and export records

Labels are saved automatically in `ShutterTrail.birds.sqlite3` in the photo folder. Photos stay unchanged. Use the toolbar’s Undo button or press Ctrl+Z outside text fields to reverse a label, a deleted box, a classification, a favorite or a rating. ShutterTail keeps 30 steps and backs up records before batch edits of 10 or more groups.

Click **导出** at the top right and choose a folder. The CSV and JSON cover the current library, including hidden groups. The CSV distinguishes photo and box labels, manual entries and AI suggestions. One photo can occupy several rows. JSON includes group and job details. Check paths and locations before sharing. For confirmed species totals, use **观察记录汇总** on the photo map.

<a id="map"></a>

## Find photos on the map and create smart albums

### Find a photo from a past outing

Choose **在地图上找照片** on the home screen or **照片地图** (Photo map) in the sidebar. Photos with usable GPS coordinates appear even without a GPX file. Clear filters after geotagging the practice photos to see three groups with locations. If you skipped writing, click **未上图** (Unmapped) to find them.

![Photo map with ① search, ② filters, ③ layers and options, ④ large view](images/map.png)

1. **① Search.** Choose 当前照片库 (current library) or 全部照片库 (all libraries). Press `Ctrl+F` and enter a bird name or part of a filename. Use the up and down arrows to highlight a suggestion, `Enter` to apply it, and `Esc` to dismiss the list. An existing full name such as 大白鹭 (Great Egret) matches that species exactly. A fragment such as 鹭 searches names and filenames. Searching never starts recognition.
2. **② 筛选** (Filters). Species searches use manual and confirmed labels by default. Check 包含 AI 候选 to include AI suggestions. Search by filename if all you have is a detection box. Click 未上图 for results without usable coordinates, then 显示全部结果 to fit all mapped results on screen.
3. **③ 图层与选项** (Layers and options). Zoom in to separate nearby thumbnails. Under 缩略图聚合, switch from 均衡 (balanced) to 尽量分开 (spread out) or 仅合并同坐标 (group identical coordinates). Choose 更多折叠 for a clearer overview of the route. This only changes the display.
4. **④ 查看大图** (Large view). Click a marker for details and a filmstrip of photos at that spot. Click its number, hold it for half a second, or choose 浏览照片组 to browse the group. Double-click a marker, filmstrip photo or detail preview to enlarge it. Click empty map space to leave the group.

Click **展开地图** at the top right for more room. Close any open menu or dialog, then press `Esc` to restore the layout. All-library search keeps your search term and groups results by map area, with up to 80 groups per page. Close the large view to change pages. Dense areas automatically merge into at most 320 markers. Zoom in for more detail.

### Check shooting details and classify multiple photos

Scroll through the detail pane for aperture, shutter speed, ISO, body, lens, time, coordinates, elevation and location source. Saved ShutterTail matches also show the track and time difference. If coordinates disagree within a group, check which file the warning names. Expand 更多拍摄信息 for dimensions, coordinate system and files.

- **Current library.** Mark favorites, rate photos, or use 人工确认分类 to confirm birds (确认有鸟), confirm no birds (确认非鸟类) or restore automatic classification (恢复自动判断). Click 前往鸟种标注 to label species. For an unlocated photo, 去补充定位 opens track matching.
- **Batch classification.** Tick the boxes at the top left of individual thumbnails, or click 选择本栏照片 to select the entire filmstrip. Check the total next to 已选 before choosing 标记所选照片…. Panning or switching to 未上图 preserves the selection. 栏外 means some selected groups are outside the current strip. The app asks for confirmation before applying the change to all of them. To work only on the current strip, click 清空选择 first, then select photos again.
- Changing the map search, type, date or 包含 AI 候选 clears the classification selection. Changing favorite, rating or review filters drops groups that no longer qualify. To undo the latest record edit, close dialogs, leave any input field and press `Ctrl+Z`.
- **确认非鸟类** also clears the upload checkbox for that photo. Map checkboxes never upload photos.
- **All libraries.** You can search indexed records on disconnected drives. Reconnect the drive to view originals. Click 打开所在照片库 to edit classifications, ratings or labels and manage tracks in the source library.

> **复制照片详情** copies coordinates, capture time and any track name or unconfirmed suggestions. Review the text before sharing.

### Save filters and export observation summaries

![Filters with ① type and date, ② favorites, stars and review status, ③ save, ④ observations](images/filter.png)

1. Under **① 筛选**, choose a capture date and photo type. Choose 待判断 for undecided photos, 鸟类及候选 for birds and possible birds, or 确认非鸟类 for confirmed non-bird photos.
2. Open **② 高级筛选与相册**. For example, search for 大白鹭, check 只看收藏 (favorites only) and set 最低评级 to 4 星及以上 (four or more stars). Under 复核状态, find all pending reviews, detections without labels, unconfirmed AI suggestions, or differences between your labels and AI suggestions.
3. Click **③ 保存筛选** and give the search a name such as 大白鹭精选. Choose it under 智能相册 to find the latest matching photos. Up to 50 albums with names of 1–60 characters are stored locally. They save criteria and library scope without copying photos. A single-library album can show 全部照片库 at the top. The map summary names the actual library after **相册限定**. Deleting an album removes only its saved filters.
4. Open **④ 观察记录汇总** for counts of all matching groups and groups with locations, broken down by date, confirmed species and associated track. Counts use the search, filters and library scope, regardless of viewport, page or checkboxes. The preview shows up to 200 rows. Choose 导出 CSV for spreadsheets or 导出 JSON for software. Both export all rows. Use a new filename.

![Observation summary with a single annotated group](images/summary.png)

A paired JPEG and RAW count as one group. A group with two confirmed species counts once for each, so searching for one may bring up the other in the summary. Unconfirmed suggestions and confirmed non-bird groups are excluded. **Photo groups cannot tell you how many individual birds you saw.**

**重置筛选** leaves the smart album and resets filters while keeping the search term and library selector. To start over, also clear the search box and check the library scope.

<a id="terrain"></a>

## View a route in 3D and save a map

### Switch to satellite imagery

1. In 照片地图, choose the current library and open **图层与选项**. Click 添加轨迹 to select a GPX file, enable 显示轨迹 and tick the tracks to show. If a route is missing, set the capture date to 全部日期. Each library remembers its track selections.
2. Under 底图, choose 街道地图 (streets) or 卫星影像 · Esri (satellite). Enable 在线底图 for the background. Labels vary by zoom level and available data. Online requests reveal the area you view. Turn off 在线底图 to see just local tracks and markers. 轨迹详情 has a separate online switch.
3. With satellite imagery selected, click **三维视角**. Drag with the left button to pan. Right-drag or `Shift` + left-drag to rotate and tilt. Scroll to zoom around the pointer. Dots mark photo locations. Click a nearby thumbnail to enlarge the photo. Click 复位视角 to reset the view.
4. 路线高度 defaults to 贴地 (follow terrain). Select GPX 实测海拔 for recorded elevations. Points missing elevation follow the ground. The option is unavailable if all selected tracks lack elevation. Set 垂直比例 to 1×, 3×, 10× or 30×. Exaggerating relief magnifies errors too, so a route may float or dip below ground. Offline mode uses a flat surface. Check the status at the bottom if terrain fails to load.

### Add a date, time and distance to a screenshot

Use 照片地图 or the 3D window to include photo markers. For a route alone, use 轨迹定位 → 轨迹详情. Frame the view, wait for layers to load and click **地图截图**. If the preview warns that some layers are still loading, close it and capture again once ready.

![Map preview with ① draggable watermark, ② adjustments and attribution, ③ save PNG](images/watermark.png)

1. **① Position the watermark.** Choose 薄荷日历 (mint calendar), 烟色玻璃 (smoky glass), 雾白玻璃 (frosted white) or 关闭 (off). Drag it, then use the arrow keys for fine adjustments. Hold `Shift` to move 10 pixels per step.
2. **② 调整与署名** controls size (60%–200%) and opacity (0%–100%). Both persist for the session. 复位 restores automatic placement and both sliders to 100%. Online maps default to 图内小字 (credit in the image). For 图外图注 (external caption), click 复制图注 and paste the credit beside the published image.
3. **③ 保存 PNG** saves the preview. 复制图片 copies it. Both hide the travel-mode legend. Paste the credit first, since copying the image replaces the clipboard.

The watermark covers the entire displayed route even when zoomed in. Multiple routes use the earliest start, latest finish and total distance when available. Times show hours and minutes. No displayed route means no route watermark. Check place names, endpoints and photo locations before sharing.

<a id="export"></a>

## Crop a photo and add a species watermark

![Large view with ① edit toggle, ② aspect ratio, ③ watermarks, ④ save JPEG](images/export.png)

1. Open the photo details on the map. If a Lightroom edit exists, choose the version to export first. Click 查看大图. Use left and right arrows to switch photos. Scroll over the image to zoom or over the thumbnails to browse sideways. Drag to pan. Click 适合窗口 to fit or 100% to inspect detail.
2. Click **① 裁切与导出**. Choose ② free crop, original ratio, 1:1, landscape 3:2, portrait 2:3 or 16:9. Drag to draw a crop, then drag inside to move it or drag edges to resize. Hold `Alt` and drag to pan. Check the pixel dimensions. 清除选区 restores the whole image.
3. **③ Choose watermarks.** 鸟种水印 uses manual or confirmed names. Originals include names from the whole photo, even for birds outside the crop. Lightroom edits use photo-level names only. The location watermark (位置水印) is off by default each time you open the editor. Turning it on prints coordinates to four decimal places and any available elevation. Options without matching data are disabled.
4. Open 效果预览 and check the lower-left corner. If you see **含精确坐标** (Includes precise coordinates), click **隐藏坐标并重新预览** (Hide coordinates and preview again) to remove them. Close the preview and click **④ 另存 JPEG** with a new filename, or choose 复制图片 to paste elsewhere. Save before switching photos, closing the window or ending the edit, as each clears the crop. Press `Esc` to end editing and again to return to the map.

![Export preview showing the Great Egret label at lower left, without coordinates](images/proof.png)

Export leaves the original unchanged. RAW-only groups use embedded JPEGs, so check the output dimensions. Expand 导出记录 in the detail pane for the version, dimensions, time and path of the last 30 file exports. Previewing and copying do not create export records.

> **Inspect the final picture before sharing.** ShutterTail remembers the aspect ratio, species watermark preference and save folder. Exported JPEGs omit the original EXIF. A location watermark still reveals the site through the coordinates printed on the image. For sensitive sites, turn it off and check the background for recognizable landmarks.

<a id="lightroom"></a>

## Sync Lightroom Classic edits

### Install the plug-in and send your first edit

1. Open the library containing the originals. At the top right, choose **照片库工具 → Lightroom Classic → 导出插件文件夹**. Save the plug-in in a permanent folder.
2. In Lightroom Classic on the same computer, choose **File → Plug-in Manager → Add** (文件 → 增效工具管理器 → 添加). Select the `ShutterTail.lrplugin` folder. Cloud-based Lightroom is unsupported.
3. After adjusting exposure, crops or masks, select the photos. Choose **File → Plug-in Extras → 同步所选照片到羽迹** (文件 → 增效工具额外信息). Wait for Lightroom to confirm completion. Repeat this step after each round of edits.
4. Return to ShutterTail. Leave the window visible and idle with dialogs closed. Automatic pickup is on by default. The app checks about every 15 seconds and accepts the export after two consecutive checks find a stable manifest. For a manual check, click **照片库工具 → Lightroom Classic → 刷新 Lightroom 编辑版**. The same panel shows the number of versions and last import time and lets you turn off automatic pickup.
5. In the photo map’s detail pane, switch between the original and edit. Open the large view to verify exposure and crop before exporting. If you see the wrong image, check the original path and last sync time.

### What the edited version includes

- Lightroom renders an sRGB JPEG in `.shuttertail-lightroom` beside the original. ShutterTail skips that folder during normal import. Automatic pickup sees only synced renders. Changes to sliders in Lightroom stay there until you sync again.
- The link uses the Lightroom photo ID and original file path. Syncing the same ID again points the manifest to the latest image. Different IDs can retain separate versions. If a change or move breaks the link, locate the original in Lightroom and sync again.
- Capture details, GPS and species records stay with the original. Because a Lightroom crop can change framing, draw bird boxes on the original. Watermarks on edits use only photo-level names. Verify that each bird is still visible.

<a id="backup"></a>

## Protect records and undo changes

![Library tools with refresh and backups above GPS undo, Lightroom Classic and preview cache controls](images/tools.png)

### Which actions change original files?

| Action | What changes | How to recover |
| --- | --- | --- |
| Import, refresh or preview matches | Updates the local index, match records or previews. Leaves photo coordinates unchanged. | Adjust the settings and preview again. |
| Label, draw boxes, classify, favorite or rate | Updates library records. | Undo the latest edit, or restore manual labels within the limits below. |
| 写入原照片 or 写入筛选结果 | Writes GPS to eligible matches within the confirmed scope. | Undo the matching batch. Use an independent backup to restore the complete originals. |
| Save a crop, capture a map or export a table | Creates a file or replaces clipboard contents. | Save under a new name outside the library to keep earlier work. |
| Confirm upload to Dongniao | Sends images to a third party and may use quota. | Undoing annotations cannot recall a submission. |

### Recover from a labeling mistake

1. For a recent mistake, open **照片库工具 → 记录保护** and use the Undo button. When undo is available, its label names the latest change. You can also use the bird-labeling toolbar. Close dialogs and move focus outside text fields before pressing `Ctrl+Z` to undo a record edit. GPS has its own undo command. If a conflict appears, inspect the current records first.
2. Click **备份记录** before a large session. The list shows snapshot times and sizes. ShutterTail retains the latest five. It may also take snapshots before changing at least ten groups in bulk, writing GPS, undoing GPS or restoring labels. Keep separate long-term backups.
3. Check the current library and snapshot date, choose the snapshot and click **恢复人工标注…**. The app takes a backup first. It restores manual species names, classifications and manual labels on existing boxes for photos it can still match. This can replace newer manual labels.
4. Restore leaves deleted boxes, box coordinates, favorites, ratings, upload selections and Dongniao tasks as they are. It cannot restore image files. To reverse location writes, use **撤销定位 → 撤销这批定位…**.

### Back up a library or move to another computer

Wait for tasks to finish, close ShutterTail and copy the entire folder tree. Avoid copying an isolated database while the app is running. Keep an independent backup of the original photos, including versions from before GPS was written.

| What to copy | Why |
| --- | --- |
| Originals, subfolders and matching GPX files | Keep the folder structure, names and timestamps. Copy separately stored GPX files too. |
| `ShutterTrail.birds.sqlite3` | Holds annotations, ratings, jobs and related records in the photo root. Keep the older spelling for compatibility. |
| `.shuttertail-record-backups` | Contains recent snapshots. Include it in library backups. |
| `.shuttertail-lightroom` | Contains Lightroom exchange files in each original folder. Include it if you use edited versions. |

Reopen the folder on the new computer. Check a few labels, ratings, routes and edits. Add the GPX files again if needed. For legacy libraries, keep `records.sqlite3` in the sibling folder named after your photo folder with the suffix `_bird_results` until you verify that the records have transferred.

Library history, smart albums, preferences and the cross-library index live in the local Windows user profile. Copying the photo folder alone leaves those behind. Set up the Dongniao key again on the new computer.

<a id="help"></a>

## Shortcuts and troubleshooting

### Common shortcuts

| Keys | When to use them |
| --- | --- |
| `Ctrl+F` | With focus outside an input field, jump to search in photo matching, bird labeling or the photo map. |
| `Ctrl+click`, `Shift+click` | Toggle individual rows or select a range in bird labeling. Click one row without modifiers to select it alone. |
| `←`, `→` | Switch photos on the focused bird canvas or in the map’s large view. Move the watermark when the screenshot preview has focus. |
| `Alt+drag` | Pan the image on the bird canvas or while cropping. |
| `Delete`, `Esc` | Delete the selected bird box or cancel an action. On the map, use Esc to leave editing, large view, menus or expanded view one layer at a time. |
| `Ctrl+Z` | Undo the latest record edit from bird labeling or the photo map. Close dialogs and leave text fields first. This shortcut cannot undo geotagging. |

### First checks for common problems

| Symptom | What to check |
| --- | --- |
| No window after double-clicking | The single-file build unpacks at startup. Allow time and check for 64-bit Windows and WebView2 Runtime. For the portable build, extract the entire archive. |
| Fewer photos than expected | Compare group and file counts. Check extensions, RAW previews, subfolders and the task log. Try 完整重读元数据. |
| A visible track but few matches | Compare camera time zone, capture times and individual track timestamps. Check activity mode, clock offset and file scope before increasing the time limit. |
| A match never appears on the map | Preview only proposes a location. Check whether the file was within the confirmed scope and whether writing succeeded. Check the active library, clear the search term and click 重置筛选. |
| No result after upload | Check submitted tasks first, then review quota and errors. Avoid resubmitting until you know whether the first request used quota. |
| Stale previews or high disk use | Open 照片库工具 → 预览缓存 to check usage and clear the cache. Previews rebuild on demand. Photos, annotations and recognition results stay intact. |
| Little detail in 3D | Enable satellite imagery and 在线底图. Wait for tiles to load and try 复位视角. Offline, return to the 2D route. |

### Check the task log and report an issue

At the bottom left, choose **任务记录 → 打开日志位置**. Diagnostic files live in `%LOCALAPPDATA%\ShutterTail\logs`. Include your version, steps, expected result and actual message. Redact usernames, file paths, coordinates, birding sites, API keys and other personal details from screenshots or logs before posting to the [issue tracker](https://github.com/booknary/ShutterTail/issues).

---

Practice photos from [U.S. National Park Service](https://commons.wikimedia.org/wiki/File%3AGreat_egret_in_flight_%28fe1c6217-1dd8-b71b-0baa-646f95713d96%29.jpg) · [USFWS Pacific](https://commons.wikimedia.org/wiki/File%3AUSFWS_great_egret_%2823853294125%29.jpg) · [USFWS Mountain Prairie](https://commons.wikimedia.org/wiki/File%3AGreat_Egret_on_Sorenson_WPA_Lake_Andes_Wetland_Management_District_South_Dakota_%2852387782672%29.jpg). The source pages mark the photos as public domain in the US. They were resized and assigned practice timestamps.
