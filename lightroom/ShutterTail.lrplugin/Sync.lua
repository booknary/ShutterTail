local LrApplication = import 'LrApplication'
local LrDialogs = import 'LrDialogs'
local LrTasks = import 'LrTasks'
local LrPathUtils = import 'LrPathUtils'
local LrFileUtils = import 'LrFileUtils'
local LrExportSession = import 'LrExportSession'
local LrDate = import 'LrDate'

local function quoted(value)
    return '"' .. tostring(value):gsub('\\', '\\\\'):gsub('"','\\"'):gsub('\r','\\r'):gsub('\n','\\n'):gsub('\t','\\t') .. '"'
end

local function checkedMove(source, destination)
    local ok, reason = LrFileUtils.move(source, destination)
    if not ok then error('Cannot move sync record: ' .. tostring(reason)) end
end

local function checkedDelete(path)
    local ok, reason = LrFileUtils.delete(path)
    if not ok then error('Cannot remove previous sync file: ' .. tostring(reason)) end
end

LrTasks.startAsyncTask(function()
    local ok, problem = LrTasks.pcall(function()
        local photos = LrApplication.activeCatalog():getTargetPhotos()
        if #photos == 0 then LrDialogs.message('羽迹', '请先选择照片。'); return end
        local completed = 0
        for _, photo in ipairs(photos) do
            local source = photo:getRawMetadata('path')
            local directory = LrPathUtils.child(LrPathUtils.parent(source), '.shuttertail-lightroom')
            LrFileUtils.createAllDirectories(directory)
            local identifier = tostring(photo:getRawMetadata('uuid') or photo.localIdentifier)
            identifier = identifier:gsub('[^%w%-]', '_')
            local session = LrExportSession {
                photosToExport={photo},
                exportSettings={
                    LR_exportServiceProvider='com.adobe.ag.export.file',
                    LR_export_destinationType='specificFolder', LR_export_destinationPathPrefix=directory,
                    LR_export_useSubfolder=false, LR_format='JPEG', LR_jpeg_quality=0.95,
                    LR_export_colorSpace='sRGB', LR_size_doConstrain=false,
                    LR_export_bitDepth=8, LR_outputSharpeningOn=false,
                    LR_renamingTokensOn=true, LR_tokens='{{custom_token}}',
                    LR_tokenCustomString='render-' .. identifier .. '-' .. tostring(math.floor(LrDate.currentTime()*1000)),
                    LR_collisionHandling='rename', LR_reimportExportedPhoto=false,
                    LR_minimizeEmbeddedMetadata=true, LR_removeLocationMetadata=true,
                },
            }
            for _, rendition in session:renditions { stopIfCanceled=true } do
                local success, path = rendition:waitForRender()
                if not success then error(tostring(path)) end
                local copyName = photo:getFormattedMetadata('copyName') or ''
                local manifest = LrPathUtils.child(directory, identifier .. '.shuttertail.json')
                local previousJpeg = nil
                if LrFileUtils.exists(manifest) then
                    local previous, readError = io.open(manifest, 'rb')
                    if not previous then error(readError) end
                    previousJpeg = previous:read('*a'):match('"jpeg"%s*:%s*"([^"\\]+)"')
                    previous:close()
                end
                local temporary = manifest .. '.tmp'
                local file, err = io.open(temporary, 'wb')
                if not file then error(err) end
                local written, writeError = file:write('{"schema":1,"source":' .. quoted(source) .. ',"photo_id":' .. quoted(identifier)
                    .. ',"jpeg":' .. quoted(LrPathUtils.leafName(path)) .. ',"copy_name":' .. quoted(copyName)
                    .. ',"time":' .. quoted(tostring(LrDate.currentTime())) .. '}')
                local closed, closeError = file:close()
                if not written or not closed then error(tostring(writeError or closeError)) end
                -- A manifest is published only after Lightroom completed its render.
                local existing = LrFileUtils.exists(manifest)
                if existing then
                    local old = manifest .. '.previous'
                    if LrFileUtils.exists(old) then checkedDelete(old) end
                    checkedMove(manifest, old)
                end
                local moved, moveError = LrFileUtils.move(temporary, manifest)
                if not moved then
                    if existing then checkedMove(manifest .. '.previous', manifest) end
                    error(tostring(moveError))
                end
                -- Retain the current and immediately previous JPEG, never touch originals.
                local prefix = 'render-' .. identifier .. '-'
                for candidate in LrFileUtils.files(directory) do
                    local name = LrPathUtils.leafName(candidate)
                    if name:sub(1,#prefix)==prefix and name:lower():sub(-4)=='.jpg'
                        and candidate~=path and name~=previousJpeg then checkedDelete(candidate) end
                end
                completed = completed + 1
            end
        end
        LrDialogs.message('同步完成', tostring(completed) .. ' 张编辑后的 JPEG 已就绪。\n回到羽迹，点击「照片库工具 → 刷新 Lightroom 编辑版」。', 'info')
    end)
    if not ok then LrDialogs.message('羽迹同步未完成', tostring(problem), 'critical') end
end)
