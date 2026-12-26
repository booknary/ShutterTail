# 羽迹 ShutterTail · Windows 观鸟照片整理、GPX 轨迹匹配与照片 GPS 写入

[English](README.en.md) · [下载 Windows 版 2026.12.26.1](https://github.com/booknary/ShutterTail/releases/latest) · [反馈问题](https://github.com/booknary/ShutterTail/issues)

**相机拍照片，手机记轨迹。回家后，按鸟名找照片，在地图上看拍摄地点。**

## 视频教程

10 分 56 秒 · 中文解说与字幕。用三张大白鹭照片练习定位、标注和导出。

https://github.com/user-attachments/assets/6b4d8463-204c-440d-a208-3ed5537ceedc

**[下载 1080p 视频](https://github.com/booknary/ShutterTail/releases/download/v2026.12.26.1/ShutterTail-Tutorial-zh.mp4)** · [练习照片和 GPX（ZIP）](https://github.com/booknary/ShutterTail/releases/download/v2026.12.26.1/Lake-Birds.zip) · [中文图解](docs/guide.zh.md) · [English guide](docs/guide.en.md)

## 羽迹能做什么

你还记得上次拍到大白鹭是哪一段河岸吗？羽迹把相机记录的拍摄时间和手机导出的 GPX 轨迹文件对起来，帮你给没有 GPS 的照片补上位置。你可以框出画面里的每一只鸟，记下鸟名，再按日期或收藏筛选，拖动地图查看这片区域拍过的照片。没有轨迹也能整理鸟种。

**Windows x64** · 中文界面 · JPEG 与索尼、尼康、佳能、松下、奥林巴斯 RAW · 本地找鸟框和人工标注无需账号

![羽迹照片地图，路线上的缩略图对应右侧的照片详情](docs/images/map.png)

*示例使用练习包中的 3 张大白鹭照片，拍摄时间和轨迹均为模拟数据。见[图解步骤](docs/guide.zh.md)。*

## 下载与首次使用

| 下载一个即可 | 怎么打开 |
| --- | --- |
| [单文件版 ShutterTail.exe](https://github.com/booknary/ShutterTail/releases/latest/download/ShutterTail.exe) | 直接双击，启动时会解压运行文件。 |
| [便携版 ShutterTailPortable.zip](https://github.com/booknary/ShutterTail/releases/latest/download/ShutterTailPortable.zip) | 完整解压，打开文件夹里的 `ShutterTailPortable.exe`，保留旁边的 `_internal`。 |

两个版本都包含 ExifTool，无需安装 Python。首次点“本地找鸟框”时，经确认从 YOLOX 官方下载约 36 MB 的[模型](models/README.md)，之后可以离线找鸟。定位和手动标注不需要模型。需要 Microsoft Edge WebView2 Runtime。若只想使用软件，请下载上表中的成品。GitHub 自动提供的 “Source code” 是源码。

1. **先用练习包试一遍。** 解压到一个空文件夹。把 `Lake-Birds` 拖入羽迹，或点“选择文件夹”。首页分别提供定位、标注和找图入口。要先定位再标注，点右上角的“定位与识别”。
2. **给照片补位置。** 在“轨迹定位”中添加 `Lake-Walk.gpx`，点“预览匹配结果”。默认设置下应匹配 3 张照片，每张时间差 2 秒。换到自己的照片库后，重新核对相机时区和偏移。
3. **记录鸟名。** 在“鸟种识别”中单击照片行，输入“大白鹭”，核对“添加到”后的文件名再点击。也可以先点“本地找鸟框”或手动画框，逐只标注。按 Ctrl 加选或取消，按 Shift 连选。批量标注前核对组数。
4. **在地图上找照片。** 在“照片地图”搜索鸟名或文件名。无坐标的照片在“未上图”里。点缩略图看详情，双击看大图，选“裁切与导出”可另存 JPEG。

![按照片时间匹配 GPX，预览匹配时间差和位置后再决定是否写入](docs/images/match.png)

## 写入前先核对范围

**写入 GPS 会修改原片，请先备份。** 每次打开照片库默认“仅 JPEG”。切换到其他库会恢复北京时间、偏移 0 秒、步行、最大时间差 60 秒和停留点最大间距 20 米。需要调整时，修改设置后重新预览。

- “写入原照片”处理当前库和子目录中可写的匹配文件。单击一行只查看详情。
- 输入搜索词或勾选“待核对”后，按钮变为“写入筛选结果”，只处理筛选范围内可写的文件。确认前核对 JPEG 和 RAW 数量。已有 GPS 会跳过。
- 写入失败时，在“待核对”中查看原因，处理后重新预览。“照片库工具 → 撤销定位”可按批次移除本次新增的 GPS。Ctrl+Z 用于撤销鸟名、分类等记录修改。

## 可以用哪些相机和轨迹？

| 输入 | 当前支持范围 |
| --- | --- |
| 尼康、佳能、索尼等相机的 JPG / JPEG | 按文件格式读取。定位需保留拍摄时间，部分社交软件会清除它。 |
| 索尼 ARW、尼康 NEF / NRW、佳能 CR2 / CR3、松下 RW2、奥林巴斯 / OM SYSTEM ORF | 默认只读。选择“JPEG 和 RAW”或“仅 RAW”后可写定位。预览与裁切使用内嵌 JPEG。同目录、同名且拍摄时间相同的照片按组整理。 |
| RAF、DNG、HEIC | 暂不直接支持。可导出保留拍摄时间的 JPEG。对 JPEG 写入 GPS 不会更新这些原文件。 |
| GPS 工具箱、两步路、奥维互动地图等 | 选择**当天实际记录、轨迹点带时间的 GPX**。仅有规划线路或标记点无法匹配。KML、KMZ、FIT、TCX 和 OVOBJ 暂不直接读取。 |

**处理 RAW 时请先用少量副本试写**，并在日常修图软件里打开检查。撤销定位无法恢复原文件的每个字节。[查看机型测试与 GPX 兼容性](docs/compatibility.md)。

[两步路教程](https://www.2bulu.com/community/gotohuatinfo.htm?id=BPCP9YZtbLFciwa7gLKT7g%3D%3D)列出 GPX 导出。[奥维权限表](https://www.ovital.com/135224-2/)将 GPX 导出列为 VIP / SVIP 功能。两款应用的实际导出文件尚未逐一验证。详见[从手机导出 GPX、校时与停留点示例](docs/guide.zh.md)。

## 鸟框、鸟名和隐私

![为大白鹭照片添加鸟框和鸟名](docs/images/birds.png)

- **本地找鸟框**在电脑上扫描整个照片库，标出可能有鸟的位置。远处的小鸟可能漏检。手动画框、输入鸟名、比较连拍和导出都可离线完成。
- **懂鸟在线识别**需要密钥和额度。复选框只用于准备上传。“勾选列表待上传”勾选当前列表，筛选隐藏的已有勾选仍保留。照片级标注会取消相应的上传勾选，逐框标注则保留。点“核对上传清单”，核对所有勾选项和额度后确认才会提交。上传前会压缩并移除 EXIF，图像本身仍可能透露地点。
- **地图批量分类**会移除不再符合筛选的选择。平移地图后若看到“栏外”数量，继续确认会修改全部选中组。仅想修改眼前的照片，请先点“清空选择”再勾选。
- **位置水印**每次打开裁切编辑时默认关闭。开启后经纬度和已有海拔会印在照片上。公开分享前可在效果预览中点“隐藏坐标并重新预览”。
- **在线底图默认开启**。地图服务方能推知你查看的区域。若要全程离线，请先断网，在“轨迹详情”和“照片地图 → 图层与选项”两处分别取消“在线底图”。关闭底图仍可查看轨迹和点位。分享前检查水印和地图中的敏感鸟点。
- **备份**时请连同照片目录里的 `ShutterTrail.birds.sqlite3` 一起复制。它保存鸟框与标注。记录备份不能代替原片备份。

[完整图解](docs/guide.zh.md) · [详细使用说明](PORTABLE.md) · [Lightroom Classic 联动](LIGHTROOM_SYNC.md) · [构建与验证](BUILD.md) · [第三方组件](THIRD_PARTY.md) · [MIT 许可](LICENSE)

Bug 反馈请附版本、文件格式和复现步骤。请勿公开密钥、原始轨迹或珍稀鸟类的精确坐标。
