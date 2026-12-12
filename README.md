# 羽迹 ShutterTail · Windows 观鸟照片整理、GPX 轨迹匹配与照片 GPS 写入

[English](README.en.md) · [下载 Windows 版](https://github.com/booknary/ShutterTail/releases/latest) · [看图上手](docs/guide.zh.md) · [常见问题与反馈](https://github.com/booknary/ShutterTail/issues)

**相机拍照片，手机记轨迹。回家后，按鸟名找照片，在地图上看拍摄地点。**

你还记得上次拍到翠鸟是哪一段河岸吗？羽迹把相机记录的拍摄时间和手机导出的 GPX 轨迹文件对起来，帮你给没有 GPS 的照片补上位置。你可以框出画面里的每一只鸟，记下鸟名，再按日期或收藏筛选，拖动地图查看这片区域拍过的照片。没有轨迹也能整理鸟种。

**Windows x64** · 中文界面 · JPEG 与索尼、尼康、佳能、松下、奥林巴斯 RAW · 本地找鸟和人工标注无需账号

![羽迹照片地图，路线上的缩略图对应右侧的照片详情](docs/images/map.png)

*示例使用虚构轨迹和重复的翠鸟演示图，关闭了在线底图。橙色编号对应[图解步骤](docs/guide.zh.md)。*

## 下载与首次使用

| 下载一个即可 | 怎么打开 |
| --- | --- |
| [单文件版 ShutterTail.exe](https://github.com/booknary/ShutterTail/releases/latest/download/ShutterTail.exe) | 直接双击，启动时会解压运行文件。 |
| [便携版 ShutterTailPortable.zip](https://github.com/booknary/ShutterTail/releases/latest/download/ShutterTailPortable.zip) | 完整解压，打开文件夹里的 `ShutterTailPortable.exe`，保留旁边的 `_internal`。 |

两个版本都包含 ExifTool，无需安装 Python。首次点“本地识别”时，经确认从 YOLOX 官方下载约 36 MB 的[模型](models/README.md)，之后可以离线找鸟。定位和手动标注不需要模型。需要 Microsoft Edge WebView2 Runtime。若只想使用软件，请下载上表中的成品。GitHub 自动提供的 “Source code” 是源码。

1. **先用几张照片的副本试试。** 把文件夹拖入羽迹，或点“选择文件夹”。
2. **有当天的 GPX？** 进入“轨迹定位”，添加轨迹、核对相机时区，点“预览匹配结果”。默认仅写 JPEG。要修改 RAW，请先改“GPS 写入范围”，重新预览并抽查熟悉的地点。**“写入原照片”会直接修改原文件中的 GPS 信息**，已有 GPS 的照片会跳过。写入前请备份。
3. **想记鸟名？** 进入“鸟种识别”，点击“本地识别”找鸟框，或自己画框，填入鸟名。可选的懂鸟在线服务另需密钥和额度。
4. **想找回一张照片？** 在“照片地图”搜索鸟名或文件名。点缩略图看详情，双击看大图，可以裁切并另存 JPEG。

![按照片时间匹配 GPX，预览匹配时间差和位置后再决定是否写入](docs/images/match.png)

## 可以用哪些相机和轨迹？

| 输入 | 当前支持范围 |
| --- | --- |
| 尼康、佳能、索尼等相机的 JPG / JPEG | 按文件格式读取。定位需保留拍摄时间，部分社交软件会清除它。 |
| 索尼 ARW、尼康 NEF / NRW、佳能 CR2 / CR3、松下 RW2、奥林巴斯 / OM SYSTEM ORF | 默认只读。选择“JPEG 和 RAW”或“仅 RAW”后可写定位。预览与裁切使用内嵌 JPEG。同目录、同名且拍摄时间相同的照片按组整理。 |
| RAF、DNG、HEIC | 暂不直接支持。可导出保留拍摄时间的 JPEG。对 JPEG 写入 GPS 不会更新这些原文件。 |
| GPS 工具箱、两步路、奥维互动地图等 | 选择**当天实际记录、轨迹点带时间的 GPX**。仅有规划线路或标记点无法匹配。KML、KMZ、FIT、TCX 和 OVOBJ 暂不直接读取。 |

**先备份，尤其是 RAW。** 每次打开照片库默认“仅 JPEG”。请先用少量副本试写，并在日常修图软件里打开检查。撤销定位无法恢复原文件的每个字节。[查看机型测试与 GPX 兼容性](docs/compatibility.md)。

[两步路教程](https://www.2bulu.com/community/gotohuatinfo.htm?id=BPCP9YZtbLFciwa7gLKT7g%3D%3D)列出 GPX 导出。[奥维权限表](https://www.ovital.com/135224-2/)将 GPX 导出列为 VIP / SVIP 功能。两款应用的实际导出文件尚未逐一验证。详见[从手机导出 GPX、校时与停留点示例](docs/guide.zh.md)。

## 鸟框、鸟名和隐私

![夜色暗房中的手动画框和鸟种标注](docs/images/birds.png)

- **本地识别**在电脑上找鸟的位置，可能漏掉远处的小鸟。手动画框、输入鸟名、比较连拍和导出都可离线完成。
- **上传识别**可让懂鸟给出鸟种候选。左侧复选框用于选择待上传照片。检查清单和额度并确认后才会提交图像。上传前会压缩并移除 EXIF，图像内容本身仍可能透露地点。
- **在线底图默认开启**。地图服务方能推知你查看的区域。若要全程离线，请先断网，在“轨迹详情”和“照片地图 → 图层与选项”两处分别取消“在线底图”。关闭底图仍可查看轨迹和点位。分享前检查水印和地图中的敏感鸟点。
- **备份**时请连同照片目录里的 `ShutterTrail.birds.sqlite3` 一起复制。它保存鸟框与标注。记录备份不能代替原片备份。

[完整图解](docs/guide.zh.md) · [详细使用说明](PORTABLE.md) · [Lightroom Classic 联动](LIGHTROOM_SYNC.md) · [构建与验证](BUILD.md) · [第三方组件](THIRD_PARTY.md) · [MIT 许可](LICENSE)

Bug 反馈请附版本、文件格式和复现步骤。请勿公开密钥、原始轨迹或珍稀鸟类的精确坐标。
