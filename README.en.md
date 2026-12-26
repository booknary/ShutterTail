# ShutterTail · GPX photo geotagging, offline bird detection and photo mapping for Windows

[简体中文](README.md) · [Download for Windows · 2026.12.26.1](https://github.com/booknary/ShutterTail/releases/latest) · [Report an issue](https://github.com/booknary/ShutterTail/issues)

**Take photos with your camera, record a walk on your phone, then find your bird photos on a map.**

## Video tutorial

10 min 56 sec · Mandarin audio and Chinese captions. Follow along with three Great Egret photos to geotag, label and export your own shots.

https://github.com/user-attachments/assets/3183ea8b-c2df-46ac-98d8-345e967d3388

**[Download the 1080p video](https://github.com/booknary/ShutterTail/releases/download/v2026.12.26.1/ShutterTail-Tutorial-zh.mp4)** · [Practice photos and GPX (ZIP)](https://github.com/booknary/ShutterTail/releases/download/v2026.12.26.1/Lake-Birds.zip) · [English guide](docs/guide.en.md) · [中文图解](docs/guide.zh.md)

## What ShutterTail does

Which stretch of river was that Great Egret on? ShutterTail pairs each photo’s capture time with a point on your GPX track. You can review the proposed coordinates, add missing GPS tags, label individual birds and search across folders. If you have no track, you can still label birds and compare shots.

**Windows x64** · Chinese interface with an [English button guide](docs/guide.en.md) · JPEG and RAW from Sony, Nikon, Canon, Panasonic and Olympus · No account needed for local bird detection or manual labels

![A photo map showing the track, thumbnail markers and details of a selected photo](docs/images/map.png)

*The [walkthrough](docs/guide.en.md) uses the three Great Egret photos in the practice pack with simulated capture times and a fictional track.*

## Download and get started

| Choose one | How to run it |
| --- | --- |
| [ShutterTail.exe](https://github.com/booknary/ShutterTail/releases/latest/download/ShutterTail.exe) | Double-click the single file. It unpacks its runtime at launch. |
| [ShutterTailPortable.zip](https://github.com/booknary/ShutterTail/releases/latest/download/ShutterTailPortable.zip) | Extract the whole archive. Run `ShutterTailPortable.exe` and keep the adjacent `_internal` folder. |

Both downloads include ExifTool. The first time you click **本地找鸟框** (Find birds locally), the app asks to download the [model](models/README.md) from YOLOX (about 36 MB). Detection then works offline. Geotagging and manual labels work without a model. You need Microsoft Edge WebView2 Runtime. You don’t need Python. GitHub’s “Source code” archives are for developers.

1. **Try the practice pack.** Extract it into an empty folder. Drag `Lake-Birds` onto the app or click **选择文件夹** (Choose folder). The home screen has separate tools for geotagging, labeling and finding photos. To geotag first and label next, choose **定位与识别** at the upper right.
2. **Match photos to the track.** Open **轨迹定位** (Geotag), add `Lake-Walk.gpx` and click **预览匹配结果** (Preview matches). The defaults should match all three photos, each within two seconds of a track point. Check the camera time zone and clock offset again when switching to your own library.
3. **Label birds.** In **鸟种识别** (Birds), click a photo row and type `大白鹭` (Great Egret). Check the filename on the **添加到** (Add to) button before clicking. You can also find or draw boxes to label individual birds. Ctrl-click to toggle a row or Shift-click to select a range. Check the group count before applying a batch label.
4. **Find a photo.** Open **照片地图** (Photo map). Search by species or filename. Photos without coordinates appear under **未上图** (Unmapped). Click a thumbnail for details or double-click to open the viewer. Choose **裁切与导出** (Crop and export) to save a JPEG.

![Preview matches, time differences and a location before writing GPS](docs/images/match.png)

## Check which files will change

**Writing GPS changes the originals. Back them up first.** Each library opens in JPEG-only mode. Switching libraries resets matching to Beijing time, a zero-second offset, walking speed, a 60-second maximum time difference and a 20-meter limit between stationary points. After changing settings, preview again.

- **写入原照片** (Write to originals) processes eligible matches in the current library and its subfolders. Clicking a row only displays details.
- When you search or select **待核对** (Needs review), **写入筛选结果** (Write filtered results) processes only eligible files in the filtered results. Check the JPEG and RAW counts before confirming. Files that already have GPS are skipped.
- If a write fails, check **待核对** for the reason. Fix the issue and preview again. **照片库工具 → 撤销定位** (Library tools → Undo geotagging) removes added GPS by batch. Ctrl+Z undoes record edits such as labels or classifications.

## Which files work?

| Input | Support |
| --- | --- |
| JPG / JPEG from Nikon, Canon, Sony and other cameras | Geotagging needs the original capture time. Messaging apps may remove it. |
| Sony ARW, Nikon NEF / NRW, Canon CR2 / CR3, Panasonic RW2, Olympus / OM SYSTEM ORF | Read-only by default. Choose **JPEG 和 RAW** or **仅 RAW** to write GPS. Preview and crop use the embedded JPEG. Files with matching folder, stem and capture time are grouped. |
| RAF, DNG, HEIC | No direct support. Export a JPEG with its capture time intact. Tagging that JPEG leaves the originals unchanged. |
| GPX tracks | Export your actual recording with a timestamp for each track point. A planned route or a set of waypoints alone won’t work. KML, KMZ, FIT, TCX and OVOBJ cannot be opened directly. |

A recorded GPX from GPS 工具箱 works. [2bulu’s tutorial](https://www.2bulu.com/community/gotohuatinfo.htm?id=BPCP9YZtbLFciwa7gLKT7g%3D%3D) lists GPX export, and [Ovital’s plan comparison](https://www.ovital.com/135224-2/) lists it for VIP and SVIP members. Exports from those two apps have not been tested directly. See the [guide](docs/guide.en.md) for time zones and long stops.

## Bird detection and privacy

![A Great Egret photo with a box and species label](docs/images/birds.png)

- **Test RAW writes on copies first.** Open the copies in your usual editor. Undo removes added GPS but cannot restore every original byte. See the [camera and GPX test results](docs/compatibility.md).
- **Local detection** scans the entire photo library for likely bird locations. It can miss small or distant birds. You can edit boxes, label species, compare shots and export offline.
- **Dongniao identification** is optional and requires an API key and quota. Checkboxes select photos for upload. **勾选列表待上传** checks the current list and keeps previously checked photos hidden by filters. Labeling a whole photo unchecks it. Labeling a box leaves its checkbox unchanged. Click **核对上传清单** (Review upload list), check all items and confirm the quota estimate before sending. ShutterTail compresses images and removes EXIF. The image itself may reveal a location.
- **Batch classification on the map** drops selections that no longer match the filters. Panning can leave photos selected outside the filmstrip. If you see **栏外** (outside the strip), confirming applies the change to every selected group. To edit only visible photos, click **清空选择** (Clear selection) and select them again.
- **位置水印** (Location watermark) starts off each time you open the crop editor. Turning it on prints coordinates and any recorded altitude on the image. In the preview, choose **隐藏坐标并重新预览** (Hide coordinates and preview again) before sharing.
- **Online maps are enabled by default.** Map providers can infer the area you view. To work offline, disconnect before opening the maps. Clear **在线底图** in both **轨迹详情** and **照片地图 → 图层与选项**. Before sharing, check for sensitive locations in maps and watermarks.
- **Backups** should include `ShutterTrail.birds.sqlite3` in your photo folder. It holds boxes and labels. Keep a separate backup of your originals.

[Illustrated guide](docs/guide.en.md) · [Lightroom Classic](docs/guide.en.md#lightroom) · [Build](BUILD.md) · [Dependencies](THIRD_PARTY.md) · [MIT license](LICENSE)

When reporting a bug, include the version, file format and steps. Leave out keys, personal tracks and exact locations of sensitive species.
