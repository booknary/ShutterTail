# ShutterTail · GPX photo geotagging, offline bird detection and photo mapping for Windows

[简体中文](README.md) · [Download for Windows](https://github.com/booknary/ShutterTail/releases/latest) · [Illustrated guide](docs/guide.en.md) · [Report an issue](https://github.com/booknary/ShutterTail/issues)

**Take photos with your camera, record a walk on your phone, then find your bird photos on a map.**

Which stretch of river was that kingfisher on? ShutterTail pairs each photo’s capture time with a point on your GPX track. You can review the proposed coordinates, add missing GPS tags, label individual birds and search across folders. If you have no track, you can still label birds and compare shots.

**Windows x64** · Chinese interface with an [English button guide](docs/guide.en.md) · JPEG and RAW from Sony, Nikon, Canon, Panasonic and Olympus · No account needed for local bird detection or manual labels

![A photo map with a GPX track, four thumbnail markers and a selected image](docs/images/map.png)

*The screenshots use a simulated walk and repeated copies of a demo image. Online maps are off. Orange numbers correspond to the [walkthrough](docs/guide.en.md).*

## Download and get started

| Choose one | How to run it |
| --- | --- |
| [ShutterTail.exe](https://github.com/booknary/ShutterTail/releases/latest/download/ShutterTail.exe) | Double-click the single file. It unpacks its runtime at launch. |
| [ShutterTailPortable.zip](https://github.com/booknary/ShutterTail/releases/latest/download/ShutterTailPortable.zip) | Extract the whole archive. Run `ShutterTailPortable.exe` and keep the adjacent `_internal` folder. |

Both downloads include ExifTool. Confirm the first **本地识别** request to download the [model](models/README.md) directly from YOLOX (about 36 MB). Detection then works offline. Geotagging and manual labels work without a model. You need Microsoft Edge WebView2 Runtime. You don’t need Python. GitHub’s “Source code” archives are for developers.

1. **Try a few copies first.** Drag a folder onto the app or click **选择文件夹** (Choose folder).
2. **Have a GPX track?** Open **轨迹定位** (Geotag), add the track and check your camera’s time zone. Click **预览匹配结果** (Preview matches). JPEG only is the default. To include RAW files, change **GPS 写入范围**, preview again and check a few familiar locations. **写入原照片** (Write to originals) **modifies the original files**. Back up first. Files that already have GPS are skipped.
3. **Label birds.** Open **鸟种识别** (Birds). Use **本地识别** (Find birds locally) or draw a box yourself, then type a species name. The optional Dongniao service requires an API key and quota.
4. **Find a photo.** Open **照片地图** (Photo map). Search by species or filename. Click a thumbnail for details or double-click to open the viewer. Choose **裁切与导出** (Crop and export) to save a JPEG.

![Preview matches, time differences and a location before writing GPS](docs/images/match.png)

## Which files work?

| Input | Support |
| --- | --- |
| JPG / JPEG from Nikon, Canon, Sony and other cameras | Geotagging needs the original capture time. Messaging apps may remove it. |
| Sony ARW, Nikon NEF / NRW, Canon CR2 / CR3, Panasonic RW2, Olympus / OM SYSTEM ORF | Read-only by default. Choose **JPEG 和 RAW** or **仅 RAW** to write GPS. Preview and crop use the embedded JPEG. Files with matching folder, stem and capture time are grouped. |
| RAF, DNG, HEIC | No direct support. Export a JPEG with its capture time intact. Tagging that JPEG leaves the originals unchanged. |
| GPX tracks | Export your actual recording with a timestamp for each track point. A planned route or a set of waypoints alone won’t work. KML, KMZ, FIT, TCX and OVOBJ cannot be opened directly. |

A recorded GPX from GPS 工具箱 works. [2bulu’s tutorial](https://www.2bulu.com/community/gotohuatinfo.htm?id=BPCP9YZtbLFciwa7gLKT7g%3D%3D) lists GPX export, and [Ovital’s plan comparison](https://www.ovital.com/135224-2/) lists it for VIP and SVIP members. Exports from those two apps have not been tested directly. See the [guide](docs/guide.en.md) for time zones and long stops.

## Bird detection and privacy

![A hand-drawn box and a species label in the dark theme](docs/images/birds.png)

- **Back up RAW originals first.** Each library opens in JPEG-only mode. Test a few copies in your usual editor. Undo removes added GPS but cannot restore every original byte. See the [camera and GPX test results](docs/compatibility.md).
- **Local detection** finds likely bird locations. It can miss small or distant birds. You can edit boxes, label species, compare shots and export offline.
- **Cloud identification** is optional. Checkboxes select photos for upload. Review the list and quota before confirming. ShutterTail sends compressed images without EXIF to Dongniao for species suggestions. The image itself may reveal a location.
- **Online maps are enabled by default.** Map providers can infer the area you view. To work offline, disconnect before opening the maps. Clear **在线底图** in both **轨迹详情** and **照片地图 → 图层与选项**. Before sharing, check for sensitive locations in maps and watermarks.
- **Backups** should include `ShutterTrail.birds.sqlite3` in your photo folder. It holds boxes and labels. Keep a separate backup of your originals.

[Illustrated guide and Lightroom Classic](docs/guide.en.md) · [Build](BUILD.md) · [Dependencies](THIRD_PARTY.md) · [MIT license](LICENSE)

When reporting a bug, include the version, file format and steps. Leave out keys, personal tracks and exact locations of sensitive species.
