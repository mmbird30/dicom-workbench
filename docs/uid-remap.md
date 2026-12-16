# 重新生成 UID

为整个检查生成新的 Study / Series / SOP Instance UID，使同一份数据可以作为「新检查」重新导入 PACS 或上传平台，避免被当成重复数据合并或拒收。

| 确认 | 完成 |
|:---:|:---:|
| ![](screenshots/6_uid_review.png) | ![](screenshots/7_uid_done.png) |

## 规则

- **层级关系不变**：同一个旧 UID 在整批文件中始终映射到同一个新 UID
- **内部引用同步**：嵌套的 `ReferencedSOPInstanceUID` 一并替换；文件头 `MediaStorageSOPInstanceUID` 与 `SOPInstanceUID` 保持一致
- **只改 UID**：像素、患者信息及其它字段不变
- **每次都是新检查**：新 UID 随机生成，同一份数据处理两次会得到两个不同的新检查
- 不依赖文件扩展名，无后缀的 DICOM 也能识别

## 输出

默认输出到 `<原文件夹>_newuid`（导入压缩包时为 `<压缩包名>_newuid`，放在压缩包旁边），保持原目录结构，只包含改写后的 DICOM。文件名沿用原名，不以 `.dcm` 结尾的会追加 `.dcm`（如 `IM0001` → `IM0001.dcm`，`1.2.840…123` → `1.2.840…123.dcm`）；处理结果与错误直接显示在完成页，不额外生成报告文件。勾选「同时打包为 ZIP」时，在输出文件夹旁生成同名 `.zip`，只包含改写后的 DICOM。

## 注意

- `FrameOfReferenceUID` 不变
- 引用了本批以外图像的 `ReferencedSOPInstanceUID` 也会被替换为新 UID
- DICOMDIR 引用的是旧 UID，不会复制到输出中

## 导入压缩包

可以直接拖入或选择 `.zip` 压缩包，程序会先解压到系统临时目录再扫描，处理完成或关闭程序时自动删除临时文件。支持 Windows 自带压缩产生的中文文件名；带密码的压缩包需要先手动解压。暂不支持 rar / 7z。
