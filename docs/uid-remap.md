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

默认输出到 `<原文件夹>_newuid`，保持原目录结构，并生成 `处理报告`、`UID对照表`（逐个文件的新旧 UID）、`处理日志`。勾选「同时打包为 ZIP」时，在输出文件夹旁生成同名 `.zip`，只包含改写后的 DICOM。

## 注意

- `FrameOfReferenceUID` 不变
- 引用了本批以外图像的 `ReferencedSOPInstanceUID` 也会被替换为新 UID
- DICOMDIR 引用的是旧 UID，不会复制到输出中
