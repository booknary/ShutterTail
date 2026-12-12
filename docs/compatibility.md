# 照片与轨迹兼容性 · Photo and GPX compatibility

[中文入门](guide.zh.md) · [English guide](guide.en.md)

## 写入前先备份 · Back up first

**默认只修改 JPEG。** 选择 RAW 后，先在少量副本上试写，在你的修图软件中重新打开、放大并显影。已有定位、无法判断的 GPS 字段、异常数据、缺少可验证的预览或校验失败都可能使该文件跳过或写入失败。需要保留相机原始字节时，请只写 JPEG。

**Only JPEG files are changed by default.** Before enabling RAW, test copies in your own editor, including a full-resolution render. Existing locations, ambiguous GPS fields, unreadable previews or failed checks can block a write. Keep JPEG-only mode if you need byte-identical RAW originals.

羽迹先在同目录的临时副本上写入。它比对图像数据哈希、RAW 内嵌 JPEG、可读的非定位元数据，并回读坐标、时间和海拔。写入前再次检查原件。撤销操作也要校验，外部修改会阻止撤销。撤销只恢复定位字段，文件在磁盘上的排列可能变化。

ShutterTail writes a temporary copy beside the original, then checks the image data hash, embedded RAW preview, readable non-location metadata and written GPS values. It checks the source again before replacement. An external edit blocks undo. Removing GPS may leave a different binary layout.

## 2026.12.12.2 机型实测 · Tested cameras

| 文件 / File | 通过写入、回读和撤销的样片 / Passed write, read-back and undo |
| --- | --- |
| Sony ARW | α7C II |
| Nikon NEF | D7000, D750, D850, Z 6 |
| Nikon NRW | COOLPIX P950, P1000 |
| Canon CR2 | EOS 5D Mark IV, 6D, 80D |
| Canon CR3 | EOS R, R5, R6 |
| Panasonic RW2 | DC-G9, GH5, DMC-FZ1000, GX80, GX85 |
| Olympus / OM SYSTEM ORF | E-M5, E-M1 Mark II, E-P7, OM-1 |

- 两轮分别使用负海拔和无海拔的测试轨迹。每轮 23 个文件中，22 个通过，COOLPIX P7800 的 NRW 含多项无法确认的空 GPS 字段，按保护规则跳过。同型号的其他压缩方式、固件及第三方软件没有全部验证。
- Two rounds covered negative and absent elevations. In each, 22 of 23 files completed the round trip. A COOLPIX P7800 NRW with ambiguous placeholder GPS tags was left unchanged. These results do not cover every firmware, RAW mode or editor.
- [ExifTool compatibility notes](https://exiftool.org/#problems) mention display issues with some edited FZ1000 files in PHOTOfunSTUDIO 9.5. 使用松下原厂软件时尤其建议先试副本。羽迹写入 RW2 时保留原内嵌 JPEG。
- 公开样片来源 / Public samples from [raw.pixls.us](https://raw.pixls.us/) and the [RevelRaw CC0 set](https://github.com/tellodaniel/revelraw-sample-raw-files). 样片未随软件发布。Sample photos are not included.

## GPX 导出与检查 · Checking a GPX export

| 文件内容 / Contents | 处理方式 / Result |
| --- | --- |
| GPX 1.0 / 1.1 · `trk → trkseg → trkpt` | 读取经纬度和带时区的时间，支持分段、毫秒、扩展字段。Reads timed points across segments, including fractional seconds. Extra extension fields are ignored. |
| `Z` / `+08:00` | 分别表示 UTC 和 UTC+8，按同一时间轴匹配。Both forms are normalized to UTC. |
| 缺少 `ele` / Missing elevation | 保留经纬度与时间，不编造海拔。Coordinates and time are written without an altitude. |
| 缺少 `time` / Missing time | 跳过该点。全无逐点时间时无法定位。Untimed points are skipped. A track with none timed cannot be matched. |
| 时间无时区或段内倒退 / No time zone or backwards time | 停止并提示，避免错位。Rejected to avoid guessing. |
| 只有 `rtept` 或 `wpt` / Routes or waypoints only | 重新导出实际轨迹并保留逐点时间。Export the recorded track with timestamps. |

使用 [gpxpy 的公开测试集](https://github.com/tkrajina/gpxpy/tree/master/test_files)中的 13 份文件、示例环线和实际手机轨迹，分别按步行、混合行程及较高速度阈值测试。包含 eTrex 20x 和 GPSBabel 文件。部分用例故意缺少逐点时间或时区。两步路和奥维的实际导出文件尚未实测。

We checked 13 public GPX fixtures, the demo loop and a real mobile recording under three travel settings. Cases included eTrex 20x and GPSBabel files, missing timestamps and missing time zones. Actual exports from 2bulu and Ovital have not been tested.
